"""``BX-DC-13.coinm_flat`` is judged from the two COIN-M reads, and BX-PROBE-23 records the host.

Position mode is shared between USD-M and COIN-M (binance.md fact 9, BX-ACC-01), so BX-DC-13 wants
the COIN-M side flat. Before the read existed the check was a fixed UNKNOWN ("no read in Phase 2").
Now:

* PASS: the read succeeded and every position row has quantity zero (an empty array too) and no
  order works;
* FAIL: some position row has a quantity, or some order works. The symbols are listed and the text
  says that the position mode is shared and that the program will not trade COIN-M until the side
  is flat or the user says otherwise;
* UNKNOWN: the read failed, was refused (the key may not be allowed on the COIN-M host), was not
  made, or had a shape this code does not understand. Never PASS, whatever the reason, and the text
  says that the question of the key's COIN-M permission is answered by this very read.

The probe BX-PROBE-23 says what this run observed: ACCEPTED, REFUSED with the code, or NOT_RUN.

Every case below can fail: a check that passes on a position or an order, that treats a failed read
as "flat", that looks only at the first row of a hedge-mode account, that names no symbol, or that
grows a line past what a report may hold breaks one of them. The numbers are SYNTHETIC.
"""

import asyncio
import re
from collections.abc import Callable, Mapping
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.unit.ctl import fake_exchange as fakes
from tests.unit.ctl.fake_exchange import COIN_M, FUTURES, SIGNATURE_PARAM
from tests.unit.ctl.support import (
    COIN_M_CHECK,
    LEVERAGE_CHECK,
    ScenarioAdapter,
    clean_facts,
    clean_wiring,
    new_clock,
    run_ctl,
    sqlite_record,
    unknown_check_ids,
)
from tests.unit.ctl.world import World, world
from tests.unit.exchange_core.support import (
    AS_OF_NS,
    FakeReadAdapter,
    make_coin_m_holdings,
    make_coin_m_order,
    make_coin_m_position,
)
from tests.unit.vault.support import leaked_fragments
from trader.adapters.base.transport import TransportKind
from trader.admin.ctl import render
from trader.admin.ctl.exit_codes import EXIT_CHECK_FAILED, EXIT_OK, EXIT_UNVERIFIED, exit_code_for
from trader.sys.preflight import StatusOptions, checks, run_exchange_status, run_public_probe
from trader.sys.preflight.facts import ExchangeFacts, ReadFailure, describe_outcome
from trader.sys.preflight.gather import gather_exchange_facts
from trader.sys.preflight.model import MAX_TEXT_CHARS, CheckResult, CheckStatus, ProbeResult
from trader.sys.preflight.report import PROBE_COIN_M, evaluate_exchange_status, probe_answers
from trader_domain.clock import FakeTimeSource
from trader_domain.exchange_models import CoinMHoldings
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import (
    ClassifiedOutcome,
    ExchangeReadError,
    OutcomeClass,
    classify_read_outcome,
)

OP = "coin_m_holdings"
NAMED = StatusOptions(symbols=("BTCUSDT", "ETHUSDT"))
STATUS = ["exchange", "status", "--symbols", "BTCUSDT,ETHUSDT"]
SEPARATE = ExchangeKeyModel.SEPARATE_READ_TRADE
KINDS = [TransportKind.HTTPX2, TransportKind.STDLIB]
FAIL_LINE = f"[FAIL]    {COIN_M_CHECK}"
PASS_LINE = f"[PASS]    {COIN_M_CHECK}"
UNKNOWN_LINE = f"[UNKNOWN] {COIN_M_CHECK}"
KEY_ID = "CANARY-KEY-ID-7f3a9c1e"
ASKED = "Whether the key's Enable Futures permission covers COIN-M is answered by this very read"


def _check(holdings: CoinMHoldings | None, failure: ReadFailure | None = None) -> CheckResult:
    failures: Mapping[str, ReadFailure] = {} if failure is None else {OP: failure}
    return checks.check_coinm_flat(clean_facts(coin_m=holdings, failures=failures))


def _failure(outcome: ClassifiedOutcome) -> ReadFailure:
    """The failure the gatherer records for a read that ended with ``outcome``."""
    return ReadFailure(
        operation=OP, attempted=True, summary=describe_outcome(outcome), outcome=outcome
    )


def _classified(**classify: Any) -> ReadFailure:
    return _failure(classify_read_outcome(**classify))


def _flat() -> CoinMHoldings:
    return make_coin_m_holdings()


def _flat_text(result: CheckResult) -> str:
    return " ".join(f"{result.observed} {result.detail}".split())


# --- PASS ----------------------------------------------------------------------------------------


def test_a_read_that_found_nothing_is_a_pass() -> None:
    result = _check(_flat())
    assert result.check_id == COIN_M_CHECK == "BX-DC-13.coinm_flat"
    assert result.status is CheckStatus.PASS
    assert result.observed == "1 position row, none with a quantity; no working order"
    assert {"BX-DC-13", "BX-ACC-01", "BX-PROBE-23"} <= set(result.sources)


def test_an_empty_answer_of_both_calls_is_a_pass() -> None:
    result = _check(make_coin_m_holdings(positions=(), orders=()))
    assert result.status is CheckStatus.PASS
    assert result.observed == "0 position rows, none with a quantity; no working order"


def test_every_row_of_a_hedge_mode_account_at_zero_is_a_pass() -> None:
    rows = tuple(
        make_coin_m_position(symbol, "0", side)
        for symbol in ("BTCUSD_PERP", "ETHUSD_260925")
        for side in ("BOTH", "LONG", "SHORT")
    )
    result = _check(make_coin_m_holdings(positions=rows))
    assert result.status is CheckStatus.PASS
    assert result.observed.startswith("6 position rows")


def test_a_pass_states_the_edge_of_what_was_read() -> None:
    """The page lists TRADING contracts only and does not say outright that no symbol means all."""
    detail = " ".join(_check(_flat()).detail.split())
    assert "TRADING contracts" in detail
    assert "does not say in so many words" in detail
    assert "BX-PROBE-23" in detail


# --- FAIL ----------------------------------------------------------------------------------------


def test_a_position_is_a_fail_that_names_the_symbol_the_side_and_the_quantity() -> None:
    holdings = make_coin_m_holdings(
        positions=(make_coin_m_position("BTCUSD_PERP", "-3"), make_coin_m_position("ETHUSD_PERP"))
    )
    result = _check(holdings)
    assert result.status is CheckStatus.FAIL
    assert result.observed == "positions: BTCUSD_PERP BOTH -3"  # the flat ETH row is not named


def test_a_working_order_is_a_fail_that_counts_per_symbol() -> None:
    holdings = make_coin_m_holdings(
        orders=(
            make_coin_m_order("ETHUSD_PERP", 5),
            make_coin_m_order("BTCUSD_PERP", 1),
            make_coin_m_order("BTCUSD_PERP", 2),
        )
    )
    result = _check(holdings)
    assert result.status is CheckStatus.FAIL
    assert result.observed == "working orders: BTCUSD_PERP 2, ETHUSD_PERP 1"


def test_a_position_and_an_order_are_both_named() -> None:
    holdings = make_coin_m_holdings(
        positions=(make_coin_m_position("BTCUSD_PERP", "2"),), orders=(make_coin_m_order("XRPUSD"),)
    )
    result = _check(holdings)
    assert result.status is CheckStatus.FAIL
    assert result.observed == "positions: BTCUSD_PERP BOTH 2; working orders: XRPUSD 1"


def test_hedge_mode_rows_are_judged_one_by_one() -> None:
    """A flat BOTH row and a flat LONG row do not hide a SHORT row with a quantity."""
    rows = (
        make_coin_m_position("BTCUSD_PERP", "0", "BOTH"),
        make_coin_m_position("BTCUSD_PERP", "0", "LONG"),
        make_coin_m_position("BTCUSD_PERP", "-1", "SHORT"),
    )
    result = _check(make_coin_m_holdings(positions=rows))
    assert result.status is CheckStatus.FAIL
    assert result.observed == "positions: BTCUSD_PERP SHORT -1"


def test_a_fail_says_that_position_mode_is_shared_and_that_the_program_will_not_trade_coin_m() -> (
    None
):
    result = _check(make_coin_m_holdings(orders=(make_coin_m_order(),)))
    text = _flat_text(result)
    assert "Position mode is shared between USD-M and COIN-M" in text
    assert "does not trade COIN-M and will not until this side is flat or you say otherwise" in text
    assert "never touches these" in text
    assert "Close them yourself in the Binance app" in text


def test_a_long_list_is_cut_with_a_count_and_the_check_stays_inside_its_bound() -> None:
    rows = tuple(make_coin_m_position(f"S{index:03d}USD_PERP", "1") for index in range(40))
    orders = tuple(make_coin_m_order(f"T{index:03d}USD_PERP", index + 1) for index in range(40))
    result = _check(make_coin_m_holdings(positions=rows, orders=orders))
    assert result.status is CheckStatus.FAIL
    assert len(re.findall(r"and \d+ more", result.observed)) == 2  # once per list
    assert len(result.observed) <= MAX_TEXT_CHARS
    assert len(result.detail) <= MAX_TEXT_CHARS


def test_a_symbol_of_sixty_four_characters_cannot_push_the_check_past_its_bound() -> None:
    long_name = "A" * 64
    rows = tuple(make_coin_m_position(f"{long_name[:60]}{i:04d}", "1") for i in range(12))
    result = _check(make_coin_m_holdings(positions=rows, orders=(make_coin_m_order(long_name),)))
    assert result.status is CheckStatus.FAIL
    assert len(result.observed) <= MAX_TEXT_CHARS


# --- UNKNOWN: never a pass -----------------------------------------------------------------------


def _unknown_cases() -> list[tuple[str, ReadFailure | None]]:
    return [
        ("no failure was recorded", None),
        ("401 and -2015", _classified(http_status=401, exchange_code=-2015)),
        ("403 without a code", _classified(http_status=403)),
        ("401 without a code", _classified(http_status=401)),
        ("400 and -1022", _classified(http_status=400, exchange_code=-1022)),
        ("400 and -1021", _classified(http_status=400, exchange_code=-1021)),
        ("429", _classified(http_status=429)),
        ("418", _classified(http_status=418)),
        ("503", _classified(http_status=503, message="Service Unavailable.")),
        ("a transport fault", _classified(fault_phase="READ")),
        (
            "a shape that is not understood",
            _failure(ClassifiedOutcome(OutcomeClass.INDETERMINATE, "parse:symbol:missing", 200)),
        ),
        (
            "a read made nowhere",
            ReadFailure(operation=OP, attempted=False, summary="not attempted: no COIN-M read"),
        ),
        (
            "an unexpected exception",
            ReadFailure(operation=OP, attempted=True, summary="unexpected KeyError; no detail"),
        ),
        (
            "the host is not configured",
            _failure(
                ClassifiedOutcome(OutcomeClass.REJECTED, "local:coin_m_origin_not_configured")
            ),
        ),
    ]


@pytest.mark.parametrize(
    "failure", [case[1] for case in _unknown_cases()], ids=[case[0] for case in _unknown_cases()]
)
def test_a_read_that_gave_no_answer_is_unknown_never_flat(failure: ReadFailure | None) -> None:
    result = _check(None, failure)
    assert result.status is CheckStatus.UNKNOWN
    assert result.status not in {CheckStatus.PASS, CheckStatus.WARN}
    assert result.observed == "not read"
    text = _flat_text(result)
    assert "A failed read is never 'flat'" in text
    assert "look at COIN-M in the Binance app" in text
    assert "BX-DC-13" in result.sources


@pytest.mark.parametrize(
    "failure",
    [case[1] for case in _unknown_cases() if case[1] is not None and case[1].attempted],
    ids=[case[0] for case in _unknown_cases() if case[1] is not None and case[1].attempted],
)
def test_an_unknown_after_an_attempt_says_the_permission_question_is_answered_by_this_read(
    failure: ReadFailure,
) -> None:
    text = _flat_text(_check(None, failure))
    assert ASKED in text
    assert "(BX-PROBE-23)" in text
    assert failure.summary in text  # the safe summary of the failure is shown


def test_an_unknown_without_an_attempt_says_that_nothing_was_asked() -> None:
    failure = ReadFailure(
        operation=OP,
        attempted=False,
        summary="not attempted: stopped after account_config: AUTH_OR_CLOCK (code:-2015)",
    )
    text = _flat_text(_check(None, failure))
    assert "The COIN-M read was not made, so nothing is known about COIN-M" in text
    assert "answered by this very read" not in text
    assert "stopped after account_config" in text


def test_a_key_refusal_of_the_host_comes_with_the_documented_hint() -> None:
    text = _flat_text(_check(None, _classified(http_status=401, exchange_code=-2015)))
    assert "code -2015" in text
    assert "Usually: invalid API key, IP or permissions" in text


def test_an_http_refusal_without_a_code_comes_with_a_hint_about_the_status() -> None:
    forbidden = _flat_text(_check(None, _classified(http_status=403)))
    assert "HTTP 403: a permission refusal, or the exchange's WAF limit" in forbidden
    unauthorized = _flat_text(_check(None, _classified(http_status=401)))
    assert "HTTP 401: the host did not accept the key" in unauthorized


@given(st.sampled_from([None, *[case[1] for case in _unknown_cases()]]))
@settings(max_examples=60, deadline=None)
def test_property_without_holdings_the_check_is_never_pass_and_never_fail(
    failure: ReadFailure | None,
) -> None:
    result = _check(None, failure)
    assert result.status is CheckStatus.UNKNOWN
    assert len(result.detail) <= MAX_TEXT_CHARS


@given(
    st.lists(st.sampled_from(["0", "1", "-1", "0.5", "0.0", "-0"]), min_size=0, max_size=8),
    st.lists(st.sampled_from(["BTCUSD_PERP", "ETHUSD_PERP", "XRPUSD_260925"]), max_size=4),
)
@settings(max_examples=80, deadline=None)
def test_property_pass_exactly_when_nothing_has_a_quantity_and_no_order_works(
    amounts: list[str], order_symbols: list[str]
) -> None:
    positions = tuple(
        make_coin_m_position(f"S{i}USD_PERP", amount) for i, amount in enumerate(amounts)
    )
    orders = tuple(make_coin_m_order(symbol, i + 1) for i, symbol in enumerate(order_symbols))
    result = _check(make_coin_m_holdings(positions=positions, orders=orders))
    expect_flat = all(float(amount) == 0 for amount in amounts) and not order_symbols
    assert (result.status is CheckStatus.PASS) is expect_flat
    assert result.status in {CheckStatus.PASS, CheckStatus.FAIL}


# --- the probe BX-PROBE-23 -----------------------------------------------------------------------


def _probe(holdings: CoinMHoldings | None, failure: ReadFailure | None = None) -> tuple[Any, ...]:
    failures: Mapping[str, ReadFailure] = {} if failure is None else {OP: failure}
    facts = clean_facts(coin_m=holdings, failures=failures)
    (answer,) = [p for p in probe_answers(facts) if p.probe_id == PROBE_COIN_M]
    return answer.result, answer.detail


def test_an_answered_read_is_answered_and_accepted() -> None:
    result, detail = _probe(_flat())
    assert result is ProbeResult.ANSWERED
    assert detail.startswith("ACCEPTED:")
    assert "may read COIN-M" in detail


def test_a_position_or_an_order_does_not_change_the_probe_the_key_was_accepted() -> None:
    result, detail = _probe(make_coin_m_holdings(orders=(make_coin_m_order(),)))
    assert result is ProbeResult.ANSWERED
    assert detail.startswith("ACCEPTED:")


@pytest.mark.parametrize("code", [-2015, -2014, -1022, -1002])
def test_a_refusal_with_a_key_code_is_refused_and_shows_the_code(code: int) -> None:
    result, detail = _probe(None, _classified(http_status=401, exchange_code=code))
    assert result is ProbeResult.NOT_ACCEPTED
    assert detail.startswith(f"REFUSED (code {code}):")
    assert "may not be allowed on the COIN-M host" in detail


@pytest.mark.parametrize("code", [-4056, -4057])
def test_a_key_type_or_public_key_code_on_http_400_is_refused_and_shows_the_code(code: int) -> None:
    """Review H14: these codes are in REFUSAL_HINTS but not in AUTH_OR_CLOCK_CODES, and come with
    HTTP 400, so neither the status clause nor the class clause refuses them: only the hint does."""
    failure = _classified(http_status=400, exchange_code=code)
    assert failure.outcome is not None
    assert failure.outcome.outcome_class is not OutcomeClass.AUTH_OR_CLOCK
    result, detail = _probe(None, failure)
    assert result is ProbeResult.NOT_ACCEPTED
    assert detail.startswith(f"REFUSED (code {code}):")


def test_http_401_without_a_code_is_refused() -> None:
    result, detail = _probe(None, _classified(http_status=401))
    assert result is ProbeResult.NOT_ACCEPTED
    assert detail.startswith("REFUSED:")
    assert "code" not in detail.split(":", 1)[0]


def test_http_403_without_a_code_is_refused_with_the_waf_caveat() -> None:
    result, detail = _probe(None, _classified(http_status=403))
    assert result is ProbeResult.NOT_ACCEPTED
    assert "WAF limit (BX-ERR-01)" in detail
    assert "cannot tell the two apart" in " ".join(detail.split())


def test_http_200_with_a_shape_that_is_not_understood_is_accepted_at_the_http_level() -> None:
    parse = ClassifiedOutcome(OutcomeClass.INDETERMINATE, "parse:symbol:missing", 200)
    result, detail = _probe(None, _failure(parse))
    assert result is ProbeResult.ANSWERED
    assert detail.startswith("ACCEPTED at the HTTP level")
    assert "BX-DC-13.coinm_flat is UNKNOWN" in detail


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param(None, id="nothing recorded"),
        pytest.param(
            ReadFailure(operation=OP, attempted=False, summary="not attempted: halted"),
            id="not attempted",
        ),
        pytest.param(_classified(fault_phase="READ"), id="a transport fault"),
        pytest.param(_classified(http_status=429), id="a rate limit"),
        pytest.param(_classified(http_status=418), id="a ban"),
        pytest.param(_classified(http_status=400, exchange_code=-1021), id="a clock code"),
        pytest.param(_classified(http_status=400, exchange_code=-5028), id="the other clock code"),
        pytest.param(_classified(http_status=400, exchange_code=-1121), id="a rejected request"),
        pytest.param(_classified(http_status=503, message="Service Unavailable."), id="a 503"),
        pytest.param(
            _failure(ClassifiedOutcome(OutcomeClass.AUTH_OR_CLOCK, "local:no_signing_key")),
            id="a refusal made here (no key): nothing was sent",
        ),
        pytest.param(
            _failure(
                ClassifiedOutcome(OutcomeClass.REJECTED, "local:coin_m_origin_not_configured")
            ),
            id="no COIN-M host configured",
        ),
        pytest.param(
            ReadFailure(operation=OP, attempted=True, summary="unexpected KeyError; no detail"),
            id="an unexpected exception",
        ),
    ],
)
def test_a_read_that_said_nothing_about_the_key_is_not_run_and_gives_its_reason(
    failure: ReadFailure | None,
) -> None:
    result, detail = _probe(None, failure)
    assert result is ProbeResult.NOT_RUN
    assert "REFUSED" not in detail
    assert "ACCEPTED" not in detail


def test_the_probe_is_in_the_status_report_after_the_three_older_ones() -> None:
    report = evaluate_exchange_status(
        clean_facts(), NAMED, sqlite_record(), None, AS_OF_NS, SEPARATE
    )
    assert [p.probe_id for p in report.probes] == [
        "BX-PROBE-14",
        "BX-PROBE-15",
        "BX-PROBE-12",
        "BX-PROBE-23",
    ]
    assert PROBE_COIN_M == "BX-PROBE-23"


def test_the_check_sits_where_it_sat_before_and_the_ping_has_neither_check_nor_probe() -> None:
    report = evaluate_exchange_status(
        clean_facts(), NAMED, sqlite_record(), None, AS_OF_NS, SEPARATE
    )
    ids = [c.check_id for c in report.checks]
    assert ids.index(COIN_M_CHECK) == ids.index("BX-DC-13.foreign_state") + 1
    wiring = clean_wiring(KEY_ID)
    ping = run_ctl(["exchange", "ping"], wiring)
    assert COIN_M_CHECK not in ping.stdout
    assert "BX-PROBE-23" not in ping.stdout
    assert "coin_m_holdings" not in wiring.adapter.calls
    public = ScenarioAdapter(new_clock())
    run = asyncio.run(run_public_probe(public, public.clock))
    assert COIN_M_CHECK not in {c.check_id for c in run.report.checks}
    assert run.report.probes == ()
    assert OP not in public.calls


# --- the gatherer --------------------------------------------------------------------------------


def _gather(adapter: ScenarioAdapter, options: StatusOptions = NAMED) -> ExchangeFacts:
    return asyncio.run(gather_exchange_facts(adapter, options))


def test_the_coin_m_side_is_read_last_and_once() -> None:
    adapter = ScenarioAdapter(new_clock())
    facts = _gather(adapter)
    assert adapter.calls[-1] == OP
    assert adapter.calls.count(OP) == 1
    assert facts.coin_m is adapter.coin_m
    assert facts.failure(OP) is None


def test_a_refusal_of_the_coin_m_host_is_recorded_and_costs_nothing_else() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors[OP] = ExchangeReadError(
        OP, classify_read_outcome(http_status=401, exchange_code=-2015)
    )
    facts = _gather(adapter)
    assert facts.coin_m is None
    failure = facts.failure(OP)
    assert failure is not None
    assert failure.attempted
    assert failure.exchange_code == -2015
    # it came last, so every other fact is there
    assert facts.account_config is not None
    assert facts.working_orders is not None
    assert facts.trading_status is not None
    assert facts.restrictions is not None
    assert facts.exchange_info is not None
    assert facts.book_tickers is not None
    assert adapter.calls[-1] == OP


def test_an_earlier_refusal_halts_the_run_and_the_coin_m_read_is_not_attempted() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["account_config"] = ExchangeReadError(
        "account_config", classify_read_outcome(http_status=401, exchange_code=-2015)
    )
    facts = _gather(adapter)
    assert OP not in adapter.calls
    failure = facts.failure(OP)
    assert failure is not None
    assert not failure.attempted
    assert failure.summary.startswith("not attempted: stopped after account_config")
    assert facts.coin_m is None


def test_a_transport_failure_of_the_coin_m_read_is_recorded_not_raised() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors[OP] = ExchangeReadError(OP, classify_read_outcome(fault_phase="READ"))
    facts = _gather(adapter)
    assert facts.coin_m is None
    assert _failure_of(facts).attempted


def test_an_unexpected_exception_of_the_coin_m_read_is_kept_by_type_name_only() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors[OP] = KeyError("CANARY-7f3a9c1e5b2d4086")
    facts = _gather(adapter)
    failure = _failure_of(facts)
    assert failure.summary == "unexpected KeyError; no detail is shown"
    assert "CANARY" not in failure.summary


def test_an_adapter_without_the_coin_m_read_leaves_it_not_attempted_and_the_check_unknown() -> None:
    clock = new_clock()
    adapter = FakeReadAdapter(clock, FakeTimeSource(clock, true_offset_ns=0))
    facts = asyncio.run(gather_exchange_facts(adapter, NAMED))
    assert facts.coin_m is None
    failure = _failure_of(facts)
    assert not failure.attempted
    assert failure.summary == "not attempted: this adapter has no COIN-M read"
    assert checks.check_coinm_flat(facts).status is CheckStatus.UNKNOWN


def test_a_coin_m_position_is_not_a_usd_m_foreign_position() -> None:
    """The COIN-M rows are their own fact: they never enter the USD-M scope or its check."""
    adapter = ScenarioAdapter(new_clock())
    adapter.coin_m = make_coin_m_holdings(positions=(make_coin_m_position("BTCUSD_PERP", "5"),))
    facts = _gather(adapter, StatusOptions())
    assert facts.margin_scope == ()
    assert checks.check_foreign_state(facts, StatusOptions()).status is CheckStatus.PASS
    assert checks.check_coinm_flat(facts).status is CheckStatus.FAIL


def _failure_of(facts: ExchangeFacts) -> ReadFailure:
    found = facts.failure(OP)
    assert found is not None
    return found


# --- through the runner and the command (synthetic adapter) --------------------------------------


def test_a_flat_coin_m_side_passes_and_a_clean_run_has_only_the_cap_unknown() -> None:
    adapter = ScenarioAdapter(new_clock())
    run = asyncio.run(run_exchange_status(adapter, adapter.clock, NAMED, sqlite_record, SEPARATE))
    assert {c.check_id for c in run.report.unknown} == {LEVERAGE_CHECK}
    assert not run.report.failed
    assert exit_code_for(run.report) == EXIT_UNVERIFIED


def test_with_a_cap_and_a_flat_coin_m_side_the_clean_report_passes() -> None:
    adapter = ScenarioAdapter(new_clock())
    options = StatusOptions(symbols=("BTCUSDT", "ETHUSDT"), max_leverage=3)
    run = asyncio.run(run_exchange_status(adapter, adapter.clock, options, sqlite_record, SEPARATE))
    assert run.report.passed
    assert exit_code_for(run.report) == EXIT_OK


def test_the_command_fails_with_exit_one_on_a_coin_m_position_and_lists_it() -> None:
    wiring = clean_wiring(KEY_ID)
    wiring.adapter.coin_m = make_coin_m_holdings(
        positions=(make_coin_m_position("BTCUSD_PERP", "-3"),)
    )
    result = run_ctl(STATUS, wiring)
    flat = " ".join(result.stdout.split())
    assert result.code == EXIT_CHECK_FAILED
    assert FAIL_LINE in result.stdout
    assert "positions: BTCUSD_PERP BOTH -3" in flat
    assert "Position mode is shared between USD-M and COIN-M" in flat
    assert "COIN-M SIDE" in result.stdout
    assert "1 position rows, 1 with a quantity; 0 working orders" in flat
    assert "BTCUSD_PERP" in result.stdout
    assert "PASSED" not in result.stdout
    assert KEY_ID not in result.everything


def test_the_command_fails_with_exit_one_on_a_coin_m_working_order() -> None:
    wiring = clean_wiring(KEY_ID)
    wiring.adapter.coin_m = make_coin_m_holdings(orders=(make_coin_m_order("ETHUSD_PERP", 9),))
    result = run_ctl(STATUS, wiring)
    assert result.code == EXIT_CHECK_FAILED
    assert FAIL_LINE in result.stdout
    assert "working orders: ETHUSD_PERP 1" in " ".join(result.stdout.split())
    assert "ETHUSD_PERP working order BOTH order 9" in " ".join(result.stdout.split())


def test_the_command_ends_unknown_and_not_zero_when_the_coin_m_host_refuses_the_key() -> None:
    wiring = clean_wiring(KEY_ID)
    wiring.adapter.errors[OP] = ExchangeReadError(
        OP, classify_read_outcome(http_status=401, exchange_code=-2015)
    )
    result = run_ctl([*STATUS, "--max-leverage", "3"], wiring)
    assert result.code == EXIT_UNVERIFIED  # even with a cap, so nothing else is unknown
    assert unknown_check_ids(result.stdout) == {COIN_M_CHECK}
    assert UNKNOWN_LINE in result.stdout
    assert "BX-PROBE-23 [NOT_ACCEPTED]" in result.stdout
    assert "REFUSED (code -2015)" in " ".join(result.stdout.split())
    assert "[PASS]    BX-DC-13.api_trading_status" in result.stdout  # the rest was read
    assert "not read" in result.stdout


def test_the_coin_m_section_says_not_read_and_never_none_when_the_read_failed() -> None:
    lines = render.coin_m_lines(None, _classified(http_status=429))
    text = "\n".join(lines)
    assert "not read" in text
    assert "none" not in text.lower()


def test_the_coin_m_section_counts_flat_rows_and_lists_only_what_has_a_quantity() -> None:
    holdings = make_coin_m_holdings(
        positions=(
            make_coin_m_position("BTCUSD_PERP", "0", "LONG"),
            make_coin_m_position("BTCUSD_PERP", "-2", "SHORT"),
        ),
        orders=(make_coin_m_order("ETHUSD_PERP", 12),),
    )
    lines = render.coin_m_lines(holdings, None)
    assert lines[2].strip() == "2 position rows, 1 with a quantity; 1 working orders"
    assert any("BTCUSD_PERP" in line and "SHORT" in line and "-2" in line for line in lines)
    assert not any("LONG" in line for line in lines)
    assert any("ETHUSD_PERP" in line and "order 12" in line for line in lines)


def test_the_coin_m_section_cuts_a_long_list_with_a_count_and_prints_ascii_only() -> None:
    holdings = make_coin_m_holdings(
        positions=tuple(make_coin_m_position(f"S{i:03d}USD_PERP", "1") for i in range(30))
    )
    lines = render.finish(render.coin_m_lines(holdings, None))
    assert lines[-1] == f"  ... and {30 - render.MAX_ROWS} more"
    assert all(line.isascii() for line in lines)


# --- through the whole program: real adapter, real transport, a fake exchange --------------------


def _signatures(w: World) -> list[str]:
    return [value for r in w.exchange.requests for key, value in r.query if key == SIGNATURE_PARAM]


def _coin_m_requests(w: World) -> list[fakes.Recorded]:
    return [r for r in w.exchange.requests if r.host == COIN_M]


@pytest.mark.parametrize("kind", KINDS)
def test_over_sockets_the_flat_side_is_read_signed_and_passes(kind: TransportKind) -> None:
    with world(kind=kind) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_OK, result.stdout + result.stderr  # the cap is judged (R13)
        assert PASS_LINE in result.stdout
        assert "BX-PROBE-23 [ANSWERED]" in result.stdout
        assert "ACCEPTED: the COIN-M host answered signed reads" in " ".join(result.stdout.split())
        sent = _coin_m_requests(w)
        assert [r.path for r in sent] == ["/dapi/v1/openOrders", "/dapi/v1/positionRisk"]
        for record in sent:
            assert record.method == "GET"
            assert record.signature_ok  # the fake verified the Ed25519 signature of the query
            assert record.timestamp_ok
            assert record.has_key_header
            assert [name for name, _ in record.query] == ["recvWindow", "timestamp", "signature"]
        assert not [
            r for r in w.exchange.requests if r.path.startswith("/dapi/") and r.host != COIN_M
        ]
        assert w.exchange.methods() == {"GET"}


@pytest.mark.parametrize("kind", KINDS)
def test_over_sockets_no_signature_and_no_key_id_reaches_the_output(kind: TransportKind) -> None:
    with world(kind=kind) as w:
        result = w.run(*STATUS)
        coin_m_signatures = [
            value for r in _coin_m_requests(w) for key, value in r.query if key == SIGNATURE_PARAM
        ]
        assert len(coin_m_signatures) == 2
        everything = result.stdout + result.stderr
        for signature in coin_m_signatures:
            assert signature not in everything
        assert w.api_key_id not in everything
        assert not leaked_fragments(everything, [w.api_key_id, *_signatures(w)])


def test_over_sockets_a_coin_m_position_fails_the_command_and_is_listed() -> None:
    bodies = {"/dapi/v1/positionRisk": [fakes.coin_m_position_row("BTCUSD_PERP", "4")]}
    with world(bodies=bodies) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert FAIL_LINE in result.stdout
        assert "positions: BTCUSD_PERP BOTH 4" in " ".join(result.stdout.split())


def test_over_sockets_a_hedge_mode_position_hides_in_no_row() -> None:
    rows = [
        fakes.coin_m_position_row("BTCUSD_PERP", "0", "BOTH"),
        fakes.coin_m_position_row("BTCUSD_PERP", "0", "LONG"),
        fakes.coin_m_position_row("BTCUSD_PERP", "-1", "SHORT"),
    ]
    with world(bodies={"/dapi/v1/positionRisk": rows}) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert "positions: BTCUSD_PERP SHORT -1" in " ".join(result.stdout.split())


def test_over_sockets_a_coin_m_working_order_fails_the_command() -> None:
    bodies = {"/dapi/v1/openOrders": [fakes.coin_m_order_row("ETHUSD_PERP", 77)]}
    with world(bodies=bodies) as w:
        result = w.run(*STATUS)
        assert result.code == EXIT_CHECK_FAILED
        assert "working orders: ETHUSD_PERP 1" in " ".join(result.stdout.split())


def test_over_sockets_empty_answers_of_both_calls_pass() -> None:
    bodies: dict[str, object] = {"/dapi/v1/openOrders": [], "/dapi/v1/positionRisk": []}
    with world(bodies=bodies) as w:
        result = w.run(*STATUS, "--max-leverage", "3")
        assert result.code == EXIT_OK, result.stdout
        assert "0 position rows, none with a quantity; no working order" in result.stdout


def test_over_sockets_a_malformed_answer_is_unknown_and_the_probe_says_the_key_was_accepted() -> (
    None
):
    with world(bodies={"/dapi/v1/positionRisk": [{"symbol": "BTCUSD_PERP"}]}) as w:
        result = w.run(*STATUS, "--max-leverage", "3")
        assert result.code == EXIT_UNVERIFIED
        assert unknown_check_ids(result.stdout) == {COIN_M_CHECK}
        flat = " ".join(result.stdout.split())
        assert "BX-PROBE-23 [ANSWERED]" in result.stdout
        assert "ACCEPTED at the HTTP level" in flat


def _refuse_coin_m(
    status: int, body: object
) -> Callable[[str, str], tuple[int, object, dict[str, str]] | None]:
    def responder(host: str, path: str) -> tuple[int, object, dict[str, str]] | None:
        if host == COIN_M and path.startswith("/dapi/"):
            return status, body, {}
        return None

    return responder


def test_over_sockets_a_host_that_refuses_the_key_is_unknown_with_the_probe_refused() -> None:
    refuse = _refuse_coin_m(401, {"code": -2015, "msg": "Invalid API-key, IP, or permissions."})
    with world(responder=refuse) as w:
        result = w.run(*STATUS, "--max-leverage", "3")
        flat = " ".join(result.stdout.split())
        assert result.code == EXIT_UNVERIFIED
        assert unknown_check_ids(result.stdout) == {COIN_M_CHECK}
        assert "BX-PROBE-23 [NOT_ACCEPTED]" in result.stdout
        assert "REFUSED (code -2015)" in flat
        assert ASKED in flat
        assert [r.path for r in _coin_m_requests(w)] == [
            "/dapi/v1/openOrders"
        ]  # the second is spared
        assert "[PASS]    BX-DC-13.api_trading_status" in result.stdout
        assert "BX-PROBE-14 [ANSWERED]" in result.stdout  # the futures host accepted the key
        assert w.api_key_id not in result.stdout + result.stderr


def test_over_sockets_a_403_of_the_coin_m_host_is_unknown_and_never_flat() -> None:
    with world(responder=_refuse_coin_m(403, {})) as w:
        result = w.run(*STATUS, "--max-leverage", "3")
        assert result.code == EXIT_UNVERIFIED
        assert UNKNOWN_LINE in result.stdout
        assert "BX-PROBE-23 [NOT_ACCEPTED]" in result.stdout
        assert "WAF limit" in " ".join(result.stdout.split())


def test_over_sockets_without_a_coin_m_host_configured_nothing_is_sent_there() -> None:
    with world(coin_m=False) as w:
        result = w.run(*STATUS, "--max-leverage", "3")
        assert result.code == EXIT_UNVERIFIED
        assert unknown_check_ids(result.stdout) == {COIN_M_CHECK}
        assert "local:coin_m_origin_not_configured" in result.stdout
        assert "BX-PROBE-23 [NOT_RUN]" in result.stdout
        assert _coin_m_requests(w) == []


def test_over_sockets_a_ping_never_asks_the_coin_m_host() -> None:
    with world() as w:
        result = w.run("exchange", "ping")
        assert COIN_M_CHECK not in result.stdout
        assert _coin_m_requests(w) == []
        assert not [p for p in w.exchange.paths(FUTURES) if p.startswith("/dapi/")]
