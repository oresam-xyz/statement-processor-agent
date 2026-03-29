const ollama = require("./ollama");
const { generateSmartReport, generateLegacyReport } = require("./reporter");
const { analyzeAnomalies, analyzeHabits } = require("./anomaly");
const { learnMapping } = require("./categorizer");
const settings = require("../settings.json");

const INTENTS = {
  REPORT: "REPORT",
  ANOMALY: "ANOMALY",
  HABITS: "HABITS",
  QUESTION: "QUESTION",
  RECATEGORIZE: "RECATEGORIZE",
  RECLASSIFY: "RECLASSIFY",
  HELP: "HELP",
  LOAD: "LOAD",
};

async function classifyIntent(input) {
  const messages = [
    {
      role: "system",
      content: `Classify the user's intent into exactly one of these categories. Respond with ONLY the category name, nothing else.

- REPORT: wants a budget report, spending summary, or overview
- ANOMALY: asking about suspicious, unusual, or unexpected transactions
- HABITS: asking about repeated transactions, spending patterns, bad habits, or frequent purchases
- QUESTION: general question about their finances, specific category, or transaction
- RECATEGORIZE: wants to re-run categorization or fix a category
- RECLASSIFY: wants to move specific transactions to a different category (e.g. "move X to FOOD", "X should be MASSAGE", "reclassify X as Y")
- HELP: asking what they can do, how to use this tool
- LOAD: wants to load a different statement file`,
    },
    {
      role: "user",
      content: input,
    },
  ];

  const response = (await ollama.chat(messages, { stream: false })).trim().toUpperCase();

  // Match to valid intent
  for (const intent of Object.values(INTENTS)) {
    if (response.includes(intent)) return intent;
  }

  return INTENTS.QUESTION; // default fallback
}

async function handleQuery(input, ctx) {
  const intent = await classifyIntent(input);
  ctx.addToHistory("user", input);

  switch (intent) {
    case INTENTS.REPORT:
      return generateSmartReport(ctx);

    case INTENTS.ANOMALY:
      return analyzeAnomalies(ctx);

    case INTENTS.HABITS:
      return analyzeHabits(ctx);

    case INTENTS.HELP:
      return showHelp();

    case INTENTS.RECATEGORIZE:
      return "recategorize";

    case INTENTS.RECLASSIFY:
      return reclassify(input, ctx);

    case INTENTS.LOAD:
      return "load";

    case INTENTS.QUESTION:
    default:
      return answerQuestion(input, ctx);
  }
}

async function answerQuestion(input, ctx) {
  const financialContext = ctx.getFinancialSummary();

  // Group transactions by category for better context
  const byCategory = {};
  for (let i = 0; i < ctx.transactions.length; i++) {
    const cat = ctx.categorizedTransactions[i]?.category || "?";
    if (!byCategory[cat]) byCategory[cat] = [];
    byCategory[cat].push(ctx.transactions[i]);
  }

  const categoryBreakdown = Object.entries(byCategory)
    .map(([cat, txns]) => {
      const total = txns.reduce((s, t) => s + Math.abs(t.amount), 0);
      const items = txns
        .map((t) => `  ${t.date.toLocaleDateString()}: "${t.description}" R${t.amount.toFixed(2)}`)
        .join("\n");
      return `[${cat}] (${txns.length} txns, total R${total.toFixed(2)}):\n${items}`;
    })
    .join("\n\n");

  // Build conversation with context
  const messages = [
    {
      role: "system",
      content: `You are a helpful financial assistant for a South African bank account holder. Think through the question step by step before giving your answer. Use the transaction data to support your reasoning. Be concise and specific. Use Rands (R).

Current financial data:
${financialContext}

All transactions by category:
${categoryBreakdown}`,
    },
    // Include recent conversation history
    ...ctx.conversationHistory.slice(-10),
    { role: "user", content: input },
  ];

  process.stdout.write("\n");
  const response = await ollama.streamToStdout(messages, { temperature: 0.5 });
  ctx.addToHistory("assistant", response);
  return response;
}

async function reclassify(input, ctx) {
  const categoryNames = settings.categories.map((c) => c.name);

  const messages = [
    {
      role: "system",
      content: `Extract the merchant/description and target category from the user's reclassification request.
Respond with ONLY valid JSON: {"description": "<merchant keyword>", "category": "<CATEGORY_NAME>"}
Valid categories: ${categoryNames.join(", ")}
If the user mentions a category that doesn't exist, use the closest match or "OTHER".`,
    },
    { role: "user", content: input },
  ];

  try {
    const response = await ollama.chat(messages, { stream: false });
    const jsonMatch = response.match(/\{[\s\S]*\}/);
    if (!jsonMatch) {
      process.stdout.write("\x1b[31mCouldn't parse reclassification request.\x1b[0m\n");
      return;
    }

    const { description, category } = JSON.parse(jsonMatch[0]);
    const upperCategory = category.toUpperCase();

    if (!categoryNames.includes(upperCategory)) {
      process.stdout.write(`\x1b[31mUnknown category "${category}". Available: ${categoryNames.join(", ")}\x1b[0m\n`);
      return;
    }

    // Find matching transactions
    let count = 0;
    const descUpper = description.toUpperCase();
    for (let i = 0; i < ctx.transactions.length; i++) {
      if (ctx.transactions[i].description.toUpperCase().includes(descUpper)) {
        if (ctx.categorizedTransactions[i]) {
          ctx.categorizedTransactions[i].category = upperCategory;
          ctx.categorizedTransactions[i].confidence = 1.0;
          ctx.categorizedTransactions[i].resolvedVia = "user";
          count++;
        }
      }
    }

    if (count === 0) {
      process.stdout.write(`\x1b[33mNo transactions matching "${description}" found.\x1b[0m\n`);
      return;
    }

    // Learn the mapping for future runs
    learnMapping(description, upperCategory);

    // Rebuild totals
    const { buildTotals } = require("./reporter");
    const { calculateTrafficLight } = require("./parser");
    const totals = buildTotals(ctx.transactions, ctx.categorizedTransactions);
    ctx.totals = totals.map((t) => {
      const cat = settings.categories.find((c) => c.name === t.name);
      t.budget = cat?.budget;
      t.status = cat ? calculateTrafficLight(cat, t.spent, ctx.monthProgressPercent) : "N/A";
      return t;
    });

    process.stdout.write(`\x1b[32mMoved ${count} transaction(s) matching "${description}" to ${upperCategory}\x1b[0m\n`);
  } catch (err) {
    process.stdout.write(`\x1b[31mReclassification failed: ${err.message}\x1b[0m\n`);
  }
}

function showHelp() {
  const help = `
\x1b[1mAvailable commands:\x1b[0m

  \x1b[36mreport\x1b[0m          — Generate a smart budget report with insights
  \x1b[36manomalies\x1b[0m       — Check for suspicious or unusual transactions
  \x1b[36mhabits\x1b[0m          — Analyze repeated spending patterns
  \x1b[36mrecategorize\x1b[0m    — Re-run transaction categorization
  \x1b[36mreclassify\x1b[0m      — Move transactions to a different category
                       e.g. "move TEFLAC to EDUCATION"
  \x1b[36mload <file>\x1b[0m     — Load a different statement file
  \x1b[36mhelp\x1b[0m            — Show this help message
  \x1b[36mexit\x1b[0m            — Quit

Or just ask a question in natural language:
  "How much did I spend on food?"
  "What's my biggest expense?"
  "Am I on track for my budget?"
`;
  process.stdout.write(help);
  return help;
}

module.exports = { handleQuery, classifyIntent, showHelp };
