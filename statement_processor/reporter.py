import sys
from . import db
from . import ollama_client as ollama
from .parser import calculate_traffic_light
from .formatting import BOLD, RESET, status_color


def build_totals(transactions, categorized):
    totals = {}

    for i, txn in enumerate(transactions):
        cat = categorized[i] if i < len(categorized) else {"category": "OTHER"}
        category = cat.get("category", "OTHER")

        if category in ("INCOME", "TRANSFER"):
            continue

        amount = abs(txn["amount"])
        if category not in totals:
            totals[category] = {"name": category, "spent": 0, "count": 0}
        totals[category]["spent"] += amount
        totals[category]["count"] += 1

    for t in totals.values():
        t["spent"] = round(t["spent"], 2)

    return list(totals.values())


def generate_smart_report(ctx):
    categories = db.get_categories(ctx.conn)
    totals = build_totals(ctx.transactions, ctx.categorized_transactions)
    ctx.totals = totals

    total_income = sum(t["amount"] for t in ctx.transactions if t["amount"] > 0)
    total_expenses = sum(abs(t["amount"]) for t in ctx.transactions if t["amount"] < 0)

    budget_lines = []
    for t in totals:
        cat = next((c for c in categories if c["name"] == t["name"]), None)
        budget = f"R{cat['budget']}" if cat else "no budget set"
        status = calculate_traffic_light(cat, t["spent"], ctx.month_progress_percent) if cat else "N/A"
        t["budget"] = cat["budget"] if cat else None
        t["status"] = status
        budget_lines.append(f"{t['name']}: spent R{t['spent']:.2f} of {budget} ({status}) \u2014 {t['count']} transactions")

    budget_text = "\n".join(budget_lines)

    messages = [
        {
            "role": "system",
            "content": "You are a personal finance advisor analyzing a South African's monthly budget. Be concise, specific, and actionable. Use the person's actual numbers. Use Rands (R) for currency.",
        },
        {
            "role": "user",
            "content": f"""Here is my budget status ({ctx.month_progress_percent:.0f}% through the month, started {ctx.month_start.strftime('%d %B %Y')}):

{budget_text}

Total income: R{total_income:.2f}
Total expenses: R{total_expenses:.2f}
Net: R{total_income - total_expenses:.2f}

Give me:
1. A brief overall assessment (1-2 sentences)
2. Categories that need attention (if any)
3. One specific actionable suggestion""",
        },
    ]

    sys.stdout.write(f"\n{BOLD}Budget Report{RESET}\n\n")
    response = ollama.stream_to_stdout(ctx.conn, messages)
    ctx.add_to_history("assistant", response)
    return response
