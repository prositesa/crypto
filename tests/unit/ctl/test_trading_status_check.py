"""``BX-DC-13.api_trading_status`` is judged from ``GET /fapi/v1/apiTradingStatus`` (2026-10-10).

Before this read existed the check was a fixed UNKNOWN ("no read in Phase 2"). Now:

* PASS: the read succeeded and no entry is locked and none has a planned recovery time ahead of the
  read (an empty ``indicators`` object passes: that is what the exchange said);
* FAIL: some entry is locked, or has a planned recovery time ahead of the read although it is not
  locked. The text names the symbol (or ACCOUNT), the indicator and the planned recovery time, and
  says that the exchange blocks trading until then;
* UNKNOWN: the read failed, was not attempted, or had a shape this code does not understand. Never
  PASS, whatever the reason.

The check is part of ``exchange status`` and never of ``exchange ping`` (it needs the key). Every
case below can fail: a check that passes on a lock, that fails an account the exchange calls free,
that treats a failed read as "no lock", or that grows a line past what a report may hold breaks one
of them. The numbers are SYNTHETIC; the read moment of the facts is ``SYNTHETIC_TIME_MS``
(2026-10-09 00:00:00 UTC).
"""

import asyncio
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.unit.ctl.support import (
    LEVERAGE_CHECK,
    NO_READ_IN_PHASE_2,
    STATUS_KEY_ID,
    ScenarioAdapter,
    clean_facts,
    clean_wiring,
    key_info,
    new_clock,
    read_failure,
    run_ctl,
    sqlite_record,
    status_report,
    unknown_check_ids,
)
from tests.unit.exchange_core.support import (
    AS_OF_NS,
    SYNTHETIC_TIME_MS,
    make_indicator,
    make_trading_status,
)
from trader.admin.ctl import render
from trader.admin.ctl.exit_codes import EXIT_CHECK_FAILED, EXIT_OK, EXIT_UNVERIFIED, exit_code_for
from trader.sys.preflight import (
    StatusOptions,
    checks,
    run_exchange_status,
    run_public_probe,
)
from trader.sys.preflight.checks import CHECK_TRADING_STATUS
from trader.sys.preflight.facts import ExchangeFacts, ReadFailure
from trader.sys.preflight.gather import gather_exchange_facts, gather_public_facts
from trader.sys.preflight.model import MAX_TEXT_CHARS, CheckResult, CheckStatus, PreflightReport
from trader.sys.preflight.report import evaluate_exchange_status
from trader_domain.exchange_models import ACCOUNT_SCOPE, ApiTradingStatus, TradingIndicator
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import ExchangeReadError, classify_read_outcome

HOUR_MS = 3_600_000
NOW_MS = SYNTHETIC_TIME_MS
AHEAD_MS = NOW_MS + HOUR_MS
"""2026-10-09 01:00:00 UTC: an hour after the read."""
AHEAD_TEXT = "2026-10-09 01:00:00 UTC"
BEHIND_MS = NOW_MS - HOUR_MS
BEHIND_TEXT = "2026-10-08 23:00:00 UTC"
LINE_ID = f"[FAIL]    {CHECK_TRADING_STATUS}"
NAMED = StatusOptions(symbols=("BTCUSDT", "ETHUSDT"))
LEVERAGE_CAP = 5
"""The cap that judges the leverage check of the rendered reports, so a clean account passes it."""
SEPARATE = ExchangeKeyModel.SEPARATE_READ_TRADE


def _quiet(scope: str = "BTCUSDT", indicator: str = "UFR") -> TradingIndicator:
    return make_indicator(scope=scope, indicator=indicator)


def _result(*indicators: TradingIndicator, as_of_utc_ns: int = AS_OF_NS) -> CheckResult:
    status = make_trading_status(*indicators, as_of_utc_ns=as_of_utc_ns)
    return checks.check_api_trading_status(clean_facts(trading_status=status))


def _text(result: CheckResult) -> str:
    """Everything the check says to the reader."""
    return f"{result.title} {result.observed} {result.required} {result.detail}"


# --- PASS ----------------------------------------------------------------------------------------


def test_an_empty_indicators_object_passes_and_says_the_exchange_reported_none() -> None:
    result = _result()
    assert result.check_id == "BX-DC-13.api_trading_status"
    assert result.status is CheckStatus.PASS
    assert result.observed == "the exchange reports no indicator"
    assert result.sources == ("BX-DC-13", "BX-ACC-10")


def test_entries_that_are_not_locked_and_have_no_recovery_pass() -> None:
    result = _result(_quiet("BTCUSDT"), _quiet(ACCOUNT_SCOPE, "TMV"))
    assert result.status is CheckStatus.PASS
    assert result.observed == "2 indicators, none locked, no recovery time ahead"


def test_one_entry_reads_as_one_indicator() -> None:
    assert _result(_quiet()).observed == "1 indicator, none locked, no recovery time ahead"


def test_a_recovery_time_in_the_past_on_an_unlocked_entry_passes() -> None:
    result = _result(make_indicator(planned_recover_time_ms=BEHIND_MS))
    assert result.status is CheckStatus.PASS


def test_a_recovery_time_equal_to_the_read_moment_has_passed() -> None:
    assert _result(make_indicator(planned_recover_time_ms=NOW_MS)).status is CheckStatus.PASS
    assert _result(make_indicator(planned_recover_time_ms=NOW_MS + 1)).status is CheckStatus.FAIL


def test_the_read_moment_decides_not_the_clock_of_the_test() -> None:
    entry = make_indicator(planned_recover_time_ms=AHEAD_MS)
    assert _result(entry).status is CheckStatus.FAIL
    two_hours_later = AS_OF_NS + 2 * HOUR_MS * 1_000_000
    assert _result(entry, as_of_utc_ns=two_hours_later).status is CheckStatus.PASS


# --- FAIL: a lock, or a recovery still ahead ------------------------------------------------------


def test_a_locked_symbol_fails_and_names_the_symbol_the_indicator_and_the_recovery_time() -> None:
    result = _result(
        _quiet("ETHUSDT"),
        make_indicator(
            scope="BTCUSDT", indicator="UFR", is_locked=True, planned_recover_time_ms=AHEAD_MS
        ),
    )
    assert result.status is CheckStatus.FAIL
    assert "1 of 2 indicators block trading" in result.observed
    assert "BTCUSDT UFR locked" in result.observed
    assert f"recovers {AHEAD_TEXT}" in result.observed
    assert "value 0.05, trigger 0.995" in result.observed
    assert "ETHUSDT" not in result.observed  # only the blocking entry is named
    assert f"Trading is blocked by the exchange until the planned recovery time ({AHEAD_TEXT})" in (
        result.detail
    )
    assert "Nothing in this program can lift or shorten it" in result.detail
    assert result.sources == ("BX-DC-13", "BX-ACC-10")


def test_a_locked_account_entry_is_named_as_the_account() -> None:
    result = _result(
        make_indicator(
            scope=ACCOUNT_SCOPE,
            indicator="TMV",
            is_locked=True,
            planned_recover_time_ms=AHEAD_MS,
            value="10",
            trigger_value="1",
        )
    )
    assert result.status is CheckStatus.FAIL
    assert f"ACCOUNT TMV locked, recovers {AHEAD_TEXT} (value 10, trigger 1)" in result.observed


HALF_FIGURES = [
    pytest.param(Decimal("0.05"), None, id="value-only"),
    pytest.param(None, Decimal("0.995"), id="trigger-only"),
    pytest.param(None, None, id="neither"),
]


@pytest.mark.parametrize(("value", "trigger_value"), HALF_FIGURES)
def test_a_pair_of_figures_with_one_missing_is_left_out_and_the_lock_still_fails(
    value: Decimal | None, trigger_value: Decimal | None
) -> None:
    """Review K23: ``value`` and ``triggerValue`` are independently optional. The pair is shown
    only when both are there; one alone would have to be printed as None, which breaks the line."""
    entry = make_indicator(
        is_locked=True,
        planned_recover_time_ms=AHEAD_MS,
        value=value,
        trigger_value=trigger_value,
    )
    assert checks.figures_text(entry) == ""
    result = _result(entry)
    assert result.status is CheckStatus.FAIL
    assert f"BTCUSDT UFR locked, recovers {AHEAD_TEXT}" in result.observed
    assert "(value" not in result.observed
    assert "None" not in _text(result)
    rows = render.trading_status_lines(make_trading_status(entry), None)
    assert any(row.startswith("  BTCUSDT") and "LOCKED" in row for row in rows)
    assert all("(value" not in row and "None" not in row for row in rows)


def test_both_figures_together_are_shown_and_only_then() -> None:
    both = make_indicator(value=Decimal("0.05"), trigger_value=Decimal("0.995"))
    assert checks.figures_text(both) == "value 0.05, trigger 0.995"
    rows = render.trading_status_lines(make_trading_status(both), None)
    assert any("(value 0.05, trigger 0.995)" in row for row in rows)


def test_a_locked_entry_with_no_recovery_time_fails_and_says_it_stays_blocked() -> None:
    result = _result(make_indicator(is_locked=True, planned_recover_time_ms=None))
    assert result.status is CheckStatus.FAIL
    assert "BTCUSDT UFR locked, no recovery time given" in result.observed
    assert "no recovery time ahead of now is given" in result.detail
    assert "stays blocked until the exchange lifts the lock" in result.detail


def test_a_locked_entry_whose_planned_recovery_has_passed_still_fails() -> None:
    result = _result(make_indicator(is_locked=True, planned_recover_time_ms=BEHIND_MS))
    assert result.status is CheckStatus.FAIL
    assert f"locked, planned recovery {BEHIND_TEXT} has passed" in result.observed
    assert "stays blocked until the exchange lifts the lock" in result.detail


def test_a_recovery_ahead_on_an_entry_that_is_not_locked_fails() -> None:
    result = _result(make_indicator(is_locked=False, planned_recover_time_ms=AHEAD_MS))
    assert result.status is CheckStatus.FAIL
    assert f"BTCUSDT UFR not locked, recovers {AHEAD_TEXT}" in result.observed
    assert AHEAD_TEXT in result.detail


def test_with_several_blocking_entries_the_latest_recovery_is_named() -> None:
    result = _result(
        make_indicator(scope="BTCUSDT", is_locked=True, planned_recover_time_ms=AHEAD_MS),
        make_indicator(scope="ETHUSDT", is_locked=True, planned_recover_time_ms=AHEAD_MS + HOUR_MS),
    )
    assert result.status is CheckStatus.FAIL
    assert "2 of 2 indicators block trading" in result.observed
    assert "BTCUSDT UFR" in result.observed
    assert "ETHUSDT UFR" in result.observed
    assert "(2026-10-09 02:00:00 UTC)" in result.detail


def test_a_lock_with_no_recovery_beside_one_with_a_recovery_says_so() -> None:
    result = _result(
        make_indicator(scope="BTCUSDT", is_locked=True, planned_recover_time_ms=AHEAD_MS),
        make_indicator(scope="ETHUSDT", is_locked=True, planned_recover_time_ms=None),
    )
    assert result.status is CheckStatus.FAIL
    assert f"the latest is {AHEAD_TEXT}" in result.detail
    assert "no recovery time ahead stays blocked until the exchange lifts it" in result.detail


def test_a_failing_check_never_asks_for_a_change_the_program_could_make() -> None:
    result = _result(make_indicator(is_locked=True, planned_recover_time_ms=AHEAD_MS))
    text = _text(result).lower()
    assert "program has no tool" not in text
    assert "once the exchange has lifted it" in text


# --- UNKNOWN: a read that gave nothing is never "no lock" -----------------------------------------


@pytest.mark.parametrize(
    ("http_status", "code", "klass"),
    [
        (429, -1003, "RATE_LIMITED"),
        (418, -1003, "RATE_LIMITED"),
        (401, -2015, "AUTH_OR_CLOCK"),
        (400, -1021, "AUTH_OR_CLOCK"),
        (400, -1022, "AUTH_OR_CLOCK"),
        (503, None, "INDETERMINATE"),
    ],
)
def test_a_read_that_failed_is_unknown_with_the_reason_of_the_failure(
    http_status: int, code: int | None, klass: str
) -> None:
    outcome = classify_read_outcome(http_status=http_status, exchange_code=code)
    failure = ReadFailure(
        operation="api_trading_status",
        attempted=True,
        summary=f"{outcome.outcome_class.value} ({outcome.rule}), HTTP {http_status}",
        outcome=outcome,
    )
    facts = clean_facts(trading_status=None, failures={"api_trading_status": failure})
    result = checks.check_api_trading_status(facts)
    assert result.status is CheckStatus.UNKNOWN
    assert result.observed == "not read"
    assert failure.summary in result.detail
    assert "api_trading_status:" in result.detail
    assert "never read as 'no lock'" in result.detail
    assert "Binance app" in result.detail
    if klass != "INDETERMINATE":
        assert klass in result.detail
    assert result.check_id == "BX-DC-13.api_trading_status"


def test_a_read_that_was_not_attempted_is_unknown_with_the_reason() -> None:
    skipped = ReadFailure(
        operation="api_trading_status",
        attempted=False,
        summary="not attempted: stopped after account_config: AUTH_OR_CLOCK",
    )
    result = checks.check_api_trading_status(
        clean_facts(trading_status=None, failures={"api_trading_status": skipped})
    )
    assert result.status is CheckStatus.UNKNOWN
    assert "not attempted: stopped after account_config" in result.detail


def test_no_answer_and_no_failure_recorded_is_unknown_and_says_it_is_an_internal_error() -> None:
    result = checks.check_api_trading_status(clean_facts(trading_status=None, failures={}))
    assert result.status is CheckStatus.UNKNOWN
    assert "internal error" in result.detail


def test_a_run_whose_facts_have_no_trading_status_field_set_is_unknown_not_a_pass() -> None:
    facts = ExchangeFacts(
        offset=None,
        account=None,
        balances=None,
        positions=None,
        working_orders=None,
        account_config=None,
        symbol_configs=None,
        restrictions=None,
        margin_scope=(),
    )
    assert facts.trading_status is None
    assert checks.check_api_trading_status(facts).status is CheckStatus.UNKNOWN


# --- the verdict as a function of the entries -----------------------------------------------------

ENTRIES = st.lists(
    st.tuples(
        st.booleans(),
        st.one_of(st.none(), st.integers(min_value=-3 * HOUR_MS, max_value=3 * HOUR_MS)),
    ),
    max_size=12,
)


@settings(max_examples=200)
@given(raw=ENTRIES)
def test_the_verdict_is_fail_exactly_when_some_entry_is_locked_or_recovering_later(
    raw: list[tuple[bool, int | None]],
) -> None:
    entries = tuple(
        make_indicator(
            scope=f"SYM{index}USDT",
            is_locked=locked,
            planned_recover_time_ms=None if offset is None else NOW_MS + offset,
        )
        for index, (locked, offset) in enumerate(raw)
    )
    expected_block = any(locked or (offset is not None and offset > 0) for locked, offset in raw)
    result = _result(*entries)
    # a read that answered is never UNKNOWN, and a text always fits what a report may hold
    assert result.status is (CheckStatus.FAIL if expected_block else CheckStatus.PASS)
    assert len(result.observed) <= MAX_TEXT_CHARS
    assert len(result.detail) <= MAX_TEXT_CHARS


def test_a_status_with_many_long_names_still_fits_a_report_line_and_counts_the_rest() -> None:
    entries = tuple(
        make_indicator(
            scope=("S" * 58) + f"{index:06d}",
            indicator="I" * 128,
            is_locked=True,
            planned_recover_time_ms=AHEAD_MS,
        )
        for index in range(40)
    )
    result = _result(*entries)
    assert result.status is CheckStatus.FAIL
    assert "40 of 40 indicators block trading" in result.observed
    assert " more" in result.observed
    assert len(result.observed) <= MAX_TEXT_CHARS


@pytest.mark.parametrize("absurd", [10**18, 2**63 - 1])
def test_an_absurd_recovery_time_is_shown_as_a_number_not_a_crash(absurd: int) -> None:
    result = _result(make_indicator(is_locked=True, planned_recover_time_ms=absurd))
    assert result.status is CheckStatus.FAIL
    assert "ms after the epoch" in _text(result)


def test_format_utc_ms_writes_a_calendar_moment() -> None:
    assert checks.format_utc_ms(NOW_MS) == "2026-10-09 00:00:00 UTC"
    assert checks.format_utc_ms(0) == "1970-01-01 00:00:00 UTC"
    assert checks.format_utc_ms(NOW_MS + 999) == "2026-10-09 00:00:00 UTC"  # truncated


# --- the whole report ----------------------------------------------------------------------------


def _report(status: ApiTradingStatus | None, **more: object) -> PreflightReport:
    facts = clean_facts(trading_status=status, **more)
    return evaluate_exchange_status(facts, NAMED, sqlite_record(), None, AS_OF_NS, SEPARATE)


def _by_id(report: PreflightReport) -> dict[str, CheckResult]:
    return {check.check_id: check for check in report.checks}


def test_a_clean_account_passes_the_check_and_the_unreadable_checks_stay_unknown() -> None:
    report = _report(make_trading_status(_quiet()))
    assert _by_id(report)[CHECK_TRADING_STATUS].status is CheckStatus.PASS
    assert {c.check_id for c in report.unknown} == NO_READ_IN_PHASE_2 | {LEVERAGE_CHECK}
    assert exit_code_for(report) == EXIT_UNVERIFIED


def test_a_locked_account_fails_the_report_with_exit_code_one() -> None:
    locked = make_indicator(is_locked=True, planned_recover_time_ms=AHEAD_MS)
    report = _report(make_trading_status(locked))
    assert [c.check_id for c in report.failed] == [CHECK_TRADING_STATUS]
    assert not report.passed
    assert exit_code_for(report) == EXIT_CHECK_FAILED


def test_an_unreadable_trading_status_makes_the_report_unknown_not_failed() -> None:
    failure = read_failure("api_trading_status", "RATE_LIMITED (code:-1003), HTTP 429")
    report = _report(None, failures={"api_trading_status": failure})
    assert _by_id(report)[CHECK_TRADING_STATUS].status is CheckStatus.UNKNOWN
    assert not report.failed
    assert CHECK_TRADING_STATUS in {c.check_id for c in report.unknown}
    assert exit_code_for(report) == EXIT_UNVERIFIED


def test_the_check_is_in_the_same_place_of_the_report_as_before() -> None:
    ids = [c.check_id for c in _report(make_trading_status()).checks]
    assert ids.index(CHECK_TRADING_STATUS) == ids.index("BX-DC-13.can_trade") + 1


# --- it is part of exchange status and never of exchange ping -------------------------------------


def test_the_public_probe_never_reads_it_and_has_no_such_check() -> None:
    adapter = ScenarioAdapter(new_clock())
    run = asyncio.run(run_public_probe(adapter, adapter.clock))
    assert "api_trading_status" not in adapter.calls
    assert adapter.trading_status_symbols == []
    assert CHECK_TRADING_STATUS not in {c.check_id for c in run.report.checks}
    asyncio.run(gather_public_facts(adapter))
    assert "api_trading_status" not in adapter.calls


# --- gathering -----------------------------------------------------------------------------------


def test_the_status_run_reads_it_once_for_the_whole_account_after_symbol_config() -> None:
    adapter = ScenarioAdapter(new_clock())
    facts = asyncio.run(gather_exchange_facts(adapter, NAMED))
    assert adapter.calls.count("api_trading_status") == 1
    assert adapter.trading_status_symbols == [None]  # weight 10: every symbol and ACCOUNT
    calls = adapter.calls
    assert calls.index("symbol_config") < calls.index("api_trading_status")
    assert calls.index("api_trading_status") < calls.index("api_permissions")
    assert facts.trading_status is adapter.trading_status
    assert facts.failure("api_trading_status") is None


def test_it_is_read_even_when_no_symbol_is_in_scope() -> None:
    adapter = ScenarioAdapter(new_clock())
    facts = asyncio.run(gather_exchange_facts(adapter, StatusOptions()))
    assert "symbol_config" not in adapter.calls
    assert facts.trading_status is not None


def _error(**classify: object) -> ExchangeReadError:
    return ExchangeReadError("api_trading_status", classify_read_outcome(**classify))  # type: ignore[arg-type]


def test_a_failed_read_is_recorded_and_the_run_goes_on_after_one_transport_failure() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["api_trading_status"] = _error(fault_phase="READ")
    facts = asyncio.run(gather_exchange_facts(adapter, NAMED))
    assert facts.trading_status is None
    failure = facts.failure("api_trading_status")
    assert failure is not None
    assert failure.attempted
    assert facts.restrictions is not None  # the next read was still made
    assert facts.book_tickers is not None


@pytest.mark.parametrize(
    "classify",
    [
        {"http_status": 429},
        {"http_status": 418},
        {"http_status": 401, "exchange_code": -2015},
        {"http_status": 400, "exchange_code": -1021},
    ],
    ids=["rate-limited", "banned", "auth", "clock"],
)
def test_a_refusal_of_this_read_stops_the_reads_after_it(classify: dict[str, int]) -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["api_trading_status"] = _error(**classify)
    facts = asyncio.run(gather_exchange_facts(adapter, NAMED))
    assert adapter.calls[-1] == "api_trading_status"
    assert facts.trading_status is None
    for later in ("api_permissions", "server_time", "exchange_info", "book_tickers"):
        skipped = facts.failure(later)
        assert skipped is not None
        assert skipped.attempted is False
        assert "stopped after api_trading_status" in skipped.summary


def test_a_refusal_before_it_means_it_is_not_attempted() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["account_config"] = _error(http_status=401, exchange_code=-2015)
    facts = asyncio.run(gather_exchange_facts(adapter, NAMED))
    assert "api_trading_status" not in adapter.calls
    skipped = facts.failure("api_trading_status")
    assert skipped is not None
    assert skipped.attempted is False
    assert checks.check_api_trading_status(facts).status is CheckStatus.UNKNOWN


def test_an_unexpected_exception_is_kept_by_type_name_only() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["api_trading_status"] = ValueError("CANARY-7f3a9c1e5b2d4086")
    facts = asyncio.run(gather_exchange_facts(adapter, NAMED))
    failure = facts.failure("api_trading_status")
    assert failure is not None
    assert "ValueError" in failure.summary
    assert "CANARY" not in failure.summary


# --- the console report lists the read ------------------------------------------------------------


def _lines(adapter: ScenarioAdapter) -> list[str]:
    run = asyncio.run(run_exchange_status(adapter, adapter.clock, NAMED, sqlite_record, SEPARATE))
    return render.status_report_lines(run, key_info("ZZ" + "k" * 62))


def _section(lines: list[str]) -> list[str]:
    title = "TRADING STATUS (apiTradingStatus, as the exchange reports it)"
    start = lines.index(title) + 1
    end = start
    while end < len(lines) and lines[end] != "":
        end += 1
    return lines[start:end]


def test_the_status_report_lists_the_entries_of_the_read_and_how_many_block() -> None:
    section = _section(_lines(ScenarioAdapter(new_clock())))
    assert section[0] == "  2 indicators, 0 blocking trading"
    assert any(row.startswith("  ACCOUNT") and "TMV" in row for row in section)
    assert any(row.startswith("  BTCUSDT") and "UFR" in row for row in section)
    assert all("BLOCKS TRADING" not in row for row in section)


def test_a_blocking_entry_is_listed_first_and_marked() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.trading_status = make_trading_status(
        _quiet("AAAUSDT"),
        make_indicator(scope="ZZZUSDT", is_locked=True, planned_recover_time_ms=AHEAD_MS),
        make_indicator(scope="MMMUSDT", planned_recover_time_ms=AHEAD_MS),
    )
    section = _section(_lines(adapter))
    assert section[0] == "  3 indicators, 2 blocking trading"
    assert section[1].startswith("  MMMUSDT")
    assert section[1].endswith("BLOCKS TRADING")
    assert section[2].startswith("  ZZZUSDT")
    assert "LOCKED" in section[2]
    assert f"recovers {AHEAD_TEXT}" in section[2]
    assert section[2].endswith("BLOCKS TRADING")
    assert section[3].startswith("  AAAUSDT")
    assert "not locked" in section[3]


def test_an_empty_answer_is_listed_as_none_and_a_failed_read_as_not_read() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.trading_status = make_trading_status()
    assert _section(_lines(adapter)) == ["  the exchange reports no indicator"]
    failing = ScenarioAdapter(new_clock())
    failing.errors["api_trading_status"] = _error(http_status=429)
    section = _section(_lines(failing))
    assert section[0].startswith("  not read: RATE_LIMITED")
    assert "none" not in section[0]


def test_a_long_list_is_cut_with_a_count() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.trading_status = make_trading_status(
        *(make_indicator(scope=f"S{index:03d}USDT") for index in range(30))
    )
    section = _section(_lines(adapter))
    assert section[0] == "  30 indicators, 0 blocking trading"
    assert section[-1] == "  ... and 5 more"
    assert len(section) == 1 + render.MAX_ROWS + 1


def test_a_symbol_that_is_not_ascii_is_printed_as_an_escape() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.trading_status = make_trading_status(
        make_indicator(scope="币安人生USDT", is_locked=True, planned_recover_time_ms=AHEAD_MS)
    )
    text = "\n".join(_lines(adapter))
    assert "币" not in text
    assert "\\u5e01" in text


# --- the rendered report (P6R-08 retired the signed ``exchange status`` command) ----------------


def test_the_report_reads_it_in_the_documented_place_and_a_clean_account_passes() -> None:
    result = status_report(ScenarioAdapter(new_clock()), max_leverage=LEVERAGE_CAP)
    assert result.code == EXIT_OK
    assert "[PASS]    BX-DC-13.api_trading_status" in result.stdout
    assert unknown_check_ids(result.stdout) == NO_READ_IN_PHASE_2
    assert "TRADING STATUS (apiTradingStatus, as the exchange reports it)" in result.stdout


def test_a_locked_account_ends_the_report_with_exit_one_and_names_everything() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.trading_status = make_trading_status(
        make_indicator(
            scope="BTCUSDT", indicator="UFR", is_locked=True, planned_recover_time_ms=AHEAD_MS
        )
    )
    result = status_report(adapter, max_leverage=LEVERAGE_CAP)
    flat = " ".join(result.stdout.split())
    assert result.code == EXIT_CHECK_FAILED
    assert LINE_ID in result.stdout
    assert "BTCUSDT UFR locked" in flat
    assert f"recovers {AHEAD_TEXT}" in flat
    assert "Trading is blocked by the exchange" in flat
    assert "FAILED: 1 of 16 checks failed" in flat
    assert "PASSED" not in result.stdout
    assert STATUS_KEY_ID not in result.everything


def test_a_failed_read_ends_the_report_with_unknown_and_never_with_pass() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["api_trading_status"] = _error(http_status=429)
    result = status_report(adapter, max_leverage=LEVERAGE_CAP)
    assert result.code == EXIT_UNVERIFIED
    assert "[UNKNOWN] BX-DC-13.api_trading_status" in result.stdout
    assert "[PASS]    BX-DC-13.api_trading_status" not in result.stdout
    assert "WAIT BEFORE RUNNING AGAIN" in result.stdout  # a rate limit tells the user to hold off


def test_ping_has_no_trading_status_check_and_does_not_read_it() -> None:
    wiring = clean_wiring()
    result = run_ctl(["exchange", "ping"], wiring)
    assert "api_trading_status" not in result.stdout
    assert "TRADING STATUS" not in result.stdout
    assert "api_trading_status" not in wiring.adapter.calls


@pytest.mark.parametrize("model", list(ExchangeKeyModel))
def test_the_verdict_does_not_depend_on_the_key_model(model: ExchangeKeyModel) -> None:
    locked = make_trading_status(make_indicator(is_locked=True, planned_recover_time_ms=AHEAD_MS))
    facts = clean_facts(trading_status=locked)
    report = evaluate_exchange_status(facts, NAMED, sqlite_record(), None, AS_OF_NS, model)
    assert _by_id(report)[CHECK_TRADING_STATUS].status is CheckStatus.FAIL
    clean = evaluate_exchange_status(
        clean_facts(trading_status=make_trading_status()),
        NAMED,
        sqlite_record(),
        None,
        AS_OF_NS,
        model,
    )
    assert _by_id(clean)[CHECK_TRADING_STATUS].status is CheckStatus.PASS
