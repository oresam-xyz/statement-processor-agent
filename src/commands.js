const fs = require("fs");
const path = require("path");
const { format } = require("date-fns");
const { cleanMerchantName } = require("./search");
const { calculateTrafficLight } = require("./parser");
const { generateLegacyReport } = require("./reporter");
const settings = require("../settings.json");

const CACHE_DIR = path.join(__dirname, "..", "processed");

function formatTxnTable(items) {
  if (items.length === 0) {
    process.stdout.write("\x1b[90m  No transactions found.\x1b[0m\n");
    return;
  }

  process.stdout.write("\n");
  process.stdout.write(
    `\x1b[90m  ${"Date".padEnd(12)} ${"Description".padEnd(32)} ${"Amount".padStart(10)}  Category\x1b[0m\n`
  );
  process.stdout.write(`\x1b[90m  ${"─".repeat(70)}\x1b[0m\n`);

  for (const item of items) {
    const date = format(item.date, "yyyy-MM-dd");
    const desc = item.description.length > 30
      ? item.description.substring(0, 28) + ".."
      : item.description.padEnd(30);
    const amount = `R${Math.abs(item.amount).toFixed(2)}`.padStart(10);
    const color = item.amount < 0 ? "\x1b[31m" : "\x1b[32m";
    const sign = item.amount < 0 ? "-" : "+";

    process.stdout.write(
      `  ${date}  ${desc}  ${color}${sign}${amount}\x1b[0m  \x1b[36m${item.category}\x1b[0m\n`
    );
  }

  process.stdout.write("\n");
}

function listTransactions(args, ctx) {
  let items = ctx.getTransactionsWithCategories();

  if (args) {
    const amountMatch = args.match(/^([><])(\d+(?:\.\d+)?)$/);
    if (amountMatch) {
      const op = amountMatch[1];
      const threshold = parseFloat(amountMatch[2]);
      items = items.filter((t) =>
        op === ">" ? Math.abs(t.amount) > threshold : Math.abs(t.amount) < threshold
      );
    } else {
      const filter = args.toUpperCase();
      items = items.filter((t) => t.category.toUpperCase() === filter);
    }
  }

  process.stdout.write(`\x1b[1m${items.length} transaction(s)\x1b[0m`);
  formatTxnTable(items);

  const total = items.reduce((s, t) => s + t.amount, 0);
  process.stdout.write(`  \x1b[1mNet: R${total.toFixed(2)}\x1b[0m\n`);
}

function searchTransactions(term, ctx) {
  if (!term) {
    process.stdout.write("\x1b[33mUsage: search <term>\x1b[0m\n");
    return;
  }

  const items = ctx.getTransactionsWithCategories();
  const upper = term.toUpperCase();
  const matches = items.filter(
    (t) =>
      t.description.toUpperCase().includes(upper) ||
      cleanMerchantName(t.description).toUpperCase().includes(upper)
  );

  process.stdout.write(`\x1b[1m${matches.length} match(es) for "${term}"\x1b[0m`);
  formatTxnTable(matches);

  if (matches.length > 0) {
    const total = matches.reduce((s, t) => s + t.amount, 0);
    process.stdout.write(`  \x1b[1mTotal: R${total.toFixed(2)}\x1b[0m\n`);
  }
}

function showCategory(name, ctx) {
  if (!name) {
    process.stdout.write("\x1b[33mUsage: category <name>\x1b[0m\n");
    return;
  }

  const upper = name.toUpperCase();
  const cat = settings.categories.find((c) => c.name === upper);

  if (!cat) {
    process.stdout.write(`\x1b[31mUnknown category "${name}". Available: ${settings.categories.map((c) => c.name).join(", ")}\x1b[0m\n`);
    return;
  }

  const items = ctx.getTransactionsWithCategories().filter(
    (t) => t.category === upper
  );

  const spent = items.reduce((s, t) => s + Math.abs(t.amount), 0);
  const status = calculateTrafficLight(cat, spent, ctx.monthProgressPercent);

  process.stdout.write(`\n\x1b[1m${cat.name}\x1b[0m\n`);
  process.stdout.write(`  Budget: R${cat.budget}  |  Spent: R${spent.toFixed(2)}  |  Status: `);

  const statusColor =
    status === "GREEN" ? "\x1b[32m" :
    status === "ORANGE" ? "\x1b[33m" :
    status === "RED" ? "\x1b[31m" :
    "\x1b[36m";
  process.stdout.write(`${statusColor}${status}\x1b[0m\n`);

  if (cat.budget > 0) {
    const pct = ((spent / cat.budget) * 100).toFixed(0);
    process.stdout.write(`  Used: ${pct}% of budget  |  ${cat.discretionary ? "Discretionary" : "Fixed bill"}\n`);
  }

  formatTxnTable(items);
}

function showTopExpenses(ctx) {
  const items = ctx.getTransactionsWithCategories()
    .filter((t) => t.amount < 0)
    .sort((a, b) => a.amount - b.amount)
    .slice(0, 10);

  process.stdout.write("\x1b[1mTop 10 Expenses\x1b[0m");
  formatTxnTable(items);
}

function showTimeline(ctx) {
  const items = ctx.getTransactionsWithCategories()
    .filter((t) => t.amount < 0)
    .sort((a, b) => a.date - b.date);

  const byDay = {};
  for (const t of items) {
    const key = format(t.date, "yyyy-MM-dd");
    if (!byDay[key]) byDay[key] = { total: 0, count: 0 };
    byDay[key].total += Math.abs(t.amount);
    byDay[key].count++;
  }

  const days = Object.keys(byDay).sort();
  if (days.length === 0) {
    process.stdout.write("\x1b[90mNo spending data.\x1b[0m\n");
    return;
  }

  process.stdout.write("\n\x1b[1mDaily Spending\x1b[0m\n\n");

  let weekTotal = 0;
  let weekNum = 1;
  const maxAmount = Math.max(...Object.values(byDay).map((d) => d.total));

  for (let i = 0; i < days.length; i++) {
    const day = days[i];
    const data = byDay[day];
    const barLen = Math.round((data.total / maxAmount) * 30);
    const bar = "█".repeat(barLen);

    process.stdout.write(
      `  ${day}  R${data.total.toFixed(2).padStart(9)}  \x1b[36m${bar}\x1b[0m  (${data.count} txn)\n`
    );

    weekTotal += data.total;

    if ((i + 1) % 7 === 0 || i === days.length - 1) {
      process.stdout.write(`\x1b[33m  Week ${weekNum} total: R${weekTotal.toFixed(2)}\x1b[0m\n\n`);
      weekTotal = 0;
      weekNum++;
    }
  }

  const grandTotal = items.reduce((s, t) => s + Math.abs(t.amount), 0);
  const avg = grandTotal / days.length;
  process.stdout.write(`  \x1b[1mDaily average: R${avg.toFixed(2)}\x1b[0m\n`);
}

function showUnmatched(ctx) {
  const items = ctx.getTransactionsWithCategories().filter(
    (t) => t.category === "OTHER"
  );

  process.stdout.write(`\x1b[1m${items.length} unmatched transaction(s)\x1b[0m`);
  formatTxnTable(items);

  if (items.length > 0) {
    const total = items.reduce((s, t) => s + Math.abs(t.amount), 0);
    process.stdout.write(`  \x1b[1mTotal: R${total.toFixed(2)}\x1b[0m\n`);
  }
}

function updateBudget(args, ctx) {
  if (!args) {
    process.stdout.write("\x1b[33mUsage: budget <category> <amount>\x1b[0m\n");
    return;
  }

  const parts = args.trim().split(/\s+/);
  const amount = parseFloat(parts[parts.length - 1]);
  const catName = parts.slice(0, -1).join(" ").toUpperCase();

  if (isNaN(amount) || !catName) {
    process.stdout.write("\x1b[33mUsage: budget <category> <amount>\x1b[0m\n");
    return;
  }

  const cat = settings.categories.find((c) => c.name === catName);
  if (!cat) {
    process.stdout.write(`\x1b[31mUnknown category "${catName}". Available: ${settings.categories.map((c) => c.name).join(", ")}\x1b[0m\n`);
    return;
  }

  // Update in-memory
  cat.budget = amount;

  // Persist to disk
  const settingsPath = path.join(__dirname, "..", "settings.json");
  const current = JSON.parse(fs.readFileSync(settingsPath, "utf-8"));
  const diskCat = current.categories.find((c) => c.name === catName);
  if (diskCat) {
    diskCat.budget = amount;
    fs.writeFileSync(settingsPath, JSON.stringify(current, null, 4));
  }

  // Rebuild totals
  const { buildTotals } = require("./reporter");
  const totals = buildTotals(ctx.transactions, ctx.categorizedTransactions);
  ctx.totals = totals.map((t) => {
    const c = settings.categories.find((sc) => sc.name === t.name);
    t.budget = c?.budget;
    t.status = c ? calculateTrafficLight(c, t.spent, ctx.monthProgressPercent) : "N/A";
    return t;
  });

  process.stdout.write(`\x1b[32mUpdated ${catName} budget to R${amount}\x1b[0m\n`);
}

function addCategory(name, ctx) {
  if (!name) {
    process.stdout.write("\x1b[33mUsage: addcategory <name>\x1b[0m\n");
    return;
  }

  const upper = name.toUpperCase();
  if (settings.categories.find((c) => c.name === upper)) {
    process.stdout.write(`\x1b[33mCategory "${upper}" already exists.\x1b[0m\n`);
    return;
  }

  const newCat = { name: upper, budget: 0, discretionary: true, descriptions: [] };

  // Update in-memory
  settings.categories.push(newCat);

  // Persist to disk
  const settingsPath = path.join(__dirname, "..", "settings.json");
  const current = JSON.parse(fs.readFileSync(settingsPath, "utf-8"));
  current.categories.push(newCat);
  fs.writeFileSync(settingsPath, JSON.stringify(current, null, 4));

  process.stdout.write(`\x1b[32mAdded category "${upper}" (budget: R0, discretionary)\x1b[0m\n`);
  process.stdout.write(`\x1b[90mUse "budget ${upper} <amount>" to set a budget, or "reclassify <merchant> ${upper}" to assign transactions.\x1b[0m\n`);
}

function exportReport(ctx) {
  if (!ctx.totals) {
    process.stdout.write("\x1b[31mNo statement loaded.\x1b[0m\n");
    return;
  }

  // Build plain text report
  const lines = [];
  lines.push(`Statement Report: ${ctx.statementFile}`);
  lines.push(`Generated: ${new Date().toISOString()}`);
  lines.push(`Month start: ${ctx.monthStart.toDateString()}`);
  lines.push(`Progress: ${ctx.monthProgressPercent.toFixed(0)}% through month`);
  lines.push("");
  lines.push("Budget Summary");
  lines.push("─".repeat(60));

  for (const t of ctx.totals) {
    const budgetStr = t.budget ? ` / R${t.budget}` : "";
    lines.push(`  ${t.name.padEnd(20)} R${t.spent.toFixed(2).padStart(10)}${budgetStr}  (${t.status})`);
  }

  lines.push("");
  lines.push("All Transactions");
  lines.push("─".repeat(60));

  const items = ctx.getTransactionsWithCategories().sort((a, b) => a.date - b.date);
  for (const t of items) {
    const date = format(t.date, "yyyy-MM-dd");
    const desc = t.description.substring(0, 30).padEnd(30);
    const sign = t.amount < 0 ? "-" : "+";
    lines.push(`  ${date}  ${desc}  ${sign}R${Math.abs(t.amount).toFixed(2).padStart(9)}  ${t.category}`);
  }

  if (!fs.existsSync(CACHE_DIR)) fs.mkdirSync(CACHE_DIR, { recursive: true });
  const outPath = path.join(CACHE_DIR, `${ctx.statementFile}-report.txt`);
  fs.writeFileSync(outPath, lines.join("\n"));

  process.stdout.write(`\x1b[32mReport saved to ${outPath}\x1b[0m\n`);
}

module.exports = {
  listTransactions,
  searchTransactions,
  showCategory,
  showTopExpenses,
  showTimeline,
  showUnmatched,
  updateBudget,
  addCategory,
  exportReport,
};
