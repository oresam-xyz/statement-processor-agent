from statement_processor.formatting import (
    RED, GREEN, YELLOW, CYAN, GRAY, BOLD, RESET,
    STATUS_COLORS, status_color,
)


class TestConstants:
    def test_ansi_codes_are_strings(self):
        for code in [RED, GREEN, YELLOW, CYAN, GRAY, BOLD, RESET]:
            assert isinstance(code, str)
            assert "\x1b[" in code

    def test_reset_code(self):
        assert RESET == "\x1b[0m"


class TestStatusColors:
    def test_known_statuses(self):
        assert STATUS_COLORS["GREEN"] == GREEN
        assert STATUS_COLORS["RED"] == RED
        assert STATUS_COLORS["ORANGE"] == YELLOW
        assert STATUS_COLORS["BILL"] == CYAN

    def test_status_color_known(self):
        assert status_color("GREEN") == GREEN
        assert status_color("RED") == RED

    def test_status_color_unknown(self):
        assert status_color("UNKNOWN") == GRAY
