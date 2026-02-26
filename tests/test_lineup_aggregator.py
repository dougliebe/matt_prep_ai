"""Tests for lineup_aggregator module."""

import pytest
from datetime import datetime

from src.lineup_aggregator import build_output


def test_build_output_empty_games():
    """build_output with no games returns minimal structure."""
    result = build_output("2025-02-25", [], {})
    assert result["date"] == "2025-02-25"
    assert "generated_at" in result
    assert result["games"] == []


def test_build_output_single_game():
    """build_output with one game merges lineups correctly."""
    games = [
        {
            "game_id": 2024020123,
            "away_team": "BOS",
            "home_team": "MTL",
            "game_date": "2025-02-25T00:00:00Z",
        }
    ]
    lineups = {
        "BOS": {
            "starting_goalie": {"name": "Linus Ullmark", "source_tweet_id": "1"},
            "forward_lines": None,
            "defense_pairs": None,
            "pp_units": None,
        },
        "MTL": {
            "starting_goalie": None,
            "forward_lines": None,
            "defense_pairs": None,
            "pp_units": None,
        },
    }
    result = build_output("2025-02-25", games, lineups)
    assert result["date"] == "2025-02-25"
    assert len(result["games"]) == 1
    g = result["games"][0]
    assert g["game_id"] == 2024020123
    assert g["away_team"] == "BOS"
    assert g["home_team"] == "MTL"
    assert g["lineups"]["BOS"]["starting_goalie"]["name"] == "Linus Ullmark"
    assert g["lineups"]["MTL"]["starting_goalie"] is None


def test_build_output_missing_team_uses_defaults():
    """build_output uses default empty lineup when team not in lineups."""
    games = [
        {"game_id": 1, "away_team": "BOS", "home_team": "MTL", "game_date": None}
    ]
    lineups = {}  # No lineups provided
    result = build_output("2025-02-25", games, lineups)
    default = {
        "starting_goalie": None,
        "forward_lines": None,
        "defense_pairs": None,
        "pp_units": None,
    }
    assert result["games"][0]["lineups"]["BOS"] == default
    assert result["games"][0]["lineups"]["MTL"] == default
