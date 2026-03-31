import sys
from . import db
from . import ollama_client as ollama
from .formatting import BOLD, RESET, warning
from .constants import CONVERSATION_CONTEXT_WINDOW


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
        *ctx.conversation_history[-CONVERSATION_CONTEXT_WINDOW:],
        {"role": "user", "content": input_text},
    ]

    sys.stdout.write("\n")
    response = ollama.stream_to_stdout(ctx.conn, messages, temperature=0.5)
    ctx.add_to_history("assistant", response)
    return response


def apply_budget_from_conversation(ctx):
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
        *ctx.conversation_history[-CONVERSATION_CONTEXT_WINDOW:],
        {"role": "user", "content": "Extract the recommended budget amounts from the conversation above."},
    ]

    from .llm_utils import extract_json_array

    response = ollama.chat(ctx.conn, messages, stream=False)
    updates = extract_json_array(response)
    if updates is None:
        warning("Couldn't extract budget amounts from the conversation. Try specifying amounts directly, e.g. \"budget FOOD 3000\"")
        return

    applied = []
    for entry in updates:
        cat_name = entry.get("category", "").upper()
        amount = entry.get("amount")
        if cat_name in category_names and isinstance(amount, (int, float)) and amount > 0:
            db.update_category_budget(ctx.conn, cat_name, amount)
            applied.append((cat_name, amount))

    if not applied:
        warning("No valid budget updates found in the conversation.")
        return

    ctx.rebuild_totals()

    sys.stdout.write(f"\n\x1b[32mBudgets updated:\x1b[0m\n")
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
    rows = ctx.conn.execute(
        "SELECT DISTINCT statement_file FROM transactions WHERE statement_file != ? ORDER BY statement_file",
        (ctx.statement_file,),
    ).fetchall()

    if not rows:
        warning("No previous statements found to compare. Load another statement first.")
        return

    prev_file = rows[-1]["statement_file"]

    prev_cats = db.get_cached_categorizations(ctx.conn, prev_file)
    if not prev_cats:
        warning("No categorization data for previous statement.")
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
