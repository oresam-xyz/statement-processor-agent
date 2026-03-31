import pytest
from statement_processor.agent import match_direct_command, _infer_category_intent
from statement_processor.reclassify import _extract_reclassify_parts
from statement_processor.db import get_connection, init_db


@pytest.fixture
def conn():
    c = get_connection(":memory:")
    init_db(c)
    return c


class TestMatchDirectCommand:
    def test_basic_commands(self):
        assert match_direct_command("help")["intent"] == "HELP"
        assert match_direct_command("report")["intent"] == "REPORT"
        assert match_direct_command("top")["intent"] == "TOP"
        assert match_direct_command("timeline")["intent"] == "TIMELINE"

    def test_with_args(self):
        result = match_direct_command("search WOOLWORTHS")
        assert result["intent"] == "SEARCH"
        assert result["args"] == "WOOLWORTHS"

    def test_budget_with_args(self):
        result = match_direct_command("budget FOOD 5000")
        assert result["intent"] == "BUDGET"
        assert result["args"] == "FOOD 5000"

    def test_aliases(self):
        assert match_direct_command("list")["intent"] == "TRANSACTIONS"
        assert match_direct_command("find")["intent"] == "SEARCH"
        assert match_direct_command("cat")["intent"] == "CATEGORY"
        assert match_direct_command("petrol")["intent"] == "FUEL"
        assert match_direct_command("diesel")["intent"] == "FUEL"

    def test_unknown_command(self):
        assert match_direct_command("unknown") is None

    def test_case_insensitive(self):
        assert match_direct_command("HELP")["intent"] == "HELP"
        assert match_direct_command("Report")["intent"] == "REPORT"

    def test_reset(self):
        result = match_direct_command("reset transactions")
        assert result["intent"] == "RESET"
        assert result["args"] == "transactions"

    def test_settings(self):
        result = match_direct_command("settings base_salary 35000")
        assert result["intent"] == "SETTINGS"
        assert result["args"] == "base_salary 35000"

    def test_move_alias(self):
        result = match_direct_command("move HETZNER to SUBSCRIPTION")
        assert result["intent"] == "RECLASSIFY"


class TestExtractReclassifyParts:
    def test_move_to(self):
        desc, cat = _extract_reclassify_parts("move HETZNER to SUBSCRIPTION")
        assert desc.upper() == "HETZNER"
        assert cat == "SUBSCRIPTION"

    def test_reclassify_as(self):
        desc, cat = _extract_reclassify_parts("reclassify WOOLWORTHS as FOOD")
        assert desc.upper() == "WOOLWORTHS"
        assert cat == "FOOD"

    def test_with_any_transaction(self):
        desc, cat = _extract_reclassify_parts("move any HETZNER transaction to SUBSCRIPTION")
        assert "HETZNER" in desc.upper()
        assert cat == "SUBSCRIPTION"

    def test_should_be(self):
        desc, cat = _extract_reclassify_parts("HETZNER should be SUBSCRIPTION")
        assert desc.upper() == "HETZNER"
        assert cat == "SUBSCRIPTION"

    def test_no_match(self):
        desc, cat = _extract_reclassify_parts("what is this")
        assert desc is None
        assert cat is None


class TestInferCategoryIntent:
    def test_matches_category(self, conn):
        result = _infer_category_intent("FOOD", conn)
        assert result == "FOOD"

    def test_long_query_no_match(self, conn):
        result = _infer_category_intent("how much did I spend on FOOD this month", conn)
        assert result is None

    def test_short_query_match(self, conn):
        result = _infer_category_intent("show FOOD", conn)
        assert result == "FOOD"

    def test_no_category_match(self, conn):
        result = _infer_category_intent("hello", conn)
        assert result is None
