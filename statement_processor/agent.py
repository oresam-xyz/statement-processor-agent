import sys
from . import db
from . import ollama_client as ollama
from .constants import CATEGORY_INFERENCE_MAX_WORDS
from .formatting import BOLD, CYAN, RESET
from .reporter import generate_smart_report
from .anomaly import analyze_anomalies, analyze_habits
from .analysis import answer_question, apply_budget_from_conversation, generate_forecast, compare_statements
from .reclassify import reclassify
from .commands import (
    list_transactions, search_transactions, show_category,
    show_top_expenses, show_timeline, show_unmatched, show_summary,
)
from .management import (
    update_budget, add_category_cmd, export_report,
    reset_handler, settings_handler,
)
from .asset_commands import asset_handler, networth_handler
from .fuel import fuel_calculator

# Special return values from handle_query
ACTION_RECATEGORIZE = "recategorize"
ACTION_LOAD = "load"

INTENTS = {
    "REPORT": "REPORT",
    "ANOMALY": "ANOMALY",
    "HABITS": "HABITS",
    "QUESTION": "QUESTION",
    "RECATEGORIZE": "RECATEGORIZE",
    "RECLASSIFY": "RECLASSIFY",
    "HELP": "HELP",
    "LOAD": "LOAD",
    "TRANSACTIONS": "TRANSACTIONS",
    "SEARCH": "SEARCH",
    "CATEGORY": "CATEGORY",
    "TOP": "TOP",
    "TIMELINE": "TIMELINE",
    "BUDGET": "BUDGET",
    "FORECAST": "FORECAST",
    "COMPARE": "COMPARE",
    "EXPORT": "EXPORT",
    "ADDCATEGORY": "ADDCATEGORY",
    "UNMATCHED": "UNMATCHED",
    "FUEL": "FUEL",
    "ASSET": "ASSET",
    "NETWORTH": "NETWORTH",
    "SUMMARY": "SUMMARY",
    "RESET": "RESET",
    "SETTINGS": "SETTINGS",
}

DIRECT_COMMANDS = {
    "transactions": "TRANSACTIONS",
    "list": "TRANSACTIONS",
    "search": "SEARCH",
    "find": "SEARCH",
    "category": "CATEGORY",
    "cat": "CATEGORY",
    "top": "TOP",
    "timeline": "TIMELINE",
    "budget": "BUDGET",
    "forecast": "FORECAST",
    "compare": "COMPARE",
    "export": "EXPORT",
    "addcategory": "ADDCATEGORY",
    "unmatched": "UNMATCHED",
    "fuel": "FUEL",
    "petrol": "FUEL",
    "diesel": "FUEL",
    "assets": "ASSET",
    "asset": "ASSET",
    "networth": "NETWORTH",
    "report": "REPORT",
    "anomalies": "ANOMALY",
    "habits": "HABITS",
    "help": "HELP",
    "recategorize": "RECATEGORIZE",
    "reclassify": "RECLASSIFY",
    "move": "RECLASSIFY",
    "summary": "SUMMARY",
    "reset": "RESET",
    "settings": "SETTINGS",
    "setting": "SETTINGS",
}


def match_direct_command(input_text):
    parts = input_text.strip().split(None, 1)
    cmd = parts[0].lower()
    args = parts[1] if len(parts) > 1 else ""

    if cmd in DIRECT_COMMANDS:
        return {"intent": DIRECT_COMMANDS[cmd], "args": args}
    return None


def classify_intent(conn, input_text):
    messages = [
        {
            "role": "system",
            "content": """Classify the user's intent into exactly one of these categories. Respond with ONLY the category name, nothing else.

- SUMMARY: wants to see the budget summary, category totals, or spending overview (quick view)
- REPORT: wants a detailed, smart, or AI-generated report with insights and analysis
- ANOMALY: asking about suspicious, unusual, or unexpected transactions
- HABITS: asking about repeated transactions, spending patterns, bad habits, or frequent purchases
- QUESTION: general question about their finances, specific category, or transaction
- RECATEGORIZE: wants to re-run categorization or fix a category
- RECLASSIFY: wants to move specific transactions to a different category (e.g. "move X to FOOD", "X should be MASSAGE")
- TRANSACTIONS: wants to see a list of transactions, possibly filtered
- SEARCH: looking for specific transactions by name or merchant
- CATEGORY: wants details about a specific spending category
- TOP: wants to see biggest or largest expenses
- TIMELINE: wants to see spending over time, daily or weekly breakdown
- BUDGET: wants to change or set a budget amount
- FORECAST: wants a projection or forecast of end-of-month spending
- COMPARE: wants to compare current spending to a previous month
- EXPORT: wants to save or export a report to a file
- ADDCATEGORY: wants to create or add a new spending category
- UNMATCHED: wants to see uncategorized or OTHER transactions
- FUEL: wants to calculate fuel costs, check petrol/diesel prices, or estimate trip costs
- ASSET: wants to add, update, remove, or list assets/possessions/savings/investments (e.g. "I have a car worth 100k", "remove my savings account")
- NETWORTH: wants to see total net worth, total asset value, or overall financial position
- RESET: wants to reset, clear, or delete all transactions or assets
- SETTINGS: wants to view or change app settings (e.g. salary, model, temperature)
- HELP: asking what they can do, how to use this tool
- LOAD: wants to load a different statement file""",
        },
        {"role": "user", "content": input_text},
    ]

    response = ollama.chat(conn, messages, stream=False).strip().upper()

    for intent in INTENTS.values():
        if intent in response:
            return intent

    return "QUESTION"


def _infer_category_intent(input_text, conn):
    """Detect if user is asking about a specific spending category by name."""
    words = input_text.strip().split()
    if len(words) > CATEGORY_INFERENCE_MAX_WORDS:
        return None
    upper = input_text.upper()
    categories = db.get_categories(conn)
    for cat in categories:
        if cat["name"] in upper:
            return cat["name"]
    return None


def handle_query(input_text, ctx):
    direct = match_direct_command(input_text)

    if direct:
        intent = direct["intent"]
        args = direct["args"]
    else:
        cat_match = _infer_category_intent(input_text, ctx.conn)
        if cat_match:
            intent = "CATEGORY"
            args = cat_match
        else:
            intent = classify_intent(ctx.conn, input_text)
            args = input_text

    ctx.add_to_history("user", input_text)

    if intent == "BUDGET" and not direct and not any(c.isdigit() for c in input_text):
        if ctx.conversation_history:
            intent = "APPLY_BUDGET"
        else:
            intent = "QUESTION"

    handlers = {
        "REPORT": lambda: generate_smart_report(ctx),
        "ANOMALY": lambda: analyze_anomalies(ctx),
        "HABITS": lambda: analyze_habits(ctx),
        "HELP": lambda: show_help(),
        "RECATEGORIZE": lambda: ACTION_RECATEGORIZE,
        "RECLASSIFY": lambda: reclassify(input_text, ctx),
        "LOAD": lambda: ACTION_LOAD,
        "TRANSACTIONS": lambda: list_transactions(args, ctx),
        "SEARCH": lambda: search_transactions(args, ctx),
        "CATEGORY": lambda: show_category(args, ctx),
        "TOP": lambda: show_top_expenses(ctx),
        "TIMELINE": lambda: show_timeline(ctx),
        "BUDGET": lambda: update_budget(args, ctx),
        "APPLY_BUDGET": lambda: apply_budget_from_conversation(ctx),
        "FORECAST": lambda: generate_forecast(ctx),
        "COMPARE": lambda: compare_statements(ctx),
        "EXPORT": lambda: export_report(ctx),
        "ADDCATEGORY": lambda: add_category_cmd(args, ctx),
        "UNMATCHED": lambda: show_unmatched(ctx),
        "FUEL": lambda: fuel_calculator(args, ctx),
        "ASSET": lambda: asset_handler(args, ctx),
        "NETWORTH": lambda: networth_handler(ctx),
        "SUMMARY": lambda: show_summary(ctx),
        "RESET": lambda: reset_handler(args, ctx),
        "SETTINGS": lambda: settings_handler(args, ctx),
    }

    handler = handlers.get(intent)
    if handler:
        return handler()
    return answer_question(input_text, ctx)


def show_help():
    help_text = f"""
{BOLD}Available commands:{RESET}

  {BOLD}Viewing{RESET}
  {CYAN}transactions [filter]{RESET} \u2014 List transactions (e.g. "transactions food", "transactions >500")
  {CYAN}search <term>{RESET}        \u2014 Find transactions by description
  {CYAN}category <name>{RESET}      \u2014 Show breakdown of a specific category
  {CYAN}top{RESET}                  \u2014 Show top 10 biggest expenses
  {CYAN}timeline{RESET}             \u2014 Daily spending breakdown with chart
  {CYAN}summary{RESET}              \u2014 Show budget summary (category totals & status)
  {CYAN}unmatched{RESET}            \u2014 Show transactions categorized as OTHER
  {CYAN}networth{RESET}             \u2014 Show total net worth

  {BOLD}Analysis{RESET}
  {CYAN}report{RESET}               \u2014 Generate a smart budget report with insights
  {CYAN}anomalies{RESET}            \u2014 Check for suspicious or unusual transactions
  {CYAN}habits{RESET}               \u2014 Analyze repeated spending patterns
  {CYAN}forecast{RESET}             \u2014 Project end-of-month spending
  {CYAN}compare{RESET}              \u2014 Compare to a previous statement
  {CYAN}fuel [50L|200km 8.5]{RESET} \u2014 Fuel price checker & trip cost calculator

  {BOLD}Management{RESET}
  {CYAN}budget <cat> <amt>{RESET}   \u2014 Update a category budget (e.g. "budget FOOD 5000")
  {CYAN}addcategory <name>{RESET}   \u2014 Create a new category
  {CYAN}reclassify{RESET}           \u2014 Move transactions to a different category
  {CYAN}assets{RESET}               \u2014 View all assets and net worth
  {CYAN}recategorize{RESET}         \u2014 Re-run transaction categorization
  {CYAN}reset transactions{RESET}   \u2014 Delete all transactions and categorizations
  {CYAN}reset assets{RESET}         \u2014 Delete all assets
  {CYAN}reset everything{RESET}     \u2014 Delete all data (transactions, assets, keywords)
  {CYAN}settings{RESET}             \u2014 View all settings
  {CYAN}settings <key> <val>{RESET} \u2014 Update a setting (e.g. "settings base_salary 35000")
  {CYAN}export{RESET}               \u2014 Save report to file
  {CYAN}load <file>{RESET}          \u2014 Load a different statement file

  {CYAN}help{RESET}                 \u2014 Show this message
  {CYAN}exit{RESET}                 \u2014 Quit

Or ask a question in natural language.
"""
    sys.stdout.write(help_text)
    return help_text
