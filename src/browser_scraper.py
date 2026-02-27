"""Browser-based Twitter list scraper - fetches tweets from X list pages via Playwright."""

import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright

# DOM selectors (X changes these periodically; centralize for easy updates)
# Try article first, then div - X has used both
TWEET_CONTAINER_SELECTORS = [
    "article[data-testid='tweet']",
    "div[data-testid='tweet']",
]
SELECTORS = {
    "tweet_text": "[data-testid='tweetText']",
    "user_name": "[data-testid='User-Name']",
    "time": "time[datetime]",
    "status_link": "a[href*='/status/']",
    "tweet_photo": "[data-testid='tweetPhoto']",
}

LIST_URL_TEMPLATE = "https://x.com/i/lists/{list_id}"

# Delay between lists (seconds) for rate-limit safety
DELAY_BETWEEN_LISTS = 4

# Max scroll attempts when loading more tweets
MAX_SCROLL_ATTEMPTS = 50

# Safety cap: stop if we collect this many (time cutoff is primary stop)
MAX_TWEETS_SAFETY_CAP = 500


def run_browser_scraper(
    user_data_dir: Path,
    headless: bool,
    list_ids_by_team: dict[str, str],
    max_tweets_per_list: int,
    since: datetime | None = None,
    until: datetime | None = None,
    delay_between_lists: float = DELAY_BETWEEN_LISTS,
    debug: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """
    Launch browser, scrape tweets for each team sequentially, then close.
    Returns {team: [tweets]}.
    """
    # Use system Chrome/Edge (not Chromium) + stealth args so X/Google login works.
    # "This browser or app may not be secure" = automation detected; real browsers pass.
    with sync_playwright() as p:
        for channel in ("chrome", "msedge", None):
            try:
                kwargs = dict(
                    user_data_dir=str(user_data_dir),
                    headless=headless,
                    args=["--disable-blink-features=AutomationControlled"],
                )
                if channel:
                    kwargs["channel"] = channel
                context = p.chromium.launch_persistent_context(**kwargs)
                break
            except Exception:
                if channel is None:
                    raise
                continue
        try:
            return fetch_tweets_for_teams(
                context,
                list_ids_by_team,
                max_tweets_per_list,
                since=since,
                until=until,
                delay_between_lists=delay_between_lists,
                debug=debug,
            )
        finally:
            context.close()


def _extract_tweet_from_article(page: Page, article_selector: str, index: int) -> dict[str, Any] | None:
    """Parse one tweet article into {id, text, created_at, author, media}."""
    try:
        article = page.locator(article_selector).nth(index)
        if article.count() == 0:
            return None

        # Tweet ID from status link (or from any link with /status/)
        tweet_id: str | None = None
        link = article.locator(SELECTORS["status_link"]).first
        if link.count():
            href = link.get_attribute("href") or ""
            match = re.search(r"/status/(\d+)", href)
            if match:
                tweet_id = match.group(1)

        # Text (X may use tweetText or wrap in div[lang])
        text = ""
        text_el = article.locator(SELECTORS["tweet_text"]).first
        if text_el.count():
            text = text_el.inner_text()
        if not text.strip():
            lang_div = article.locator("div[lang]").first
            if lang_div.count():
                text = lang_div.inner_text()

        # Author (display name or @handle from User-Name)
        author = "unknown"
        user_el = article.locator(SELECTORS["user_name"]).first
        if user_el.count():
            # User-Name typically contains display name and @handle
            author_text = user_el.inner_text()
            # Try to extract @handle
            handle_match = re.search(r"@\w+", author_text)
            author = handle_match.group(0) if handle_match else author_text.split("\n")[0].strip()

        # Timestamp
        created_at = ""
        time_el = article.locator(SELECTORS["time"]).first
        if time_el.count():
            dt_attr = time_el.get_attribute("datetime")
            if dt_attr:
                created_at = dt_attr

        # Media (images)
        media: list[dict[str, Any]] = []
        imgs = article.locator("img[src*='twimg.com']")
        for i in range(imgs.count()):
            img = imgs.nth(i)
            src = img.get_attribute("src")
            alt = img.get_attribute("alt") or ""
            if src and "profile_images" not in src and "emoji" not in src:
                media.append(
                    {
                        "url": src,
                        "alt_text": alt,
                        "type": "photo",
                    }
                )

        # Accept tweet if we have at least text or id (X may change inner structure)
        if not text.strip() and not tweet_id:
            return None

        return {
            "id": tweet_id,
            "text": text.strip(),
            "created_at": created_at,
            "author": author,
            "media": media,
        }
    except Exception as e:
        print(f"Warning: failed to extract tweet: {e}", file=sys.stderr)
        return None


def _is_login_wall(page: Page) -> bool:
    """Check if page shows login/sign-in wall."""
    try:
        sign_in = page.get_by_role("link", name=re.compile(r"Sign in|Log in", re.I))
        return sign_in.count() > 0
    except Exception:
        return False


def scrape_list_tweets(
    page: Page,
    list_id: str,
    max_tweets: int,
    since: datetime | None = None,
    until: datetime | None = None,
    list_label: str | None = None,
    debug: bool = False,
) -> list[dict[str, Any]]:
    """
    Scrape tweets from an X list page.
    Returns list of dicts with: id, text, created_at, author, media.
    Includes retweets.
    """
    url = LIST_URL_TEMPLATE.format(list_id=list_id)
    page.goto(url, wait_until="domcontentloaded", timeout=60000)

    # Wait for tweets or login wall
    page.wait_for_timeout(5000)  # Let React render and first tweets populate
    tweet_selector = None
    for sel in TWEET_CONTAINER_SELECTORS:
        try:
            page.wait_for_selector(sel, timeout=15000)
            if page.locator(sel).count() > 0:
                tweet_selector = sel
                break
        except Exception:
            continue

    if _is_login_wall(page):
        raise RuntimeError(
            "Login required. Log in to X in the browser profile, then re-run. "
            "Run once with headless=False to complete login."
        )

    if not tweet_selector:
        if debug:
            print(f"Debug: no tweet container found (tried {TWEET_CONTAINER_SELECTORS})", file=sys.stderr)
        return []

    if debug:
        print(f"Debug: using selector {tweet_selector}, found {page.locator(tweet_selector).count()} articles", file=sys.stderr)

    prefix = f"  [{list_label}] " if list_label else "  "
    if since:
        print(f"{prefix}Date window: {since.isoformat()} - {until.isoformat() if until else 'now'}", file=sys.stderr)

    seen_ids: set[str] = set()
    all_tweets: list[dict[str, Any]] = []
    scroll_attempts = 0
    hit_cutoff = False  # Stop when we see a tweet older than since

    # When since is None (e.g. dry run), use max_tweets as cap; else use time cutoff
    cap = max_tweets if since is None else MAX_TWEETS_SAFETY_CAP

    while scroll_attempts < MAX_SCROLL_ATTEMPTS and len(all_tweets) < cap:
        articles = page.locator(tweet_selector)
        count = articles.count()

        for i in range(count):
            if len(all_tweets) >= cap:
                break
            tweet = _extract_tweet_from_article(page, tweet_selector, i)
            if not tweet:
                continue
            tid = tweet.get("id") or ""
            if tid and tid in seen_ids:
                continue
            if tid:
                seen_ids.add(tid)

            # Time filter: include only if since <= tweet <= until (both UTC).
            # Stop scrolling when we hit a tweet older than since.
            if since and tweet.get("created_at"):
                try:
                    dt_str = tweet["created_at"]
                    if "T" in dt_str:
                        dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        if dt < since:
                            print(f"{prefix}{dt_str} cutoff (older than window)", file=sys.stderr)
                            hit_cutoff = True
                            break
                        if until and dt > until:
                            print(f"{prefix}{dt_str} skipped (too new)", file=sys.stderr)
                            continue  # Skip tweet (too new, e.g. next day Eastern)
                        print(f"{prefix}{dt_str} included", file=sys.stderr)
                except (ValueError, TypeError):
                    pass

            all_tweets.append(tweet)

        if hit_cutoff:
            break

        if len(all_tweets) >= cap:
            break

        # Scroll to load more
        page.evaluate("window.scrollBy(0, window.innerHeight)")
        page.wait_for_timeout(800)
        scroll_attempts += 1

        # Check if we got new content
        new_count = page.locator(tweet_selector).count()
        if new_count <= count:
            scroll_attempts += 3  # Allow a few more tries for slow load

    if debug and not all_tweets and page.locator(tweet_selector).count() > 0:
        print("Debug: found articles but extracted 0 tweets (inner selectors may need update)", file=sys.stderr)

    return all_tweets[:cap] if since is None else all_tweets


def fetch_tweets_for_teams(
    context: Any,  # BrowserContext from launch_browser
    list_ids_by_team: dict[str, str],
    max_tweets_per_list: int,
    since: datetime | None = None,
    until: datetime | None = None,
    delay_between_lists: float = DELAY_BETWEEN_LISTS,
    debug: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """
    Fetch tweets for each team sequentially.
    Returns {team: [tweets]}.
    """
    result: dict[str, list[dict[str, Any]]] = {}
    page = context.new_page()

    try:
        for i, (team, list_id) in enumerate(list_ids_by_team.items()):
            if i > 0:
                page.wait_for_timeout(int(delay_between_lists * 1000))
            try:
                print(f"Scraping {team}...", file=sys.stderr)
                result[team] = scrape_list_tweets(
                    page, list_id, max_tweets_per_list, since=since, until=until, list_label=team, debug=debug
                )
            except Exception as e:
                print(f"Warning: failed to scrape list for {team}: {e}", file=sys.stderr)
                result[team] = []
    finally:
        page.close()

    return result


def fetch_tweets_for_games_pipelined(
    context: Any,
    games: list[dict[str, Any]],
    list_ids_by_team: dict[str, str],
    max_tweets_per_list: int,
    since: datetime | None = None,
    until: datetime | None = None,
    on_game_ready: Any = None,
    delay_between_lists: float = DELAY_BETWEEN_LISTS,
    debug: bool = False,
) -> None:
    """
    Iterate games, scrape away and home lists (cache per team), call
    on_game_ready(game, away_tweets, home_tweets) after each game.
    """
    if not on_game_ready:
        return
    tweets_cache: dict[str, list[dict[str, Any]]] = {}
    page = context.new_page()
    scrapes_done = 0
    try:
        for game in games:
            away = game.get("away_team", "")
            home = game.get("home_team", "")
            if not away or not home:
                continue
            if away not in tweets_cache:
                if scrapes_done > 0:
                    page.wait_for_timeout(int(delay_between_lists * 1000))
                list_id = list_ids_by_team.get(away)
                if list_id:
                    try:
                        print(f"Scraping {away}...", file=sys.stderr)
                        tweets_cache[away] = scrape_list_tweets(
                            page, list_id, max_tweets_per_list, since=since, until=until, list_label=away, debug=debug
                        )
                    except Exception as e:
                        print(f"Warning: failed to scrape list for {away}: {e}", file=sys.stderr)
                        tweets_cache[away] = []
                else:
                    tweets_cache[away] = []
                scrapes_done += 1
            if home not in tweets_cache:
                if scrapes_done > 0:
                    page.wait_for_timeout(int(delay_between_lists * 1000))
                list_id = list_ids_by_team.get(home)
                if list_id:
                    try:
                        print(f"Scraping {home}...", file=sys.stderr)
                        tweets_cache[home] = scrape_list_tweets(
                            page, list_id, max_tweets_per_list, since=since, until=until, list_label=home, debug=debug
                        )
                    except Exception as e:
                        print(f"Warning: failed to scrape list for {home}: {e}", file=sys.stderr)
                        tweets_cache[home] = []
                else:
                    tweets_cache[home] = []
                scrapes_done += 1
            on_game_ready(game, tweets_cache[away], tweets_cache[home])
    finally:
        page.close()


def run_browser_scraper_pipelined(
    user_data_dir: Path,
    headless: bool,
    games: list[dict[str, Any]],
    list_ids_by_team: dict[str, str],
    max_tweets_per_list: int,
    since: datetime | None = None,
    until: datetime | None = None,
    on_game_ready: Any = None,
    delay_between_lists: float = DELAY_BETWEEN_LISTS,
    debug: bool = False,
) -> None:
    """
    Launch browser, run fetch_tweets_for_games_pipelined with on_game_ready callback.
    """
    with sync_playwright() as p:
        for channel in ("chrome", "msedge", None):
            try:
                kwargs = dict(
                    user_data_dir=str(user_data_dir),
                    headless=headless,
                    args=["--disable-blink-features=AutomationControlled"],
                )
                if channel:
                    kwargs["channel"] = channel
                context = p.chromium.launch_persistent_context(**kwargs)
                break
            except Exception:
                if channel is None:
                    raise
                continue
        try:
            fetch_tweets_for_games_pipelined(
                context,
                games,
                list_ids_by_team,
                max_tweets_per_list,
                since=since,
                until=until,
                on_game_ready=on_game_ready,
                delay_between_lists=delay_between_lists,
                debug=debug,
            )
        finally:
            context.close()
