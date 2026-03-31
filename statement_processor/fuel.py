import sys
import re
import json
from datetime import date, timedelta
import httpx
from . import db
from .formatting import BOLD, CYAN, GRAY, RED, YELLOW, RESET
from .constants import DEFAULT_FUEL_CONSUMPTION


CACHE_KEY_PRICES = "fuel_prices"
CACHE_KEY_DATE = "fuel_prices_date"
REFRESH_DAYS = 7


def _fetch_fuel_prices():
    """Fetch current South African fuel prices via DuckDuckGo search."""
    query = "current petrol diesel price per litre South Africa today"

    try:
        html_res = httpx.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            },
            timeout=10,
        )
        if html_res.status_code != 200:
            return None

        html = html_res.text
        snippets = []
        for match in re.finditer(r'<a class="result__snippet"[^>]*>([\s\S]*?)</a>', html):
            text = re.sub(r"</?b>", "", match.group(1))
            text = re.sub(r"<[^>]+>", "", text).strip()
            if text:
                snippets.append(text)
            if len(snippets) >= 5:
                break

        if not snippets:
            return None

        combined = " ".join(snippets)
        prices = {}

        # Look for petrol 93/95 prices (common SA format: R XX.XX)
        for label, pattern in [
            ("petrol_93", r"(?:93|ULP\s*93)[^R]*R\s*(\d+[.,]\d{2})"),
            ("petrol_95", r"(?:95|ULP\s*95)[^R]*R\s*(\d+[.,]\d{2})"),
            ("diesel_50ppm", r"(?:diesel\s*(?:0\.05%|50\s*ppm|50ppm))[^R]*R\s*(\d+[.,]\d{2})"),
            ("diesel_500ppm", r"(?:diesel\s*(?:0\.5%|500\s*ppm|500ppm))[^R]*R\s*(\d+[.,]\d{2})"),
        ]:
            m = re.search(pattern, combined, re.IGNORECASE)
            if m:
                prices[label] = float(m.group(1).replace(",", "."))

        # Broader fallback: find any "petrol" or "diesel" near a Rand amount
        if not prices.get("petrol_95"):
            m = re.search(r"petrol[^R]*R\s*(\d+[.,]\d{2})", combined, re.IGNORECASE)
            if m:
                prices["petrol_95"] = float(m.group(1).replace(",", "."))
        if not prices.get("diesel_50ppm"):
            m = re.search(r"diesel[^R]*R\s*(\d+[.,]\d{2})", combined, re.IGNORECASE)
            if m:
                prices["diesel_50ppm"] = float(m.group(1).replace(",", "."))

        return prices if prices else None

    except Exception:
        return None


def get_fuel_prices(conn):
    """Get fuel prices, refreshing from web if older than a week."""
    cached_date = db.get_setting(conn, CACHE_KEY_DATE)
    cached_prices = db.get_setting(conn, CACHE_KEY_PRICES)

    if cached_date and cached_prices:
        last_check = date.fromisoformat(cached_date)
        if date.today() - last_check < timedelta(days=REFRESH_DAYS):
            return json.loads(cached_prices)

    sys.stdout.write(f"{GRAY}Fetching latest SA fuel prices...{RESET}\n")
    prices = _fetch_fuel_prices()

    if prices:
        db.set_setting(conn, CACHE_KEY_PRICES, json.dumps(prices))
        db.set_setting(conn, CACHE_KEY_DATE, date.today().isoformat())
        return prices

    # If fetch failed but we have stale cache, use it
    if cached_prices:
        sys.stdout.write(f"{YELLOW}Couldn't fetch new prices, using cached data from {cached_date}{RESET}\n")
        return json.loads(cached_prices)

    return None


def fuel_calculator(args, ctx):
    """Interactive fuel cost calculator using current SA prices."""
    prices = get_fuel_prices(ctx.conn)

    if not prices:
        sys.stdout.write(f"{RED}Couldn't retrieve fuel prices. Try again later.{RESET}\n")
        return

    cached_date = db.get_setting(ctx.conn, CACHE_KEY_DATE)
    sys.stdout.write(f"\n{BOLD}SA Fuel Prices{RESET} {GRAY}(as of {cached_date}){RESET}\n\n")

    price_labels = {
        "petrol_93": "Petrol 93 (Inland)",
        "petrol_95": "Petrol 95 (Coastal)",
        "diesel_50ppm": "Diesel 50ppm",
        "diesel_500ppm": "Diesel 500ppm",
    }

    for key, label in price_labels.items():
        if key in prices:
            sys.stdout.write(f"  {label:<22} R{prices[key]:.2f}/L\n")

    sys.stdout.write("\n")

    # Calculate cost if distance or litres provided
    if not args:
        # Show petrol spending from transactions
        petrol_txns = [
            t for i, t in enumerate(ctx.transactions)
            if i < len(ctx.categorized_transactions)
            and ctx.categorized_transactions[i].get("category") == "PETROL"
        ]
        if petrol_txns:
            total_spent = sum(abs(t["amount"]) for t in petrol_txns)
            price = prices.get("petrol_95") or prices.get("petrol_93")
            if price:
                est_litres = total_spent / price
                sys.stdout.write(f"{BOLD}Your petrol spending this month:{RESET}\n")
                sys.stdout.write(f"  Total: R{total_spent:.2f}\n")
                sys.stdout.write(f"  Estimated litres: {est_litres:.1f}L (at R{price:.2f}/L)\n\n")
        return

    # Parse args: e.g. "50L", "200km 8.5", "200km 8.5 diesel"
    parts = args.strip().split()
    fuel_type = "petrol_95"

    for p in parts:
        if "diesel" in p.lower():
            fuel_type = "diesel_50ppm"

    litre_match = re.search(r"(\d+(?:\.\d+)?)\s*[lL]", args)
    km_match = re.search(r"(\d+(?:\.\d+)?)\s*km", args, re.IGNORECASE)
    consumption_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:l/100|L/100)", args)

    # Also check for bare numbers: "200km 8.5" means 200km at 8.5L/100km
    bare_numbers = re.findall(r"(?<!\d)(\d+(?:\.\d+)?)(?!\s*(?:km|l|L))", args)

    price = prices.get(fuel_type) or prices.get("petrol_95")
    if not price:
        sys.stdout.write(f"{RED}No price available for that fuel type.{RESET}\n")
        return

    if litre_match:
        litres = float(litre_match.group(1))
        cost = litres * price
        sys.stdout.write(f"{BOLD}{litres:.1f}L of {fuel_type.replace('_', ' ')}:{RESET} R{cost:.2f}\n")

    elif km_match:
        km = float(km_match.group(1))
        if consumption_match:
            consumption = float(consumption_match.group(1))
        elif bare_numbers:
            # Use the number that isn't the km value as consumption
            candidates = [float(n) for n in bare_numbers if float(n) != km]
            consumption = candidates[0] if candidates else 8.0
        else:
            consumption = DEFAULT_FUEL_CONSUMPTION
            sys.stdout.write(f"{GRAY}  (using default consumption: {consumption} L/100km){RESET}\n")

        litres = (km / 100) * consumption
        cost = litres * price
        sys.stdout.write(f"{BOLD}{km:.0f}km at {consumption}L/100km ({fuel_type.replace('_', ' ')}):{RESET}\n")
        sys.stdout.write(f"  Litres needed: {litres:.1f}L\n")
        sys.stdout.write(f"  Cost: R{cost:.2f}\n")
    else:
        sys.stdout.write(f"{YELLOW}Usage: fuel [litres]L | fuel [distance]km [consumption] [diesel]{RESET}\n")
        sys.stdout.write(f"{GRAY}  Examples: fuel 50L | fuel 200km 8.5 | fuel 300km 7 diesel{RESET}\n")
