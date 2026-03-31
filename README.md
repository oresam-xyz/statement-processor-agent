# Statement Processor

Interactive CLI tool for categorizing and analyzing South African bank statements using a local LLM (Ollama).

## Features

- Automatically loads the most recent `statement-*.csv` from `~/Downloads`
- Categorizes transactions using Ollama (Mistral) with web search fallback
- Learns merchant-to-category mappings over time for faster future runs
- Cross-file deduplication prevents double-counting overlapping statements
- Budget tracking with traffic light status (GREEN/ORANGE/RED)
- Conversational budget recommendations — ask for advice, then apply it
- Asset tracking and net worth calculation
- Fuel price calculator with cached SA petrol/diesel prices
- Anomaly detection and habit analysis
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
| `recategorize` | Re-run transaction categorization |
| `export` | Save report to file |
| `load <file>` | Load a different statement file |

Or use natural language:

- "How much did I spend on food?"
- "Based on my income and expenses, recommend a budget"
- "Update the budget to use those recommendations"
- "I have a car worth 200k"
- "Update my savings account to 80k"
- "What is my net worth?"

## Statement Format

Expects Standard Bank CSV format with columns:

```
HIST, YYYYMMDD, , amount, transaction_type, description, ref, 0
```

Header rows (branch, account, opening balance) and footer (closing balance) are optional.

## Categories

Default categories: RENT, CAR INSURANCE, INTERNET, GYM, FOOD, PETROL, AIRTIME & DATA, OTHER, MASSAGE, EDUCATION, TRANSFER, INCOME, BANK FEES.

Each category has a budget and discretionary flag for traffic light calculations. Categories and budgets are stored in SQLite and persist across sessions.

## How Categorization Works

1. **Keyword match** — known merchant descriptions from learned mappings
2. **LLM batch** — Ollama categorizes unknown transactions in chunks
3. **Web search** — DuckDuckGo search for low-confidence merchants
4. **Interactive** — asks you about remaining unknowns, learns your answers
