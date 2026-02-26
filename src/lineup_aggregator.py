"""Merge per-team parsed lineup data into game-centric output schema."""

from datetime import datetime, timezone
from typing import Any


def build_output(
    date_str: str,
    games: list[dict[str, Any]],
    lineups_by_team: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """
    Build final output JSON from games and per-team lineup data.
    games: from nhl_schedule.get_games_for_date
    lineups_by_team: {team: parsed_lineup} from llm_parser
    """
    return {
        "date": date_str,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "games": [
            {
                "game_id": g.get("game_id"),
                "away_team": g.get("away_team"),
                "home_team": g.get("home_team"),
                "lineups": {
                    g["away_team"]: lineups_by_team.get(
                        g["away_team"],
                        {
                            "starting_goalie": None,
                            "forward_lines": None,
                            "defense_pairs": None,
                            "pp_units": None,
                        },
                    ),
                    g["home_team"]: lineups_by_team.get(
                        g["home_team"],
                        {
                            "starting_goalie": None,
                            "forward_lines": None,
                            "defense_pairs": None,
                            "pp_units": None,
                        },
                    ),
                },
            }
            for g in games
        ],
    }
