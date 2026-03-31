import re
import time
import httpx
from .constants import SEARCH_DELAY


def clean_merchant_name(description):
    result = description
    result = re.sub(r"\d{4}\*\d{4}", "", result)
    result = re.sub(r"\d{1,2}\s+(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)", "", result, flags=re.IGNORECASE)
    result = re.sub(r"CHEQUE CARD PURCHASE", "", result, flags=re.IGNORECASE)
    result = re.sub(r"CARD PURCHASE", "", result, flags=re.IGNORECASE)
    result = re.sub(r"POS PURCHASE", "", result, flags=re.IGNORECASE)
    result = re.sub(r"INTERNET PMT", "", result, flags=re.IGNORECASE)
    result = re.sub(r"PREPAID PURCH", "", result, flags=re.IGNORECASE)
    result = re.sub(r"^[A-Z]\*", "", result)
    result = re.sub(r"^(Yoco|iKhokha|SnapScan|Zapper)\s*\*", "", result, flags=re.IGNORECASE)
    result = re.sub(r"^M\*PAYFAST\*?", "", result, flags=re.IGNORECASE)
    result = result.replace("*", " ")
    result = re.sub(r"^WWW\.", "", result, flags=re.IGNORECASE)
    result = result.strip()
    result = re.sub(r"\s+", " ", result)
    return result


class SearchBlockedError(Exception):
    pass


def search_merchant(description):
    query = clean_merchant_name(description)
    if not query or len(query) < 3:
        return None

    time.sleep(SEARCH_DELAY)

    search_query = query + " South Africa business"

    try:
        # Try DuckDuckGo instant answer API
        api_url = f"https://api.duckduckgo.com/?q={httpx.URL(search_query)}&format=json&no_html=1&skip_disambig=1"
        api_res = httpx.get(
            f"https://api.duckduckgo.com/",
            params={"q": search_query, "format": "json", "no_html": "1", "skip_disambig": "1"},
            timeout=10,
        )
        if api_res.status_code == 200:
            data = api_res.json()
            if data.get("AbstractText"):
                return {"query": query, "result": data["AbstractText"]}
            related = data.get("RelatedTopics", [])
            if related and isinstance(related[0], dict) and related[0].get("Text"):
                return {"query": query, "result": related[0]["Text"]}

        # Fallback: DuckDuckGo HTML search
        html_res = httpx.get(
            "https://html.duckduckgo.com/html/",
            params={"q": search_query},
            headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            },
            timeout=10,
        )
        if html_res.status_code != 200:
            raise SearchBlockedError(f"DDG returned {html_res.status_code}")

        html = html_res.text
        snippets = []
        for match in re.finditer(r'<a class="result__snippet"[^>]*>([\s\S]*?)</a>', html):
            text = re.sub(r"</?b>", "", match.group(1))
            text = re.sub(r"<[^>]+>", "", text).strip()
            if text:
                snippets.append(text)
            if len(snippets) >= 3:
                break

        if snippets:
            return {"query": query, "result": " | ".join(snippets)}

        return None
    except SearchBlockedError:
        raise
    except Exception as e:
        raise SearchBlockedError(f'Search failed for "{query}": {e}')
