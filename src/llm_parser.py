"""LLM-based tweet parser - extracts lineup info using OpenAI vision model."""

import base64
import json
import os
from pathlib import Path
from typing import Any

import httpx
from openai import OpenAI

from src.config import PROJECT_ROOT

PROMPT_PATH = PROJECT_ROOT / "prompts" / "lineup_extraction.txt"
PROMPT_PLAIN_PATH = PROJECT_ROOT / "prompts" / "lineup_extraction_plain.txt"
MODEL = "gpt-4.1-mini"  # vision-capable; fallback to gpt-4o-mini if unavailable


def _load_prompt(path: Path = PROMPT_PATH) -> str:
    """Load prompt file contents."""
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found at {path}")
    return path.read_text(encoding="utf-8")


def _download_image(url: str) -> bytes | None:
    """Download image bytes from URL."""
    try:
        with httpx.Client(timeout=15.0, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            return resp.content
    except Exception:
        return None


def _build_tweet_block(tweet: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """
    Build (text_part, image_parts) for a tweet.
    If media has alt_text, append to text. Else, download image for vision.
    """
    lines: list[str] = []
    images: list[dict[str, Any]] = []

    created = tweet.get("created_at", "")
    author = tweet.get("author", "unknown")
    text = tweet.get("text", "").strip()
    lines.append(f"[{created}] {author}")
    lines.append(text)

    for m in tweet.get("media", []) or []:
        if m.get("type") != "photo":
            continue
        alt = (m.get("alt_text") or "").strip()
        if alt:
            lines.append(f"[Image alt text]: {alt}")
        else:
            url = m.get("url")
            if url:
                img_bytes = _download_image(url)
                if img_bytes:
                    b64 = base64.b64encode(img_bytes).decode("ascii")
                    images.append(
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{b64}"
                            },
                        }
                    )

    return "\n".join(lines), images


def _build_message_content(
    team: str,
    tweets: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build OpenAI message content: prompt + tweet text + images."""
    prompt = _load_prompt()
    parts: list[dict[str, Any]] = [
        {"type": "text", "text": f"{prompt}\n\n---\nTWEETS (team: {team}, most recent first):\n---\n"}
    ]

    for tweet in tweets:
        text_block, img_blocks = _build_tweet_block(tweet)
        parts.append({"type": "text", "text": f"\n{text_block}\n"})
        parts.extend(img_blocks)

    parts.append(
        {
            "type": "text",
            "text": "\n---\nExtract lineup information from the above tweets. Return valid JSON only.",
        }
    )
    return parts


def _build_message_content_plain(
    team: str,
    tweets: list[dict[str, Any]],
    games: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build OpenAI message content for plain-text output."""
    prompt = _load_prompt(PROMPT_PLAIN_PATH)
    games_desc = "\n".join(
        f"- {g['away_team']} @ {g['home_team']}" for g in games
    )
    parts: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": f"{prompt}\n\n---\nGAMES TODAY:\n{games_desc}\n\n---\nTWEETS (team: {team}, most recent first):\n---\n",
        }
    ]

    for tweet in tweets:
        text_block, img_blocks = _build_tweet_block(tweet)
        parts.append({"type": "text", "text": f"\n{text_block}\n"})
        parts.extend(img_blocks)

    parts.append(
        {
            "type": "text",
            "text": "\n---\nExtract lineup information from the above tweets. Use the format specified in the prompt.",
        }
    )
    return parts


def parse_tweets_for_team(
    team: str,
    tweets: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Parse tweets and return structured lineup JSON for the team.
    """
    if not tweets:
        return {
            "starting_goalie": None,
            "forward_lines": None,
            "defense_pairs": None,
            "pp_units": None,
        }

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set")

    client = OpenAI(api_key=api_key)
    content = _build_message_content(team, tweets)

    try:
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": content}],
            response_format={"type": "json_object"},
        )
    except Exception as e:
        err_str = str(e).lower()
        if "model" in err_str or "does not exist" in err_str or "invalid" in err_str:
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": content}],
                response_format={"type": "json_object"},
            )
        else:
            raise

    raw = resp.choices[0].message.content
    if not raw:
        return {
            "starting_goalie": None,
            "forward_lines": None,
            "defense_pairs": None,
            "pp_units": None,
        }

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {
            "starting_goalie": None,
            "forward_lines": None,
            "defense_pairs": None,
            "pp_units": None,
        }


def parse_tweets_for_team_plain(
    team: str,
    tweets: list[dict[str, Any]],
    games: list[dict[str, Any]],
) -> str:
    """
    Parse tweets and return plain-text lineup summary.
    Uses lineup_extraction_plain.txt prompt.
    """
    if not tweets:
        return f"No tweets for {team}."

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set")

    client = OpenAI(api_key=api_key)
    content = _build_message_content_plain(team, tweets, games)

    try:
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": content}],
        )
    except Exception as e:
        err_str = str(e).lower()
        if "model" in err_str or "does not exist" in err_str or "invalid" in err_str:
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": content}],
            )
        else:
            raise

    raw = resp.choices[0].message.content
    return raw.strip() if raw else f"No lineup information extracted for {team}."
