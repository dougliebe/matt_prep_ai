#!/usr/bin/env bash
# NHL Lineup Bot - Easy Launcher (Mac/Linux)

cd "$(dirname "$0")"

# Find Python (python3 on Mac/Linux, fallback to python)
PYTHON=
if command -v python3 &>/dev/null; then
    PYTHON=$(command -v python3)
elif command -v python &>/dev/null; then
    PYTHON=$(command -v python)
fi

if [[ -z "$PYTHON" ]]; then
    echo
    echo "ERROR: Python not found. Please install Python 3.10+ from https://www.python.org/downloads/"
    echo "On Mac, you can also run: brew install python3"
    echo
    exit 1
fi

echo
echo "========================================"
echo "  NHL Lineup Bot - Easy Launcher"
echo "========================================"
echo
echo "Using Python: $PYTHON"
echo

# Create .env from .env.example if missing
if [[ ! -f .env ]]; then
    if [[ -f .env.example ]]; then
        echo "First-time setup: Creating .env from template..."
        cp .env.example .env
        echo
        echo "IMPORTANT: Open .env and add your OpenAI API key."
        echo "Get a key at https://platform.openai.com/api-keys"
        echo
        read -p "Open .env in your default editor now? (Y/n): " OPEN_NOW
        if [[ "$OPEN_NOW" != "n" && "$OPEN_NOW" != "N" ]]; then
            "${EDITOR:-nano}" .env
        fi
        echo
        echo "After saving your API key, run this launcher again."
        exit 0
    else
        echo "ERROR: .env.example not found. Cannot create .env."
        exit 1
    fi
fi

# Create venv if missing
if [[ ! -f venv/bin/activate ]]; then
    echo "Creating virtual environment..."
    "$PYTHON" -m venv venv
    echo
fi

# Activate venv
source venv/bin/activate

# Install/upgrade dependencies
echo "Checking dependencies..."
pip install -q -r requirements.txt

# Install Playwright browser if needed
if ! python -c "from playwright.sync_api import sync_playwright; sync_playwright().start().chromium.launch()" 2>/dev/null; then
    echo "Installing Playwright browser (Chromium)..."
    playwright install chromium
fi
echo

menu() {
    echo
    echo "What would you like to do?"
    echo "  1) Full run (scrape + get lineups) - enter a date"
    echo "  2) Dry run (first-time X login test)"
    echo "  3) LLM only (re-run AI on already scraped data)"
    echo "  4) Show games for a date (no scrape/LLM)"
    echo "  5) Exit"
    echo
    read -p "Enter 1-5: " CHOICE

    case "$CHOICE" in
        1) full_run ;;
        2) dry_run ;;
        3) llm_only ;;
        4) games_only ;;
        5) echo "Goodbye!"; exit 0 ;;
        *) echo "Invalid choice. Try again."; menu ;;
    esac
}

get_today() {
    date +%Y-%m-%d
}

full_run() {
    echo
    read -p "Enter date (YYYY-MM-DD) or press Enter for today: " GAMEDATE
    [[ -z "$GAMEDATE" ]] && GAMEDATE=$(get_today)
    echo
    echo "Running full scrape + lineup extraction for $GAMEDATE..."
    echo "A Chrome window will open. Log in to X if prompted."
    echo
    python -m src.cli "$GAMEDATE"
    echo
    read -p "Press Enter to continue..."
    menu
}

dry_run() {
    echo
    read -p "Enter date for dry run (YYYY-MM-DD) or press Enter for today: " GAMEDATE
    [[ -z "$GAMEDATE" ]] && GAMEDATE=$(get_today)
    echo
    echo "Running dry run - Chrome will open. Log in to X if this is your first time."
    echo
    python -m src.cli "$GAMEDATE" --dry-run
    echo
    read -p "Press Enter to continue..."
    menu
}

llm_only() {
    echo
    read -p "Enter date (YYYY-MM-DD): " GAMEDATE
    if [[ -z "$GAMEDATE" ]]; then
        echo "Date required."
        menu
        return
    fi
    echo
    echo "Re-running LLM on scraped files..."
    python -m src.cli "$GAMEDATE" --llm-only
    echo
    read -p "Press Enter to continue..."
    menu
}

games_only() {
    echo
    read -p "Enter date (YYYY-MM-DD) or press Enter for today: " GAMEDATE
    [[ -z "$GAMEDATE" ]] && GAMEDATE=$(get_today)
    echo
    python -m src.cli "$GAMEDATE" --games-only
    echo
    read -p "Press Enter to continue..."
    menu
}

menu
