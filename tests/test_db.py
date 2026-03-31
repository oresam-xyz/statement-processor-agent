import pytest
from datetime import date
from statement_processor.db import (
    get_connection, init_db, get_setting, set_setting, get_all_settings,
    get_categories, get_category_by_name, add_category, update_category_budget,
    add_keyword, match_by_keyword,
    insert_transactions, get_transaction_ids_for_statement,
    save_categorizations, get_cached_categorizations, update_categorization,
    clear_categorizations_for_statement,
    get_assets, upsert_asset, get_asset_by_name, delete_asset,
    clear_all_assets, clear_all_transactions, clear_all_keywords,
)


@pytest.fixture
def conn():
    c = get_connection(":memory:")
    init_db(c)
    return c


class TestInitDb:
    def test_seeds_settings(self, conn):
        settings = get_all_settings(conn)
        keys = {s["key"] for s in settings}
        assert "base_salary" in keys
        assert "ollama_model" in keys

    def test_seeds_categories(self, conn):
        cats = get_categories(conn)
        names = {c["name"] for c in cats}
        assert "FOOD" in names
        assert "RENT" in names
        assert "INCOME" in names


class TestSettings:
    def test_get_default(self, conn):
        assert get_setting(conn, "base_salary") == "0"

    def test_get_missing(self, conn):
        assert get_setting(conn, "nonexistent") is None

    def test_get_missing_with_default(self, conn):
        assert get_setting(conn, "nonexistent", "fallback") == "fallback"

    def test_set_and_get(self, conn):
        set_setting(conn, "base_salary", "50000")
        assert get_setting(conn, "base_salary") == "50000"

    def test_get_all(self, conn):
        settings = get_all_settings(conn)
        assert len(settings) > 0
        assert all("key" in s and "value" in s for s in settings)


class TestCategories:
    def test_get_categories(self, conn):
        cats = get_categories(conn)
        assert len(cats) > 0
        assert all("name" in c and "budget" in c and "descriptions" in c for c in cats)

    def test_get_category_by_name(self, conn):
        cat = get_category_by_name(conn, "FOOD")
        assert cat is not None
        assert cat["name"] == "FOOD"

    def test_get_category_by_name_missing(self, conn):
        assert get_category_by_name(conn, "NONEXISTENT") is None

    def test_add_category(self, conn):
        cat_id = add_category(conn, "SUBSCRIPTION", budget=500, discretionary=True)
        assert cat_id > 0
        cat = get_category_by_name(conn, "SUBSCRIPTION")
        assert cat is not None
        assert cat["budget"] == 500

    def test_update_budget(self, conn):
        update_category_budget(conn, "FOOD", 5000)
        cat = get_category_by_name(conn, "FOOD")
        assert cat["budget"] == 5000

    def test_keywords(self, conn):
        add_keyword(conn, "FOOD", "WOOLWORTHS")
        cat = get_category_by_name(conn, "FOOD")
        assert "WOOLWORTHS" in cat["descriptions"]

    def test_match_by_keyword(self, conn):
        add_keyword(conn, "FOOD", "WOOLWORTHS")
        assert match_by_keyword(conn, "WOOLWORTHS FOOD STORE") == "FOOD"

    def test_match_by_keyword_no_match(self, conn):
        assert match_by_keyword(conn, "RANDOM DESCRIPTION") is None


class TestTransactions:
    def _make_txns(self):
        return [
            {"date": date(2024, 3, 15), "amount": -500, "type": "POS", "description": "SPAR"},
            {"date": date(2024, 3, 16), "amount": -200, "type": "POS", "description": "WOOLWORTHS"},
        ]

    def test_insert_new(self, conn):
        new, dup = insert_transactions(conn, "test.csv", self._make_txns())
        assert new == 2
        assert dup == 0

    def test_insert_duplicates(self, conn):
        txns = self._make_txns()
        insert_transactions(conn, "test.csv", txns)
        new, dup = insert_transactions(conn, "test.csv", txns)
        assert new == 0
        assert dup == 2

    def test_get_ids(self, conn):
        insert_transactions(conn, "test.csv", self._make_txns())
        ids = get_transaction_ids_for_statement(conn, "test.csv")
        assert len(ids) == 2


class TestCategorizations:
    def test_save_and_get(self, conn):
        txns = [{"date": date(2024, 3, 15), "amount": -500, "type": "POS", "description": "SPAR"}]
        insert_transactions(conn, "test.csv", txns)
        ids = get_transaction_ids_for_statement(conn, "test.csv")

        save_categorizations(conn, [{"transaction_id": ids[0], "category": "FOOD", "confidence": 0.9, "resolved_via": "llm"}])
        cached = get_cached_categorizations(conn, "test.csv")
        assert len(cached) == 1
        assert cached[0]["category"] == "FOOD"

    def test_update_categorization(self, conn):
        txns = [{"date": date(2024, 3, 15), "amount": -500, "type": "POS", "description": "SPAR"}]
        insert_transactions(conn, "test.csv", txns)
        ids = get_transaction_ids_for_statement(conn, "test.csv")

        save_categorizations(conn, [{"transaction_id": ids[0], "category": "OTHER", "confidence": 0.5, "resolved_via": "llm"}])
        update_categorization(conn, ids[0], "FOOD", 1.0, "user")

        cached = get_cached_categorizations(conn, "test.csv")
        assert cached[0]["category"] == "FOOD"
        assert cached[0]["confidence"] == 1.0

    def test_clear_for_statement(self, conn):
        txns = [{"date": date(2024, 3, 15), "amount": -500, "type": "POS", "description": "SPAR"}]
        insert_transactions(conn, "test.csv", txns)
        ids = get_transaction_ids_for_statement(conn, "test.csv")
        save_categorizations(conn, [{"transaction_id": ids[0], "category": "FOOD", "confidence": 0.9}])

        clear_categorizations_for_statement(conn, "test.csv")
        assert get_cached_categorizations(conn, "test.csv") is None


class TestAssets:
    def test_upsert_and_get(self, conn):
        upsert_asset(conn, "Car", 200000, 50000)
        assets = get_assets(conn)
        assert len(assets) == 1
        assert assets[0]["name"] == "Car"
        assert assets[0]["value"] == 200000

    def test_get_by_name(self, conn):
        upsert_asset(conn, "Car", 200000)
        asset = get_asset_by_name(conn, "car")
        assert asset is not None
        assert asset["name"] == "Car"

    def test_delete(self, conn):
        upsert_asset(conn, "Car", 200000)
        count = delete_asset(conn, "Car")
        assert count == 1
        assert get_assets(conn) == []

    def test_clear_all(self, conn):
        upsert_asset(conn, "Car", 200000)
        upsert_asset(conn, "House", 1000000)
        count = clear_all_assets(conn)
        assert count == 2
        assert get_assets(conn) == []


class TestClearAll:
    def test_clear_all_transactions(self, conn):
        txns = [{"date": date(2024, 3, 15), "amount": -500, "type": "POS", "description": "SPAR"}]
        insert_transactions(conn, "test.csv", txns)
        count = clear_all_transactions(conn)
        assert count == 1
        assert get_transaction_ids_for_statement(conn, "test.csv") == []

    def test_clear_all_keywords(self, conn):
        add_keyword(conn, "FOOD", "SPAR")
        clear_all_keywords(conn)
        assert match_by_keyword(conn, "SPAR") is None
