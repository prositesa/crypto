"""How a preflight run reads: only reads, one pass, stopping where going on repeats a refusal.

The adapter is the synthetic ``ScenarioAdapter`` of ``support`` (it logs every method entered), the
outcomes are built with the project's own classifier from realistic statuses and codes.
"""

import asyncio

import pytest

from tests.unit.ctl.support import ScenarioAdapter, new_clock, ok_offset, sqlite_record
from tests.unit.exchange_core.support import make_algo, make_order, make_position
from trader.adapters.base.interface import COIN_M_METHODS, READ_METHODS
from trader.admin.ctl.exit_codes import EXIT_OK, EXIT_UNVERIFIED, exit_code_for
from trader.sys.preflight import StatusOptions, run_exchange_status, run_public_probe
from trader.sys.preflight.facts import REFUSAL_HINTS, ExchangeFacts, PublicFacts, ReadFailure
from trader.sys.preflight.gather import (
    MAX_CONSECUTIVE_FAILURES,
    gather_exchange_facts,
    gather_public_facts,
    margin_scope,
    symbols_in_use,
)
from trader.sys.preflight.model import CheckStatus
from trader_domain.clock import ClockOffsetState, OffsetReason
from trader_domain.exchange_models import WorkingOrders
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import ExchangeReadError, OutcomeClass, classify_read_outcome

FULL_ORDER = [
    "connect",
    "server_time_offset",
    "account_config",
    "balances",
    "account_snapshot",
    "positions",
    "open_orders",
    "symbol_config",
    "api_trading_status",
    "api_permissions",
    "server_time_ms",
    "exchange_info",
    "book_tickers",
    "coin_m_holdings",  # last: the COIN-M host refusing the key halts nothing that follows
]
NAMED = StatusOptions(symbols=("BTCUSDT", "ETHUSDT"))
CANARY = "CANARY-7f3a9c1e5b2d4086"
READS_AFTER_THE_FIRST_SIGNED_ONE = (
    "balances",
    "account_snapshot",
    "positions",
    "open_orders",
    "symbol_config",
    "api_trading_status",
    "api_permissions",
    "server_time",
    "exchange_info",
    "book_tickers",
    "coin_m_holdings",
)
AUTH_OR_CLOCK_CODES = (-1002, -1021, -1022, -2014, -2015, -5028)
"""binance.md 7.2, typed again here (not read from the module under test)."""
RATE_LIMITED_CODES = (-1003, -1015)


def _error(operation: str, **classify: object) -> ExchangeReadError:
    return ExchangeReadError(operation, classify_read_outcome(**classify))  # type: ignore[arg-type]


def _auth(operation: str) -> ExchangeReadError:
    return _error(operation, http_status=401, exchange_code=-2015)


def _transport(operation: str) -> ExchangeReadError:
    return _error(operation, fault_phase="READ")


def _gather(adapter: ScenarioAdapter, options: StatusOptions = NAMED) -> ExchangeFacts:
    return asyncio.run(gather_exchange_facts(adapter, options))


def _failure(facts: ExchangeFacts, operation: str) -> ReadFailure:
    found = facts.failure(operation)
    assert found is not None, operation
    return found


# --- a clean pass --------------------------------------------------------------------------------


def test_a_clean_run_reads_each_fact_once_in_the_documented_order() -> None:
    adapter = ScenarioAdapter(new_clock())
    facts = _gather(adapter)
    assert adapter.calls == FULL_ORDER
    assert dict(facts.failures) == {}
    assert facts.offset is not None
    assert facts.working_orders is not None
    assert facts.margin_scope == ("BTCUSDT", "ETHUSDT")


def test_only_methods_of_the_read_protocol_are_ever_entered() -> None:
    adapter = ScenarioAdapter(new_clock())
    _gather(adapter)
    asyncio.run(gather_public_facts(adapter))
    assert set(adapter.calls) <= set(READ_METHODS) | set(COIN_M_METHODS)


def test_the_failure_mapping_of_the_facts_cannot_be_changed_afterwards() -> None:
    facts = _gather(ScenarioAdapter(new_clock()))
    with pytest.raises(TypeError):
        facts.failures["x"] = None  # type: ignore[index]


# --- which symbols are in scope ------------------------------------------------------------------


def test_without_a_symbol_in_scope_symbol_config_is_not_read() -> None:
    adapter = ScenarioAdapter(new_clock())
    facts = _gather(adapter, StatusOptions())
    assert "symbol_config" not in adapter.calls
    assert facts.margin_scope == ()
    failure = facts.failure("symbol_config")
    assert failure is not None
    assert failure.attempted is False
    assert "no symbol in scope" in failure.summary


def test_a_symbol_that_has_only_a_conditional_order_is_in_scope_and_margin_checked() -> None:
    """BX-DC-06: the algo store is a working-order store like the normal one."""
    adapter = ScenarioAdapter(new_clock())
    adapter.algo_orders = (make_algo(symbol="SOLUSDT"),)
    facts = _gather(adapter, StatusOptions())
    assert facts.margin_scope == ("SOLUSDT",)
    assert "symbol_config" in adapter.calls
    working = WorkingOrders(normal=(), algo=(make_algo(symbol="XRPUSDT"),), as_of_utc_ns=1)
    assert symbols_in_use(None, working) == ("XRPUSDT",)
    assert margin_scope(StatusOptions(), (), working) == ("XRPUSDT",)


def test_the_symbols_in_use_are_the_scope_when_none_is_named() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.position_rows = (make_position(symbol="SOLUSDT"),)
    adapter.normal_orders = (make_order(symbol="BTCUSDT"),)
    facts = _gather(adapter, StatusOptions())
    assert facts.margin_scope == ("BTCUSDT", "SOLUSDT")
    assert "symbol_config" in adapter.calls


def test_named_symbols_win_over_the_symbols_in_use() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.position_rows = (make_position(symbol="SOLUSDT"),)
    facts = _gather(adapter, StatusOptions(symbols=("ETHUSDT", "BTCUSDT")))
    assert facts.margin_scope == ("BTCUSDT", "ETHUSDT")


def test_a_flat_position_row_does_not_put_its_symbol_in_scope() -> None:
    flat = make_position(symbol="SOLUSDT", position_amount="0")
    assert symbols_in_use((flat,), None) == ()
    assert symbols_in_use(None, None) == ()
    working = WorkingOrders(normal=(make_order(symbol="BNBUSDT"),), algo=(), as_of_utc_ns=1)
    assert symbols_in_use((flat,), working) == ("BNBUSDT",)
    assert margin_scope(StatusOptions(), (flat,), working) == ("BNBUSDT",)


# --- stopping where going on would only repeat a refusal -----------------------------------------


def test_a_refused_signature_stops_every_later_read() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["account_config"] = _auth("account_config")
    facts = _gather(adapter)
    assert adapter.calls == ["connect", "server_time_offset", "account_config"]
    refused = facts.failure("account_config")
    assert refused is not None
    assert refused.outcome is not None
    assert refused.outcome.exchange_code == -2015
    for operation in ("balances", "positions", "open_orders", "api_permissions"):
        later = facts.failure(operation)
        assert later is not None
        assert later.attempted is False
        assert "stopped after account_config" in later.summary
    assert facts.account_config is None
    assert facts.working_orders is None


def _assert_stopped_at_the_first_signed_read(
    adapter: ScenarioAdapter, facts: ExchangeFacts
) -> None:
    assert adapter.calls == ["connect", "server_time_offset", "account_config"]
    for operation in READS_AFTER_THE_FIRST_SIGNED_ONE:
        later = _failure(facts, operation)
        assert later.attempted is False
        assert later.summary.startswith("not attempted: stopped after account_config")


def test_a_refused_clock_without_a_hint_text_still_stops_the_run_by_its_class() -> None:
    """-5028 is AUTH_OR_CLOCK in binance.md 7.2 but has no REFUSAL_HINTS entry: the CLASS alone
    must stop the run, otherwise the remaining signed reads are tried with a refused clock."""
    error = _error("account_config", http_status=400, exchange_code=-5028)
    assert error.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
    assert error.outcome.exchange_code not in REFUSAL_HINTS
    assert error.outcome.stop_all_requests is False
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["account_config"] = error
    facts = _gather(adapter)
    _assert_stopped_at_the_first_signed_read(adapter, facts)
    assert facts.account_config is None
    assert facts.working_orders is None


@pytest.mark.parametrize("code", AUTH_OR_CLOCK_CODES)
def test_every_auth_or_clock_code_of_the_table_stops_the_run(code: int) -> None:
    error = _error("account_config", http_status=400, exchange_code=code)
    assert error.outcome.outcome_class is OutcomeClass.AUTH_OR_CLOCK
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["account_config"] = error
    _assert_stopped_at_the_first_signed_read(adapter, _gather(adapter))


@pytest.mark.parametrize("code", RATE_LIMITED_CODES)
def test_a_rate_limit_code_without_a_hint_text_stops_the_run_by_its_class(code: int) -> None:
    error = _error("account_config", http_status=400, exchange_code=code)
    assert error.outcome.outcome_class is OutcomeClass.RATE_LIMITED
    assert error.outcome.exchange_code not in REFUSAL_HINTS
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["account_config"] = error
    _assert_stopped_at_the_first_signed_read(adapter, _gather(adapter))


def test_an_ip_ban_stops_every_later_read() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["balances"] = _error("balances", http_status=418)
    facts = _gather(adapter)
    assert adapter.calls[-1] == "balances"
    assert _failure(facts, "positions").attempted is False


def test_a_rate_limit_answer_stops_every_later_read() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["positions"] = _error("positions", http_status=429)
    _gather(adapter)
    assert adapter.calls[-1] == "positions"


def test_consecutive_transport_failures_end_the_run_as_unreachable() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["balances"] = _transport("balances")
    adapter.errors["account_snapshot"] = _transport("account_snapshot")
    facts = _gather(adapter)
    assert MAX_CONSECUTIVE_FAILURES == 2
    assert adapter.calls[-1] == "account_snapshot"
    rest = facts.failure("positions")
    assert rest is not None
    assert "looks unreachable" in rest.summary


def test_one_transport_failure_between_good_reads_does_not_stop_the_run() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["balances"] = _transport("balances")
    facts = _gather(adapter)
    assert adapter.calls == FULL_ORDER
    assert facts.balances is None
    assert facts.failure("balances") is not None
    assert facts.account is not None


def test_a_rejected_read_neither_halts_nor_counts_as_unreachable() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["balances"] = _transport("balances")
    adapter.errors["account_snapshot"] = _error(
        "account_snapshot", http_status=400, exchange_code=-1102
    )
    facts = _gather(adapter)
    assert adapter.calls == FULL_ORDER
    assert facts.positions is not None


def test_a_failed_connect_attempts_no_read_at_all() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["connect"] = _transport("connect")
    facts = _gather(adapter)
    assert adapter.calls == ["connect"]
    assert facts.offset is None
    assert facts.failure("connect") is not None
    for operation in ("server_time_offset", "account_config", "open_orders", "api_permissions"):
        failure = facts.failure(operation)
        assert failure is not None
        assert failure.attempted is False
        assert "could not connect" in failure.summary


def test_no_usable_offset_means_no_signed_read_is_attempted() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.offset_override = ok_offset(
        state=ClockOffsetState.NO_TRADE,
        reasons=(OffsetReason.NO_SAMPLE,),
        offset_ns=None,
        uncertainty_ns=None,
        rtt_ns=None,
        sample_age_ns=None,
        samples_usable=0,
        samples_held=0,
    )
    facts = _gather(adapter)
    assert adapter.calls == ["connect", "server_time_offset"]
    assert facts.offset is not None
    assert "no usable clock offset" in _failure(facts, "balances").summary


def test_an_offset_that_cannot_be_measured_stops_the_signed_reads() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["server_time_offset"] = _transport("server_time_offset")
    facts = _gather(adapter)
    assert adapter.calls == ["connect", "server_time_offset"]
    assert facts.offset is None
    assert "could not be measured" in _failure(facts, "account_config").summary


# --- nothing from a failure's text is kept -------------------------------------------------------


def test_an_unexpected_exception_is_kept_by_type_name_only() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["positions"] = ValueError(f"bad body {CANARY}")
    facts = _gather(adapter)
    failure = facts.failure("positions")
    assert failure is not None
    assert "ValueError" in failure.summary
    assert CANARY not in failure.summary
    assert facts.positions is None
    assert adapter.calls == FULL_ORDER


def test_a_classified_failure_shows_class_rule_status_and_code_and_nothing_else() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["account_config"] = _auth("account_config")
    summary = _failure(_gather(adapter), "account_config").summary
    assert summary == "AUTH_OR_CLOCK (code:-2015), HTTP 401, code -2015"


# --- the keyless gather --------------------------------------------------------------------------


def test_the_public_gather_reads_time_offset_info_and_the_live_book_only() -> None:
    adapter = ScenarioAdapter(new_clock())
    facts = asyncio.run(gather_public_facts(adapter))
    assert adapter.calls == [
        "connect",
        "server_time_ms",
        "server_time_offset",
        "exchange_info",
        "book_tickers",
    ]
    assert facts.server_time_ms is not None
    assert facts.exchange_info is not None
    assert facts.book_tickers is not None
    assert dict(facts.failures) == {}


def test_a_failed_live_book_is_recorded_and_the_listing_is_still_kept() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["book_tickers"] = _transport("book_tickers")
    facts = asyncio.run(gather_public_facts(adapter))
    assert facts.book_tickers is None
    assert facts.exchange_info is not None
    assert _failure_of(facts, "book_tickers").attempted


def _failure_of(facts: PublicFacts, operation: str) -> ReadFailure:
    found = facts.failure(operation)
    assert found is not None, operation
    return found


def test_the_status_gather_reads_the_listing_cross_check_after_the_signed_reads() -> None:
    adapter = ScenarioAdapter(new_clock())
    facts = _gather(adapter)
    assert adapter.calls[-4:-1] == ["server_time_ms", "exchange_info", "book_tickers"]
    assert adapter.calls[-1] == "coin_m_holdings"
    assert facts.server_time_ms is not None
    assert facts.exchange_info is not None
    assert facts.book_tickers is not None


def test_a_failed_live_book_in_the_status_run_is_recorded_not_raised() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["book_tickers"] = _transport("book_tickers")
    facts = _gather(adapter)
    assert facts.book_tickers is None
    assert facts.exchange_info is not None
    assert _failure(facts, "book_tickers").attempted


def test_a_halted_run_leaves_the_listing_reads_not_attempted_and_unknown() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["server_time_offset"] = _transport("server_time_offset")
    facts = _gather(adapter)
    for operation in ("server_time", "exchange_info", "book_tickers"):
        assert _failure(facts, operation).attempted is False
    assert facts.book_tickers is None


def test_a_public_failure_is_recorded_and_the_other_reads_go_on() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["exchange_info"] = _transport("exchange_info")
    facts = asyncio.run(gather_public_facts(adapter))
    assert facts.exchange_info is None
    assert facts.failure("exchange_info") is not None
    assert facts.server_time_ms is not None


# --- the runners ---------------------------------------------------------------------------------


def test_a_clean_status_run_fails_nothing_cannot_pass_and_closes_the_adapter() -> None:
    adapter = ScenarioAdapter(new_clock())
    run = asyncio.run(
        run_exchange_status(
            adapter, adapter.clock, NAMED, sqlite_record, ExchangeKeyModel.SEPARATE_READ_TRADE
        )
    )
    assert not run.report.failed
    assert not run.report.passed  # the leverage cap is UNKNOWN: nobody named one (F2)
    assert exit_code_for(run.report) == EXIT_UNVERIFIED
    assert adapter.calls[0] == "connect"
    assert adapter.calls[-1] == "close"
    assert adapter.calls.count("close") == 1


def test_the_adapter_is_closed_even_when_the_run_is_interrupted() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["balances"] = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        asyncio.run(
            run_exchange_status(
                adapter, adapter.clock, NAMED, sqlite_record, ExchangeKeyModel.SEPARATE_READ_TRADE
            )
        )
    assert adapter.calls[-1] == "close"


def test_a_failing_close_does_not_replace_the_report() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["close"] = RuntimeError(CANARY)
    run = asyncio.run(
        run_exchange_status(
            adapter, adapter.clock, NAMED, sqlite_record, ExchangeKeyModel.SEPARATE_READ_TRADE
        )
    )
    assert run.report.checks
    assert not run.report.failed
    assert CANARY not in repr(run)


def test_a_grade_that_cannot_be_computed_is_unknown_and_shows_the_type_only() -> None:
    adapter = ScenarioAdapter(new_clock())

    def broken() -> object:
        raise OSError(CANARY)

    run = asyncio.run(
        run_exchange_status(
            adapter,
            adapter.clock,
            NAMED,
            broken,  # type: ignore[arg-type]
            ExchangeKeyModel.SEPARATE_READ_TRADE,
        )
    )
    check = next(c for c in run.report.checks if c.check_id == "DP-HC01")
    assert check.status is CheckStatus.UNKNOWN
    assert "OSError" in check.detail
    assert CANARY not in check.detail
    assert exit_code_for(run.report) != EXIT_OK


def test_the_public_runner_closes_the_adapter_and_passes_on_a_good_exchange() -> None:
    adapter = ScenarioAdapter(new_clock())
    run = asyncio.run(run_public_probe(adapter, adapter.clock))
    assert adapter.calls[-1] == "close"
    assert run.report.passed


@pytest.mark.parametrize("code", [-1022, -2014, -4056, -4057])
def test_a_key_or_signature_code_stops_the_run_whatever_class_it_has(code: int) -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.errors["account_config"] = _error(
        "account_config", http_status=400 if code <= -4000 else 401, exchange_code=code
    )
    facts = _gather(adapter)
    assert adapter.calls == ["connect", "server_time_offset", "account_config"]
    assert _failure(facts, "balances").attempted is False
