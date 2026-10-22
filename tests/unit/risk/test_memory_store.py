"""Atomic memory units (reserve on commit; lifecycle and expiry by CAS); no durable claim."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from threading import Barrier
from typing import Any, cast

import pytest

from tests.unit.risk.engine_support import management_case
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.gate_support import approved_case
from tests.unit.risk.input_support import make_fees, make_pool, make_reservation
from tests.unit.risk.support import TRADE_ID, make_intent
from trader.risk import memory_store
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.memory_store import (
    AdmissionStamp,
    BookSnapshot,
    Committed,
    ContextBinding,
    EvaluationRequest,
    InvalidCommit,
    LifecycleApplied,
    MemoryRiskRepository,
    PreparedDecision,
    RequestConflict,
    Stale,
)
from trader.risk.reservations import (
    Dispatch,
    Fill,
    LifecycleEvent,
    Revoke,
    Terminal,
    Unknown,
    reservation_spec_from_context,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ClockOffsetPolicy, ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import ReservationView, RiskInputs
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_ports import AuditWriteError, GateAnswer
from trader_domain.risk_records import GENESIS_HASH, RiskCheckRecord, plain_object
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationFaultCode,
    ReservationLedger,
    ReservationPhase,
    ReservationProjectionError,
    ReservationSpec,
    apply_fill,
    confirm_terminal,
    empty_ledger,
    mark_dispatched,
    reservation_views,
    reserve,
)
from trader_domain.risk_state import RiskState, StateStatus, to_record
from trader_domain.risk_verdict import VerdictDecision, check_record
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

D = Decimal
RELEASE = "d" * 64  # Synthetic explicit fixture reference, not a measured release.


class _ForgedJsonKey(StrEnum):
    SYMBOL = "symbol"


class _NoClockProbe:
    """Captured-budget fixtures never collect new exchange-time evidence."""

    async def server_time_ms(self) -> int:
        raise AssertionError("this captured-budget fixture must not probe a time source")


def _clock_config() -> OwnedClockConfig:
    return OwnedClockConfig(
        source=VenueId.BINANCE,
        policy=ClockOffsetPolicy(),
        clock=ManualClock(1_700_000_000_000_000_000),
        time_source=_NoClockProbe(),
    )


def _case(identity: int = 1) -> FamilyCase:
    case = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100), notional=D(100)
    )
    intent = TradeIntent.model_validate(
        {**plain_object(case[0]), "strategy_version_id": f"brk_vol@v1.2#{identity:08x}"}
    )
    return intent, *case[1:5], replace(case[5], reservation_id=f"memory-{identity}")


def _repo(case: FamilyCase, ledger: ReservationLedger | None = None) -> MemoryRiskRepository:
    return MemoryRiskRepository(
        states=(case[3],),
        ledgers=(empty_ledger(case[0].book) if ledger is None else ledger,),
        clock_config=_clock_config(),
    )


def _snapshot(repo: MemoryRiskRepository, book: RiskBook = RiskBook.PAPER) -> BookSnapshot:
    result = repo.read(book)
    assert result is not None
    return result


def _unit(
    repo: MemoryRiskRepository,
    case: FamilyCase,
    updates: tuple[RiskState, ...] = (),
) -> PreparedDecision:
    snapshot = _snapshot(repo, case[0].book)
    answer = approved_case(case)
    previous = snapshot.stamp.audit_head
    records: list[memory_store.AuditItem] = []
    for state in updates:
        record = to_record(state, at_utc_ns=case[1].now_utc_ns, prev_hash=previous)
        records.append(record)
        previous = record.record_hash
    context = DecisionContextV2.capture(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=case[5].guard,
        expected_answer=answer,
        release_sha256=RELEASE,
        record_prev_hash=previous,
        record_at_utc_ns=case[1].now_utc_ns,
    )
    final = context.cited_record()
    records.append(final)
    spec = reservation_spec_from_context(
        context.to_bytes(),
        expected_context_hash=context.context_hash,
        expected_release_sha256=RELEASE,
        expected_record_bytes=final.to_json().encode("ascii"),
    )
    proposed = reserve(snapshot.ledger, spec).ledger
    return PreparedDecision(
        EvaluationRequest(case[0]),
        snapshot.stamp,
        answer,
        updates,
        tuple(records),
        ContextBinding(context.to_bytes(), context.context_hash, RELEASE, final.record_hash),
        spec,
        proposed,
    )


def _close_case(book: RiskBook = RiskBook.PAPER, identity: int = 1) -> FamilyCase:
    original = management_case()
    intent = make_intent(
        book=book,
        strategy_version_id=f"brk_vol@v1.2#{identity:08x}",
        action="CLOSE",
        trade_ref=TRADE_ID,
        order_kind="MARKET",
        entry_price=None,
        time_in_force=None,
        sizing=None,
        protection=None,
        invalidation_price=None,
        leverage_request=None,
        margin_type_pref=None,
        timeframe=None,
    )
    inputs = original[1].model_copy(update={"book": book})
    state = RiskState.start(
        book=book,
        scope=original[3].scope,
        equity=D(10_000),
        durable=False,
        now_ns=inputs.now_utc_ns,
    )
    return intent, inputs, original[2], state, original[4], original[5]


def _close(repo: MemoryRiskRepository, case: FamilyCase) -> PreparedDecision:
    snapshot = _snapshot(repo, case[0].book)
    answer = evaluate(*case)
    assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict.reason_codes
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.approval is None
    assert answer.protection_approval is None
    final = check_record(
        case[0], answer.verdict, prev_hash=snapshot.stamp.audit_head, at_utc_ns=case[1].now_utc_ns
    )
    return PreparedDecision(
        EvaluationRequest(case[0]),
        snapshot.stamp,
        answer,
        (),
        (final,),
        None,
        None,
        snapshot.ledger,
    )


def _native_ledger(*, conflict: bool = False, units: Fraction | None = None) -> ReservationLedger:
    original = make_reservation(quantity=D("1.25"), margin=D("100.25"))
    spec = ReservationSpec(original, RiskScope.of_venue(VenueId.BINANCE))
    ledger = reserve(empty_ledger(original.book), spec).ledger
    binding = OrderBinding(original.book, original.key, original.trade_ref, "memory-client")
    sent = ReservationEvent(ReservationEventKind.DISPATCH, "send", binding, None, "a" * 64)
    ledger = mark_dispatched(ledger, original.reservation_id, sent).ledger
    terminal = ReservationEvent(
        ReservationEventKind.TERMINAL,
        "terminal",
        binding,
        Fraction(1, 3) if units is None else units,
        "b" * 64,
    )
    ledger = confirm_terminal(ledger, original.reservation_id, terminal).ledger
    if conflict:
        fill = ReservationEvent(
            ReservationEventKind.FILL, "fill", binding, Fraction(1, 2), "c" * 64
        )
        ledger = apply_fill(ledger, original.reservation_id, fill).ledger
    return ledger


def _ordinary(
    repo: MemoryRiskRepository, case: FamilyCase, *, full_context: bool = False
) -> PreparedDecision:
    """Actual non-entry answer; context is optional only when no executable increase exists."""
    snapshot = _snapshot(repo, case[0].book)
    answer = evaluate(*case)
    binding = None
    if full_context:
        context = DecisionContextV2.capture(
            *case,
            original_ceiling=case[5].ceiling,
            original_guard=case[5].guard,
            expected_answer=answer,
            release_sha256=RELEASE,
            record_prev_hash=snapshot.stamp.audit_head,
            record_at_utc_ns=case[1].now_utc_ns,
        )
        final = context.cited_record()
        binding = ContextBinding(
            context.to_bytes(), context.context_hash, RELEASE, final.record_hash
        )
    else:
        final = check_record(
            case[0],
            answer.verdict,
            prev_hash=snapshot.stamp.audit_head,
            at_utc_ns=case[1].now_utc_ns,
        )
    return PreparedDecision(
        EvaluationRequest(case[0]),
        snapshot.stamp,
        answer,
        (),
        (final,),
        binding,
        None,
        snapshot.ledger,
    )


def test_real_rejected_nondry_answer_commits_without_inventing_a_hold() -> None:
    case = _case()
    approved_case(case)
    rejected = (*case[:5], replace(case[5], downward_multipliers=(D(0),)))
    repo = _repo(rejected)
    unit = _ordinary(repo, rejected)
    assert unit.answer.verdict.decision is VerdictDecision.REJECTED
    assert not unit.answer.verdict.dry_run
    assert unit.answer.approval is None
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    assert result.receipt.ledger_after == unit.proposed_ledger
    assert not result.receipt.ledger_after.items
    assert repo.load_context(unit.records[-1].record_hash) is None


def test_actual_approved_dry_run_cannot_publish_any_component() -> None:
    case = _case()
    approved_case(case)
    dry = (*case[:5], replace(case[5], dry_run=True))
    repo = _repo(dry)
    unit = _ordinary(repo, dry, full_context=True)
    assert unit.answer.verdict.decision in {
        VerdictDecision.APPROVED,
        VerdictDecision.APPROVED_CLIPPED,
    }
    assert unit.answer.verdict.dry_run
    before = _snapshot(repo)
    with pytest.raises(InvalidCommit, match="dry runs never commit"):
        repo.commit(unit)
    assert _snapshot(repo) == before
    assert repo.lookup(unit.request) is None
    assert repo.load_context(unit.records[-1].record_hash) is None


def test_real_protection_widening_requires_context_but_never_an_entry_spec() -> None:
    case = management_case()
    repo = _repo(case)
    unit = _ordinary(repo, case, full_context=True)
    assert unit.answer.verdict.decision is VerdictDecision.APPROVED
    assert unit.answer.protection_approval is not None
    assert unit.answer.approval is None
    assert unit.answer.verdict.effect is IntentEffect.RISK_INCREASING
    assert unit.reservation_spec is None
    before = _snapshot(repo)
    with pytest.raises(InvalidCommit, match="require full v2"):
        repo.commit(replace(unit, context=None))
    assert _snapshot(repo) == before
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    assert result.receipt.ledger_after == before.ledger
    assert not _snapshot(repo).ledger.items


@pytest.mark.parametrize("conflict", [False, True])
def test_executable_increase_cannot_ignore_native_pending_or_conflict_hold(conflict: bool) -> None:
    case = _case()
    approved_case(case)
    ledger = _native_ledger(conflict=conflict, units=Fraction(1, 4))
    assert reservation_views(ledger).blocks_new_increases
    repo = _repo(case, ledger)
    unit = _unit(repo, case)
    before = _snapshot(repo)
    with pytest.raises(InvalidCommit, match="unresolved H1 commitments"):
        repo.commit(unit)
    assert _snapshot(repo) == before
    assert repo.lookup(unit.request) is None


def test_executable_increase_refuses_nonterminating_native_projection() -> None:
    case = _case()
    approved_case(case)
    ledger = _native_ledger()
    with pytest.raises(ReservationProjectionError, match="no terminating decimal"):
        reservation_views(ledger)
    repo = _repo(case, ledger)
    unit = _unit(repo, case)
    before = _snapshot(repo)
    with pytest.raises(InvalidCommit, match="local binding"):
        repo.commit(unit)
    assert _snapshot(repo) == before
    assert repo.lookup(unit.request) is None


@pytest.mark.parametrize("mode", ["reduction", "rejection", "protection"])
def test_nonentry_answer_cannot_attach_even_a_valid_entry_spec(mode: str) -> None:
    entry = _case()
    entry_repo = _repo(entry)
    spec = _unit(entry_repo, entry).reservation_spec
    assert spec is not None
    if mode == "reduction":
        case = _close_case()
    elif mode == "rejection":
        case = (*entry[:5], replace(entry[5], downward_multipliers=(D(0),)))
    else:
        case = management_case()
    repo = _repo(case)
    unit = _ordinary(repo, case, full_context=mode == "protection")
    before = _snapshot(repo)
    with pytest.raises(InvalidCommit, match="exactly one reservation"):
        repo.commit(replace(unit, reservation_spec=spec))
    assert _snapshot(repo) == before


def test_entry_payload_cannot_omit_its_reservation_spec() -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    with pytest.raises(InvalidCommit, match="exactly one reservation"):
        repo.commit(replace(unit, reservation_spec=None))
    assert repo.lookup(unit.request) is None
    assert not _snapshot(repo).ledger.items


def test_genuine_entry_commits_one_complete_unit_and_independent_context_anchor() -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.before == unit.expected
    assert result.receipt.after.revision == 1
    assert result.receipt.ledger_after == unit.proposed_ledger
    assert result.receipt.answer == unit.answer
    assert result.receipt.records == unit.records
    anchor = repo.load_context(unit.records[-1].record_hash)
    assert anchor is not None
    assert unit.context is not None
    decoded = DecisionContextV2.from_bytes(
        anchor.context_bytes, expected_context_hash=anchor.context_hash
    )
    replayed = decoded.replay(
        expected_context_hash=anchor.context_hash,
        expected_release_sha256=anchor.release_sha256,
        expected_record_bytes=anchor.record_bytes,
    )
    assert replayed.answer == unit.answer
    assert len(_snapshot(repo).ledger.items) == 1
    assert repo.is_durable() is False


def test_original_request_retry_precedes_stale_cas_and_never_renews_result() -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    first = repo.commit(unit)
    assert isinstance(first, Committed)
    second_case = _close_case(identity=2)
    assert isinstance(repo.commit(_close(repo, second_case)), Committed)
    before = _snapshot(repo)
    retried = repo.commit(unit)
    assert isinstance(retried, Committed)
    assert retried.duplicate
    assert retried.receipt == first.receipt
    assert retried.receipt.after.audit_head != before.stamp.audit_head
    assert _snapshot(repo) == before


def test_valid_changed_content_under_same_deterministic_key_is_direct_conflict() -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    assert isinstance(repo.commit(unit), Committed)
    changed = TradeIntent.model_validate(
        {**plain_object(case[0]), "created_utc_ns": case[0].created_utc_ns + 1}
    )
    assert changed.intent_id == case[0].intent_id
    assert canonical_bytes(plain_object(changed)) != canonical_bytes(plain_object(case[0]))
    before = _snapshot(repo)
    with pytest.raises(RequestConflict):
        repo.lookup(EvaluationRequest(changed))
    with pytest.raises(RequestConflict):
        repo.commit(replace(unit, request=EvaluationRequest(changed)))
    assert _snapshot(repo) == before


@pytest.mark.parametrize("forgery", ["extra", "enum-string", "nested-price-string", "bool-time"])
def test_public_wire_copy_rejects_raw_graph_coercion_or_erased_extra(forgery: str) -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    intent = unit.request.intent
    if forgery == "extra":
        vars(intent)["unregistered_field"] = 1
    elif forgery == "enum-string":
        object.__setattr__(intent, "book", "PAPER")
    elif forgery == "bool-time":
        object.__setattr__(intent, "created_utc_ns", True)
    else:
        assert intent.protection is not None
        assert intent.protection.stop is not None
        object.__setattr__(intent.protection.stop, "trigger_price", "99")
    before = _snapshot(repo)
    with pytest.raises(InvalidCommit, match="domain fields"):
        repo.commit(unit)
    assert _snapshot(repo) == before


def test_public_wire_copy_rejects_strenum_json_key_normalization() -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    final = cast("RiskCheckRecord", unit.records[-1])
    value = final.intent.pop("symbol")
    final.intent[_ForgedJsonKey.SYMBOL] = value
    before = _snapshot(repo)
    with pytest.raises(AuditWriteError, match="invalid decision audit batch"):
        repo.commit(unit)
    assert _snapshot(repo) == before
    assert repo.lookup(unit.request) is None


@pytest.mark.parametrize("field", ["entry_price", "stop_price", "direction", "quantity", "ttl"])
def test_bound_spec_mismatch_cannot_publish_even_with_valid_reconstructed_proposal(
    field: str,
) -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    assert unit.reservation_spec is not None
    raw = unit.reservation_spec.original.model_dump()
    values: dict[str, object] = {
        "entry_price": D(101),
        "stop_price": D(98),
        "direction": PositionDirection.SHORT,
        "quantity": D("1.001"),
        "ttl": unit.reservation_spec.original.valid_until_utc_ns + 1,
    }
    raw["valid_until_utc_ns" if field == "ttl" else field] = values[field]
    spec = ReservationSpec(ReservationView.model_validate(raw), unit.reservation_spec.scope)
    proposed = reserve(_snapshot(repo).ledger, spec).ledger
    before = _snapshot(repo)
    with pytest.raises(InvalidCommit, match="reservation identity"):
        repo.commit(replace(unit, reservation_spec=spec, proposed_ledger=proposed))
    assert _snapshot(repo) == before


def test_self_consistent_genuine_context_for_wrong_local_state_is_refused() -> None:
    case = _case()
    good = _repo(case)
    assert isinstance(good.commit(_unit(good, case)), Committed)
    latched = case[3].model_copy(update={"day": case[3].day.model_copy(update={"latched": True})})
    repo = MemoryRiskRepository(
        states=(latched,), ledgers=(empty_ledger(case[0].book),), clock_config=_clock_config()
    )
    unit = _unit(repo, case)  # actual approved context is valid for its fresh, wrong pre-state
    with pytest.raises(InvalidCommit, match="local CAS state slot"):
        repo.commit(unit)
    assert _snapshot(repo).states[0].day.latched
    assert not _snapshot(repo).ledger.items


def test_same_identity_but_wrong_margin_cannot_replace_full_factory_spec() -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    assert unit.reservation_spec is not None
    original = unit.reservation_spec.original
    altered = ReservationView.model_validate(
        {**plain_object(original), "margin": original.margin + D(1)}
    )
    assert altered.reservation_id == original.reservation_id
    assert altered.intent_id == original.intent_id
    assert altered.margin != original.margin
    spec = ReservationSpec(altered, unit.reservation_spec.scope)
    proposed = reserve(_snapshot(repo).ledger, spec).ledger
    before = _snapshot(repo)
    with pytest.raises(InvalidCommit, match="full verified entry spec"):
        repo.commit(replace(unit, reservation_spec=spec, proposed_ledger=proposed))
    assert _snapshot(repo) == before
    assert repo.lookup(unit.request) is None
    assert repo.load_context(unit.records[-1].record_hash) is None


def test_full_base_reservations_are_bound_without_omitting_undispatched_hold() -> None:
    # The prior positive hold is owned by an ACTUAL commit, not caller-seeded
    # cash authority. Both contexts contain the same complete financial arrays.
    first = _fee_boundary_case("BTC", available=D("1000.5"), identity=1)
    repo = _repo(first)
    assert isinstance(repo.commit(_unit(repo, first)), Committed)
    ledger = _snapshot(repo).ledger
    second = _fee_boundary_case("ETH", available=D("1000.5"), identity=2)
    case = second[0], second[1], second[2], _snapshot(repo).states[0], second[4], second[5]
    omitted = _unit(repo, case)
    with pytest.raises(InvalidCommit, match="complete base book reservations"):
        repo.commit(omitted)
    corrected = (
        case[0],
        case[1].model_copy(update={"reservations": reservation_views(ledger).views}),
        *case[2:],
    )
    unit = _unit(repo, corrected)
    assert isinstance(repo.commit(unit), Committed)
    assert len(_snapshot(repo).ledger.items) == 2


def test_arbitrary_ledger_overwrite_is_not_a_reserve_transition() -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    with pytest.raises(InvalidCommit, match="exact reserve-only transition"):
        repo.commit(replace(unit, proposed_ledger=empty_ledger(case[0].book)))
    assert not _snapshot(repo).ledger.items


@pytest.mark.parametrize("extra", ["intermediate-check", "orphan-state"])
def test_sealed_extra_audit_records_cannot_be_smuggled_into_a_valid_batch(extra: str) -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    first = (
        unit.records[0]
        if extra == "intermediate-check"
        else to_record(case[3], at_utc_ns=case[1].now_utc_ns, prev_hash=GENESIS_HASH)
    )
    final = unit.records[-1].model_copy(update={"prev_hash": first.record_hash}).sealed()
    before = _snapshot(repo)
    with pytest.raises(AuditWriteError, match=r"only the final|bijection"):
        repo.commit(replace(unit, records=(first, final)))
    assert _snapshot(repo) == before


def test_scope_updates_have_matching_records_and_preserve_sibling_history() -> None:
    case = _case()
    bybit = RiskState.start(
        book=case[0].book,
        scope=RiskScope.of_venue(VenueId.BYBIT),
        equity=D(1234),
        durable=False,
        now_ns=case[1].now_utc_ns,
    )
    changed = bybit.model_copy(update={"consecutive_losses": 1})
    repo = MemoryRiskRepository(
        states=(case[3], bybit), ledgers=(empty_ledger(case[0].book),), clock_config=_clock_config()
    )
    result = repo.commit(_unit(repo, case, (changed,)))
    assert isinstance(result, Committed)
    states = {state.scope: state for state in _snapshot(repo).states}
    assert states[case[3].scope] == case[3]
    assert states[bybit.scope] == changed


def test_public_snapshots_receipts_and_submitted_graphs_do_not_alias_storage() -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    expected = repo.lookup(unit.request)
    assert expected is not None
    final = cast("RiskCheckRecord", unit.records[-1])
    final.intent["symbol"] = "caller-mutated"
    returned = cast("RiskCheckRecord", result.receipt.records[-1])
    returned.verdict["engine_version"] = "caller-mutated"
    object.__setattr__(result.receipt.states_after[0].day, "latched", True)
    assert unit.reservation_spec is not None
    object.__setattr__(unit.reservation_spec.original, "quantity", D(999))
    assert repo.lookup(unit.request) == expected
    assert _snapshot(repo).states[0].day.latched is False


@pytest.mark.parametrize("conflict", [False, True])
def test_fraction_events_and_conflict_witnesses_are_detached_without_rounding(
    *, conflict: bool
) -> None:
    case = _close_case()
    ledger = _native_ledger(conflict=conflict)
    repo = _repo(case, ledger)
    before = _snapshot(repo)
    original = ledger.items[0].events[-1].units
    assert original is not None
    object.__setattr__(original, "_numerator", 7)
    read = _snapshot(repo)
    units = read.ledger.items[0].events[-1].units
    assert units is not None
    object.__setattr__(units, "_numerator", 8)
    if conflict:
        floor = read.ledger.items[0].conflicts[-1].witnessed_lower_bound
        assert floor is not None
        object.__setattr__(floor, "_numerator", 9)
    assert _snapshot(repo) == before


@pytest.mark.parametrize("forgery", ["unreduced", "bool", "zero", "oversized", "witness"])
def test_original_forged_fraction_is_refused_before_any_normalizing_clone(forgery: str) -> None:
    case = _close_case()
    ledger = _native_ledger(conflict=forgery == "witness")
    value = ledger.items[0].events[-1].units
    if forgery == "witness":
        value = ledger.items[0].conflicts[-1].witnessed_lower_bound
    assert value is not None
    if forgery == "unreduced":
        object.__setattr__(value, "_numerator", 2)
        object.__setattr__(value, "_denominator", 6)
    elif forgery == "bool":
        object.__setattr__(value, "_numerator", True)
    elif forgery == "oversized":
        object.__setattr__(value, "_numerator", 1 << 1025)
    else:
        object.__setattr__(value, "_denominator", 0)
    with pytest.raises(InvalidCommit, match="original H1"):
        _repo(case, ledger)


def test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection() -> None:
    case = _close_case()
    repo = _repo(case, _native_ledger())
    unit = _close(repo, case)

    async def run() -> None:
        async with repo.admission(case[0].book):
            # A different safety path does not acquire this held entry lease.
            result = await asyncio.create_task(asyncio.to_thread(repo.commit, unit))
            assert isinstance(result, Committed)
            assert result.receipt.context is None
            assert result.receipt.ledger_after == unit.proposed_ledger

    asyncio.run(run())
    assert _snapshot(repo).ledger.items[0].retained_units == Fraction(1, 3)


def test_ordinary_minimal_answer_cannot_belong_to_another_intent() -> None:
    case = _close_case()
    repo = _repo(case)
    first = _close(repo, case)
    foreign = _close(repo, _close_case(identity=2))
    assert first.request.intent.intent_id != foreign.request.intent.intent_id
    final = (
        cast("RiskCheckRecord", first.records[-1])
        .model_copy(update={"verdict": plain_object(foreign.answer.verdict)})
        .sealed()
    )
    with pytest.raises(AuditWriteError):
        repo.commit(replace(first, answer=foreign.answer, records=(final,)))
    assert _snapshot(repo).stamp.revision == 0


def test_failure_in_return_copy_before_publication_leaves_every_component_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    before = _snapshot(repo)

    def failing_copy(_: object) -> Any:
        raise RuntimeError("explicit pre-publication copy failure")

    monkeypatch.setattr(memory_store, "_receipt", failing_copy)
    with pytest.raises(RuntimeError, match="pre-publication"):
        repo.commit(unit)
    assert _snapshot(repo) == before
    assert repo.lookup(unit.request) is None
    assert repo.load_context(unit.records[-1].record_hash) is None


def test_lost_response_after_actual_publication_recovers_exactly_one_original_commit() -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)

    def outer_wrapper() -> None:
        assert isinstance(repo.commit(unit), Committed)
        raise ConnectionError("response lost outside committed repository")

    with pytest.raises(ConnectionError, match="response lost"):
        outer_wrapper()
    receipt = repo.lookup(unit.request)
    assert receipt is not None
    assert receipt.after.revision == 1
    assert len(receipt.ledger_after.items) == 1
    duplicate = repo.commit(unit)
    assert isinstance(duplicate, Committed)
    assert duplicate.duplicate
    assert duplicate.receipt == receipt


@pytest.mark.parametrize("same_request", [False, True])
def test_competing_same_book_facades_recheck_root_and_exact_duplicate_under_lock(
    monkeypatch: pytest.MonkeyPatch, *, same_request: bool
) -> None:
    case = _case()
    repo = _repo(case)
    first = _unit(repo, case)
    second = first if same_request else _unit(repo, _case(2))
    barrier = Barrier(2)
    original = MemoryRiskRepository._prepare

    def prepare(*args: Any) -> Any:
        result = original(*args)
        barrier.wait(timeout=10)
        return result

    monkeypatch.setattr(MemoryRiskRepository, "_prepare", staticmethod(prepare))
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(repo.commit, (first, second)))
    assert sum(isinstance(result, Committed) and not result.duplicate for result in results) == 1
    assert sum(isinstance(result, Stale) for result in results) == (0 if same_request else 1)
    if same_request:
        assert sum(isinstance(result, Committed) and result.duplicate for result in results) == 1
    assert _snapshot(repo).stamp.revision == 1
    assert len(_snapshot(repo).ledger.items) == 1


def test_shared_audit_head_cas_blocks_other_book_even_when_its_revision_is_unchanged() -> None:
    paper, backtest = _close_case(), _close_case(RiskBook.BACKTEST)
    repo = MemoryRiskRepository(
        states=(paper[3], backtest[3]),
        ledgers=(empty_ledger(RiskBook.PAPER), empty_ledger(RiskBook.BACKTEST)),
        clock_config=_clock_config(),
    )
    first, second = _close(repo, paper), _close(repo, backtest)
    assert isinstance(repo.commit(first), Committed)
    result = repo.commit(second)
    assert isinstance(result, Stale)
    assert result.current.revision == second.expected.revision == 0
    assert result.current.audit_head != second.expected.audit_head


@pytest.mark.parametrize("field", ["context_hash", "release_sha256", "record_hash"])
def test_valid_shape_wrong_independent_context_reference_cannot_publish(field: str) -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    assert unit.context is not None
    if field == "context_hash":
        wrong = replace(unit.context, context_hash="e" * 64)
    elif field == "release_sha256":
        wrong = replace(unit.context, release_sha256="e" * 64)
    else:
        wrong = replace(unit.context, record_hash="e" * 64)
    with pytest.raises(InvalidCommit):
        repo.commit(replace(unit, context=wrong))
    assert repo.lookup(unit.request) is None
    assert not _snapshot(repo).ledger.items


def test_memory_status_is_honest_and_book_queries_require_the_actual_enum() -> None:
    case = _case()
    durable = case[3].model_copy(update={"durable": True, "status": StateStatus.UNRESTORED})
    repo = MemoryRiskRepository(
        states=(durable,), ledgers=(empty_ledger(case[0].book),), clock_config=_clock_config()
    )
    assert repo.is_durable() is False
    assert _snapshot(repo).states[0].status is StateStatus.UNRESTORED
    unsupported = durable.model_copy(update={"status": StateStatus.RESTORED})
    RiskState.model_validate(
        plain_object(unsupported)
    )  # schema-valid, unsupported memory authority
    with pytest.raises(InvalidCommit, match="restored durable baseline"):
        MemoryRiskRepository(
            states=(unsupported,),
            ledgers=(empty_ledger(case[0].book),),
            clock_config=_clock_config(),
        )
    with pytest.raises(InvalidCommit, match="exact RiskBook"):
        repo.read(cast("RiskBook", "PAPER"))
    assert repo.read(RiskBook.LIVE) is None


def _fee_boundary_case(
    coin: str, *, available: Decimal, identity: int, zero_btc_fee: bool = False
) -> FamilyCase:
    """Complete own virtual account; available is a controlled source fact, not a limit."""
    other = "ETH" if coin == "BTC" else "BTC"
    pool = make_pool(available_balance=available)
    assert D(0) < available <= pool.wallet_balance == D(10_000)
    raw = family_case(
        family_spec(coin, ContractFamily.CRYPTO_PERPETUAL),
        price=D(100),
        notional=D(500),
        extra_specs=(family_spec(other, ContractFamily.CRYPTO_PERPETUAL),),
        prices={other: D(100)},
        pools=(pool,),
    )
    fees = tuple(
        make_fees(spec.symbol, spec.venue).model_copy(
            update={"taker_rate": D(0) if zero_btc_fee and spec.base_asset == "BTC" else D(".0005")}
        )
        for spec in raw[1].instruments
    )
    assert len(fees) == 2
    assert all(fee.taker_rate >= 0 for fee in fees)
    inputs = RiskInputs.model_validate(
        plain_object(raw[1].model_copy(update={"fees": fees}))
    ).canonical_snapshot()
    intent = TradeIntent.model_validate(
        {**plain_object(raw[0]), "strategy_version_id": f"brk_vol@v1.2#{identity:08x}"}
    )
    return (
        intent,
        inputs,
        raw[2],
        raw[3],
        raw[4],
        replace(raw[5], reservation_id=f"wire-{identity}"),
    )


def _fee_boundary_unit(
    available: Decimal, *, zero_btc_fee: bool = False
) -> tuple[MemoryRiskRepository, PreparedDecision, FamilyCase]:
    first = _fee_boundary_case("BTC", available=available, identity=1, zero_btc_fee=zero_btc_fee)
    second = _fee_boundary_case("ETH", available=available, identity=2, zero_btc_fee=zero_btc_fee)
    assert first[0].intent_id != second[0].intent_id
    repo = _repo(first)
    unit = _unit(repo, first)
    assert unit.reservation_spec is not None
    assert isinstance(repo.commit(unit), Committed)
    snapshot = _snapshot(repo)
    held = reservation_views(snapshot.ledger).views
    assert held == (unit.reservation_spec.original,)
    inputs = RiskInputs.model_validate(
        plain_object(second[1].model_copy(update={"reservations": held}))
    ).canonical_snapshot()
    case = second[0], inputs, second[2], snapshot.states[0], second[4], second[5]
    assert len(case[1].instruments) == len(case[1].markets) == 2
    assert case[1].reservations == held
    assert case[5].guard is not None
    assert case[5].guard.open_count == 0  # own exchange is flat; local hold is undispatched
    return repo, _unit(repo, case), case


@pytest.mark.parametrize(
    ("available", "cash_headroom", "negative_zero"),
    [("1000.25", "0", False), ("1000.25000001", "1E-8", False), ("1000.25", "0", True)],
)
def test_real_sequential_boundary_publishes_typed_decimal_utilization(
    available: str, cash_headroom: str, negative_zero: bool
) -> None:
    repo, unit, case = _fee_boundary_unit(D(available), zero_btc_fee=True)
    assert unit.answer.approval is not None
    assert unit.answer.approval.quantity == D(5)
    assert unit.answer.approval.target_leverage == 1
    uses = unit.answer.verdict.utilization
    pool = next(use for use in uses if use.code is RiskCode.INSUFFICIENT_MARGIN)
    assert type(pool.headroom_after) is Decimal
    assert Fraction(pool.headroom_after) == Fraction(cash_headroom)
    if cash_headroom == "0":
        assert str(pool.headroom_after) == "0E-8"
    # Independent fixture arithmetic: q5 * P100 * existing taker1/2000 = .25.
    # BOTH original snapshots have BTC fee0 and ETH fee.0005, so the actual
    # owner-held cash is500 and the second cash is500.25. Count metadata's
    # separate known quantity-scaling defect is deliberately not an oracle.
    rates = {fee.symbol: fee.taker_rate for fee in case[1].fees}
    assert rates == {"BTCUSDT": D(0), "ETHUSDT": D(".0005")}
    assert Fraction(pool.headroom_after) == Fraction(available) - 500 - Fraction(2001, 4)
    original = canonical_bytes(plain_object(unit.answer))
    if negative_zero:
        raw = unit.answer.model_dump(warnings="error")
        for use in raw["verdict"]["utilization"]:
            if use["code"] is RiskCode.INSUFFICIENT_MARGIN:
                use["headroom_after"] = D("-0E-8")
        equivalent = GateAnswer.model_validate(raw)
        # A validated typed zero representation of the SAME actual full answer,
        # never a fabricated financial approval or changed expected context.
        assert canonical_bytes(plain_object(equivalent)) == original
        assert verify_approval(*case, equivalent)
        unit = replace(unit, answer=equivalent)
    before = _snapshot(repo)
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.after.revision == before.stamp.revision + 1 == 2
    assert canonical_bytes(plain_object(result.receipt.answer)) == original
    assert len(result.receipt.ledger_after.items) == 2
    assert repo.load_context(unit.records[-1].record_hash) is not None
    assert repo.lookup(unit.request) == result.receipt


@pytest.mark.parametrize("text", ["0E-8", "1E-8", "-0E-8"])
def test_scientific_text_forgery_is_not_repaired_as_a_typed_decimal(text: str) -> None:
    repo, unit, _ = _fee_boundary_unit(D("1000.25"), zero_btc_fee=True)
    zero = next(
        use for use in unit.answer.verdict.utilization if use.code is RiskCode.INSUFFICIENT_MARGIN
    )
    object.__setattr__(zero, "headroom_after", text)
    before = _snapshot(repo)
    with pytest.raises(InvalidCommit, match="domain fields"):
        repo.commit(unit)
    assert _snapshot(repo) == before
    assert repo.lookup(unit.request) is None
    assert repo.load_context(unit.records[-1].record_hash) is None
