"""What the four diagnostic commands have in common (Phase 3, task T17).

Nothing typed is echoed after a usage error, the exit code follows the report of each command,
the five Chinese-named symbols are printed as ASCII, a table stops at the rows of a table and says
how many more there are, and nothing is sent before the sentence that says what will be.
"""

import re
from dataclasses import replace

import pytest

from tests.unit.ctl.leak_support import canary
from tests.unit.ctl.market_support import make_wiring, run_market_ctl
from tests.unit.ctl.test_market_checks import bootstrap_facts, good_cross, history_report
from trader.admin.ctl import market_history, market_observe
from trader.admin.ctl.exit_codes import (
    EXIT_CHECK_FAILED,
    EXIT_OK,
    EXIT_UNVERIFIED,
    EXIT_USAGE,
)
from trader.admin.ctl.market_checks import GapFact
from trader.admin.ctl.market_render_history import bootstrap_result_lines
from trader.admin.ctl.render import MAX_ROWS
from trader.sys.preflight.model import CheckResult, CheckStatus, PreflightReport
from trader_domain.candles import Timeframe

CHINESE = ("币安人生USDT", "我踏马来了USDT", "龙虾USDT", "牛来USDT", "哈基米USDT")
CREATED_NS = 1_791_619_800 * 1_000_000_000


def report_of(*statuses: CheckStatus) -> PreflightReport:
    checks = tuple(
        CheckResult(
            check_id=f"T.check{index}",
            title="a check",
            status=status,
            observed="seen",
            required="wanted",
            detail="" if status is CheckStatus.PASS else "the reason",
        )
        for index, status in enumerate(statuses)
    )
    return PreflightReport(subject="test", created_utc_ns=CREATED_NS, checks=checks)


# --- usage ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "words",
    [
        ["watch", "{typed}"],
        ["watch", "--symbols", "{typed} X"],
        ["watch", "--seconds", "{typed}"],
        ["watch", "--interval-s", "{typed}"],
        ["book", "{typed} X"],
        ["book", "BTCUSDT", "--host", "{typed}"],
        ["book", "BTCUSDT", "--levels", "{typed}"],
        ["candles", "{typed} X"],
        ["candles", "BTCUSDT", "--tf", "{typed}"],
        ["candles", "BTCUSDT", "--limit", "{typed}"],
        ["candles", "BTCUSDT", "{typed}"],
        ["bootstrap", "{typed}"],
        ["bootstrap", "--scope", "{typed}"],
        ["bootstrap", "--frames", "{typed}"],
    ],
)
def test_a_bad_line_of_the_new_commands_prints_the_usage_and_echoes_nothing(
    words: list[str],
) -> None:
    typed = canary("TYPED")
    wiring = make_wiring()
    result = run_market_ctl(["market", *(word.replace("{typed}", typed) for word in words)], wiring)
    assert result.code == EXIT_USAGE
    assert result.stdout == ""
    assert typed not in result.everything
    for command in ("watch", "book", "candles", "bootstrap"):
        assert f"market {command} " in result.stderr
    assert wiring.events == []
    assert wiring.rig.rest.calls == []


# --- the exit code follows the report -------------------------------------------------------------

CASES = [
    ((CheckStatus.PASS,), EXIT_OK),
    ((CheckStatus.PASS, CheckStatus.WARN), EXIT_OK),
    ((CheckStatus.FAIL,), EXIT_CHECK_FAILED),
    ((CheckStatus.UNKNOWN,), EXIT_UNVERIFIED),
    ((CheckStatus.UNKNOWN, CheckStatus.FAIL), EXIT_CHECK_FAILED),
]


@pytest.mark.parametrize(("statuses", "code"), CASES)
def test_the_exit_code_of_a_book_follows_its_report(
    monkeypatch: pytest.MonkeyPatch, statuses: tuple[CheckStatus, ...], code: int
) -> None:
    monkeypatch.setattr(market_observe, "book_report", lambda _facts: report_of(*statuses))
    result = run_market_ctl(["market", "book", "BTCUSDT", "--seconds", "5"], make_wiring())
    assert result.code == code
    assert f"exit code {code}" in result.stdout


@pytest.mark.parametrize(("statuses", "code"), CASES)
def test_the_exit_code_of_a_bootstrap_follows_its_report(
    monkeypatch: pytest.MonkeyPatch, statuses: tuple[CheckStatus, ...], code: int
) -> None:
    monkeypatch.setattr(market_history, "bootstrap_report", lambda _facts: report_of(*statuses))
    result = run_market_ctl(["market", "bootstrap"], make_wiring())
    assert result.code == code
    assert f"exit code {code}" in result.stdout


# --- symbols that are not ASCII -------------------------------------------------------------------


@pytest.mark.parametrize("name", CHINESE)
def test_a_book_of_a_chinese_named_symbol_is_printed_as_ascii(name: str) -> None:
    wiring = make_wiring(sessions=True, universe=None)
    result = run_market_ctl(["market", "book", name, "--seconds", "8"], wiring)
    assert result.stdout.isascii()
    assert result.stderr == ""
    escaped = name.encode("ascii", "backslashreplace").decode("ascii").removesuffix("USDT")
    assert escaped in " ".join(result.stdout.split())
    assert all(len(line) <= 100 for line in result.stdout.splitlines())


def test_a_watch_of_a_chinese_named_symbol_is_printed_as_ascii() -> None:
    wiring = make_wiring(sessions=True, universe=None)
    result = run_market_ctl(
        ["market", "watch", "--seconds", "8", "--interval-s", "4", "--symbols", CHINESE[0]], wiring
    )
    assert result.stdout.isascii()
    assert "\\u5e01\\u5b89\\u4eba\\u751f" in result.stdout
    assert all(len(line) <= 100 for line in result.stdout.splitlines())


# --- tables stop at the rows of a table -----------------------------------------------------------


def test_a_long_list_of_holes_in_stored_series_stops_at_25_rows_and_says_how_many_more() -> None:
    gaps = tuple(
        GapFact(
            symbol=f"S{number}USDT",
            timeframe=Timeframe.H1,
            first_open_ms=1_791_590_400_000 + number * 7_200_000,
            last_open_ms=1_791_590_400_000 + number * 7_200_000,
            missing=1,
        )
        for number in range(30)
    )
    facts = replace(
        bootstrap_facts(),
        report=history_report(),
        crosscheck=good_cross(),
        gaps=gaps,
    )
    lines = bootstrap_result_lines(facts)
    rows = [line for line in lines if re.match(r"^  S\d+USDT +1h ", line)]
    assert len(rows) == MAX_ROWS == 25
    assert "  ... and 5 more" in lines
    assert any("30 runs of missing bars" in line for line in lines)
