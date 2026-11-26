"""Actual active configured operands, without an effective policy or admission.

Every positive source comes from the original native factory. Private mutation
controls observe original copy execution; no replacement donates success.
"""

import asyncio
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from types import FrameType
from typing import Any, Literal

import pytest

import trader_domain.paper_config as paper_domain
from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.config.support import HUMAN, SYSTEM, row, valid_bootstrap
from tests.unit.ctl import test_paper_config_wiring as prior
from tests.unit.ctl.test_paper_guard_wiring import _on_return
from tests.unit.ctl.virtual_account_support import GenesisClock
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl import virtual_account as native
from trader.config import keys
from trader.risk import paper_config as custody
from trader.risk.paper_config import PaperConfigurationOwner
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.paper_config import (
    PAPER_RISK_KEYS,
    PaperConfigAvailability,
    PaperConfigCloseReason,
    PaperConfigUnavailableReason,
    PaperRiskSelection,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import (
    LIMIT_KEYS,
    METHOD_KEYS,
    LimitSetStatus,
    RiskLimitSet,
    RiskMethod,
)
from trader_domain.venues import InstrumentKey

type ProfileEvent = Literal["call", "return", "c_call", "c_return", "c_exception"]


def _runtime(
    *, book: RiskBook = RiskBook.PAPER, rows: tuple[Any, ...] = ()
) -> native.VirtualAccountRuntime:
    args, _transport = prior._args(book=book, rows=rows)
    return asyncio.run(native.build_virtual_account_runtime(**args))


def _historical_runtime() -> native.VirtualAccountRuntime:
    key = keys.RISK_MAX_OPEN_POSITIONS
    return _runtime(
        rows=(
            row(key, str(key.default.value), version=2, actor=HUMAN),
            row(key, "not-json-historical-value", actor=HUMAN),
        )
    )


def _private_selection(owner: PaperConfigurationOwner) -> PaperRiskSelection:
    root = owner._repository._capture_root()
    virtual = root.books[owner._book].virtual
    assert virtual is not None
    active = virtual.config
    assert type(active) is custody._ConfigActive
    return active.activation.payload.risk_selection


@contextmanager
def _no_new_source_calls() -> Iterator[None]:
    """Observe actual original functions, retaining their dispatch and results."""
    observed: list[str] = []
    codes = {
        native._NativePaperConfiguration.validate.__code__,
        native._NativePaperConfiguration.validate_guard.__code__,
        native._NativePaperConfiguration.finish.__code__,
        RiskLimitSet.__dict__["from_values"].__func__.__code__,
        RiskMethod.__dict__["from_values"].__func__.__code__,
        RiskLimitSet._one_entry_per_family.__code__,
        RiskLimitSet._no_contradiction.__code__,
        RiskMethod._lambda_of_the_half_life.__code__,
    }
    previous = sys.getprofile()

    def observe(frame: FrameType, event: ProfileEvent, argument: Any) -> None:
        if event == "call" and frame.f_code in codes:
            observed.append(frame.f_code.co_name)
        if previous is not None:
            previous(frame, event, argument)

    sys.setprofile(observe)
    try:
        with prior._no_new_loader_or_clock_reads():
            yield
    finally:
        sys.setprofile(previous)
        assert observed == []


def _assert_detached(copy: PaperRiskSelection, original: PaperRiskSelection) -> None:
    assert copy == original
    assert copy is not original
    assert copy.configured_limits is not original.configured_limits
    assert vars(copy.configured_limits) is not vars(original.configured_limits)
    assert copy.method is not original.method
    assert vars(copy.method) is not vars(original.method)
    assert copy.controls is not original.controls
    assert copy.origins is not original.origins
    for copied, owned in zip(
        copy.configured_limits.families, original.configured_limits.families, strict=True
    ):
        assert copied == owned
        assert copied is not owned
        assert vars(copied) is not vars(owned)
    for copied_origin, owned_origin in zip(copy.origins, original.origins, strict=True):
        assert copied_origin == owned_origin
        assert copied_origin is not owned_origin
        for copied_row, owned_row in zip(copied_origin.history, owned_origin.history, strict=True):
            assert copied_row == owned_row
            assert copied_row is not owned_row


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_original_native_active_selection_is_detached_without_new_source_reads(
    book: RiskBook,
) -> None:
    runtime = _runtime(book=book)
    owner = prior._configuration(runtime)
    repository = runtime.clock_bundle.repository
    original = _private_selection(owner)
    load = owner._load
    assert load is not None
    producer = load.producer
    assert type(producer) is native._NativePaperConfiguration
    assert producer.alive is False
    assert producer.stage == "ENDED"
    root, snapshot = repository._capture_root(), repository.read(book)
    historical = owner.capture()
    with _no_new_source_calls():
        selected = owner.risk_selection()
    assert selected is not None
    _assert_detached(selected, original)
    assert selected.book is book
    assert selected.source_kind == "PAPER_CONFIGURED_MODEL"
    assert selected.configured_limits.status is LimitSetStatus.REGISTRY_DEFAULT
    assert selected.configured_limits.to_values() == {
        name: producer.settings.values[name] for name in LIMIT_KEYS
    }
    assert {key: getattr(selected.method, name) for key, name in METHOD_KEYS.items()} == {
        key: producer.settings.values[key] for key in METHOD_KEYS
    }
    assert type(selected.method.ewma_lambda) is float
    assert selected.method.ewma_lambda == original.method.ewma_lambda
    assert selected.method.stats_timeframe is Timeframe.H1
    assert selected.method.verdict_max_age_ms == 3000
    assert tuple(origin.key for origin in selected.origins) == PAPER_RISK_KEYS
    assert all(origin.source == "REGISTRY_DEFAULT" for origin in selected.origins)
    assert all(origin.selected_version == 0 for origin in selected.origins)
    assert all(origin.history == () for origin in selected.origins)
    assert selected.controls.facts_max_age_ns == 10_000 * NS_PER_MS
    assert selected.controls.authority_margin_ns == 2000 * NS_PER_MS
    assert selected.controls.fence_margin.as_tuple() == Decimal("0.02").as_tuple()
    assert selected.controls.depth_snapshot_max_age_ns == 5000 * NS_PER_MS
    assert selected.controls.instrument_max_age_ns == 3_600_000 * NS_PER_MS
    assert selected.controls.account_max_age_ns == 10_000 * NS_PER_MS
    assert selected.controls.execution_verdict_max_age_ns == 30_000 * NS_PER_MS
    assert selected.controls.intent_ttl_ns == 60 * NS_PER_S
    assert repository._capture_root() is root
    assert repository.read(book) == snapshot
    assert owner.capture() == historical


def test_real_selected_history_and_eight_controls_keep_original_units_and_method_provenance() -> (
    None
):
    key = keys.RISK_MAX_OPEN_POSITIONS
    rows = (
        row(key, str(key.default.value), version=2, actor=HUMAN),
        row(key, "not-json-historical-value", actor=HUMAN),
        row(keys.RISK_GUARD_FACTS_MAX_AGE_MS, "4001", actor=HUMAN),
        row(keys.RISK_GUARD_AUTHORITY_MARGIN_MS, "0", actor=HUMAN),
        row(keys.RISK_GUARD_FENCE_MARGIN, '"0.030"', actor=HUMAN),
        row(keys.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS, "5002", actor=SYSTEM),
        row(keys.DATA_MAX_AGE_INSTRUMENT_SPEC_MS, "3600003", actor=SYSTEM),
        row(keys.RECON_ACCOUNT_MAX_AGE_MS, "10004", actor=SYSTEM),
        row(keys.EXEC_RISK_MAX_VERDICT_AGE_MS, "5005", actor=SYSTEM),
        row(keys.EXEC_INTENT_TTL_S, "61", actor=SYSTEM),
    )
    runtime = _runtime(rows=rows)
    owner = prior._configuration(runtime)
    original = _private_selection(owner)
    root = runtime.clock_bundle.repository._capture_root()
    with _no_new_source_calls():
        selected = owner.risk_selection()
    assert selected is not None
    _assert_detached(selected, original)
    assert selected.configured_limits.status is LimitSetStatus.USER_SET
    assert selected.configured_limits.max_open_positions == key.default.value
    origin = next(item for item in selected.origins if item.key == key.name)
    assert origin.selected_version == 2
    assert origin.selected_history_index == 0
    assert tuple(item.version for item in origin.history) == (2, 1)
    assert tuple(item.value_json for item in origin.history) == (
        str(key.default.value),
        "not-json-historical-value",
    )
    assert selected.controls.facts_max_age_ns == 4001 * NS_PER_MS
    assert selected.controls.authority_margin_ns == 0
    assert selected.controls.fence_margin.as_tuple() == Decimal("0.030").as_tuple()
    assert selected.controls.depth_snapshot_max_age_ns == 5002 * NS_PER_MS
    assert selected.controls.instrument_max_age_ns == 3_600_003 * NS_PER_MS
    assert selected.controls.account_max_age_ns == 10_004 * NS_PER_MS
    assert selected.controls.execution_verdict_max_age_ns == 5005 * NS_PER_MS
    assert selected.controls.intent_ttl_ns == 61 * NS_PER_S
    # Method constants are class C; genuine user rows changed only limits and controls.
    assert selected.method == original.method
    assert selected.method.verdict_max_age_ms == 3000
    assert all(
        item.source == "REGISTRY_DEFAULT" for item in selected.origins if item.key in METHOD_KEYS
    )
    assert runtime.clock_bundle.repository._capture_root() is root


def test_mutating_the_returned_graph_cannot_change_actual_configured_source() -> None:
    runtime = _runtime()
    owner = prior._configuration(runtime)
    original = _private_selection(owner)
    root = runtime.clock_bundle.repository._capture_root()
    selected = owner.risk_selection()
    assert selected is not None
    _assert_detached(selected, original)
    selected.configured_limits.__dict__["max_open_positions"] += 1
    selected.method.__dict__["kelly_recent_trades"] += 1
    object.__setattr__(selected.controls, "facts_max_age_ns", 1)
    object.__setattr__(selected.origins[0], "registry_source", "outward copy changed")
    with _no_new_source_calls():
        again = owner.risk_selection()
    assert again is not None
    _assert_detached(again, original)
    assert runtime.clock_bundle.repository._capture_root() is root


def test_sticky_close_refuses_active_read_but_keeps_original_historical_capture() -> None:
    runtime = _runtime()
    owner = prior._configuration(runtime)
    assert owner.risk_selection() is not None
    historical = owner.capture().activation
    assert historical is not None
    closed = owner.close(PaperConfigCloseReason.SOURCE_CHANGED)
    assert closed.availability is PaperConfigAvailability.CLOSED
    root = runtime.clock_bundle.repository._capture_root()
    with _no_new_source_calls():
        assert owner.risk_selection() is None
        assert owner.risk_selection() is None
    assert owner.capture().activation == historical
    assert runtime.clock_bundle.repository._capture_root() is root


def test_genuine_native_source_that_never_activated_returns_none_without_new_reads() -> None:
    """Reuse the original unsupported-clock path; no synthetic clock grants source custody."""
    clock = GenesisClock()
    transport = ScriptedTransport(clock)
    transport.respond_time()
    runtime = asyncio.run(
        native.build_virtual_account_runtime(
            bootstrap=valid_bootstrap(),
            rows=(),
            transport=transport,
            clock=clock,
            budgets=default_budgets(
                BinanceReadSettings(futures_origin="https://genesis.example.invalid"), clock
            ),
            book=RiskBook.PAPER,
        )
    )
    assert runtime.account.capture() == runtime.genesis
    owner = prior._configuration(runtime)
    historical = owner.capture()
    assert historical.availability is PaperConfigAvailability.UNAVAILABLE
    assert historical.unavailable_reason is PaperConfigUnavailableReason.UNSUPPORTED_CLOCK
    assert historical.activation is None
    root = runtime.clock_bundle.repository._capture_root()
    trace = tuple(clock.trace)
    clock.forbid = True
    try:
        with _no_new_source_calls():
            assert owner.risk_selection() is None
    finally:
        clock.forbid = False
    assert tuple(clock.trace) == trace
    assert owner.capture() == historical
    assert runtime.clock_bundle.repository._capture_root() is root


def test_valid_configured_risk_facts_do_not_depend_on_numeric_fee_rate_representability() -> None:
    runtime = _runtime(rows=(row(keys.PAPER_FEE_MAKER_RATE, '"1"'),))
    owner = prior._configuration(runtime)
    active = owner.capture()
    assert active.availability is PaperConfigAvailability.ACTIVE
    assert active.activation is not None
    assert active.activation.payload.selection.maker_rate == Decimal(1)
    original = _private_selection(owner)
    root = runtime.clock_bundle.repository._capture_root()
    with _no_new_source_calls():
        assert owner.fee_rates(InstrumentKey(ContractVenue.USD_M, "BTCUSDT")) is None
        selected = owner.risk_selection()
    assert selected is not None
    _assert_detached(selected, original)
    assert runtime.clock_bundle.repository._capture_root() is root


@pytest.mark.parametrize("winner", ["sticky-close", "clock-invalidation", "financial-audit"])
def test_actual_root_winner_during_original_copy_is_retained_without_read_publication(
    winner: str,
) -> None:
    runtime = _runtime()
    owner = prior._configuration(runtime)
    repository = runtime.clock_bundle.repository
    original = _private_selection(owner)
    assert owner.risk_selection() == original
    historical = owner.capture().activation
    assert historical is not None
    before = repository._capture_root()
    winners: list[Any] = []

    def publish(frame: FrameType, result: Any) -> None:
        if frame.f_locals["original"] is not original:
            return
        assert isinstance(result, PaperRiskSelection)
        assert winners == []
        if winner == "sticky-close":
            owner.close(PaperConfigCloseReason.RETIRED)
        elif winner == "clock-invalidation":
            repository.clock_source().invalidate()
        else:
            # Existing actual minimal reducing audit is only the root-race winner;
            # it supplies no native held account or favorable configured operand.
            prior._publish_actual_reducing_audit(repository)
        winners.append(repository._capture_root())

    with _on_return(paper_domain._copy_retained_paper_risk_selection, publish):
        selected = owner.risk_selection()
    if winner == "sticky-close":
        assert selected is None
    else:
        assert selected is not None
        _assert_detached(selected, original)
    assert len(winners) == 1
    assert winners[0] is not before
    assert repository._capture_root() is winners[0]
    with _no_new_source_calls():
        fresh = owner.risk_selection()
    if winner == "sticky-close":
        assert fresh is None
    else:
        assert fresh is not None
        _assert_detached(fresh, original)
    assert owner.capture().activation == historical
    assert repository._capture_root() is winners[0]
