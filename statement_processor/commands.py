import sys
import os
from pathlib import Path
from . import db
from .search import clean_merchant_name
from .parser import calculate_traffic_light
from .reporter import build_totals


def format_txn_table(items):
    if not items:
        sys.stdout.write("\x1b[90m  No transactions found.\x1b[0m\n")
        return

    sys.stdout.write("\n")
    sys.stdout.write(
        f"\x1b[90m  {'Date':<12} {'Description':<32} {'Amount':>10}  Category\x1b[0m\n"
    )
    sys.stdout.write(f"\x1b[90m  {'─' * 70}\x1b[0m\n")

    for item in items:
        date_str = item["date"].isoformat()
        desc = item["description"]
        desc = (desc[:28] + "..") if len(desc) > 30 else desc.ljust(30)
        amount = f"R{abs(item['amount']):.2f}".rjust(10)
        color = "\x1b[31m" if item["amount"] < 0 else "\x1b[32m"
        sign = "-" if item["amount"] < 0 else "+"

        sys.stdout.write(
            f"  {date_str}  {desc}  {color}{sign}{amount}\x1b[0m  \x1b[36m{item.get('category', '?')}\x1b[0m\n"
        )

    sys.stdout.write("\n")


def list_transactions(args, ctx):
    items = ctx.get_transactions_with_categories()

    if args:
        import re
        amount_match = re.match(r"^([><])(\d+(?:\.\d+)?)$", args)
        if amount_match:
            op = amount_match.group(1)
            threshold = float(amount_match.group(2))
            if op == ">":
                items = [t for t in items if abs(t["amount"]) > threshold]
            else:
                items = [t for t in items if abs(t["amount"]) < threshold]
        else:
            filter_name = args.upper()
            items = [t for t in items if t.get("category", "").upper() == filter_name]

    sys.stdout.write(f"\x1b[1m{len(items)} transaction(s)\x1b[0m")
    format_txn_table(items)

    total = sum(t["amount"] for t in items)
    sys.stdout.write(f"  \x1b[1mNet: R{total:.2f}\x1b[0m\n")


def search_transactions(term, ctx):
    if not term:
        sys.stdout.write("\x1b[33mUsage: search <term>\x1b[0m\n")
        return

    items = ctx.get_transactions_with_categories()
    upper = term.upper()
    matches = [
        t for t in items
        if upper in t["description"].upper() or upper in clean_merchant_name(t["description"]).upper()
    ]

    sys.stdout.write(f"\x1b[1m{len(matches)} match(es) for \"{term}\"\x1b[0m")
    format_txn_table(matches)

    if matches:
        total = sum(t["amount"] for t in matches)
        sys.stdout.write(f"  \x1b[1mTotal: R{total:.2f}\x1b[0m\n")


def show_category(name, ctx):
    if not name:
        sys.stdout.write("\x1b[33mUsage: category <name>\x1b[0m\n")
        return

    upper = name.upper()
    categories = db.get_categories(ctx.conn)
    cat = next((c for c in categories if c["name"] == upper), None)

    if not cat:
        names = ", ".join(c["name"] for c in categories)
        sys.stdout.write(f"\x1b[31mUnknown category \"{name}\". Available: {names}\x1b[0m\n")
        return

    items = [t for t in ctx.get_transactions_with_categories() if t.get("category") == upper]
    spent = sum(abs(t["amount"]) for t in items)
    status = calculate_traffic_light(cat, spent, ctx.month_progress_percent)

    status_color = {
        "GREEN": "\x1b[32m",
        "ORANGE": "\x1b[33m",
        "RED": "\x1b[31m",
    }.get(status, "\x1b[36m")

    sys.stdout.write(f"\n\x1b[1m{cat['name']}\x1b[0m\n")
    sys.stdout.write(f"  Budget: R{cat['budget']}  |  Spent: R{spent:.2f}  |  Status: {status_color}{status}\x1b[0m\n")

    if cat["budget"] > 0:
        pct = (spent / cat["budget"]) * 100
        disc = "Discretionary" if cat["discretionary"] else "Fixed bill"
        sys.stdout.write(f"  Used: {pct:.0f}% of budget  |  {disc}\n")

    format_txn_table(items)


def show_top_expenses(ctx):
    items = sorted(
        [t for t in ctx.get_transactions_with_categories() if t["amount"] < 0],
        key=lambda t: t["amount"],
    )[:10]

    sys.stdout.write("\x1b[1mTop 10 Expenses\x1b[0m")
    format_txn_table(items)


def show_timeline(ctx):
    items = sorted(
        [t for t in ctx.get_transactions_with_categories() if t["amount"] < 0],
        key=lambda t: t["date"],
    )

    by_day = {}
    for t in items:
        key = t["date"].isoformat()
        if key not in by_day:
            by_day[key] = {"total": 0, "count": 0}
        by_day[key]["total"] += abs(t["amount"])
        by_day[key]["count"] += 1

    days = sorted(by_day.keys())
    if not days:
        sys.stdout.write("\x1b[90mNo spending data.\x1b[0m\n")
        return

    sys.stdout.write("\n\x1b[1mDaily Spending\x1b[0m\n\n")

    week_total = 0
    week_num = 1
    max_amount = max(d["total"] for d in by_day.values())

    for i, day in enumerate(days):
        data = by_day[day]
        bar_len = round((data["total"] / max_amount) * 30) if max_amount > 0 else 0
        bar = "\u2588" * bar_len

        sys.stdout.write(
            f"  {day}  R{data['total']:>9.2f}  \x1b[36m{bar}\x1b[0m  ({data['count']} txn)\n"
        )

        week_total += data["total"]

        if (i + 1) % 7 == 0 or i == len(days) - 1:
            sys.stdout.write(f"\x1b[33m  Week {week_num} total: R{week_total:.2f}\x1b[0m\n\n")
            week_total = 0
            week_num += 1

    grand_total = sum(abs(t["amount"]) for t in items)
    avg = grand_total / len(days)
    sys.stdout.write(f"  \x1b[1mDaily average: R{avg:.2f}\x1b[0m\n")


def show_unmatched(ctx):
    items = [t for t in ctx.get_transactions_with_categories() if t.get("category") == "OTHER"]

    sys.stdout.write(f"\x1b[1m{len(items)} unmatched transaction(s)\x1b[0m")
    format_txn_table(items)

    if items:
        total = sum(abs(t["amount"]) for t in items)
        sys.stdout.write(f"  \x1b[1mTotal: R{total:.2f}\x1b[0m\n")


def update_budget(args, ctx):
    if not args:
        sys.stdout.write("\x1b[33mUsage: budget <category> <amount>\x1b[0m\n")
        return

    parts = args.strip().split()
    try:
        amount = float(parts[-1])
        cat_name = " ".join(parts[:-1]).upper()
    except (ValueError, IndexError):
        sys.stdout.write("\x1b[33mUsage: budget <category> <amount>\x1b[0m\n")
        return

    if not cat_name:
        sys.stdout.write("\x1b[33mUsage: budget <category> <amount>\x1b[0m\n")
        return

    categories = db.get_categories(ctx.conn)
    cat = next((c for c in categories if c["name"] == cat_name), None)
    if not cat:
        names = ", ".join(c["name"] for c in categories)
        sys.stdout.write(f"\x1b[31mUnknown category \"{cat_name}\". Available: {names}\x1b[0m\n")
        return

    db.update_category_budget(ctx.conn, cat_name, amount)

    # Rebuild totals
    categories = db.get_categories(ctx.conn)
    totals = build_totals(ctx.transactions, ctx.categorized_transactions)
    ctx.totals = _enrich_totals(totals, categories, ctx.month_progress_percent)

    sys.stdout.write(f"\x1b[32mUpdated {cat_name} budget to R{amount}\x1b[0m\n")


def add_category_cmd(name, ctx):
    if not name:
        sys.stdout.write("\x1b[33mUsage: addcategory <name>\x1b[0m\n")
        return

    upper = name.upper()
    categories = db.get_categories(ctx.conn)
    if any(c["name"] == upper for c in categories):
        sys.stdout.write(f"\x1b[33mCategory \"{upper}\" already exists.\x1b[0m\n")
        return

    db.add_category(ctx.conn, upper, budget=0, discretionary=True)

    sys.stdout.write(f"\x1b[32mAdded category \"{upper}\" (budget: R0, discretionary)\x1b[0m\n")
    sys.stdout.write(f"\x1b[90mUse \"budget {upper} <amount>\" to set a budget, or \"reclassify <merchant> {upper}\" to assign transactions.\x1b[0m\n")


def export_report(ctx):
    if not ctx.totals:
        sys.stdout.write("\x1b[31mNo statement loaded.\x1b[0m\n")
        return

    lines = [
        f"Statement Report: {ctx.statement_file}",
        f"Generated: {__import__('datetime').datetime.now().isoformat()}",
        f"Month start: {ctx.month_start.strftime('%d %B %Y')}",
        f"Progress: {ctx.month_progress_percent:.0f}% through month",
        "",
        "Budget Summary",
        "\u2500" * 60,
    ]

    for t in ctx.totals:
        budget_str = f" / R{t['budget']}" if t.get("budget") else ""
        lines.append(f"  {t['name']:<20} R{t['spent']:>10.2f}{budget_str}  ({t.get('status', 'N/A')})")

    lines.extend(["", "All Transactions", "\u2500" * 60])

    items = sorted(ctx.get_transactions_with_categories(), key=lambda t: t["date"])
    for t in items:
        date_str = t["date"].isoformat()
        desc = t["description"][:30].ljust(30)
        sign = "-" if t["amount"] < 0 else "+"
        lines.append(f"  {date_str}  {desc}  {sign}R{abs(t['amount']):>9.2f}  {t.get('category', '?')}")

    out_dir = Path(__file__).parent.parent / "processed"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"{ctx.statement_file}-report.txt"
    out_path.write_text("\n".join(lines))

    sys.stdout.write(f"\x1b[32mReport saved to {out_path}\x1b[0m\n")


def _enrich_totals(totals, categories, month_progress_pct):
    for t in totals:
        cat = next((c for c in categories if c["name"] == t["name"]), None)
        t["budget"] = cat["budget"] if cat else None
        t["status"] = calculate_traffic_light(cat, t["spent"], month_progress_pct) if cat else "N/A"
    return totals
