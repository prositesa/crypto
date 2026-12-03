"""Explicit PAPER root codec over original risk/receipt/H1/cash algorithms.

A decoded value is DATA, never an installed owner or an approval. The original
LIVE codec entrypoints and the uninstalled Memory publication refusals remain
unchanged. Actual publication must still own the original paper.db FULL unit.
"""

from __future__ import annotations

import asyncio
import sys
from asyncio import Lock as AdmissionLock
from contextvars import ContextVar, Token
from dataclasses import dataclass, replace
from dataclasses import field as dataclass_field
from decimal import Decimal
from enum import Enum
from fractions import Fraction
from functools import cache
from hashlib import sha256
from threading import Lock, current_thread, get_ident
from types import (
    FunctionType,
    MappingProxyType,
    MethodType,
)
from typing import TYPE_CHECKING, Any, ClassVar, Final, Literal, Protocol, cast

from pydantic import ConfigDict, TypeAdapter

from trader.risk.clock_source import OwnedClockConfig, _copy_clock_config, _new_clock_snapshot
from trader.risk.commit_admission import same_financial_root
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
from trader.risk.market_source import OwnedMarketController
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
    bound_decision_context,
)
from trader.risk.paper_config import (
    NativePaperConfigurationCommit,
    NativePaperConfigurationOwner,
    NativePaperConfigurationResult,
    NativePaperConfigurationWork,
)
from trader.risk.prepared import EntryCommitted
from trader.risk.presend_recheck import one_committed_presend_recheck
from trader.risk.replay_scope import _snapshot_replay_scope
from trader.risk.reservations import Dispatch, Fill, Terminal, Unknown
from trader_domain import venues as native_quote_segments
from trader_domain.canonical_json import canonical_bytes, loads_strict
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
from trader_domain.exec_plan import PlanFacts as EntryPlanFacts
from trader_domain.exec_plan import entry_expiry_mono_ns
from trader_domain.financial_job_scope import financial_job_scope, once_by_bytes
from trader_domain.guard_wire import GateOrigin, WriteRequest, decode
from trader_domain.outage_model import classify_boot
from trader_domain.paper_financial import native_paper_projection
from trader_domain.paper_ports import (
    PaperEngineRecord,
    PaperFillFacts,
    PaperSaved,
    encode_transition,
)
from trader_domain.plan_fire import ORIGIN_V3 as ENTRY_PLAN_V3
from trader_domain.plan_fire import financial_plan_origin
from trader_domain.risk_book import RiskScope, _down
from trader_domain.risk_inputs import NativePaperSource, NativePaperSourceV2
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_records import GENESIS_HASH, content_hash
from trader_domain.risk_replay import DecisionContextV3
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationPhase,
    expire,
    reservation_views,
)
from trader_domain.risk_state import RiskState
from trader_domain.user_events import OrderEvent
from trader_domain.venue_models import (
    CancelRequest,
    OrderRequest,
    OrderStore,
    VenueOrder,
    VenueResult,
)
from trader_domain.venue_models import Tif as EntryTif
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager
    from weakref import ReferenceType

    from trader.risk.inputs import MarketQuote
    from trader.risk.memory_store import NativeRiskRepository
    from trader.risk.paper_config import PaperConfigurationOwner
    from trader.risk.paper_guard import PaperGuardOwner
    from trader.risk.paper_prepared import _EntryLoan
    from trader.risk.reservations import LifecycleEvent
    from trader.risk.virtual_account import VirtualAccount
    from trader_domain.clock import Clock
    from trader_domain.market_models import HubQuoteStatistics24hRead
    from trader_domain.paper_financial import PaperFinancialCut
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
    data = paper_root_bytes(root)
    decode_paper_root(data)
    return data


def paper_root_bytes(root: _Root) -> bytes:
    """The canonical bytes ``encode_paper_root`` returns, without its full decode check.

    JOIN-COMPARES-VALIDATED-BYTES-20261122: only for an equality test against bytes that were
    already fully decoded and validated (a graph snapshot); every write path keeps
    ``encode_paper_root`` and its check.
    """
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
    return _root_bytes(value)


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


@cache
def _prepared_decision_adapter() -> TypeAdapter[PreparedDecision]:
    """ADAPTER-ONCE-20261121: the one TypeAdapter of PreparedDecision (a dataclass: each
    construction generated its schema again, ~10 ms on the host per issued decision's
    encode and per ``unit()`` read). It holds the schema only; every read validates in full."""
    return TypeAdapter(PreparedDecision)


def decode_paper_step(data: bytes) -> FinancialStep:
    """The checked step of these exact bytes.

    DECODE-STEP-ONCE-PER-JOB-20261121 (measured DIAG-NATIVE-COMMIT-7e385ae3-B: one native
    decision commit took 12.3 s in its Writer publish job on trader-test, ~43% of the samples
    in this decode; the job decoded the same step bytes at encode, at prepare and in its
    publication checks): inside one Writer job each exact byte string is decoded and checked
    once and the same frozen step is reused; outside a job every call is the full decode.
    """
    if type(data) is not bytes:
        raise InvalidCommit("native PAPER step bytes are not canonical")
    return once_by_bytes("native_paper_step", data, lambda: _decode_paper_step_full(data))


def _decode_paper_step_full(data: bytes) -> FinancialStep:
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
        self._snapshot: tuple[str, bytes] | None = None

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
        head = self._head
        if step.parent != head.digest:
            raise InvalidCommit("native PAPER step parent changed")

        def full() -> PreparedStep:
            with _snapshot_replay_scope():
                return _prepare_book_step(head.base(), step)

        # PREPARE-ONCE-PER-JOB-20261121 (measured DIAG-X86-PROF3-46bf1b39-B: one decision
        # commit job prepared the same step on the same head 7 times, in its record append,
        # publication check, audit-head check and post-FULL replay): inside one Writer job the
        # step is checked once per exact (head digest, step bytes) and the frozen result reused.
        # The head changes only through commit, which moves its digest. Outside a job: full.
        return once_by_bytes("native_paper_prepared:" + head.digest, data, full)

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
        self._snapshot = None
        self._head.commit(prepared, body_digest(data))

    def snapshot(self) -> bytes:
        head = self._head
        # SNAPSHOT-ONCE-PER-HEAD-20261122 (measured DIAG-SERVICE3-77a980c4-B, trader-test, the
        # default-service reopen): the same unchanged head was encoded and fully decoded by 5
        # snapshots, 13587 ms (max 4216 ms). The head changes only through commit, which moves
        # its digest and drops this entry; the bytes of one digest are validated once.
        cached = self._snapshot
        if cached is not None and cached[0] == head.digest:
            return cached[1]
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
        self._snapshot = (head.digest, data)
        return data


@dataclass(frozen=True, slots=True)
class PaperDecisionCalculation:
    """Original calculated successor DATA; not an issued or committed native receipt.

    ``context`` is the v3 context the kernel validated for an executable candidate (None
    otherwise); the commit-time content admission reads it instead of decoding it again.
    """

    before: _Root
    after: _Root | None
    result: Committed | Stale | CashBudgetRejected
    step: bytes | None
    context: DecisionContextV3 | None = None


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


_ENTRY_ENGINE_VOLATILE: Final = frozenset(
    {
        "frame",
        "budget",
        "serial",
        "last_time_ns",
        "captured_utc_ns",
        "book_update_id",
        "mark_event_ms",
        "contract_event_ms",
    }
)
"""Valuation and time of a PAPER engine record: its market frame and book-derived liquidity
budget, operation serial and observation stamps. Everything else (wallet, collateral, leverage,
quantity, entry price, orders, algos, fills, income, funding ids, allocation, profile) is an
economic fact the ENTRY's predecessor must keep."""

_ENTRY_PROFILE_VOLATILE: Final = frozenset({"latency_ns"})
"""The venue profile's observed network latency: an observation, not a listing fact."""

_ENTRY_POOL_AMOUNTS: Final = (
    "seed",
    "external_flows",
    "realized_pnl",
    "commissions",
    "funding",
    "posted_margin",
    "pending_margin",
    "isolated_debt",
    "available_cash",
    "unrealized_pnl",
    "wallet",
    "margin",
)


def _entry_engines_unchanged(then: PaperFinancialCut, now: PaperFinancialCut) -> bool:
    """Same flows, settlements, contexts and engine economics (valuation and time excluded)."""
    if (
        then.inputs.flows != now.inputs.flows
        or then.settlements != now.settlements
        or then.unpublished_scopes != now.unpublished_scopes
        or len(then.states) != len(now.states)
    ):
        return False
    return all(
        before.contexts == after.contexts
        and len(before.engines) == len(after.engines)
        and all(
            _entry_engine_economics(left) == _entry_engine_economics(right)
            for left, right in zip(before.engines, after.engines, strict=True)
        )
        for before, after in zip(then.states, now.states, strict=True)
    )


def _entry_engine_economics(engine: PaperEngineRecord) -> tuple[tuple[str, object], ...]:
    """An engine record without its valuation and time; its venue profile without the
    observed latency (measured: the only profile field that moved, latency_ns 10594019 ->
    3840471, DIAG-PATHNEXT-71e16ed2-B)."""
    rows: list[tuple[str, object]] = []
    for name in type(engine).model_fields:
        if name in _ENTRY_ENGINE_VOLATILE:
            continue
        value = getattr(engine, name)
        if name == "profile":
            value = tuple(
                (field, getattr(value, field))
                for field in type(engine.profile).model_fields
                if field not in _ENTRY_PROFILE_VOLATILE
            )
        rows.append((name, value))
    return tuple(rows)


def _entry_own_reservation(
    then: PaperFinancialCut,
    now: PaperFinancialCut,
    reservation_id: str,
    risk_ledger: ReservationLedger,
) -> frozenset[str] | None:
    """The reservation ids the current cut added: none, or exactly THIS entry's own, still
    RESERVED and never sent in the current risk ledger; None for any other difference."""
    before = then.inputs.reservation_ledger.items
    after = now.inputs.reservation_ledger.items
    own = frozenset(item.spec.original.reservation_id for item in after) - frozenset(
        item.spec.original.reservation_id for item in before
    )
    kept = tuple(item for item in after if item.spec.original.reservation_id not in own)
    held = next(
        (item for item in risk_ledger.items if item.spec.original.reservation_id == reservation_id),
        None,
    )
    if (
        own - {reservation_id}
        or kept != before
        or (
            own
            and (
                held is None
                or held.phase is not ReservationPhase.RESERVED
                or held.binding is not None
                or held.events
                or held.conflicts
            )
        )
    ):
        return None
    return own


def _entry_pools_hold(then: PaperFinancialCut, now: PaperFinancialCut, own: frozenset[str]) -> bool:
    """Every pool amount equal (the wallet included); the undispatched reservation margin grown
    by exactly the derived margin of the reservation the current cut added."""
    views = tuple(
        view
        for view in reservation_views(now.inputs.reservation_ledger).views
        if view.reservation_id in own and not view.dispatched
    )
    if len(then.pools) != len(now.pools):
        return False
    for before, after in zip(then.pools, now.pools, strict=True):
        grown = sum(
            (
                view.margin
                for view in views
                if view.key.segment is after.segment
                and view.key.venue is after.venue
                and view.margin_asset == after.asset
            ),
            Decimal(0),
        )
        if (
            (before.venue, before.segment, before.asset)
            != (after.venue, after.segment, after.asset)
            or any(getattr(before, name) != getattr(after, name) for name in _ENTRY_POOL_AMOUNTS)
            or after.undispatched_reservation_margin
            != before.undispatched_reservation_margin + grown
        ):
            return False
    return True


def _entry_economic_predecessor_holds(
    decided: NativePaperSource,
    current: NativePaperSource,
    known: DecisionReceipt,
    risk_ledger: ReservationLedger,
    receipts: Mapping[RequestKey, DecisionReceipt],
) -> bool:
    """ENTRY-PREDECESSOR-OWN-RESERVATION-20261122 (PRICE-MOVES-LIMIT-ORDERS): the current
    economic cut may differ from the decision's only by (1) valuation and time and (2) catching
    up with THIS entry's own committed reservation, still RESERVED and never sent in the current
    risk ledger. Wallet and every other pool amount must be exactly equal (measured: only the
    undispatched reservation margin moved, 0 -> 82.76, DIAG-PATHNEXT-d24a0861-B); the
    undispatched margin may grow by exactly that reservation's derived margin. Any fill,
    position, order, income, flow, settlement, context or other reservation refuses. The entry
    is then written on the current (newest) cut.

    ENTRY-ONE-COMMITTED-RECHECK-CONSERVATION-20261124 additionally permits exactly one
    early unsent conserving replacement committed as THIS retained receipt. Its existing
    margin transfers rather than grows; every other engine/context/pool amount stays equal.
    """
    if canonical_bytes(decided.model_dump()) == canonical_bytes(current.model_dump()):
        return True
    approval = known.answer.approval
    if approval is None or approval.reservation_id is None:
        return False
    then, now = decided.validated_originals()[0], current.validated_originals()[0]
    own = _entry_own_reservation(then, now, approval.reservation_id, risk_ledger)
    if own is None:
        if now.inputs.reservation_ledger != risk_ledger or not one_committed_presend_recheck(
            then.inputs.reservation_ledger,
            now.inputs.reservation_ledger,
            receipts,
            known=known,
        ):
            return False
        own = frozenset()
    return _entry_engines_unchanged(then, now) and _entry_pools_hold(then, now, own)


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
    # VALIDATE-AT-BOUNDARY-20261121 (measured DIAG-DCOMMIT-8cda3c8d-B: replaying the retained
    # receipt's context bytes here took 1.06-1.51 s of the TX1 ENTRY Writer job on the router):
    # those bytes were replayed against their anchors at the DECISION commit and ``held``
    # equals ``known`` by content; the entry reads their validated context, as its lease does.
    context = bound_decision_context(known.context or held.context)
    if type(context) is not DecisionContextV3:
        raise InvalidCommit("native PAPER entry requires its original v3 context")
    supplied = context.payload.decision.inputs.native_paper
    approval = held.answer.approval
    if type(supplied) is not NativePaperSourceV2 or not _entry_economic_predecessor_holds(
        supplied.economic_source,
        source.economic_source,
        held,
        book.ledger,
        base.receipts,
    ):
        raise InvalidCommit("native PAPER entry economic predecessor changed")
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
    checked: DecisionContextV3 | None = None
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
            checked = context
    candidate, result = _decision_candidate(base, parts, state_copy=durable_state)
    return PaperDecisionCalculation(
        base,
        candidate,
        result,
        None if candidate is None else encode_paper_step(base, candidate, parent),
        checked,
    )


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
            if states[key] not in {"CREATED", "SENT", "NOT_SENT", "OUTCOME"} or (
                states[key] == "OUTCOME"
                and (key.purpose is DispatchPurpose.PRIMARY or key in orders)
            ):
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


def native_paper_system_input_type() -> type[_NativePaperSystemInput]:
    return _NativePaperSystemInput


def native_paper_system_calculation_type() -> type[PaperSystemCalculation]:
    return PaperSystemCalculation


def _journal_actor_operations() -> Mapping[str, FunctionType]:
    """Read the ordinary immutable table already owned by the completed Sys actor."""
    module = sys.modules.get("trader.sys.service.paper_order_records")
    issuer: _NativePaperJournalIssuer | None = (
        getattr(module, "_NATIVE_PAPER_JOURNAL_ISSUER", None) if module is not None else None
    )
    return MappingProxyType({}) if issuer is None else issuer.operations


def _system_actor_operation(name: str, captured: object = None) -> FunctionType:
    from trader.risk.paper_protection import protection_actor_operation  # noqa: PLC0415 -- Risk-only cycle completes before use.

    if captured is not None:
        if type(captured) is not _NativePaperSystemInput:
            raise InvalidCommit("PAPER_SYSTEM_CAPTURE_REQUIRED")
        selected = protection_actor_operation(captured, name)
        if selected is not None:
            return selected
    try:
        return _journal_actor_operations()[name]
    except KeyError as error:
        raise InvalidCommit("PAPER_SYSTEM_ACTOR_OPERATION_UNAVAILABLE") from error


def _check_native_paper_system(
    value: object, *, caller: bool, current: bool = True
) -> _NativePaperSystemInput:
    kind = native_paper_system_input_type()
    if type(value) is not kind:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CAPTURE_REQUIRED")
    captured = value
    if type(captured.phase) is not NativePaperSystemPhase:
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
    from trader.risk.paper_protection import (  # noqa: PLC0415 -- Risk-only cycle completes before use.
        prepare_protection_system,
        protection_actor_operation,
    )

    if protection_actor_operation(captured, "_system_capture_current") is not None:
        return prepare_protection_system(captured, machine, parent=parent)
    if captured.record.key.purpose is DispatchPurpose.CANCEL_ENTRY:
        return _prepare_entry_cancel_system(captured, machine)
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


def _entry_cancel_expiry_data(value: dict[str, Any], primary: DispatchRecord) -> None:
    """Closed original ENTRY/clock DATA; the native actor still issues it."""
    text = value["primary_plan_json"]
    raw = text.encode("ascii")
    original = loads_strict(raw)
    if type(original) is not dict or canonical_bytes(original) != raw:
        raise InvalidCommit("PAPER_ENTRY_TTL_CANONICAL_PLAN_REQUIRED")
    projected = (
        loads_strict(financial_plan_origin(raw))
        if original.get("format") == ENTRY_PLAN_V3
        else original
    )
    if (
        type(projected) is not dict
        or projected.get("record_json") != canonical_bytes(primary.body()).decode("ascii")
        or type(projected.get("facts_json")) is not str
        or type(projected.get("request_json")) is not str
    ):
        raise InvalidCommit("PAPER_ENTRY_TTL_ORIGINAL_PLAN_CHANGED")
    facts = TypeAdapter(EntryPlanFacts).validate_json(projected["facts_json"], strict=True)
    request = TypeAdapter(OrderRequest).validate_json(projected["request_json"], strict=True)
    terms = facts.original_entry_terms
    due = entry_expiry_mono_ns(facts)
    observed = value["expiry_observed_mono_ns"]
    if (
        terms is None
        or terms.entry_expires_mono_ns is None
        or due is None
        or request.tif is not EntryTif.GTX
        or request.dispatch_key != primary.key
        or facts.dispatch_key != primary.key
        or request.scope != primary.scope
        or request.key != primary.instrument
        or request.client_id != primary.client_id
        or type(observed) is not int
        or observed < due
        or (value["expiry_boot_id"], value["expiry_time_namespace"])
        != (terms.boot_id, terms.time_namespace)
    ):
        raise InvalidCommit("PAPER_ENTRY_TTL_ORIGINAL_EXPIRED_DOMAIN_REQUIRED")


def _entry_cancel_document(text: str) -> tuple[dict[str, Any], bool]:
    value = loads_strict(text.encode("ascii"))
    if not isinstance(value, dict):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_CLOSED_ORIGIN_REQUIRED")
    expiry = value.get("format") == "trader.native-paper-entry-cancel-origin.v2"
    fields = {
        "format",
        "phase",
        "primary_json",
        "initial_order_json",
        "current_order_json",
        "request_json",
        "record_json",
        "outcome_json",
    }
    if expiry:
        fields |= {
            "primary_plan_json",
            "expiry_observed_mono_ns",
            "expiry_boot_id",
            "expiry_time_namespace",
        }
        if "cancel_handoff_mono_ns" in value:
            fields.add("cancel_handoff_mono_ns")
        if "previous_cancel_json" in value:
            fields.add("previous_cancel_json")
    if (
        set(value) != fields
        or canonical_bytes(value) != text.encode("ascii")
        or value["format"]
        not in {
            "trader.native-paper-entry-cancel-origin.v1",
            "trader.native-paper-entry-cancel-origin.v2",
        }
        or value["phase"] not in {"TX1", "TX2", "O2", "PROTECTION_OUTCOME"}
        or any(
            type(value[field]) is not str
            for field in fields
            - {"outcome_json", "expiry_observed_mono_ns", "cancel_handoff_mono_ns"}
        )
        or ((value["phase"] == "PROTECTION_OUTCOME") != (value["outcome_json"] is not None))
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_CLOSED_ORIGIN_REQUIRED")
    json_fields = {
        "primary_json",
        "initial_order_json",
        "current_order_json",
        "request_json",
        "record_json",
    }
    if expiry:
        json_fields.add("primary_plan_json")
        if "previous_cancel_json" in value:
            json_fields.add("previous_cancel_json")
    for field in json_fields:
        if canonical_bytes(loads_strict(value[field].encode("ascii"))) != value[field].encode(
            "ascii"
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_CANONICAL_FIELDS_REQUIRED")
    return value, expiry


def _entry_cancel_predecessor_data(
    value: dict[str, Any], primary: DispatchRecord, record: DispatchRecord
) -> None:
    previous_json = value.get("previous_cancel_json")
    if record.key.attempt:
        if type(previous_json) is not str:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_PREVIOUS_NOT_SENT_REFERENCE_REQUIRED")
        previous = DispatchRecord.from_body(loads_strict(previous_json.encode("ascii")))
        if (
            previous.key
            != DispatchKey(
                primary.key.intent_id, DispatchPurpose.CANCEL_ENTRY, record.key.attempt - 1, 0
            )
            or previous.scope != primary.scope
            or previous.instrument != primary.instrument
            or previous.family != primary.family
            or previous.origin is not GateOrigin.SYSTEM
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_PREVIOUS_NOT_SENT_OWNER_CHANGED")
    elif previous_json is not None:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_FIRST_ATTEMPT_HAS_NO_PREDECESSOR")


def _entry_cancel_outcome_data(value: dict[str, Any]) -> None:
    if value["phase"] == "PROTECTION_OUTCOME":
        text_outcome = value["outcome_json"]
        if type(text_outcome) is not str:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_CLOSED_OUTCOME_REQUIRED")
        outcome = loads_strict(text_outcome.encode("ascii"))
        if (
            not isinstance(outcome, dict)
            or set(outcome)
            != {
                "publication_id",
                "saved_event_id",
                "saved_sequence",
                "transition_sha256",
                "primary_order_json",
            }
            or canonical_bytes(outcome) != text_outcome.encode("ascii")
            or type(outcome["saved_sequence"]) is not int
            or outcome["saved_sequence"] < 0
            or outcome["primary_order_json"] != value["current_order_json"]
            or any(
                type(outcome[field]) is not str
                for field in ("publication_id", "saved_event_id", "transition_sha256")
            )
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_OUTCOME_FIELDS_REQUIRED")


def native_entry_cancel_data(
    text: str,
) -> tuple[dict[str, Any], DispatchRecord, OrderRecord, OrderRecord, CancelRequest, DispatchRecord]:
    """Closed zero-fill cancel DATA; no Task, caller, currentness or FULL authority."""
    value, expiry = _entry_cancel_document(text)
    primary = DispatchRecord.from_body(loads_strict(value["primary_json"].encode("ascii")))
    initial = TypeAdapter(OrderRecord).validate_json(value["initial_order_json"], strict=True)
    current = TypeAdapter(OrderRecord).validate_json(value["current_order_json"], strict=True)
    request = TypeAdapter(CancelRequest).validate_json(value["request_json"], strict=True)
    record = DispatchRecord.from_body(loads_strict(value["record_json"].encode("ascii")))

    def identity(order: OrderRecord) -> tuple[object, ...]:
        return (
            order.scope,
            order.key,
            order.family,
            order.client_id,
            order.order_id,
            order.quantity,
            order.cumulative_quantity,
        )

    if (
        primary.key.purpose is not DispatchPurpose.PRIMARY
        or primary.scope.book is not RiskBook.PAPER
        or primary.client_id != initial.client_id
        or initial.scope != primary.scope
        or initial.key != primary.instrument
        or initial.family != primary.family
        or initial.state
        not in ({OrderState.ACKED, OrderState.PARTIALLY_FILLED} if expiry else {OrderState.ACKED})
        or (not expiry and initial.cumulative_quantity != 0)
        or (expiry and not 0 <= initial.cumulative_quantity < initial.quantity)
        or initial.order_id is None
        or identity(current) != identity(initial)
        or current.state
        not in (
            {OrderState.CANCELED}
            if value["phase"] == "PROTECTION_OUTCOME"
            else ({OrderState.ACKED, OrderState.PARTIALLY_FILLED} if expiry else {OrderState.ACKED})
        )
        or record.key.intent_id != primary.key.intent_id
        or record.key.purpose is not DispatchPurpose.CANCEL_ENTRY
        or record.key.slice != 0
        or record.scope != primary.scope
        or record.instrument != primary.instrument
        or record.family != primary.family
        or record.origin is not GateOrigin.SYSTEM
        or record.trade_id is not None
        or not record.safety_exit
        or record.reduce_only
        or any(
            item is not None
            for item in (record.kind, record.client_id, record.side, record.quantity)
        )
        or request.dispatch_key != record.key
        or request.scope != primary.scope
        or request.key != primary.instrument
        or request.store is not OrderStore.ORDER
        or request.client_id != primary.client_id
        or request.venue_order_id is not None
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_EXACT_OWN_ZERO_FILL_TARGET_REQUIRED")
    _entry_cancel_predecessor_data(value, primary, record)
    if expiry:
        _entry_cancel_expiry_data(value, primary)
        original_cap = value.get("cancel_handoff_mono_ns")
        if original_cap is not None and (
            type(original_cap) is not int
            or original_cap <= value["expiry_observed_mono_ns"]
            or original_cap >= record.horizon_local_ns
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_CAP_CHANGED")
    wire = decode(WriteRequest, record.canonical_request)
    if (
        wire.params.get("origClientOrderId") != primary.client_id
        or wire.params.get("symbol") != primary.instrument.symbol
        or "orderId" in wire.params
        or wire.envelope is not None
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_CANONICAL_WIRE_REQUIRED")
    _entry_cancel_outcome_data(value)
    return value, primary, initial, current, request, record


def _entry_cancel_handoff_data(
    data: dict[str, Any],
    record: DispatchRecord,
    machine: NativePaperMachineSnapshot,
    phase: NativePaperSystemPhase,
) -> None:
    if phase in {NativePaperSystemPhase.TX1, NativePaperSystemPhase.TX2} and (
        data["format"] == "trader.native-paper-entry-cancel-origin.v2"
        and type(data.get("cancel_handoff_mono_ns")) is not int
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_LEGACY_CAP_UNKNOWN_FOR_SEND")
    if phase is NativePaperSystemPhase.TX1 and record.key.attempt:
        previous = DispatchRecord.from_body(
            loads_strict(data["previous_cancel_json"].encode("ascii"))
        )
        if (
            dict(machine.dispatches).get(previous.key) != data["previous_cancel_json"]
            or dict(machine.dispatch_states).get(previous.key) != "NOT_SENT"
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_NEW_DECISION_REQUIRES_ACTUAL_NOT_SENT")


def _prepare_entry_cancel_system(
    captured: _NativePaperSystemInput,
    machine: NativePaperMachineSnapshot,
) -> PaperSystemCalculation:
    data, primary, _initial, current, _request, record = native_entry_cancel_data(
        captured.origin_json
    )
    if (
        record != captured.record
        or data["phase"] != captured.phase.value
        or dict(machine.dispatches).get(primary.key) != data["primary_json"]
        or (
            captured.phase is not NativePaperSystemPhase.O2
            and dict(machine.orders).get(primary.key) != data["current_order_json"]
        )
    ):
        raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_MACHINE_TARGET_REQUIRED")
    old = dict(machine.dispatches).get(record.key)
    state = dict(machine.dispatch_states).get(record.key)
    if old is not None and old != data["record_json"]:
        raise InvalidCommit("PAPER_ENTRY_CANCEL_IMMUTABLE_DISPATCH_CHANGED")
    phase, evidence = captured.phase, captured.evidence
    _entry_cancel_handoff_data(data, record, machine, phase)
    if phase is NativePaperSystemPhase.TX1:
        if evidence is not None or captured.outcome is not None:
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_TX1_REQUIRED")
        applied = old is None
    elif phase is NativePaperSystemPhase.TX2:
        if (
            old is None
            or state not in {"CREATED", "SENT"}
            or type(evidence) is not LocalEvidence
            or evidence.action is not LocalAction.TX2_COMMITTED
            or captured.outcome is not None
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_TX2_REQUIRED")
        applied = state == "CREATED"
    elif phase is NativePaperSystemPhase.O2:
        if (
            old is None
            or state not in {"CREATED", "NOT_SENT"}
            or type(evidence) is not LocalEvidence
            or evidence.action not in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
            or captured.outcome is not None
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_O2_REQUIRED")
        applied = state == "CREATED"
    else:
        if (
            old is None
            or state not in {"SENT", "OUTCOME"}
            or evidence is not None
            or captured.outcome is None
            or current.state is not OrderState.CANCELED
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ACTUAL_QUERY_OUTCOME_REQUIRED")
        if (
            _system_actor_operation("_system_outcome_json", captured)(captured)
            != data["outcome_json"]
        ):
            raise InvalidCommit("PAPER_ENTRY_CANCEL_ORIGINAL_OUTCOME_CHANGED")
        applied = state == "SENT"
    return PaperSystemCalculation(
        before=captured.root,
        record=captured.record,
        phase=phase,
        evidence=evidence,
        origin_json=captured.origin_json,
        outcome_json=data["outcome_json"],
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
    lock: Lock
    markers: tuple[str, ...] = ()
    body_error: BaseException | None = None
    work: NativePaperWork | None = None


def native_paper_machine_snapshot_type() -> type[NativePaperMachineSnapshot]:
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
    # DECODE-RESTORE-ONCE-20261122: the decode this constructor validates below, kept for the
    # one repository constructor that consumes these exact bytes (it decoded them again).
    financial: NativeFinancialState = dataclass_field(init=False, repr=False, compare=False)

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
        object.__setattr__(self, "financial", restored.financial)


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

    def __init__(
        self,
        work: NativePaperWork,
        capture: _WorkCapture,
        calculation: NativePaperCalculation,
        writer: object,
        publication_id: str,
        *,
        seal: object | None = None,
    ) -> None:
        del seal  # Temporary compatibility keyword; grants no authority.
        if (
            type(work) is not NativePaperWork
            or type(calculation)
            not in (
                PaperDecisionCalculation,
                PaperExpiryCalculation,
                PaperStateCalculation,
                PaperEntryCalculation,
            )
            or type(capture) is not _WorkCapture
            or work._capture is not capture  # noqa: SLF001 -- Actual work/receipt join.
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
    return NativePaperPhysicalCommit(work, capture, calculation, writer, publication_id)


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
        seal: object | None = None,
    ) -> None:
        del seal  # Temporary compatibility keyword; grants no authority.
        if (
            type(work) is not NativePaperWork
            or type(capture) is not _WorkCapture
            or type(calculation) not in (PaperJournalCalculation, PaperObservedCalculation)
            or type(machine) is not NativePaperMachineSnapshot
            or (source is not None and type(source) is not NativePaperSourceV2)
        ):
            raise InvalidCommit("native PAPER exact JOURNAL physical receipt required")
        digest = capture.risk_digest if calculation.step is None else body_digest(calculation.step)
        if (
            work._capture is not capture  # noqa: SLF001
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
        ):
            object.__setattr__(self, name, value)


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
        seal: object | None = None,
    ) -> None:
        del seal  # Temporary compatibility keyword; grants no authority.
        if (
            type(work) is not NativePaperWork
            or type(capture) is not _WorkCapture
            or type(calculation) is not PaperSystemCalculation
            or type(machine) is not NativePaperMachineSnapshot
            or (source is not None and type(source) is not NativePaperSourceV2)
        ):
            raise InvalidCommit("PAPER_SYSTEM_EXACT_PHYSICAL_RECEIPT_REQUIRED")
        if (
            capture.kind is not NativePaperWorkKind.SYSTEM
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
        ):
            object.__setattr__(self, name, value)

    def check(self, work: NativePaperWork) -> None:
        """Check immutable past FULL joins; actual Store registry proves issuance."""
        if type(self) is not NativePaperSystemCommitReceipt or type(work) is not NativePaperWork:
            raise InvalidCommit("PAPER_SYSTEM_EXACT_PHYSICAL_RECEIPT_REQUIRED")
        capture = work._capture  # noqa: SLF001 -- Original registered capture.
        if (
            self.work is not work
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


def native_paper_system_commit_type() -> type[NativePaperSystemCommitReceipt]:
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
    _issuer: _NativePaperIssuer

    def __init__(self, source: object) -> None:
        writer = getattr(source, "owner", None)
        methods = (
            ("_restore", "restore_native_risk"),
            ("_publish", "_publish_native_decision"),
            ("_bind", "_bind_native_owner"),
            ("_verify", "_verify_native_owner"),
            ("_current", "_current_native_work"),
            ("_capture", "_capture_native_work"),
            ("_committed", "_verify_native_commit"),
            ("_retire", "_retire_native_commit"),
            ("_returned", "_verify_native_return"),
            ("_configuration_read", "_configuration_read_observation"),
        )
        for target, name in methods:
            object.__setattr__(self, target, getattr(source, name))
        for name, value in (
            ("_source", source),
            ("_writer", writer),
            ("_clock", getattr(writer, "clock", None)),
            ("_financial", getattr(source, "financial", None)),
            ("_policy", getattr(getattr(source, "financial", None), "policy", None)),
            ("_settings", getattr(writer, "settings", None)),
            ("_schema", getattr(writer, "schema", None)),
            ("_issuer", _make_native_paper_issuer()),
        ):
            object.__setattr__(self, name, value)

    def check_metadata(self) -> None:
        if getattr(self._writer, "closed", True) is not False:
            raise InvalidCommit("native PAPER backend is closed")

    def verify_physical(
        self,
        work: NativePaperWork | NativePaperConfigurationWork,
        receipt: NativePaperPhysicalCommit
        | NativePaperJournalPhysicalCommit
        | NativePaperSystemCommitReceipt
        | NativePaperConfigurationCommit,
    ) -> None:
        # Actual Store committed-FULL authority, also after observer withdrawal.
        self._committed(work, receipt)

    def configuration_observation(self, work: NativePaperWork) -> object | None:
        self.check_metadata()
        return self._configuration_read(work)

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
        with financial_job_scope():
            self.check_metadata()
            work.check(caller=False)
            self._verify()
            result = self._publish(work)
            self._verify()
            self.check_metadata()
            return result


_NATIVE_PAPER_BACKEND_LOCK = Lock()


def _issue_native_paper_backend(source: object) -> NativePaperBackend:
    """Bind one backend per Store, including concurrent first callers."""
    with _NATIVE_PAPER_BACKEND_LOCK:
        backend = getattr(source, "_native_backend", None)
        if backend is None:
            backend = NativePaperBackend(source)
            setattr(source, "_native_backend", backend)  # noqa: B010 -- Existing Store cache.
        return cast("NativePaperBackend", backend)


@dataclass(frozen=True, slots=True, init=False)
class NativePaperPublisher:
    """Exact retained service methods, not an arbitrary asynchronous publication port."""

    _publish: Callable[[NativePaperWork], Awaitable[NativePaperPublicationCalculation]]
    _capture: Callable[[NativePaperWork], Awaitable[NativePaperSourceV2]]
    _retire: Callable[[], Awaitable[None]]
    _source: object
    _repository: NativePaperRiskRepository
    _backend: NativePaperBackend
    _configuration: (
        Callable[[NativePaperConfigurationWork], Awaitable[NativePaperConfigurationResult]] | None
    )

    def __init__(
        self,
        publish: Callable[[NativePaperWork], Awaitable[NativePaperPublicationCalculation]],
        capture: Callable[[NativePaperWork], Awaitable[NativePaperSourceV2]],
        retire: Callable[[], Awaitable[None]],
        repository: NativePaperRiskRepository,
        backend: NativePaperBackend,
        *,
        seal: object | None = None,
        configuration: Callable[
            [NativePaperConfigurationWork], Awaitable[NativePaperConfigurationResult]
        ]
        | None = None,
    ) -> None:
        del seal  # Temporary compatibility keyword; grants no authority.
        operations = (publish, capture, retire)
        if configuration is not None and (
            not isinstance(configuration, MethodType)
            or not isinstance(publish, MethodType)
            or configuration.__self__ is not publish.__self__
        ):
            raise InvalidCommit("native configuration requires the same retained publisher")
        if any(not isinstance(op, MethodType) for op in operations):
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
            ("_configuration", configuration),
        ):
            object.__setattr__(self, name, value)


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
    risk_digest: str
    before: _Root
    task: asyncio.Task[object]
    backend: NativePaperBackend
    configuration: object
    publisher: NativePaperPublisher | None
    clock: object
    controller: OwnedClockController
    expected: AdmissionStamp
    unit_json: bytes | None
    kind: NativePaperWorkKind
    expiry: _ExpiryCut | None
    initial_state: object | None
    entry: object | None
    journal: object | None
    journal_owners: tuple[object, ...]
    read_deadline_ns: int | None
    deadline_ns: int | None
    system: object | None = None
    system_owners: tuple[object, ...] = ()
    system_execution: tuple[object, ...] | None = None
    operating_state: object | None = None
    operating_deadline_ns: int | None = None
    operating_execution: tuple[object, ...] | None = None

    @property
    def registry(self) -> dict[NativePaperWork, _WorkCapture]:
        """Plain compatibility alias for Store consumers until S11."""
        return self.owner._works  # noqa: SLF001 -- Existing physical-work retention.


_SYSTEM_EXECUTION_WIDTH: Final = 9


_SYSTEM_WORK: ContextVar[NativePaperWork | None] = ContextVar(
    "native_paper_system_work", default=None
)


def _system_runtime_owner(captured: object, runtime: object) -> None:
    """The actor's actual runtime and repository remain the physical execution owner."""
    system = cast("_NativePaperSystemInput", captured)
    actor = system.actor()
    if actor is None:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_ACTOR_REQUIRED")
    owner = _system_actor_operation("_cleanup_owned", system)(actor)
    if owner.runtime is not runtime or owner.repository is not system.repository:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_RUNTIME_REQUIRED")


def _system_execution_current(work: NativePaperWork) -> tuple[object, ...]:
    """Actual pending physical execution, never authority from copied Context alone."""
    captured = work._capture  # noqa: SLF001 -- Original issued work/physical execution custody.
    execution = captured.system_execution
    if captured.kind is not NativePaperWorkKind.SYSTEM or execution is None:
        raise InvalidCommit("PAPER_SYSTEM_ISSUED_EXECUTION_REQUIRED")
    runtime, job, future, pool, retained, writer_pool, writer_thread, retained_id, writer_id = cast(
        "tuple[Any, ...]", execution
    )
    _system_runtime_owner(captured.system, runtime)
    writer = captured.backend._writer  # noqa: SLF001 -- Original issued work/physical execution custody.
    if (
        getattr(runtime, "_job", None) is not job
        or getattr(runtime, "_writer", None) is not writer
        or getattr(job, "_native", None) is not future
        or getattr(job, "_pool", None) is not pool
        or future is None
        or future.done()
        or not future.running()
        or getattr(writer, "_executor", None) is not writer_pool
        or retained not in getattr(pool, "_threads", ())
        or writer_thread not in getattr(writer_pool, "_threads", ())
        or type(retained_id) is not int
        or type(writer_id) is not int
        or get_ident() not in (retained_id, writer_id)
        or not (
            (get_ident() == retained_id and current_thread() is retained)
            or (get_ident() == writer_id and current_thread() is writer_thread)
        )
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PHYSICAL_EXECUTION_CHANGED")
    return execution


def _bind_system_execution(work: NativePaperWork, runtime: object) -> None:
    work.check(caller=True)
    captured = work._capture  # noqa: SLF001 -- Original issued work/physical execution custody.
    if captured.kind is not NativePaperWorkKind.SYSTEM or captured.system_execution is not None:
        raise InvalidCommit("PAPER_SYSTEM_EXECUTION_BOUND_ONCE")
    _system_runtime_owner(captured.system, runtime)
    execution = cast("Any", runtime)._capture_system_execution()  # noqa: SLF001 -- Actual in-flight runtime job.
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
        or getattr(runtime, "_job", None) is not execution[1]
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_REQUIRED")
    replacement = replace(captured, system_execution=execution)
    work._capture = replacement  # noqa: SLF001 -- Original issued work/physical execution custody.
    captured.owner._works[work] = replacement  # noqa: SLF001 -- Retain until reap.


def _enter_system_execution(work: NativePaperWork) -> Token[NativePaperWork | None]:
    _system_execution_current(work)
    if _SYSTEM_WORK.get() is not None:
        raise InvalidCommit("PAPER_SYSTEM_EXECUTION_NOT_REENTRANT")
    return _SYSTEM_WORK.set(work)


def _leave_system_execution(token: Token[NativePaperWork | None]) -> None:
    _SYSTEM_WORK.reset(token)


def _require_system_execution(captured: object) -> NativePaperWork:
    work = _SYSTEM_WORK.get()
    if type(work) is not NativePaperWork:
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_WORK_EXECUTION")
    if work._capture.system is not captured:  # noqa: SLF001 -- Same operation's physical execution.
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_WORK_EXECUTION")
    _system_execution_current(work)
    return work


def _make_system_execution_originals() -> tuple[object, Callable[[object, str], FunctionType]]:
    """The SYSTEM execution operations by name.

    SIMPLIFY-SELF-TAMPER-FENCES-20261119 (plan slice W2-S08): the former census of classes,
    MROs, namespaces, Code/globals, closures and stdlib aliases (measured on trader-test,
    DIAG-NATIVE-WATCH-3d04dd4d-B: ~0.5 s event-loop blocks per observation in its genexprs) and
    the issued-token check are removed. ``require`` is a plain lookup; the real owner/Task,
    deadline and financial-CAS checks live in the operations themselves.
    """
    namespace = globals()
    operations = {
        name: cast("FunctionType", namespace[name])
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
            "_operating_runtime_operations",
        )
    }
    token = object()

    def require(candidate: object, name: str) -> FunctionType:
        del candidate  # the former issued-token check is a removed self-tamper fence
        result = operations.get(name)
        if result is None:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_OPERATION_REQUIRED")
        return result

    return token, require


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


def _operating_runtime_operations() -> tuple[object, ...]:
    from trader.risk.paper_prepared import (  # noqa: PLC0415 -- Existing Risk module cycle completes before operating work.
        _runtime_capture,
        _runtime_storage,
        _RuntimeMetadata,
    )

    return _RuntimeMetadata, _runtime_capture, _runtime_storage


class NativePaperWork:
    """One actual caller Task/root operation, strongly retained by its native job."""

    def __init__(  # noqa: PLR0913, PLR0915 -- Keep original atomic work capture; distinct SYSTEM retains its physical owners.
        self,
        owner: NativePaperRiskRepository,
        expected: AdmissionStamp,
        unit: PreparedDecision | None,
        *,
        seal: object | None = None,
        expiry: _ExpiryCut | None = None,
        initial_state: object | None = None,
        entry: object | None = None,
        journal: object | None = None,
        system: object | None = None,
        read_deadline_ns: int | None = None,
        operating_state: object | None = None,
        operating_deadline_ns: int | None = None,
    ) -> None:
        del seal  # Temporary compatibility keyword; grants no authority.
        task = asyncio.current_task()
        if (
            task is None
            or type(owner) is not NativePaperRiskRepository
            or type(expected) is not AdmissionStamp
            or expected.book is not RiskBook.PAPER
        ):
            raise InvalidCommit("native PAPER original task operation required")
        _stamp(expected)  # Original strict coordinates; retain original capture identity below.
        # The Root and its durable financial coordinate at ONE moment (never a torn pair).
        before, coordinate = owner._root_and_coordinate()  # noqa: SLF001 -- Exact original native owner/work custody.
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
            or expiry.owner is not owner
            or not same_financial_root(expiry.before, before)
            or expiry.task is not task
            or expiry.controller is not owner._clock_controller  # noqa: SLF001
            or expiry.clock is not owner._store._clock  # noqa: SLF001
            or expiry.configuration is not owner._configuration  # noqa: SLF001
        ):
            raise InvalidCommit("native PAPER expiry requires original issued clock cut")
        current_root = before
        before = before if expiry is None else expiry.before
        if entry is not None:
            from trader.risk.paper_prepared import _check_native_paper_entry  # noqa: PLC0415 -- Closed Risk module cycle completes before entry use.

            loan = _check_native_paper_entry(entry, caller=True)
            if (
                loan.capture.repository is not owner
                or type(loan.capture.root) is not _Root
                or not same_financial_root(loan.capture.root, current_root)
                or loan.capture.coordinate != coordinate
                or loan.capture.task() is not task
                or unit is not None
                or expiry is not None
                or initial_state is not None
            ):
                raise InvalidCommit("native PAPER original entry loan required")
            before = loan.capture.root
        journal_owners: tuple[object, ...] = ()
        if journal is not None:
            captured_journal = _check_native_paper_journal(journal, caller=True)
            journal_actor, journal_engine = captured_journal.actor(), captured_journal.engine()
            if (
                journal_actor is None
                or journal_engine is None
                or captured_journal.repository is not owner
                or not same_financial_root(captured_journal.root, current_root)
                or captured_journal.machine.publication_id != coordinate[1]
                or captured_journal.task() is not task
                or any(value is not None for value in (unit, expiry, initial_state, entry))
            ):
                raise InvalidCommit("PAPER_JOURNAL_SAME_ORIGINAL_WORK_REQUIRED")
            # Strong physical custody is installed before queueing. Global weak
            # issuance values never hold a Task/actor cycle; actual work retains
            # its original actor, Engine and per-record witness through reap.
            journal_owners = (journal_actor, journal_engine, captured_journal.lease)
            before = captured_journal.root
        system_owners: tuple[object, ...] = ()
        if system is not None:
            captured_system = _check_native_paper_system(system, caller=True)
            actor, engine = captured_system.actor(), captured_system.engine()
            if (
                actor is None
                or engine is None
                or captured_system.repository is not owner
                or not same_financial_root(captured_system.root, current_root)
                or captured_system.machine.publication_id != coordinate[1]
                or captured_system.task() is not task
                or any(value is not None for value in (unit, expiry, initial_state, entry, journal))
            ):
                raise InvalidCommit("PAPER_SYSTEM_SAME_ORIGINAL_WORK_REQUIRED")
            system_owners = (actor, engine, captured_system.lease)
            before = captured_system.root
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
        self._read_terminal: asyncio.Future[None] | None = (
            asyncio.get_running_loop().create_future()
            if self._kind is NativePaperWorkKind.READ
            else None
        )
        self._machine_snapshot: NativePaperMachineSnapshot | None = None
        self._expiry = expiry
        if initial_state is not None and (expiry is not None or unit is not None):
            raise InvalidCommit("native PAPER state work cannot alias another operation")
        self._initial_state = initial_state
        self._operating_state = operating_state
        self._operating_deadline_ns = operating_deadline_ns
        self._operating_execution: tuple[object, ...] | None = None
        self._owner, self._before, self._task = owner, before, task
        # The durable financial coordinate (risk digest, machine publication) at issuance: an
        # ECONOMIC or JOURNAL FULL keeps the Root's financial fields but moves this.
        self._coordinate = coordinate
        self._accounted_coordinate: tuple[str, str | None] | None = None
        self._backend, self._config = owner._store, owner._configuration  # noqa: SLF001 -- Exact original native owner/work custody.
        self._clock = owner._store._clock  # noqa: SLF001 -- Exact original native owner/work custody.
        self._controller = owner._clock_controller  # noqa: SLF001 -- Exact original native owner/work custody.
        self._unit_json = (
            None
            if unit is None
            else canonical_bytes(
                loads_strict(
                    _prepared_decision_adapter().dump_json(
                        unit, warnings="error", exclude_computed_fields=True
                    )
                )
            )
        )
        self._unit_decoded: PreparedDecision | None = None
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
        self._expected = expected
        self._capture = _WorkCapture(
            owner=owner,
            risk_digest=owner._digest,  # noqa: SLF001 -- Immutable original predecessor, including unchanged-risk JOURNAL.
            before=before,
            task=task,
            backend=self._backend,
            configuration=self._config,
            publisher=owner._publisher,  # noqa: SLF001 -- Same actual captured native owner.
            clock=self._clock,
            controller=self._controller,
            expected=expected,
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
        )

    async def _wait_read_retired(self, *, deadline_ns: int) -> None:
        """Wait for this READ's actual retirement without collecting its result."""
        terminal = self._read_terminal
        if (
            self._kind is not NativePaperWorkKind.READ
            or terminal is None
            or terminal.get_loop() is not asyncio.get_running_loop()
            or self._task is asyncio.current_task()
            or terminal.cancelled()
        ):
            raise InvalidCommit("native PAPER foreign original READ wait required")
        remaining = deadline_ns - self._controller._clock.monotonic_ns()  # noqa: SLF001 -- Original READ owner's Clock, never a replacement timeout.
        if remaining <= 0:
            raise InvalidCommit("native PAPER original restrictive READ horizon expired")
        async with asyncio.timeout(remaining / 1_000_000_000):
            await asyncio.shield(terminal)
        if self in self._owner._works:  # noqa: SLF001 -- Retirement is the original registry removal, not Future.done.
            raise InvalidCommit("native PAPER original READ retirement still held")

    def _notify_read_retired(self) -> None:
        """Notify only after the original backend retirement and registry removal."""
        terminal = self._read_terminal
        if (
            self._kind is not NativePaperWorkKind.READ
            or terminal is None
            or terminal.get_loop() is not asyncio.get_running_loop()
            or self in self._owner._works  # noqa: SLF001 -- The original owner must already have retired this exact READ.
        ):
            raise InvalidCommit("native PAPER actual READ retirement required")
        if not terminal.done():
            terminal.set_result(None)

    def arm(self, publisher: NativePaperPublisher, deadline_ns: int) -> None:
        self.check(caller=True)
        if (
            publisher is not self._owner._publisher  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or type(deadline_ns) is not int
            or deadline_ns <= 0
            or self._deadline_ns is not None
        ):
            raise InvalidCommit("native PAPER original registered work horizon required once")
        captured = replace(self._capture, deadline_ns=deadline_ns)
        self._deadline_ns, self._capture = deadline_ns, captured
        self._owner._works[self] = captured  # noqa: SLF001 -- Original issued work/Store receipt custody.

    def _bind_operating_execution(self, runtime: object) -> None:
        """Bind one actual pending STATE job on its caller Task."""
        from trader.risk.paper_prepared import _runtime_capture  # noqa: PLC0415 -- Risk-only cycle completes before STATE work.

        self.check(caller=True)
        captured = self._capture
        if (
            captured.kind is not NativePaperWorkKind.STATE
            or captured.operating_state is None
            or captured.operating_execution is not None
        ):
            raise InvalidCommit("PAPER_OPERATING_STATE_EXECUTION_BOUND_ONCE")
        actual, _metadata, _storage, *_rest = _runtime_capture(captured.owner)
        if actual is not runtime:
            raise InvalidCommit("PAPER_OPERATING_STATE_ORIGINAL_RUNTIME_REQUIRED")
        execution = cast("Any", runtime)._capture_system_execution()  # noqa: SLF001 -- Actual bound runtime job capture.
        if (
            type(execution) is not tuple
            or len(execution) != _SYSTEM_EXECUTION_WIDTH
            or execution[0] is not runtime
            or getattr(runtime, "_job", None) is not execution[1]
        ):
            raise InvalidCommit("PAPER_OPERATING_STATE_ORIGINAL_EXECUTION_REQUIRED")
        replacement = replace(captured, operating_execution=execution)
        self._operating_execution, self._capture = execution, replacement
        captured.owner._works[self] = replacement  # noqa: SLF001 -- Retain physical work until reap.

    def _operating_execution_current(self) -> None:
        """Consume STATE only on its retained worker or same Writer thread."""
        captured = self._capture
        execution = captured.operating_execution
        if (
            captured.kind is not NativePaperWorkKind.STATE
            or captured.operating_state is None
            or type(execution) is not tuple
            or len(execution) != _SYSTEM_EXECUTION_WIDTH
        ):
            raise InvalidCommit("PAPER_OPERATING_STATE_ISSUED_EXECUTION_REQUIRED")
        runtime, job, future, pool, retained, writer_pool, writer_thread, retained_id, writer_id = (
            cast("tuple[Any, ...]", execution)
        )
        writer = captured.backend._writer  # noqa: SLF001 -- Same physical Store/Writer.
        if (
            getattr(runtime, "_closed", None) is not False
            or getattr(runtime, "repository", None) is not captured.owner
            or getattr(runtime, "_backend", None) is not captured.backend
            or getattr(runtime, "_job", None) is not job
            or getattr(runtime, "_writer", None) is not writer
            or getattr(job, "_native", None) is not future
            or getattr(job, "_pool", None) is not pool
            or future is None
            or future.done()
            or not future.running()
            or getattr(writer, "_executor", None) is not writer_pool
            or retained not in getattr(pool, "_threads", ())
            or writer_thread not in getattr(writer_pool, "_threads", ())
            or type(retained_id) is not int
            or type(writer_id) is not int
            or get_ident() not in (retained_id, writer_id)
            or not (
                (get_ident() == retained_id and current_thread() is retained)
                or (get_ident() == writer_id and current_thread() is writer_thread)
            )
        ):
            raise InvalidCommit("PAPER_OPERATING_STATE_PHYSICAL_EXECUTION_CHANGED")

    def entry(self, *, caller: bool) -> _EntryLoan:
        from trader.risk.paper_prepared import _check_native_paper_entry  # noqa: PLC0415 -- Original Risk-only closed loan registry.

        return _check_native_paper_entry(
            self._capture.entry, caller=caller, current=self._accounted_root is None
        )

    def unit(self) -> PreparedDecision | DecisionReceipt:
        if self._kind is NativePaperWorkKind.ENTRY:
            return self.entry(caller=False).capture.known
        if self._unit_json is None:
            raise InvalidCommit("native PAPER source read is not a decision")
        # DECODE-ONCE-PER-WORK-20261121 (measured DIAG-DCOMMIT-8cda3c8d-B: a decision commit
        # decoded these immutable bytes three times, 350-400 ms each on the router): the
        # issued unit bytes are decoded and validated once; later readers share that result.
        decoded = self._unit_decoded
        if decoded is None:
            decoded = _prepared_decision_adapter().validate_json(self._unit_json, strict=True)
            self._unit_decoded = decoded
        return decoded

    def _check_lifetime(self, *, caller: bool) -> _Root:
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

        return owner._capture_root()  # noqa: SLF001 -- Read the current Root only after full lifetime/horizon checks.

    def coordinate_moved(self) -> bool:
        """Whether the owner's durable financial coordinate moved since this Work's issuance
        (or since its own accounted FULL). A clock, market or quality publication never moves
        it; an ECONOMIC or JOURNAL FULL does even when the Root's financial fields stay."""
        expected = self._coordinate if self._accounted_root is None else self._accounted_coordinate
        return self._owner._financial_coordinate() != expected  # noqa: SLF001 -- Same issued owner.

    def check(self, *, caller: bool) -> None:
        """Refuse a real financial race, never a volatile publication.

        The current Root must carry the financial content (head, books, receipts, contexts,
        records) of this Work's predecessor, or of its own accounted FULL. A non-READ Work also
        requires its durable financial coordinate unchanged; a DECISION's coordinate is judged
        by the Writer (a moved coordinate there is a no-effect Stale, not a revocation).
        """
        current = NativePaperWork._check_lifetime(self, caller=caller)
        expected = self._before if self._accounted_root is None else self._accounted_root
        if (
            type(current) is not _Root
            or type(expected) is not _Root
            or not same_financial_root(current, expected)
            or (
                self._kind is not NativePaperWorkKind.READ
                and (
                    self._kind is not NativePaperWorkKind.DECISION
                    or self._accounted_root is not None
                )
                and NativePaperWork.coordinate_moved(self)
            )
        ):
            raise InvalidCommit("native PAPER operation lifetime/root/task changed")

    def check_returned(
        self, result: NativePaperPublicationResult | NativePaperSourceV2, *, caller: bool
    ) -> None:
        """Authenticate an actual Store return; never grants permission to write."""
        self._backend.check_metadata()
        self._backend._returned(self, result)  # noqa: SLF001 -- Authenticate actual Store return before accepting result DATA.
        NativePaperWork.check(self, caller=caller)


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
        # DECODE-RESTORE-ONCE-20261122 (measured DIAG-SERVICE-032eca53-B, trader-test, the
        # default-service reopen): decoding these bytes again here took 3904 ms of the 30000 ms
        # start bound, outside the restore job's replay scope (two full decision-context
        # replays). NativePaperRestoreData validated exactly these bytes in that job (and the
        # graph snapshot before it); its decode is reused, never shared with another holder.
        financial = capture.financial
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
        self._closed = False
        self._works: dict[NativePaperWork, _WorkCapture] = {}
        self._expiry_cuts: dict[_ExpiryCut, None] = {}
        self._query_dispositions: dict[object, _QueryDisposition] = {}
        store._bind(self, store)  # noqa: SLF001 -- Exact original native owner/work custody.

    @property
    def _original_publisher(self) -> NativePaperPublisher | None:
        """Plain compatibility alias for prepared/configuration consumers."""
        return self._publisher

    @staticmethod
    def _current(root: _Root, book: RiskBook) -> AdmissionStamp:
        return MemoryRiskRepository._current(root, book)  # noqa: SLF001 -- Original metadata.

    def _capture_root(self) -> _Root:
        with self._publication:
            return self._root

    def _financial_coordinate(self) -> tuple[str, str | None]:
        """The durable financial coordinate: the risk digest and the machine publication.

        Every financial FULL (risk, journal or economic) moves it; a clock, market or quality
        publication never does. Scalar DATA: it grants nothing. Read under the publication
        lock, the same lock every accounting install holds, so the pair is never torn (no
        caller holds that lock: it is not reentrant).
        """
        with self._publication:
            return self._coordinate_locked()

    def _root_and_coordinate(self) -> tuple[_Root, tuple[str, str | None]]:
        """The current Root and its durable financial coordinate, read at ONE moment under the
        publication lock: an accounting install on the Writer thread cannot pair a Root from
        before a fill with a coordinate from after it."""
        with self._publication:
            return self._root, self._coordinate_locked()

    def _coordinate_locked(self) -> tuple[str, str | None]:
        machine = self._machine_snapshot
        return self._digest, None if machine is None else machine.publication_id

    def bind_publisher(self, publisher: NativePaperPublisher) -> None:
        if (
            self._closed
            or self._publisher is not None
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("native PAPER publisher is bound once")
        if publisher._repository is not self or publisher._backend is not self._store:  # noqa: SLF001 -- Bind real construction joins once.
            raise InvalidCommit("native PAPER publisher belongs to another repository")
        self._publisher = publisher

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
        self._store.check_metadata()
        with self._publication:
            value = self._machine_snapshot
            if type(value) is not NativePaperMachineSnapshot or value.risk_digest != self._digest:
                raise InvalidCommit("native PAPER complete machine checkpoint unavailable")
            return value

    def lookup(self, request: DecisionRequest) -> DecisionReceipt | None:
        _, key, content = _request(request)
        value = MemoryRiskRepository._find(self._capture_root(), key, content)  # noqa: SLF001 -- Original identity.
        return (
            None if value is None else _receipt(value, state_copy=durable_state, shared_cash=True)
        )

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
            or work._physical_commit is not receipt  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or receipt.work is not work
            or receipt.writer is not receipt.capture.backend._writer  # noqa: SLF001 -- Original issued work/Store receipt custody.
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
            work._accounted_root = installed  # noqa: SLF001 -- Original issued work/Store receipt custody.
            work._accounted_coordinate = (receipt.digest, machine.publication_id)  # noqa: SLF001 -- Same accounted FULL.

    def _account_economic_physical(self, receipt: object) -> None:
        """Install only an original Store ECONOMIC FULL, without renewing permission."""
        backend = self._store
        # Only this Store's committed-FULL registry verifies the receipt.
        values = cast("Any", backend._source).verify_economic_commit(receipt)  # noqa: SLF001 -- Same physical Store.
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
            # The ECONOMIC receipt carries the committing WriterConnection; the backend keeps
            # its Writer owner, whose own connection that must be.
            or writer is not getattr(backend._writer, "_writer", None)  # noqa: SLF001 -- Same original committed Writer.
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
            # The durable publication coordinate makes repeated accounting idempotent.
            # No receipt-instance registry is needed; an older coordinate still fails CAS.
            if self._digest == digest and self._machine_snapshot == machine:
                return
            latest = self._root
            if (
                self._digest != previous
                or self._machine_snapshot != prior_machine
                or latest.head != before.head
                or latest.books is not before.books
                or latest.receipts is not before.receipts
                or latest.contexts is not before.contexts
                or latest.records is not before.records
            ):
                raise InvalidCommit("native PAPER economic physical predecessor changed")
            # The audited financial risk graph is unchanged (same content); the moved
            # machine publication (the durable financial coordinate) is what invalidates a
            # task-scoped READ/configuration observation taken before this fill
            # (NativePaperConfigurationOwner: read_account_keys, check_executable).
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

    def _account_journal_physical(
        self,
        work: NativePaperWork,
        receipt: NativePaperJournalPhysicalCommit | NativePaperSystemCommitReceipt,
    ) -> None:
        """Install an actual committed machine independently of observer lifetime."""
        system = type(receipt) is NativePaperSystemCommitReceipt
        if (
            type(work) is not NativePaperWork
            or type(receipt)
            not in (NativePaperJournalPhysicalCommit, NativePaperSystemCommitReceipt)
            or (work._kind is NativePaperWorkKind.SYSTEM) != system  # noqa: SLF001 -- Exact original receipt/work variant.
        ):
            raise InvalidCommit("native PAPER exact JOURNAL accounting receipt required")
        capture = work._capture  # noqa: SLF001
        if (
            receipt.work is not work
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
            work._accounted_root = installed  # noqa: SLF001 -- Actual registered FULL, not observer success.
            work._accounted_coordinate = (receipt.digest, machine.publication_id)  # noqa: SLF001 -- Same accounted FULL.

    def _retire_journal_physical(
        self,
        work: NativePaperWork,
        receipt: NativePaperJournalPhysicalCommit | NativePaperSystemCommitReceipt,
    ) -> None:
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

    def _retire_accounted_work(self, *, read_only: bool = False) -> None:  # noqa: C901, PLR0912 -- Separate actual machine receipt variants; original financial retirement retained verbatim.
        """Only the service calls this after its real retained worker reaped."""
        for work in tuple(self._works):
            if read_only and (
                work._kind is not NativePaperWorkKind.READ  # noqa: SLF001 -- Only actual returned READs may precede the protection-child join.
                or work._physical_result is None  # noqa: SLF001 -- A failed/unreturned READ keeps its registered debt and pending terminal.
                or work._physical_commit is not None  # noqa: SLF001 -- Financial retirement remains in the unchanged full pass.
            ):
                continue
            receipt = work._physical_commit  # noqa: SLF001 -- Original issued work/Store receipt custody.
            if type(receipt) is NativePaperSystemCommitReceipt:
                _retire_native_paper_system(self, work, receipt)
            elif type(receipt) is NativePaperJournalPhysicalCommit:
                _retire_native_paper_journal(self, work, receipt)
            elif receipt is not None:
                if work._accounted_root is None:  # noqa: SLF001 -- Original issued work/Store receipt custody.
                    self._account_physical(work, cast("NativePaperPhysicalCommit", receipt))
                if receipt.work is not work or receipt.calculation.after is None:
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
                if work._kind is NativePaperWorkKind.READ:  # noqa: SLF001 -- This notification follows the actual late READ retirement only.
                    work._notify_read_retired()  # noqa: SLF001 -- Same loop owner after backend retirement and registry removal.
            elif isinstance(work._capture.journal, _NativePaperQueryInput):  # noqa: SLF001 -- Actual failed QUERY work held until the physical publisher join.
                # The original Writer records ROLLED_BACK only after its transaction exits.
                # This method runs after Runtime joins the actual retained publisher pool.
                captured = work._capture.journal  # noqa: SLF001 -- Same actual work's captured QUERY loan.
                cell = self._query_dispositions.get(captured.lease)
                if cell is None:
                    continue
                with cell.lock:
                    rolled_back = (
                        cell.work is work
                        and cell.markers == ("ENTERED", "ROLLED_BACK")
                        and cell.body_error is not None
                    )
                if rolled_back:
                    # No Store return/receipt was produced: its success-retirement API
                    # cannot be used for this actual rolled-back transaction.
                    _finish_native_paper_journal(captured)
                    del self._works[work]

        if not read_only:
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
        backend = self._store
        work = NativePaperWork(self, unit.expected, unit)
        self._works[work] = work._capture  # noqa: SLF001 -- Original issued work/Store receipt custody.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Exact original native owner/work custody.
            backend._returned(work, result)  # noqa: SLF001 -- Original registered work/physical Store proof.
            NativePaperWork.check_returned(work, result, caller=True)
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
        captured = _check_native_paper_journal(journal, caller=True)
        publisher = self._publisher
        if (
            captured.repository is not self
            or self._closed
            or self._works
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("native PAPER actual JOURNAL publisher is unavailable")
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
            journal=journal,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Actual owner-issued work before native queue.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Existing retained native publication job.
            backend._returned(work, result)  # noqa: SLF001 -- Real original Store return registry.
            work.check(caller=True)
            backend._current(work)  # noqa: SLF001
            if type(result) is not PaperJournalCalculation or result.before is not captured.root:
                raise InvalidCommit("native PAPER original JOURNAL result required")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
            receipt = work._physical_commit  # noqa: SLF001
            if result.applied:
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
        source, _operations = _observed_source(self)
        members = cast("_NativePaperObservationSource", source).primary_observation_capture(
            self, reception, caller=True
        )
        kind = native_paper_observed_input_type()
        if type(members) is not tuple or len(members) != len(kind.__annotations__):
            raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_SOURCE_CAPTURE_REQUIRED")
        captured = kind(*members)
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
        if (
            self._clock_controller._clock.monotonic_ns() >= captured.deadline_ns  # noqa: SLF001 -- Original captured owner Clock, never a renewed operation window.
        ):
            raise InvalidCommit("native PAPER original JOURNAL horizon expired before queue")
        backend = self._store
        work = NativePaperWork(
            self,
            self._current(captured.root, RiskBook.PAPER),
            None,
            journal=journal,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Actual owner-issued work before native queue.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Existing retained native publication job.
            backend._returned(work, result)  # noqa: SLF001 -- Real original Store return registry.
            work.check(caller=True)
            backend._current(work)  # noqa: SLF001
            if type(result) is not PaperObservedCalculation or result.before is not captured.root:
                raise InvalidCommit("native PAPER original JOURNAL result required")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
            receipt = work._physical_commit  # noqa: SLF001
            if result.applied:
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

    async def commit_primary_query_async(self: NativePaperRiskRepository, handle: object) -> bool:
        source, _operations = _observed_source(self)
        members = cast("_NativePaperObservationSource", source).primary_query_capture(
            self, handle, caller=True
        )
        kind = native_paper_query_input_type()
        if type(members) is not tuple or len(members) != len(kind.__annotations__):
            raise InvalidCommit("PAPER_PRIMARY_ORIGINAL_SOURCE_CAPTURE_REQUIRED")
        captured = kind(*members)
        _check_native_paper_query(captured, caller=True)
        if handle in self._query_dispositions:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ONCE_DISPOSITION_REQUIRED")
        disposition = _QueryDisposition(captured, Lock())
        self._query_dispositions[handle] = disposition
        journal = captured
        publisher = self._publisher
        if (
            captured.repository is not self
            or self._closed
            or self._works
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("native PAPER actual JOURNAL publisher is unavailable")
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
            journal=journal,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Actual owner-issued work before native queue.
        disposition.work = work
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Existing retained native publication job.
            backend._returned(work, result)  # noqa: SLF001 -- Real original Store return registry.
            work.check(caller=True)
            backend._current(work)  # noqa: SLF001
            if type(result) is not PaperObservedCalculation or result.before is not captured.root:
                raise InvalidCommit("native PAPER original JOURNAL result required")  # noqa: TRY301 -- Preserve one actual physical-retirement failure boundary.
            receipt = work._physical_commit  # noqa: SLF001
            if result.applied:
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

    def _query_disposition_cell(self, handle: object) -> _QueryDisposition | None:
        cell = self._query_dispositions.get(handle)
        if cell is None:
            return None
        captured = cell.captured
        if captured.repository is not self or captured.lease is not handle:
            raise InvalidCommit("PAPER_PRIMARY_QUERY_DISPOSITION_OWNER_REQUIRED")
        source, _methods = _observed_source(self)
        cast("_NativePaperObservationSource", source).check_primary_query_capture(
            self,
            handle,
            tuple(getattr(captured, name) for name in type(captured).__annotations__),
            caller=False,
            current=False,
        )
        return cell

    def primary_query_disposition(self, handle: object) -> PaperPrimaryQueryDisposition | None:
        cell = _query_disposition_cell(self, handle)
        if cell is None:
            return None
        with cell.lock:
            return PaperPrimaryQueryDisposition(
                cell.markers, cell.body_error, cell.work is not None
            )

    def release_primary_query_disposition(self: NativePaperRiskRepository, handle: object) -> None:
        cell = _query_disposition_cell(self, handle)
        if cell is None:
            return
        if any(work is cell.work for work in self._works):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_PHYSICAL_REAP_REQUIRED")
        captured = cell.captured
        source, _methods = _observed_source(self)
        cast("_NativePaperObservationSource", source).check_primary_query_capture(
            self,
            handle,
            tuple(getattr(captured, name) for name in type(captured).__annotations__),
            caller=True,
            current=False,
        )
        if not captured.retired:
            _finish_native_paper_journal(captured)
        del self._query_dispositions[handle]

    async def commit_system_async(self, system: object) -> bool:
        """Retain the actual no-order SYSTEM FULL through the existing publisher."""
        captured = _check_native_paper_system(system, caller=True)
        publisher = self._publisher
        if (
            captured.repository is not self
            or self._closed
            or self._works
            or type(publisher) is not NativePaperPublisher
        ):
            raise InvalidCommit("PAPER_SYSTEM_ACTUAL_PUBLISHER_UNAVAILABLE")
        now = self._clock_controller._clock.monotonic_ns()  # noqa: SLF001 -- Same captured original owner Clock.
        if type(now) is not int or now < 0:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CLOCK_REQUIRED")
        if now >= captured.deadline_ns:
            document = loads_strict(captured.origin_json.encode("ascii"))
            if not (
                captured.phase is NativePaperSystemPhase.PROTECTION_OUTCOME
                and isinstance(document, dict)
                and document.get("format")
                in {
                    "trader.native-paper-entry-cancel-origin.v1",
                    "trader.native-paper-entry-cancel-origin.v2",
                }
            ):
                raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_HORIZON_EXPIRED")
            # _check_native_paper_system already checked the actual same-Source
            # physical outcome; validate its closed v2 DATA again, never a new send.
            native_entry_cancel_data(captured.origin_json)
        backend = self._store
        work = NativePaperWork(
            self,
            self._current(captured.root, RiskBook.PAPER),
            None,
            system=system,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Actual owner-issued physical capture before the existing queue.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Original retained publication worker and physical reaper.
            backend._returned(work, result)  # noqa: SLF001 -- Actual backend return registry, never a supplied acknowledgement.
            work.check(caller=True)
            backend._current(work)  # noqa: SLF001
            if type(result) is not PaperSystemCalculation or result.before is not captured.root:
                raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_RESULT_REQUIRED")  # noqa: TRY301 -- Keep original physical retirement failure boundary.
            receipt = work._physical_commit  # noqa: SLF001
            if result.applied:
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
        backend = self._store
        work = NativePaperWork(
            self,
            self._current(self._capture_root(), RiskBook.PAPER),
            None,
            entry=loan,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Original issued work/Store receipt custody.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Exact original native owner/work custody.
            backend._returned(work, result)  # noqa: SLF001 -- Original registered work/physical Store proof.
            work.check(caller=True)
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
        before = self._capture_root()
        task = asyncio.current_task()
        now = RepositoryClock(self).now_utc_ns()
        if now is None:
            return None
        if task is None or not same_financial_root(self._capture_root(), before):
            raise InvalidCommit("native PAPER expiry financial root changed")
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
        self._expiry_cuts[cut] = None
        expected = self._current(before, book)
        work = NativePaperWork(self, expected, None, expiry=cut)
        self._works[work] = work._capture  # noqa: SLF001 -- Same actual issued work registry.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Same native FULL publication path.
            self._store._returned(work, result)  # noqa: SLF001
            work.check(caller=True)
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
        before = self._capture_root()
        work = NativePaperWork(
            self,
            self._current(before, RiskBook.PAPER),
            None,
            operating_state=cut,
            operating_deadline_ns=deadline_ns,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Same original retained work registry.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Original retained worker and STATE FULL algorithm.
            self._store._returned(work, result)  # noqa: SLF001
            work.check(caller=True)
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
        before = self._capture_root()
        work = NativePaperWork(
            self,
            self._current(before, RiskBook.PAPER),
            None,
            initial_state=cut,
        )
        self._works[work] = work._capture  # noqa: SLF001 -- Actual registered physical work.
        try:
            result = await publisher._publish(work)  # noqa: SLF001 -- Original retained worker/FULL.
            self._store._returned(work, result)  # noqa: SLF001
            work.check(caller=True)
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

    async def capture_source_async(  # noqa: C901, PLR0912, PLR0915 -- One original READ cap, non-consuming foreign READ wait and normal physical retirement.
        self, expected: AdmissionStamp, *, deadline_ns: int | None = None
    ) -> NativePaperSourceV2:
        if deadline_ns is not None and (type(deadline_ns) is not int or deadline_ns < 0):
            raise InvalidCommit("native PAPER restrictive READ horizon required")
        configured = self._paper_configurations.get(RiskBook.PAPER)
        if type(configured) is NativePaperConfigurationOwner:
            configured.begin_native_read()
        publisher = self._publisher
        if self._closed or type(publisher) is not NativePaperPublisher:
            raise InvalidCommit("native PAPER source publisher unavailable")
        from trader.risk.paper_prepared import _runtime_processing_wait_ms  # noqa: PLC0415 -- Existing Risk module cycle; use the actual READ policy without entry/configuration facts.

        backend, runtime, loop = self._store, publisher._source, asyncio.get_running_loop()  # noqa: SLF001 -- Actual paired native publisher/Runtime only.
        clock = self._clock_controller._clock  # noqa: SLF001 -- Same actual Core Clock used by the original native READ.

        def current_owner() -> None:
            if (
                self._closed
                or self._publisher is not publisher
                or self._store is not backend
                or publisher._repository is not self  # noqa: SLF001 -- Original paired native publisher custody.
                or publisher._backend is not backend  # noqa: SLF001 -- Original paired native publisher custody.
                or backend._clock is not clock  # noqa: SLF001 -- Preserve the actual Clock domain across waiting.
                or self._clock_controller._clock is not clock  # noqa: SLF001 -- Preserve the actual Clock domain across waiting.
                or getattr(runtime, "repository", None) is not self
                or getattr(runtime, "_backend", None) is not backend
                or getattr(runtime, "_clock", None) is not clock
                or getattr(runtime, "_loop", None) is not loop
                or getattr(runtime, "_closed", True) is not False
            ):
                raise InvalidCommit("native PAPER source publisher unavailable")
            backend.check_metadata()
            _runtime_processing_wait_ms(runtime)

        current_owner()
        now = clock.monotonic_ns()
        bound = now + _runtime_processing_wait_ms(runtime) * 1_000_000
        if deadline_ns is not None:
            bound = min(bound, deadline_ns)
        if now >= bound:
            raise InvalidCommit("native PAPER original restrictive READ horizon expired")
        while self._works:
            if len(self._works) != 1:
                raise InvalidCommit("native PAPER one original READ wait required")
            (previous,) = self._works
            if (
                previous._kind is not NativePaperWorkKind.READ  # noqa: SLF001 -- Wait only for this owner's exact actual READ.
                or previous._owner is not self  # noqa: SLF001 -- Wait only for this owner's exact actual READ.
                or previous._backend is not backend  # noqa: SLF001 -- No foreign backend result or Task is borrowed.
                or previous._clock is not clock  # noqa: SLF001 -- No foreign Clock domain is borrowed.
                or previous._capture.publisher is not publisher  # noqa: SLF001 -- Same original native publication lifetime.
            ):
                raise InvalidCommit("native PAPER source publisher unavailable")
            await previous._wait_read_retired(deadline_ns=bound)  # noqa: SLF001 -- Notification only; the original reader keeps its own result.
            current_owner()
            if clock.monotonic_ns() >= bound:
                raise InvalidCommit("native PAPER original restrictive READ horizon expired")
        current_owner()
        current = self._paper_configurations.get(RiskBook.PAPER)
        if current is not configured and type(current) is NativePaperConfigurationOwner:
            current.begin_native_read()
        # The normal Work constructor captures/checks the actual current stamp
        # and publication after waiting. No foreign READ result is reused.
        work = NativePaperWork(self, expected, None, read_deadline_ns=bound)
        self._works[work] = work._capture  # noqa: SLF001 -- Original issued work/Store receipt custody.
        try:
            source = await publisher._capture(work)  # noqa: SLF001 -- Exact original native owner/work custody.
            backend._returned(work, source)  # noqa: SLF001 -- Original registered work/physical Store proof.
            machine = _read_machine_checkpoint(work, self._digest)
            work.check(caller=True)
            self._store._current(work)  # noqa: SLF001 -- Exact original native owner/work custody.
            configured = self._paper_configurations.get(RiskBook.PAPER)
            if type(configured) is NativePaperConfigurationOwner:
                configured.observe_native_read(work, source)
            self._machine_snapshot = machine
            work._consumed = True  # noqa: SLF001 -- Exact original native owner/work custody.
            work._capture.backend._retire(work, None)  # noqa: SLF001 -- Original issued work/Store receipt custody.
            del self._works[work]
            work._notify_read_retired()  # noqa: SLF001 -- Actual backend retirement and registry removal already completed.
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


@dataclass(frozen=True, slots=True)
class _NativePaperIssuer:
    """Plain Store dispatch shim pending S11's remaining consumers."""

    kind: type[object]
    economic: tuple[tuple[str, FunctionType, None, None, bool], ...]


def _make_native_paper_issuer() -> _NativePaperIssuer:
    module = sys.modules["trader.store.repos.paper"]
    kind = module.PaperRepository
    names = (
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
        ("_check_native_operating_recovery", True),
        ("_publish_native_primary_observed", True),
        ("_native_event_window", True),
        ("_native_event_cursor", True),
        ("_check_native_event_window", True),
        ("_native_event_cursor_pending", False),
        ("_native_primary_observed_value", False),
        ("_native_primary_query_value", False),
        ("_publish_native_primary_query", True),
        ("_complete_primary_effects_with_query", True),
        ("_primary_read_check", True),
        ("_read_native_primary_stage", True),
        ("_native_primary_query_plan", True),
        ("_primary_query_source", True),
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
    )
    return _NativePaperIssuer(
        kind,
        tuple(
            (name, getattr(kind if method else module, name), None, None, method)
            for name, method in names
        ),
    )


def _native_paper_economic_access(paper: object) -> tuple[object | None, dict[str, FunctionType]]:
    """Closed original Store access for the keyless adapter, with no Sys import."""
    # Generic legacy PaperStore implementations need not load the concrete
    # native Store module. Absence here grants no native financial capability.
    if sys.modules.get("trader.store.repos.paper") is None:
        return None, {}
    module = sys.modules["trader.store.repos.paper"]
    if not isinstance(paper, module.PaperRepository):
        return None, {}
    if getattr(paper, "_native_flat_ports", None) is None:
        return None, {}
    backend = getattr(paper, "_native_backend", None)
    if type(backend) is not NativePaperBackend:
        raise InvalidCommit("native PAPER economic actual backend required")
    backend.check_metadata()
    accessor_name = "_native_economic_source_for"
    accessor = getattr(module, accessor_name)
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


@dataclass(frozen=True, slots=True)
class _NativePaperJournalIssuer:
    actor: type[object]
    operations: Mapping[str, FunctionType]


def _complete_native_paper_journal_issuer() -> _NativePaperJournalIssuer:
    module = sys.modules["trader.sys.service.paper_order_records"]
    names = (
        "_journal_request",
        "_journal_capture_current",
        "_owned",
        "_holder_types",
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
        "_system_recovery_task",
        "_recover_system_created",
        "_system_stage",
        "_system_request",
        "_system_origin",
        "_system_capture_current",
        "_system_outcome_json",
        "_finish_system_capture",
    )
    operations = {name: getattr(module, name) for name in names}
    return _NativePaperJournalIssuer(
        module.NativePaperOrderRecords,
        MappingProxyType(operations),
    )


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


@dataclass(frozen=True, slots=True, eq=False)
class _CaptureLifetime:
    retired: bool = dataclass_field(default=False, init=False, repr=False, compare=False)


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativePaperObservedInput(_CaptureLifetime):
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


def native_paper_observed_input_type() -> type[_NativePaperObservedInput]:
    return _NativePaperObservedInput


type _NativePaperObservedMembers = tuple[
    NativePaperRiskRepository,
    ReferenceType[object],
    ReferenceType[object],
    ReferenceType[asyncio.Task[object]],
    object,
    _Root,
    NativePaperMachineSnapshot,
    DispatchRecord,
    OrderEvidence,
    int,
    object,
    str,
]

type _NativePaperQueryMembers = tuple[
    NativePaperRiskRepository,
    ReferenceType[object],
    ReferenceType[object],
    ReferenceType[asyncio.Task[object]],
    object,
    _Root,
    NativePaperMachineSnapshot,
    DispatchRecord,
    OrderEvidence,
    int,
    PaperSaved,
    NativePaperSourceV2,
    str,
]


class _NativePaperObservationSource(Protocol):
    """Ordinary typed callbacks on the repository's actual financial Source."""

    def primary_observation_capture(
        self, repository: NativePaperRiskRepository, reception: object, *, caller: bool
    ) -> _NativePaperObservedMembers: ...

    def check_primary_observed_capture(
        self,
        repository: NativePaperRiskRepository,
        reception: object,
        members: tuple[object, ...],
        *,
        caller: bool,
        current: bool,
    ) -> None: ...

    def primary_query_capture(
        self, repository: NativePaperRiskRepository, handle: object, *, caller: bool
    ) -> _NativePaperQueryMembers: ...

    def check_primary_query_capture(
        self,
        repository: NativePaperRiskRepository,
        handle: object,
        members: tuple[object, ...],
        *,
        caller: bool,
        current: bool,
    ) -> None: ...


def _observed_source(repository: NativePaperRiskRepository) -> tuple[object, dict[str, Any]]:
    backend = repository._store  # noqa: SLF001 -- Existing physical Store owner.
    backend.check_metadata()
    source, operations = _native_paper_economic_access(backend._source)  # noqa: SLF001 -- Same Store.
    if source is None:
        raise InvalidCommit("PAPER_PRIMARY_ACCOUNT_SOURCE_REQUIRED")
    return source, operations


class _NativeQuoteConsumerSource(Protocol):
    def require_native_quote_consumer(
        self, repository: NativePaperRiskRepository, owner: object, name: str
    ) -> FunctionType: ...


def _native_quote_consumer_operation(
    repository: NativeRiskRepository, owner: object, name: str
) -> FunctionType:
    if type(repository) is not NativePaperRiskRepository:
        raise InvalidCommit("PAPER_QUOTE_REPOSITORY_REQUIRED")
    source, _methods = _observed_source(repository)
    return cast("_NativeQuoteConsumerSource", source).require_native_quote_consumer(
        repository, owner, name
    )


def _native_quote_segment_guard() -> Callable[[ContractVenue], ContractVenue]:
    """Plain compatibility access to the unchanged VEN-1 data guard."""
    return native_quote_segments.require_binance_segment


class NativeQuoteUnavailableError(RuntimeError):
    """A native public quote dependency is unavailable."""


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


class NativeMarketQuotes:
    """Actual Hub snapshot DATA with its original currency and receipt ages.

    closeTime is the exchange rolling-window end; it is not the last-trade time.
    Every pending read retains a completion marker until its physical scope exits.
    """

    __slots__ = (
        "_cache",
        "_clock",
        "_closed",
        "_hub",
        "_pending",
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
        _native_quote_consumer_operation(repository, (source, hub, repository, clock), "quote")
        if hub is None:
            hub = getattr(source, "_hub", None)
        self._source, self._hub, self._repository, self._clock = source, hub, repository, clock
        self._cache: dict[str, HubQuoteStatistics24hRead] = {}
        self._tickets: dict[str, int] = {}
        self._pending: dict[asyncio.Future[None], asyncio.Task[object]] = {}
        self._refresh_sequence = 0
        self._closed = False

    def _current(self) -> None:
        if self._closed:
            raise NativeQuoteUnavailableError("NATIVE_QUOTES_OWNER_CLOSED")
        _native_quote_consumer_operation(self._repository, self, "quote")

    async def refresh(self, key: InstrumentKey) -> None:
        self._current()
        if type(key) is not InstrumentKey:
            raise NativeQuoteUnavailableError("NATIVE_QUOTES_INSTRUMENT_REQUIRED")
        require_binance_segment = native_quote_segments.require_binance_segment
        require_binance_segment(key.segment)
        if key.segment is not ContractVenue.USD_M:
            return
        name = key.symbol
        tickets, cache = self._tickets, self._cache
        self._refresh_sequence += 1
        ticket = self._refresh_sequence
        tickets[name] = ticket
        cache.pop(name, None)
        completed = asyncio.get_running_loop().create_future()
        task = asyncio.current_task()
        if task is None:
            raise NativeQuoteUnavailableError("NATIVE_QUOTES_ACTUAL_ASYNC_TASK_REQUIRED")
        self._pending[completed] = task
        try:
            repository = self._repository
            selected = _native_quote_consumer_operation(repository, self, "refresh")
            reading = await selected(repository, self, key)
            self._current()
            if (
                self._tickets is not tickets
                or self._cache is not cache
                or tickets.get(name) != ticket
            ):
                raise NativeQuoteUnavailableError("NATIVE_QUOTES_REFRESH_SUPERSEDED")
            statistics = reading.observation.statistics
            if statistics.symbol != name or statistics.venue is not key.segment:
                raise NativeQuoteUnavailableError("NATIVE_QUOTES_INSTRUMENT_CHANGED")
            cache[name] = reading
        finally:
            self._pending.pop(completed, None)
            if tickets.get(name) == ticket:
                tickets.pop(name, None)
            if not completed.done():
                completed.set_result(None)

    def quote(self, key: InstrumentKey) -> MarketQuote | None:
        self._current()
        selected = _native_quote_consumer_operation(self._repository, self, "quote")
        result: MarketQuote | None = selected(self._repository, self, key)
        return result

    def revoke(self) -> None:
        self._closed = True
        self._cache = {}

    async def _join(self) -> None:
        cohort = tuple(self._pending.items())
        if not cohort:
            return
        observer = asyncio.current_task()
        if any(task is observer for _marker, task in cohort):
            raise NativeQuoteUnavailableError("NATIVE_QUOTES_ACTIVE_SCOPE_CANNOT_JOIN_ITSELF")
        scopes = tuple(marker for marker, _task in cohort)
        joined = asyncio.gather(*scopes)
        try:
            await asyncio.shield(joined)
        except BaseException:
            # Cancellation never cancels the real borrowed read scopes.
            while not joined.done():
                try:
                    await asyncio.shield(joined)
                except asyncio.CancelledError:
                    continue
            raise
        if any(marker in self._pending for marker in scopes):
            raise NativeQuoteUnavailableError("NATIVE_QUOTES_BORROW_SCOPE_NOT_REAPED")

    async def quiesce(self) -> None:
        self.revoke()
        await self._join()


def _native_market_quotes(
    source: object, hub: object | None, repository: NativeRiskRepository, clock: Clock
) -> NativeMarketQuotes:
    return NativeMarketQuotes(source, hub, repository, clock)


def _native_market_quote_operation(
    repository: NativeRiskRepository | None, owner: NativeQuoteInputs, name: str
) -> FunctionType:
    if name not in {"refresh", "quote", "revoke", "quiesce"}:
        raise NativeQuoteUnavailableError("NATIVE_QUOTES_UNKNOWN_OPERATION")
    if name not in {"revoke", "quiesce"}:
        if repository is None:
            raise NativeQuoteUnavailableError("NATIVE_QUOTES_REPOSITORY_REQUIRED")
        _native_quote_consumer_operation(repository, owner, name)
    return cast("FunctionType", getattr(NativeMarketQuotes, name))


def _native_quote_class_functions() -> tuple[FunctionType, ...]:
    """Plain compatibility export for later slices; no code authentication."""
    return tuple(
        cast("FunctionType", getattr(NativeMarketQuotes, name))
        for name in ("__init__", "refresh", "quote", "revoke", "quiesce")
    )


def _check_native_paper_observed(
    captured: object, *, caller: bool, current: bool = True
) -> _NativePaperObservedInput:
    if type(captured) is not _NativePaperObservedInput:
        raise InvalidCommit("PAPER_PRIMARY_OBSERVED_CAPTURE_REQUIRED")
    if captured.retired:
        raise InvalidCommit("PAPER_PRIMARY_RETIRED_CAPTURE")
    fields = tuple(getattr(captured, name) for name in _NativePaperObservedInput.__annotations__)
    source, _operations = _observed_source(captured.repository)
    cast("_NativePaperObservationSource", source).check_primary_observed_capture(
        captured.repository, captured.reception, fields, caller=caller, current=current
    )
    return captured


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativePaperQueryInput(_CaptureLifetime):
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


def native_paper_query_input_type() -> type[_NativePaperQueryInput]:
    return _NativePaperQueryInput


def _check_native_paper_query(
    captured: object, *, caller: bool, current: bool = True
) -> _NativePaperQueryInput:
    if type(captured) is not _NativePaperQueryInput:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_CAPTURE_REQUIRED")
    if captured.retired:
        raise InvalidCommit("PAPER_PRIMARY_RETIRED_CAPTURE")
    fields = tuple(getattr(captured, name) for name in _NativePaperQueryInput.__annotations__)
    source, _operations = _observed_source(captured.repository)
    cast("_NativePaperObservationSource", source).check_primary_query_capture(
        captured.repository, captured.lease, fields, caller=caller, current=current
    )
    return captured


def _query_disposition_cell(
    repository: NativePaperRiskRepository, handle: object
) -> _QueryDisposition | None:
    return repository._query_disposition_cell(handle)  # noqa: SLF001 -- Existing same-owner disposition state.


def native_paper_query_disposition_writer(
    work: NativePaperWork, captured: _NativePaperQueryInput
) -> _QueryDisposition:
    work.check(caller=False)
    cell = _query_disposition_cell(captured.repository, captured.lease)
    if cell is None or cell.captured is not captured or cell.work is not work:
        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_WORK_REQUIRED")
    return cell


def native_paper_journal_input_type() -> type[_NativePaperJournalInput]:
    return _NativePaperJournalInput


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativePaperJournalLoan:
    captured: _NativePaperJournalInput
    retired: bool = dataclass_field(default=False, init=False, repr=False, compare=False)


def _issue_native_paper_journal(
    actor: object, record: DispatchRecord, action: LocalAction, deadline_ns: int | None
) -> _NativePaperJournalLoan:
    captured = _journal_actor_operations()["_journal_request"](actor, record, action, deadline_ns)
    if type(captured) is not _NativePaperJournalInput:
        raise InvalidCommit("PAPER_JOURNAL_CAPTURE_REQUIRED")
    loan = _NativePaperJournalLoan(captured)
    _check_native_paper_journal(loan, caller=True)
    return loan


def _check_native_paper_journal(
    loan: object, *, caller: bool, current: bool = True
) -> _NativePaperJournalInput | _NativePaperObservedInput | _NativePaperQueryInput:
    if type(loan) is _NativePaperQueryInput:
        return _check_native_paper_query(loan, caller=caller, current=current)
    if type(loan) is _NativePaperObservedInput:
        return _check_native_paper_observed(loan, caller=caller, current=current)
    if type(loan) is not _NativePaperJournalLoan:
        raise InvalidCommit("PAPER_JOURNAL_LOAN_REQUIRED")
    if loan.retired:
        raise InvalidCommit("PAPER_JOURNAL_RETIRED_LOAN")
    captured = loan.captured
    if caller and asyncio.current_task() is not captured.task():
        raise InvalidCommit("PAPER_JOURNAL_TASK_CHANGED")
    if current:
        _journal_actor_operations()["_journal_capture_current"](captured, caller=caller)
    return captured


def _finish_native_paper_journal(loan: object) -> None:
    if type(loan) is _NativePaperQueryInput:
        _check_native_paper_query(loan, caller=False, current=False)
        object.__setattr__(loan, "retired", True)
    elif type(loan) is _NativePaperObservedInput:
        _check_native_paper_observed(loan, caller=False, current=False)
        object.__setattr__(loan, "retired", True)
    else:
        _check_native_paper_journal(loan, caller=False, current=False)
        object.__setattr__(loan, "retired", True)


def _issue_native_paper_journal_commit(
    work: NativePaperWork,
    calculation: PaperJournalCalculation | PaperObservedCalculation,
    writer: object,
    publication_id: str,
    machine: NativePaperMachineSnapshot,
    *,
    source: NativePaperSourceV2 | None,
) -> NativePaperJournalPhysicalCommit:
    return NativePaperJournalPhysicalCommit(
        work,
        work._capture,  # noqa: SLF001 -- Exact original owner-issued capture.
        calculation,
        writer,
        publication_id,
        machine,
        source=source,
    )


# Plain compatibility names for the not-yet-cleaned Sys consumer until S17.
_NATIVE_PAPER_READ_CLASS = NativePaperRiskRepository
_NATIVE_PAPER_JOURNAL_CLASS = NativePaperRiskRepository


def _account_native_paper_journal(
    repository: NativePaperRiskRepository,
    work: NativePaperWork,
    receipt: NativePaperJournalPhysicalCommit,
) -> None:
    repository._account_journal_physical(work, receipt)  # noqa: SLF001 -- Existing physical-accounting method.


def _retire_native_paper_journal(
    repository: NativePaperRiskRepository,
    work: NativePaperWork,
    receipt: NativePaperJournalPhysicalCommit,
) -> None:
    repository._retire_journal_physical(work, receipt)  # noqa: SLF001 -- Existing reap/retirement method.


def _account_native_paper_system(
    repository: NativePaperRiskRepository,
    work: NativePaperWork,
    receipt: NativePaperSystemCommitReceipt,
) -> None:
    if type(receipt) is not NativePaperSystemCommitReceipt:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_ACCOUNTING_RECEIPT_REQUIRED")
    repository._account_journal_physical(work, receipt)  # noqa: SLF001 -- Existing physical-accounting method.


def _finish_native_paper_system(value: object) -> None:
    if type(value) is not native_paper_system_input_type():
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CAPTURE_REQUIRED")
    _system_actor_operation("_finish_system_capture", value)(value)


def _retire_native_paper_system(
    repository: NativePaperRiskRepository,
    work: NativePaperWork,
    receipt: NativePaperSystemCommitReceipt,
) -> None:
    repository._retire_journal_physical(work, receipt)  # noqa: SLF001 -- Existing reap/retirement method.


def _protection_risk_operation(name: str) -> FunctionType:
    from trader.risk import paper_protection  # noqa: PLC0415 -- Risk-only module cycle completes before use.

    if name not in {
        "protection_actor_operation",
        "protection_data_operation",
        "prepare_protection_system",
    }:
        raise InvalidCommit("PAPER_PROTECTION_UNKNOWN_RISK_OPERATION")
    return cast("FunctionType", getattr(paper_protection, name))


(
    _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION,
    _require_native_paper_system_execution,
) = _make_system_execution_originals()
