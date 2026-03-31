# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Build & Run

```bash
pip install -e .          # Install in editable mode
statement-processor       # Run (loads latest ~/Downloads/statement-*.csv)
statement-processor --file statement.csv  # Load specific file
```

Requires Ollama running locally: `ollama serve` with `ollama pull mistral`.

## Testing

```bash
pip install -e ".[test]"  # Install with test dependencies
pytest                    # Run all tests
pytest tests/test_parser.py  # Run specific test file
pytest -v                 # Verbose output
```

## Architecture

Python CLI tool that categorizes South African bank statements using a local LLM (Ollama/Mistral) and stores everything in SQLite.

### Data Flow

1. **Parse** (`parser.py`) -- loads Standard Bank CSV, detects month start from salary deposit or fixed day, calculates month progress
2. **Categorize** (`categorizer.py`) -- three-phase pipeline: keyword match -> LLM batch -> DuckDuckGo web search for unknowns. High-confidence results are learned as keywords for future runs
3. **Interactive REPL** (`cli.py` -> `agent.py`) -- intent-based routing with two tiers: direct command matching, then LLM classification into ~25 intents

### Intent Routing (agent.py)

All user input flows through `handle_query()` and is classified by the LLM:
- `_infer_category_intent()` catches short queries mentioning a category name (max 4 words)
- `classify_intent()` uses LLM for natural language classification into ~25 intents
- `handlers` dict maps intents to lambda functions
- Special returns `ACTION_RECATEGORIZE` and `ACTION_LOAD` are handled by cli.py

There are no deterministic command shortcuts — all input goes through the LLM to preserve the conversational experience.

To add a new command: add to `INTENTS`, `classify_intent` prompt, `handlers` dict in agent.py, `show_help()`, implement the handler in the appropriate module, and import it.

### Conversational Actions

The app supports multi-turn conversations where the LLM can recommend actions that the user then confirms:
- `apply_budget_from_conversation()` (analysis.py) extracts budget amounts from chat history as JSON
- `parse_and_apply_asset()` (asset_commands.py) uses LLM to extract asset details from natural language
- Pattern: send conversation history + extraction prompt to LLM -> parse JSON response -> apply changes

### Key Modules

- **cli.py** -- entry point, REPL loop, statement loading, categorization orchestration
- **agent.py** -- intent routing, direct command matching, LLM intent classification, help text
- **analysis.py** -- LLM-powered features: Q&A, forecast, comparison, budget extraction
- **reclassify.py** -- transaction reclassification with regex + LLM fallback
- **commands.py** -- viewing commands (transactions, search, category, timeline, summary, etc.)
- **management.py** -- management commands (budget, settings, reset, export, addcategory)
- **asset_commands.py** -- asset CRUD and net worth display
- **categorizer.py** -- three-phase categorization pipeline with learning and retry logic
- **db.py** -- SQLite schema, initialization, all CRUD helpers
- **ollama_client.py** -- HTTP wrapper for Ollama API, streaming with Rich markdown rendering
- **fuel.py** -- SA fuel price fetching (DuckDuckGo) with 7-day cache
- **context.py** -- `Context` dataclass with session state and `rebuild_totals()` helper
- **formatting.py** -- ANSI color constants and output helpers (error, success, warning, etc.)
- **constants.py** -- named constants for magic numbers (batch size, thresholds, limits)
- **llm_utils.py** -- JSON extraction helpers for LLM responses

### Shared Patterns

- **rebuild_totals**: Call `ctx.rebuild_totals()` after any DB change that affects budget summaries
- **JSON extraction**: Use `extract_json_array()` / `extract_json_object()` from `llm_utils.py`
- **Output**: Use constants from `formatting.py` (`BOLD`, `CYAN`, `RED`, etc.) and helpers (`error()`, `success()`, `warning()`)

### Database

SQLite at `./statement_processor.db` with WAL mode. Schema defined in `db.py:SCHEMA` string using `CREATE TABLE IF NOT EXISTS` (no migration system). All CRUD functions take `conn` as first arg and call `conn.commit()` after writes.

### Output Conventions

- All output uses `sys.stdout.write()` with constants from `formatting.py` (not raw ANSI codes)
- LLM responses stream through `ollama_client.stream_to_stdout()` using Rich `Live` + `Markdown`
- Colors: RED=error, GREEN=success, YELLOW=warning, CYAN=info, GRAY=subtle, BOLD=headers
