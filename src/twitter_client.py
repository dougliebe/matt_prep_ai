"""Twitter API v2 client - fetches tweets from list, excludes RTs/quotes, includes media."""

import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from typing import Any

import httpx

# Per https://docs.x.com/x-api/lists/get-list-posts
TWITTER_API_BASE = "https://api.x.com/2"

# Max tweets per list (5 for testing; increase for production)
MAX_TWEETS_PER_LIST = 5


def _get_bearer_token() -> str:
    token = os.environ.get("TWITTER_BEARER_TOKEN")
    if not token:
        raise ValueError("TWITTER_BEARER_TOKEN not set in environment")
    return token


def _is_original_tweet(tweet: dict[str, Any]) -> bool:
    """Exclude retweets and quote tweets."""
    refs = tweet.get("referenced_tweets") or []
    for ref in refs:
        if ref.get("type") in ("retweeted", "quoted"):
            return False
    return True


def _parse_media(
    tweet: dict[str, Any],
    includes: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Extract photo media with url and alt_text. Filter type=photo."""
    media_list: list[dict[str, Any]] = []
    if not includes:
        return media_list
    media_by_key = {m["media_key"]: m for m in includes.get("media", [])}
    for att in tweet.get("attachments", {}).get("media_keys", []) or []:
        m = media_by_key.get(att)
        if not m or m.get("type") != "photo":
            continue
        media_list.append(
            {
                "media_key": m.get("media_key"),
                "url": m.get("url"),
                "alt_text": m.get("alt_text") or "",
                "type": m.get("type"),
            }
        )
    return media_list


def _parse_user(tweet: dict[str, Any], includes: dict[str, Any] | None) -> str:
    """Get author username for tweet."""
    if not includes:
        return "unknown"
    author_id = tweet.get("author_id")
    for u in includes.get("users", []) or []:
        if u.get("id") == author_id:
            return f"@{u.get('username', 'unknown')}"
    return "unknown"


def fetch_list_tweets(
    list_id: str,
    *,
    since: datetime | None = None,
) -> list[dict[str, Any]]:
    """
    Fetch original tweets from a list (no RTs, no quote tweets).
    If since is set, only return tweets created after that time (24h window).
    Returns list of dicts with: id, text, created_at, author, media.
    """
    token = _get_bearer_token()
    headers = {"Authorization": f"Bearer {token}"}

    tweet_fields = "created_at,referenced_tweets,attachments"
    expansions = "attachments.media_keys,author_id"
    media_fields = "url,alt_text,type"

    all_tweets: list[dict[str, Any]] = []
    pagination_token: str | None = None

    with httpx.Client(timeout=30.0) as client:
        for _ in range(8):  # 8 * 100 = 800 max
            params: dict[str, Any] = {
                "tweet.fields": tweet_fields,
                "expansions": expansions,
                "media.fields": media_fields,
                "max_results": min(100, MAX_TWEETS_PER_LIST),
            }
            if pagination_token:
                params["pagination_token"] = pagination_token

            for attempt in range(4):  # 1 initial + 3 retries
                resp = client.get(
                    f"{TWITTER_API_BASE}/lists/{list_id}/tweets",
                    headers=headers,
                    params=params,
                )
                if resp.status_code == 429 and attempt < 3:
                    # Diagnose: X API may use x-rate-limit-* headers
                    remaining = resp.headers.get("x-rate-limit-remaining")
                    reset = resp.headers.get("x-rate-limit-reset")
                    limit = resp.headers.get("x-rate-limit-limit")
                    if any((remaining, reset, limit)):
                        print(
                            f"429 rate limit: remaining={remaining}, limit={limit}, reset={reset}",
                            file=sys.stderr,
                        )
                    else:
                        print(
                            "429 (no rate-limit headers - may be credits/quota or tier limit)",
                            file=sys.stderr,
                        )
                    wait = (2 ** attempt) * 5  # 5, 10, 20 seconds
                    print(f"Waiting {wait}s before retry...", file=sys.stderr)
                    time.sleep(wait)
                    continue
                break
            if resp.status_code != 200:
                try:
                    err_json = resp.json()
                    print("X API error:", json.dumps(err_json, indent=2), file=sys.stderr)
                except Exception:
                    print("X API error:", resp.text[:500], file=sys.stderr)
                resp.raise_for_status()
            data = resp.json()

            includes = data.get("includes", {})
            for tweet in data.get("data", []):
                if not _is_original_tweet(tweet):
                    continue
                created_at = tweet.get("created_at")
                if since and created_at:
                    try:
                        dt = datetime.fromisoformat(
                            created_at.replace("Z", "+00:00")
                        )
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        if dt < since:
                            continue
                    except (ValueError, TypeError):
                        pass

                media = _parse_media(tweet, includes)
                author = _parse_user(tweet, includes)

                all_tweets.append(
                    {
                        "id": tweet.get("id"),
                        "text": tweet.get("text", ""),
                        "created_at": created_at,
                        "author": author,
                        "media": media,
                    }
                )
                if len(all_tweets) >= MAX_TWEETS_PER_LIST:
                    break

            if len(all_tweets) >= MAX_TWEETS_PER_LIST:
                break
            pagination_token = data.get("meta", {}).get("next_token")
            if not pagination_token:
                break

    return all_tweets


def fetch_tweets_for_teams(
    list_ids_by_team: dict[str, str],
    game_date: datetime | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """
    Fetch tweets for each team. game_date used to compute 24h window.
    Returns {team: [tweets]}.
    """
    if game_date is None:
        game_date = datetime.now(timezone.utc)
    since = game_date - timedelta(hours=24)

    result: dict[str, list[dict[str, Any]]] = {}
    for team, list_id in list_ids_by_team.items():
        result[team] = fetch_list_tweets(list_id, since=since)
    return result
