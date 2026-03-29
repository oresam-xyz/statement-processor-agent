const readline = require("readline");
const path = require("path");
const ollama = require("./src/ollama");
const { loadStatement } = require("./src/parser");
const { categorize } = require("./src/categorizer");
const { buildTotals } = require("./src/reporter");
const { calculateTrafficLight } = require("./src/parser");
const { handleQuery, showHelp } = require("./src/agent");
const Context = require("./src/context");
const settings = require("./settings.json");

const os = require("os");
const STATEMENTS_DIR = path.join(os.homedir(), "Downloads");

const rl = readline.createInterface({
  input: process.stdin,
  output: process.stdout,
});

const ctx = new Context();

function prompt() {
  rl.question("\n\x1b[1m> \x1b[0m", async (input) => {
    const trimmed = input.trim();
    if (!trimmed) return prompt();

    if (trimmed.toLowerCase() === "exit" || trimmed.toLowerCase() === "quit") {
      process.stdout.write("\x1b[90mGoodbye!\x1b[0m\n");
      rl.close();
      process.exit(0);
    }

    try {
      const result = await handleQuery(trimmed, ctx);

      // Handle special return values
      if (result === "recategorize") {
        await recategorize();
      } else if (result === "load") {
        const file = trimmed.replace(/^load\s*/i, "").trim();
        await loadNewStatement(file || null);
      }
    } catch (err) {
      process.stdout.write(`\x1b[31mError: ${err.message}\x1b[0m\n`);
    }

    prompt();
  });
}

async function recategorize() {
  process.stdout.write("\x1b[36mRe-categorizing transactions...\x1b[0m\n");

  // Clear cache by passing a modified filename won't work, so just re-run
  const { categorize: cat } = require("./src/categorizer");
  const fs = require("fs");
  const cachePath = path.join(__dirname, "processed", `${ctx.statementFile}-categories.json`);
  if (fs.existsSync(cachePath)) fs.unlinkSync(cachePath);

  ctx.categorizedTransactions = await categorize(ctx.transactions, ctx.statementFile, rl);
  const totals = buildTotals(ctx.transactions, ctx.categorizedTransactions);
  ctx.totals = totals.map((t) => {
    const cat = settings.categories.find((c) => c.name === t.name);
    t.budget = cat?.budget;
    t.status = cat ? calculateTrafficLight(cat, t.spent, ctx.monthProgressPercent) : "N/A";
    return t;
  });

  process.stdout.write(`\x1b[32mDone. ${ctx.transactions.length} transactions re-categorized.\x1b[0m\n`);
  printSummary();
}

async function loadNewStatement(filePath) {
  try {
    const data = loadStatement(STATEMENTS_DIR, settings.baseSalary, filePath);
    ctx.transactions = data.transactions;
    ctx.monthStart = data.monthStart;
    ctx.monthProgressPercent = data.monthProgressPercent;
    ctx.statementFile = data.fileName;
    ctx.conversationHistory = [];

    process.stdout.write(`\x1b[36mLoaded ${data.fileName} (${data.transactions.length} transactions)\x1b[0m\n`);
    process.stdout.write(`\x1b[36mCategorizing...\x1b[0m\n`);

    ctx.categorizedTransactions = await categorize(ctx.transactions, ctx.statementFile, rl);
    const totals = buildTotals(ctx.transactions, ctx.categorizedTransactions);
    ctx.totals = totals.map((t) => {
      const cat = settings.categories.find((c) => c.name === t.name);
      t.budget = cat?.budget;
      t.status = cat ? calculateTrafficLight(cat, t.spent, ctx.monthProgressPercent) : "N/A";
      return t;
    });

    printSummary();
  } catch (err) {
    process.stdout.write(`\x1b[31mFailed to load statement: ${err.message}\x1b[0m\n`);
  }
}

function printSummary() {
  process.stdout.write("\n\x1b[1m--- Budget Summary ---\x1b[0m\n\n");
  for (const t of ctx.totals) {
    const color =
      t.status === "GREEN" ? "\x1b[32m" :
      t.status === "ORANGE" ? "\x1b[33m" :
      t.status === "RED" ? "\x1b[31m" :
      t.status === "BILL" ? "\x1b[36m" :
      "\x1b[90m";
    process.stdout.write(
      `${color}  ${t.name}: R${t.spent.toFixed(2)}${t.budget ? ` / R${t.budget}` : ""} (${t.status})\x1b[0m\n`
    );
  }
}

async function main() {
  process.stdout.write("\n\x1b[1m🏦 Statement Processor Agent\x1b[0m\n\n");

  // Step 1: Check Ollama
  process.stdout.write("\x1b[90mChecking Ollama...\x1b[0m\n");
  const available = await ollama.isAvailable();
  if (!available) {
    process.exit(1);
  }
  process.stdout.write(`\x1b[32mOllama ready (${settings.ollama?.model || "mistral:latest"})\x1b[0m\n`);

  // Step 2: Load statement
  const fileArg = process.argv.find((a, i) => process.argv[i - 1] === "--file");
  try {
    await loadNewStatement(fileArg || null);
  } catch (err) {
    process.stdout.write(`\x1b[31mFailed to load statement: ${err.message}\x1b[0m\n`);
    process.exit(1);
  }

  // Step 3: Show help and enter REPL
  process.stdout.write("\n\x1b[90mType 'help' for commands or ask a question.\x1b[0m\n");
  prompt();
}

// Graceful shutdown
process.on("SIGINT", () => {
  process.stdout.write("\n\x1b[90mGoodbye!\x1b[0m\n");
  rl.close();
  process.exit(0);
});

main();
