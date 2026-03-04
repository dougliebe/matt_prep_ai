# NHL Lineup Bot

Parses NHL beat writer tweets for lineup information (starting goalie, forward lines, defense pairs, power-play units) and outputs plain-text summaries. Uses browser scraping to fetch tweets from X (Twitter) lists and an AI model to extract lineup details.

---

## Quick Start (Easy Launcher)

For a simpler setup, use the launcher script. It will guide you through setup and provide a menu.

**Mac/Linux:**
```bash
./Run_NHL_Lineup_Bot.sh
```
If you get "permission denied", run `chmod +x Run_NHL_Lineup_Bot.sh` first, then try again.

**Windows:**
Double-click `Run_NHL_Lineup_Bot.bat` or run it from Command Prompt.

The launcher will:
- Create `.env` from template and prompt you to add your OpenAI API key (first run only)
- Create a virtual environment and install dependencies
- Install the Playwright browser if needed
- Offer a menu: Full run, Dry run (X login), LLM only, or Show games

---

## Installation (Manual)

### Prerequisites

- **Python 3.10 or newer** – [Download Python](https://www.python.org/downloads/) if needed. During install, check "Add Python to PATH."
- **Google Chrome** – [Download Chrome](https://www.google.com/chrome/) (needed for X login to work; the built-in Chromium often fails).
- **An X (Twitter) account** – You’ll log in once so the bot can read list pages.
- **An OpenAI API key** – [Create one at platform.openai.com](https://platform.openai.com/api-keys) for the lineup-parsing step.

### Step 1: Get the project

Download or clone this repo and open a terminal in the project folder.

### Step 2: Create a virtual environment (recommended)

```bash
python -m venv venv
```

Then activate it:

- **Windows (Command Prompt):** `venv\Scripts\activate.bat`
- **Windows (PowerShell):** `venv\Scripts\Activate.ps1`
- **Mac/Linux:** `source venv/bin/activate`

You should see `(venv)` at the start of your prompt.

### Step 3: Install dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Install the browser

```bash
playwright install chromium
```

Or, if you prefer Chrome:

```bash
playwright install chrome
```

### Step 5: Configure your API key

1. Copy the example env file: `copy .env.example .env` (Windows) or `cp .env.example .env` (Mac/Linux)
2. Open `.env` in a text editor
3. Replace `your_openai_api_key_here` with your real OpenAI API key
4. Save the file

### Step 6: First-time login to X

Run the bot once with the browser visible so you can log in:

```bash
python -m src.cli 2025-02-26 --dry-run
```

A Chrome window will open. Log in to X if prompted. After you’re logged in, close the window. Future runs will reuse this session.

**If you see "This browser or app may not be secure"** – Use Google Chrome (not Chromium). The scraper will try Chrome first if it’s installed.

---

## How to Run the Script

You always provide a **date** in `YYYY-MM-DD` format. The script fetches games for that date from the NHL API.

### Full run (scrape + LLM)

Scrapes tweets for all games that day, runs the AI to extract lineups, and outputs plain text:

```bash
python -m src.cli 2025-02-26
```

Save to a file:

```bash
python -m src.cli 2025-02-26 -o lineups.txt
```

Tweets are saved to `scraped/{game_id}.txt` so you can re-run the LLM later without scraping again.

---

### Dry run (scrape only, no LLM)

Scrapes tweets for the **first team only** (max 15 tweets) to verify scraping works. No AI step.

```bash
python -m src.cli 2025-02-26 --dry-run
```

Creates `dry_run_scraped_2025-02-26.txt` with the raw tweets.

---

### Dry run LLM (LLM on dry-run file)

Runs the AI on a dry-run scraped file (single team). Useful to test the LLM without a full scrape.

```bash
python -m src.cli 2025-02-26 --dry-run-llm dry_run_scraped_2025-02-26.txt
```

---

### Single-game test (scrape + LLM for one game)

Scrapes both teams for one game, saves to `scraped/`, and runs the LLM. Good for testing a specific matchup.

```bash
python -m src.cli 2025-02-26 --game 2025020930
```

Use `--games-only` (below) to see valid game IDs for a date.

---

### LLM only (no scraping)

Runs the AI on **all** scraped game files for a date. Use this when you already have `scraped/{game_id}.txt` files and only want to re-run the LLM.

```bash
python -m src.cli 2025-02-26 --llm-only
```

With output file:

```bash
python -m src.cli 2025-02-26 --llm-only -o lineups.txt
```

Games without a scraped file are skipped and reported on stderr.

---

### LLM on a single scraped game file

Runs the AI on one scraped game file. No date needed for the scrape step.

```bash
python -m src.cli --game-llm scraped/2025020930.txt
```

---

### List game IDs only

Prints game IDs and matchups for a date. No scraping or LLM.

```bash
python -m src.cli 2025-02-26 --games-only
```

Example output:

```
2025020930	BUF @ FLA
2025020931	VGK @ WSH
2025020932	MIN @ UTA
```

---

## All Command-Line Options

| Option | Description |
|--------|-------------|
| `date` | Required. Date in `YYYY-MM-DD` format. |
| `-o FILE`, `--output FILE` | Write output to a file instead of the terminal. |
| `--dry-run` | Scrape first team only (max 15 tweets), no LLM. |
| `--dry-run-llm FILE` | Run LLM on a dry-run scraped file. |
| `--game GAME_ID` | Test one game: scrape both teams, save, run LLM. |
| `--game-llm FILE` | Run LLM on a single scraped game file. |
| `--llm-only` | Run LLM on all scraped game files for the date. No scraping. |
| `--games-only` | Print game IDs and matchups, then exit. |
| `--since TIMESTAMP` | Only use tweets after this time (ISO 8601, e.g. `2025-02-25T12:00:00Z`). |
| `--headless` | Run the browser in the background (no visible window). |
| `--debug` | Print extra debug info. |

---

## Environment Variables

Create a `.env` file in the project root (copy from `.env.example`):

| Variable | Default | Description |
|----------|---------|--------------|
| `OPENAI_API_KEY` | (required) | Your OpenAI API key. |
| `BROWSER_USER_DATA_DIR` | `./.browser_profile` | Where the browser profile (login session) is stored. |
| `BROWSER_HEADLESS` | `false` | Set to `true` to run the browser in the background. |
| `MAX_TWEETS_PER_LIST` | `40` | Max tweets to scrape per team list. |

---

## Output

The main output is **plain text** with lineup info per game, for example:

```
## Game: BUF @ FLA

### BUF
- Ullmark in net
- Marchand back on L1

### FLA
- Bobrovsky starting
- No lineup information found in tweets.
```

---

## File Layout

| Path | Description |
|------|-------------|
| `Run_NHL_Lineup_Bot.bat` | Windows launcher script. |
| `Run_NHL_Lineup_Bot.sh` | Mac/Linux launcher script. |
| `scraped/{game_id}.txt` | Raw tweets per game (created during full run or `--game`). |
| `dry_run_scraped_{date}.txt` | Raw tweets from `--dry-run` (first team only). |
| `lists_mapped.json` | Maps NHL team abbreviations to X list IDs. |
| `.browser_profile/` | Browser profile; stores your X login. |

---

## Troubleshooting

**"Login required"** – Run once with the browser visible (`--headless` not set) and log in to X.

**"This browser or app may not be secure"** – Install and use Google Chrome. The scraper prefers Chrome for login.

**No tweets returned** – Check that the date has games and that tweets exist from that day. For future dates, there may be no tweets yet.

**"OPENAI_API_KEY not set"** – Create a `.env` file with your OpenAI API key (see `.env.example`).

**Missing list for a team** – Ensure `lists_mapped.json` has a `list_id` for that team’s abbreviation.

**"python" not found** – On Windows, try `py` instead of `python` (e.g. `py -m src.cli 2025-02-26`).

**"permission denied" on Mac/Linux** – Make the launcher executable: `chmod +x Run_NHL_Lineup_Bot.sh`
