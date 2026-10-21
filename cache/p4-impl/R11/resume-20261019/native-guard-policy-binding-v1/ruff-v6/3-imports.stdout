"""Known native configured operands bind finite positive memory publications.

Market/guard/series data below remain explicit synthetic financial fixtures.
Successful binding does not certify a native whole policy, ENTRY or execution.
"""

from dataclasses import replace
from decimal import Decimal
from types import FrameType
from typing import Any

import pytest

from tests.unit.config.support import HUMAN, SYSTEM, row
from tests.unit.ctl import test_native_risk_config_source as native_risk
from tests.unit.ctl import test_paper_config_wiring as prior
from tests.unit.ctl.test_paper_fee_wiring import _original_fee_check_body
from tests.unit.ctl.test_paper_guard_wiring import _on_return
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.gate_support import retimed_entry_case
from tests.unit.risk.stats_support import completeness_of, synthetic_bars
from tests.unit.risk.support import make_method
from tests.unit.risk.test_memory_store import _case, _unit
from trader.admin.ctl.virtual_account import VirtualAccountRuntime
from trader.config import keys
from trader.risk import paper_config as configured_source
from trader.risk.memory_store import Committed, InvalidCommit, Stale
from trader.risk.paper_config import PaperConfigurationOwner, _same_context_risk_value
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS
from trader_domain.paper_config import PaperConfigCloseReason
from trader_domain.risk_evaluate import DerivedInputs, derive_inputs
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_limits import LimitSetStatus, RiskLimitSet, RiskMethod
from trader_domain.risk_stats import BarClock, CoinSeries
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

D = Decimal
HOUR_COUNT = 2160
DAY_COUNT = 400
DECISION_COUNT = 40
PATTERN = (0, 1, -1, 2)


def _derive(case: FamilyCase, method: RiskMethod) -> DerivedInputs:
    """Derive again from declared raw bars using the actual selected method."""
    spec = case[1].instruments[0]
    assert spec.underlying_type is not None
    clock = BarClock(exchange_now_ms=case[1].now_utc_ns // NS_PER_MS, uncertainty_ms=0)
    last_hour, last_day = clock.last_closed(Timeframe.H1), clock.last_closed(Timeframe.D1)
    assert last_hour is not None
    assert last_day is not None
    hourly = synthetic_bars(
        spec.symbol,
        Timeframe.H1,
        tuple(D(100) + D(".05") * PATTERN[i % len(PATTERN)] for i in range(HOUR_COUNT)),
        last_open_ms=last_hour,
    )
    daily = synthetic_bars(
        spec.symbol,
        Timeframe.D1,
        tuple(D(100) + D(".05") * PATTERN[i % len(PATTERN)] for i in range(DAY_COUNT)),
        last_open_ms=last_day,
    )
    decision = tuple(
        replace(bar, high=bar.close + D(".1"), low=bar.close - D(".1"))
        for bar in synthetic_bars(
            spec.symbol,
            Timeframe.H1,
            (D(100),) * DECISION_COUNT,
            last_open_ms=last_hour,
        )
    )
    series = CoinSeries(
        coin=spec.base_asset,
        key=spec.key,
        family=spec.family,
        underlying=spec.underlying_type,
        bars_1h=hourly,
        bars_1d=daily,
        completeness_1h=completeness_of(hourly),
    )
    return derive_inputs(
        (series,),
        decision_bars={spec.key: decision},
        timeframe=Timeframe.H1,
        clock=clock,
        method=method,
        instrument_references={spec.key: spec.key},
    )


def _with_method(case: FamilyCase, method: RiskMethod) -> FamilyCase:
    derived = _derive(case, method)
    policy = replace(
        case[5],
        method=method,
        funding_intervals=method.funding_intervals,
        book_terms=replace(case[5].book_terms, stress_moves=derived.stress_moves),
    )
    assert derived.cvar_model.method is method
    return *case[:4], derived, policy


def _bound_case(runtime: VirtualAccountRuntime) -> FamilyCase:
    """Original account/fees/state/config, independently derived synthetic bars."""
    owner, repository = runtime.configuration, runtime.clock_bundle.repository
    assert owner is not None
    activation, selected = owner.capture().activation, owner.risk_selection()
    assert activation is not None
    assert selected is not None
    book = runtime.genesis.book
    account = runtime.account.account(book, VenueId.BINANCE)
    snapshot = repository.read(book)
    assert account is not None
    assert snapshot is not None
    original_t = activation.final_time.activation_utc_ns
    guard_owner = runtime.guard
    assert guard_owner is not None
    guard_activation = guard_owner.capture().activation
    assert guard_activation is not None
    assert guard_activation.payload.origin.book is book
    guard_t = 0 if guard_activation is None else guard_activation.payload.facts.as_of_ns
    now = -(-max(account.as_of_utc_ns, original_t, guard_t) // NS_PER_MS) * NS_PER_MS
    case = retimed_entry_case(_case(), now_utc_ns=now)
    state = next(s for s in snapshot.states if s.scope == case[3].scope)
    fees = tuple(owner.fee_rates(row.key) for row in case[1].fees)
    assert all(fee is not None for fee in fees)
    # A new declared synthetic request uses the actual factory's book. No persisted
    # PAPER state, account, guard hash or timestamp is relabelled as SIMULATION.
    intent = TradeIntent.model_validate({**case[0].model_dump(mode="json"), "book": book.value})
    inputs = case[1].model_copy(update={"book": book, "accounts": (account,), "fees": fees})
    controls = selected.controls
    gate_policy = case[5].gate_policy
    assert gate_policy is not None
    policy = replace(
        case[5],
        book_terms=replace(case[5].book_terms, max_account_age_ns=controls.account_max_age_ns),
        intent_ttl_ns=controls.intent_ttl_ns,
        verdict_max_age_ns=controls.execution_verdict_max_age_ns,
        max_guard_age_ns=controls.facts_max_age_ns,
        authority_margin_ns=controls.authority_margin_ns,
        fence_margin=controls.fence_margin,
        paper_fee_selection=activation.payload.selection,
        paper_fee_effective_at_utc_ns=original_t,
        gate_policy=replace(
            gate_policy,
            fee_max_age_ns=None,
            instrument_max_age_ns=controls.instrument_max_age_ns,
            depth_snapshot_max_age_ns=controls.depth_snapshot_max_age_ns,
        ),
    )
    if guard_activation is not None:
        payload = guard_activation.payload
        policy = replace(
            policy,
            ceiling=payload.profile.ceilings,
            guard=payload.facts,
            guard_origin=payload.origin,
        )
    original: FamilyCase = intent, inputs, selected.configured_limits, state, case[4], policy
    return _with_method(original, selected.method)


@pytest.mark.parametrize("configured", [False, True])
def test_real_default_and_changed_selected_controls_publish_with_exact_economics(
    configured: bool,
) -> None:
    default_count = keys.RISK_MAX_OPEN_POSITIONS.default.value
    assert default_count is not None
    rows = (
        ()
        if not configured
        else (
            row(
                keys.RISK_MAX_OPEN_POSITIONS,
                str(default_count + 1),
                actor=HUMAN,
            ),
            row(keys.RISK_GUARD_FACTS_MAX_AGE_MS, "4001", actor=HUMAN),
            row(keys.RISK_GUARD_AUTHORITY_MARGIN_MS, "0", actor=HUMAN),
            row(keys.RISK_GUARD_FENCE_MARGIN, '"0.030"', actor=HUMAN),
            row(keys.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS, "5002", actor=SYSTEM),
            row(keys.DATA_MAX_AGE_INSTRUMENT_SPEC_MS, "3600003", actor=SYSTEM),
            row(keys.RECON_ACCOUNT_MAX_AGE_MS, "10004", actor=SYSTEM),
            row(keys.EXEC_RISK_MAX_VERDICT_AGE_MS, "5005", actor=SYSTEM),
            row(keys.EXEC_INTENT_TTL_S, "61", actor=SYSTEM),
        )
    )
    runtime = native_risk._runtime(rows=rows)
    repository = runtime.clock_bundle.repository
    case = _bound_case(runtime)
    unit = _unit(repository, case)
    assert verify_approval(*case, unit.answer)
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == D(1)
    assert unit.answer.approval.entry_price == D(100)
    working = case[3].working.model_dump_json()
    with prior._no_new_loader_or_clock_reads():
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is not None
    assert result.receipt.cash.requirement.native_amount == D("100.05")
    assert result.receipt.cash.held_native == 0
    assert case[3].working.model_dump_json() == working
    assert len(result.receipt.ledger_after.items) == 1
    assert case[2].status is (
        LimitSetStatus.USER_SET if configured else LimitSetStatus.REGISTRY_DEFAULT
    )


def test_native_simulation_selected_operands_publish_with_own_book_sources() -> None:
    runtime = native_risk._runtime(book=RiskBook.SIMULATION)
    repository = runtime.clock_bundle.repository
    case = _bound_case(runtime)
    assert case[0].book is RiskBook.SIMULATION
    assert case[1].book is RiskBook.SIMULATION
    assert case[3].book is RiskBook.SIMULATION
    assert case[5].guard_origin is not None
    assert case[5].guard_origin.book is RiskBook.SIMULATION
    unit = _unit(repository, case)
    assert verify_approval(*case, unit.answer)
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == D(1)
    assert unit.answer.approval.entry_price == D(100)
    paper_before = repository.read(RiskBook.PAPER)
    with prior._no_new_loader_or_clock_reads():
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is not None
    assert result.receipt.cash.requirement.native_amount == D("100.05")
    assert result.receipt.cash.held_native == 0
    assert result.receipt.ledger_after.book is RiskBook.SIMULATION
    assert len(result.receipt.ledger_after.items) == 1
    assert repository.read(RiskBook.PAPER) == paper_before


def test_native_simulation_valid_math_cannot_replace_selected_configured_limit() -> None:
    runtime = native_risk._runtime(book=RiskBook.SIMULATION)
    repository = runtime.clock_bundle.repository
    changed = _changed(_bound_case(runtime), "limits")
    unit = _unit(repository, changed)
    assert unit.answer.approval is not None
    assert verify_approval(*changed, unit.answer)
    before = repository._capture_root()
    simulation_before = repository.read(RiskBook.SIMULATION)
    paper_before = repository.read(RiskBook.PAPER)
    with prior._no_new_loader_or_clock_reads(), pytest.raises(InvalidCommit):
        repository.commit(unit)
    assert repository._capture_root() is before
    assert repository.read(RiskBook.SIMULATION) == simulation_before
    assert repository.read(RiskBook.PAPER) == paper_before
    assert repository.lookup(unit.request) is None


def _changed(case: FamilyCase, field: str) -> FamilyCase:
    if field in {"limits", "decimal-limits"}:
        values = case[2].to_values()
        if field == "limits":
            values[keys.RISK_MAX_OPEN_POSITIONS.name] = case[2].max_open_positions + 1
        else:
            values[keys.RISK_MAX_NET_EXPOSURE_FRACTION.name] = case[
                2
            ].max_net_exposure_fraction - D(".001")
        limits = RiskLimitSet.from_values(values, status=case[2].status)
        return case[0], case[1], limits, *case[3:]
    if field == "method":
        method = make_method({"risk.inv.vol_half_life_bars": case[5].method.vol_half_life_bars + 1})
        return _with_method(case, method)
    if field == "status":
        return (
            case[0],
            case[1],
            case[2].model_copy(update={"status": LimitSetStatus.USER_SET}),
            *case[3:],
        )
    policy = case[5]
    if field in {"instrument_max_age_ns", "depth_snapshot_max_age_ns"}:
        assert policy.gate_policy is not None
        old = getattr(policy.gate_policy, field)
        return *case[:5], replace(
            policy, gate_policy=replace(policy.gate_policy, **{field: old + 1})
        )
    if field == "account_max_age_ns":
        return *case[:5], replace(
            policy,
            book_terms=replace(
                policy.book_terms, max_account_age_ns=policy.book_terms.max_account_age_ns + 1
            ),
        )
    value = getattr(policy, field)
    value += D(".001") if field == "fence_margin" else 1
    return *case[:5], replace(policy, **{field: value})


@pytest.mark.parametrize(
    "field",
    [
        "limits",
        "decimal-limits",
        "method",
        "status",
        "intent_ttl_ns",
        "verdict_max_age_ns",
        "max_guard_age_ns",
        "authority_margin_ns",
        "fence_margin",
        "account_max_age_ns",
        "instrument_max_age_ns",
        "depth_snapshot_max_age_ns",
        "funding_intervals",
    ],
)
def test_independently_valid_math_cannot_replace_selected_configured_operands(field: str) -> None:
    runtime = native_risk._runtime()
    repository = runtime.clock_bundle.repository
    changed = _changed(_bound_case(runtime), field)
    unit = _unit(repository, changed)
    assert verify_approval(*changed, unit.answer)
    before, snapshot = repository._capture_root(), repository.read(RiskBook.PAPER)
    with prior._no_new_loader_or_clock_reads(), pytest.raises(InvalidCommit):
        repository.commit(unit)
    assert repository._capture_root() is before
    assert repository.read(RiskBook.PAPER) == snapshot
    assert repository.lookup(unit.request) is None


@pytest.mark.parametrize(
    "attack",
    [
        "active-limit",
        "active-method",
        "active-control",
        "active-dict",
        "original-limit",
        "original-method",
    ],
)
def test_actual_private_scalar_or_model_storage_change_after_matching_cannot_publish(
    attack: str,
) -> None:
    runtime = native_risk._runtime()
    owner = runtime.configuration
    assert owner is not None
    assert owner._binding is not None
    repository = runtime.clock_bundle.repository
    case = _bound_case(runtime)
    unit = _unit(repository, case)
    assert unit.answer.approval is not None
    assert verify_approval(*case, unit.answer)
    before = repository._capture_root()
    selected = (
        native_risk._private_selection(owner)
        if attack.startswith("active")
        else owner._binding.risk_selection
    )
    changed: list[tuple[object, str, object]] = []

    def mutate(_frame: FrameType, _result: Any) -> None:
        assert changed == []
        target: object
        old: Any
        new: object
        if attack == "active-control":
            target, name = selected.controls, "intent_ttl_ns"
            old = selected.controls.intent_ttl_ns
            new = old + 1
        elif attack == "active-dict":
            target, name = selected.method, "__dict__"
            old = vars(selected.method)
            new = dict(old)
        else:
            target = selected.configured_limits if attack.endswith("limit") else selected.method
            name = "max_open_positions" if attack.endswith("limit") else "kelly_recent_trades"
            old = getattr(target, name)
            new = old + 1
        object.__setattr__(target, name, new)
        changed.append((target, name, old))

    try:
        with _on_return(_original_fee_check_body(), mutate):
            result = repository.commit(unit)
        assert isinstance(result, Stale)
        assert len(changed) == 1
        assert repository._capture_root() is before
        assert repository.lookup(unit.request) is None
    finally:
        for target, name, old in changed:
            object.__setattr__(target, name, old)
    assert owner.risk_selection() is not None


@pytest.mark.parametrize("name", ["_check_risk_model", "_risk_current", "_same_context_risk_value"])
@pytest.mark.parametrize("late", [False, True])
def test_original_held_risk_operations_refuse_substitution_without_calling_it(
    name: str, late: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = native_risk._runtime()
    repository = runtime.clock_bundle.repository
    case = _bound_case(runtime)
    unit = _unit(repository, case)
    assert unit.answer.approval is not None
    assert verify_approval(*case, unit.answer)
    before = repository._capture_root()
    calls: list[str] = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        calls.append(name)
        raise AssertionError("substitution cannot donate native configured facts")

    with monkeypatch.context() as mutation:

        def substitute(_frame: FrameType | None = None, _result: Any = None) -> None:
            if name == "_same_context_risk_value":
                mutation.setattr(configured_source, name, donated)
            else:
                mutation.setattr(PaperConfigurationOwner, name, donated)

        if late:
            with _on_return(_original_fee_check_body(), substitute):
                result = repository.commit(unit)
            assert isinstance(result, Stale)
        else:
            substitute()
            with pytest.raises(InvalidCommit):
                repository.commit(unit)
        assert calls == []
        assert repository._capture_root() is before
        assert repository.lookup(unit.request) is None


def test_real_config_close_between_checks_preserves_its_winning_root() -> None:
    runtime = native_risk._runtime()
    owner = runtime.configuration
    assert owner is not None
    repository = runtime.clock_bundle.repository
    case = _bound_case(runtime)
    unit = _unit(repository, case)
    assert unit.answer.approval is not None
    assert verify_approval(*case, unit.answer)
    winners = []

    def close(_frame: FrameType, _result: Any) -> None:
        owner.close(PaperConfigCloseReason.SOURCE_CHANGED)
        winners.append(repository._capture_root())

    with _on_return(_original_fee_check_body(), close):
        result = repository.commit(unit)
    assert isinstance(result, Stale)
    assert len(winners) == 1
    assert repository._capture_root() is winners[0]
    assert repository.lookup(unit.request) is None


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [
        (D("1.0"), D(1), True),
        (D("1.00"), D("1.000"), True),
        (D("-0"), D(0), True),
        (D(1), D("1.0000000000000000000000000001"), False),
        (D("NaN"), D("NaN"), False),
        (D("Infinity"), D("Infinity"), False),
        (D(1), 1, False),
        (True, 1, False),
    ],
)
def test_context_comparison_keeps_exact_value_finite_and_native_type(
    left: object, right: object, expected: bool
) -> None:
    assert _same_context_risk_value(left, right) is expected
