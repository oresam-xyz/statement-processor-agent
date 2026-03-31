import sys

# ANSI color constants
RED = "\x1b[31m"
GREEN = "\x1b[32m"
YELLOW = "\x1b[33m"
CYAN = "\x1b[36m"
GRAY = "\x1b[90m"
BOLD = "\x1b[1m"
RESET = "\x1b[0m"

STATUS_COLORS = {
    "GREEN": GREEN,
    "ORANGE": YELLOW,
    "RED": RED,
    "BILL": CYAN,
}


def error(msg):
    sys.stdout.write(f"{RED}{msg}{RESET}\n")


def success(msg):
    sys.stdout.write(f"{GREEN}{msg}{RESET}\n")


def warning(msg):
    sys.stdout.write(f"{YELLOW}{msg}{RESET}\n")


def info(msg):
    sys.stdout.write(f"{CYAN}{msg}{RESET}\n")


def subtle(msg):
    sys.stdout.write(f"{GRAY}{msg}{RESET}\n")


def bold(msg):
    sys.stdout.write(f"{BOLD}{msg}{RESET}\n")


def status_color(status):
    return STATUS_COLORS.get(status, GRAY)
