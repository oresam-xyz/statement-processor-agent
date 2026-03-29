const fs = require("fs");
const path = require("path");
const ollama = require("./ollama");
const { searchMerchant, cleanMerchantName } = require("./search");
const settings = require("../settings.json");

const CACHE_DIR = path.join(__dirname, "..", "processed");

function getCachePath(fileName) {
  return path.join(CACHE_DIR, `${fileName}-categories.json`);
}

function loadCache(fileName) {
  const cachePath = getCachePath(fileName);
  try {
    if (fs.existsSync(cachePath)) {
      return JSON.parse(fs.readFileSync(cachePath, "utf-8"));
    }
  } catch {}
  return null;
}

function saveCache(fileName, data) {
  if (!fs.existsSync(CACHE_DIR)) fs.mkdirSync(CACHE_DIR, { recursive: true });
  fs.writeFileSync(getCachePath(fileName), JSON.stringify(data, null, 2));
}

/**
 * Try to match a transaction using the existing settings.json descriptions.
 * Returns category name or null.
 */
function matchByDescription(description) {
  for (const cat of settings.categories) {
    if (cat.descriptions.length === 0) continue;
    if (cat.descriptions.some((d) => description.includes(d))) {
      return cat.name;
    }
  }
  return null;
}

const BATCH_SIZE = 40;

/**
 * Phase 1: Batch categorize all transactions via LLM (in chunks).
 */
async function batchCategorize(transactions) {
  const allResults = [];

  for (let offset = 0; offset < transactions.length; offset += BATCH_SIZE) {
    const chunk = transactions.slice(offset, offset + BATCH_SIZE);
    const chunkNum = Math.floor(offset / BATCH_SIZE) + 1;
    const totalChunks = Math.ceil(transactions.length / BATCH_SIZE);
    const processed = Math.min(offset + BATCH_SIZE, transactions.length);
    const uncategorized = allResults.filter((r) => r.category === "OTHER").length;
    process.stdout.write(
      `\x1b[90m  Batch ${chunkNum}/${totalChunks} (${processed}/${transactions.length} processed, ${uncategorized} uncategorized)...\x1b[0m\n`
    );

    const results = await batchCategorizeChunk(chunk);

    // Remap indices to global position
    for (const r of results) {
      r.index = r.index + offset;
      allResults.push(r);
    }
  }

  const finalUncategorized = allResults.filter((r) => r.category === "OTHER").length;
  process.stdout.write(
    `\x1b[90m  Done: ${allResults.length} processed, ${finalUncategorized} uncategorized\x1b[0m\n`
  );

  return allResults;
}

async function batchCategorizeChunk(transactions) {
  const categoryDescriptions = settings.categories
    .map((c) => `- ${c.name}: budget R${c.budget}, ${c.discretionary ? "discretionary" : "fixed bill"}`)
    .join("\n");

  const txnList = transactions
    .map((t, i) => `${i + 1}. [${t.type || ""}] "${t.description}" | R${Math.abs(t.amount).toFixed(2)} | ${t.amount > 0 ? "credit" : "debit"}`)
    .join("\n");

  const messages = [
    {
      role: "system",
      content: `You are a financial transaction categorizer for a South African bank account.

Given a list of bank transactions, assign each to exactly one of these categories:
${categoryDescriptions}

Respond ONLY with a valid JSON array. Each element must have:
{"index": <1-based number>, "category": "<CATEGORY_NAME>", "confidence": <0.0-1.0>}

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
- The [type] field indicates the bank's transaction type — use it to help classify`,
    },
    {
      role: "user",
      content: `Categorize these transactions:\n${txnList}`,
    },
  ];

  const response = await ollama.chat(messages, { stream: false });

  // Extract JSON from response (handle markdown code blocks)
  const jsonMatch = response.match(/\[[\s\S]*\]/);
  if (!jsonMatch) {
    throw new Error("LLM did not return valid JSON array");
  }

  return JSON.parse(jsonMatch[0]);
}

/**
 * Phase 2: Resolve low-confidence categorizations via web search.
 */
async function resolveUnknowns(transactions, categorized) {
  const unknowns = categorized.filter(
    (c) => c.confidence < 0.6 || c.category === "OTHER"
  );

  if (unknowns.length === 0) return categorized;

  // Deduplicate by cleaned merchant name to avoid searching the same merchant multiple times
  const merchantMap = new Map();
  for (const item of unknowns) {
    const txn = transactions[item.index - 1];
    if (!txn) continue;
    const cleaned = cleanMerchantName(txn.description);
    if (!cleaned || cleaned.length < 3) continue;
    if (!merchantMap.has(cleaned)) {
      merchantMap.set(cleaned, []);
    }
    merchantMap.get(cleaned).push(item);
  }

  const uniqueMerchants = [...merchantMap.keys()];
  process.stdout.write(
    `\x1b[33mSearching for ${uniqueMerchants.length} unique merchant(s) (from ${unknowns.length} transactions)...\x1b[0m\n`
  );

  for (const merchant of uniqueMerchants) {
    const items = merchantMap.get(merchant);
    const txn = transactions[items[0].index - 1];

    const searchResult = await searchMerchant(txn.description);
    if (!searchResult) continue;

    // Re-ask LLM with search context
    const categoryNames = settings.categories.map((c) => c.name).join(", ");
    const messages = [
      {
        role: "system",
        content: `You are a financial transaction categorizer. Respond with ONLY the category name, nothing else. Categories: ${categoryNames}`,
      },
      {
        role: "user",
        content: `Transaction: "${txn.description}" (R${Math.abs(txn.amount).toFixed(2)})
Web search for "${searchResult.query}" returned: "${searchResult.result}"
What category is this?`,
      },
    ];

    try {
      const category = (await ollama.chat(messages, { stream: false })).trim().toUpperCase();
      const validCategories = settings.categories.map((c) => c.name);
      if (validCategories.includes(category)) {
        for (const item of items) {
          item.category = category;
          item.confidence = 0.8;
          item.resolvedVia = "web_search";
        }
      }
    } catch {}
  }

  return categorized;
}

/**
 * Phase 3: Ask the user about remaining unknowns.
 * Returns a function that should be called during the interactive session.
 */
function getUnresolved(transactions, categorized) {
  return categorized
    .filter((c) => c.confidence < 0.6 || c.category === "OTHER")
    .map((c) => ({
      index: c.index,
      description: transactions[c.index - 1]?.description,
      amount: transactions[c.index - 1]?.amount,
      currentCategory: c.category,
    }));
}

/**
 * Persist a learned merchant→category mapping to settings.json.
 */
function learnMapping(description, categoryName) {
  const settingsPath = path.join(__dirname, "..", "settings.json");
  const current = JSON.parse(fs.readFileSync(settingsPath, "utf-8"));

  const category = current.categories.find((c) => c.name === categoryName);
  if (!category) return;

  const cleaned = cleanMerchantName(description);
  if (!cleaned || cleaned.length < 4 || category.descriptions.includes(cleaned)) return;

  category.descriptions.push(cleaned);
  fs.writeFileSync(settingsPath, JSON.stringify(current, null, 4));
}

/**
 * Main categorization pipeline.
 */
async function categorize(transactions, fileName, readline) {
  // Check cache first
  const cached = loadCache(fileName);
  if (cached) {
    process.stdout.write(`\x1b[90mUsing cached categories for ${fileName}\x1b[0m\n`);
    return cached;
  }

  // First try existing description matching
  const prematched = transactions.map((t, i) => {
    const match = matchByDescription(t.description);
    return match
      ? { index: i + 1, category: match, confidence: 1.0, resolvedVia: "settings" }
      : null;
  });

  // Get indices that need LLM categorization
  const needsLLM = transactions.filter((_, i) => !prematched[i]);

  let llmResults = [];
  if (needsLLM.length > 0) {
    process.stdout.write(
      `\x1b[36mCategorizing ${needsLLM.length} transaction(s) with Ollama...\x1b[0m\n`
    );

    try {
      llmResults = await batchCategorize(needsLLM);
    } catch (err) {
      process.stdout.write(
        `\x1b[33mLLM categorization failed, retrying...\x1b[0m\n`
      );
      try {
        llmResults = await batchCategorize(needsLLM);
      } catch {
        process.stdout.write(
          `\x1b[31mCategorization failed. Falling back to OTHER for unmatched.\x1b[0m\n`
        );
        llmResults = needsLLM.map((_, i) => ({
          index: i + 1,
          category: "OTHER",
          confidence: 0.1,
        }));
      }
    }
  }

  // Merge prematched and LLM results
  let llmIdx = 0;
  const merged = transactions.map((_, i) => {
    if (prematched[i]) return prematched[i];
    const result = llmResults[llmIdx] || { category: "OTHER", confidence: 0.1 };
    llmIdx++;
    return { index: i + 1, category: result.category, confidence: result.confidence };
  });

  // Phase 2: web search for unknowns
  const resolved = await resolveUnknowns(transactions, merged);

  // Phase 3: ask user for remaining unknowns (if readline available)
  const unresolved = getUnresolved(transactions, resolved);
  if (unresolved.length > 0 && readline) {
    const categoryNames = settings.categories.map((c) => c.name);
    process.stdout.write(
      `\n\x1b[33m${unresolved.length} transaction(s) could not be confidently categorized:\x1b[0m\n`
    );

    const sessionMappings = {};
    for (const item of unresolved) {
      // Check if we already classified this description in this session
      if (sessionMappings[item.description]) {
        const mapped = sessionMappings[item.description];
        resolved[item.index - 1].category = mapped;
        resolved[item.index - 1].confidence = 1.0;
        resolved[item.index - 1].resolvedVia = "user";
        continue;
      }

      process.stdout.write(
        `  "${item.description}" — R${Math.abs(item.amount).toFixed(2)} [currently: ${item.currentCategory}]\n`
      );
      const answer = await new Promise((resolve) => {
        readline.question(
          `  Category? (${categoryNames.join("/")}) or press Enter to keep "${item.currentCategory}": `,
          resolve
        );
      });

      if (answer.trim()) {
        const match = categoryNames.find(
          (c) => c.toLowerCase() === answer.trim().toLowerCase()
        );
        if (match) {
          resolved[item.index - 1].category = match;
          resolved[item.index - 1].confidence = 1.0;
          resolved[item.index - 1].resolvedVia = "user";
          sessionMappings[item.description] = match;
          learnMapping(item.description, match);
        }
      }
    }
  }

  // Learn high-confidence categorizations for future runs
  const validCategories = settings.categories.map((c) => c.name);
  for (const item of resolved) {
    if (item.confidence >= 0.8 && validCategories.includes(item.category) && item.resolvedVia !== "settings") {
      const txn = transactions[item.index - 1];
      if (txn) learnMapping(txn.description, item.category);
    }
  }

  // Cache results
  saveCache(fileName, resolved);

  return resolved;
}

module.exports = { categorize, learnMapping, matchByDescription };
