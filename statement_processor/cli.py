import re
import sys
import readline  # enables arrow keys and history in input()
from pathlib import Path
from . import db
from . import ollama_client as ollama
from .parser import load_statement
from .categorizer import categorize
from .agent import handle_query, show_help, ACTION_RECATEGORIZE, ACTION_LOAD
from .context import Context
from .commands import show_summary
from .formatting import BOLD, GRAY, GREEN, CYAN, RED, YELLOW, RESET

STATEMENTS_DIR = Path.home() / "Downloads"


def _run_categorization(ctx):
    """Run categorization with KeyboardInterrupt handling."""
    skip_key = db.get_setting(ctx.conn, "skip_key", "Ctrl+C")
    sys.stdout.write(f"{CYAN}Categorizing...{RESET} {GRAY}(press {skip_key} to skip){RESET}\n")

    try:
        ctx.categorized_transactions = categorize(ctx.conn, ctx.transactions, ctx.statement_file)
    except KeyboardInterrupt:
        sys.stdout.write(f"\n{YELLOW}  Categorization skipped.{RESET}\n")
        ctx.categorized_transactions = [
            {"category": "OTHER", "confidence": 0.0} for _ in ctx.transactions
        ]

    ctx.rebuild_totals()


def recategorize(ctx):
    sys.stdout.write(f"{CYAN}Re-categorizing transactions...{RESET} ")
    db.clear_categorizations_for_statement(ctx.conn, ctx.statement_file)
    _run_categorization(ctx)
    sys.stdout.write(f"{GREEN}Done. {len(ctx.transactions)} transactions re-categorized.{RESET}\n")
    show_summary(ctx)


def load_new_statement(ctx, file_path=None):
    base_salary = float(db.get_setting(ctx.conn, "base_salary", "0"))
    month_start_day = int(db.get_setting(ctx.conn, "month_start_day", "0"))

    try:
        data = load_statement(ctx.conn, str(STATEMENTS_DIR), base_salary, file_path, month_start_day)
    except FileNotFoundError as e:
        sys.stdout.write(f"{RED}Failed to load statement: {e}{RESET}\n")
        return

    ctx.transactions = data["transactions"]
    ctx.month_start = data["month_start"]
    ctx.month_progress_percent = data["month_progress_percent"]
    ctx.statement_file = data["file_name"]
    ctx.conversation_history = []

    sys.stdout.write(f"{CYAN}Loaded {data['file_name']} ({len(data['transactions'])} transactions){RESET}\n")
    _run_categorization(ctx)
    show_summary(ctx)


def prompt_loop(ctx):
    while True:
        try:
            user_input = input(f"\n{BOLD}> {RESET}").strip()
        except (EOFError, KeyboardInterrupt):
            sys.stdout.write(f"\n{GRAY}Goodbye!{RESET}\n")
            break

        if not user_input:
            continue

        if user_input.lower() in ("exit", "quit"):
            sys.stdout.write(f"{GRAY}Goodbye!{RESET}\n")
            break

        try:
            result = handle_query(user_input, ctx)

            if result == ACTION_RECATEGORIZE:
                recategorize(ctx)
            elif result == ACTION_LOAD:
                file_arg = re.sub(r"^load\s*", "", user_input, flags=re.IGNORECASE).strip()
                load_new_statement(ctx, file_arg or None)
        except Exception as e:
            sys.stdout.write(f"{RED}Error: {e}{RESET}\n")


def main():
    sys.stdout.write(f"\n{BOLD}Statement Processor{RESET}\n\n")

    conn = db.get_connection()
    db.init_db(conn)

    sys.stdout.write(f"{GRAY}Checking Ollama...{RESET}\n")
    if not ollama.is_available(conn):
        sys.exit(1)

    model = db.get_setting(conn, "ollama_model", "mistral:latest")
    sys.stdout.write(f"{GREEN}Ollama ready ({model}){RESET}\n")

    ctx = Context(conn=conn)

    file_arg = None
    for i, arg in enumerate(sys.argv):
        if arg == "--file" and i + 1 < len(sys.argv):
            file_arg = sys.argv[i + 1]

    load_new_statement(ctx, file_arg)

    sys.stdout.write(f"\n{GRAY}Type 'help' for commands or ask a question.{RESET}\n")
    prompt_loop(ctx)

    conn.close()


if __name__ == "__main__":
    main()
