const ollama = require("./ollama");
const { generateSmartReport, generateLegacyReport, buildTotals } = require("./reporter");
const { analyzeAnomalies, analyzeHabits } = require("./anomaly");
const { learnMapping } = require("./categorizer");
const { calculateTrafficLight, loadStatement } = require("./parser");
const {
  listTransactions,
  searchTransactions,
  showCategory,
  showTopExpenses,
  showTimeline,
  showUnmatched,
  updateBudget,
  addCategory,
  exportReport,
} = require("./commands");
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
  TRANSACTIONS: "TRANSACTIONS",
  SEARCH: "SEARCH",
  CATEGORY: "CATEGORY",
  TOP: "TOP",
  TIMELINE: "TIMELINE",
  BUDGET: "BUDGET",
  FORECAST: "FORECAST",
  COMPARE: "COMPARE",
  EXPORT: "EXPORT",
  ADDCATEGORY: "ADDCATEGORY",
  UNMATCHED: "UNMATCHED",
};

const DIRECT_COMMANDS = {
  transactions: INTENTS.TRANSACTIONS,
  list: INTENTS.TRANSACTIONS,
  show: INTENTS.TRANSACTIONS,
  search: INTENTS.SEARCH,
  find: INTENTS.SEARCH,
  category: INTENTS.CATEGORY,
  cat: INTENTS.CATEGORY,
  top: INTENTS.TOP,
  timeline: INTENTS.TIMELINE,
  budget: INTENTS.BUDGET,
  forecast: INTENTS.FORECAST,
  compare: INTENTS.COMPARE,
  export: INTENTS.EXPORT,
  addcategory: INTENTS.ADDCATEGORY,
  unmatched: INTENTS.UNMATCHED,
  report: INTENTS.REPORT,
  anomalies: INTENTS.ANOMALY,
  habits: INTENTS.HABITS,
  help: INTENTS.HELP,
  recategorize: INTENTS.RECATEGORIZE,
};

function matchDirectCommand(input) {
  const parts = input.trim().split(/\s+/);
  const cmd = parts[0].toLowerCase();
  const args = parts.slice(1).join(" ");

  if (DIRECT_COMMANDS[cmd]) {
    return { intent: DIRECT_COMMANDS[cmd], args };
  }
  return null;
}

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
- RECLASSIFY: wants to move specific transactions to a different category (e.g. "move X to FOOD", "X should be MASSAGE")
- TRANSACTIONS: wants to see a list of transactions, possibly filtered
- SEARCH: looking for specific transactions by name or merchant
- CATEGORY: wants details about a specific spending category
- TOP: wants to see biggest or largest expenses
- TIMELINE: wants to see spending over time, daily or weekly breakdown
- BUDGET: wants to change or set a budget amount
- FORECAST: wants a projection or forecast of end-of-month spending
- COMPARE: wants to compare current spending to a previous month
- EXPORT: wants to save or export a report to a file
- ADDCATEGORY: wants to create or add a new spending category
- UNMATCHED: wants to see uncategorized or OTHER transactions
- HELP: asking what they can do, how to use this tool
- LOAD: wants to load a different statement file`,
    },
    {
      role: "user",
      content: input,
    },
  ];

  const response = (await ollama.chat(messages, { stream: false })).trim().toUpperCase();

  for (const intent of Object.values(INTENTS)) {
    if (response.includes(intent)) return intent;
  }

  return INTENTS.QUESTION;
}

async function handleQuery(input, ctx) {
  const direct = matchDirectCommand(input);
  const intent = direct ? direct.intent : await classifyIntent(input);
  const args = direct ? direct.args : input;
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
    case INTENTS.TRANSACTIONS:
      return listTransactions(args, ctx);
    case INTENTS.SEARCH:
      return searchTransactions(args, ctx);
    case INTENTS.CATEGORY:
      return showCategory(args, ctx);
    case INTENTS.TOP:
      return showTopExpenses(ctx);
    case INTENTS.TIMELINE:
      return showTimeline(ctx);
    case INTENTS.BUDGET:
      return updateBudget(args, ctx);
    case INTENTS.FORECAST:
      return generateForecast(ctx);
    case INTENTS.COMPARE:
      return compareStatements(ctx);
    case INTENTS.EXPORT:
      return exportReport(ctx);
    case INTENTS.ADDCATEGORY:
      return addCategory(args, ctx);
    case INTENTS.UNMATCHED:
      return showUnmatched(ctx);
    case INTENTS.QUESTION:
    default:
      return answerQuestion(input, ctx);
  }
}

async function answerQuestion(input, ctx) {
  const financialContext = ctx.getFinancialSummary();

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

  const messages = [
    {
      role: "system",
      content: `You are a helpful financial assistant for a South African bank account holder. Think through the question step by step before giving your answer. Use the transaction data to support your reasoning. Be concise and specific. Use Rands (R).

Current financial data:
${financialContext}

All transactions by category:
${categoryBreakdown}`,
    },
    ...ctx.conversationHistory.slice(-10),
    { role: "user", content: input },
  ];

  process.stdout.write("\n");
  const response = await ollama.streamToStdout(messages, { temperature: 0.5 });
  ctx.addToHistory("assistant", response);
  return response;
}

async function generateForecast(ctx) {
  const financialContext = ctx.getFinancialSummary();
  const progress = ctx.monthProgressPercent;

  const projections = ctx.totals.map((t) => {
    const cat = settings.categories.find((c) => c.name === t.name);
    const isFixed = cat && !cat.discretionary;
    const projected = isFixed ? t.spent : (t.spent / (progress / 100));
    return `${t.name}: spent R${t.spent.toFixed(2)}, budget R${t.budget || 0}, projected R${projected.toFixed(2)}${isFixed ? " (fixed)" : ""}`;
  }).join("\n");

  const messages = [
    {
      role: "system",
      content: `You are a financial forecasting assistant. Given current spending data and month progress (${progress.toFixed(0)}%), provide a concise end-of-month forecast. For fixed bills, they are either paid or pending (don't project linearly). For discretionary categories, project based on current pace. Flag any categories likely to exceed budget. Be specific with numbers. Use Rands (R).`,
    },
    {
      role: "user",
      content: `Current financial data:\n${financialContext}\n\nProjections:\n${projections}\n\nProvide an end-of-month forecast.`,
    },
  ];

  process.stdout.write("\n");
  const response = await ollama.streamToStdout(messages, { temperature: 0.5 });
  ctx.addToHistory("assistant", response);
  return response;
}

async function compareStatements(ctx) {
  const fs = require("fs");
  const path = require("path");
  const cacheDir = path.join(__dirname, "..", "processed");

  if (!fs.existsSync(cacheDir)) {
    process.stdout.write("\x1b[33mNo previous statements found to compare.\x1b[0m\n");
    return;
  }

  const cacheFiles = fs.readdirSync(cacheDir)
    .filter((f) => f.endsWith("-categories.json") && !f.startsWith(ctx.statementFile));

  if (cacheFiles.length === 0) {
    process.stdout.write("\x1b[33mNo previous statements found to compare. Load another statement first.\x1b[0m\n");
    return;
  }

  // Use the most recent other cache file
  const prevFile = cacheFiles.sort().pop();
  const prevCategories = JSON.parse(fs.readFileSync(path.join(cacheDir, prevFile), "utf-8"));
  const prevFileName = prevFile.replace("-categories.json", "");

  // Build previous totals
  const prevByCategory = {};
  for (const item of prevCategories) {
    const cat = item.category || "OTHER";
    if (!prevByCategory[cat]) prevByCategory[cat] = { spent: 0, count: 0 };
    prevByCategory[cat].spent += Math.abs(item.amount || 0);
    prevByCategory[cat].count++;
  }

  const currentSummary = ctx.totals
    .map((t) => `${t.name}: R${t.spent.toFixed(2)} (${t.count} txns)`)
    .join("\n");

  const prevSummary = Object.entries(prevByCategory)
    .map(([cat, data]) => `${cat}: R${data.spent.toFixed(2)} (${data.count} txns)`)
    .join("\n");

  const messages = [
    {
      role: "system",
      content: `You are a financial analyst comparing two months of bank statement data. Highlight significant changes, improvements, and areas of concern. Be concise and specific. Use Rands (R).`,
    },
    {
      role: "user",
      content: `Current statement (${ctx.statementFile}):\n${currentSummary}\n\nPrevious statement (${prevFileName}):\n${prevSummary}\n\nCompare these two months.`,
    },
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

    learnMapping(description, upperCategory);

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

  \x1b[1mViewing\x1b[0m
  \x1b[36mtransactions [filter]\x1b[0m — List transactions (e.g. "transactions food", "transactions >500")
  \x1b[36msearch <term>\x1b[0m        — Find transactions by description
  \x1b[36mcategory <name>\x1b[0m      — Show breakdown of a specific category
  \x1b[36mtop\x1b[0m                  — Show top 10 biggest expenses
  \x1b[36mtimeline\x1b[0m             — Daily spending breakdown with chart
  \x1b[36munmatched\x1b[0m            — Show transactions categorized as OTHER

  \x1b[1mAnalysis\x1b[0m
  \x1b[36mreport\x1b[0m               — Generate a smart budget report with insights
  \x1b[36manomalies\x1b[0m            — Check for suspicious or unusual transactions
  \x1b[36mhabits\x1b[0m               — Analyze repeated spending patterns
  \x1b[36mforecast\x1b[0m             — Project end-of-month spending
  \x1b[36mcompare\x1b[0m              — Compare to a previous statement

  \x1b[1mManagement\x1b[0m
  \x1b[36mbudget <cat> <amt>\x1b[0m   — Update a category budget (e.g. "budget FOOD 5000")
  \x1b[36maddcategory <name>\x1b[0m   — Create a new category
  \x1b[36mreclassify\x1b[0m           — Move transactions to a different category
  \x1b[36mrecategorize\x1b[0m         — Re-run transaction categorization
  \x1b[36mexport\x1b[0m               — Save report to file
  \x1b[36mload <file>\x1b[0m          — Load a different statement file

  \x1b[36mhelp\x1b[0m                 — Show this message
  \x1b[36mexit\x1b[0m                 — Quit

Or ask a question in natural language.
`;
  process.stdout.write(help);
  return help;
}

module.exports = { handleQuery, classifyIntent, showHelp };
