"""Tests for nhl_schedule module."""

from datetime import date
from unittest.mock import patch, MagicMock

import pytest

from src.nhl_schedule import (
    NHL_ABBREV_TO_LIST_KEY,
    _abbrev_to_list_key,
    get_games_for_date,
)


def test_nhl_abbrev_mapping():
    """NHL abbreviation mapping covers known differences."""
    assert NHL_ABBREV_TO_LIST_KEY["LAK"] == "LA"
    assert NHL_ABBREV_TO_LIST_KEY["TBL"] == "TB"
    assert NHL_ABBREV_TO_LIST_KEY["SJS"] == "SJ"
    assert NHL_ABBREV_TO_LIST_KEY["NJD"] == "NJ"
    assert NHL_ABBREV_TO_LIST_KEY["ARI"] == "UTA"


def test_abbrev_to_list_key():
    """_abbrev_to_list_key maps known abbrevs and passes through others."""
    assert _abbrev_to_list_key("LAK") == "LA"
    assert _abbrev_to_list_key("BOS") == "BOS"
    assert _abbrev_to_list_key("TOR") == "TOR"


@patch("src.nhl_schedule.NHLClient")
def test_get_games_for_date_mock(mock_client_class):
    """get_games_for_date parses schedule response correctly."""
    mock_client = MagicMock()
    mock_client.schedule.daily_schedule.return_value = {
        "games": [
            {
                "id": 2024020123,
                "startTimeUTC": "2025-02-25T00:00:00Z",
                "awayTeam": {"abbrev": "BOS"},
                "homeTeam": {"abbrev": "MTL"},
            }
        ]
    }
    mock_client_class.return_value = mock_client

    games = get_games_for_date(date(2025, 2, 25))

    assert len(games) == 1
    assert games[0]["game_id"] == 2024020123
    assert games[0]["away_team"] == "BOS"
    assert games[0]["home_team"] == "MTL"
    assert games[0]["game_date"] == "2025-02-25T00:00:00Z"
    mock_client.schedule.daily_schedule.assert_called_once_with(date="2025-02-25")


@patch("src.nhl_schedule.NHLClient")
def test_get_games_for_date_empty(mock_client_class):
    """get_games_for_date returns empty list when no games."""
    mock_client = MagicMock()
    mock_client.schedule.daily_schedule.return_value = {"games": []}
    mock_client_class.return_value = mock_client

    games = get_games_for_date(date(2025, 2, 25))
    assert games == []


@patch("src.nhl_schedule.NHLClient")
def test_get_games_for_date_maps_abbrevs(mock_client_class):
    """get_games_for_date maps LAK->LA, TBL->TB etc."""
    mock_client = MagicMock()
    mock_client.schedule.daily_schedule.return_value = {
        "games": [
            {
                "id": 1,
                "startTimeUTC": "2025-02-25T00:00:00Z",
                "awayTeam": {"abbrev": "LAK"},
                "homeTeam": {"abbrev": "TBL"},
            }
        ]
    }
    mock_client_class.return_value = mock_client

    games = get_games_for_date(date(2025, 2, 25))

    assert games[0]["away_team"] == "LA"
    assert games[0]["home_team"] == "TB"


def test_get_games_for_date_real_api():
    """Integration test: actually call NHL API and verify response shape."""
    games = get_games_for_date(date(2025, 2, 25))
    # May be 0 or more games depending on schedule
    for g in games:
        assert "game_id" in g
        assert "away_team" in g
        assert "home_team" in g
        assert "game_date" in g
        assert isinstance(g["away_team"], str)
        assert isinstance(g["home_team"], str)
