import sys
import datetime
from pathlib import Path
from . import db
from .formatting import BOLD, CYAN, GRAY, GREEN, YELLOW, RESET, error, success, warning


def update_budget(args, ctx):
    if not args:
        warning("Usage: budget <category> <amount>")
        return

    parts = args.strip().split()
    try:
        amount = float(parts[-1])
        cat_name = " ".join(parts[:-1]).upper()
    except (ValueError, IndexError):
        warning("Usage: budget <category> <amount>")
        return

    if not cat_name:
        warning("Usage: budget <category> <amount>")
        return

    categories = db.get_categories(ctx.conn)
    cat = next((c for c in categories if c["name"] == cat_name), None)
    if not cat:
        names = ", ".join(c["name"] for c in categories)
        error(f'Unknown category "{cat_name}". Available: {names}')
        return

    db.update_category_budget(ctx.conn, cat_name, amount)
    ctx.rebuild_totals()

    success(f"Updated {cat_name} budget to R{amount}")


def add_category_cmd(name, ctx):
    if not name:
        warning("Usage: addcategory <name>")
        return

    upper = name.upper()
    categories = db.get_categories(ctx.conn)
    if any(c["name"] == upper for c in categories):
        warning(f'Category "{upper}" already exists.')
        return

    db.add_category(ctx.conn, upper, budget=0, discretionary=True)

    success(f'Added category "{upper}" (budget: R0, discretionary)')
    sys.stdout.write(f'{GRAY}Use "budget {upper} <amount>" to set a budget, or "reclassify <merchant> {upper}" to assign transactions.{RESET}\n')


def export_report(ctx):
    if not ctx.totals:
        error("No statement loaded.")
        return

    lines = [
        f"Statement Report: {ctx.statement_file}",
        f"Generated: {datetime.datetime.now().isoformat()}",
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

    success(f"Report saved to {out_path}")


def reset_handler(args, ctx):
    words = args.strip().lower().split()
    has_confirm = "confirm" in words
    has_transactions = "transactions" in words
    has_assets = "assets" in words
    has_everything = "everything" in words or "all" in words

    if has_everything and has_confirm:
        txn_count = db.clear_all_transactions(ctx.conn)
        asset_count = db.clear_all_assets(ctx.conn)
        db.clear_all_keywords(ctx.conn)
        success(f"  \u2713 Deleted {txn_count} transactions, {asset_count} assets, and all learned keywords.")
    elif has_transactions and has_confirm:
        count = db.clear_all_transactions(ctx.conn)
        success(f"  \u2713 Deleted {count} transactions and their categorizations.")
    elif has_assets and has_confirm:
        count = db.clear_all_assets(ctx.conn)
        success(f"  \u2713 Deleted {count} assets.")
    elif has_everything:
        warning("  \u26a0  This will delete ALL transactions, categorizations, assets, and learned keywords.")
        sys.stdout.write(f"  Type '{BOLD}reset everything confirm{RESET}' to proceed.\n")
    elif has_transactions:
        warning("  \u26a0  This will delete ALL transactions and categorizations.")
        sys.stdout.write(f"  Type '{BOLD}reset transactions confirm{RESET}' to proceed.\n")
    elif has_assets:
        warning("  \u26a0  This will delete ALL assets.")
        sys.stdout.write(f"  Type '{BOLD}reset assets confirm{RESET}' to proceed.\n")
    else:
        warning("  Usage: reset transactions | reset assets | reset everything")


def settings_handler(args, ctx):
    word_count = len(args.strip().split())
    if not args.strip() or word_count > 2:
        settings = db.get_all_settings(ctx.conn)
        if not settings:
            warning("  No settings found.")
            return
        sys.stdout.write(f"\n{BOLD}  Settings{RESET}\n{GRAY}  \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500{RESET}\n")
        for s in settings:
            sys.stdout.write(f"  {CYAN}{s['key']:<25}{RESET} {s['value']}\n")
        sys.stdout.write("\n")
        return

    parts = args.strip().split(None, 1)
    if len(parts) < 2:
        warning("  Usage: settings <key> <value>")
        return

    key, value = parts
    existing = db.get_all_settings(ctx.conn)
    known_keys = {s["key"] for s in existing}
    if key not in known_keys:
        warning(f"  Unknown setting '{key}'. Known settings: {', '.join(sorted(known_keys))}")
        return

    db.set_setting(ctx.conn, key, value)
    success(f"  \u2713 Updated {key} = {value}")
