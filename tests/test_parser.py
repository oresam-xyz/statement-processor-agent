from datetime import date
from statement_processor.parser import (
    parse_csv, parse_date, get_month_start, calculate_traffic_light, progress_through_month,
)


class TestParseDate:
    def test_valid_date(self):
        assert parse_date("20240315") == date(2024, 3, 15)

    def test_start_of_year(self):
        assert parse_date("20240101") == date(2024, 1, 1)

    def test_end_of_year(self):
        assert parse_date("20241231") == date(2024, 12, 31)


class TestParseCsv:
    def test_basic_csv(self):
        content = '0,20240315,0,-500.00,CHEQUE CARD PURCHASE,SPAR GROCERY,ref,0'
        result = parse_csv(content)
        assert len(result) == 1
        assert result[0]["amount"] == -500.00
        assert result[0]["description"] == "SPAR GROCERY"
        assert result[0]["date"] == date(2024, 3, 15)

    def test_with_header_and_footer(self):
        content = """BRANCH,123
ACCOUNT,456
HIST,20240301,0,10000.00,OPEN BALANCE,,ref,0
0,20240305,0,-100.00,POS PURCHASE,WOOLWORTHS,ref,0
0,20240310,0,-200.00,POS PURCHASE,SPAR,ref,0
HIST,20240331,0,9700.00,CLOSE BALANCE,,ref,0"""
        result = parse_csv(content)
        assert len(result) == 2
        assert result[0]["description"] == "WOOLWORTHS"
        assert result[1]["description"] == "SPAR"

    def test_empty_content(self):
        result = parse_csv("")
        assert result == []

    def test_short_columns_skipped(self):
        content = "0,20240315,0,-500.00,TYPE"
        result = parse_csv(content)
        assert result == []

    def test_description_fallback_to_type(self):
        content = "0,20240315,0,-500.00,SALARY,,ref,0"
        result = parse_csv(content)
        assert result[0]["description"] == "SALARY"

    def test_numeric_description_uses_type(self):
        content = "0,20240315,0,-500.00,IB PAYMENT TO,12345,ref,0"
        result = parse_csv(content)
        assert result[0]["description"] == "IB PAYMENT TO"


class TestGetMonthStart:
    def test_fixed_day(self):
        txns = [{"date": date(2024, 3, 20), "description": "test", "amount": -100}]
        result = get_month_start(txns, base_salary=0, month_start_day=25)
        assert result == date(2024, 2, 25)

    def test_fixed_day_after_start(self):
        txns = [{"date": date(2024, 3, 28), "description": "test", "amount": -100}]
        result = get_month_start(txns, base_salary=0, month_start_day=25)
        assert result == date(2024, 3, 25)

    def test_salary_detection(self):
        txns = [
            {"date": date(2024, 3, 25), "description": "SALARY PAYMENT", "amount": 35000},
            {"date": date(2024, 3, 26), "description": "SPAR", "amount": -100},
        ]
        result = get_month_start(txns, base_salary=30000)
        assert result == date(2024, 3, 25)

    def test_default_first_of_month(self):
        txns = [{"date": date(2024, 3, 15), "description": "test", "amount": -100}]
        result = get_month_start(txns, base_salary=0, month_start_day=0)
        assert result == date(2024, 3, 1)

    def test_no_transactions(self):
        result = get_month_start([], base_salary=0, month_start_day=0)
        assert result.day == 1

    def test_fixed_day_january_rollback(self):
        txns = [{"date": date(2024, 1, 10), "description": "test", "amount": -100}]
        result = get_month_start(txns, base_salary=0, month_start_day=25)
        assert result == date(2023, 12, 25)


class TestCalculateTrafficLight:
    def test_fixed_bill(self):
        cat = {"discretionary": False, "budget": 1000}
        assert calculate_traffic_light(cat, 500, 50) == "BILL"

    def test_green(self):
        cat = {"discretionary": True, "budget": 1000}
        assert calculate_traffic_light(cat, 100, 50) == "GREEN"

    def test_red(self):
        cat = {"discretionary": True, "budget": 1000}
        assert calculate_traffic_light(cat, 900, 50) == "RED"

    def test_orange(self):
        cat = {"discretionary": True, "budget": 1000}
        assert calculate_traffic_light(cat, 450, 50) == "ORANGE"

    def test_zero_budget(self):
        cat = {"discretionary": True, "budget": 0}
        assert calculate_traffic_light(cat, 100, 50) == "RED"


class TestProgressThroughMonth:
    def test_returns_percentage(self):
        # Use a fixed month_start relative to check it returns a number
        result = progress_through_month(date(2024, 3, 1))
        assert isinstance(result, float)
