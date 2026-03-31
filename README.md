# Statement Processor

Interactive conversational CLI for categorizing and analyzing South African bank statements using a local LLM (Ollama).

## Features

- **Conversational interface** — all input is understood via LLM, no rigid command syntax required
- Automatically loads the most recent `statement-*.csv` from `~/Downloads`
- Categorizes transactions using Ollama (Mistral) with web search fallback
- Learns merchant-to-category mappings over time for faster future runs
- Cross-file and intra-file deduplication prevents double-counting
- Budget tracking with traffic light status (GREEN/ORANGE/RED)
- Conversational budget recommendations — ask for advice, then apply it
- Asset tracking and net worth calculation
- Fuel price calculator with cached SA petrol/diesel prices
- Anomaly detection and habit analysis
- Skippable categorization (press Ctrl+C during startup to skip)
- Configurable month start for multiple/variable income streams
- Reset commands for transactions, assets, or everything
- Settings management from the REPL
- Rich markdown rendering for LLM responses

## Prerequisites

- Python 3.10+
- [Ollama](https://ollama.ai/) running locally with Mistral: `ollama pull mistral`

## Setup

```bash
pip install -e .
```

## Usage

```bash
# Load most recent statement from ~/Downloads
statement-processor

# Load a specific file
statement-processor --file statement-24-257-241-3.csv
```

### Conversational Interface

All input is processed through the LLM — just speak naturally:

```
> How much did I spend on food?
> Show me my budget summary
> Any suspicious transactions this month?
> Based on my income and expenses, recommend a budget
> Update the budget to use those recommendations
> Move all HETZNER transactions to SUBSCRIPTION
> I have a car worth 200k with 150k outstanding
> What is my net worth?
> Set my base salary to 35000
> How much would 200km cost in petrol at 8.5L/100km?
> Reset all my transactions
> Compare to last month
```

### What You Can Ask About

| Area | Examples |
|---|---|
| **Viewing** | "show transactions", "search for WOOLWORTHS", "show FOOD category", "top expenses", "daily timeline", "unmatched transactions", "budget summary" |
| **Analysis** | "give me a budget report", "any anomalies?", "spending habits", "forecast end of month", "compare to previous month", "fuel prices" |
| **Management** | "set FOOD budget to 5000", "add a SUBSCRIPTION category", "move HETZNER to SUBSCRIPTION", "recategorize everything", "export report" |
| **Assets** | "I have a savings account worth 80k", "update my car to 180k", "remove my old account", "show assets", "net worth" |
| **Settings** | "show settings", "set base salary to 35000", "update month start day to 25" |
| **Reset** | "reset transactions", "reset assets", "reset everything" |

Type `help` for a quick reference or `exit` to quit.

## Statement Format

Expects Standard Bank CSV format with columns:

```
HIST, YYYYMMDD, , amount, transaction_type, description, ref, 0
```

Header rows (branch, account, opening balance) and footer (closing balance) are optional.

## Settings

| Setting | Default | Description |
|---|---|---|
| `base_salary` | `0` | Minimum salary amount for auto-detecting month start date |
| `month_start_day` | `0` | Fixed day of month for budget cycle (0 = auto-detect from salary) |
| `ollama_base_url` | `http://localhost:11434` | Ollama API URL |
| `ollama_model` | `mistral:latest` | LLM model to use |
| `ollama_temperature` | `0.3` | LLM temperature |
| `skip_key` | `Ctrl+C` | Key shown in skip prompt during categorization |

For users with a single fixed salary, set `base_salary` and the app auto-detects the payment date as the month start. For multiple or variable income streams, set `month_start_day` to a fixed day (e.g. `1` or `25`). If neither is set, defaults to the 1st of the month.

## Categories

Default categories: RENT, CAR INSURANCE, INTERNET, GYM, FOOD, PETROL, AIRTIME & DATA, OTHER, MASSAGE, EDUCATION, TRANSFER, INCOME, BANK FEES.

Each category has a budget and discretionary flag for traffic light calculations. Categories and budgets are stored in SQLite and persist across sessions. New categories are auto-created when reclassifying transactions (e.g. "move HETZNER to SUBSCRIPTION" creates SUBSCRIPTION if it doesn't exist).

## How Categorization Works

1. **Keyword match** — known merchant descriptions from learned mappings
2. **LLM batch** — Ollama categorizes unknown transactions in chunks
3. **Web search** — DuckDuckGo search for low-confidence merchants
4. **Learning** — high-confidence results are saved as keywords for future runs

## Development

```bash
pip install -e ".[test]"  # Install with test dependencies
pytest                    # Run all tests
pytest -v                 # Verbose output
```
