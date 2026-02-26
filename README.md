# NHL Lineup Bot

Parses NHL beat writer tweets for lineup information (starting goalie, forward lines, defense pairs, PP units) and outputs standardized JSON with sources and timestamps.

## Setup

1. Copy `.env.example` to `.env` and fill in your API keys.
2. Install dependencies: `pip install -r requirements.txt`
3. Ensure `lists_mapped.json` is populated with Twitter list IDs for each NHL team.

## Usage

```bash
python -m src.cli 2025-02-25
```

Options:
- `--output FILE`, `-o` - Write JSON output to file (default: stdout)
- `--dry-run` - Fetch tweets without LLM parsing (for testing)
- `--since TIMESTAMP` - Only consider tweets after this time (ISO 8601) for incremental updates

## Output

JSON with lineup info per game, including `source_tweet_id`, `source_author`, and `timestamp` for each extracted field.

## Revisit Logic (Timestamp-Based)

Use timestamps to decide when to re-run or update:

1. **`generated_at`** - When the output was produced. If you run again later, compare with previous `generated_at` to see how stale the data is.

2. **Per-field `timestamp`** - Each extracted field (e.g. `starting_goalie`, `forward_lines`) includes a `timestamp` from the source tweet. Prefer the most recent when merging with other data.

3. **`conflicting: true`** - When set, multiple tweets contradicted each other. Consider re-running later or manually verifying.

4. **Incremental updates** - Use `--since 2025-02-25T14:00:00Z` to fetch only tweets after a given time. Useful when re-running to pick up new confirmations without re-processing older tweets.
