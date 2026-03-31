# Statement Processor

Interactive CLI tool for categorizing and analyzing South African bank statements using a local LLM (Ollama).

## Features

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

### Interactive Commands

**Viewing**

| Command | Description |
|---|---|
| `transactions [filter]` | List transactions (e.g. `transactions food`, `transactions >500`) |
| `search <term>` | Find transactions by description |
| `category <name>` | Show breakdown of a specific category |
| `summary` | Show budget summary (category totals & status) |
| `top` | Show top 10 biggest expenses |
| `timeline` | Daily spending breakdown with chart |
| `unmatched` | Show transactions categorized as OTHER |
| `networth` | Show total net worth |

**Analysis**

| Command | Description |
|---|---|
| `report` | Generate a budget report with insights |
| `anomalies` | Check for suspicious or unusual transactions |
| `habits` | Analyze repeated spending patterns |
| `forecast` | Project end-of-month spending |
| `compare` | Compare to a previous statement |
| `fuel [50L\|200km 8.5]` | Fuel price checker & trip cost calculator |

**Management**

| Command | Description |
|---|---|
| `budget <cat> <amt>` | Update a category budget (e.g. `budget FOOD 5000`) |
| `assets` | View all assets and net worth |
| `addcategory <name>` | Create a new category |
| `reclassify` | Move transactions to a different category (e.g. `move HETZNER to SUBSCRIPTION`) |
| `recategorize` | Re-run transaction categorization |
| `settings` | View all settings |
| `settings <key> <val>` | Update a setting (e.g. `settings base_salary 35000`) |
| `reset transactions` | Delete all transactions and categorizations |
| `reset assets` | Delete all assets |
| `reset everything` | Delete all data (transactions, assets, keywords) |
| `export` | Save report to file |
| `load <file>` | Load a different statement file |

Or use natural language:

- "How much did I spend on food?"
- "Based on my income and expenses, recommend a budget"
- "Update the budget to use those recommendations"
- "I have a car worth 200k"
- "Update my savings account to 80k"
- "What is my net worth?"
- "Move HETZNER to SUBSCRIPTION"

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

Each category has a budget and discretionary flag for traffic light calculations. Categories and budgets are stored in SQLite and persist across sessions.

## How Categorization Works

1. **Keyword match** — known merchant descriptions from learned mappings
2. **LLM batch** — Ollama categorizes unknown transactions in chunks
3. **Web search** — DuckDuckGo search for low-confidence merchants
4. **Interactive** — asks you about remaining unknowns, learns your answers

## Development

```bash
pip install -e ".[test]"  # Install with test dependencies
pytest                    # Run all 107 tests
pytest -v                 # Verbose output
```
