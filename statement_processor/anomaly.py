import sys
from . import ollama_client as ollama
from .search import clean_merchant_name
from .formatting import BOLD, RESET
from .constants import ANOMALY_MULTIPLIER, HABIT_MIN_COUNT, HABIT_MIN_SPENT


def group_by_merchant(transactions, categorized):
    groups = {}

    for i, txn in enumerate(transactions):
        cat = categorized[i] if i < len(categorized) else {"category": "OTHER"}
        category = cat.get("category", "OTHER")

        if category in ("INCOME", "TRANSFER"):
            continue
        if txn["amount"] > 0:
            continue

        merchant = clean_merchant_name(txn["description"]) or txn["description"]
        key = merchant.upper()

        if key not in groups:
            groups[key] = {
                "merchant": merchant,
                "transactions": [],
                "total_spent": 0,
                "category": category,
            }

        groups[key]["transactions"].append(txn)
        groups[key]["total_spent"] += abs(txn["amount"])

    for group in groups.values():
        group["count"] = len(group["transactions"])
        group["avg_amount"] = round(group["total_spent"] / group["count"], 2)
        group["total_spent"] = round(group["total_spent"], 2)

    return list(groups.values())


def detect_rule_based_anomalies(transactions):
    debits = [t for t in transactions if t["amount"] < 0]
    if not debits:
        return []

    amounts = [abs(t["amount"]) for t in debits]
    avg = sum(amounts) / len(amounts)
    flags = []

    for txn in debits:
        if abs(txn["amount"]) > avg * ANOMALY_MULTIPLIER:
            flags.append({
                "type": "large_amount",
                "description": txn["description"],
                "amount": txn["amount"],
                "date": txn["date"],
                "reason": f"R{abs(txn['amount']):.2f} is more than 2x the average (R{avg:.2f})",
            })

    by_date = {}
    for txn in debits:
        key = txn["date"].isoformat()
        by_date.setdefault(key, []).append(txn)

    for date_str, txns in by_date.items():
        seen = {}
        for txn in txns:
            amt_key = f"{abs(txn['amount']):.2f}"
            if amt_key in seen:
                flags.append({
                    "type": "duplicate",
                    "description": f"{seen[amt_key]['description']} & {txn['description']}",
                    "amount": txn["amount"],
                    "date": txn["date"],
                    "reason": f"Two transactions of R{amt_key} on {date_str}",
                })
            seen[amt_key] = txn

    return flags


def identify_habits(merchant_groups):
    return sorted(
        [g for g in merchant_groups if g["count"] >= HABIT_MIN_COUNT and g["total_spent"] >= HABIT_MIN_SPENT],
        key=lambda g: g["total_spent"],
        reverse=True,
    )


def analyze_anomalies(ctx):
    merchant_groups = group_by_merchant(ctx.transactions, ctx.categorized_transactions)
    rule_flags = detect_rule_based_anomalies(ctx.transactions)
    habits = identify_habits(merchant_groups)

    txn_list = "\n".join(
        f"{t['date'].strftime('%d %b')}: \"{t['description']}\" R{abs(t['amount']):.2f}"
        for t in ctx.transactions if t["amount"] < 0
    )

    habit_summary = "\n".join(
        f"{h['merchant']}: {h['count']} visits, R{h['avg_amount']:.2f} avg, R{h['total_spent']:.2f} total ({h['category']})"
        for h in habits
    )

    flag_summary = "\n".join(
        f"[{f['type']}] {f['description']}: {f['reason']}"
        for f in rule_flags
    )

    messages = [
        {
            "role": "system",
            "content": "You are a financial analyst reviewing a South African's bank transactions for anomalies and spending habits. Be direct and specific. Use Rands (R).",
        },
        {
            "role": "user",
            "content": f"""Analyze my transactions for anomalies and spending habits.

All debit transactions this month:
{txn_list}

{f"Rule-based flags:{chr(10)}{flag_summary}" if flag_summary else ""}

{f"Repeated merchants:{chr(10)}{habit_summary}" if habit_summary else ""}

Please provide:
1. Any suspicious or unusual transactions
2. Repeated spending habits (good and bad)
3. The total cost of each habit per month
4. Specific suggestions to cut spending (with estimated savings)""",
        },
    ]

    sys.stdout.write(f"\n{BOLD}Anomaly & Habit Analysis{RESET}\n\n")
    response = ollama.stream_to_stdout(ctx.conn, messages)
    ctx.add_to_history("assistant", response)
    return response


def analyze_habits(ctx):
    merchant_groups = group_by_merchant(ctx.transactions, ctx.categorized_transactions)
    habits = identify_habits(merchant_groups)

    if not habits:
        msg = "No significant repeated spending patterns detected this month."
        sys.stdout.write(f"\n{msg}\n")
        return msg

    habit_summary = "\n".join(
        f"{h['merchant']}: {h['count']} visits x R{h['avg_amount']:.2f} avg = R{h['total_spent']:.2f} total ({h['category']})"
        for h in habits
    )

    messages = [
        {
            "role": "system",
            "content": "You are a personal finance coach reviewing spending habits. Be concise, non-judgmental but honest. Use Rands (R). Focus on actionable changes.",
        },
        {
            "role": "user",
            "content": f"""Here are my repeated spending patterns this month:

{habit_summary}

For each habit:
1. Is this a potential bad habit or reasonable spending?
2. What would I save per month if I cut it by half?
3. One practical suggestion to reduce it""",
        },
    ]

    sys.stdout.write(f"\n{BOLD}Spending Habits{RESET}\n\n")
    response = ollama.stream_to_stdout(ctx.conn, messages)
    ctx.add_to_history("assistant", response)
    return response
