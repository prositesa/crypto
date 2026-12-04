"""Verified PAPER protection origins from the original committed Writer.

These records are DATA, never a send capability or an acknowledgement of an
effect.  The Source issues and retains the actor only after this read returns.
No Core/Recon database or caller-provided fill/stop is used here.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Same-package original PAPER replay, on its owned Writer.
from bisect import bisect_right
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from heapq import heappop, heappush
from typing import TYPE_CHECKING, Any, Literal, cast

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import _NATIVE_STORE_HEALTH_CONNECTION
from trader.store.repos.base import RepositoryConflictError, outbox_pending
from trader.store.repos.paper_financial import FINANCIAL_EVENT_KIND
from trader.store.repos.paper_risk import (
    PAPER_PRIMARY_EFFECT_COMPLETION_V2_ACTION,
    PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
    PAPER_RISK_EVENT_KIND,
    PaperPrimaryEffectCompletionV2,
    PaperPrimaryEffectRefusedError,
    PaperRiskEvent,
    ProtectionEffectProof,
    _dispatch_record_from_json,
    _native_primary_observed_origin,
    _protection_discharge,
    derive_primary_effect_completion_v2,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import AlgoStatus, OrderStatus, Side
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord, note_payload
from trader_domain.exec_machine import (
    AlgoRecord,
    AlgoState,
    EffectKind,
    LocalAction,
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    PendingOp,
    TradeEffectKind,
    TradeFillEvidence,
    TradeReconcileEvidence,
    TradeRecord,
    TradeState,
    trade_step,
)
from trader_domain.exec_plan import PlanFacts
from trader_domain.financial_job_scope import financial_job_scope
from trader_domain.guard_wire import GateOrigin
from trader_domain.paper_financial import encode_financial
from trader_domain.paper_ports import PaperSaved, encode_transition
from trader_domain.paper_protection import (
    PrimaryPlanFields,
    primary_plan_fields,
    protection_journal_data,
    terminal_child_fill_prefix,
)
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import RiskBook, WorkingType
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.user_events import AlgoEvent, OrderEvent
from trader_domain.venue_models import AlgoType, CancelRequest, OrderRequest, VenueFill

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator
    from typing import Protocol

    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.paper import PaperRepository, _NativeFlatSource
    from trader.store.repos.paper_risk import PaperRiskPublication, PaperRiskRepository
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_ports import PaperEngineRecord, PaperFillFacts
    from trader_domain.venue_models import VenueScope

    class _CheckpointCommitSource(Protocol):
        def protection_checkpoint_committed(
            self, captured: object, writer: WriterConnection, event_id: str
        ) -> None: ...


@dataclass(frozen=True, slots=True)
class ProtectionCheckpointFills:
    """DATA projected from the exact checked checkpoint's original native fill rows."""

    native_fill_ids: tuple[tuple[str, str], ...]
    fill_ids: tuple[tuple[str, str], ...]
    reduced_quantity: Decimal
    reduction_fills: tuple[VenueFill, ...]


@dataclass(frozen=True, slots=True)
class _CheckedReductions:
    projection: ProtectionCheckpointFills
    saved: PaperSaved | None


@dataclass(frozen=True, slots=True)
class _CheckedCheckpoint:
    origin: PaperProtectionOrigin
    trade: TradeRecord
    fill_projection: ProtectionCheckpointFills | None
    saved: PaperSaved | None = None
    completion: _TradeCompletion | None = None


@dataclass(frozen=True, slots=True)
class ProtectionCheckpointCut:
    """Specific committed checkpoint DATA, not a permission or an effect receipt."""

    event_id: str
    sequence: int
    cover_sha256: str
    image: bytes
    # Derived from the same immutable image/rows, not another reference coordinate or grant.
    fill_projection: ProtectionCheckpointFills | None = field(default=None, compare=False)


PROTECTION_CHECKPOINT_KIND = "PAPER_PROTECTION_CHECKPOINT_V1"
TRADE_COMPLETED_KIND = "TRADE_COMPLETED"
type _TradeCompletion = tuple[
    TradeRecord, TradeReconcileEvidence, TradeRecord, tuple[TradeEffectKind, ...]
]
_TRADE_COMPLETION_ADAPTER: TypeAdapter[_TradeCompletion] = TypeAdapter(_TradeCompletion)

_ALGO_OR_ORDER_EVENT_ADAPTER: TypeAdapter[AlgoEvent | OrderEvent] = TypeAdapter(
    AlgoEvent | OrderEvent
)
_ORDER_EFFECTS_ADAPTER: TypeAdapter[tuple[OrderEffect, ...]] = TypeAdapter(tuple[OrderEffect, ...])
_ORDER_RECORD_ADAPTER: TypeAdapter[OrderRecord] = TypeAdapter(OrderRecord)
_APPROVED_ORDER_INTENT_ADAPTER: TypeAdapter[ApprovedOrderIntent] = TypeAdapter(ApprovedOrderIntent)
_INSTRUMENT_RISK_SPEC_ADAPTER: TypeAdapter[InstrumentRiskSpec] = TypeAdapter(InstrumentRiskSpec)
_PLAN_FACTS_ADAPTER: TypeAdapter[PlanFacts] = TypeAdapter(PlanFacts)
_ORDER_REQUEST_ADAPTER: TypeAdapter[OrderRequest] = TypeAdapter(OrderRequest)
_TRADE_RECORD_ADAPTER: TypeAdapter[TradeRecord] = TypeAdapter(TradeRecord)
_LOCAL_EVIDENCE_ADAPTER: TypeAdapter[LocalEvidence] = TypeAdapter(LocalEvidence)
_ORDER_EVIDENCE_ADAPTER: TypeAdapter[OrderEvidence] = TypeAdapter(OrderEvidence)
_ALGO_RECORD_ADAPTER: TypeAdapter[AlgoRecord] = TypeAdapter(AlgoRecord)
_VENUE_FILLS_ADAPTER: TypeAdapter[tuple[VenueFill, ...]] = TypeAdapter(tuple[VenueFill, ...])


@dataclass(frozen=True, slots=True)
class NativePaperProtectionCensus:
    """Replay-verified checkpoint DATA, never an effect completion receipt.

    Each checkpoint cell is ``(trade_id, cover_sha256, canonical_cover_bytes)``.
    Only original Store replay authenticates its audit and predecessor chain.
    A consumer must additionally join actual Saved positions/algos and require
    both debt lists empty; a VERIFIED value alone has no closure authority.
    """

    publication_id: str
    checkpoints: tuple[tuple[str, str, bytes], ...]
    pending_primary: tuple[tuple[str, int], ...]
    unresolved_dispatches: tuple[DispatchKey, ...]


def system_origin_is_protection(origin_json: str) -> bool:
    value = loads_strict(origin_json.encode("ascii"))
    return type(value) is dict and value.get("format") == "trader.native-paper-protection-origin.v1"


def read_items[T](writer: WriterConnection, values: Iterable[T]) -> Iterator[T]:
    """Visit complete DATA under the current physical read budget, never a fresh lease."""
    writer.check_read_budget()
    for value in values:
        writer.check_read_budget()
        yield value
        writer.check_read_budget()
    writer.check_read_budget()


def ordered_keys(writer: WriterConnection, keys: Iterable[str]) -> Iterator[str]:
    """Keep exact census lexical order with checks during both heap build and drain."""
    heap: list[str] = []
    for key in read_items(writer, keys):
        heappush(heap, key)
    while heap:
        writer.check_read_budget()
        yield heappop(heap)
        writer.check_read_budget()
    writer.check_read_budget()


def read_check(
    paper: PaperRepository, writer: WriterConnection, deadline_ns: int
) -> Callable[[], None]:
    """Restriction over the actual physical Writer clock; never a read-success grant."""
    paper._verify_native_owner()
    _NATIVE_STORE_HEALTH_CONNECTION(writer)
    if type(deadline_ns) is not int or not paper.owner.audit_connection_is_owned(writer):
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_READ_DEADLINE_REQUIRED")
    clock = paper.owner.clock

    def check() -> None:
        if paper.owner.clock is not clock:
            error = RepositoryConflictError("PAPER_PROTECTION_PHYSICAL_READ_DEADLINE_EXPIRED")
            error.add_note("PAPER_PROTECTION_READ_BUDGET CLOCK_CHANGED")
            raise error
        now_ns = clock.monotonic_ns()
        if now_ns >= deadline_ns:
            error = RepositoryConflictError("PAPER_PROTECTION_PHYSICAL_READ_DEADLINE_EXPIRED")
            error.add_note(
                f"PAPER_PROTECTION_READ_BUDGET now_ns={now_ns} "
                f"deadline_ns={deadline_ns} late_ns={now_ns - deadline_ns}"
            )
            raise error

    return check


def read_protection_census(
    paper: PaperRepository,
    writer: WriterConnection,
) -> NativePaperProtectionCensus:
    """Capture on the original committed Writer; FULL rechecks the entire DATA."""
    paper._verify_native_owner()
    if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COMMITTED_WRITER_REQUIRED")
    paper._sync(writer, paper._financial_scopes)
    return recheck_protection_census(paper, writer)


def recheck_protection_census(
    paper: PaperRepository,
    writer: WriterConnection,
) -> NativePaperProtectionCensus:
    """Same Writer census usable immediately before FULL, without a new reader."""
    paper._verify_native_owner()
    protection_cover_kind(paper)
    paper._home(writer)
    if not paper.owner.audit_connection_is_owned(writer):
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_WRITER_REQUIRED")
    journal, current = paper._risk, paper._risk_publication
    if journal is None or current is None:
        raise RepositoryConflictError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    pending = tuple(
        (debt.publication_id, debt.event_ordinal)
        for debt in read_items(writer, journal.primary_effects_pending(writer, current))
        if any(
            effect.kind is EffectKind.PROTECT_FILL for effect in read_items(writer, debt.effects)
        )
    )
    states = dict(read_items(writer, current.machine.dispatch_states))
    unresolved = tuple(
        key
        for key, body in read_items(writer, current.machine.dispatches)
        if key.purpose not in {DispatchPurpose.PRIMARY, DispatchPurpose.SETTING_LEVERAGE}
        and DispatchRecord.from_body(loads_strict(body.encode("ascii"))).scope.book
        is RiskBook.PAPER
        and states.get(key) not in {"NOT_SENT", "OUTCOME"}
    )
    rows = writer.query(
        "SELECT payload_json FROM event_outbox WHERE kind=? ORDER BY seq",
        (PROTECTION_CHECKPOINT_KIND,),
    )
    covers: dict[str, tuple[str, str, bytes]] = {}
    for row in read_items(writer, rows):
        if len(row) != 1 or type(row[0]) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_ROW_REQUIRED")
        value = loads_strict(row[0].encode("utf-8"))
        if type(value) is not dict:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_OBJECT_REQUIRED")
        trade_id, digest, image = value["trade_id"], value["cover_sha256"], value["cover_json"]
        if any(type(part) is not str for part in (trade_id, digest, image)):
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_FIELDS_REQUIRED")
        raw = image.encode("ascii")
        prior = covers.get(trade_id)
        if (
            sha256(raw).hexdigest() != digest
            or canonical_bytes(loads_strict(raw)) != raw
            or value["previous_cover_sha256"] != (None if prior is None else prior[1])
        ):
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_CHAIN_REQUIRED")
        covers[trade_id] = (trade_id, digest, raw)
    return NativePaperProtectionCensus(
        current.event_id,
        tuple(covers[key] for key in ordered_keys(writer, covers)),
        pending,
        unresolved,
    )


@dataclass(frozen=True, slots=True)
class PaperProtectionOrigin:
    """One verified obligation and its complete native opening lineage."""

    publication_id: str
    event_ordinal: int
    current_publication_id: str
    dispatch: DispatchRecord
    order: OrderRecord
    approval: ApprovedOrderIntent
    spec: InstrumentRiskSpec
    facts: PlanFacts
    request: OrderRequest
    saved: PaperSaved
    fills: tuple[VenueFill, ...]
    first_fill_mono_ns: int
    original_boot_id: str
    trade_id: str
    plan_json: str


@dataclass(frozen=True, slots=True)
class ProtectionCheckpointClosure:
    """Candidate DATA; the original Store FULL independently proves every field."""

    origin: PaperProtectionOrigin
    checkpoint_event_id: str
    checkpoint_sequence: int
    checkpoint_audit_sequence: int
    source_publication_id: str
    saved: PaperSaved
    cover_json: bytes
    rule: Literal["PROTECTION_CHECKPOINT_VERIFIED", "PROTECTION_CHECKPOINT_FLAT"]
    trade_id: str


@dataclass(frozen=True, slots=True)
class ProtectionCheckpointDeliveryData:
    """Original terminal checkpoint's delivery DATA, never a loan or an ACK."""

    delivery: object
    scope: VenueScope
    saved: PaperSaved
    event_ordinal: int
    received_event_json: bytes
    deadline_ns: int


@dataclass(frozen=True, slots=True)
class ProtectionDeliveryConsumption:
    """Same-Writer candidate; only the original FULL may persist consumption."""

    scope: VenueScope
    transition_event_id: str
    event_ordinal: int
    received_event_json: bytes
    dispatch_key: DispatchKey
    trade_id: str
    checkpoint_event_id: str
    processing_saved: PaperSaved
    delivery: object
    deadline_ns: int


@dataclass(frozen=True, slots=True)
class _CheckpointImage:
    """Checked original Cover projection, without importing the execution layer."""

    trade: TradeRecord
    intent_id: str
    status: str
    algo: AlgoRecord | None
    retired: tuple[AlgoRecord, ...]
    unsettled: bool


def protection_cover_kind(paper: PaperRepository) -> type[object]:
    source = _checkpoint_source(paper)
    kind = source.protection_cover_kind()
    if type(kind) is not type:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COVER_TYPE_REQUIRED")
    return kind


def capture_protection_origin(
    paper: PaperRepository,
    writer: WriterConnection,
    publication_id: str,
    event_ordinal: int,
) -> PaperProtectionOrigin:
    """Read actual replayed debt, original plan, reservation and Saved fill ledger.

    The original repository wrapper authenticates defining code before calling
    this helper.  The callback must run before a transaction, on the same Writer
    that performed the original audited publication, never a committed reader.
    """
    paper._verify_native_owner()
    if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COMMITTED_WRITER_REQUIRED")
    if type(publication_id) is not str or type(event_ordinal) is not int or event_ordinal < 0:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COORDINATES_REQUIRED")
    paper._sync(writer, paper._financial_scopes)
    return _capture_protection_origin(paper, writer, publication_id, event_ordinal)


def _protection_observation_at(
    writer: WriterConnection,
    event: OutboxEvent,
    head_sequence: int,
    event_ordinal: int,
) -> tuple[dict[str, Any], DispatchRecord]:
    """Historical observation DATA; neither pending status nor financial closure."""
    writer.check_read_budget()
    if event.kind != PAPER_RISK_EVENT_KIND:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_OBSERVATION_EVENT_REQUIRED")
    if type(head_sequence) is not int or event.sequence > head_sequence:
        raise AuditIntegrityError("PAPER_PROTECTION_FUTURE_OBSERVATION_REFUSED")
    value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
    if value.plan_origin_json is None:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_OBSERVATION_REQUIRED")
    observed = _native_primary_observed_origin(
        value, loads_strict(value.plan_origin_json.encode("ascii"))
    )
    dispatch = _dispatch_record_from_json(observed["dispatch_json"].encode("ascii"))
    effects = _ORDER_EFFECTS_ADAPTER.validate_json(observed["effects_json"], strict=True)
    if (
        type(event_ordinal) is not int
        or event_ordinal < 0
        or observed["event_ordinal"] != event_ordinal
        or not any(effect.kind is EffectKind.PROTECT_FILL for effect in read_items(writer, effects))
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_EFFECT_COORDINATES_CHANGED")
    writer.check_read_budget()
    return observed, dispatch


@dataclass(frozen=True, slots=True)
class _ProtectionHistory:
    """A fold of verified historical DATA, never current protection authority."""

    plan: str | None = None
    first: int | None = None
    order: str | None = None
    error: str | None = None


def _fold_protection_history(
    before: _ProtectionHistory, value: PaperRiskEvent
) -> _ProtectionHistory:
    state = before if value.order_json is None else replace(before, order=value.order_json)
    if state.error is not None or value.plan_origin_json is None:
        return state
    document = loads_strict(value.plan_origin_json.encode("ascii"))
    if type(document) is not dict:
        return replace(state, error="PAPER_PROTECTION_ORIGINAL_PLAN_REQUIRED")
    if document.get("format") == "trader.native-plan-origin.v1":
        if state.plan is not None and state.plan != value.plan_origin_json:
            return replace(state, error="PAPER_PROTECTION_ORIGINAL_PLAN_CHANGED")
        return replace(state, plan=value.plan_origin_json)
    if document.get("format") == "trader.native-paper-primary-observed.v1":
        origin = _native_primary_observed_origin(value, document)
        if state.first is None and loads_strict(origin["fill_ids_json"].encode("ascii")):
            evidence = _ORDER_EVIDENCE_ADAPTER.validate_json(origin["evidence_json"], strict=True)
            return replace(state, first=evidence.observed_mono_ns)
    return state


def _protection_origin_at(  # noqa: C901, PLR0912, PLR0915 -- Replay calls only after original journal predecessors are installed.
    paper: PaperRepository,
    writer: WriterConnection,
    publication_id: str,
    event_ordinal: int,
    at: PaperRiskPublication,
    *,
    at_sequence: int | None = None,
    source_publication_id: str | None = None,
) -> PaperProtectionOrigin:
    paper._home(writer)
    journal, current = paper._risk, at
    if (
        journal is None
        or current is not paper._risk_publication
        or current is not journal._publication
        or journal._risk_graph is None
    ):
        raise RepositoryConflictError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    event = journal._event(writer, publication_id)
    observed, dispatch = _protection_observation_at(
        writer, event, journal._event(writer, current.event_id).sequence, event_ordinal
    )
    saved = paper._primary_observed_saved(writer, event.payload)
    if saved is None or saved.sequence != observed["saved_sequence"]:
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_SAVED_REQUIRED")
    body = dict(read_items(writer, current.machine.orders)).get(dispatch.key)
    if body is None:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_ORDER_REQUIRED")
    order = _ORDER_RECORD_ADAPTER.validate_json(body, strict=True)
    head = journal._event(writer, current.event_id)
    limit = head.sequence if at_sequence is None else at_sequence
    if limit > head.sequence:
        raise AuditIntegrityError("PAPER_PROTECTION_FUTURE_SOURCE_REFUSED")
    history = paper._protection_history_at(writer, dispatch.key, limit)
    if history is None:
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? AND seq<=? ORDER BY seq",
            (PAPER_RISK_EVENT_KIND, limit),
        )
        plan: str | None = None
        first: int | None = None
        for row in read_items(writer, rows):
            if len(row) != 1 or type(row[0]) is not str:
                raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_EVENT_REQUIRED")
            prior_event = journal._event(writer, row[0])
            prior = PaperRiskEvent.from_bytes(canonical_bytes(prior_event.payload))
            if prior.dispatch_json is None:
                continue
            previous = _dispatch_record_from_json(prior.dispatch_json.encode("ascii"))
            if previous.key != dispatch.key:
                continue
            if prior.order_json is not None:
                order = _ORDER_RECORD_ADAPTER.validate_json(prior.order_json, strict=True)
            if prior.plan_origin_json is None:
                continue
            document = loads_strict(prior.plan_origin_json.encode("ascii"))
            if type(document) is not dict:
                raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_PLAN_REQUIRED")
            if document.get("format") == "trader.native-plan-origin.v1":
                if plan is not None and plan != prior.plan_origin_json:
                    raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_PLAN_CHANGED")
                plan = prior.plan_origin_json
            elif document.get("format") == "trader.native-paper-primary-observed.v1":
                origin = _native_primary_observed_origin(prior, document)
                if first is None and loads_strict(origin["fill_ids_json"].encode("ascii")):
                    evidence = _ORDER_EVIDENCE_ADAPTER.validate_json(
                        origin["evidence_json"], strict=True
                    )
                    first = evidence.observed_mono_ns
    else:
        plan, first = history.plan, history.first
        if history.order is not None:
            order = _ORDER_RECORD_ADAPTER.validate_json(history.order, strict=True)
    if plan is None or first is None:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_PLAN_FIRST_FILL_REQUIRED")
    document = loads_strict(plan.encode("ascii"))
    if type(document) is not dict:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_PLAN_REQUIRED")

    def build_plan() -> PrimaryPlanFields:
        approval = _APPROVED_ORDER_INTENT_ADAPTER.validate_json(
            document["approval_json"], strict=True
        )
        spec = _INSTRUMENT_RISK_SPEC_ADAPTER.validate_json(document["spec_json"], strict=True)
        facts = _PLAN_FACTS_ADAPTER.validate_json(document["facts_json"], strict=True)
        request = _ORDER_REQUEST_ADAPTER.validate_json(document["request_json"], strict=True)
        approval.verify()
        return PrimaryPlanFields(approval, spec, facts, request)

    fields = primary_plan_fields(plan, build_plan)
    approval, spec, facts, request = fields.approval, fields.spec, fields.facts, fields.request
    original_intents = tuple(
        item.spec.original
        for item in read_items(writer, journal._risk_graph.ledger().items)
        if item.spec.original.intent_id == dispatch.key.intent_id
        and item.spec.original.reservation_id == approval.reservation_id
    )
    if len(original_intents) != 1 or original_intents[0].trade_ref is not None:
        # ReservationView normalizes raw NEW to None before a trade id exists.
        # An ADD retains its named trade/checkpoint; never start a new one.
        raise RepositoryConflictError("PAPER_PROTECTION_NEW_TRADE_ORIGINAL_RESERVATION_REQUIRED")
    current_saves = tuple(
        paper._saved_at(writer, chain, bisect_right(chain.sequences, limit) - 1)
        for chain in read_items(writer, paper._chains.values())
        if chain.scope == dispatch.scope and bisect_right(chain.sequences, limit) > 0
    )
    if len(current_saves) != 1:
        raise AuditIntegrityError("PAPER_PROTECTION_CURRENT_SAVED_REQUIRED")
    fills = tuple(
        row.fill
        for row in read_items(writer, current_saves[0].transition.fills)
        if row.fill.client_id == dispatch.client_id
    )
    if (
        dispatch.key.purpose is not DispatchPurpose.PRIMARY
        or dispatch.scope.book is not RiskBook.PAPER
        or not dispatch.tx2_boot_id
        or not fills
        or request.envelope is None
        or any(
            fill.scope != dispatch.scope
            or fill.key != dispatch.instrument
            or fill.ownership is not Ownership.OWN
            or fill.side != request.side
            for fill in read_items(writer, fills)
        )
        or len({(fill.order_id, fill.trade_id) for fill in read_items(writer, fills)}) != len(fills)
        or sum((fill.quantity for fill in read_items(writer, fills)), Decimal(0))
        != order.cumulative_quantity
    ):
        # The original obligation stays bound to its Saved; protection covers
        # the complete current fill ledger, including later partial fills.
        raise AuditIntegrityError("PAPER_PROTECTION_COMPLETE_OWN_FILL_WINDOW_REQUIRED")
    return PaperProtectionOrigin(
        publication_id,
        event_ordinal,
        current.event_id if source_publication_id is None else source_publication_id,
        dispatch,
        order,
        approval,
        spec,
        facts,
        request,
        saved,
        fills,
        first,
        dispatch.tx2_boot_id,
        "trd_" + dispatch.key.intent_id.removeprefix("ti_"),
        plan,
    )


def _protection_pending_origin(
    paper: PaperRepository, writer: WriterConnection, origin: PaperProtectionOrigin
) -> bool:
    """Actual replayed completion census; historical provenance alone is not admission."""
    journal, current = paper._risk, paper._risk_publication
    if journal is None or current is None or origin.current_publication_id != current.event_id:
        raise RepositoryConflictError("PAPER_PROTECTION_CURRENT_PUBLICATION_REQUIRED")
    matches = tuple(
        debt
        for debt in read_items(
            writer, journal.primary_effect_pending(writer, current, origin.publication_id)
        )
        if debt.publication_id == origin.publication_id
        and debt.event_ordinal == origin.event_ordinal
    )
    if not matches:
        return False
    if (
        len(matches) != 1
        or matches[0].dispatch_key != origin.dispatch.key
        or matches[0].saved_sequence != origin.saved.sequence
        or not any(
            effect.kind is EffectKind.PROTECT_FILL
            for effect in read_items(writer, matches[0].effects)
        )
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_PENDING_OBLIGATION_CHANGED")
    return True


def _capture_protection_origin(
    paper: PaperRepository, writer: WriterConnection, publication_id: str, event_ordinal: int
) -> PaperProtectionOrigin:
    current = paper._risk_publication
    if current is None:
        raise RepositoryConflictError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    origin = _protection_origin_at(paper, writer, publication_id, event_ordinal, current)
    if not _protection_pending_origin(paper, writer, origin):
        raise RepositoryConflictError("PAPER_PROTECTION_ACTUAL_FILL_DEBT_REQUIRED")
    return origin


def _check_checkpoint_reductions(
    paper: PaperRepository,
    writer: WriterConnection,
    checkpoint: OutboxEvent,
    origin: PaperProtectionOrigin,
    trade: TradeRecord,
) -> _CheckedReductions:
    """Replay the recorded reduction IDs against the checkpoint's historical Saved."""
    entry_ids = {(fill.order_id, fill.trade_id) for fill in origin.fills}
    if not entry_ids.issubset(trade.fill_ids):
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_ENTRY_FILLS_REQUIRED")
    reductions = set(trade.fill_ids) - entry_ids
    if not reductions and trade.reduced_quantity == 0:
        native_ids = tuple((fill.order_id, fill.trade_id) for fill in origin.fills)
        return _CheckedReductions(
            ProtectionCheckpointFills(
                native_ids, tuple(sorted(native_ids)), trade.reduced_quantity, ()
            ),
            None,
        )
    saved = _checkpoint_saved(paper, writer, checkpoint, trade.scope)
    orders = {
        row.order_id: row
        for engine in read_items(writer, saved.transition.state.engines)
        if engine.profile.key == trade.key
        for row in read_items(writer, engine.orders)
        if row.request.dispatch_key.intent_id == origin.dispatch.key.intent_id
        and row.request.dispatch_key.purpose is not DispatchPurpose.PRIMARY
    }
    amount = Fraction(0)
    skipped: set[str] = set()
    opening = {(fill.order_id, fill.trade_id): fill for fill in origin.fills}
    complete_ids: list[tuple[str, str]] = []
    verified_reductions: list[VenueFill] = []
    for item in read_items(writer, saved.transition.fills):
        fill = item.fill
        identity = fill.order_id, fill.trade_id
        if identity in opening:
            if fill != opening[identity]:
                raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_OPENING_FILL_CHANGED")
            complete_ids.append(identity)
        if fill.key != trade.key or fill.order_id not in orders:
            continue
        if identity not in reductions:
            skipped.add(fill.order_id)
            continue
        order = orders[fill.order_id]
        if (
            fill.order_id in skipped
            or fill.scope != trade.scope
            or fill.ownership is not Ownership.OWN
            or order.ownership is not Ownership.OWN
            or not order.request.reduce_only
            or (fill.client_id, fill.side) != (order.request.client_id, order.request.side)
            or fill.side is trade.entry_side
        ):
            raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_REDUCING_FILL_CHANGED")
        reductions.remove(identity)
        amount += Fraction(fill.quantity)
        verified_reductions.append(fill)
        complete_ids.append(identity)
    if reductions or amount != Fraction(trade.reduced_quantity):
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_REDUCING_FILL_CHANGED")
    # Preserve Saved chronology above; E2's fill_ids field uses canonical identity order.
    # Sorting identities retains duplicates, so cardinality/omissions still refuse.
    canonical_ids = tuple(sorted(complete_ids))
    if canonical_ids != trade.fill_ids:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_FILL_ORDER_CHANGED")
    return _CheckedReductions(
        ProtectionCheckpointFills(
            tuple(complete_ids), canonical_ids, trade.reduced_quantity, tuple(verified_reductions)
        ),
        saved,
    )


def check_checkpoint(
    paper: PaperRepository,
    writer: WriterConnection,
    payload: object,
    *,
    checkpoint: OutboxEvent | None = None,
) -> PaperProtectionOrigin:
    """Preserve the original origin-returning API after one full native-row validation."""
    return _checked_checkpoint(paper, writer, payload, checkpoint=checkpoint).origin


def _checked_checkpoint(
    paper: PaperRepository,
    writer: WriterConnection,
    payload: object,
    *,
    checkpoint: OutboxEvent | None = None,
) -> _CheckedCheckpoint:
    """Replay joins the stored image to its actual original fill/plan window."""
    fields = {
        "format",
        "primary_publication_id",
        "event_ordinal",
        "source_publication_id",
        "trade_id",
        "boot_id",
        "cover_json",
        "cover_sha256",
        "previous_cover_sha256",
    }
    extended = type(payload) is dict and payload.get("format") == (
        "trader.native-paper-protection-checkpoint.v2"
    )
    expected_fields = fields | {"trade_completion_json"} if extended else fields
    if (
        type(payload) is not dict
        or set(payload) != expected_fields
        or payload["format"]
        not in {
            "trader.native-paper-protection-checkpoint.v1",
            "trader.native-paper-protection-checkpoint.v2",
        }
        or type(payload["event_ordinal"]) is not int
        or any(
            type(payload[key]) is not str
            for key in fields - {"event_ordinal", "previous_cover_sha256"}
        )
        or (
            payload["previous_cover_sha256"] is not None
            and type(payload["previous_cover_sha256"]) is not str
        )
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_CLOSED_CHECKPOINT_REQUIRED")
    journal, current = paper._risk, paper._risk_publication
    if journal is None or current is None:
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    origin = (
        None
        if checkpoint is None
        else paper._known_checkpoint_origin(writer, checkpoint, payload, current)
    )
    if origin is None:
        origin = _protection_origin_at(
            paper,
            writer,
            payload["primary_publication_id"],
            payload["event_ordinal"],
            current,
            at_sequence=journal._event(writer, payload["source_publication_id"]).sequence,
            source_publication_id=payload["source_publication_id"],
        )
    raw = payload["cover_json"].encode("ascii")
    image = loads_strict(raw)
    if (
        type(image) is not dict
        or canonical_bytes(image) != raw
        or sha256(raw).hexdigest() != payload["cover_sha256"]
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_CANONICAL_CHECKPOINT_REQUIRED")
    trade = _TRADE_RECORD_ADAPTER.validate_json(canonical_bytes(image["trade"]), strict=True)
    binding = image["binding"]
    if type(binding) is not dict:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_CHECKPOINT_BINDING_REQUIRED")
    initial = _TRADE_RECORD_ADAPTER.validate_json(canonical_bytes(binding["trade"]), strict=True)
    interval = origin.facts.protection_deadline_mono_ns - origin.facts.now_mono_ns
    expected_deadline = origin.first_fill_mono_ns + interval
    if (
        interval <= 0
        or payload["trade_id"] != origin.trade_id
        or payload["source_publication_id"] != origin.current_publication_id
        or payload["boot_id"] != origin.original_boot_id
        or trade.trade_id != origin.trade_id
        or initial.trade_id != origin.trade_id
        or trade.entry_client_ids != (origin.order.client_id,)
        or initial.entry_client_ids != trade.entry_client_ids
        or trade.first_fill_mono_ns != origin.first_fill_mono_ns
        or initial.first_fill_mono_ns != origin.first_fill_mono_ns
        or trade.protection_deadline_mono_ns != expected_deadline
        or initial.protection_deadline_mono_ns != expected_deadline
        or image["deadline_mono_ns"] != expected_deadline
        or trade.filled_quantity != origin.order.cumulative_quantity
        or trade.stop != origin.approval.stop
        or initial.stop != origin.approval.stop
        or binding["intent_id"] != origin.dispatch.key.intent_id
        or canonical_bytes(image["fills"])
        != canonical_bytes(loads_strict(_VENUE_FILLS_ADAPTER.dump_json(origin.fills)))
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_FILL_CHECKPOINT_CHANGED")

    completion: _TradeCompletion | None = None
    if extended:
        completion = _retained_trade_completion(payload, trade)
    fill_projection = None
    saved: PaperSaved | None = None
    if checkpoint is not None:
        reductions = _check_checkpoint_reductions(paper, writer, checkpoint, origin, trade)
        fill_projection, saved = reductions.projection, reductions.saved
    return _CheckedCheckpoint(origin, trade, fill_projection, saved, completion)


def _retained_trade_completion(payload: dict[str, Any], trade: TradeRecord) -> _TradeCompletion:
    """Decode original retained transition DATA, never derive an effect from CLOSED."""
    raw = payload.get("trade_completion_json")
    if type(raw) is not str:
        raise AuditIntegrityError("PAPER_TRADE_COMPLETED_ORIGINAL_TRANSITION_REQUIRED")
    document = loads_strict(raw.encode("utf-8"))
    completion = _TRADE_COMPLETION_ADAPTER.validate_json(raw, strict=True)
    before, evidence, after, effects = completion
    if (
        canonical_bytes(document) != raw.encode("utf-8")
        or TradeEffectKind.TRADE_COMPLETED not in effects
        or after != trade
        or before.trade_id != after.trade_id
        or (before.scope, before.key, before.family) != (after.scope, after.key, after.family)
        or before.open_quantity != 0
        or after.open_quantity != 0
        or after.state is not TradeState.CLOSED
        or evidence.protection.ledger_quantity != 0
    ):
        raise AuditIntegrityError("PAPER_TRADE_COMPLETED_ORIGINAL_TRANSITION_CHANGED")
    return completion


def _trade_completed_payload(
    paper: PaperRepository,
    writer: WriterConnection,
    checkpoint: OutboxEvent,
    image: _CheckpointImage,
    origin: PaperProtectionOrigin,
    saved: PaperSaved,
) -> dict[str, Any] | None:
    """The original checkpoint FULL publishes its one retained machine effect."""
    if "trade_completion_json" not in checkpoint.payload:
        return None
    _retained_trade_completion(checkpoint.payload, image.trade)
    engine = _checkpoint_engine(writer, image, saved)
    _check_cover_position(writer, image, saved.transition.fills, engine)
    if not writer.transaction_active or engine.quantity != 0:
        raise AuditIntegrityError("PAPER_TRADE_COMPLETED_ACTUAL_FLAT_FULL_REQUIRED")
    text = checkpoint.payload["trade_completion_json"]
    if type(text) is not str:
        raise AuditIntegrityError("PAPER_TRADE_COMPLETED_ORIGINAL_TRANSITION_REQUIRED")
    transition_hash = sha256(text.encode("utf-8")).hexdigest()
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? AND "
        "json_extract(payload_json,'$.trade_id')=?",
        (TRADE_COMPLETED_KIND, image.trade.trade_id),
    )
    if rows:
        journal = paper._risk
        if len(rows) != 1 or journal is None or type(rows[0][0]) is not str:
            raise AuditIntegrityError("PAPER_TRADE_COMPLETED_DUPLICATE_ORIGINAL")
        previous = journal._event(writer, rows[0][0])
        if (
            previous.payload.get("transition_sha256") != transition_hash
            or previous.payload.get("primary_publication_id") != origin.publication_id
            or AuditLog(writer, paper.owner.clock).payload(previous.audit_sequence)
            != previous.payload
        ):
            raise AuditIntegrityError("PAPER_TRADE_COMPLETED_ORIGINAL_CHANGED")
        return None
    return {
        "format": "trader.native-paper-trade-completed.v1",
        "trade_id": image.trade.trade_id,
        "trade_completion_json": text,
        "transition_sha256": transition_hash,
        "primary_publication_id": origin.publication_id,
        "event_ordinal": origin.event_ordinal,
        "source_publication_id": checkpoint.payload["source_publication_id"],
        "checkpoint_event_id": checkpoint.event_id,
        "checkpoint_sequence": checkpoint.sequence,
        "checkpoint_audit_sequence": checkpoint.audit_sequence,
        "paper_result_event_id": saved.event_id,
        "paper_result_sequence": saved.sequence,
        "paper_result_audit_sequence": saved.audit_sequence,
        "paper_result_revision": saved.revision,
        "closed_utc_ns": saved.transition.utc_ns,
        "paper_transition_sha256": sha256(encode_transition(saved.transition)).hexdigest(),
        # Preserve the complete original plan, including every V2 field when present.
        "opening_plan_json": origin.plan_json,
        "opening_plan": loads_strict(origin.plan_json.encode("utf-8")),
        "take_profit_ordinal": None,
    }


@lru_cache(maxsize=1)
def _cover_schema(kinds: tuple[type[object]]) -> TypeAdapter[object]:
    """Reuse only schema compilation; every caller selects its kind and parses anew."""
    return TypeAdapter(kinds[0])


def _checkpoint_image(
    paper: PaperRepository, writer: WriterConnection, raw: bytes
) -> _CheckpointImage:
    """Decode only after the defining Source authenticates the original Cover kind."""
    writer.check_read_budget()
    kind = protection_cover_kind(paper)
    adapter = _cover_schema((kind,))
    cover = adapter.validate_json(raw, strict=True)
    image = loads_strict(raw)
    if (
        type(image) is not dict
        or canonical_bytes(image) != raw
        or canonical_bytes(loads_strict(adapter.dump_json(cover))) != raw
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_CANONICAL_COVER_REQUIRED")
    writer.check_read_budget()
    return _CheckpointImage(
        _TRADE_RECORD_ADAPTER.validate_json(canonical_bytes(image["trade"]), strict=True),
        image["binding"]["intent_id"],
        image["status"],
        None
        if image["algo"] is None
        else _ALGO_RECORD_ADAPTER.validate_json(canonical_bytes(image["algo"]), strict=True),
        tuple(
            _ALGO_RECORD_ADAPTER.validate_json(canonical_bytes(row), strict=True)
            for row in read_items(writer, image["retired"])
        ),
        bool(
            image["closing"]
            or image["close_owed"]
            or image["cancels_owed"]
            or image["retry_pending"]
            or image["depth"]
            or image["extras"]
        ),
    )


def _checkpoint_text(checkpoint: OutboxEvent, key: str) -> str:
    value = checkpoint.payload[key]
    if type(value) is not str:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_TEXT_REQUIRED")
    return value


def _checkpoint_row(
    paper: PaperRepository, writer: WriterConnection, checkpoint: OutboxEvent
) -> _CheckedCheckpoint:
    paper._home(writer)
    if (
        paper._risk is None
        or checkpoint.kind != PROTECTION_CHECKPOINT_KIND
        or paper._risk._event(writer, checkpoint.event_id) != checkpoint
        or AuditLog(writer, paper.owner.clock).payload(checkpoint.audit_sequence)
        != checkpoint.payload
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_EVENT_REQUIRED")
    return _checked_checkpoint(paper, writer, checkpoint.payload, checkpoint=checkpoint)


def _checkpoint_saved(
    paper: PaperRepository, writer: WriterConnection, checkpoint: OutboxEvent, scope: VenueScope
) -> PaperSaved:
    """Current replay position, never a later committed Reader or donated Saved."""
    matches = tuple(
        paper._saved_at(writer, chain, bisect_right(chain.sequences, checkpoint.sequence - 1) - 1)
        for chain in read_items(writer, paper._chains.values())
        if chain.scope == scope and bisect_right(chain.sequences, checkpoint.sequence - 1) > 0
    )
    if len(matches) != 1 or matches[0].sequence >= checkpoint.sequence:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_SAVED_POSITION_REQUIRED")
    return matches[0]


def _saved_ancestor(
    paper: PaperRepository, writer: WriterConnection, saved: PaperSaved, current: PaperSaved
) -> None:
    if type(saved) is not PaperSaved or saved.transition.scope != current.transition.scope:
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_SAVED_SCOPE_REQUIRED")
    matches = tuple(
        paper._saved_at(writer, chain, index)
        for chain in read_items(writer, paper._chains.values())
        if chain.scope == saved.transition.scope
        for index, revision in enumerate(read_items(writer, chain.revisions))
        if revision.event_id == saved.event_id
    )
    if len(matches) != 1 or matches[0] != saved or saved.sequence > current.sequence:
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_SAVED_ANCESTRY_REQUIRED")


def _checkpoint_engine(
    writer: WriterConnection, image: _CheckpointImage, saved: PaperSaved
) -> PaperEngineRecord:
    matches = tuple(
        engine
        for engine in read_items(writer, saved.transition.state.engines)
        if engine.profile.key == image.trade.key
    )
    if len(matches) != 1 or saved.transition.scope != image.trade.scope:
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_ENGINE_REQUIRED")
    return matches[0]


def _check_cover_position(
    writer: WriterConnection,
    image: _CheckpointImage,
    fills: tuple[PaperFillFacts, ...],
    engine: PaperEngineRecord,
) -> None:
    """Join complete native fills, own entry/reductions and the actual signed position."""
    trade = image.trade
    orders = {row.order_id: row for row in read_items(writer, engine.orders)}
    if len(orders) != len(engine.orders):
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_ORDER_IDS_CHANGED")
    trade_fill_ids: set[tuple[str, str]] = set()
    filled, reduced, net = Fraction(0), Fraction(0), Fraction(0)
    for row in read_items(writer, fills):
        fill = row.fill
        if fill.key != trade.key:
            continue
        order = orders.get(fill.order_id)
        if (
            order is None
            or fill.scope != trade.scope
            or fill.ownership is not Ownership.OWN
            or fill.client_id != order.request.client_id
            or fill.side != order.request.side
        ):
            raise AuditIntegrityError("PAPER_PROTECTION_SAVED_FILL_OWNER_CHANGED")
        net += Fraction(fill.quantity) * (1 if fill.side is Side.BUY else -1)
        if order.request.dispatch_key.intent_id != image.intent_id:
            continue
        if fill.client_id in trade.entry_client_ids:
            if fill.side is not trade.entry_side:
                raise AuditIntegrityError("PAPER_PROTECTION_ENTRY_FILL_SIDE_CHANGED")
            filled += Fraction(fill.quantity)
        else:
            if (
                fill.side is trade.entry_side
                or not order.request.reduce_only
                or order.request.dispatch_key.purpose is DispatchPurpose.PRIMARY
            ):
                raise AuditIntegrityError("PAPER_PROTECTION_REDUCING_FILL_REQUIRED")
            reduced += Fraction(fill.quantity)
        trade_fill_ids.add((fill.order_id, fill.trade_id))
    if (
        filled != Fraction(trade.filled_quantity)
        or reduced != Fraction(trade.reduced_quantity)
        or trade_fill_ids != set(read_items(writer, trade.fill_ids))
        or net != Fraction(engine.quantity)
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_COMPLETE_POSITION_FILL_JOIN_REQUIRED")


def _check_current_stop(
    writer: WriterConnection, image: _CheckpointImage, engine: PaperEngineRecord
) -> None:
    trade, algo = image.trade, image.algo
    if (
        image.status != "VERIFIED"
        or trade.state is not TradeState.OPEN_PROTECTED
        or trade.open_quantity <= 0
        or trade.protection_verified_mono_ns is None
        or trade.first_fill_mono_ns is None
        or trade.protection_verified_mono_ns < trade.first_fill_mono_ns
        or algo is None
        or algo.state is not AlgoState.ACKED
        or algo.pending_op is not PendingOp.NONE
        or algo.algo_id is None
        or algo.protection_deadline_mono_ns != trade.protection_deadline_mono_ns
        or algo.entry_client_id != trade.entry_client_id
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_VERIFIED_CURRENT_STOP_REQUIRED")
    stop = algo.request
    if (
        stop.scope != trade.scope
        or stop.key != trade.key
        or stop.dispatch_key.intent_id != image.intent_id
        or stop.dispatch_key.purpose is not DispatchPurpose.PROTECT_STOP
        or stop.algo_type is not AlgoType.STOP_MARKET
        or stop.side is trade.entry_side
        or stop.working_type is not WorkingType.MARK_PRICE
        or stop.price_protect
        or stop.trigger_price != trade.stop.trigger_price
        or not (
            stop.close_position
            or (
                stop.reduce_only
                and stop.quantity is not None
                and stop.quantity >= trade.open_quantity
            )
        )
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_CURRENT_STOP_COVERAGE_REQUIRED")
    actual = tuple(
        row for row in read_items(writer, engine.algos) if row.request.client_id == stop.client_id
    )
    if (
        len(actual) != 1
        or actual[0].status is not AlgoStatus.NEW
        or actual[0].child_order_id is not None
        or actual[0].algo_id != algo.algo_id
        or actual[0].request != stop.model_copy(update={"envelope": None})
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_SAVED_STOP_REQUIRED")


def _check_flat_cover(
    writer: WriterConnection, image: _CheckpointImage, engine: PaperEngineRecord
) -> None:
    if (
        image.status != "FLAT"
        or image.trade.state is not TradeState.CLOSED
        or image.trade.open_quantity != 0
        or engine.quantity != 0
        or any(
            row.request.dispatch_key.intent_id == image.intent_id and row.status is AlgoStatus.NEW
            for row in read_items(writer, engine.algos)
        )
        or any(
            row.request.dispatch_key.intent_id == image.intent_id
            and row.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
            for row in read_items(writer, engine.orders)
        )
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_FLAT_CLEANUP_REQUIRED")


def check_checkpoint_closure(
    paper: PaperRepository,
    writer: WriterConnection,
    checkpoint: OutboxEvent,
    rule: str,
    saved: PaperSaved,
) -> None:
    """Replay proof from durable rows; no live capture, authority or effect mutation."""
    _checkpoint_row(paper, writer, checkpoint)
    image = _checkpoint_image(
        paper, writer, _checkpoint_text(checkpoint, "cover_json").encode("ascii")
    )
    current = _checkpoint_saved(paper, writer, checkpoint, image.trade.scope)
    if saved != current or image.unsettled:
        raise AuditIntegrityError("PAPER_PROTECTION_CURRENT_SETTLED_CHECKPOINT_REQUIRED")
    _check_checkpoint_cover(writer, image, saved, rule)


def _check_checkpoint_cover(
    writer: WriterConnection, image: _CheckpointImage, saved: PaperSaved, rule: str
) -> None:
    engine = _checkpoint_engine(writer, image, saved)
    _check_cover_position(writer, image, saved.transition.fills, engine)
    if rule == "PROTECTION_CHECKPOINT_VERIFIED":
        _check_current_stop(writer, image, engine)
    elif rule == "PROTECTION_CHECKPOINT_FLAT":
        _check_flat_cover(writer, image, engine)
    else:
        raise AuditIntegrityError("PAPER_PROTECTION_CLOSED_COMPLETION_RULE_REQUIRED")


def _checkpoint_source(paper: PaperRepository) -> _NativeFlatSource:
    if paper._native_flat_ports is None or paper.financial is None:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_SOURCE_REQUIRED")
    return cast("_NativeFlatSource", paper.financial.source)


def checkpoint_completion_candidate(
    paper: PaperRepository,
    writer: WriterConnection,
    checkpoint: OutboxEvent,
    image: _CheckpointImage,
    origin: PaperProtectionOrigin,
    saved: PaperSaved,
) -> ProtectionCheckpointClosure | None:
    """A closing candidate from the actual retained capture; never append an ACK here."""
    raw = _checkpoint_text(checkpoint, "cover_json").encode("ascii")
    if image.unsettled or image.status not in {"VERIFIED", "FLAT"}:
        return None
    rule: Literal["PROTECTION_CHECKPOINT_VERIFIED", "PROTECTION_CHECKPOINT_FLAT"] = (
        "PROTECTION_CHECKPOINT_VERIFIED"
        if image.status == "VERIFIED"
        else "PROTECTION_CHECKPOINT_FLAT"
    )
    _check_checkpoint_cover(writer, image, saved, rule)
    if not _protection_pending_origin(paper, writer, origin):
        return None
    return ProtectionCheckpointClosure(
        origin,
        checkpoint.event_id,
        checkpoint.sequence,
        checkpoint.audit_sequence,
        _checkpoint_text(checkpoint, "source_publication_id"),
        saved,
        raw,
        rule,
        image.trade.trade_id,
    )


def _delivery_event(saved: PaperSaved, event_ordinal: int) -> AlgoEvent | OrderEvent:
    if type(event_ordinal) is not int or not 0 <= event_ordinal < len(saved.transition.events):
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_ORDINAL_REQUIRED")
    event = saved.transition.events[event_ordinal].event
    if type(event) is AlgoEvent:
        return event
    if type(event) is OrderEvent:
        return event
    raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_EVENT_OWNER_REQUIRED")


def _delivery_key(
    writer: WriterConnection, saved: PaperSaved, event: AlgoEvent | OrderEvent
) -> DispatchKey:
    engines = tuple(
        row
        for row in read_items(writer, saved.transition.state.engines)
        if row.profile.key == event.key
    )
    if len(engines) != 1 or event.stamp.scope != saved.transition.scope:
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_ENGINE_REQUIRED")
    engine = engines[0]
    if type(event) is AlgoEvent:
        keys = tuple(
            row.request.dispatch_key
            for row in read_items(writer, engine.algos)
            if row.algo_id == event.algo_id and row.request.client_id == event.client_algo_id
        )
    elif type(event) is OrderEvent:
        keys = tuple(
            row.request.dispatch_key
            for row in read_items(writer, engine.orders)
            if row.order_id == event.order_id and row.request.client_id == event.client_id
        )
    else:
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_EVENT_OWNER_REQUIRED")
    if len(keys) != 1 or keys[0].purpose is DispatchPurpose.PRIMARY:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_NONPRIMARY_OWNER_REQUIRED")
    return keys[0]


def _delivery_record(
    paper: PaperRepository, writer: WriterConnection, key: DispatchKey
) -> DispatchRecord:
    current = paper._risk_publication
    if current is None:
        raise AuditIntegrityError("PAPER_PROTECTION_CURRENT_PUBLICATION_REQUIRED")
    records = tuple(
        DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        for actual_key, body in read_items(writer, current.machine.dispatches)
        if actual_key == key
    )
    if len(records) != 1 or records[0].key != key:
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_DELIVERY_DISPATCH_REQUIRED")
    return records[0]


def capture_delivery_protection_origin(
    paper: PaperRepository, writer: WriterConnection, data: ProtectionCheckpointDeliveryData
) -> PaperProtectionOrigin:
    """Historical owner DATA after the original Store checks the actual lent reception.

    The shared wrapper obtains ``data`` from the original PFS check outside its
    read budget, then invokes this helper after same-Writer replay in that exact
    reception's budget. This function issues neither a stage nor a reception.
    """
    paper._home(writer)
    if type(data) is not ProtectionCheckpointDeliveryData or writer.transaction_active:
        raise RepositoryConflictError("PAPER_PROTECTION_COMMITTED_DELIVERY_READ_REQUIRED")
    journal = paper._risk
    if journal is None or paper._risk_publication is None:
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    chains = tuple(
        chain for chain in read_items(writer, paper._chains.values()) if chain.scope == data.scope
    )
    if len(chains) != 1:
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_SCOPE_HISTORY_REQUIRED")
    _saved_ancestor(paper, writer, data.saved, chains[0].latest)
    event = _delivery_event(data.saved, data.event_ordinal)
    record = _delivery_record(paper, writer, _delivery_key(writer, data.saved, event))
    if record.origin is not GateOrigin.SYSTEM or record.trade_id is None:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_SYSTEM_DELIVERY_REQUIRED")
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? AND seq<=? AND "
        "json_extract(payload_json,'$.trade_id')=? ORDER BY seq DESC LIMIT 1",
        (PROTECTION_CHECKPOINT_KIND, paper._after, record.trade_id),
    )
    if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not str:
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_CHECKPOINT_REQUIRED")
    checkpoint = journal._event(writer, rows[0][0])
    if AuditLog(writer, paper.owner.clock).payload(checkpoint.audit_sequence) != checkpoint.payload:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_AUDIT_CHANGED")
    ordinal = checkpoint.payload["event_ordinal"]
    if type(ordinal) is not int:
        raise AuditIntegrityError("PAPER_PROTECTION_EFFECT_COORDINATES_CHANGED")
    current = paper._risk_publication
    if current is None:
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    origin = _protection_origin_at(
        paper, writer, _checkpoint_text(checkpoint, "primary_publication_id"), ordinal, current
    )
    if (
        origin.trade_id != record.trade_id
        or origin.dispatch.key.intent_id != record.key.intent_id
        or origin.dispatch.scope != record.scope
        or origin.dispatch.instrument != record.instrument
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_ORIGINAL_TRADE_CHANGED")
    return origin


def _check_delivery_parent(
    writer: WriterConnection,
    image: _CheckpointImage,
    record: DispatchRecord,
    saved: PaperSaved,
    event: AlgoEvent | OrderEvent,
) -> None:
    if (
        record.key.intent_id != image.intent_id
        or record.trade_id != image.trade.trade_id
        or record.scope != image.trade.scope
        or record.instrument != image.trade.key
        or record.origin is not GateOrigin.SYSTEM
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_DELIVERY_TRADE_REQUIRED")
    if record.key.purpose is not DispatchPurpose.PROTECT_STOP:
        if type(event) is not OrderEvent or not record.safety_exit or not record.reduce_only:
            raise AuditIntegrityError("PAPER_PROTECTION_REDUCING_DELIVERY_OWNER_REQUIRED")
        return
    algos = tuple(
        row
        for row in read_items(writer, (() if image.algo is None else (image.algo,)) + image.retired)
        if row.request.dispatch_key == record.key and row.client_id == record.client_id
    )
    if len(algos) != 1 or algos[0].algo_id is None:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_PARENT_ALGO_REQUIRED")
    algo = algos[0]
    engine = _checkpoint_engine(writer, image, saved)
    parents = tuple(
        row
        for row in read_items(writer, engine.algos)
        if row.request.dispatch_key == record.key
        and row.algo_id == algo.algo_id
        and row.request.client_id == algo.client_id
    )
    if len(parents) != 1:
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_SAVED_PARENT_REQUIRED")
    if type(event) is OrderEvent and (
        parents[0].child_order_id != event.order_id or algo.child_order_id != event.order_id
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_STOP_CHILD_REQUIRED")


def check_delivery_consumption_owner(
    paper: PaperRepository,
    writer: WriterConnection,
    checkpoint: OutboxEvent,
    record: DispatchRecord,
    saved: PaperSaved,
    event_ordinal: int,
) -> None:
    """Replay the durable delivered Saved/parent/trade joins; never advance a cursor."""
    _checkpoint_row(paper, writer, checkpoint)
    image = _checkpoint_image(
        paper, writer, _checkpoint_text(checkpoint, "cover_json").encode("ascii")
    )
    current = _checkpoint_saved(paper, writer, checkpoint, image.trade.scope)
    _check_delivery_owner_data(paper, writer, record, saved, event_ordinal, image, current)


def _check_working_stop_child(
    writer: WriterConnection,
    image: _CheckpointImage,
    record: DispatchRecord,
    current: PaperSaved,
    saved: PaperSaved,
    event_ordinal: int,
) -> None:
    """Consume observed child progress without discharging a PRIMARY protection effect."""
    trade, algo = image.trade, image.algo
    if (
        algo is None
        or algo.state is not AlgoState.TRIGGERED
        or algo.pending_op is not PendingOp.NONE
        or algo.child_order_id is None
        or algo.request.dispatch_key != record.key
        or algo.request.algo_type is not AlgoType.STOP_MARKET
        or algo.request.working_type is not WorkingType.MARK_PRICE
        or algo.request.price_protect
        or algo.request.trigger_price != trade.stop.trigger_price
        or record.key.purpose is not DispatchPurpose.PROTECT_STOP
        or trade.state is not TradeState.CLOSING
        or trade.closing_client_id != record.client_id
        or trade.open_quantity <= 0
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_WORKING_STOP_CHILD_REQUIRED")
    engine = _checkpoint_engine(writer, image, current)
    parents = tuple(row for row in read_items(writer, engine.algos) if row.algo_id == algo.algo_id)
    children = tuple(
        row for row in read_items(writer, engine.orders) if row.order_id == algo.child_order_id
    )
    if len(parents) != 1 or len(children) != 1:
        raise AuditIntegrityError("PAPER_PROTECTION_WORKING_STOP_CHILD_REQUIRED")
    parent, child = parents[0], children[0]
    checkpoint_quantity = Fraction(algo.engine_cumulative_quantity)
    joined_trade = trade
    if child.status not in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}:
        event = _delivery_event(saved, event_ordinal)
        original = _checkpoint_engine(writer, image, saved)
        if not isinstance(event, OrderEvent) or child not in read_items(writer, original.orders):
            raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_CHILD_PREFIX_REQUIRED")
        fills = tuple(
            row.fill
            for row in read_items(writer, saved.transition.fills)
            if row.fill.key == trade.key and row.fill.order_id == child.order_id
        )
        try:
            prefix = terminal_child_fill_prefix(
                event,
                child,
                fills,
                read_items(writer, saved.transition.events[event_ordinal + 1 :]),
            )
        except ValueError as error:
            raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_CHILD_PREFIX_REQUIRED") from error
        if event.cumulative_quantity != checkpoint_quantity:
            raise AuditIntegrityError("PAPER_PROTECTION_CHILD_PROGRESS_TOTAL_CHANGED")
        pending_ids = {(fill.order_id, fill.trade_id) for fill in fills[prefix:]}
        if pending_ids.intersection(trade.fill_ids):
            raise AuditIntegrityError("PAPER_PROTECTION_CHILD_PROGRESS_ALREADY_APPLIED")
        # Join the full current position using the genuine retained suffix only for
        # validation. The checkpoint above still includes only this original receipt.
        try:
            joined_trade, _ = trade_step(
                trade, TradeFillEvidence(fills[prefix:], event.stamp.received_mono_ns)
            )
        except ValueError as error:
            raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_CHILD_PREFIX_REQUIRED") from error
        checkpoint_quantity = Fraction(child.executed_quantity)
    _check_cover_position(
        writer, replace(image, trade=joined_trade), current.transition.fills, engine
    )
    open_quantity = Fraction(joined_trade.open_quantity)
    if (
        parent.request != algo.request.model_copy(update={"envelope": None})
        or parent.status is not AlgoStatus.TRIGGERED
        or parent.child_order_id != child.order_id
        or child.ownership is not Ownership.OWN
        or child.request.dispatch_key != record.key
        or child.request.client_id != record.client_id
        or not child.request.reduce_only
        or child.request.side is trade.entry_side
        or child.executed_quantity != checkpoint_quantity
        or Fraction(child.request.quantity) - Fraction(child.executed_quantity) < open_quantity
        or Fraction(engine.quantity)
        != (open_quantity if trade.entry_side is Side.BUY else -open_quantity)
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_WORKING_STOP_CHILD_REQUIRED")


def _check_delivery_owner_data(
    paper: PaperRepository,
    writer: WriterConnection,
    record: DispatchRecord,
    saved: PaperSaved,
    event_ordinal: int,
    image: _CheckpointImage,
    current: PaperSaved,
) -> None:
    _saved_ancestor(paper, writer, saved, current)
    event = _delivery_event(saved, event_ordinal)
    key = _delivery_key(writer, saved, event)
    if record != _delivery_record(paper, writer, key):
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_DELIVERY_DISPATCH_CHANGED")
    _check_delivery_parent(writer, image, record, saved, event)
    if image.status == "PENDING" and not image.unsettled:
        _check_working_stop_child(writer, image, record, current, saved, event_ordinal)
        return
    if image.unsettled or image.status not in {"VERIFIED", "FLAT"}:
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_EFFECTS_STILL_PENDING")
    _check_checkpoint_cover(
        writer,
        image,
        current,
        "PROTECTION_CHECKPOINT_VERIFIED"
        if image.status == "VERIFIED"
        else "PROTECTION_CHECKPOINT_FLAT",
    )


def checkpoint_consumption_candidate(
    paper: PaperRepository,
    writer: WriterConnection,
    checkpoint: OutboxEvent,
    captured: object,
    image: _CheckpointImage,
    current: PaperSaved,
) -> ProtectionDeliveryConsumption | None:
    """Only an original terminal capture can nominate a contiguous delivery receipt."""
    source = _checkpoint_source(paper)
    data = source.protection_checkpoint_delivery(captured, writer)
    if data is None:
        return None
    if type(data) is not ProtectionCheckpointDeliveryData:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_TERMINAL_DELIVERY_DATA_REQUIRED")
    lent = source.protection_delivery_lent(data.delivery)
    if type(lent) is not bool:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_DELIVERY_LENT_REQUIRED")
    if not lent:
        return None
    if data.scope != image.trade.scope or data.saved.transition.scope != data.scope:
        raise AuditIntegrityError("PAPER_PROTECTION_TERMINAL_DELIVERY_SCOPE_CHANGED")
    record = _delivery_record(
        paper,
        writer,
        _delivery_key(writer, data.saved, _delivery_event(data.saved, data.event_ordinal)),
    )
    _check_delivery_owner_data(
        paper, writer, record, data.saved, data.event_ordinal, image, current
    )
    return ProtectionDeliveryConsumption(
        data.scope,
        data.saved.event_id,
        data.event_ordinal,
        data.received_event_json,
        record.key,
        image.trade.trade_id,
        checkpoint.event_id,
        current,
        data.delivery,
        data.deadline_ns,
    )


def latest_checkpoint(
    paper: PaperRepository,
    writer: WriterConnection,
    origin: PaperProtectionOrigin,
) -> tuple[str, bytes] | None:
    """Verified latest image; a stored status is not an effect ACK."""
    paper._home(writer)
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? AND "
        "json_extract(payload_json,'$.trade_id')=? ORDER BY seq",
        (PROTECTION_CHECKPOINT_KIND, origin.trade_id),
    )
    journal = paper._risk
    if journal is None:
        raise RepositoryConflictError("PAPER_PROTECTION_NATIVE_JOURNAL_REQUIRED")
    previous = None
    result = None
    for row in read_items(writer, rows):
        if len(row) != 1 or type(row[0]) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_EVENT_REQUIRED")
        event = journal._event(writer, row[0])
        payload = event.payload
        if payload.get("previous_cover_sha256") != previous:
            raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_PREDECESSOR_CHANGED")
        image, digest = payload["cover_json"], payload["cover_sha256"]
        if type(image) is not str or type(digest) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_FIELDS_CHANGED")
        raw = image.encode("ascii")
        if sha256(raw).hexdigest() != digest:
            raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_DIGEST_CHANGED")
        previous = digest
        result = previous, raw
    return result


def _checkpoint_cut(
    paper: PaperRepository, writer: WriterConnection, event: OutboxEvent
) -> ProtectionCheckpointCut:
    return _checkpoint_cut_from_checked(event, _checkpoint_row(paper, writer, event))


def checked_checkpoint_data(
    paper: PaperRepository, writer: WriterConnection, event: OutboxEvent
) -> tuple[ProtectionCheckpointCut, _CheckedCheckpoint]:
    """One original historical check and its retained DATA; never an admission."""
    checked = _checkpoint_row(paper, writer, event)
    return _checkpoint_cut_from_checked(event, checked), checked


def _checkpoint_cut_from_checked(
    event: OutboxEvent, checked: _CheckedCheckpoint
) -> ProtectionCheckpointCut:
    image = _checkpoint_text(event, "cover_json").encode("ascii")
    digest = _checkpoint_text(event, "cover_sha256")
    if sha256(image).hexdigest() != digest:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_DIGEST_CHANGED")
    if checked.fill_projection is None:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_FILL_PROJECTION_REQUIRED")
    return ProtectionCheckpointCut(
        event.event_id, event.sequence, digest, image, checked.fill_projection
    )


def checkpoint_recovery_cut(
    paper: PaperRepository,
    writer: WriterConnection,
    origin: PaperProtectionOrigin,
    *,
    deadline_ns: int,
) -> ProtectionCheckpointCut | None:
    """Capture one original predecessor on the actual committed Writer."""
    paper._verify_native_owner()
    if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COMMITTED_WRITER_REQUIRED")
    with writer.read_budget(read_check(paper, writer, deadline_ns)), financial_job_scope():
        paper._sync(writer, paper._financial_scopes)
        previous = latest_checkpoint(paper, writer, origin)
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? AND "
            "json_extract(payload_json,'$.trade_id')=? ORDER BY seq DESC LIMIT 1",
            (PROTECTION_CHECKPOINT_KIND, origin.trade_id),
        )
        if not rows:
            if previous is not None:
                raise AuditIntegrityError("PAPER_PROTECTION_RECOVERY_PREDECESSOR_CHANGED")
            return None
        if type(rows[0][0]) is not str or paper._risk is None:
            raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_JOURNAL_REQUIRED")
        result = _checkpoint_cut(paper, writer, paper._risk._event(writer, rows[0][0]))
        if previous != (result.cover_sha256, result.image):
            raise AuditIntegrityError("PAPER_PROTECTION_RECOVERY_PREDECESSOR_CHANGED")
        return result


def reconcile_failed_checkpoint(
    paper: PaperRepository,
    writer: WriterConnection,
    origin: PaperProtectionOrigin,
    predecessor: ProtectionCheckpointCut | None,
    attempted_payload: bytes | None,
    *,
    deadline_ns: int,
) -> ProtectionCheckpointCut | None:
    """Read this settled attempt or its absence; a later/foreign row is never proof."""
    paper._verify_native_owner()
    if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COMMITTED_WRITER_REQUIRED")
    with writer.read_budget(read_check(paper, writer, deadline_ns)), financial_job_scope():
        paper._sync(writer, paper._financial_scopes)
        journal = paper._risk
        if journal is None:
            raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_JOURNAL_REQUIRED")
        before_sequence = 0
        if predecessor is not None:
            before = journal._event(writer, predecessor.event_id)
            if (
                before.payload.get("trade_id") != origin.trade_id
                or _checkpoint_cut(paper, writer, before) != predecessor
            ):
                raise AuditIntegrityError("PAPER_PROTECTION_RECOVERY_PREDECESSOR_CHANGED")
            before_sequence = predecessor.sequence
        rows = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? AND "
            "json_extract(payload_json,'$.trade_id')=? AND seq>? ORDER BY seq",
            (PROTECTION_CHECKPOINT_KIND, origin.trade_id, before_sequence),
        )
        if not rows:
            return predecessor
        if len(rows) != 1 or type(rows[0][0]) is not str or attempted_payload is None:
            raise RepositoryConflictError("PAPER_PROTECTION_RECOVERY_FOREIGN_CHECKPOINT")
        actual = journal._event(writer, rows[0][0])
        if (
            canonical_bytes(actual.payload) != attempted_payload
            or actual.payload.get("primary_publication_id") != origin.publication_id
            or actual.payload.get("event_ordinal") != origin.event_ordinal
            or actual.payload.get("previous_cover_sha256")
            != (None if predecessor is None else predecessor.cover_sha256)
        ):
            raise RepositoryConflictError("PAPER_PROTECTION_RECOVERY_ATTEMPT_CHANGED")
        return _checkpoint_cut(paper, writer, actual)


def _checkpoint_effect_completion(
    journal: PaperRiskRepository,
    writer: WriterConnection,
    debt: OutboxEvent,
    checkpoint: OutboxEvent,
    closure: ProtectionCheckpointClosure,
) -> PaperPrimaryEffectCompletionV2 | None:
    """All effects or none, under the checkpoint publisher's original FULL/budget."""
    value = PaperRiskEvent.from_bytes(canonical_bytes(debt.payload))
    proof = ProtectionEffectProof(checkpoint, closure.saved.event_id, closure.rule)
    try:
        return derive_primary_effect_completion_v2(
            debt.event_id,
            debt.audit_sequence,
            value,
            debt=debt,
            queries=journal.verified_queries(writer, closure.origin.dispatch.key),
            protection=proof,
        )
    except PaperPrimaryEffectRefusedError as refusal:
        if refusal.kind not in {
            EffectKind.VERIFY_ORDER,
            EffectKind.FREEZE_ENTRY,
            EffectKind.ADOPT,
            EffectKind.TWO_STABLE_READS,
        }:
            raise
        # Keep the WHOLE debt until its original QUERY supplies causal evidence.
        return None


def publish_checkpoint(  # noqa: PLR0912, PLR0915 -- Terminal checkpoint and delivery/effect receipts share one atomic FULL.
    paper: PaperRepository,
    writer: WriterConnection,
    captured: object,
) -> str:
    """Actual audited FULL from the fixed Source's retained checkpoint capture."""
    source = _checkpoint_source(paper)
    payload = source.require_protection_checkpoint(captured, writer)
    deadline = source.protection_checkpoint_read_deadline(captured, writer)
    budget = read_check(paper, writer, deadline)
    with writer.read_budget(budget):
        paper._sync(writer, paper._financial_scopes)
        origin = check_checkpoint(paper, writer, payload)
        cover_json = payload.get("cover_json")
        if type(cover_json) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_FIELDS_CHANGED")
        image = _checkpoint_image(paper, writer, cover_json.encode("ascii"))
        journal, current = paper._risk, paper._risk_publication
        if journal is None or current is None:
            raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
        previous = latest_checkpoint(paper, writer, origin)
        if payload["previous_cover_sha256"] != (None if previous is None else previous[0]):
            raise RepositoryConflictError("PAPER_PROTECTION_CHECKPOINT_CURRENT_PREDECESSOR_CHANGED")
        before = paper._fingerprint(writer)
        trusted = paper._trust
    with writer.transaction():
        with writer.read_budget(budget):
            if (
                source.require_protection_checkpoint(captured, writer) != payload
                or paper._fingerprint(writer) != before
            ):
                raise RepositoryConflictError("PAPER_PROTECTION_CHECKPOINT_CAPTURE_CHANGED")
        context = AuditContext("SYSTEM", "paper.protection.checkpoint", RiskBook.PAPER)
        audit = AuditLog(writer, paper.owner.clock).append_pending(
            PROTECTION_CHECKPOINT_KIND,
            payload,
            context,
        )
        checkpoint_id = outbox_pending(
            writer, paper.owner.clock, context, PROTECTION_CHECKPOINT_KIND, payload, audit.sequence
        )
        with writer.read_budget(budget):
            checkpoint = journal._event(writer, checkpoint_id)
            processing = _checkpoint_saved(paper, writer, checkpoint, image.trade.scope)
            closure = checkpoint_completion_candidate(
                paper, writer, checkpoint, image, origin, processing
            )
            consumption = checkpoint_consumption_candidate(
                paper, writer, checkpoint, captured, image, processing
            )
            if (
                source.protection_checkpoint_delivery(captured, writer) is not None
                and consumption is None
            ):
                raise RepositoryConflictError("PAPER_PROTECTION_TERMINAL_CONSUMPTION_REQUIRED")
            if closure is not None:
                debt = journal._event(writer, closure.origin.publication_id)
                expected = _checkpoint_effect_completion(journal, writer, debt, checkpoint, closure)
            else:
                expected = None
            consumption_payload = (
                None if consumption is None else _consumption_payload(writer, consumption)
            )
        if expected is not None:
            effect_payload = loads_strict(expected.to_bytes())
            effect_context = journal.context
            effect_audit = AuditLog(writer, paper.owner.clock).append_pending(
                PAPER_PRIMARY_EFFECT_COMPLETION_V2_ACTION, effect_payload, effect_context
            )
            outbox_pending(
                writer,
                paper.owner.clock,
                effect_context,
                PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
                effect_payload,
                effect_audit.sequence,
            )
        if consumption_payload is not None:
            consumption_context = AuditContext(
                "SYSTEM", "paper.protection.delivery", RiskBook.PAPER
            )
            consumption_audit = AuditLog(writer, paper.owner.clock).append_pending(
                PROTECTION_CONSUMPTION_KIND, consumption_payload, consumption_context
            )
            outbox_pending(
                writer,
                paper.owner.clock,
                consumption_context,
                PROTECTION_CONSUMPTION_KIND,
                consumption_payload,
                consumption_audit.sequence,
            )
        with writer.read_budget(budget):
            completed_payload = _trade_completed_payload(
                paper, writer, checkpoint, image, origin, processing
            )
        if completed_payload is not None:
            completed_context = AuditContext("SYSTEM", "paper.trade.completed", RiskBook.PAPER)
            completed_audit = AuditLog(writer, paper.owner.clock).append_pending(
                TRADE_COMPLETED_KIND, completed_payload, completed_context
            )
            outbox_pending(
                writer,
                paper.owner.clock,
                completed_context,
                TRADE_COMPLETED_KIND,
                completed_payload,
                completed_audit.sequence,
            )
    cast("_CheckpointCommitSource", source).protection_checkpoint_committed(
        captured, writer, checkpoint_id
    )
    try:
        still_trusted = paper._trust is trusted
        paper._trust = None
        with writer.read_budget(budget):
            # CHECKPOINT-INCREMENTAL-AFTER-OWN-FULL-20261124: retain the verified
            # prefix after this known FULL; unchanged sync still verifies new rows.
            after = paper._fingerprint(writer)
            if (
                still_trusted
                and trusted is not None
                and trusted.writer() is writer
                and trusted.fingerprint == before
                and after[1] == before[1]
            ):
                paper._trust = replace(trusted, fingerprint=after)
                paper._remember_checkpoint(checkpoint, origin, paper._trust)
            paper._sync(writer, paper._financial_scopes)
    finally:
        # Replay/reset may have consumed it already; never retain across jobs.
        paper._known.pop(checkpoint_id, None)
    # Actual caller joins the original return and a subsequent physical barrier.
    digest = payload["cover_sha256"]
    if type(digest) is not str:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_DIGEST_CHANGED")
    return digest


def consume_checkpoint(
    paper: PaperRepository, writer: WriterConnection, event: OutboxEvent
) -> None:
    journal = paper._risk
    if (
        journal is None
        or event.kind != PROTECTION_CHECKPOINT_KIND
        or journal._event(writer, event.event_id) != event
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_EVENT_REQUIRED")
    if AuditLog(writer, paper.owner.clock).payload(event.audit_sequence) != event.payload:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_AUDIT_CHANGED")
    check_checkpoint(paper, writer, event.payload, checkpoint=event)
    trade_id = event.payload["trade_id"]
    if type(trade_id) is not str:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_TRADE_REQUIRED")
    rows = writer.query(
        "SELECT payload_json FROM event_outbox WHERE kind=? AND seq<? AND "
        "json_extract(payload_json,'$.trade_id')=? ORDER BY seq DESC LIMIT 1",
        (PROTECTION_CHECKPOINT_KIND, event.sequence, trade_id),
    )
    previous = None
    if rows:
        if len(rows[0]) != 1 or type(rows[0][0]) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_ROW_REQUIRED")
        prior = loads_strict(rows[0][0].encode("utf-8"))
        if type(prior) is not dict:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_OBJECT_REQUIRED")
        previous = prior["cover_sha256"]
    if event.payload["previous_cover_sha256"] != previous:
        raise AuditIntegrityError("PAPER_PROTECTION_CHECKPOINT_PREDECESSOR_CHANGED")


def read_recovery_outcome(
    paper: PaperRepository,
    writer: WriterConnection,
    record: DispatchRecord,
    operation_id: str,
    *,
    deadline_ns: int,
) -> tuple[PaperSaved, str, str, LocalEvidence]:
    """Read original stop revision and TX2 from verified committed ancestry.

    DATA only: no receipt, transaction, mutation, send or completion is issued.
    The original SYSTEM FULL checks this ancestry again before publication.
    """
    with writer.read_budget(read_check(paper, writer, deadline_ns)):
        if writer.transaction_active or record.key.purpose is not DispatchPurpose.PROTECT_STOP:
            raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_RECOVERY_READ_REQUIRED")
        paper._sync(writer, paper._financial_scopes)
        saved = paper.operation(record.scope, operation_id)
        journal, current = paper._risk, paper._risk_publication
        if saved is None or journal is None or current is None:
            raise RepositoryConflictError("PAPER_PROTECTION_RECOVERY_FULL_STILL_UNKNOWN")
        if saved.transition.operation != "SUBMIT_ALGO":
            raise AuditIntegrityError("PAPER_PROTECTION_RECOVERY_ORIGINAL_STOP_REQUIRED")
        body = canonical_bytes(record.body()).decode("ascii")
        cursor: str | None = current.event_id
        publication_id: str | None = None
        sent: LocalEvidence | None = None
        while cursor is not None:
            writer.check_read_budget()
            event = journal._event(writer, cursor)
            value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
            if value.operation == "ECONOMIC":
                economic = journal._event(writer, value.economic_event_id)
                if economic.payload.get("transition_audit_sequence") == saved.audit_sequence:
                    publication_id = event.event_id
            elif value.dispatch_json == body and value.plan_origin_json is not None:
                origin = loads_strict(value.plan_origin_json.encode("ascii"))
                if (
                    type(origin) is dict
                    and origin.get("format") == "trader.native-paper-protection-origin.v1"
                    and origin.get("phase") == "TX2"
                ):
                    if value.order_evidence_json is None:
                        raise AuditIntegrityError("PAPER_PROTECTION_RECOVERY_ORIGINAL_TX2_REQUIRED")
                    sent = _LOCAL_EVIDENCE_ADAPTER.validate_json(
                        value.order_evidence_json, strict=True
                    )
                    if sent.action is not LocalAction.TX2_COMMITTED:
                        raise AuditIntegrityError("PAPER_PROTECTION_RECOVERY_ORIGINAL_TX2_REQUIRED")
            if publication_id is not None and sent is not None:
                return (
                    saved,
                    publication_id,
                    sha256(encode_transition(saved.transition)).hexdigest(),
                    sent,
                )
            cursor = value.parent_publication_id
        raise AuditIntegrityError("PAPER_PROTECTION_RECOVERY_ORIGINAL_PAIRED_FULL_REQUIRED")


def check_system_origin(
    paper: PaperRepository,
    writer: WriterConnection,
    text: str,
    *,
    checkpoint: OutboxEvent | None = None,
) -> tuple[PaperProtectionOrigin, str]:
    """Join SYSTEM DATA to its real original PRIMARY debt."""
    data = protection_journal_data(text)
    current = paper._risk_publication
    if current is None:
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    # The original check remains complete; an own FULL may reuse only its origin
    # DATA through the existing physical-event/fingerprint-bound checkpoint path.
    payload = {
        "format": "trader.native-paper-protection-checkpoint.v1",
        "primary_publication_id": data.primary_publication_id,
        "event_ordinal": data.event_ordinal,
        "source_publication_id": current.event_id,
        "trade_id": data.record.trade_id,
        "boot_id": data.boot_id,
        "cover_json": data.cover_json,
        "cover_sha256": sha256(data.cover_json.encode("ascii")).hexdigest(),
        "previous_cover_sha256": None,
    }
    origin = check_checkpoint(paper, writer, payload, checkpoint=checkpoint)
    if data.plan_json != origin.plan_json or data.boot_id != origin.original_boot_id:
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_SYSTEM_PARENT_CHANGED")
    if data.outcome_json is not None:
        outcome = loads_strict(data.outcome_json.encode("ascii"))
        fields = {
            "format",
            "transition_event_id",
            "transition_audit_sequence",
            "transition_sha256",
            "publication_id",
            "reply_kind",
            "reply_json",
            "observed_result_json",
        }
        if (
            type(outcome) is not dict
            or set(outcome) != fields
            or outcome["format"] != "trader.native-paper-protection-outcome.v1"
            or canonical_bytes(outcome) != data.outcome_json.encode("ascii")
            or type(outcome["transition_audit_sequence"]) is not int
            or any(type(outcome[key]) is not str for key in fields - {"transition_audit_sequence"})
        ):
            raise AuditIntegrityError("PAPER_PROTECTION_CLOSED_ACTUAL_OUTCOME_REQUIRED")
        matches = tuple(
            paper._saved_at(writer, chain, index)
            for chain in read_items(writer, paper._chains.values())
            for index, revision in enumerate(read_items(writer, chain.revisions))
            if chain.scope == data.record.scope
            and revision.event_id == outcome["transition_event_id"]
        )
        if len(matches) != 1 or paper._risk is None:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_SAVED_ANCESTRY_REQUIRED")
        saved = matches[0]
        publication = paper._risk._event(writer, outcome["publication_id"])
        published = PaperRiskEvent.from_bytes(canonical_bytes(publication.payload))
        expected_operation = (
            "SUBMIT_ALGO"
            if data.record.key.purpose is DispatchPurpose.PROTECT_STOP
            else "CANCEL_ALGO"
            if isinstance(data.request, CancelRequest) and data.request.store.value == "ALGO"
            else "CANCEL_ORDER"
            if data.record.key.purpose in {DispatchPurpose.CLEANUP, DispatchPurpose.CANCEL_ENTRY}
            else "SUBMIT_ORDER"
        )
        if (
            saved.audit_sequence != outcome["transition_audit_sequence"]
            or sha256(encode_transition(saved.transition)).hexdigest()
            != outcome["transition_sha256"]
            or saved.transition.reply_kind != outcome["reply_kind"]
            or saved.transition.reply_json != outcome["reply_json"]
            or saved.transition.operation != expected_operation
            or saved.transition.operation_id
            != sha256(
                canonical_bytes(
                    (
                        "PAPER_DISPATCH_V1",
                        data.record.key.intent_id,
                        data.record.key.purpose.value,
                        data.record.key.attempt,
                        data.record.key.slice,
                    )
                )
            ).hexdigest()
        ):
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_PAIRED_FULL_CHANGED")
        financial = paper.financial
        if financial is None or published.operation != "ECONOMIC":
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_PAIRED_FULL_CHANGED")
        economic = paper._risk._event(writer, published.economic_event_id)
        if (
            economic.kind != FINANCIAL_EVENT_KIND
            or published.economic_audit_sequence != economic.audit_sequence
            or saved.audit_sequence >= economic.audit_sequence
            or economic.sequence >= publication.sequence
        ):
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_PAIRED_FULL_CHANGED")
        cut = financial._decode(economic.payload, saved)
        if (
            sha256(encode_financial(cut)).hexdigest() != published.economic_cut_sha256
            or cut.policy_sha256 != published.policy_sha256
        ):
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_PAIRED_FULL_CHANGED")
    return origin, canonical_bytes(payload).decode("ascii")


def validate_protection_event(value: PaperRiskEvent) -> None:
    """Closed SYSTEM journal DATA checks shared by publication and replay."""
    if value.plan_origin_json is None:
        raise ValueError("PAPER_PROTECTION_ORIGINAL_EVENT_ORIGIN_REQUIRED")
    data = protection_journal_data(value.plan_origin_json)
    if (
        value.operation != "JOURNAL"
        or value.risk_codec != "UNCHANGED"
        or value.risk_json is not None
        or value.risk_payload_sha256 is not None
        or value.risk_audit_sequences
        or value.effects
        or value.dispatch_json != canonical_bytes(data.record.body()).decode("ascii")
        or value.order_json is not None
        or value.order_previous_sha256 is not None
    ):
        raise ValueError("PAPER_PROTECTION_CANNOT_BORROW_PRIMARY_OR_RISK_CHANGE")
    evidence = (
        None
        if value.order_evidence_json is None
        else _LOCAL_EVIDENCE_ADAPTER.validate_json(value.order_evidence_json, strict=True)
    )
    if (
        (data.phase in {"TX1", "PROTECTION_OUTCOME"} and evidence is not None)
        or (
            data.phase == "TX2"
            and (evidence is None or evidence.action is not LocalAction.TX2_COMMITTED)
        )
        or (
            data.phase == "O2"
            and (
                evidence is None
                or evidence.action not in {LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2}
            )
        )
    ):
        raise ValueError("PAPER_PROTECTION_ORIGINAL_LOCAL_PHASE_REQUIRED")


def protection_journal_value(
    current: PaperRiskPublication,
    cut: PaperFinancialCut,
    record: DispatchRecord,
    evidence: LocalEvidence | None,
    *,
    origin_json: str,
) -> PaperRiskEvent:
    """Distinct reducing journal calculation, original publisher owns FULL."""
    data = protection_journal_data(origin_json)
    if data.record != record:
        raise RepositoryConflictError("PAPER_PROTECTION_EXACT_SYSTEM_RECORD_REQUIRED")
    old = dict(current.machine.dispatches).get(record.key)
    if dict(current.machine.orders).get(record.key) is not None or (
        evidence is not None and old is None
    ):
        raise RepositoryConflictError("PAPER_PROTECTION_CANNOT_BORROW_PRIMARY_ORDER")
    note = None if evidence is None else loads_strict(note_payload(record.key, evidence))
    if note is not None and type(note) is not dict:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_LOCAL_NOTE_REQUIRED")
    return PaperRiskEvent(
        format="trader.paper-risk-publication.v2",
        operation="JOURNAL",
        parent_publication_id=current.event_id,
        policy_sha256=cut.policy_sha256,
        economic_event_id=current.value.economic_event_id,
        economic_audit_sequence=current.value.economic_audit_sequence,
        economic_cut_sha256=sha256(encode_financial(cut)).hexdigest(),
        risk_codec="UNCHANGED",
        risk_json=None,
        risk_payload_sha256=None,
        risk_audit_sequences=(),
        dispatch_previous_sha256=None if old is None else sha256(old.encode("ascii")).hexdigest(),
        dispatch_json=canonical_bytes(record.body()).decode("ascii"),
        effects={},
        order_previous_sha256=None,
        order_json=None,
        order_evidence_json=None
        if note is None
        else canonical_bytes(note["evidence"]).decode("ascii"),
        plan_origin_json=origin_json,
    )


PROTECTION_CONSUMPTION_KIND = "PAPER_PROTECTION_DELIVERY_V1"
_DISPATCH_KEY_ARITY = 4


def _consumption_payload(
    writer: WriterConnection, data: ProtectionDeliveryConsumption
) -> dict[str, Any]:
    from trader.store.repos.paper import _scope  # noqa: PLC0415 -- Exact original cursor grammar.

    cursor = writer.query(
        "SELECT audit_seq FROM event_cursor WHERE consumer=?",
        ("paper-events:" + _scope(data.scope),),
    )
    return {
        "cursor_audit_sequence": None if not cursor else cursor[0][0],
        "deadline_mono_ns": data.deadline_ns,
        "format": "trader.native-paper-protection-delivery.v1",
        "transition_event_id": data.transition_event_id,
        "event_ordinal": data.event_ordinal,
        "received_event_json": data.received_event_json.decode("ascii"),
        "dispatch_key": [
            data.dispatch_key.intent_id,
            data.dispatch_key.purpose.value,
            data.dispatch_key.attempt,
            data.dispatch_key.slice,
        ],
        "trade_id": data.trade_id,
        "checkpoint_event_id": data.checkpoint_event_id,
        "processing_saved_event_id": data.processing_saved.event_id,
    }


def _saved_id(paper: PaperRepository, writer: WriterConnection, identity: str) -> PaperSaved:
    found = tuple(
        paper._saved_at(writer, chain, index)
        for chain in read_items(writer, paper._chains.values())
        for index, row in enumerate(read_items(writer, chain.revisions))
        if row.event_id == identity
    )
    if len(found) != 1:
        raise AuditIntegrityError("PAPER_PROTECTION_DURABLE_SAVED_REQUIRED")
    return found[0]


def _checkpoint_before_query(
    paper: PaperRepository, writer: WriterConnection, query: OutboxEvent, debt: OutboxEvent
) -> ProtectionEffectProof | None:
    """Join an original QUERY FULL to its exact earlier validated cover."""
    journal = paper._risk
    if journal is None:
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    value = PaperRiskEvent.from_bytes(canonical_bytes(debt.payload))
    if value.plan_origin_json is None:
        return None
    origin = loads_strict(value.plan_origin_json.encode("ascii"))
    if not isinstance(origin, dict) or origin.get("format") != (
        "trader.native-paper-primary-observed.v1"
    ):
        return None
    observed = _native_primary_observed_origin(value, origin)
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? AND seq>? AND seq<? "
        "AND json_extract(payload_json,'$.primary_publication_id')=? "
        "AND json_extract(payload_json,'$.event_ordinal')=? ORDER BY seq DESC LIMIT 1",
        (
            PROTECTION_CHECKPOINT_KIND,
            debt.sequence,
            query.sequence,
            debt.event_id,
            observed["event_ordinal"],
        ),
    )
    if not rows:
        return None
    if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not str:
        raise AuditIntegrityError("PAPER_PROTECTION_ORIGINAL_EVENT_REQUIRED")
    checkpoint = journal._event(writer, rows[0][0])
    if not debt.audit_sequence < checkpoint.audit_sequence < query.audit_sequence:
        raise AuditIntegrityError("PAPER_PROTECTION_EFFECT_CAUSAL_ORDER_CHANGED")
    image = _checkpoint_image(
        paper, writer, _checkpoint_text(checkpoint, "cover_json").encode("ascii")
    )
    # Never fall back to an older settled cover behind the latest pending image.
    if image.unsettled or image.status not in {"VERIFIED", "FLAT"}:
        return None
    saved = _checkpoint_saved(paper, writer, checkpoint, image.trade.scope)
    rule = (
        "PROTECTION_CHECKPOINT_VERIFIED"
        if image.status == "VERIFIED"
        else "PROTECTION_CHECKPOINT_FLAT"
    )
    check_checkpoint_closure(paper, writer, checkpoint, rule, saved)
    proof = ProtectionEffectProof(checkpoint, saved.event_id, rule)
    _protection_discharge(proof, debt, observed)
    return proof


def completion_proof(
    paper: PaperRepository, writer: WriterConnection, row: OutboxEvent, debt: OutboxEvent
) -> ProtectionEffectProof | None:
    """Verify the exact cover for replay, or for an original pending QUERY FULL."""
    if row.kind == PAPER_RISK_EVENT_KIND:
        return _checkpoint_before_query(paper, writer, row, debt)
    if row.kind != PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND:
        return None
    value = PaperPrimaryEffectCompletionV2.from_bytes(canonical_bytes(row.payload))
    discharges = loads_strict(value.discharges_json.encode("ascii"))
    if not isinstance(discharges, list):
        raise AuditIntegrityError("PAPER_PROTECTION_EFFECT_DISCHARGES_REQUIRED")
    refs = [item for item in discharges if isinstance(item, dict) and "checkpoint_event_id" in item]
    if not refs:
        return None
    if any(item != refs[0] for item in refs):
        raise AuditIntegrityError("PAPER_PROTECTION_EFFECT_CHECKPOINT_CHANGED")
    data = refs[0]
    journal = paper._risk
    if journal is None:
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    checkpoint = journal._event(writer, data["checkpoint_event_id"])
    if (
        checkpoint.sequence >= row.sequence
        or checkpoint.audit_sequence >= row.audit_sequence
        or checkpoint.payload.get("primary_publication_id") != debt.event_id
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_EFFECT_CAUSAL_ORDER_CHANGED")
    saved = _saved_id(paper, writer, data["saved_event_id"])
    check_checkpoint_closure(paper, writer, checkpoint, data["rule"], saved)
    return ProtectionEffectProof(checkpoint, saved.event_id, data["rule"])


def consume_delivery(paper: PaperRepository, writer: WriterConnection, row: OutboxEvent) -> None:
    """Replay the audited, contiguous SYSTEM event receipt without advancing the cursor."""
    payload = cast("dict[str, Any]", row.payload)
    fields = {
        "format",
        "transition_event_id",
        "event_ordinal",
        "received_event_json",
        "dispatch_key",
        "trade_id",
        "checkpoint_event_id",
        "processing_saved_event_id",
        "cursor_audit_sequence",
        "deadline_mono_ns",
    }
    if (
        type(payload) is not dict
        or set(payload) != fields
        or payload["format"] != "trader.native-paper-protection-delivery.v1"
        or any(
            type(payload[key]) is not str
            for key in fields
            - {"event_ordinal", "cursor_audit_sequence", "dispatch_key", "deadline_mono_ns"}
        )
        or type(payload["event_ordinal"]) is not int
        or payload["event_ordinal"] < 0
        or type(payload["deadline_mono_ns"]) is not int
        or payload["deadline_mono_ns"] <= 0
        or (
            payload["cursor_audit_sequence"] is not None
            and (
                type(payload["cursor_audit_sequence"]) is not int
                or payload["cursor_audit_sequence"] <= 0
            )
        )
        or type(payload["dispatch_key"]) is not list
        or len(payload["dispatch_key"]) != _DISPATCH_KEY_ARITY
        or any(
            type(value) is not kind
            for value, kind in zip(payload["dispatch_key"], (str, str, int, int), strict=True)
        )
        or AuditLog(writer, paper.owner.clock).payload(row.audit_sequence) != payload
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_CLOSED_DELIVERY_REQUIRED")
    anchors = writer.query(
        "SELECT action,book,component,database_name,actor,risk_record_hash "
        "FROM audit_log WHERE seq=?",
        (row.audit_sequence,),
    )
    if anchors != [
        (
            PROTECTION_CONSUMPTION_KIND,
            RiskBook.PAPER.value,
            "paper.protection.delivery",
            "paper.db",
            "SYSTEM",
            None,
        )
    ]:
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_AUDIT_OWNER_CHANGED")
    journal = paper._risk
    if journal is None:
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    checkpoint = journal._event(writer, payload["checkpoint_event_id"])
    saved = _saved_id(paper, writer, payload["transition_event_id"])
    ordinal = payload["event_ordinal"]
    if (
        checkpoint.sequence >= row.sequence
        or checkpoint.audit_sequence >= row.audit_sequence
        or saved.sequence >= checkpoint.sequence
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_CAUSAL_ORDER_CHANGED")
    event = _delivery_event(saved, ordinal)
    adapter: TypeAdapter[AlgoEvent | OrderEvent] = _ALGO_OR_ORDER_EVENT_ADAPTER
    received = adapter.validate_json(payload["received_event_json"], strict=True)
    if (
        canonical_bytes(loads_strict(payload["received_event_json"].encode("ascii")))
        != payload["received_event_json"].encode("ascii")
        or received.stamp.received_mono_ns >= payload["deadline_mono_ns"]
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_CANONICAL_HORIZON_REQUIRED")
    original_body = loads_strict(adapter.dump_json(event))
    received_body = loads_strict(adapter.dump_json(received))
    if not isinstance(original_body, dict) or not isinstance(received_body, dict):
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_RECEIVED_BODY_CHANGED")
    original_stamp, received_stamp = original_body.pop("stamp"), received_body.pop("stamp")
    if (
        original_body != received_body
        or original_stamp["scope"] != received_stamp["scope"]
        or original_stamp["event_time_ms"] != received_stamp["event_time_ms"]
        or original_stamp["transaction_time_ms"] != received_stamp["transaction_time_ms"]
        or received.stamp.received_utc_ns < saved.transition.events[ordinal].due_utc_ns
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_RECEIVED_BODY_CHANGED")
    key = _delivery_key(writer, saved, event)
    record = _delivery_record(paper, writer, key)
    if payload["dispatch_key"] != [key.intent_id, key.purpose.value, key.attempt, key.slice]:
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_DISPATCH_CHANGED")
    check_delivery_consumption_owner(paper, writer, checkpoint, record, saved, ordinal)
    image = _checkpoint_image(
        paper, writer, _checkpoint_text(checkpoint, "cover_json").encode("ascii")
    )
    if payload["trade_id"] != image.trade.trade_id or _saved_id(
        paper, writer, payload["processing_saved_event_id"]
    ) != _checkpoint_saved(paper, writer, checkpoint, saved.transition.scope):
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_PROCESSING_CHANGED")
    earlier = writer.query(
        "SELECT seq FROM event_outbox WHERE kind=? AND seq<? AND "
        "json_extract(payload_json,'$.transition_event_id')=? AND "
        "json_extract(payload_json,'$.event_ordinal')=?",
        (PROTECTION_CONSUMPTION_KIND, row.sequence, saved.event_id, ordinal),
    )
    if earlier:
        raise AuditIntegrityError("PAPER_PROTECTION_DUPLICATE_DELIVERY_CONSUMPTION")
    _check_delivery_prefix(paper, writer, row, saved, ordinal)


def _delivery_cursor_through(
    paper: PaperRepository, writer: WriterConnection, consumer: str, audit_sequence: object
) -> int:
    if type(audit_sequence) is not int:
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_CURSOR_AUDIT_CHANGED")
    cursor = AuditLog(writer, paper.owner.clock).payload(audit_sequence)
    through = cursor.get("through")
    if cursor.get("consumer") != consumer or type(through) is not int:
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_CURSOR_AUDIT_CHANGED")
    return through


def _check_delivery_prefix(
    paper: PaperRepository,
    writer: WriterConnection,
    row: OutboxEvent,
    saved: PaperSaved,
    ordinal: int,
) -> None:
    payload = row.payload
    current = paper._risk_publication
    if current is None:
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_HISTORY_REQUIRED")
    from trader.store.repos.paper import _scope  # noqa: PLC0415 -- Exact original durable cursor grammar.

    consumer = "paper-events:" + _scope(saved.transition.scope)
    cursors = writer.query(
        "SELECT seq,payload_json FROM audit_log WHERE action='OUTBOX_ACK' AND seq<? AND "
        "json_extract(payload_json,'$.consumer')=? ORDER BY seq DESC LIMIT 1",
        (row.audit_sequence, consumer),
    )
    if payload["cursor_audit_sequence"] != (None if not cursors else cursors[0][0]):
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_CURSOR_PARENT_CHANGED")
    through = 0
    if cursors:
        through = _delivery_cursor_through(paper, writer, consumer, cursors[0][0])
    if through >= saved.sequence:
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_ALREADY_ACKNOWLEDGED")
    # Only the unacknowledged Saved suffix is inspected; older consumed history is not rescanned.
    for chain in read_items(writer, paper._chains.values()):
        if chain.scope != saved.transition.scope:
            continue
        for index in range(
            bisect_right(chain.sequences, through), bisect_right(chain.sequences, saved.sequence)
        ):
            previous = paper._saved_at(writer, chain, index)
            stop = (
                ordinal if previous.event_id == saved.event_id else len(previous.transition.events)
            )
            for prior_ordinal, delivery in enumerate(
                read_items(writer, previous.transition.events[:stop])
            ):
                prior = delivery.event
                if not isinstance(prior, (AlgoEvent, OrderEvent)):
                    continue
                primary = isinstance(prior, OrderEvent) and any(
                    DispatchRecord.from_body(loads_strict(body.encode("ascii"))).client_id
                    == prior.client_id
                    and key.purpose is DispatchPurpose.PRIMARY
                    for key, body in read_items(writer, current.machine.dispatches)
                )
                if primary:
                    receipts = writer.query(
                        "SELECT seq FROM event_outbox WHERE kind=? AND seq<? AND "
                        "json_extract(json_extract(payload_json,'$.plan_origin_json'),"
                        "'$.transition_event_id')=? AND "
                        "json_extract(json_extract(payload_json,'$.plan_origin_json'),'$.event_ordinal')=?",
                        (PAPER_RISK_EVENT_KIND, row.sequence, previous.event_id, prior_ordinal),
                    )
                else:
                    receipts = writer.query(
                        "SELECT seq FROM event_outbox WHERE kind=? AND seq<? AND "
                        "json_extract(payload_json,'$.transition_event_id')=? AND "
                        "json_extract(payload_json,'$.event_ordinal')=?",
                        (
                            PROTECTION_CONSUMPTION_KIND,
                            row.sequence,
                            previous.event_id,
                            prior_ordinal,
                        ),
                    )
                if len(receipts) != 1:
                    raise AuditIntegrityError("PAPER_PROTECTION_NONCONTIGUOUS_DELIVERY")
