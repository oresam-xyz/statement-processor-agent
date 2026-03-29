const { format } = require("date-fns");
const ollama = require("./ollama");
const { cleanMerchantName } = require("./search");
const settings = require("../settings.json");

/**
 * Group transactions by merchant (fuzzy match on cleaned description).
 */
function groupByMerchant(transactions, categorized) {
  const groups = {};

  for (let i = 0; i < transactions.length; i++) {
    const txn = transactions[i];
    const cat = categorized[i];
    if (cat.category === "INCOME" || cat.category === "TRANSFER") continue;
    if (txn.amount > 0) continue; // skip credits

    const merchant = cleanMerchantName(txn.description) || txn.description;
    const key = merchant.toUpperCase();

    if (!groups[key]) {
      groups[key] = {
        merchant,
        transactions: [],
        totalSpent: 0,
        category: cat.category,
      };
    }

    groups[key].transactions.push(txn);
    groups[key].totalSpent += Math.abs(txn.amount);
  }

  // Calculate stats
  for (const group of Object.values(groups)) {
    group.count = group.transactions.length;
    group.avgAmount = group.totalSpent / group.count;
    group.totalSpent = +group.totalSpent.toFixed(2);
    group.avgAmount = +group.avgAmount.toFixed(2);
  }

  return Object.values(groups);
}

/**
 * Detect anomalies using rule-based pre-filtering.
 */
function detectRuleBasedAnomalies(transactions) {
  const debits = transactions.filter((t) => t.amount < 0);
  if (debits.length === 0) return [];

  const amounts = debits.map((t) => Math.abs(t.amount));
  const avg = amounts.reduce((a, b) => a + b, 0) / amounts.length;
  const flags = [];

  // Flag transactions > 2x average
  for (const txn of debits) {
    if (Math.abs(txn.amount) > avg * 2) {
      flags.push({
        type: "large_amount",
        description: txn.description,
        amount: txn.amount,
        date: txn.date,
        reason: `R${Math.abs(txn.amount).toFixed(2)} is more than 2x the average (R${avg.toFixed(2)})`,
      });
    }
  }

  // Flag duplicate amounts on the same day
  const byDate = {};
  for (const txn of debits) {
    const key = format(txn.date, "yyyy-MM-dd");
    if (!byDate[key]) byDate[key] = [];
    byDate[key].push(txn);
  }

  for (const [date, txns] of Object.entries(byDate)) {
    const seen = {};
    for (const txn of txns) {
      const amtKey = Math.abs(txn.amount).toFixed(2);
      if (seen[amtKey]) {
        flags.push({
          type: "duplicate",
          description: `${seen[amtKey].description} & ${txn.description}`,
          amount: txn.amount,
          date: txn.date,
          reason: `Two transactions of R${amtKey} on ${date}`,
        });
      }
      seen[amtKey] = txn;
    }
  }

  return flags;
}

/**
 * Identify spending habits — frequent merchants with significant totals.
 */
function identifyHabits(merchantGroups) {
  return merchantGroups
    .filter((g) => g.count >= 2 && g.totalSpent >= 100)
    .sort((a, b) => b.totalSpent - a.totalSpent);
}

/**
 * Full anomaly + habit analysis via LLM.
 */
async function analyzeAnomalies(ctx) {
  const merchantGroups = groupByMerchant(
    ctx.transactions,
    ctx.categorizedTransactions
  );
  const ruleFlags = detectRuleBasedAnomalies(ctx.transactions);
  const habits = identifyHabits(merchantGroups);

  const txnList = ctx.transactions
    .filter((t) => t.amount < 0)
    .map(
      (t) =>
        `${format(t.date, "dd MMM")}: "${t.description}" R${Math.abs(t.amount).toFixed(2)}`
    )
    .join("\n");

  const habitSummary = habits
    .map(
      (h) =>
        `${h.merchant}: ${h.count} visits, R${h.avgAmount.toFixed(2)} avg, R${h.totalSpent.toFixed(2)} total (${h.category})`
    )
    .join("\n");

  const flagSummary = ruleFlags
    .map((f) => `[${f.type}] ${f.description}: ${f.reason}`)
    .join("\n");

  const messages = [
    {
      role: "system",
      content: `You are a financial analyst reviewing a South African's bank transactions for anomalies and spending habits. Be direct and specific. Use Rands (R).`,
    },
    {
      role: "user",
      content: `Analyze my transactions for anomalies and spending habits.

All debit transactions this month:
${txnList}

${flagSummary ? `\nRule-based flags:\n${flagSummary}` : ""}

${habitSummary ? `\nRepeated merchants:\n${habitSummary}` : ""}

Please provide:
1. Any suspicious or unusual transactions
2. Repeated spending habits (good and bad)
3. The total cost of each habit per month
4. Specific suggestions to cut spending (with estimated savings)`,
    },
  ];

  process.stdout.write("\n\x1b[1mAnomaly & Habit Analysis\x1b[0m\n\n");
  const response = await ollama.streamToStdout(messages);
  ctx.addToHistory("assistant", response);
  return response;
}

/**
 * Habits-only analysis via LLM.
 */
async function analyzeHabits(ctx) {
  const merchantGroups = groupByMerchant(
    ctx.transactions,
    ctx.categorizedTransactions
  );
  const habits = identifyHabits(merchantGroups);

  if (habits.length === 0) {
    const msg = "No significant repeated spending patterns detected this month.";
    process.stdout.write(`\n${msg}\n`);
    return msg;
  }

  const habitSummary = habits
    .map(
      (h) =>
        `${h.merchant}: ${h.count} visits × R${h.avgAmount.toFixed(2)} avg = R${h.totalSpent.toFixed(2)} total (${h.category})`
    )
    .join("\n");

  const messages = [
    {
      role: "system",
      content: `You are a personal finance coach reviewing spending habits. Be concise, non-judgmental but honest. Use Rands (R). Focus on actionable changes.`,
    },
    {
      role: "user",
      content: `Here are my repeated spending patterns this month:

${habitSummary}

For each habit:
1. Is this a potential bad habit or reasonable spending?
2. What would I save per month if I cut it by half?
3. One practical suggestion to reduce it`,
    },
  ];

  process.stdout.write("\n\x1b[1mSpending Habits\x1b[0m\n\n");
  const response = await ollama.streamToStdout(messages);
  ctx.addToHistory("assistant", response);
  return response;
}

module.exports = {
  analyzeAnomalies,
  analyzeHabits,
  groupByMerchant,
  detectRuleBasedAnomalies,
  identifyHabits,
};
