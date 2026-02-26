"""CLI entry point for NHL Lineup Bot."""

import argparse
import json
import sys
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

from src.config import (
    PROJECT_ROOT,
    load_env,
    load_lists_mapped,
    get_list_id_for_team,
    get_browser_user_data_dir,
    get_browser_headless,
    get_max_tweets_per_list,
)
from src.nhl_schedule import get_games_for_date
from src.browser_scraper import run_browser_scraper
from src.llm_parser import parse_tweets_for_team, parse_tweets_for_team_plain
from src.lineup_aggregator import build_output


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

    # Cutoff: tweets older than this are ignored; stop scrolling when we hit one.
    # If game is >24h away, use last hour only (fallback for future-date testing).
    if args.since:
        try:
            since = datetime.fromisoformat(args.since.replace("Z", "+00:00"))
            if since.tzinfo is None:
                since = since.replace(tzinfo=timezone.utc)
        except ValueError:
            print("Invalid --since format; use ISO 8601 (e.g. 2025-02-25T12:00:00Z)", file=sys.stderr)
            return 1
    else:
        game_times = [
            datetime.fromisoformat(g["game_date"].replace("Z", "+00:00"))
            for g in games
            if g.get("game_date")
        ]
        earliest_game = min(game_times) if game_times else datetime.now(timezone.utc)
        now = datetime.now(timezone.utc)
        if (earliest_game - now).total_seconds() > 24 * 3600:
            since = now - timedelta(hours=1)
        else:
            since = earliest_game - timedelta(hours=24)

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
        max_tweets_for_scrape = 15
        print(f"Dry run: scraping first team only ({list(list_ids_to_scrape.keys())[0]}), max 15 tweets", file=sys.stderr)
    else:
        list_ids_to_scrape = list_ids
        since_for_scrape = since
        max_tweets_for_scrape = max_tweets

    tweets_by_team = run_browser_scraper(
        user_data_dir=user_data_dir,
        headless=headless,
        list_ids_by_team=list_ids_to_scrape,
        max_tweets_per_list=max_tweets_for_scrape,
        since=since_for_scrape,
        debug=args.debug,
    )

    # Dry run: fill in 0 for teams we didn't scrape
    if args.dry_run:
        for team in list_ids:
            if team not in tweets_by_team:
                tweets_by_team[team] = []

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

    # Parse each team's tweets
    lineups_by_team: dict[str, dict] = {}
    for team, tweets in tweets_by_team.items():
        lineups_by_team[team] = parse_tweets_for_team(team, tweets)

    result = build_output(
        target_date.isoformat(),
        games,
        lineups_by_team,
    )

    json_str = json.dumps(result, indent=2)
    if args.output:
        open(args.output, "w", encoding="utf-8").write(json_str)
    else:
        print(json_str)

    return 0


if __name__ == "__main__":
    sys.exit(main())
