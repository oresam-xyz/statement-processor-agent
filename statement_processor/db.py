import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "statement_processor.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL UNIQUE,
    budget        REAL NOT NULL DEFAULT 0,
    discretionary INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS category_keywords (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    keyword     TEXT NOT NULL,
    UNIQUE(category_id, keyword)
);

CREATE TABLE IF NOT EXISTS transactions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    statement_file TEXT NOT NULL,
    date           TEXT NOT NULL,
    amount         REAL NOT NULL,
    type           TEXT,
    description    TEXT NOT NULL,
    UNIQUE(date, amount, description)
);

CREATE TABLE IF NOT EXISTS categorizations (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id INTEGER NOT NULL UNIQUE REFERENCES transactions(id) ON DELETE CASCADE,
    category       TEXT NOT NULL,
    confidence     REAL NOT NULL DEFAULT 0.0,
    resolved_via   TEXT
);

CREATE TABLE IF NOT EXISTS assets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    value       REAL NOT NULL DEFAULT 0,
    outstanding REAL NOT NULL DEFAULT 0,
    updated_at  TEXT NOT NULL DEFAULT (date('now'))
);

CREATE INDEX IF NOT EXISTS idx_transactions_statement ON transactions(statement_file);
CREATE INDEX IF NOT EXISTS idx_categorizations_category ON categorizations(category);
"""

DEFAULT_SETTINGS = {
    "base_salary": "0",
    "ollama_base_url": "http://localhost:11434",
    "ollama_model": "mistral:latest",
    "ollama_temperature": "0.3",
    "month_start_day": "0",
    "skip_key": "Ctrl+C",
}

DEFAULT_CATEGORIES = [
    ("RENT", 0, False),
    ("CAR INSURANCE", 0, False),
    ("INTERNET", 0, False),
    ("GYM", 0, False),
    ("FOOD", 0, True),
    ("PETROL", 0, True),
    ("AIRTIME & DATA", 0, True),
    ("OTHER", 0, True),
    ("MASSAGE", 0, True),
    ("EDUCATION", 0, True),
    ("TRANSFER", 0, False),
    ("INCOME", 0, False),
    ("BANK FEES", 0, False),
]


def get_connection(db_path=None):
    path = db_path or DB_PATH
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    return conn


def _create_schema(conn):
    conn.executescript(SCHEMA)


def _seed_settings(conn):
    count = conn.execute("SELECT COUNT(*) FROM settings").fetchone()[0]
    if count == 0:
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))


def _seed_categories(conn):
    cat_count = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
    if cat_count == 0:
        for name, budget, disc in DEFAULT_CATEGORIES:
            conn.execute(
                "INSERT OR IGNORE INTO categories (name, budget, discretionary) VALUES (?, ?, ?)",
                (name, budget, int(disc)),
            )


def init_db(conn):
    _create_schema(conn)
    _seed_settings(conn)
    _seed_categories(conn)
    conn.commit()


# --- Settings ---

def get_setting(conn, key, default=None):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row else default


def set_setting(conn, key, value):
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        (key, str(value)),
    )
    conn.commit()


def get_all_settings(conn):
    rows = conn.execute("SELECT key, value FROM settings ORDER BY key").fetchall()
    return [dict(r) for r in rows]


# --- Categories ---

def get_categories(conn):
    rows = conn.execute("SELECT id, name, budget, discretionary FROM categories").fetchall()

    # Bulk fetch all keywords in one query (avoids N+1)
    keyword_rows = conn.execute(
        "SELECT category_id, keyword FROM category_keywords"
    ).fetchall()
    keywords_by_cat = {}
    for kr in keyword_rows:
        keywords_by_cat.setdefault(kr["category_id"], []).append(kr["keyword"])

    result = []
    for row in rows:
        result.append({
            "id": row["id"],
            "name": row["name"],
            "budget": row["budget"],
            "discretionary": bool(row["discretionary"]),
            "descriptions": keywords_by_cat.get(row["id"], []),
        })
    return result


def get_category_by_name(conn, name):
    cats = get_categories(conn)
    for c in cats:
        if c["name"] == name:
            return c
    return None


def add_category(conn, name, budget=0, discretionary=True):
    cursor = conn.execute(
        "INSERT OR IGNORE INTO categories (name, budget, discretionary) VALUES (?, ?, ?)",
        (name, budget, int(discretionary)),
    )
    conn.commit()
    if cursor.lastrowid:
        return cursor.lastrowid
    row = conn.execute("SELECT id FROM categories WHERE name = ?", (name,)).fetchone()
    return row["id"]


def update_category_budget(conn, name, budget):
    conn.execute("UPDATE categories SET budget = ? WHERE name = ?", (budget, name))
    conn.commit()


def add_keyword(conn, category_name, keyword):
    row = conn.execute("SELECT id FROM categories WHERE name = ?", (category_name,)).fetchone()
    if not row:
        return
    conn.execute(
        "INSERT OR IGNORE INTO category_keywords (category_id, keyword) VALUES (?, ?)",
        (row["id"], keyword),
    )
    conn.commit()


def match_by_keyword(conn, description):
    categories = get_categories(conn)
    for cat in categories:
        for kw in cat["descriptions"]:
            if kw in description:
                return cat["name"]
    return None


# --- Transactions ---

def insert_transactions(conn, statement_file, transactions):
    new_count = 0
    for txn in transactions:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO transactions (statement_file, date, amount, type, description) VALUES (?, ?, ?, ?, ?)",
            (statement_file, txn["date"].isoformat(), txn["amount"], txn.get("type"), txn["description"]),
        )
        if cursor.rowcount > 0:
            new_count += 1
    conn.commit()
    dup_count = len(transactions) - new_count
    return new_count, dup_count


def get_transaction_ids_for_statement(conn, statement_file):
    rows = conn.execute(
        "SELECT id FROM transactions WHERE statement_file = ? ORDER BY id",
        (statement_file,),
    ).fetchall()
    return [r["id"] for r in rows]


# --- Categorizations ---

def get_cached_categorizations(conn, statement_file):
    rows = conn.execute(
        """SELECT c.transaction_id, c.category, c.confidence, c.resolved_via
           FROM categorizations c
           JOIN transactions t ON c.transaction_id = t.id
           WHERE t.statement_file = ?
           ORDER BY t.id""",
        (statement_file,),
    ).fetchall()
    if not rows:
        return None
    return [dict(r) for r in rows]


def save_categorizations(conn, items):
    for item in items:
        conn.execute(
            """INSERT OR REPLACE INTO categorizations (transaction_id, category, confidence, resolved_via)
               VALUES (?, ?, ?, ?)""",
            (item["transaction_id"], item["category"], item["confidence"], item.get("resolved_via")),
        )
    conn.commit()


def update_categorization(conn, transaction_id, category, confidence, resolved_via):
    save_categorizations(conn, [{
        "transaction_id": transaction_id,
        "category": category,
        "confidence": confidence,
        "resolved_via": resolved_via,
    }])


def clear_categorizations_for_statement(conn, statement_file):
    conn.execute(
        """DELETE FROM categorizations WHERE transaction_id IN
           (SELECT id FROM transactions WHERE statement_file = ?)""",
        (statement_file,),
    )
    conn.commit()


# --- Assets ---

def get_assets(conn):
    rows = conn.execute("SELECT id, name, value, outstanding, updated_at FROM assets ORDER BY value DESC").fetchall()
    return [dict(r) for r in rows]


def get_asset_by_name(conn, name):
    row = conn.execute("SELECT id, name, value, outstanding, updated_at FROM assets WHERE UPPER(name) = UPPER(?)", (name,)).fetchone()
    return dict(row) if row else None


def upsert_asset(conn, name, value, outstanding=0):
    conn.execute(
        """INSERT INTO assets (name, value, outstanding, updated_at) VALUES (?, ?, ?, date('now'))
           ON CONFLICT(name) DO UPDATE SET value = excluded.value, outstanding = excluded.outstanding, updated_at = date('now')""",
        (name, value, outstanding),
    )
    conn.commit()


def delete_asset(conn, name):
    cursor = conn.execute("DELETE FROM assets WHERE UPPER(name) = UPPER(?)", (name,))
    conn.commit()
    return cursor.rowcount


def clear_all_assets(conn):
    cursor = conn.execute("DELETE FROM assets")
    conn.commit()
    return cursor.rowcount


def clear_all_transactions(conn):
    conn.execute("DELETE FROM categorizations")
    cursor = conn.execute("DELETE FROM transactions")
    conn.commit()
    return cursor.rowcount


def clear_all_keywords(conn):
    conn.execute("DELETE FROM category_keywords")
    conn.commit()
