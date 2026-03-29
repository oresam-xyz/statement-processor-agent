const fs = require("fs");
const path = require("path");
const _ = require("underscore");
const {
  getDaysInMonth,
  differenceInCalendarDays,
  format,
} = require("date-fns");

function getMostRecentFileName(dir) {
  const files = fs.readdirSync(dir).filter((f) => /^statement-.*\.csv$/i.test(f));
  if (!files.length) throw new Error("No statement-*.csv files found in " + dir);
  return _.max(files, function (f) {
    const fullpath = path.join(dir, f);
    return fs.statSync(fullpath).ctime;
  });
}

function parseDate(dateStr) {
  const year = +(dateStr[0] + dateStr[1] + dateStr[2] + dateStr[3]);
  const month = +(dateStr[4] + dateStr[5]) - 1;
  const day = +(dateStr[6] + dateStr[7]);
  return new Date(year, month, day);
}

function getFileOutput(input) {
  const array = input.split("\n").filter((line) => line.trim());
  const output = [];

  const hasHeader = array.length >= 3 && array[2].includes("OPEN BALANCE");
  const hasFooter = array.length >= 1 && array[array.length - 1].includes("CLOSE BALANCE");
  const start = hasHeader ? 3 : 0;
  const end = hasFooter ? array.length - 1 : array.length;

  for (let i = start; i < end; i++) {
    const item = array[i];
    const columns = item.split(",");

    const desc = columns[5];
    const useType = !desc || /^\d+$/.test(desc.trim());

    output.push({
      amount: +columns[3],
      type: columns[4],
      description: useType ? columns[4] : desc,
      date: parseDate(columns[1]),
    });
  }

  return output;
}

function getMonthStart(fileOutput, baseSalary) {
  const sorted = [...fileOutput].sort((a, b) => (a.date < b.date ? 1 : -1));

  const salaryTxn = sorted.find(
    (t) =>
      t.description.toUpperCase().includes("SALARY") &&
      t.amount >= baseSalary
  );

  if (!salaryTxn) {
    if (fileOutput.length === 0) return new Date();
    const sorted = [...fileOutput].sort((a, b) => (a.date > b.date ? 1 : -1));
    return sorted[0].date;
  }

  return salaryTxn.date;
}

function progressThroughMonth(monthStart) {
  const now = new Date();
  const daysProgress = differenceInCalendarDays(now, monthStart);
  const numberOfDaysInMonth = getDaysInMonth(monthStart);
  return (daysProgress / numberOfDaysInMonth) * 100;
}

function calculateTrafficLight(category, spent, monthProgressPercent) {
  if (!category.discretionary) return "BILL";

  const adjustedBudget = (category.budget * monthProgressPercent) / 100;
  const budgetTolerance = (category.budget * 10) / 100;
  const orangeBoundary = Math.max(adjustedBudget - budgetTolerance, 0);
  const redBoundary = Math.min(
    adjustedBudget + budgetTolerance,
    category.budget
  );

  if (spent <= orangeBoundary) return "GREEN";
  if (spent >= redBoundary) return "RED";
  return "ORANGE";
}

const LEDGER_DIR = path.join(__dirname, "..", "processed");
const LEDGER_PATH = path.join(LEDGER_DIR, "ledger.json");

function txnKey(t) {
  const dateStr = format(t.date, "yyyyMMdd");
  return `${dateStr}|${t.amount}|${t.description}`;
}

function loadLedger() {
  try {
    if (fs.existsSync(LEDGER_PATH)) {
      return new Set(JSON.parse(fs.readFileSync(LEDGER_PATH, "utf-8")));
    }
  } catch {}
  return new Set();
}

function saveLedger(ledger) {
  if (!fs.existsSync(LEDGER_DIR)) fs.mkdirSync(LEDGER_DIR, { recursive: true });
  fs.writeFileSync(LEDGER_PATH, JSON.stringify([...ledger], null, 2));
}

function loadStatement(statementsDir, baseSalary, filePath) {
  const file = filePath || getMostRecentFileName(statementsDir);
  const fullPath = path.resolve(statementsDir, file);
  const parsedCsv = fs.readFileSync(fullPath).toString();

  const allTransactions = getFileOutput(parsedCsv);
  const ledger = loadLedger();

  const transactions = allTransactions.filter((t) => !ledger.has(txnKey(t)));
  const dupeCount = allTransactions.length - transactions.length;

  if (dupeCount > 0) {
    process.stdout.write(`\x1b[33mSkipped ${dupeCount} duplicate transaction(s)\x1b[0m\n`);
  }

  // Add new transactions to ledger
  for (const t of transactions) {
    ledger.add(txnKey(t));
  }
  saveLedger(ledger);

  const monthStart = getMonthStart(transactions, baseSalary);
  const monthProgressPercent = progressThroughMonth(monthStart);

  return {
    fileName: file,
    transactions,
    monthStart,
    monthProgressPercent,
  };
}

module.exports = {
  getMostRecentFileName,
  parseDate,
  getFileOutput,
  getMonthStart,
  progressThroughMonth,
  calculateTrafficLight,
  loadStatement,
};
