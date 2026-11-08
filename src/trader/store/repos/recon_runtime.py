"""E13 native reconciliation inventory from one verified FULL Store observation.

These snapshots are DATA. They cannot acknowledge an order, restore LIVE, or
clear a risk hold. The service owns the read pass and the separate adoption act.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256
from types import FunctionType, MethodType, ModuleType
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.connection import WriterConnection
from trader.store.journal_db import DbJournal, key_text, system_orders_for
from trader.store.migrate import require_full
from trader.store.repos import execution as _system_query_protocol
from trader.store.repos.base import RepositoryConflictError, effect_hash, load_row, outbox_pending
from trader.store.repos.events import read_events
from trader.store.repos.execution import (
    _NATIVE_SYSTEM_QUERY_HISTORY_CAPSULE,
    _NATIVE_SYSTEM_QUERY_HISTORY_PENDING_CODE,
    _NATIVE_SYSTEM_QUERY_HISTORY_PENDING_GLOBALS,
    _NATIVE_SYSTEM_QUERY_HISTORY_PENDING_ORIGINAL,
    _NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_CODE,
    _NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_ORIGINAL,
    _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_CODE,
    _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_GLOBALS,
    _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_ORIGINAL,
    _NATIVE_SYSTEM_QUERY_PROTOCOL_CAPSULE,
    IntentRepository,
    OwnershipSnapshot,
    OwnershipSystemQueryCause,
    PositionAbsenceProof,
    position_absence_proof,
)
from trader.store.repos.models import (
    MAX_SQL_INT,
    DispatchRow,
    FillRow,
    GuardJobRow,
    OrderEventRow,
    OrderMachineRow,
    OrderRow,
    PositionRow,
    QuarantineRow,
    TradeIntentRow,
)
from trader.store.repos.order_machine import OrderMachineRepository, decode_order
from trader.store.repos.reconciliation import ReconciliationRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import OrderKind
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.exec_journal import DispatchRecord, note_payload
from trader_domain.exec_machine import (
    AlgoEffect,
    AlgoEngineEvidence,
    AlgoEvidence,
    AlgoRecord,
    EvidenceSource,
    OrderEvidence,
    TradeAction,
    TradeCommandEvidence,
    TradeEffectKind,
    TradeFillEvidence,
    TradeReconcileEvidence,
    TradeRecord,
    TradeState,
    trade_step,
)
from trader_domain.recon_model import ReadSet, ReconLocalState, ReconVerdicts, ReportIdentity
from trader_domain.risk_intent import NEW_TRADE, RiskBook, parse_intent_json
from trader_domain.risk_records import JsonObject, content_hash, plain, plain_object
from trader_domain.user_events import OrderEvent
from trader_domain.venue_models import VenueFill, VenueOrder, VenueScope
from trader_domain.venues import VenueId

_SHA256_HEX_LENGTH = 64
_NATIVE_REPORT_RECORD = ReconciliationRepository.record
_NATIVE_ALGO_PREFIX = "execution.native.algo."
_NATIVE_POSITION_ABSENCE_PENDING = IntentRepository.position_absence_pending
_NATIVE_POSITION_KEY_LENGTH = 4

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock
    from trader_domain.exec_machine import OrderRecord


@dataclass(frozen=True, slots=True)
class NativeReconInventory:
    """Detached verified observations, not caller-created adoption authority."""

    ownership: OwnershipSnapshot
    audit: AuditHead
    machines: tuple[OrderMachineRow, ...]
    orders: tuple[OrderRecord, ...]
    quarantines: tuple[QuarantineRow, ...]
    fills: tuple[FillRow, ...]
    guard_jobs: tuple[GuardJobRow, ...]
    system_orders: tuple[tuple[DispatchRecord, OrderRecord], ...] = ()
    system_query_history: tuple[OwnershipSystemQueryCause, ...] = ()


@dataclass(frozen=True, slots=True)
class NativeFillObservation:
    """Verified original fill reception in its original boot, never a new clock reading."""

    record: DispatchRecord
    order: OrderRecord
    first_evidence: OrderEvidence
    fills: tuple[FillRow, ...]
    first_received_mono_ns: int
    first_reception_boot_id: str | None
    association_event_id: str


@dataclass(frozen=True, slots=True)
class _NativeFillReception:
    evidence: OrderEvidence
    received_mono_ns: int
    boot_id: str | None
    event_id: str


@dataclass(frozen=True, slots=True)
class NativeProtectionImage:
    """Complete producer DATA, independently checked against native fill lineage."""

    book: RiskBook
    venue_id: VenueId
    trade_id: str
    intent_id: str
    entry_clients: tuple[str, ...]
    filled_quantity: Decimal
    image: bytes
    boot_id: str


@dataclass(frozen=True, slots=True)
class NativeProtectionAdjustment:
    before: TradeRecord
    evidence: TradeCommandEvidence
    moved: TradeRecord
    deadline_ns: int
    before_image: bytes


@dataclass(frozen=True, slots=True)
class NativeProtectionSnapshot:
    trade_id: str
    intent_id: str
    boot_id: str
    image: bytes
    financial_sha256: str
    adjustments: tuple[NativeProtectionAdjustment, ...] = ()


@dataclass(frozen=True, slots=True)
class NativeAlgoCheckpoint:
    """Complete historical DATA; actual Source/FULL custody authorizes publication."""

    previous: NativeProtectionSnapshot
    image: NativeProtectionImage
    selected: tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]]
    native_pass_sha256: str
    financial_before_sha256: str
    financial_after_sha256: str

    @property
    def selections(
        self,
    ) -> tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...]:
        """Uniform original references; properties add no persisted v1 field."""
        return (self.selected,)

    @property
    def effect_steps(
        self,
    ) -> tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...]:
        return self.selections


@dataclass(frozen=True, slots=True)
class NativeAlgoGroupCheckpoint:
    """All ordered original sidecars of ONE complete Cover successor; DATA only."""

    previous: NativeProtectionSnapshot
    image: NativeProtectionImage
    selections: tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...]
    native_pass_sha256: str
    financial_before_sha256: str
    financial_after_sha256: str

    @property
    def effect_steps(
        self,
    ) -> tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...]:
        return self.selections


@dataclass(frozen=True, slots=True)
class NativeAlgoSourceRead:
    """Original prepared publication bytes; the real same-FULL hash binds the read."""

    book: RiskBook
    venue_id: VenueId
    publication_json: bytes
    native_pass_sha256: str
    financial_before_sha256: str
    financial_after_sha256: str


@dataclass(frozen=True, slots=True)
class NativeAlgoChildStep:
    before: AlgoRecord
    after: AlgoRecord
    evidence: AlgoEngineEvidence
    effects: tuple[AlgoEffect, ...]
    packet_kind: str


@dataclass(frozen=True, slots=True)
class NativeAlgoTargetChain:
    parent: tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]]
    child: NativeAlgoChildStep | None


@dataclass(frozen=True, slots=True)
class NativeAlgoChainCheckpoint:
    previous: NativeProtectionSnapshot
    image: NativeProtectionImage
    targets: tuple[NativeAlgoTargetChain, ...]
    source_read_sequence: int
    native_pass_sha256: str
    financial_before_sha256: str
    financial_after_sha256: str

    @property
    def selections(
        self,
    ) -> tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...]:
        return tuple(target.parent for target in self.targets)

    @property
    def effect_steps(
        self,
    ) -> tuple[
        tuple[AlgoRecord, AlgoRecord, AlgoEvidence | AlgoEngineEvidence, tuple[AlgoEffect, ...]],
        ...,
    ]:
        steps: list[
            tuple[AlgoRecord, AlgoRecord, AlgoEvidence | AlgoEngineEvidence, tuple[AlgoEffect, ...]]
        ] = []
        for target in self.targets:
            steps.append(target.parent)
            child = target.child
            if child is not None:
                steps.append((child.before, child.after, child.evidence, child.effects))
        return tuple(steps)


@dataclass(frozen=True, slots=True)
class NativeAlgoPending:
    key: str
    checkpoint: NativeAlgoCheckpoint | NativeAlgoGroupCheckpoint | NativeAlgoChainCheckpoint
    audit_sequence: int
    marker_sequence: int


@dataclass(frozen=True, slots=True)
class NativeTradeCloseSourceRead:
    """Original pass bytes, never a caller's native close capability."""

    book: RiskBook
    venue_id: VenueId
    publication_json: bytes
    native_pass_sha256: str
    financial_before_sha256: str
    financial_after_sha256: str


@dataclass(frozen=True, slots=True)
class NativeTradeCloseData:
    """Complete B after the original held parent A; the Source owns provenance."""

    previous: NativeProtectionSnapshot
    image: NativeProtectionImage
    before: TradeRecord
    after: TradeRecord
    evidence: TradeReconcileEvidence
    effects: tuple[TradeEffectKind, ...]
    source: NativeTradeCloseSourceRead
    parent_algo_key: str | None


@dataclass(frozen=True, slots=True)
class NativeTradeFillReference:
    """Derived physical references; a constructed tuple cannot issue a close."""

    dispatch_key: DispatchKey
    fill_key: tuple[str, str, str, str]
    prior: OrderRow
    prior_sequence: int
    prior_economic_sequence: int
    event_sequence: int
    fill_sequence: int
    query_sequence: int
    reception_sequence: int


@dataclass(frozen=True, slots=True)
class NativeTradeFillCloseData:
    """Fresh current-FULL B2 DATA, separate from the original nil-fill B1."""

    previous: NativeProtectionSnapshot
    image: NativeProtectionImage
    before: TradeRecord
    after: TradeRecord
    fills: TradeFillEvidence
    evidence: TradeReconcileEvidence
    effects: tuple[TradeEffectKind, ...]
    source: NativeTradeCloseSourceRead
    parent_algo_key: str | None
    references: tuple[NativeTradeFillReference, ...]


@dataclass(frozen=True, slots=True)
class NativeTradeFillHistoricalReference:
    """An earlier immutable cause, never a current Source query capability."""

    dispatch_key: DispatchKey
    fill_key: tuple[str, str, str, str]
    history: OwnershipSystemQueryCause
    event_sequence: int
    fill_sequence: int
    snapshot_sequence: int
    reception_sequence: int
    first_full_marker_sequence: int
    first_full_marker_row_hash: str


@dataclass(frozen=True, slots=True)
class NativeTradeFillHistoryCloseData:
    """Separate prior-FULL reduction DATA; B1/B2 codecs remain exact."""

    previous: NativeProtectionSnapshot
    image: NativeProtectionImage
    before: TradeRecord
    after: TradeRecord
    fills: TradeFillEvidence
    evidence: TradeReconcileEvidence
    effects: tuple[TradeEffectKind, ...]
    source: NativeTradeCloseSourceRead
    parent_algo_key: str | None
    references: tuple[NativeTradeFillReference, ...]
    historical_references: tuple[NativeTradeFillHistoricalReference, ...]


@dataclass(frozen=True, slots=True)
class NativeTradeClosePending:
    """Authenticated historical B and its real same-FULL marker, not readiness."""

    key: str
    data: NativeTradeCloseData | NativeTradeFillCloseData | NativeTradeFillHistoryCloseData
    source_sequence: int
    cover_sequence: int
    audit_sequence: int
    marker_sequence: int


_NATIVE_CLOSE_SOURCE_CODEC = TypeAdapter(NativeTradeCloseSourceRead)
_NATIVE_CLOSE_DATA_CODEC = TypeAdapter(NativeTradeCloseData)
_NATIVE_FILL_CLOSE_DATA_CODEC = TypeAdapter(NativeTradeFillCloseData)
_NATIVE_FILL_HISTORY_CLOSE_DATA_CODEC = TypeAdapter(NativeTradeFillHistoryCloseData)
_NATIVE_CLOSE_PREFIX = "execution.native.trade_close."


@dataclass(frozen=True, slots=True)
class NativeLocalCensus:
    """One native writer-turn inventory; DATA, never restoration authority."""

    inventory: NativeReconInventory
    checkpoint: ReconLocalState | None
    covers: tuple[NativeProtectionSnapshot, ...]
    algo_pending: tuple[NativeAlgoPending, ...] = ()
    associations: tuple[tuple[str, str], ...] = ()
    close_pending: tuple[NativeTradeClosePending, ...] = ()


@dataclass(frozen=True, slots=True)
class NativeQueryFillReception:
    """Original-response observations; DATA alone grants no adoption or release."""

    scope: VenueScope
    boot_id: str
    received_mono_ns: int
    result_sha256: str
    fills: tuple[VenueFill, ...]


@dataclass(frozen=True, slots=True)
class NativePositionAbsenceData:
    """Derived mirror DATA; only the actual Source owns absence admission."""

    before: PositionRow
    native_pass_sha256: str
    read_sha256: str
    financial_before_sha256: str
    financial_after_sha256: str
    boot_id: str
    started_mono_ns: int
    observed_mono_ns: int
    as_of_utc_ns: int


def _query_reception_digest(receptions: tuple[NativeQueryFillReception, ...]) -> str:
    """Integrity of admitted metadata DATA, never read/adoption authority."""
    encoded = TypeAdapter(tuple[NativeQueryFillReception, ...]).dump_json(receptions)
    return sha256(canonical_bytes(loads_strict(encoded))).hexdigest()


class NativeReconRepository:
    """Read existing native owners without inventing missing execution records."""

    def __init__(
        self,
        intents: IntentRepository,
        machine: OrderMachineRepository,
        *,
        timeout_ms: int,
    ) -> None:
        if type(intents) is not IntentRepository or type(machine) is not OrderMachineRepository:
            raise TypeError("RECON_NATIVE_REPOSITORIES_REQUIRED")
        if type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("RECON_REGISTERED_WAIT_REQUIRED")
        if intents.owner is not machine.owner or machine.clock is not intents.owner.clock:
            raise ValueError("RECON_SAME_STORE_CLOCK_REQUIRED")
        self._intents, self._machine = intents, machine
        self._owner: WriterThread = intents.owner
        self._clock, self._schema = self._owner.clock, self._owner.schema
        self._timeout_ms = timeout_ms

    def _check(self) -> None:
        if (
            self._intents.owner is not self._owner
            or self._machine.owner is not self._owner
            or self._owner.clock is not self._clock
            or self._machine.clock is not self._clock
            or self._owner.schema is not self._schema
        ):
            raise RepositoryConflictError("RECON_NATIVE_OWNER_CHANGED")

    def _position_absence_proofs_pending(
        self,
        writer: WriterConnection,
        book: RiskBook,
        venue_id: VenueId,
        proposals: tuple[NativePositionAbsenceData, ...],
    ) -> tuple[PositionAbsenceProof, ...]:
        """Validate all actual predecessor rows before the first derived effect.

        This typed primitive has no pass/read/adoption authority. The Source
        retains that authority, the transaction and the final paired marker.
        No proposed audit sequence is accepted: read it from this original Writer.
        """
        self._check()
        operation = self._intents.position_absence_pending
        if (
            type(writer) is not WriterConnection
            or not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or book is not RiskBook.LIVE
            or type(venue_id) is not VenueId
            or type(proposals) is not tuple
            or type(operation) is not MethodType
            or operation.__self__ is not self._intents
            or operation.__func__ is not _NATIVE_POSITION_ABSENCE_PENDING
        ):
            raise RepositoryConflictError("RECON_ABSENCE_NATIVE_TRANSACTION_REQUIRED")
        require_full(writer)
        proofs: list[PositionAbsenceProof] = []
        keys: set[tuple[str, str, str, str]] = set()
        for proposal in proposals:
            if type(proposal) is not NativePositionAbsenceData:
                raise RepositoryConflictError("RECON_ABSENCE_DATA_REQUIRED")
            before = proposal.before
            if (
                type(before) is not PositionRow
                or before.book is not book
                or before.venue_id is not venue_id
            ):
                raise RepositoryConflictError("RECON_ABSENCE_PRIOR_SCOPE_CHANGED")
            key = (book.value, venue_id.value, before.venue.value, before.symbol)
            if key in keys or load_row(writer, PositionRow, key, self._clock) != before:
                raise RepositoryConflictError("RECON_ABSENCE_PRIOR_ROW_CHANGED")
            keys.add(key)
            rows = writer.query(
                'SELECT audit_seq FROM "position" '
                "WHERE book=? AND venue_id=? AND venue=? AND symbol=?",
                key,
            )
            if len(rows) != 1 or len(rows[0]) != 1:
                raise RepositoryConflictError("RECON_ABSENCE_PRIOR_AUDIT_CHANGED")
            sequence = rows[0][0]
            if type(sequence) is not int or not 0 < sequence <= MAX_SQL_INT:
                raise RepositoryConflictError("RECON_ABSENCE_PRIOR_AUDIT_CHANGED")
            projection = PositionRow.model_validate(
                {
                    **vars(before),
                    "signed_qty": Decimal(0),
                    "entry_price": None,
                    "mark_price": None,
                    "liquidation_price": None,
                    "leverage": None,
                    "margin_type": "UNKNOWN",
                    "unrealized_pnl": None,
                    "update_time_ms": None,
                    "owned_trade_id": None,
                    "revision": before.revision + 1,
                    "ts_utc_ns": proposal.as_of_utc_ns,
                },
                strict=True,
            )
            proof = PositionAbsenceProof(
                before,
                sequence,
                projection,
                proposal.native_pass_sha256,
                proposal.read_sha256,
                proposal.financial_before_sha256,
                proposal.financial_after_sha256,
                proposal.boot_id,
                proposal.started_mono_ns,
                proposal.observed_mono_ns,
                proposal.as_of_utc_ns,
            )
            proof.body()  # Original closed row/hash/cut codec, before any mutation.
            proofs.append(proof)
        return tuple(proofs)

    def _position_absences_pending(
        self, writer: WriterConnection, proofs: tuple[PositionAbsenceProof, ...]
    ) -> tuple[JsonObject, ...]:
        """Apply the original closed DATA after whole-batch prevalidation."""
        self._check()
        operation = self._intents.position_absence_pending
        if (
            type(writer) is not WriterConnection
            or not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(proofs) is not tuple
            or type(operation) is not MethodType
            or operation.__self__ is not self._intents
            or operation.__func__ is not _NATIVE_POSITION_ABSENCE_PENDING
        ):
            raise RepositoryConflictError("RECON_ABSENCE_NATIVE_TRANSACTION_REQUIRED")
        require_full(writer)
        keys: set[tuple[str, str, str, str]] = set()
        for proof in proofs:
            if type(proof) is not PositionAbsenceProof:
                raise RepositoryConflictError("RECON_ABSENCE_DATA_REQUIRED")
            proof.body()
            before = proof.before
            key = before.book.value, before.venue_id.value, before.venue.value, before.symbol
            if (
                key in keys
                or load_row(writer, PositionRow, key, self._clock) != before
                or writer.query(
                    'SELECT audit_seq FROM "position" '
                    "WHERE book=? AND venue_id=? AND venue=? AND symbol=?",
                    key,
                )
                != [(proof.before_audit_sequence,)]
            ):
                raise RepositoryConflictError("RECON_ABSENCE_PRIOR_ROW_CHANGED")
            keys.add(key)
        return tuple(operation(writer, proof) for proof in proofs)

    def _publication_marker_pending(
        self,
        writer: WriterConnection,
        book: RiskBook,
        native_pass_sha256: str,
        financial_before: str,
        financial_after: str,
        *,
        position_absence_effects: tuple[JsonObject, ...] = (),
    ) -> int:
        """Append the closed marker, not an exchange/read or adoption capability.

        The Source owns the actual pass and physical FULL transaction. This
        references describe actual derived row effects and never grant capacity.
        """
        self._check()
        if (
            not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(book) is not RiskBook
            or type(position_absence_effects) is not tuple
            or any(
                type(value) is not str
                or len(value) != _SHA256_HEX_LENGTH
                or any(character not in "0123456789abcdef" for character in value)
                for value in (native_pass_sha256, financial_before, financial_after)
            )
        ):
            raise RepositoryConflictError("RECON_NATIVE_PUBLICATION_TRANSACTION_REQUIRED")
        require_full(writer)
        audit = AuditLog(writer, self._clock)
        keys: set[tuple[str, str, str, str]] = set()
        for reference in position_absence_effects:
            if type(reference) is not dict or set(reference) != {
                "position_key",
                "proof_audit_sequence",
                "effect_audit_sequence",
                "proof_sha256",
                "before_hash",
                "projection_hash",
            }:
                raise RepositoryConflictError("RECON_ABSENCE_MARKER_REFERENCE_CHANGED")
            key = reference["position_key"]
            proof_sequence = reference["proof_audit_sequence"]
            effect_sequence = reference["effect_audit_sequence"]
            if (
                type(key) is not list
                or len(key) != _NATIVE_POSITION_KEY_LENGTH
                or type(proof_sequence) is not int
                or type(effect_sequence) is not int
                or not 0 < proof_sequence < effect_sequence <= MAX_SQL_INT
                or effect_sequence != proof_sequence + 1
            ):
                raise RepositoryConflictError("RECON_ABSENCE_MARKER_REFERENCE_CHANGED")
            key_book, key_venue, key_segment, key_symbol = key
            if (
                type(key_book) is not str
                or type(key_venue) is not str
                or type(key_segment) is not str
                or type(key_symbol) is not str
                or key_book != book.value
            ):
                raise RepositoryConflictError("RECON_ABSENCE_MARKER_SCOPE_CHANGED")
            actual_key = key_book, key_venue, key_segment, key_symbol
            row = load_row(writer, PositionRow, actual_key, self._clock)
            if (
                actual_key in keys
                or row is None
                or writer.query(
                    'SELECT audit_seq FROM "position" '
                    "WHERE book=? AND venue_id=? AND venue=? AND symbol=?",
                    actual_key,
                )
                != [(effect_sequence,)]
                or writer.query(
                    "SELECT action,book,actor,component FROM audit_log "
                    "WHERE seq IN (?,?) ORDER BY seq",
                    (proof_sequence, effect_sequence),
                )
                != [
                    (
                        "reconciliation.native.position_absence",
                        book.value,
                        "SYSTEM",
                        "reconciliation.native.position_absence",
                    ),
                    (
                        "POSITION_ABSENT",
                        book.value,
                        "SYSTEM",
                        "reconciliation.native.position_absence",
                    ),
                ]
            ):
                raise RepositoryConflictError("RECON_ABSENCE_MARKER_PHYSICAL_PAIR_CHANGED")
            keys.add(actual_key)
            payload = audit.payload(proof_sequence)
            proof = position_absence_proof(payload, row)
            if (
                proof.native_pass_sha256 != native_pass_sha256
                or proof.financial_before_sha256 != financial_before
                or proof.financial_after_sha256 != financial_after
                or reference["proof_sha256"] != content_hash(payload)
                or reference["before_hash"] != effect_hash(proof.before)
                or reference["projection_hash"] != effect_hash(row)
            ):
                raise RepositoryConflictError("RECON_ABSENCE_MARKER_CAUSE_CHANGED")
        return (
            AuditLog(writer, self._clock)
            .append_pending(
                "reconciliation.native.full_pass",
                {
                    "format": "trader.native-reconciliation-publication.v1",
                    "native_pass_sha256": native_pass_sha256,
                    "financial_before_sha256": financial_before,
                    "financial_after_sha256": financial_after,
                    "position_absence_effects": list(position_absence_effects),
                },
                AuditContext("SYSTEM", "reconciliation.native.publication", book),
            )
            .sequence
        )

    def _record_query_receptions_owned(
        self,
        book: RiskBook,
        venue_id: VenueId,
        receptions: tuple[NativeQueryFillReception, ...],
    ) -> str:
        """Keep original received facts even when the logical pass is discarded.

        There is deliberately no later ReadSet/start-time or financial-parent
        prerequisite: these are historical observations, not adoption receipts.
        The Source authenticates original reader/result/task before admission.
        """
        self._check()
        if (
            type(book) is not RiskBook
            or type(venue_id) is not VenueId
            or type(receptions) is not tuple
        ):
            raise RepositoryConflictError("RECON_NATIVE_QUERY_RECEPTION_CHANGED")

        def write(writer: WriterConnection) -> str:
            self._check()
            if not self._owner.audit_connection_is_owned(writer):
                raise RepositoryConflictError("RECON_NATIVE_QUERY_RECEPTION_OWNER_REQUIRED")
            with writer.transaction():
                audit = AuditLog(writer, self._clock)
                audit.verify_new()
                for reception in receptions:
                    if (
                        type(reception) is not NativeQueryFillReception
                        or type(reception.scope) is not VenueScope
                        or (reception.scope.book, reception.scope.venue_id) != (book, venue_id)
                        or type(reception.boot_id) is not str
                        or reception.boot_id != self._machine.boot_id
                        or type(reception.received_mono_ns) is not int
                        or not 0 <= reception.received_mono_ns <= self._clock.monotonic_ns()
                        or type(reception.result_sha256) is not str
                        or len(reception.result_sha256) != _SHA256_HEX_LENGTH
                        or any(char not in "0123456789abcdef" for char in reception.result_sha256)
                        or type(reception.fills) is not tuple
                    ):
                        raise RepositoryConflictError("RECON_NATIVE_QUERY_RECEPTION_CHANGED")
                    for fill in reception.fills:
                        if (
                            type(fill) is not VenueFill
                            or fill.scope != reception.scope
                            or fill.key.segment is not reception.scope.segment
                        ):
                            raise RepositoryConflictError("RECON_NATIVE_QUERY_FILL_SCOPE_CHANGED")
                        encoded = canonical_bytes(
                            loads_strict(TypeAdapter(VenueFill).dump_json(fill))
                        )
                        audit.append_pending(
                            "reconciliation.native.query-fill",
                            {
                                "format": "trader.native-query-fill-observation.v1",
                                "book": book.value,
                                "venue_id": venue_id.value,
                                "segment": reception.scope.segment.value,
                                "boot_id": reception.boot_id,
                                "received_mono_ns": reception.received_mono_ns,
                                "result_sha256": reception.result_sha256,
                                "fill_json": encoded.decode("ascii"),
                            },
                            AuditContext("SYSTEM", "reconciliation.query-reception", book),
                        )
                self._check()
                return _query_reception_digest(receptions)

        return self._owner.call(write)

    def _record_report_owned(
        self,
        reports: ReconciliationRepository,
        identity: ReportIdentity,
        local: ReconLocalState,
        read: ReadSet,
        verdicts: ReconVerdicts,
        receptions: tuple[NativeQueryFillReception, ...],
    ) -> str:
        """Complete original report and reception metadata on one actual Writer job.

        A reception is historical DATA, not an order event, financial transition
        or proof of an empty account. Its original monotonic point is retained.
        The native audit sequence keeps report IDs unique after a same-boot
        service restart; the generic legacy report factory stays unchanged.
        """
        self._check()
        if (
            type(identity) is not ReportIdentity
            or type(local) is not ReconLocalState
            or type(read) is not ReadSet
            or type(verdicts) is not ReconVerdicts
            or (local.book, local.venue_id) != (read.book, read.venue_id)
            or (verdicts.book, verdicts.venue_id) != (read.book, read.venue_id)
        ):
            raise RepositoryConflictError("RECON_NATIVE_REPORT_DATA_CHANGED")
        if type(reports) is not ReconciliationRepository or reports.owner is not self._owner:
            raise RepositoryConflictError("RECON_NATIVE_REPORT_OWNER_CHANGED")
        operation = reports.record
        if (
            type(operation) is not MethodType
            or operation.__self__ is not reports
            or operation.__func__ is not _NATIVE_REPORT_RECORD
        ):
            raise RepositoryConflictError("RECON_NATIVE_REPORT_OPERATION_CHANGED")
        if type(receptions) is not tuple or any(
            type(item) is not NativeQueryFillReception for item in receptions
        ):
            raise RepositoryConflictError("RECON_NATIVE_QUERY_RECEPTION_DATA_REQUIRED")

        def write(writer: WriterConnection) -> str:
            self._check()
            current = reports.record
            if (
                reports.owner is not self._owner
                or type(current) is not MethodType
                or current.__self__ is not reports
                or current.__func__ is not _NATIVE_REPORT_RECORD
            ):
                raise RepositoryConflictError("RECON_NATIVE_REPORT_OPERATION_CHANGED")
            with writer.transaction():
                audit = AuditLog(writer, self._clock)
                audit.verify_new()
                for reception in receptions:
                    if type(reception.scope) is not VenueScope:
                        raise RepositoryConflictError("RECON_NATIVE_QUERY_RECEPTION_CHANGED")
                    packet = next(
                        (item for item in read.segments if item.scope == reception.scope), None
                    )
                    if (
                        (reception.scope.book, reception.scope.venue_id)
                        != (read.book, read.venue_id)
                        or type(reception.boot_id) is not str
                        or reception.boot_id != read.boot_id
                        or type(reception.received_mono_ns) is not int
                        or not read.started_mono_ns
                        <= reception.received_mono_ns
                        <= read.observed_mono_ns
                        or type(reception.result_sha256) is not str
                        or len(reception.result_sha256) != _SHA256_HEX_LENGTH
                        or any(char not in "0123456789abcdef" for char in reception.result_sha256)
                        or type(reception.fills) is not tuple
                        or packet is None
                    ):
                        raise RepositoryConflictError("RECON_NATIVE_QUERY_RECEPTION_CHANGED")
                    for fill in reception.fills:
                        if (
                            type(fill) is not VenueFill
                            or fill.scope != reception.scope
                            or (
                                packet.fills is not None
                                and packet.fills.complete
                                and packet.fills.result.snapshot is not None
                                and fill not in packet.fills.result.snapshot
                            )
                        ):
                            raise RepositoryConflictError("RECON_NATIVE_QUERY_FILL_SCOPE_CHANGED")
                        encoded = canonical_bytes(
                            loads_strict(TypeAdapter(VenueFill).dump_json(fill))
                        )
                        audit.append_pending(
                            "reconciliation.native.query-fill",
                            {
                                "format": "trader.native-query-fill-observation.v1",
                                "book": read.book.value,
                                "venue_id": read.venue_id.value,
                                "segment": reception.scope.segment.value,
                                "boot_id": reception.boot_id,
                                "received_mono_ns": reception.received_mono_ns,
                                "result_sha256": reception.result_sha256,
                                "fill_json": encoded.decode("ascii"),
                            },
                            AuditContext("SYSTEM", "reconciliation.query-reception", read.book),
                        )
            # The same callback still owns the single Writer: no other writer
            # can consume this next sequence between allocation and recording.
            sequence = AuditLog(writer, self._clock).head().sequence + 1
            actual = ReportIdentity(
                f"{identity.report_id}-a{sequence}", identity.trigger, identity.scope
            )
            return reports.record(actual, local, read, verdicts).report_id

        return self._owner.call(write)

    def _fills_pending(
        self, writer: WriterConnection, book: RiskBook, venue_id: VenueId
    ) -> tuple[FillRow, ...]:
        fills: list[FillRow] = []
        for key in writer.query(
            "SELECT venue_id,venue,symbol,trade_id FROM fill WHERE book=? AND venue_id=? "
            "ORDER BY venue_id,venue,symbol,trade_id",
            (book.value, venue_id.value),
        ):
            fill = load_row(writer, FillRow, tuple(key), self._clock)
            if fill is None or fill.book is not book or fill.venue_id is not venue_id:
                raise RepositoryConflictError("RECON_FILL_DISAPPEARED")
            fills.append(fill)
        return tuple(fills)

    def inventory(
        self, book: RiskBook, venue_id: VenueId, expected_financial: str
    ) -> NativeReconInventory:
        """Observe one book under its actual financial predecessor, never publish it.

        All native rows are verified through their existing audit effect codec.
        Missing/torn machine history refuses the observation rather than replacing
        it with an empty order set. The caller wait does not cancel a running read.
        """
        if type(book) is not RiskBook or type(venue_id) is not VenueId:
            raise ValueError("RECON_NATIVE_SCOPE_REQUIRED")
        self._check()

        result = self._owner.call(
            lambda writer: self._inventory_pending(writer, book, venue_id, expected_financial),
            wait_timeout_ms=self._timeout_ms,
        )
        self._check()
        return result

    def _inventory_owned(
        self, book: RiskBook, venue_id: VenueId, expected_financial: str
    ) -> NativeReconInventory:
        """Whole callback completion for the retained source worker, not Core observation.

        This returns DATA only. The original public inventory keeps its read wait;
        the outer retained owner bounds observation without abandoning this job.
        """
        if type(book) is not RiskBook or type(venue_id) is not VenueId:
            raise ValueError("RECON_NATIVE_SCOPE_REQUIRED")
        self._check()
        result = self._owner.call(
            lambda writer: self._inventory_pending(writer, book, venue_id, expected_financial)
        )
        self._check()
        return result

    def _local_census_owned(
        self,
        book: RiskBook,
        venue_id: VenueId,
        expected_financial: str,
        *,
        system_journal: DbJournal | None = None,
    ) -> NativeLocalCensus:
        """Retain all existing native readers in ONE original Writer turn.

        Their original FULL transactions and hash/row checks remain intact.
        No queued writer can run between inventory, checkpoint and cover reads.
        """
        self._check()

        def read(writer: WriterConnection) -> NativeLocalCensus:
            machine = self._machine
            # Original queue -> sign lock order; do not drain, acknowledge or
            # erase an unconsumed native sign cell to obtain an empty census.
            with machine._gate_slot.mutex, machine._sign_lock:  # noqa: SLF001 -- Actual native owners.
                if machine._gate_slot.queue or machine._sign is not None:  # noqa: SLF001
                    raise RepositoryConflictError("RECON_NATIVE_SIGN_WORK_HELD")
            if (
                machine._recovery_token is not None  # noqa: SLF001
                or machine._recovery_proof is not None  # noqa: SLF001
                or machine._plan_origin is not None  # noqa: SLF001
                or machine._primary is not None  # noqa: SLF001
                or machine._primary_fingerprint is not None  # noqa: SLF001
            ):
                raise RepositoryConflictError("RECON_NATIVE_MACHINE_WORK_HELD")
            inventory = self._inventory_pending(
                writer, book, venue_id, expected_financial, system_journal=system_journal
            )
            checkpoint = self._checkpoint_read_pending(writer, book, venue_id)
            covers = self._protection_snapshots_pending(writer, book, venue_id, expected_financial)
            algo_pending = self._algo_pending_owned(book, venue_id)
            associations = tuple(sorted(self._trade_associations_pending(writer).items()))
            close_pending = _native_trade_close_pending_rows(
                writer, AuditLog(writer, self._clock), book, venue_id
            )
            self._check()
            if AuditLog(writer, self._clock).head() != inventory.audit:
                raise RepositoryConflictError("RECON_LOCAL_CENSUS_PREDECESSOR_CHANGED")
            return NativeLocalCensus(
                inventory, checkpoint, covers, algo_pending, associations, close_pending
            )

        result = self._owner.call(read)
        self._check()
        return result

    def _inventory_pending(
        self,
        writer: WriterConnection,
        book: RiskBook,
        venue_id: VenueId,
        expected_financial: str,
        *,
        system_journal: DbJournal | None = None,
    ) -> NativeReconInventory:
        self._check()
        _check_native_system_query_history_protocol()
        audit = AuditLog(writer, self._clock)
        head = audit.verify()
        # ownership_snapshot owns its existing transaction. The same writer
        # executes this complete callback, so no queued writer can interleave.
        ownership = self._intents.ownership_snapshot(book, expected_financial)
        with writer.transaction():
            if audit.head() != head:
                raise RepositoryConflictError("RECON_INVENTORY_PREDECESSOR_CHANGED")
            machines: list[OrderMachineRow] = []
            orders: list[OrderRecord] = []
            dispatches = {
                row.client_id: DispatchRecord.from_body(
                    loads_strict(row.record_json.encode("ascii"))
                )
                for row in ownership.dispatches
                if row.venue_id is venue_id
            }
            for (key,) in writer.query(
                "SELECT dk FROM order_machine WHERE book=? AND venue_id=? ORDER BY dk",
                (book.value, venue_id.value),
            ):
                row = load_row(writer, OrderMachineRow, (key,), self._clock)
                if row is None or row.book is not book or row.venue_id is not venue_id:
                    raise RepositoryConflictError("RECON_MACHINE_DISAPPEARED")
                dispatch = dispatches.get(row.client_id)
                if dispatch is None:
                    raise RepositoryConflictError("RECON_MACHINE_DISPATCH_REQUIRED")
                order = self._machine.current_pending(writer, dispatch.key)
                machines.append(row)
                orders.append(order)
            visible = {
                row.client_id
                for row in ownership.orders
                if row.venue_id is venue_id and row.purpose == DispatchPurpose.PRIMARY.value
            }
            captured = {row.client_id for row in machines}
            if visible != captured:
                raise RepositoryConflictError("RECON_ORDER_MACHINE_HISTORY_REQUIRED")
            system_orders = (
                self._system_query_inventory_pending(writer, ownership, venue_id, system_journal)
                if system_journal is not None
                else ()
            )
            orders.extend(order for _record, order in system_orders)
            quarantines: list[QuarantineRow] = []
            for (key,) in writer.query(
                "SELECT quarantine_id FROM quarantine WHERE book=? AND venue_id=? "
                "ORDER BY quarantine_id",
                (book.value, venue_id.value),
            ):
                quarantine = load_row(writer, QuarantineRow, (key,), self._clock)
                if (
                    quarantine is None
                    or quarantine.book is not book
                    or quarantine.venue_id is not venue_id
                ):
                    raise RepositoryConflictError("RECON_QUARANTINE_DISAPPEARED")
                quarantines.append(quarantine)
            guard_jobs: list[GuardJobRow] = []
            for (job_id,) in writer.query(
                "SELECT job_id FROM guard_job WHERE book=? AND venue_id=? ORDER BY job_id",
                (book.value, venue_id.value),
            ):
                job = load_row(writer, GuardJobRow, (job_id,), self._clock)
                if job is None or job.book is not book or job.venue_id is not venue_id:
                    raise RepositoryConflictError("RECON_GUARD_JOB_DISAPPEARED")
                guard_jobs.append(job)
            fills = self._fills_pending(writer, book, venue_id)
            system_history = tuple(
                cause
                for cause in _NATIVE_SYSTEM_QUERY_HISTORY_PENDING_ORIGINAL(
                    self._intents, writer, book, head.sequence
                )
                if cause.after.venue_id is venue_id
            )
            self._check()
            if audit.head() != head:
                raise RepositoryConflictError("RECON_INVENTORY_CHANGED_DURING_READ")
            return NativeReconInventory(
                ownership,
                head,
                tuple(machines),
                tuple(orders),
                tuple(quarantines),
                fills,
                tuple(guard_jobs),
                system_orders,
                system_history,
            )

    def _system_query_inventory_pending(
        self,
        writer: WriterConnection,
        ownership: OwnershipSnapshot,
        venue_id: VenueId,
        journal: DbJournal,
    ) -> tuple[tuple[DispatchRecord, OrderRecord], ...]:
        """Read original V2 SYSTEM history in the SAME census Writer turn.

        The journal is actual borrowed metadata, never a permission callback.
        ALGO and quantity-less closePosition retain their original sidecar path.
        Missing original normal-order history refuses, rather than vanishing
        from the complete selected order census.
        """
        self._check()
        if (
            type(journal) is not DbJournal
            or journal.owner is not self._owner
            or journal.clock is not self._clock
        ):
            raise RepositoryConflictError("RECON_SYSTEM_ORIGINAL_JOURNAL_REQUIRED")
        records = tuple(
            DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
            for row in ownership.dispatches
            if row.venue_id is venue_id
        )
        selected = tuple(
            record
            for record in records
            if record.key.purpose is not DispatchPurpose.PRIMARY and record.kind is OrderKind.ORDER
        )
        if not selected:
            return ()
        snapshots = system_orders_for(journal)
        if snapshots is None or snapshots.machine is not self._machine:
            raise RepositoryConflictError("RECON_SYSTEM_ORIGINAL_SNAPSHOTS_REQUIRED")
        if len({record.client_id for record in selected}) != len(selected):
            raise RepositoryConflictError("RECON_SYSTEM_UNIQUE_DISPATCH_REQUIRED")
        visible = {
            row.client_id
            for row in ownership.orders
            if row.venue_id is venue_id
            and row.purpose != DispatchPurpose.PRIMARY.value
            and row.kind == OrderKind.ORDER.value
        }
        if visible != {record.client_id for record in selected}:
            raise RepositoryConflictError("RECON_SYSTEM_ORDER_HISTORY_REQUIRED")
        return tuple((record, snapshots.current_pending(writer, record)) for record in selected)

    def _fill_observation_owned(  # noqa: C901 -- Preserve original STREAM validation beside the independent QUERY causal join.
        self, key: DispatchKey, expected_financial: str
    ) -> NativeFillObservation:
        """Read real native fill/journal lineage to initialize protection once.

        QUERY fills retain their separately recorded original reception; an order
        query's observation time never substitutes for the fill's reception.
        Historical STREAM notes do not record a boot; none is invented here.
        """
        if type(key) is not DispatchKey or key.purpose is not DispatchPurpose.PRIMARY:
            raise TypeError("RECON_NATIVE_PRIMARY_FILL_KEY_REQUIRED")
        self._check()

        def read(writer: WriterConnection) -> NativeFillObservation:
            self._check()
            machine, _baseline, order = self._machine._stored(writer, key)  # noqa: SLF001 -- Original same-writer/boot/native-history verification.
            ownership = self._intents.ownership_snapshot(machine.book, expected_financial)
            with writer.transaction():
                records = tuple(
                    DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
                    for row in ownership.dispatches
                    if row.dk == key_text(key)
                )
                if len(records) != 1:
                    raise RepositoryConflictError("RECON_NATIVE_FILL_DISPATCH_REQUIRED")
                record = records[0]
                fills = tuple(
                    row
                    for row in self._fills_pending(writer, machine.book, machine.venue_id)
                    if row.client_id == order.client_id
                )
                if (
                    not fills
                    or sum((row.qty for row in fills), Decimal(0)) != order.cumulative_quantity
                ):
                    raise RepositoryConflictError("RECON_NATIVE_FILL_HISTORY_REQUIRED")
                known = {row.trade_id: row for row in fills}
                observed: dict[str, _NativeFillReception] = {}
                for (identity,) in writer.query(
                    "SELECT event_id FROM order_event WHERE dispatch_key=? "
                    "AND source=? AND event_kind='OrderEvidence' ORDER BY event_id",
                    (key_text(key), EvidenceSource.STREAM.value),
                ):
                    row = load_row(writer, OrderEventRow, (identity,), self._clock)
                    if row is None:
                        raise RepositoryConflictError("RECON_NATIVE_FILL_EVENT_DISAPPEARED")
                    evidence = _original_fill_evidence(row, key)
                    event = evidence.event
                    if (
                        evidence.source is not EvidenceSource.STREAM
                        or type(event) is not OrderEvent
                    ):
                        raise RepositoryConflictError("RECON_NATIVE_FILL_RECEPTION_REQUIRED")
                    fill = known.get(event.trade_id) if type(event.trade_id) is str else None
                    if fill is None:
                        continue
                    if (
                        evidence.scope != order.scope
                        or evidence.key != order.key
                        or evidence.family is not order.family
                        or evidence.client_id != order.client_id
                        or event.order_id != fill.order_id
                        or event.last_quantity != fill.qty
                        or event.last_price != fill.price
                        or event.commission != fill.commission
                        or event.commission_asset != fill.commission_asset
                        or event.realized_pnl != fill.realized_pnl
                        or event.order_trade_time_ms != fill.event_time_ms
                        or event.side.value != fill.side
                        or evidence.observed_mono_ns != event.stamp.received_mono_ns
                    ):
                        raise RepositoryConflictError("RECON_NATIVE_FILL_RECEPTION_CHANGED")
                    previous = observed.get(fill.trade_id)
                    if previous is None or evidence.observed_mono_ns < previous.received_mono_ns:
                        observed[fill.trade_id] = _NativeFillReception(
                            evidence, evidence.observed_mono_ns, None, row.event_id
                        )
                for fill in fills:
                    received = self._query_fill_reception_pending(writer, record, fill)
                    previous = observed.get(fill.trade_id)
                    if received is not None and (
                        previous is None or received.received_mono_ns < previous.received_mono_ns
                    ):
                        observed[fill.trade_id] = received
                if set(observed) != set(known):
                    raise RepositoryConflictError("RECON_NATIVE_FILL_RECEPTION_REQUIRED")
                first = min(observed.values(), key=lambda item: item.received_mono_ns)
                self._check()
                return NativeFillObservation(
                    record,
                    order,
                    first.evidence,
                    fills,
                    first.received_mono_ns,
                    first.boot_id,
                    first.event_id,
                )

        result = self._owner.call(read)
        self._check()
        return result

    def _query_fill_reception_pending(
        self, writer: WriterConnection, record: DispatchRecord, fill: FillRow
    ) -> _NativeFillReception | None:
        """Read the original QUERY fill's closed causal DATA, without OMS imports.

        Original audit, reception note, order note, dispatch and outbox must all
        agree. This is historical reception, never a read/pass/financial grant.
        """
        links = writer.query(
            "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? AND symbol=? AND trade_id=?",
            (fill.venue_id.value, fill.venue.value, fill.symbol, fill.trade_id),
        )
        if len(links) != 1 or type(links[0][0]) is not int:
            raise RepositoryConflictError("RECON_QUERY_FILL_AUDIT_REQUIRED")
        sequence = links[0][0]
        if writer.query("SELECT action FROM audit_log WHERE seq=?", (sequence,)) != [
            ("OMS_QUERY_FILL_RECORDED",)
        ]:
            return None
        audit = AuditLog(writer, self._clock)
        audit.verify()
        payload = audit.payload(sequence)
        if set(payload) != {
            "table",
            "key",
            "after",
            "effect_hash",
            "dispatch_key",
            "effects",
            "order",
            "query_event_id",
            "query_evidence_json",
            "reception",
        }:
            raise RepositoryConflictError("RECON_QUERY_FILL_CAUSE_CHANGED")
        event_id = payload["query_event_id"]
        if type(event_id) is not str:
            raise RepositoryConflictError("RECON_QUERY_FILL_EVENT_REQUIRED")
        row = load_row(writer, OrderEventRow, (event_id,), self._clock)
        if (
            row is None
            or row.event_kind != "OrderEvidence"
            or row.source != EvidenceSource.QUERY.value
            or row.dispatch_key != key_text(record.key)
            or row.client_id != record.client_id
            or (row.book, row.venue_id, row.venue, row.symbol)
            != (fill.book, fill.venue_id, fill.venue, fill.symbol)
            or row.evidence_json != payload["query_evidence_json"]
            or content_hash(
                {
                    "dk": key_text(record.key),
                    "evidence": loads_strict(row.evidence_json.encode("ascii")),
                }
            )
            != event_id
        ):
            raise RepositoryConflictError("RECON_QUERY_FILL_EVENT_CHANGED")
        evidence = _original_fill_evidence(row, record.key)
        original_reception = payload["reception"]
        if not isinstance(original_reception, dict):
            raise RepositoryConflictError("RECON_QUERY_FILL_RECEPTION_CHANGED")
        reception = _original_query_fill_reception(original_reception, evidence, record, fill)
        if reception.boot_id != self._machine.boot_id:
            raise RepositoryConflictError("RECON_QUERY_FILL_FOREIGN_BOOT")
        # Require the earlier original Source note, not merely a well-shaped
        # reception embedded in a later financial/outbox effect.
        notes = []
        for (note_sequence,) in writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND seq<? ORDER BY seq",
            ("reconciliation.native.query-fill", sequence),
        ):
            if type(note_sequence) is not int:
                raise RepositoryConflictError("RECON_QUERY_FILL_ORIGINAL_RECEPTION_REQUIRED")
            notes.append(audit.payload(note_sequence))
        matches = tuple(
            note
            for note in notes
            if note.get("boot_id") == reception.boot_id
            and note.get("fill_json") == original_reception["fill_json"]
        )
        if not matches or original_reception not in matches:
            raise RepositoryConflictError("RECON_QUERY_FILL_ORIGINAL_RECEPTION_REQUIRED")
        # The current effect keeps its exact original receipt and cause. Older
        # authenticated observations supply only the retained reception point.
        receptions = tuple(
            _original_query_fill_reception(note, evidence, record, fill) for note in matches
        )
        earliest = min(receptions, key=lambda item: item.received_mono_ns)
        _original_query_fill_effect(writer, self._clock, record, fill, payload, sequence)
        return _NativeFillReception(evidence, earliest.received_mono_ns, earliest.boot_id, event_id)

    def _trade_associations_pending(self, writer: WriterConnection) -> dict[str, str]:
        """Validate the one-shot identity index against its actual native originals."""
        audit = AuditLog(writer, self._clock)
        audit.verify()
        found: dict[str, str] = {}
        fields = {
            "format",
            "book",
            "venue_id",
            "intent_id",
            "intent_sha256",
            "trade_id",
            "original_trade_ref",
            "dispatch_key",
            "request_sha256",
            "association_event_id",
        }
        for action, payload in audit.rows_with_prefix("execution.native.trade."):
            if (
                action != "execution.native.trade.associate"
                or set(payload) != fields
                or any(type(value) is not str for value in payload.values())
                or payload["format"] != "trader.native-execution-trade.v1"
            ):
                raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_PREFIX_DAMAGED")
            intent_id = payload["intent_id"]
            if not isinstance(intent_id, str) or intent_id in found:
                raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_REPEATED")
            dispatch_key, event_id = payload["dispatch_key"], payload["association_event_id"]
            if not isinstance(dispatch_key, str) or not isinstance(event_id, str):
                raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_FIELDS_CHANGED")
            intent_row = load_row(writer, TradeIntentRow, (intent_id,), self._clock)
            dispatch = load_row(writer, DispatchRow, (dispatch_key,), self._clock)
            event = load_row(writer, OrderEventRow, (event_id,), self._clock)
            if intent_row is None or dispatch is None or event is None:
                raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_ORIGINALS_REQUIRED")
            original = parse_intent_json(intent_row.intent_json)
            record = DispatchRecord.from_body(loads_strict(dispatch.record_json.encode("ascii")))
            evidence = _original_fill_evidence(event, record.key)
            if (
                payload["trade_id"] != _native_trade_identity(intent_row)
                or payload["book"] != intent_row.book.value
                or payload["venue_id"] != intent_row.venue_id.value
                or payload["intent_sha256"]
                != sha256(intent_row.intent_json.encode("ascii")).hexdigest()
                or payload["original_trade_ref"] != original.trade_ref
                or record.key.intent_id != intent_id
                or record.key.purpose is not DispatchPurpose.PRIMARY
                or payload["request_sha256"] != record.request_hash
                or event.dispatch_key != key_text(record.key)
                or event.client_id != record.client_id
            ):
                raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_BINDING_CHANGED")
            if evidence.source is EvidenceSource.QUERY:
                candidates = tuple(
                    fill
                    for fill in self._fills_pending(writer, intent_row.book, intent_row.venue_id)
                    if fill.client_id == record.client_id
                )
                causes = tuple(
                    self._query_fill_reception_pending(writer, record, fill) for fill in candidates
                )
                if not any(cause is not None and cause.event_id == event_id for cause in causes):
                    raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_FILL_REQUIRED")
                found[intent_id] = _native_trade_identity(intent_row)
                continue
            native_event = evidence.event
            if (
                event.source != EvidenceSource.STREAM.value
                or evidence.source is not EvidenceSource.STREAM
                or type(native_event) is not OrderEvent
                or type(native_event.trade_id) is not str
                or native_event.last_quantity is None
                or native_event.last_quantity <= 0
            ):
                raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_BINDING_CHANGED")
            fill = load_row(
                writer,
                FillRow,
                (
                    record.scope.venue_id.value,
                    record.instrument.segment.value,
                    record.instrument.symbol,
                    native_event.trade_id,
                ),
                self._clock,
            )
            if (
                fill is None
                or fill.client_id != record.client_id
                or fill.order_id != native_event.order_id
            ):
                raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_FILL_REQUIRED")
            trade_id = payload["trade_id"]
            if not isinstance(trade_id, str):
                raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_BINDING_CHANGED")
            found[intent_id] = trade_id
        return found

    def _associate_trade_owned(
        self, key: DispatchKey, expected_financial: str, *, abort_check: Callable[[], None]
    ) -> str:
        """Atomic durable intent-to-execution identity DATA, never financial authority.

        NEW uses the original canonical ti_ suffix with the existing trd_ grammar.
        ADD retains its original trade reference and requires a native association.
        Neither a retry nor another fill creates a fresh identity or renews time.
        """
        self._check()

        def write(writer: WriterConnection) -> str:
            abort_check()
            observation = self._fill_observation_owned(key, expected_financial)
            with writer.transaction():
                associations = self._trade_associations_pending(writer)
                row = load_row(writer, TradeIntentRow, (key.intent_id,), self._clock)
                if row is None:
                    raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_INTENT_REQUIRED")
                identity = _native_trade_identity(row)
                retained = associations.get(key.intent_id)
                if retained is not None:
                    if retained != identity:
                        raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_CHANGED")
                    abort_check()
                    return retained
                original = parse_intent_json(row.intent_json)
                if original.trade_ref != NEW_TRADE and identity not in associations.values():
                    raise RepositoryConflictError("RECON_ADD_NATIVE_TRADE_HISTORY_REQUIRED")
                event_id = observation.association_event_id
                abort_check()
                AuditLog(writer, self._clock).append_pending(
                    "execution.native.trade.associate",
                    {
                        "format": "trader.native-execution-trade.v1",
                        "book": row.book.value,
                        "venue_id": row.venue_id.value,
                        "intent_id": row.intent_id,
                        "intent_sha256": sha256(row.intent_json.encode("ascii")).hexdigest(),
                        "trade_id": identity,
                        "original_trade_ref": original.trade_ref,
                        "dispatch_key": key_text(key),
                        "request_sha256": observation.record.request_hash,
                        "association_event_id": event_id,
                    },
                    AuditContext("SYSTEM", "execution.recon.trade", row.book),
                )
                self._check()
                abort_check()
                return identity

        result = self._owner.call(write)
        self._check()
        return result

    def _protection_checkpoint_owned(
        self,
        image: NativeProtectionImage,
        expected_financial: str,
        *,
        abort_check: Callable[[], None],
    ) -> str:
        """Durably retain the owning protection producer; no financial state changes.

        The service RetainedJob owns this complete unbounded native callback;
        its finite caller deadline never pretends that the writer stopped.
        A native entry and its audited fills must already exist. This cannot seed
        a trade from an arbitrary complete-looking TradeBinding or empty desk.
        """
        if (
            type(image) is not NativeProtectionImage
            or type(image.book) is not RiskBook
            or type(image.venue_id) is not VenueId
            or type(image.trade_id) is not str
            or not image.trade_id.startswith("trd_")
            or type(image.intent_id) is not str
            or type(image.entry_clients) is not tuple
            or any(type(client) is not str for client in image.entry_clients)
            or type(image.filled_quantity) is not Decimal
            or not image.filled_quantity.is_finite()
            or image.filled_quantity <= 0
            or type(image.image) is not bytes
            or type(image.boot_id) is not str
            or not image.boot_id
        ):
            raise TypeError("RECON_NATIVE_PROTECTION_IMAGE_REQUIRED")
        self._check()

        def write(writer: WriterConnection) -> str:
            self._check()
            abort_check()  # Restrictive owned-service cancellation/deadline fence, not approval.
            ownership = self._intents.ownership_snapshot(image.book, expected_financial)
            with writer.transaction():
                intent = load_row(writer, TradeIntentRow, (image.intent_id,), self._clock)
                if (
                    intent is None
                    or intent.book is not image.book
                    or intent.venue_id is not image.venue_id
                    or not image.entry_clients
                    or len(set(image.entry_clients)) != len(image.entry_clients)
                ):
                    raise RepositoryConflictError("RECON_PROTECTION_NATIVE_ENTRY_REQUIRED")
                entries = {
                    row.client_id
                    for row in ownership.orders
                    if row.intent_id == image.intent_id
                    and row.purpose == DispatchPurpose.PRIMARY.value
                }
                if not set(image.entry_clients) <= entries:
                    raise RepositoryConflictError("RECON_PROTECTION_ENTRY_LINEAGE_CHANGED")
                original_refs = {
                    row.client_id: row.trade_ref
                    for row in ownership.reservations
                    if row.intent_id == image.intent_id
                    and row.book is image.book
                    and row.venue_id is image.venue_id
                }
                if not set(image.entry_clients) <= original_refs.keys():
                    raise RepositoryConflictError("RECON_PROTECTION_RESERVATION_LINEAGE_REQUIRED")
                fills = tuple(
                    row
                    for row in self._fills_pending(writer, image.book, image.venue_id)
                    if row.client_id in image.entry_clients
                )
                if (
                    not fills
                    or any(row.trade_ref != original_refs[row.client_id] for row in fills)
                    or sum((row.qty for row in fills), Decimal(0)) != image.filled_quantity
                ):
                    raise RepositoryConflictError("RECON_PROTECTION_NATIVE_FILLS_REQUIRED")
                body = loads_strict(image.image)
                if canonical_bytes(body) != image.image:
                    raise RepositoryConflictError("RECON_PROTECTION_IMAGE_NONCANONICAL")
                if not isinstance(body, dict):
                    raise RepositoryConflictError("RECON_PROTECTION_IMAGE_SHAPE_CHANGED")
                trade, binding = body.get("trade"), body.get("binding")
                if not isinstance(trade, dict) or not isinstance(binding, dict):
                    raise RepositoryConflictError("RECON_PROTECTION_IMAGE_SHAPE_CHANGED")
                if (
                    trade.get("trade_id") != image.trade_id
                    or trade.get("entry_client_ids") != list(image.entry_clients)
                    or trade.get("filled_quantity") != str(image.filled_quantity)
                    or binding.get("intent_id") != image.intent_id
                ):
                    raise RepositoryConflictError("RECON_PROTECTION_IMAGE_BINDING_CHANGED")
                abort_check()
                digest = sha256(image.image).hexdigest()
                AuditLog(writer, self._clock).append_pending(
                    "protection.native.cover",
                    {
                        "format": "trader.native-protection-cover.v1",
                        "book": image.book.value,
                        "venue_id": image.venue_id.value,
                        "trade_id": image.trade_id,
                        "intent_id": image.intent_id,
                        "boot_id": image.boot_id,
                        "entry_clients": image.entry_clients,
                        "financial_sha256": ownership.publication.sha256,
                        "image_sha256": digest,
                        "image_json": image.image.decode("ascii"),
                    },
                    AuditContext("SYSTEM", "protection.checkpoint", image.book),
                )
                self._check()
                abort_check()  # An uncertain source exit rolls this metadata transaction back.
                return digest

        result = self._owner.call(write)
        self._check()
        return result

    def _algo_checkpoint_pending(self, writer: WriterConnection, data: NativeAlgoCheckpoint) -> str:
        """Append a complete cover successor and retained effects in the SAME FULL.

        No nested ownership/snapshot transaction, reducer replay or approval is
        performed. The actual Source owns the original pass and final marker.
        """
        self._check()
        if (
            not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(data) is not NativeAlgoCheckpoint
        ):
            raise RepositoryConflictError("RECON_ALGO_NATIVE_FULL_REQUIRED")
        require_full(writer)
        encoded = _native_algo_checkpoint_bytes(data)
        previous, image = data.previous, data.image
        audit = AuditLog(writer, self._clock)
        audit.verify_new()
        covers = tuple(
            payload
            for action, payload in audit.rows_with_prefix("protection.native.")
            if action == "protection.native.cover"
            and (payload.get("book"), payload.get("venue_id"), payload.get("trade_id"))
            == (image.book.value, image.venue_id.value, image.trade_id)
        )
        if not covers or (
            covers[-1].get("image_json") != previous.image.decode("ascii")
            or covers[-1].get("image_sha256") != sha256(previous.image).hexdigest()
            or covers[-1].get("intent_id") != previous.intent_id
            or covers[-1].get("boot_id") != previous.boot_id
            or covers[-1].get("financial_sha256") != previous.financial_sha256
        ):
            raise RepositoryConflictError("RECON_ALGO_COVER_PREDECESSOR_CHANGED")
        if self._trade_associations_pending(writer).get(image.intent_id) != image.trade_id:
            raise RepositoryConflictError("RECON_ALGO_NATIVE_TRADE_REQUIRED")
        context = AuditContext("SYSTEM", "reconciliation.native.algo", image.book)
        cover_sequence = audit.append_pending(
            "protection.native.cover",
            {
                "format": "trader.native-protection-cover.v1",
                "book": image.book.value,
                "venue_id": image.venue_id.value,
                "trade_id": image.trade_id,
                "intent_id": image.intent_id,
                "boot_id": image.boot_id,
                "entry_clients": image.entry_clients,
                "financial_sha256": data.financial_after_sha256,
                "image_sha256": sha256(image.image).hexdigest(),
                "image_json": image.image.decode("ascii"),
            },
            context,
        ).sequence
        payload = {
            "format": "trader.native-recon-algo-pending.v1",
            "data_json": encoded.decode("ascii"),
            "cover_audit_sequence": cover_sequence,
        }
        key = content_hash(payload)
        payload["key"] = key
        sequence = audit.append_pending("execution.native.algo.pending", payload, context).sequence
        if sequence != cover_sequence + 1:
            raise RepositoryConflictError("RECON_ALGO_ADJACENT_COVER_REQUIRED")
        # The outbox is the durable debt, not permission to execute or restore.
        from trader.store.repos.base import outbox_pending  # noqa: PLC0415 -- Original Store outbox primitive, no engine import.

        outbox_pending(writer, self._clock, context, "PROTECTION_ALGO_PENDING", payload, sequence)
        return key

    def _algo_group_checkpoint_pending(
        self, writer: WriterConnection, data: NativeAlgoGroupCheckpoint
    ) -> str:
        """Append a complete cover successor and retained effects in the SAME FULL.

        No nested ownership/snapshot transaction, reducer replay or approval is
        performed. The actual Source owns the original pass and final marker.
        """
        self._check()
        if (
            not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(data) is not NativeAlgoGroupCheckpoint
        ):
            raise RepositoryConflictError("RECON_ALGO_NATIVE_FULL_REQUIRED")
        require_full(writer)
        encoded = _native_algo_group_checkpoint_bytes(data)
        previous, image = data.previous, data.image
        audit = AuditLog(writer, self._clock)
        audit.verify_new()
        covers = tuple(
            payload
            for action, payload in audit.rows_with_prefix("protection.native.")
            if action == "protection.native.cover"
            and (payload.get("book"), payload.get("venue_id"), payload.get("trade_id"))
            == (image.book.value, image.venue_id.value, image.trade_id)
        )
        if not covers or (
            covers[-1].get("image_json") != previous.image.decode("ascii")
            or covers[-1].get("image_sha256") != sha256(previous.image).hexdigest()
            or covers[-1].get("intent_id") != previous.intent_id
            or covers[-1].get("boot_id") != previous.boot_id
            or covers[-1].get("financial_sha256") != previous.financial_sha256
        ):
            raise RepositoryConflictError("RECON_ALGO_COVER_PREDECESSOR_CHANGED")
        if self._trade_associations_pending(writer).get(image.intent_id) != image.trade_id:
            raise RepositoryConflictError("RECON_ALGO_NATIVE_TRADE_REQUIRED")
        context = AuditContext("SYSTEM", "reconciliation.native.algo", image.book)
        cover_sequence = audit.append_pending(
            "protection.native.cover",
            {
                "format": "trader.native-protection-cover.v1",
                "book": image.book.value,
                "venue_id": image.venue_id.value,
                "trade_id": image.trade_id,
                "intent_id": image.intent_id,
                "boot_id": image.boot_id,
                "entry_clients": image.entry_clients,
                "financial_sha256": data.financial_after_sha256,
                "image_sha256": sha256(image.image).hexdigest(),
                "image_json": image.image.decode("ascii"),
            },
            context,
        ).sequence
        payload = {
            "format": "trader.native-recon-algo-group-pending.v1",
            "data_json": encoded.decode("ascii"),
            "cover_audit_sequence": cover_sequence,
        }
        key = content_hash(payload)
        payload["key"] = key
        sequence = audit.append_pending(
            "execution.native.algo.group_pending", payload, context
        ).sequence
        if sequence != cover_sequence + 1:
            raise RepositoryConflictError("RECON_ALGO_ADJACENT_COVER_REQUIRED")
        # The outbox is the durable debt, not permission to execute or restore.
        from trader.store.repos.base import outbox_pending  # noqa: PLC0415 -- Original Store outbox primitive, no engine import.

        outbox_pending(
            writer, self._clock, context, "PROTECTION_ALGO_GROUP_PENDING", payload, sequence
        )
        return key

    def _algo_source_read_pending(
        self, writer: WriterConnection, data: NativeAlgoSourceRead
    ) -> int:
        """Retain original prepared bytes once in the SAME actual native FULL."""
        self._check()
        if (
            not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(data) is not NativeAlgoSourceRead
        ):
            raise RepositoryConflictError("RECON_ALGO_SOURCE_NATIVE_FULL_REQUIRED")
        require_full(writer)
        encoded = _native_algo_source_read_bytes(data)
        audit = AuditLog(writer, self._clock)
        audit.verify_new()
        for action, payload in audit.rows_with_prefix("execution.native.algo."):
            if not action.startswith("execution.native.algo.source_read"):
                continue
            if action != "execution.native.algo.source_read":
                raise RepositoryConflictError("RECON_ALGO_SOURCE_PREFIX_DAMAGED")
            previous = _native_algo_source_read_data(payload)
            if previous.native_pass_sha256 == data.native_pass_sha256:
                raise RepositoryConflictError("RECON_ALGO_SOURCE_PASS_REPEATED")
        payload = {
            "format": "trader.native-recon-algo-source-read.v1",
            "data_json": encoded.decode("ascii"),
        }
        payload["key"] = content_hash(payload)
        return audit.append_pending(
            "execution.native.algo.source_read",
            payload,
            AuditContext("SYSTEM", "reconciliation.native.algo", data.book),
        ).sequence

    def _algo_chain_checkpoint_pending(
        self, writer: WriterConnection, data: NativeAlgoChainCheckpoint
    ) -> str:
        """Append a complete cover successor and retained effects in the SAME FULL.

        No nested ownership/snapshot transaction, reducer replay or approval is
        performed. The actual Source owns the original pass and final marker.
        """
        self._check()
        if (
            not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(data) is not NativeAlgoChainCheckpoint
        ):
            raise RepositoryConflictError("RECON_ALGO_NATIVE_FULL_REQUIRED")
        require_full(writer)
        encoded = _native_algo_chain_checkpoint_bytes(data)
        previous, image = data.previous, data.image
        audit = AuditLog(writer, self._clock)
        audit.verify_new()
        _native_algo_chain_source_binding(writer, audit, data)
        covers = tuple(
            payload
            for action, payload in audit.rows_with_prefix("protection.native.")
            if action == "protection.native.cover"
            and (payload.get("book"), payload.get("venue_id"), payload.get("trade_id"))
            == (image.book.value, image.venue_id.value, image.trade_id)
        )
        if not covers or (
            covers[-1].get("image_json") != previous.image.decode("ascii")
            or covers[-1].get("image_sha256") != sha256(previous.image).hexdigest()
            or covers[-1].get("intent_id") != previous.intent_id
            or covers[-1].get("boot_id") != previous.boot_id
            or covers[-1].get("financial_sha256") != previous.financial_sha256
        ):
            raise RepositoryConflictError("RECON_ALGO_COVER_PREDECESSOR_CHANGED")
        if self._trade_associations_pending(writer).get(image.intent_id) != image.trade_id:
            raise RepositoryConflictError("RECON_ALGO_NATIVE_TRADE_REQUIRED")
        context = AuditContext("SYSTEM", "reconciliation.native.algo", image.book)
        cover_sequence = audit.append_pending(
            "protection.native.cover",
            {
                "format": "trader.native-protection-cover.v1",
                "book": image.book.value,
                "venue_id": image.venue_id.value,
                "trade_id": image.trade_id,
                "intent_id": image.intent_id,
                "boot_id": image.boot_id,
                "entry_clients": image.entry_clients,
                "financial_sha256": data.financial_after_sha256,
                "image_sha256": sha256(image.image).hexdigest(),
                "image_json": image.image.decode("ascii"),
            },
            context,
        ).sequence
        payload = {
            "format": "trader.native-recon-algo-chain-pending.v1",
            "data_json": encoded.decode("ascii"),
            "cover_audit_sequence": cover_sequence,
        }
        key = content_hash(payload)
        payload["key"] = key
        sequence = audit.append_pending(
            "execution.native.algo.chain_pending", payload, context
        ).sequence
        if sequence != cover_sequence + 1:
            raise RepositoryConflictError("RECON_ALGO_ADJACENT_COVER_REQUIRED")
        # The outbox is the durable debt, not permission to execute or restore.
        from trader.store.repos.base import outbox_pending  # noqa: PLC0415 -- Original Store outbox primitive, no engine import.

        outbox_pending(
            writer, self._clock, context, "PROTECTION_ALGO_CHAIN_PENDING", payload, sequence
        )
        return key

    def _trade_close_source_pending(
        self, writer: WriterConnection, data: NativeTradeCloseSourceRead
    ) -> int:
        """Append original closed source bytes inside the owning physical FULL."""
        self._check()
        if (
            type(writer) is not WriterConnection
            or not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
        ):
            raise RepositoryConflictError("RECON_CLOSE_NATIVE_FULL_REQUIRED")
        require_full(writer)
        encoded = _native_trade_close_source_bytes(data)
        payload: JsonObject = {
            "format": "trader.native-trade-close-source.v1",
            "data_json": encoded.decode("ascii"),
        }
        payload["key"] = content_hash(payload)
        return (
            AuditLog(writer, self._clock)
            .append_pending(
                "execution.native.trade_close.source_read",
                payload,
                AuditContext("SYSTEM", "reconciliation.native.trade_close", data.book),
            )
            .sequence
        )

    def _trade_close_checkpoint_pending(
        self, writer: WriterConnection, data: NativeTradeCloseData, source_sequence: int
    ) -> str:
        """Append final B and exact retained lifecycle debt after original A."""
        self._check()
        if (
            type(writer) is not WriterConnection
            or not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(source_sequence) is not int
            or not 0 < source_sequence <= MAX_SQL_INT
        ):
            raise RepositoryConflictError("RECON_CLOSE_NATIVE_FULL_REQUIRED")
        require_full(writer)
        encoded = _native_trade_close_data_bytes(data)
        audit = AuditLog(writer, self._clock)
        audit.verify_new()
        _native_trade_close_source_reference(writer, audit, source_sequence, data.source)
        previous, image = data.previous, data.image
        covers = tuple(
            payload
            for action, payload in audit.rows_with_prefix("protection.native.")
            if action == "protection.native.cover"
            and (payload.get("book"), payload.get("venue_id"), payload.get("trade_id"))
            == (image.book.value, image.venue_id.value, image.trade_id)
        )
        if not covers or (
            covers[-1].get("image_json") != previous.image.decode("ascii")
            or covers[-1].get("image_sha256") != sha256(previous.image).hexdigest()
            or covers[-1].get("intent_id") != previous.intent_id
            or covers[-1].get("boot_id") != previous.boot_id
            or covers[-1].get("financial_sha256") != previous.financial_sha256
        ):
            raise RepositoryConflictError("RECON_CLOSE_COVER_PREDECESSOR_CHANGED")
        if self._trade_associations_pending(writer).get(image.intent_id) != image.trade_id:
            raise RepositoryConflictError("RECON_CLOSE_NATIVE_TRADE_REQUIRED")
        # An ALGO parent must be the actual already appended A in this FULL.
        # Its effects are kept intact; B never acts on, acknowledges or clears A.
        _native_trade_close_parent_reference(writer, audit, data, source_sequence)
        context = AuditContext("SYSTEM", "reconciliation.native.trade_close", image.book)
        cover_sequence = audit.append_pending(
            "protection.native.cover",
            {
                "format": "trader.native-protection-cover.v1",
                "book": image.book.value,
                "venue_id": image.venue_id.value,
                "trade_id": image.trade_id,
                "intent_id": image.intent_id,
                "boot_id": image.boot_id,
                "entry_clients": image.entry_clients,
                "financial_sha256": data.source.financial_after_sha256,
                "image_sha256": sha256(image.image).hexdigest(),
                "image_json": image.image.decode("ascii"),
            },
            context,
        ).sequence
        payload: JsonObject = {
            "format": "trader.native-trade-close-pending.v1",
            "data_json": encoded.decode("ascii"),
            "source_audit_sequence": source_sequence,
            "cover_audit_sequence": cover_sequence,
        }
        key = content_hash(payload)
        payload["key"] = key
        sequence = audit.append_pending(
            "execution.native.trade_close.pending", payload, context
        ).sequence
        if sequence != cover_sequence + 1:
            raise RepositoryConflictError("RECON_CLOSE_ADJACENT_COVER_REQUIRED")
        from trader.store.repos.base import outbox_pending  # noqa: PLC0415 -- Original Store primitive, no engine import.

        outbox_pending(
            writer, self._clock, context, "PROTECTION_TRADE_CLOSE_PENDING", payload, sequence
        )
        return key

    def _trade_fill_close_references_pending(  # noqa: C901, PLR0912, PLR0915 -- Keep the complete actual fresh Writer/cause/reception chain together.
        self,
        writer: WriterConnection,
        source: NativeTradeCloseSourceRead,
        fills: TradeFillEvidence,
        inventory: NativeReconInventory,
    ) -> tuple[NativeTradeFillReference, ...]:
        self._check()
        if (
            type(writer) is not WriterConnection
            or not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(fills) is not TradeFillEvidence
            or type(inventory) is not NativeReconInventory
            or not fills.fills
        ):
            raise RepositoryConflictError("RECON_FILL_CLOSE_ACTUAL_FULL_REQUIRED")
        require_full(writer)
        _check_native_system_query_protocol()
        _native_trade_close_source_bytes(source)
        document = loads_strict(source.publication_json)
        if type(document) is not dict or type(document.get("orders")) is not list:
            raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_QUERY_CHANGED")
        read = TypeAdapter(ReadSet).validate_json(canonical_bytes(document["read"]), strict=True)
        audit = AuditLog(writer, self._clock)
        audit.verify_new()
        previous_rows = {row.client_id: row for row in inventory.ownership.orders}
        previous_sequences = dict(inventory.ownership.order_sequences)
        economic_sequences = dict(inventory.ownership.order_economic_sequences)
        references = []
        observed = []
        seen: set[tuple[str, str]] = set()
        changes = document["orders"]
        for fill in fills.fills:
            if type(fill) is not VenueFill or fill.client_id is None:
                raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_FILL_REQUIRED")
            identity = fill.order_id, fill.trade_id
            if identity in seen:
                raise RepositoryConflictError("RECON_FILL_CLOSE_FILL_REPEATED")
            seen.add(identity)
            prior = previous_rows.get(fill.client_id)
            prior_sequence = previous_sequences.get(fill.client_id)
            economic_sequence = economic_sequences.get(fill.client_id)
            current = load_row(writer, OrderRow, (fill.client_id,), self._clock)
            links = writer.query(
                'SELECT audit_seq FROM "order" WHERE client_id=?', (fill.client_id,)
            )
            if (
                prior is None
                or current is None
                or type(prior_sequence) is not int
                or type(economic_sequence) is not int
                or len(links) != 1
                or type(links[0][0]) is not int
                or not 0 < economic_sequence <= prior_sequence <= inventory.audit.sequence
                or links[0][0] <= inventory.audit.sequence
            ):
                raise RepositoryConflictError("RECON_FILL_CLOSE_FRESH_QUERY_REQUIRED")
            sequence = links[0][0]
            prior_payload = audit.payload(prior_sequence)
            if (
                prior_payload.get("table") != "order"
                or prior_payload.get("after") != plain_object(prior)
                or prior_payload.get("effect_hash") != effect_hash(prior)
            ):
                raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_PREDECESSOR_CHANGED")
            payload = audit.payload(sequence)
            _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_ORIGINAL(
                writer,
                audit,
                payload,
                current,
                sequence,
                (prior, prior_sequence, economic_sequence),
            )
            selected = []
            for item in changes:
                if type(item) is not dict or set(item) != {"key", "before", "after", "evidence"}:
                    raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_QUERY_CHANGED")
                key = TypeAdapter(DispatchKey).validate_json(
                    canonical_bytes(item["key"]), strict=True
                )
                original = decode_order(canonical_bytes(item["before"]).decode("ascii"))
                if original.client_id == fill.client_id:
                    selected.append((key, item))
            if len(selected) != 1:
                raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_QUERY_CHANGED")
            key, item = selected[0]
            dispatch = load_row(writer, DispatchRow, (key_text(key),), self._clock)
            if dispatch is None:
                raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_DISPATCH_REQUIRED")
            record = DispatchRecord.from_body(loads_strict(dispatch.record_json.encode("ascii")))
            snapshot = audit.payload(sequence + 1)
            if (
                key.purpose is DispatchPurpose.PRIMARY
                or record.kind is not OrderKind.ORDER
                or not record.reduce_only
                or record.tx2_boot_id != read.boot_id
                or snapshot.get("format") != "trader.native-system-order.v2"
                or snapshot.get("dispatch") != dispatch.record_json
                or snapshot.get("before") != canonical_bytes(item["before"]).decode("ascii")
                or snapshot.get("after") != canonical_bytes(item["after"]).decode("ascii")
                or snapshot.get("evidence") != canonical_bytes(item["evidence"]).decode("ascii")
            ):
                raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_QUERY_CHANGED")
            evidence = TypeAdapter(OrderEvidence).validate_json(
                canonical_bytes(item["evidence"]), strict=True
            )
            encoded = note_payload(key, evidence)
            event_id = content_hash({"dk": key_text(key), "evidence": loads_strict(encoded)})
            event_links = writer.query(
                "SELECT audit_seq FROM order_event WHERE event_id=?", (event_id,)
            )
            fill_key = (
                fill.scope.venue_id.value,
                fill.key.segment.value,
                fill.key.symbol,
                fill.trade_id,
            )
            physical_fill = load_row(writer, FillRow, fill_key, self._clock)
            fill_links = writer.query(
                "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                "AND symbol=? AND trade_id=?",
                fill_key,
            )
            if (
                physical_fill is None
                or len(event_links) != 1
                or len(fill_links) != 1
                or type(event_links[0][0]) is not int
                or type(fill_links[0][0]) is not int
                or not inventory.audit.sequence < event_links[0][0] < fill_links[0][0] < sequence
            ):
                raise RepositoryConflictError("RECON_FILL_CLOSE_FRESH_FILL_REQUIRED")
            fill_payload = audit.payload(fill_links[0][0])
            reception = fill_payload.get("reception")
            if type(reception) is not dict:
                raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_RECEPTION_REQUIRED")
            original_reception = _original_query_fill_reception(
                reception, evidence, record, physical_fill
            )
            packet = read.segment(fill.scope)
            if (
                packet is None
                or packet.fills is None
                or packet.fills.result.snapshot is None
                or fill not in packet.fills.result.snapshot
                or original_reception.boot_id != read.boot_id
                or reception.get("fill_json")
                != canonical_bytes(loads_strict(TypeAdapter(VenueFill).dump_json(fill))).decode(
                    "ascii"
                )
            ):
                raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_RECEPTION_CHANGED")
            matches = []
            for (note_sequence,) in writer.query(
                "SELECT seq FROM audit_log WHERE action=? AND seq<? ORDER BY seq",
                ("reconciliation.native.query-fill", event_links[0][0]),
            ):
                if type(note_sequence) is not int:
                    raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_RECEPTION_REQUIRED")
                note = audit.payload(note_sequence)
                if (
                    note.get("boot_id") == read.boot_id
                    and note.get("fill_json") == reception["fill_json"]
                ):
                    _original_query_fill_reception(note, evidence, record, physical_fill)
                    if note == reception:
                        if writer.query(
                            "SELECT book,actor,component FROM audit_log WHERE seq=?",
                            (note_sequence,),
                        ) != [(fill.scope.book.value, "SYSTEM", "reconciliation.query-reception")]:
                            raise RepositoryConflictError(
                                "RECON_FILL_CLOSE_RECEPTION_OWNER_CHANGED"
                            )
                        matches.append(note_sequence)
            if not matches:
                raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_RECEPTION_REQUIRED")
            # Identical original fact bodies are interchangeable observations;
            # the earliest exact audit witness is retained, never a newest row.
            references.append(
                NativeTradeFillReference(
                    key,
                    fill_key,
                    prior,
                    prior_sequence,
                    economic_sequence,
                    event_links[0][0],
                    fill_links[0][0],
                    sequence,
                    matches[0],
                )
            )
            observed.append(original_reception.received_mono_ns)
        if fills.observed_mono_ns != min(observed):
            raise RepositoryConflictError("RECON_FILL_CLOSE_OBSERVATION_CHANGED")
        return tuple(references)

    def _trade_fill_history_references_pending(  # noqa: C901, PLR0912, PLR0915 -- Keep real old facts separate from the actual current Source observation.
        self,
        writer: WriterConnection,
        source: NativeTradeCloseSourceRead,
        fills: TradeFillEvidence,
        inventory: NativeReconInventory,
    ) -> tuple[NativeTradeFillHistoricalReference, ...]:
        self._check()
        _check_native_trade_fill_history_definitions()
        if (
            type(writer) is not WriterConnection
            or not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(fills) is not TradeFillEvidence
            or not fills.fills
            or type(inventory) is not NativeReconInventory
            or type(inventory.system_query_history) is not tuple
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_ACTUAL_FULL_REQUIRED")
        require_full(writer)
        _native_trade_close_source_bytes(source)
        document = loads_strict(source.publication_json)
        if type(document) is not dict or type(document.get("orders")) is not list:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_SOURCE_REQUIRED")
        read = TypeAdapter(ReadSet).validate_json(canonical_bytes(document["read"]), strict=True)
        audit = AuditLog(writer, self._clock)
        audit.verify_new()
        references = []
        seen: set[tuple[str, str, str, str]] = set()
        if any(
            type(cause) is not OwnershipSystemQueryCause for cause in inventory.system_query_history
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_HISTORY_DEFINITION_CHANGED")
        # One original reception-note read for this batch, not one history
        # scan per fill. This transient grouping is not an authority/cache.
        notes: dict[tuple[str, str], list[tuple[int, JsonObject]]] = {}
        for (at,) in writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND book=? AND seq<=? ORDER BY seq",
            ("reconciliation.native.query-fill", source.book.value, inventory.audit.sequence),
        ):
            if type(at) is not int:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_RECEPTION_CHANGED")
            body = audit.payload(at)
            boot, fill_json = body.get("boot_id"), body.get("fill_json")
            if type(boot) is str and type(fill_json) is str:
                notes.setdefault((boot, fill_json), []).append((at, body))
        for fill in fills.fills:
            if type(fill) is not VenueFill or fill.client_id is None:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_FILL_REQUIRED")
            key = (
                fill.scope.venue_id.value,
                fill.key.segment.value,
                fill.key.symbol,
                fill.trade_id,
            )
            if key in seen:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_FILL_REPEATED")
            seen.add(key)
            physical = load_row(writer, FillRow, key, self._clock)
            prior_fills = tuple(
                row
                for row in inventory.fills
                if (row.venue_id.value, row.venue.value, row.symbol, row.trade_id) == key
            )
            links = writer.query(
                "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                "AND symbol=? AND trade_id=?",
                key,
            )
            if (
                len(prior_fills) != 1
                or physical is None
                or physical != prior_fills[0]
                or len(links) != 1
                or type(links[0][0]) is not int
                or not 0 < links[0][0] <= inventory.audit.sequence
            ):
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_COMMITTED_FILL_REQUIRED")
            fill_sequence = links[0][0]
            causes = tuple(
                cause
                for cause in inventory.system_query_history
                if cause.client_id == fill.client_id
                and cause.after.order_id == fill.order_id
                and cause.before_sequence < fill_sequence < cause.query_sequence
            )
            if len(causes) != 1:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_QUERY_REQUIRED")
            cause = causes[0]
            if writer.query(
                "SELECT row_hash FROM audit_log WHERE seq=?", (cause.query_sequence,)
            ) != [(cause.query_row_hash,)]:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_QUERY_HASH_CHANGED")
            payload = audit.payload(cause.query_sequence)
            prior_payload = audit.payload(cause.before_sequence)
            if (
                payload.get("after") != plain_object(cause.after)
                or payload.get("effect_hash") != effect_hash(cause.after)
                or prior_payload.get("table") != "order"
                or prior_payload.get("after") != plain_object(cause.before)
                or prior_payload.get("effect_hash") != effect_hash(cause.before)
            ):
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_PROJECTION_CHANGED")
            _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_ORIGINAL(
                writer,
                audit,
                payload,
                cause.after,
                cause.query_sequence,
                (cause.before, cause.before_sequence, cause.before_economic_sequence),
            )
            matches = []
            for change in document["orders"]:
                if type(change) is not dict or set(change) != {
                    "key",
                    "before",
                    "after",
                    "evidence",
                }:
                    raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_SOURCE_REQUIRED")
                before = decode_order(canonical_bytes(change["before"]).decode("ascii"))
                if before.client_id == fill.client_id:
                    matches.append(change)
            if len(matches) != 1:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_SOURCE_REQUIRED")
            dispatch_key = TypeAdapter(DispatchKey).validate_json(
                canonical_bytes(matches[0]["key"]), strict=True
            )
            dispatch = load_row(writer, DispatchRow, (key_text(dispatch_key),), self._clock)
            if dispatch is None:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_DISPATCH_REQUIRED")
            record = DispatchRecord.from_body(loads_strict(dispatch.record_json.encode("ascii")))
            current_order = decode_order(canonical_bytes(matches[0]["before"]).decode("ascii"))
            snapshot = audit.payload(cause.query_sequence + 1)
            encoded_evidence = snapshot.get("evidence")
            if (
                snapshot.get("format") != "trader.native-system-order.v2"
                or snapshot.get("dispatch") != dispatch.record_json
                or type(encoded_evidence) is not str
                or record.kind is not OrderKind.ORDER
                or not record.reduce_only
                or record.key != dispatch_key
                or (record.scope, record.instrument) != (fill.scope, fill.key)
                or record.family is not current_order.family
                or record.client_id != fill.client_id
                or record.side is not fill.side
                or record.tx2_boot_id != read.boot_id
            ):
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_SYSTEM_REQUIRED")
            evidence = TypeAdapter(OrderEvidence).validate_json(encoded_evidence, strict=True)
            encoded = note_payload(dispatch_key, evidence)
            event_id = content_hash(
                {"dk": key_text(dispatch_key), "evidence": loads_strict(encoded)}
            )
            events = writer.query("SELECT audit_seq FROM order_event WHERE event_id=?", (event_id,))
            fill_body = audit.payload(fill_sequence)
            embedded = fill_body.get("reception")
            if (
                len(events) != 1
                or type(events[0][0]) is not int
                or not cause.before_sequence < events[0][0] < fill_sequence < cause.query_sequence
                or type(embedded) is not dict
            ):
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_EVENT_REQUIRED")
            original = _original_query_fill_reception(embedded, evidence, record, physical)
            fill_json = canonical_bytes(
                loads_strict(TypeAdapter(VenueFill).dump_json(fill))
            ).decode("ascii")
            packet = read.segment(fill.scope)
            if (
                original.boot_id != read.boot_id
                or embedded.get("fill_json") != fill_json
                or packet is None
                or packet.fills is None
                or packet.fills.result.snapshot is None
                or fill not in packet.fills.result.snapshot
            ):
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_FILL_CHANGED")
            selected_notes = tuple(
                (at, body)
                for at, body in notes.get((read.boot_id, fill_json), ())
                if at < events[0][0]
            )
            if not selected_notes or not any(body == embedded for _at, body in selected_notes):
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_RECEPTION_REQUIRED")
            received = []
            for at, body in selected_notes:
                point = _original_query_fill_reception(body, evidence, record, physical)
                if writer.query(
                    "SELECT book,actor,component FROM audit_log WHERE seq=?", (at,)
                ) != [(fill.scope.book.value, "SYSTEM", "reconciliation.query-reception")]:
                    raise RepositoryConflictError("RECON_HISTORY_CLOSE_RECEPTION_OWNER_CHANGED")
                received.append((point.received_mono_ns, at))
            marker_sequence, marker_hash = _native_trade_fill_history_first_marker(
                writer, audit, cause, events[0][0], source, inventory.audit.sequence
            )
            references.append(
                NativeTradeFillHistoricalReference(
                    dispatch_key,
                    key,
                    cause,
                    events[0][0],
                    fill_sequence,
                    cause.query_sequence + 1,
                    min(received)[1],
                    marker_sequence,
                    marker_hash,
                )
            )
        return tuple(references)

    def _trade_fill_history_checkpoint_pending(
        self, writer: WriterConnection, data: NativeTradeFillHistoryCloseData, source_sequence: int
    ) -> str:
        """Append the separate historical reduction after actual current-FULL producers."""
        self._check()
        if (
            type(writer) is not WriterConnection
            or not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(source_sequence) is not int
            or not 0 < source_sequence <= MAX_SQL_INT
        ):
            raise RepositoryConflictError("RECON_FILL_CLOSE_ACTUAL_FULL_REQUIRED")
        require_full(writer)
        encoded = _native_trade_fill_history_close_data_bytes(data)
        audit = AuditLog(writer, self._clock)
        audit.verify_new()
        _native_trade_close_source_reference(writer, audit, source_sequence, data.source)
        _native_trade_fill_history_reference_binding(writer, audit, data, source_sequence)
        # This typed view invokes only the unchanged common parent-reference
        # verifier. It is never encoded or admitted as a nil-fill B1 transition.
        _native_trade_close_parent_reference(
            writer, audit, _native_trade_fill_history_parent_view(data), source_sequence
        )
        image = data.image
        if self._trade_associations_pending(writer).get(image.intent_id) != image.trade_id:
            raise RepositoryConflictError("RECON_FILL_CLOSE_NATIVE_TRADE_REQUIRED")
        context = AuditContext("SYSTEM", "reconciliation.native.trade_close", image.book)
        cover_sequence = audit.append_pending(
            "protection.native.cover",
            {
                "format": "trader.native-protection-cover.v1",
                "book": image.book.value,
                "venue_id": image.venue_id.value,
                "trade_id": image.trade_id,
                "intent_id": image.intent_id,
                "boot_id": image.boot_id,
                "entry_clients": image.entry_clients,
                "financial_sha256": data.source.financial_after_sha256,
                "image_sha256": sha256(image.image).hexdigest(),
                "image_json": image.image.decode("ascii"),
            },
            context,
        ).sequence
        payload: JsonObject = {
            "format": "trader.native-trade-fill-close.history.v1",
            "data_json": encoded.decode("ascii"),
            "source_audit_sequence": source_sequence,
            "cover_audit_sequence": cover_sequence,
        }
        key = content_hash(payload)
        payload["key"] = key
        sequence = audit.append_pending(
            "execution.native.trade_close.pending", payload, context
        ).sequence
        if sequence != cover_sequence + 1:
            raise RepositoryConflictError("RECON_FILL_CLOSE_ADJACENT_COVER_REQUIRED")
        outbox_pending(
            writer, self._clock, context, "PROTECTION_TRADE_CLOSE_PENDING", payload, sequence
        )
        return key

    def _trade_fill_close_checkpoint_pending(
        self, writer: WriterConnection, data: NativeTradeFillCloseData, source_sequence: int
    ) -> str:
        """Append B2 only after actual current-FULL financial/query producers."""
        self._check()
        if (
            type(writer) is not WriterConnection
            or not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(source_sequence) is not int
            or not 0 < source_sequence <= MAX_SQL_INT
        ):
            raise RepositoryConflictError("RECON_FILL_CLOSE_ACTUAL_FULL_REQUIRED")
        require_full(writer)
        encoded = _native_trade_fill_close_data_bytes(data)
        audit = AuditLog(writer, self._clock)
        audit.verify_new()
        _native_trade_close_source_reference(writer, audit, source_sequence, data.source)
        _native_trade_fill_close_reference_binding(writer, audit, data, source_sequence)
        # This typed view invokes only the unchanged common parent-reference
        # verifier. It is never encoded or admitted as a nil-fill B1 transition.
        _native_trade_close_parent_reference(
            writer, audit, _native_trade_fill_close_parent_view(data), source_sequence
        )
        image = data.image
        if self._trade_associations_pending(writer).get(image.intent_id) != image.trade_id:
            raise RepositoryConflictError("RECON_FILL_CLOSE_NATIVE_TRADE_REQUIRED")
        context = AuditContext("SYSTEM", "reconciliation.native.trade_close", image.book)
        cover_sequence = audit.append_pending(
            "protection.native.cover",
            {
                "format": "trader.native-protection-cover.v1",
                "book": image.book.value,
                "venue_id": image.venue_id.value,
                "trade_id": image.trade_id,
                "intent_id": image.intent_id,
                "boot_id": image.boot_id,
                "entry_clients": image.entry_clients,
                "financial_sha256": data.source.financial_after_sha256,
                "image_sha256": sha256(image.image).hexdigest(),
                "image_json": image.image.decode("ascii"),
            },
            context,
        ).sequence
        payload: JsonObject = {
            "format": "trader.native-trade-close-pending.v2",
            "data_json": encoded.decode("ascii"),
            "source_audit_sequence": source_sequence,
            "cover_audit_sequence": cover_sequence,
        }
        key = content_hash(payload)
        payload["key"] = key
        sequence = audit.append_pending(
            "execution.native.trade_close.pending", payload, context
        ).sequence
        if sequence != cover_sequence + 1:
            raise RepositoryConflictError("RECON_FILL_CLOSE_ADJACENT_COVER_REQUIRED")
        outbox_pending(
            writer, self._clock, context, "PROTECTION_TRADE_CLOSE_PENDING", payload, sequence
        )
        return key

    def _trade_close_pending_owned(
        self, book: RiskBook, venue_id: VenueId, *, wait_timeout_ms: int | None = None
    ) -> tuple[NativeTradeClosePending, ...]:
        """Authenticate closed B, physical rows and its real first FULL interval."""
        self._check()

        def read(writer: WriterConnection) -> tuple[NativeTradeClosePending, ...]:
            with writer.transaction():
                audit = AuditLog(writer, self._clock)
                audit.verify()
                result = _native_trade_close_pending_rows(writer, audit, book, venue_id)
                self._check()
                return result

        return self._owner.call(read, wait_timeout_ms=wait_timeout_ms)

    def _trade_close_prepared_references_pending(
        self,
        writer: WriterConnection,
        keys: tuple[str, ...],
        book: RiskBook,
        venue_id: VenueId,
        marker_sequence: int,
    ) -> tuple[NativeTradeClosePending, ...]:
        """Read the actual completed audit interval before this FULL commits.

        The callback constructs its physical receipt only AFTER COMMIT. No
        fallible extra SQL after COMMIT can erase that observed physical fact.
        """
        self._check()
        if (
            type(writer) is not WriterConnection
            or not self._owner.audit_connection_is_owned(writer)
            or not writer.transaction_active
            or type(keys) is not tuple
            or any(type(key) is not str for key in keys)
            or len(set(keys)) != len(keys)
            or type(marker_sequence) is not int
            or not 0 < marker_sequence <= MAX_SQL_INT
        ):
            raise RepositoryConflictError("RECON_CLOSE_NATIVE_FULL_REQUIRED")
        require_full(writer)
        audit = AuditLog(writer, self._clock)
        audit.verify_new()
        historical = _native_trade_close_pending_rows(writer, audit, book, venue_id)
        by_key = {item.key: item for item in historical}
        if any(key not in by_key or by_key[key].marker_sequence != marker_sequence for key in keys):
            raise RepositoryConflictError("RECON_CLOSE_PHYSICAL_REFERENCES_REQUIRED")
        return tuple(by_key[key] for key in keys)

    def _algo_pending_owned(  # noqa: C901, PLR0915 -- Keep all closed action/audit/cover/outbox/subsequent marker custody in one replay.
        self, book: RiskBook, venue_id: VenueId, *, wait_timeout_ms: int | None = None
    ) -> tuple[NativeAlgoPending, ...]:
        """Replay only original paired DATA whose real subsequent marker agrees."""
        self._check()

        def read(writer: WriterConnection) -> tuple[NativeAlgoPending, ...]:  # noqa: C901, PLR0912, PLR0915 -- Each closed action retains its complete original causal checks.
            with writer.transaction():
                audit = AuditLog(writer, self._clock)
                audit.verify()
                found: list[NativeAlgoPending] = []
                seen: set[str] = set()
                source_passes: set[str] = set()
                for sequence, action in writer.query(
                    "SELECT seq,action FROM audit_log WHERE substr(action,1,?)=? ORDER BY seq",
                    (len(_NATIVE_ALGO_PREFIX), _NATIVE_ALGO_PREFIX),
                ):
                    if type(sequence) is not int:
                        raise RepositoryConflictError("RECON_ALGO_PENDING_PREFIX_DAMAGED")
                    if action == "execution.native.algo.source_read":
                        source = _native_algo_source_read_data(audit.payload(sequence))
                        if source.native_pass_sha256 in source_passes:
                            raise RepositoryConflictError("RECON_ALGO_SOURCE_PASS_REPEATED")
                        source_passes.add(source.native_pass_sha256)
                        _native_algo_source_marker(writer, audit, sequence, source)
                        continue
                    if action not in {
                        "execution.native.algo.pending",
                        "execution.native.algo.group_pending",
                        "execution.native.algo.chain_pending",
                    }:
                        raise RepositoryConflictError("RECON_ALGO_PENDING_PREFIX_DAMAGED")
                    payload = audit.payload(sequence)
                    data: (
                        NativeAlgoCheckpoint | NativeAlgoGroupCheckpoint | NativeAlgoChainCheckpoint
                    )
                    if action == "execution.native.algo.pending":
                        data = _native_algo_pending_data(payload)
                        outbox_kind = "PROTECTION_ALGO_PENDING"
                    elif action == "execution.native.algo.group_pending":
                        data = _native_algo_group_pending_data(payload)
                        outbox_kind = "PROTECTION_ALGO_GROUP_PENDING"
                    else:
                        data = _native_algo_chain_pending_data(payload)
                        outbox_kind = "PROTECTION_ALGO_CHAIN_PENDING"
                        _native_algo_chain_source_binding(writer, audit, data)
                    if writer.query(
                        "SELECT book,actor,component FROM audit_log WHERE seq=?", (sequence,)
                    ) != [(data.image.book.value, "SYSTEM", "reconciliation.native.algo")]:
                        raise RepositoryConflictError("RECON_ALGO_PENDING_AUDIT_OWNER_CHANGED")
                    key = payload["key"]
                    if not isinstance(key, str) or key in seen:
                        raise RepositoryConflictError("RECON_ALGO_PENDING_REPEATED")
                    seen.add(key)
                    cover_sequence = payload["cover_audit_sequence"]
                    if type(cover_sequence) is not int or cover_sequence + 1 != sequence:
                        raise RepositoryConflictError("RECON_ALGO_ADJACENT_COVER_REQUIRED")
                    if (
                        type(data) is NativeAlgoChainCheckpoint
                        and data.source_read_sequence >= cover_sequence
                    ):
                        raise RepositoryConflictError("RECON_ALGO_CHAIN_SOURCE_ORDER_CHANGED")
                    _native_algo_cover_reference(writer, audit, cover_sequence, data)
                    outbox = writer.query(
                        "SELECT seq FROM event_outbox WHERE audit_seq=?", (sequence,)
                    )
                    if len(outbox) != 1 or type(outbox[0][0]) is not int:
                        raise RepositoryConflictError("RECON_ALGO_PENDING_OUTBOX_REQUIRED")
                    events = read_events(writer, after=outbox[0][0] - 1, limit=1)
                    if (
                        len(events) != 1
                        or events[0].payload != payload
                        or events[0].audit_sequence != sequence
                        or events[0].kind != outbox_kind
                    ):
                        raise RepositoryConflictError("RECON_ALGO_PENDING_OUTBOX_CHANGED")
                    markers = writer.query(
                        "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
                        ("reconciliation.native.full_pass", sequence),
                    )
                    if len(markers) != 1 or type(markers[0][0]) is not int:
                        raise RepositoryConflictError("RECON_ALGO_FINALIZED_MARKER_REQUIRED")
                    marker = audit.payload(markers[0][0])
                    if writer.query(
                        "SELECT book,actor,component FROM audit_log WHERE seq=?", (markers[0][0],)
                    ) != [(data.image.book.value, "SYSTEM", "reconciliation.native.publication")]:
                        raise RepositoryConflictError("RECON_ALGO_MARKER_AUDIT_OWNER_CHANGED")
                    if (
                        set(marker)
                        != {
                            "format",
                            "native_pass_sha256",
                            "financial_before_sha256",
                            "financial_after_sha256",
                            "position_absence_effects",
                        }
                        or marker["format"] != "trader.native-reconciliation-publication.v1"
                        or marker["native_pass_sha256"] != data.native_pass_sha256
                        or marker["financial_before_sha256"] != data.financial_before_sha256
                        or marker["financial_after_sha256"] != data.financial_after_sha256
                        or type(marker["position_absence_effects"]) is not list
                    ):
                        raise RepositoryConflictError("RECON_ALGO_FINALIZED_MARKER_CHANGED")
                    if (
                        type(data) is NativeAlgoChainCheckpoint
                        and writer.query(
                            "SELECT seq FROM audit_log WHERE action=? "
                            "AND seq>? ORDER BY seq LIMIT 1",
                            ("reconciliation.native.full_pass", data.source_read_sequence),
                        )
                        != markers
                    ):
                        raise RepositoryConflictError("RECON_ALGO_CHAIN_SOURCE_INTERVAL_CHANGED")
                    if data.image.book is book and data.image.venue_id is venue_id:
                        found.append(NativeAlgoPending(key, data, sequence, markers[0][0]))
                self._check()
                return tuple(found)

        return self._owner.call(read, wait_timeout_ms=wait_timeout_ms)

    def _protection_adjustment_owned(
        self,
        image: NativeProtectionImage,
        before: TradeRecord,
        evidence: TradeCommandEvidence,
        moved: TradeRecord,
        deadline_ns: int,
        expected_financial: str,
        *,
        abort_check: Callable[[], None],
    ) -> str:
        """Keep a prepared transition, never a claim that its stop was installed.

        The service authenticates the original decision context. This native
        boundary independently replays the command and binds the preceding
        durable cover. An unresolved prepared row deliberately refuses the
        ordinary cover reader until its complete transition replay is available.
        """
        self._check()
        if (
            type(image) is not NativeProtectionImage
            or type(before) is not TradeRecord
            or type(evidence) is not TradeCommandEvidence
            or type(moved) is not TradeRecord
            or evidence.action is not TradeAction.ADJUST
            or type(deadline_ns) is not int
            or deadline_ns <= evidence.observed_mono_ns
            or before.trade_id != image.trade_id
            or moved.trade_id != before.trade_id
            or before.scope.book is not image.book
            or before.scope.venue_id is not image.venue_id
            or before.entry_client_ids != image.entry_clients
            or before.filled_quantity != image.filled_quantity
        ):
            raise RepositoryConflictError("RECON_PROTECTION_ADJUSTMENT_BINDING_CHANGED")
        replayed, _ = trade_step(before, evidence)
        if replayed != moved:
            raise RepositoryConflictError("RECON_PROTECTION_ADJUSTMENT_REPLAY_CHANGED")
        before_json = TypeAdapter(TradeRecord).dump_json(before).decode("ascii")
        evidence_json = TypeAdapter(TradeCommandEvidence).dump_json(evidence).decode("ascii")
        moved_json = TypeAdapter(TradeRecord).dump_json(moved).decode("ascii")
        image_body = loads_strict(image.image)
        if (
            not isinstance(image_body, dict)
            or canonical_bytes(image_body) != image.image
            or canonical_bytes(image_body.get("trade"))
            != canonical_bytes(loads_strict(before_json.encode("ascii")))
        ):
            raise RepositoryConflictError("RECON_PROTECTION_ADJUSTMENT_IMAGE_CHANGED")

        def write(writer: WriterConnection) -> str:
            self._check()
            abort_check()
            snapshots = self._protection_snapshots_pending(
                writer, image.book, image.venue_id, expected_financial
            )
            with writer.transaction():
                previous = next(
                    (item for item in snapshots if item.trade_id == image.trade_id), None
                )
                if (
                    previous is None
                    or previous.image != image.image
                    or previous.intent_id != image.intent_id
                    or previous.boot_id != image.boot_id
                ):
                    raise RepositoryConflictError("RECON_PROTECTION_ADJUSTMENT_PREFIX_REQUIRED")
                payload = {
                    "format": "trader.native-protection-adjustment.v1",
                    "book": image.book.value,
                    "venue_id": image.venue_id.value,
                    "trade_id": image.trade_id,
                    "intent_id": image.intent_id,
                    "boot_id": image.boot_id,
                    "financial_sha256": expected_financial,
                    "before_image_sha256": sha256(image.image).hexdigest(),
                    "before_json": before_json,
                    "evidence_json": evidence_json,
                    "moved_json": moved_json,
                    "deadline_ns": deadline_ns,
                }
                digest = sha256(canonical_bytes(payload)).hexdigest()
                AuditLog(writer, self._clock).append_pending(
                    "protection.native.adjustment",
                    payload,
                    AuditContext("SYSTEM", "protection.adjustment.prepared", image.book),
                )
                abort_check()
                self._check()
                return digest

        result = self._owner.call(write)
        self._check()
        return result

    def protection_snapshots(
        self, book: RiskBook, venue_id: VenueId, expected_financial: str
    ) -> tuple[NativeProtectionSnapshot, ...]:
        """Read complete audit-verified images; old boot metadata is historical DATA."""
        self._check()

        def read(writer: WriterConnection) -> tuple[NativeProtectionSnapshot, ...]:
            return self._protection_snapshots_pending(writer, book, venue_id, expected_financial)

        result = self._owner.call(read, wait_timeout_ms=self._timeout_ms)
        self._check()
        return result

    def _protection_snapshots_owned(
        self, book: RiskBook, venue_id: VenueId, expected_financial: str
    ) -> tuple[NativeProtectionSnapshot, ...]:
        """Whole original reader for the retained worker, not a new public wait budget."""
        self._check()
        result = self._owner.call(
            lambda writer: self._protection_snapshots_pending(
                writer, book, venue_id, expected_financial
            )
        )
        self._check()
        return result

    def _protection_transition_history_owned(
        self, book: RiskBook, venue_id: VenueId, expected_financial: str
    ) -> tuple[NativeProtectionSnapshot, ...]:
        """Historical transition DATA; unresolved preparation never proves a cover."""
        self._check()
        result = self._owner.call(
            lambda writer: self._protection_snapshots_pending(
                writer, book, venue_id, expected_financial, allow_prepared=True
            )
        )
        self._check()
        return result

    def _protection_snapshots_pending(  # noqa: C901, PLR0912, PLR0915 -- Replay the ordered native cover/adjustment prefix in one pass.
        self,
        writer: WriterConnection,
        book: RiskBook,
        venue_id: VenueId,
        expected_financial: str,
        *,
        allow_prepared: bool = False,
    ) -> tuple[NativeProtectionSnapshot, ...]:
        self._check()
        if self._owner._writer is not writer:  # noqa: SLF001 -- Exact native owner connection, never a caller substitute.
            raise RepositoryConflictError("RECON_PROTECTION_NATIVE_WRITER_REQUIRED")
        self._intents.ownership_snapshot(book, expected_financial)
        with writer.transaction():
            audit = AuditLog(writer, self._clock)
            audit.verify()
            found: dict[str, NativeProtectionSnapshot] = {}
            prepared: dict[str, NativeProtectionAdjustment] = {}
            for action, payload in audit.rows_with_prefix("protection.native."):
                if action == "protection.native.adjustment":
                    if (
                        set(payload)
                        != {
                            "format",
                            "book",
                            "venue_id",
                            "trade_id",
                            "intent_id",
                            "boot_id",
                            "financial_sha256",
                            "before_image_sha256",
                            "before_json",
                            "evidence_json",
                            "moved_json",
                            "deadline_ns",
                        }
                        or payload["format"] != "trader.native-protection-adjustment.v1"
                    ):
                        raise RepositoryConflictError("RECON_ADJUSTMENT_PREFIX_DAMAGED")
                    raw_scope = payload["book"], payload["venue_id"]
                    financial = payload["financial_sha256"]
                    if (
                        any(type(value) is not str for value in raw_scope)
                        or type(financial) is not str
                        or len(financial) != _SHA256_HEX_LENGTH
                        or any(char not in "0123456789abcdef" for char in financial)
                    ):
                        raise RepositoryConflictError("RECON_ADJUSTMENT_FIELDS_CHANGED")
                    if not isinstance(raw_scope[0], str) or not isinstance(raw_scope[1], str):
                        raise RepositoryConflictError("RECON_ADJUSTMENT_FIELDS_CHANGED")
                    scope_book, scope_venue = RiskBook(raw_scope[0]), VenueId(raw_scope[1])
                    if scope_book is not book or scope_venue is not venue_id:
                        # Other venues do not donate lineage, but malformed
                        # records anywhere in this native prefix remain damage.
                        for field in (
                            "trade_id",
                            "intent_id",
                            "boot_id",
                            "before_image_sha256",
                            "before_json",
                            "evidence_json",
                            "moved_json",
                        ):
                            if type(payload[field]) is not str:
                                raise RepositoryConflictError("RECON_ADJUSTMENT_FIELDS_CHANGED")
                        raw_before = payload["before_json"]
                        raw_evidence = payload["evidence_json"]
                        raw_moved = payload["moved_json"]
                        if not (
                            isinstance(raw_before, str)
                            and isinstance(raw_evidence, str)
                            and isinstance(raw_moved, str)
                            and type(payload["deadline_ns"]) is int
                        ):
                            raise RepositoryConflictError("RECON_ADJUSTMENT_FIELDS_CHANGED")
                        foreign_before = TypeAdapter(TradeRecord).validate_json(
                            raw_before, strict=True
                        )
                        foreign_evidence = TypeAdapter(TradeCommandEvidence).validate_json(
                            raw_evidence, strict=True
                        )
                        foreign_moved = TypeAdapter(TradeRecord).validate_json(
                            raw_moved, strict=True
                        )
                        if (
                            foreign_evidence.action is not TradeAction.ADJUST
                            or trade_step(foreign_before, foreign_evidence)[0] != foreign_moved
                            or TypeAdapter(TradeRecord).dump_json(foreign_before).decode("ascii")
                            != raw_before
                            or TypeAdapter(TradeCommandEvidence)
                            .dump_json(foreign_evidence)
                            .decode("ascii")
                            != raw_evidence
                            or TypeAdapter(TradeRecord).dump_json(foreign_moved).decode("ascii")
                            != raw_moved
                        ):
                            raise RepositoryConflictError("RECON_ADJUSTMENT_REPLAY_CHANGED")
                        continue
                    identity = payload["trade_id"]
                    if type(identity) is not str or identity in prepared:
                        raise RepositoryConflictError("RECON_ADJUSTMENT_PREFIX_DAMAGED")
                    previous = found.get(identity)
                    if (
                        previous is None
                        or payload["intent_id"] != previous.intent_id
                        or payload["boot_id"] != previous.boot_id
                        or payload["before_image_sha256"] != sha256(previous.image).hexdigest()
                    ):
                        raise RepositoryConflictError("RECON_ADJUSTMENT_PREFIX_CHANGED")
                    before_json, evidence_json, moved_json = (
                        payload["before_json"],
                        payload["evidence_json"],
                        payload["moved_json"],
                    )
                    deadline = payload["deadline_ns"]
                    if (
                        type(before_json) is not str
                        or type(evidence_json) is not str
                        or type(moved_json) is not str
                        or type(deadline) is not int
                    ):
                        raise RepositoryConflictError("RECON_ADJUSTMENT_FIELDS_CHANGED")
                    before = TypeAdapter(TradeRecord).validate_json(before_json, strict=True)
                    evidence = TypeAdapter(TradeCommandEvidence).validate_json(
                        evidence_json, strict=True
                    )
                    moved = TypeAdapter(TradeRecord).validate_json(moved_json, strict=True)
                    prior_body = loads_strict(previous.image)
                    if not isinstance(prior_body, dict):
                        raise RepositoryConflictError("RECON_ADJUSTMENT_IMAGE_CHANGED")
                    if (
                        TypeAdapter(TradeRecord).dump_json(before).decode("ascii") != before_json
                        or TypeAdapter(TradeCommandEvidence).dump_json(evidence).decode("ascii")
                        != evidence_json
                        or TypeAdapter(TradeRecord).dump_json(moved).decode("ascii") != moved_json
                        or canonical_bytes(prior_body.get("trade"))
                        != canonical_bytes(loads_strict(before_json.encode("ascii")))
                        or evidence.action is not TradeAction.ADJUST
                        or trade_step(before, evidence)[0] != moved
                        or deadline <= evidence.observed_mono_ns
                    ):
                        raise RepositoryConflictError("RECON_ADJUSTMENT_REPLAY_CHANGED")
                    prepared[identity] = NativeProtectionAdjustment(
                        before, evidence, moved, deadline, previous.image
                    )
                    continue
                if action != "protection.native.cover" or set(payload) != {
                    "format",
                    "book",
                    "venue_id",
                    "trade_id",
                    "intent_id",
                    "boot_id",
                    "entry_clients",
                    "financial_sha256",
                    "image_sha256",
                    "image_json",
                }:
                    raise RepositoryConflictError("RECON_PROTECTION_PREFIX_DAMAGED")
                if payload["format"] != "trader.native-protection-cover.v1":
                    raise RepositoryConflictError("RECON_PROTECTION_FORMAT_REFUSED")
                raw_book, raw_venue = payload["book"], payload["venue_id"]
                trade_id, intent_id = payload["trade_id"], payload["intent_id"]
                boot_id, image_json = payload["boot_id"], payload["image_json"]
                financial = payload["financial_sha256"]
                if any(
                    type(value) is not str
                    for value in (
                        raw_book,
                        raw_venue,
                        trade_id,
                        intent_id,
                        boot_id,
                        image_json,
                        financial,
                    )
                ):
                    raise RepositoryConflictError("RECON_PROTECTION_FIELDS_REFUSED")
                # The exact type guards above are repeated as narrowing rather
                # than permitting a coercion of persisted field types.
                if not (
                    isinstance(raw_book, str)
                    and isinstance(raw_venue, str)
                    and isinstance(trade_id, str)
                    and isinstance(intent_id, str)
                    and isinstance(boot_id, str)
                    and isinstance(image_json, str)
                    and isinstance(financial, str)
                ):
                    raise RepositoryConflictError("RECON_PROTECTION_FIELDS_REFUSED")
                scope_book, scope_venue = RiskBook(raw_book), VenueId(raw_venue)
                encoded = image_json.encode("ascii")
                if (
                    not boot_id
                    or not trade_id.startswith("trd_")
                    or canonical_bytes(loads_strict(encoded)) != encoded
                    or sha256(encoded).hexdigest() != payload["image_sha256"]
                ):
                    raise RepositoryConflictError("RECON_PROTECTION_IMAGE_CHANGED")
                if scope_book is book and scope_venue is venue_id:
                    previous = found.get(trade_id)
                    history = () if previous is None else previous.adjustments
                    transition = prepared.pop(trade_id, None)
                    if transition is not None:
                        body = loads_strict(encoded)
                        if not isinstance(body, dict):
                            raise RepositoryConflictError("RECON_ADJUSTMENT_IMAGE_CHANGED")
                        current = TypeAdapter(TradeRecord).validate_json(
                            canonical_bytes(body.get("trade")), strict=True
                        )
                        before = transition.before
                        if (
                            current.stop not in (before.stop, transition.moved.stop)
                            or current.protection_deadline_mono_ns != transition.deadline_ns
                            or (
                                current.trade_id,
                                current.scope,
                                current.key,
                                current.family,
                                current.entry_client_id,
                                current.entry_client_ids,
                                current.entry_side,
                                current.reference_price,
                                current.filled_quantity,
                                current.fill_ids,
                                current.first_fill_mono_ns,
                            )
                            != (
                                before.trade_id,
                                before.scope,
                                before.key,
                                before.family,
                                before.entry_client_id,
                                before.entry_client_ids,
                                before.entry_side,
                                before.reference_price,
                                before.filled_quantity,
                                before.fill_ids,
                                before.first_fill_mono_ns,
                            )
                        ):
                            raise RepositoryConflictError("RECON_ADJUSTMENT_RESULT_CHANGED")
                        history = (*history, transition)
                    found[trade_id] = NativeProtectionSnapshot(
                        trade_id, intent_id, boot_id, encoded, financial, history
                    )
            if prepared and not allow_prepared:
                raise RepositoryConflictError("RECON_ADJUSTMENT_PREPARED_UNCONFIRMED")
            for identity, transition in prepared.items():
                previous = found[identity]
                found[identity] = NativeProtectionSnapshot(
                    previous.trade_id,
                    previous.intent_id,
                    previous.boot_id,
                    previous.image,
                    previous.financial_sha256,
                    (*previous.adjustments, transition),
                )
            self._check()
            return tuple(found[key] for key in sorted(found))

    def checkpoint(
        self, book: RiskBook, venue_id: VenueId, *, expected_audit: AuditHead
    ) -> ReconLocalState | None:
        """Read the verified complete checkpoint; absence remains explicit None."""
        if type(book) is not RiskBook or type(venue_id) is not VenueId:
            raise ValueError("RECON_NATIVE_SCOPE_REQUIRED")
        self._check()

        def read(writer: WriterConnection) -> ReconLocalState | None:
            self._check()
            with writer.transaction():
                state = self._checkpoint_read_pending(writer, book, venue_id)
                if AuditLog(writer, self._clock).head() != expected_audit:
                    raise RepositoryConflictError("RECON_CHECKPOINT_OBSERVATION_CHANGED")
                return state

        state = self._owner.call(read, wait_timeout_ms=self._timeout_ms)
        self._check()
        return state

    def _checkpoint_owned(
        self, book: RiskBook, venue_id: VenueId, *, expected_audit: AuditHead
    ) -> ReconLocalState | None:
        """Keep the whole verified checkpoint read owned after observer departure."""
        if type(book) is not RiskBook or type(venue_id) is not VenueId:
            raise ValueError("RECON_NATIVE_SCOPE_REQUIRED")
        self._check()

        def read(writer: WriterConnection) -> ReconLocalState | None:
            self._check()
            with writer.transaction():
                state = self._checkpoint_read_pending(writer, book, venue_id)
                if AuditLog(writer, self._clock).head() != expected_audit:
                    raise RepositoryConflictError("RECON_CHECKPOINT_OBSERVATION_CHANGED")
                return state

        result = self._owner.call(read)
        self._check()
        return result

    def _checkpoint_pending(
        self,
        writer: WriterConnection,
        state: ReconLocalState,
        previous: str | None,
    ) -> str:
        """Persist complete adopted DATA inside the owning native transaction.

        The service checks the actual pass receipt and OMS/financial effects
        before calling this internal metadata act. It grants no restoration.
        """
        self._check()
        encoded = encode_local_state(state)
        current = self._checkpoint_read_pending(writer, state.book, state.venue_id)
        actual = None if current is None else sha256(encode_local_state(current)).hexdigest()
        digest = sha256(encoded).hexdigest()
        if actual != previous:
            raise RepositoryConflictError("RECON_CHECKPOINT_PREDECESSOR_CHANGED")
        if actual == digest:
            return digest
        AuditLog(writer, self._clock).append_pending(
            "recon.native.snapshot",
            {
                "format": "trader.native-recon-state.v1",
                "book": state.book.value,
                "venue_id": state.venue_id.value,
                "previous_sha256": previous,
                "state_sha256": digest,
                "state_json": encoded.decode("ascii"),
            },
            AuditContext("SYSTEM", "reconciliation.adopt", state.book),
        )
        return digest

    def _checkpoint_read_pending(
        self, writer: WriterConnection, book: RiskBook, venue_id: VenueId
    ) -> ReconLocalState | None:
        """Replay exact complete snapshots; corruption never creates an empty state."""
        audit = AuditLog(writer, self._clock)
        audit.verify()
        current: ReconLocalState | None = None
        previous: str | None = None
        for action, payload in audit.rows_with_prefix("recon.native."):
            if action != "recon.native.snapshot" or set(payload) != {
                "format",
                "book",
                "venue_id",
                "previous_sha256",
                "state_sha256",
                "state_json",
            }:
                raise RepositoryConflictError("RECON_CHECKPOINT_FORMAT_REFUSED")
            if payload["format"] != "trader.native-recon-state.v1":
                raise RepositoryConflictError("RECON_CHECKPOINT_FORMAT_REFUSED")
            raw_book, raw_venue = payload["book"], payload["venue_id"]
            if type(raw_book) is not str or type(raw_venue) is not str:
                raise RepositoryConflictError("RECON_CHECKPOINT_SCOPE_REFUSED")
            scope_book, scope_venue = RiskBook(raw_book), VenueId(raw_venue)
            body = payload["state_json"]
            if type(body) is not str:
                raise RepositoryConflictError("RECON_CHECKPOINT_BODY_REFUSED")
            encoded = body.encode("ascii")
            state = decode_local_state(encoded)
            digest = sha256(encoded).hexdigest()
            if (
                state.book is not scope_book
                or state.venue_id is not scope_venue
                or payload["state_sha256"] != digest
            ):
                raise RepositoryConflictError("RECON_CHECKPOINT_BINDING_CHANGED")
            if state.book is not book or state.venue_id is not venue_id:
                continue
            if payload["previous_sha256"] != previous:
                raise RepositoryConflictError("RECON_CHECKPOINT_CHAIN_CHANGED")
            current, previous = state, digest
        return current


_STATE_CODEC = TypeAdapter(ReconLocalState)


def encode_local_state(state: ReconLocalState) -> bytes:
    """Exact closed DATA codec, including original stop/algo/quarantine fields.

    This function never reconstructs missing protection from a partial SQL row.
    Encoding does not grant adoption or restoration authority.
    """
    if type(state) is not ReconLocalState:
        raise TypeError("RECON_LOCAL_STATE_REQUIRED")
    return canonical_bytes(loads_strict(_STATE_CODEC.dump_json(state)))


def decode_local_state(data: bytes) -> ReconLocalState:
    """Reject unknown, missing, coerced and noncanonical persisted fields."""
    if type(data) is not bytes:
        raise TypeError("RECON_LOCAL_BYTES_REQUIRED")
    if canonical_bytes(loads_strict(data)) != data:
        raise RepositoryConflictError("RECON_LOCAL_NONCANONICAL")
    state = _STATE_CODEC.validate_json(data, strict=True)
    if encode_local_state(state) != data:
        raise RepositoryConflictError("RECON_LOCAL_FIELDS_OR_COERCION_CHANGED")
    return state


_ORDER_EVIDENCE_CODEC = TypeAdapter(OrderEvidence)
_NATIVE_ALGO_CODEC = TypeAdapter(NativeAlgoCheckpoint)
_NATIVE_ALGO_GROUP_CODEC = TypeAdapter(NativeAlgoGroupCheckpoint)
_NATIVE_ALGO_CHAIN_CODEC = TypeAdapter(NativeAlgoChainCheckpoint)
_NATIVE_ALGO_SOURCE_CODEC = TypeAdapter(NativeAlgoSourceRead)
_NATIVE_ALGO_SELECTION_LENGTH = 4


def _native_algo_checkpoint_bytes(data: NativeAlgoCheckpoint) -> bytes:
    """Strict complete DATA codec; the original Source authenticates its selection."""
    image, previous = data.image, data.previous
    before, after, evidence, effects = data.selected
    for digest in (
        data.native_pass_sha256,
        data.financial_before_sha256,
        data.financial_after_sha256,
    ):
        if (
            type(digest) is not str
            or len(digest) != _SHA256_HEX_LENGTH
            or any(char not in "0123456789abcdef" for char in digest)
        ):
            raise RepositoryConflictError("RECON_ALGO_HASH_REQUIRED")
    old_body, new_body = loads_strict(previous.image), loads_strict(image.image)
    if not isinstance(old_body, dict) or not isinstance(new_body, dict):
        raise RepositoryConflictError("RECON_ALGO_COMPLETE_COVER_REQUIRED")
    if (
        canonical_bytes(old_body) != previous.image
        or canonical_bytes(new_body) != image.image
        or (previous.trade_id, previous.intent_id, previous.boot_id)
        != (image.trade_id, image.intent_id, image.boot_id)
        or type(before) is not AlgoRecord
        or type(after) is not AlgoRecord
        or type(evidence) is not AlgoEvidence
        or type(effects) is not tuple
        or any(type(effect) is not AlgoEffect for effect in effects)
        or (before.scope, before.key, before.family, before.client_id)
        != (after.scope, after.key, after.family, after.client_id)
        or (evidence.scope, evidence.key, evidence.family, evidence.client_id)
        != (before.scope, before.key, before.family, before.client_id)
        or (image.book, image.venue_id) != (before.scope.book, before.scope.venue_id)
        or before.request.dispatch_key.intent_id != image.intent_id
        or before.entry_client_id not in image.entry_clients
    ):
        raise RepositoryConflictError("RECON_ALGO_SELECTION_OR_COVER_CHANGED")
    _native_algo_image_delta(old_body, new_body, before, after)
    trade = TypeAdapter(TradeRecord).validate_json(
        canonical_bytes(new_body.get("trade")), strict=True
    )
    binding = new_body.get("binding")
    if (
        not isinstance(binding, dict)
        or binding.get("intent_id") != image.intent_id
        or trade.trade_id != image.trade_id
        or trade.scope != before.scope
        or trade.entry_client_ids != image.entry_clients
        or trade.filled_quantity != image.filled_quantity
        or image.filled_quantity <= 0
    ):
        raise RepositoryConflictError("RECON_ALGO_ENTRY_CHANGED")
    encoded = canonical_bytes(loads_strict(_NATIVE_ALGO_CODEC.dump_json(data, warnings="error")))
    parsed = _NATIVE_ALGO_CODEC.validate_json(encoded, strict=True)
    if canonical_bytes(loads_strict(_NATIVE_ALGO_CODEC.dump_json(parsed))) != encoded:
        raise RepositoryConflictError("RECON_ALGO_FIELDS_OR_COERCION_CHANGED")
    return encoded


def _native_algo_image_delta(
    old_body: Mapping[str, object],
    new_body: Mapping[str, object],
    before: AlgoRecord,
    after: AlgoRecord,
) -> None:
    """Derive the unique original slot from complete images, never an index claim."""
    old_retired, new_retired = old_body.get("retired"), new_body.get("retired")
    if type(old_retired) is not list or type(new_retired) is not list:
        raise RepositoryConflictError("RECON_ALGO_RETIRED_IMAGE_REQUIRED")
    codec = TypeAdapter(AlgoRecord)
    identity = before.scope, before.key, before.family, before.client_id
    slots: list[tuple[int | None, AlgoRecord]] = []
    for index, raw in [(None, old_body.get("algo")), *enumerate(old_retired)]:
        if raw is None and index is None:
            continue
        record = codec.validate_json(canonical_bytes(raw), strict=True)
        if (record.scope, record.key, record.family, record.client_id) == identity:
            slots.append((index, record))
    if len(slots) != 1 or slots[0][1] != before:
        raise RepositoryConflictError("RECON_ALGO_ORIGINAL_SLOT_REQUIRED")
    slot = slots[0][0]
    expected = dict(new_body)
    before_json = canonical_bytes(loads_strict(codec.dump_json(before)))
    after_json = canonical_bytes(loads_strict(codec.dump_json(after)))
    if slot is None:
        original, successor = old_body.get("algo"), new_body.get("algo")
        expected["algo"] = original
    else:
        if len(old_retired) != len(new_retired) or not 0 <= slot < len(new_retired):
            raise RepositoryConflictError("RECON_ALGO_RETIRED_SLOT_CHANGED")
        original, successor = old_retired[slot], new_retired[slot]
        restored = list(new_retired)
        restored[slot] = original
        expected["retired"] = restored
    if (
        canonical_bytes(original) != before_json
        or canonical_bytes(successor) != after_json
        or canonical_bytes(expected) != canonical_bytes(old_body)
    ):
        raise RepositoryConflictError("RECON_ALGO_SELECTION_OR_COVER_CHANGED")


def _native_algo_group_checkpoint_bytes(  # noqa: C901, PLR0912 -- Bind every ordered original selection to the same complete original image and one successor.
    data: NativeAlgoGroupCheckpoint,
) -> bytes:
    if type(data) is not NativeAlgoGroupCheckpoint or len(data.selections) <= 1:
        raise RepositoryConflictError("RECON_ALGO_GROUP_REQUIRED")
    previous, image = data.previous, data.image
    old_body, new_body = loads_strict(previous.image), loads_strict(image.image)
    if not isinstance(old_body, dict) or not isinstance(new_body, dict):
        raise RepositoryConflictError("RECON_ALGO_COMPLETE_COVER_REQUIRED")
    retired = old_body.get("retired")
    if type(retired) is not list:
        raise RepositoryConflictError("RECON_ALGO_RETIRED_IMAGE_REQUIRED")
    expected = dict(old_body)
    expected_retired = list(retired)
    expected["retired"] = expected_retired
    slots: set[int | None] = set()
    codec = TypeAdapter(AlgoRecord)
    for selected in data.selections:
        if type(selected) is not tuple or len(selected) != _NATIVE_ALGO_SELECTION_LENGTH:
            raise RepositoryConflictError("RECON_ALGO_GROUP_SELECTION_REQUIRED")
        before, after, _evidence, _effects = selected
        identity = before.scope, before.key, before.family, before.client_id
        originals: list[tuple[int | None, AlgoRecord]] = []
        for index, raw in [(None, old_body.get("algo")), *enumerate(retired)]:
            if raw is None and index is None:
                continue
            record = codec.validate_json(canonical_bytes(raw), strict=True)
            if (record.scope, record.key, record.family, record.client_id) == identity:
                originals.append((index, record))
        if len(originals) != 1 or originals[0][1] != before or originals[0][0] in slots:
            raise RepositoryConflictError("RECON_ALGO_GROUP_ORIGINAL_SLOT_REQUIRED")
        slot = originals[0][0]
        slots.add(slot)
        replacement = loads_strict(codec.dump_json(after))
        single_body = dict(old_body)
        if slot is None:
            single_body["algo"] = replacement
            expected["algo"] = replacement
        else:
            single_retired = list(retired)
            single_retired[slot] = replacement
            single_body["retired"] = single_retired
            expected_retired[slot] = replacement
        # Reuse the exact original closed single-selection DATA validator.
        # No reducer, shadow actor, checkpoint or authority is created here.
        _native_algo_checkpoint_bytes(
            NativeAlgoCheckpoint(
                previous,
                replace(image, image=canonical_bytes(single_body)),
                selected,
                data.native_pass_sha256,
                data.financial_before_sha256,
                data.financial_after_sha256,
            )
        )
    if canonical_bytes(expected) != image.image:
        raise RepositoryConflictError("RECON_ALGO_GROUP_COMPLETE_IMAGE_CHANGED")
    encoded = canonical_bytes(
        loads_strict(_NATIVE_ALGO_GROUP_CODEC.dump_json(data, warnings="error"))
    )
    parsed = _NATIVE_ALGO_GROUP_CODEC.validate_json(encoded, strict=True)
    if canonical_bytes(loads_strict(_NATIVE_ALGO_GROUP_CODEC.dump_json(parsed))) != encoded:
        raise RepositoryConflictError("RECON_ALGO_GROUP_FIELDS_OR_COERCION_CHANGED")
    return encoded


def _native_algo_source_read_bytes(data: NativeAlgoSourceRead) -> bytes:
    for digest in (
        data.native_pass_sha256,
        data.financial_before_sha256,
        data.financial_after_sha256,
    ):
        if (
            type(digest) is not str
            or len(digest) != _SHA256_HEX_LENGTH
            or any(char not in "0123456789abcdef" for char in digest)
        ):
            raise RepositoryConflictError("RECON_ALGO_SOURCE_HASH_REQUIRED")
    if (
        type(data.publication_json) is not bytes
        or sha256(data.publication_json).hexdigest() != data.native_pass_sha256
    ):
        raise RepositoryConflictError("RECON_ALGO_SOURCE_PREPARED_BYTES_CHANGED")
    # These are EXACT original _recon_bytes bytes, not sorted/re-encoded JSON.
    # Decode only ReadSet, never construct/replay ReconPublicationData/compare.
    body = loads_strict(data.publication_json)
    if (
        not isinstance(body, dict)
        or set(body)
        != {
            "financial_before",
            "local",
            "read",
            "policy",
            "verdicts",
            "orders",
            "fills",
            "ledger_before",
            "ledger_after",
            "lifecycle",
        }
        or body["financial_before"] != data.financial_before_sha256
    ):
        raise RepositoryConflictError("RECON_ALGO_SOURCE_PUBLICATION_FIELDS_CHANGED")
    read = TypeAdapter(ReadSet).validate_json(canonical_bytes(body["read"]), strict=True)
    if (read.book, read.venue_id) != (data.book, data.venue_id) or not read.full:
        raise RepositoryConflictError("RECON_ALGO_SOURCE_READ_SCOPE_CHANGED")
    encoded = canonical_bytes(
        loads_strict(_NATIVE_ALGO_SOURCE_CODEC.dump_json(data, warnings="error"))
    )
    parsed = _NATIVE_ALGO_SOURCE_CODEC.validate_json(encoded, strict=True)
    if canonical_bytes(loads_strict(_NATIVE_ALGO_SOURCE_CODEC.dump_json(parsed))) != encoded:
        raise RepositoryConflictError("RECON_ALGO_SOURCE_FIELDS_OR_COERCION_CHANGED")
    return encoded


def _native_algo_source_read_data(payload: Mapping[str, object]) -> NativeAlgoSourceRead:
    if (
        set(payload) != {"format", "data_json", "key"}
        or payload["format"] != "trader.native-recon-algo-source-read.v1"
        or type(payload["data_json"]) is not str
        or payload["key"]
        != content_hash({key: value for key, value in payload.items() if key != "key"})
    ):
        raise RepositoryConflictError("RECON_ALGO_SOURCE_RECORD_CHANGED")
    body = payload["data_json"]
    if not isinstance(body, str):
        raise RepositoryConflictError("RECON_ALGO_SOURCE_RECORD_CHANGED")
    data = _NATIVE_ALGO_SOURCE_CODEC.validate_json(body, strict=True)
    if _native_algo_source_read_bytes(data) != body.encode("ascii"):
        raise RepositoryConflictError("RECON_ALGO_SOURCE_RECORD_CHANGED")
    return data


def _native_algo_chain_checkpoint_bytes(  # noqa: C901, PLR0912, PLR0915 -- Sequential same-target steps and distinct original targets form one complete strict image.
    data: NativeAlgoChainCheckpoint,
) -> bytes:
    if (
        type(data) is not NativeAlgoChainCheckpoint
        or type(data.source_read_sequence) is not int
        or not 0 < data.source_read_sequence <= (1 << 63) - 1
        or not data.targets
        or not any(target.child is not None for target in data.targets)
    ):
        raise RepositoryConflictError("RECON_ALGO_CHAIN_REQUIRED")
    old = loads_strict(data.previous.image)
    if not isinstance(old, dict) or type(old.get("retired")) is not list:
        raise RepositoryConflictError("RECON_ALGO_CHAIN_IMAGE_REQUIRED")
    retired = old["retired"]
    if not isinstance(retired, list):
        raise RepositoryConflictError("RECON_ALGO_CHAIN_IMAGE_REQUIRED")
    expected = dict(old)
    expected_retired = list(retired)
    expected["retired"] = expected_retired
    codec = TypeAdapter(AlgoRecord)
    seen: set[int | None] = set()
    for target in data.targets:
        before, parent_after, _evidence, _effects = target.parent
        identity = before.scope, before.key, before.family, before.client_id
        found: list[tuple[int | None, AlgoRecord]] = []
        for slot, raw in [(None, old.get("algo")), *enumerate(retired)]:
            if raw is None and slot is None:
                continue
            record = codec.validate_json(canonical_bytes(raw), strict=True)
            if (record.scope, record.key, record.family, record.client_id) == identity:
                found.append((slot, record))
        if len(found) != 1 or found[0][1] != before or found[0][0] in seen:
            raise RepositoryConflictError("RECON_ALGO_CHAIN_ORIGINAL_TARGET_REQUIRED")
        slot = found[0][0]
        seen.add(slot)
        parent_body = dict(old)
        parent_json = loads_strict(codec.dump_json(parent_after))
        if slot is None:
            parent_body["algo"] = parent_json
        else:
            parent_retired = list(retired)
            parent_retired[slot] = parent_json
            parent_body["retired"] = parent_retired
        _native_algo_checkpoint_bytes(
            NativeAlgoCheckpoint(
                data.previous,
                replace(data.image, image=canonical_bytes(parent_body)),
                target.parent,
                data.native_pass_sha256,
                data.financial_before_sha256,
                data.financial_after_sha256,
            )
        )
        final = parent_after
        child = target.child
        if child is not None:
            result = child.evidence.result
            row = None if result is None else result.snapshot
            if (
                child.before != parent_after
                or type(child.evidence) is not AlgoEngineEvidence
                or child.evidence.source is not EvidenceSource.QUERY
                or child.evidence.event is not None
                or child.packet_kind not in {"orders", "all_orders"}
                or (
                    child.evidence.scope,
                    child.evidence.key,
                    child.evidence.family,
                    child.evidence.client_id,
                )
                != identity
                or parent_after.child_order_id is None
                or type(row) is not VenueOrder
                or row.order_id != parent_after.child_order_id
                or (row.scope, row.key, row.family) != (before.scope, before.key, before.family)
                or type(child.effects) is not tuple
                or any(type(effect) is not AlgoEffect for effect in child.effects)
            ):
                raise RepositoryConflictError("RECON_ALGO_CHAIN_CHILD_BINDING_CHANGED")
            mutable = {
                "engine_cumulative_quantity",
                "engine_last_source",
                "engine_last_exchange_ms",
                "engine_last_observed_mono_ns",
                "state",
                "pending_op",
                "cancel_read_due_mono_ns",
                "last_observed_mono_ns",
                "expired_observed_mono_ns",
            }
            if any(
                getattr(child.before, name) != getattr(child.after, name)
                for name in child.before.__dataclass_fields__
                if name not in mutable
            ):
                raise RepositoryConflictError("RECON_ALGO_CHAIN_IMMUTABLE_FIELDS_CHANGED")
            final = child.after
        final_json = loads_strict(codec.dump_json(final))
        if slot is None:
            expected["algo"] = final_json
        else:
            expected_retired[slot] = final_json
    if canonical_bytes(expected) != data.image.image:
        raise RepositoryConflictError("RECON_ALGO_CHAIN_FINAL_IMAGE_CHANGED")
    encoded = canonical_bytes(
        loads_strict(_NATIVE_ALGO_CHAIN_CODEC.dump_json(data, warnings="error"))
    )
    parsed = _NATIVE_ALGO_CHAIN_CODEC.validate_json(encoded, strict=True)
    if canonical_bytes(loads_strict(_NATIVE_ALGO_CHAIN_CODEC.dump_json(parsed))) != encoded:
        raise RepositoryConflictError("RECON_ALGO_CHAIN_FIELDS_OR_COERCION_CHANGED")
    return encoded


def _native_algo_chain_source_binding(  # noqa: C901 -- Every closed packet/row/cause comparison belongs to this same source binding.
    writer: WriterConnection, audit: AuditLog, data: NativeAlgoChainCheckpoint
) -> NativeAlgoSourceRead:
    if writer.query(
        "SELECT action,book,actor,component FROM audit_log WHERE seq=?",
        (data.source_read_sequence,),
    ) != [
        (
            "execution.native.algo.source_read",
            data.image.book.value,
            "SYSTEM",
            "reconciliation.native.algo",
        )
    ]:
        raise RepositoryConflictError("RECON_ALGO_CHAIN_SOURCE_OWNER_CHANGED")
    source = _native_algo_source_read_data(audit.payload(data.source_read_sequence))
    if (
        (source.book, source.venue_id) != (data.image.book, data.image.venue_id)
        or source.native_pass_sha256 != data.native_pass_sha256
        or source.financial_before_sha256 != data.financial_before_sha256
        or source.financial_after_sha256 != data.financial_after_sha256
    ):
        raise RepositoryConflictError("RECON_ALGO_CHAIN_SOURCE_PASS_CHANGED")
    body = loads_strict(source.publication_json)
    if not isinstance(body, dict):
        raise RepositoryConflictError("RECON_ALGO_CHAIN_SOURCE_PASS_CHANGED")
    read = TypeAdapter(ReadSet).validate_json(canonical_bytes(body["read"]), strict=True)
    if read.boot_id != data.image.boot_id:
        raise RepositoryConflictError("RECON_ALGO_CHAIN_SOURCE_BOOT_CHANGED")
    for target in data.targets:
        child = target.child
        if child is None:
            continue
        after = target.parent[1]
        found: list[tuple[str, int, object, VenueOrder, object]] = []
        for segment in read.segments:
            if segment.scope != after.scope:
                continue
            for kind, packet in (("orders", segment.orders), ("all_orders", segment.all_orders)):
                if (
                    packet is None
                    or not packet.complete
                    or not packet.result.outcome.data_trustworthy
                ):
                    continue
                rows = packet.result.snapshot
                if rows is None:
                    continue
                found.extend(
                    (
                        kind,
                        packet.received_mono_ns,
                        packet.result.outcome,
                        row,
                        packet.result.native_code,
                    )
                    for row in rows
                    if (row.scope, row.key, row.family, row.order_id)
                    == (after.scope, after.key, after.family, after.child_order_id)
                )
        result = child.evidence.result
        if (
            len(found) != 1
            or result is None
            or found[0]
            != (
                child.packet_kind,
                child.evidence.observed_mono_ns,
                result.outcome,
                result.snapshot,
                result.native_code,
            )
        ):
            raise RepositoryConflictError("RECON_ALGO_CHAIN_ORIGINAL_CHILD_READ_REQUIRED")
    return source


def _native_algo_source_marker(
    writer: WriterConnection, audit: AuditLog, sequence: int, source: NativeAlgoSourceRead
) -> None:
    if writer.query("SELECT book,actor,component FROM audit_log WHERE seq=?", (sequence,)) != [
        (source.book.value, "SYSTEM", "reconciliation.native.algo")
    ]:
        raise RepositoryConflictError("RECON_ALGO_SOURCE_AUDIT_OWNER_CHANGED")
    markers = writer.query(
        "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
        ("reconciliation.native.full_pass", sequence),
    )
    if len(markers) != 1 or type(markers[0][0]) is not int:
        raise RepositoryConflictError("RECON_ALGO_SOURCE_FULL_MARKER_REQUIRED")
    marker_sequence = markers[0][0]
    marker = audit.payload(marker_sequence)
    if (
        writer.query("SELECT book,actor,component FROM audit_log WHERE seq=?", (marker_sequence,))
        != [(source.book.value, "SYSTEM", "reconciliation.native.publication")]
        or set(marker)
        != {
            "format",
            "native_pass_sha256",
            "financial_before_sha256",
            "financial_after_sha256",
            "position_absence_effects",
        }
        or marker["format"] != "trader.native-reconciliation-publication.v1"
        or marker["native_pass_sha256"] != source.native_pass_sha256
        or marker["financial_before_sha256"] != source.financial_before_sha256
        or marker["financial_after_sha256"] != source.financial_after_sha256
        or type(marker["position_absence_effects"]) is not list
    ):
        raise RepositoryConflictError("RECON_ALGO_SOURCE_FULL_MARKER_CHANGED")


def _native_algo_pending_data(payload: Mapping[str, object]) -> NativeAlgoCheckpoint:
    if (
        set(payload) != {"format", "data_json", "cover_audit_sequence", "key"}
        or payload["format"] != "trader.native-recon-algo-pending.v1"
        or type(payload["data_json"]) is not str
        or type(payload["cover_audit_sequence"]) is not int
        or payload["key"]
        != content_hash({name: value for name, value in payload.items() if name != "key"})
    ):
        raise RepositoryConflictError("RECON_ALGO_PENDING_FORMAT_CHANGED")
    body = payload["data_json"]
    if not isinstance(body, str):
        raise RepositoryConflictError("RECON_ALGO_PENDING_FORMAT_CHANGED")
    data = _NATIVE_ALGO_CODEC.validate_json(body, strict=True)
    if _native_algo_checkpoint_bytes(data) != body.encode("ascii"):
        raise RepositoryConflictError("RECON_ALGO_PENDING_DATA_CHANGED")
    return data


def _native_algo_group_pending_data(payload: Mapping[str, object]) -> NativeAlgoGroupCheckpoint:
    if (
        set(payload) != {"format", "data_json", "cover_audit_sequence", "key"}
        or payload["format"] != "trader.native-recon-algo-group-pending.v1"
        or type(payload["data_json"]) is not str
        or type(payload["cover_audit_sequence"]) is not int
        or payload["key"]
        != content_hash({name: value for name, value in payload.items() if name != "key"})
    ):
        raise RepositoryConflictError("RECON_ALGO_GROUP_PENDING_FORMAT_CHANGED")
    body = payload["data_json"]
    if not isinstance(body, str):
        raise RepositoryConflictError("RECON_ALGO_GROUP_PENDING_FORMAT_CHANGED")
    data = _NATIVE_ALGO_GROUP_CODEC.validate_json(body, strict=True)
    if _native_algo_group_checkpoint_bytes(data) != body.encode("ascii"):
        raise RepositoryConflictError("RECON_ALGO_GROUP_PENDING_DATA_CHANGED")
    return data


def _native_algo_chain_pending_data(payload: Mapping[str, object]) -> NativeAlgoChainCheckpoint:
    if (
        set(payload) != {"format", "data_json", "cover_audit_sequence", "key"}
        or payload["format"] != "trader.native-recon-algo-chain-pending.v1"
        or type(payload["data_json"]) is not str
        or type(payload["cover_audit_sequence"]) is not int
        or payload["key"]
        != content_hash({key: value for key, value in payload.items() if key != "key"})
    ):
        raise RepositoryConflictError("RECON_ALGO_CHAIN_PENDING_FORMAT_CHANGED")
    body = payload["data_json"]
    if not isinstance(body, str):
        raise RepositoryConflictError("RECON_ALGO_CHAIN_PENDING_FORMAT_CHANGED")
    data = _NATIVE_ALGO_CHAIN_CODEC.validate_json(body, strict=True)
    if _native_algo_chain_checkpoint_bytes(data) != body.encode("ascii"):
        raise RepositoryConflictError("RECON_ALGO_CHAIN_PENDING_DATA_CHANGED")
    return data


def _native_algo_cover_reference(
    writer: WriterConnection,
    audit: AuditLog,
    sequence: int,
    data: NativeAlgoCheckpoint | NativeAlgoGroupCheckpoint | NativeAlgoChainCheckpoint,
) -> None:
    image = data.image
    if writer.query("SELECT action FROM audit_log WHERE seq=?", (sequence,)) != [
        ("protection.native.cover",)
    ]:
        raise RepositoryConflictError("RECON_ALGO_COVER_REFERENCE_CHANGED")
    if writer.query("SELECT book,actor,component FROM audit_log WHERE seq=?", (sequence,)) != [
        (image.book.value, "SYSTEM", "reconciliation.native.algo")
    ]:
        raise RepositoryConflictError("RECON_ALGO_COVER_REFERENCE_CHANGED")
    expected = plain_object(
        {
            "format": "trader.native-protection-cover.v1",
            "book": image.book.value,
            "venue_id": image.venue_id.value,
            "trade_id": image.trade_id,
            "intent_id": image.intent_id,
            "boot_id": image.boot_id,
            "entry_clients": image.entry_clients,
            "financial_sha256": data.financial_after_sha256,
            "image_sha256": sha256(image.image).hexdigest(),
            "image_json": image.image.decode("ascii"),
        }
    )
    if audit.payload(sequence) != expected:
        raise RepositoryConflictError("RECON_ALGO_COVER_REFERENCE_CHANGED")


def _original_query_fill_reception(
    payload: Mapping[str, object], evidence: OrderEvidence, record: DispatchRecord, row: FillRow
) -> NativeQueryFillReception:
    """Closed native DATA codec; does not select evidence or apply an OMS effect."""
    if set(payload) != {
        "format",
        "book",
        "venue_id",
        "segment",
        "boot_id",
        "received_mono_ns",
        "result_sha256",
        "fill_json",
    }:
        raise RepositoryConflictError("RECON_QUERY_FILL_RECEPTION_CHANGED")
    body, received, boot, digest = (
        payload["fill_json"],
        payload["received_mono_ns"],
        payload["boot_id"],
        payload["result_sha256"],
    )
    if (
        payload["format"] != "trader.native-query-fill-observation.v1"
        or type(body) is not str
        or type(received) is not int
        or not 0 <= received <= evidence.observed_mono_ns
        or type(boot) is not str
        or not boot
        or type(digest) is not str
        or len(digest) != _SHA256_HEX_LENGTH
        or any(char not in "0123456789abcdef" for char in digest)
    ):
        raise RepositoryConflictError("RECON_QUERY_FILL_RECEPTION_CHANGED")
    fill = TypeAdapter(VenueFill).validate_json(body, strict=True)
    result = evidence.result
    if (
        evidence.source is not EvidenceSource.QUERY
        or evidence.event is not None
        or evidence.scope != record.scope
        or evidence.key != record.instrument
        or evidence.family is not record.family
        or evidence.client_id != record.client_id
        or canonical_bytes(loads_strict(TypeAdapter(VenueFill).dump_json(fill))).decode("ascii")
        != body
        or (payload["book"], payload["venue_id"], payload["segment"])
        != (fill.scope.book.value, fill.scope.venue_id.value, fill.scope.segment.value)
        or fill.scope != evidence.scope
        or fill.key != evidence.key
        or fill.client_id != evidence.client_id
        or result is None
        or result.snapshot is None
        or result.snapshot.order_id != fill.order_id
        or (
            row.book,
            row.venue_id,
            row.venue,
            row.symbol,
            row.trade_id,
            row.client_id,
            row.order_id,
            row.side,
            row.qty,
            row.price,
            row.commission,
            row.commission_asset,
            row.realized_pnl,
            row.event_time_ms,
            row.ownership,
        )
        != (
            fill.scope.book,
            fill.scope.venue_id,
            fill.key.segment,
            fill.key.symbol,
            fill.trade_id,
            fill.client_id,
            fill.order_id,
            fill.side.value,
            fill.quantity,
            fill.price,
            fill.commission,
            fill.commission_asset,
            fill.realized_pnl,
            fill.event_time_ms,
            fill.ownership.value,
        )
    ):
        raise RepositoryConflictError("RECON_QUERY_FILL_RECEPTION_CHANGED")
    return NativeQueryFillReception(fill.scope, boot, received, digest, (fill,))


def _original_query_fill_effect(
    writer: WriterConnection,
    clock: Clock,
    record: DispatchRecord,
    fill: FillRow,
    payload: Mapping[str, object],
    sequence: int,
) -> None:
    """Authenticate the actual audited row/outbox and original order identity."""
    state = payload["order"]
    if not isinstance(state, dict) or set(state) != {
        "table",
        "key",
        "after",
        "effect_hash",
        "before_hash",
    }:
        raise RepositoryConflictError("RECON_QUERY_FILL_ORDER_CHANGED")
    after = state["after"]
    if not isinstance(after, dict):
        raise RepositoryConflictError("RECON_QUERY_FILL_ORDER_CHANGED")
    previous = OrderRow.model_validate_json(canonical_bytes(after), strict=True)
    current = load_row(writer, OrderRow, (record.client_id,), clock)
    if (
        current is None
        or state["table"] != "order"
        or state["key"] != [record.client_id]
        or state["effect_hash"] != effect_hash(previous)
        or type(state["before_hash"]) is not str
        or len(state["before_hash"]) != _SHA256_HEX_LENGTH
        or any(char not in "0123456789abcdef" for char in state["before_hash"])
        or plain_object(previous) != after
        or any(
            getattr(previous, name) != getattr(current, name)
            for name in (
                "client_id",
                "intent_id",
                "book",
                "venue_id",
                "venue",
                "symbol",
                "family",
                "qty",
                "side",
            )
        )
        or previous.client_id != record.client_id
        or previous.intent_id != record.key.intent_id
        or previous.order_id != fill.order_id
        or previous.last_source != EvidenceSource.QUERY.value
        or previous.cum_qty < fill.qty
    ):
        raise RepositoryConflictError("RECON_QUERY_FILL_ORDER_CHANGED")
    expected = plain_object(
        {
            "table": "fill",
            "key": (fill.venue_id.value, fill.venue.value, fill.symbol, fill.trade_id),
            "after": plain_object(fill),
            "effect_hash": effect_hash(fill),
            "dispatch_key": key_text(record.key),
            "effects": [
                {"kind": "PROTECT_FILL", "quantity": plain(fill.qty)},
                {"kind": "VERIFY_ORDER", "quantity": None},
            ],
            "order": state,
            "query_event_id": payload["query_event_id"],
            "query_evidence_json": payload["query_evidence_json"],
            "reception": payload["reception"],
        }
    )
    links = writer.query("SELECT seq FROM event_outbox WHERE audit_seq=?", (sequence,))
    if payload != expected or len(links) != 1 or type(links[0][0]) is not int:
        raise RepositoryConflictError("RECON_QUERY_FILL_OUTBOX_CHANGED")
    event_sequence = links[0][0]
    events = read_events(writer, after=event_sequence - 1, limit=1)
    if (
        len(events) != 1
        or events[0].sequence != event_sequence
        or events[0].audit_sequence != sequence
        or events[0].payload != expected
        or events[0].kind
        != ("ORDER_FILLED" if previous.state == "FILLED" else "ORDER_PARTIAL_FILL")
    ):
        raise RepositoryConflictError("RECON_QUERY_FILL_OUTBOX_CHANGED")


def _original_fill_evidence(row: OrderEventRow, key: DispatchKey) -> OrderEvidence:
    """Round-trip the original canonical native journal note, without coercion."""
    encoded = row.evidence_json.encode("ascii")
    document = loads_strict(encoded)
    if not isinstance(document, dict) or set(document) != {"key", "evidence"}:
        raise RepositoryConflictError("RECON_NATIVE_FILL_EVENT_SHAPE_CHANGED")
    evidence = _ORDER_EVIDENCE_CODEC.validate_json(
        canonical_bytes(document["evidence"]), strict=True
    )
    if note_payload(key, evidence) != encoded:
        raise RepositoryConflictError("RECON_NATIVE_FILL_EVENT_BINDING_CHANGED")
    return evidence


def _native_trade_identity(row: TradeIntentRow) -> str:
    """Deterministic identity bookkeeping over the actual canonical native intent."""
    original = parse_intent_json(row.intent_json)
    if original.intent_id != row.intent_id:
        raise RepositoryConflictError("RECON_TRADE_ASSOCIATION_INTENT_CHANGED")
    return (
        "trd_" + original.intent_id.removeprefix("ti_")
        if original.trade_ref == NEW_TRADE
        else original.trade_ref
    )


def _native_trade_close_source_bytes(data: NativeTradeCloseSourceRead) -> bytes:
    if type(data) is not NativeTradeCloseSourceRead:
        raise RepositoryConflictError("RECON_CLOSE_SOURCE_DATA_REQUIRED")
    # Reuse the original exact prepared-byte/read grammar, without inventing a
    # ReconPublicationData or replaying its comparator. The close record has
    # its own closed tag and typed decoder.
    _native_algo_source_read_bytes(
        NativeAlgoSourceRead(
            data.book,
            data.venue_id,
            data.publication_json,
            data.native_pass_sha256,
            data.financial_before_sha256,
            data.financial_after_sha256,
        )
    )
    encoded = canonical_bytes(loads_strict(_NATIVE_CLOSE_SOURCE_CODEC.dump_json(data)))
    parsed = _NATIVE_CLOSE_SOURCE_CODEC.validate_json(encoded, strict=True)
    if canonical_bytes(loads_strict(_NATIVE_CLOSE_SOURCE_CODEC.dump_json(parsed))) != encoded:
        raise RepositoryConflictError("RECON_CLOSE_SOURCE_CODEC_CHANGED")
    return encoded


def _native_trade_close_data_bytes(data: NativeTradeCloseData) -> bytes:
    if type(data) is not NativeTradeCloseData:
        raise RepositoryConflictError("RECON_CLOSE_DATA_REQUIRED")
    _native_trade_close_source_bytes(data.source)
    before, after, image, previous = data.before, data.after, data.image, data.previous
    if (
        type(before) is not TradeRecord
        or type(after) is not TradeRecord
        or type(data.evidence) is not TradeReconcileEvidence
        or type(data.effects) is not tuple
        or any(type(effect) is not TradeEffectKind for effect in data.effects)
        or after.state is not TradeState.CLOSED
        or data.effects != (TradeEffectKind.TRADE_COMPLETED,)
        or data.evidence.primary is not None
        or data.evidence.closing_order is not None
        or (image.book, image.venue_id) != (before.scope.book, before.scope.venue_id)
        or (data.source.book, data.source.venue_id) != (image.book, image.venue_id)
        or (previous.trade_id, previous.intent_id, previous.boot_id)
        != (image.trade_id, image.intent_id, image.boot_id)
        or image.trade_id != before.trade_id
        or image.entry_clients != before.entry_client_ids
        or image.filled_quantity != before.filled_quantity
        or (
            data.parent_algo_key is not None
            and (
                type(data.parent_algo_key) is not str
                or len(data.parent_algo_key) != _SHA256_HEX_LENGTH
                or any(char not in "0123456789abcdef" for char in data.parent_algo_key)
            )
        )
    ):
        raise RepositoryConflictError("RECON_CLOSE_COMPLETE_DATA_CHANGED")
    document = loads_strict(data.source.publication_json)
    if not isinstance(document, dict):
        raise RepositoryConflictError("RECON_CLOSE_SOURCE_DATA_REQUIRED")
    read = TypeAdapter(ReadSet).validate_json(canonical_bytes(document["read"]), strict=True)
    packet = read.segment(before.scope)
    if (
        packet is None
        or read.boot_id != image.boot_id
        or packet.positions is None
        or packet.orders is None
        or packet.algos is None
        or packet.fills is None
        or any(
            not row.complete
            or not row.result.outcome.data_trustworthy
            or row.result.snapshot is None
            for row in (packet.positions, packet.orders, packet.algos, packet.fills)
        )
    ):
        raise RepositoryConflictError("RECON_CLOSE_ORIGINAL_COMPLETE_READ_REQUIRED")
    # Narrow the same complete native tuples before deriving per-trade DATA.
    positions = packet.positions.result.snapshot
    orders = packet.orders.result.snapshot
    algos = packet.algos.result.snapshot
    fills = packet.fills.result.snapshot
    if positions is None or orders is None or algos is None or fills is None:
        raise RepositoryConflictError("RECON_CLOSE_ORIGINAL_COMPLETE_READ_REQUIRED")
    selected = tuple(row for row in positions if row.key == before.key)
    own_orders = tuple(row for row in orders if row.key == before.key)
    own_algos = tuple(row for row in algos if row.key == before.key)
    facts = data.evidence.protection
    if (
        len(selected) != 1
        or selected[0].signed_quantity != 0
        or selected[0].scope != before.scope
        or selected[0].family is not before.family
        or own_orders
        or own_algos
        or any(row.key == before.key for row in fills)
        or facts.verification_started_mono_ns != read.started_mono_ns
        or facts.observed_mono_ns != read.observed_mono_ns
        or facts.ledger_quantity
        != (before.open_quantity if before.entry_side.value == "BUY" else -before.open_quantity)
    ):
        raise RepositoryConflictError("RECON_CLOSE_EXPLICIT_FLAT_REQUIRED")
    for observation, original, rows in (
        (facts.position, packet.positions, selected[0]),
        (facts.orders, packet.orders, own_orders),
        (facts.algos, packet.algos, own_algos),
    ):
        if (
            (observation.scope, observation.key, observation.family, observation.client_id)
            != (before.scope, before.key, before.family, before.entry_client_id)
            or observation.observed_mono_ns != original.received_mono_ns
            or observation.result.outcome != original.result.outcome
            or observation.result.native_code != original.result.native_code
            or observation.result.snapshot != rows
        ):
            raise RepositoryConflictError("RECON_CLOSE_ORIGINAL_EVIDENCE_CHANGED")
    old, new = loads_strict(previous.image), loads_strict(image.image)
    if (
        not isinstance(old, dict)
        or not isinstance(new, dict)
        or canonical_bytes(old) != previous.image
        or canonical_bytes(new) != image.image
        or set(old) != set(new)
    ):
        raise RepositoryConflictError("RECON_CLOSE_COMPLETE_IMAGE_REQUIRED")
    if (
        TypeAdapter(TradeRecord).validate_json(canonical_bytes(old.get("trade")), strict=True)
        != before
        or TypeAdapter(TradeRecord).validate_json(canonical_bytes(new.get("trade")), strict=True)
        != after
        or new.get("status") != "FLAT"
        or new.get("closing") is not None
        or new.get("close_owed") is not None
        or any(
            old[key] != new[key]
            for key in old
            if key not in {"trade", "status", "closing", "close_owed"}
        )
    ):
        raise RepositoryConflictError("RECON_CLOSE_IMAGE_TRANSITION_CHANGED")
    encoded = canonical_bytes(
        loads_strict(_NATIVE_CLOSE_DATA_CODEC.dump_json(data, warnings="error"))
    )
    restored = _NATIVE_CLOSE_DATA_CODEC.validate_json(encoded, strict=True)
    if canonical_bytes(loads_strict(_NATIVE_CLOSE_DATA_CODEC.dump_json(restored))) != encoded:
        raise RepositoryConflictError("RECON_CLOSE_CLOSED_CODEC_CHANGED")
    return encoded


def _native_trade_fill_close_data_bytes(  # noqa: C901, PLR0912 -- Closed B2 image/read/reference validation, without another live reduction.
    data: NativeTradeFillCloseData,
) -> bytes:
    if type(data) is not NativeTradeFillCloseData:
        raise RepositoryConflictError("RECON_FILL_CLOSE_DATA_REQUIRED")
    _native_trade_close_source_bytes(data.source)
    before, after, previous, image = data.before, data.after, data.previous, data.image
    if (
        type(before) is not TradeRecord
        or type(after) is not TradeRecord
        or type(data.fills) is not TradeFillEvidence
        or type(data.fills.fills) is not tuple
        or not data.fills.fills
        or type(data.evidence) is not TradeReconcileEvidence
        or type(data.references) is not tuple
        or len(data.references) != len(data.fills.fills)
        or before.state not in {TradeState.CLOSING, TradeState.UNKNOWN}
        or before.open_quantity <= 0
        or after.state is not TradeState.CLOSED
        or after.open_quantity != 0
        or after.filled_quantity != before.filled_quantity
        or after.first_fill_mono_ns != before.first_fill_mono_ns
        or after.protection_deadline_mono_ns != before.protection_deadline_mono_ns
        or data.effects != (TradeEffectKind.TRADE_COMPLETED,)
        or data.evidence.primary is not None
        or data.evidence.closing_order is not None
        or data.evidence.protection.ledger_quantity != 0
        or (image.book, image.venue_id) != (before.scope.book, before.scope.venue_id)
        or (data.source.book, data.source.venue_id) != (image.book, image.venue_id)
        or (previous.trade_id, previous.intent_id, previous.boot_id)
        != (image.trade_id, image.intent_id, image.boot_id)
        or image.trade_id != before.trade_id
        or image.entry_clients != before.entry_client_ids
        or image.filled_quantity != before.filled_quantity
        or (
            data.parent_algo_key is not None
            and (
                type(data.parent_algo_key) is not str
                or len(data.parent_algo_key) != _SHA256_HEX_LENGTH
                or any(char not in "0123456789abcdef" for char in data.parent_algo_key)
            )
        )
    ):
        raise RepositoryConflictError("RECON_FILL_CLOSE_COMPLETE_DATA_CHANGED")
    document = loads_strict(data.source.publication_json)
    if not isinstance(document, dict) or type(document.get("orders")) is not list:
        raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_DATA_REQUIRED")
    read = TypeAdapter(ReadSet).validate_json(canonical_bytes(document["read"]), strict=True)
    packet = read.segment(before.scope)
    if (
        packet is None
        or read.boot_id != image.boot_id
        or packet.positions is None
        or packet.orders is None
        or packet.algos is None
        or packet.fills is None
        or any(
            not row.complete
            or not row.result.outcome.data_trustworthy
            or row.result.snapshot is None
            for row in (packet.positions, packet.orders, packet.algos, packet.fills)
        )
        or type(data.fills.observed_mono_ns) is not int
        or not 0 <= data.fills.observed_mono_ns <= read.observed_mono_ns
    ):
        raise RepositoryConflictError("RECON_FILL_CLOSE_COMPLETE_READ_REQUIRED")
    positions, orders, algos, fills = (
        packet.positions.result.snapshot,
        packet.orders.result.snapshot,
        packet.algos.result.snapshot,
        packet.fills.result.snapshot,
    )
    if positions is None or orders is None or algos is None or fills is None:
        raise RepositoryConflictError("RECON_FILL_CLOSE_COMPLETE_READ_REQUIRED")
    selected = tuple(row for row in positions if row.key == before.key)
    own_orders = tuple(row for row in orders if row.key == before.key)
    own_algos = tuple(row for row in algos if row.key == before.key)
    facts = data.evidence.protection
    if (
        len(selected) != 1
        or selected[0].signed_quantity != 0
        or selected[0].scope != before.scope
        or selected[0].family is not before.family
        or own_orders
        or own_algos
        or facts.verification_started_mono_ns != read.started_mono_ns
        or facts.observed_mono_ns != read.observed_mono_ns
    ):
        raise RepositoryConflictError("RECON_FILL_CLOSE_EXPLICIT_FLAT_REQUIRED")
    for observation, original, rows in (
        (facts.position, packet.positions, selected[0]),
        (facts.orders, packet.orders, own_orders),
        (facts.algos, packet.algos, own_algos),
    ):
        if (
            (observation.scope, observation.key, observation.family, observation.client_id)
            != (before.scope, before.key, before.family, before.entry_client_id)
            or observation.observed_mono_ns != original.received_mono_ns
            or observation.result.outcome != original.result.outcome
            or observation.result.native_code != original.result.native_code
            or observation.result.snapshot != rows
        ):
            raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_EVIDENCE_CHANGED")
    identities: set[tuple[str, str]] = set()
    source_orders = document["orders"]
    for fill, reference in zip(data.fills.fills, data.references, strict=True):
        if (
            type(fill) is not VenueFill
            or fill not in fills
            or fill.scope != before.scope
            or fill.key != before.key
            or fill.side is before.entry_side
            or fill.ownership is not Ownership.OWN
            or fill.client_id is None
            or fill.quantity <= 0
            or (fill.order_id, fill.trade_id) in before.fill_ids
            or (fill.order_id, fill.trade_id) in identities
            or type(reference) is not NativeTradeFillReference
            or type(reference.dispatch_key) is not DispatchKey
            or reference.dispatch_key.purpose is DispatchPurpose.PRIMARY
            or reference.dispatch_key.intent_id != image.intent_id
            or reference.fill_key
            != (fill.scope.venue_id.value, fill.key.segment.value, fill.key.symbol, fill.trade_id)
            or type(reference.prior) is not OrderRow
            or reference.prior.client_id != fill.client_id
            or reference.prior.origin != "SYSTEM"
            or reference.prior.reservation_id is not None
            or reference.prior.purpose != reference.dispatch_key.purpose.value
            or reference.prior.side != fill.side.value
            or any(
                type(value) is not int or not 0 < value <= MAX_SQL_INT
                for value in (
                    reference.prior_sequence,
                    reference.prior_economic_sequence,
                    reference.event_sequence,
                    reference.fill_sequence,
                    reference.query_sequence,
                    reference.reception_sequence,
                )
            )
            or reference.prior_economic_sequence > reference.prior_sequence
            or not reference.prior_sequence
            < reference.event_sequence
            < reference.fill_sequence
            < reference.query_sequence
            or reference.reception_sequence >= reference.event_sequence
        ):
            raise RepositoryConflictError("RECON_FILL_CLOSE_REFERENCE_CHANGED")
        matching = []
        for change in source_orders:
            if type(change) is not dict or set(change) != {"key", "before", "after", "evidence"}:
                raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_QUERY_CHANGED")
            key = TypeAdapter(DispatchKey).validate_json(
                canonical_bytes(change["key"]), strict=True
            )
            if key == reference.dispatch_key:
                matching.append(change)
        if len(matching) != 1:
            raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_QUERY_CHANGED")
        original_order = decode_order(canonical_bytes(matching[0]["before"]).decode("ascii"))
        successor = decode_order(canonical_bytes(matching[0]["after"]).decode("ascii"))
        if (
            (original_order.scope, original_order.key, original_order.client_id)
            != (fill.scope, fill.key, fill.client_id)
            or successor.order_id != fill.order_id
            or successor.cumulative_quantity <= original_order.cumulative_quantity
        ):
            raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_QUERY_CHANGED")
        identities.add((fill.order_id, fill.trade_id))
    old, new = loads_strict(previous.image), loads_strict(image.image)
    if (
        type(old) is not dict
        or type(new) is not dict
        or canonical_bytes(old) != previous.image
        or canonical_bytes(new) != image.image
        or set(old) != set(new)
        or TypeAdapter(TradeRecord).validate_json(canonical_bytes(old.get("trade")), strict=True)
        != before
        or TypeAdapter(TradeRecord).validate_json(canonical_bytes(new.get("trade")), strict=True)
        != after
        or new.get("status") != "FLAT"
        or new.get("closing") is not None
        or new.get("close_owed") is not None
        or any(
            old[key] != new[key]
            for key in old
            if key not in {"trade", "status", "closing", "close_owed"}
        )
    ):
        raise RepositoryConflictError("RECON_FILL_CLOSE_IMAGE_CHANGED")
    encoded = canonical_bytes(
        loads_strict(_NATIVE_FILL_CLOSE_DATA_CODEC.dump_json(data, warnings="error"))
    )
    restored = _NATIVE_FILL_CLOSE_DATA_CODEC.validate_json(encoded, strict=True)
    if canonical_bytes(loads_strict(_NATIVE_FILL_CLOSE_DATA_CODEC.dump_json(restored))) != encoded:
        raise RepositoryConflictError("RECON_FILL_CLOSE_CLOSED_CODEC_CHANGED")
    return encoded


def _check_native_system_query_protocol() -> None:
    if (
        type(_system_query_protocol) is not ModuleType
        or vars(_system_query_protocol) is not _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_GLOBALS
        or vars(_system_query_protocol).get("_NATIVE_SYSTEM_QUERY_PROTOCOL_CAPSULE")
        is not _NATIVE_SYSTEM_QUERY_PROTOCOL_CAPSULE
        or vars(_system_query_protocol).get("_validate_native_system_query_projection_pending")
        is not _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_ORIGINAL
        or _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_ORIGINAL.__code__
        is not _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_CODE
        or _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_ORIGINAL.__globals__
        is not _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_GLOBALS
    ):
        raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_PROTOCOL_CHANGED")


def _native_trade_fill_history_shape_view(
    data: NativeTradeFillHistoryCloseData,
) -> NativeTradeFillCloseData:
    """Reuse B2's closed DATA checks only; never checkpoint this history view."""
    _check_native_trade_fill_history_definitions()
    if (
        type(data) is not NativeTradeFillHistoryCloseData
        or type(data.historical_references) is not tuple
        or not data.historical_references
        or type(data.references) is not tuple
        or not data.references
        or type(data.before) is not TradeRecord
        or type(data.after) is not TradeRecord
        or type(data.previous) is not NativeProtectionSnapshot
        or type(data.image) is not NativeProtectionImage
        or type(data.source) is not NativeTradeCloseSourceRead
        or type(data.evidence) is not TradeReconcileEvidence
        or type(data.effects) is not tuple
        or type(data.fills) is not TradeFillEvidence
        or type(data.fills.fills) is not tuple
    ):
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_COMPLETE_DATA_REQUIRED")
    references: dict[tuple[str, str, str, str], NativeTradeFillReference] = {}
    for reference in data.references:
        if (
            type(reference) is not NativeTradeFillReference
            or type(reference.fill_key) is not tuple
            or len(reference.fill_key) != _NATIVE_POSITION_KEY_LENGTH
            or any(type(part) is not str or not part for part in reference.fill_key)
            or type(reference.dispatch_key) is not DispatchKey
            or reference.fill_key in references
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_REFERENCE_REPEATED")
        references[reference.fill_key] = reference
    historical: set[tuple[str, str, str, str]] = set()
    for old_reference in data.historical_references:
        if type(old_reference) is not NativeTradeFillHistoricalReference:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_REFERENCE_REQUIRED")
        cause = old_reference.history
        if (
            type(cause) is not OwnershipSystemQueryCause
            or type(old_reference.fill_key) is not tuple
            or len(old_reference.fill_key) != _NATIVE_POSITION_KEY_LENGTH
            or any(type(part) is not str or not part for part in old_reference.fill_key)
            or type(old_reference.dispatch_key) is not DispatchKey
            or type(cause.before) is not OrderRow
            or type(cause.after) is not OrderRow
            or cause.book is not data.before.scope.book
            or cause.client_id != cause.before.client_id
            or cause.client_id != cause.after.client_id
            or cause.after.cum_qty <= cause.before.cum_qty
            or old_reference.fill_key in references
            or old_reference.fill_key in historical
            or old_reference.snapshot_sequence != cause.query_sequence + 1
            or any(
                type(value) is not int or not 0 < value <= MAX_SQL_INT
                for value in (
                    old_reference.event_sequence,
                    old_reference.fill_sequence,
                    old_reference.snapshot_sequence,
                    old_reference.reception_sequence,
                    old_reference.first_full_marker_sequence,
                    cause.before_sequence,
                    cause.before_economic_sequence,
                    cause.query_sequence,
                )
            )
            or not cause.before_economic_sequence
            <= cause.before_sequence
            < old_reference.event_sequence
            < old_reference.fill_sequence
            < cause.query_sequence
            < old_reference.snapshot_sequence
            < old_reference.first_full_marker_sequence
            or old_reference.reception_sequence >= old_reference.event_sequence
            or any(
                type(value) is not str
                or len(value) != _SHA256_HEX_LENGTH
                or any(char not in "0123456789abcdef" for char in value)
                for value in (cause.query_row_hash, old_reference.first_full_marker_row_hash)
            )
            or not any(item.dispatch_key == old_reference.dispatch_key for item in data.references)
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_REFERENCE_CHANGED")
        historical.add(old_reference.fill_key)
        # These are true old sequences and the original old before-row. The
        # validation view never turns them into current-FULL references.
        references[old_reference.fill_key] = NativeTradeFillReference(
            old_reference.dispatch_key,
            old_reference.fill_key,
            cause.before,
            cause.before_sequence,
            cause.before_economic_sequence,
            old_reference.event_sequence,
            old_reference.fill_sequence,
            cause.query_sequence,
            old_reference.reception_sequence,
        )
    ordered = []
    for fill in data.fills.fills:
        if type(fill) is not VenueFill:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_FILL_REQUIRED")
        key = fill.scope.venue_id.value, fill.key.segment.value, fill.key.symbol, fill.trade_id
        selected_reference = references.pop(key, None)
        if selected_reference is None:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_FILL_REFERENCE_REQUIRED")
        ordered.append(selected_reference)
    if references:
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_REFERENCE_NOT_SELECTED")
    return NativeTradeFillCloseData(
        data.previous,
        data.image,
        data.before,
        data.after,
        data.fills,
        data.evidence,
        data.effects,
        data.source,
        data.parent_algo_key,
        tuple(ordered),
    )


def _native_trade_fill_history_close_data_bytes(data: NativeTradeFillHistoryCloseData) -> bytes:
    view = _native_trade_fill_history_shape_view(data)
    _native_trade_fill_close_data_bytes(view)
    encoded = canonical_bytes(
        loads_strict(_NATIVE_FILL_HISTORY_CLOSE_DATA_CODEC.dump_json(data, warnings="error"))
    )
    restored = _NATIVE_FILL_HISTORY_CLOSE_DATA_CODEC.validate_json(encoded, strict=True)
    if (
        canonical_bytes(
            loads_strict(
                _NATIVE_FILL_HISTORY_CLOSE_DATA_CODEC.dump_json(restored, warnings="error")
            )
        )
        != encoded
    ):
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_CLOSED_CODEC_CHANGED")
    return encoded


def _native_trade_fill_history_fresh_view(
    data: NativeTradeFillHistoryCloseData, observed_mono_ns: int
) -> NativeTradeFillCloseData:
    """Actual fresh component only; never a combined transition or B2 write."""
    _native_trade_fill_history_close_data_bytes(data)
    keys = {reference.fill_key for reference in data.references}
    fills = tuple(
        fill
        for fill in data.fills.fills
        if (fill.scope.venue_id.value, fill.key.segment.value, fill.key.symbol, fill.trade_id)
        in keys
    )
    if not fills or type(observed_mono_ns) is not int or observed_mono_ns < 0:
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_QUERY_REQUIRED")
    return NativeTradeFillCloseData(
        data.previous,
        data.image,
        data.before,
        data.after,
        TradeFillEvidence(fills, observed_mono_ns),
        data.evidence,
        data.effects,
        data.source,
        data.parent_algo_key,
        data.references,
    )


def _native_trade_fill_history_parent_view(
    data: NativeTradeFillHistoryCloseData,
) -> NativeTradeCloseData:
    """Common parent proof DATA only; never encode/admit this as nil-fill B1."""
    _check_native_trade_fill_history_definitions()
    if type(data) is not NativeTradeFillHistoryCloseData:
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_DATA_REQUIRED")
    return NativeTradeCloseData(
        data.previous,
        data.image,
        data.before,
        data.after,
        data.evidence,
        data.effects,
        data.source,
        data.parent_algo_key,
    )


def _native_trade_fill_history_reference_binding(  # noqa: C901, PLR0912, PLR0915 -- Independent old/current immutable causes with no repeated live reduction.
    writer: WriterConnection,
    audit: AuditLog,
    data: NativeTradeFillHistoryCloseData,
    source_sequence: int,
) -> None:
    _native_trade_fill_history_close_data_bytes(data)
    fresh_received = []
    for reference in data.references:
        value = audit.payload(reference.reception_sequence).get("received_mono_ns")
        if type(value) is not int or not 0 <= value <= MAX_SQL_INT:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_RECEPTION_REQUIRED")
        fresh_received.append(value)
    fresh = _native_trade_fill_history_fresh_view(data, min(fresh_received))
    # This proves only the real fresh component. It is never a B2 write or
    # proof that fresh fills alone caused the combined final trade image.
    _native_trade_fill_close_reference_binding(writer, audit, fresh, source_sequence)
    document = loads_strict(data.source.publication_json)
    if type(document) is not dict:
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_SOURCE_REQUIRED")
    read = TypeAdapter(ReadSet).validate_json(canonical_bytes(document["read"]), strict=True)
    notes: dict[tuple[str, str], list[tuple[int, JsonObject]]] = {}
    limit = max(reference.event_sequence for reference in data.references)
    for (at,) in writer.query(
        "SELECT seq FROM audit_log WHERE action=? AND book=? AND seq<? ORDER BY seq",
        ("reconciliation.native.query-fill", data.before.scope.book.value, limit),
    ):
        if type(at) is not int:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_RECEPTION_CHANGED")
        body = audit.payload(at)
        boot, fill_json = body.get("boot_id"), body.get("fill_json")
        if type(boot) is str and type(fill_json) is str:
            notes.setdefault((boot, fill_json), []).append((at, body))
    observed = list(fresh_received)
    fills_by_key = {
        (fill.scope.venue_id.value, fill.key.segment.value, fill.key.symbol, fill.trade_id): fill
        for fill in data.fills.fills
    }
    for old_reference in data.historical_references:
        cause = old_reference.history
        fill = fills_by_key[old_reference.fill_key]
        if (
            writer.query("SELECT row_hash FROM audit_log WHERE seq=?", (cause.query_sequence,))
            != [(cause.query_row_hash,)]
            or writer.query(
                "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                "AND symbol=? AND trade_id=?",
                old_reference.fill_key,
            )
            != [(old_reference.fill_sequence,)]
            or writer.query(
                "SELECT action FROM audit_log WHERE seq=?", (old_reference.fill_sequence,)
            )
            != [("OMS_SYSTEM_QUERY_FILL_RECORDED",)]
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_PHYSICAL_FILL_CHANGED")
        prior_payload = audit.payload(cause.before_sequence)
        payload = audit.payload(cause.query_sequence)
        if (
            prior_payload.get("table") != "order"
            or prior_payload.get("after") != plain_object(cause.before)
            or prior_payload.get("effect_hash") != effect_hash(cause.before)
            or payload.get("after") != plain_object(cause.after)
            or payload.get("effect_hash") != effect_hash(cause.after)
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_PROJECTION_CHANGED")
        _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_ORIGINAL(
            writer,
            audit,
            payload,
            cause.after,
            cause.query_sequence,
            (cause.before, cause.before_sequence, cause.before_economic_sequence),
        )
        dispatch = load_row(
            writer, DispatchRow, (key_text(old_reference.dispatch_key),), audit.clock
        )
        physical = load_row(writer, FillRow, old_reference.fill_key, audit.clock)
        if dispatch is None or physical is None or physical.trade_ref != data.before.trade_id:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_SYSTEM_REQUIRED")
        record = DispatchRecord.from_body(loads_strict(dispatch.record_json.encode("ascii")))
        snapshot = audit.payload(old_reference.snapshot_sequence)
        encoded_evidence = snapshot.get("evidence")
        if (
            snapshot.get("format") != "trader.native-system-order.v2"
            or snapshot.get("dispatch") != dispatch.record_json
            or type(encoded_evidence) is not str
            or record.trade_id != data.before.trade_id
            or record.key.intent_id != data.image.intent_id
            or record.tx2_boot_id != data.image.boot_id
            or record.side is data.before.entry_side
            or record.kind is not OrderKind.ORDER
            or not record.reduce_only
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_SYSTEM_REQUIRED")
        evidence = TypeAdapter(OrderEvidence).validate_json(encoded_evidence, strict=True)
        encoded = note_payload(old_reference.dispatch_key, evidence)
        event_id = content_hash(
            {"dk": key_text(old_reference.dispatch_key), "evidence": loads_strict(encoded)}
        )
        if writer.query("SELECT audit_seq FROM order_event WHERE event_id=?", (event_id,)) != [
            (old_reference.event_sequence,)
        ]:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_EVENT_CHANGED")
        embedded = audit.payload(old_reference.fill_sequence).get("reception")
        if type(embedded) is not dict:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_RECEPTION_REQUIRED")
        original = _original_query_fill_reception(embedded, evidence, record, physical)
        fill_json = canonical_bytes(loads_strict(TypeAdapter(VenueFill).dump_json(fill))).decode(
            "ascii"
        )
        matching = tuple(
            (at, body)
            for at, body in notes.get((read.boot_id, fill_json), ())
            if at < old_reference.event_sequence
        )
        if (
            original.boot_id != data.image.boot_id
            or embedded.get("fill_json") != fill_json
            or not matching
            or not any(body == embedded for _at, body in matching)
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_RECEPTION_CHANGED")
        decoded = []
        for at, body in matching:
            point = _original_query_fill_reception(body, evidence, record, physical)
            if writer.query("SELECT book,actor,component FROM audit_log WHERE seq=?", (at,)) != [
                (data.before.scope.book.value, "SYSTEM", "reconciliation.query-reception")
            ]:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_RECEPTION_OWNER_CHANGED")
            decoded.append((point.received_mono_ns, at))
        if min(decoded)[1] != old_reference.reception_sequence:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_FIRST_RECEPTION_CHANGED")
        marker, row_hash = _native_trade_fill_history_first_marker(
            writer, audit, cause, old_reference.event_sequence, data.source, source_sequence - 1
        )
        current = tuple(
            item for item in data.references if item.dispatch_key == old_reference.dispatch_key
        )
        if (
            not current
            or marker != old_reference.first_full_marker_sequence
            or row_hash != old_reference.first_full_marker_row_hash
            or any(marker >= item.event_sequence for item in current)
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_PRIOR_INTERVAL_CHANGED")
    # Authenticate the actual CURRENT raw reception independently of the old
    # first reception above. Recon samples a later combined-packet capture;
    # that later time cannot stand in for Source.capture_fills' original point.
    for old_reference in data.historical_references:
        fill = fills_by_key[old_reference.fill_key]
        current = tuple(
            item for item in data.references if item.dispatch_key == old_reference.dispatch_key
        )
        current_points: set[int] = set()
        dispatch = load_row(
            writer, DispatchRow, (key_text(old_reference.dispatch_key),), audit.clock
        )
        physical = load_row(writer, FillRow, old_reference.fill_key, audit.clock)
        if dispatch is None or physical is None:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_OBSERVATION_CHANGED")
        record = DispatchRecord.from_body(loads_strict(dispatch.record_json.encode("ascii")))
        fill_json = canonical_bytes(loads_strict(TypeAdapter(VenueFill).dump_json(fill))).decode(
            "ascii"
        )
        for fresh_reference in current:
            actual = audit.payload(fresh_reference.reception_sequence)
            current_evidence_json = audit.payload(fresh_reference.query_sequence + 1).get(
                "evidence"
            )
            if type(current_evidence_json) is not str:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_OBSERVATION_CHANGED")
            current_evidence = TypeAdapter(OrderEvidence).validate_json(
                current_evidence_json, strict=True
            )
            current_matches = tuple(
                (at, body)
                for at, body in notes.get((read.boot_id, fill_json), ())
                if old_reference.first_full_marker_sequence < at < fresh_reference.event_sequence
                and body.get("received_mono_ns") == actual.get("received_mono_ns")
                and body.get("result_sha256") == actual.get("result_sha256")
            )
            if not current_matches:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_OBSERVATION_CHANGED")
            for at, body in current_matches:
                point = _original_query_fill_reception(body, current_evidence, record, physical)
                if point.boot_id != data.image.boot_id or writer.query(
                    "SELECT book,actor,component FROM audit_log WHERE seq=?", (at,)
                ) != [(data.before.scope.book.value, "SYSTEM", "reconciliation.query-reception")]:
                    raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_OBSERVATION_CHANGED")
                current_points.add(point.received_mono_ns)
        if len(current_points) != 1:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_OBSERVATION_CHANGED")
        observed.extend(current_points)
    if data.fills.observed_mono_ns != min(observed):
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_CURRENT_OBSERVATION_CHANGED")


def _native_trade_fill_history_first_marker(
    writer: WriterConnection,
    audit: AuditLog,
    cause: OwnershipSystemQueryCause,
    event_sequence: int,
    source: NativeTradeCloseSourceRead,
    through_sequence: int,
) -> tuple[int, str]:
    markers = writer.query(
        "SELECT seq,row_hash FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
        ("reconciliation.native.full_pass", cause.query_sequence),
    )
    if (
        len(markers) != 1
        or type(markers[0][0]) is not int
        or type(markers[0][1]) is not str
        or not cause.query_sequence + 2 < markers[0][0] <= through_sequence
        or writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
            ("reconciliation.native.full_pass", event_sequence),
        )
        != [(markers[0][0],)]
        or writer.query("SELECT book,actor,component FROM audit_log WHERE seq=?", (markers[0][0],))
        != [(source.book.value, "SYSTEM", "reconciliation.native.publication")]
    ):
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_PRIOR_FULL_REQUIRED")
    sequence, row_hash = markers[0]
    if type(sequence) is not int or type(row_hash) is not str:
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_PRIOR_FULL_REQUIRED")
    marker = audit.payload(sequence)
    if (
        set(marker)
        != {
            "format",
            "native_pass_sha256",
            "financial_before_sha256",
            "financial_after_sha256",
            "position_absence_effects",
        }
        or marker["format"] != "trader.native-reconciliation-publication.v1"
        or type(marker["position_absence_effects"]) is not list
    ):
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_PRIOR_FULL_CHANGED")
    for field in ("native_pass_sha256", "financial_before_sha256", "financial_after_sha256"):
        value = marker[field]
        if (
            type(value) is not str
            or len(value) != _SHA256_HEX_LENGTH
            or any(character not in "0123456789abcdef" for character in value)
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_PRIOR_FULL_CHANGED")
    _native_trade_fill_history_financial_link(
        writer, audit, marker, sequence, event_sequence, source, through_sequence
    )
    return sequence, row_hash


def _native_trade_fill_history_financial_link(
    writer: WriterConnection,
    audit: AuditLog,
    marker: JsonObject,
    marker_sequence: int,
    event_sequence: int,
    source: NativeTradeCloseSourceRead,
    through_sequence: int,
) -> None:
    hashes = (
        marker["financial_before_sha256"],
        marker["financial_after_sha256"],
        source.financial_before_sha256,
    )
    coordinates: list[tuple[int, int]] = []
    for digest in hashes:
        if type(digest) is not str:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_FINANCIAL_REFERENCE_CHANGED")
        rows = writer.query(
            "SELECT seq,audit_seq FROM risk_publication WHERE snapshot_sha256=?", (digest,)
        )
        if len(rows) != 1:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_FINANCIAL_REFERENCE_CHANGED")
        publication_sequence, publication_audit = rows[0]
        if (
            type(publication_sequence) is not int
            or publication_sequence <= 0
            or type(publication_audit) is not int
            or publication_audit <= 0
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_FINANCIAL_REFERENCE_CHANGED")
        coordinates.append((publication_sequence, publication_audit))
    old_before, old_after, current_before = coordinates
    if (
        not old_before[0] <= old_after[0] <= current_before[0]
        or old_before[1] >= event_sequence
        or old_after[1] >= marker_sequence
        or current_before[1] > through_sequence
        or writer.query(
            "SELECT snapshot_sha256 FROM risk_publication "
            "WHERE audit_seq<? ORDER BY seq DESC LIMIT 1",
            (marker_sequence,),
        )
        != [(hashes[1],)]
    ):
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_FINANCIAL_INTERVAL_CHANGED")
    rows = writer.query(
        "SELECT seq,book,snapshot_json,snapshot_sha256,"
        "previous_snapshot_sha256,risk_head,audit_seq "
        "FROM risk_publication WHERE seq>=? AND seq<=? ORDER BY seq",
        (old_before[0], current_before[0]),
    )
    expected_sequence = old_before[0]
    previous: str | None = None
    for sequence, book, body, row_digest, prior, risk_head, audit_sequence in rows:
        if (
            type(sequence) is not int
            or sequence != expected_sequence
            or book != source.book.value
            or type(body) is not str
            or type(row_digest) is not str
            or type(risk_head) is not str
            or type(audit_sequence) is not int
            or not 0 < audit_sequence <= through_sequence
            or (previous is not None and prior != previous)
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_FINANCIAL_CHAIN_CHANGED")
        try:
            raw = body.encode("ascii")
        except UnicodeEncodeError as exc:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_FINANCIAL_BODY_CHANGED") from exc
        if (
            sha256(raw).hexdigest() != row_digest
            or writer.query(
                "SELECT action,book,actor,component FROM audit_log WHERE seq=?", (audit_sequence,)
            )
            != [
                (
                    "RISK_FINANCIAL_PUBLICATION",
                    source.book.value,
                    "SYSTEM",
                    "risk.financial.publication",
                )
            ]
            or audit.payload(audit_sequence)
            != {
                "table": "risk_publication",
                "sequence": sequence,
                "snapshot_sha256": row_digest,
                "previous_snapshot_sha256": prior,
                "risk_head": risk_head,
            }
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_FINANCIAL_BYTES_CHANGED")
        previous = row_digest
        expected_sequence += 1
    if expected_sequence != current_before[0] + 1 or previous != source.financial_before_sha256:
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_FINANCIAL_CHAIN_CHANGED")


def _check_native_system_query_history_protocol() -> None:
    """Check defining originals before invoking the history getter or fold."""
    _check_native_system_query_protocol()
    namespace, helpers, codecs, formats = _NATIVE_SYSTEM_QUERY_PROTOCOL_CAPSULE
    for name, original, code, original_globals in helpers:
        current = namespace.get(name)
        if (
            type(current) is not FunctionType
            or current is not original
            or current.__code__ is not code
            or current.__globals__ is not original_globals
            or original_globals is not namespace
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_PROTOCOL_CHANGED")
    if any(namespace.get(name) is not original for name, original in codecs) or (
        type(namespace.get("_SYSTEM_OWNERSHIP_FORMATS")) is not dict
        or tuple(dict.items(namespace["_SYSTEM_OWNERSHIP_FORMATS"])) != formats
    ):
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_PROTOCOL_CHANGED")
    actual = vars(_system_query_protocol)
    if (
        actual.get("_NATIVE_SYSTEM_QUERY_HISTORY_CAPSULE")
        is not _NATIVE_SYSTEM_QUERY_HISTORY_CAPSULE
        or actual.get("_native_system_query_history_protocol_pending")
        is not _NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_ORIGINAL
        or _NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_ORIGINAL.__code__
        is not _NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_CODE
        or _NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_ORIGINAL.__globals__ is not namespace
        or actual.get("_NATIVE_SYSTEM_QUERY_HISTORY_PENDING_ORIGINAL")
        is not _NATIVE_SYSTEM_QUERY_HISTORY_PENDING_ORIGINAL
        or _NATIVE_SYSTEM_QUERY_HISTORY_PENDING_ORIGINAL.__code__
        is not _NATIVE_SYSTEM_QUERY_HISTORY_PENDING_CODE
        or _NATIVE_SYSTEM_QUERY_HISTORY_PENDING_ORIGINAL.__globals__
        is not _NATIVE_SYSTEM_QUERY_HISTORY_PENDING_GLOBALS
        or _NATIVE_SYSTEM_QUERY_HISTORY_PENDING_GLOBALS is not namespace
    ):
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_PROTOCOL_CHANGED")
    _NATIVE_SYSTEM_QUERY_HISTORY_PROTOCOL_ORIGINAL()


def _native_trade_fill_close_parent_view(data: NativeTradeFillCloseData) -> NativeTradeCloseData:
    """Only common parent-reference DATA; never B1 encoding or B1 admission."""
    return NativeTradeCloseData(
        data.previous,
        data.image,
        data.before,
        data.after,
        data.evidence,
        data.effects,
        data.source,
        data.parent_algo_key,
    )


def _native_trade_fill_close_reference_binding(  # noqa: C901, PLR0912, PLR0915 -- Reuse original SYSTEM grammar, then bind actual original Source reception and B2 interval.
    writer: WriterConnection,
    audit: AuditLog,
    data: NativeTradeFillCloseData,
    source_sequence: int,
) -> None:
    _check_native_system_query_protocol()
    _native_trade_fill_close_data_bytes(data)
    document = loads_strict(data.source.publication_json)
    if type(document) is not dict or type(document.get("orders")) is not list:
        raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_QUERY_CHANGED")
    observed = []
    for fill, reference in zip(data.fills.fills, data.references, strict=True):
        prior = audit.payload(reference.prior_sequence)
        if (
            prior.get("table") != "order"
            or prior.get("after") != plain_object(reference.prior)
            or prior.get("effect_hash") != effect_hash(reference.prior)
            or reference.query_sequence + 2 >= source_sequence
        ):
            raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_PREDECESSOR_CHANGED")
        payload = audit.payload(reference.query_sequence)
        after = payload.get("after")
        if type(after) is not dict:
            raise RepositoryConflictError("RECON_FILL_CLOSE_QUERY_ROW_REQUIRED")
        row = OrderRow.model_validate_json(canonical_bytes(after), strict=True)
        _NATIVE_SYSTEM_QUERY_PROJECTION_PENDING_ORIGINAL(
            writer,
            audit,
            payload,
            row,
            reference.query_sequence,
            (reference.prior, reference.prior_sequence, reference.prior_economic_sequence),
        )
        dispatch = load_row(writer, DispatchRow, (key_text(reference.dispatch_key),), audit.clock)
        physical = load_row(writer, FillRow, reference.fill_key, audit.clock)
        if (
            dispatch is None
            or physical is None
            or physical.trade_ref != data.before.trade_id
            or writer.query(
                "SELECT audit_seq FROM fill WHERE venue_id=? AND venue=? "
                "AND symbol=? AND trade_id=?",
                reference.fill_key,
            )
            != [(reference.fill_sequence,)]
            or writer.query("SELECT action FROM audit_log WHERE seq=?", (reference.fill_sequence,))
            != [("OMS_SYSTEM_QUERY_FILL_RECORDED",)]
            or writer.query(
                "SELECT seq FROM audit_log WHERE action=? AND seq>? AND seq<? LIMIT 1",
                ("reconciliation.native.full_pass", reference.event_sequence, source_sequence),
            )
        ):
            raise RepositoryConflictError("RECON_FILL_CLOSE_PHYSICAL_FILL_CHANGED")
        record = DispatchRecord.from_body(loads_strict(dispatch.record_json.encode("ascii")))
        snapshot = audit.payload(reference.query_sequence + 1)
        selected = []
        for change in document["orders"]:
            if type(change) is not dict:
                raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_QUERY_CHANGED")
            if (
                TypeAdapter(DispatchKey).validate_json(canonical_bytes(change["key"]), strict=True)
                == reference.dispatch_key
            ):
                selected.append(change)
        if len(selected) != 1:
            raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_QUERY_CHANGED")
        change = selected[0]
        if (
            snapshot.get("format") != "trader.native-system-order.v2"
            or snapshot.get("dispatch") != dispatch.record_json
            or snapshot.get("before") != canonical_bytes(change["before"]).decode("ascii")
            or snapshot.get("after") != canonical_bytes(change["after"]).decode("ascii")
            or snapshot.get("evidence") != canonical_bytes(change["evidence"]).decode("ascii")
            or record.trade_id != data.before.trade_id
            or record.tx2_boot_id != data.image.boot_id
            or record.key.intent_id != data.image.intent_id
            or record.side is data.before.entry_side
        ):
            raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_SYSTEM_REQUIRED")
        encoded_evidence = snapshot.get("evidence")
        if type(encoded_evidence) is not str:
            raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_QUERY_CHANGED")
        evidence = TypeAdapter(OrderEvidence).validate_json(encoded_evidence, strict=True)
        encoded = note_payload(reference.dispatch_key, evidence)
        event_id = content_hash(
            {"dk": key_text(reference.dispatch_key), "evidence": loads_strict(encoded)}
        )
        if writer.query("SELECT audit_seq FROM order_event WHERE event_id=?", (event_id,)) != [
            (reference.event_sequence,)
        ]:
            raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_EVENT_CHANGED")
        fill_payload = audit.payload(reference.fill_sequence)
        reception = fill_payload.get("reception")
        if type(reception) is not dict:
            raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_RECEPTION_REQUIRED")
        note = audit.payload(reference.reception_sequence)
        if (
            note != reception
            or writer.query(
                "SELECT action,book,actor,component FROM audit_log WHERE seq=?",
                (reference.reception_sequence,),
            )
            != [
                (
                    "reconciliation.native.query-fill",
                    data.before.scope.book.value,
                    "SYSTEM",
                    "reconciliation.query-reception",
                )
            ]
            or reception.get("fill_json")
            != canonical_bytes(loads_strict(TypeAdapter(VenueFill).dump_json(fill))).decode("ascii")
        ):
            raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_RECEPTION_CHANGED")
        received = _original_query_fill_reception(note, evidence, record, physical)
        if received.boot_id != data.image.boot_id:
            raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_BOOT_REQUIRED")
        observed.append(received.received_mono_ns)
    if data.fills.observed_mono_ns != min(observed):
        raise RepositoryConflictError("RECON_FILL_CLOSE_OBSERVATION_CHANGED")


def _native_trade_close_source_data(payload: Mapping[str, object]) -> NativeTradeCloseSourceRead:
    if (
        set(payload) != {"format", "data_json", "key"}
        or payload["format"] != "trader.native-trade-close-source.v1"
        or type(payload["data_json"]) is not str
        or payload["key"]
        != content_hash({key: value for key, value in payload.items() if key != "key"})
    ):
        raise RepositoryConflictError("RECON_CLOSE_SOURCE_RECORD_CHANGED")
    encoded = payload["data_json"]
    if not isinstance(encoded, str):
        raise RepositoryConflictError("RECON_CLOSE_SOURCE_RECORD_CHANGED")
    data = _NATIVE_CLOSE_SOURCE_CODEC.validate_json(encoded, strict=True)
    if _native_trade_close_source_bytes(data) != encoded.encode("ascii"):
        raise RepositoryConflictError("RECON_CLOSE_SOURCE_RECORD_CHANGED")
    return data


def _native_trade_close_source_reference(
    writer: WriterConnection,
    audit: AuditLog,
    sequence: int,
    expected: NativeTradeCloseSourceRead,
) -> None:
    if (
        type(sequence) is not int
        or not 0 < sequence <= MAX_SQL_INT
        or writer.query(
            "SELECT action,book,actor,component FROM audit_log WHERE seq=?", (sequence,)
        )
        != [
            (
                "execution.native.trade_close.source_read",
                expected.book.value,
                "SYSTEM",
                "reconciliation.native.trade_close",
            )
        ]
    ):
        raise RepositoryConflictError("RECON_CLOSE_SOURCE_REFERENCE_CHANGED")
    actual = _native_trade_close_source_data(audit.payload(sequence))
    if actual != expected:
        raise RepositoryConflictError("RECON_CLOSE_SOURCE_REFERENCE_CHANGED")


def _native_trade_close_parent_reference(  # noqa: C901, PLR0912, PLR0915 -- Keep actual A/neutral predecessor and first-FULL interval checks together.
    writer: WriterConnection,
    audit: AuditLog,
    data: NativeTradeCloseData,
    source_sequence: int,
    *,
    before_sequence: int | None = None,
) -> None:
    image = data.image
    previous_rows: list[tuple[int, JsonObject]] = []
    for (sequence,) in writer.query(
        "SELECT seq FROM audit_log WHERE action=? ORDER BY seq",
        ("protection.native.cover",),
    ):
        if type(sequence) is not int:
            raise RepositoryConflictError("RECON_CLOSE_PARENT_REFERENCE_CHANGED")
        if before_sequence is not None and sequence >= before_sequence:
            break
        payload = audit.payload(sequence)
        if (payload.get("book"), payload.get("venue_id"), payload.get("trade_id")) == (
            image.book.value,
            image.venue_id.value,
            image.trade_id,
        ):
            previous_rows.append((sequence, payload))
    if not previous_rows:
        raise RepositoryConflictError("RECON_CLOSE_PARENT_REFERENCE_CHANGED")
    cover_sequence, previous = previous_rows[-1]
    if (
        previous.get("image_json") != data.previous.image.decode("ascii")
        or previous.get("image_sha256") != sha256(data.previous.image).hexdigest()
        or previous.get("intent_id") != data.previous.intent_id
        or previous.get("boot_id") != data.previous.boot_id
        or previous.get("financial_sha256") != data.previous.financial_sha256
    ):
        raise RepositoryConflictError("RECON_CLOSE_PARENT_REFERENCE_CHANGED")
    if data.parent_algo_key is None:
        if cover_sequence >= source_sequence:
            raise RepositoryConflictError("RECON_CLOSE_UNDECLARED_PARENT_CHANGED")
        return
    matches: list[tuple[int, str, JsonObject]] = []
    for sequence, action in writer.query(
        "SELECT seq,action FROM audit_log WHERE substr(action,1,?)=? ORDER BY seq",
        (len(_NATIVE_ALGO_PREFIX), _NATIVE_ALGO_PREFIX),
    ):
        if type(sequence) is not int or type(action) is not str:
            raise RepositoryConflictError("RECON_CLOSE_PARENT_REFERENCE_CHANGED")
        if before_sequence is not None and sequence >= before_sequence:
            break
        payload = audit.payload(sequence)
        if payload.get("key") == data.parent_algo_key:
            matches.append((sequence, action, payload))
    if len(matches) != 1:
        raise RepositoryConflictError("RECON_CLOSE_PARENT_REFERENCE_CHANGED")
    sequence, action, payload = matches[0]
    parent: NativeAlgoCheckpoint | NativeAlgoGroupCheckpoint | NativeAlgoChainCheckpoint
    if action == "execution.native.algo.pending":
        parent = _native_algo_pending_data(payload)
        outbox_kind = "PROTECTION_ALGO_PENDING"
    elif action == "execution.native.algo.group_pending":
        parent = _native_algo_group_pending_data(payload)
        outbox_kind = "PROTECTION_ALGO_GROUP_PENDING"
    elif action == "execution.native.algo.chain_pending":
        parent = _native_algo_chain_pending_data(payload)
        outbox_kind = "PROTECTION_ALGO_CHAIN_PENDING"
    else:
        raise RepositoryConflictError("RECON_CLOSE_PARENT_REFERENCE_CHANGED")
    if (
        payload.get("cover_audit_sequence") != cover_sequence
        or sequence != cover_sequence + 1
        or source_sequence >= cover_sequence
        or parent.image.image != data.previous.image
        or parent.image.trade_id != image.trade_id
        or parent.native_pass_sha256 != data.source.native_pass_sha256
        or parent.financial_before_sha256 != data.source.financial_before_sha256
        or parent.financial_after_sha256 != data.source.financial_after_sha256
        or writer.query("SELECT book,actor,component FROM audit_log WHERE seq=?", (sequence,))
        != [(image.book.value, "SYSTEM", "reconciliation.native.algo")]
        or writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND seq>? AND seq<? LIMIT 1",
            ("reconciliation.native.full_pass", source_sequence, sequence),
        )
    ):
        raise RepositoryConflictError("RECON_CLOSE_PARENT_INTERVAL_CHANGED")
    _native_algo_cover_reference(writer, audit, cover_sequence, parent)
    outbox = writer.query("SELECT seq FROM event_outbox WHERE audit_seq=?", (sequence,))
    if len(outbox) != 1 or type(outbox[0][0]) is not int:
        raise RepositoryConflictError("RECON_CLOSE_PARENT_OUTBOX_REQUIRED")
    events = read_events(writer, after=outbox[0][0] - 1, limit=1)
    if (
        len(events) != 1
        or events[0].kind != outbox_kind
        or events[0].audit_sequence != sequence
        or events[0].payload != payload
    ):
        raise RepositoryConflictError("RECON_CLOSE_PARENT_OUTBOX_CHANGED")
    if before_sequence is not None:
        # The independent historical reader runs only after B's final marker
        # exists. Keep the original chain's full source-membership proof too.
        if type(parent) is NativeAlgoChainCheckpoint:
            _native_algo_chain_source_binding(writer, audit, parent)
        if writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
            ("reconciliation.native.full_pass", sequence),
        ) != writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
            ("reconciliation.native.full_pass", source_sequence),
        ):
            raise RepositoryConflictError("RECON_CLOSE_PARENT_INTERVAL_CHANGED")


def _native_trade_close_pending_rows(  # noqa: C901, PLR0912, PLR0915 -- Closed source/A/B/physical cover/outbox/first marker join, no authority from a flag.
    writer: WriterConnection, audit: AuditLog, book: RiskBook, venue_id: VenueId
) -> tuple[NativeTradeClosePending, ...]:
    result: list[NativeTradeClosePending] = []
    seen: set[str] = set()
    source_passes: set[str] = set()
    for sequence, action in writer.query(
        "SELECT seq,action FROM audit_log WHERE substr(action,1,?)=? ORDER BY seq",
        (len(_NATIVE_CLOSE_PREFIX), _NATIVE_CLOSE_PREFIX),
    ):
        if type(sequence) is not int:
            raise RepositoryConflictError("RECON_CLOSE_PENDING_PREFIX_DAMAGED")
        payload = audit.payload(sequence)
        if action == "execution.native.trade_close.source_read":
            source = _native_trade_close_source_data(payload)
            _native_trade_close_source_reference(writer, audit, sequence, source)
            if source.native_pass_sha256 in source_passes:
                raise RepositoryConflictError("RECON_CLOSE_SOURCE_PASS_REPEATED")
            source_passes.add(source.native_pass_sha256)
            _native_trade_close_marker_reference(writer, audit, sequence, source)
            continue
        if action == "execution.native.trade_close.pending" and (
            payload.get("format") == "trader.native-trade-fill-close.history.v1"
        ):
            pending = _native_trade_fill_history_rows_pending(writer, audit, sequence, payload)
            if pending.key in seen:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_PENDING_REPEATED")
            seen.add(pending.key)
            if pending.data.image.book is book and pending.data.image.venue_id is venue_id:
                result.append(pending)
            continue
        if action == "execution.native.trade_close.pending" and (
            payload.get("format") == "trader.native-trade-close-pending.v2"
        ):
            pending = _native_trade_fill_close_rows_pending(writer, audit, sequence, payload)
            if pending.key in seen:
                raise RepositoryConflictError("RECON_FILL_CLOSE_PENDING_REPEATED")
            seen.add(pending.key)
            if pending.data.image.book is book and pending.data.image.venue_id is venue_id:
                result.append(pending)
            continue
        if action != "execution.native.trade_close.pending" or (
            set(payload)
            != {"format", "data_json", "key", "source_audit_sequence", "cover_audit_sequence"}
            or payload["format"] != "trader.native-trade-close-pending.v1"
            or type(payload["data_json"]) is not str
            or payload["key"]
            != content_hash({key: value for key, value in payload.items() if key != "key"})
        ):
            raise RepositoryConflictError("RECON_CLOSE_PENDING_PREFIX_DAMAGED")
        encoded = payload["data_json"]
        key = payload["key"]
        source_sequence = payload["source_audit_sequence"]
        cover_sequence = payload["cover_audit_sequence"]
        if (
            key in seen
            or type(source_sequence) is not int
            or type(cover_sequence) is not int
            or not 0 < source_sequence < cover_sequence < sequence <= MAX_SQL_INT
            or cover_sequence + 1 != sequence
        ):
            raise RepositoryConflictError("RECON_CLOSE_PENDING_REFERENCE_CHANGED")
        seen.add(key)
        data = _NATIVE_CLOSE_DATA_CODEC.validate_json(encoded, strict=True)
        if _native_trade_close_data_bytes(data) != encoded.encode("ascii"):
            raise RepositoryConflictError("RECON_CLOSE_PENDING_CODEC_CHANGED")
        # Independent historical causal verification, never a second live
        # selected reduction in codec preparation or the physical writer.
        if trade_step(data.before, data.evidence) != (data.after, data.effects):
            raise RepositoryConflictError("RECON_CLOSE_ORIGINAL_TRANSITION_CHANGED")
        image, source = data.image, data.source
        context = (image.book.value, "SYSTEM", "reconciliation.native.trade_close")
        if writer.query("SELECT book,actor,component FROM audit_log WHERE seq=?", (sequence,)) != [
            context
        ] or writer.query(
            "SELECT action,book,actor,component FROM audit_log WHERE seq=?", (cover_sequence,)
        ) != [("protection.native.cover", *context)]:
            raise RepositoryConflictError("RECON_CLOSE_AUDIT_OWNER_CHANGED")
        _native_trade_close_source_reference(writer, audit, source_sequence, source)
        expected_cover = plain_object(
            {
                "format": "trader.native-protection-cover.v1",
                "book": image.book.value,
                "venue_id": image.venue_id.value,
                "trade_id": image.trade_id,
                "intent_id": image.intent_id,
                "boot_id": image.boot_id,
                "entry_clients": image.entry_clients,
                "financial_sha256": source.financial_after_sha256,
                "image_sha256": sha256(image.image).hexdigest(),
                "image_json": image.image.decode("ascii"),
            }
        )
        if audit.payload(cover_sequence) != expected_cover:
            raise RepositoryConflictError("RECON_CLOSE_PHYSICAL_COVER_CHANGED")
        _native_trade_close_parent_reference(
            writer, audit, data, source_sequence, before_sequence=cover_sequence
        )
        outbox = writer.query("SELECT seq FROM event_outbox WHERE audit_seq=?", (sequence,))
        if len(outbox) != 1 or type(outbox[0][0]) is not int:
            raise RepositoryConflictError("RECON_CLOSE_PENDING_OUTBOX_REQUIRED")
        events = read_events(writer, after=outbox[0][0] - 1, limit=1)
        if (
            len(events) != 1
            or events[0].kind != "PROTECTION_TRADE_CLOSE_PENDING"
            or events[0].audit_sequence != sequence
            or events[0].payload != payload
        ):
            raise RepositoryConflictError("RECON_CLOSE_PENDING_OUTBOX_CHANGED")
        markers = writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
            ("reconciliation.native.full_pass", sequence),
        )
        if (
            len(markers) != 1
            or type(markers[0][0]) is not int
            or writer.query(
                "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
                ("reconciliation.native.full_pass", source_sequence),
            )
            != markers
        ):
            raise RepositoryConflictError("RECON_CLOSE_SOURCE_INTERVAL_CHANGED")
        marker = audit.payload(markers[0][0])
        if (
            writer.query("SELECT book,actor,component FROM audit_log WHERE seq=?", (markers[0][0],))
            != [(image.book.value, "SYSTEM", "reconciliation.native.publication")]
            or set(marker)
            != {
                "format",
                "native_pass_sha256",
                "financial_before_sha256",
                "financial_after_sha256",
                "position_absence_effects",
            }
            or marker["format"] != "trader.native-reconciliation-publication.v1"
            or marker["native_pass_sha256"] != source.native_pass_sha256
            or marker["financial_before_sha256"] != source.financial_before_sha256
            or marker["financial_after_sha256"] != source.financial_after_sha256
            or type(marker["position_absence_effects"]) is not list
        ):
            raise RepositoryConflictError("RECON_CLOSE_FINALIZED_MARKER_CHANGED")
        if image.book is book and image.venue_id is venue_id:
            result.append(
                NativeTradeClosePending(
                    key, data, source_sequence, cover_sequence, sequence, markers[0][0]
                )
            )
    return tuple(result)


def _native_trade_fill_history_rows_pending(  # noqa: C901 -- Actual historical and current audit/cover/outbox/FULL causal joins.
    writer: WriterConnection, audit: AuditLog, sequence: int, payload: JsonObject
) -> NativeTradeClosePending:
    _check_native_trade_fill_history_definitions()
    if (
        set(payload)
        != {"format", "data_json", "key", "source_audit_sequence", "cover_audit_sequence"}
        or payload["format"] != "trader.native-trade-fill-close.history.v1"
        or type(payload["data_json"]) is not str
        or type(payload["key"]) is not str
        or payload["key"]
        != content_hash({key: value for key, value in payload.items() if key != "key"})
        or type(payload["source_audit_sequence"]) is not int
        or type(payload["cover_audit_sequence"]) is not int
    ):
        raise RepositoryConflictError("RECON_FILL_CLOSE_PENDING_CODEC_CHANGED")
    encoded, key = payload["data_json"], payload["key"]
    source_sequence, cover_sequence = (
        payload["source_audit_sequence"],
        payload["cover_audit_sequence"],
    )
    if (
        not 0 < source_sequence < cover_sequence < sequence <= MAX_SQL_INT
        or cover_sequence + 1 != sequence
    ):
        raise RepositoryConflictError("RECON_FILL_CLOSE_PENDING_REFERENCE_CHANGED")
    data = _NATIVE_FILL_HISTORY_CLOSE_DATA_CODEC.validate_json(encoded, strict=True)
    if _native_trade_fill_history_close_data_bytes(data) != encoded.encode("ascii"):
        raise RepositoryConflictError("RECON_FILL_CLOSE_PENDING_CODEC_CHANGED")
    # Independent historical verification: no second live selected reduction
    # occurs in draft preparation, the codec or the original financial writer.
    try:
        moved, fill_effects = trade_step(data.before, data.fills)
        after, effects = trade_step(moved, data.evidence)
    except ValueError as exc:
        raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_TRANSITION_CHANGED") from exc
    if moved.open_quantity != 0 or (after, fill_effects + effects) != (data.after, data.effects):
        raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_TRANSITION_CHANGED")
    image, source = data.image, data.source
    context = image.book.value, "SYSTEM", "reconciliation.native.trade_close"
    if writer.query("SELECT book,actor,component FROM audit_log WHERE seq=?", (sequence,)) != [
        context
    ] or writer.query(
        "SELECT action,book,actor,component FROM audit_log WHERE seq=?", (cover_sequence,)
    ) != [("protection.native.cover", *context)]:
        raise RepositoryConflictError("RECON_FILL_CLOSE_AUDIT_OWNER_CHANGED")
    _native_trade_close_source_reference(writer, audit, source_sequence, source)
    _native_trade_fill_history_reference_binding(writer, audit, data, source_sequence)
    expected_cover = plain_object(
        {
            "format": "trader.native-protection-cover.v1",
            "book": image.book.value,
            "venue_id": image.venue_id.value,
            "trade_id": image.trade_id,
            "intent_id": image.intent_id,
            "boot_id": image.boot_id,
            "entry_clients": image.entry_clients,
            "financial_sha256": source.financial_after_sha256,
            "image_sha256": sha256(image.image).hexdigest(),
            "image_json": image.image.decode("ascii"),
        }
    )
    if audit.payload(cover_sequence) != expected_cover:
        raise RepositoryConflictError("RECON_FILL_CLOSE_COMPLETE_COVER_CHANGED")
    _native_trade_close_parent_reference(
        writer,
        audit,
        _native_trade_fill_history_parent_view(data),
        source_sequence,
        before_sequence=cover_sequence,
    )
    links = writer.query("SELECT seq FROM event_outbox WHERE audit_seq=?", (sequence,))
    if len(links) != 1 or type(links[0][0]) is not int:
        raise RepositoryConflictError("RECON_FILL_CLOSE_OUTBOX_REQUIRED")
    events = read_events(writer, after=links[0][0] - 1, limit=1)
    if (
        len(events) != 1
        or events[0].kind != "PROTECTION_TRADE_CLOSE_PENDING"
        or events[0].audit_sequence != sequence
        or events[0].payload != payload
    ):
        raise RepositoryConflictError("RECON_FILL_CLOSE_OUTBOX_CHANGED")
    marker = _native_trade_close_marker_reference(writer, audit, source_sequence, source)
    if writer.query(
        "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
        ("reconciliation.native.full_pass", sequence),
    ) != [(marker,)]:
        raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_INTERVAL_CHANGED")
    for reference in data.references:
        if writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
            ("reconciliation.native.full_pass", reference.event_sequence),
        ) != [(marker,)]:
            raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_INTERVAL_CHANGED")
    return NativeTradeClosePending(key, data, source_sequence, cover_sequence, sequence, marker)


def _native_trade_fill_close_rows_pending(  # noqa: C901 -- Actual B2 audit/cover/outbox/first-FULL causal joins.
    writer: WriterConnection, audit: AuditLog, sequence: int, payload: JsonObject
) -> NativeTradeClosePending:
    if (
        set(payload)
        != {"format", "data_json", "key", "source_audit_sequence", "cover_audit_sequence"}
        or payload["format"] != "trader.native-trade-close-pending.v2"
        or type(payload["data_json"]) is not str
        or type(payload["key"]) is not str
        or payload["key"]
        != content_hash({key: value for key, value in payload.items() if key != "key"})
        or type(payload["source_audit_sequence"]) is not int
        or type(payload["cover_audit_sequence"]) is not int
    ):
        raise RepositoryConflictError("RECON_FILL_CLOSE_PENDING_CODEC_CHANGED")
    encoded, key = payload["data_json"], payload["key"]
    source_sequence, cover_sequence = (
        payload["source_audit_sequence"],
        payload["cover_audit_sequence"],
    )
    if (
        not 0 < source_sequence < cover_sequence < sequence <= MAX_SQL_INT
        or cover_sequence + 1 != sequence
    ):
        raise RepositoryConflictError("RECON_FILL_CLOSE_PENDING_REFERENCE_CHANGED")
    data = _NATIVE_FILL_CLOSE_DATA_CODEC.validate_json(encoded, strict=True)
    if _native_trade_fill_close_data_bytes(data) != encoded.encode("ascii"):
        raise RepositoryConflictError("RECON_FILL_CLOSE_PENDING_CODEC_CHANGED")
    # Independent historical verification: no second live selected reduction
    # occurs in draft preparation, the codec or the original financial writer.
    try:
        moved, fill_effects = trade_step(data.before, data.fills)
        after, effects = trade_step(moved, data.evidence)
    except ValueError as exc:
        raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_TRANSITION_CHANGED") from exc
    if moved.open_quantity != 0 or (after, fill_effects + effects) != (data.after, data.effects):
        raise RepositoryConflictError("RECON_FILL_CLOSE_ORIGINAL_TRANSITION_CHANGED")
    image, source = data.image, data.source
    context = image.book.value, "SYSTEM", "reconciliation.native.trade_close"
    if writer.query("SELECT book,actor,component FROM audit_log WHERE seq=?", (sequence,)) != [
        context
    ] or writer.query(
        "SELECT action,book,actor,component FROM audit_log WHERE seq=?", (cover_sequence,)
    ) != [("protection.native.cover", *context)]:
        raise RepositoryConflictError("RECON_FILL_CLOSE_AUDIT_OWNER_CHANGED")
    _native_trade_close_source_reference(writer, audit, source_sequence, source)
    _native_trade_fill_close_reference_binding(writer, audit, data, source_sequence)
    expected_cover = plain_object(
        {
            "format": "trader.native-protection-cover.v1",
            "book": image.book.value,
            "venue_id": image.venue_id.value,
            "trade_id": image.trade_id,
            "intent_id": image.intent_id,
            "boot_id": image.boot_id,
            "entry_clients": image.entry_clients,
            "financial_sha256": source.financial_after_sha256,
            "image_sha256": sha256(image.image).hexdigest(),
            "image_json": image.image.decode("ascii"),
        }
    )
    if audit.payload(cover_sequence) != expected_cover:
        raise RepositoryConflictError("RECON_FILL_CLOSE_COMPLETE_COVER_CHANGED")
    _native_trade_close_parent_reference(
        writer,
        audit,
        _native_trade_fill_close_parent_view(data),
        source_sequence,
        before_sequence=cover_sequence,
    )
    links = writer.query("SELECT seq FROM event_outbox WHERE audit_seq=?", (sequence,))
    if len(links) != 1 or type(links[0][0]) is not int:
        raise RepositoryConflictError("RECON_FILL_CLOSE_OUTBOX_REQUIRED")
    events = read_events(writer, after=links[0][0] - 1, limit=1)
    if (
        len(events) != 1
        or events[0].kind != "PROTECTION_TRADE_CLOSE_PENDING"
        or events[0].audit_sequence != sequence
        or events[0].payload != payload
    ):
        raise RepositoryConflictError("RECON_FILL_CLOSE_OUTBOX_CHANGED")
    marker = _native_trade_close_marker_reference(writer, audit, source_sequence, source)
    if writer.query(
        "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
        ("reconciliation.native.full_pass", sequence),
    ) != [(marker,)]:
        raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_INTERVAL_CHANGED")
    for reference in data.references:
        if writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
            ("reconciliation.native.full_pass", reference.event_sequence),
        ) != [(marker,)]:
            raise RepositoryConflictError("RECON_FILL_CLOSE_SOURCE_INTERVAL_CHANGED")
    return NativeTradeClosePending(key, data, source_sequence, cover_sequence, sequence, marker)


def _native_trade_close_marker_reference(
    writer: WriterConnection, audit: AuditLog, sequence: int, source: NativeTradeCloseSourceRead
) -> int:
    markers = writer.query(
        "SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1",
        ("reconciliation.native.full_pass", sequence),
    )
    if len(markers) != 1 or type(markers[0][0]) is not int:
        raise RepositoryConflictError("RECON_CLOSE_FINALIZED_MARKER_REQUIRED")
    marker_sequence = markers[0][0]
    marker = audit.payload(marker_sequence)
    if (
        writer.query("SELECT book,actor,component FROM audit_log WHERE seq=?", (marker_sequence,))
        != [(source.book.value, "SYSTEM", "reconciliation.native.publication")]
        or set(marker)
        != {
            "format",
            "native_pass_sha256",
            "financial_before_sha256",
            "financial_after_sha256",
            "position_absence_effects",
        }
        or marker["format"] != "trader.native-reconciliation-publication.v1"
        or marker["native_pass_sha256"] != source.native_pass_sha256
        or marker["financial_before_sha256"] != source.financial_before_sha256
        or marker["financial_after_sha256"] != source.financial_after_sha256
        or type(marker["position_absence_effects"]) is not list
    ):
        raise RepositoryConflictError("RECON_CLOSE_FINALIZED_MARKER_CHANGED")
    return marker_sequence


# Defining-module original; a consumer never captures a substituted class slot.
_SYSTEM_QUERY_INVENTORY_ORIGINAL = NativeReconRepository._system_query_inventory_pending  # noqa: SLF001 -- Defining-module original.

_NATIVE_TRADE_FILL_CLOSE_ORIGINAL_METHODS = (
    NativeReconRepository._trade_fill_close_references_pending,  # noqa: SLF001 -- Defining-module original.
    NativeReconRepository._trade_fill_close_checkpoint_pending,  # noqa: SLF001
)
_NATIVE_TRADE_FILL_CLOSE_BYTES_ORIGINAL = _native_trade_fill_close_data_bytes


def _check_native_trade_fill_history_definitions() -> None:
    """Defining new DATA/operation identities before constructor/field access."""
    _check_native_system_query_history_protocol()
    namespace, functions, definitions = _NATIVE_TRADE_FILL_HISTORY_CAPSULE
    if (
        namespace is not _NATIVE_TRADE_FILL_HISTORY_NAMESPACE
        or namespace.get("_NATIVE_TRADE_FILL_HISTORY_CAPSULE")
        is not _NATIVE_TRADE_FILL_HISTORY_CAPSULE
        or namespace.get("NativeReconRepository") is not _NATIVE_TRADE_FILL_HISTORY_STORE_CLASS
        or functions is not _NATIVE_TRADE_FILL_HISTORY_FUNCTIONS
        or definitions is not _NATIVE_TRADE_FILL_HISTORY_DEFINITIONS
        or namespace.get("_NATIVE_FILL_HISTORY_CLOSE_DATA_CODEC")
        is not _NATIVE_TRADE_FILL_HISTORY_CODEC_ORIGINAL
    ):
        raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_DEFINITION_CHANGED")
    for name, original, code, original_globals in functions:
        current = (
            vars(_NATIVE_TRADE_FILL_HISTORY_STORE_CLASS).get(name.split(".")[1])
            if name.startswith("NativeReconRepository.")
            else namespace.get(name)
        )
        if (
            type(current) is not FunctionType
            or current is not original
            or current.__code__ is not code
            or current.__globals__ is not original_globals
            or original_globals is not namespace
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_DEFINITION_CHANGED")
    for name, kind, mro, attributes, methods in definitions:
        if namespace.get(name) is not kind or kind.__mro__ != mro:
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_DEFINITION_CHANGED")
        actual = vars(kind)
        if any(
            actual.get(field, _NATIVE_TRADE_FILL_HISTORY_ABSENT) is not original
            for field, original in attributes
        ):
            raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_DEFINITION_CHANGED")
        for original, code, original_globals in methods:
            if original.__code__ is not code or original.__globals__ is not original_globals:
                raise RepositoryConflictError("RECON_HISTORY_CLOSE_ORIGINAL_DEFINITION_CHANGED")


_NATIVE_TRADE_FILL_HISTORY_NAMESPACE = globals()
_NATIVE_TRADE_FILL_HISTORY_ABSENT = object()
_NATIVE_TRADE_FILL_HISTORY_STORE_CLASS = NativeReconRepository
_NATIVE_TRADE_FILL_HISTORY_CODEC_ORIGINAL = _NATIVE_FILL_HISTORY_CLOSE_DATA_CODEC
_NATIVE_TRADE_FILL_HISTORY_FUNCTIONS = tuple(
    (name, function, function.__code__, function.__globals__)
    for name, function in (
        (
            "NativeReconRepository._trade_fill_history_references_pending",
            NativeReconRepository._trade_fill_history_references_pending,  # noqa: SLF001 -- Defining-module original.
        ),
        (
            "NativeReconRepository._trade_fill_history_checkpoint_pending",
            NativeReconRepository._trade_fill_history_checkpoint_pending,  # noqa: SLF001 -- Defining-module original.
        ),
        ("_native_trade_fill_history_shape_view", _native_trade_fill_history_shape_view),
        (
            "_native_trade_fill_history_close_data_bytes",
            _native_trade_fill_history_close_data_bytes,
        ),
        ("_native_trade_fill_history_fresh_view", _native_trade_fill_history_fresh_view),
        ("_native_trade_fill_history_parent_view", _native_trade_fill_history_parent_view),
        (
            "_native_trade_fill_history_reference_binding",
            _native_trade_fill_history_reference_binding,
        ),
        ("_native_trade_fill_history_first_marker", _native_trade_fill_history_first_marker),
        ("_native_trade_fill_history_financial_link", _native_trade_fill_history_financial_link),
        ("_native_trade_fill_history_rows_pending", _native_trade_fill_history_rows_pending),
        (
            "_check_native_trade_fill_history_definitions",
            _check_native_trade_fill_history_definitions,
        ),
        (
            "_check_native_system_query_history_protocol",
            _check_native_system_query_history_protocol,
        ),
        ("_native_trade_fill_close_data_bytes", _native_trade_fill_close_data_bytes),
        ("_native_trade_fill_close_reference_binding", _native_trade_fill_close_reference_binding),
    )
)
_NATIVE_TRADE_FILL_HISTORY_DEFINITIONS = tuple(
    (
        kind.__name__,
        kind,
        kind.__mro__,
        tuple(
            (name, vars(kind).get(name, _NATIVE_TRADE_FILL_HISTORY_ABSENT))
            for name in (
                *fields,
                "__init__",
                "__new__",
                "__getattribute__",
                "__getattr__",
                "__hash__",
                "__eq__",
                "__setattr__",
                "__delattr__",
                "__slots__",
                "__dict__",
            )
        ),
        tuple(
            (value, value.__code__, value.__globals__)
            for name, value in vars(kind).items()
            if name
            in (
                *fields,
                "__init__",
                "__new__",
                "__getattribute__",
                "__getattr__",
                "__hash__",
                "__eq__",
                "__setattr__",
                "__delattr__",
            )
            and type(value) is FunctionType
        ),
    )
    for kind, fields in (
        (
            NativeTradeFillHistoryCloseData,
            (
                "previous",
                "image",
                "before",
                "after",
                "fills",
                "evidence",
                "effects",
                "source",
                "parent_algo_key",
                "references",
                "historical_references",
            ),
        ),
        (
            NativeTradeFillHistoricalReference,
            (
                "dispatch_key",
                "fill_key",
                "history",
                "event_sequence",
                "fill_sequence",
                "snapshot_sequence",
                "reception_sequence",
                "first_full_marker_sequence",
                "first_full_marker_row_hash",
            ),
        ),
        (
            NativeTradeFillCloseData,
            (
                "previous",
                "image",
                "before",
                "after",
                "fills",
                "evidence",
                "effects",
                "source",
                "parent_algo_key",
                "references",
            ),
        ),
        (
            NativeTradeFillReference,
            (
                "dispatch_key",
                "fill_key",
                "prior",
                "prior_sequence",
                "prior_economic_sequence",
                "event_sequence",
                "fill_sequence",
                "query_sequence",
                "reception_sequence",
            ),
        ),
        (
            NativeTradeCloseData,
            (
                "previous",
                "image",
                "before",
                "after",
                "evidence",
                "effects",
                "source",
                "parent_algo_key",
            ),
        ),
    )
)
_NATIVE_TRADE_FILL_HISTORY_CAPSULE = (
    _NATIVE_TRADE_FILL_HISTORY_NAMESPACE,
    _NATIVE_TRADE_FILL_HISTORY_FUNCTIONS,
    _NATIVE_TRADE_FILL_HISTORY_DEFINITIONS,
)
_NATIVE_TRADE_FILL_HISTORY_ORIGINALS = tuple(
    (function, code, original_globals)
    for _name, function, code, original_globals in _NATIVE_TRADE_FILL_HISTORY_FUNCTIONS
)
