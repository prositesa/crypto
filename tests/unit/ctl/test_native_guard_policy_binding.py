"""Actual original initial guard source association; synthetic market math stays explicit."""

import gc
import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import FrameType, MappingProxyType
from typing import Any, cast

import pytest

from tests.unit.ctl import test_native_risk_config_source as native_risk
from tests.unit.ctl import test_paper_config_wiring as prior
from tests.unit.ctl.test_native_risk_policy_binding import (
    DAY_COUNT,
    DECISION_COUNT,
    HOUR_COUNT,
    PATTERN,
    _bound_case,
)
from tests.unit.ctl.test_paper_fee_wiring import _original_fee_check_body
from tests.unit.ctl.test_paper_guard_wiring import (
    _assert_only_market_changed,
    _on_return,
    _same_bundle_market,
)
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.gate_support import retimed_entry_case
from tests.unit.risk.input_support import make_position
from tests.unit.risk.stats_support import completeness_of, synthetic_bars
from tests.unit.risk.test_memory_store import _ordinary, _unit
from trader.admin.ctl import virtual_account as ctl_virtual
from trader.admin.ctl.virtual_account import VirtualAccountRuntime
from trader.risk import memory_store as memory
from trader.risk import paper_guard as guard
from trader.risk.inputs import VirtualGuardSource, select_guard
from trader.risk.memory_store import (
    CashBudgetRejected,
    Committed,
    InvalidCommit,
    PreparedDecision,
    Stale,
)
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import CanaryFacts, CeilingKey, GuardFacts
from trader_domain.paper_config import PaperConfigCloseReason
from trader_domain.risk_ceilings import paper_guard_snapshot
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import DerivedInputs, derive_inputs
from trader_domain.risk_inputs import (
    CanaryOtherVenues,
    CanarySource,
    GuardLeverageBound,
    GuardOrigin,
)
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_limits import RiskMethod
from trader_domain.risk_reservations import ReservationLedger, empty_ledger, reservation_views
from trader_domain.risk_stats import BarClock, CoinSeries, clusters
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId
from trader_domain.virtual_account import (
    VirtualAccountConfig,
    VirtualStaticPosition,
    copy_virtual_account_config,
    paper_account_of,
)

D = Decimal


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_real_finalized_original_guard_publishes_exact_financial_positive(book: RiskBook) -> None:
    runtime = native_risk._runtime(book=book)
    repository, owner = runtime.clock_bundle.repository, runtime.guard
    assert owner is not None
    binding = owner._binding
    assert binding is not None
    raw = binding.descriptor.__get__(binding.producer, binding.producer_type)
    assert raw["alive"] is False
    assert raw["stage"] == "ENDED"
    original = owner.capture().activation
    assert original is not None
    case = _current_case(runtime)
    unit = _unit(repository, case)
    assert verify_approval(*case, unit.answer)
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == Decimal(1)
    assert unit.answer.approval.entry_price == Decimal(100)
    facts, origin = case[5].guard, case[5].guard_origin
    assert facts is not None
    assert origin is not None
    # The pristine root's facts are the activation's, read at the decision's own time.
    assert facts == replace(original.payload.facts, as_of_ns=facts.as_of_ns)
    assert (facts, origin) == _derived(runtime, facts.as_of_ns)
    assert (original.payload.facts, original.payload.origin) == _derived(
        runtime, original.payload.facts.as_of_ns
    )
    assert case[5].ceiling == original.payload.profile.ceilings
    working = case[3].working.model_dump_json()
    with prior._no_new_loader_or_clock_reads():
        result = _bound(repository, unit)
    assert not result.duplicate
    assert result.receipt.cash is not None
    assert result.receipt.cash.requirement.native_amount == Decimal("100.05")
    assert result.receipt.cash.held_native == 0
    assert case[3].working.model_dump_json() == working
    assert len(result.receipt.ledger_after.items) == 1


def _current_case(
    runtime: VirtualAccountRuntime,
    source: tuple[GuardFacts, GuardOrigin] | None = None,
) -> FamilyCase:
    """_bound_case with guard facts of the current root, not the activation's (D3, R11).

    The facts are read FIRST, so the case's fresh account read and its decision time
    follow them: no wall-clock window since the guard's activation is assumed.
    """
    facts, origin = _owner(runtime).snapshot() if source is None else source
    case = _bound_case(runtime)
    assert 0 <= case[1].now_utc_ns - facts.as_of_ns <= case[5].max_guard_age_ns
    return *case[:5], replace(case[5], guard=facts, guard_origin=origin)


def _approved(runtime: VirtualAccountRuntime, case: FamilyCase | None = None) -> PreparedDecision:
    chosen = _current_case(runtime) if case is None else case
    unit = _unit(runtime.clock_bundle.repository, chosen)
    assert unit.answer.approval is not None
    assert verify_approval(*chosen, unit.answer)
    return unit


def _bound(repository: memory.MemoryRiskRepository, unit: PreparedDecision) -> Committed:
    """Commit a unit that must bind. A refusal fails with its reasons only: the frames
    hold whole repository roots, whose full repr would exhaust memory."""
    try:
        result = repository.commit(unit)
    except InvalidCommit as exc:
        pytest.fail(f"commit refused: {exc} (cause: {exc.__cause__})", pytrace=False)
    if type(result) is not Committed:
        pytest.fail(f"commit did not bind: {type(result).__name__}", pytrace=False)
    return result


def _owner(runtime: VirtualAccountRuntime) -> guard.PaperGuardOwner:
    assert runtime.guard is not None
    return runtime.guard


def _refused(
    runtime: VirtualAccountRuntime,
    unit: PreparedDecision,
    mutate: Callable[[], None],
    *,
    late: bool,
) -> None:
    repository = runtime.clock_bundle.repository
    before = repository._capture_root()
    changed: list[bool] = []

    def apply(_frame: FrameType | None = None, _result: Any = None) -> None:
        if not changed:
            mutate()
            changed.append(True)

    with prior._no_new_loader_or_clock_reads():
        if late:
            with _on_return(_original_fee_check_body(), apply):
                result = repository.commit(unit)
            assert isinstance(result, Stale)
        else:
            apply()
            with pytest.raises(InvalidCommit):
                repository.commit(unit)
    assert changed == [True]
    assert repository._capture_root() is before
    assert repository.lookup(unit.request) is None


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
@pytest.mark.parametrize(
    "field", ["headroom", "open-max", "sequence", "ceiling-version", "origin-hash"]
)
def test_valid_math_cannot_donate_a_different_guard_operand(book: RiskBook, field: str) -> None:
    runtime = native_risk._runtime(book=book)
    case = _current_case(runtime)
    policy = case[5]
    facts, ceiling, origin = policy.guard, policy.ceiling, policy.guard_origin
    assert facts is not None
    assert ceiling is not None
    assert origin is not None
    if field == "headroom":
        policy = replace(
            policy,
            guard=replace(facts, headroom_total_usd=facts.headroom_total_usd + 1),
        )
    elif field == "open-max":
        policy = replace(policy, guard=replace(facts, open_count_max=facts.open_count_max + 1))
    elif field == "sequence":
        policy = replace(policy, guard=replace(facts, facts_seq=facts.facts_seq + 1))
    elif field == "ceiling-version":
        policy = replace(policy, ceiling=replace(ceiling, version=ceiling.version + 1))
    else:
        policy = replace(
            policy,
            guard_origin=origin.model_copy(update={"virtual_account_hash": "f" * 64}),
        )
    chosen: FamilyCase = *case[:5], policy
    unit = _approved(runtime, chosen)
    _refused(runtime, unit, lambda: None, late=False)


@pytest.mark.parametrize("late", [False, True])
def test_another_genuine_ended_guard_is_not_this_owner_original_source(late: bool) -> None:
    donor_runtime = native_risk._runtime()
    foreign_cell = _owner(donor_runtime)._commit_source
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    original = owner._commit_source
    try:
        _refused(
            runtime,
            unit,
            lambda: object.__setattr__(owner, "_commit_source", foreign_cell),
            late=late,
        )
    finally:
        object.__setattr__(owner, "_commit_source", original)


def _active(owner: guard.PaperGuardOwner) -> guard._GuardActive:
    root = owner._repository._capture_root()
    virtual = root.books[owner._book].virtual
    assert type(virtual) is _OwnedVirtual
    active = virtual.guard
    assert type(active) is guard._GuardActive
    return active


def _set_slot(stack: ExitStack, target: object, name: str, value: object) -> None:
    original = object.__getattribute__(target, name)
    stack.callback(object.__setattr__, target, name, original)
    object.__setattr__(target, name, value)


def _backing(proxy: object) -> dict[Any, Any]:
    assert type(proxy) is MappingProxyType
    rows = gc.get_referents(proxy)
    assert len(rows) == 1
    assert type(rows[0]) is dict
    return rows[0]


def _change_mapping(stack: ExitStack, proxy: object) -> None:
    raw = _backing(proxy)
    key = CeilingKey.RISK_PER_TRADE
    original = raw[key]
    stack.callback(raw.__setitem__, key, original)
    raw[key] = Decimal(".11")


def _mutate_original(stack: ExitStack, owner: guard.PaperGuardOwner, field: str) -> None:
    binding, prepared = owner._binding, owner._prepared
    assert binding is not None
    assert prepared is not None
    if field in {"values", "links", "storages"}:
        original = object.__getattribute__(binding, field)
        _set_slot(stack, binding, field, tuple(item for item in original))
    elif field == "private-facts":
        facts = prepared.private_payload.facts
        _set_slot(stack, facts, "headroom_total_usd", facts.headroom_total_usd + 1)
    elif field == "origin":
        raw = prepared.private_payload.origin.__dict__
        original_hash = raw["virtual_account_hash"]
        stack.callback(raw.__setitem__, "virtual_account_hash", original_hash)
        raw["virtual_account_hash"] = "e" * 64
    elif field == "backing-both":
        assert binding.profile is not None
        _change_mapping(stack, binding.profile.ceilings.values)
        _change_mapping(stack, prepared.private_payload.profile.ceilings.values)
    else:
        association = prepared.association
        replacement = replace(
            association,
            commit_cutset=cast(
                "guard._GuardCommitCutset", tuple(item for item in association.commit_cutset)
            ),
        )
        active = _active(owner)
        _set_slot(stack, active, "prepared_association", replacement)
        _set_slot(stack, prepared, "association", replacement)


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize(
    "field",
    ["values", "links", "storages", "private-facts", "origin", "backing-both", "association-tuple"],
)
def test_original_container_row_and_value_custody_survives_shared_mutation(
    field: str, late: bool
) -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    with ExitStack() as restore:
        _refused(runtime, unit, lambda: _mutate_original(restore, owner, field), late=late)


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize(
    "name",
    [
        "_check_guard_model",
        "_guard_current",
        "_GUARD_COMMIT_SOURCE_CURRENT",
        "_GUARD_COMMIT_READ_CELL",
        "_READ_GUARD_COMMIT_OPERATIONS",
        "owner-cell",
    ],
)
def test_donated_operations_and_cells_are_never_called(
    name: str, late: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    calls: list[str] = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        calls.append(name)
        raise AssertionError("donor cannot supply original guard source authority")

    with monkeypatch.context() as mutation, ExitStack() as restore:

        def change() -> None:
            if name == "owner-cell":
                _set_slot(restore, owner, "_commit_source", (donated, donated))
            elif name.startswith("_GUARD_"):
                mutation.setattr(guard, name, donated)
            elif name == "_READ_GUARD_COMMIT_OPERATIONS":
                mutation.setattr(memory, name, donated)
            else:
                mutation.setattr(guard.PaperGuardOwner, name, donated)

        _refused(runtime, unit, change, late=late)
        assert calls == []


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize(
    "name",
    [
        "_derive_facts",
        "_copied_canary",
        "_declared_canary",
        "_PAPER_ACCOUNT_OF",
        "_PAPER_GUARD_SNAPSHOT",
        "_guard_now",
        "_corrected_point",
        "_READ_BRACKET",
    ],
)
def test_donated_derivation_is_never_called_by_commit_or_current_reads(
    name: str, late: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    calls: list[str] = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        calls.append(name)
        raise AssertionError("a donor cannot derive or stamp guard facts")

    with monkeypatch.context() as mutation:
        _refused(runtime, unit, lambda: mutation.setattr(guard, name, donated), late=late)
        with pytest.raises(guard.PaperGuardUnavailable):
            owner.snapshot()
        assert calls == []


@pytest.mark.parametrize("late", [False, True])
def test_guard_current_descriptor_donation_is_rejected_before_get(
    late: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = native_risk._runtime()
    unit = _approved(runtime)
    calls: list[str] = []

    class DonatedDescriptor:
        def __get__(self, _instance: object, _owner: type[object]) -> object:
            calls.append("descriptor")
            raise AssertionError("descriptor cannot run during source binding")

    with monkeypatch.context() as mutation:
        _refused(
            runtime,
            unit,
            lambda: mutation.setattr(guard.PaperGuardOwner, "_guard_current", DonatedDescriptor()),
            late=late,
        )
        assert calls == []


class _DonatedMapping(Mapping[str, object]):
    def __init__(self, calls: list[str]) -> None:
        self.calls = calls

    def __getitem__(self, key: str) -> object:
        self.calls.append("getitem:" + key)
        raise AssertionError("donated mapping cannot be read")

    def __iter__(self) -> Iterator[str]:
        self.calls.append("iter")
        raise AssertionError("donated mapping cannot be traversed")

    def __len__(self) -> int:
        self.calls.append("len")
        raise AssertionError("donated mapping cannot be measured")


@pytest.mark.parametrize("late", [False, True])
def test_current_binding_link_proxy_donation_is_rejected_before_traversal(late: bool) -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    binding = owner._binding
    assert binding is not None
    calls: list[str] = []
    source = MappingProxyType(_DonatedMapping(calls))
    row = replace(binding.links[0][0], storage=source, name="donated", expected=object())
    links = ((row, source, row.name, row.expected), *binding.links)
    with ExitStack() as restore:
        _refused(runtime, unit, lambda: _set_slot(restore, binding, "links", links), late=late)
        assert calls == []


@pytest.mark.parametrize("field", ["association-both", "activation", "owner-shells"])
def test_late_changed_native_links_refuse_before_donor_attributes(field: str) -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    active = _active(owner)
    prepared = owner._prepared
    assert prepared is not None
    calls: list[str] = []

    class Donated:
        def __getattribute__(self, name: str) -> Any:
            calls.append(name)
            raise AssertionError("changed native link cannot invoke donor attributes")

    donated = Donated()
    with ExitStack() as restore:

        def change() -> None:
            if field == "association-both":
                _set_slot(restore, active, "prepared_association", donated)
                _set_slot(restore, prepared, "association", donated)
            elif field == "activation":
                _set_slot(restore, active, "activation", donated)
            else:
                _set_slot(restore, owner, "_shells", donated)

        _refused(runtime, unit, change, late=True)
        assert calls == []


def test_original_owner_cell_cannot_be_bound_twice() -> None:
    runtime = native_risk._runtime()
    _approved(runtime)
    cell = _owner(runtime)._commit_source
    original = cell[1]()
    assert original is not None
    with pytest.raises(guard.PaperGuardUnavailable):
        cell[0](cast("guard._GuardCommitCutset", tuple(item for item in original)))
    assert cell[1]() is original


def test_original_metadata_binder_cannot_be_bound_twice() -> None:
    runtime = native_risk._runtime()
    _approved(runtime)
    original = memory._READ_GUARD_COMMIT_OPERATIONS()
    calls: list[str] = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        calls.append("binder")
        raise AssertionError("repeated binder cannot invoke donor")

    with pytest.raises(TypeError):
        memory._BIND_GUARD_COMMIT_OPERATIONS(guard.PaperGuardOwner, donated, donated)
    assert memory._READ_GUARD_COMMIT_OPERATIONS() is original
    assert calls == []


def test_early_metadata_preseed_stops_real_owner_before_donor_call() -> None:
    code = """
from trader.risk import memory_store as memory
calls = []
def donated(*args, **kwargs):
    calls.append('donor')
    raise AssertionError('donor must never run')
memory._BIND_GUARD_COMMIT_OPERATIONS(object, donated, donated)
from trader.risk import paper_guard
from tests.unit.ctl import test_native_risk_config_source as native_risk
assert memory._READ_GUARD_COMMIT_OPERATIONS() == (object, donated, donated)
try:
    native_risk._runtime()
except TypeError:
    pass
else:
    raise AssertionError('preseed must reject actual native owner construction')
assert calls == []
"""
    code = (
        "import sys\nsys.path.insert(0, "
        + repr(str(Path(__file__).resolve().parents[3]))
        + ")\n"
        + code
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, timeout=30, check=False
    )
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b""


def test_real_guard_close_between_checks_retains_its_winning_root() -> None:
    runtime = native_risk._runtime()
    unit, owner = _approved(runtime), _owner(runtime)
    repository = runtime.clock_bundle.repository
    winners = []

    def close(_frame: FrameType, _result: Any) -> None:
        owner.close(guard.PaperGuardCloseReason.CALLER_CLOSED)
        winners.append(repository._capture_root())

    with _on_return(_original_fee_check_body(), close):
        result = repository.commit(unit)
    assert isinstance(result, Stale)
    assert len(winners) == 1
    assert repository._capture_root() is winners[0]
    assert repository.lookup(unit.request) is None


def _derived(
    runtime: VirtualAccountRuntime,
    as_of_ns: int,
    *,
    ledger: ReservationLedger | None = None,
    static: tuple[VirtualStaticPosition, ...] = (),
    canary: Mapping[VenueId, CanaryFacts] | None = None,
    scope: CanaryOtherVenues | None = None,
) -> tuple[GuardFacts, GuardOrigin]:
    """Independent L0 derivation: the activated profile over one ledger at one time.

    ``canary`` is a copied safe-box canary block (SBOX_LAST); None is "sbox unavailable".
    """
    activation = _owner(runtime).capture().activation
    assert activation is not None
    snapshot = runtime.clock_bundle.repository.read(runtime.genesis.book)
    assert snapshot is not None
    profile = activation.payload.profile
    account = paper_account_of(
        runtime.genesis.genesis, static, snapshot.ledger if ledger is None else ledger, as_of_ns
    )
    return paper_guard_snapshot(
        account,
        profile.ceilings,
        profile.steps,
        canary,
        canary_source=CanarySource.UNAVAILABLE if canary is None else CanarySource.SBOX_LAST,
        canary_other_venues=scope,
    )


_COINS = ("BTC", "ETH", "SOL", "XRP", "AVAX")


def _derive_all(case: FamilyCase, method: RiskMethod) -> DerivedInputs:
    """native_policy._derive over EVERY instrument of one shared financial epoch."""
    clock = BarClock(exchange_now_ms=case[1].now_utc_ns // NS_PER_MS, uncertainty_ms=0)
    last_hour, last_day = clock.last_closed(Timeframe.H1), clock.last_closed(Timeframe.D1)
    assert last_hour is not None
    assert last_day is not None
    series: list[CoinSeries] = []
    decisions = {}
    for spec in case[1].instruments:
        assert spec.underlying_type is not None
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
        decisions[spec.key] = tuple(
            replace(bar, high=bar.close + D(".1"), low=bar.close - D(".1"))
            for bar in synthetic_bars(
                spec.symbol, Timeframe.H1, (D(100),) * DECISION_COUNT, last_open_ms=last_hour
            )
        )
        series.append(
            CoinSeries(
                coin=spec.base_asset,
                key=spec.key,
                family=spec.family,
                underlying=spec.underlying_type,
                bars_1h=hourly,
                bars_1d=daily,
                completeness_1h=completeness_of(hourly),
            )
        )
    return derive_inputs(
        tuple(series),
        decision_bars=decisions,
        timeframe=Timeframe.H1,
        clock=clock,
        method=method,
        instrument_references={key: key for key in decisions},
    )


@dataclass(frozen=True)
class _Epoch:
    """One shared financial epoch (the cash rule binds every hold to one account read)."""

    case: FamilyCase
    intents: tuple[TradeIntent, ...]
    bounds: tuple[GuardLeverageBound, ...]


def _epoch(runtime: VirtualAccountRuntime, coins: tuple[str, ...] = _COINS) -> _Epoch:
    """_bound_case's native binding over one entry per coin; one ENTER per instrument.

    The decision time follows the FRESH guard read (D3), so its facts are current.
    """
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
    fresh, _origin = _owner(runtime).snapshot()
    now = -(-max(account.as_of_utc_ns, original_t, fresh.as_of_ns) // NS_PER_MS) * NS_PER_MS
    specs = tuple(family_spec(coin, ContractFamily.CRYPTO_PERPETUAL) for coin in coins)
    base = family_case(
        specs[0], price=D(100), extra_specs=specs[1:], prices=dict.fromkeys(coins, D(100))
    )
    retimed = retimed_entry_case(base, now_utc_ns=now)
    delta = now - base[1].now_utc_ns
    intents = tuple(
        TradeIntent.model_validate(
            {
                **family_case(spec, price=D(100))[0].model_dump(mode="json"),
                "book": book.value,
                "created_utc_ns": base[0].created_utc_ns + delta,
            }
        )
        for spec in specs
    )
    bound = retimed[5].guard_leverage
    assert bound is not None
    bounds = tuple(
        bound.model_copy(
            update={
                "symbol": spec.symbol,
                "venue": spec.venue,
                "bracket_sha256": canonical_sha256(
                    next(row for row in retimed[1].brackets if row.key == spec.key).model_dump()
                ),
            }
        )
        for spec in specs
    )
    fees = tuple(owner.fee_rates(row.key) for row in retimed[1].fees)
    assert all(fee is not None for fee in fees)
    inputs = retimed[1].model_copy(update={"book": book, "accounts": (account,), "fees": fees})
    state = next(item for item in snapshot.states if item.scope == retimed[3].scope)
    controls, gate_policy = selected.controls, retimed[5].gate_policy
    assert gate_policy is not None
    policy = replace(
        retimed[5],
        book_terms=replace(retimed[5].book_terms, max_account_age_ns=controls.account_max_age_ns),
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
        ceiling=_owner(runtime).ceilings(),
    )
    method = selected.method
    derived = _derive_all((intents[0], inputs, *retimed[2:]), method)
    policy = replace(
        policy,
        method=method,
        funding_intervals=method.funding_intervals,
        book_terms=replace(
            policy.book_terms,
            stress_moves=derived.stress_moves,
            # The same synthetic bars correlate fully: one derived cluster, as L0 requires.
            clusters=clusters(derived.cvar_model.matrix, threshold=method.cluster_rho),
        ),
    )
    case: FamilyCase = intents[0], inputs, selected.configured_limits, state, derived, policy
    return _Epoch(case, intents, bounds)


def _entry(
    runtime: VirtualAccountRuntime,
    epoch: _Epoch,
    index: int,
    source: tuple[GuardFacts, GuardOrigin],
) -> FamilyCase:
    """Entry ``index`` of the epoch at its one decision time, with the stored ledger now.

    Only the intent, the stored reservations, the reservation id, the instrument's
    leverage bound and the guard operands differ between entries.
    """
    book = runtime.genesis.book
    snapshot = runtime.clock_bundle.repository.read(book)
    assert snapshot is not None
    case = epoch.case
    inputs = case[1].model_copy(update={"reservations": reservation_views(snapshot.ledger).views})
    state = next(item for item in snapshot.states if item.scope == case[3].scope)
    policy = replace(
        case[5],
        reservation_id=f"guard-root-{index}",
        guard=source[0],
        guard_origin=source[1],
        guard_leverage=epoch.bounds[index],
    )
    return epoch.intents[index], inputs, case[2], state, case[4], policy


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_a_commit_keeps_the_guard_active_and_its_facts_follow_the_new_root(
    book: RiskBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R11 C3 replaces FINANCIAL_PREDECESSOR_CHANGED: facts are re-derived from each root."""
    runtime = native_risk._runtime(book=book)
    unit, owner = _approved(runtime), _owner(runtime)
    repository = runtime.clock_bundle.repository
    original = owner.capture().activation
    assert original is not None
    # No safe-box facts are copied: the canary is inactive and the verdict says so (P4:1766).
    gates = unit.answer.verdict.gates
    assert gates is not None
    assert f"guard facts: {book.value} (sbox unavailable)" in gates.notes
    with prior._no_new_loader_or_clock_reads():
        first = _bound(repository, unit)
        view = owner.capture()
    assert view.activation == original
    assert view.availability is guard.PaperGuardAvailability.ACTIVE
    assert view.reason is None
    earliest = runtime.account.account(book, VenueId.BINANCE)
    facts, origin = owner.snapshot()
    latest = runtime.account.account(book, VenueId.BINANCE)
    assert earliest is not None
    assert latest is not None
    # Stamped by the same owned exchange-corrected clock as the account read.
    assert earliest.as_of_utc_ns <= facts.as_of_ns <= latest.as_of_utc_ns
    assert facts.facts_seq == first.receipt.ledger_after.revision == 1
    assert (facts, origin) == _derived(runtime, facts.as_of_ns)
    assert facts != original.payload.facts
    assert origin.virtual_account_hash != original.payload.origin.virtual_account_hash
    assert owner.facts().facts_seq == 1
    before = repository._capture_root()
    calls: list[str] = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        calls.append("duplicate")
        raise AssertionError("duplicate does not consult the guard source again")

    with monkeypatch.context() as mutation:
        mutation.setattr(guard.PaperGuardOwner, "_check_guard_model", donated)
        duplicate = repository.commit(unit)
    assert isinstance(duplicate, Committed)
    assert duplicate.duplicate
    assert duplicate.receipt == first.receipt
    assert repository._capture_root() is before
    assert calls == []


@pytest.mark.parametrize("donor", ["previous-root", "foreign-static", "other-time"])
def test_facts_not_derived_from_the_current_root_are_refused(donor: str) -> None:
    """Anti-forgery purpose of the old anchor test, kept: only this root's facts bind.

    previous-root is the activation's own facts (empty ledger) at this decision's time.
    """
    runtime = native_risk._runtime()
    repository = runtime.clock_bundle.repository
    epoch = _epoch(runtime, _COINS[:2])
    now = epoch.case[1].now_utc_ns
    _bound(repository, _approved(runtime, _entry(runtime, epoch, 0, _derived(runtime, now))))
    if donor == "previous-root":
        source = _derived(runtime, now, ledger=empty_ledger(runtime.genesis.book))
    elif donor == "foreign-static":
        # Small enough that L0 still approves; only the commit can tell it is foreign.
        row = VirtualStaticPosition(
            held=make_position(quantity=D("0.001"), isolated_wallet=D("41.38")),
            contract_size=None,
            margin_usd_price=Decimal(1),
            predicted_funding_rate=Decimal(0),
            last_funding_rate=Decimal(0),
        )
        source = _derived(runtime, now, static=(row,))
    else:
        # This root's own facts, re-labelled to another moment: the hash no longer matches.
        facts, origin = _derived(runtime, now)
        source = replace(facts, as_of_ns=now - 1), origin
    stale = _approved(runtime, _entry(runtime, epoch, 1, source))
    _refused(runtime, stale, lambda: None, late=False)
    current = _approved(runtime, _entry(runtime, epoch, 1, _derived(runtime, now)))
    second = _bound(repository, current)
    assert not second.duplicate
    assert len(second.receipt.ledger_after.items) == 2


def test_a_reducing_audit_leaves_the_derived_facts_and_their_binding_unchanged() -> None:
    runtime = native_risk._runtime()
    repository = runtime.clock_bundle.repository
    before = repository._capture_root()
    first = prior._publish_actual_reducing_audit(repository)
    assert isinstance(first, Committed)
    assert not first.duplicate
    after = repository._capture_root()
    assert after.head != before.head
    assert after.books[RiskBook.PAPER].revision == before.books[RiskBook.PAPER].revision + 1
    assert all(
        actual is original
        for actual, original in zip(
            after.books[RiskBook.PAPER].states, before.books[RiskBook.PAPER].states, strict=True
        )
    )
    assert after.books[RiskBook.PAPER].ledger == before.books[RiskBook.PAPER].ledger
    assert after.books[RiskBook.PAPER].cash_holds is before.books[RiskBook.PAPER].cash_holds
    assert not first.receipt.ledger_after.items
    assert first.receipt.cash is None
    owner = _owner(runtime)
    assert owner.capture().availability is guard.PaperGuardAvailability.ACTIVE
    # The virtual state did not change, so the activation facts are still this root's
    # facts at their own time (a pure derivation, no decision age involved) ...
    activation = owner.capture().activation
    assert activation is not None
    original = activation.payload.facts
    assert (original, activation.payload.origin) == _derived(runtime, original.as_of_ns)
    # ... and the facts read now differ from them only in their time.
    case = _current_case(runtime)
    facts, origin = case[5].guard, case[5].guard_origin
    assert facts is not None
    assert origin is not None
    assert facts == replace(original, as_of_ns=facts.as_of_ns)
    assert (facts, origin) == _derived(runtime, facts.as_of_ns)
    result = _bound(repository, _approved(runtime, case))
    assert not result.duplicate
    assert len(result.receipt.ledger_after.items) == 1


@pytest.mark.parametrize("count", [2, 5])
def test_sequential_simulation_commits_all_bind_on_facts_of_each_new_root(count: int) -> None:
    runtime = native_risk._runtime(book=RiskBook.SIMULATION)
    repository, owner = runtime.clock_bundle.repository, _owner(runtime)
    epoch = _epoch(runtime, _COINS[:count])
    now = epoch.case[1].now_utc_ns
    flat = _derived(runtime, now)[0]
    for index in range(count):
        source = _derived(runtime, now)
        assert source[0].facts_seq == index
        # Undispatched reservations stay in R9's reserved terms, as for the live
        # guard; the paper facts never charge them a second time.
        assert source[0].open_count == flat.open_count == 0
        assert source[0].headroom_gap_usd == flat.headroom_gap_usd
        assert not source[0].venues[VenueId.BINANCE].canary.active
        chosen = _entry(runtime, epoch, index, source)
        assert len(chosen[1].reservations) == index
        unit = _approved(runtime, chosen)
        # ... but R9 charges them: each earlier reservation counts as an open
        # position (RK-S4b) in this approval's own utilization.
        counts = {
            use.used
            for use in unit.answer.verdict.utilization
            if use.code is RiskCode.LIMIT_OPEN_POSITIONS
        }
        assert counts == {Decimal(index + 1)}
        # No sbox facts exist: the canary is inactive and the verdict says so (P4:1766).
        gates = unit.answer.verdict.gates
        assert gates is not None
        assert "guard facts: SIMULATION (sbox unavailable)" in gates.notes
        result = _bound(repository, unit)
        assert not result.duplicate
        assert len(result.receipt.ledger_after.items) == index + 1
        assert owner.capture().availability is guard.PaperGuardAvailability.ACTIVE
    assert owner.snapshot()[0].facts_seq == count


@pytest.mark.parametrize(
    "read", ["unchanged", "moved-against", "short-of-cash", "held-last-missing"]
)
def test_a_second_entry_on_its_own_fresh_read_rederives_the_held_cash(read: str) -> None:  # noqa: PLR0915 - one D3 sequence over three reads
    """R11 F1 (option a) flips the pinned one-epoch refusal (owner: memory_store's cash rule).

    D3 stamps every account read at the owned clock, so each read is its own financial
    epoch. An entry decided on its own later read re-derives EVERY retained hold at that
    read and charges each the larger of that and its original amount, once; it is
    refused INSUFFICIENT_MARGIN when those charges and its own cost exceed the read's
    cash. A hold that cannot be re-derived there keeps the entry refused (fail-closed).
    The exact PAPER boundaries are in tests/unit/risk/test_cash_memory.py.
    """
    runtime = native_risk._runtime(book=RiskBook.SIMULATION)
    repository = runtime.clock_bundle.repository

    def reread(epoch: _Epoch, symbol: str, update: Callable[[Any], Any]) -> _Epoch:
        raw = epoch.case[1]
        markets = tuple(update(row) if row.symbol == symbol else row for row in raw.markets)
        inputs = raw.model_copy(update={"markets": markets}).canonical_snapshot()
        return replace(epoch, case=(epoch.case[0], inputs, *epoch.case[2:]))

    def against(row: Any) -> Any:
        # The mark fell below the held long's price 100: its cash rises to 100.55.
        mark = row.mark.model_copy(update={"mark_price": D("99.5"), "index_price": D("99.5")})
        return row.model_copy(update={"mark": mark, "last_price": D("99.5")})

    def without_last(row: Any) -> Any:
        # Core needs no last price of a held symbol; re-deriving its cash does.
        return row.model_copy(update={"last_price": None, "last_price_as_of_utc_ns": None})

    def short(row: Any) -> Any:
        # One quantum short of the re-derived 100.55 plus the new 100.05; the original fits.
        pool = held_cash.requirement.paying_pool
        if row.venue is pool.segment and row.asset == pool.asset:
            return row.model_copy(update={"available_balance": D("200.59999999")})
        return row

    def decide(epoch: _Epoch, index: int) -> PreparedDecision:
        now = epoch.case[1].now_utc_ns
        return _approved(runtime, _entry(runtime, epoch, index, _derived(runtime, now)))

    first = _epoch(runtime, _COINS[:2])
    held_cash = _bound(repository, decide(first, 0)).receipt.cash
    assert held_cash is not None
    assert held_cash.requirement.native_amount == D("100.05")
    second = _epoch(runtime, _COINS[:2])
    read_one, reread_one = first.case[1].accounts[0], second.case[1].accounts[0]
    assert reread_one.as_of_utc_ns > read_one.as_of_utc_ns
    assert reread_one.model_copy(update={"as_of_utc_ns": read_one.as_of_utc_ns}) == read_one
    btc, eth = first.intents[0].symbol, first.intents[1].symbol
    if read != "unchanged":
        second = reread(second, btc, without_last if read == "held-last-missing" else against)
    if read == "short-of-cash":
        raw = second.case[1]
        pools = tuple(short(row) for row in raw.accounts[0].pools)
        account = raw.accounts[0].model_copy(update={"pools": pools})
        inputs = raw.model_copy(update={"accounts": (account,)}).canonical_snapshot()
        second = replace(second, case=(second.case[0], inputs, *second.case[2:]))
    unit = decide(second, 1)
    stored = repository.read(RiskBook.SIMULATION)
    assert stored is not None
    before = repository._capture_root()
    if read in {"short-of-cash", "held-last-missing"}:
        result = repository.commit(unit)
        assert isinstance(result, CashBudgetRejected)
        if read == "short-of-cash":
            assert result.reason is RiskCode.INSUFFICIENT_MARGIN
            refused = (result.available_native, result.held_native, result.new_native)
            assert refused == (D("200.59999999"), Fraction(D("100.55")), D("100.05"))
            assert Fraction(D("100.05")) + Fraction(D("100.05")) < result.available_native
        else:
            assert result.reason == "SOURCE_CHANGED"
            assert result.detail.startswith("retained hold cannot be re-derived at this epoch: ")
        assert repository._capture_root() is before
        assert repository.lookup(unit.request) is None
        return
    cash = _bound(repository, unit).receipt.cash
    assert cash is not None
    assert cash.requirement.financial_projection != held_cash.requirement.financial_projection
    charged = D("100.55") if read == "moved-against" else D("100.05")
    assert cash.held_native == Fraction(charged)
    assert cash.total_native == Fraction(charged) + Fraction(cash.requirement.native_amount)
    assert cash.prior_holds == (replace(stored.cash_holds[0], native_amount=charged),)
    # The stored holds are never rewritten by a later read.
    stored = repository.read(RiskBook.SIMULATION)
    assert stored is not None
    assert [view.native_amount for view in stored.cash_holds] == [D("100.05")] * 2
    # A third entry on a third read re-derives BOTH holds. Only the SECOND (ETH) is
    # against its long now; the first is back at 100, charged its original (no ratchet).
    third = _epoch(runtime, _COINS[:3])
    if read == "moved-against":
        third = reread(third, eth, against)
    cash = _bound(repository, decide(third, 2)).receipt.cash
    assert cash is not None
    amounts = (D("100.05"), charged)
    assert cash.prior_holds == tuple(
        replace(view, native_amount=amount)
        for view, amount in zip(stored.cash_holds, amounts, strict=True)
    )
    assert all(type(view.native_amount) is Decimal for view in cash.prior_holds)
    assert cash.held_native == Fraction(D("100.05")) + Fraction(charged)
    assert type(cash.held_native) is Fraction


_CANARY = CanaryFacts(
    active=True,
    evidence_venue=VenueId.BINANCE,
    risk_cap_fraction=Decimal("0.25"),
    max_positions_per_venue=1,
)


class _LastSafeBoxFacts:
    """GuardFactsSource stand-in: the last safe-box facts, read for their canary only."""

    def __init__(self, facts: GuardFacts) -> None:
        self._facts = facts

    def facts(self) -> GuardFacts:
        return self._facts


def test_paper_selects_and_binds_the_copied_safe_box_canary() -> None:
    """C3 implements C4's VirtualGuardSource: PAPER copies only the canary block (P4:1766)."""
    runtime = native_risk._runtime()
    owner, repository = _owner(runtime), runtime.clock_bundle.repository
    assert isinstance(owner, VirtualGuardSource)
    configuration = runtime.configuration
    assert configuration is not None
    selected = configuration.risk_selection()
    assert selected is not None
    max_age = selected.controls.facts_max_age_ns
    flat, _flat_origin = owner.snapshot()
    # The last safe-box facts: a halted, latched, fully used live book with a canary.
    live = replace(
        flat,
        halt=True,
        total_latch=True,
        open_count=7,
        headroom_total_usd=Decimal(1),
        venues={VenueId.BINANCE: replace(flat.venues[VenueId.BINANCE], canary=_CANARY)},
    )
    account = runtime.account.account(RiskBook.PAPER, VenueId.BINANCE)
    assert account is not None
    now = account.as_of_utc_ns + max_age // 2
    common: dict[str, Any] = {
        "live_ceilings": None,
        "virtual_guard": owner,
        "now_utc_ns": now,
        "max_age_ns": max_age,
    }
    copied = select_guard(
        RiskBook.PAPER,
        live_facts=_LastSafeBoxFacts(live),
        canary_other_venues=CanaryOtherVenues.PAUSE,
        **common,
    )
    absent = select_guard(RiskBook.PAPER, live_facts=None, **common)
    assert copied.note == "guard facts: PAPER"
    assert absent.note == "guard facts: PAPER (sbox unavailable)"
    assert copied.guard is not None
    assert copied.origin is not None
    assert copied.guard.venues[VenueId.BINANCE].canary == _CANARY
    assert copied.origin.canary_source is CanarySource.SBOX_LAST
    assert copied.origin.canary_other_venues is CanaryOtherVenues.PAUSE
    # No other live field crosses: the account facts are this root's own.
    assert (copied.guard.halt, copied.guard.total_latch) == (False, False)
    assert (copied.guard.open_count, copied.guard.headroom_total_usd) == (
        flat.open_count,
        flat.headroom_total_usd,
    )
    assert (copied.guard, copied.origin) == _derived(
        runtime,
        copied.guard.as_of_ns,
        canary=MappingProxyType({VenueId.BINANCE: _CANARY}),
        scope=CanaryOtherVenues.PAUSE,
    )
    assert absent.origin is not None
    assert absent.origin.canary_source is CanarySource.UNAVAILABLE
    # The commit re-derives with the declared canary and binds it.
    # With SI28's PAUSE the evidence venue trades at the canary cap (no policy blocks all).
    source = owner.guard_snapshot(
        MappingProxyType({VenueId.BINANCE: _CANARY}), CanaryOtherVenues.PAUSE
    )
    unit = _approved(runtime, _current_case(runtime, source))
    gates = unit.answer.verdict.gates
    assert gates is not None
    assert "guard facts: PAPER" in gates.notes
    assert "guard facts: PAPER (sbox unavailable)" not in gates.notes
    # L0 accepts a CIJ-named canary; the commit binds only the safe box's last one.
    twin = source[1].model_copy(update={"canary_source": CanarySource.CIJ})
    _refused(
        runtime,
        _approved(runtime, _current_case(runtime, (source[0], twin))),
        lambda: None,
        late=False,
    )
    result = _bound(repository, unit)
    assert not result.duplicate


def test_simulation_takes_no_safe_box_canary() -> None:
    runtime = native_risk._runtime(book=RiskBook.SIMULATION)
    owner = _owner(runtime)
    canary = MappingProxyType({VenueId.BINANCE: _CANARY})
    with pytest.raises(guard.PaperGuardUnavailable):
        owner.guard_snapshot(canary, None)
    with pytest.raises(guard.PaperGuardUnavailable):
        owner.guard_snapshot(None, CanaryOtherVenues.PAUSE)
    facts, origin = owner.snapshot()
    forged = (
        replace(
            facts,
            venues={VenueId.BINANCE: replace(facts.venues[VenueId.BINANCE], canary=_CANARY)},
        ),
        origin.model_copy(
            update={
                "canary_source": CanarySource.SBOX_LAST,
                "canary_other_venues": CanaryOtherVenues.PAUSE,
            }
        ),
    )
    unit = _approved(runtime, _current_case(runtime, forged))
    _refused(runtime, unit, lambda: None, late=False)


_STATIC_ETH = VirtualStaticPosition(
    held=make_position(
        symbol="ETHUSDT",
        quantity=D("1.000"),
        entry_price=D(100),
        liquidation_price=D(50),
        isolated_wallet=D(50),
        stop_price=D(95),
    ),
    contract_size=None,
    margin_usd_price=D(1),
    predicted_funding_rate=D(0),
    last_funding_rate=D(0),
)


def _static_runtime(
    static: tuple[VirtualStaticPosition, ...], monkeypatch: pytest.MonkeyPatch
) -> VirtualAccountRuntime:
    """native_risk._runtime whose pending configuration carries ``static`` (P4 PLAN:1141).

    The native factory seeds only the configured scalar; this scenario adds the rows
    where the factory copies its seed, without changing any factory signature.
    """
    original = vars(ctl_virtual)["copy_virtual_account_config"]
    assert original is copy_virtual_account_config

    def seeded(config: VirtualAccountConfig) -> VirtualAccountConfig:
        return copy_virtual_account_config(replace(config, static_positions=static))

    with monkeypatch.context() as patch:
        patch.setattr(ctl_virtual, "copy_virtual_account_config", seeded)
        return native_risk._runtime()


def test_static_book_guard_facts_carry_the_static_rows_and_bind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    static = (_STATIC_ETH,)
    runtime = _static_runtime(static, monkeypatch)
    owner, repository = _owner(runtime), runtime.clock_bundle.repository
    activation = owner.capture().activation
    assert activation is not None
    assert owner.capture().availability is guard.PaperGuardAvailability.ACTIVE
    # The activation, every read and every commit derive the same book: its static row too.
    original = activation.payload.facts
    assert original.open_count == 1
    assert (original, activation.payload.origin) == _derived(
        runtime, original.as_of_ns, static=static
    )
    facts, origin = owner.snapshot()
    assert facts.open_count == 1
    assert (facts, origin) == _derived(runtime, facts.as_of_ns, static=static)
    fee = Fraction(activation.payload.profile.ceilings.f_v[VenueId.BINANCE])
    assert Fraction(facts.gap_exposure_usd) == 50 + 2 * fee * 100
    account = runtime.account.account(RiskBook.PAPER, VenueId.BINANCE)
    assert account is not None
    assert [row.symbol for row in account.positions] == ["ETHUSDT"]
    epoch = _epoch(runtime, _COINS[:2])
    now = epoch.case[1].now_utc_ns
    flat = _approved(runtime, _entry(runtime, epoch, 0, _derived(runtime, now)))
    _refused(runtime, flat, lambda: None, late=False)
    current = _approved(runtime, _entry(runtime, epoch, 0, _derived(runtime, now, static=static)))
    result = _bound(repository, current)
    assert not result.duplicate
    assert len(result.receipt.ledger_after.items) == 1
    assert owner.snapshot()[0].open_count == 1


@pytest.mark.parametrize("failure", ["invalidated", "config-closed"])
def test_current_facts_need_a_usable_owned_clock_and_active_configuration(failure: str) -> None:
    runtime = native_risk._runtime()
    owner, repository = _owner(runtime), runtime.clock_bundle.repository
    if failure == "invalidated":
        repository.clock_source().invalidate()
        expected = guard.PaperGuardAvailability.ACTIVE
    else:
        configuration = runtime.configuration
        assert configuration is not None
        configuration.close(PaperConfigCloseReason.SOURCE_CHANGED)
        expected = guard.PaperGuardAvailability.UNAVAILABLE
    root = repository._capture_root()
    assert owner.capture().availability is expected
    with pytest.raises(guard.PaperGuardUnavailable):
        owner.snapshot()
    with pytest.raises(guard.PaperGuardUnavailable):
        owner.facts()
    assert repository._capture_root() is root


@pytest.mark.parametrize("sibling", ["clock", "market"])
def test_real_control_sibling_keeps_original_guard_financial_positive(sibling: str) -> None:
    runtime = native_risk._runtime()
    owner, repository = _owner(runtime), runtime.clock_bundle.repository
    original = owner.capture().activation
    assert original is not None
    # Decide while the owned clock is usable: an invalidated clock makes the
    # ephemeral account unreadable (D3). Commit itself reads no clock.
    unit = _approved(runtime)
    if sibling == "market":
        _source, hub, _streams = _same_bundle_market(runtime.clock_bundle)
        before = repository._capture_root()
        with prior._no_new_loader_or_clock_reads():
            hub.set_candle_source(None)
        after = repository._capture_root()
        _assert_only_market_changed(before, after)
    else:
        before = repository._capture_root()
        with prior._no_new_loader_or_clock_reads():
            repository.clock_source().invalidate()
        after = repository._capture_root()
        assert after is not before
        assert after.clock is not before.clock
        assert all(
            getattr(after, name) is getattr(before, name)
            for name in ("books", "receipts", "contexts", "records", "market")
        )
        assert after.head == before.head
    assert owner.capture().activation == original
    with prior._no_new_loader_or_clock_reads():
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is not None
    assert result.receipt.cash.requirement.native_amount == Decimal("100.05")
    assert len(result.receipt.ledger_after.items) == 1
    assert repository._capture_root().clock is after.clock
    assert repository._capture_root().market is after.market


def test_original_rejected_audit_stays_source_free_after_guard_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = native_risk._runtime()
    repository, owner = runtime.clock_bundle.repository, _owner(runtime)
    case = _current_case(runtime)
    _approved(runtime, case)
    rejected: FamilyCase = *case[:5], replace(case[5], downward_multipliers=(Decimal(0),))
    unit = _ordinary(repository, rejected)
    assert unit.answer.verdict.decision is VerdictDecision.REJECTED
    assert not unit.answer.verdict.dry_run
    assert unit.answer.approval is None
    assert unit.answer.protection_approval is None
    assert unit.context is None
    assert unit.reservation_spec is None
    owner.close(guard.PaperGuardCloseReason.CALLER_CLOSED)
    calls: list[str] = []

    def donated(*_args: Any, **_kwargs: Any) -> Any:
        calls.append("rejected audit")
        raise AssertionError("nonexecutable audit cannot consult original guard authority")

    with monkeypatch.context() as mutation, prior._no_new_loader_or_clock_reads():
        mutation.setattr(guard.PaperGuardOwner, "_check_guard_model", donated)
        mutation.setattr(guard.PaperGuardOwner, "_guard_current", donated)
        result = repository.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is None
    assert result.receipt.context is None
    assert not result.receipt.ledger_after.items
    assert calls == []


def test_importing_guard_does_not_install_operation_metadata() -> None:
    code = """
from trader.risk import memory_store as memory
from trader.risk import paper_guard
try:
    memory._READ_GUARD_COMMIT_OPERATIONS()
except memory.InvalidCommit:
    pass
else:
    raise AssertionError('import must not install runtime owner metadata')
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, timeout=30, check=False
    )
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b""


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_repeated_actual_owner_construction_keeps_same_metadata(book: RiskBook) -> None:
    first = native_risk._runtime(book=book)
    original = memory._READ_GUARD_COMMIT_OPERATIONS()
    assert first.guard is not None
    second = native_risk._runtime(book=book)
    assert second.guard is not None
    assert second.guard is not first.guard
    assert memory._READ_GUARD_COMMIT_OPERATIONS() is original
    memory._BIND_GUARD_COMMIT_OPERATIONS(*original)
    assert memory._READ_GUARD_COMMIT_OPERATIONS() is original


def test_first_concurrent_paper_and_simulation_owners_share_original_metadata() -> None:
    code = """
from threading import Barrier, Thread
from trader.risk import memory_store as memory
from trader.risk import paper_guard
from trader_domain.risk_intent import RiskBook
from tests.unit.ctl import test_native_risk_config_source as native_risk
try:
    memory._READ_GUARD_COMMIT_OPERATIONS()
except memory.InvalidCommit:
    pass
else:
    raise AssertionError('fresh process has no constructed guard owner yet')
start = Barrier(3)
answers, errors = [], []
def build(book):
    try:
        start.wait(timeout=15)
        runtime = native_risk._runtime(book=book)
        assert runtime.guard is not None
        answers.append((runtime, memory._READ_GUARD_COMMIT_OPERATIONS()))
    except BaseException as error:
        errors.append(type(error).__name__)
threads = [Thread(target=build, args=(book,), daemon=True)
           for book in (RiskBook.PAPER, RiskBook.SIMULATION)]
for thread in threads:
    thread.start()
start.wait(timeout=15)
for thread in threads:
    thread.join(timeout=15)
assert not any(thread.is_alive() for thread in threads)
assert errors == [], errors
assert len(answers) == 2
original = memory._READ_GUARD_COMMIT_OPERATIONS()
assert all(answer[1] is original for answer in answers)
assert {answer[0].genesis.book for answer in answers} == {RiskBook.PAPER, RiskBook.SIMULATION}
"""
    code = (
        "import sys\nsys.path.insert(0, "
        + repr(str(Path(__file__).resolve().parents[3]))
        + ")\n"
        + code
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, timeout=60, check=False
    )
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b""
