"""Historical risk previews use the real kernel, private book state and no writes.

These explicit injected facts prove the finite preview component, not native
source custody, a complete RiskGate or executable admission.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from typing import Any, cast

import pytest

from tests.unit.risk import test_stage_a as stage_a_fixtures
from tests.unit.risk.engine_support import entry_case, management_case
from tests.unit.risk.fakes import StaticAuthorities, StaticLeverage, StaticVirtualGuard
from tests.unit.risk.family_support import (
    FamilyCase,
    family_case,
    family_paper_account,
    family_spec,
)
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_account,
    make_inputs,
    make_pool,
    make_position,
    make_reservation,
    make_working_entry,
)
from tests.unit.risk.support import CLIENT_ORDER_ID, make_intent
from tests.unit.risk.test_engine_rules import protective
from tests.unit.risk.test_memory_store import _native_ledger
from tests.unit.risk.test_owned_clock_source import ControlledClock, ControlledSource, _config
from trader.risk import engine as app
from trader.risk import inputs as guard_inputs
from trader.risk.engine import PreviewPacket, PreviewSource, RiskEngine
from trader.risk.inputs import GuardSelection, NativeStageA, registered_authorities_of
from trader.risk.memory_store import AdmissionStamp, BookSnapshot, MemoryRiskRepository
from trader.risk.stage_a import DecisionBars
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import (
    AuthorityKind,
    AuthoritySide,
    GlobalSteps,
    RegisteredAuthority,
    VenueSteps,
)
from trader_domain.risk_book import RiskScope
from trader_domain.risk_ceilings import PaperAccount, PaperPool, PaperSteps, PaperVenueAccount
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import DerivedInputs, classify_effect, derive_inputs, evaluate
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import (
    ReservationLedger,
    ReservationSpec,
    empty_ledger,
    reservation_views,
    reserve,
)
from trader_domain.risk_state import RiskState, StateStatus
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

D = Decimal
APPROVED = {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}


@dataclass
class Source:
    """Declared read-only historical provider; packet has no state donation field."""

    case: FamilyCase
    change: Callable[[PreviewPacket], PreviewPacket] | None = None
    before: Callable[[], None] | None = None
    error: Exception | None = None
    entered: asyncio.Event | None = None
    release: asyncio.Event | None = None
    calls: int = 0
    seen_intent: TradeIntent | None = None
    seen_stamp: AdmissionStamp | None = None

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        self.calls += 1
        self.seen_intent, self.seen_stamp = intent, expected
        if self.before is not None:
            self.before()
        if self.entered is not None:
            self.entered.set()
        if self.release is not None:
            await self.release.wait()
        if self.error is not None:
            raise self.error
        packet = PreviewPacket(
            intent=intent,
            expected=expected,
            inputs=self.case[1],
            limits=self.case[2],
            policy=self.case[5],
            derived=self.case[4],
            stage_a=None,
        )
        return packet if self.change is None else self.change(packet)


@dataclass
class SelectingSource:
    """The declared provider under the R11-C4 rule: classify the request first, and only for
    a risk-increasing intent select the book's guard and compose its limit set."""

    case: FamilyCase
    virtual: StaticVirtualGuard
    leverage: StaticLeverage
    selections: list[GuardSelection] = field(default_factory=list)

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        inputs, base = self.case[1], self.case[5]
        limits: RiskLimitSet | None = None
        policy = None
        if classify_effect(intent, inputs) is IntentEffect.RISK_INCREASING:
            now, age = inputs.now_utc_ns, base.max_guard_age_ns
            selection = guard_inputs.select_guard(
                intent.book,
                live_ceilings=None,
                live_facts=None,
                virtual_guard=self.virtual,
                now_utc_ns=now,
                max_age_ns=age,
                virtual_leverage=self.leverage,
            )
            self.selections.append(selection)
            composed = guard_inputs.assemble_limits(
                intent.book, self.case[2], selection, self.case[3]
            )
            assert type(composed) is RiskLimitSet, composed
            limits = composed
            policy = replace(
                base,
                ceiling=selection.ceiling,
                guard=selection.guard,
                guard_origin=selection.origin,
                guard_leverage=selection.leverage_bound(
                    intent.instrument_key, now_utc_ns=now, max_age_ns=age
                ),
            )
        return PreviewPacket(
            intent=intent,
            expected=expected,
            inputs=inputs,
            limits=limits,
            policy=policy,
            derived=self.case[4],
            stage_a=None,
        )


@dataclass(frozen=True, slots=True)
class Witness:
    root: object
    snapshot: BookSnapshot
    clock_reads: tuple[tuple[str, int | None], ...]
    time_source_calls: int


def _world(
    case: FamilyCase,
    *,
    ledger: ReservationLedger | None = None,
    states: tuple[RiskState, ...] | None = None,
) -> tuple[MemoryRiskRepository, ControlledClock, ControlledSource]:
    clock = ControlledClock()
    time_source = ControlledSource(clock)
    repository = MemoryRiskRepository(
        states=(case[3],) if states is None else states,
        ledgers=(empty_ledger(case[0].book) if ledger is None else ledger,),
        clock_config=_config(clock, time_source),
    )
    clock.forbid = time_source.forbid = True
    return repository, clock, time_source


def _witness(
    repository: MemoryRiskRepository,
    clock: ControlledClock,
    time_source: ControlledSource,
) -> Witness:
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    return Witness(repository._capture_root(), snapshot, tuple(clock.trace), time_source.calls)


def _unchanged(
    before: Witness,
    repository: MemoryRiskRepository,
    clock: ControlledClock,
    time_source: ControlledSource,
) -> None:
    assert repository._capture_root() is before.root
    assert repository.read(RiskBook.PAPER) == before.snapshot
    assert tuple(clock.trace) == before.clock_reads == ()
    assert time_source.calls == before.time_source_calls == 0


def _preview(
    repository: MemoryRiskRepository, source: PreviewSource, intent: TradeIntent
) -> GateAnswer:
    answer = asyncio.run(RiskEngine(repository, source).dry_run(intent))
    assert answer.verdict.dry_run
    assert answer.verdict.reservation_id is None
    assert answer.approval is None
    assert answer.protection_approval is None
    return GateAnswer.model_validate(answer.model_dump())


def _hold_case(*, expired: bool = False) -> tuple[FamilyCase, ReservationLedger]:
    primary = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    other = family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL)
    case = family_case(primary, price=D(100), extra_specs=(other,), prices={"ETH": D(100)})
    original = make_reservation(
        symbol=other.symbol,
        quantity=D(".2"),
        entry_price=D(100),
        stop_price=D(99),
        margin=D(10),
        trade_ref=None,
        valid_until_utc_ns=NOW_UTC_NS - 1 if expired else NOW_UTC_NS + 1_000_000_000,
    )
    ledger = reserve(
        empty_ledger(original.book),
        ReservationSpec(original, RiskScope.of_venue(VenueId.BINANCE)),
    ).ledger
    inputs = case[1].model_copy(update={"reservations": reservation_views(ledger).views})
    return (case[0], inputs, *case[2:]), ledger


@pytest.mark.parametrize("kind", ["entry", "protection"])
def test_real_preview_matches_admitted_economics_and_has_no_write_path(
    kind: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = entry_case() if kind == "entry" else management_case()
    baseline = evaluate(*case)
    assert baseline.approval is not None or baseline.protection_approval is not None
    assert verify_approval(*case, baseline)
    repository, clock, time_source = _world(case)
    source = Source(case)
    before = _witness(repository, clock, time_source)
    writes: list[str] = []

    def forbidden(*_args: object, **_kwargs: object) -> Any:
        writes.append("forbidden write/allocation/entry lease")
        raise AssertionError("preview must not publish or allocate")

    monkeypatch.setattr(repository, "commit", forbidden)
    monkeypatch.setattr(repository, "admission", forbidden)
    monkeypatch.setattr(repository.clock_source(), "probe_once", forbidden)
    answer = _preview(repository, source, case[0])
    assert answer.verdict.decision in APPROVED
    omitted = {"dry_run", "reservation_id", "policy_hash"}
    assert answer.verdict.model_dump(exclude=omitted) == baseline.verdict.model_dump(
        exclude=omitted
    )
    assert writes == []
    assert source.calls == 1
    assert source.seen_intent is not case[0]
    assert source.seen_intent is not None
    assert source.seen_intent.protection is not None
    assert source.seen_intent.protection.stop is not None
    assert isinstance(source.seen_intent.protection.stop.trigger_price, D)
    if kind == "entry":
        assert isinstance(source.seen_intent.entry_price, D)
    _unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("blocked_scope", ["unrelated", "target"])
def test_state_comes_from_actual_repository_target_scope(blocked_scope: str) -> None:
    case = entry_case()
    assert evaluate(*case).approval is not None
    target = case[3]
    states: tuple[RiskState, ...]
    if blocked_scope == "target":
        states = (target.model_copy(update={"status": StateStatus.UNRESTORED}),)
    else:
        other = target.model_copy(
            update={
                "scope": RiskScope.of_venue(VenueId.BYBIT),
                "status": StateStatus.UNRESTORED,
            }
        )
        states = (other, target)
    repository, clock, time_source = _world(case, states=states)
    before = _witness(repository, clock, time_source)
    answer = _preview(repository, Source(case), case[0])
    if blocked_scope == "target":
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert RiskCode.STATE_NOT_RESTORED in answer.verdict.reason_codes
    else:
        assert answer.verdict.decision in APPROVED
    _unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("missing", ["limits", "policy", "derived"])
def test_missing_entry_dependency_stays_closed_without_invented_defaults(missing: str) -> None:
    case = entry_case()
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)

    def omit(packet: PreviewPacket) -> PreviewPacket:
        if missing == "limits":
            return replace(packet, limits=None)
        if missing == "policy":
            return replace(packet, policy=None)
        assert missing == "derived"
        return replace(packet, derived=None)

    source = Source(case, change=omit)
    answer = _preview(repository, source, case[0])
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.CALC_FAILURE in answer.verdict.reason_codes
    _unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("error", [ValueError("private-marker"), OSError("private-marker")])
def test_collection_failure_has_only_original_request_identity(error: Exception) -> None:
    case = entry_case()
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)
    answer = _preview(repository, Source(case, error=error), case[0])
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert answer.verdict.limit_set_hash is answer.verdict.derived_hash is None
    assert answer.verdict.valid_until_utc_ns is None
    assert "private-marker" not in answer.model_dump_json()
    assert answer.verdict.inputs_hash != content_hash(case[1])
    _unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("mismatch", ["stamp", "book", "intent"])
def test_packet_cannot_bind_another_view_or_request(mismatch: str) -> None:
    case = entry_case()
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)

    def changed(packet: PreviewPacket) -> PreviewPacket:
        if mismatch == "stamp":
            object.__setattr__(packet.expected, "revision", packet.expected.revision + 1)
            return packet
        if mismatch == "book":
            return replace(
                packet, inputs=packet.inputs.model_copy(update={"book": RiskBook.SIMULATION})
            )
        return replace(packet, intent=packet.intent.model_copy(update={"entry_price": D(83001)}))

    answer = _preview(repository, Source(case, change=changed), case[0])
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    _unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("action", ["CLOSE", "REDUCE", "CANCEL_ENTRY", "MOVE_PROTECTION"])
def test_minimal_reduction_bypasses_corrupt_entry_history_and_every_entry_reader(
    action: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = entry_case()
    intent = protective(action)
    inputs = make_inputs(
        accounts=(
            make_account(
                positions=(make_position(stop_price=D(81000)),),
                working_entries=(
                    make_working_entry(symbol="BTCUSDT", client_order_id=CLIENT_ORDER_ID),
                ),
            ),
        ),
        markets=(),
        instruments=(),
        fees=(),
        brackets=(),
    )
    case: FamilyCase = intent, inputs, *base[2:]
    # Genuine terminal/dispatched retained 1/3 cannot be projected to Decimal;
    # a preview of a valid own exit must never inspect this entry obligation.
    repository, clock, time_source = _world(case, ledger=_native_ledger(units=Fraction(1, 3)))
    before = _witness(repository, clock, time_source)
    source = Source(
        case, change=lambda packet: replace(packet, limits=None, policy=None, derived=None)
    )
    original_get = RiskInputs.__getattribute__
    forbidden_names = {
        "markets",
        "instruments",
        "fees",
        "brackets",
        "operating",
        "global_quality",
        "reservations",
        "outcomes",
        "venue_operating",
        "venue_authorizations",
        "coin_mappings",
    }
    attempts: list[str] = []

    def guarded(self: RiskInputs, name: str) -> Any:
        assert name not in forbidden_names, f"minimal reduction read entry field {name}"
        return original_get(self, name)

    def no_full_read(*_args: object, **_kwargs: object) -> Any:
        attempts.append("entry read")
        raise AssertionError("minimal reduction touched full state or H1")

    with monkeypatch.context() as local:
        local.setattr(repository, "read", no_full_read)
        local.setattr(app, "reservation_views", no_full_read)
        local.setattr(RiskInputs, "__getattribute__", guarded)
        answer = _preview(repository, source, intent)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.limit_set_hash is answer.verdict.derived_hash is None
    assert attempts == []
    _unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("action", ["CLOSE", "CANCEL_ENTRY"])
def test_reduction_still_requires_its_actual_own_object(action: str) -> None:
    base = entry_case()
    intent = protective(action)
    inputs = make_inputs(
        accounts=(make_account(),), markets=(), instruments=(), fees=(), brackets=()
    )
    case: FamilyCase = intent, inputs, *base[2:]
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)
    answer = _preview(repository, Source(case), intent)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.REDUCE_ONLY_REQUIRED in answer.verdict.reason_codes
    _unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("expired", [False, True])
def test_every_retained_hold_is_counted_without_expiry_or_mutation(*, expired: bool) -> None:
    case, ledger = _hold_case(expired=expired)
    assert len(reservation_views(ledger).views) == 1
    baseline = evaluate(*case)
    assert baseline.approval is not None
    assert verify_approval(*case, baseline)
    repository, clock, time_source = _world(case, ledger=ledger)
    before = _witness(repository, clock, time_source)
    answer = _preview(repository, Source(case), case[0])
    assert answer.verdict.decision in APPROVED
    assert answer.verdict.approved_quantity == baseline.verdict.approved_quantity
    assert before.snapshot.ledger.items[0].expired_at_ns is None
    _unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("change", ["drop", "quantity"])
def test_packet_cannot_omit_or_resize_the_actual_retained_hold(change: str) -> None:
    case, ledger = _hold_case(expired=True)
    repository, clock, time_source = _world(case, ledger=ledger)
    before = _witness(repository, clock, time_source)

    def changed(packet: PreviewPacket) -> PreviewPacket:
        rows = (
            ()
            if change == "drop"
            else (packet.inputs.reservations[0].model_copy(update={"quantity": D(".1")}),)
        )
        return replace(packet, inputs=packet.inputs.model_copy(update={"reservations": rows}))

    answer = _preview(repository, Source(case, change=changed), case[0])
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    _unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize("conflict", [False, True])
def test_unresolved_dispatched_or_conflicted_h1_refuses_before_evaluation(
    *,
    conflict: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = entry_case()
    ledger = _native_ledger(conflict=conflict, units=Fraction(1, 4) if conflict else Fraction(1, 2))
    projection = reservation_views(ledger)
    assert projection.blocks_new_increases
    assert projection.coverage_pending_ids
    if conflict:
        assert projection.conflict_ids
    inputs = case[1].model_copy(update={"reservations": projection.views})
    case = case[0], inputs, *case[2:]
    repository, clock, time_source = _world(case, ledger=ledger)
    before = _witness(repository, clock, time_source)
    calls: list[object] = []
    actual = evaluate

    def observed(*args: Any, **kwargs: Any) -> GateAnswer:
        calls.append(args)
        return actual(*args, **kwargs)

    monkeypatch.setattr(app, "evaluate", observed)
    answer = _preview(repository, Source(case), case[0])
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert calls == []
    _unchanged(before, repository, clock, time_source)


def test_genuine_clock_root_change_during_collection_cannot_hide_behind_same_stamp() -> None:
    case = entry_case()
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)

    def invalidate() -> None:
        repository.clock_source().invalidate()

    answer = _preview(repository, Source(case, before=invalidate), case[0])
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert repository._capture_root() is not before.root
    assert repository.read(RiskBook.PAPER) == before.snapshot
    assert repository.clock_source().capture().snapshot.invalidated
    assert clock.trace == []
    assert time_source.calls == 0


def test_genuine_post_evaluation_clock_winner_is_retained_and_preview_refuses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = entry_case()
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)
    actual = evaluate
    calls: list[GateAnswer] = []

    def observed(*args: Any, **kwargs: Any) -> GateAnswer:
        result = actual(*args, **kwargs)
        assert result.verdict.decision in APPROVED
        calls.append(result)
        repository.clock_source().invalidate()
        return result

    monkeypatch.setattr(app, "evaluate", observed)
    answer = _preview(repository, Source(case), case[0])
    assert len(calls) == 1
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert repository._capture_root() is not before.root
    assert repository.read(RiskBook.PAPER) == before.snapshot
    assert repository.clock_source().capture().snapshot.invalidated
    assert clock.trace == []
    assert time_source.calls == 0


def test_cancellation_propagates_and_leaves_no_committed_or_consumed_state() -> None:
    case = entry_case()
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)

    async def run() -> None:
        entered, release = asyncio.Event(), asyncio.Event()
        source = Source(case, entered=entered, release=release)
        task = asyncio.create_task(RiskEngine(repository, source).dry_run(case[0]))
        await asyncio.wait_for(entered.wait(), timeout=10)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert source.calls == 1
        assert not release.is_set()

    asyncio.run(run())
    _unchanged(before, repository, clock, time_source)


def test_mutating_provider_request_copy_cannot_redefine_the_private_original() -> None:
    case = entry_case()
    original_hash = content_hash(case[0])
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)

    def mutate(packet: PreviewPacket) -> PreviewPacket:
        assert packet.intent is not case[0]
        packet.intent.__dict__["entry_price"] = D(83001)
        return packet

    source = Source(case, change=mutate)
    answer = _preview(repository, source, case[0])
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert source.seen_intent is not None
    assert source.seen_intent.intent_id == case[0].intent_id
    assert content_hash(source.seen_intent) != original_hash == content_hash(case[0])
    _unchanged(before, repository, clock, time_source)


def test_provider_detached_state_and_h1_mutation_cannot_donate_a_book_view() -> None:
    case, ledger = _hold_case()
    repository, clock, time_source = _world(case, ledger=ledger)
    before = _witness(repository, clock, time_source)

    def mutate_own_read() -> None:
        exposed = repository.read(RiskBook.PAPER)
        assert exposed is not None
        exposed.states[0].__dict__["status"] = StateStatus.UNRESTORED
        exposed.ledger.items[0].spec.original.__dict__["quantity"] = D(999)

    answer = _preview(repository, Source(case, before=mutate_own_read), case[0])
    assert answer.verdict.decision in APPROVED
    _unchanged(before, repository, clock, time_source)


def test_invalid_retained_stage_a_cannot_silently_replace_the_declared_graph() -> None:
    case = entry_case()
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)
    source = Source(
        case, change=lambda packet: replace(packet, stage_a=cast("NativeStageA", object()))
    )
    answer = _preview(repository, source, case[0])
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    _unchanged(before, repository, clock, time_source)


# Re-export the existing pytest fixture under an unambiguous local name. Its
# module-scoped 2160-hour/400-day BTC+ETH originals are computed once and reused.
stage_a_original = stage_a_fixtures.original


@dataclass(frozen=True, slots=True)
class _HistoricalAssociation:
    original: stage_a_fixtures._Fixture
    retained: NativeStageA
    alternate: DerivedInputs


@pytest.fixture(scope="module")
def historical_association(stage_a_original: stage_a_fixtures._Fixture) -> _HistoricalAssociation:
    """Keep real derived values from the existing explicit historical originals."""
    original = stage_a_original
    case = original.case
    references = tuple((row.key, row.key) for row in original.series)
    actual = derive_inputs(
        original.series,
        decision_bars=original.decision_bars,
        timeframe=Timeframe.H1,
        clock=original.bar_clock,
        method=case[5].method,
        instrument_references=dict(references),
    )
    assert actual == case[4]
    retained = NativeStageA(
        series=original.series,
        decision_bars=tuple(
            DecisionBars(key=key, bars=bars) for key, bars in original.decision_bars.items()
        ),
        instrument_references=references,
        mappings=case[1].coin_mappings,
        bar_clock=original.bar_clock,
        timeframe=Timeframe.H1,
        method=case[5].method,
        derived=actual,
        now_utc_ns=case[1].now_utc_ns,
    )
    # A second genuine computation changes only the original BTC decision-bar
    # ranges. It is not an invented DerivedInputs/hash or a patched calculator.
    decision = dict(original.decision_bars)
    key = original.series[0].key
    decision[key] = tuple(replace(bar, high=bar.high + D(".02")) for bar in decision[key])
    alternate = derive_inputs(
        original.series,
        decision_bars=decision,
        timeframe=Timeframe.H1,
        clock=original.bar_clock,
        method=case[5].method,
        instrument_references=dict(references),
    )
    assert alternate.derived_hash != actual.derived_hash
    assert alternate.cvar_model == actual.cvar_model
    assert alternate.scenario_set_hash == actual.scenario_set_hash
    assert alternate.instrument(key) is not None
    assert actual.instrument(key) is not None
    assert alternate.instrument(key) != actual.instrument(key)
    return _HistoricalAssociation(original, retained, alternate)


@pytest.mark.parametrize("separate_derived", [False, True])
def test_optional_stage_a_retains_real_historical_preview_math_without_authority(
    historical_association: _HistoricalAssociation,
    *,
    separate_derived: bool,
) -> None:
    """A valid association uses original math and still returns no executable object."""
    original, retained = historical_association.original, historical_association.retained
    case = original.case
    baseline = evaluate(*case)
    assert baseline.approval is not None
    assert verify_approval(*case, baseline)
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)
    source = Source(
        case,
        change=lambda packet: replace(
            packet, stage_a=retained, derived=case[4] if separate_derived else None
        ),
    )
    answer = _preview(repository, source, case[0])
    assert answer.verdict.decision in APPROVED
    assert answer.verdict.derived_hash == retained.derived.derived_hash == case[4].derived_hash
    omitted = {"dry_run", "reservation_id", "policy_hash"}
    assert answer.verdict.model_dump(exclude=omitted) == baseline.verdict.model_dump(
        exclude=omitted
    )
    assert source.calls == 1
    _unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize(
    "mismatch", ["now", "timeframe", "method", "mapping-missing", "mapping-content", "derived"]
)
def test_optional_stage_a_rejects_misassociated_originals_before_kernel_evaluation(
    historical_association: _HistoricalAssociation,
    mismatch: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Change one actual packet association, with a positive control from the same originals."""
    original, retained = historical_association.original, historical_association.retained
    case = original.case
    baseline = evaluate(*case)
    assert baseline.approval is not None
    assert verify_approval(*case, baseline)
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)
    calls: list[object] = []
    actual_evaluate = evaluate

    def observed(*args: Any, **kwargs: Any) -> GateAnswer:
        calls.append(args)
        return actual_evaluate(*args, **kwargs)

    def changed(packet: PreviewPacket) -> PreviewPacket:
        stage = retained
        inputs = packet.inputs
        derived = packet.derived
        if mismatch == "now":
            stage = replace(stage, now_utc_ns=retained.now_utc_ns + 1)
        elif mismatch == "timeframe":
            stage = replace(stage, timeframe=Timeframe.M15)
        elif mismatch == "method":
            # The original helper changes only kelly_recent_trades. Even a
            # method difference inactive in these statistics cannot disappear.
            stage = replace(stage, method=stage_a_fixtures._inactive_method(original))
        elif mismatch in {"mapping-missing", "mapping-content"}:
            # ETH is retained in Stage A but unused by this BTC-only flat book.
            # Omitting/changing it would not be caught just by entry-key gates.
            key = retained.mappings[-1].key
            rows = tuple(
                row.model_copy(update={"multiplier": D(10)}) if row.key == key else row
                for row in inputs.coin_mappings
                if not (mismatch == "mapping-missing" and row.key == key)
            )
            inputs = inputs.model_copy(update={"coin_mappings": rows})
        else:
            assert mismatch == "derived"
            derived = historical_association.alternate
        return replace(packet, inputs=inputs, stage_a=stage, derived=derived)

    monkeypatch.setattr(app, "evaluate", observed)
    source = Source(case, change=changed)
    answer = _preview(repository, source, case[0])
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert answer.verdict.derived_hash is None
    assert answer.verdict.gates is not None
    assert any("DRY_RUN_FAULT/evaluation" in note for note in answer.verdict.gates.notes)
    assert calls == []
    assert source.calls == 1
    _unchanged(before, repository, clock, time_source)


# --- R11-C4: the book-selected guard reaches the preview (M2, decision D7) -------------------


def _paper_guard(
    case: FamilyCase,
    authorities: StaticAuthorities | None,
    *,
    account: PaperAccount | None = None,
) -> StaticVirtualGuard:
    """The flat 10,000 USD PAPER book of the case as its own virtual guard."""
    policy = case[5]
    assert policy.ceiling is not None
    if account is None:
        account = PaperAccount(
            book=RiskBook.PAPER,
            venues=(
                PaperVenueAccount(
                    venue=VenueId.BINANCE,
                    pools=(
                        PaperPool(
                            pool_id="USD_M:USDT",
                            wallet_balance=D(10_000),
                            margin_balance=D(10_000),
                            usd_price=D(1),
                        ),
                    ),
                    positions=(),
                    pending_entries=(),
                    day_start_equity_usd=D(10_000),
                    hwm_nav=D(1),
                    nav_units=D(10_000),
                    reference_capital_usd=D(10_000),
                    fast_realized_pnl_usd=D(0),
                ),
            ),
            as_of_ns=NOW_UTC_NS,
            facts_seq=1,
            registered_authorities=registered_authorities_of(authorities),
        )
    else:
        account = replace(account, registered_authorities=registered_authorities_of(authorities))
    steps = PaperSteps(
        venues={
            VenueId.BINANCE: VenueSteps(
                risk_per_trade=D(".005"), daily_loss=D(".1"), drawdown=D(".15"), last_up_ns=None
            )
        },
        fast=GlobalSteps(fast=D(".02"), last_up_ns=None),
    )
    return StaticVirtualGuard(account=account, view=policy.ceiling, steps=steps)


def _leverage(case: FamilyCase) -> StaticLeverage:
    bound = case[5].guard_leverage
    assert bound is not None
    return StaticLeverage({bound.key: bound})


@pytest.mark.parametrize("registered", [False, True], ids=["none-injected", "injected"])
def test_ai_origin_paper_entry_needs_an_authority_registered_in_its_own_virtual_guard(
    *, registered: bool
) -> None:
    """D7: no AuthoritySource is injected until the brain journal exists, so an AI-origin PAPER
    entry is REJECTED NO_BRAIN_AUTHORITY; the same request passes once one is registered."""
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    price = D(100)
    pools = (make_pool(),)
    case = family_case(spec, price=price, pools=pools)
    inputs, policy = case[1], case[5]
    expiry = inputs.now_utc_ns + policy.authority_margin_ns + 1_000_000_000
    intent = make_intent(
        entry_price="100",
        invalidation_price=None,
        sizing={"basis": "NOTIONAL_FRACTION", "value": "0.01"},
        authority_valid_until_utc_ns=expiry,
        protection={
            "stop": {"trigger_price": "99", "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
    )
    assert intent.authority_ref is not None
    authority = RegisteredAuthority(
        kind=AuthorityKind.PLAN,
        symbols=(intent.symbol,),
        families=(),
        excluded_symbols=(),
        exclude_venues=(),
        sides=(AuthoritySide.LONG,),
        size_factor=D(1),
        valid_until_utc_ns=expiry,
    )
    authorities = StaticAuthorities({intent.authority_ref: authority}) if registered else None
    case = (intent, *case[1:])
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)
    fresh_account = family_paper_account(
        pools, coin_prices={spec.base_asset: price}, paper_positions=()
    )
    source = SelectingSource(
        case, _paper_guard(case, authorities, account=fresh_account), _leverage(case)
    )
    answer = _preview(repository, source, intent)
    assert len(source.selections) == 1
    selection = source.selections[0]
    assert selection.note == "guard facts: PAPER (sbox unavailable)"
    assert selection.guard is not None
    assert (intent.authority_ref in selection.guard.registered_authorities) is registered
    if registered:
        assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
        assert answer.verdict.approved_quantity == D(1)
    else:
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.verdict.reason_codes == (RiskCode.NO_BRAIN_AUTHORITY,)
    _unchanged(before, repository, clock, time_source)


def test_a_reduction_never_selects_a_guard_and_an_entry_selects_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """What this proves: RiskEngine.dry_run APPROVES a CLOSE reduction whose packet carries no
    limit set and no policy (limits=None, policy=None) while the book's guard is unavailable,
    so the collector may skip select_guard for a reduction (INV-20; PLAN section 7 unknown).

    What it does NOT prove: the classify-first branch lives in the test provider
    ``SelectingSource``, and no production code calls select_guard yet, so "a reduction never
    calls select_guard" holds here by construction. VERIFICATION DEBT for task R11-C5 (P4-10):
    tests/unit/risk/test_collector.py repeats this against the production RiskCollector, with a
    spy on select_guard and assemble_limits, every guard source forbidden, and CLOSE and REDUCE
    reductions on every book.
    """
    calls: list[RiskBook] = []
    actual = guard_inputs.select_guard

    def spy(book: RiskBook, **kwargs: Any) -> GuardSelection:
        calls.append(book)
        return actual(book, **kwargs)

    monkeypatch.setattr(guard_inputs, "select_guard", spy)
    base = entry_case()
    intent = protective("CLOSE")
    inputs = make_inputs(
        accounts=(make_account(positions=(make_position(stop_price=D(81000)),)),),
        markets=(),
        instruments=(),
        fees=(),
        brackets=(),
    )
    reduction: FamilyCase = intent, inputs, *base[2:]
    repository, clock, time_source = _world(reduction)
    before = _witness(repository, clock, time_source)
    unavailable = _paper_guard(base, None)
    unavailable.available = False
    source = SelectingSource(reduction, unavailable, StaticLeverage())
    answer = _preview(repository, source, intent)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert calls == []
    assert source.selections == []
    assert unavailable.canaries == []
    _unchanged(before, repository, clock, time_source)
    # Positive control: the same spy sees the entry of the same book select its guard.
    repository, clock, time_source = _world(base)
    entry_source = SelectingSource(base, _paper_guard(base, None), _leverage(base))
    entry = _preview(repository, entry_source, base[0])
    assert entry.verdict.decision in APPROVED, entry.verdict.reason_codes
    assert calls == [RiskBook.PAPER]
