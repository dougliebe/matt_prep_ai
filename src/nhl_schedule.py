"""NHL Schedule API client - fetches games for a given date via nhl-api-py."""

from datetime import date
from typing import Any

from nhlpy import NHLClient

# Map NHL API abbreviations to lists_mapped.json keys
NHL_ABBREV_TO_LIST_KEY = {
    "LAK": "LA",
    "TBL": "TB",
    "SJS": "SJ",
    "NJD": "NJ",
    "ARI": "UTA",  # Arizona relocated to Utah
}


def _abbrev_to_list_key(abbrev: str) -> str:
    """Convert NHL abbrev to lists_mapped key."""
    return NHL_ABBREV_TO_LIST_KEY.get(abbrev, abbrev)


def get_games_for_date(target_date: date) -> list[dict[str, Any]]:
    """
    Fetch NHL games for the given date.
    Returns list of dicts with: game_id, away_team, home_team, game_date.
    Team abbreviations use lists_mapped.json keys (e.g. LA, TB, SJ, NJ).
    """
    date_str = target_date.strftime("%Y-%m-%d")
    client = NHLClient(timeout=30)
    data = client.schedule.daily_schedule(date=date_str)

    games: list[dict[str, Any]] = []
    for game in data.get("games", []):
        away_abbrev = game.get("awayTeam", {}).get("abbrev")
        home_abbrev = game.get("homeTeam", {}).get("abbrev")
        if away_abbrev and home_abbrev:
            games.append(
                {
                    "game_id": game.get("id"),
                    "away_team": _abbrev_to_list_key(away_abbrev),
                    "home_team": _abbrev_to_list_key(home_abbrev),
                    "game_date": game.get("startTimeUTC"),
                }
            )

    return games
