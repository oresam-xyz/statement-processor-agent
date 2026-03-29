# Statement Processor

Interactive CLI tool for categorizing and analyzing South African bank statements using a local LLM (Ollama).

## Features

- Automatically loads the most recent `statement-*.csv` from `~/Downloads`
- Categorizes transactions using Ollama (Mistral) with web search fallback
- Learns merchant-to-category mappings over time for faster future runs
- Cross-file deduplication prevents double-counting overlapping statements
- Budget tracking with traffic light status (GREEN/ORANGE/RED)
- Interactive Q&A about your spending
- Anomaly detection and habit analysis

## Prerequisites

- Node.js
- [Ollama](https://ollama.ai/) running locally with Mistral: `ollama pull mistral`

## Setup

```bash
npm install
```

## Usage

```bash
# Load most recent statement from ~/Downloads
npm start

# Load a specific file
node cli.js --file statement-24-257-241-3.csv
```

### Interactive Commands

| Command | Description |
|---|---|
| `report` | Generate a budget report with insights |
| `anomalies` | Check for suspicious or unusual transactions |
| `habits` | Analyze repeated spending patterns |
| `recategorize` | Re-run transaction categorization |
| `reclassify` | Move transactions between categories (e.g. "move Netflix to OTHER") |
| `load <file>` | Load a different statement file |
| `help` | Show available commands |
| `exit` | Quit |

Or ask questions in natural language: "How much did I spend on food?", "What's my biggest expense?"

## Statement Format

Expects Standard Bank CSV format with columns:

```
HIST, YYYYMMDD, , amount, transaction_type, description, ref, 0
```

Header rows (branch, account, opening balance) and footer (closing balance) are optional.

## Categories

Configured in `settings.json`. Default categories: RENT, CAR INSURANCE, INTERNET, GYM, FOOD, PETROL, AIRTIME & DATA, OTHER, MASSAGE, EDUCATION, TRANSFER, INCOME, BANK FEES.

Each category has a budget and discretionary flag for traffic light calculations.

## How Categorization Works

1. **Settings match** -- known merchant descriptions from `settings.json`
2. **LLM batch** -- Ollama categorizes unknown transactions in chunks of 40
3. **Web search** -- DuckDuckGo search for low-confidence merchants, deduplicated
4. **Interactive** -- asks you about remaining unknowns, learns your answers
