"""Verified PAPER protection origins from the original committed Writer.

These records are DATA, never a send capability or an acknowledgement of an
effect.  The Source issues and retains the actor only after this read returns.
No Core/Recon database or caller-provided fill/stop is used here.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Same-package original PAPER replay, on its owned Writer.
from bisect import bisect_right
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from heapq import heappop, heappush
from typing import TYPE_CHECKING, Any, Literal, cast

from pydantic import TypeAdapter

from trader.risk.memory_store import EvaluationRequest, RecheckRequest, _request
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import _NATIVE_STORE_HEALTH_CONNECTION
from trader.store.repos.base import RepositoryConflictError, outbox_pending
from trader.store.repos.events import MAX_EVENT_BATCH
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
from trader_domain.brain_ids import EvidenceRef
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
    TradeRecord,
    TradeState,
)
from trader_domain.exec_plan import PlanFacts
from trader_domain.guard_wire import GateOrigin
from trader_domain.manage_vocab import ManageAction
from trader_domain.management_command import ManagementRequest
from trader_domain.paper_financial import encode_financial
from trader_domain.paper_ports import PaperSaved, encode_transition
from trader_domain.paper_protection import (
    PaperStopAdjustmentPreparation,
    PrimaryPlanFields,
    primary_plan_document,
    primary_plan_fields,
    protection_journal_data,
    stop_adjustment_preparation,
    stop_adjustment_preparation_bytes,
)
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import IntentEffect, RiskBook, WorkingType
from trader_domain.risk_records import RiskCheckRecord, plain_object
from trader_domain.risk_verdict import ApprovedOrderIntent, VerdictDecision
from trader_domain.user_events import AlgoEvent, OrderEvent
from trader_domain.venue_models import AlgoType, CancelRequest, OrderRequest, VenueFill

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from trader.risk.memory_store import DecisionReceipt
    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.paper import PaperRepository, _NativeFlatSource
    from trader.store.repos.paper_risk import PaperRiskPublication, PaperRiskRepository
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_ports import PaperEngineRecord, PaperFillFacts
    from trader_domain.paper_protection import ProtectionJournalData
    from trader_domain.venue_models import VenueScope

PROTECTION_CHECKPOINT_KIND = "PAPER_PROTECTION_CHECKPOINT_V1"
PAPER_PROTECTION_ADJUSTMENT_PREPARATION_V1 = "PAPER_PROTECTION_ADJUSTMENT_PREPARATION_V1"
_RECORD_HASH_HEX_LENGTH = 64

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
    return type(value) is dict and value.get("format") in {
        "trader.native-paper-protection-origin.v1",
        "trader.native-paper-protection-origin.v2",
    }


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
    management_command: ManagementRequest | None = None
    management_risk_check: RiskCheckRecord | None = None
    management_risk_prior_record_hash: str | None = None
    core_record_ref: str | None = None
    core_record_revision: int | None = None
    core_record_sha256: str | None = None
    replacement_deadline_mono_ns: int | None = None
    delivery_dispatch: DispatchRecord | None = None


@dataclass(frozen=True, slots=True)
class PaperManagementCurrentCut:
    """One current Writer DATA cut, separate from origin.saved's first fill.

    Rule is an observed existing closure proof, never new send authority.
    None TP bindings means no original durable semantic producer is available.
    """

    origin: PaperProtectionOrigin
    checkpoint_event_id: str
    cover_json: bytes
    saved: PaperSaved
    trade: TradeRecord
    dispatches: tuple[DispatchRecord, ...]
    take_profit_bindings: tuple[bytes, ...] | None
    rule: Literal["PROTECTION_CHECKPOINT_VERIFIED", "PROTECTION_CHECKPOINT_FLAT"]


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


def read_verified_primary_origin(
    paper: PaperRepository,
    writer: WriterConnection,
    publication_id: str,
    event_ordinal: int,
) -> tuple[PaperProtectionOrigin, str, bytes] | None:
    """Preserve the existing VERIFIED-only DATA/three-tuple contract."""
    current = _read_management_current_cut(
        paper, writer, publication_id, event_ordinal, None, required_status="VERIFIED"
    )
    return (
        None
        if current is None
        else (current.origin, current.checkpoint_event_id, current.cover_json)
    )


def read_management_current_cut(
    paper: PaperRepository,
    writer: WriterConnection,
    publication_id: str,
    event_ordinal: int,
    checkpoint: OutboxEvent,
) -> PaperManagementCurrentCut | None:
    """Read one selected current checkpoint and actual full fill/dispatch cut."""
    return _read_management_current_cut(
        paper, writer, publication_id, event_ordinal, checkpoint, required_status=None
    )


def _management_checkpoint_data(
    paper: PaperRepository,
    writer: WriterConnection,
    journal: PaperRiskRepository,
    origin: PaperProtectionOrigin,
    checkpoint: OutboxEvent | None,
    required_status: Literal["VERIFIED"] | None,
) -> (
    tuple[
        OutboxEvent,
        bytes,
        _CheckpointImage,
        Literal["PROTECTION_CHECKPOINT_VERIFIED", "PROTECTION_CHECKPOINT_FLAT"],
    ]
    | None
):
    if checkpoint is None:
        rows = tuple(
            read_items(
                writer,
                writer.query(
                    "SELECT event_id FROM event_outbox WHERE kind=? AND "
                    "json_extract(payload_json,'$.trade_id')=? ORDER BY seq DESC LIMIT 1",
                    (PROTECTION_CHECKPOINT_KIND, origin.trade_id),
                ),
            )
        )
        if not rows:
            return None
        if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not str:
            raise AuditIntegrityError("PAPER_MANAGEMENT_ACTUAL_CHECKPOINT_REQUIRED")
        checkpoint = journal._event(writer, rows[0][0])
    if (
        checkpoint.payload.get("primary_publication_id") != origin.publication_id
        or checkpoint.payload.get("event_ordinal") != origin.event_ordinal
    ):
        raise AuditIntegrityError("PAPER_MANAGEMENT_ORIGINAL_CHECKPOINT_COORDINATES_REQUIRED")
    _checkpoint_row(paper, writer, checkpoint)
    raw = _checkpoint_text(checkpoint, "cover_json").encode("ascii")
    image = _checkpoint_image(paper, writer, raw)
    if image.unsettled or image.status not in {"VERIFIED", "FLAT"}:
        return None
    if required_status is not None and image.status != required_status:
        return None
    rule: Literal["PROTECTION_CHECKPOINT_VERIFIED", "PROTECTION_CHECKPOINT_FLAT"] = (
        "PROTECTION_CHECKPOINT_VERIFIED"
        if image.status == "VERIFIED"
        else "PROTECTION_CHECKPOINT_FLAT"
    )
    return checkpoint, raw, image, rule


def _read_management_current_cut(
    paper: PaperRepository,
    writer: WriterConnection,
    publication_id: str,
    event_ordinal: int,
    checkpoint: OutboxEvent | None,
    *,
    required_status: Literal["VERIFIED"] | None,
) -> PaperManagementCurrentCut | None:
    """One canonical current-pair/whole-debt/checkpoint fold for both DATA readers."""
    paper._verify_native_owner()
    if writer.transaction_active or not paper.owner.audit_connection_is_owned(writer):
        raise RepositoryConflictError("PAPER_MANAGEMENT_ORIGINAL_COMMITTED_WRITER_REQUIRED")
    if type(publication_id) is not str or type(event_ordinal) is not int or event_ordinal < 0:
        raise RepositoryConflictError("PAPER_MANAGEMENT_ORIGINAL_COORDINATES_REQUIRED")
    journal, current = paper._risk, paper._risk_publication
    cut, saved = paper._financial_cut, paper._financial_saved
    if journal is None or current is None or cut is None or saved is None:
        return None
    origin = _protection_origin_at(paper, writer, publication_id, event_ordinal, current)
    if any(read_items(writer, journal.primary_effect_pending(writer, current, publication_id))):
        return None
    if saved.transition.scope != origin.dispatch.scope:
        raise AuditIntegrityError("PAPER_MANAGEMENT_CURRENT_SCOPE_REQUIRED")
    # The existing canonical source selector verifies the actual current risk/economic pair.
    source = journal.capture_source(writer, cut)
    if (
        source.risk_publication_id != current.event_id
        or sha256(encode_financial(cut)).hexdigest() != current.value.economic_cut_sha256
        or sha256(encode_transition(saved.transition)).hexdigest() != cut.transition_sha256
    ):
        raise AuditIntegrityError("PAPER_MANAGEMENT_CURRENT_PAIRED_CUT_REQUIRED")
    selected = _management_checkpoint_data(
        paper, writer, journal, origin, checkpoint, required_status
    )
    if selected is None:
        return None
    checkpoint, raw, image, rule = selected
    earlier = _checkpoint_saved(paper, writer, checkpoint, origin.dispatch.scope)
    _saved_ancestor(paper, writer, origin.saved, saved)
    _saved_ancestor(paper, writer, earlier, saved)
    check_checkpoint_closure(paper, writer, checkpoint, rule, earlier)
    if rule == "PROTECTION_CHECKPOINT_FLAT":
        _check_management_flat_episode(paper, writer, image, earlier, saved)
    else:
        _check_checkpoint_cover(paper, writer, image, saved, rule)
    identities = set(read_items(writer, image.trade.fill_ids))
    clients = {
        row.fill.client_id
        for row in read_items(writer, saved.transition.fills)
        if (row.fill.order_id, row.fill.trade_id) in identities
    }
    dispatches: list[DispatchRecord] = []
    for key, document in read_items(writer, current.machine.dispatches):
        record = DispatchRecord.from_body(loads_strict(document.encode("ascii")))
        if record.key != key:
            raise AuditIntegrityError("PAPER_MANAGEMENT_ORIGINAL_DISPATCH_KEY_CHANGED")
        if record.kind is not None and record.client_id in clients:
            dispatches.append(record)
    writer.check_read_budget()
    return PaperManagementCurrentCut(
        origin, checkpoint.event_id, raw, saved, image.trade, tuple(dispatches), None, rule
    )


def _check_management_flat_episode(
    paper: PaperRepository,
    writer: WriterConnection,
    image: _CheckpointImage,
    earlier: PaperSaved,
    saved: PaperSaved,
) -> None:
    """Attribute an already proven flat episode in a later complete native cut.

    The caller proves global flat/cleanup at ``earlier`` with the unchanged
    checkpoint closure. A later owned episode may now carry the instrument's
    net position; its existence cannot reopen or erase this episode's fills.
    """
    original = _checkpoint_engine(writer, image, earlier)
    current = _checkpoint_engine(writer, image, saved)
    records = _management_dispatches(paper, writer, image.trade)
    _check_cover_position(
        writer, image, saved.transition.fills, current, management_records=records
    )
    management = {record.key for record in records}
    original_orders = tuple(
        row
        for row in read_items(writer, original.orders)
        if row.request.dispatch_key.intent_id == image.intent_id
        or row.request.dispatch_key in management
    )
    current_orders = tuple(
        row
        for row in read_items(writer, current.orders)
        if row.request.dispatch_key.intent_id == image.intent_id
        or row.request.dispatch_key in management
    )
    original_algos = tuple(
        row
        for row in read_items(writer, original.algos)
        if row.request.dispatch_key.intent_id == image.intent_id
    )
    current_algos = tuple(
        row
        for row in read_items(writer, current.algos)
        if row.request.dispatch_key.intent_id == image.intent_id
    )
    if (
        not original_orders
        or {row.order_id: row.request for row in original_orders}
        != {row.order_id: row.request for row in current_orders}
        or {row.algo_id: row.request for row in original_algos}
        != {row.algo_id: row.request for row in current_algos}
        or any(
            row.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED} for row in current_orders
        )
        or any(row.status is AlgoStatus.NEW for row in current_algos)
    ):
        raise AuditIntegrityError("PAPER_MANAGEMENT_FLAT_EPISODE_LINEAGE_CHANGED")
    order_ids = {row.order_id for row in original_orders}
    original_fills = {
        (row.fill.order_id, row.fill.trade_id): row
        for row in read_items(writer, earlier.transition.fills)
        if row.fill.key == image.trade.key and row.fill.order_id in order_ids
    }
    current_fills = {
        (row.fill.order_id, row.fill.trade_id): row
        for row in read_items(writer, saved.transition.fills)
        if row.fill.key == image.trade.key and row.fill.order_id in order_ids
    }
    if original_fills != current_fills:
        raise AuditIntegrityError("PAPER_MANAGEMENT_FLAT_EPISODE_FILLS_CHANGED")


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
    if document.get("format") in {
        "trader.native-plan-origin.v1",
        "trader.native-plan-origin.v2",
        "trader.native-plan-origin.v3",
    }:
        primary_plan_document(value.plan_origin_json)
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
            if document.get("format") in {
                "trader.native-plan-origin.v1",
                "trader.native-plan-origin.v2",
                "trader.native-plan-origin.v3",
            }:
                primary_plan_document(prior.plan_origin_json)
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
    document = primary_plan_document(plan)

    def build_plan() -> PrimaryPlanFields:
        approval = _APPROVED_ORDER_INTENT_ADAPTER.validate_json(
            document["approval_json"], strict=True
        )
        spec = _INSTRUMENT_RISK_SPEC_ADAPTER.validate_json(document["spec_json"], strict=True)
        facts = _PLAN_FACTS_ADAPTER.validate_json(document["facts_json"], strict=True)
        request = _ORDER_REQUEST_ADAPTER.validate_json(document["request_json"], strict=True)
        approval.verify()
        return PrimaryPlanFields(
            approval, spec, facts, request, document.get("management_entry_json")
        )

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


def check_checkpoint(
    paper: PaperRepository,
    writer: WriterConnection,
    payload: object,
    *,
    checkpoint: OutboxEvent | None = None,
) -> PaperProtectionOrigin:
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
    if (
        type(payload) is not dict
        or set(payload) != fields
        or payload["format"] != "trader.native-paper-protection-checkpoint.v1"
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

    return origin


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
) -> None:
    paper._home(writer)
    if (
        paper._risk is None
        or checkpoint.kind != PROTECTION_CHECKPOINT_KIND
        or paper._risk._event(writer, checkpoint.event_id) != checkpoint
        or AuditLog(writer, paper.owner.clock).payload(checkpoint.audit_sequence)
        != checkpoint.payload
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_EVENT_REQUIRED")
    check_checkpoint(paper, writer, checkpoint.payload, checkpoint=checkpoint)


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
    *,
    management_records: tuple[DispatchRecord, ...] = (),
) -> None:
    """Join complete native fills, own entry/reductions and the actual signed position."""
    trade = image.trade
    orders = {row.order_id: row for row in read_items(writer, engine.orders)}
    if len(orders) != len(engine.orders):
        raise AuditIntegrityError("PAPER_PROTECTION_NATIVE_ORDER_IDS_CHANGED")
    entries: set[tuple[str, str]] = set()
    attributed: set[tuple[str, str]] = set()
    management = {record.key for record in management_records}
    normal_reduction = False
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
        normal = order.request.dispatch_key in management
        if order.request.dispatch_key.intent_id != image.intent_id and not normal:
            continue
        if fill.client_id in trade.entry_client_ids:
            if fill.side is not trade.entry_side:
                raise AuditIntegrityError("PAPER_PROTECTION_ENTRY_FILL_SIDE_CHANGED")
            filled += Fraction(fill.quantity)
            entries.add((fill.order_id, fill.trade_id))
        else:
            if (
                fill.side is trade.entry_side
                or not order.request.reduce_only
                or order.request.dispatch_key.purpose is DispatchPurpose.PRIMARY
            ):
                raise AuditIntegrityError("PAPER_PROTECTION_REDUCING_FILL_REQUIRED")
            reduced += Fraction(fill.quantity)
            normal_reduction = normal_reduction or normal
        attributed.add((fill.order_id, fill.trade_id))
    if (
        filled != Fraction(trade.filled_quantity)
        or reduced != Fraction(trade.reduced_quantity)
        or (
            set(read_items(writer, trade.fill_ids)) != attributed
            and (normal_reduction or set(trade.fill_ids) != entries)
        )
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
    _check_checkpoint_cover(paper, writer, image, saved, rule)


def _check_checkpoint_cover(
    paper: PaperRepository,
    writer: WriterConnection,
    image: _CheckpointImage,
    saved: PaperSaved,
    rule: str,
) -> None:
    engine = _checkpoint_engine(writer, image, saved)
    _check_cover_position(
        writer,
        image,
        saved.transition.fills,
        engine,
        management_records=_management_dispatches(paper, writer, image.trade),
    )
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
    _check_checkpoint_cover(paper, writer, image, saved, rule)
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


def _management_dispatch_origin(
    paper: PaperRepository, writer: WriterConnection, record: DispatchRecord
) -> ProtectionJournalData | None:
    """Join a current normal dispatch to its actual immutable native TX1 and Risk FULL.

    These reads follow the already replayed SYSTEM ledger, never a symbol guess
    or a new command registry. A completed command's original receipt stays
    historical DATA; it cannot authorize another write.
    """
    if record.key.purpose not in {
        DispatchPurpose.MANAGEMENT_CLOSE,
        DispatchPurpose.MANAGEMENT_REDUCE,
    }:
        return None
    if (
        record.origin is not GateOrigin.SYSTEM
        or record.safety_exit
        or not record.reduce_only
        or record.trade_id is None
        or _delivery_record(paper, writer, record.key) != record
        or paper._risk is None
    ):
        raise AuditIntegrityError("PAPER_MANAGEMENT_ACTUAL_DELIVERY_DISPATCH_REQUIRED")
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? AND "
        "json_extract(payload_json,'$.dispatch_json')=? ORDER BY seq",
        (PAPER_RISK_EVENT_KIND, canonical_bytes(record.body()).decode("ascii")),
    )
    for row in read_items(writer, rows):
        if len(row) != 1 or type(row[0]) is not str:
            raise AuditIntegrityError("PAPER_MANAGEMENT_ACTUAL_TX1_EVENT_REQUIRED")
        event = paper._risk._event(writer, row[0])
        value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
        if value.plan_origin_json is None:
            continue
        data = protection_journal_data(value.plan_origin_json)
        if data.phase != "TX1":
            continue
        if (
            data.record != record
            or data.management_command is None
            or data.management_command.intent.trade_ref != record.trade_id
            or data.management_risk_check is None
            or AuditLog(writer, paper.owner.clock).payload(event.audit_sequence) != event.payload
        ):
            raise AuditIntegrityError("PAPER_MANAGEMENT_ORIGINAL_DELIVERY_LINEAGE_CHANGED")
        receipt = _management_risk_receipt(
            paper,
            data.management_command,
            data.management_risk_check.record_hash,
            require_latest=False,
        )
        if receipt.records[-1] != data.management_risk_check:
            raise AuditIntegrityError("PAPER_MANAGEMENT_ORIGINAL_DELIVERY_RISK_CHANGED")
        return data
    raise AuditIntegrityError("PAPER_MANAGEMENT_ORIGINAL_DELIVERY_TX1_REQUIRED")


def _management_dispatches(
    paper: PaperRepository, writer: WriterConnection, trade: TradeRecord
) -> tuple[DispatchRecord, ...]:
    current = paper._risk_publication
    if current is None:
        raise AuditIntegrityError("PAPER_PROTECTION_CURRENT_PUBLICATION_REQUIRED")
    result: list[DispatchRecord] = []
    for key, body in read_items(writer, current.machine.dispatches):
        if key.purpose not in {DispatchPurpose.MANAGEMENT_CLOSE, DispatchPurpose.MANAGEMENT_REDUCE}:
            continue
        record = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        if (record.trade_id, record.scope, record.instrument) != (
            trade.trade_id,
            trade.scope,
            trade.key,
        ):
            continue
        if _management_dispatch_origin(paper, writer, record) is not None:
            result.append(record)
    return tuple(result)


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
    normal = _management_dispatch_origin(paper, writer, record)
    if (
        origin.trade_id != record.trade_id
        or (origin.dispatch.key.intent_id != record.key.intent_id and normal is None)
        or origin.dispatch.scope != record.scope
        or origin.dispatch.instrument != record.instrument
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_ORIGINAL_TRADE_CHANGED")
    return replace(origin, delivery_dispatch=record) if normal is not None else origin


def _check_delivery_parent(
    writer: WriterConnection,
    image: _CheckpointImage,
    record: DispatchRecord,
    saved: PaperSaved,
    event: AlgoEvent | OrderEvent,
    *,
    management_dispatch: DispatchRecord | None = None,
) -> None:
    if (
        (record.key.intent_id != image.intent_id and management_dispatch != record)
        or record.trade_id != image.trade.trade_id
        or record.scope != image.trade.scope
        or record.instrument != image.trade.key
        or record.origin is not GateOrigin.SYSTEM
    ):
        raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_DELIVERY_TRADE_REQUIRED")
    if record.key.purpose is not DispatchPurpose.PROTECT_STOP:
        normal = (
            management_dispatch == record
            and record.key.purpose
            in {DispatchPurpose.MANAGEMENT_CLOSE, DispatchPurpose.MANAGEMENT_REDUCE}
            and not record.safety_exit
        )
        if (
            type(event) is not OrderEvent
            or (not record.safety_exit and not normal)
            or not record.reduce_only
            or event.client_id != record.client_id
            or event.side != record.side
        ):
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
    normal = _management_dispatch_origin(paper, writer, record)
    _check_delivery_parent(
        writer,
        image,
        record,
        saved,
        event,
        management_dispatch=record if normal is not None else None,
    )
    if image.unsettled or image.status not in {"VERIFIED", "FLAT"}:
        raise AuditIntegrityError("PAPER_PROTECTION_DELIVERY_EFFECTS_STILL_PENDING")
    _check_checkpoint_cover(
        paper,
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


def _position_episode_owned(image: _CheckpointImage, engine: PaperEngineRecord) -> bool:
    """Follow native append order past actual flat boundaries, without a time heuristic."""
    orders = {row.order_id: row for row in engine.orders}
    net = Fraction(0)
    has_opening = foreign_opening = False
    for fill in engine.fills:
        order = orders.get(fill.order_id)
        if order is None:
            return False
        request = order.request
        net += Fraction(fill.quantity) * (1 if request.side is Side.BUY else -1)
        if not request.reduce_only:
            owned = (
                order.ownership is Ownership.OWN
                and request.dispatch_key.purpose is DispatchPurpose.PRIMARY
                and request.dispatch_key.intent_id == image.intent_id
                and request.client_id in image.trade.entry_client_ids
                and request.side is image.trade.entry_side
            )
            has_opening = has_opening or owned
            foreign_opening = foreign_opening or not owned
        if net == 0:
            has_opening = foreign_opening = False
    return net == Fraction(engine.quantity) and has_opening and not foreign_opening


def _owned_trade_at_position(
    writer: WriterConnection,
    image: _CheckpointImage,
    fills: tuple[PaperFillFacts, ...],
    engine: PaperEngineRecord,
    *,
    management_records: tuple[DispatchRecord, ...] = (),
) -> TradeRecord | None:
    """Reuse the complete native fill join; a stale or ambiguous cover grants no identity."""
    trade = image.trade
    if (
        trade.scope.book is not RiskBook.PAPER
        or trade.scope != engine.profile.capabilities.scope
        or trade.key != engine.profile.key
        or trade.state is TradeState.CLOSED
        or trade.open_quantity <= 0
        or Fraction(trade.open_quantity) * (1 if trade.entry_side is Side.BUY else -1)
        != Fraction(engine.quantity)
    ):
        return None
    try:
        _check_cover_position(writer, image, fills, engine, management_records=management_records)
    except AuditIntegrityError as error:
        # A retained cover can precede a real fill/ownership change. Its identity
        # is UNKNOWN until it joins this current position; never invent a successor.
        if str(error) in {
            "PAPER_PROTECTION_COMPLETE_POSITION_FILL_JOIN_REQUIRED",
            "PAPER_PROTECTION_SAVED_FILL_OWNER_CHANGED",
            "PAPER_PROTECTION_ENTRY_FILL_SIDE_CHANGED",
            "PAPER_PROTECTION_REDUCING_FILL_REQUIRED",
        }:
            return None
        raise
    return trade if _position_episode_owned(image, engine) else None


def capture_owned_trade_records(
    paper: PaperRepository, writer: WriterConnection, cut: PaperFinancialCut
) -> tuple[TradeRecord, ...]:
    """Read actual retained trades against the same Writer's complete current cut.

    This supplies calculation DATA only. It neither completes PROTECT_FILL debt
    nor requires a verified stop to identify an owned position for INV20.
    """
    paper._home(writer)
    journal, current = paper._risk, paper._risk_publication
    if (
        not paper.owner.audit_connection_is_owned(writer)
        or paper._financial_cut is None
        or paper._financial_cut_sha256 != sha256(encode_financial(cut)).hexdigest()
        or journal is None
        or current is None
        or journal._publication is not current
    ):
        raise RepositoryConflictError("PAPER_PROTECTION_CURRENT_OWNED_TRADE_SOURCE_REQUIRED")
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq",
        (PROTECTION_CHECKPOINT_KIND,),
    )
    latest: dict[str, OutboxEvent] = {}
    for row in read_items(writer, rows):
        if len(row) != 1 or type(row[0]) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_ROW_REQUIRED")
        event = journal._event(writer, row[0])
        trade_id = event.payload.get("trade_id")
        if type(trade_id) is not str:
            raise AuditIntegrityError("PAPER_PROTECTION_ACTUAL_CHECKPOINT_FIELDS_REQUIRED")
        latest[trade_id] = event
    candidates: dict[object, list[TradeRecord]] = {}
    for trade_id in ordered_keys(writer, latest):
        event = latest[trade_id]
        _checkpoint_row(paper, writer, event)
        image = _checkpoint_image(
            paper, writer, _checkpoint_text(event, "cover_json").encode("ascii")
        )
        saved = tuple(
            chain.latest
            for chain in read_items(writer, paper._chains.values())
            if chain.scope == image.trade.scope and chain.latest.transition.state in cut.states
        )
        if len(saved) != 1:
            continue
        engine = _checkpoint_engine(writer, image, saved[0])
        trade = _owned_trade_at_position(
            writer,
            image,
            saved[0].transition.fills,
            engine,
            management_records=_management_dispatches(paper, writer, image.trade),
        )
        if trade is not None:
            candidates.setdefault(trade.key, []).append(trade)
    return tuple(
        sorted(
            (trades[0] for trades in candidates.values() if len(trades) == 1),
            key=lambda trade: trade.trade_id,
        )
    )


def _management_risk_receipt(
    paper: PaperRepository,
    command: ManagementRequest,
    expected_record_hash: str,
    *,
    require_latest: bool = True,
) -> DecisionReceipt:
    """Select the original native repository's exact committed evaluation/recheck chain."""
    journal = paper._risk
    graph = None if journal is None else journal._risk_graph
    if graph is None:
        raise RepositoryConflictError("PAPER_MANAGEMENT_NATIVE_RISK_HISTORY_REQUIRED")
    _evaluation, key, content = _request(EvaluationRequest(command.intent))
    receipt = graph._head.receipts.get(key)
    seen: set[str] = set()
    while receipt is not None:
        if receipt.request_content != content or not receipt.records:
            raise AuditIntegrityError("PAPER_MANAGEMENT_ORIGINAL_RISK_REQUEST_CHANGED")
        check = receipt.records[-1]
        if type(check) is not RiskCheckRecord or check.record_hash in seen:
            raise AuditIntegrityError("PAPER_MANAGEMENT_ORIGINAL_RISK_CHAIN_CHANGED")
        seen.add(check.record_hash)
        check.verify()
        _recheck, next_key, next_content = _request(
            RecheckRequest(command.intent, check.record_hash)
        )
        if next_content != content:
            raise AuditIntegrityError("PAPER_MANAGEMENT_ORIGINAL_RISK_REQUEST_CHANGED")
        following = graph._head.receipts.get(next_key)
        if following is None or (check.record_hash == expected_record_hash and not require_latest):
            verdict = receipt.answer.verdict
            if (
                check.record_hash != expected_record_hash
                or check.intent_id != command.intent.intent_id
                or check.book is not RiskBook.PAPER
                or canonical_bytes(check.intent) != canonical_bytes(plain_object(command.intent))
                or canonical_bytes(check.verdict) != canonical_bytes(verdict.to_record())
                or verdict.dry_run
                or verdict.effect is not IntentEffect.RISK_REDUCING
                or verdict.decision is not VerdictDecision.APPROVED
            ):
                raise RepositoryConflictError("PAPER_MANAGEMENT_CURRENT_REDUCING_RECEIPT_REQUIRED")
            return receipt
        receipt = following
    raise RepositoryConflictError("PAPER_MANAGEMENT_ACTUAL_RISK_RECEIPT_REQUIRED")


def capture_management_origin(  # noqa: PLR0913 -- Original Core row DATA and exact native Risk predecessor stay explicit.
    paper: PaperRepository,
    writer: WriterConnection,
    command: ManagementRequest,
    *,
    risk_record_hash: str,
    core_record_ref: str,
    core_record_revision: int,
    core_record_sha256: str,
    replacement_deadline_mono_ns: int | None = None,
) -> PaperProtectionOrigin:
    """Read normal known-entry lineage, without creating a fill-protection obligation.

    Core row references are DATA supplied by the original native Core capture.
    Its owner rechecks them outside Paper I/O; this read grants no cross-DB lease.
    """
    paper._home(writer)
    if writer.transaction_active or type(command) is not ManagementRequest:
        raise RepositoryConflictError("PAPER_MANAGEMENT_ORIGINAL_COMMITTED_READ_REQUIRED")
    TypeAdapter(EvidenceRef).validate_python(core_record_ref, strict=True)
    if type(core_record_revision) is not int or core_record_revision < 0:
        raise RepositoryConflictError("PAPER_MANAGEMENT_ORIGINAL_CORE_REVISION_REQUIRED")
    if (
        type(core_record_sha256) is not str
        or len(core_record_sha256) != _RECORD_HASH_HEX_LENGTH
        or any(c not in "0123456789abcdef" for c in core_record_sha256)
    ):
        raise RepositoryConflictError("PAPER_MANAGEMENT_ORIGINAL_CORE_HASH_REQUIRED")
    cut, journal, current = paper._financial_cut, paper._risk, paper._risk_publication
    if cut is None or journal is None or current is None:
        raise RepositoryConflictError("PAPER_MANAGEMENT_CURRENT_POSITION_HISTORY_REQUIRED")
    matches = tuple(
        trade
        for trade in capture_owned_trade_records(paper, writer, cut)
        if trade.trade_id == command.intent.trade_ref and trade.key == command.intent.instrument_key
    )
    if len(matches) != 1:
        raise RepositoryConflictError("PAPER_MANAGEMENT_CURRENT_OWNED_POSITION_REQUIRED")
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? AND "
        "json_extract(payload_json,'$.trade_id')=? ORDER BY seq DESC LIMIT 1",
        (PROTECTION_CHECKPOINT_KIND, matches[0].trade_id),
    )
    if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not str:
        raise RepositoryConflictError("PAPER_MANAGEMENT_ACTUAL_CHECKPOINT_REQUIRED")
    checkpoint = journal._event(writer, rows[0][0])
    _checkpoint_row(paper, writer, checkpoint)
    ordinal = checkpoint.payload.get("event_ordinal")
    if type(ordinal) is not int:
        raise AuditIntegrityError("PAPER_PROTECTION_EFFECT_COORDINATES_CHANGED")
    origin = _protection_origin_at(
        paper,
        writer,
        _checkpoint_text(checkpoint, "primary_publication_id"),
        ordinal,
        current,
    )
    if (
        origin.trade_id != matches[0].trade_id
        or origin.dispatch.scope.book is not RiskBook.PAPER
        or command.operation_horizon is None
    ):
        raise RepositoryConflictError("PAPER_MANAGEMENT_ORIGINAL_TRADE_HORIZON_REQUIRED")
    receipt = _management_risk_receipt(paper, command, risk_record_hash)
    check = receipt.records[-1]
    if type(check) is not RiskCheckRecord:
        raise AuditIntegrityError("PAPER_MANAGEMENT_ACTUAL_RISK_CHECK_REQUIRED")
    return replace(
        origin,
        management_command=command,
        management_risk_check=check,
        management_risk_prior_record_hash=(
            receipt.request.prior_record_hash
            if isinstance(receipt.request, RecheckRequest)
            else None
        ),
        core_record_ref=core_record_ref,
        core_record_revision=core_record_revision,
        core_record_sha256=core_record_sha256,
        replacement_deadline_mono_ns=replacement_deadline_mono_ns,
    )


def _management_adjustment_command_bytes(command: ManagementRequest) -> bytes:
    return canonical_bytes(loads_strict(TypeAdapter(ManagementRequest).dump_json(command)))


def _management_adjustment_event(
    paper: PaperRepository,
    writer: WriterConnection,
    event_id: str,
) -> tuple[OutboxEvent, PaperStopAdjustmentPreparation]:
    journal = paper._risk
    if journal is None:
        raise RepositoryConflictError("PAPER_MANAGEMENT_ADJUSTMENT_NATIVE_JOURNAL_REQUIRED")
    event = journal._event(writer, event_id)
    if (
        event.kind != PAPER_PROTECTION_ADJUSTMENT_PREPARATION_V1
        or AuditLog(writer, paper.owner.clock).payload(event.audit_sequence) != event.payload
    ):
        raise AuditIntegrityError("PAPER_MANAGEMENT_ADJUSTMENT_AUDIT_CHANGED")
    prepared = stop_adjustment_preparation(canonical_bytes(event.payload))
    return event, prepared


def read_management_adjustment(
    paper: PaperRepository,
    writer: WriterConnection,
    command: ManagementRequest,
) -> tuple[OutboxEvent, PaperStopAdjustmentPreparation] | None:
    """Read the first original preparation even after its action cap or before TX1.

    This is committed-history DATA. No fresh clock, replacement window or new
    command is derived from the absence of a SYSTEM dispatch.
    """
    paper._home(writer)
    if (
        type(command) is not ManagementRequest
        or not paper.owner.audit_connection_is_owned(writer)
        or paper._risk is None
    ):
        raise RepositoryConflictError("PAPER_MANAGEMENT_ADJUSTMENT_ORIGINAL_WRITER_REQUIRED")
    writer.check_read_budget()
    first: tuple[OutboxEvent, PaperStopAdjustmentPreparation] | None = None
    after = 0
    expected = _management_adjustment_command_bytes(command)
    # The original caller has entered its existing Writer budget and replayed
    # _sync. Validate the known-kind history before treating any missing id or
    # unsupported schema as absence; no SQL JSON predicate may skip such a row.
    while rows := writer.query(
        "SELECT seq,event_id FROM event_outbox WHERE kind=? AND seq>? ORDER BY seq LIMIT ?",
        (PAPER_PROTECTION_ADJUSTMENT_PREPARATION_V1, after, MAX_EVENT_BATCH),
    ):
        for row in read_items(writer, rows):
            if (
                len(row) != 2  # noqa: PLR2004 -- The existing query selects seq and event_id.
                or type(row[0]) is not int
                or row[0] <= after
                or type(row[1]) is not str
            ):
                raise AuditIntegrityError("PAPER_MANAGEMENT_ADJUSTMENT_ORIGINAL_EVENT_REQUIRED")
            event, prepared = _management_adjustment_event(paper, writer, row[1])
            if event.sequence != row[0]:
                raise AuditIntegrityError("PAPER_MANAGEMENT_ADJUSTMENT_EVENT_SEQUENCE_CHANGED")
            after = event.sequence
            if prepared.management_risk_check.intent_id != command.intent.intent_id:
                continue
            if _management_adjustment_command_bytes(prepared.management_command) != expected:
                raise AuditIntegrityError("PAPER_MANAGEMENT_ADJUSTMENT_ORIGINAL_COMMAND_CHANGED")
            if first is None:
                first = event, prepared
            else:
                _check_management_adjustment_binding(first[1], prepared)
    return first


def _check_management_adjustment_binding(
    original: PaperStopAdjustmentPreparation, proposed: PaperStopAdjustmentPreparation
) -> None:
    # A later observation cannot replace the original cap or preparation facts.
    # Only the immutable command/origin/Risk/Core identity must still be the same.
    if (
        _management_adjustment_command_bytes(original.management_command)
        != _management_adjustment_command_bytes(proposed.management_command)
        or original.primary_publication_id != proposed.primary_publication_id
        or original.event_ordinal != proposed.event_ordinal
        or original.management_risk_check.to_json() != proposed.management_risk_check.to_json()
        or original.management_risk_prior_record_hash != proposed.management_risk_prior_record_hash
        or original.core_record_ref != proposed.core_record_ref
        or original.core_record_revision != proposed.core_record_revision
        or original.core_record_sha256 != proposed.core_record_sha256
        or (original.boot_id, original.time_namespace)
        != (proposed.boot_id, proposed.time_namespace)
    ):
        raise RepositoryConflictError("PAPER_MANAGEMENT_ADJUSTMENT_ORIGINAL_BINDING_CHANGED")


def _check_management_adjustment_predecessor(
    paper: PaperRepository, writer: WriterConnection, prepared: PaperStopAdjustmentPreparation
) -> None:
    origin = capture_management_origin(
        paper,
        writer,
        prepared.management_command,
        risk_record_hash=prepared.management_risk_check.record_hash,
        core_record_ref=prepared.core_record_ref,
        core_record_revision=prepared.core_record_revision,
        core_record_sha256=prepared.core_record_sha256,
        replacement_deadline_mono_ns=prepared.replacement_deadline_mono_ns,
    )
    if (
        (origin.publication_id, origin.event_ordinal)
        != (prepared.primary_publication_id, prepared.event_ordinal)
        or origin.management_risk_check != prepared.management_risk_check
        or origin.management_risk_prior_record_hash != prepared.management_risk_prior_record_hash
    ):
        raise RepositoryConflictError("PAPER_MANAGEMENT_ADJUSTMENT_ORIGINAL_ORIGIN_CHANGED")
    previous = latest_checkpoint(paper, writer, origin)
    if previous is None or previous[1] != prepared.before_cover_json.encode("ascii"):
        raise RepositoryConflictError("PAPER_MANAGEMENT_ADJUSTMENT_CURRENT_PREDECESSOR_CHANGED")
    image = _checkpoint_image(paper, writer, previous[1])
    saved = paper._financial_saved
    if (
        image.status != "VERIFIED"
        or image.unsettled
        or image.trade != prepared.before
        or saved is None
        or saved.transition.scope != prepared.before.scope
    ):
        raise RepositoryConflictError("PAPER_MANAGEMENT_ADJUSTMENT_VERIFIED_PREDECESSOR_REQUIRED")
    _check_checkpoint_cover(paper, writer, image, saved, "PROTECTION_CHECKPOINT_VERIFIED")


def _check_new_management_adjustment(
    paper: PaperRepository,
    writer: WriterConnection,
    source: _NativeFlatSource,
    captured: object,
    prepared: PaperStopAdjustmentPreparation,
    encoded: bytes,
) -> None:
    fresh = source.check_management_adjustment_preparation(captured, writer)
    if (
        type(fresh) is not PaperStopAdjustmentPreparation
        or stop_adjustment_preparation_bytes(fresh) != encoded
    ):
        raise RepositoryConflictError("PAPER_MANAGEMENT_ADJUSTMENT_CAPTURE_CHANGED")
    now = paper.owner.clock.monotonic_ns()
    if (
        type(now) is not int
        or now < prepared.prepared_mono_ns
        or now >= prepared.replacement_deadline_mono_ns
    ):
        raise RepositoryConflictError("PAPER_MANAGEMENT_ADJUSTMENT_ORIGINAL_CAP_EXPIRED")


def publish_management_adjustment(
    paper: PaperRepository, writer: WriterConnection, captured: object
) -> tuple[OutboxEvent, PaperStopAdjustmentPreparation]:
    """Keep one unexecuted preparation in its first actual owned Writer FULL."""
    paper._home(writer)
    if writer.transaction_active:
        raise RepositoryConflictError("PAPER_MANAGEMENT_ADJUSTMENT_COMMITTED_SOURCE_REQUIRED")
    source = _checkpoint_source(paper)
    prepared = source.management_adjustment_preparation(captured, writer)
    if type(prepared) is not PaperStopAdjustmentPreparation:
        raise RepositoryConflictError("PAPER_MANAGEMENT_ADJUSTMENT_NATIVE_PREPARATION_REQUIRED")
    deadline = source.management_adjustment_read_deadline(captured, writer)
    budget = read_check(paper, writer, deadline)
    with writer.read_budget(budget):
        paper._sync(writer, paper._financial_scopes)
        original = read_management_adjustment(paper, writer, prepared.management_command)
        if original is not None:
            _check_management_adjustment_binding(original[1], prepared)
            return original
        encoded = stop_adjustment_preparation_bytes(prepared)
        _check_new_management_adjustment(paper, writer, source, captured, prepared, encoded)
        _check_management_adjustment_predecessor(paper, writer, prepared)
    payload = plain_object(loads_strict(encoded))
    with writer.transaction(), writer.read_budget(budget):
        # This callback is synchronous and DB-only. Its original Core/clock
        # admission is rechecked before this first metadata append.
        _check_new_management_adjustment(paper, writer, source, captured, prepared, encoded)
        context = AuditContext("SYSTEM", "paper.protection.adjustment.prepared", RiskBook.PAPER)
        audit = AuditLog(writer, paper.owner.clock).append_pending(
            PAPER_PROTECTION_ADJUSTMENT_PREPARATION_V1, payload, context
        )
        event_id = outbox_pending(
            writer,
            paper.owner.clock,
            context,
            PAPER_PROTECTION_ADJUSTMENT_PREPARATION_V1,
            payload,
            audit.sequence,
        )
        result = _management_adjustment_event(paper, writer, event_id)
        if result[1] != prepared:
            raise AuditIntegrityError("PAPER_MANAGEMENT_ADJUSTMENT_PREPARED_FULL_CHANGED")
    return result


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


def publish_checkpoint(  # noqa: PLR0915 -- Terminal checkpoint and delivery/effect receipts share one atomic FULL.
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
        return _read_recovery_outcome_owned(paper, writer, record, operation_id)


def _read_recovery_outcome_owned(
    paper: PaperRepository,
    writer: WriterConnection,
    record: DispatchRecord,
    operation_id: str,
) -> tuple[PaperSaved, str, str, LocalEvidence]:
    """Reuse the caller's actual Writer read budget for the original DATA body."""
    writer.check_read_budget()
    allowed = {
        DispatchPurpose.PROTECT_STOP,
        DispatchPurpose.PROTECT_TRAIL,
        DispatchPurpose.MANAGEMENT_CLOSE,
        DispatchPurpose.MANAGEMENT_REDUCE,
        DispatchPurpose.CANCEL_ENTRY,
    }
    if writer.transaction_active or record.key.purpose not in allowed:
        raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_RECOVERY_READ_REQUIRED")
    paper._sync(writer, paper._financial_scopes)
    saved = paper.operation(record.scope, operation_id)
    journal, current = paper._risk, paper._risk_publication
    if saved is None or journal is None or current is None:
        raise RepositoryConflictError("PAPER_PROTECTION_RECOVERY_FULL_STILL_UNKNOWN")
    expected_operation = (
        "SUBMIT_ALGO"
        if record.key.purpose in {DispatchPurpose.PROTECT_STOP, DispatchPurpose.PROTECT_TRAIL}
        else "CANCEL_ORDER"
        if record.key.purpose is DispatchPurpose.CANCEL_ENTRY
        else "SUBMIT_ORDER"
    )
    if saved.transition.operation != expected_operation:
        raise AuditIntegrityError(
            "PAPER_PROTECTION_RECOVERY_ORIGINAL_STOP_REQUIRED"
            if record.key.purpose is DispatchPurpose.PROTECT_STOP
            else "PAPER_PROTECTION_RECOVERY_ORIGINAL_OPERATION_REQUIRED"
        )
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
                and system_origin_is_protection(value.plan_origin_json)
                and origin.get("phase") == "TX2"
            ):
                if value.order_evidence_json is None:
                    raise AuditIntegrityError("PAPER_PROTECTION_RECOVERY_ORIGINAL_TX2_REQUIRED")
                sent = _LOCAL_EVIDENCE_ADAPTER.validate_json(value.order_evidence_json, strict=True)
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


def read_management_status(
    paper: PaperRepository,
    writer: WriterConnection,
    command: ManagementRequest,
    operation_id: str,
    *,
    deadline_ns: int,  # noqa: ARG001 -- Preserve the interface; the caller owns this deadline's active Writer read budget.
) -> tuple[str | None, int, DispatchRecord | None, PaperSaved | None]:
    """Read actual dispatch/paired FULL before testing a new action's send horizon."""
    paper._home(writer)
    journal, current = paper._risk, paper._risk_publication
    if writer.transaction_active or journal is None or current is None:
        raise RepositoryConflictError("PAPER_MANAGEMENT_ORIGINAL_STATUS_SOURCE_REQUIRED")
    purposes = {
        ManageAction.CLOSE: DispatchPurpose.MANAGEMENT_CLOSE,
        ManageAction.REDUCE: DispatchPurpose.MANAGEMENT_REDUCE,
        ManageAction.TIGHTEN_STOP: DispatchPurpose.PROTECT_STOP,
        ManageAction.ADD_TRAIL: DispatchPurpose.PROTECT_TRAIL,
        ManageAction.CANCEL_ENTRY: DispatchPurpose.CANCEL_ENTRY,
    }
    matches = tuple(
        DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        for key, body in read_items(writer, current.machine.dispatches)
        if key.intent_id == command.intent.intent_id
        and key.purpose is purposes[command.step.action]
    )
    if not matches:
        prepared = read_management_adjustment(paper, writer, command)
        if prepared is not None:
            return "PREPARED", prepared[0].audit_sequence, None, None
        return None, current.audit_sequence, None, None
    if len(matches) != 1:
        return "UNKNOWN", current.audit_sequence, None, None
    record = matches[0]
    rows = writer.query(
        "SELECT event_id FROM event_outbox WHERE kind=? AND "
        "json_extract(payload_json,'$.dispatch_json')=? ORDER BY seq DESC LIMIT 1",
        (PAPER_RISK_EVENT_KIND, canonical_bytes(record.body()).decode("ascii")),
    )
    if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not str:
        raise AuditIntegrityError("PAPER_MANAGEMENT_ACTUAL_STATUS_EVENT_REQUIRED")
    event = journal._event(writer, rows[0][0])
    value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
    if value.plan_origin_json is None:
        raise AuditIntegrityError("PAPER_MANAGEMENT_ORIGINAL_STATUS_COMMAND_REQUIRED")
    data = protection_journal_data(value.plan_origin_json)
    if data.management_command != command or data.record != record:
        raise AuditIntegrityError("PAPER_MANAGEMENT_ORIGINAL_STATUS_COMMAND_CHANGED")
    state = dict(current.machine.dispatch_states).get(record.key)
    if state not in {"SENT", "OUTCOME"}:
        return state, current.audit_sequence, record, None
    try:
        saved, _publication, _digest, _sent = _read_recovery_outcome_owned(
            paper, writer, record, operation_id
        )
    except RepositoryConflictError as error:
        if str(error) == "PAPER_PROTECTION_RECOVERY_FULL_STILL_UNKNOWN":
            return state, current.audit_sequence, record, None
        raise
    latest = tuple(
        chain.latest
        for chain in read_items(writer, paper._chains.values())
        if chain.scope == record.scope
    )
    if len(latest) != 1:
        raise AuditIntegrityError("PAPER_MANAGEMENT_CURRENT_SAVED_STATUS_REQUIRED")
    _saved_ancestor(paper, writer, saved, latest[0])
    return state, current.audit_sequence, record, latest[0]


def check_system_origin(  # noqa: C901 -- One same-FULL lineage/outcome proof with optional native management metadata.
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
    if data.management_command is not None:
        if data.management_risk_check is None:
            raise AuditIntegrityError("PAPER_MANAGEMENT_ACTUAL_RISK_RECEIPT_REQUIRED")
        receipt = _management_risk_receipt(
            paper,
            data.management_command,
            data.management_risk_check.record_hash,
            require_latest=data.phase in {"TX1", "TX2"},
        )
        if receipt.records[-1] != data.management_risk_check:
            raise AuditIntegrityError("PAPER_MANAGEMENT_ORIGINAL_RISK_CHECK_CHANGED")
        origin = replace(
            origin,
            management_command=data.management_command,
            management_risk_check=data.management_risk_check,
            management_risk_prior_record_hash=data.management_risk_prior_record_hash,
            core_record_ref=data.core_record_ref,
            core_record_revision=data.core_record_revision,
            core_record_sha256=data.core_record_sha256,
            replacement_deadline_mono_ns=data.replacement_deadline_mono_ns,
        )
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
            if data.record.key.purpose
            in {DispatchPurpose.PROTECT_STOP, DispatchPurpose.PROTECT_TRAIL}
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
