"""Tests for config module."""

import pytest

from src.config import (
    PROJECT_ROOT,
    load_lists_mapped,
    get_list_id_for_team,
)


def test_project_root_exists():
    """PROJECT_ROOT should point to project directory."""
    assert PROJECT_ROOT.exists()
    assert (PROJECT_ROOT / "lists_mapped.json").exists()


def test_load_lists_mapped():
    """load_lists_mapped returns dict with team -> list_id, list_name."""
    lists = load_lists_mapped()
    assert isinstance(lists, dict)
    assert "BOS" in lists
    assert lists["BOS"]["list_id"] == "817915165480026112"
    assert lists["BOS"]["list_name"] == "BOS"
    assert "TOR" in lists
    assert "MTL" in lists


def test_get_list_id_for_team():
    """get_list_id_for_team returns list_id when team exists."""
    lists = load_lists_mapped()
    assert get_list_id_for_team(lists, "BOS") == "817915165480026112"
    assert get_list_id_for_team(lists, "TOR") == "817953592585945088"


def test_get_list_id_for_team_missing():
    """get_list_id_for_team returns None for unknown team."""
    lists = load_lists_mapped()
    assert get_list_id_for_team(lists, "XXX") is None
