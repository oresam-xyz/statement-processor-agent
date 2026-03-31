import re
import sys
from . import db
from . import ollama_client as ollama
from .categorizer import learn_mapping
from .formatting import error, success, warning
from .llm_utils import extract_json_object


def _extract_reclassify_parts(input_text):
    """Try to extract merchant and category directly from user input using common patterns."""
    patterns = [
        r'(?:move|reclassify|put|change|set)\s+(?:any\s+)?(?:transactions?\s+)?in\s+(?:the\s+)?(\w+)\s+category\s+(?:to|as|into)\s+(.+)',
        r'(?:move|reclassify|put|change|set)\s+(?:any\s+)?(.+?)\s+(?:to|as|into|in|under)\s+(.+)',
        r'(.+?)\s+(?:should\s+be|belongs?\s+(?:to|in|under)|goes?\s+(?:to|in|under))\s+(.+)',
        r'(?:any\s+)?(.+?)\s+(?:to|as)\s+(.+)',
    ]
    for pattern in patterns:
        m = re.search(pattern, input_text, re.IGNORECASE)
        if m:
            desc = re.sub(r'\b(?:transaction|transactions)\b', '', m.group(1), flags=re.IGNORECASE).strip()
            category = m.group(2).strip().rstrip('.!').upper()
            if desc and category:
                return desc, category
    return None, None


def reclassify(input_text, ctx):
    categories = db.get_categories(ctx.conn)
    category_names = [c["name"] for c in categories]

    # Try direct extraction first to avoid LLM mangling category names
    description, upper_category = _extract_reclassify_parts(input_text)

    if not description or not upper_category:
        # Fall back to LLM for complex phrasing
        messages = [
            {
                "role": "system",
                "content": f"""Extract the merchant/description and target category from the user's reclassification request.
Respond with ONLY valid JSON: {{"description": "<merchant keyword>", "category": "<CATEGORY_NAME>"}}
Valid categories: {", ".join(category_names)}
If the user mentions a category not in the list, return it exactly as they wrote it (uppercased).""",
            },
            {"role": "user", "content": input_text},
        ]

        try:
            response = ollama.chat(ctx.conn, messages, stream=False)
            parsed = extract_json_object(response)
            if not parsed:
                error("Couldn't parse reclassification request.")
                return

            description = parsed["description"]
            upper_category = parsed["category"].upper()
        except Exception as e:
            error(f"Reclassification failed: {e}")
            return

    if upper_category not in category_names:
        db.add_category(ctx.conn, upper_category, budget=0, discretionary=True)
        categories = db.get_categories(ctx.conn)
        category_names = [c["name"] for c in categories]
        success(f'Created new category "{upper_category}"')

    count = 0
    desc_upper = description.upper()
    txn_ids = db.get_transaction_ids_for_statement(ctx.conn, ctx.statement_file)
    is_category_match = desc_upper in category_names

    for i, txn in enumerate(ctx.transactions):
        if is_category_match:
            match = (i < len(ctx.categorized_transactions) and
                     ctx.categorized_transactions[i].get("category", "").upper() == desc_upper)
        else:
            match = desc_upper in txn["description"].upper()

        if match:
            if i < len(ctx.categorized_transactions):
                ctx.categorized_transactions[i]["category"] = upper_category
                ctx.categorized_transactions[i]["confidence"] = 1.0
                ctx.categorized_transactions[i]["resolved_via"] = "user"
                if i < len(txn_ids):
                    db.update_categorization(ctx.conn, txn_ids[i], upper_category, 1.0, "user")
                count += 1

    if count == 0:
        warning(f'No transactions matching "{description}" found.')
        return

    learn_mapping(ctx.conn, description, upper_category)
    ctx.rebuild_totals()

    success(f'Moved {count} transaction(s) matching "{description}" to {upper_category}')
