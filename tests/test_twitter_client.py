"""Tests for twitter_client module."""

import pytest

from src.twitter_client import _is_original_tweet, _parse_media, _parse_user


def test_is_original_tweet_no_refs():
    """Tweet with no referenced_tweets is original."""
    assert _is_original_tweet({"text": "hello"}) is True
    assert _is_original_tweet({"referenced_tweets": []}) is True


def test_is_original_tweet_retweet():
    """Tweet with retweeted ref is not original."""
    assert (
        _is_original_tweet(
            {"referenced_tweets": [{"type": "retweeted", "id": "123"}]}
        )
        is False
    )


def test_is_original_tweet_quoted():
    """Tweet with quoted ref is not original."""
    assert (
        _is_original_tweet(
            {"referenced_tweets": [{"type": "quoted", "id": "123"}]}
        )
        is False
    )


def test_is_original_tweet_replied_to_only():
    """Tweet with only replied_to ref is still original."""
    assert (
        _is_original_tweet(
            {"referenced_tweets": [{"type": "replied_to", "id": "123"}]}
        )
        is True
    )


def test_parse_media_empty():
    """parse_media with no includes returns empty list."""
    assert _parse_media({"attachments": {}}, None) == []
    assert _parse_media({}, {}) == []


def test_parse_media_photo_with_alt():
    """parse_media extracts photo with alt_text."""
    tweet = {"attachments": {"media_keys": ["mk1"]}}
    includes = {
        "media": [
            {
                "media_key": "mk1",
                "type": "photo",
                "url": "https://example.com/img.jpg",
                "alt_text": "Lineup card",
            }
        ]
    }
    result = _parse_media(tweet, includes)
    assert len(result) == 1
    assert result[0]["type"] == "photo"
    assert result[0]["alt_text"] == "Lineup card"
    assert result[0]["url"] == "https://example.com/img.jpg"


def test_parse_media_skips_non_photo():
    """parse_media skips video/gif."""
    tweet = {"attachments": {"media_keys": ["mk1"]}}
    includes = {
        "media": [
            {"media_key": "mk1", "type": "video", "url": "https://x.com/vid"}
        ]
    }
    assert _parse_media(tweet, includes) == []


def test_parse_user_found():
    """parse_user returns @username when author in includes."""
    tweet = {"author_id": "u1"}
    includes = {"users": [{"id": "u1", "username": "BruinsBeat"}]}
    assert _parse_user(tweet, includes) == "@BruinsBeat"


def test_parse_user_not_found():
    """parse_user returns unknown when author not in includes."""
    tweet = {"author_id": "u99"}
    includes = {"users": [{"id": "u1", "username": "BruinsBeat"}]}
    assert _parse_user(tweet, includes) == "unknown"


def test_parse_user_no_includes():
    """parse_user returns unknown when no includes."""
    assert _parse_user({"author_id": "u1"}, None) == "unknown"
