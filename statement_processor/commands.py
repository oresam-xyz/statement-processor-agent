import sys
import os
from pathlib import Path
from . import db
from .search import clean_merchant_name
from .parser import calculate_traffic_light
from .reporter import build_totals


def show_summary(ctx):
    sys.stdout.write("\n\x1b[1m--- Budget Summary ---\x1b[0m\n\n")
    for t in ctx.totals:
        color = {
            "GREEN": "\x1b[32m",
            "ORANGE": "\x1b[33m",
            "RED": "\x1b[31m",
            "BILL": "\x1b[36m",
        }.get(t.get("status"), "\x1b[90m")

        budget_str = f" / R{t['budget']}" if t.get("budget") else ""
        sys.stdout.write(
            f"{color}  {t['name']}: R{t['spent']:.2f}{budget_str} ({t.get('status', 'N/A')})\x1b[0m\n"
        )
    sys.stdout.write("\n")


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


def list_assets(ctx):
    assets = db.get_assets(ctx.conn)

    if not assets:
        sys.stdout.write("\x1b[90mNo assets tracked yet. Say something like \"I have a car worth 200k\" to add one.\x1b[0m\n")
        return

    sys.stdout.write("\n\x1b[1mAssets\x1b[0m\n\n")
    sys.stdout.write(f"\x1b[90m  {'Name':<24} {'Value':>12} {'Outstanding':>14} {'Net Equity':>12}\x1b[0m\n")
    sys.stdout.write(f"\x1b[90m  {'─' * 66}\x1b[0m\n")

    total_value = 0
    total_outstanding = 0

    for a in assets:
        net = a["value"] - a["outstanding"]
        total_value += a["value"]
        total_outstanding += a["outstanding"]

        name = (a["name"][:22] + "..") if len(a["name"]) > 24 else a["name"].ljust(24)
        outstanding_str = f"R{a['outstanding']:>11,.2f}" if a["outstanding"] > 0 else f"{'—':>12}"
        sys.stdout.write(f"  {name} R{a['value']:>11,.2f}  {outstanding_str}  \x1b[32mR{net:>11,.2f}\x1b[0m\n")

    total_net = total_value - total_outstanding
    sys.stdout.write(f"\x1b[90m  {'─' * 66}\x1b[0m\n")
    sys.stdout.write(f"  \x1b[1m{'Total Net Worth':<24} R{total_value:>11,.2f}  R{total_outstanding:>11,.2f}  \x1b[32mR{total_net:>11,.2f}\x1b[0m\n\n")


def parse_and_apply_asset(input_text, ctx):
    import re, json
    from . import ollama_client as ollama

    existing = db.get_assets(ctx.conn)
    existing_names = [a["name"] for a in existing]
    names_hint = f"\nExisting assets: {', '.join(existing_names)}" if existing_names else ""

    messages = [
        {
            "role": "system",
            "content": f"""Extract the asset information from the user's message.
Return ONLY valid JSON with these fields:
- "action": one of "add", "update", "delete", "list"
- "name": the asset name (e.g. "VW Polo", "Savings Account", "Apartment"), or "" for list
- "value": the total value as a number (convert shorthand: 110k = 110000, 1.5m = 1500000), or 0 for delete/list
- "outstanding": the remaining/outstanding/owed amount as a number, or 0 if not mentioned

Use "list" when the user wants to view/see/show their assets.
For updates, match to an existing asset name if possible.{names_hint}

Examples:
"What are my assets?" -> {{"action": "list", "name": "", "value": 0, "outstanding": 0}}
"Show my assets" -> {{"action": "list", "name": "", "value": 0, "outstanding": 0}}
"I have a VW Polo worth 110k" -> {{"action": "add", "name": "VW Polo", "value": 110000, "outstanding": 0}}
"Update my savings to 80k" -> {{"action": "update", "name": "Savings Account", "value": 80000, "outstanding": 0}}
"I have an apartment worth 800k and 200k remaining" -> {{"action": "add", "name": "Apartment", "value": 800000, "outstanding": 200000}}
"Remove my VW Polo" -> {{"action": "delete", "name": "VW Polo", "value": 0, "outstanding": 0}}""",
        },
        {"role": "user", "content": input_text},
    ]

    response = ollama.chat(ctx.conn, messages, stream=False)
    json_match = re.search(r"\{[\s\S]*\}", response)
    if not json_match:
        sys.stdout.write("\x1b[33mCouldn't parse asset details. Try something like \"I have a car worth 200k\"\x1b[0m\n")
        return

    try:
        parsed = json.loads(json_match.group(0))
    except json.JSONDecodeError:
        sys.stdout.write("\x1b[33mCouldn't parse asset details. Try something like \"I have a car worth 200k\"\x1b[0m\n")
        return

    action = parsed.get("action", "add").lower()
    name = parsed.get("name", "").strip()
    value = parsed.get("value", 0)
    outstanding = parsed.get("outstanding", 0)

    if action == "list":
        list_assets(ctx)
        return

    if not name:
        sys.stdout.write("\x1b[33mCouldn't determine asset name.\x1b[0m\n")
        return

    if action == "delete":
        count = db.delete_asset(ctx.conn, name)
        if count:
            sys.stdout.write(f"\x1b[32mRemoved \"{name}\"\x1b[0m\n")
        else:
            sys.stdout.write(f"\x1b[33mNo asset named \"{name}\" found.\x1b[0m\n")
        return

    # For update, preserve existing outstanding if not specified in input
    if action == "update" and outstanding == 0:
        existing_asset = db.get_asset_by_name(ctx.conn, name)
        if existing_asset:
            outstanding = existing_asset["outstanding"]

    db.upsert_asset(ctx.conn, name, value, outstanding)
    net = value - outstanding
    outstanding_str = f", outstanding R{outstanding:,.2f}" if outstanding > 0 else ""
    sys.stdout.write(f"\x1b[32m{'Updated' if action == 'update' else 'Added'} \"{name}\": R{value:,.2f}{outstanding_str} (net R{net:,.2f})\x1b[0m\n")


def asset_handler(args, ctx):
    if not args:
        list_assets(ctx)
    else:
        parse_and_apply_asset(args, ctx)


def networth_handler(ctx):
    assets = db.get_assets(ctx.conn)

    if not assets:
        sys.stdout.write("\x1b[90mNo assets tracked. Say something like \"I have a car worth 200k\" to start.\x1b[0m\n")
        return

    total_value = sum(a["value"] for a in assets)
    total_outstanding = sum(a["outstanding"] for a in assets)
    net_worth = total_value - total_outstanding

    sys.stdout.write(f"\n\x1b[1mNet Worth\x1b[0m\n\n")
    for a in assets:
        net = a["value"] - a["outstanding"]
        sys.stdout.write(f"  {a['name']:<24} \x1b[32mR{net:>11,.2f}\x1b[0m\n")
    sys.stdout.write(f"\x1b[90m  {'─' * 38}\x1b[0m\n")
    sys.stdout.write(f"  \x1b[1m{'Total':<24}\x1b[0m \x1b[32m\x1b[1mR{net_worth:>11,.2f}\x1b[0m\n\n")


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
        sys.stdout.write(f"\x1b[32m  ✓ Deleted {txn_count} transactions, {asset_count} assets, and all learned keywords.\x1b[0m\n")
    elif has_transactions and has_confirm:
        count = db.clear_all_transactions(ctx.conn)
        sys.stdout.write(f"\x1b[32m  ✓ Deleted {count} transactions and their categorizations.\x1b[0m\n")
    elif has_assets and has_confirm:
        count = db.clear_all_assets(ctx.conn)
        sys.stdout.write(f"\x1b[32m  ✓ Deleted {count} assets.\x1b[0m\n")
    elif has_everything:
        sys.stdout.write("\x1b[33m  ⚠  This will delete ALL transactions, categorizations, assets, and learned keywords.\x1b[0m\n")
        sys.stdout.write("  Type '\x1b[1mreset everything confirm\x1b[0m' to proceed.\n")
    elif has_transactions:
        sys.stdout.write("\x1b[33m  ⚠  This will delete ALL transactions and categorizations.\x1b[0m\n")
        sys.stdout.write("  Type '\x1b[1mreset transactions confirm\x1b[0m' to proceed.\n")
    elif has_assets:
        sys.stdout.write("\x1b[33m  ⚠  This will delete ALL assets.\x1b[0m\n")
        sys.stdout.write("  Type '\x1b[1mreset assets confirm\x1b[0m' to proceed.\n")
    else:
        sys.stdout.write("\x1b[33m  Usage: reset transactions | reset assets | reset everything\x1b[0m\n")


def settings_handler(args, ctx):
    # If args looks like natural language (>2 words), just show settings
    word_count = len(args.strip().split())
    if not args.strip() or word_count > 2:
        settings = db.get_all_settings(ctx.conn)
        if not settings:
            sys.stdout.write("\x1b[33m  No settings found.\x1b[0m\n")
            return
        sys.stdout.write("\n\x1b[1m  Settings\x1b[0m\n\x1b[90m  ─────────────────────────────────────\x1b[0m\n")
        for s in settings:
            sys.stdout.write(f"  \x1b[36m{s['key']:<25}\x1b[0m {s['value']}\n")
        sys.stdout.write("\n")
        return

    parts = args.strip().split(None, 1)
    if len(parts) < 2:
        sys.stdout.write("\x1b[33m  Usage: settings <key> <value>\x1b[0m\n")
        return

    key, value = parts
    existing = db.get_all_settings(ctx.conn)
    known_keys = {s["key"] for s in existing}
    if key not in known_keys:
        sys.stdout.write(f"\x1b[33m  Unknown setting '{key}'. Known settings: {', '.join(sorted(known_keys))}\x1b[0m\n")
        return

    db.set_setting(ctx.conn, key, value)
    sys.stdout.write(f"\x1b[32m  ✓ Updated {key} = {value}\x1b[0m\n")


def _enrich_totals(totals, categories, month_progress_pct):
    for t in totals:
        cat = next((c for c in categories if c["name"] == t["name"]), None)
        t["budget"] = cat["budget"] if cat else None
        t["status"] = calculate_traffic_light(cat, t["spent"], month_progress_pct) if cat else "N/A"
    return totals
