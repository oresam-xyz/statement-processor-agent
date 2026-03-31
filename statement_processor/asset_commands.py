import sys
from . import db
from . import ollama_client as ollama
from .formatting import BOLD, GREEN, GRAY, RESET, error, success, warning, subtle
from .llm_utils import extract_json_object


def list_assets(ctx):
    assets = db.get_assets(ctx.conn)

    if not assets:
        subtle('No assets tracked yet. Say something like "I have a car worth 200k" to add one.')
        return

    sys.stdout.write(f"\n{BOLD}Assets{RESET}\n\n")
    sys.stdout.write(f"{GRAY}  {'Name':<24} {'Value':>12} {'Outstanding':>14} {'Net Equity':>12}{RESET}\n")
    sys.stdout.write(f"{GRAY}  {'\u2500' * 66}{RESET}\n")

    total_value = 0
    total_outstanding = 0

    for a in assets:
        net = a["value"] - a["outstanding"]
        total_value += a["value"]
        total_outstanding += a["outstanding"]

        name = (a["name"][:22] + "..") if len(a["name"]) > 24 else a["name"].ljust(24)
        outstanding_str = f"R{a['outstanding']:>11,.2f}" if a["outstanding"] > 0 else f"{'\u2014':>12}"
        sys.stdout.write(f"  {name} R{a['value']:>11,.2f}  {outstanding_str}  {GREEN}R{net:>11,.2f}{RESET}\n")

    total_net = total_value - total_outstanding
    sys.stdout.write(f"{GRAY}  {'\u2500' * 66}{RESET}\n")
    sys.stdout.write(f"  {BOLD}{'Total Net Worth':<24} R{total_value:>11,.2f}  R{total_outstanding:>11,.2f}  {GREEN}R{total_net:>11,.2f}{RESET}\n\n")


def parse_and_apply_asset(input_text, ctx):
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
    parsed = extract_json_object(response)
    if not parsed:
        warning('Couldn\'t parse asset details. Try something like "I have a car worth 200k"')
        return

    action = parsed.get("action", "add").lower()
    name = parsed.get("name", "").strip()
    value = parsed.get("value", 0)
    outstanding = parsed.get("outstanding", 0)

    if action == "list":
        list_assets(ctx)
        return

    if not name:
        warning("Couldn't determine asset name.")
        return

    if action == "delete":
        count = db.delete_asset(ctx.conn, name)
        if count:
            success(f'Removed "{name}"')
        else:
            warning(f'No asset named "{name}" found.')
        return

    # For update, preserve existing outstanding if not specified in input
    if action == "update" and outstanding == 0:
        existing_asset = db.get_asset_by_name(ctx.conn, name)
        if existing_asset:
            outstanding = existing_asset["outstanding"]

    db.upsert_asset(ctx.conn, name, value, outstanding)
    net = value - outstanding
    outstanding_str = f", outstanding R{outstanding:,.2f}" if outstanding > 0 else ""
    success(f'{"Updated" if action == "update" else "Added"} "{name}": R{value:,.2f}{outstanding_str} (net R{net:,.2f})')


def asset_handler(args, ctx):
    if not args:
        list_assets(ctx)
    else:
        parse_and_apply_asset(args, ctx)


def networth_handler(ctx):
    assets = db.get_assets(ctx.conn)

    if not assets:
        subtle('No assets tracked. Say something like "I have a car worth 200k" to start.')
        return

    total_value = sum(a["value"] for a in assets)
    total_outstanding = sum(a["outstanding"] for a in assets)
    net_worth = total_value - total_outstanding

    sys.stdout.write(f"\n{BOLD}Net Worth{RESET}\n\n")
    for a in assets:
        net = a["value"] - a["outstanding"]
        sys.stdout.write(f"  {a['name']:<24} {GREEN}R{net:>11,.2f}{RESET}\n")
    sys.stdout.write(f"{GRAY}  {'\u2500' * 38}{RESET}\n")
    sys.stdout.write(f"  {BOLD}{'Total':<24}{RESET} {GREEN}{BOLD}R{net_worth:>11,.2f}{RESET}\n\n")
