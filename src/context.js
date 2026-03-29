class Context {
  constructor() {
    this.transactions = null;
    this.monthStart = null;
    this.monthProgressPercent = null;
    this.categorizedTransactions = null;
    this.totals = null;
    this.conversationHistory = [];
    this.statementFile = null;
  }

  addToHistory(role, content) {
    this.conversationHistory.push({ role, content });
    // Keep rolling window of last 10 exchanges (20 messages)
    if (this.conversationHistory.length > 20) {
      this.conversationHistory = this.conversationHistory.slice(-20);
    }
  }

  getTransactionsWithCategories() {
    return this.transactions.map((txn, i) => ({
      ...txn,
      category: this.categorizedTransactions[i]?.category || "?",
      confidence: this.categorizedTransactions[i]?.confidence || 0,
    }));
  }

  getFinancialSummary() {
    if (!this.totals) return "No statement loaded.";

    const lines = this.totals.map(
      (t) => `${t.name}: R${t.spent.toFixed(2)} / R${t.budget} (${t.status})`
    );

    return [
      `Statement: ${this.statementFile}`,
      `Month start: ${this.monthStart.toDateString()}`,
      `Progress: ${this.monthProgressPercent.toFixed(0)}% through month`,
      "",
      ...lines,
    ].join("\n");
  }
}

module.exports = Context;
