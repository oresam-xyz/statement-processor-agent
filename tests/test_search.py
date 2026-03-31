from statement_processor.search import clean_merchant_name


class TestCleanMerchantName:
    def test_removes_card_numbers(self):
        assert "1234*5678" not in clean_merchant_name("SPAR 1234*5678")

    def test_removes_date(self):
        result = clean_merchant_name("WOOLWORTHS 15 MAR")
        assert "MAR" not in result
        assert "WOOLWORTHS" in result

    def test_removes_cheque_card_purchase(self):
        result = clean_merchant_name("CHEQUE CARD PURCHASE SPAR")
        assert "CHEQUE CARD" not in result
        assert "SPAR" in result

    def test_removes_pos_purchase(self):
        result = clean_merchant_name("POS PURCHASE WOOLWORTHS")
        assert "POS PURCHASE" not in result

    def test_removes_yoco_prefix(self):
        result = clean_merchant_name("Yoco*COFFEE SHOP")
        assert "Yoco" not in result
        assert "COFFEE SHOP" in result

    def test_removes_payfast_prefix(self):
        result = clean_merchant_name("M*PAYFAST*NETFLIX")
        assert "M*PAYFAST" not in result
        assert "NETFLIX" in result

    def test_removes_www(self):
        result = clean_merchant_name("WWW.AMAZON.COM")
        assert "WWW." not in result

    def test_collapses_whitespace(self):
        result = clean_merchant_name("SPAR    GROCERY   STORE")
        assert "  " not in result

    def test_empty_string(self):
        result = clean_merchant_name("")
        assert result == ""

    def test_plain_merchant(self):
        result = clean_merchant_name("WOOLWORTHS FOOD")
        assert result == "WOOLWORTHS FOOD"
