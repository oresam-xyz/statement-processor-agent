import os
import sys
from datetime import date, datetime
from calendar import monthrange
from pathlib import Path
from . import db
from .formatting import GRAY, RESET


def get_most_recent_file(directory):
    files = [f for f in os.listdir(directory) if f.lower().startswith("statement-") and f.lower().endswith(".csv")]
    if not files:
        raise FileNotFoundError(f"No statement-*.csv files found in {directory}")
    return max(files, key=lambda f: os.stat(os.path.join(directory, f)).st_ctime)


def parse_date(date_str):
    year = int(date_str[0:4])
    month = int(date_str[4:6])
    day = int(date_str[6:8])
    return date(year, month, day)


def parse_csv(content):
    lines = [line for line in content.split("\n") if line.strip()]
    output = []

    has_header = len(lines) >= 3 and "OPEN BALANCE" in lines[2]
    has_footer = len(lines) >= 1 and "CLOSE BALANCE" in lines[-1]
    start = 3 if has_header else 0
    end = len(lines) - 1 if has_footer else len(lines)

    for i in range(start, end):
        columns = lines[i].split(",")
        if len(columns) < 6:
            continue

        desc = columns[5] if len(columns) > 5 else ""
        use_type = not desc or desc.strip().isdigit()

        output.append({
            "amount": float(columns[3]),
            "type": columns[4],
            "description": columns[4] if use_type else desc,
            "date": parse_date(columns[1]),
        })

    return output


def get_month_start(transactions, base_salary, month_start_day=0):
    # If user set a fixed month start day, use it
    if month_start_day > 0:
        if not transactions:
            today = date.today()
        else:
            latest = max(t["date"] for t in transactions)
            today = latest
        day = min(month_start_day, monthrange(today.year, today.month)[1])
        start = date(today.year, today.month, day)
        if start > today:
            # Roll back to previous month
            if today.month == 1:
                start = date(today.year - 1, 12, min(month_start_day, 31))
            else:
                prev_month = today.month - 1
                start = date(today.year, prev_month, min(month_start_day, monthrange(today.year, prev_month)[1]))
        return start

    # Auto-detect from salary transaction
    if base_salary > 0:
        sorted_txns = sorted(transactions, key=lambda t: t["date"], reverse=True)
        salary_txn = next(
            (t for t in sorted_txns if "SALARY" in t["description"].upper() and t["amount"] >= base_salary),
            None,
        )
        if salary_txn:
            return salary_txn["date"]

    # Default to 1st of the month of the latest transaction
    if not transactions:
        today = date.today()
        return date(today.year, today.month, 1)
    latest = max(t["date"] for t in transactions)
    return date(latest.year, latest.month, 1)


def progress_through_month(month_start):
    today = date.today()
    days_progress = (today - month_start).days
    days_in_month = monthrange(month_start.year, month_start.month)[1]
    return (days_progress / days_in_month) * 100


def calculate_traffic_light(category, spent, month_progress_pct):
    if not category["discretionary"]:
        return "BILL"

    adjusted_budget = (category["budget"] * month_progress_pct) / 100
    budget_tolerance = (category["budget"] * 10) / 100
    orange_boundary = max(adjusted_budget - budget_tolerance, 0)
    red_boundary = min(adjusted_budget + budget_tolerance, category["budget"])

    if spent <= orange_boundary:
        return "GREEN"
    if spent >= red_boundary:
        return "RED"
    return "ORANGE"


def load_statement(conn, statements_dir, base_salary, file_path=None, month_start_day=0):
    file_name = file_path or get_most_recent_file(statements_dir)
    full_path = os.path.join(statements_dir, file_name)

    with open(full_path) as f:
        content = f.read()

    transactions = parse_csv(content)

    # Deduplicate within the file (matches DB UNIQUE(date, amount, description) constraint)
    seen = set()
    deduped = []
    for t in transactions:
        key = (t["date"].isoformat(), t["amount"], t["description"])
        if key not in seen:
            seen.add(key)
            deduped.append(t)
    transactions = deduped

    # Insert into DB (dedup via UNIQUE constraint)
    new_count, dup_count = db.insert_transactions(conn, file_name, transactions)

    if dup_count > 0:
        sys.stdout.write(f"{GRAY}{dup_count} transaction(s) previously seen{RESET}\n")

    month_start = get_month_start(transactions, base_salary, month_start_day)
    month_progress_pct = progress_through_month(month_start)

    return {
        "file_name": file_name,
        "transactions": transactions,
        "month_start": month_start,
        "month_progress_percent": month_progress_pct,
    }
