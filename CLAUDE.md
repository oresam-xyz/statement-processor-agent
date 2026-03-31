# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Build & Run

```bash
pip install -e .          # Install in editable mode
statement-processor       # Run (loads latest ~/Downloads/statement-*.csv)
statement-processor --file statement.csv  # Load specific file
```

Requires Ollama running locally: `ollama serve` with `ollama pull mistral`.

No tests or linting are configured.

## Architecture

Python CLI tool that categorizes South African bank statements using a local LLM (Ollama/Mistral) and stores everything in SQLite.

### Data Flow

1. **Parse** (`parser.py`) -- loads Standard Bank CSV, detects month start from salary deposit, calculates month progress
2. **Categorize** (`categorizer.py`) -- three-phase pipeline: keyword match → LLM batch (chunks of 40) → DuckDuckGo web search for unknowns. High-confidence results are learned as keywords for future runs
3. **Interactive REPL** (`cli.py` → `agent.py`) -- intent-based routing with two tiers: direct command matching, then LLM classification into ~20 intents

### Intent Routing (agent.py)

All user input flows through `handle_query()`:
- `DIRECT_COMMANDS` dict maps single-word commands (e.g. "budget", "fuel") to intents
- `_infer_category_intent()` catches short queries mentioning a category name (max 4 words)
- `classify_intent()` uses LLM for natural language classification
- `handlers` dict maps intents to lambda functions

To add a new command: add to `INTENTS`, `DIRECT_COMMANDS`, `classify_intent` prompt, `handlers` dict, `show_help()`, and import.

### Conversational Actions

The app supports multi-turn conversations where the LLM can recommend actions that the user then confirms:
- `apply_budget_from_conversation()` extracts budget amounts from chat history as JSON
- `parse_and_apply_asset()` uses LLM to extract asset details from natural language
- Pattern: send conversation history + extraction prompt to LLM → parse JSON response → apply changes

### Key Modules

- **cli.py** -- entry point, REPL loop, statement loading
- **agent.py** -- intent routing, conversational handlers, LLM-powered Q&A
- **commands.py** -- all view/management command implementations
- **db.py** -- SQLite schema (settings, categories, category_keywords, transactions, categorizations, assets), all CRUD helpers
- **ollama_client.py** -- HTTP wrapper for Ollama API, streaming with Rich markdown rendering
- **categorizer.py** -- three-phase categorization pipeline with learning
- **fuel.py** -- SA fuel price fetching (DuckDuckGo) with 7-day cache in settings table
- **context.py** -- `Context` dataclass holding session state (transactions, totals, conversation history)

### Database

SQLite at `./statement_processor.db` with WAL mode. Schema defined in `db.py:SCHEMA` string using `CREATE TABLE IF NOT EXISTS` (no migration system). All CRUD functions take `conn` as first arg and call `conn.commit()` after writes.

### Output Conventions

- All output uses `sys.stdout.write()` with ANSI color codes (not `print()`)
- LLM responses stream through `ollama_client.stream_to_stdout()` using Rich `Live` + `Markdown`
- Colors: red=error, green=success, yellow=warning, cyan=info, gray=subtle, bold=headers
