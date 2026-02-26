"""Configuration loader - env vars, lists_mapped.json."""

import json
from pathlib import Path

from dotenv import load_dotenv

# Project root (directory containing lists_mapped.json)
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_env() -> None:
    """Load .env from project root."""
    load_dotenv(PROJECT_ROOT / ".env")


def load_lists_mapped() -> dict[str, dict[str, str]]:
    """
    Load lists_mapped.json: team abbreviation -> {list_id, list_name}.
    Returns e.g. {"BOS": {"list_id": "...", "list_name": "BOS"}, ...}
    """
    path = PROJECT_ROOT / "lists_mapped.json"
    if not path.exists():
        raise FileNotFoundError(f"lists_mapped.json not found at {path}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def get_list_id_for_team(lists: dict[str, dict[str, str]], team: str) -> str | None:
    """Get Twitter list ID for a team abbreviation, or None if not found."""
    entry = lists.get(team)
    return entry.get("list_id") if entry else None
