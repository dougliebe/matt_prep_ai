"""CLI entry point for NHL Lineup Bot."""

import argparse
import json
import sys
import time
from datetime import date, datetime, timezone, timedelta

from src.config import load_env, load_lists_mapped, get_list_id_for_team
from src.nhl_schedule import get_games_for_date
from src.twitter_client import fetch_list_tweets
from src.llm_parser import parse_tweets_for_team
from src.lineup_aggregator import build_output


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
        "--since",
        type=str,
        default=None,
        help="Only consider tweets after this timestamp (ISO 8601, e.g. 2025-02-25T12:00:00Z) for incremental updates",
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

    # 24h window: tweets from 24h before earliest game (or --since if provided)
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
        since = earliest_game - timedelta(hours=24)

    # Fetch tweets per team
    teams_list = sorted(list_ids.keys())
    print(f"Teams: {teams_list}", file=sys.stderr)
    for g in games:
        print(f"  {g['away_team']} @ {g['home_team']} (game_id={g['game_id']})", file=sys.stderr)
    tweets_by_team: dict[str, list] = {}
    for i, (team, list_id) in enumerate(list_ids.items()):
        if i > 0:
            time.sleep(1.5)  # Throttle to avoid 429 rate limit
        tweets_by_team[team] = fetch_list_tweets(list_id, since=since)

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
