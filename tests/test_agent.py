import pytest
from statement_processor.agent import _infer_category_intent
from statement_processor.reclassify import _extract_reclassify_parts
from statement_processor.db import get_connection, init_db


@pytest.fixture
def conn():
    c = get_connection(":memory:")
    init_db(c)
    return c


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
