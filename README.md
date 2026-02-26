# NHL Lineup Bot

Parses NHL beat writer tweets for lineup information (starting goalie, forward lines, defense pairs, PP units) and outputs standardized JSON with sources and timestamps.

## Setup

1. Copy `.env.example` to `.env` and fill in your API keys.
2. Install dependencies: `pip install -r requirements.txt`
3. Install Playwright browser: `playwright install chromium` (or `playwright install chrome`)
4. Ensure `lists_mapped.json` is populated with Twitter list IDs for each NHL team.
5. **First run (login):** Run once with `headless=False` (default). A browser will open; log in to X in that window. Close it; future runs reuse your session.
   - **If you see "This browser or app may not be secure"** – Install [Google Chrome](https://www.google.com/chrome/) and try again. The scraper uses Chrome (not Chromium) so login works.

## Usage

```bash
python -m src.cli 2025-02-25
```

Options:
- `--output FILE`, `-o` - Write JSON output to file (default: stdout)
- `--dry-run` - Fetch tweets only, skip LLM (first team, max 15 tweets). Writes `dry_run_scraped_{date}.txt`.
- `--dry-run-llm FILE` - Run LLM on scraped .txt file from `--dry-run` (no scraping)
- `--since TIMESTAMP` - Only consider tweets after this time (ISO 8601) for incremental updates
- `--headless` - Run browser in headless mode (no visible window)

Env: `BROWSER_USER_DATA_DIR` (default: `./.browser_profile`), `BROWSER_HEADLESS` (default: false), `MAX_TWEETS_PER_LIST` (default: 40)

## Output

JSON with lineup info per game, including `source_tweet_id`, `source_author`, and `timestamp` for each extracted field.

## Revisit Logic (Timestamp-Based)

Use timestamps to decide when to re-run or update:

1. **`generated_at`** - When the output was produced. If you run again later, compare with previous `generated_at` to see how stale the data is.

2. **Per-field `timestamp`** - Each extracted field (e.g. `starting_goalie`, `forward_lines`) includes a `timestamp` from the source tweet. Prefer the most recent when merging with other data.

3. **`conflicting: true`** - When set, multiple tweets contradicted each other. Consider re-running later or manually verifying.

4. **Incremental updates** - Use `--since 2025-02-25T14:00:00Z` to fetch only tweets after a given time. Useful when re-running to pick up new confirmations without re-processing older tweets.
