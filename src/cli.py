"""CLI entry point for NHL Lineup Bot."""

import argparse
import json
import sys
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

from src.config import (
    PROJECT_ROOT,
    get_scraped_dir,
    load_env,
    load_lists_mapped,
    get_list_id_for_team,
    get_browser_user_data_dir,
    get_browser_headless,
    get_max_tweets_per_list,
)
from src.nhl_schedule import get_games_for_date
from src.browser_scraper import run_browser_scraper, run_browser_scraper_pipelined
from src.llm_parser import (
    parse_tweets_for_game_plain,
    parse_tweets_for_team_plain,
)


def _format_game_tweets(away: str, home: str, away_tweets: list, home_tweets: list) -> str:
    """Format game tweets for file storage (same format as dry_run_scraped)."""
    lines: list[str] = []
    for team, tweets in [(away, away_tweets), (home, home_tweets)]:
        if not tweets:
            lines.append(f"=== {team} (0 tweets) ===\n")
            continue
        lines.append(f"=== {team} ({len(tweets)} tweets) ===\n")
        for tweet in tweets:
            lines.append(f"[{tweet.get('created_at', '')}] {tweet.get('author', '')} (id={tweet.get('id', '')})")
            lines.append(tweet.get("text", ""))
            lines.append("")
    return "\n".join(lines)


def _parse_scraped_txt(path: Path) -> dict[str, list[dict[str, str]]]:
    """Parse dry_run_scraped_*.txt format into {team: [tweets]}."""
    import re

    text = path.read_text(encoding="utf-8")
    result: dict[str, list[dict[str, str]]] = {}
    team = ""
    tweets: list[dict[str, str]] = []
    header_re = re.compile(r"^=== (\w+) \(\d+ tweets\) ===")
    tweet_re = re.compile(r"^\[([^\]]+)\] ([^\s]+) \(id=(\d+)\)")

    for line in text.split("\n"):
        header_m = header_re.match(line.strip())
        if header_m:
            if team and tweets:
                result[team] = tweets
            team = header_m.group(1)
            tweets = []
            continue
        tweet_m = tweet_re.match(line.strip())
        if tweet_m:
            if team and tweets and "text" not in tweets[-1]:
                pass  # prev tweet had no text
            created_at, author, tid = tweet_m.groups()
            tweets.append({
                "created_at": created_at,
                "author": author,
                "id": tid,
                "text": "",
            })
            continue
        if tweets:
            tweets[-1]["text"] = (tweets[-1]["text"] + "\n" + line).rstrip() if tweets[-1]["text"] else line.rstrip()

    if team and tweets:
        result[team] = tweets
    return result


def parse_date(s: str) -> date:
    """Parse YYYY-MM-DD date string."""
    try:
        return date.fromisoformat(s)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"Invalid date {s!r}: use YYYY-MM-DD") from e


def main() -> int:
    parser = argparse.ArgumentParser(
        description="NHL Lineup Bot - Parse beat writer tweets for lineup info"
    )
    parser.add_argument(
        "date",
        type=parse_date,
        help="Date to fetch lineups for (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        default=None,
        help="Write JSON output to file (default: stdout)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch tweets only, skip LLM parsing (outputs raw tweet count)",
    )
    parser.add_argument(
        "--dry-run-llm",
        type=str,
        metavar="FILE",
        default=None,
        help="Run LLM on scraped .txt file from --dry-run (e.g. dry_run_scraped_2026-02-27.txt). No scraping.",
    )
    parser.add_argument(
        "--game",
        type=int,
        metavar="GAME_ID",
        default=None,
        help="Test single game: scrape both teams, save to scraped/, run LLM (plain output). Requires date.",
    )
    parser.add_argument(
        "--game-llm",
        type=str,
        metavar="FILE",
        default=None,
        help="Run LLM on scraped game file (e.g. scraped/2025020930.txt). No scraping. Output is plain text.",
    )
    parser.add_argument(
        "--since",
        type=str,
        default=None,
        help="Only consider tweets after this timestamp (ISO 8601, e.g. 2025-02-25T12:00:00Z) for incremental updates",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run browser in headless mode (overrides BROWSER_HEADLESS env)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print debug info (selector used, article count)",
    )
    parser.add_argument(
        "--games-only",
        action="store_true",
        help="Print game IDs and matchups for the date, then exit. No scraping or LLM.",
    )
    parser.add_argument(
        "--llm-only",
        action="store_true",
        help="Run LLM on scraped game files only. No scraping. Uses scraped/{game_id}.txt for each game on the date.",
    )
    args = parser.parse_args()

    load_env()
    lists = load_lists_mapped()

    target_date = args.date
    games = get_games_for_date(target_date)

    if not games:
        out = {
            "date": target_date.isoformat(),
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "games": [],
            "message": "No games scheduled for this date",
        }
        json_str = json.dumps(out, indent=2)
        if args.output:
            open(args.output, "w", encoding="utf-8").write(json_str)
        else:
            print(json_str)
        return 0

    # --games-only: print game IDs and matchups, then exit
    if args.games_only:
        for g in games:
            print(f"{g['game_id']}\t{g['away_team']} @ {g['home_team']}")
        return 0

    # --llm-only: run LLM on all scraped game files for the date, no scraping
    if args.llm_only:
        scraped_dir = get_scraped_dir()
        plain_outputs: list[str] = []
        for g in games:
            game_id = g.get("game_id")
            if game_id is None:
                continue
            scraped_path = scraped_dir / f"{game_id}.txt"
            if not scraped_path.exists():
                print(f"Skipping game {game_id} ({g['away_team']} @ {g['home_team']}): no scraped file", file=sys.stderr)
                continue
            tweets_by_team = _parse_scraped_txt(scraped_path)
            teams = list(tweets_by_team.keys())
            if len(teams) < 2:
                print(f"Skipping game {game_id}: file has < 2 teams", file=sys.stderr)
                continue
            away, home = teams[0], teams[1]
            print(f"Running LLM for game {game_id}: {away} @ {home}", file=sys.stderr)
            plain_outputs.append(
                parse_tweets_for_game_plain(
                    away, home, tweets_by_team[away], tweets_by_team[home]
                )
            )
        result = "\n\n".join(plain_outputs)
        if args.output:
            Path(args.output).write_text(result, encoding="utf-8")
            print(f"Output written to {args.output}", file=sys.stderr)
        else:
            print(result)
        return 0

    # --game-llm FILE: run LLM on scraped game file, no scraping
    if args.game_llm:
        scraped_path = Path(args.game_llm)
        if not scraped_path.exists():
            print(f"File not found: {scraped_path}", file=sys.stderr)
            return 1
        tweets_by_team = _parse_scraped_txt(scraped_path)
        teams = list(tweets_by_team.keys())
        if len(teams) < 2:
            print(
                f"Game file must have 2 teams (found {len(teams)}). Format: === TEAM (N tweets) ===",
                file=sys.stderr,
            )
            return 1
        away, home = teams[0], teams[1]
        plain_output = parse_tweets_for_game_plain(
            away, home, tweets_by_team[away], tweets_by_team[home]
        )
        if args.output:
            Path(args.output).write_text(plain_output, encoding="utf-8")
            print(f"Plain-text output written to {args.output}", file=sys.stderr)
        else:
            print(plain_output)
        return 0

    # --dry-run-llm FILE: run LLM on scraped .txt file, no scraping
    if args.dry_run_llm:
        scraped_path = Path(args.dry_run_llm)
        if not scraped_path.exists():
            print(f"File not found: {scraped_path}", file=sys.stderr)
            return 1
        tweets_by_team = _parse_scraped_txt(scraped_path)
        if not tweets_by_team:
            print("No tweets found in file", file=sys.stderr)
            return 1
        team = list(tweets_by_team.keys())[0]
        tweets = tweets_by_team[team]
        plain_output = parse_tweets_for_team_plain(team, tweets, games)
        if args.output:
            Path(args.output).write_text(plain_output, encoding="utf-8")
            print(f"Plain-text output written to {args.output}", file=sys.stderr)
        else:
            print(plain_output)
        return 0

    # --game GAME_ID: test single game - scrape both teams, save to scraped/, run LLM (plain)
    if args.game is not None:
        game_match = next((g for g in games if g.get("game_id") == args.game), None)
        if not game_match:
            print(f"Game {args.game} not found for date {target_date}", file=sys.stderr)
            return 1
        away = game_match["away_team"]
        home = game_match["home_team"]
        list_ids_game = {t: get_list_id_for_team(lists, t) for t in [away, home]}
        list_ids_game = {t: lid for t, lid in list_ids_game.items() if lid}
        if len(list_ids_game) < 2:
            print(f"Missing list IDs for {away} or {home}", file=sys.stderr)
            return 1
        ET = ZoneInfo("America/New_York")
        since_et = datetime.combine(target_date, time.min, tzinfo=ET)
        until_et = datetime.combine(target_date, time.max, tzinfo=ET)
        since_game = since_et.astimezone(timezone.utc)
        until_game = until_et.astimezone(timezone.utc)
        headless = args.headless or get_browser_headless()
        user_data_dir = get_browser_user_data_dir()
        max_tweets = get_max_tweets_per_list()
        print(f"Testing game {args.game}: {away} @ {home}", file=sys.stderr)
        tweets_by_team = run_browser_scraper(
            user_data_dir=user_data_dir,
            headless=headless,
            list_ids_by_team=list_ids_game,
            max_tweets_per_list=max_tweets,
            since=since_game,
            until=until_game,
            debug=args.debug,
        )
        away_tweets = tweets_by_team.get(away, [])
        home_tweets = tweets_by_team.get(home, [])
        scraped_dir = get_scraped_dir()
        scraped_dir.mkdir(parents=True, exist_ok=True)
        scraped_path = scraped_dir / f"{args.game}.txt"
        scraped_path.write_text(
            _format_game_tweets(away, home, away_tweets, home_tweets),
            encoding="utf-8",
        )
        print(f"Saved tweets to {scraped_path}", file=sys.stderr)
        plain_output = parse_tweets_for_game_plain(
            away, home, away_tweets, home_tweets
        )
        if args.output:
            Path(args.output).write_text(plain_output, encoding="utf-8")
            print(f"Plain-text output written to {args.output}", file=sys.stderr)
        else:
            print(plain_output)
        return 0

    # Collect unique teams and their list IDs
    teams_needed: set[str] = set()
    for g in games:
        teams_needed.add(g["away_team"])
        teams_needed.add(g["home_team"])

    list_ids: dict[str, str] = {}
    for t in teams_needed:
        lid = get_list_id_for_team(lists, t)
        if lid:
            list_ids[t] = lid

    # Cutoff: tweets older than since are ignored; stop scrolling when we hit one.
    # Tweets newer than until are skipped. Date is interpreted as Eastern Time.
    ET = ZoneInfo("America/New_York")
    if args.since:
        try:
            since = datetime.fromisoformat(args.since.replace("Z", "+00:00"))
            if since.tzinfo is None:
                since = since.replace(tzinfo=timezone.utc)
            until = None  # No upper bound when using explicit --since
        except ValueError:
            print("Invalid --since format; use ISO 8601 (e.g. 2025-02-25T12:00:00Z)", file=sys.stderr)
            return 1
    else:
        # Target date = calendar day in Eastern Time
        since_et = datetime.combine(target_date, time.min, tzinfo=ET)
        until_et = datetime.combine(target_date, time.max, tzinfo=ET)
        since = since_et.astimezone(timezone.utc)
        until = until_et.astimezone(timezone.utc)

    # Fetch tweets per team via browser scraper (sequential for rate-limit safety)
    teams_list = sorted(list_ids.keys())
    print(f"Teams: {teams_list}", file=sys.stderr)
    for g in games:
        print(f"  {g['away_team']} @ {g['home_team']} (game_id={g['game_id']})", file=sys.stderr)
    headless = args.headless or get_browser_headless()
    user_data_dir = get_browser_user_data_dir()
    max_tweets = get_max_tweets_per_list()
    print(f"Browser profile: {user_data_dir}", file=sys.stderr)

    # Dry run: only first team, no date filter, cap at 15 tweets (faster; verifies scraper works)
    if args.dry_run:
        list_ids_to_scrape = dict(list(list_ids.items())[:1])
        since_for_scrape = None
        until_for_scrape = None
        max_tweets_for_scrape = 15
        print(f"Dry run: scraping first team only ({list(list_ids_to_scrape.keys())[0]}), max 15 tweets", file=sys.stderr)
    else:
        list_ids_to_scrape = list_ids
        since_for_scrape = since
        until_for_scrape = until
        max_tweets_for_scrape = max_tweets

    if args.dry_run:
        tweets_by_team = run_browser_scraper(
            user_data_dir=user_data_dir,
            headless=headless,
            list_ids_by_team=list_ids_to_scrape,
            max_tweets_per_list=max_tweets_for_scrape,
            since=since_for_scrape,
            until=until_for_scrape,
            debug=args.debug,
        )
        for team in list_ids:
            if team not in tweets_by_team:
                tweets_by_team[team] = []
    else:
        plain_outputs: list[str] = []
        futures: list[tuple[dict, Future]] = []

        scraped_dir = get_scraped_dir()
        scraped_dir.mkdir(parents=True, exist_ok=True)

        with ThreadPoolExecutor(max_workers=10) as executor:
            def on_game_ready(game: dict, away_tweets: list, home_tweets: list) -> None:
                away = game["away_team"]
                home = game["home_team"]
                game_id = game.get("game_id")
                if game_id is not None:
                    scraped_path = scraped_dir / f"{game_id}.txt"
                    scraped_path.write_text(
                        _format_game_tweets(away, home, away_tweets, home_tweets),
                        encoding="utf-8",
                    )
                    print(f"Saved tweets to {scraped_path}", file=sys.stderr)
                fut = executor.submit(
                    parse_tweets_for_game_plain, away, home, away_tweets, home_tweets
                )
                futures.append((game, fut))

            run_browser_scraper_pipelined(
                user_data_dir=user_data_dir,
                headless=headless,
                games=games,
                list_ids_by_team=list_ids,
                max_tweets_per_list=max_tweets_for_scrape,
                since=since_for_scrape,
                until=until_for_scrape,
                on_game_ready=on_game_ready,
                debug=args.debug,
            )

            for game, fut in futures:
                plain_outputs.append(fut.result())

    if args.dry_run:
        out = {
            "date": target_date.isoformat(),
            "games": games,
            "tweets_by_team": {t: len(tw) for t, tw in tweets_by_team.items()},
            "dry_run": True,
        }
        json_str = json.dumps(out, indent=2)
        if args.output:
            open(args.output, "w", encoding="utf-8").write(json_str)
        else:
            print(json_str)

        # Write scraped tweet text to .txt for verification
        scraped_path = PROJECT_ROOT / f"dry_run_scraped_{target_date}.txt"
        lines: list[str] = []
        for team, tweets in tweets_by_team.items():
            if not tweets:
                continue
            lines.append(f"=== {team} ({len(tweets)} tweets) ===\n")
            for tweet in tweets:
                lines.append(f"[{tweet.get('created_at', '')}] {tweet.get('author', '')} (id={tweet.get('id', '')})")
                lines.append(tweet.get("text", ""))
                lines.append("")
        if lines:
            scraped_path.write_text("\n".join(lines), encoding="utf-8")
            print(f"Scraped text written to {scraped_path}", file=sys.stderr)
        return 0

    plain_result = "\n\n".join(plain_outputs)
    if args.output:
        Path(args.output).write_text(plain_result, encoding="utf-8")
    else:
        print(plain_result)

    return 0


if __name__ == "__main__":
    sys.exit(main())
