/**
 * Web search for identifying unknown merchants.
 * Uses DuckDuckGo instant answer API (no API key needed).
 */

function cleanMerchantName(description) {
  // Remove card numbers (e.g. 5264*8926), dates (e.g. 18 FEB, 23 MAR),
  // and common prefixes like "CHEQUE CARD PURCHASE"
  return description
    .replace(/\d{4}\*\d{4}/g, "")
    .replace(/\d{1,2}\s+(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)/gi, "")
    .replace(/CHEQUE CARD PURCHASE/gi, "")
    .replace(/CARD PURCHASE/gi, "")
    .replace(/POS PURCHASE/gi, "")
    .replace(/INTERNET PMT/gi, "")
    .replace(/PREPAID PURCH/gi, "")
    .replace(/^[A-Z]\*/, "")
    .replace(/^(Yoco|iKhokha|SnapScan|Zapper)\s*\*/i, "")
    .replace(/^M\*PAYFAST\*?/i, "")
    .replace(/\*/g, " ")
    .replace(/^WWW\./i, "")
    .trim()
    .replace(/\s+/g, " ");
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function searchMerchant(description) {
  const query = cleanMerchantName(description);
  if (!query || query.length < 3) return null;

  // Rate limit: wait between requests to avoid being blocked
  await delay(1500);

  try {
    const searchQuery = query + " South Africa business";

    // Try DuckDuckGo instant answer API first (fast, no blocking)
    const apiUrl = `https://api.duckduckgo.com/?q=${encodeURIComponent(searchQuery)}&format=json&no_html=1&skip_disambig=1`;
    const apiRes = await fetch(apiUrl);
    if (apiRes.ok) {
      const data = await apiRes.json();
      if (data.AbstractText) {
        return { query, result: data.AbstractText };
      }
      if (data.RelatedTopics?.length > 0 && data.RelatedTopics[0].Text) {
        return { query, result: data.RelatedTopics[0].Text };
      }
    }

    // Fallback: DuckDuckGo HTML search
    const htmlUrl = `https://html.duckduckgo.com/html/?q=${encodeURIComponent(searchQuery)}`;
    const htmlRes = await fetch(htmlUrl, {
      headers: {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
      },
    });
    if (!htmlRes.ok) {
      const error = new Error(`DDG returned ${htmlRes.status}`);
      error.searchBlocked = true;
      throw error;
    }

    const html = await htmlRes.text();
    const snippets = [];
    const snippetRegex = /<a class="result__snippet"[^>]*>([\s\S]*?)<\/a>/g;
    let match;
    while ((match = snippetRegex.exec(html)) && snippets.length < 3) {
      const text = match[1].replace(/<\/?b>/g, "").replace(/<[^>]+>/g, "").trim();
      if (text) snippets.push(text);
    }

    if (snippets.length > 0) {
      return { query, result: snippets.join(" | ") };
    }

    return null;
  } catch (err) {
    const error = new Error(`Search failed for "${query}": ${err.message}`);
    error.searchBlocked = true;
    throw error;
  }
}

module.exports = { searchMerchant, cleanMerchantName };
