from dataclasses import dataclass, field
from datetime import date


@dataclass
class Context:
    transactions: list = None
    month_start: date = None
    month_progress_percent: float = None
    categorized_transactions: list = None
    totals: list = None
    conversation_history: list = field(default_factory=list)
    statement_file: str = None
    conn: object = None

    def add_to_history(self, role, content):
        self.conversation_history.append({"role": role, "content": content})
        if len(self.conversation_history) > 20:
            self.conversation_history = self.conversation_history[-20:]

    def get_transactions_with_categories(self):
        result = []
        for i, txn in enumerate(self.transactions):
            cat = self.categorized_transactions[i] if i < len(self.categorized_transactions) else {}
            result.append({
                **txn,
                "category": cat.get("category", "?"),
                "confidence": cat.get("confidence", 0),
            })
        return result

    def get_financial_summary(self):
        if not self.totals:
            return "No statement loaded."

        lines = [f"{t['name']}: R{t['spent']:.2f} / R{t.get('budget', 0)} ({t.get('status', 'N/A')})" for t in self.totals]

        return "\n".join([
            f"Statement: {self.statement_file}",
            f"Month start: {self.month_start.strftime('%d %B %Y') if self.month_start else 'unknown'}",
            f"Progress: {self.month_progress_percent:.0f}% through month",
            "",
            *lines,
        ])
