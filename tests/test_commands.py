import pytest
from datetime import date
from statement_processor.commands import format_txn_table, show_summary
from statement_processor.management import reset_handler, settings_handler
from statement_processor.context import Context
from statement_processor.db import get_connection, init_db


@pytest.fixture
def conn():
    c = get_connection(":memory:")
    init_db(c)
    return c


@pytest.fixture
def ctx(conn):
    return Context(
        conn=conn,
        transactions=[
            {"date": date(2024, 3, 15), "amount": -500, "description": "SPAR"},
        ],
        categorized_transactions=[{"category": "FOOD", "confidence": 0.9}],
        totals=[{"name": "FOOD", "spent": 500, "budget": 3000, "status": "GREEN"}],
        month_progress_percent=50.0,
    )


class TestFormatTxnTable:
    def test_empty(self, capsys):
        format_txn_table([])
        output = capsys.readouterr().out
        assert "No transactions found" in output

    def test_with_items(self, capsys):
        items = [
            {"date": date(2024, 3, 15), "amount": -500, "description": "SPAR", "category": "FOOD"},
        ]
        format_txn_table(items)
        output = capsys.readouterr().out
        assert "SPAR" in output
        assert "500" in output


class TestShowSummary:
    def test_output(self, capsys, ctx):
        show_summary(ctx)
        output = capsys.readouterr().out
        assert "Budget Summary" in output
        assert "FOOD" in output


class TestResetHandler:
    def test_transactions_warning(self, capsys, ctx):
        reset_handler("transactions", ctx)
        output = capsys.readouterr().out
        assert "delete ALL transactions" in output

    def test_assets_warning(self, capsys, ctx):
        reset_handler("assets", ctx)
        output = capsys.readouterr().out
        assert "delete ALL assets" in output

    def test_everything_warning(self, capsys, ctx):
        reset_handler("everything", ctx)
        output = capsys.readouterr().out
        assert "delete ALL transactions" in output

    def test_usage(self, capsys, ctx):
        reset_handler("", ctx)
        output = capsys.readouterr().out
        assert "Usage" in output

    def test_natural_language(self, capsys, ctx):
        reset_handler("clear all my transactions please", ctx)
        output = capsys.readouterr().out
        assert "delete ALL transactions" in output


class TestSettingsHandler:
    def test_view_all(self, capsys, ctx):
        settings_handler("", ctx)
        output = capsys.readouterr().out
        assert "Settings" in output
        assert "base_salary" in output

    def test_update_known_key(self, capsys, ctx):
        settings_handler("base_salary 35000", ctx)
        output = capsys.readouterr().out
        assert "Updated" in output

    def test_unknown_key(self, capsys, ctx):
        settings_handler("unknown_key value", ctx)
        output = capsys.readouterr().out
        assert "Unknown setting" in output

    def test_natural_language_shows_settings(self, capsys, ctx):
        settings_handler("what are my settings", ctx)
        output = capsys.readouterr().out
        assert "Settings" in output
