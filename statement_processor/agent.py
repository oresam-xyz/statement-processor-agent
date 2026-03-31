import sys
from . import db
from . import ollama_client as ollama
from .reporter import generate_smart_report, build_totals
from .anomaly import analyze_anomalies, analyze_habits
from .categorizer import learn_mapping
from .parser import calculate_traffic_light
from .commands import (
    list_transactions, search_transactions, show_category,
    show_top_expenses, show_timeline, show_unmatched,
    update_budget, add_category_cmd, export_report, _enrich_totals,
    asset_handler, networth_handler, reset_handler, settings_handler, show_summary,
)
from .fuel import fuel_calculator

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
    """Detect if user is asking about a specific spending category by name.
    Only match short, direct queries — not full sentences where a category
    name happens to appear."""
    words = input_text.strip().split()
    if len(words) > 4:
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
        # Check if the user mentioned a category name before hitting the LLM
        cat_match = _infer_category_intent(input_text, ctx.conn)
        if cat_match:
            intent = "CATEGORY"
            args = cat_match
        else:
            intent = classify_intent(ctx.conn, input_text)
            args = input_text

    ctx.add_to_history("user", input_text)

    # BUDGET intent from LLM without a number: if we have conversation history
    # with prior budget recommendations, extract and apply them; otherwise treat
    # as a question so the LLM can recommend one.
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
        "RECATEGORIZE": lambda: "recategorize",
        "RECLASSIFY": lambda: reclassify(input_text, ctx),
        "LOAD": lambda: "load",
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
        "FUEL": lambda: fuel_calculator(args if not direct else args, ctx),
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


def answer_question(input_text, ctx):
    financial_context = ctx.get_financial_summary()

    by_category = {}
    for i, txn in enumerate(ctx.transactions):
        cat = ctx.categorized_transactions[i].get("category", "?") if i < len(ctx.categorized_transactions) else "?"
        by_category.setdefault(cat, []).append(txn)

    category_breakdown = "\n\n".join(
        f"[{cat}] ({len(txns)} txns, total R{sum(abs(t['amount']) for t in txns):.2f}):\n"
        + "\n".join(f"  {t['date'].isoformat()}: \"{t['description']}\" R{t['amount']:.2f}" for t in txns)
        for cat, txns in by_category.items()
    )

    messages = [
        {
            "role": "system",
            "content": f"""You are a helpful financial assistant for a South African bank account holder. Think through the question step by step before giving your answer. Use the transaction data to support your reasoning. Be concise and specific. Use Rands (R).

Current financial data:
{financial_context}

All transactions by category:
{category_breakdown}""",
        },
        *ctx.conversation_history[-10:],
        {"role": "user", "content": input_text},
    ]

    sys.stdout.write("\n")
    response = ollama.stream_to_stdout(ctx.conn, messages, temperature=0.5)
    ctx.add_to_history("assistant", response)
    return response


def apply_budget_from_conversation(ctx):
    import re, json

    categories = db.get_categories(ctx.conn)
    category_names = [c["name"] for c in categories]

    messages = [
        {
            "role": "system",
            "content": f"""Extract budget amounts per category from the conversation.
Return ONLY valid JSON: a list of objects with "category" and "amount" keys.
Example: [{{"category": "FOOD", "amount": 3000}}, {{"category": "RENT", "amount": 8800}}]

Valid categories: {", ".join(category_names)}
Only include categories where a specific Rand amount was recommended.
Do NOT include income — only expense categories.""",
        },
        *ctx.conversation_history[-10:],
        {"role": "user", "content": "Extract the recommended budget amounts from the conversation above."},
    ]

    response = ollama.chat(ctx.conn, messages, stream=False)
    json_match = re.search(r"\[[\s\S]*\]", response)
    if not json_match:
        sys.stdout.write("\x1b[33mCouldn't extract budget amounts from the conversation. Try specifying amounts directly, e.g. \"budget FOOD 3000\"\x1b[0m\n")
        return

    try:
        updates = json.loads(json_match.group(0))
    except json.JSONDecodeError:
        sys.stdout.write("\x1b[33mCouldn't parse budget amounts. Try specifying amounts directly, e.g. \"budget FOOD 3000\"\x1b[0m\n")
        return

    applied = []
    for entry in updates:
        cat_name = entry.get("category", "").upper()
        amount = entry.get("amount")
        if cat_name in category_names and isinstance(amount, (int, float)) and amount > 0:
            db.update_category_budget(ctx.conn, cat_name, amount)
            applied.append((cat_name, amount))

    if not applied:
        sys.stdout.write("\x1b[33mNo valid budget updates found in the conversation.\x1b[0m\n")
        return

    # Rebuild totals
    categories = db.get_categories(ctx.conn)
    totals = build_totals(ctx.transactions, ctx.categorized_transactions)
    ctx.totals = _enrich_totals(totals, categories, ctx.month_progress_percent)

    sys.stdout.write("\n\x1b[32mBudgets updated:\x1b[0m\n")
    for cat_name, amount in applied:
        sys.stdout.write(f"  {cat_name}: R{amount:.2f}\n")
    sys.stdout.write("\n")


def generate_forecast(ctx):
    financial_context = ctx.get_financial_summary()
    progress = ctx.month_progress_percent
    categories = db.get_categories(ctx.conn)

    projections = []
    for t in ctx.totals:
        cat = next((c for c in categories if c["name"] == t["name"]), None)
        is_fixed = cat and not cat["discretionary"]
        projected = t["spent"] if is_fixed else (t["spent"] / (progress / 100) if progress > 0 else t["spent"])
        label = " (fixed)" if is_fixed else ""
        projections.append(f"{t['name']}: spent R{t['spent']:.2f}, budget R{t.get('budget', 0) or 0}, projected R{projected:.2f}{label}")

    projections_text = "\n".join(projections)

    messages = [
        {
            "role": "system",
            "content": f"You are a financial forecasting assistant. Given current spending data and month progress ({progress:.0f}%), provide a concise end-of-month forecast. For fixed bills, they are either paid or pending (don't project linearly). For discretionary categories, project based on current pace. Flag any categories likely to exceed budget. Be specific with numbers. Use Rands (R).",
        },
        {
            "role": "user",
            "content": f"Current financial data:\n{financial_context}\n\nProjections:\n{projections_text}\n\nProvide an end-of-month forecast.",
        },
    ]

    sys.stdout.write("\n")
    response = ollama.stream_to_stdout(ctx.conn, messages, temperature=0.5)
    ctx.add_to_history("assistant", response)
    return response


def compare_statements(ctx):
    # Find other statement files in DB
    rows = ctx.conn.execute(
        "SELECT DISTINCT statement_file FROM transactions WHERE statement_file != ? ORDER BY statement_file",
        (ctx.statement_file,),
    ).fetchall()

    if not rows:
        sys.stdout.write("\x1b[33mNo previous statements found to compare. Load another statement first.\x1b[0m\n")
        return

    prev_file = rows[-1]["statement_file"]

    # Build previous totals from DB
    prev_cats = db.get_cached_categorizations(ctx.conn, prev_file)
    if not prev_cats:
        sys.stdout.write("\x1b[33mNo categorization data for previous statement.\x1b[0m\n")
        return

    prev_by_category = {}
    for item in prev_cats:
        cat = item.get("category", "OTHER")
        if cat not in prev_by_category:
            prev_by_category[cat] = {"spent": 0, "count": 0}
        prev_by_category[cat]["count"] += 1

    current_summary = "\n".join(
        f"{t['name']}: R{t['spent']:.2f} ({t['count']} txns)" for t in ctx.totals
    )

    prev_summary = "\n".join(
        f"{cat}: ({data['count']} txns)" for cat, data in prev_by_category.items()
    )

    messages = [
        {
            "role": "system",
            "content": "You are a financial analyst comparing two months of bank statement data. Highlight significant changes, improvements, and areas of concern. Be concise and specific. Use Rands (R).",
        },
        {
            "role": "user",
            "content": f"Current statement ({ctx.statement_file}):\n{current_summary}\n\nPrevious statement ({prev_file}):\n{prev_summary}\n\nCompare these two months.",
        },
    ]

    sys.stdout.write("\n")
    response = ollama.stream_to_stdout(ctx.conn, messages, temperature=0.5)
    ctx.add_to_history("assistant", response)
    return response


def _extract_reclassify_parts(input_text):
    """Try to extract merchant and category directly from user input using common patterns."""
    import re
    # Patterns like: "move X to Y", "X should be Y", "reclassify X as Y", "X to Y", "put X in Y"
    patterns = [
        r'(?:move|reclassify|put|change|set)\s+(?:any\s+)?(?:transactions?\s+)?in\s+(?:the\s+)?(\w+)\s+category\s+(?:to|as|into)\s+(.+)',
        r'(?:move|reclassify|put|change|set)\s+(?:any\s+)?(.+?)\s+(?:to|as|into|in|under)\s+(.+)',
        r'(.+?)\s+(?:should\s+be|belongs?\s+(?:to|in|under)|goes?\s+(?:to|in|under))\s+(.+)',
        r'(?:any\s+)?(.+?)\s+(?:to|as)\s+(.+)',
    ]
    for pattern in patterns:
        m = re.search(pattern, input_text, re.IGNORECASE)
        if m:
            desc = re.sub(r'\b(?:transaction|transactions)\b', '', m.group(1), flags=re.IGNORECASE).strip()
            category = m.group(2).strip().rstrip('.!').upper()
            if desc and category:
                return desc, category
    return None, None


def reclassify(input_text, ctx):
    categories = db.get_categories(ctx.conn)
    category_names = [c["name"] for c in categories]

    import re, json

    # Try direct extraction first to avoid LLM mangling category names
    description, upper_category = _extract_reclassify_parts(input_text)

    if not description or not upper_category:
        # Fall back to LLM for complex phrasing
        messages = [
            {
                "role": "system",
                "content": f"""Extract the merchant/description and target category from the user's reclassification request.
Respond with ONLY valid JSON: {{"description": "<merchant keyword>", "category": "<CATEGORY_NAME>"}}
Valid categories: {", ".join(category_names)}
If the user mentions a category not in the list, return it exactly as they wrote it (uppercased).""",
            },
            {"role": "user", "content": input_text},
        ]

        try:
            response = ollama.chat(ctx.conn, messages, stream=False)
            json_match = re.search(r"\{[\s\S]*\}", response)
            if not json_match:
                sys.stdout.write("\x1b[31mCouldn't parse reclassification request.\x1b[0m\n")
                return

            parsed = json.loads(json_match.group(0))
            description = parsed["description"]
            upper_category = parsed["category"].upper()
        except Exception as e:
            sys.stdout.write(f"\x1b[31mReclassification failed: {e}\x1b[0m\n")
            return

    if upper_category not in category_names:
        db.add_category(ctx.conn, upper_category, budget=0, discretionary=True)
        categories = db.get_categories(ctx.conn)
        category_names = [c["name"] for c in categories]
        sys.stdout.write(f"\x1b[32mCreated new category \"{upper_category}\"\x1b[0m\n")

    count = 0
    desc_upper = description.upper()
    txn_ids = db.get_transaction_ids_for_statement(ctx.conn, ctx.statement_file)
    is_category_match = desc_upper in category_names

    for i, txn in enumerate(ctx.transactions):
        if is_category_match:
            match = (i < len(ctx.categorized_transactions) and
                     ctx.categorized_transactions[i].get("category", "").upper() == desc_upper)
        else:
            match = desc_upper in txn["description"].upper()

        if match:
            if i < len(ctx.categorized_transactions):
                ctx.categorized_transactions[i]["category"] = upper_category
                ctx.categorized_transactions[i]["confidence"] = 1.0
                ctx.categorized_transactions[i]["resolved_via"] = "user"
                if i < len(txn_ids):
                    db.update_categorization(ctx.conn, txn_ids[i], upper_category, 1.0, "user")
                count += 1

    if count == 0:
        sys.stdout.write(f"\x1b[33mNo transactions matching \"{description}\" found.\x1b[0m\n")
        return

    learn_mapping(ctx.conn, description, upper_category)

    totals = build_totals(ctx.transactions, ctx.categorized_transactions)
    ctx.totals = _enrich_totals(totals, categories, ctx.month_progress_percent)

    sys.stdout.write(f"\x1b[32mMoved {count} transaction(s) matching \"{description}\" to {upper_category}\x1b[0m\n")


def show_help():
    help_text = """
\x1b[1mAvailable commands:\x1b[0m

  \x1b[1mViewing\x1b[0m
  \x1b[36mtransactions [filter]\x1b[0m — List transactions (e.g. "transactions food", "transactions >500")
  \x1b[36msearch <term>\x1b[0m        — Find transactions by description
  \x1b[36mcategory <name>\x1b[0m      — Show breakdown of a specific category
  \x1b[36mtop\x1b[0m                  — Show top 10 biggest expenses
  \x1b[36mtimeline\x1b[0m             — Daily spending breakdown with chart
  \x1b[36msummary\x1b[0m              — Show budget summary (category totals & status)
  \x1b[36munmatched\x1b[0m            — Show transactions categorized as OTHER
  \x1b[36mnetworth\x1b[0m             — Show total net worth

  \x1b[1mAnalysis\x1b[0m
  \x1b[36mreport\x1b[0m               — Generate a smart budget report with insights
  \x1b[36manomalies\x1b[0m            — Check for suspicious or unusual transactions
  \x1b[36mhabits\x1b[0m               — Analyze repeated spending patterns
  \x1b[36mforecast\x1b[0m             — Project end-of-month spending
  \x1b[36mcompare\x1b[0m              — Compare to a previous statement
  \x1b[36mfuel [50L|200km 8.5]\x1b[0m — Fuel price checker & trip cost calculator

  \x1b[1mManagement\x1b[0m
  \x1b[36mbudget <cat> <amt>\x1b[0m   — Update a category budget (e.g. "budget FOOD 5000")
  \x1b[36maddcategory <name>\x1b[0m   — Create a new category
  \x1b[36mreclassify\x1b[0m           — Move transactions to a different category
  \x1b[36massets\x1b[0m               — View all assets and net worth
  \x1b[36mrecategorize\x1b[0m         — Re-run transaction categorization
  \x1b[36mreset transactions\x1b[0m   — Delete all transactions and categorizations
  \x1b[36mreset assets\x1b[0m         — Delete all assets
  \x1b[36mreset everything\x1b[0m     — Delete all data (transactions, assets, keywords)
  \x1b[36msettings\x1b[0m             — View all settings
  \x1b[36msettings <key> <val>\x1b[0m — Update a setting (e.g. "settings base_salary 35000")
  \x1b[36mexport\x1b[0m               — Save report to file
  \x1b[36mload <file>\x1b[0m          — Load a different statement file

  \x1b[36mhelp\x1b[0m                 — Show this message
  \x1b[36mexit\x1b[0m                 — Quit

Or ask a question in natural language.
"""
    sys.stdout.write(help_text)
    return help_text
