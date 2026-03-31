import sys
import readline  # enables arrow keys and history in input()
from pathlib import Path
from . import db
from . import ollama_client as ollama
from .parser import load_statement, calculate_traffic_light
from .categorizer import categorize
from .reporter import build_totals
from .agent import handle_query, show_help
from .context import Context
from .commands import _enrich_totals

STATEMENTS_DIR = Path.home() / "Downloads"


def print_summary(ctx):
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


def recategorize(ctx):
    skip_key = db.get_setting(ctx.conn, "skip_key", "Ctrl+C")
    sys.stdout.write(f"\x1b[36mRe-categorizing transactions...\x1b[0m \x1b[90m(press {skip_key} to skip)\x1b[0m\n")

    db.clear_categorizations_for_statement(ctx.conn, ctx.statement_file)
    try:
        ctx.categorized_transactions = categorize(ctx.conn, ctx.transactions, ctx.statement_file)
    except KeyboardInterrupt:
        sys.stdout.write("\n\x1b[33m  Categorization skipped.\x1b[0m\n")
        ctx.categorized_transactions = [
            {"category": "OTHER", "confidence": 0.0} for _ in ctx.transactions
        ]

    categories = db.get_categories(ctx.conn)
    totals = build_totals(ctx.transactions, ctx.categorized_transactions)
    ctx.totals = _enrich_totals(totals, categories, ctx.month_progress_percent)

    sys.stdout.write(f"\x1b[32mDone. {len(ctx.transactions)} transactions re-categorized.\x1b[0m\n")
    print_summary(ctx)


def load_new_statement(ctx, file_path=None):
    base_salary = float(db.get_setting(ctx.conn, "base_salary", "0"))

    try:
        data = load_statement(ctx.conn, str(STATEMENTS_DIR), base_salary, file_path)
    except FileNotFoundError as e:
        sys.stdout.write(f"\x1b[31mFailed to load statement: {e}\x1b[0m\n")
        return

    ctx.transactions = data["transactions"]
    ctx.month_start = data["month_start"]
    ctx.month_progress_percent = data["month_progress_percent"]
    ctx.statement_file = data["file_name"]
    ctx.conversation_history = []

    sys.stdout.write(f"\x1b[36mLoaded {data['file_name']} ({len(data['transactions'])} transactions)\x1b[0m\n")

    skip_key = db.get_setting(ctx.conn, "skip_key", "Ctrl+C")
    sys.stdout.write(f"\x1b[36mCategorizing...\x1b[0m \x1b[90m(press {skip_key} to skip)\x1b[0m\n")

    try:
        ctx.categorized_transactions = categorize(ctx.conn, ctx.transactions, ctx.statement_file)
    except KeyboardInterrupt:
        sys.stdout.write("\n\x1b[33m  Categorization skipped.\x1b[0m\n")
        ctx.categorized_transactions = [
            {"category": "OTHER", "confidence": 0.0} for _ in ctx.transactions
        ]

    categories = db.get_categories(ctx.conn)
    totals = build_totals(ctx.transactions, ctx.categorized_transactions)
    ctx.totals = _enrich_totals(totals, categories, ctx.month_progress_percent)

    print_summary(ctx)


def prompt_loop(ctx):
    while True:
        try:
            user_input = input("\n\x1b[1m> \x1b[0m").strip()
        except (EOFError, KeyboardInterrupt):
            sys.stdout.write("\n\x1b[90mGoodbye!\x1b[0m\n")
            break

        if not user_input:
            continue

        if user_input.lower() in ("exit", "quit"):
            sys.stdout.write("\x1b[90mGoodbye!\x1b[0m\n")
            break

        try:
            result = handle_query(user_input, ctx)

            if result == "recategorize":
                recategorize(ctx)
            elif result == "load":
                import re
                file_arg = re.sub(r"^load\s*", "", user_input, flags=re.IGNORECASE).strip()
                load_new_statement(ctx, file_arg or None)
        except Exception as e:
            sys.stdout.write(f"\x1b[31mError: {e}\x1b[0m\n")


def main():
    sys.stdout.write("\n\x1b[1mStatement Processor\x1b[0m\n\n")

    # Init DB
    conn = db.get_connection()
    db.init_db(conn)

    # Check Ollama
    sys.stdout.write("\x1b[90mChecking Ollama...\x1b[0m\n")
    if not ollama.is_available(conn):
        sys.exit(1)

    model = db.get_setting(conn, "ollama_model", "mistral:latest")
    sys.stdout.write(f"\x1b[32mOllama ready ({model})\x1b[0m\n")

    # Build context
    ctx = Context(conn=conn)

    # Load statement
    file_arg = None
    for i, arg in enumerate(sys.argv):
        if arg == "--file" and i + 1 < len(sys.argv):
            file_arg = sys.argv[i + 1]

    load_new_statement(ctx, file_arg)

    # Enter REPL
    sys.stdout.write("\n\x1b[90mType 'help' for commands or ask a question.\x1b[0m\n")
    prompt_loop(ctx)

    conn.close()


if __name__ == "__main__":
    main()
