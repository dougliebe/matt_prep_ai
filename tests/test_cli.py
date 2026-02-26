"""Tests for CLI module."""

import argparse
from unittest.mock import patch

import pytest

from src.cli import parse_date, main


def test_parse_date_valid():
    """parse_date accepts YYYY-MM-DD."""
    assert parse_date("2025-02-25").year == 2025
    assert parse_date("2025-02-25").month == 2
    assert parse_date("2025-02-25").day == 25


def test_parse_date_invalid():
    """parse_date raises ArgumentTypeError for invalid format."""
    with pytest.raises(argparse.ArgumentTypeError):
        parse_date("02-25-2025")
    with pytest.raises(argparse.ArgumentTypeError):
        parse_date("invalid")


def test_cli_no_games():
    """CLI with date that has no games returns empty games."""
    with patch("src.cli.load_env"):
        with patch("src.cli.load_lists_mapped", return_value={}):
            with patch("src.cli.get_games_for_date", return_value=[]):
                with patch("sys.argv", ["cli", "2025-08-15"]):
                    exit_code = main()
    assert exit_code == 0


def test_cli_help():
    """CLI --help exits 0."""
    with patch("sys.argv", ["cli", "--help"]):
        with pytest.raises(SystemExit) as exc:
            main()
    assert exc.value.code == 0
