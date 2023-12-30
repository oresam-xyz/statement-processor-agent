const fs = require("fs");
const path = require("path");
const _ = require("underscore");
const settings = require("./settings.json");
const {
  getDaysInMonth,
  differenceInCalendarDays,
  format,
} = require("date-fns");
const chokidar = require("chokidar");

/**
 * TO DO
 *
 * Make the month progress more efficient by calling it once and setting a global variable
 * categorise more expenses
 * calculate the number of days between one salary and another
 */

// global variables
let monthProgressPercent;
let monthStart;
const now = new Date();

function getMostRecentFileName(dir) {
  var files = fs.readdirSync(dir);

  // use underscore for max()
  return _.max(files, function (f) {
    var fullpath = path.join(dir, f);

    // ctime = creation time is used
    // replace with mtime for modification time
    return fs.statSync(fullpath).ctime;
  });
}

/**
 * Parses the standard bank csv date
 */
function parseDate(dateStr) {
  // dateStr = 20230221
  const year = +(dateStr[0] + dateStr[1] + dateStr[2] + dateStr[3]);
  const month = +(dateStr[4] + dateStr[5]) - 1;
  const day = +(dateStr[6] + dateStr[7]);

  return new Date(year, month, day);
}

/**
 * Parses the csv file into JSON
 * @param {*} input the parsed csv file
 */
function getFileOutput(input) {
  // take the array and split it for every line
  const array = input.split("\n");
  const output = [];

  // ignore the first 3 and last entry of the output
  for (let i = 3; i < array.length - 1; i++) {
    const item = array[i];
    const columns = item.split(",");

    output.push({
      amount: +columns[3],
      description: columns[5],
      date: parseDate(columns[1]),
    });
  }

  return output;
}

/**
 * Creates totals for each category from the start of the month (payday)
 * @param {*} transactions the output from the getFileOutput function
 */
function getCategoryTotals(transactions) {
  const totals = [];

  for (const txn of transactions) {
    if (txn.date < monthStart) continue;
    // find the category associated with the txn or default to other
    const category =
      settings.categories.find((cat) =>
        cat.descriptions.find((desc) => txn.description.includes(desc))
      ) || settings.categories.find((cat) => cat.name === "OTHER");

    const runningTotalForCategory = totals.find(
      (cat) => cat.name === category.name
    );
    const amount = +txn.amount.toFixed(2) * -1;

    if (!runningTotalForCategory) {
      totals.push({
        name: category.name,
        spent: amount,
      });

      continue;
    }

    runningTotalForCategory.spent = runningTotalForCategory.spent + amount;
  }

  return totals;
}

/**
 * Calculates the start of the month based on the JSON file outpout
 */
function getMonthStart(fileOutput) {
  const tmpTotals = fileOutput.sort((a, b) => (a.date < b.date ? 1 : -1));

  monthStart = tmpTotals.find(
    (t) =>
      t.description.toUpperCase().includes("SALARY") &&
      t.amount >= settings.baseSalary
  ).date;

  return monthStart;
}

function progressThroughMonth() {
  const daysProgress = differenceInCalendarDays(monthStart, now) + 1;
  const numberOfDaysInMonth = getDaysInMonth(monthStart);
  const daysProgressPercent =
    (Math.abs(daysProgress) / numberOfDaysInMonth) * 100;

  return daysProgressPercent;
}

function calculateTrafficLight(category, total) {
  if (!category.discretionary) return "BILL";

  const adjustedBudget = (category.budget * monthProgressPercent) / 100;
  const budgetTolerance = (category.budget * 10) / 100;
  const orangeBoundary = Math.max(adjustedBudget - budgetTolerance, 0);
  const redBoundary = Math.min(
    adjustedBudget + budgetTolerance,
    category.budget
  );

  if (total.spent <= orangeBoundary) return "GREEN";

  if (total.spent >= redBoundary) return "RED";

  return "ORANGE";
}

function generateReportData(totals) {
  const data = [];

  for (const total of totals) {
    const category = settings.categories.find((cat) => cat.name === total.name);
    const trafficLight = calculateTrafficLight(category, total);

    const reportText = `${total.name}: ${total.spent.toFixed(2)}/${
      category.budget
    } (${trafficLight})\n`;

    data.push({
      category,
      total,
      text: reportText,
      trafficLight,
    });
  }

  return data;
}

function generateReport(totals) {
  const reportData = generateReportData(totals);
  reportData.sort((a, b) => (a.trafficLight === "BILL" ? -1 : 1));
  let report = "Report for this month\n\n";

  report += `Start of month: ${format(monthStart, "dd MMMM yyyy")}\n`;
  report += `Progress through month: ${monthProgressPercent}%\n\n`;

  for (const reportInfo of reportData) {
    report += reportInfo.text;
  }

  return report;
}

function processRecentFile() {
  const recentFile = getMostRecentFileName("./statements");
  const fullPath = path.join(__dirname, `./statements/${recentFile}`);
  const parsedCsv = fs.readFileSync(fullPath).toString();

  const output = getFileOutput(parsedCsv);
  getMonthStart(output);
  monthProgressPercent = progressThroughMonth();
  const totals = getCategoryTotals(output);
  const report = generateReport(totals);

  fs.writeFileSync(`./processed/${recentFile}.txt`, report);
}

// // initialize watcher
// console.log("Watching for files");
// chokidar.watch("C:\\Users\\Sam\\Downloads"), () => {
//   console.log("New file received");
//   processRecentFile();
// });

processRecentFile();
