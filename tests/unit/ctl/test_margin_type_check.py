"""``BX-DC-13.margin_type`` reports the margin type as information (2026-10-10).

The requirement "margin type must be ISOLATED on every symbol" is void (spec/readme-answers.md,
answer "ISOLATED requirement 2026-10-10"): the program sets margin type and leverage itself in
Phase 5. The check therefore never fails because of CROSSED or ISOLATED; it fails closed only on
what it could not read: a symbol the exchange did not list, a type outside the known enumeration
(a read note and UNKNOWN, BX-DC-18), a ``symbolConfig`` read that failed, a scope with no symbol.
``RK-07.auto_add_margin`` is a different check and stays exactly as it was. Every case below can
fail: a check that fails or warns on CROSSED, that passes on a type it did not read, that tells
the user to change the account, or whose text outgrows a report line breaks one of them.
"""

from collections.abc import Mapping, Sequence

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.ctl.leak_support import STEP_1B_NS
from tests.unit.ctl.support import (
    NO_READ_IN_PHASE_2,
    ScenarioAdapter,
    clean_facts,
    new_clock,
    read_failure,
    sqlite_record,
    status_report,
    unknown_check_ids,
)
from tests.unit.exchange_core.support import account_config_fields, symbol_config_fields
from trader.adapters.base.interface import ReadDiagnostics, UnknownValue
from trader.admin.ctl.exit_codes import (
    EXIT_CHECK_FAILED,
    EXIT_OK,
    EXIT_UNVERIFIED,
    exit_code_for,
)
from trader.sys.preflight import StatusOptions, checks
from trader.sys.preflight.checks import ANSWER_MARGIN_TYPE, CHECK_MARGIN_TYPE
from trader.sys.preflight.model import (
    MAX_TEXT_CHARS,
    PASSING_STATUSES,
    CheckResult,
    CheckStatus,
    PreflightReport,
)
from trader.sys.preflight.report import evaluate_exchange_status
from trader_domain.exchange_models import AccountConfig, SymbolConfig
from trader_domain.key_model import ExchangeKeyModel

BTC = "BTCUSDT"
ETH = "ETHUSDT"
SEPARATE = ExchangeKeyModel.SEPARATE_READ_TRADE
LEVERAGE_CAP = 5
"""The cap that judges the leverage check of the rendered reports, so a clean account passes it."""
MARGIN_LINE_PASS = f"[PASS]    {CHECK_MARGIN_TYPE}"
MARGIN_LINE_UNKNOWN = f"[UNKNOWN] {CHECK_MARGIN_TYPE}"
ADVICE = (
    "binance app",
    "fix in",
    "fix:",
    "switch",
    "set isolated",
    "change it",
    "needs no open",
    "is isolated",
)
"""Words of the old FAIL text (and of any advice to change the account); none may come back."""
KNOWN_TYPES = ("ISOLATED", "CROSSED")
ODD_TYPES = ("SOMETHING_NEW", "isolated", "CROSS", "PORTFOLIO_MARGIN", "")
UNLISTED = "UNLISTED"
"""Stands in the property test for a symbol the exchange did not list."""


def _configs(types: Mapping[str, str]) -> tuple[SymbolConfig, ...]:
    return tuple(
        SymbolConfig(**symbol_config_fields(symbol=symbol, margin_type=margin_type))
        for symbol, margin_type in types.items()
    )


def _check(
    types: Mapping[str, str],
    scope: Sequence[str] | None = None,
    diagnostics: ReadDiagnostics | None = None,
) -> CheckResult:
    """The margin check over ``types`` (symbol to the type text sent); the scope is all of them."""
    return checks.check_margin_type(
        clean_facts(
            symbol_configs=_configs(types),
            margin_scope=tuple(types) if scope is None else tuple(scope),
            diagnostics=ReadDiagnostics() if diagnostics is None else diagnostics,
        )
    )


def _text(result: CheckResult) -> str:
    """Everything the check says to the reader, lower case."""
    return f"{result.title} {result.observed} {result.required} {result.detail}".lower()


def _noted(value: str) -> ReadDiagnostics:
    """The read note the adapter keeps for a margin type it does not know (BX-DC-18)."""
    return ReadDiagnostics(
        unknown_values=(UnknownValue("symbol_config", "symbolConfig.marginType", value),)
    )


# --- the values of the exchange: informational, never a FAIL -----------------------------------


@pytest.mark.parametrize(
    ("types", "observed"),
    [
        ({BTC: "CROSSED", ETH: "CROSSED"}, "BTCUSDT CROSSED, ETHUSDT CROSSED"),
        ({BTC: "ISOLATED", ETH: "ISOLATED"}, "BTCUSDT ISOLATED, ETHUSDT ISOLATED"),
        ({BTC: "CROSSED", ETH: "ISOLATED"}, "BTCUSDT CROSSED, ETHUSDT ISOLATED"),
        ({BTC: "ISOLATED", ETH: "CROSSED"}, "BTCUSDT ISOLATED, ETHUSDT CROSSED"),
    ],
    ids=["crossed", "isolated", "crossed-then-isolated", "isolated-then-crossed"],
)
def test_every_known_margin_type_passes_and_is_reported_with_its_symbol(
    types: dict[str, str], observed: str
) -> None:
    result = _check(types)
    assert result.status is CheckStatus.PASS
    assert result.observed == observed
    assert "Phase 5" in result.detail
    assert "information" in result.title.lower()
    assert ANSWER_MARGIN_TYPE in result.sources


def test_crossed_is_the_state_of_the_users_account_on_2026_10_10_and_is_not_a_failure() -> None:
    result = _check({BTC: "CROSSED", ETH: "CROSSED"})
    assert result.status is CheckStatus.PASS
    assert result.status in PASSING_STATUSES
    assert result.observed == "BTCUSDT CROSSED, ETHUSDT CROSSED"


def test_the_title_no_longer_demands_isolated() -> None:
    result = _check({BTC: "CROSSED", ETH: "ISOLATED"})
    assert "ISOLATED" not in result.title
    assert "ISOLATED" not in result.required
    assert "require" not in result.title.lower()


@pytest.mark.parametrize(
    "types",
    [
        {BTC: "CROSSED", ETH: "CROSSED"},
        {BTC: "ISOLATED", ETH: "ISOLATED"},
        {BTC: "CROSSED", ETH: "SOMETHING_NEW"},
        {BTC: "CROSSED"},
    ],
    ids=["crossed", "isolated", "unrecognised", "unlisted"],
)
def test_no_text_of_the_check_asks_the_user_to_change_anything(types: dict[str, str]) -> None:
    text = _text(_check(types, scope=(BTC, ETH)))
    assert not [word for word in ADVICE if word in text]


# --- what was not read stays UNKNOWN -------------------------------------------------------------


def test_a_symbol_the_exchange_did_not_list_is_unknown_and_the_others_are_still_shown() -> None:
    result = _check({BTC: "CROSSED"}, scope=(BTC, ETH))
    assert result.status is CheckStatus.UNKNOWN
    assert result.status not in PASSING_STATUSES
    assert result.observed == "BTCUSDT CROSSED; not listed by the exchange: ETHUSDT"
    assert "UNKNOWN is never PASS" in result.detail
    assert "did not list" in result.detail


@pytest.mark.parametrize("value", ODD_TYPES)
def test_a_type_outside_the_enumeration_is_unknown_never_isolated_or_crossed(value: str) -> None:
    result = _check({BTC: "CROSSED", ETH: value}, diagnostics=_noted(value))
    assert result.status is CheckStatus.UNKNOWN
    assert result.observed == "BTCUSDT CROSSED; type not recognised: ETHUSDT"
    assert "ETHUSDT ISOLATED" not in result.observed
    assert "ETHUSDT CROSSED" not in result.observed
    assert "BX-DC-18" in result.detail
    assert "listed under READ NOTES" in result.detail
    assert "UNKNOWN is never PASS" in result.detail


def test_the_detail_does_not_claim_a_read_note_that_no_adapter_recorded() -> None:
    result = _check({BTC: "CROSSED", ETH: "SOMETHING_NEW"})  # no diagnostics at all
    assert result.status is CheckStatus.UNKNOWN
    assert "READ NOTES" not in result.detail
    assert "No read note recorded the value" in result.detail


def test_a_note_about_another_field_is_not_a_note_about_the_margin_type() -> None:
    other = ReadDiagnostics(unknown_values=(UnknownValue("positions", "positionRisk.x", "NET"),))
    result = _check({BTC: "SOMETHING_NEW"}, diagnostics=other)
    assert "READ NOTES" not in result.detail


def test_every_type_unrecognised_leaves_nothing_to_show_as_read() -> None:
    result = _check({BTC: "SOMETHING_NEW", ETH: "CROSS"})
    assert result.status is CheckStatus.UNKNOWN
    assert result.observed == "type not recognised: BTCUSDT, ETHUSDT"


def test_an_unlisted_symbol_and_an_unrecognised_type_are_both_named() -> None:
    result = _check({BTC: "SOMETHING_NEW", ETH: "ISOLATED"}, scope=(BTC, ETH, "SOLUSDT"))
    assert result.status is CheckStatus.UNKNOWN
    assert result.observed == (
        "ETHUSDT ISOLATED; not listed by the exchange: SOLUSDT; type not recognised: BTCUSDT"
    )
    assert "did not list" in result.detail
    assert "BX-DC-18" in result.detail


def test_a_symbol_config_read_that_failed_is_unknown_with_its_reason() -> None:
    facts = clean_facts(
        symbol_configs=None, failures={"symbol_config": read_failure("symbol_config")}
    )
    result = checks.check_margin_type(facts)
    assert result.status is CheckStatus.UNKNOWN
    assert result.observed == "not read"
    assert "code -2015" in result.detail


def test_an_empty_scope_is_unknown_even_when_the_exchange_listed_symbols() -> None:
    result = _check({BTC: "CROSSED"}, scope=())
    assert result.status is CheckStatus.UNKNOWN
    assert result.observed == "no symbol in scope"
    assert "--symbols" in result.detail


@given(
    kinds=st.lists(st.sampled_from((*KNOWN_TYPES, ODD_TYPES[0], UNLISTED)), min_size=1, max_size=12)
)
def test_the_margin_check_is_never_a_fail_and_passes_exactly_when_every_type_was_read(
    kinds: list[str],
) -> None:
    scope = tuple(f"SYM{n:02d}USDT" for n in range(len(kinds)))
    types = {s: kind for s, kind in zip(scope, kinds, strict=True) if kind != UNLISTED}
    result = _check(types, scope=scope)
    assert result.status is not CheckStatus.FAIL
    everything_read = all(kind in KNOWN_TYPES for kind in kinds)
    assert result.status is (CheckStatus.PASS if everything_read else CheckStatus.UNKNOWN)


# --- the text of the check fits a report line ----------------------------------------------------


def test_the_worst_case_text_stays_inside_a_report_line() -> None:
    # 64 symbols with names at the longest the exchange model allows, in all three groups.
    names = tuple(f"{'X' * 55}{n:03d}" for n in range(64))
    types = {
        name: ("CROSSED" if n % 3 == 0 else "SOMETHING_NEW")
        for n, name in enumerate(names)
        if n % 3 != 1
    }
    result = _check(types, scope=names, diagnostics=_noted("SOMETHING_NEW"))
    assert result.status is CheckStatus.UNKNOWN
    assert "not listed by the exchange" in result.observed
    assert "type not recognised" in result.observed
    assert len(result.observed) <= MAX_TEXT_CHARS
    assert len(result.detail) <= MAX_TEXT_CHARS


def test_a_long_scope_that_all_passes_is_cut_with_a_count_inside_a_report_line() -> None:
    names = tuple(f"{'Y' * 55}{n:03d}" for n in range(300))
    result = _check(dict.fromkeys(names, "CROSSED"), scope=names)
    assert result.status is CheckStatus.PASS
    assert result.observed.endswith("more")
    assert len(result.observed) <= MAX_TEXT_CHARS


# --- the neighbour check does not move -----------------------------------------------------------


def test_auto_add_margin_is_judged_exactly_as_before_whatever_the_margin_type() -> None:
    for margin_type in ("CROSSED", "ISOLATED"):
        off = SymbolConfig(**symbol_config_fields(symbol=BTC, margin_type=margin_type))
        on = SymbolConfig(
            **symbol_config_fields(symbol=BTC, margin_type=margin_type, is_auto_add_margin=True)
        )
        unsaid = SymbolConfig(
            **symbol_config_fields(symbol=BTC, margin_type=margin_type, is_auto_add_margin=None)
        )
        scope = (BTC,)
        passed = checks.check_auto_add_margin(
            clean_facts(symbol_configs=(off,), margin_scope=scope)
        )
        failed = checks.check_auto_add_margin(clean_facts(symbol_configs=(on,), margin_scope=scope))
        unknown = checks.check_auto_add_margin(
            clean_facts(symbol_configs=(unsaid,), margin_scope=scope)
        )
        assert passed.status is CheckStatus.PASS
        assert passed.title == "Auto-add margin is off on the symbols in scope"
        assert passed.observed == "off"
        assert failed.status is CheckStatus.FAIL
        assert failed.observed == f"auto-add margin ON: {BTC}"
        assert "Turn auto-add margin off in the Binance app" in failed.detail
        assert unknown.status is CheckStatus.UNKNOWN


# --- exit codes ----------------------------------------------------------------------------


def _report_with(*results: CheckResult) -> PreflightReport:
    return PreflightReport(subject="margin type only", created_utc_ns=STEP_1B_NS, checks=results)


@pytest.mark.parametrize("margin_type", KNOWN_TYPES)
def test_a_report_with_only_the_margin_check_is_exit_zero_for_either_type(
    margin_type: str,
) -> None:
    report = _report_with(_check({BTC: margin_type, ETH: margin_type}))
    assert exit_code_for(report) == EXIT_OK
    assert report.passed
    assert not report.failed


def test_a_margin_type_that_was_not_read_gives_exit_three_and_never_one() -> None:
    for types, scope in (
        ({BTC: "CROSSED"}, (BTC, ETH)),
        ({BTC: "CROSSED", ETH: "SOMETHING_NEW"}, (BTC, ETH)),
    ):
        report = _report_with(_check(types, scope=scope))
        assert exit_code_for(report) == EXIT_UNVERIFIED
        assert not report.passed


def _status_report(margin_type: str) -> PreflightReport:
    configs = _configs({BTC: margin_type, ETH: margin_type})
    return evaluate_exchange_status(
        clean_facts(symbol_configs=configs),
        StatusOptions(symbols=(BTC, ETH)),
        sqlite_record(),
        None,
        STEP_1B_NS,
        SEPARATE,
    )


def test_crossed_changes_no_verdict_of_the_status_report() -> None:
    crossed = _status_report("CROSSED")
    isolated = _status_report("ISOLATED")
    assert {c.check_id: c.status for c in crossed.checks} == {
        c.check_id: c.status for c in isolated.checks
    }
    assert not crossed.failed
    assert exit_code_for(crossed) == exit_code_for(isolated) == EXIT_UNVERIFIED
    margin = next(c for c in crossed.checks if c.check_id == CHECK_MARGIN_TYPE)
    assert margin.status is CheckStatus.PASS


def test_a_crossed_account_gives_exit_zero_in_the_rendered_report_and_prints_the_values() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.symbol_rows = _configs({BTC: "CROSSED", ETH: "CROSSED"})
    result = status_report(adapter, symbols=(BTC, ETH), max_leverage=LEVERAGE_CAP)
    assert result.code == EXIT_OK
    assert "[FAIL]" not in result.stdout
    assert MARGIN_LINE_PASS in result.stdout
    assert "observed: BTCUSDT CROSSED, ETHUSDT CROSSED" in result.stdout
    assert unknown_check_ids(result.stdout) == NO_READ_IN_PHASE_2
    assert "NOT VERIFIED: nothing failed" not in result.stdout


def test_a_crossed_account_with_a_real_failure_exits_one_for_that_failure_only() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.symbol_rows = _configs({BTC: "CROSSED", ETH: "CROSSED"})
    adapter.config = AccountConfig(**account_config_fields(dual_side_position=True))
    result = status_report(adapter, symbols=(BTC, ETH), max_leverage=LEVERAGE_CAP)
    assert result.code == EXIT_CHECK_FAILED
    assert "[FAIL]    BX-DC-13.position_mode" in result.stdout
    assert f"[FAIL]    {CHECK_MARGIN_TYPE}" not in result.stdout
    assert MARGIN_LINE_PASS in result.stdout
    assert "FAILED: 1 of 16 checks failed" in result.stdout


def test_a_symbol_missing_from_the_answer_gives_exit_three_in_the_rendered_report() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.symbol_rows = _configs({BTC: "CROSSED"})
    result = status_report(adapter, symbols=(BTC, ETH), max_leverage=LEVERAGE_CAP)
    assert result.code == EXIT_UNVERIFIED
    assert CHECK_MARGIN_TYPE in unknown_check_ids(result.stdout)
    assert "not listed by the exchange: ETHUSDT" in " ".join(result.stdout.split())


class _NotingAdapter(ScenarioAdapter):
    """The synthetic adapter with notes (``DiagnosticsSource``): it met a margin type it lacks."""

    def __init__(self, value: str) -> None:
        super().__init__(new_clock())
        self.symbol_rows = _configs({BTC: "CROSSED", ETH: value})
        self.notes = _noted(value)

    def diagnostics(self) -> ReadDiagnostics:
        return self.notes


def test_a_margin_type_the_code_does_not_know_is_a_read_note_and_unknown_end_to_end() -> None:
    result = status_report(
        _NotingAdapter("SOMETHING_NEW"), symbols=(BTC, ETH), max_leverage=LEVERAGE_CAP
    )
    flat = " ".join(result.stdout.split())
    assert result.code == EXIT_UNVERIFIED
    assert CHECK_MARGIN_TYPE in unknown_check_ids(result.stdout)
    assert "observed: BTCUSDT CROSSED; type not recognised: ETHUSDT" in flat
    assert "symbol_config: symbolConfig.marginType=SOMETHING_NEW" in flat  # the READ NOTES line
    assert "[FAIL]" not in result.stdout
