from datetime import date
from statement_processor.context import Context
from statement_processor.constants import CONVERSATION_HISTORY_LIMIT


class TestAddToHistory:
    def test_appends(self):
        ctx = Context()
        ctx.add_to_history("user", "hello")
        assert len(ctx.conversation_history) == 1
        assert ctx.conversation_history[0] == {"role": "user", "content": "hello"}

    def test_trims_at_limit(self):
        ctx = Context()
        for i in range(CONVERSATION_HISTORY_LIMIT + 10):
            ctx.add_to_history("user", f"message {i}")
        assert len(ctx.conversation_history) == CONVERSATION_HISTORY_LIMIT
        assert ctx.conversation_history[0]["content"] == f"message 10"


class TestGetTransactionsWithCategories:
    def test_normal(self):
        ctx = Context(
            transactions=[
                {"date": date(2024, 3, 15), "amount": -500, "description": "SPAR"},
            ],
            categorized_transactions=[
                {"category": "FOOD", "confidence": 0.9},
            ],
        )
        result = ctx.get_transactions_with_categories()
        assert len(result) == 1
        assert result[0]["category"] == "FOOD"
        assert result[0]["amount"] == -500

    def test_mismatched_lengths(self):
        ctx = Context(
            transactions=[
                {"date": date(2024, 3, 15), "amount": -500, "description": "SPAR"},
                {"date": date(2024, 3, 16), "amount": -200, "description": "WOOLWORTHS"},
            ],
            categorized_transactions=[
                {"category": "FOOD", "confidence": 0.9},
            ],
        )
        result = ctx.get_transactions_with_categories()
        assert len(result) == 2
        assert result[0]["category"] == "FOOD"
        assert result[1]["category"] == "?"


class TestGetFinancialSummary:
    def test_no_totals(self):
        ctx = Context()
        assert ctx.get_financial_summary() == "No statement loaded."

    def test_with_totals(self):
        ctx = Context(
            totals=[{"name": "FOOD", "spent": 1500, "budget": 3000, "status": "GREEN"}],
            statement_file="test.csv",
            month_start=date(2024, 3, 1),
            month_progress_percent=50.0,
        )
        summary = ctx.get_financial_summary()
        assert "test.csv" in summary
        assert "FOOD" in summary
        assert "50%" in summary
