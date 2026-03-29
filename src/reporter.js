const { format } = require("date-fns");
const ollama = require("./ollama");
const { calculateTrafficLight } = require("./parser");
const settings = require("../settings.json");

/**
 * Build category totals from categorized transactions.
 */
function buildTotals(transactions, categorized) {
  const totals = {};

  for (let i = 0; i < transactions.length; i++) {
    const txn = transactions[i];
    const cat = categorized[i];

    // Skip income and transfers
    if (cat.category === "INCOME" || cat.category === "TRANSFER") continue;

    const amount = Math.abs(txn.amount);

    if (!totals[cat.category]) {
      totals[cat.category] = { name: cat.category, spent: 0, count: 0 };
    }
    totals[cat.category].spent += amount;
    totals[cat.category].count += 1;
  }

  // Round totals
  for (const t of Object.values(totals)) {
    t.spent = +t.spent.toFixed(2);
  }

  return Object.values(totals);
}

/**
 * Generate the legacy traffic-light report.
 */
function generateLegacyReport(ctx) {
  const totals = buildTotals(ctx.transactions, ctx.categorizedTransactions);
  let report = "Budget Report\n\n";
  report += `Statement: ${ctx.statementFile}\n`;
  report += `Month start: ${format(ctx.monthStart, "dd MMMM yyyy")}\n`;
  report += `Progress: ${ctx.monthProgressPercent.toFixed(0)}% through month\n\n`;

  for (const total of totals) {
    const category = settings.categories.find((c) => c.name === total.name);
    if (!category) {
      report += `${total.name}: R${total.spent.toFixed(2)} (${total.count} txns)\n`;
      continue;
    }

    const status = calculateTrafficLight(category, total.spent, ctx.monthProgressPercent);
    const color =
      status === "GREEN" ? "\x1b[32m" :
      status === "ORANGE" ? "\x1b[33m" :
      status === "RED" ? "\x1b[31m" :
      "\x1b[36m";

    report += `${color}${total.name}: R${total.spent.toFixed(2)} / R${category.budget} (${status})\x1b[0m\n`;
    total.budget = category.budget;
    total.status = status;
  }

  ctx.totals = totals;
  return report;
}

/**
 * Generate a smart LLM-powered report (streamed to stdout).
 */
async function generateSmartReport(ctx) {
  const totals = buildTotals(ctx.transactions, ctx.categorizedTransactions);
  ctx.totals = totals;

  const totalIncome = ctx.transactions
    .filter((t) => t.amount > 0)
    .reduce((sum, t) => sum + t.amount, 0);

  const totalExpenses = ctx.transactions
    .filter((t) => t.amount < 0)
    .reduce((sum, t) => sum + Math.abs(t.amount), 0);

  const budgetLines = totals.map((t) => {
    const cat = settings.categories.find((c) => c.name === t.name);
    const budget = cat ? `R${cat.budget}` : "no budget set";
    const status = cat
      ? calculateTrafficLight(cat, t.spent, ctx.monthProgressPercent)
      : "N/A";
    t.budget = cat?.budget;
    t.status = status;
    return `${t.name}: spent R${t.spent.toFixed(2)} of ${budget} (${status}) — ${t.count} transactions`;
  }).join("\n");

  const messages = [
    {
      role: "system",
      content: `You are a personal finance advisor analyzing a South African's monthly budget. Be concise, specific, and actionable. Use the person's actual numbers. Use Rands (R) for currency.`,
    },
    {
      role: "user",
      content: `Here is my budget status (${ctx.monthProgressPercent.toFixed(0)}% through the month, started ${format(ctx.monthStart, "dd MMMM yyyy")}):

${budgetLines}

Total income: R${totalIncome.toFixed(2)}
Total expenses: R${totalExpenses.toFixed(2)}
Net: R${(totalIncome - totalExpenses).toFixed(2)}

Give me:
1. A brief overall assessment (1-2 sentences)
2. Categories that need attention (if any)
3. One specific actionable suggestion`,
    },
  ];

  process.stdout.write("\n\x1b[1mBudget Report\x1b[0m\n\n");
  const response = await ollama.streamToStdout(messages);
  ctx.addToHistory("assistant", response);
  return response;
}

module.exports = { generateSmartReport, generateLegacyReport, buildTotals };
