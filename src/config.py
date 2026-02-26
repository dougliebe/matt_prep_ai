"""Configuration loader - env vars, lists_mapped.json."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

# Project root (directory containing lists_mapped.json)
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def get_browser_user_data_dir() -> Path:
    """Path for persistent browser profile (login persists across runs)."""
    path = os.environ.get("BROWSER_USER_DATA_DIR")
    if path:
        return Path(path).expanduser().resolve()
    return (PROJECT_ROOT / ".browser_profile").resolve()


def get_browser_headless() -> bool:
    """Whether to run browser in headless mode. Default False."""
    val = os.environ.get("BROWSER_HEADLESS", "false").lower()
    return val in ("true", "1", "yes")


def get_max_tweets_per_list() -> int:
    """Max tweets to scrape per list. Default 40."""
    val = os.environ.get("MAX_TWEETS_PER_LIST", "40")
    try:
        return max(1, int(val))
    except ValueError:
        return 40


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


def get_scraped_dir() -> Path:
    """Directory for scraped game tweets (scraped/{game_id}.txt)."""
    return (PROJECT_ROOT / "scraped").resolve()


def get_list_id_for_team(lists: dict[str, dict[str, str]], team: str) -> str | None:
    """Get Twitter list ID for a team abbreviation, or None if not found."""
    entry = lists.get(team)
    return entry.get("list_id") if entry else None
