"""Explicit PAPER root codec over original risk/receipt/H1/cash algorithms.

A decoded value is DATA, never an installed owner or an approval. The original
LIVE codec entrypoints and the uninstalled Memory publication refusals remain
unchanged. Actual publication must still own the original paper.db FULL unit.
"""

from __future__ import annotations

import asyncio
import copyreg
import sys
from asyncio import Lock as AdmissionLock
from contextvars import ContextVar, Token
from dataclasses import dataclass, replace
from enum import Enum
from fractions import Fraction
from functools import update_wrapper
from hashlib import sha256
from operator import is_
from sys import _getframe
from threading import Lock, RLock, current_thread, get_ident
from types import (
    BuiltinFunctionType,
    FunctionType,
    MappingProxyType,
    MemberDescriptorType,
    MethodType,
    ModuleType,
)
from typing import TYPE_CHECKING, Any, ClassVar, Final, Literal, Protocol, cast
from weakref import ReferenceType, WeakKeyDictionary, WeakSet, ref

from pydantic import ConfigDict, TypeAdapter

from trader.risk.clock_source import OwnedClockConfig, _copy_clock_config, _new_clock_snapshot
from trader.risk.durable_repository import native_method_matches
from trader.risk.durable_state import (
    FinancialBook,
    FinancialHead,
    FinancialStep,
    NativeFinancialState,
    PreparedStep,
    _book_base,
    _check_cash,
    _check_reservations,
    _checked_receipt,
    _digest_text,
    _encode_book_step,
    _prepare_book_step,
    _receipt_anchor,
    audit_records,
    body_digest,
    decode_step,
    durable_state,
)
from trader.risk.market_source import (
    _CONTRACT_FENCE_ORIGINALS,
    OwnedMarketController,
    _compact_fences,
    _FenceIndex,
    _FencePoint,
    _index_blocked,
    _MarketRows,
    _OwnedMarket,
)
from trader.risk.memory_store import (
    _HASH,
    AdmissionStamp,
    AnchoredDecision,
    BookSnapshot,
    CashBudgetRejected,
    Committed,
    DecisionReceipt,
    DecisionRequest,
    InvalidCommit,
    LifecycleApplied,
    MemoryRiskRepository,
    OwnedClockController,
    PreparedDecision,
    PreparedStateEvents,
    RecheckRequest,
    RequestKey,
    Stale,
    StateEventsCommitted,
    _Book,
    _cash_views,
    _decision_candidate,
    _decision_parts,
    _executable_context_kernel,
    _ledger,
    _lifecycle,
    _lifecycle_unit,
    _OwnedClock,
    _prior_receipt,
    _receipt,
    _replayed_context,
    _request,
    _require_owned_clock_controller,
    _require_owned_clock_publication,
    _Root,
    _stamp,
    _state_audit,
    _state_items,
    _states,
    _transition,
    _trip_events,
)
from trader.risk.paper_config import (
    NativePaperConfigurationCommit,
    NativePaperConfigurationOwner,
    NativePaperConfigurationResult,
    NativePaperConfigurationWork,
)
from trader.risk.prepared import EntryCommitted
from trader.risk.replay_scope import _snapshot_replay_scope
from trader.risk.reservations import Dispatch, Fill, Terminal, Unknown
from trader_domain import venues as native_quote_segments
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ClockOffsetSnapshot, OffsetSample
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import OrderKind as JournalOrderKind
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord, note_payload
from trader_domain.exec_machine import (
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.market_source import MarketControlKind, _SourceFamily
from trader_domain.outage_model import classify_boot
from trader_domain.paper_financial import native_paper_projection
from trader_domain.paper_ports import PaperFillFacts, PaperSaved, encode_transition
from trader_domain.risk_book import RiskScope, _down
from trader_domain.risk_inputs import NativePaperSource, NativePaperSourceV2
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_records import GENESIS_HASH, content_hash
from trader_domain.risk_replay import DecisionContextV3
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    expire,
)
from trader_domain.risk_state import RiskState
from trader_domain.user_events import OrderEvent
from trader_domain.venue_models import VenueOrder, VenueResult
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from contextlib import AbstractAsyncContextManager
    from types import CellType, CodeType

    from trader.risk.inputs import MarketQuote
    from trader.risk.memory_store import NativeRiskRepository
    from trader.risk.paper_config import PaperConfigurationOwner
    from trader.risk.paper_guard import PaperGuardOwner
    from trader.risk.paper_prepared import _EntryLoan, _RuntimeMetadata
    from trader.risk.reservations import LifecycleEvent
    from trader.risk.virtual_account import VirtualAccount
    from trader_domain.clock import Clock
    from trader_domain.market_models import HubQuoteStatistics24hRead
    from trader_domain.risk_reservations import ReservationLedger, ReservationTransition


@dataclass(frozen=True, slots=True)
class PaperRiskRoot:
    """Closed PAPER schema, deliberately distinct from the LIVE codec."""

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)
    format: Literal["trader.paper-risk-root.v1"]
    financial: NativeFinancialState


def _paper_book(state: NativeFinancialState) -> FinancialBook:
    version: object = state.version
    if (
        type(state) is not NativeFinancialState
        or type(version) is not int
        or version != 1
        or len(state.books) != 1
        or state.books[0].book is not RiskBook.PAPER
    ):
        raise InvalidCommit("native PAPER requires exactly its original PAPER root")
    book = state.books[0]
    if type(book.revision) is not int or book.revision < 0 or book.ledger.book is not book.book:
        raise InvalidCommit("native PAPER root coordinates changed")
    _ledger(book.ledger)
    slots = set()
    for value in book.states:
        checked = durable_state(value)
        identity = (checked.book, checked.scope)
        if checked.book is not RiskBook.PAPER or identity in slots:
            raise InvalidCommit("native PAPER state slots changed")
        slots.add(identity)
    if not slots:
        raise InvalidCommit("native PAPER state slots missing")
    return book


def _validate_paper(value: PaperRiskRoot) -> None:
    if type(value) is not PaperRiskRoot or value.format != "trader.paper-risk-root.v1":
        raise InvalidCommit("native PAPER root schema changed")
    state = value.financial
    book = _paper_book(state)
    records = audit_records(state)
    by_hash = {record.record_hash: record for record in records}
    if len(by_hash) != len(records):
        raise InvalidCommit("native PAPER audit record repeated")
    receipts: dict[RequestKey, DecisionReceipt] = {}
    anchors: dict[str, AnchoredDecision] = {}
    for key, raw in state.receipts:
        if key in receipts:
            raise InvalidCommit("native PAPER request repeated")
        receipt = _checked_receipt(key, raw, book, by_hash)
        anchor = _receipt_anchor(receipt)
        if anchor is not None:
            anchors[receipt.records[-1].record_hash] = anchor
        receipts[key] = receipt
    if len(dict(state.contexts)) != len(state.contexts) or dict(state.contexts) != anchors:
        raise InvalidCommit("native PAPER context index changed")
    _check_cash(book, receipts)
    _check_reservations(book, receipts)


def _root_bytes(value: PaperRiskRoot) -> bytes:
    return canonical_bytes(
        loads_strict(TypeAdapter(PaperRiskRoot).dump_json(value, warnings="error"))
    )


def decode_paper_root(data: bytes) -> PaperRiskRoot:
    """Replay originals without installing a runtime source or renewing its time."""
    with _snapshot_replay_scope():
        if type(data) is not bytes or canonical_bytes(loads_strict(data)) != data:
            raise InvalidCommit("native PAPER root bytes are not canonical")
        value = TypeAdapter(PaperRiskRoot).validate_json(data, strict=True)
        _validate_paper(value)
        if _root_bytes(value) != data:
            raise InvalidCommit("native PAPER root normalized input")
        return value


def encode_paper_root(root: _Root) -> bytes:
    if set(root.books) != {RiskBook.PAPER} or root.books[RiskBook.PAPER].virtual is not None:
        raise InvalidCommit("native PAPER codec cannot accept Memory virtual or LIVE roots")
    book = root.books[RiskBook.PAPER]
    value = PaperRiskRoot(
        "trader.paper-risk-root.v1",
        NativeFinancialState(
            1,
            root.head,
            (
                FinancialBook(
                    RiskBook.PAPER, book.revision, book.states, book.ledger, book.cash_holds
                ),
            ),
            tuple(root.receipts.items()),
            tuple(root.contexts.items()),
            root.records,
        ),
    )
    data = _root_bytes(value)
    decode_paper_root(data)
    return data


def restore_paper_root(initial: _Root, data: bytes) -> _Root:
    value = decode_paper_root(data)
    if set(initial.books) != {RiskBook.PAPER} or initial.books[RiskBook.PAPER].virtual is not None:
        raise InvalidCommit("native PAPER restore cannot replace another runtime book owner")
    book = value.financial.books[0]
    configured = {(row.book, row.scope) for row in initial.books[RiskBook.PAPER].states}
    if configured != {(row.book, row.scope) for row in book.states}:
        raise InvalidCommit("native PAPER restored scopes differ from native configuration")
    state = value.financial
    return _Root(
        state.head,
        MappingProxyType(
            {RiskBook.PAPER: _Book(book.revision, book.states, book.ledger, book.cash_holds, None)}
        ),
        MappingProxyType(dict(state.receipts)),
        MappingProxyType(dict(state.contexts)),
        state.records,
        initial.clock,
        None,
    )


@dataclass(frozen=True, slots=True)
class PaperRiskStep:
    """Distinct PAPER envelope around the original bounded step DATA codec."""

    __pydantic_config__: ClassVar[ConfigDict] = ConfigDict(extra="forbid", strict=True)
    format: Literal["trader.paper-risk-step.v1"]
    step_json: str


def _paper_root_book(root: _Root) -> _Book:
    if set(root.books) != {RiskBook.PAPER} or root.books[RiskBook.PAPER].virtual is not None:
        raise InvalidCommit("native PAPER step requires its actual PAPER-only graph")
    book = root.books[RiskBook.PAPER]
    if book.ledger.book is not RiskBook.PAPER or any(
        state.book is not RiskBook.PAPER for state in book.states
    ):
        raise InvalidCommit("native PAPER step book association changed")
    return book


def decode_paper_step(data: bytes) -> FinancialStep:
    if type(data) is not bytes or canonical_bytes(loads_strict(data)) != data:
        raise InvalidCommit("native PAPER step bytes are not canonical")
    value = TypeAdapter(PaperRiskStep).validate_json(data, strict=True)
    if value.format != "trader.paper-risk-step.v1":
        raise InvalidCommit("native PAPER step envelope changed")
    encoded = canonical_bytes(loads_strict(TypeAdapter(PaperRiskStep).dump_json(value)))
    if encoded != data:
        raise InvalidCommit("native PAPER step normalized input")
    return decode_step(value.step_json.encode("ascii"))


def encode_paper_step(before: _Root, after: _Root, parent: str) -> bytes:
    if not _digest_text(parent):
        raise InvalidCommit("native PAPER step parent digest required")
    old, new = _paper_root_book(before), _paper_root_book(after)
    inner = _encode_book_step(before, after, parent, old, new)
    value = PaperRiskStep("trader.paper-risk-step.v1", inner.decode("ascii"))
    data = canonical_bytes(loads_strict(TypeAdapter(PaperRiskStep).dump_json(value)))
    decode_paper_step(data)
    return data


def replay_paper_step(before: _Root, data: bytes, parent: str) -> _Root:
    """Replay only the actual step delta; preserve original source lifetimes/time."""
    old = _paper_root_book(before)
    step = decode_paper_step(data)
    if not _digest_text(parent) or step.parent != parent:
        raise InvalidCommit("native PAPER step parent changed")
    with _snapshot_replay_scope():
        prepared = _prepare_book_step(_book_base(before, old), step)
    receipts, contexts = dict(before.receipts), dict(before.contexts)
    receipts.update(prepared.receipts)
    contexts.update(prepared.contexts)
    book = _Book(
        prepared.revision,
        prepared.states,
        prepared.ledger,
        (*old.cash_holds, *prepared.cash_holds),
        None,
    )
    return _Root(
        prepared.head,
        MappingProxyType({RiskBook.PAPER: book}),
        MappingProxyType(receipts),
        MappingProxyType(contexts),
        (*before.records, *prepared.records),
        before.clock,
        before.market,
    )


class PaperRiskGraph:
    """The one original bounded graph held by the actual native journal replayer.

    This class contains verified DATA, not a financial owner, approval or writer.
    Complete snapshots are restricted to restart/inspection; step checks are bounded.
    """

    def __init__(self, data: bytes) -> None:
        decoded = decode_paper_root(data)
        self._head = FinancialHead(decoded.financial, body_digest(data))

    @property
    def digest(self) -> str:
        return self._head.digest

    @property
    def revision(self) -> int:
        return self._head.revision

    @property
    def audit_head(self) -> str:
        return self._head.head

    def initial_records(self) -> tuple[bytes, ...]:
        """Genesis/restart audit DATA only; normal steps use their own delta."""
        return tuple(self._head.records)

    def ledger(self) -> "ReservationLedger":  # noqa: UP037 -- Preserve the original graph annotation AST.
        return self._head.ledger

    def prepare(self, data: bytes) -> PreparedStep:
        step = decode_paper_step(data)
        if step.parent != self._head.digest:
            raise InvalidCommit("native PAPER step parent changed")
        with _snapshot_replay_scope():
            return _prepare_book_step(self._head.base(), step)

    def check_journal_step(
        self,
        record: DispatchRecord,
        before: OrderRecord,
        evidence: LocalEvidence,
        data: bytes | None,
    ) -> None:
        """Cross-bind original O2/unchanged TX2 math to this exact E2 evidence."""
        if evidence.action is LocalAction.TX2_COMMITTED:
            if data is not None:
                raise InvalidCommit("native PAPER TX2 cannot invent a risk STEP")
            return
        if evidence.action not in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}:
            raise InvalidCommit("native PAPER journal lifecycle unavailable")
        if data is None or before.state is not OrderState.CREATED:
            raise InvalidCommit("native PAPER O2 original lifecycle STEP required")
        after, _effects = apply_evidence(before, evidence)
        reservation_id, event = _paper_terminal_event(self.ledger(), record, after, evidence)
        expected = _transition(self.ledger(), _lifecycle(Terminal(reservation_id, event)))
        prepared = self.prepare(data)
        if (
            expected.duplicate
            or expected.faults
            or not expected.changed
            or not prepared.ledger_only
            or prepared.contexts
            or prepared.cash_holds
            or prepared.head != self.audit_head
            or prepared.revision != self.revision + 1
            or prepared.ledger != expected.ledger
        ):
            raise InvalidCommit("native PAPER O2 order/reservation replay changed")

    def check_primary_observed_step(
        self,
        record: DispatchRecord,
        previous: OrderRecord,
        evidence: OrderEvidence,
        origin_json: str,
        data: bytes | None,
    ) -> None:
        origin = _primary_observed_data(origin_json)
        _changed, effects, transition = _primary_observed_lifecycle(
            self.ledger(), record, previous, evidence, origin
        )
        expected = canonical_bytes(
            loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(effects))
        ).decode("ascii")
        if origin["effects_json"] != expected:
            raise InvalidCommit("PAPER_PRIMARY_REPLAY_EFFECTS_CHANGED")
        if transition is None:
            if data is not None:
                raise InvalidCommit("PAPER_PRIMARY_PROGRESS_CANNOT_INVENT_STEP")
            return
        if data is None:
            raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_LIFECYCLE_STEP_REQUIRED")
        prepared = self.prepare(data)
        if (
            not prepared.ledger_only
            or prepared.contexts
            or prepared.cash_holds
            or prepared.head != self.audit_head
            or prepared.revision != self.revision + 1
            or prepared.ledger != transition.ledger
        ):
            raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_LIFECYCLE_REPLAY_CHANGED")

    def check_primary_query_step(
        self,
        record: DispatchRecord,
        previous: OrderRecord,
        evidence: OrderEvidence,
        origin_json: str,
        served: PaperSaved,
        data: bytes | None,
    ) -> None:
        origin = _primary_query_data(origin_json)
        _changed, effects, transition = _primary_query_lifecycle(
            self.ledger(), record, previous, evidence, served, origin
        )
        expected = canonical_bytes(
            loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(effects))
        ).decode("ascii")
        if origin["effects_json"] != expected:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_REPLAY_EFFECTS_CHANGED")
        if transition is None:
            if data is not None:
                raise InvalidCommit("PAPER_PRIMARY_QUERY_PROGRESS_CANNOT_INVENT_STEP")
            return
        if data is None:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_LIFECYCLE_STEP_REQUIRED")
        prepared = self.prepare(data)
        if (
            not prepared.ledger_only
            or prepared.contexts
            or prepared.cash_holds
            or prepared.head != self.audit_head
            or prepared.revision != self.revision + 1
            or prepared.ledger != transition.ledger
        ):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_LIFECYCLE_REPLAY_CHANGED")

    def commit(self, prepared: PreparedStep, data: bytes) -> None:
        # The native journal calls this only for its already-verified committed row.
        # Pure model/graph mutation alone never establishes physical publication.
        self._head.commit(prepared, body_digest(data))

    def snapshot(self) -> bytes:
        head = self._head
        value = PaperRiskRoot(
            "trader.paper-risk-root.v1",
            NativeFinancialState(
                1,
                head.head,
                (
                    FinancialBook(
                        RiskBook.PAPER,
                        head.revision,
                        head.states,
                        head.ledger,
                        tuple(head.cash_holds),
                    ),
                ),
                tuple(head.receipts.items()),
                tuple(head.contexts.items()),
                tuple(head.records),
            ),
        )
        data = _root_bytes(value)
        decode_paper_root(data)
        return data


@dataclass(frozen=True, slots=True)
class PaperDecisionCalculation:
    """Original calculated successor DATA; not an issued or committed native receipt."""

    before: _Root
    after: _Root | None
    result: Committed | Stale | CashBudgetRejected
    step: bytes | None


@dataclass(frozen=True, slots=True)
class PaperExpiryCalculation:
    """Original lifecycle calculation DATA; physical issuance remains separate."""

    before: _Root
    after: _Root | None
    result: LifecycleApplied | None
    step: bytes | None


def prepare_native_paper_expiry(
    base: _Root, now_utc_ns: int, *, parent: str
) -> PaperExpiryCalculation:
    """Pure original expiry math; a supplied time is never native issuance."""
    book = _paper_root_book(base)
    if not _digest_text(parent):
        raise InvalidCommit("native PAPER expiry predecessor required")
    transition = expire(book.ledger, now_utc_ns)
    if not transition.changed:
        return PaperExpiryCalculation(base, None, None, None)
    expected = MemoryRiskRepository._current(base, RiskBook.PAPER)  # noqa: SLF001 -- Original lifecycle math.
    after, result = _lifecycle_unit(base, expected, transition)
    return PaperExpiryCalculation(base, after, result, encode_paper_step(base, after, parent))


@dataclass(frozen=True, slots=True)
class PaperEntryCalculation:
    """Retained ENTRY successor DATA; never a native issuance or physical receipt."""

    before: _Root
    after: _Root | None
    result: EntryCommitted
    step: bytes | None


def prepare_native_paper_entry(
    base: _Root,
    known: DecisionReceipt,
    record: DispatchRecord,
    event: ReservationEvent,
    source: NativePaperSourceV2,
    *,
    parent: str,
) -> PaperEntryCalculation:
    """Apply the original H1 dispatch transition to an already retained decision.

    All arguments are DATA here. The real publisher must separately authenticate
    the original prepared lease, final Engine stage and its physical FULL receipt.
    No evaluation, record append, economic valuation or clock refresh occurs.
    """
    book = _paper_root_book(base)
    if type(known) is not DecisionReceipt or not _digest_text(parent):
        raise InvalidCommit("native PAPER retained entry predecessor required")
    _value, key, content = _request(known.request)
    held = MemoryRiskRepository._find(base, key, content)  # noqa: SLF001 -- Original retained request/content lookup.
    if key[0] is not RiskBook.PAPER or held is None or held != known:
        raise InvalidCommit("native PAPER entry requires its original retained receipt")
    if (
        type(source) is not NativePaperSourceV2
        or source.risk_revision != book.revision
        or source.risk_audit_head != base.head
        or source.reservation_ledger != book.ledger
        or held.context is None
        or not held.records
    ):
        raise InvalidCommit("native PAPER entry requires its current physical source")
    context = _replayed_context(held.context, held.records[-1], held.answer)
    if type(context) is not DecisionContextV3:
        raise InvalidCommit("native PAPER entry requires its original v3 context")
    supplied = context.payload.decision.inputs.native_paper
    if type(supplied) is not NativePaperSourceV2 or canonical_bytes(
        supplied.economic_source.model_dump()
    ) != canonical_bytes(source.economic_source.model_dump()):
        raise InvalidCommit("native PAPER entry economic predecessor changed")
    approval = held.answer.approval
    if (
        approval is None
        or approval.book is not RiskBook.PAPER
        or approval.reservation_id is None
        or type(record) is not DispatchRecord
        or record.scope.book is not RiskBook.PAPER
        or record.key.purpose is not DispatchPurpose.PRIMARY
        or record.reduce_only
        or type(event) is not ReservationEvent
        or event.kind is not ReservationEventKind.DISPATCH
    ):
        raise InvalidCommit("native PAPER approved entry requires its exact dispatch fact")
    approval.verify()
    if (
        (event.binding.book, event.binding.key, event.binding.client_order_id)
        != (record.scope.book, record.instrument, record.client_id)
        or event.evidence_sha256 != record.request_hash
        or event.event_id
        != content_hash({"dispatch": record.body(), "reservation": approval.reservation_id})
    ):
        raise InvalidCommit("native PAPER entry dispatch/event binding changed")
    copied = _lifecycle(Dispatch(approval.reservation_id, event))
    transition = _transition(book.ledger, copied)
    if transition.faults:
        raise InvalidCommit("native PAPER entry dispatch raised a reservation conflict")
    if transition.duplicate:
        after = None
        ledger = book.ledger
    else:
        if not transition.changed:
            raise InvalidCommit("native PAPER entry dispatch did not advance its reservation")
        expected = MemoryRiskRepository._current(base, RiskBook.PAPER)  # noqa: SLF001 -- Original lifecycle coordinates.
        after, applied = _lifecycle_unit(base, expected, transition)
        ledger = applied.ledger
    result = EntryCommitted(
        _receipt(held, state_copy=durable_state),
        _ledger(ledger),
        DispatchRecord.from_body(record.body()),
        transition.duplicate,
    )
    step = None if after is None else encode_paper_step(base, after, parent)
    return PaperEntryCalculation(base, after, result, step)


@dataclass(frozen=True, slots=True)
class PaperStateCalculation:
    before: _Root
    after: _Root
    result: StateEventsCommitted
    step: bytes


def prepare_native_paper_states(
    base: _Root, unit: PreparedStateEvents, *, parent: str
) -> PaperStateCalculation:
    """Original state validators/STEP; DATA alone never authorizes publication."""
    if type(unit) is not PreparedStateEvents:
        raise InvalidCommit("native PAPER exact state unit required")
    book = _paper_root_book(base)
    expected = _stamp(unit.expected)
    if expected != MemoryRiskRepository._current(base, RiskBook.PAPER):  # noqa: SLF001 -- Original state CAS coordinates.
        raise InvalidCommit("native PAPER initial state predecessor changed")
    records = _state_audit(unit.records, expected)
    states = _states(book, unit.state_updates, records, state_copy=durable_state)
    _trip_events(book.states, states, records)
    after_stamp = AdmissionStamp(RiskBook.PAPER, expected.revision + 1, records[-1].record_hash)
    result = StateEventsCommitted(
        expected, after_stamp, _state_items(records), tuple(durable_state(row) for row in states)
    )
    after = _Root(
        after_stamp.audit_head,
        MappingProxyType(
            {
                RiskBook.PAPER: _Book(
                    after_stamp.revision, states, book.ledger, book.cash_holds, None
                )
            }
        ),
        base.receipts,
        base.contexts,
        (*base.records, *(record.to_json().encode("ascii") for record in records)),
        base.clock,
        base.market,
    )
    return PaperStateCalculation(base, after, result, encode_paper_step(base, after, parent))


NativePaperCalculation = (
    PaperDecisionCalculation
    | PaperExpiryCalculation
    | PaperStateCalculation
    | PaperEntryCalculation
)
NativePaperOperationResult = NativePaperCalculation | NativePaperConfigurationResult


def prepare_native_paper_decision(  # noqa: C901, PLR0912 -- One closed native source/original request/context calculation; no publication.
    base: _Root, unit: PreparedDecision, source: NativePaperSourceV2, *, parent: str
) -> PaperDecisionCalculation:
    """Recalculate against the native owner's actual current root/source inside its FULL unit.

    The caller must supply these from the ORIGINAL paper.db owner and revalidate
    its physical publication. This pure function cannot install a root or mint a
    prepared-entry lease. Memory and LIVE entrypoints are deliberately unchanged.
    """
    book = _paper_root_book(base)
    if (
        type(unit) is not PreparedDecision
        or type(source) is not NativePaperSourceV2
        or source.recheck is not None
        or source.risk_revision != book.revision
        or source.risk_audit_head != base.head
        or source.reservation_ledger != book.ledger
        or not _digest_text(parent)
    ):
        raise InvalidCommit("native PAPER current source/root association changed")
    request, key, content = _request(unit.request)
    if key[0] is not RiskBook.PAPER:
        raise InvalidCommit("native PAPER decision names another book")
    previous = MemoryRiskRepository._find(base, key, content)  # noqa: SLF001 -- Original exact request identity algorithm.
    if previous is not None:
        return PaperDecisionCalculation(
            base,
            None,
            Committed(_receipt(previous, state_copy=durable_state), duplicate=True),
            None,
        )
    expected = _stamp(unit.expected)
    current = MemoryRiskRepository._current(base, RiskBook.PAPER)  # noqa: SLF001 -- Original admission stamp algorithm.
    if expected.book is not RiskBook.PAPER:
        raise InvalidCommit("native PAPER decision stamp names another book")
    if expected != current:
        return PaperDecisionCalculation(base, None, Stale(current), None)
    parts = _decision_parts(base, unit, request, key, content, expected, state_copy=durable_state)
    executable = parts.answer.verdict.effect is IntentEffect.RISK_INCREASING and (
        parts.answer.approval is not None or parts.answer.protection_approval is not None
    )
    binding = parts.binding
    if binding is None:
        if executable:
            raise InvalidCommit("native PAPER executable decision requires original full context")
    else:
        final = parts.records[-1]
        if binding.record_hash != final.record_hash:
            raise InvalidCommit("native PAPER context names another final record")
        context = _replayed_context(binding, final, parts.answer)
        if type(context) is not DecisionContextV3:
            raise InvalidCommit("native PAPER decision requires its original v3 context")
        supplied = context.payload.decision.inputs.native_paper
        if type(supplied) is not NativePaperSourceV2 or (
            canonical_bytes(supplied.model_dump(exclude={"recheck"}))
            != canonical_bytes(source.model_dump())
        ):
            raise InvalidCommit("native PAPER decision changes its current physical source")
        view = supplied.recheck
        if isinstance(request, RecheckRequest):
            prior = _prior_receipt(base, request, content)
            if prior is None:
                raise InvalidCommit("native PAPER recheck lacks its original committed receipt")
            approval = prior.answer.approval
            if approval is not None and approval.reservation_id is not None:
                if (
                    view is None
                    or view.prior_answer != prior.answer
                    or view.prior_record.to_json() != prior.records[-1].to_json()
                ):
                    raise InvalidCommit("native PAPER recheck changes its original receipt pair")
            elif view is not None:
                raise InvalidCommit("native PAPER recheck invents an original reservation")
        elif view is not None:
            raise InvalidCommit("native PAPER evaluation cannot carry a recheck view")
        if supplied.evaluation_ledger != parts.prior:
            raise InvalidCommit("native PAPER context differs from original supersession ledger")
        if executable:
            _executable_context_kernel(
                context, binding, final, parts.answer, parts.states, parts.prior, parts.ledger
            )
    candidate, result = _decision_candidate(base, parts, state_copy=durable_state)
    step = None if candidate is None else encode_paper_step(base, candidate, parent)
    return PaperDecisionCalculation(base, candidate, result, step)


def _paper_machine_rows(value: object) -> tuple[tuple[DispatchKey, str], ...]:
    pair_size = len(("key", "value"))
    if type(value) is not tuple or any(
        type(row) is not tuple
        or len(row) != pair_size
        or type(row[0]) is not DispatchKey
        or type(row[1]) is not str
        for row in value
    ):
        raise InvalidCommit("native PAPER complete machine rows required")
    checked = cast("tuple[tuple[DispatchKey, str], ...]", value)
    if len(dict(checked)) != len(checked):
        raise InvalidCommit("native PAPER duplicate machine key")
    return checked


@dataclass(frozen=True, slots=True)
class NativePaperMachineSnapshot:
    """Complete verified replay DATA; only an actual owner-issued checkpoint installs it."""

    publication_id: str
    risk_digest: str
    dispatches: tuple[tuple[DispatchKey, str], ...]
    orders: tuple[tuple[DispatchKey, str], ...]
    dispatch_states: tuple[tuple[DispatchKey, str], ...]

    def __post_init__(self) -> None:
        if not _digest_text(self.publication_id) or not _digest_text(self.risk_digest):
            raise InvalidCommit("native PAPER machine coordinates required")
        for rows in (self.dispatches, self.orders, self.dispatch_states):
            _paper_machine_rows(rows)
        dispatches, orders, states = (
            dict(self.dispatches),
            dict(self.orders),
            dict(self.dispatch_states),
        )
        if set(states) != set(dispatches) or not set(orders) <= set(dispatches):
            raise InvalidCommit("native PAPER machine inventory changed")
        for key, raw in dispatches.items():
            record = DispatchRecord.from_body(loads_strict(raw.encode("ascii")))
            if (
                record.key != key
                or record.scope.book is not RiskBook.PAPER
                or canonical_bytes(record.body()).decode("ascii") != raw
            ):
                raise InvalidCommit("native PAPER original machine dispatch required")
            if states[key] not in {"CREATED", "SENT", "NOT_SENT"}:
                raise InvalidCommit("native PAPER original machine state required")
            if key.purpose is DispatchPurpose.PRIMARY and key not in orders:
                raise InvalidCommit("native PAPER PRIMARY order inventory missing")
        adapter = TypeAdapter(OrderRecord)
        for key, raw in orders.items():
            order = adapter.validate_json(raw, strict=True)
            record = DispatchRecord.from_body(loads_strict(dispatches[key].encode("ascii")))
            if canonical_bytes(loads_strict(adapter.dump_json(order))).decode("ascii") != raw or (
                order.scope,
                order.key,
                order.family,
                order.client_id,
                order.quantity,
            ) != (
                record.scope,
                record.instrument,
                record.family,
                record.client_id,
                record.quantity,
            ):
                raise InvalidCommit("native PAPER machine order binding changed")


def _read_machine_checkpoint(work: NativePaperWork, digest: str) -> NativePaperMachineSnapshot:
    # Called only after actual backend return-registry authentication, with no await.
    _journal_data_originals()
    machine = work._machine_snapshot  # noqa: SLF001 -- Original actual-return registry attests this exact checkpoint.
    if type(machine) is not NativePaperMachineSnapshot or machine.risk_digest != digest:
        raise InvalidCommit("native PAPER read machine checkpoint changed")
    return machine


@dataclass(frozen=True, slots=True)
class PaperJournalCalculation:
    """Original E2/lifecycle DATA; applied does not establish a native FULL."""

    before: _Root
    after: _Root | None
    step: bytes | None
    record: DispatchRecord
    previous_order: OrderRecord
    order: OrderRecord
    evidence: LocalEvidence
    applied: bool


@dataclass(frozen=True, slots=True)
class PaperObservedCalculation:
    before: _Root
    after: _Root | None
    step: bytes | None
    record: DispatchRecord
    previous_order: OrderRecord
    order: OrderRecord
    evidence: OrderEvidence
    effects: tuple[OrderEffect, ...]
    origin_json: str
    applied: bool


@dataclass(frozen=True, slots=True)
class PaperPrimaryEffectDebt:
    publication_id: str
    dispatch_key: DispatchKey
    saved_sequence: int
    event_ordinal: int
    effects: tuple[OrderEffect, ...]


class NativePaperSystemPhase(Enum):
    TX1 = "TX1"
    TX2 = "TX2"
    O2 = "O2"
    SETTING_OUTCOME = "SETTING_OUTCOME"
    PROTECTION_OUTCOME = "PROTECTION_OUTCOME"


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativePaperSystemInput:
    """Captured actor DATA; only the original actor's issued scope accepts it."""

    repository: NativePaperRiskRepository
    actor: ReferenceType[object]
    engine: ReferenceType[object]
    task: ReferenceType[asyncio.Task[object]]
    lease: object
    root: _Root
    machine: NativePaperMachineSnapshot
    record: DispatchRecord
    phase: NativePaperSystemPhase
    evidence: LocalEvidence | None
    origin_json: str
    outcome: object | None
    deadline_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperSystemCalculation:
    """No-order SYSTEM transition DATA; applied never means a physical FULL."""

    before: _Root
    record: DispatchRecord
    phase: NativePaperSystemPhase
    evidence: LocalEvidence | None
    origin_json: str | None
    outcome_json: str | None
    applied: bool
    after: None = None
    step: None = None


for _system_data_kind in (_NativePaperSystemInput, PaperSystemCalculation):
    vars(copyreg)["_slotnames"](_system_data_kind)


_SYSTEM_DATA_CLASSES = tuple(
    (
        kind,
        kind.__mro__,
        tuple(vars(kind).items()),
        tuple(
            (value, value.__code__, value.__globals__)
            for value in vars(kind).values()
            if type(value) is FunctionType
        ),
    )
    for kind in (_NativePaperSystemInput, PaperSystemCalculation)
)
_SYSTEM_PHASE_CLASS = NativePaperSystemPhase
_SYSTEM_PHASE_MRO = NativePaperSystemPhase.__mro__
_SYSTEM_PHASE_LAYOUT = tuple(vars(NativePaperSystemPhase).items())
_SYSTEM_PHASE_LOOKUPS = tuple(
    (base, name, vars(base).get(name))
    for base in _SYSTEM_PHASE_MRO
    for name in ("__getattribute__", "__getattr__", "__eq__", "__hash__", "__dict__")
)
_SYSTEM_PHASE_MEMBERS = tuple(
    (member, member.name, member.value) for member in NativePaperSystemPhase
)


def _system_data_originals() -> None:
    if (
        NativePaperSystemPhase is not _SYSTEM_PHASE_CLASS
        or _SYSTEM_PHASE_CLASS.__mro__ != _SYSTEM_PHASE_MRO
        or tuple(vars(_SYSTEM_PHASE_CLASS)) != tuple(name for name, _value in _SYSTEM_PHASE_LAYOUT)
        or any(
            vars(_SYSTEM_PHASE_CLASS).get(name) is not value for name, value in _SYSTEM_PHASE_LAYOUT
        )
        or any(vars(base).get(name) is not value for base, name, value in _SYSTEM_PHASE_LOOKUPS)
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PHASE_REQUIRED")
    for member, name, value in _SYSTEM_PHASE_MEMBERS:
        fields = object.__getattribute__(member, "__dict__")
        if (
            type(fields) is not dict
            or type(fields.get("_name_")) is not str
            or type(fields.get("_value_")) is not str
            or fields["_name_"] != name
            or fields["_value_"] != value
        ):
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PHASE_REQUIRED")
    for kind, mro, layout, functions in _SYSTEM_DATA_CLASSES:
        if (
            globals().get(kind.__name__) is not kind
            or kind.__mro__ != mro
            or tuple(vars(kind)) != tuple(name for name, _value in layout)
            or any(vars(kind).get(name) is not value for name, value in layout)
            or any(
                operation.__code__ is not code or operation.__globals__ is not namespace
                for operation, code, namespace in functions
            )
        ):
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_DATA_REQUIRED")


def native_paper_system_input_type() -> type[_NativePaperSystemInput]:
    _system_data_originals()
    return _NativePaperSystemInput


def native_paper_system_calculation_type() -> type[PaperSystemCalculation]:
    _system_data_originals()
    return PaperSystemCalculation


def _system_actor_operation(name: str, captured: object = None) -> FunctionType:
    if captured is not None:
        if type(captured) is not _NativePaperSystemInput:
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_SYSTEM_INPUT_REQUIRED")
        resolver = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_protection_risk_operation"
        )
        selected = resolver("protection_actor_operation")(captured, name)
        if selected is not None:
            return cast("FunctionType", selected)
    _journal_issuer_definition()
    module = sys.modules.get("trader.sys.service.paper_order_records")
    if type(module) is not ModuleType:
        raise InvalidCommit("PAPER_SYSTEM_ACTUAL_ACTOR_MODULE_REQUIRED")
    issuer = vars(module).get("_NATIVE_PAPER_JOURNAL_ISSUER")
    if type(issuer) is not _JOURNAL_ISSUER_CLASS:
        raise InvalidCommit("PAPER_SYSTEM_ACTUAL_ACTOR_ISSUER_REQUIRED")
    _JOURNAL_ISSUER_CHECK(issuer)
    operation = next(
        (operation for label, operation, _code, _globals in issuer.operations if label == name),
        None,
    )
    if operation is None:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_ACTOR_OPERATION_UNAVAILABLE")
    return operation


def _check_native_paper_system(
    value: object, *, caller: bool, current: bool = True
) -> _NativePaperSystemInput:
    kind = native_paper_system_input_type()
    if type(value) is not kind:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CAPTURE_REQUIRED")
    captured = value
    if type(captured.phase) is not NativePaperSystemPhase or not any(
        captured.phase is member for member, _name, _value in _SYSTEM_PHASE_MEMBERS
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PHASE_REQUIRED")
    _system_actor_operation("_system_capture_current", captured)(
        captured, caller=caller, current=current
    )
    return captured


def prepare_native_paper_system(  # noqa: C901, PLR0912 -- Keep original SETTINGS guards plus a distinct protection issuer.
    captured: _NativePaperSystemInput,
    machine: NativePaperMachineSnapshot,
    *,
    parent: str,
) -> PaperSystemCalculation:
    """Validate a distinct no-order step; Store owns the ORIGINAL machine reducer."""
    _check_native_paper_system(captured, caller=False)
    if machine != captured.machine or parent != machine.risk_digest:
        raise InvalidCommit("PAPER_SYSTEM_CURRENT_MACHINE_REQUIRED")
    resolver = _require_native_paper_system_execution(
        _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_protection_risk_operation"
    )
    if resolver("protection_actor_operation")(captured, "_system_capture_current") is not None:
        return cast(
            "PaperSystemCalculation",
            resolver("prepare_protection_system")(captured, machine, parent=parent),
        )
    record, phase, evidence = captured.record, captured.phase, captured.evidence
    if (
        record.scope.book is not RiskBook.PAPER
        or record.key.purpose is not DispatchPurpose.SETTING_LEVERAGE
        or any(
            value is not None
            for value in (record.kind, record.client_id, record.side, record.quantity)
        )
        or record.reduce_only
        or record.safety_exit
        or (
            phase is NativePaperSystemPhase.TX1
            and (evidence is not None or captured.outcome is not None)
        )
    ):
        raise InvalidCommit("PAPER_SYSTEM_EXACT_NO_ORDER_SETTING_REQUIRED")
    old = dict(machine.dispatches).get(record.key)
    state = dict(machine.dispatch_states).get(record.key)
    if old is not None and old != canonical_bytes(record.body()).decode("ascii"):
        raise InvalidCommit("PAPER_SYSTEM_IMMUTABLE_DISPATCH_CHANGED")
    outcome_json = None
    if phase is NativePaperSystemPhase.TX1:
        applied = old is None
    elif phase is NativePaperSystemPhase.TX2:
        if (
            old is None
            or type(evidence) is not LocalEvidence
            or evidence.action is not LocalAction.TX2_COMMITTED
        ):
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_TX2_REQUIRED")
        if state not in {"CREATED", "SENT"}:
            raise InvalidCommit("PAPER_SYSTEM_TX2_FROM_STATE_REFUSED")
        applied = state == "CREATED"
    elif phase is NativePaperSystemPhase.O2:
        if (
            old is None
            or type(evidence) is not LocalEvidence
            or evidence.action not in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
            or state not in {"CREATED", "NOT_SENT"}
        ):
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_O2_REQUIRED")
        applied = state == "CREATED"
    else:
        if (
            old is None
            or state not in {"SENT", "OUTCOME"}
            or evidence is not None
            or captured.outcome is None
        ):
            raise InvalidCommit("PAPER_SYSTEM_ACTUAL_SETTING_OUTCOME_REQUIRED")
        outcome_json = _system_actor_operation("_system_outcome_json", captured)(captured)
        if type(outcome_json) is not str:
            raise InvalidCommit("PAPER_SYSTEM_CLOSED_SETTING_OUTCOME_REQUIRED")
        applied = state == "SENT"
    return PaperSystemCalculation(
        before=captured.root,
        record=record,
        phase=phase,
        evidence=evidence,
        origin_json=captured.origin_json,
        outcome_json=outcome_json,
        applied=applied,
    )


NativePaperPublicationResult = (
    NativePaperOperationResult
    | PaperJournalCalculation
    | PaperObservedCalculation
    | PaperSystemCalculation
)
NativePaperPublicationCalculation = (
    NativePaperCalculation
    | PaperJournalCalculation
    | PaperObservedCalculation
    | PaperSystemCalculation
)


class NativePaperPrimaryQueryPreQueueDeadlineError(InvalidCommit):
    """The original QUERY method refused H before creating any NativeWork."""


@dataclass(frozen=True, slots=True)
class PaperPrimaryQueryDisposition:
    """Original physical markers observed after reap; never publication authority."""

    markers: tuple[str, ...]
    body_error: BaseException | None
    work_created: bool


@dataclass(slots=True, eq=False)
class _QueryDisposition:
    captured: _NativePaperQueryInput
    members: tuple[object, ...]
    lock: Lock
    markers: tuple[str, ...] = ()
    body_error: BaseException | None = None
    work: NativePaperWork | None = None


_JOURNAL_DATA_ORIGINALS = tuple(
    (
        kind.__name__,
        kind,
        kind.__mro__,
        tuple(vars(kind).items()),
        tuple(
            (value, value.__code__, value.__globals__)
            for value in vars(kind).values()
            if type(value) is FunctionType
        ),
    )
    for kind in (
        NativePaperMachineSnapshot,
        PaperJournalCalculation,
        PaperObservedCalculation,
        PaperPrimaryEffectDebt,
        _QueryDisposition,
        PaperPrimaryQueryDisposition,
    )
)


def _journal_data_originals() -> None:
    # Fixed defining DATA classes, no registration and no issuance from this fence.
    for name, kind, mro, slots, functions in _JOURNAL_DATA_ORIGINALS:
        if globals().get(name) is not kind or kind.__mro__ != mro:
            raise InvalidCommit("native PAPER original journal DATA class required")
        actual = dict(vars(kind))
        expected = dict(slots)
        # copyreg may add precisely its truthful slot-name cache to a slots class.
        cache = actual.pop("__slotnames__", None) if "__slotnames__" not in expected else None
        if cache is not None and (type(cache) is not list or cache != list(kind.__slots__)):
            raise InvalidCommit("native PAPER journal slot cache changed")
        if set(actual) != set(expected) or any(actual[key] is not value for key, value in slots):
            raise InvalidCommit("native PAPER original journal DATA layout required")
        if any(
            function.__code__ is not code or function.__globals__ is not namespace
            for function, code, namespace in functions
        ):
            raise InvalidCommit("native PAPER original journal DATA code required")


def native_paper_machine_snapshot_type() -> type[NativePaperMachineSnapshot]:
    _journal_data_originals()
    return NativePaperMachineSnapshot


def _paper_terminal_event(
    ledger: ReservationLedger, record: DispatchRecord, order: OrderRecord, evidence: LocalEvidence
) -> tuple[str, ReservationEvent]:
    # Same original OMS note/key codec and unique reservation binding; no Store import.
    note = loads_strict(note_payload(record.key, evidence))
    if type(note) is not dict or set(note) != {"key", "evidence"}:
        raise InvalidCommit("native PAPER original O2 evidence required")
    cause = content_hash({"dk": canonical_bytes(note["key"]).decode("ascii"), "evidence": note})
    matches = tuple(
        item
        for item in ledger.items
        if item.spec.original.intent_id == record.key.intent_id
        and item.spec.original.key == order.key
        and item.spec.original.quantity == Fraction(order.quantity)
        and item.binding is not None
        and item.binding.book is RiskBook.PAPER
        and item.binding.key == order.key
        and item.binding.client_order_id == order.client_id
    )
    if len(matches) != 1:
        raise InvalidCommit("native PAPER unique original reservation required")
    item = matches[0]
    if item.conflicts or item.known_filled_units != Fraction(order.cumulative_quantity):
        raise InvalidCommit("native PAPER O2 requires unique original fills")
    return item.spec.original.reservation_id, ReservationEvent(
        ReservationEventKind.TERMINAL,
        cause,
        OrderBinding(RiskBook.PAPER, order.key, item.spec.original.trade_ref, order.client_id),
        Fraction(order.cumulative_quantity),
        content_hash(note),
    )


def _primary_observed_data(text: str) -> dict[str, Any]:
    """Closed scalar replay DATA; parsing never authenticates a Source receiver."""
    if type(text) is not str:
        raise InvalidCommit("PAPER_PRIMARY_ORIGIN_TEXT_REQUIRED")
    raw = text.encode("ascii")
    value = loads_strict(raw)
    fields = {
        "format",
        "economic_publication_id",
        "economic_event_id",
        "economic_audit_sequence",
        "economic_cut_sha256",
        "transition_event_id",
        "transition_audit_sequence",
        "transition_sha256",
        "dispatch_json",
        "saved_sequence",
        "event_ordinal",
        "event_count",
        "events_sha256",
        "previous_observation_id",
        "evidence_json",
        "effects_json",
        "fill_ids_json",
        "disposition",
    }
    integers = {
        "economic_audit_sequence",
        "transition_audit_sequence",
        "saved_sequence",
        "event_ordinal",
        "event_count",
    }
    if (
        type(value) is not dict
        or set(value) != fields
        or canonical_bytes(value) != raw
        or value["format"] != "trader.native-paper-primary-observed.v1"
        or value["disposition"] not in {"APPLIED", "DUPLICATE"}
        or any(type(value[name]) is not int or value[name] < 0 for name in integers)
        or value["event_count"] <= value["event_ordinal"]
        or any(
            type(value[name]) is not str for name in fields - integers - {"previous_observation_id"}
        )
        or any(
            not _digest_text(value[name])
            for name in (
                "economic_publication_id",
                "economic_event_id",
                "economic_cut_sha256",
                "transition_event_id",
                "transition_sha256",
                "events_sha256",
            )
        )
        or (
            value["previous_observation_id"] is not None
            and not _digest_text(value["previous_observation_id"])
        )
    ):
        raise InvalidCommit("PAPER_PRIMARY_ORIGIN_FIELDS_CHANGED")
    for name in ("dispatch_json", "evidence_json", "effects_json", "fill_ids_json"):
        if canonical_bytes(loads_strict(value[name].encode("ascii"))) != value[name].encode(
            "ascii"
        ):
            raise InvalidCommit("PAPER_PRIMARY_ORIGIN_NONCANONICAL")
    fills = TypeAdapter(tuple[str, ...]).validate_json(value["fill_ids_json"], strict=True)
    if any(not item for item in fills) or len(set(fills)) != len(fills):
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_FILL_IDS_REQUIRED")
    TypeAdapter(tuple[OrderEffect, ...]).validate_json(value["effects_json"], strict=True)
    return cast("dict[str, Any]", value)


def _primary_query_data(text: str) -> dict[str, Any]:
    """Closed QUERY-origin DATA; no Task, native read or publication permission."""
    if type(text) is not str:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGIN_FIELDS_CHANGED")
    raw = text.encode("ascii")
    value = loads_strict(raw)
    fields = {
        "format",
        "head_publication_id",
        "served_event_id",
        "served_audit_sequence",
        "served_sequence",
        "served_revision",
        "served_transition_sha256",
        "dispatch_json",
        "evidence_json",
        "effects_json",
        "fills_json",
        "projection",
        "observed_boot_id",
    }
    integers = {"served_audit_sequence", "served_sequence", "served_revision"}
    if (
        type(value) is not dict
        or set(value) != fields
        or canonical_bytes(value) != raw
        or value["format"] != "trader.native-paper-primary-query.v1"
        or value["projection"] != "trader_domain.paper_ports.project_order.v1"
        or any(type(value[name]) is not int or value[name] <= 0 for name in integers)
        or any(type(value[name]) is not str for name in fields - integers)
        or any(
            not _digest_text(value[name])
            for name in (
                "head_publication_id",
                "served_event_id",
                "served_transition_sha256",
            )
        )
    ):
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGIN_FIELDS_CHANGED")
    # The registered Source authenticates this boot at publication. Historical
    # decoding validates only the original grammar, never the current host boot.
    classify_boot(value["observed_boot_id"], value["observed_boot_id"])
    for name in ("dispatch_json", "evidence_json", "effects_json", "fills_json"):
        encoded = value[name].encode("ascii")
        if canonical_bytes(loads_strict(encoded)) != encoded:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGIN_NONCANONICAL")
    TypeAdapter(tuple[OrderEffect, ...]).validate_json(value["effects_json"], strict=True)
    fills = loads_strict(value["fills_json"].encode("ascii"))
    if type(fills) is not list:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_FILLS_REQUIRED")
    seen: set[tuple[str, str]] = set()
    for cell in fills:
        if (
            type(cell) is not dict
            or set(cell) != {"trade_id", "order_id", "quantity", "price", "event_time_ms", "utc_ns"}
            or any(
                type(cell[name]) is not str or not cell[name]
                for name in (
                    "trade_id",
                    "order_id",
                    "quantity",
                    "price",
                )
            )
            or any(
                type(cell[name]) is not int or cell[name] < 0
                for name in (
                    "event_time_ms",
                    "utc_ns",
                )
            )
            or (cell["order_id"], cell["trade_id"]) in seen
        ):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_FILLS_REQUIRED")
        seen.add((cell["order_id"], cell["trade_id"]))
    return cast("dict[str, Any]", value)


def _primary_query_fills(
    record: DispatchRecord,
    previous: OrderRecord,
    changed: OrderRecord,
    evidence: OrderEvidence,
    served: PaperSaved,
) -> tuple[PaperFillFacts, ...]:
    """Select the original complete own-fill suffix at an exact native boundary."""
    result = evidence.result
    if type(served) is not PaperSaved or type(result) is not VenueResult:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_SAVED_RESULT_REQUIRED")
    native = result.snapshot
    if type(native) is not VenueOrder or record.client_id is None:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_NATIVE_ORDER_REQUIRED")
    if changed.cumulative_quantity == previous.cumulative_quantity:
        return ()
    if changed.cumulative_quantity < previous.cumulative_quantity:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_FILL_PREFIX_REQUIRED")
    own = tuple(
        row
        for row in served.transition.fills
        if row.fill.client_id == record.client_id
        and row.fill.order_id == native.order_id
        and row.fill.key == record.instrument
        and row.fill.ownership is Ownership.OWN
    )
    total = Fraction(0)
    prior = Fraction(previous.cumulative_quantity)
    suffix: list[PaperFillFacts] = []
    boundary = prior == 0
    seen: set[tuple[str, str]] = set()
    for row in own:
        fill = row.fill
        if (
            (fill.order_id, fill.trade_id) in seen
            or fill.scope != record.scope
            or fill.side is not record.side
            or fill.quantity <= 0
        ):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_NATIVE_FILL_REQUIRED")
        seen.add((fill.order_id, fill.trade_id))
        if boundary:
            suffix.append(row)
        total += Fraction(fill.quantity)
        if not boundary:
            if total == prior:
                boundary = True
            elif total > prior:
                raise InvalidCommit("PAPER_PRIMARY_QUERY_FILL_PREFIX_REQUIRED")
    if not boundary or total != Fraction(changed.cumulative_quantity):
        raise InvalidCommit("PAPER_PRIMARY_QUERY_FILL_PREFIX_REQUIRED")
    return tuple(suffix)


def _primary_query_fill_json(fills: tuple[PaperFillFacts, ...]) -> str:
    return canonical_bytes(
        [
            {
                "trade_id": row.fill.trade_id,
                "order_id": row.fill.order_id,
                "quantity": str(row.fill.quantity),
                "price": str(row.fill.price),
                "event_time_ms": row.fill.event_time_ms,
                "utc_ns": row.utc_ns,
            }
            for row in fills
        ]
    ).decode("ascii")


def _primary_query_lifecycle(
    ledger: ReservationLedger,
    record: DispatchRecord,
    previous: OrderRecord,
    evidence: OrderEvidence,
    served: PaperSaved,
    origin: dict[str, Any],
) -> tuple[OrderRecord, tuple[OrderEffect, ...], ReservationTransition | None]:
    """Original E2/H1 arithmetic; a successful calculation issues no QUERY witness."""
    if (
        type(evidence) is not OrderEvidence
        or evidence.source is not EvidenceSource.QUERY
        or evidence.event is not None
        or type(evidence.result) is not VenueResult
        or type(evidence.result.snapshot) is not VenueOrder
    ):
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_EVIDENCE_REQUIRED")
    note = loads_strict(note_payload(record.key, evidence))
    if type(note) is not dict:
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_NOTE_REQUIRED")
    changed, effects = apply_evidence(previous, evidence)
    item = cast("Any", _primary_reservation(ledger, record, previous))
    if item.known_filled_units != Fraction(previous.cumulative_quantity):
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_UNIQUE_FILL_PREFIX_REQUIRED")
    fills = _primary_query_fills(record, previous, changed, evidence, served)
    if origin["fills_json"] != _primary_query_fill_json(fills):
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_FILL_FACTS_CHANGED")
    transition = None
    if fills:
        binding = OrderBinding(
            RiskBook.PAPER, previous.key, item.spec.original.trade_ref, previous.client_id
        )
        direction = Side.BUY if item.spec.original.direction.value == "LONG" else Side.SELL
        delta = Fraction(changed.cumulative_quantity) - Fraction(previous.cumulative_quantity)
        if (
            any(row.fill.side is not direction for row in fills)
            or sum((Fraction(row.fill.quantity) for row in fills), Fraction(0)) != delta
        ):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_FILL_FACTS_CHANGED")
        cause = content_hash({"dk": canonical_bytes(note["key"]).decode("ascii"), "evidence": note})
        fact = ReservationEvent(
            ReservationEventKind.FILL, cause, binding, delta, content_hash(note)
        )
        transition = _transition(ledger, _lifecycle(Fill(item.spec.original.reservation_id, fact)))
        if transition.duplicate or transition.faults or not transition.changed:
            raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_FILL_LIFECYCLE_REFUSED")
        ledger = transition.ledger
    transition = _primary_observed_terminal(
        ledger, record, previous, evidence, {"disposition": "APPLIED"}, transition
    )
    return changed, effects, transition


def prepare_native_paper_query(
    base: _Root,
    machine: NativePaperMachineSnapshot,
    record: DispatchRecord,
    evidence: OrderEvidence,
    origin_json: str,
    served: PaperSaved,
    *,
    parent: str,
) -> PaperObservedCalculation:
    """Derive one immutable original E2/H1 QUERY candidate without native authority."""
    _journal_data_originals()
    book = _paper_root_book(base)
    origin = _primary_query_data(origin_json)
    if (
        type(machine) is not NativePaperMachineSnapshot
        or type(record) is not DispatchRecord
        or record.key.purpose is not DispatchPurpose.PRIMARY
        or record.kind is not JournalOrderKind.ORDER
        or record.scope.book is not RiskBook.PAPER
        or record.reduce_only
        or record.safety_exit
        or record.client_id is None
        or type(evidence) is not OrderEvidence
        or evidence.source is not EvidenceSource.QUERY
        or evidence.event is not None
        or type(evidence.result) is not VenueResult
        or type(evidence.result.snapshot) is not VenueOrder
        or machine.risk_digest != parent
        or machine.publication_id != origin["head_publication_id"]
        or dict(machine.dispatch_states).get(record.key) != "SENT"
        or dict(machine.dispatches).get(record.key)
        != canonical_bytes(record.body()).decode("ascii")
        or origin["dispatch_json"] != canonical_bytes(record.body()).decode("ascii")
        or type(served) is not PaperSaved
        or served.transition.scope != record.scope
        or origin["served_event_id"] != served.event_id
        or origin["served_sequence"] != served.sequence
        or origin["served_audit_sequence"] != served.audit_sequence
        or origin["served_revision"] != served.revision
        or origin["served_transition_sha256"]
        != sha256(encode_transition(served.transition)).hexdigest()
    ):
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_SENT_SAVED_REQUIRED")
    previous_raw = dict(machine.orders).get(record.key)
    if previous_raw is None:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_SENT_SAVED_REQUIRED")
    previous = TypeAdapter(OrderRecord).validate_json(previous_raw, strict=True)
    note = loads_strict(note_payload(record.key, evidence))
    if type(note) is not dict or origin["evidence_json"] != canonical_bytes(
        note["evidence"]
    ).decode("ascii"):
        raise InvalidCommit("PAPER_PRIMARY_EXACT_ORIGINAL_EVIDENCE_REQUIRED")
    changed, effects, transition = _primary_query_lifecycle(
        book.ledger, record, previous, evidence, served, origin
    )
    expected = canonical_bytes(
        loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(effects))
    ).decode("ascii")
    if origin["effects_json"] != expected:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_EFFECTS_CHANGED")
    after, step = None, None
    if transition is not None:
        stamp = MemoryRiskRepository._current(base, RiskBook.PAPER)  # noqa: SLF001 -- Original same-book lifecycle unit, matching the observed producer.
        after, _applied = _lifecycle_unit(base, stamp, transition)
        step = encode_paper_step(base, after, parent)
    return PaperObservedCalculation(
        base, after, step, record, previous, changed, evidence, effects, origin_json, applied=True
    )


def _primary_reservation(
    ledger: ReservationLedger, record: DispatchRecord, order: OrderRecord
) -> object:
    matches = tuple(
        item
        for item in ledger.items
        if (
            item.spec.original.intent_id == record.key.intent_id
            and item.spec.original.key == order.key
            and item.spec.original.quantity == Fraction(order.quantity)
            and item.binding is not None
            and item.binding.book is RiskBook.PAPER
            and item.binding.key == order.key
            and item.binding.client_order_id == order.client_id
            and item.binding.trade_ref == item.spec.original.trade_ref
        )
    )
    if len(matches) != 1 or matches[0].conflicts:
        raise InvalidCommit("PAPER_PRIMARY_UNIQUE_ORIGINAL_RESERVATION_REQUIRED")
    return matches[0]


def _primary_observed_lifecycle(
    ledger: ReservationLedger,
    record: DispatchRecord,
    previous: OrderRecord,
    evidence: OrderEvidence,
    origin: dict[str, Any],
) -> tuple[OrderRecord, tuple[OrderEffect, ...], ReservationTransition | None]:
    note = loads_strict(note_payload(record.key, evidence))
    if type(note) is not dict:
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_NOTE_REQUIRED")
    changed, effects = apply_evidence(previous, evidence)
    item = cast("Any", _primary_reservation(ledger, record, previous))
    if item.known_filled_units != Fraction(previous.cumulative_quantity):
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_UNIQUE_FILL_PREFIX_REQUIRED")
    event = evidence.event
    if type(event) is not OrderEvent:
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_STREAM_EVENT_REQUIRED")
    fills = TypeAdapter(tuple[str, ...]).validate_json(origin["fill_ids_json"], strict=True)
    delta = changed.cumulative_quantity - previous.cumulative_quantity
    transition = None
    cause = content_hash({"dk": canonical_bytes(note["key"]).decode("ascii"), "evidence": note})
    binding = OrderBinding(
        RiskBook.PAPER, previous.key, item.spec.original.trade_ref, previous.client_id
    )
    if delta > 0:
        if (
            fills != (event.trade_id,)
            or event.last_quantity != delta
            or event.last_price is None
            or event.order_trade_time_ms is None
            or event.side
            is not (Side.BUY if item.spec.original.direction.value == "LONG" else Side.SELL)
            or origin["disposition"] != "APPLIED"
        ):
            raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_NATIVE_FILL_FACTS_REQUIRED")
        fact = ReservationEvent(
            ReservationEventKind.FILL, cause, binding, Fraction(delta), content_hash(note)
        )
        transition = _transition(ledger, _lifecycle(Fill(item.spec.original.reservation_id, fact)))
        if transition.duplicate or transition.faults or not transition.changed:
            raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_FILL_LIFECYCLE_REFUSED")
        ledger = transition.ledger
    elif fills:
        raise InvalidCommit("PAPER_PRIMARY_FILL_WITHOUT_ORIGINAL_DELTA")
    transition = _primary_observed_terminal(ledger, record, previous, evidence, origin, transition)
    return changed, effects, transition


def _primary_observed_terminal(
    ledger: ReservationLedger,
    record: DispatchRecord,
    previous: OrderRecord,
    evidence: OrderEvidence,
    origin: dict[str, Any],
    transition: ReservationTransition | None,
) -> ReservationTransition | None:
    note = loads_strict(note_payload(record.key, evidence))
    if type(note) is not dict:
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_NOTE_REQUIRED")
    changed, _effects = apply_evidence(previous, evidence)
    item = cast("Any", _primary_reservation(ledger, record, previous))
    delta = changed.cumulative_quantity - previous.cumulative_quantity
    cause = content_hash({"dk": canonical_bytes(note["key"]).decode("ascii"), "evidence": note})
    binding = OrderBinding(
        RiskBook.PAPER, previous.key, item.spec.original.trade_ref, previous.client_id
    )
    if origin["disposition"] == "DUPLICATE":
        if delta != 0:
            raise InvalidCommit("PAPER_PRIMARY_DUPLICATE_CANNOT_ADD_FILL")
    elif changed.state in {
        OrderState.FILLED,
        OrderState.CANCELED,
        OrderState.EXPIRED,
        OrderState.REJECTED,
    }:
        fact = ReservationEvent(
            ReservationEventKind.TERMINAL,
            cause,
            binding,
            Fraction(changed.cumulative_quantity),
            content_hash(note),
        )
        terminal = _transition(
            ledger, _lifecycle(Terminal(item.spec.original.reservation_id, fact))
        )
        if terminal.faults:
            raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_TERMINAL_LIFECYCLE_REFUSED")
        if terminal.changed:
            transition, ledger = terminal, terminal.ledger
    elif changed.state is OrderState.UNKNOWN:
        fact = ReservationEvent(
            ReservationEventKind.UNKNOWN, cause, binding, None, content_hash(note)
        )
        unknown = _transition(ledger, _lifecycle(Unknown(item.spec.original.reservation_id, fact)))
        if unknown.faults:
            raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_UNKNOWN_LIFECYCLE_REFUSED")
        if unknown.changed:
            transition, ledger = unknown, unknown.ledger
    return transition


def prepare_native_paper_observed(
    base: _Root,
    machine: NativePaperMachineSnapshot,
    record: DispatchRecord,
    evidence: OrderEvidence,
    origin_json: str,
    *,
    parent: str,
) -> PaperObservedCalculation:
    """One original E2/H1 scalar candidate; no receiver/commit permission."""
    _journal_data_originals()
    book = _paper_root_book(base)
    origin = _primary_observed_data(origin_json)
    if (
        type(record) is not DispatchRecord
        or record.key.purpose is not DispatchPurpose.PRIMARY
        or record.kind is not JournalOrderKind.ORDER
        or record.scope.book is not RiskBook.PAPER
        or record.reduce_only
        or record.safety_exit
        or record.client_id is None
        or type(evidence) is not OrderEvidence
        or evidence.source is not EvidenceSource.STREAM
        or type(evidence.event) is not OrderEvent
        or machine.risk_digest != parent
        or dict(machine.dispatch_states).get(record.key) != "SENT"
        or dict(machine.dispatches).get(record.key)
        != canonical_bytes(record.body()).decode("ascii")
        or origin["dispatch_json"] != canonical_bytes(record.body()).decode("ascii")
    ):
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_SENT_OBSERVATION_REQUIRED")
    previous = TypeAdapter(OrderRecord).validate_json(dict(machine.orders)[record.key], strict=True)
    note = loads_strict(note_payload(record.key, evidence))
    if type(note) is not dict or origin["evidence_json"] != canonical_bytes(
        note["evidence"]
    ).decode("ascii"):
        raise InvalidCommit("PAPER_PRIMARY_EXACT_ORIGINAL_EVIDENCE_REQUIRED")
    changed, effects = apply_evidence(previous, evidence)
    expected_effects = canonical_bytes(
        loads_strict(TypeAdapter(tuple[OrderEffect, ...]).dump_json(effects))
    ).decode("ascii")
    if origin["effects_json"] != expected_effects:
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_EFFECTS_CHANGED")
    changed, effects, transition = _primary_observed_lifecycle(
        book.ledger, record, previous, evidence, origin
    )
    after, step = None, None
    if transition is not None:
        expected = MemoryRiskRepository._current(base, RiskBook.PAPER)  # noqa: SLF001 -- Original same-book lifecycle unit.
        after, _applied = _lifecycle_unit(base, expected, transition)
        step = encode_paper_step(base, after, parent)
    # Even duplicate/no-E2-change delivery has actual durable scalar progress.
    return PaperObservedCalculation(
        base, after, step, record, previous, changed, evidence, effects, origin_json, applied=True
    )


def prepare_native_paper_journal(
    base: _Root,
    machine: NativePaperMachineSnapshot,
    record: DispatchRecord,
    evidence: LocalEvidence,
    *,
    parent: str,
) -> PaperJournalCalculation:
    """Derive one original TX2 or O2 transition; no invocation/commit permission."""
    _journal_data_originals()
    book = _paper_root_book(base)
    if (
        type(machine) is not NativePaperMachineSnapshot
        or type(record) is not DispatchRecord
        or type(evidence) is not LocalEvidence
        or not _digest_text(parent)
        or machine.risk_digest != parent
    ):
        raise InvalidCommit("native PAPER original journal inputs required")
    if (
        record.kind is not JournalOrderKind.ORDER
        or record.key.purpose is not DispatchPurpose.PRIMARY
        or record.scope.book is not RiskBook.PAPER
        or record.reduce_only
        or record.safety_exit
        or record.client_id is None
        or record.quantity is None
    ):
        raise InvalidCommit("native PAPER PRIMARY journal required")
    raw = dict(machine.dispatches).get(record.key)
    old_json = dict(machine.orders).get(record.key)
    if raw != canonical_bytes(record.body()).decode("ascii") or old_json is None:
        raise InvalidCommit("native PAPER journal original TX1 changed")
    order = TypeAdapter(OrderRecord).validate_json(old_json, strict=True)
    state = dict(machine.dispatch_states).get(record.key)
    if evidence.action is LocalAction.TX2_COMMITTED and state != "CREATED":
        return PaperJournalCalculation(
            base, None, None, record, order, order, evidence, applied=False
        )
    if state != "CREATED" or order.state is not OrderState.CREATED:
        raise InvalidCommit("native PAPER journal requires actual CREATED predecessor")
    if evidence.action not in {
        LocalAction.TX2_COMMITTED,
        LocalAction.NOT_SENT,
        LocalAction.RESTART_NO_TX2,
    }:
        raise InvalidCommit("native PAPER journal local action unavailable")
    changed, _effects = apply_evidence(order, evidence)
    if evidence.action is LocalAction.TX2_COMMITTED:
        return PaperJournalCalculation(
            base, None, None, record, order, changed, evidence, applied=True
        )
    reservation_id, terminal = _paper_terminal_event(book.ledger, record, changed, evidence)
    transition = _transition(book.ledger, _lifecycle(Terminal(reservation_id, terminal)))
    if transition.duplicate or transition.faults or not transition.changed:
        raise InvalidCommit("native PAPER original O2 lifecycle refused")
    expected = MemoryRiskRepository._current(base, RiskBook.PAPER)  # noqa: SLF001 -- Original lifecycle coordinates, not a second derivation.
    after, _result = _lifecycle_unit(base, expected, transition)
    return PaperJournalCalculation(
        base,
        after,
        encode_paper_step(base, after, parent),
        record,
        order,
        changed,
        evidence,
        applied=True,
    )


@dataclass(frozen=True, slots=True)
class NativePaperRestoreData:
    """One original committed startup capture; its shape never establishes ownership."""

    risk_snapshot: bytes
    source: NativePaperSourceV2
    risk_digest: str
    machine: NativePaperMachineSnapshot | None = None

    def __post_init__(self) -> None:
        if (
            type(self.risk_snapshot) is not bytes
            or type(self.source) is not NativePaperSourceV2
            or not _digest_text(self.risk_digest)
        ):
            raise InvalidCommit("native PAPER restore requires exact original model DATA")
        if self.machine is not None and (
            type(self.machine) is not NativePaperMachineSnapshot
            or self.machine.risk_digest != self.risk_digest
        ):
            raise InvalidCommit("native PAPER restore machine coordinates differ")
        restored = decode_paper_root(self.risk_snapshot)
        book = restored.financial.books[0]
        if (
            self.source.recheck is not None
            or self.source.risk_revision != book.revision
            or self.source.risk_audit_head != restored.financial.head
            or self.source.reservation_ledger != book.ledger
        ):
            raise InvalidCommit("native PAPER restore risk/source coordinates differ")


def encode_native_paper_genesis(source: NativePaperSource) -> bytes:
    """Original GR1 allocation DATA -> native UNRESTORED states, never a restore verdict.

    Only the actual PaperRepository may establish the separately checked
    original GENESIS-only history and publish these bytes in its FULL unit.
    No policy, amount, FX, epoch, reservation or RESTORED state is invented here.
    """
    if type(source) is not NativePaperSource:
        raise InvalidCommit("native PAPER genesis requires its original economic source")
    projection = native_paper_projection(source)
    cut, policy = projection.cut, projection.policy
    ledger = cut.inputs.reservation_ledger
    if (
        ledger.items
        or ledger.revision != 0
        or cut.fill_ids
        or cut.income_ids
        or cut.settlements
        or cut.unpublished_scopes
        or any(account.positions or account.working_entries for account in projection.accounts)
    ):
        raise InvalidCommit("native PAPER genesis cannot reconstruct existing financial work")
    states = []
    venues = tuple(sorted({row.venue for row in policy.pools}, key=lambda venue: venue.value))
    for venue in venues:
        equity = sum(
            (
                Fraction(row.wallet) * Fraction(row.usd_price)
                for row in policy.pools
                if row.venue is venue
            ),
            Fraction(0),
        )
        states.append(
            RiskState.start(
                book=RiskBook.PAPER,
                scope=RiskScope.of_venue(venue),
                equity=_down(equity),
                durable=True,
                now_ns=cut.inputs.utc_ns,
            )
        )
    states.append(
        RiskState.start(
            book=RiskBook.PAPER,
            scope=RiskScope.aggregate(),
            equity=_down(projection.reference_equity),
            durable=True,
            now_ns=cut.inputs.utc_ns,
        )
    )
    value = PaperRiskRoot(
        "trader.paper-risk-root.v1",
        NativeFinancialState(
            1,
            GENESIS_HASH,
            (FinancialBook(RiskBook.PAPER, 0, tuple(states), ledger, ()),),
            (),
            (),
            (),
        ),
    )
    raw = _root_bytes(value)
    decode_paper_root(raw)
    return raw


_NATIVE_PAPER_BACKEND_SEAL: Final = object()
_NATIVE_PAPER_PUBLISHER_SEAL: Final = object()
_NATIVE_PAPER_WORK_SEAL: Final = object()
_NATIVE_PAPER_COMMIT_SEAL: Final = object()
_NATIVE_PAPER_JOURNAL_COMMIT_SEAL: Final = object()


@dataclass(frozen=True, slots=True, init=False)
class NativePaperPhysicalCommit:
    """Actual post-FULL receipt, issued at the original transaction exit.

    Model/hash agreement is not issuance. The only producer is the original
    PaperRepository callback after its SQLite transaction context returned.
    Financial accounting is separate from returning permission to an observer.
    """

    work: NativePaperWork
    capture: _WorkCapture
    calculation: NativePaperCalculation
    writer: object
    publication_id: str
    digest: str
    _seal: object

    def __init__(
        self,
        work: NativePaperWork,
        capture: _WorkCapture,
        calculation: NativePaperCalculation,
        writer: object,
        publication_id: str,
        *,
        seal: object,
    ) -> None:
        if (
            seal is not _NATIVE_PAPER_COMMIT_SEAL
            or type(work) is not NativePaperWork
            or type(calculation)
            not in (
                PaperDecisionCalculation,
                PaperExpiryCalculation,
                PaperStateCalculation,
                PaperEntryCalculation,
            )
            or type(capture) is not _WorkCapture
            or capture.seal is not _NATIVE_PAPER_WORK_SEAL
            or capture.registry.get(work) is not capture
            or calculation.before is not capture.before
            or calculation.after is None
            or calculation.step is None
            or writer is not capture.backend._writer  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or not _digest_text(publication_id)
            or work._physical_commit is not None  # noqa: SLF001 -- Original issued work/Store receipt custody.
        ):
            raise InvalidCommit("original native PAPER physical FULL receipt required")
        for name, value in (
            ("work", work),
            ("capture", capture),
            ("calculation", calculation),
            ("writer", writer),
            ("publication_id", publication_id),
            ("digest", body_digest(calculation.step)),
            ("_seal", seal),
        ):
            object.__setattr__(self, name, value)


def _issue_native_paper_commit(
    work: NativePaperWork,
    capture: _WorkCapture,
    calculation: NativePaperCalculation,
    writer: object,
    publication_id: str,
) -> NativePaperPhysicalCommit:
    # ONLY PaperRepository._publish_native_decision after the actual original
    # FULL transaction context returns, before fallible replay/observation.
    return NativePaperPhysicalCommit(
        work, capture, calculation, writer, publication_id, seal=_NATIVE_PAPER_COMMIT_SEAL
    )


@dataclass(frozen=True, slots=True, init=False)
class NativePaperJournalPhysicalCommit:
    """Distinct JOURNAL FULL evidence; TX2 does not fabricate a financial STEP.

    Construction is not issuance. The concrete Store's original committed-work
    registry must independently authenticate this exact receipt before any RAM
    machine installation or caller success, including after observer loss.
    """

    work: NativePaperWork
    capture: _WorkCapture
    calculation: PaperJournalCalculation | PaperObservedCalculation
    writer: object
    publication_id: str
    digest: str
    machine: NativePaperMachineSnapshot
    source: NativePaperSourceV2 | None
    _seal: object

    def __init__(  # noqa: PLR0913 -- Each original physical receipt join stays explicit, including its Store-registered source.
        self,
        work: NativePaperWork,
        capture: _WorkCapture,
        calculation: PaperJournalCalculation | PaperObservedCalculation,
        writer: object,
        publication_id: str,
        machine: NativePaperMachineSnapshot,
        *,
        source: NativePaperSourceV2 | None,
        seal: object,
    ) -> None:
        _journal_receipt_originals()
        _journal_data_originals()
        if (
            seal is not _NATIVE_PAPER_JOURNAL_COMMIT_SEAL
            or type(work) is not NativePaperWork
            or type(capture) is not _WorkCapture
            or type(calculation) not in (PaperJournalCalculation, PaperObservedCalculation)
            or type(machine) is not NativePaperMachineSnapshot
            or (source is not None and type(source) is not NativePaperSourceV2)
        ):
            raise InvalidCommit("native PAPER exact JOURNAL physical receipt required")
        work._issued()  # noqa: SLF001 -- Original owner-issued work registry before captured fields.
        digest = capture.risk_digest if calculation.step is None else body_digest(calculation.step)
        if (
            capture.seal is not _NATIVE_PAPER_WORK_SEAL
            or capture.registry.get(work) is not capture
            or work._capture is not capture  # noqa: SLF001
            or calculation.before is not capture.before
            or not calculation.applied
            or (calculation.after is None) != (calculation.step is None)
            or writer is not capture.backend._writer  # noqa: SLF001
            or not _digest_text(publication_id)
            or machine.publication_id != publication_id
            or machine.risk_digest != digest
            or work._physical_commit is not None  # noqa: SLF001
        ):
            raise InvalidCommit("native PAPER JOURNAL physical joins changed")
        for name, value in (
            ("work", work),
            ("capture", capture),
            ("calculation", calculation),
            ("writer", writer),
            ("publication_id", publication_id),
            ("digest", digest),
            ("machine", machine),
            ("source", source),
            ("_seal", seal),
        ):
            object.__setattr__(self, name, value)


_NATIVE_PAPER_SYSTEM_COMMIT_SEAL: Final = object()


@dataclass(frozen=True, slots=True, init=False)
class NativePaperSystemCommitReceipt:
    """Actual SYSTEM FULL DATA; the original backend registry separately proves issuance."""

    work: NativePaperWork
    capture: _WorkCapture
    calculation: PaperSystemCalculation
    writer: object
    publication_id: str
    digest: str
    machine: NativePaperMachineSnapshot
    source: NativePaperSourceV2 | None
    _seal: object

    def __init__(  # noqa: PLR0913 -- Each original physical receipt join stays explicit, including its Store-registered source.
        self,
        work: NativePaperWork,
        capture: _WorkCapture,
        calculation: PaperSystemCalculation,
        writer: object,
        publication_id: str,
        machine: NativePaperMachineSnapshot,
        *,
        source: NativePaperSourceV2 | None,
        seal: object,
    ) -> None:
        _system_receipt_originals()
        _system_data_originals()
        if (
            seal is not _NATIVE_PAPER_SYSTEM_COMMIT_SEAL
            or type(work) is not NativePaperWork
            or type(capture) is not _WorkCapture
            or type(calculation) is not PaperSystemCalculation
            or type(machine) is not NativePaperMachineSnapshot
            or (source is not None and type(source) is not NativePaperSourceV2)
        ):
            raise InvalidCommit("PAPER_SYSTEM_EXACT_PHYSICAL_RECEIPT_REQUIRED")
        work._issued()  # noqa: SLF001 -- Original actual work before captured fields.
        if (
            capture.seal is not _NATIVE_PAPER_WORK_SEAL
            or capture.kind is not NativePaperWorkKind.SYSTEM
            or capture.registry.get(work) is not capture
            or work._capture is not capture  # noqa: SLF001
            or calculation.before is not capture.before
            or not calculation.applied
            or object.__getattribute__(calculation, "after") is not None
            or object.__getattribute__(calculation, "step") is not None
            or writer is not capture.backend._writer  # noqa: SLF001
            or not _digest_text(publication_id)
            or machine.publication_id != publication_id
            or machine.risk_digest != capture.risk_digest
            or work._physical_commit is not None  # noqa: SLF001
        ):
            raise InvalidCommit("PAPER_SYSTEM_PHYSICAL_JOINS_CHANGED")
        for name, value in (
            ("work", work),
            ("capture", capture),
            ("calculation", calculation),
            ("writer", writer),
            ("publication_id", publication_id),
            ("digest", capture.risk_digest),
            ("machine", machine),
            ("source", source),
            ("_seal", seal),
        ):
            object.__setattr__(self, name, value)

    def check(self, work: NativePaperWork) -> None:
        """Check immutable past FULL joins; actual Store registry proves issuance."""
        _system_receipt_originals()
        _system_data_originals()
        if type(self) is not NativePaperSystemCommitReceipt or type(work) is not NativePaperWork:
            raise InvalidCommit("PAPER_SYSTEM_EXACT_PHYSICAL_RECEIPT_REQUIRED")
        work._issued()  # noqa: SLF001 -- Actual work, independent observer permission.
        capture = work._capture  # noqa: SLF001 -- Original registered capture.
        if (
            self._seal is not _NATIVE_PAPER_SYSTEM_COMMIT_SEAL
            or self.work is not work
            or self.capture is not capture
            or self.writer is not capture.backend._writer  # noqa: SLF001 -- Original writer identity only.
            or capture.kind is not NativePaperWorkKind.SYSTEM
            or type(self.calculation) is not PaperSystemCalculation
            or self.calculation.before is not capture.before
            or not self.calculation.applied
            or object.__getattribute__(self.calculation, "after") is not None
            or object.__getattribute__(self.calculation, "step") is not None
            or self.digest != capture.risk_digest
            or self.machine.publication_id != self.publication_id
            or self.machine.risk_digest != self.digest
            or work._physical_commit is not self  # noqa: SLF001 -- Actual backend publication witness.
        ):
            raise InvalidCommit("PAPER_SYSTEM_PHYSICAL_JOINS_CHANGED")


vars(copyreg)["_slotnames"](NativePaperSystemCommitReceipt)

_SYSTEM_RECEIPT_KIND = NativePaperSystemCommitReceipt
_SYSTEM_RECEIPT_MRO = NativePaperSystemCommitReceipt.__mro__
_SYSTEM_RECEIPT_LAYOUT = tuple(vars(NativePaperSystemCommitReceipt).items())
_SYSTEM_RECEIPT_FUNCTIONS = tuple(
    (value, value.__code__, value.__globals__)
    for _name, value in _SYSTEM_RECEIPT_LAYOUT
    if type(value) is FunctionType
)


def _system_receipt_originals() -> None:
    kind = _SYSTEM_RECEIPT_KIND
    if (
        NativePaperSystemCommitReceipt is not kind
        or kind.__mro__ != _SYSTEM_RECEIPT_MRO
        or tuple(vars(kind)) != tuple(name for name, _value in _SYSTEM_RECEIPT_LAYOUT)
        or any(vars(kind).get(name) is not value for name, value in _SYSTEM_RECEIPT_LAYOUT)
        or any(
            operation.__code__ is not code or operation.__globals__ is not namespace
            for operation, code, namespace in _SYSTEM_RECEIPT_FUNCTIONS
        )
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_RECEIPT_REQUIRED")


def native_paper_system_commit_type() -> type[NativePaperSystemCommitReceipt]:
    _system_receipt_originals()
    return NativePaperSystemCommitReceipt


def _issue_native_paper_system_commit(
    work: NativePaperWork,
    calculated: PaperSystemCalculation,
    writer: object,
    publication_id: str,
    machine: NativePaperMachineSnapshot,
    *,
    source: NativePaperSourceV2 | None,
) -> NativePaperSystemCommitReceipt:
    kind = native_paper_system_commit_type()
    return kind(
        work,
        work._capture,  # noqa: SLF001 -- Actual callback after FULL.
        calculated,
        writer,
        publication_id,
        machine,
        source=source,
        seal=_NATIVE_PAPER_SYSTEM_COMMIT_SEAL,
    )


@dataclass(frozen=True, slots=True, init=False, eq=False, weakref_slot=True)
class NativePaperBackend:
    """Closed original-paper.db binding; issued by the actual PaperRepository only."""

    _restore: Callable[[], NativePaperRestoreData]
    _publish: Callable[
        [NativePaperWork | NativePaperConfigurationWork], NativePaperPublicationResult
    ]
    _bind: Callable[[NativePaperRiskRepository, NativePaperBackend], None]
    _verify: Callable[[], None]
    _current: Callable[[NativePaperWork | NativePaperConfigurationWork], None]
    _capture: Callable[[NativePaperWork], NativePaperSourceV2]
    _committed: Callable[
        [
            NativePaperWork | NativePaperConfigurationWork,
            NativePaperPhysicalCommit
            | NativePaperJournalPhysicalCommit
            | NativePaperSystemCommitReceipt
            | NativePaperConfigurationCommit,
        ],
        None,
    ]
    _retire: Callable[
        [
            NativePaperWork | NativePaperConfigurationWork,
            NativePaperPhysicalCommit
            | NativePaperJournalPhysicalCommit
            | NativePaperSystemCommitReceipt
            | NativePaperConfigurationCommit
            | None,
        ],
        None,
    ]
    _returned: Callable[
        [
            NativePaperWork | NativePaperConfigurationWork,
            NativePaperPublicationResult | NativePaperSourceV2,
        ],
        None,
    ]
    _configuration_read: Callable[[NativePaperWork], object | None]
    _source: object
    _writer: object
    _clock: object
    _financial: object
    _policy: object
    _settings: object
    _schema: object
    _operations: tuple[object, ...]
    _seal: object
    _issuer: _NativePaperIssuer
    _origin: _ConstructorOrigin

    def __init__(self, source: object, *, issuer: _NativePaperIssuer, ticket: object) -> None:
        if type(issuer) is not _NativePaperIssuer:
            raise InvalidCommit("native PAPER canonical concrete issuer required")
        issuer.canonical()
        operations, origin = issuer._materialize(source, ticket, self)  # noqa: SLF001 -- Closed actual issuer consumes original binding ticket.
        (
            restore,
            publish,
            bind,
            verify,
            current,
            capture,
            committed,
            retire,
            returned,
            configuration_read,
        ) = operations
        writer = getattr(source, "owner", None)
        for name, value in (
            ("_restore", restore),
            ("_publish", publish),
            ("_bind", bind),
            ("_verify", verify),
            ("_current", current),
            ("_capture", capture),
            ("_committed", committed),
            ("_retire", retire),
            ("_returned", returned),
            ("_configuration_read", configuration_read),
            ("_source", source),
            ("_writer", writer),
            ("_clock", getattr(writer, "clock", None)),
            ("_financial", getattr(source, "financial", None)),
            ("_policy", getattr(getattr(source, "financial", None), "policy", None)),
            ("_settings", getattr(writer, "settings", None)),
            ("_schema", getattr(writer, "schema", None)),
            ("_operations", tuple(op.__func__ for op in operations)),
            ("_seal", _NATIVE_PAPER_BACKEND_SEAL),
            ("_issuer", issuer),
            ("_origin", origin),
        ):
            object.__setattr__(self, name, value)

    def check_metadata(self) -> None:
        if type(self) is not NativePaperBackend:
            raise InvalidCommit("actual original native PAPER backend required")
        _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_system_execution_current"
        )
        self._issuer.canonical()
        self._issuer._authenticate(self._source, self, _OriginCheck.CURRENT)  # noqa: SLF001 -- Actual closed native issuance registry.
        if (
            type(self) is not NativePaperBackend
            or self._seal is not _NATIVE_PAPER_BACKEND_SEAL
            or getattr(self._source, "owner", None) is not self._writer
            or getattr(self._writer, "clock", None) is not self._clock
            or getattr(self._writer, "closed", True) is not False
            or getattr(self._source, "financial", None) is not self._financial
            or getattr(self._financial, "owner", None) is not self._writer
            or getattr(self._financial, "policy", None) is not self._policy
            or getattr(self._writer, "settings", None) is not self._settings
            or getattr(self._writer, "schema", None) is not self._schema
        ):
            raise InvalidCommit("native PAPER backend lifetime changed")
        for operation, original in zip(
            (
                self._restore,
                self._publish,
                self._bind,
                self._verify,
                self._current,
                self._capture,
                self._committed,
                self._retire,
                self._returned,
                self._configuration_read,
            ),
            self._operations,
            strict=True,
        ):
            if not native_method_matches(
                operation, self._source, original
            ) or not native_method_matches(
                getattr(self._source, operation.__name__, None), self._source, original
            ):
                raise InvalidCommit("native PAPER backend original operation changed")

    def verify_physical(
        self,
        work: NativePaperWork | NativePaperConfigurationWork,
        receipt: NativePaperPhysicalCommit
        | NativePaperJournalPhysicalCommit
        | NativePaperSystemCommitReceipt
        | NativePaperConfigurationCommit,
    ) -> None:
        # Financial accounting authenticates the original post-FULL registry,
        # not current observation permission or an arbitrary publisher result.
        if type(self) is not NativePaperBackend or self._seal is not _NATIVE_PAPER_BACKEND_SEAL:
            raise InvalidCommit("native PAPER original physical backend required")
        self._issuer.canonical(current=False)
        self._issuer._authenticate(self._source, self, _OriginCheck.PHYSICAL)  # noqa: SLF001 -- Past genuine FULL origin, independent observer lifetime.
        operation = self._committed
        original = self._operations[6]
        if not native_method_matches(
            operation, self._source, original
        ) or not native_method_matches(
            getattr(self._source, operation.__name__, None), self._source, original
        ):
            raise InvalidCommit("native PAPER original physical registry changed")
        operation(work, receipt)

    def configuration_observation(self, work: NativePaperWork) -> object | None:
        """O(1) original Store observation registry; no supplied work field is proof."""
        self.check_metadata()
        operation = self._configuration_read
        original = self._operations[-1]
        if not native_method_matches(
            operation, self._source, original
        ) or not native_method_matches(
            getattr(self._source, operation.__name__, None),
            self._source,
            original,
        ):
            raise InvalidCommit("native configuration original observation method changed")
        return operation(work)

    def restore(self) -> NativePaperRestoreData:
        self.check_metadata()
        self._verify()
        result = self._restore()
        if type(result) is not NativePaperRestoreData:
            raise InvalidCommit("native PAPER restore returned foreign DATA")
        self.check_metadata()
        return result

    def publish(
        self, work: NativePaperWork | NativePaperConfigurationWork
    ) -> NativePaperPublicationResult:
        if type(work) not in (NativePaperWork, NativePaperConfigurationWork):
            raise InvalidCommit("issued native PAPER work required before Writer observation")
        if work._backend is not self or work._owner._store is not self:  # noqa: SLF001 -- Exact registered work/backend joins before any native callback.
            raise InvalidCommit("native PAPER work belongs to another backend")
        self.check_metadata()
        if type(work) is NativePaperWork:
            NativePaperWork.check_prewrite(work)
        else:
            work.check(caller=False)
        self._verify()
        result = self._publish(work)
        self._verify()
        self.check_metadata()
        return result


def _issue_native_paper_backend(source: object) -> NativePaperBackend:
    """Only the canonical original binding wrapper holds its one invocation ticket."""
    return _native_paper_issuer()._issue(source)  # noqa: SLF001 -- Only closed original binding ticket may issue.


@dataclass(frozen=True, slots=True, init=False)
class NativePaperPublisher:
    """Exact retained service methods, not an arbitrary asynchronous publication port."""

    _publish: Callable[[NativePaperWork], Awaitable[NativePaperPublicationCalculation]]
    _capture: Callable[[NativePaperWork], Awaitable[NativePaperSourceV2]]
    _retire: Callable[[], Awaitable[None]]
    _source: object
    _repository: NativePaperRiskRepository
    _backend: NativePaperBackend
    _operations: tuple[object, ...]
    _seal: object
    _configuration: (
        Callable[[NativePaperConfigurationWork], Awaitable[NativePaperConfigurationResult]] | None
    )
    _configuration_operation: object

    def __init__(
        self,
        publish: Callable[[NativePaperWork], Awaitable[NativePaperPublicationCalculation]],
        capture: Callable[[NativePaperWork], Awaitable[NativePaperSourceV2]],
        retire: Callable[[], Awaitable[None]],
        repository: NativePaperRiskRepository,
        backend: NativePaperBackend,
        *,
        seal: object,
        configuration: Callable[
            [NativePaperConfigurationWork], Awaitable[NativePaperConfigurationResult]
        ]
        | None = None,
    ) -> None:
        operations = (publish, capture, retire)
        if configuration is not None and (
            not isinstance(configuration, MethodType)
            or not isinstance(publish, MethodType)
            or configuration.__self__ is not publish.__self__
        ):
            raise InvalidCommit("native configuration requires the same retained publisher")
        if seal is not _NATIVE_PAPER_PUBLISHER_SEAL or any(
            not isinstance(op, MethodType) for op in operations
        ):
            raise InvalidCommit("native PAPER retained publisher binding required")
        if not isinstance(publish, MethodType):
            raise InvalidCommit("native PAPER original publisher method required")
        source = publish.__self__
        if (
            getattr(source, "repository", None) is not repository
            or getattr(source, "_backend", None) is not backend
            or any(not isinstance(op, MethodType) or op.__self__ is not source for op in operations)
        ):
            raise InvalidCommit("native PAPER retained publisher owner changed")
        for name, value in (
            ("_publish", publish),
            ("_capture", capture),
            ("_retire", retire),
            ("_source", source),
            ("_repository", repository),
            ("_backend", backend),
            ("_operations", tuple(op.__func__ for op in operations if isinstance(op, MethodType))),
            ("_seal", seal),
            ("_configuration", configuration),
            ("_configuration_operation", None if configuration is None else configuration.__func__),
        ):
            object.__setattr__(self, name, value)

    def check(self, repository: NativePaperRiskRepository) -> None:
        if type(self) is not NativePaperPublisher or type(self._backend) is not NativePaperBackend:
            raise InvalidCommit("native PAPER exact retained publisher/backend required")
        self._backend.check_metadata()
        if (
            type(self) is not NativePaperPublisher
            or self._seal is not _NATIVE_PAPER_PUBLISHER_SEAL
            or repository is not self._repository
            or repository._store is not self._backend  # noqa: SLF001 -- Exact original native owner/work custody.
            or (
                repository._original_publisher is not None  # noqa: SLF001 -- Original issued work/Store receipt custody.
                and (
                    repository._original_publisher is not self or repository._publisher is not self  # noqa: SLF001 -- Original issued work/Store receipt custody.
                )
            )
            or getattr(self._source, "repository", None) is not repository
            or getattr(self._source, "_backend", None) is not self._backend
        ):
            raise InvalidCommit("native PAPER retained publisher changed")
        for operation, original in zip(
            (self._publish, self._capture, self._retire), self._operations, strict=True
        ):
            if not native_method_matches(
                operation, self._source, original
            ) or not native_method_matches(
                getattr(self._source, operation.__name__, None), self._source, original
            ):
                raise InvalidCommit("native PAPER retained publisher original operation changed")
        configured = self._configuration
        if configured is not None and (
            not native_method_matches(configured, self._source, self._configuration_operation)
            or not native_method_matches(
                getattr(self._source, configured.__name__, None),
                self._source,
                self._configuration_operation,
            )
        ):
            raise InvalidCommit("native configuration retained publisher changed")


def _issue_native_paper_publisher(
    publish: Callable[[NativePaperWork], Awaitable[NativePaperPublicationCalculation]],
    capture: Callable[[NativePaperWork], Awaitable[NativePaperSourceV2]],
    retire: Callable[[], Awaitable[None]],
    repository: NativePaperRiskRepository,
    backend: NativePaperBackend,
    *,
    configuration: Callable[
        [NativePaperConfigurationWork], Awaitable[NativePaperConfigurationResult]
    ]
    | None = None,
) -> NativePaperPublisher:
    return NativePaperPublisher(
        publish,
        capture,
        retire,
        repository,
        backend,
        seal=_NATIVE_PAPER_PUBLISHER_SEAL,
        configuration=configuration,
    )


class NativePaperWorkKind(Enum):
    READ = "READ"
    DECISION = "DECISION"
    EXPIRY = "EXPIRY"
    STATE = "STATE"
    ENTRY = "ENTRY"
    JOURNAL = "JOURNAL"
    SYSTEM = "SYSTEM"


@dataclass(frozen=True, slots=True, eq=False)
class _ExpiryCut:
    owner: NativePaperRiskRepository
    before: _Root
    task: asyncio.Task[object]
    controller: OwnedClockController
    clock: object
    configuration: object
    now_utc_ns: int


@dataclass(frozen=True, slots=True)
class _WorkCapture:
    owner: NativePaperRiskRepository
    registry: dict[NativePaperWork, _WorkCapture]
    risk_digest: str
    before: _Root
    task: asyncio.Task[object]
    backend: NativePaperBackend
    configuration: object
    publisher: NativePaperPublisher | None
    clock: object
    controller: OwnedClockController
    expected: AdmissionStamp
    expected_coordinates: tuple[RiskBook, int, str]
    unit_json: bytes | None
    kind: NativePaperWorkKind
    expiry: _ExpiryCut | None
    initial_state: object | None
    entry: object | None
    journal: object | None
    journal_owners: tuple[object, ...]
    read_deadline_ns: int | None
    deadline_ns: int | None
    seal: object
    system: object | None = None
    system_owners: tuple[object, ...] = ()
    system_execution: tuple[object, ...] | None = None
    operating_state: object | None = None
    operating_deadline_ns: int | None = None
    operating_execution: tuple[object, ...] | None = None
    lineage: _RootLineage | None = None


_NATIVE_VOLATILE_REFUSALS: Final = (
    "FIN_ROOT",
    "FIN_INSTALL",
    "CLOCK_PROVENANCE",
    "CLOCK_INVALIDATED",
    "CLOCK_LINEAGE",
    "MARKET_PRESENCE",
    "MARKET_FIXED_ROW",
    "MARKET_FENCE",
    "QUALITY_FENCE",
    "QUALITY_HISTORY",
)
# The two QUALITY pass-protocol scopes: each pass closes its own scope with
# QUALITY_CLOSED and its genuine completion repairs it (legacy and native).
_NATIVE_VOLATILE_PASS_SCOPES: Final = (("PASS",), ("NATIVE_PASS",))
_NATIVE_VOLATILE_MACHINE_COORDINATES: Final = 3  # machine, publication id, risk digest


@dataclass(frozen=True, slots=True, eq=False)
class _RootLineage:
    """One same-section Root/financial-installation observation; DATA, never a grant."""

    root: _Root
    digest: str
    source: object
    installation: tuple[object, ...] | None


def _native_volatile_successor(  # noqa: C901, PLR0911, PLR0912 -- One closed ordered predicate; each clause returns its own fixed reason code.
    anchor: object,
    current: object,
    controller: OwnedClockController,
    owner: NativePaperRiskRepository,
    *,
    financial: object,
    live: object = True,
) -> str | None:
    """Accept only an authenticated non-restricting refresh successor of ``anchor``.

    None accepts; a fixed code of _NATIVE_VOLATILE_REFUSALS refuses. The
    predicate only answers: it never assigns, rebases or retains a Root,
    observation or lineage, and it grants no write, approval or readiness.
    It acquires the publication lock through the original Clock provenance
    check, so no caller may hold that lock.

    ``live``: ``current`` was captured now, so its Clock must be the owned
    controller's latest publication (C1). A historical ``current`` (an accounted
    or issued capture lineage, built in the owner's own publication section) is
    not required to still be the latest one: a later genuine probe supersedes it.
    It keeps the exact owned type, source and the sample lineage (C2).
    """
    if (
        type(anchor) is not _RootLineage
        or type(current) is not _RootLineage
        or type(financial) is not bool
        or type(live) is not bool
    ):
        return "FIN_ROOT"
    before, after = anchor.root, current.root
    if type(before) is not _Root or type(after) is not _Root:
        return "FIN_ROOT"
    if after is before:
        return None
    if financial:
        if (
            type(before.head) is not str
            or type(after.head) is not str
            or after.head != before.head
            or after.books is not before.books
            or after.receipts is not before.receipts
            or after.contexts is not before.contexts
            or after.records is not before.records
        ):
            return "FIN_ROOT"
        prior, installed = anchor.installation, current.installation
        if (
            type(anchor.digest) is not str
            or type(current.digest) is not str
            or current.digest != anchor.digest
            or current.source is not anchor.source
            or (
                installed is not prior
                and (
                    type(prior) is not tuple
                    or type(installed) is not tuple
                    or len(prior) != len(installed)
                    or len(prior) < _NATIVE_VOLATILE_MACHINE_COORDINATES
                    or type(prior[1]) is not str
                    or type(installed[1]) is not str
                    or installed[1] != prior[1]
                    or type(prior[2]) is not str
                    or type(installed[2]) is not str
                    or installed[2] != prior[2]
                )
            )
        ):
            return "FIN_INSTALL"
    if after.clock is not before.clock:
        if live and not _require_owned_clock_publication(controller, owner, after.clock):
            return "CLOCK_PROVENANCE"
        prior_snapshot, snapshot = before.clock.snapshot, after.clock.snapshot
        if (
            type(before.clock) is not _OwnedClock
            or type(after.clock) is not _OwnedClock
            or after.clock.source is not before.clock.source
            or type(prior_snapshot) is not ClockOffsetSnapshot
            or type(snapshot) is not ClockOffsetSnapshot
        ):
            return "CLOCK_PROVENANCE"
        if prior_snapshot.invalidated is not False or snapshot.invalidated is not False:
            return "CLOCK_INVALIDATED"
        prior_samples, samples = prior_snapshot.samples, snapshot.samples
        if type(prior_samples) is not tuple or type(samples) is not tuple or not prior_samples:
            return "CLOCK_LINEAGE"
        last = prior_samples[-1]
        if type(last) is not OffsetSample or not any(
            type(sample) is OffsetSample
            and type(sample.anchor_mono_ns) is int
            and type(sample.server_time_ms) is int
            and sample.anchor_mono_ns == last.anchor_mono_ns
            and sample.server_time_ms == last.server_time_ms
            for sample in samples
        ):
            return "CLOCK_LINEAGE"
    if after.market is not before.market:
        prior_market, market = before.market, after.market
        if type(prior_market) is not _OwnedMarket or type(market) is not _OwnedMarket:
            return "MARKET_PRESENCE"
        prior_rows, rows = prior_market.observations, market.observations
        if type(prior_rows) is not _MarketRows or type(rows) is not _MarketRows:
            return "MARKET_PRESENCE"
        if (
            rows.source is not prior_rows.source
            or rows.quality_policy is not prior_rows.quality_policy
            or rows.book_policy is not prior_rows.book_policy
            or rows.series_source is not prior_rows.series_source
            or rows.last_invalidation is not prior_rows.last_invalidation
            or type(rows.store_epoch) is not int
            or type(prior_rows.store_epoch) is not int
            or rows.store_epoch != prior_rows.store_epoch
        ):
            return "MARKET_FIXED_ROW"
        prior_index, index = _compact_fences(prior_market.fences), _compact_fences(market.fences)
        if type(prior_index) is not _FenceIndex or type(index) is not _FenceIndex:
            return "MARKET_FENCE"
        prior_states, states = prior_index.states, index.states
        for key in (*prior_states, *states):
            family, scope = key
            prior_point, point = prior_states.get(key), states.get(key)
            if (
                type(prior_point) is _FencePoint
                and type(point) is _FencePoint
                and point.closed is prior_point.closed
                and point.cause is prior_point.cause
                and type(point.sequence) is int
                and type(prior_point.sequence) is int
                and point.sequence == prior_point.sequence
            ):
                continue
            if family is not _SourceFamily.QUALITY:
                return "MARKET_FENCE"
            if (
                type(scope) is not tuple
                or any(type(part) is not str for part in scope)
                or scope not in _NATIVE_VOLATILE_PASS_SCOPES
                or type(point) is not _FencePoint
                or type(point.sequence) is not int
                or (prior_point is not None and type(prior_point) is not _FencePoint)
                or point.sequence <= (0 if prior_point is None else prior_point.sequence)
                or not (
                    (point.closed is False and point.cause is None)
                    or (point.closed is True and point.cause is MarketControlKind.QUALITY_CLOSED)
                )
            ):
                return "QUALITY_FENCE"
        if _index_blocked(index, _SourceFamily.QUALITY, ("*",)):
            return "QUALITY_FENCE"
        prior_native, native = prior_market.native_quality, market.native_quality
        if (
            prior_native is not None
            and prior_native.continuation is not None
            and (native is None or native.continuation is None)
        ):
            return "QUALITY_HISTORY"
    return None


def _native_volatile_detail(anchor: object, current: object) -> str:
    """Bounded diagnostic DATA for a refusal note only; never an input to any guard."""
    try:
        if type(anchor) is not _RootLineage or type(current) is not _RootLineage:
            return "lineage"
        before, after = anchor.root.market, current.root.market
        rows: list[str] = []
        if after is not before and type(before) is _OwnedMarket and type(after) is _OwnedMarket:
            prior = _compact_fences(before.fences).states
            states = _compact_fences(after.fences).states
            for key in sorted(set(prior) | set(states), key=repr):
                old, new = prior.get(key), states.get(key)
                if old != new and len(rows) < 6:  # noqa: PLR2004 -- Bounded note.
                    rows.append(f"{key[0].value}:{'/'.join(key[1])}:{old}->{new}")
            rows.extend(
                name
                for name in (
                    "source",
                    "quality_policy",
                    "book_policy",
                    "series_source",
                    "last_invalidation",
                    "store_epoch",
                )
                if getattr(after.observations, name) is not getattr(before.observations, name)
                and getattr(after.observations, name) != getattr(before.observations, name)
            )
        return ";".join(rows)[:600]
    except Exception:  # noqa: BLE001 -- A diagnostic note never replaces the refusal.
        return "unknown"


_SYSTEM_WORK: ContextVar[NativePaperWork | None] = ContextVar(
    "native_paper_system_work", default=None
)
_SYSTEM_CONTEXT_GET = ContextVar.get
_SYSTEM_CONTEXT_SET = ContextVar.set
_SYSTEM_CONTEXT_RESET = ContextVar.reset
_SYSTEM_NATIVE_IDENT = get_ident
_SYSTEM_CURRENT_THREAD = current_thread
_SYSTEM_CURRENT_THREAD_CODE = current_thread.__code__


def _system_execution_current(work: NativePaperWork) -> tuple[object, ...]:
    """Actual pending physical execution, never authority from copied Context alone."""
    _system_execution_originals()
    NativePaperWork._issued(work)  # noqa: SLF001 -- Original issued work/physical execution custody.
    captured = work._capture  # noqa: SLF001 -- Original issued work/physical execution custody.
    execution = captured.system_execution
    if captured.kind is not NativePaperWorkKind.SYSTEM or execution is None:
        raise InvalidCommit("PAPER_SYSTEM_ISSUED_EXECUTION_REQUIRED")
    runtime, job, future, pool, retained, writer_pool, writer_thread, retained_id, writer_id = (
        execution
    )
    storage = _system_actor_operation("_system_runtime_storage", captured.system)(
        captured.system, runtime
    )
    job_state = object.__getattribute__(job, "__dict__")
    writer = captured.backend._writer  # noqa: SLF001 -- Original issued work/physical execution custody.
    if (
        storage.get("_job") is not job
        or storage.get("_writer") is not writer
        or job_state.get("_native") is not future
        or job_state.get("_pool") is not pool
        or future.done()
        or not future.running()
        or object.__getattribute__(writer, "__dict__").get("_executor") is not writer_pool
        or retained not in object.__getattribute__(pool, "__dict__").get("_threads", ())
        or writer_thread not in object.__getattribute__(writer_pool, "__dict__").get("_threads", ())
        or type(retained_id) is not int
        or type(writer_id) is not int
        or _SYSTEM_NATIVE_IDENT() not in (retained_id, writer_id)
        or not (
            (_SYSTEM_NATIVE_IDENT() == retained_id and _SYSTEM_CURRENT_THREAD() is retained)
            or (_SYSTEM_NATIVE_IDENT() == writer_id and _SYSTEM_CURRENT_THREAD() is writer_thread)
        )
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PHYSICAL_EXECUTION_CHANGED")
    return execution


def _bind_system_execution(work: NativePaperWork, runtime: object) -> None:
    _system_execution_originals()
    NativePaperWork._issued(work)  # noqa: SLF001 -- Original issued work/physical execution custody.
    work.check(caller=True)
    captured = work._capture  # noqa: SLF001 -- Original issued work/physical execution custody.
    if captured.kind is not NativePaperWorkKind.SYSTEM or captured.system_execution is not None:
        raise InvalidCommit("PAPER_SYSTEM_EXECUTION_BOUND_ONCE")
    storage = _system_actor_operation("_system_runtime_storage", captured.system)(
        captured.system, runtime
    )
    metadata = _system_actor_operation("_system_runtime_metadata", captured.system)(captured.system)
    operation = dict(metadata.runtime.slots).get("_capture_system_execution")
    if type(operation) is not FunctionType:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_CAPTURE_REQUIRED")
    execution = operation(runtime)
    if (
        type(execution) is not tuple
        or len(execution)
        != len(
            (
                "runtime",
                "job",
                "future",
                "pool",
                "retained",
                "writer_pool",
                "writer_thread",
                "retained_id",
                "writer_id",
            )
        )
        or storage.get("_job") is not execution[1]
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_REQUIRED")
    replacement = replace(captured, system_execution=execution)
    work._capture = replacement  # noqa: SLF001 -- Original issued work/physical execution custody.
    captured.registry[work] = replacement


def _enter_system_execution(work: NativePaperWork) -> Token[NativePaperWork | None]:
    _system_execution_current(work)
    if _SYSTEM_CONTEXT_GET(_SYSTEM_WORK) is not None:
        raise InvalidCommit("PAPER_SYSTEM_EXECUTION_NOT_REENTRANT")
    return _SYSTEM_CONTEXT_SET(_SYSTEM_WORK, work)


def _leave_system_execution(token: Token[NativePaperWork | None]) -> None:
    _system_execution_originals()
    _SYSTEM_CONTEXT_RESET(_SYSTEM_WORK, token)


def _require_system_execution(captured: object) -> NativePaperWork:
    _system_execution_originals()
    work = _SYSTEM_CONTEXT_GET(_SYSTEM_WORK)
    if type(work) is not NativePaperWork:
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_WORK_EXECUTION")
    namespace = object.__getattribute__(work, "__dict__")
    original = namespace.get("_capture")
    if type(original) is not _WorkCapture or original.system is not captured:
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_WORK_EXECUTION")
    _system_execution_current(work)
    return work


def _make_system_execution_originals() -> tuple[
    object, Callable[[], None], Callable[[object, str], FunctionType]
]:
    namespace = globals()
    context = _SYSTEM_WORK
    operations = tuple(
        (name, operation, operation.__code__, operation.__globals__)
        for name in (
            "_system_execution_current",
            "_require_owned_clock_controller",
            "_require_owned_clock_publication",
            "_protection_risk_operation",
            "_native_paper_economic_access",
            "_native_quote_consumer_operation",
            "_native_quote_class_functions",
            "_native_quote_segment_guard",
            "_native_market_quotes",
            "_native_market_quote_operation",
            "_bind_system_execution",
            "_enter_system_execution",
            "_leave_system_execution",
            "_require_system_execution",
            "_operating_work_inputs",
            "_declare_operating_preparation",
            "_declare_operating_runtime",
            "_operating_runtime_operations",
            "_operating_preparation_current",
            "_operating_preparation_data",
            "_operating_runtime_baseline",
            "_native_volatile_successor",
        )
        for operation in (cast("FunctionType", namespace[name]),)
    )
    # The closed volatile predicate's own consumed definitions, frozen at this
    # defining completion: its holder, fence helpers and their nested lookups.
    lineage_capture = NativePaperRiskRepository.__dict__["_capture_lineage"]
    volatile_functions = tuple(
        (fn, fn.__code__, fn.__globals__, fn.__closure__, fn.__defaults__, fn.__kwdefaults__)
        for fn in (
            cast("FunctionType", namespace["_native_volatile_successor"]),
            lineage_capture,
            *(operation for _name, operation, _code, _globals in _CONTRACT_FENCE_ORIGINALS),
        )
    )
    fence_home = _compact_fences.__globals__
    fence_originals = tuple(
        (name, operation) for name, operation, _code, _globals in _CONTRACT_FENCE_ORIGINALS
    )
    volatile_aliases = tuple(
        (name, namespace[name])
        for name in (
            "_RootLineage",
            "_compact_fences",
            "_index_blocked",
            "_FenceIndex",
            "_FencePoint",
            "_MarketRows",
            "_OwnedMarket",
            "_OwnedClock",
            "_SourceFamily",
            "MarketControlKind",
            "ClockOffsetSnapshot",
            "OffsetSample",
            "_NATIVE_VOLATILE_PASS_SCOPES",
            "_NATIVE_VOLATILE_MACHINE_COORDINATES",
            "_NATIVE_PAPER_MACHINE_INSTALLATIONS",
        )
    )
    quote_functions = _native_quote_class_functions()
    operating_closures = tuple(
        (
            fn,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for name, fn, _code, _globals in operations
        if name
        in {
            "_declare_operating_preparation",
            "_declare_operating_runtime",
            "_operating_runtime_operations",
            "_operating_preparation_current",
            "_protection_risk_operation",
            "_require_owned_clock_controller",
            "_require_owned_clock_publication",
            "_native_quote_consumer_operation",
            "_native_quote_class_functions",
            "_native_quote_segment_guard",
            "_native_market_quotes",
            "_native_market_quote_operation",
        }
    )
    operating_closures += tuple(
        (
            fn,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in quote_functions
    )
    for kind in (
        NativePaperWork,
        _WorkCapture,
        _NativePaperMetadataStale,
        PaperDecisionCalculation,
        Stale,
        _Root,
        NativePaperRiskRepository,
        NativeMarketQuotes,
        _RootLineage,
    ):
        vars(copyreg)["_slotnames"](kind)
    classes = tuple(
        (
            kind,
            kind.__mro__,
            tuple(vars(kind).items()),
            tuple(
                (fn, fn.__code__, fn.__globals__)
                for fn in (quote_functions if kind is NativeMarketQuotes else vars(kind).values())
                if type(fn) is FunctionType
            ),
        )
        for kind in (
            NativePaperWork,
            _WorkCapture,
            _NativePaperMetadataStale,
            PaperDecisionCalculation,
            Stale,
            _Root,
            NativePaperRiskRepository,
            NativeMarketQuotes,
            _RootLineage,
        )
    )
    metadata_aliases = tuple(
        (name, namespace[name])
        for name in (
            "_Root",
            "InvalidCommit",
            "NativePaperWorkKind",
            "RiskBook",
            "MemoryRiskRepository",
            "_NATIVE_PAPER_WORK_SEAL",
        )
    )
    native_current = NativePaperRiskRepository.__dict__["_current"]
    native_current_function = native_current.__func__
    native_current_code = native_current_function.__code__
    native_current_globals = native_current_function.__globals__
    metadata_current = MemoryRiskRepository.__dict__["_current"]
    metadata_current_function = metadata_current.__func__
    metadata_current_code = metadata_current_function.__code__
    metadata_current_globals = metadata_current_function.__globals__
    metadata_stamp = metadata_current_globals["AdmissionStamp"]
    native_ident = _SYSTEM_NATIVE_IDENT
    thread = _SYSTEM_CURRENT_THREAD
    thread_active = thread.__globals__.get("_active")
    code, original_globals = thread.__code__, thread.__globals__

    def check() -> None:
        if (
            any(
                namespace.get(kind.__name__) is not kind
                or kind.__mro__ != mro
                or any(vars(kind).get(name) is not value for name, value in slots)
                or any(name not in dict(slots) for name in vars(kind))
                or any(
                    fn.__code__ is not expected or fn.__globals__ is not scope
                    for fn, expected, scope in functions
                )
                for kind, mro, slots, functions in classes
            )
            or any(namespace.get(name) is not value for name, value in metadata_aliases)
            or NativePaperRiskRepository.__dict__.get("_current") is not native_current
            or native_current_function.__code__ is not native_current_code
            or native_current_function.__globals__ is not native_current_globals
            or MemoryRiskRepository.__dict__.get("_current") is not metadata_current
            or metadata_current_globals.get("AdmissionStamp") is not metadata_stamp
            or metadata_current_function.__code__ is not metadata_current_code
            or metadata_current_function.__globals__ is not metadata_current_globals
            or namespace.get("_SYSTEM_WORK") is not context
            or type(context) is not ContextVar
            or namespace.get("_SYSTEM_CONTEXT_GET") is not ContextVar.get
            or namespace.get("_SYSTEM_CONTEXT_SET") is not ContextVar.set
            or namespace.get("_SYSTEM_CONTEXT_RESET") is not ContextVar.reset
            or namespace.get("_SYSTEM_NATIVE_IDENT") is not native_ident
            or thread.__globals__.get("get_ident") is not native_ident
            or thread.__globals__.get("_active") is not thread_active
            or namespace.get("_SYSTEM_CURRENT_THREAD") is not thread
            or thread.__code__ is not code
            or thread.__globals__ is not original_globals
            or any(
                namespace.get(name) is not fn
                or fn.__code__ is not expected
                or fn.__globals__ is not scope
                for name, fn, expected, scope in operations
            )
            or any(
                fn.__closure__ is not closure
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(closure or (), cells, strict=True)
                )
                for fn, closure, cells, defaults, kwdefaults in operating_closures
            )
            or any(namespace.get(name) is not value for name, value in volatile_aliases)
            or NativePaperRiskRepository.__dict__.get("_capture_lineage") is not lineage_capture
            or any(
                fn.__code__ is not expected
                or fn.__globals__ is not scope
                or fn.__closure__ is not closure
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                for fn, expected, scope, closure, defaults, kwdefaults in volatile_functions
            )
            or any(fence_home.get(name) is not value for name, value in fence_originals)
        ):
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_OPERATIONS_REQUIRED")

    token = object()
    check_code, check_globals = check.__code__, check.__globals__
    check_closure = check.__closure__
    check_cells = tuple(cell.cell_contents for cell in check_closure or ())

    def require(candidate: object, name: str) -> FunctionType:
        if (
            candidate is not token
            or namespace.get("_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION") is not token
            or namespace.get("_system_execution_originals") is not check
            or check.__code__ is not check_code
            or check.__globals__ is not check_globals
            or check.__closure__ is not check_closure
            or any(
                cell.cell_contents is not expected
                for cell, expected in zip(check_closure or (), check_cells, strict=True)
            )
        ):
            raise InvalidCommit("PAPER_SYSTEM_UNISSUED_EXECUTION_COMPLETION")
        check()
        result = (
            lineage_capture
            if name == "_capture_lineage"
            else next((fn for label, fn, _code, _scope in operations if label == name), None)
        )
        if result is None:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_OPERATION_REQUIRED")
        return result

    return token, check, require


def _operating_work_inputs(cut: object, deadline_ns: object, conflicts: tuple[object, ...]) -> bool:
    """Validate only the new optional STATE variant, before capture or registration."""
    if cut is None:
        raise InvalidCommit("PAPER_OPERATING_STATE_ISSUED_HORIZON_REQUIRED")
    if (
        any(value is not None for value in conflicts)
        or type(deadline_ns) is not int
        or deadline_ns <= 0
    ):
        raise InvalidCommit("PAPER_OPERATING_STATE_DISTINCT_WORK_REQUIRED")
    return True


def _operating_preparation_data(
    namespace: dict[str, Any], publisher_functions: tuple[Any, ...]
) -> tuple[Any, ...]:
    module = sys.modules.get("trader.risk.paper_prepared")
    if type(module) is not ModuleType or vars(module) is not namespace:
        raise InvalidCommit("PAPER_OPERATING_PREPARATION_DEFINING_EOF_REQUIRED")
    kinds = tuple(namespace.get(name) for name in ("_RuntimeMetadata", "_Surface"))
    registry_names = ("NativePaperPreparedEntry", "_Capture", "_EntryLoan", "MethodType")
    registry_kinds = tuple(namespace.get(name) for name in registry_names)
    names = (
        "_runtime_capture",
        "_runtime_storage",
        "_runtime_metadata_issued",
        "_capture_runtime_declaration",
        "_declare_native_paper_preparation_runtime",
        "_module",
        "_configuration_association",
        "_PUBLISHER_CHECK",
        "_prepared_capture",
        "_prepare_native_paper_entry",
        "_claim_native_paper_entry",
        "_check_native_paper_entry",
        "_finish_native_paper_entry",
        "_prepared_registry_current",
        "_prepared_function_current",
        "_prepared_original_task",
        "_prepared_retained_receipt",
        "_prepared_original_caller",
        "_ENGINE_METADATA_CHECK",
        "_engine_metadata_origin",
        "_prepared_engine_carrier",
        "_prepared_engine_carrier_current",
        "_prepared_is_tuple",
        "_prepared_is_function",
        "_prepared_is_method",
        "_prepared_is_function_record",
    )
    if (
        any(type(kind) is not type for kind in (*kinds, *registry_kinds))
        or any(type(namespace.get(name)) is not FunctionType for name in names)
        or "_NATIVE_OPERATING_PREPARATION_COMPLETION" in namespace
        or any(
            fn.__code__ is not code or fn.__globals__ is not scope or fn.__closure__ is not closure
            for fn, code, scope, closure in publisher_functions
        )
    ):
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    metadata_kind, surface_kind = cast("tuple[type[Any], type[Any]]", kinds)
    metadata_fields = (
        "runtime",
        "settings",
        "storage",
        "get",
        "values",
        "versions",
        "key",
        "declaration",
        "started",
        "store",
        "store_origin",
        "system_worker",
        "query_boot",
    )
    surface_fields = ("cls", "mro", "slots", "functions")
    # These are actual native dataclass storage roles, never arbitrary getters.
    slots = tuple(
        (kind, name, vars(kind).get(name))
        for kind, fields in ((metadata_kind, metadata_fields), (surface_kind, surface_fields))
        for name in fields
    )
    if any(
        type(slot) is not MemberDescriptorType
        or slot.__objclass__ is not kind
        or slot.__name__ != name
        for kind, name, slot in slots
    ):
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_STORAGE_REQUIRED")
    classes = tuple(
        (name, kind, kind.__mro__, tuple(vars(kind).items()))
        for name, kind in (
            ("_RuntimeMetadata", metadata_kind),
            ("_Surface", surface_kind),
            *zip(registry_names, registry_kinds, strict=True),
        )
        if type(kind) is type
    )
    contained = namespace["_runtime_metadata_issued"]
    nested = dict(
        zip(
            contained.__code__.co_freevars,
            (cell.cell_contents for cell in contained.__closure__ or ()),
            strict=True,
        )
    ).get("system_snapshot")
    if type(nested) is not FunctionType:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    query_current = dict(
        zip(
            contained.__code__.co_freevars,
            (cell.cell_contents for cell in contained.__closure__ or ()),
            strict=True,
        )
    ).get("query_current")
    if type(query_current) is not FunctionType:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    query_snapshot = dict(
        zip(
            query_current.__code__.co_freevars,
            (cell.cell_contents for cell in query_current.__closure__ or ()),
            strict=True,
        )
    ).get("query_snapshot")
    if type(query_snapshot) is not FunctionType:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    wrapper = namespace["_prepare_native_paper_entry"]
    underlying = dict(
        zip(
            wrapper.__code__.co_freevars,
            (cell.cell_contents for cell in wrapper.__closure__ or ()),
            strict=True,
        )
    ).get("func")
    if type(underlying) is not FunctionType or vars(wrapper).get("__wrapped__") is not underlying:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    functions = tuple(
        (
            name,
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for name, fn in (
            *((name, namespace[name]) for name in names),
            (None, nested),
            (None, query_current),
            (None, query_snapshot),
            ("_prepare_native_paper_entry.__wrapped__", underlying),
            *(
                (None, fn)
                for kind in (*kinds, *registry_kinds)
                for item in vars(kind).values()
                for fn in (item.fget if type(item) is property else item,)
                if type(fn) is FunctionType
            ),
        )
    )
    metadata_slots = tuple(slot for kind, _name, slot in slots if kind is metadata_kind)
    surface_slots = tuple(slot for kind, _name, slot in slots if kind is surface_kind)
    publisher_surface = namespace.get("_PUBLISHER_SURFACE")
    if type(publisher_surface) is not surface_kind:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_PUBLISHER_SURFACE_REQUIRED")
    values = tuple(slot.__get__(publisher_surface, surface_kind) for slot in surface_slots)
    return (
        namespace,
        classes,
        functions,
        metadata_kind,
        metadata_slots,
        surface_kind,
        surface_slots,
        publisher_surface,
        values,
    )


def _operating_runtime_baseline(row: tuple[Any, ...], namespace: dict[str, Any]) -> tuple[Any, ...]:
    module = sys.modules.get("trader.sys.service.paper_runtime")
    if type(module) is not ModuleType or vars(module) is not namespace:
        raise InvalidCommit("PAPER_OPERATING_RUNTIME_DEFINING_EOF_REQUIRED")
    metadata = namespace.get("_NATIVE_PAPER_PREPARATION_METADATA")
    # Exact class/layout/hash were checked before the ORIGINAL issued-origin helper.
    if type(metadata) is not row[4] or not row[1]["_runtime_metadata_issued"](metadata):
        raise InvalidCommit("PAPER_OPERATING_ISSUED_RUNTIME_METADATA_REQUIRED")
    values = tuple(slot.__get__(metadata, row[4]) for slot in row[5])
    workers = tuple(
        slot.__get__(metadata, row[4]) for slot in row[5] if slot.__name__ == "system_worker"
    )
    if len(workers) != 1:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_STORAGE_REQUIRED")
    surfaces = (values[0], values[1], *(workers[0] or ()))
    if any(type(surface) is not row[6] for surface in surfaces):
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_SURFACE_REQUIRED")
    nested = tuple(
        (surface, tuple(slot.__get__(surface, row[6]) for slot in row[7])) for surface in surfaces
    )
    origin = values[10]
    if type(origin) is not FunctionType:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    origin_role = (
        origin,
        origin.__code__,
        origin.__globals__,
        origin.__closure__,
        tuple(cell.cell_contents for cell in origin.__closure__ or ()),
        origin.__defaults__,
        origin.__kwdefaults__,
    )
    return namespace, metadata, values, nested, origin_role


def _make_operating_runtime_declaration() -> tuple[
    Callable[[], object],
    Callable[[], object],
    Callable[[], tuple[Any, ...]],
    Callable[[], tuple[Any, ...]],
]:
    """Only two actual defining EOFs complete this finite STATE metadata bridge."""
    prepared: list[tuple[Any, ...]] = []
    runtime: list[tuple[Any, ...]] = []
    frame = _getframe
    if (
        type(frame) is not BuiltinFunctionType
        or frame.__name__ != "_getframe"
        or frame.__self__ is not sys
    ):
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_DEFINING_FRAME_REQUIRED")
    publisher_kind = NativePaperPublisher
    publisher_mro = publisher_kind.__mro__
    publisher_layout = tuple(vars(publisher_kind).items())
    publisher_check = vars(publisher_kind)["check"]
    publisher_source = vars(publisher_kind)["_source"]
    publisher_functions = tuple(
        (fn, fn.__code__, fn.__globals__, fn.__closure__)
        for fn in vars(publisher_kind).values()
        if type(fn) is FunctionType
    )

    def preparation_current() -> tuple[Any, ...]:
        module = sys.modules.get("trader.risk.paper_prepared")
        if type(module) is not ModuleType or len(prepared) != 1:
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        row = prepared[0]
        namespace, classes, functions = row[1:4]
        if (
            vars(module) is not namespace
            or globals().get("NativePaperPublisher") is not publisher_kind
            or publisher_kind.__mro__ != publisher_mro
            or namespace.get("_NATIVE_OPERATING_PREPARATION_COMPLETION") is not row[0]
            or any(
                type(kind) is not type
                or kind.__mro__ != mro
                or namespace.get(name) is not kind
                or any(vars(kind).get(key) is not value for key, value in layout)
                or any(
                    key not in dict(layout)
                    and not (
                        key == "__slotnames__"
                        and type(value) is list
                        and all(type(item) is str for item in value)
                        and tuple(value)
                        == tuple(
                            item
                            for item in dict(layout).get("__slots__", ())
                            if item not in {"__weakref__", "__dict__"}
                        )
                    )
                    for key, value in vars(kind).items()
                )
                for name, kind, mro, layout in classes
            )
            or any(
                (
                    name is not None
                    and (
                        vars(namespace["_prepare_native_paper_entry"]).get("__wrapped__")
                        if name == "_prepare_native_paper_entry.__wrapped__"
                        else namespace.get(name)
                    )
                    is not fn
                )
                or fn.__code__ is not code
                or fn.__globals__ is not scope
                or fn.__closure__ is not closure
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(closure or (), cells, strict=True)
                )
                for name, fn, code, scope, closure, cells, defaults, kwdefaults in functions
            )
            or any(vars(publisher_kind).get(name) is not value for name, value in publisher_layout)
            or any(
                fn.__code__ is not code
                or fn.__globals__ is not scope
                or fn.__closure__ is not closure
                for fn, code, scope, closure in publisher_functions
            )
            or namespace.get("NativePaperPublisher") is not publisher_kind
            or namespace.get("_PUBLISHER_CHECK") is not publisher_check
            or namespace.get("_PUBLISHER_SOURCE") is not publisher_source
            or namespace.get("_PUBLISHER_SURFACE") is not row[8]
            or any(
                slot.__get__(row[8], row[6]) is not value
                for slot, value in zip(row[7], row[9], strict=True)
            )
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        return row

    def declare_prepared() -> object:
        module = sys.modules.get("trader.risk.paper_prepared")
        caller = frame(1)  # Fixed defining EOF only; never retained or used as permission.
        if (
            type(module) is not ModuleType
            or prepared
            or globals().get("NativePaperPublisher") is not publisher_kind
            or publisher_kind.__mro__ != publisher_mro
            or caller.f_globals is not vars(module)
            or caller.f_code.co_name != "<module>"
            or caller.f_code.co_filename != vars(module).get("__file__")
        ):
            raise InvalidCommit("PAPER_OPERATING_PREPARATION_DEFINING_EOF_REQUIRED")
        data = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_preparation_data"
        )(vars(module), publisher_functions)
        token = object()
        prepared.append((token, *data))
        return token

    def declare_runtime() -> object:
        row = preparation_current()
        module = sys.modules.get("trader.sys.service.paper_runtime")
        caller = frame(1)  # Original module EOF, not a caller-supplied declaration.
        if (
            type(module) is not ModuleType
            or runtime
            or caller.f_globals is not vars(module)
            or caller.f_code.co_name != "<module>"
            or caller.f_code.co_filename != vars(module).get("__file__")
        ):
            raise InvalidCommit("PAPER_OPERATING_RUNTIME_DEFINING_EOF_REQUIRED")
        data = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_baseline"
        )(row, vars(module))
        token = object()
        runtime.append((token, *data))
        return token

    def operations() -> tuple[Any, ...]:
        row = preparation_current()
        module = sys.modules.get("trader.sys.service.paper_runtime")
        if type(module) is not ModuleType or len(runtime) != 1:
            raise InvalidCommit("PAPER_OPERATING_ISSUED_RUNTIME_METADATA_REQUIRED")
        original = runtime[0]
        origin, code, scope, closure, cells, defaults, kwdefaults = original[5]
        if (
            vars(module) is not original[1]
            or original[1].get("_NATIVE_OPERATING_RUNTIME_COMPLETION") is not original[0]
            or original[1].get("_NATIVE_PAPER_PREPARATION_METADATA") is not original[2]
            or any(
                slot.__get__(original[2], row[4]) is not value
                for slot, value in zip(row[5], original[3], strict=True)
            )
            or any(
                slot.__get__(surface, row[6]) is not value
                for surface, values in original[4]
                for slot, value in zip(row[7], values, strict=True)
            )
            or origin.__code__ is not code
            or origin.__globals__ is not scope
            or origin.__closure__ is not closure
            or origin.__defaults__ is not defaults
            or origin.__kwdefaults__ is not kwdefaults
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), cells, strict=True)
            )
        ):
            raise InvalidCommit("PAPER_OPERATING_RUNTIME_METADATA_CHANGED")
        vars(row[4])["check"](original[2])
        return row[4], row[1]["_runtime_capture"], row[1]["_runtime_storage"], vars(row[4])["check"]

    return declare_prepared, declare_runtime, operations, preparation_current


(
    _declare_operating_preparation,
    _declare_operating_runtime,
    _operating_runtime_operations,
    _operating_preparation_current,
) = _make_operating_runtime_declaration()
del _make_operating_runtime_declaration


class _NativePaperMetadataStale(InvalidCommit):
    """The original pre-write guard refused only a metadata successor; no write grant."""

    __slots__ = ("capture", "current", "work")

    def __init__(self, work: NativePaperWork, current: _Root) -> None:
        super().__init__("native PAPER original decision metadata changed before write")
        self.work, self.capture, self.current = work, work._capture, current  # noqa: SLF001 -- Original guard binds exact issued Work/capture.


class NativePaperWork:
    """One actual caller Task/root operation, strongly retained by its native job."""

    def __init__(  # noqa: PLR0913, PLR0915 -- Keep original atomic work capture; distinct SYSTEM retains its physical owners.
        self,
        owner: NativePaperRiskRepository,
        expected: AdmissionStamp,
        unit: PreparedDecision | None,
        *,
        seal: object,
        expiry: _ExpiryCut | None = None,
        initial_state: object | None = None,
        entry: object | None = None,
        journal: object | None = None,
        system: object | None = None,
        read_deadline_ns: int | None = None,
        operating_state: object | None = None,
        operating_deadline_ns: int | None = None,
    ) -> None:
        _system_execution_originals()
        task = asyncio.current_task()
        if (
            seal is not _NATIVE_PAPER_WORK_SEAL
            or task is None
            or type(owner) is not NativePaperRiskRepository
            or type(expected) is not AdmissionStamp
            or expected.book is not RiskBook.PAPER
        ):
            raise InvalidCommit("native PAPER original task operation required")
        _stamp(expected)  # Original strict coordinates; retain original capture identity below.
        # Root, digest, source and installation come from ONE publication section.
        lineage = owner._capture_lineage()  # noqa: SLF001 -- Exact original native owner/work custody.
        before = lineage.root
        if (
            not (
                unit is None
                or _require_owned_clock_publication(owner._clock_controller, owner, before.clock)  # noqa: SLF001 -- Original same-owner Clock provenance.
            )
            or (unit is None and expected != owner._current(before, RiskBook.PAPER))  # noqa: SLF001 -- Original current-stamp condition, preserved for every original work kind.
            or (
                (operating_state is not None or operating_deadline_ns is not None)
                and not _require_native_paper_system_execution(
                    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_work_inputs"
                )(
                    operating_state,
                    operating_deadline_ns,
                    (unit, expiry, initial_state, entry, journal, system, read_deadline_ns),
                )
            )
        ):
            raise InvalidCommit("native PAPER operation captures another current stamp")
        if expiry is not None and (
            type(expiry) is not _ExpiryCut
            or unit is not None
            or owner._expiry_cuts.get(expiry)  # noqa: SLF001 -- Original issued native work custody.
            != (
                expiry.before,
                expiry.task,
                expiry.controller,
                expiry.clock,
                expiry.configuration,
                expiry.now_utc_ns,
            )
            or expiry.owner is not owner
            or expiry.before is not before
            or expiry.task is not task
            or expiry.controller is not owner._clock_controller  # noqa: SLF001
            or expiry.clock is not owner._store._clock  # noqa: SLF001
            or expiry.configuration is not owner._configuration  # noqa: SLF001
        ):
            raise InvalidCommit("native PAPER expiry requires original issued clock cut")
        if entry is not None:
            from trader.risk.paper_prepared import _check_native_paper_entry  # noqa: PLC0415 -- Closed Risk module cycle completes before entry use.

            loan = _check_native_paper_entry(entry, caller=True)
            if (
                loan.capture.repository is not owner
                or loan.capture.root is not before
                or loan.capture.task() is not task
                or unit is not None
                or expiry is not None
                or initial_state is not None
            ):
                raise InvalidCommit("native PAPER original entry loan required")
        journal_owners: tuple[object, ...] = ()
        if journal is not None:
            captured_journal = _check_native_paper_journal(journal, caller=True)
            journal_actor, journal_engine = captured_journal.actor(), captured_journal.engine()
            if (
                journal_actor is None
                or journal_engine is None
                or captured_journal.repository is not owner
                or captured_journal.root is not before
                or captured_journal.task() is not task
                or any(value is not None for value in (unit, expiry, initial_state, entry))
            ):
                raise InvalidCommit("PAPER_JOURNAL_SAME_ORIGINAL_WORK_REQUIRED")
            # Strong physical custody is installed before queueing. Global weak
            # issuance values never hold a Task/actor cycle; actual work retains
            # its original actor, Engine and per-record witness through reap.
            journal_owners = (journal_actor, journal_engine, captured_journal.lease)
        system_owners: tuple[object, ...] = ()
        if system is not None:
            captured_system = _check_native_paper_system(system, caller=True)
            actor, engine = captured_system.actor(), captured_system.engine()
            if (
                actor is None
                or engine is None
                or captured_system.repository is not owner
                or captured_system.root is not before
                or captured_system.task() is not task
                or any(value is not None for value in (unit, expiry, initial_state, entry, journal))
            ):
                raise InvalidCommit("PAPER_SYSTEM_SAME_ORIGINAL_WORK_REQUIRED")
            system_owners = (actor, engine, captured_system.lease)
        self._system, self._system_owners = system, system_owners
        self._journal_owners = journal_owners
        self._journal = journal
        self._entry = entry
        self._kind = (
            NativePaperWorkKind.SYSTEM
            if system is not None
            else NativePaperWorkKind.JOURNAL
            if journal is not None
            else NativePaperWorkKind.ENTRY
            if entry is not None
            else NativePaperWorkKind.STATE
            if initial_state is not None or operating_state is not None
            else NativePaperWorkKind.EXPIRY
            if expiry is not None
            else NativePaperWorkKind.READ
            if unit is None
            else NativePaperWorkKind.DECISION
        )
        if read_deadline_ns is not None and (
            self._kind is not NativePaperWorkKind.READ
            or type(read_deadline_ns) is not int
            or read_deadline_ns < 0
        ):
            raise InvalidCommit("native PAPER restrictive READ horizon required")
        self._read_deadline_ns = read_deadline_ns
        self._machine_snapshot: NativePaperMachineSnapshot | None = None
        self._expiry = expiry
        if initial_state is not None and (expiry is not None or unit is not None):
            raise InvalidCommit("native PAPER state work cannot alias another operation")
        self._initial_state = initial_state
        self._operating_state = operating_state
        self._operating_deadline_ns = operating_deadline_ns
        self._operating_execution: tuple[object, ...] | None = None
        self._owner, self._before, self._task = owner, before, task
        self._backend, self._config = owner._store, owner._configuration  # noqa: SLF001 -- Exact original native owner/work custody.
        self._clock = owner._store._clock  # noqa: SLF001 -- Exact original native owner/work custody.
        self._controller = owner._clock_controller  # noqa: SLF001 -- Exact original native owner/work custody.
        self._unit_json = (
            None
            if unit is None
            else canonical_bytes(
                loads_strict(
                    TypeAdapter(PreparedDecision).dump_json(
                        unit, warnings="error", exclude_computed_fields=True
                    )
                )
            )
        )
        self._physical_result: NativePaperPublicationCalculation | NativePaperSourceV2 | None = None
        self._publication: object | None = None
        self._cut: object | None = None
        self._consumed = False
        self._deadline_ns: int | None = None
        self._physical_commit: (
            NativePaperPhysicalCommit
            | NativePaperJournalPhysicalCommit
            | NativePaperSystemCommitReceipt
            | None
        ) = None
        self._accounted_root: _Root | None = None
        self._accounted_lineage: _RootLineage | None = None
        self._seal = seal
        self._expected = expected
        self._capture = _WorkCapture(
            owner=owner,
            registry=owner._works,  # noqa: SLF001 -- Same actual captured native owner.
            risk_digest=owner._digest,  # noqa: SLF001 -- Immutable original predecessor, including unchanged-risk JOURNAL.
            before=before,
            task=task,
            backend=self._backend,
            configuration=self._config,
            publisher=owner._original_publisher,  # noqa: SLF001 -- Same actual captured native owner.
            clock=self._clock,
            controller=self._controller,
            expected=expected,
            expected_coordinates=(expected.book, expected.revision, expected.audit_head),
            unit_json=self._unit_json,
            kind=self._kind,
            expiry=expiry,
            initial_state=initial_state,
            operating_state=operating_state,
            operating_deadline_ns=operating_deadline_ns,
            entry=entry,
            journal=journal,
            journal_owners=journal_owners,
            system=system,
            system_owners=system_owners,
            read_deadline_ns=read_deadline_ns,
            deadline_ns=None,
            seal=seal,
            lineage=lineage,
        )

    def _issued(self) -> None:
        if type(self) is not NativePaperWork:
            raise InvalidCommit("issued native PAPER exact work required")
        own = object.__getattribute__(self, "__dict__")
        if any(
            name in own
            for name, operation in vars(NativePaperWork).items()
            if type(operation) is FunctionType
        ):
            raise InvalidCommit("native PAPER original work operation shadowed")
        captured = self._capture
        if type(captured) is not _WorkCapture:
            raise InvalidCommit("issued native PAPER immutable capture required")
        owner = captured.owner
        if (
            type(self) is not NativePaperWork
            or self._seal is not _NATIVE_PAPER_WORK_SEAL
            or type(captured) is not _WorkCapture
            or captured.seal is not _NATIVE_PAPER_WORK_SEAL
            or type(owner) is not NativePaperRiskRepository
            or owner._works is not captured.registry  # noqa: SLF001 -- Original actual work/receipt and failure-retirement boundary.
            or captured.registry.get(self) is not captured
        ):
            raise InvalidCommit("issued native PAPER work registry identity required")
        expiry = captured.expiry
        if expiry is not None:
            original = owner._expiry_cuts.get(expiry)  # noqa: SLF001 -- Original immutable native sample registry.
            if (
                original is None
                or expiry.owner is not owner
                or expiry.before is not captured.before
                or expiry.task is not captured.task
                or expiry.controller is not captured.controller
                or expiry.clock is not captured.clock
                or expiry.configuration is not captured.configuration
                or any(
                    left is not right
                    for left, right in zip(
                        original[:5],
                        (
                            expiry.before,
                            expiry.task,
                            expiry.controller,
                            expiry.clock,
                            expiry.configuration,
                        ),
                        strict=True,
                    )
                )
                or type(expiry.now_utc_ns) is not int
                or expiry.now_utc_ns != original[5]
            ):
                raise InvalidCommit("native PAPER original once-sampled expiry cut changed")
        strict_expected = _stamp(self._expected)
        if (
            (strict_expected.book, strict_expected.revision, strict_expected.audit_head)
            != captured.expected_coordinates
            or self._owner is not captured.owner
            or self._before is not captured.before
            or type(captured.lineage) is not _RootLineage
            or captured.lineage.root is not captured.before
            or self._task is not captured.task
            or self._backend is not captured.backend
            or self._config is not captured.configuration
            or self._owner._original_publisher is not captured.publisher  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or self._owner._publisher is not captured.publisher  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or self._clock is not captured.clock
            or self._controller is not captured.controller
            or self._expected is not captured.expected
            or self._kind is not captured.kind
            or self._expiry is not captured.expiry
            or self._initial_state is not captured.initial_state
            or self._operating_state is not captured.operating_state
            or type(self._operating_deadline_ns) is not type(captured.operating_deadline_ns)
            or self._operating_deadline_ns != captured.operating_deadline_ns
            or self._operating_execution is not captured.operating_execution
            or self._entry is not captured.entry
            or self._journal is not captured.journal
            or self._journal_owners is not captured.journal_owners
            or self._system is not captured.system
            or self._system_owners is not captured.system_owners
            or type(self._read_deadline_ns) is not type(captured.read_deadline_ns)
            or self._read_deadline_ns != captured.read_deadline_ns
            or (
                captured.expiry is not None
                and owner._expiry_cuts.get(captured.expiry)  # noqa: SLF001 -- Original issued native work custody.
                != (
                    captured.expiry.before,
                    captured.expiry.task,
                    captured.expiry.controller,
                    captured.expiry.clock,
                    captured.expiry.configuration,
                    captured.expiry.now_utc_ns,
                )
            )
            or self._unit_json is not captured.unit_json
            or type(self._deadline_ns) is not type(captured.deadline_ns)
            or self._deadline_ns != captured.deadline_ns
        ):
            raise InvalidCommit("native PAPER immutable work capture changed")

    def arm(self, publisher: NativePaperPublisher, deadline_ns: int) -> None:
        self._issued()
        self.check(caller=True)
        if (
            publisher is not self._owner._publisher  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or type(deadline_ns) is not int
            or deadline_ns <= 0
            or self._deadline_ns is not None
        ):
            raise InvalidCommit("native PAPER original registered work horizon required once")
        publisher.check(self._owner)
        captured = replace(self._capture, deadline_ns=deadline_ns)
        self._deadline_ns, self._capture = deadline_ns, captured
        self._owner._works[self] = captured  # noqa: SLF001 -- Original issued work/Store receipt custody.

    def _bind_operating_execution(self, runtime: object) -> None:
        """Bind the original pending STATE job ON its caller, never from worker DATA."""
        _system_execution_originals()
        _metadata_kind, capture, _storage, _check = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_operations"
        )()
        self._issued()
        self.check(caller=True)
        captured = self._capture
        if (
            captured.kind is not NativePaperWorkKind.STATE
            or captured.operating_state is None
            or captured.operating_execution is not None
        ):
            raise InvalidCommit("PAPER_OPERATING_STATE_EXECUTION_BOUND_ONCE")
        actual, metadata, storage, *_rest = capture(captured.owner)
        operation = dict(metadata.runtime.slots).get("_capture_system_execution")
        if actual is not runtime or type(operation) is not FunctionType:
            raise InvalidCommit("PAPER_OPERATING_STATE_ORIGINAL_RUNTIME_REQUIRED")
        execution = operation(runtime)
        if (
            type(execution) is not tuple
            or len(execution)
            != len(
                (
                    "runtime",
                    "job",
                    "future",
                    "pool",
                    "retained",
                    "writer_pool",
                    "writer_thread",
                    "retained_id",
                    "writer_id",
                )
            )
            or execution[0] is not runtime
            or storage.get("_job") is not execution[1]
        ):
            raise InvalidCommit("PAPER_OPERATING_STATE_ORIGINAL_EXECUTION_REQUIRED")
        witness = (runtime, metadata, storage, *execution[1:])
        replacement = replace(captured, operating_execution=witness)
        self._operating_execution, self._capture = witness, replacement
        captured.registry[self] = replacement

    def _operating_execution_current(self) -> None:
        """Only the retained or same Writer native thread may consume this issued STATE."""
        _system_execution_originals()
        metadata_kind, _capture, runtime_storage, _check = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_operations"
        )()
        self._issued()
        captured = self._capture
        execution = captured.operating_execution
        if (
            captured.kind is not NativePaperWorkKind.STATE
            or captured.operating_state is None
            or type(execution) is not tuple
            or len(execution)
            != len(
                (
                    "runtime",
                    "metadata",
                    "storage",
                    "job",
                    "future",
                    "pool",
                    "retained",
                    "writer_pool",
                    "writer_thread",
                    "retained_id",
                    "writer_id",
                )
            )
        ):
            raise InvalidCommit("PAPER_OPERATING_STATE_ISSUED_EXECUTION_REQUIRED")
        (
            runtime,
            metadata,
            storage,
            job,
            future,
            pool,
            retained,
            writer_pool,
            writer_thread,
            retained_id,
            writer_id,
        ) = execution
        if type(metadata) is not metadata_kind:
            raise InvalidCommit("PAPER_OPERATING_STATE_ORIGINAL_METADATA_REQUIRED")
        metadata = cast("_RuntimeMetadata", metadata)
        current = runtime_storage(metadata, runtime)
        if type(storage) is not dict:
            raise InvalidCommit("PAPER_OPERATING_STATE_ORIGINAL_STORAGE_REQUIRED")
        storage = cast("dict[str, object]", storage)
        if metadata.system_worker is None:
            raise InvalidCommit("PAPER_OPERATING_STATE_ORIGINAL_WORKER_SURFACES_REQUIRED")
        surfaces = metadata.system_worker
        for surface in surfaces:
            surface.check()
        if (
            len(surfaces) != len(("job", "future", "pool", "event", "thread"))
            or type(job) is not surfaces[0].cls
            or type(future) is not surfaces[1].cls
            or type(pool) is not surfaces[2].cls
            or type(writer_pool) is not surfaces[2].cls
            or type(retained) is not surfaces[4].cls
            or type(writer_thread) is not surfaces[4].cls
        ):
            raise InvalidCommit("PAPER_OPERATING_STATE_ORIGINAL_WORKER_REQUIRED")
        future_methods = dict(surfaces[1].slots)
        done, running = future_methods.get("done"), future_methods.get("running")
        if type(done) is not FunctionType or type(running) is not FunctionType:
            raise InvalidCommit("PAPER_OPERATING_STATE_ORIGINAL_FUTURE_REQUIRED")
        writer = captured.backend._writer  # noqa: SLF001 -- Same original physical Store/Writer captured by the registered Work.
        job_state = object.__getattribute__(job, "__dict__")
        if (
            current is not storage
            or current.get("_closed") is not False
            or current.get("repository") is not captured.owner
            or current.get("_backend") is not captured.backend
            or current.get("_job") is not job
            or current.get("_writer") is not writer
            or job_state.get("_native") is not future
            or job_state.get("_pool") is not pool
            or done(future)
            or not running(future)
            or object.__getattribute__(writer, "__dict__").get("_executor") is not writer_pool
            or retained not in object.__getattribute__(pool, "__dict__").get("_threads", ())
            or writer_thread
            not in object.__getattribute__(writer_pool, "__dict__").get("_threads", ())
            or type(retained_id) is not int
            or type(writer_id) is not int
            or _SYSTEM_NATIVE_IDENT() not in (retained_id, writer_id)
            or not (
                (_SYSTEM_NATIVE_IDENT() == retained_id and _SYSTEM_CURRENT_THREAD() is retained)
                or (
                    _SYSTEM_NATIVE_IDENT() == writer_id
                    and _SYSTEM_CURRENT_THREAD() is writer_thread
                )
            )
        ):
            raise InvalidCommit("PAPER_OPERATING_STATE_PHYSICAL_EXECUTION_CHANGED")

    def entry(self, *, caller: bool) -> _EntryLoan:
        from trader.risk.paper_prepared import _check_native_paper_entry  # noqa: PLC0415 -- Original Risk-only closed loan registry.

        self._issued()
        return _check_native_paper_entry(
            self._capture.entry, caller=caller, current=self._accounted_root is None
        )

    def unit(self) -> PreparedDecision | DecisionReceipt:
        self._issued()
        if self._kind is NativePaperWorkKind.ENTRY:
            return self.entry(caller=False).capture.known
        if self._unit_json is None:
            raise InvalidCommit("native PAPER source read is not a decision")
        return TypeAdapter(PreparedDecision).validate_json(self._unit_json, strict=True)

    def _check_lifetime(self, *, caller: bool) -> _RootLineage:
        _system_execution_originals()
        NativePaperWork._issued(self)
        _require_owned_clock_controller(self._controller, self._owner)
        if self._kind is NativePaperWorkKind.ENTRY:
            self.entry(caller=caller)
        if self._kind is NativePaperWorkKind.JOURNAL:
            _check_native_paper_journal(
                self._capture.journal, caller=caller, current=self._accounted_root is None
            )
        if self._kind is NativePaperWorkKind.SYSTEM:
            _check_native_paper_system(
                self._capture.system, caller=caller, current=self._accounted_root is None
            )
        owner = self._owner
        owner._store.check_metadata()  # noqa: SLF001 -- Exact original native owner/work custody.
        if (
            type(self) is not NativePaperWork
            or self._consumed
            or owner._closed  # noqa: SLF001 -- Exact original native owner/work custody.
            or owner._store is not self._backend  # noqa: SLF001 -- Exact original native owner/work custody.
            or owner._configuration is not self._config  # noqa: SLF001 -- Exact original native owner/work custody.
            or owner._store._clock is not self._clock  # noqa: SLF001 -- Exact original native owner/work custody.
            or owner._clock_controller is not self._controller  # noqa: SLF001 -- Exact original native owner/work custody.
            or self._controller._clock is not self._clock  # noqa: SLF001 -- Exact original native owner/work custody.
            or (self._kind is NativePaperWorkKind.READ and self._accounted_root is not None)
            or (caller and asyncio.current_task() is not self._task)
        ):
            raise InvalidCommit("native PAPER operation lifetime/root/task changed")
        accounted, anchor = self._accounted_lineage, self._capture.lineage
        if self._accounted_root is not None and (
            reason := (
                "FIN_ROOT"
                if type(accounted) is not _RootLineage
                or accounted.root is not self._accounted_root
                or type(anchor) is not _RootLineage
                else _native_volatile_successor(
                    anchor,
                    accounted,
                    self._controller,
                    owner,
                    financial=False,
                    live=False,
                )
            )
        ):
            try:
                raise InvalidCommit("native PAPER observer clock/market was invalidated after FULL")  # noqa: TRY301 -- Original literal line; diagnostic note only.
            except InvalidCommit as refusal:
                refusal.add_note(f"NATIVE_PAPER_VOLATILE_REFUSAL={reason}")
                refusal.add_note(
                    "NATIVE_PAPER_VOLATILE_DETAIL=" + _native_volatile_detail(anchor, accounted)
                )
                raise
        if (
            self._capture.read_deadline_ns is not None
            and self._controller._clock.monotonic_ns() >= self._capture.read_deadline_ns  # noqa: SLF001 -- Original actual READ owner/Clock; bound only restricts.
        ):
            raise InvalidCommit("native PAPER original restrictive READ horizon expired")
        # The registered observation horizon is captured once, never renewed.
        if (
            self._capture.operating_deadline_ns is not None
            and self._controller._clock.monotonic_ns() >= self._capture.operating_deadline_ns  # noqa: SLF001 -- Source-bound restrictive STATE horizon, never renewed.
        ):
            raise InvalidCommit("PAPER_OPERATING_STATE_ORIGINAL_HORIZON_EXPIRED")
        if (
            self._deadline_ns is not None
            and self._controller._clock.monotonic_ns() >= self._deadline_ns  # noqa: SLF001 -- Original retained owner/Clock.
        ):
            raise InvalidCommit("native PAPER original observation horizon expired")

        return owner._capture_lineage()  # noqa: SLF001 -- Read the current Root only after full lifetime/horizon checks.

    def _metadata_stale(self, current: _Root) -> bool:
        before = self._capture.before
        return (
            self._capture.kind is NativePaperWorkKind.DECISION
            and self._capture.deadline_ns is not None
            and self._accounted_root is None
            and self._physical_commit is None
            and type(current) is _Root
            and type(before) is _Root
            and current is not before
            and type(current.head) is str
            and type(before.head) is str
            and current.head == before.head
            and current.books is before.books
            and current.receipts is before.receipts
            and current.contexts is before.contexts
            and current.records is before.records
            and _require_owned_clock_publication(self._controller, self._owner, current.clock)
        )

    def check(self, *, caller: bool) -> None:
        _system_execution_originals()
        NativePaperWork._issued(self)
        lineage = NativePaperWork._check_lifetime(self, caller=caller)
        current, accounted = lineage.root, self._accounted_root
        reason: str | None = None
        anchor: _RootLineage | None = None
        if current is not (self._before if accounted is None else accounted):
            # Lifetime, Task, horizon and custody were checked first. Only the closed
            # predicate may accept a successor; it never rebases the anchor below.
            anchor = self._accounted_lineage if accounted is not None else self._capture.lineage
            if accounted is None and self._kind is not NativePaperWorkKind.DECISION:
                reason = "NOT_EVALUATED"
            elif type(anchor) is not _RootLineage or anchor.root is not (
                self._before if accounted is None else accounted
            ):
                reason = "FIN_ROOT"
            else:
                reason = _native_volatile_successor(
                    anchor, lineage, self._controller, self._owner, financial=True
                )
        if reason is not None and (
            self._kind is not NativePaperWorkKind.READ
            or type(current) is not _Root
            or type(self._before) is not _Root
            or type(current.head) is not str
            or type(self._before.head) is not str
            or current.head != self._before.head
            or current.books is not self._before.books
            or current.receipts is not self._before.receipts
            or current.contexts is not self._before.contexts
            or current.records is not self._before.records
        ):
            if NativePaperWork._metadata_stale(self, current):
                stale = _NativePaperMetadataStale(self, current)
                stale.add_note(f"NATIVE_PAPER_VOLATILE_REFUSAL={reason}")
                stale.add_note(
                    "NATIVE_PAPER_VOLATILE_DETAIL=" + _native_volatile_detail(anchor, lineage)
                )
                raise stale
            try:
                raise InvalidCommit("native PAPER operation lifetime/root/task changed")  # noqa: TRY301 -- Original literal line; diagnostic note only.
            except InvalidCommit as refusal:
                refusal.add_note(f"NATIVE_PAPER_VOLATILE_REFUSAL={reason}")
                refusal.add_note(
                    "NATIVE_PAPER_VOLATILE_DETAIL=" + _native_volatile_detail(anchor, lineage)
                )
                raise

    def check_prewrite(self) -> bool:
        """Select only a no-effect Writer return after an actual strict guard refusal."""
        _system_execution_originals()
        NativePaperWork._issued(self)
        try:
            NativePaperWork.check(self, caller=False)
        except _NativePaperMetadataStale as refusal:
            if (
                type(refusal) is not _NativePaperMetadataStale
                or refusal.work is not self
                or refusal.capture is not self._capture
                or not NativePaperWork._metadata_stale(self, refusal.current)
                or not NativePaperWork._metadata_stale(
                    self, NativePaperWork._check_lifetime(self, caller=False).root
                )
                or self._physical_result is not None
                or self._publication is not None
                or self._cut is not None
            ):
                raise InvalidCommit(
                    "native PAPER original pre-write metadata refusal required"
                ) from refusal
            return True
        return False

    def stale_decision(self) -> PaperDecisionCalculation:
        """Construct DATA only inside the original owned Writer's no-effect branch."""
        _system_execution_originals()
        NativePaperWork._issued(self)
        current = NativePaperWork._check_lifetime(self, caller=False).root
        if (
            not NativePaperWork._metadata_stale(self, current)
            or self._physical_result is not None
            or self._publication is not None
            or self._cut is not None
        ):
            raise InvalidCommit("native PAPER unchanged pre-write metadata refusal required")
        return PaperDecisionCalculation(
            self._capture.before,
            None,
            Stale(self._owner._current(current, RiskBook.PAPER)),  # noqa: SLF001 -- Original current-stamp supplier authenticated in the same census.
            None,
        )

    def check_returned(
        self, result: NativePaperPublicationResult | NativePaperSourceV2, *, caller: bool
    ) -> bool:
        """Authenticate an actual Store return; never grants permission to write."""
        _system_execution_originals()
        NativePaperWork._issued(self)
        self._backend.check_metadata()
        self._backend._returned(self, result)  # noqa: SLF001 -- Authenticate actual Store return before accepting result DATA.
        try:
            NativePaperWork.check(self, caller=caller)
        except _NativePaperMetadataStale:
            if (
                self._capture.kind is not NativePaperWorkKind.DECISION
                or type(result) is not PaperDecisionCalculation
                or self._physical_result is not result
                or result.before is not self._capture.before
                or result.after is not None
                or result.step is not None
                or type(result.result) is not Stale
                or self._physical_commit is not None
                or self._accounted_root is not None
                or not NativePaperWork._metadata_stale(
                    self, NativePaperWork._check_lifetime(self, caller=caller).root
                )
            ):
                raise InvalidCommit("native PAPER actual no-effect Stale return required") from None
            return True
        return False


class NativePaperRiskRepository:
    """Actual PAPER-only root over the same original sealed paper.db backend.

    Native S9/configuration/fee/prepared-entry composition remains independently
    required; neither this concrete type nor a verified root is entry authority.
    """

    def __init__(self, store: NativePaperBackend, *, clock_config: OwnedClockConfig) -> None:
        if type(store) is not NativePaperBackend:
            raise InvalidCommit("actual native PAPER backend required")
        configured = _copy_clock_config(clock_config)
        store.check_metadata()
        if configured.clock is not store._clock:  # noqa: SLF001 -- Exact original native owner/work custody.
            raise InvalidCommit("native PAPER original Clock required")
        capture = store.restore()
        financial = decode_paper_root(capture.risk_snapshot).financial
        book = financial.books[0]
        self._root = _Root(
            financial.head,
            MappingProxyType(
                {
                    RiskBook.PAPER: _Book(
                        book.revision, book.states, book.ledger, book.cash_holds, None
                    )
                }
            ),
            MappingProxyType(dict(financial.receipts)),
            MappingProxyType(dict(financial.contexts)),
            financial.records,
            _OwnedClock(
                configured.source,
                _new_clock_snapshot(policy=configured.policy, samples=(), invalidated=False),
            ),
            None,
        )
        self._store, self._digest, self._source = store, capture.risk_digest, capture.source
        self._machine_snapshot = capture.machine
        self._publication = Lock()
        self._admissions = {RiskBook.PAPER: AdmissionLock()}
        self._paper_configurations: MappingProxyType[
            RiskBook, PaperConfigurationOwner | NativePaperConfigurationOwner
        ] = MappingProxyType({})
        self._configuration: object | None = None
        self._clock_controller: OwnedClockController = OwnedClockController(self, configured)
        self._market_controller = OwnedMarketController(self)
        self._publisher: NativePaperPublisher | None = None
        self._original_publisher: NativePaperPublisher | None = None
        self._closed = False
        self._works: dict[NativePaperWork, _WorkCapture] = {}
        self._expiry_cuts: dict[
            _ExpiryCut,
            tuple[_Root, asyncio.Task[object], OwnedClockController, object, object, int],
        ] = {}
        store._bind(self, store)  # noqa: SLF001 -- Exact original native owner/work custody.
        machine = capture.machine
        if type(machine) is NativePaperMachineSnapshot:
            _NATIVE_PAPER_MACHINE_INSTALLATIONS[self] = (
                machine,
                machine.publication_id,
                machine.risk_digest,
                machine.dispatches,
                machine.orders,
                machine.dispatch_states,
            )

    @staticmethod
    def _current(root: _Root, book: RiskBook) -> AdmissionStamp:
        return MemoryRiskRepository._current(root, book)  # noqa: SLF001 -- Original metadata.

    def _capture_root(self) -> _Root:
        with self._publication:
            return self._root

    def _capture_lineage(self) -> _RootLineage:
        """Root, digest, source and machine installation in ONE short no-I/O section."""
        with self._publication:
            root, digest, source = self._root, self._digest, self._source
            installation = _NATIVE_PAPER_MACHINE_INSTALLATIONS.get(self)
        return _RootLineage(root, digest, source, installation)

    def bind_publisher(self, publisher: NativePaperPublisher) -> None:
        if (
            self._closed
            or self._publisher is not None
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("native PAPER publisher is bound once")
        publisher.check(self)
        self._publisher = self._original_publisher = publisher

    def clock_source(self) -> OwnedClockController:
        return self._clock_controller

    def market_source(self) -> OwnedMarketController:
        return self._market_controller

    def virtual_account(self, book: RiskBook) -> VirtualAccount | None:
        if type(book) is not RiskBook:
            raise InvalidCommit("exact native PAPER book required")
        return None

    def paper_configuration(
        self, book: RiskBook
    ) -> PaperConfigurationOwner | NativePaperConfigurationOwner | None:
        if type(book) is not RiskBook:
            raise InvalidCommit("exact native PAPER book required")
        return self._paper_configurations.get(book)

    def bind_configuration(self, source: object) -> None:
        if self._closed or self._paper_configurations:
            raise InvalidCommit("native PAPER configuration binds once")
        configured = NativePaperConfigurationOwner(self, source)
        self._paper_configurations = MappingProxyType({RiskBook.PAPER: configured})
        self._configuration = configured._epoch  # noqa: SLF001 -- Exact original native configured owner token.

    def pending_configuration_work(self) -> bool:
        return any(
            bool(owner._works)  # noqa: SLF001 -- Actual native owner work, never readiness.
            for owner in self._paper_configurations.values()
            if type(owner) is NativePaperConfigurationOwner
        )

    def paper_guard(self, book: RiskBook) -> PaperGuardOwner | None:
        if type(book) is not RiskBook:
            raise InvalidCommit("exact native PAPER book required")
        return None

    def is_durable(self) -> bool:
        """Actual backend lifetime classification only; no ready/current-approval claim."""
        self._store.check_metadata()
        return not self._closed

    def admission(self, book: RiskBook) -> AbstractAsyncContextManager[None]:
        if self._closed or type(book) is not RiskBook or book not in self._admissions:
            raise InvalidCommit("native PAPER book is unavailable or not configured")
        return self._admissions[book]

    def read(self, book: RiskBook) -> BookSnapshot | None:
        if type(book) is not RiskBook:
            raise InvalidCommit("exact native PAPER book required")
        root = self._capture_root()
        value = root.books.get(book)
        if value is None:
            return None
        return BookSnapshot(
            self._current(root, book),
            tuple(durable_state(row) for row in value.states),
            _ledger(value.ledger),
            _cash_views(value),
        )

    def machine_snapshot(self) -> NativePaperMachineSnapshot:
        """Current installed replay DATA; never query a Writer on the Core loop."""
        _journal_repository_definition(self)
        if type(self) is not NativePaperRiskRepository:
            raise InvalidCommit("native PAPER original machine owner required")
        backend = self._store
        if type(backend) is not NativePaperBackend:
            raise InvalidCommit("native PAPER original machine backend required")
        backend.check_metadata()
        if object.__getattribute__(backend._source, "__dict__").get("_native_owner") is not self:  # noqa: SLF001 -- Original canonical Store binding, no callback or loop SQL.
            raise InvalidCommit("native PAPER machine owner was not bound by its backend")
        for name, operation, code, globals_ in _NATIVE_PAPER_READ_ORIGINALS:
            if (
                vars(_NATIVE_PAPER_READ_CLASS).get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not globals_
                or name in object.__getattribute__(self, "__dict__")
            ):
                raise InvalidCommit("native PAPER original machine root operation changed")
        self._capture_root()
        _journal_data_originals()
        value = object.__getattribute__(self, "__dict__").get("_machine_snapshot")
        if type(value) is not NativePaperMachineSnapshot or value.risk_digest != self._digest:
            raise InvalidCommit("native PAPER complete machine checkpoint unavailable")
        installed = _NATIVE_PAPER_MACHINE_INSTALLATIONS.get(self)
        if installed is None or any(
            current is not original
            for current, original in zip(
                (
                    value,
                    value.publication_id,
                    value.risk_digest,
                    value.dispatches,
                    value.orders,
                    value.dispatch_states,
                ),
                installed,
                strict=True,
            )
        ):
            raise InvalidCommit("native PAPER actual installed machine checkpoint changed")
        return value

    def lookup(self, request: DecisionRequest) -> DecisionReceipt | None:
        _, key, content = _request(request)
        value = MemoryRiskRepository._find(self._capture_root(), key, content)  # noqa: SLF001 -- Original identity.
        return None if value is None else _receipt(value, state_copy=durable_state)

    def load_context(self, record_hash: str) -> AnchoredDecision | None:
        key = _HASH.validate_python(record_hash, strict=True)
        value = self._capture_root().contexts.get(key)
        return (
            None
            if value is None
            else AnchoredDecision(
                value.context_hash, value.release_sha256, value.context_bytes, value.record_bytes
            )
        )

    def commit(self, unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected:
        del unit
        raise InvalidCommit("native PAPER requires its actual asynchronous FULL publisher")

    def _account_physical(self, work: NativePaperWork, receipt: NativePaperPhysicalCommit) -> None:
        """Account committed finance even after observer revocation/cancellation.

        Deadline/config/current-entry checks still gate caller consumption.
        This fixed-field accounting preserves the latest restrictive siblings.
        """
        if type(work) is not NativePaperWork or type(receipt) is not NativePaperPhysicalCommit:
            raise InvalidCommit("native PAPER exact physical work/receipt required")
        if (
            type(work) is not NativePaperWork
            or work not in self._works
            or type(receipt) is not NativePaperPhysicalCommit
            or receipt._seal is not _NATIVE_PAPER_COMMIT_SEAL  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or work._physical_commit is not receipt  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or receipt.work is not work
            or receipt.writer is not receipt.capture.backend._writer  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or receipt.capture.registry.get(work) is not receipt.capture
            or receipt.capture.owner is not self
            or receipt.calculation.before is not receipt.capture.before
            or receipt.calculation.after is None
            or work._accounted_root is not None  # noqa: SLF001 -- Original issued work/Store receipt custody.
        ):
            raise InvalidCommit("native PAPER actual physical accounting receipt changed")
        receipt.capture.backend.verify_physical(work, receipt)
        machine = _read_machine_checkpoint(work, receipt.digest)
        after, before = receipt.calculation.after, receipt.capture.before
        with self._publication:
            latest = self._root
            if (
                latest.head != before.head
                or latest.books is not before.books
                or latest.receipts is not before.receipts
                or latest.contexts is not before.contexts
                or latest.records is not before.records
            ):
                raise InvalidCommit("native PAPER physical financial predecessor changed")
            installed = _Root(
                after.head,
                after.books,
                after.receipts,
                after.contexts,
                after.records,
                latest.clock,
                latest.market,
            )
            self._root, self._digest = installed, receipt.digest
            self._machine_snapshot = machine
            installation = (
                machine,
                machine.publication_id,
                machine.risk_digest,
                machine.dispatches,
                machine.orders,
                machine.dispatch_states,
            )
            _NATIVE_PAPER_MACHINE_INSTALLATIONS[self] = installation
            # The installed lineage, built inline in the SAME publication section,
            # is published before the accounted Root that selects it.
            work._accounted_lineage = _RootLineage(  # noqa: SLF001 -- Original issued work/Store receipt custody.
                installed, receipt.digest, self._source, installation
            )
            work._accounted_root = installed  # noqa: SLF001 -- Original issued work/Store receipt custody.

    def _account_economic_physical(self, receipt: object) -> None:
        """Install only an original Store ECONOMIC FULL, without renewing permission."""
        _journal_repository_definition(self)
        _economic_backend_originals()
        backend = self._store
        if type(backend) is not NativePaperBackend:
            raise InvalidCommit("native PAPER economic original backend required")
        issuer = backend._issuer  # noqa: SLF001 -- Existing closed physical issuer, no caller callback.
        issuer.canonical(current=False)
        issuer._authenticate(backend._source, backend, _OriginCheck.PHYSICAL)  # noqa: SLF001 -- Original actual constructor/backend origin independent of observer lifetime.
        verify = next(
            operation
            for name, operation, _code, _globals, _method in issuer.economic
            if name == "verify_economic_commit"
        )
        # The closed concrete Store registry rejects foreign/copy/descriptor
        # receipts BEFORE this receiver ever reads a receipt member.
        values = verify(backend._source, receipt)  # noqa: SLF001 -- Exact registered Store receipt verifier.
        _journal_repository_definition(self)
        expected_fields = (
            "before",
            "previous",
            "digest",
            "source",
            "prior_machine",
            "machine",
            "writer",
            "backend",
        )
        if type(values) is not tuple or len(values) != len(expected_fields):
            raise InvalidCommit("native PAPER economic actual physical result required")
        before, previous, digest, source, prior_machine, machine, writer, original_backend = values
        machine_kind = native_paper_machine_snapshot_type()
        if (
            type(before) is not _Root
            or type(source) is not NativePaperSourceV2
            or type(prior_machine) is not machine_kind
            or type(machine) is not machine_kind
            or type(previous) is not str
            or type(digest) is not str
        ):
            raise InvalidCommit("native PAPER economic exact accounting data required")
        machine = cast("NativePaperMachineSnapshot", machine)
        if (
            original_backend is not backend
            or writer is not backend._writer  # noqa: SLF001 -- Same original committed Writer.
            or not _digest_text(previous)
            or not _digest_text(digest)
            or previous != digest
            or prior_machine.risk_digest != previous
            or not _digest_text(prior_machine.publication_id)
            or not _digest_text(machine.publication_id)
            or machine.publication_id == prior_machine.publication_id
            or source.risk_publication_id != machine.publication_id
            or machine.risk_digest != digest
            or machine.dispatches != prior_machine.dispatches
            or machine.orders != prior_machine.orders
            or machine.dispatch_states != prior_machine.dispatch_states
        ):
            raise InvalidCommit("native PAPER economic physical joins changed")
        book = _paper_root_book(before)
        if (
            source.risk_revision != book.revision
            or source.risk_audit_head != before.head
            or source.reservation_ledger != book.ledger
        ):
            raise InvalidCommit("native PAPER economic changed its original risk graph")
        with self._publication:
            accounted = _NATIVE_PAPER_ECONOMIC_ACCOUNTED.setdefault(self, WeakSet())
            if receipt in accounted:
                if self._digest != digest or self._machine_snapshot is not machine:
                    raise InvalidCommit("native PAPER accounted economic successor changed")
                return
            latest = self._root
            installed_machine = _NATIVE_PAPER_MACHINE_INSTALLATIONS.get(self)
            if (
                self._digest != previous
                or installed_machine is None
                or installed_machine[0] is not prior_machine
                or any(
                    original is not current
                    for original, current in zip(
                        installed_machine[1:],
                        (
                            prior_machine.publication_id,
                            prior_machine.risk_digest,
                            prior_machine.dispatches,
                            prior_machine.orders,
                            prior_machine.dispatch_states,
                        ),
                        strict=True,
                    )
                )
                or latest.head != before.head
                or latest.books is not before.books
                or latest.receipts is not before.receipts
                or latest.contexts is not before.contexts
                or latest.records is not before.records
            ):
                raise InvalidCommit("native PAPER economic physical predecessor changed")
            # A NEW Root identity invalidates old task-scoped READ/configuration
            # associations even though the audited financial risk graph is unchanged.
            installed = _Root(
                before.head,
                before.books,
                before.receipts,
                before.contexts,
                before.records,
                latest.clock,
                latest.market,
            )
            self._root, self._digest, self._source = installed, digest, source
            self._machine_snapshot = machine
            _NATIVE_PAPER_MACHINE_INSTALLATIONS[self] = (
                machine,
                machine.publication_id,
                machine.risk_digest,
                machine.dispatches,
                machine.orders,
                machine.dispatch_states,
            )
            accounted.add(receipt)

    def _account_journal_physical(
        self,
        work: NativePaperWork,
        receipt: NativePaperJournalPhysicalCommit | NativePaperSystemCommitReceipt,
    ) -> None:
        """Install an actual committed machine independently of observer lifetime."""
        system = type(receipt) is NativePaperSystemCommitReceipt
        if system:
            _system_receipt_originals()
        else:
            _journal_receipt_originals()
        if (
            type(work) is not NativePaperWork
            or type(receipt)
            not in (NativePaperJournalPhysicalCommit, NativePaperSystemCommitReceipt)
            or (work._kind is NativePaperWorkKind.SYSTEM) != system  # noqa: SLF001 -- Exact original receipt/work variant.
        ):
            raise InvalidCommit("native PAPER exact JOURNAL accounting receipt required")
        work._issued()  # noqa: SLF001 -- Original work registry before receipt fields.
        capture = work._capture  # noqa: SLF001
        if (
            receipt._seal  # noqa: SLF001 -- Distinct actual FULL seals, same installer.
            is not (
                _NATIVE_PAPER_SYSTEM_COMMIT_SEAL if system else _NATIVE_PAPER_JOURNAL_COMMIT_SEAL
            )
            or receipt.work is not work
            or receipt.capture is not capture
            or capture.owner is not self
            or receipt.calculation.before is not capture.before
            or receipt.writer is not capture.backend._writer  # noqa: SLF001
            or work._physical_commit is not receipt  # noqa: SLF001
            or work._accounted_root is not None  # noqa: SLF001
        ):
            raise InvalidCommit("native PAPER JOURNAL accounting joins changed")
        capture.backend.verify_physical(work, receipt)
        machine = _read_machine_checkpoint(work, receipt.digest)
        if machine is not receipt.machine:
            raise InvalidCommit("native PAPER JOURNAL physical machine changed")
        source = receipt.source
        before = capture.before
        after = before if receipt.calculation.after is None else receipt.calculation.after
        with self._publication:
            if source is not None and source.risk_publication_id != machine.publication_id:
                raise InvalidCommit("native PAPER JOURNAL post-commit source changed")
            latest = self._root
            if (
                latest.head != before.head
                or latest.books is not before.books
                or latest.receipts is not before.receipts
                or latest.contexts is not before.contexts
                or latest.records is not before.records
            ):
                raise InvalidCommit("native PAPER JOURNAL physical predecessor changed")
            installed = _Root(
                after.head,
                after.books,
                after.receipts,
                after.contexts,
                after.records,
                latest.clock,
                latest.market,
            )
            self._root, self._digest = installed, receipt.digest
            self._machine_snapshot = machine
            if source is not None:
                self._source = source
            installation = (
                machine,
                machine.publication_id,
                machine.risk_digest,
                machine.dispatches,
                machine.orders,
                machine.dispatch_states,
            )
            _NATIVE_PAPER_MACHINE_INSTALLATIONS[self] = installation
            # The installed lineage, built inline in the SAME publication section,
            # is published before the accounted Root that selects it.
            work._accounted_lineage = _RootLineage(  # noqa: SLF001 -- Actual registered FULL, not observer success.
                installed, receipt.digest, self._source, installation
            )
            work._accounted_root = installed  # noqa: SLF001 -- Actual registered FULL, not observer success.

    def _retire_journal_physical(
        self,
        work: NativePaperWork,
        receipt: NativePaperJournalPhysicalCommit | NativePaperSystemCommitReceipt,
    ) -> None:
        if type(receipt) is NativePaperSystemCommitReceipt:
            _system_receipt_originals()
        else:
            _journal_receipt_originals()
        if work._accounted_root is None:  # noqa: SLF001 -- Actual committed JOURNAL accounting precedes retirement.
            if type(receipt) is NativePaperSystemCommitReceipt:
                _account_native_paper_system(self, work, receipt)
            else:
                _account_native_paper_journal(
                    self, work, cast("NativePaperJournalPhysicalCommit", receipt)
                )
        receipt.capture.backend.verify_physical(work, receipt)
        receipt.capture.backend._retire(work, receipt)  # noqa: SLF001 -- Only after actual worker reap and original registered FULL accounting.
        if type(receipt) is NativePaperSystemCommitReceipt:
            _finish_native_paper_system(work._capture.system)  # noqa: SLF001 -- Actual completed physical SYSTEM loan.
        else:
            _finish_native_paper_journal(work._capture.journal)  # noqa: SLF001 -- Original physical loan remains retained until actual reap/accounting.
        del self._works[work]

    def _retire_accounted_work(self) -> None:  # noqa: C901, PLR0912 -- Separate actual machine receipt variants; original financial retirement retained verbatim.
        """Only the service calls this after its real retained worker reaped."""
        for work in tuple(self._works):
            receipt = work._physical_commit  # noqa: SLF001 -- Original issued work/Store receipt custody.
            if type(receipt) is NativePaperSystemCommitReceipt:
                _retire_native_paper_system(self, work, receipt)
            elif type(receipt) is NativePaperJournalPhysicalCommit:
                _retire_native_paper_journal(self, work, receipt)
            elif receipt is not None:
                if work._accounted_root is None:  # noqa: SLF001 -- Original issued work/Store receipt custody.
                    self._account_physical(work, cast("NativePaperPhysicalCommit", receipt))
                if (
                    receipt.work is not work
                    or receipt._seal is not _NATIVE_PAPER_COMMIT_SEAL  # noqa: SLF001 -- Original issued work/Store receipt custody.
                    or receipt.calculation.after is None
                ):
                    raise InvalidCommit("native PAPER retirement accounting changed")
                receipt.capture.backend._retire(work, receipt)  # noqa: SLF001 -- Original issued work/Store receipt custody.
                if work._capture.expiry is not None:  # noqa: SLF001 -- Actual accounted physical retirement.
                    self._expiry_cuts.pop(work._capture.expiry, None)  # noqa: SLF001
                if work._capture.entry is not None:  # noqa: SLF001 -- Actual worker already reaped/accounted.
                    from trader.risk.paper_prepared import _finish_native_paper_entry  # noqa: PLC0415

                    _finish_native_paper_entry(work._capture.entry)  # noqa: SLF001
                del self._works[work]

            elif work._physical_result is not None:  # noqa: SLF001 -- Original issued work/Store receipt custody.
                work._capture.backend._returned(work, work._physical_result)  # noqa: SLF001 -- Original issued work/Store receipt custody.
                work._capture.backend._retire(work, None)  # noqa: SLF001 -- Original issued work/Store receipt custody.
                if work._capture.expiry is not None:  # noqa: SLF001 -- Actual accounted physical retirement.
                    self._expiry_cuts.pop(work._capture.expiry, None)  # noqa: SLF001
                if work._capture.entry is not None:  # noqa: SLF001 -- Actual worker already reaped/accounted.
                    from trader.risk.paper_prepared import _finish_native_paper_entry  # noqa: PLC0415

                    _finish_native_paper_entry(work._capture.entry)  # noqa: SLF001
                del self._works[work]

        for configured in self._paper_configurations.values():
            if type(configured) is NativePaperConfigurationOwner:
                configured.retire_completed()

    async def commit_async(self, unit: PreparedDecision) -> Committed | Stale | CashBudgetRejected:
        publisher = self._publisher
        if (
            self._closed
            or self._works
            or type(unit) is not PreparedDecision
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("native PAPER publisher is unavailable")
        publisher.check(self)
        backend = self._store
        work = NativePaperWork(self, unit.expected, unit, seal=_NATIVE_PAPER_WORK_SEAL)
        self._works[work] = work._capture  # noqa: SLF001 -- Original issued work/Store receipt custody.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Exact original native owner/work custody.
            work._issued()  # noqa: SLF001 -- Original registered work/physical Store proof.
            backend._returned(work, result)  # noqa: SLF001 -- Original registered work/physical Store proof.
            metadata_stale = NativePaperWork.check_returned(work, result, caller=True)
            publisher.check(self)
            if not metadata_stale:
                self._store._current(work)  # noqa: SLF001 -- Exact original native owner/work custody.
            if (
                type(result) is not PaperDecisionCalculation
                or result.before is not work._capture.before  # noqa: SLF001 -- Same immutable issued predecessor.
            ):
                raise InvalidCommit("native PAPER actual Store result predecessor changed")  # noqa: TRY301 -- Original actual work/receipt and failure-retirement boundary.
            if result.after is not None:
                receipt = work._physical_commit  # noqa: SLF001 -- Original issued work/Store receipt custody.
                if (
                    type(receipt) is not NativePaperPhysicalCommit
                    or receipt.calculation is not result
                    or work._accounted_root is None  # noqa: SLF001 -- Original issued work/Store receipt custody.
                    or self._digest != receipt.digest
                ):
                    raise InvalidCommit("native PAPER financial FULL result is not accounted")  # noqa: TRY301 -- One closed original native-method/FULL retirement boundary.
                receipt.capture.backend.verify_physical(work, receipt)
            work._consumed = True  # noqa: SLF001 -- Exact original native owner/work custody.
            work._capture.backend._retire(work, work._physical_commit)  # noqa: SLF001 -- Original issued work/Store receipt custody.
            del self._works[work]
        except BaseException:
            self._closed = True
            raise
        else:
            return result.result

    async def commit_journal_async(self, journal: object) -> bool:
        _journal_repository_definition(self)
        captured = _check_native_paper_journal(journal, caller=True)
        publisher = self._publisher
        if (
            captured.repository is not self
            or self._closed
            or self._works
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("native PAPER actual JOURNAL publisher is unavailable")
        publisher.check(self)
        if (
            captured.deadline_ns is None
            or self._clock_controller._clock.monotonic_ns() >= captured.deadline_ns  # noqa: SLF001 -- Original captured owner Clock, never a renewed operation window.
        ):
            raise InvalidCommit("native PAPER original JOURNAL horizon expired before queue")
        backend = self._store
        work = NativePaperWork(
            self,
            self._current(captured.root, RiskBook.PAPER),
            None,
            seal=_NATIVE_PAPER_WORK_SEAL,
            journal=journal,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Actual owner-issued work before native queue.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Existing retained native publication job.
            work._issued()  # noqa: SLF001
            backend._returned(work, result)  # noqa: SLF001 -- Real original Store return registry.
            work.check(caller=True)
            publisher.check(self)
            backend._current(work)  # noqa: SLF001
            if type(result) is not PaperJournalCalculation or result.before is not captured.root:
                raise InvalidCommit("native PAPER original JOURNAL result required")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
            receipt = work._physical_commit  # noqa: SLF001
            if result.applied:
                _journal_receipt_originals()
                if (
                    type(receipt) is not NativePaperJournalPhysicalCommit
                    or receipt.calculation is not result
                    or work._accounted_root is None  # noqa: SLF001
                    or self._digest != receipt.digest
                ):
                    raise InvalidCommit("native PAPER JOURNAL FULL is not accounted")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
                backend.verify_physical(work, receipt)
            elif receipt is not None:
                raise InvalidCommit("native PAPER JOURNAL no-effect cannot hide a FULL")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
            work._consumed = True  # noqa: SLF001 -- Same original observing Task consumes actual one-use return.
            backend._retire(work, receipt)  # noqa: SLF001
            _finish_native_paper_journal(journal)
            del self._works[work]
        except BaseException:
            self._closed = True
            raise
        else:
            return result.applied

    async def commit_primary_observed_async(self, reception: object) -> bool:
        _journal_repository_definition(self)
        source, operations = _observed_source(self)
        members = operations["primary_observation_capture"](source, self, reception, caller=True)
        kind = native_paper_observed_input_type()
        if type(members) is not tuple or len(members) != len(kind.__annotations__):
            raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_SOURCE_CAPTURE_REQUIRED")
        captured = kind(*members)
        _OBSERVED_INPUTS[captured] = tuple(getattr(captured, name) for name in kind.__annotations__)
        _check_native_paper_observed(captured, caller=True)
        journal = captured
        publisher = self._publisher
        if (
            captured.repository is not self
            or self._closed
            or self._works
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("native PAPER actual JOURNAL publisher is unavailable")
        publisher.check(self)
        if (
            self._clock_controller._clock.monotonic_ns() >= captured.deadline_ns  # noqa: SLF001 -- Original captured owner Clock, never a renewed operation window.
        ):
            raise InvalidCommit("native PAPER original JOURNAL horizon expired before queue")
        backend = self._store
        work = NativePaperWork(
            self,
            self._current(captured.root, RiskBook.PAPER),
            None,
            seal=_NATIVE_PAPER_WORK_SEAL,
            journal=journal,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Actual owner-issued work before native queue.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Existing retained native publication job.
            work._issued()  # noqa: SLF001
            backend._returned(work, result)  # noqa: SLF001 -- Real original Store return registry.
            work.check(caller=True)
            publisher.check(self)
            backend._current(work)  # noqa: SLF001
            if type(result) is not PaperObservedCalculation or result.before is not captured.root:
                raise InvalidCommit("native PAPER original JOURNAL result required")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
            receipt = work._physical_commit  # noqa: SLF001
            if result.applied:
                _journal_receipt_originals()
                if (
                    type(receipt) is not NativePaperJournalPhysicalCommit
                    or receipt.calculation is not result
                    or work._accounted_root is None  # noqa: SLF001
                    or self._digest != receipt.digest
                ):
                    raise InvalidCommit("native PAPER JOURNAL FULL is not accounted")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
                backend.verify_physical(work, receipt)
            elif receipt is not None:
                raise InvalidCommit("native PAPER JOURNAL no-effect cannot hide a FULL")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
            work._consumed = True  # noqa: SLF001 -- Same original observing Task consumes actual one-use return.
            backend._retire(work, receipt)  # noqa: SLF001
            _finish_native_paper_journal(journal)
            del self._works[work]
        except BaseException:
            self._closed = True
            raise
        else:
            return result.applied

    if TYPE_CHECKING:

        async def commit_primary_query_async(self, handle: object) -> bool: ...

    def primary_query_disposition(self, handle: object) -> PaperPrimaryQueryDisposition | None:
        _journal_repository_definition(self)
        cell = _query_disposition_cell(self, handle)
        if cell is None:
            return None
        with cell.lock:
            return PaperPrimaryQueryDisposition(
                cell.markers, cell.body_error, cell.work is not None
            )

    if TYPE_CHECKING:

        def release_primary_query_disposition(self, handle: object) -> None: ...

    async def commit_system_async(self, system: object) -> bool:
        """Retain the actual no-order SYSTEM FULL through the existing publisher."""
        _journal_repository_definition(self)
        captured = _check_native_paper_system(system, caller=True)
        publisher = self._publisher
        if (
            captured.repository is not self
            or self._closed
            or self._works
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("PAPER_SYSTEM_ACTUAL_PUBLISHER_UNAVAILABLE")
        publisher.check(self)
        now = self._clock_controller._clock.monotonic_ns()  # noqa: SLF001 -- Same captured original owner Clock.
        if type(now) is not int or now < 0 or now >= captured.deadline_ns:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_HORIZON_EXPIRED")
        backend = self._store
        work = NativePaperWork(
            self,
            self._current(captured.root, RiskBook.PAPER),
            None,
            seal=_NATIVE_PAPER_WORK_SEAL,
            system=system,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Actual owner-issued physical capture before the existing queue.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Original retained publication worker and physical reaper.
            work._issued()  # noqa: SLF001
            backend._returned(work, result)  # noqa: SLF001 -- Actual backend return registry, never a supplied acknowledgement.
            work.check(caller=True)
            publisher.check(self)
            backend._current(work)  # noqa: SLF001
            if type(result) is not PaperSystemCalculation or result.before is not captured.root:
                raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_RESULT_REQUIRED")  # noqa: TRY301 -- Keep original physical retirement failure boundary.
            receipt = work._physical_commit  # noqa: SLF001
            if result.applied:
                _system_receipt_originals()
                if (
                    type(receipt) is not NativePaperSystemCommitReceipt
                    or receipt.calculation is not result
                    or work._accounted_root is None  # noqa: SLF001
                    or self._digest != receipt.digest
                ):
                    raise InvalidCommit("PAPER_SYSTEM_FULL_NOT_ACCOUNTED")  # noqa: TRY301 -- Same original physical result/retirement boundary.
                backend.verify_physical(work, receipt)
            elif receipt is not None:
                raise InvalidCommit("PAPER_SYSTEM_NO_EFFECT_CANNOT_HIDE_FULL")  # noqa: TRY301
            work._consumed = True  # noqa: SLF001 -- Same original observing Task consumes one actual return.
            backend._retire(work, receipt)  # noqa: SLF001
            _finish_native_paper_system(system)
            del self._works[work]
        except BaseException:
            self._closed = True
            raise
        else:
            return result.applied

    async def commit_entry_async(self, entry: object) -> EntryCommitted:
        from trader.risk.paper_prepared import (  # noqa: PLC0415 -- Actual closed Risk loan, no Sys/Store import.
            _check_native_paper_entry,
            _finish_native_paper_entry,
        )

        loan = _check_native_paper_entry(entry, caller=True)
        if loan.capture.repository is not self:
            raise InvalidCommit("native PAPER entry belongs to another owner")
        publisher = self._publisher
        if self._closed or self._works or type(publisher) is not NativePaperPublisher:
            raise InvalidCommit("native PAPER publisher is unavailable")
        publisher.check(self)
        backend = self._store
        work = NativePaperWork(
            self,
            self._current(self._capture_root(), RiskBook.PAPER),
            None,
            seal=_NATIVE_PAPER_WORK_SEAL,
            entry=loan,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Original issued work/Store receipt custody.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Exact original native owner/work custody.
            work._issued()  # noqa: SLF001 -- Original registered work/physical Store proof.
            backend._returned(work, result)  # noqa: SLF001 -- Original registered work/physical Store proof.
            work.check(caller=True)
            publisher.check(self)
            self._store._current(work)  # noqa: SLF001 -- Exact original native owner/work custody.
            if (
                type(result) is not PaperEntryCalculation
                or result.before is not work._capture.before  # noqa: SLF001 -- Same immutable issued predecessor.
            ):
                raise InvalidCommit("native PAPER actual Store result predecessor changed")  # noqa: TRY301 -- Original actual work/receipt and failure-retirement boundary.
            if result.after is not None:
                receipt = work._physical_commit  # noqa: SLF001 -- Original issued work/Store receipt custody.
                if (
                    type(receipt) is not NativePaperPhysicalCommit
                    or receipt.calculation is not result
                    or work._accounted_root is None  # noqa: SLF001 -- Original issued work/Store receipt custody.
                    or self._digest != receipt.digest
                ):
                    raise InvalidCommit("native PAPER financial FULL result is not accounted")  # noqa: TRY301 -- One closed original native-method/FULL retirement boundary.
                receipt.capture.backend.verify_physical(work, receipt)
            work._consumed = True  # noqa: SLF001 -- Exact original native owner/work custody.
            work._capture.backend._retire(work, work._physical_commit)  # noqa: SLF001 -- Original issued work/Store receipt custody.
            _finish_native_paper_entry(loan)
            del self._works[work]
        except BaseException:
            self._closed = True
            raise
        else:
            return result.result

    async def expire_due_async(self, book: RiskBook) -> LifecycleApplied | None:
        """Expire only from one actual owner-issued corrected-clock observation."""
        from trader.risk.inputs import RepositoryClock  # noqa: PLC0415 -- Original inputs/native module cycle completes before runtime use.

        publisher = self._publisher
        if (
            type(book) is not RiskBook
            or book is not RiskBook.PAPER
            or self._closed
            or self._works
            or self._expiry_cuts
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("native PAPER expiry publisher unavailable")
        publisher.check(self)
        before = self._capture_root()
        task = asyncio.current_task()
        now = RepositoryClock(self).now_utc_ns()
        if now is None:
            return None
        if task is None or self._capture_root() is not before:
            raise InvalidCommit("native PAPER expiry clock root changed")
        # An unchanged original transition has no publication or grant to make.
        # Keep counted reservations and avoid issuing a no-op Writer lifetime.
        if not expire(_paper_root_book(before).ledger, now).changed:
            return None
        cut = _ExpiryCut(
            self,
            before,
            task,
            self._clock_controller,
            self._store._clock,  # noqa: SLF001 -- Original issued native work custody.
            self._configuration,
            now,
        )
        self._expiry_cuts[cut] = (before, task, cut.controller, cut.clock, cut.configuration, now)
        expected = self._current(before, book)
        work = NativePaperWork(self, expected, None, seal=_NATIVE_PAPER_WORK_SEAL, expiry=cut)
        self._works[work] = work._capture  # noqa: SLF001 -- Same actual issued work registry.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Same native FULL publication path.
            work._issued()  # noqa: SLF001
            self._store._returned(work, result)  # noqa: SLF001
            work.check(caller=True)
            publisher.check(self)
            self._store._current(work)  # noqa: SLF001
            if type(result) is not PaperExpiryCalculation or result.before is not before:
                raise InvalidCommit("native PAPER expiry original calculation required")  # noqa: TRY301 -- Closed retained work boundary.
            if result.after is not None:
                receipt = work._physical_commit  # noqa: SLF001
                if (
                    type(receipt) is not NativePaperPhysicalCommit
                    or receipt.calculation is not result
                    or work._accounted_root is None  # noqa: SLF001 -- Original issued native work custody.
                ):
                    raise InvalidCommit("native PAPER expiry FULL accounting required")  # noqa: TRY301 -- Closed retained work boundary.
                receipt.capture.backend.verify_physical(work, receipt)
            work._consumed = True  # noqa: SLF001
            self._store._retire(work, work._physical_commit)  # noqa: SLF001
            del self._works[work]
            del self._expiry_cuts[cut]
        except BaseException:
            self._closed = True
            raise
        else:
            return result.result

    async def _restore_operating_async(
        self, cut: object, *, deadline_ns: int
    ) -> StateEventsCommitted:
        """Publish only a Source-authenticated operating cut through original STATE FULL."""
        publisher = self._publisher
        if (
            cut is None
            or type(deadline_ns) is not int
            or deadline_ns <= 0
            or self._closed
            or self._works
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("PAPER_OPERATING_STATE_PUBLISHER_REQUIRED")
        publisher.check(self)
        before = self._capture_root()
        work = NativePaperWork(
            self,
            self._current(before, RiskBook.PAPER),
            None,
            seal=_NATIVE_PAPER_WORK_SEAL,
            operating_state=cut,
            operating_deadline_ns=deadline_ns,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Same original retained work registry.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Original retained worker and STATE FULL algorithm.
            work._issued()  # noqa: SLF001
            self._store._returned(work, result)  # noqa: SLF001
            work.check(caller=True)
            publisher.check(self)
            self._store._current(work)  # noqa: SLF001
            receipt = work._physical_commit  # noqa: SLF001
            if (
                type(result) is not PaperStateCalculation
                or result.before is not before
                or type(receipt) is not NativePaperPhysicalCommit
                or receipt.calculation is not result
                or work._accounted_root is None  # noqa: SLF001
                or self._digest != receipt.digest
            ):
                raise InvalidCommit("PAPER_OPERATING_STATE_ACTUAL_FULL_REQUIRED")  # noqa: TRY301 -- Same original retained outcome boundary.
            receipt.capture.backend.verify_physical(work, receipt)
            work._consumed = True  # noqa: SLF001
            self._store._retire(work, receipt)  # noqa: SLF001
            del self._works[work]
        except BaseException:
            self._closed = True
            raise
        else:
            return result.result

    async def _restore_initial_async(self, cut: object) -> StateEventsCommitted:
        """Only the actual Source-issued cut may pass the Store publication boundary."""
        publisher = self._publisher
        if self._closed or self._works or type(publisher) is not NativePaperPublisher:
            raise InvalidCommit("native PAPER initial state publisher unavailable")
        publisher.check(self)
        before = self._capture_root()
        work = NativePaperWork(
            self,
            self._current(before, RiskBook.PAPER),
            None,
            seal=_NATIVE_PAPER_WORK_SEAL,
            initial_state=cut,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Actual registered physical work.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Original retained worker/FULL.
            work._issued()  # noqa: SLF001
            self._store._returned(work, result)  # noqa: SLF001
            work.check(caller=True)
            publisher.check(self)
            self._store._current(work)  # noqa: SLF001
            receipt = work._physical_commit  # noqa: SLF001
            if (
                type(result) is not PaperStateCalculation
                or result.before is not before
                or type(receipt) is not NativePaperPhysicalCommit
                or receipt.calculation is not result
                or work._accounted_root is None  # noqa: SLF001
                or self._digest != receipt.digest
            ):
                raise InvalidCommit("native PAPER initial state FULL accounting required")  # noqa: TRY301 -- Original retained work and actual receipt failure boundary.
            receipt.capture.backend.verify_physical(work, receipt)
            work._consumed = True  # noqa: SLF001
            self._store._retire(work, receipt)  # noqa: SLF001
            del self._works[work]
        except BaseException:
            self._closed = True
            raise
        else:
            return result.result

    async def capture_source_async(
        self, expected: AdmissionStamp, *, deadline_ns: int | None = None
    ) -> NativePaperSourceV2:
        if deadline_ns is not None and (type(deadline_ns) is not int or deadline_ns < 0):
            raise InvalidCommit("native PAPER restrictive READ horizon required")
        configured = self._paper_configurations.get(RiskBook.PAPER)
        if type(configured) is NativePaperConfigurationOwner:
            configured.begin_native_read()
        publisher = self._publisher
        if self._closed or self._works or type(publisher) is not NativePaperPublisher:
            raise InvalidCommit("native PAPER source publisher unavailable")
        publisher.check(self)
        backend = self._store
        if deadline_ns is not None and deadline_ns <= self._clock_controller._clock.monotonic_ns():  # noqa: SLF001 -- Original authenticated owner Clock, before any queue.
            raise InvalidCommit("native PAPER original restrictive READ horizon expired")
        work = NativePaperWork(
            self, expected, None, seal=_NATIVE_PAPER_WORK_SEAL, read_deadline_ns=deadline_ns
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Original issued work/Store receipt custody.
        try:
            source = await publisher._capture(work)  # noqa: SLF001 -- Exact original native owner/work custody.
            work._issued()  # noqa: SLF001 -- Original registered work/physical Store proof.
            backend._returned(work, source)  # noqa: SLF001 -- Original registered work/physical Store proof.
            machine = _read_machine_checkpoint(work, self._digest)
            work.check(caller=True)
            publisher.check(self)
            self._store._current(work)  # noqa: SLF001 -- Exact original native owner/work custody.
            configured = self._paper_configurations.get(RiskBook.PAPER)
            if type(configured) is NativePaperConfigurationOwner:
                configured.observe_native_read(work, source)
            self._machine_snapshot = machine
            _NATIVE_PAPER_MACHINE_INSTALLATIONS[self] = (
                machine,
                machine.publication_id,
                machine.risk_digest,
                machine.dispatches,
                machine.orders,
                machine.dispatch_states,
            )
            work._consumed = True  # noqa: SLF001 -- Exact original native owner/work custody.
            work._capture.backend._retire(work, None)  # noqa: SLF001 -- Original issued work/Store receipt custody.
            del self._works[work]
        except BaseException:
            self._closed = True
            raise
        else:
            return source

    def apply_lifecycle(
        self, book: RiskBook, expected: AdmissionStamp, event: LifecycleEvent
    ) -> LifecycleApplied | Stale:
        del book, expected, event
        raise InvalidCommit("native PAPER lifecycle requires its actual asynchronous machine owner")

    def commit_state_events(self, unit: PreparedStateEvents) -> StateEventsCommitted | Stale:
        del unit
        raise InvalidCommit("native PAPER state publication requires its owned asynchronous source")

    def expire_due(self, book: RiskBook, now_utc_ns: int) -> LifecycleApplied | None:
        del book, now_utc_ns
        raise InvalidCommit("native PAPER expiry requires its actual asynchronous publisher")

    def close(self) -> None:
        """Immediate restrictive withdrawal; not physical retirement or debt clearance."""
        self._closed = True
        for configured in self._paper_configurations.values():
            if type(configured) is NativePaperConfigurationOwner:
                configured.close()

    async def quiesce(self) -> None:
        self.close()
        publisher = self._publisher
        if publisher is not None:
            await publisher._retire()  # noqa: SLF001 -- Exact original native owner/work custody.


class _OriginCheck(Enum):
    CURRENT = "CURRENT"
    PHYSICAL = "PHYSICAL"


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _ConstructorOrigin:
    # Held by Source/backend, never strongly by the global weak registry.
    # No source backreference: even a custom Clock graph remains GC collectable.
    owner: object
    financial: object
    clock: object


@dataclass(frozen=True, slots=True, eq=False)
class _NativePaperIssuer:
    kind: type[object]
    constructor: FunctionType
    binding: FunctionType
    operations: tuple[FunctionType, ...]
    wrapped_constructor: Callable[..., None]
    wrapped_binding: Callable[[object], NativePaperBackend]
    _issue: Callable[[object], NativePaperBackend]
    _materialize: Callable[
        [object, object, NativePaperBackend], tuple[tuple[MethodType, ...], _ConstructorOrigin]
    ]
    _authenticate: Callable[[object, NativePaperBackend, _OriginCheck], None]
    economic: tuple[tuple[str, FunctionType, object, object, bool], ...]

    def canonical(self, *, current: bool = True) -> None:  # noqa: C901, PLR0912 -- Preserve existing foreign fences plus the finite query closure/default roles.
        module = _paper_source_module()
        namespace = vars(module)
        if (
            namespace.get("PaperRepository") is not self.kind
            or namespace.get("_NATIVE_PAPER_ISSUER") is not self
            or self.constructor.__globals__ is not namespace
            or self.binding.__globals__ is not namespace
            or any(operation.__globals__ is not namespace for operation in self.operations)
        ):
            raise InvalidCommit("native PAPER canonical concrete issuer required")
        if current and (
            vars(self.kind).get("__init__") is not self.wrapped_constructor
            or vars(self.kind).get("native_binding") is not self.wrapped_binding
            or any(
                vars(self.kind).get(operation.__name__) is not operation
                for operation in self.operations
            )
        ):
            raise InvalidCommit("native PAPER original concrete source methods changed")
        # These new physical/access callees are executable even after observer
        # withdrawal, so their defining code is checked in BOTH lifetime modes.
        for name, operation, code, globals_, method in self.economic:
            actual = vars(self.kind).get(name) if method else namespace.get(name)
            if name == "_home":
                if (
                    type(actual) is not staticmethod
                    or type(code) is not tuple
                    or len(code) != len(("code", "descriptor"))
                    or actual is not code[1]
                    or actual.__func__ is not operation
                ):
                    raise InvalidCommit("native PAPER original economic operation changed")
                original_code = code[0]
                actual = actual.__func__
            elif name in {
                "_native_primary_stage_debts",
                "_primary_reservation_originals",
                "_primary_unknown_reservation",
                "_publish_native_primary_query",
                "_complete_primary_effects_with_query",
                "_native_query_completion_inputs",
                "_primary_query_completion_originals",
                "_NATIVE_FLAT_PORTS_CANONICAL",
                "_DECLARE_NATIVE_FLAT_SOURCE",
            }:
                if (
                    type(operation) is not FunctionType
                    or type(code) is not tuple
                    or len(code) != len(("code", "closure", "cells", "defaults", "keywords"))
                ):
                    raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_CENSUS_CLOSURE_REQUIRED")
                original_code, original_closure, contents, defaults, keywords = code
                if (
                    operation.__closure__ is not original_closure
                    or operation.__defaults__ is not defaults
                    or operation.__kwdefaults__ is not keywords
                    or type(contents) is not tuple
                    or len(contents) != len(original_closure or ())
                    or any(
                        cell.cell_contents is not value
                        for cell, value in zip(original_closure or (), contents, strict=True)
                    )
                ):
                    raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_CENSUS_CLOSURE_REQUIRED")
            elif name in {
                "_native_system_context",
                "_native_query_disposition_writer",
                "_primary_unknown_reservation",
                "_primary_reservation_originals",
                "_native_journal_source",
                "_protection_store_operation",
                "_NATIVE_OPERATING_RECOVERY_CANONICAL",
                "_DECLARE_NATIVE_OPERATING_RECOVERY",
            }:
                if type(operation) is not FunctionType:
                    raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CONTEXT_FUNCTION_REQUIRED")
                if type(code) is not tuple or len(code) != len(("code", "closure", "contents")):
                    raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CONTEXT_DEFINITION_REQUIRED")
                original_code, original_closure, contents = code
                if (
                    operation.__closure__ is not original_closure
                    or type(contents) is not tuple
                    or len(contents) != len(original_closure or ())
                    or any(
                        cell.cell_contents is not original
                        for cell, original in zip(original_closure or (), contents, strict=True)
                    )
                ):
                    raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CONTEXT_CLOSURE_REQUIRED")
            else:
                original_code = code
            if (
                type(operation) is not FunctionType
                or operation.__code__ is not original_code
                or operation.__globals__ is not globals_
                or globals_ is not namespace
                or actual is not operation
            ):
                raise InvalidCommit("native PAPER original economic operation changed")


def _paper_source_module() -> ModuleType:
    # Lookup address only. Authority is the actual namespace/class/functions,
    # canonical capsule identity and its closed completed-instance registry.
    module = sys.modules.get("trader.store.repos.paper")
    if type(module) is not ModuleType:
        raise InvalidCommit("native PAPER original source module is not loaded")
    return module


def _native_paper_issuer() -> _NativePaperIssuer:
    candidate: object = vars(_paper_source_module()).get("_NATIVE_PAPER_ISSUER")
    if type(candidate) is not _NativePaperIssuer:
        raise InvalidCommit("native PAPER original source issuer unavailable")
    candidate.canonical()
    return candidate


def _make_native_paper_issuer() -> _NativePaperIssuer:  # noqa: C901, PLR0915 -- One closed actual source-definition/instance/issuance boundary.
    """Trusted Store declaration only; no caller class, callback or register API."""
    namespace = vars(_paper_source_module())
    kind: object = namespace.get("PaperRepository")
    if type(kind) is not type:
        raise InvalidCommit("native PAPER original source definition required")
    constructor, binding = vars(kind).get("__init__"), vars(kind).get("native_binding")
    names = (
        "restore_native_risk",
        "_publish_native_decision",
        "_bind_native_owner",
        "_verify_native_owner",
        "_current_native_work",
        "_capture_native_work",
        "_verify_native_commit",
        "_retire_native_commit",
        "_verify_native_return",
        "_configuration_read_observation",
    )
    operations = tuple(vars(kind).get(name) for name in names)
    if (
        type(constructor) is not FunctionType
        or type(binding) is not FunctionType
        or any(type(operation) is not FunctionType for operation in operations)
        or constructor.__globals__ is not namespace
        or binding.__globals__ is not namespace
        or any(
            operation.__globals__ is not namespace
            for operation in operations
            if isinstance(operation, FunctionType)
        )
        or namespace.get("_NATIVE_PAPER_ISSUER") is not None
    ):
        raise InvalidCommit("native PAPER source declaration is not original")
    originals = tuple(operation for operation in operations if isinstance(operation, FunctionType))
    economic: list[tuple[str, FunctionType, object, object, bool]] = []
    for name, method in (
        ("verify_economic_commit", True),
        ("native_economic_operation", True),
        ("economic_full_pending", True),
        ("retire_economic_operation", True),
        ("_native_system_origin", True),
        ("_check_native_restored_history", True),
        ("_read_native_operating_recovery", True),
        ("_read_native_protection_origin", True),
        ("_read_native_protection_checkpoint", True),
        ("_publish_native_protection_checkpoint", True),
        ("_read_native_protection_census", True),
        ("_recheck_native_protection_census", True),
        ("_native_protection_cover_type", True),
        ("_protection_store_operation", False),
        ("_check_native_operating_recovery", True),
        ("_publish_native_primary_observed", True),
        ("_native_event_window", True),
        ("_native_event_cursor", True),
        ("_check_native_event_window", True),
        ("_native_event_cursor_pending", False),
        ("_native_event_window_originals", False),
        ("_native_event_window_bytes", False),
        ("_native_primary_observed_value", False),
        ("_native_primary_query_value", False),
        ("_native_query_disposition_writer", False),
        ("_publish_native_primary_query", True),
        ("_complete_primary_effects_with_query", True),
        ("_native_query_completion_inputs", False),
        ("_primary_query_completion_originals", False),
        ("_primary_read_check", True),
        ("_read_native_primary_stage", True),
        ("_native_primary_query_plan", True),
        ("_primary_query_source", True),
        ("_primary_unknown_reservation", False),
        ("_primary_reservation_originals", False),
        ("_native_primary_stage_debts", True),
        ("_native_primary_query_readback", True),
        ("_primary_query_saved", True),
        ("_native_primary_effects", True),
        ("_native_system_context", False),
        ("_native_journal_source", False),
        ("commit", True),
        ("latest", True),
        ("operation", True),
        ("_home", True),
        ("_native_economic_source_for", False),
        ("_economic_receipt_originals", False),
        ("_NATIVE_FLAT_PORTS_CANONICAL", False),
        ("_DECLARE_NATIVE_FLAT_SOURCE", False),
        ("_NATIVE_OPERATING_RECOVERY_CANONICAL", False),
        ("_DECLARE_NATIVE_OPERATING_RECOVERY", False),
    ):
        operation = vars(kind).get(name) if method else namespace.get(name)
        descriptor = operation
        if name == "_home":
            if type(descriptor) is not staticmethod:
                raise InvalidCommit("native PAPER concrete economic declaration required")
            operation = descriptor.__func__
        if type(operation) is not FunctionType or operation.__globals__ is not namespace:
            raise InvalidCommit("native PAPER concrete economic declaration required")
        code: object = operation.__code__
        if name == "_home":
            code = (code, descriptor)
        elif name in {
            "_native_primary_stage_debts",
            "_primary_reservation_originals",
            "_primary_unknown_reservation",
            "_publish_native_primary_query",
            "_complete_primary_effects_with_query",
            "_native_query_completion_inputs",
            "_primary_query_completion_originals",
            "_NATIVE_FLAT_PORTS_CANONICAL",
            "_DECLARE_NATIVE_FLAT_SOURCE",
        }:
            closure = operation.__closure__
            if closure is None:
                raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_CENSUS_CLOSURE_REQUIRED")
            code = (
                code,
                closure,
                tuple(cell.cell_contents for cell in closure),
                operation.__defaults__,
                operation.__kwdefaults__,
            )
        elif name in {
            "_native_system_context",
            "_native_journal_source",
            "_native_query_disposition_writer",
            "_primary_unknown_reservation",
            "_primary_reservation_originals",
            "_protection_store_operation",
            "_NATIVE_OPERATING_RECOVERY_CANONICAL",
            "_DECLARE_NATIVE_OPERATING_RECOVERY",
        }:
            closure = operation.__closure__
            if closure is None:
                raise InvalidCommit("PAPER_SYSTEM_DEFINING_CLOSED_CONTEXT_REQUIRED")
            code = (code, closure, tuple(cell.cell_contents for cell in closure))
        economic.append((name, operation, code, operation.__globals__, method))
    lock = RLock()
    completed: WeakKeyDictionary[
        object, tuple[ReferenceType[_ConstructorOrigin], ReferenceType[NativePaperBackend] | None]
    ] = WeakKeyDictionary()
    active: dict[object, tuple[object, int, bool]] = {}
    constructing: set[object] = set()

    def require_instance(source: object, *, current: bool = True) -> _ConstructorOrigin:
        if type(source) is not kind or source not in completed:
            raise InvalidCommit("native PAPER completed original source instance required")
        origin = completed[source][0]()
        if origin is None or type(origin) is not _ConstructorOrigin:
            raise InvalidCommit("native PAPER original constructor witness required")
        if current and (
            not is_(getattr(source, "_native_ctor_origin", None), origin)
            or getattr(source, "owner", None) is not origin.owner
            or getattr(source, "financial", None) is not origin.financial
            or getattr(origin.owner, "clock", None) is not origin.clock
        ):
            raise InvalidCommit("native PAPER original constructor owner changed")
        return origin

    def construct(source: object, *args: object, **kwargs: object) -> None:
        issuer.canonical()
        if type(source) is not kind:
            raise InvalidCommit("native PAPER exact original constructor owner required")
        with lock:
            if source in completed or source in constructing:
                raise InvalidCommit("native PAPER source constructor cannot be replayed")
            constructing.add(source)
        try:
            constructor(source, *args, **kwargs)
            issuer.canonical()
            origin = _ConstructorOrigin(
                getattr(source, "owner", None),
                getattr(source, "financial", None),
                getattr(getattr(source, "owner", None), "clock", None),
            )
            setattr(source, "_native_ctor_origin", origin)  # noqa: B010 -- Actual closed constructor witness; no public registration.
            with lock:
                completed[source] = (ref(origin), None)
        finally:
            with lock:
                constructing.discard(source)

    def bind(source: object) -> NativePaperBackend:
        issuer.canonical()
        with lock:
            require_instance(source)
            if source in active:
                raise InvalidCommit("native PAPER source binding already active")
            active[source] = (object(), get_ident(), False)
        try:
            result = binding(source)
            if type(result) is not NativePaperBackend:
                raise InvalidCommit("native PAPER original binding result required")
            authenticate(source, result, _OriginCheck.CURRENT)
        finally:
            with lock:
                active.pop(source, None)
        return result

    def issue(source: object) -> NativePaperBackend:
        issuer.canonical()
        with lock:
            require_instance(source)
            ticket = active.get(source)
            if ticket is None or ticket[1] != get_ident() or ticket[2]:
                raise InvalidCommit("native PAPER original binding invocation required")
            return NativePaperBackend(source, issuer=issuer, ticket=ticket[0])

    def materialize(
        source: object, ticket: object, backend: NativePaperBackend
    ) -> tuple[tuple[MethodType, ...], _ConstructorOrigin]:
        issuer.canonical()
        with lock:
            origin = require_instance(source)
            actual = active.get(source)
            if actual is None or actual[0] is not ticket or actual[1] != get_ident() or actual[2]:
                raise InvalidCommit("native PAPER one-use original binding ticket required")
            origin_ref, previous = completed[source]
            if previous is not None:
                raise InvalidCommit("native PAPER original backend already issued")
            methods = tuple(getattr(source, operation.__name__, None) for operation in originals)
            if any(
                not native_method_matches(method, source, original)
                for method, original in zip(methods, originals, strict=True)
            ):
                raise InvalidCommit("native PAPER original fixed source callbacks required")
            active[source] = (ticket, actual[1], True)
            completed[source] = (origin_ref, ref(backend))
            return tuple(method for method in methods if isinstance(method, MethodType)), origin

    def authenticate(source: object, backend: NativePaperBackend, mode: _OriginCheck) -> None:
        if type(mode) is not _OriginCheck:
            raise InvalidCommit("native PAPER exact origin verification purpose required")
        current = mode is _OriginCheck.CURRENT
        issuer.canonical(current=current)
        with lock:
            origin = require_instance(source, current=current)
            registered = completed[source][1]
            if (
                type(backend) is not NativePaperBackend
                or registered is None
                or registered() is not backend
                or backend._issuer is not issuer  # noqa: SLF001 -- Closed actual issuer registry, never a callback-shaped capsule.
                or backend._source is not source  # noqa: SLF001 -- Same actual completed source.
                or backend._origin is not origin  # noqa: SLF001 -- Same original completed constructor, independent of current observer.
                or (current and getattr(source, "_native_backend", None) is not backend)
            ):
                raise InvalidCommit("native PAPER actual original backend issuance required")

    issuer = _NativePaperIssuer(
        kind,
        constructor,
        binding,
        originals,
        construct,
        bind,
        issue,
        materialize,
        authenticate,
        tuple(economic),
    )
    # Explicit trusted declaration installs only the two ownership wrappers;
    # original constructor/binding algorithms above remain unchanged and captured.
    update_wrapper(construct, constructor)
    update_wrapper(bind, binding)
    setattr(kind, "__init__", construct)  # noqa: B010 -- Closed trusted declaration wraps original constructor.
    setattr(kind, "native_binding", bind)  # noqa: B010 -- Closed trusted declaration wraps original binding.
    return issuer


# Defining code references only: actual native owner/origin checks remain mandatory.
# Consumers verify these class slots BEFORE lookup/binding and never adopt a
# replacement made before their own import. No callback registration or authority.
_NATIVE_PAPER_READ_CLASS = NativePaperRiskRepository
_NATIVE_PAPER_ECONOMIC_ACCOUNTED: WeakKeyDictionary[NativePaperRiskRepository, WeakSet[object]] = (
    WeakKeyDictionary()
)
_ECONOMIC_BACKEND_LAYOUTS = tuple(
    (
        kind,
        kind.__mro__,
        tuple(vars(kind).items()),
        tuple(
            (method, method.__code__, method.__globals__)
            for method in vars(kind).values()
            if type(method) is FunctionType
        ),
    )
    for kind in (NativePaperBackend, _NativePaperIssuer)
)


def _economic_backend_originals() -> None:
    for current, captured in zip(
        (NativePaperBackend, _NativePaperIssuer), _ECONOMIC_BACKEND_LAYOUTS, strict=True
    ):
        kind, mro, namespace, methods = captured
        actual, expected = vars(kind), dict(namespace)
        if (
            current is not kind
            or kind.__mro__ != mro
            or any(actual.get(name) is not value for name, value in namespace)
            or any(
                name not in expected
                and not (
                    name == "__slotnames__"
                    and type(value) is list
                    and all(type(item) is str for item in value)
                    and tuple(value) == tuple(expected["__slots__"])
                )
                for name, value in actual.items()
            )
            or any(
                method.__code__ is not code or method.__globals__ is not globals_
                for method, code, globals_ in methods
            )
        ):
            raise InvalidCommit("native PAPER original economic backend definition required")


def _native_paper_economic_access(paper: object) -> tuple[object | None, dict[str, FunctionType]]:
    """Closed original Store access for the keyless adapter, with no Sys import."""
    # Generic legacy PaperStore implementations need not load the concrete
    # native Store module. Absence here grants no native financial capability.
    if sys.modules.get("trader.store.repos.paper") is None:
        return None, {}
    _economic_backend_originals()
    issuer = _native_paper_issuer()
    if type(paper) is not issuer.kind:
        return None, {}
    namespace = object.__getattribute__(paper, "__dict__")
    if namespace.get("_native_flat_ports") is None:
        return None, {}
    backend = namespace.get("_native_backend")
    if type(backend) is not NativePaperBackend:
        raise InvalidCommit("native PAPER economic actual backend required")
    NativePaperBackend.check_metadata(backend)
    accessor = next(
        method
        for name, method, _code, _globals, _bound in issuer.economic
        if name == "_native_economic_source_for"
    )
    result = accessor(paper)
    if (
        type(result) is not tuple
        or len(result) != len(("source", "methods"))
        or type(result[1]) is not dict
    ):
        raise InvalidCommit("native PAPER economic concrete source result required")
    if any(
        type(name) is not str or type(method) is not FunctionType
        for name, method in result[1].items()
    ):
        raise InvalidCommit("native PAPER economic original source methods required")
    return result


_NATIVE_PAPER_ECONOMIC_ACCESS = (
    _native_paper_economic_access,
    _native_paper_economic_access.__code__,
    _native_paper_economic_access.__globals__,
)
# The values are pure immutable machine DATA, with no owner/Task back-reference.
# Only actual restore/READ/FULL installation sites above write this witness.
_NATIVE_PAPER_MACHINE_INSTALLATIONS: WeakKeyDictionary[
    NativePaperRiskRepository,
    tuple[
        NativePaperMachineSnapshot,
        str,
        str,
        tuple[tuple[DispatchKey, str], ...],
        tuple[tuple[DispatchKey, str], ...],
        tuple[tuple[DispatchKey, str], ...],
    ],
] = WeakKeyDictionary()
_NATIVE_PAPER_READ_ORIGINALS = tuple(
    (name, operation, operation.__code__, operation.__globals__)
    for name in (
        "read",
        "capture_source_async",
        "_capture_root",
        "__init__",
        "_account_physical",
        "_account_economic_physical",
    )
    if type(operation := vars(NativePaperRiskRepository).get(name)) is FunctionType
)
if tuple(row[0] for row in _NATIVE_PAPER_READ_ORIGINALS) != (
    "read",
    "capture_source_async",
    "_capture_root",
    "__init__",
    "_account_physical",
    "_account_economic_physical",
):
    raise InvalidCommit("native PAPER original READ definitions required")


_JOURNAL_RECEIPT_CLASS = NativePaperJournalPhysicalCommit
_JOURNAL_RECEIPT_LAYOUT = tuple(vars(NativePaperJournalPhysicalCommit).items())
_JOURNAL_RECEIPT_INIT = NativePaperJournalPhysicalCommit.__init__
_JOURNAL_RECEIPT_INIT_CODE = _JOURNAL_RECEIPT_INIT.__code__
_JOURNAL_RECEIPT_INIT_GLOBALS = _JOURNAL_RECEIPT_INIT.__globals__


def _journal_receipt_originals() -> None:
    _journal_data_originals()
    if (
        NativePaperJournalPhysicalCommit is not _JOURNAL_RECEIPT_CLASS
        or vars(_JOURNAL_RECEIPT_CLASS).get("__init__") is not _JOURNAL_RECEIPT_INIT
        or _JOURNAL_RECEIPT_INIT.__code__ is not _JOURNAL_RECEIPT_INIT_CODE
        or _JOURNAL_RECEIPT_INIT.__globals__ is not _JOURNAL_RECEIPT_INIT_GLOBALS
    ):
        raise InvalidCommit("native PAPER original JOURNAL receipt definition required")
    actual = vars(_JOURNAL_RECEIPT_CLASS)
    expected = dict(_JOURNAL_RECEIPT_LAYOUT)
    if any(actual.get(name) is not value for name, value in expected.items()) or any(
        name not in expected
        and not (
            name == "__slotnames__"
            and type(value) is list
            and tuple(value) == tuple(_JOURNAL_RECEIPT_CLASS.__slots__)
        )
        for name, value in actual.items()
    ):
        raise InvalidCommit("native PAPER JOURNAL receipt layout changed")


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativePaperJournalIssuer:
    module: ModuleType
    actor: type[object]
    namespace: tuple[tuple[str, object], ...]
    operations: tuple[tuple[str, FunctionType, object, object], ...]

    def check(self) -> None:
        _journal_issuer_definition()
        if type(self) is not _NativePaperJournalIssuer:
            raise InvalidCommit("PAPER_JOURNAL_UNISSUED_CONCRETE_ISSUER")
        original = _JOURNAL_ISSUERS.get(self)
        if original is None:
            raise InvalidCommit("PAPER_JOURNAL_UNISSUED_CONCRETE_ISSUER")
        if any(
            left is not right
            for left, right in zip(
                (self.module, self.actor, self.namespace, self.operations),
                original,
                strict=True,
            )
        ):
            raise InvalidCommit("PAPER_JOURNAL_IMMUTABLE_ISSUER_CHANGED")
        namespace = vars(self.module)
        if (
            sys.modules.get("trader.sys.service.paper_order_records") is not self.module
            or namespace.get("_NATIVE_PAPER_JOURNAL_ISSUER") is not self
            or namespace.get("NativePaperOrderRecords") is not self.actor
        ):
            raise InvalidCommit("PAPER_JOURNAL_CANONICAL_DEFINING_ISSUER_REQUIRED")
        actual = vars(self.actor)
        expected = dict(self.namespace)
        if any(actual.get(name) is not value for name, value in expected.items()) or any(
            name not in expected for name in actual
        ):
            raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_ACTOR_DEFINITION_CHANGED")
        for name, operation, code, globals_ in self.operations:
            if (
                operation.__code__ is not code
                or operation.__globals__ is not globals_
                or namespace.get(name) is not operation
                or globals_ is not namespace
            ):
                raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_ISSUANCE_OPERATION_CHANGED")


_JOURNAL_ISSUERS: WeakKeyDictionary[
    _NativePaperJournalIssuer,
    tuple[
        ModuleType,
        type[object],
        tuple[tuple[str, object], ...],
        tuple[tuple[str, FunctionType, object, object], ...],
    ],
] = WeakKeyDictionary()
_JOURNAL_ISSUER_CLASS = _NativePaperJournalIssuer
_JOURNAL_ISSUER_LAYOUT = tuple(vars(_NativePaperJournalIssuer).items())
_JOURNAL_ISSUER_MRO = _NativePaperJournalIssuer.__mro__
_JOURNAL_ISSUER_INIT = _NativePaperJournalIssuer.__init__
_JOURNAL_ISSUER_INIT_CODE = _JOURNAL_ISSUER_INIT.__code__
_JOURNAL_ISSUER_INIT_GLOBALS = _JOURNAL_ISSUER_INIT.__globals__
_JOURNAL_ISSUER_CHECK = _NativePaperJournalIssuer.check
_JOURNAL_ISSUER_CHECK_CODE = _JOURNAL_ISSUER_CHECK.__code__


def _journal_issuer_definition() -> None:
    if (
        _NativePaperJournalIssuer is not _JOURNAL_ISSUER_CLASS
        or _JOURNAL_ISSUER_CLASS.__mro__ != _JOURNAL_ISSUER_MRO
        or _JOURNAL_ISSUER_INIT.__code__ is not _JOURNAL_ISSUER_INIT_CODE
        or _JOURNAL_ISSUER_INIT.__globals__ is not _JOURNAL_ISSUER_INIT_GLOBALS
        or any(name not in dict(_JOURNAL_ISSUER_LAYOUT) for name in vars(_JOURNAL_ISSUER_CLASS))
        or any(
            vars(_JOURNAL_ISSUER_CLASS).get(name) is not value
            for name, value in _JOURNAL_ISSUER_LAYOUT
        )
        or _JOURNAL_ISSUER_CHECK.__code__ is not _JOURNAL_ISSUER_CHECK_CODE
    ):
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_ISSUER_DEFINITION_REQUIRED")


def _complete_native_paper_journal_issuer() -> _NativePaperJournalIssuer:
    """Zero-argument nominal declaration at the concrete module's completion.

    There is no register(type, callbacks) or first-caller global latch. A second
    capsule cannot replace the defining module's original completed declaration.
    """
    _journal_issuer_definition()
    module = sys.modules.get("trader.sys.service.paper_order_records")
    if type(module) is not ModuleType:
        raise InvalidCommit("PAPER_JOURNAL_CONCRETE_MODULE_REQUIRED")
    namespace = vars(module)
    actor = namespace.get("NativePaperOrderRecords")
    if not isinstance(actor, type) or "_NATIVE_PAPER_JOURNAL_ISSUER" in namespace:
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_DECLARATION_REQUIRED")
    constructor = vars(actor).get("__init__")
    if type(constructor) is not FunctionType or constructor.__globals__ is not namespace:
        raise InvalidCommit("PAPER_JOURNAL_CONCRETE_CONSTRUCTOR_REQUIRED")
    operations: list[tuple[str, FunctionType, object, object]] = []
    for name in (
        "_journal_request",
        "_journal_capture_current",
        "_owned",
        "_holder_types",
        "_repository_originals",
        "_engine",
        "_task",
        "_corrected_sample",
        "_retiring_owned",
        "_cleanup_owned",
        "native_query_boot",
        "_snapshot",
        "_system_ledger_owner",
        "_setting_plan_methods",
        "_setting_source_method",
        "_system_runtime_metadata",
        "_system_runtime_storage",
        "_system_recovery_task",
        "_recover_system_created",
        "_system_stage",
        "_system_request",
        "_system_origin",
        "_system_capture_current",
        "_system_outcome_json",
        "_finish_system_capture",
    ):
        operation = namespace.get(name)
        if type(operation) is not FunctionType or operation.__globals__ is not namespace:
            raise InvalidCommit("PAPER_JOURNAL_CONCRETE_ISSUANCE_OPERATIONS_REQUIRED")
        operations.append((name, operation, operation.__code__, operation.__globals__))
    issuer = _NativePaperJournalIssuer(module, actor, tuple(vars(actor).items()), tuple(operations))
    _JOURNAL_ISSUERS[issuer] = (module, actor, issuer.namespace, issuer.operations)
    return issuer


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativePaperJournalInput:
    repository: NativePaperRiskRepository
    actor: ReferenceType[object]
    engine: ReferenceType[object]
    task: ReferenceType[asyncio.Task[object]]
    lease: object
    root: _Root
    machine: NativePaperMachineSnapshot
    record: DispatchRecord
    evidence: LocalEvidence
    deadline_ns: int | None


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativePaperObservedInput:
    repository: NativePaperRiskRepository
    actor: ReferenceType[object]
    engine: ReferenceType[object]
    task: ReferenceType[asyncio.Task[object]]
    lease: object
    root: _Root
    machine: NativePaperMachineSnapshot
    record: DispatchRecord
    evidence: OrderEvidence
    deadline_ns: int
    reception: object
    origin_json: str


_OBSERVED_INPUT_CLASS = _NativePaperObservedInput
_OBSERVED_INPUT_MRO = _NativePaperObservedInput.__mro__
_OBSERVED_INPUT_LAYOUT = tuple(vars(_NativePaperObservedInput).items())
_OBSERVED_INPUT_INIT = _NativePaperObservedInput.__init__
_OBSERVED_INPUT_CODE = _OBSERVED_INPUT_INIT.__code__
_OBSERVED_INPUT_GLOBALS = _OBSERVED_INPUT_INIT.__globals__
_OBSERVED_INPUTS: WeakKeyDictionary[_NativePaperObservedInput, tuple[object, ...]] = (
    WeakKeyDictionary()
)


def native_paper_observed_input_type() -> type[_NativePaperObservedInput]:
    if (
        _NativePaperObservedInput is not _OBSERVED_INPUT_CLASS
        or _OBSERVED_INPUT_CLASS.__mro__ != _OBSERVED_INPUT_MRO
        or any(
            vars(_OBSERVED_INPUT_CLASS).get(name) is not value
            for name, value in _OBSERVED_INPUT_LAYOUT
        )
        or any(name not in dict(_OBSERVED_INPUT_LAYOUT) for name in vars(_OBSERVED_INPUT_CLASS))
        or _OBSERVED_INPUT_INIT.__code__ is not _OBSERVED_INPUT_CODE
        or _OBSERVED_INPUT_INIT.__globals__ is not _OBSERVED_INPUT_GLOBALS
    ):
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_CAPTURE_TYPE_REQUIRED")
    return _OBSERVED_INPUT_CLASS


def _observed_source(repository: NativePaperRiskRepository) -> tuple[object, dict[str, Any]]:
    _journal_repository_definition(repository)
    backend = repository._store  # noqa: SLF001 -- Exact original repository metadata, no supplied backend.
    backend.check_metadata()
    original, code, namespace = _NATIVE_PAPER_ECONOMIC_ACCESS
    if (
        type(original) is not FunctionType
        or original.__code__ is not code
        or original.__globals__ is not namespace
        or namespace.get("_native_paper_economic_access") is not original
    ):
        raise InvalidCommit("PAPER_PRIMARY_DEFINING_SOURCE_ACCESS_REQUIRED")
    source, operations = original(backend._source)  # noqa: SLF001 -- Closed original Store/source join.
    if source is None:
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_ACCOUNT_SOURCE_REQUIRED")
    return source, operations


def _make_native_quote_consumer_gateway() -> FunctionType:
    """Retain the existing Native->Store->issued Source supplier before lower imports."""
    original = _observed_source
    role = (
        original.__code__,
        original.__globals__,
        original.__closure__,
        tuple(cell.cell_contents for cell in original.__closure__ or ()),
        original.__defaults__,
        original.__kwdefaults__,
    )
    namespace = original.__globals__
    raw_type, function_kind, paired, every, size = type, FunctionType, zip, all, len
    repository_kind, error = NativePaperRiskRepository, InvalidCommit

    def operation(repository: NativeRiskRepository, owner: object, name: str) -> FunctionType:
        if (
            namespace.get("_observed_source") is not original
            or original.__code__ is not role[0]
            or original.__globals__ is not role[1]
            or original.__closure__ is not role[2]
            or size(original.__closure__ or ()) != size(role[3])
            or not every(
                cell.cell_contents is value
                for cell, value in paired(original.__closure__ or (), role[3], strict=True)
            )
            or original.__defaults__ is not role[4]
            or original.__kwdefaults__ is not role[5]
        ):
            raise error("PAPER_QUOTE_ORIGINAL_SOURCE_ACCESS_REQUIRED")
        if raw_type(repository) is not repository_kind:
            raise error("PAPER_QUOTE_ORIGINAL_REPOSITORY_REQUIRED")
        source, methods = original(repository)
        selected = methods.get("require_native_quote_consumer")
        if raw_type(selected) is not function_kind:
            raise error("PAPER_QUOTE_ORIGINAL_SOURCE_OPERATION_REQUIRED")
        result: object = selected(source, repository, owner, name)
        if raw_type(result) is not function_kind or result.__class__ is not function_kind:
            raise error("PAPER_QUOTE_ORIGINAL_CALLBACK_REQUIRED")
        return result

    candidate: object = operation
    if type(candidate) is not FunctionType:
        raise InvalidCommit("PAPER_QUOTE_ORIGINAL_SOURCE_OPERATION_REQUIRED")
    return candidate


_native_quote_consumer_operation = _make_native_quote_consumer_gateway()
del _make_native_quote_consumer_gateway


def _native_quote_segment_definition() -> tuple[FunctionType, FunctionType]:
    """Only defining import DATA from the existing Domain completion."""
    raw_type, function_kind, size, paired, every = type, FunctionType, len, zip, all
    tuple_kind = tuple
    error = ValueError
    if raw_type(native_quote_segments) is not ModuleType:
        raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    namespace = vars(native_quote_segments)
    original = namespace.get("_native_segment_operations")
    declaration = namespace.get("_NATIVE_SEGMENT_SUPPLIER")
    if (
        raw_type(original) is not function_kind
        or original.__class__ is not function_kind
        or raw_type(declaration) is not tuple_kind
        or declaration.__class__ is not tuple_kind
        or size(declaration)
        != size(("function", "code", "scope", "cells", "values", "defaults", "keywords"))
    ):
        raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    held_original: FunctionType = original
    if (
        declaration[0] is not original
        or original.__code__ is not declaration[1]
        or original.__globals__ is not namespace
        or original.__globals__ is not declaration[2]
        or original.__closure__ is not declaration[3]
        or original.__defaults__ is not declaration[5]
        or original.__kwdefaults__ is not declaration[6]
        or size(original.__closure__ or ()) != size(declaration[4])
        or not every(
            cell.cell_contents is value
            for cell, value in paired(original.__closure__ or (), declaration[4], strict=True)
        )
    ):
        raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    produced = original()
    if raw_type(produced) is not tuple_kind or size(produced) != size(("guard", "model")):
        raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    guard = produced[0]
    if (
        raw_type(guard) is not function_kind
        or guard.__class__ is not function_kind
        or guard.__globals__ is not namespace
    ):
        raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    held_guard: FunctionType = guard
    if namespace.get(guard.__name__) is not guard:
        raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    return held_original, held_guard


def _make_native_quote_segment_guard(
    capture: Callable[[], tuple[FunctionType, FunctionType]] = _native_quote_segment_definition,
) -> FunctionType:
    """Earlier Native custody of the EXISTING Domain guard; DATA confinement only."""
    original, guard = capture()
    namespace, guard_name = original.__globals__, guard.__name__
    declaration = namespace["_NATIVE_SEGMENT_SUPPLIER"]
    raw_type, function_kind, size, paired, every = type, FunctionType, len, zip, all
    error = ValueError
    roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
            tuple((fn.__kwdefaults__ or {}).items()),
        )
        for fn in (original, guard)
    )

    def segment_guard() -> FunctionType:
        if (
            namespace.get("_native_segment_operations") is not original
            or namespace.get(guard_name) is not guard
            or namespace.get("_NATIVE_SEGMENT_SUPPLIER") is not declaration
        ):
            raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        for fn, code, home, cells, values, defaults, keywords, contents in roles:
            if (
                raw_type(fn) is not function_kind
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or size(fn.__closure__ or ()) != size(values)
                or not every(
                    cell.cell_contents is value
                    for cell, value in paired(fn.__closure__ or (), values, strict=True)
                )
                or size(fn.__kwdefaults__ or {}) != size(contents)
                or not every((fn.__kwdefaults__ or {}).get(key) is value for key, value in contents)
            ):
                raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        selected, _model = original()
        if (
            selected is not guard
            or raw_type(guard) is not function_kind
            or guard.__class__ is not function_kind
        ):
            raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        return guard

    candidate: object = segment_guard
    if raw_type(candidate) is not function_kind or candidate.__class__ is not function_kind:
        raise error("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
    return candidate


_native_quote_segment_guard = _make_native_quote_segment_guard()
del _make_native_quote_segment_guard, _native_quote_segment_definition


class NativeQuoteUnavailableError(RuntimeError):
    """An original native public quote dependency is unavailable or changed."""


class NativeQuoteInputs(Protocol):
    """Only public quote DATA and borrowed-read retirement; never entry permission."""

    _source: object
    _hub: object
    _repository: NativeRiskRepository
    _clock: Clock
    _cache: dict[str, HubQuoteStatistics24hRead]
    _tickets: dict[str, int]
    _refresh_sequence: int
    _closed: bool

    def __init__(
        self,
        source: object,
        hub: object | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> None: ...
    async def refresh(self, key: InstrumentKey) -> None: ...
    def quote(self, key: InstrumentKey) -> MarketQuote | None: ...
    def revoke(self) -> None: ...
    async def quiesce(self) -> None: ...


class _NativeQuoteConstructor(Protocol):
    def __call__(
        self,
        source: object,
        hub: object | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> NativeQuoteInputs: ...


def _native_quote_defined_function(candidate: object) -> FunctionType:
    """Type-check only the defining completion's newly created Python functions."""
    if type(candidate) is not FunctionType:
        raise NativeQuoteUnavailableError("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
    return candidate


def _native_quote_sources(
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    gateway = _native_quote_consumer_operation
    function_kind, error = FunctionType, NativeQuoteUnavailableError

    def originals(repository: NativeRiskRepository, owner: object, name: str) -> FunctionType:
        selected = gateway(repository, owner, name)
        if type(selected) is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        return selected

    return defined(originals)


def _native_quote_initializer(
    originals: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    def initialize(
        self: NativeQuoteInputs,
        source: object,
        hub: object | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> None:
        originals(repository, (source, hub, repository, clock), "quote")
        if hub is None:
            hub = object.__getattribute__(source, "__dict__").get("_hub")
        self._source, self._hub, self._repository, self._clock = source, hub, repository, clock
        self._cache = {}
        self._tickets = {}
        self._refresh_sequence = 0
        self._closed = False

    return defined(initialize)


def _native_quote_refresher(
    current: FunctionType,
    originals: FunctionType,
    pending: dict[asyncio.Future[None], tuple[object, asyncio.Task[object]]],
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
    segment_supplier: FunctionType = _native_quote_segment_guard,
) -> FunctionType:
    raw_type, every, paired = type, all, zip
    key_kind = InstrumentKey
    native_usdm = ContractVenue.USD_M
    error, loop, active_task = (
        NativeQuoteUnavailableError,
        asyncio.get_running_loop,
        asyncio.current_task,
    )

    async def refresh(self: NativeQuoteInputs, key: InstrumentKey) -> None:
        if current(self, allow_closed=False) is None:
            raise error("NATIVE_QUOTES_NATIVE_SOURCE_UNAVAILABLE")
        if raw_type(key) is not key_kind:
            raise error("NATIVE_QUOTES_INSTRUMENT_REQUIRED")
        require_binance_segment = segment_supplier()
        require_binance_segment(key.segment)
        if key.segment is not native_usdm:
            return
        name = key.symbol
        tickets, cache = self._tickets, self._cache
        self._refresh_sequence += 1
        ticket = self._refresh_sequence
        tickets[name] = ticket
        cache.pop(name, None)
        completed = loop().create_future()
        task = active_task()
        if task is None:
            raise error("NATIVE_QUOTES_ACTUAL_ASYNC_TASK_REQUIRED")
        pending[completed] = (self, task)
        check = current
        expected = (
            check.__code__,
            check.__globals__,
            check.__closure__,
            tuple(cell.cell_contents for cell in check.__closure__ or ()),
            check.__defaults__,
            check.__kwdefaults__,
        )
        try:
            repository = self._repository
            selected = originals(repository, self, "refresh")
            reading = await selected(repository, self, key)
            if (
                check.__code__ is not expected[0]
                or check.__globals__ is not expected[1]
                or check.__closure__ is not expected[2]
                or not every(
                    cell.cell_contents is value
                    for cell, value in paired(check.__closure__ or (), expected[3], strict=True)
                )
                or check.__defaults__ is not expected[4]
                or check.__kwdefaults__ is not expected[5]
            ):
                raise error("NATIVE_QUOTES_ORIGINAL_CHECK_REQUIRED")
            if check(self, allow_closed=False) is None:
                raise error("NATIVE_QUOTES_NATIVE_SOURCE_UNAVAILABLE")
            if (
                self._tickets is not tickets
                or self._cache is not cache
                or tickets.get(name) != ticket
            ):
                raise error("NATIVE_QUOTES_REFRESH_SUPERSEDED")
            statistics = reading.observation.statistics
            if statistics.symbol != name or statistics.venue is not key.segment:
                raise error("NATIVE_QUOTES_INSTRUMENT_CHANGED")
            cache[name] = reading
        finally:
            pending.pop(completed, None)
            if tickets.get(name) == ticket:
                tickets.pop(name, None)
            if not completed.done():
                completed.set_result(None)

    return defined(refresh)


def _native_quote_reader(
    current: FunctionType,
    originals: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    def quote(self: NativeQuoteInputs, key: InstrumentKey) -> MarketQuote | None:
        current(self, allow_closed=False)
        repository = self._repository
        selected = originals(repository, self, "quote")
        result: MarketQuote | None = selected(repository, self, key)
        return result

    return defined(quote)


def _native_quote_scope_joiner(
    pending: dict[asyncio.Future[None], tuple[object, asyncio.Task[object]]],
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    shield, gather, tuple_of = asyncio.shield, asyncio.gather, tuple
    cancelled, error = asyncio.CancelledError, NativeQuoteUnavailableError
    active_task = asyncio.current_task

    async def join(owner: object) -> None:
        # These markers are created ONLY by original refresh, paired with its
        # actual caller Task. A caller Task may await close after its read;
        # waiting for that whole Task would introduce a close cycle.
        cohort = tuple_of(
            (marker, task) for marker, (actual, task) in pending.items() if actual is owner
        )
        if not cohort:
            return
        observer = active_task()
        if any(task is observer for _marker, task in cohort):
            raise error("NATIVE_QUOTES_ACTIVE_SCOPE_CANNOT_JOIN_ITSELF")
        scopes = tuple_of(marker for marker, _task in cohort)
        joined = gather(*scopes)
        try:
            await shield(joined)
        except BaseException:
            # Observer cancellation never cancels the genuine physical scopes.
            # Retain the first error/cancel while repeated cancels drain them.
            while not joined.done():
                try:
                    await shield(joined)
                except cancelled:
                    continue
            raise
        if any(marker in pending for marker in scopes):
            raise error("NATIVE_QUOTES_BORROW_SCOPE_NOT_REAPED")

    return defined(join)


def _native_quote_retirement(
    current: FunctionType,
    kind: type[NativeQuoteInputs],
    pending: dict[asyncio.Future[None], tuple[object, asyncio.Task[object]]],
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
    joining: Callable[..., FunctionType] = _native_quote_scope_joiner,
) -> tuple[FunctionType, FunctionType]:
    raw_type, raw_vars, error = type, vars, NativeQuoteUnavailableError
    closed_slot, cache_slot = (raw_vars(kind)[name] for name in ("_closed", "_cache"))
    current_code, current_home = current.__code__, current.__globals__
    join = joining(pending)

    def close(owner: NativeQuoteInputs) -> None:
        if raw_type(owner) is not kind:
            raise error("NATIVE_QUOTES_ORIGINAL_OWNER_REQUIRED")
        # Original native descriptors, never a donated instance mapping/callback.
        closed = True
        closed_slot.__set__(owner, closed)
        cache_slot.__set__(owner, {})

    def check(owner: NativeQuoteInputs) -> None:
        if current.__code__ is not current_code or current.__globals__ is not current_home:
            raise error("NATIVE_QUOTES_ORIGINAL_CHECK_REQUIRED")
        current(owner, allow_closed=True)

    def revoke(owner: NativeQuoteInputs) -> None:
        close(owner)
        check(owner)

    async def quiesce(owner: NativeQuoteInputs) -> None:
        try:
            close(owner)
            check(owner)
        except BaseException as primary:
            try:
                await join(owner)
            except BaseException as cleanup:
                raise primary from cleanup
            raise
        await join(owner)
        check(owner)

    return defined(revoke), defined(quiesce)


def _native_quote_selector(
    current: FunctionType,
    current_role: tuple[
        CodeType,
        dict[str, object],
        tuple[CellType, ...] | None,
        tuple[object, ...],
        tuple[object, ...] | None,
        dict[str, object] | None,
    ],
    kind: type[NativeQuoteInputs],
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    raw_type, raw_vars, every, paired, function_kind = type, vars, all, zip, FunctionType
    error = NativeQuoteUnavailableError
    gateway = _native_quote_consumer_operation
    gateway_role = (
        gateway.__code__,
        gateway.__globals__,
        gateway.__closure__,
        tuple(cell.cell_contents for cell in gateway.__closure__ or ()),
        gateway.__defaults__,
        gateway.__kwdefaults__,
    )

    def operation(
        repository: NativeRiskRepository | None, self: NativeQuoteInputs, name: str
    ) -> FunctionType:
        if raw_type(name) is not str:
            raise error("NATIVE_QUOTES_UNKNOWN_OPERATION")
        if (
            current.__code__ is not current_role[0]
            or current.__globals__ is not current_role[1]
            or current.__closure__ is not current_role[2]
            or not every(
                cell.cell_contents is value
                for cell, value in paired(current.__closure__ or (), current_role[3], strict=True)
            )
            or current.__defaults__ is not current_role[4]
            or current.__kwdefaults__ is not current_role[5]
        ):
            raise error("NATIVE_QUOTES_ORIGINAL_CHECK_REQUIRED")
        if name not in ("revoke", "quiesce"):
            if repository is None:
                raise error("NATIVE_QUOTES_ORIGINAL_REPOSITORY_REQUIRED")
            if (
                gateway.__code__ is not gateway_role[0]
                or gateway.__globals__ is not gateway_role[1]
                or gateway.__closure__ is not gateway_role[2]
                or not every(
                    cell.cell_contents is value
                    for cell, value in paired(
                        gateway.__closure__ or (), gateway_role[3], strict=True
                    )
                )
                or gateway.__defaults__ is not gateway_role[4]
                or gateway.__kwdefaults__ is not gateway_role[5]
            ):
                raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
            gateway(repository, self, name)
            current(self, allow_closed=False)
        if name not in ("refresh", "quote", "revoke", "quiesce"):
            raise error("NATIVE_QUOTES_UNKNOWN_OPERATION")
        selected: object = raw_vars(kind)[name]
        if raw_type(selected) is not function_kind or selected.__class__ is not function_kind:
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        return selected

    return defined(operation)


def _native_quote_constructor(
    kind: type[NativeQuoteInputs],
    originals: FunctionType,
    defined: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> FunctionType:
    raw_vars, every, paired, size = vars, all, zip, len
    error, function_kind = NativeQuoteUnavailableError, FunctionType
    methods = tuple(
        raw_vars(kind)[name] for name in ("__init__", "refresh", "quote", "revoke", "quiesce")
    )
    functions = (
        originals,
        *methods,
        *(
            cell.cell_contents
            for method in methods
            for cell in method.__closure__ or ()
            if type(cell.cell_contents) is function_kind
        ),
    )
    layout, mro = tuple(raw_vars(kind).items()), kind.__mro__
    roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in functions
    )

    def construct(
        source: object,
        hub: object | None,
        repository: NativeRiskRepository,
        clock: Clock,
    ) -> NativeQuoteInputs:
        originals(repository, (source, hub, repository, clock), "quote")
        if (
            kind.__mro__ != mro
            or size(raw_vars(kind)) != size(layout)
            or not every(raw_vars(kind).get(name) is value for name, value in layout)
            or not every(
                fn.__code__ is code
                and fn.__globals__ is home
                and fn.__closure__ is cells
                and size(fn.__closure__ or ()) == size(values)
                and every(
                    cell.cell_contents is value
                    for cell, value in paired(fn.__closure__ or (), values, strict=True)
                )
                and fn.__defaults__ is defaults
                and fn.__kwdefaults__ is keywords
                for fn, code, home, cells, values, defaults, keywords in roles
            )
        ):
            raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        originals(repository, (source, hub, repository, clock), "quote")
        return kind(source, hub, repository, clock)

    return defined(construct)


def _native_quote_exports(
    kind: type[NativeQuoteInputs],
    current: FunctionType,
    current_role: tuple[object, ...],
    originals: FunctionType,
    constructing: Callable[..., FunctionType] = _native_quote_constructor,
    selecting: Callable[..., FunctionType] = _native_quote_selector,
) -> tuple[FunctionType, FunctionType]:
    """Complete the two fixed exports; builders are not live runtime dispatchers."""
    select = selecting(current, current_role, kind)
    return constructing(kind, originals), select


def _complete_native_market_quotes(
    capture: Callable[[], FunctionType] = _native_quote_sources,
    initializing: Callable[[FunctionType], FunctionType] = _native_quote_initializer,
    refreshing: Callable[..., FunctionType] = _native_quote_refresher,
    quoting: Callable[..., FunctionType] = _native_quote_reader,
    retiring: Callable[..., tuple[FunctionType, FunctionType]] = _native_quote_retirement,
    exporting: Callable[..., tuple[FunctionType, FunctionType]] = _native_quote_exports,
    defining: Callable[[object], FunctionType] = _native_quote_defined_function,
) -> tuple[
    type[NativeQuoteInputs],
    _NativeQuoteConstructor,
    Callable[[NativeRiskRepository | None, NativeQuoteInputs, str], FunctionType],
]:
    raw_type, raw_vars, every, paired, size = type, vars, all, zip, len
    error = NativeQuoteUnavailableError
    originals = capture()
    initialize = initializing(originals)
    pending: dict[asyncio.Future[None], tuple[object, asyncio.Task[object]]] = {}

    class NativeMarketQuotes:
        """Actual Hub snapshot DATA, in the instrument's original quote currency.

        closeTime is the exchange rolling-window end. The reported price does
        not assert that a trade occurred at closeTime. Receipt ages retain the
        actual Hub monotonic observations and the owned corrected UTC bracket.
        """

        __slotnames__: ClassVar[list[str]]
        _source: object
        _hub: object
        _repository: NativeRiskRepository
        _clock: Clock
        _cache: dict[str, HubQuoteStatistics24hRead]
        _tickets: dict[str, int]
        _refresh_sequence: int
        _closed: bool

        __slots__ = (
            "_cache",
            "_clock",
            "_closed",
            "_hub",
            "_refresh_sequence",
            "_repository",
            "_source",
            "_tickets",
        )

        def __init__(
            self,
            source: object,
            hub: object | None,
            repository: NativeRiskRepository,
            clock: Clock,
        ) -> None:
            initialize(self, source, hub, repository, clock)

        async def refresh(self, key: InstrumentKey) -> None:
            current(self, allow_closed=False)
            await refresh(self, key)

        def quote(self, key: InstrumentKey) -> MarketQuote | None:
            current(self, allow_closed=False)
            result: MarketQuote | None = quote(self, key)
            return result

        def revoke(self) -> None:
            revoke(self)

        async def quiesce(self) -> None:
            await quiesce(self)

    kind = NativeMarketQuotes
    originals_role = (
        originals,
        originals.__code__,
        originals.__globals__,
        originals.__closure__,
        tuple(cell.cell_contents for cell in originals.__closure__ or ()),
        originals.__defaults__,
        originals.__kwdefaults__,
    )

    def current(self: NativeQuoteInputs, *, allow_closed: bool = False) -> object:
        # No self fields or Source getters precede the original metadata fence.
        for fn, code, home, cells, values, defaults, keywords in (
            local_roles if allow_closed else roles
        ):
            if (
                fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or size(fn.__closure__ or ()) != size(values)
                or not every(
                    cell.cell_contents is value
                    for cell, value in paired(fn.__closure__ or (), values, strict=True)
                )
            ):
                raise error("NATIVE_QUOTES_ORIGINAL_CALLBACK_REQUIRED")
        if (
            raw_type(self) is not kind
            or kind.__mro__ != mro
            or size(raw_vars(kind)) != size(layout)
            or not every(raw_vars(kind).get(name) is value for name, value in layout)
        ):
            raise error("NATIVE_QUOTES_ORIGINAL_OWNER_REQUIRED")
        if allow_closed:
            return None  # Retirement only joins original local borrows; no Source admission/read.
        selected = originals(self._repository, self, "quote")
        if self._closed:
            raise error("NATIVE_QUOTES_OWNER_CLOSED")
        return selected

    current_function = defining(current)
    refresh = refreshing(current_function, originals, pending)
    quote = quoting(current_function, originals)
    revoke, quiesce = retiring(current_function, kind, pending)
    kind.__slotnames__ = list(kind.__slots__)
    layout, mro = tuple(raw_vars(kind).items()), kind.__mro__
    functions = (
        initialize,
        refresh,
        quote,
        revoke,
        quiesce,
        *(raw_vars(kind)[name] for name in ("__init__", "refresh", "quote", "revoke", "quiesce")),
    )
    local_roles = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in functions
    )
    roles = (originals_role, *local_roles)
    current_role = (
        current.__code__,
        current.__globals__,
        current.__closure__,
        tuple(cell.cell_contents for cell in current.__closure__ or ()),
        current.__defaults__,
        current.__kwdefaults__,
    )

    construct, operation = exporting(kind, current_function, current_role, originals)
    return kind, construct, operation


NativeMarketQuotes, _native_market_quotes, _native_market_quote_operation = (
    _complete_native_market_quotes()
)
del (
    _complete_native_market_quotes,
    _native_quote_sources,
    _native_quote_initializer,
    _native_quote_refresher,
    _native_quote_reader,
    _native_quote_retirement,
    _native_quote_scope_joiner,
    _native_quote_selector,
    _native_quote_constructor,
    _native_quote_defined_function,
    _native_quote_exports,
)


def _native_quote_class_functions() -> tuple[FunctionType, ...]:
    """Finite defining metadata of this NEW Native cache, never an issuance registry."""
    retained = [fn for fn in vars(NativeMarketQuotes).values() if type(fn) is FunctionType]
    for fn in retained:
        for cell in fn.__closure__ or ():
            child = cell.cell_contents
            if type(child) is FunctionType and all(child is not old for old in retained):
                retained.append(child)
    return tuple(retained)


def _check_native_paper_observed(
    captured: object, *, caller: bool, current: bool = True
) -> _NativePaperObservedInput:
    kind = native_paper_observed_input_type()
    if type(captured) is not kind:
        raise InvalidCommit("PAPER_PRIMARY_UNISSUED_OBSERVED_CAPTURE")
    witness = _OBSERVED_INPUTS.get(captured)
    if witness is None:
        raise InvalidCommit("PAPER_PRIMARY_UNISSUED_OR_RETIRED_CAPTURE")
    fields = tuple(getattr(captured, name) for name in kind.__annotations__)
    if any(left is not right for left, right in zip(fields, witness, strict=True)):
        raise InvalidCommit("PAPER_PRIMARY_CAPTURE_IMMUTABLE_MEMBERS_CHANGED")
    source, operations = _observed_source(captured.repository)
    operations["check_primary_observed_capture"](
        source, captured.repository, captured.reception, fields, caller=caller, current=current
    )
    return captured


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativePaperQueryInput:
    repository: NativePaperRiskRepository
    actor: ReferenceType[object]
    engine: ReferenceType[object]
    task: ReferenceType[asyncio.Task[object]]
    lease: object
    root: _Root
    machine: NativePaperMachineSnapshot
    record: DispatchRecord
    evidence: OrderEvidence
    deadline_ns: int
    served: PaperSaved
    source_before: NativePaperSourceV2
    origin_json: str


vars(copyreg)["_slotnames"](_NativePaperQueryInput)

_QUERY_INPUT_CLASS = _NativePaperQueryInput
_QUERY_INPUT_MRO = _NativePaperQueryInput.__mro__
_QUERY_INPUT_LAYOUT = tuple(vars(_NativePaperQueryInput).items())
_QUERY_INPUT_INIT = _NativePaperQueryInput.__init__
_QUERY_INPUT_CODE = _QUERY_INPUT_INIT.__code__
_QUERY_INPUT_GLOBALS = _QUERY_INPUT_INIT.__globals__
_QUERY_INPUTS: WeakKeyDictionary[_NativePaperQueryInput, tuple[object, ...]] = WeakKeyDictionary()


def native_paper_query_input_type() -> type[_NativePaperQueryInput]:
    if (
        _NativePaperQueryInput is not _QUERY_INPUT_CLASS
        or _QUERY_INPUT_CLASS.__mro__ != _QUERY_INPUT_MRO
        or any(
            vars(_QUERY_INPUT_CLASS).get(name) is not value for name, value in _QUERY_INPUT_LAYOUT
        )
        or any(name not in dict(_QUERY_INPUT_LAYOUT) for name in vars(_QUERY_INPUT_CLASS))
        or _QUERY_INPUT_INIT.__code__ is not _QUERY_INPUT_CODE
        or _QUERY_INPUT_INIT.__globals__ is not _QUERY_INPUT_GLOBALS
    ):
        raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_CAPTURE_TYPE_REQUIRED")
    return _QUERY_INPUT_CLASS


def _check_native_paper_query(
    captured: object, *, caller: bool, current: bool = True
) -> _NativePaperQueryInput:
    kind = native_paper_query_input_type()
    if type(captured) is not kind:
        raise InvalidCommit("PAPER_PRIMARY_UNISSUED_OBSERVED_CAPTURE")
    witness = _QUERY_INPUTS.get(captured)
    if witness is None:
        raise InvalidCommit("PAPER_PRIMARY_UNISSUED_OR_RETIRED_CAPTURE")
    fields = tuple(getattr(captured, name) for name in kind.__annotations__)
    if any(left is not right for left, right in zip(fields, witness, strict=True)):
        raise InvalidCommit("PAPER_PRIMARY_CAPTURE_IMMUTABLE_MEMBERS_CHANGED")
    source, operations = _observed_source(captured.repository)
    operations["check_primary_query_capture"](
        source, captured.repository, captured.lease, fields, caller=caller, current=current
    )
    return captured


def _make_native_query_commit(
    dispositions: dict[object, _QueryDisposition],
) -> Callable[[NativePaperRiskRepository, object], Awaitable[bool]]:
    async def commit_primary_query_async(self: NativePaperRiskRepository, handle: object) -> bool:
        _journal_repository_definition(self)
        source, operations = _observed_source(self)
        members = operations["primary_query_capture"](source, self, handle, caller=True)
        kind = native_paper_query_input_type()
        if type(members) is not tuple or len(members) != len(kind.__annotations__):
            raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_SOURCE_CAPTURE_REQUIRED")
        captured = kind(*members)
        _QUERY_INPUTS[captured] = tuple(getattr(captured, name) for name in kind.__annotations__)
        _check_native_paper_query(captured, caller=True)
        if handle in dispositions:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ONCE_DISPOSITION_REQUIRED")
        disposition = _QueryDisposition(captured, _QUERY_INPUTS[captured], Lock())
        dispositions[handle] = disposition
        journal = captured
        publisher = self._publisher
        if (
            captured.repository is not self
            or self._closed
            or self._works
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("native PAPER actual JOURNAL publisher is unavailable")
        publisher.check(self)
        if (
            self._clock_controller._clock.monotonic_ns() >= captured.deadline_ns  # noqa: SLF001 -- Original captured owner Clock, never a renewed operation window.
        ):
            raise NativePaperPrimaryQueryPreQueueDeadlineError(
                "PAPER_PRIMARY_QUERY_HORIZON_EXPIRED_BEFORE_QUEUE"
            )
        backend = self._store
        work = NativePaperWork(
            self,
            self._current(captured.root, RiskBook.PAPER),
            None,
            seal=_NATIVE_PAPER_WORK_SEAL,
            journal=journal,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Actual owner-issued work before native queue.
        disposition.work = work
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Existing retained native publication job.
            work._issued()  # noqa: SLF001
            backend._returned(work, result)  # noqa: SLF001 -- Real original Store return registry.
            work.check(caller=True)
            publisher.check(self)
            backend._current(work)  # noqa: SLF001
            if type(result) is not PaperObservedCalculation or result.before is not captured.root:
                raise InvalidCommit("native PAPER original JOURNAL result required")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
            receipt = work._physical_commit  # noqa: SLF001
            if result.applied:
                _journal_receipt_originals()
                if (
                    type(receipt) is not NativePaperJournalPhysicalCommit
                    or receipt.calculation is not result
                    or work._accounted_root is None  # noqa: SLF001
                    or self._digest != receipt.digest
                ):
                    raise InvalidCommit("native PAPER JOURNAL FULL is not accounted")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
                backend.verify_physical(work, receipt)
            elif receipt is not None:
                raise InvalidCommit("native PAPER JOURNAL no-effect cannot hide a FULL")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
            work._consumed = True  # noqa: SLF001 -- Same original observing Task consumes actual one-use return.
            backend._retire(work, receipt)  # noqa: SLF001
            _finish_native_paper_journal(journal)
            del self._works[work]
        except BaseException:
            self._closed = True
            raise
        else:
            return result.applied

    return commit_primary_query_async


def _make_native_query_release(
    dispositions: dict[object, _QueryDisposition],
) -> Callable[[NativePaperRiskRepository, object], None]:
    def release_primary_query_disposition(self: NativePaperRiskRepository, handle: object) -> None:
        _journal_repository_definition(self)
        cell = _query_disposition_cell(self, handle)
        if cell is None:
            return
        if any(work is cell.work for work in self._works):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_PHYSICAL_REAP_REQUIRED")
        captured = cell.captured
        source, methods = _observed_source(self)
        methods["check_primary_query_capture"](
            source,
            self,
            handle,
            cell.members,
            caller=True,
            current=False,
        )
        if captured in _QUERY_INPUTS:
            _finish_native_paper_journal(captured)
        del dispositions[handle]

    return release_primary_query_disposition


def _make_native_query_cell(
    dispositions: dict[object, _QueryDisposition],
) -> Callable[[NativePaperRiskRepository, object], _QueryDisposition | None]:
    def _query_disposition_cell(
        repository: NativePaperRiskRepository, handle: object
    ) -> _QueryDisposition | None:
        _journal_data_originals()
        cell = dispositions.get(handle)
        if cell is None:
            return None
        if type(cell) is not _QueryDisposition or type(cell.lock) is not Lock:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_REQUIRED")
        captured = cell.captured
        kind = native_paper_query_input_type()
        if type(captured) is not kind:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_REQUIRED")
        actual = tuple(getattr(captured, name) for name in kind.__annotations__)
        if (
            captured.repository is not repository
            or captured.lease is not handle
            or len(actual) != len(cell.members)
            or any(left is not right for left, right in zip(actual, cell.members, strict=True))
        ):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_REQUIRED")
        source, methods = _observed_source(repository)
        methods["check_primary_query_capture"](
            source,
            repository,
            handle,
            actual,
            caller=False,
            current=False,
        )
        return cell

    return _query_disposition_cell


def _complete_native_query_dispositions() -> Callable[
    [NativePaperRiskRepository, object], _QueryDisposition | None
]:
    """Seal the three defining operations over the same strong physical-debt registry."""
    dispositions: dict[object, _QueryDisposition] = {}
    commit = _make_native_query_commit(dispositions)
    release = _make_native_query_release(dispositions)
    cell = _make_native_query_cell(dispositions)
    type.__setattr__(NativePaperRiskRepository, "commit_primary_query_async", commit)
    type.__setattr__(NativePaperRiskRepository, "release_primary_query_disposition", release)
    namespace = globals()
    for name in (
        "_make_native_query_commit",
        "_make_native_query_release",
        "_make_native_query_cell",
        "_complete_native_query_dispositions",
    ):
        del namespace[name]
    return cell


_query_disposition_cell = _complete_native_query_dispositions()


def native_paper_query_disposition_writer(
    work: NativePaperWork, captured: _NativePaperQueryInput
) -> _QueryDisposition:
    work.check(caller=False)
    cell = _query_disposition_cell(captured.repository, captured.lease)
    if cell is None or cell.captured is not captured or cell.work is not work:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_WORK_REQUIRED")
    return cell


_JOURNAL_INPUT_CLASS = _NativePaperJournalInput
_JOURNAL_INPUT_LAYOUT = tuple(vars(_NativePaperJournalInput).items())
_JOURNAL_INPUT_INIT = _NativePaperJournalInput.__init__
_JOURNAL_INPUT_INIT_CODE = _JOURNAL_INPUT_INIT.__code__
_JOURNAL_INPUT_INIT_GLOBALS = _JOURNAL_INPUT_INIT.__globals__


def native_paper_journal_input_type() -> type[_NativePaperJournalInput]:
    if (
        _NativePaperJournalInput is not _JOURNAL_INPUT_CLASS
        or any(
            vars(_JOURNAL_INPUT_CLASS).get(name) is not value
            for name, value in _JOURNAL_INPUT_LAYOUT
        )
        or any(name not in dict(_JOURNAL_INPUT_LAYOUT) for name in vars(_JOURNAL_INPUT_CLASS))
        or _JOURNAL_INPUT_INIT.__code__ is not _JOURNAL_INPUT_INIT_CODE
        or _JOURNAL_INPUT_INIT.__globals__ is not _JOURNAL_INPUT_INIT_GLOBALS
    ):
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_INPUT_DEFINITION_REQUIRED")
    return _NativePaperJournalInput


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativePaperJournalLoan:
    issuer: _NativePaperJournalIssuer
    captured: _NativePaperJournalInput


_JOURNAL_LOANS: WeakKeyDictionary[
    _NativePaperJournalLoan,
    tuple[_NativePaperJournalIssuer, _NativePaperJournalInput, bytes, bytes, tuple[object, ...]],
] = WeakKeyDictionary()
_JOURNAL_LOAN_CLASS = _NativePaperJournalLoan
_JOURNAL_LOAN_LAYOUT = tuple(vars(_NativePaperJournalLoan).items())
_JOURNAL_LOAN_INIT = _NativePaperJournalLoan.__init__
_JOURNAL_LOAN_INIT_CODE = _JOURNAL_LOAN_INIT.__code__


def _journal_loan_type() -> type[_NativePaperJournalLoan]:
    if (
        _NativePaperJournalLoan is not _JOURNAL_LOAN_CLASS
        or any(
            vars(_JOURNAL_LOAN_CLASS).get(name) is not value for name, value in _JOURNAL_LOAN_LAYOUT
        )
        or any(name not in dict(_JOURNAL_LOAN_LAYOUT) for name in vars(_JOURNAL_LOAN_CLASS))
        or _JOURNAL_LOAN_INIT.__code__ is not _JOURNAL_LOAN_INIT_CODE
    ):
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_LOAN_DEFINITION_REQUIRED")
    return _NativePaperJournalLoan


def _issue_native_paper_journal(
    actor: object, record: DispatchRecord, action: LocalAction, deadline_ns: int | None
) -> _NativePaperJournalLoan:
    _journal_issuer_definition()
    module = sys.modules.get("trader.sys.service.paper_order_records")
    if type(module) is not ModuleType:
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_MODULE_REQUIRED")
    issuer = vars(module).get("_NATIVE_PAPER_JOURNAL_ISSUER")
    if type(issuer) is not _NativePaperJournalIssuer:
        raise InvalidCommit("PAPER_JOURNAL_COMPLETED_ISSUER_REQUIRED")
    issuer.check()
    request = issuer.operations[0][1]
    captured = request(actor, record, action, deadline_ns)
    input_type = native_paper_journal_input_type()
    if type(captured) is not input_type:
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_CAPTURE_REQUIRED")
    loan_type = _journal_loan_type()
    loan = loan_type(issuer, captured)
    _JOURNAL_LOANS[loan] = (
        issuer,
        captured,
        canonical_bytes(captured.record.body()),
        canonical_bytes(loads_strict(TypeAdapter(LocalEvidence).dump_json(captured.evidence))),
        (
            captured.repository,
            captured.actor,
            captured.engine,
            captured.task,
            captured.lease,
            captured.root,
            captured.machine,
            captured.record,
            captured.evidence,
            captured.deadline_ns,
            captured.machine.publication_id,
            captured.machine.risk_digest,
            captured.machine.dispatches,
            captured.machine.orders,
            captured.machine.dispatch_states,
        ),
    )
    _check_native_paper_journal(loan, caller=True)
    return loan


def _check_native_paper_journal(
    loan: object, *, caller: bool, current: bool = True
) -> _NativePaperJournalInput | _NativePaperObservedInput | _NativePaperQueryInput:
    if type(loan) is _QUERY_INPUT_CLASS:
        return _check_native_paper_query(loan, caller=caller, current=current)
    if type(loan) is _OBSERVED_INPUT_CLASS:
        return _check_native_paper_observed(loan, caller=caller, current=current)
    loan_type = _journal_loan_type()
    if type(loan) is not loan_type:
        raise InvalidCommit("PAPER_JOURNAL_UNISSUED_LOAN")
    original = _JOURNAL_LOANS.get(loan)
    if original is None:
        raise InvalidCommit("PAPER_JOURNAL_UNISSUED_OR_RETIRED_LOAN")
    _journal_issuer_definition()
    native_paper_journal_input_type()
    if loan.issuer is not original[0] or loan.captured is not original[1]:
        raise InvalidCommit("PAPER_JOURNAL_IMMUTABLE_LOAN_CHANGED")
    loan.issuer.check()
    captured = loan.captured
    witness = original[4]
    _journal_data_originals()
    if (
        any(
            left is not right
            for left, right in zip(
                (
                    captured.repository,
                    captured.actor,
                    captured.engine,
                    captured.task,
                    captured.lease,
                    captured.root,
                    captured.machine,
                    captured.record,
                    captured.evidence,
                ),
                witness[:9],
                strict=True,
            )
        )
        or type(captured.deadline_ns) is not type(witness[9])
        or captured.deadline_ns != witness[9]
        or captured.machine.publication_id != witness[10]
        or captured.machine.risk_digest != witness[11]
        or captured.machine.dispatches is not witness[12]
        or captured.machine.orders is not witness[13]
        or captured.machine.dispatch_states is not witness[14]
        or canonical_bytes(captured.record.body()) != original[2]
        or canonical_bytes(loads_strict(TypeAdapter(LocalEvidence).dump_json(captured.evidence)))
        != original[3]
        or (caller and asyncio.current_task() is not captured.task())
    ):
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_BODY_OR_TASK_CHANGED")
    if current:
        loan.issuer.operations[1][1](captured, caller=caller)
    return captured


def _finish_native_paper_journal(loan: object) -> None:
    if type(loan) is _QUERY_INPUT_CLASS:
        query_captured = _check_native_paper_query(loan, caller=False, current=False)
        del _QUERY_INPUTS[query_captured]
        return
    if type(loan) is _OBSERVED_INPUT_CLASS:
        captured = _check_native_paper_observed(loan, caller=False, current=False)
        del _OBSERVED_INPUTS[captured]
        return
    _check_native_paper_journal(loan, caller=False, current=False)
    del _JOURNAL_LOANS[cast("_NativePaperJournalLoan", loan)]


def _issue_native_paper_journal_commit(
    work: NativePaperWork,
    calculation: PaperJournalCalculation | PaperObservedCalculation,
    writer: object,
    publication_id: str,
    machine: NativePaperMachineSnapshot,
    *,
    source: NativePaperSourceV2 | None,
) -> NativePaperJournalPhysicalCommit:
    _journal_receipt_originals()
    work._issued()  # noqa: SLF001 -- Only an owner-issued registered physical work may receive a receipt.
    return NativePaperJournalPhysicalCommit(
        work,
        work._capture,  # noqa: SLF001 -- Exact original owner-issued capture.
        calculation,
        writer,
        publication_id,
        machine,
        source=source,
        seal=_NATIVE_PAPER_JOURNAL_COMMIT_SEAL,
    )


_NATIVE_PAPER_JOURNAL_CLASS = NativePaperRiskRepository
_NATIVE_PAPER_JOURNAL_ORIGINALS = tuple(
    (name, operation, operation.__code__, operation.__globals__)
    for name in (
        "machine_snapshot",
        "_restore_operating_async",
        "commit_journal_async",
        "commit_primary_observed_async",
        "commit_primary_query_async",
        "primary_query_disposition",
        "release_primary_query_disposition",
        "commit_system_async",
        "_account_journal_physical",
        "_retire_journal_physical",
    )
    if type(operation := vars(NativePaperRiskRepository).get(name)) is FunctionType
)


_QUERY_DISPOSITION_FUNCTIONS = tuple(
    (
        name,
        fn,
        fn.__code__,
        fn.__globals__,
        fn.__closure__,
        tuple(cell.cell_contents for cell in fn.__closure__ or ()),
        fn.__defaults__,
        fn.__kwdefaults__,
    )
    for name, fn in (
        ("_query_disposition_cell", _query_disposition_cell),
        ("native_paper_query_disposition_writer", native_paper_query_disposition_writer),
        ("commit_primary_query_async", NativePaperRiskRepository.commit_primary_query_async),
        (
            "release_primary_query_disposition",
            NativePaperRiskRepository.release_primary_query_disposition,
        ),
    )
)


_NATIVE_PAPER_JOURNAL_LAYOUT = tuple(
    (base, tuple(vars(base).items())) for base in NativePaperRiskRepository.__mro__
)
_NATIVE_PAPER_JOURNAL_ACCOUNT = NativePaperRiskRepository._account_journal_physical  # noqa: SLF001 -- Defining original method, never a supplied callback.
_NATIVE_PAPER_JOURNAL_RETIRE = NativePaperRiskRepository._retire_journal_physical  # noqa: SLF001


def _journal_repository_definition(repository: NativePaperRiskRepository) -> None:
    if (
        NativePaperRiskRepository is not _NATIVE_PAPER_JOURNAL_CLASS
        or type(repository) is not _NATIVE_PAPER_JOURNAL_CLASS
        or _NATIVE_PAPER_JOURNAL_CLASS.__mro__
        != tuple(base for base, _layout in _NATIVE_PAPER_JOURNAL_LAYOUT)
    ):
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_REPOSITORY_CLASS_REQUIRED")
    for base, layout in _NATIVE_PAPER_JOURNAL_LAYOUT:
        actual, expected = vars(base), dict(layout)
        if any(actual.get(name) is not value for name, value in expected.items()) or any(
            name not in expected
            and not (name == "__slotnames__" and type(value) is list and value == [])
            for name, value in actual.items()
        ):
            raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_REPOSITORY_LAYOUT_CHANGED")
    for (
        name,
        fn,
        code,
        namespace,
        closure,
        cells,
        defaults,
        keywords,
    ) in _QUERY_DISPOSITION_FUNCTIONS:
        if (
            (
                vars(_NATIVE_PAPER_JOURNAL_CLASS).get(name)
                if name in {"commit_primary_query_async", "release_primary_query_disposition"}
                else globals().get(name)
            )
            is not fn
            or fn.__code__ is not code
            or fn.__globals__ is not namespace
            or fn.__closure__ is not closure
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not keywords
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), cells, strict=True)
            )
        ):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_OPERATION_REQUIRED")
    own = object.__getattribute__(repository, "__dict__")
    for name, operation, code, globals_ in (
        *_NATIVE_PAPER_READ_ORIGINALS,
        *_NATIVE_PAPER_JOURNAL_ORIGINALS,
    ):
        if (
            operation.__code__ is not code
            or operation.__globals__ is not globals_
            or vars(_NATIVE_PAPER_JOURNAL_CLASS).get(name) is not operation
            or name in own
        ):
            raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_REPOSITORY_OPERATION_CHANGED")


def _account_native_paper_journal(
    repository: NativePaperRiskRepository,
    work: NativePaperWork,
    receipt: NativePaperJournalPhysicalCommit,
) -> None:
    _journal_repository_definition(repository)
    _NATIVE_PAPER_JOURNAL_ACCOUNT(repository, work, receipt)


def _retire_native_paper_journal(
    repository: NativePaperRiskRepository,
    work: NativePaperWork,
    receipt: NativePaperJournalPhysicalCommit,
) -> None:
    _journal_repository_definition(repository)
    _NATIVE_PAPER_JOURNAL_RETIRE(repository, work, receipt)


def _account_native_paper_system(
    repository: NativePaperRiskRepository,
    work: NativePaperWork,
    receipt: NativePaperSystemCommitReceipt,
) -> None:
    _system_receipt_originals()
    if type(receipt) is not NativePaperSystemCommitReceipt:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_ACCOUNTING_RECEIPT_REQUIRED")
    _journal_repository_definition(repository)
    _NATIVE_PAPER_JOURNAL_ACCOUNT(repository, work, receipt)


def _finish_native_paper_system(value: object) -> None:
    if type(value) is not native_paper_system_input_type():
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CAPTURE_REQUIRED")
    _system_actor_operation("_finish_system_capture", value)(value)


def _retire_native_paper_system(
    repository: NativePaperRiskRepository,
    work: NativePaperWork,
    receipt: NativePaperSystemCommitReceipt,
) -> None:
    _system_receipt_originals()
    _journal_repository_definition(repository)
    _NATIVE_PAPER_JOURNAL_RETIRE(repository, work, receipt)


def _make_protection_risk_operations() -> Callable[[str], FunctionType]:
    from trader.risk import paper_protection as module  # noqa: PLC0415 -- Separate issuer has no runtime import of this defining module.

    namespace = vars(module)
    functions = tuple(
        (
            name,
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for name, fn in namespace.items()
        if type(fn) is FunctionType
        and (fn.__globals__ is namespace or name == "protection_journal_data")
    )
    domain = sys.modules["trader_domain.paper_protection"]
    domain_scope = vars(domain)
    domain_functions = tuple(
        (name, fn, fn.__code__, fn.__globals__)
        for name, fn in domain_scope.items()
        if type(fn) is FunctionType and fn.__globals__ is domain_scope
    )
    domain_classes = tuple(
        (
            name,
            kind,
            kind.__mro__,
            tuple(vars(kind).items()),
            tuple(
                (fn, fn.__code__, fn.__globals__)
                for fn in vars(kind).values()
                if type(fn) is FunctionType
            ),
        )
        for name, kind in domain_scope.items()
        if type(kind) is type and kind.__module__ == domain.__name__
    )
    fixed = tuple(
        (name, namespace[name])
        for name in (
            "_ACTOR_MODULE",
            "_OPERATIONS",
            "_ISSUED",
            "_ISSUER_CLASS",
            "_ISSUER_NAMESPACE",
            "_ISSUER_MRO",
            "_ISSUER_FUNCTIONS",
        )
    )

    def operation(name: str) -> FunctionType:
        if sys.modules.get("trader_domain.paper_protection") is not domain or any(
            domain_scope.get(label) is not fn
            or fn.__code__ is not code
            or fn.__globals__ is not globals_
            for label, fn, code, globals_ in domain_functions
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_DOMAIN_CODEC_CHANGED")
        for label, kind, mro, layout, methods in domain_classes:
            if (
                domain_scope.get(label) is not kind
                or kind.__mro__ != mro
                or any(vars(kind).get(key) is not value for key, value in layout)
                or any(
                    key not in dict(layout)
                    and not (
                        key == "__slotnames__"
                        and type(value) is list
                        and tuple(value) == tuple(dict(layout).get("__slots__", ()))
                    )
                    for key, value in vars(kind).items()
                )
                or any(
                    fn.__code__ is not code or fn.__globals__ is not globals_
                    for fn, code, globals_ in methods
                )
            ):
                raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_DOMAIN_DATA_CHANGED")
        if sys.modules.get("trader.risk.paper_protection") is not module or any(
            namespace.get(label) is not value for label, value in fixed
        ):
            raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_RISK_ISSUER_REQUIRED")
        for label, fn, code, globals_, closure, cells, defaults, kwdefaults in functions:
            if (
                namespace.get(label) is not fn
                or fn.__code__ is not code
                or fn.__globals__ is not globals_
                or fn.__closure__ is not closure
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(closure or (), cells, strict=True)
                )
            ):
                raise InvalidCommit("PAPER_PROTECTION_ORIGINAL_RISK_OPERATION_CHANGED")
        operations = {label: fn for label, fn, *_rest in functions}
        operations["_issuer_originals"]()
        if name not in operations:
            raise InvalidCommit("PAPER_PROTECTION_UNKNOWN_RISK_OPERATION")
        return operations[name]

    return operation


_protection_risk_operation = _make_protection_risk_operations()

(
    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION,
    _system_execution_originals,
    _require_native_paper_system_execution,
) = _make_system_execution_originals()
del _make_system_execution_originals


# Earlier parent origin is metadata only; authenticate it before actual native EOF issuance.
_operating_parent = sys.modules.get("trader.risk")
if type(_operating_parent) is not ModuleType:
    raise InvalidCommit("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
_operating_home = vars(_operating_parent)
_operating_metadata = _operating_home.get("_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA")
if type(_operating_metadata) is not tuple or len(_operating_metadata) != len(
    ("module", "namespace", "kind", "mro", "image", "operations", "helpers")
):
    raise InvalidCommit("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
if (
    _operating_metadata[0] is not _operating_parent
    or _operating_metadata[1] is not _operating_home
    or type(_operating_metadata[2]) is not type
    or _operating_home.get("_NativeOperatingExecutionOrigin") is not _operating_metadata[2]
    or _operating_metadata[2].__mro__ != _operating_metadata[3]
    or len(vars(_operating_metadata[2])) != len(_operating_metadata[4])
    or any(
        vars(_operating_metadata[2]).get(name) is not value
        for name, value in _operating_metadata[4]
    )
):
    raise InvalidCommit("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
for _operating_name, _operating_role in _operating_metadata[5]:
    if _operating_home.get(_operating_name) is not _operating_role[0]:
        raise InvalidCommit("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
_operating_function: object = None
for _operating_role in (
    *(_role for _name, _role in _operating_metadata[5]),
    *_operating_metadata[6],
):
    _operating_function = _operating_role[0]
    if (
        type(_operating_function) is not FunctionType
        or _operating_function.__code__ is not _operating_role[1]
        or _operating_function.__globals__ is not _operating_role[2]
        or _operating_function.__closure__ is not _operating_role[3]
        or any(
            cell.cell_contents is not value
            for cell, value in zip(_operating_role[3] or (), _operating_role[4], strict=True)
        )
        or _operating_function.__defaults__ is not _operating_role[5]
        or _operating_function.__kwdefaults__ is not _operating_role[6]
        or len(_operating_function.__kwdefaults__ or {}) != len(_operating_role[7])
        or any(
            (_operating_function.__kwdefaults__ or {}).get(name) is not value
            for name, value in _operating_role[7]
        )
    ):
        raise InvalidCommit("PAPER_OPERATING_EXECUTION_DEFINING_ORIGIN_REQUIRED")
_NATIVE_OPERATING_EXECUTION_PARENT_METADATA = _operating_metadata
_NATIVE_OPERATING_EXECUTION_ORIGIN = _operating_metadata[5][0][1][0]()
del (
    _operating_parent,
    _operating_home,
    _operating_metadata,
    _operating_name,
    _operating_role,
    _operating_function,
)
