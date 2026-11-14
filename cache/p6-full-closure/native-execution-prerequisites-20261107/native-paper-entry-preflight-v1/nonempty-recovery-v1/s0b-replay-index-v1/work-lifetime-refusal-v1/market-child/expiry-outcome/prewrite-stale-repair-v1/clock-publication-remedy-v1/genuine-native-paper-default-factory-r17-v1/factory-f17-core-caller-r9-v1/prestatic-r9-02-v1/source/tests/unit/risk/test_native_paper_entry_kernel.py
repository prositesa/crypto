"""Pure retained ENTRY DATA/kernel controls; no owner, FULL or approval issuance."""

from dataclasses import replace
from hashlib import sha256
from types import FunctionType

import pytest
from pydantic import TypeAdapter

from tests.unit.execution.test_journal_model import make_record
from tests.unit.marketdata.support import run_async
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.test_engine_app import Source, _unchanged, _witness, _world
from trader.risk import engine as engine_module
from tests.unit.risk.support import TRADE_ID
from tests.unit.risk.test_paper_native_issuer import (
    _native_decision_calculation_data,
    _paper_dispatch_record,
)
from tests.unit.risk.test_reservations import _reserved, _spec
from trader.risk import paper_prepared as prepared_module
from trader.risk.memory_store import (
    Committed,
    DecisionReceipt,
    InvalidCommit,
    MemoryRiskRepository,
    _lifecycle,
    _lifecycle_unit,
    _Root,
    _transition,
)
from trader.risk.native_paper import (
    encode_paper_root,
    prepare_native_paper_decision,
    prepare_native_paper_entry,
    replay_paper_step,
)
from trader.risk.reservations import Dispatch
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_journal import DispatchRecord
from trader_domain.risk_inputs import NativePaperSourceV2
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
)
from trader_domain.venue_models import VenueScope


def _entry_data() -> tuple[
    _Root, DecisionReceipt, DispatchRecord, ReservationEvent, NativePaperSourceV2, str
]:
    before, unit, source = _native_decision_calculation_data()
    parent = sha256(encode_paper_root(before)).hexdigest()
    decision = prepare_native_paper_decision(before, unit, source, parent=parent)
    assert decision.after is not None
    assert type(decision.result) is Committed
    known = decision.result.receipt
    approval = known.answer.approval
    assert approval is not None
    spec = next(
        item.spec
        for item in known.ledger_after.items
        if item.spec.original.reservation_id == approval.reservation_id
    )
    template = make_record()
    scope = VenueScope(
        book=RiskBook.PAPER, venue_id=template.scope.venue_id, segment=approval.venue
    )
    key = DispatchKey(approval.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    placement = client_id(key, ClientIdRole.ENT, BookLetter.PAPER, scope.segment, revision=0)
    request = loads_strict(template.canonical_request)
    assert isinstance(request, dict)
    request = request | {"intent_id": approval.intent_id, "client_id": placement}
    record = make_record(
        scope=scope,
        key=key,
        client_id=placement,
        instrument=spec.original.key,
        family=approval.family,
        side=approval.side,
        quantity=approval.quantity,
        trade_id=spec.original.trade_ref,
        canonical_request=canonical_bytes(request),
    )
    event = ReservationEvent(
        ReservationEventKind.DISPATCH,
        content_hash({"dispatch": record.body(), "reservation": approval.reservation_id}),
        OrderBinding(spec.original.book, spec.original.key, spec.original.trade_ref, placement),
        None,
        record.request_hash,
    )
    parent = sha256(encode_paper_root(decision.after)).hexdigest()
    source = NativePaperSourceV2.model_validate(
        source.model_dump()
        | {
            "risk_revision": decision.after.books[RiskBook.PAPER].revision,
            "risk_audit_head": decision.after.head,
            "risk_ledger_json": canonical_bytes(
                loads_strict(
                    TypeAdapter(ReservationLedger).dump_json(
                        decision.after.books[RiskBook.PAPER].ledger
                    )
                )
            ).decode("ascii"),
        },
        strict=True,
    )
    return decision.after, known, record, event, source, parent


def test_retained_entry_reuses_original_dispatch_math_without_new_risk_records() -> None:
    before, known, record, event, source, parent = _entry_data()
    approval = known.answer.approval
    assert approval is not None
    assert approval.reservation_id is not None
    transition = _transition(
        before.books[RiskBook.PAPER].ledger,
        _lifecycle(Dispatch(approval.reservation_id, event)),
    )
    expected, applied = _lifecycle_unit(
        before, MemoryRiskRepository._current(before, RiskBook.PAPER), transition
    )
    result = prepare_native_paper_entry(before, known, record, event, source, parent=parent)
    assert result.before is before
    assert result.after == expected
    assert result.result.ledger == applied.ledger
    assert not result.result.duplicate
    assert result.result.dispatch == record
    assert result.after is not None
    assert result.step is not None
    assert result.after.records is before.records
    assert result.after.receipts is before.receipts
    assert result.after.contexts is before.contexts
    assert result.after.clock is before.clock
    assert result.after.market is before.market
    assert result.after.books[RiskBook.PAPER].cash_holds is before.books[RiskBook.PAPER].cash_holds
    assert replay_paper_step(before, result.step, parent) == result.after


def test_retained_entry_original_duplicate_does_not_append_another_step() -> None:
    before, known, record, event, source, parent = _entry_data()
    first = prepare_native_paper_entry(before, known, record, event, source, parent=parent)
    assert first.after is not None
    assert first.step is not None
    source = NativePaperSourceV2.model_validate(
        source.model_dump()
        | {
            "risk_revision": first.after.books[RiskBook.PAPER].revision,
            "risk_ledger_json": canonical_bytes(
                loads_strict(
                    TypeAdapter(ReservationLedger).dump_json(
                        first.after.books[RiskBook.PAPER].ledger
                    )
                )
            ).decode("ascii"),
        },
        strict=True,
    )
    second = prepare_native_paper_entry(
        first.after, known, record, event, source, parent=sha256(first.step).hexdigest()
    )
    assert second.before is first.after
    assert second.after is None
    assert second.step is None
    assert second.result.duplicate
    assert second.result.ledger == first.result.ledger


def test_retained_entry_requires_the_exact_original_committed_receipt() -> None:
    before, known, record, event, source, parent = _entry_data()
    changed = replace(known, request_content=known.request_content + b" ")
    with pytest.raises(InvalidCommit, match="original retained receipt"):
        prepare_native_paper_entry(before, changed, record, event, source, parent=parent)


@pytest.mark.parametrize("changed", ["request", "client", "event"])
def test_retained_entry_refuses_detached_dispatch_event_data(changed: str) -> None:
    before, known, record, event, source, parent = _entry_data()
    if changed == "request":
        event = replace(event, evidence_sha256="f" * 64)
    elif changed == "client":
        event = replace(event, binding=replace(event.binding, client_order_id="another-client"))
    else:
        event = replace(event, event_id="e" * 64)
    with pytest.raises(InvalidCommit, match="dispatch/event binding changed"):
        prepare_native_paper_entry(before, known, record, event, source, parent=parent)


def test_original_h1_existing_trade_binding_is_distinct_from_primary_record_trade_id() -> None:
    # DATA only: exercise the unchanged original H1 callee, not an approved ADD
    # or installed native ENTRY. Native position trade_ref ownership remains OPEN.
    record = _paper_dispatch_record()
    assert record.trade_id is None
    assert record.client_id is not None
    spec = _spec(trade_ref=TRADE_ID)
    assert spec.original.book is record.scope.book
    assert spec.original.key == record.instrument
    ledger = _reserved(spec)
    event = ReservationEvent(
        ReservationEventKind.DISPATCH,
        content_hash({"dispatch": record.body(), "reservation": spec.original.reservation_id}),
        OrderBinding(record.scope.book, record.instrument, TRADE_ID, record.client_id),
        None,
        record.request_hash,
    )
    transition = _transition(ledger, _lifecycle(Dispatch(spec.original.reservation_id, event)))
    assert transition.changed
    assert not transition.duplicate
    assert not transition.faults
    assert transition.ledger.items[0].binding == event.binding
    assert transition.ledger.items[0].spec.original.trade_ref == TRADE_ID
    foreign = replace(event, binding=replace(event.binding, trade_ref=None))
    with pytest.raises(InvalidCommit, match="lifecycle"):
        _transition(ledger, _lifecycle(Dispatch(spec.original.reservation_id, foreign)))
    assert ledger.items[0].binding is None


def test_unissued_entry_loan_shell_cannot_acquire_or_retire_closed_registry() -> None:
    # Hostile MODEL shells remain DATA; no approval, Source, Stage or Work is issued.
    namespace = vars(prepared_module)
    for name in ("_LEASES", "_ENTRY_LOANS", "_ENTRY_CLAIMED", "_ENTRY_STAGE_CLAIMED"):
        assert name not in namespace
    loan_kind = prepared_module._entry_loan_type()
    shell = object.__new__(loan_kind)
    with pytest.raises(InvalidCommit, match=r"^PAPER_ENTRY_UNISSUED_OR_RETIRED_LOAN$"):
        prepared_module._check_native_paper_entry(shell, caller=True)
    with pytest.raises(InvalidCommit, match=r"^PAPER_ENTRY_ORIGINAL_RETIREMENT_LOAN_REQUIRED$"):
        prepared_module._finish_native_paper_entry(shell)
    for name in (
        "_claim_native_paper_entry",
        "_check_native_paper_entry",
        "_finish_native_paper_entry",
    ):
        function = namespace[name]
        assert type(function) is FunctionType
        assert "loans" in function.__code__.co_freevars
    for name in (
        "_complete_prepared_registry",
        "_build_prepared_capture",
        "_build_prepared_observation",
        "_complete_entry_registries",
        "_build_entry_claim",
        "_build_entry_check",
        "_build_entry_finish",
    ):
        assert name not in namespace


def test_unowned_legacy_engine_keeps_original_collection_without_native_financial_join() -> None:
    async def scenario() -> None:
        case = entry_case()
        repository, clock, time_source = _world(case)
        source = Source(case)
        engine = engine_module.RiskEngine(repository, source)
        snapshot = repository.read(case[0].book)
        assert snapshot is not None
        before = _witness(repository, clock, time_source)
        packet = await engine_module._collect_preview_packet(engine, case[0], snapshot.stamp, None)
        assert source.calls == 1
        assert source.seen_intent is case[0]
        assert source.seen_stamp is snapshot.stamp
        assert packet.inputs is case[1]
        assert packet.limits is case[2]
        assert packet.policy is case[5]
        _unchanged(before, repository, clock, time_source)

    run_async(scenario())
