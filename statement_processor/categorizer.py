import sys
from . import db
from . import ollama_client as ollama
from .search import search_merchant, clean_merchant_name, SearchBlockedError

BATCH_SIZE = 40


def batch_categorize(conn, transactions, categories):
    all_results = []

    for offset in range(0, len(transactions), BATCH_SIZE):
        chunk = transactions[offset:offset + BATCH_SIZE]
        chunk_num = offset // BATCH_SIZE + 1
        total_chunks = (len(transactions) + BATCH_SIZE - 1) // BATCH_SIZE
        processed = min(offset + BATCH_SIZE, len(transactions))
        uncategorized = sum(1 for r in all_results if r["category"] == "OTHER")
        sys.stdout.write(
            f"\x1b[90m  Batch {chunk_num}/{total_chunks} ({processed}/{len(transactions)} processed, {uncategorized} uncategorized)...\x1b[0m\n"
        )

        results = batch_categorize_chunk(conn, chunk, categories)

        for r in results:
            r["index"] = r["index"] + offset
            all_results.append(r)

    final_uncategorized = sum(1 for r in all_results if r["category"] == "OTHER")
    sys.stdout.write(
        f"\x1b[90m  Done: {len(all_results)} processed, {final_uncategorized} uncategorized\x1b[0m\n"
    )
    return all_results


def batch_categorize_chunk(conn, transactions, categories):
    category_descriptions = "\n".join(
        f"- {c['name']}: budget R{c['budget']}, {'discretionary' if c['discretionary'] else 'fixed bill'}"
        for c in categories
    )

    txn_list = "\n".join(
        f"{i + 1}. [{t.get('type', '')}] \"{t['description']}\" | R{abs(t['amount']):.2f} | {'credit' if t['amount'] > 0 else 'debit'}"
        for i, t in enumerate(transactions)
    )

    messages = [
        {
            "role": "system",
            "content": f"""You are a financial transaction categorizer for a South African bank account.

Given a list of bank transactions, assign each to exactly one of these categories:
{category_descriptions}

Respond ONLY with a valid JSON array. Each element must have:
{{"index": <1-based number>, "category": "<CATEGORY_NAME>", "confidence": <0.0-1.0>}}

Rules:
- Restaurants, coffee shops, groceries, takeout → FOOD
- Petrol/fuel stations → PETROL
- Mobile/phone top-ups, data purchases → AIRTIME & DATA
- Gym, fitness → GYM
- Internet/wifi/fibre → INTERNET
- Vehicle insurance → CAR INSURANCE
- Rent, property payments → RENT
- Salary/income (type "SALARY") → set category to "INCOME"
- Internal transfers between own accounts (type "IB Transfer to", "IB TRANSFER FROM") → set category to "TRANSFER"
- Payments to people (type "IB PAYMENT TO", "IB PAYMENT FROM") → set category to "OTHER" unless clearly rent
- Bank fees (type "FIXED MONTHLY FEE") → set category to "BANK FEES"
- KwikSpar, Woolworths, Pick n Pay, Checkers, Spar → FOOD (these are grocery stores)
- If unsure, use OTHER
- ONLY use category names from the list above, plus INCOME, TRANSFER, and BANK FEES
- The [type] field indicates the bank's transaction type — use it to help classify""",
        },
        {
            "role": "user",
            "content": f"Categorize these transactions:\n{txn_list}",
        },
    ]

    import re, json
    response = ollama.chat(conn, messages, stream=False)
    json_match = re.search(r"\[[\s\S]*\]", response)
    if not json_match:
        raise ValueError("LLM did not return valid JSON array")

    return json.loads(json_match.group(0))


def resolve_unknowns(conn, transactions, categorized, categories):
    unknowns = [c for c in categorized if c["confidence"] < 0.6 or c["category"] == "OTHER"]

    if not unknowns:
        return categorized

    # Deduplicate by cleaned merchant name
    merchant_map = {}
    for item in unknowns:
        idx = item["index"] - 1
        if idx < 0 or idx >= len(transactions):
            continue
        txn = transactions[idx]
        cleaned = clean_merchant_name(txn["description"])
        if not cleaned or len(cleaned) < 3:
            continue
        merchant_map.setdefault(cleaned, []).append(item)

    unique_merchants = list(merchant_map.keys())
    sys.stdout.write(
        f"\x1b[33mSearching for {len(unique_merchants)} unique merchant(s) (from {len(unknowns)} transactions)...\x1b[0m\n"
    )

    category_names = [c["name"] for c in categories]

    for merchant in unique_merchants:
        items = merchant_map[merchant]
        txn = transactions[items[0]["index"] - 1]

        try:
            search_result = search_merchant(txn["description"])
        except SearchBlockedError:
            sys.stdout.write(
                "\x1b[33mSearch blocked — skipping web lookups for remaining merchants.\x1b[0m\n"
            )
            break
        if not search_result:
            continue

        messages = [
            {
                "role": "system",
                "content": f"You are a financial transaction categorizer. Respond with ONLY the category name, nothing else. Categories: {', '.join(category_names)}",
            },
            {
                "role": "user",
                "content": f'Transaction: "{txn["description"]}" (R{abs(txn["amount"]):.2f})\nWeb search for "{search_result["query"]}" returned: "{search_result["result"]}"\nWhat category is this?',
            },
        ]

        try:
            category = ollama.chat(conn, messages, stream=False).strip().upper()
            if category in category_names:
                for item in items:
                    item["category"] = category
                    item["confidence"] = 0.8
                    item["resolved_via"] = "web_search"
        except Exception:
            pass

    return categorized


def get_unresolved(transactions, categorized):
    return [
        {
            "index": c["index"],
            "description": transactions[c["index"] - 1]["description"] if c["index"] - 1 < len(transactions) else "?",
            "amount": transactions[c["index"] - 1]["amount"] if c["index"] - 1 < len(transactions) else 0,
            "current_category": c["category"],
        }
        for c in categorized
        if c["confidence"] < 0.6 or c["category"] == "OTHER"
    ]


def learn_mapping(conn, description, category_name):
    cat = db.get_category_by_name(conn, category_name)
    if not cat:
        return

    cleaned = clean_merchant_name(description)
    if not cleaned or len(cleaned) < 4 or cleaned in cat["descriptions"]:
        return

    db.add_keyword(conn, category_name, cleaned)


def categorize(conn, transactions, statement_file):
    # Check cache — compare against DB row count (not raw parsed count,
    # which may include intra-file duplicates dropped by the UNIQUE constraint)
    cached = db.get_cached_categorizations(conn, statement_file)
    db_txn_count = len(db.get_transaction_ids_for_statement(conn, statement_file))
    if cached and len(cached) == db_txn_count and db_txn_count > 0:
        sys.stdout.write(f"\x1b[90mUsing cached categories for {statement_file}\x1b[0m\n")
        return [{"category": c["category"], "confidence": c["confidence"], "resolved_via": c["resolved_via"]} for c in cached]

    categories = db.get_categories(conn)

    # Phase 1: keyword matching
    prematched = []
    for i, t in enumerate(transactions):
        match = db.match_by_keyword(conn, t["description"])
        if match:
            prematched.append({"index": i + 1, "category": match, "confidence": 1.0, "resolved_via": "settings"})
        else:
            prematched.append(None)

    # Get transactions needing LLM
    needs_llm = [t for i, t in enumerate(transactions) if not prematched[i]]

    llm_results = []
    if needs_llm:
        sys.stdout.write(
            f"\x1b[36mCategorizing {len(needs_llm)} transaction(s) with Ollama...\x1b[0m\n"
        )
        try:
            llm_results = batch_categorize(conn, needs_llm, categories)
        except Exception:
            sys.stdout.write("\x1b[33mLLM categorization failed, retrying...\x1b[0m\n")
            try:
                llm_results = batch_categorize(conn, needs_llm, categories)
            except Exception:
                sys.stdout.write(
                    "\x1b[31mCategorization failed. Falling back to OTHER for unmatched.\x1b[0m\n"
                )
                llm_results = [{"index": i + 1, "category": "OTHER", "confidence": 0.1} for i in range(len(needs_llm))]

    # Merge
    llm_idx = 0
    merged = []
    for i in range(len(transactions)):
        if prematched[i]:
            merged.append(prematched[i])
        else:
            result = llm_results[llm_idx] if llm_idx < len(llm_results) else {"category": "OTHER", "confidence": 0.1}
            llm_idx += 1
            merged.append({"index": i + 1, "category": result["category"], "confidence": result["confidence"]})

    # Phase 2: web search for unknowns
    resolved = resolve_unknowns(conn, transactions, merged, categories)

    # Show unresolved
    unresolved = get_unresolved(transactions, resolved)
    if unresolved:
        sys.stdout.write(
            f"\n\x1b[33m{len(unresolved)} transaction(s) could not be confidently categorized:\x1b[0m\n"
        )
        for item in unresolved:
            sys.stdout.write(
                f"  \"{item['description']}\" — R{abs(item['amount']):.2f} [currently: {item['current_category']}]\n"
            )
        sys.stdout.write(
            "\x1b[36mUse the \"reclassify\" command to update these (e.g. \"move MERCHANT to CATEGORY\").\x1b[0m\n"
        )

    # Learn high-confidence categorizations
    valid_categories = [c["name"] for c in categories]
    for item in resolved:
        if item["confidence"] >= 0.6 and item["category"] in valid_categories and item.get("resolved_via") != "settings":
            txn = transactions[item["index"] - 1] if item["index"] - 1 < len(transactions) else None
            if txn:
                learn_mapping(conn, txn["description"], item["category"])

    # Save to DB
    txn_ids = db.get_transaction_ids_for_statement(conn, statement_file)
    cat_items = []
    for i, item in enumerate(resolved):
        if i < len(txn_ids):
            cat_items.append({
                "transaction_id": txn_ids[i],
                "category": item["category"],
                "confidence": item["confidence"],
                "resolved_via": item.get("resolved_via"),
            })
    db.save_categorizations(conn, cat_items)

    return resolved
