import re
import sys
from . import db
from .search import clean_merchant_name
from .formatting import BOLD, CYAN, GREEN, RED, GRAY, YELLOW, RESET, status_color
from .constants import TOP_EXPENSES_COUNT


def show_summary(ctx):
    sys.stdout.write(f"\n{BOLD}--- Budget Summary ---{RESET}\n\n")
    for t in ctx.totals:
        color = status_color(t.get("status"))
        budget_str = f" / R{t['budget']}" if t.get("budget") else ""
        sys.stdout.write(
            f"{color}  {t['name']}: R{t['spent']:.2f}{budget_str} ({t.get('status', 'N/A')}){RESET}\n"
        )
    sys.stdout.write("\n")


def format_txn_table(items):
    if not items:
        sys.stdout.write(f"{GRAY}  No transactions found.{RESET}\n")
        return

    sys.stdout.write("\n")
    sys.stdout.write(
        f"{GRAY}  {'Date':<12} {'Description':<32} {'Amount':>10}  Category{RESET}\n"
    )
    sys.stdout.write(f"{GRAY}  {'\u2500' * 70}{RESET}\n")

    for item in items:
        date_str = item["date"].isoformat()
        desc = item["description"]
        desc = (desc[:28] + "..") if len(desc) > 30 else desc.ljust(30)
        amount = f"R{abs(item['amount']):.2f}".rjust(10)
        color = RED if item["amount"] < 0 else GREEN
        sign = "-" if item["amount"] < 0 else "+"

        sys.stdout.write(
            f"  {date_str}  {desc}  {color}{sign}{amount}{RESET}  {CYAN}{item.get('category', '?')}{RESET}\n"
        )

    sys.stdout.write("\n")


def list_transactions(args, ctx):
    items = ctx.get_transactions_with_categories()

    if args:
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

    sys.stdout.write(f"{BOLD}{len(items)} transaction(s){RESET}")
    format_txn_table(items)

    total = sum(t["amount"] for t in items)
    sys.stdout.write(f"  {BOLD}Net: R{total:.2f}{RESET}\n")


def search_transactions(term, ctx):
    if not term:
        sys.stdout.write(f"{YELLOW}Usage: search <term>{RESET}\n")
        return

    items = ctx.get_transactions_with_categories()
    upper = term.upper()
    matches = [
        t for t in items
        if upper in t["description"].upper() or upper in clean_merchant_name(t["description"]).upper()
    ]

    sys.stdout.write(f'{BOLD}{len(matches)} match(es) for "{term}"{RESET}')
    format_txn_table(matches)

    if matches:
        total = sum(t["amount"] for t in matches)
        sys.stdout.write(f"  {BOLD}Total: R{total:.2f}{RESET}\n")


def show_category(name, ctx):
    if not name:
        sys.stdout.write(f"{YELLOW}Usage: category <name>{RESET}\n")
        return

    upper = name.upper()
    categories = db.get_categories(ctx.conn)
    cat = next((c for c in categories if c["name"] == upper), None)

    if not cat:
        names = ", ".join(c["name"] for c in categories)
        sys.stdout.write(f'{RED}Unknown category "{name}". Available: {names}{RESET}\n')
        return

    from .parser import calculate_traffic_light
    items = [t for t in ctx.get_transactions_with_categories() if t.get("category") == upper]
    spent = sum(abs(t["amount"]) for t in items)
    status = calculate_traffic_light(cat, spent, ctx.month_progress_percent)

    color = status_color(status)

    sys.stdout.write(f"\n{BOLD}{cat['name']}{RESET}\n")
    sys.stdout.write(f"  Budget: R{cat['budget']}  |  Spent: R{spent:.2f}  |  Status: {color}{status}{RESET}\n")

    if cat["budget"] > 0:
        pct = (spent / cat["budget"]) * 100
        disc = "Discretionary" if cat["discretionary"] else "Fixed bill"
        sys.stdout.write(f"  Used: {pct:.0f}% of budget  |  {disc}\n")

    format_txn_table(items)


def show_top_expenses(ctx):
    items = sorted(
        [t for t in ctx.get_transactions_with_categories() if t["amount"] < 0],
        key=lambda t: t["amount"],
    )[:TOP_EXPENSES_COUNT]

    sys.stdout.write(f"{BOLD}Top {TOP_EXPENSES_COUNT} Expenses{RESET}")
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
        sys.stdout.write(f"{GRAY}No spending data.{RESET}\n")
        return

    sys.stdout.write(f"\n{BOLD}Daily Spending{RESET}\n\n")

    week_total = 0
    week_num = 1
    max_amount = max(d["total"] for d in by_day.values())

    for i, day in enumerate(days):
        data = by_day[day]
        bar_len = round((data["total"] / max_amount) * 30) if max_amount > 0 else 0
        bar = "\u2588" * bar_len

        sys.stdout.write(
            f"  {day}  R{data['total']:>9.2f}  {CYAN}{bar}{RESET}  ({data['count']} txn)\n"
        )

        week_total += data["total"]

        if (i + 1) % 7 == 0 or i == len(days) - 1:
            sys.stdout.write(f"{YELLOW}  Week {week_num} total: R{week_total:.2f}{RESET}\n\n")
            week_total = 0
            week_num += 1

    grand_total = sum(abs(t["amount"]) for t in items)
    avg = grand_total / len(days)
    sys.stdout.write(f"  {BOLD}Daily average: R{avg:.2f}{RESET}\n")


def show_unmatched(ctx):
    items = [t for t in ctx.get_transactions_with_categories() if t.get("category") == "OTHER"]

    sys.stdout.write(f"{BOLD}{len(items)} unmatched transaction(s){RESET}")
    format_txn_table(items)

    if items:
        total = sum(abs(t["amount"]) for t in items)
        sys.stdout.write(f"  {BOLD}Total: R{total:.2f}{RESET}\n")
