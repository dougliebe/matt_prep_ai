"""Tests for llm_parser module."""

from unittest.mock import patch, MagicMock

import pytest

from src.llm_parser import (
    _load_prompt,
    _build_tweet_block,
    parse_tweets_for_team,
)


def test_load_prompt():
    """_load_prompt returns non-empty string."""
    prompt = _load_prompt()
    assert isinstance(prompt, str)
    assert len(prompt) > 0
    assert "lineup" in prompt.lower() or "NHL" in prompt


def test_build_tweet_block_text_only():
    """_build_tweet_block with text-only tweet."""
    tweet = {
        "created_at": "2025-02-25T14:22:00Z",
        "author": "@BruinsBeat",
        "text": "Ullmark in net tonight.",
        "media": [],
    }
    text, images = _build_tweet_block(tweet)
    assert "2025-02-25T14:22:00Z" in text
    assert "@BruinsBeat" in text
    assert "Ullmark in net tonight" in text
    assert images == []


def test_build_tweet_block_with_alt_text():
    """_build_tweet_block uses alt text instead of image."""
    tweet = {
        "created_at": "2025-02-25T14:22:00Z",
        "author": "@BruinsBeat",
        "text": "Lineup card",
        "media": [
            {
                "type": "photo",
                "url": "https://example.com/img.jpg",
                "alt_text": "L1: Marchand-Bergeron-Pastrnak",
            }
        ],
    }
    text, images = _build_tweet_block(tweet)
    assert "[Image alt text]: L1: Marchand-Bergeron-Pastrnak" in text
    assert images == []  # No image when alt text present


def test_parse_tweets_for_team_empty():
    """parse_tweets_for_team with no tweets returns empty structure."""
    result = parse_tweets_for_team("BOS", [])
    assert result["starting_goalie"] is None
    assert result["forward_lines"] is None
    assert result["defense_pairs"] is None
    assert result["pp_units"] is None


@patch("src.llm_parser.OpenAI")
def test_parse_tweets_for_team_mock_openai(mock_openai_class):
    """parse_tweets_for_team calls OpenAI and returns parsed JSON."""
    mock_response = MagicMock()
    mock_response.choices = [
        MagicMock(
            message=MagicMock(
                content='{"starting_goalie":{"name":"Linus Ullmark","source_tweet_id":"1"},"forward_lines":null,"defense_pairs":null,"pp_units":null}'
            )
        )
    ]

    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = mock_response
    mock_openai_class.return_value = mock_client

    with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}):
        result = parse_tweets_for_team(
            "BOS",
            [
                {
                    "id": "1",
                    "text": "Ullmark in net",
                    "created_at": "2025-02-25T14:00:00Z",
                    "author": "@BruinsBeat",
                    "media": [],
                }
            ],
        )

    assert result["starting_goalie"]["name"] == "Linus Ullmark"
    assert result["starting_goalie"]["source_tweet_id"] == "1"
    assert result["forward_lines"] is None


def test_parse_tweets_for_team_no_api_key():
    """parse_tweets_for_team raises when OPENAI_API_KEY not set."""
    import os
    saved = os.environ.pop("OPENAI_API_KEY", None)
    try:
        with pytest.raises(ValueError, match="OPENAI_API_KEY"):
            parse_tweets_for_team(
                "BOS",
                [{"text": "x", "created_at": "", "author": "@x", "media": []}],
            )
    finally:
        if saved is not None:
            os.environ["OPENAI_API_KEY"] = saved
