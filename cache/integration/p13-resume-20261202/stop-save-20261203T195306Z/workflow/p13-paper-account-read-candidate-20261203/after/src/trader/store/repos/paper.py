# ruff: noqa: SLF001 -- Same-package Writer, native Work and physical-result custody.
"""One original FULL paper.db transaction owns mirrors and complete replay state.

The audited outbox is the append-only versioned engine journal. It is not a
PAPER risk-root issuer, virtual-account importer or a LIVE repository.

Storage (PR #41 review). A transition is audited either as an exact flat delta
against the previous revision of its scope or as a complete checkpoint. Both
bind the SHA-256 of the complete canonical transition and of its base, and every
reader re-derives those bytes from the audited payload before decoding. The
writer proves the same before it writes: the bytes a reader would re-derive from
the row (the checkpoint itself, or the delta applied to the verified previous
revision) must hash to the audited digest. A delta that does not is written as a
checkpoint instead, and a checkpoint that does not is refused, so the replay this
repository keeps of its own commits is always the one a reader rebuilds. A
checkpoint is written at genesis and whenever the deltas since the last one add
up to its size, so storage grows linearly and any revision is rebuilt from at
most one checkpoint plus deltas no larger than it. Rows written before this
format (one complete "transition" object) stay readable and count as
checkpoints.

Verification. A repository keeps the replay it verified (lineage, mirrors and
the financial chain). A later call verifies only what was appended after it, and
only while the writer connection proves that nothing but this repository's own
commit or acknowledgement wrote since: ``total_changes()`` covers this
connection and ``PRAGMA data_version`` every other one. Any other write discards
the replay and verifies the whole audit chain, every row and every mirror again
from genesis, exactly as before.
"""

from __future__ import annotations

import asyncio
import weakref
from asyncio import get_running_loop
from bisect import bisect_right
from contextlib import nullcontext
from contextvars import copy_context
from dataclasses import dataclass, field
from decimal import Decimal
from functools import partial
from hashlib import sha256
from threading import Lock
from typing import TYPE_CHECKING, Any, Final, Protocol, cast

from pydantic import TypeAdapter

from trader.risk.commit_admission import commit_admission, commit_moment, current_restriction
from trader.risk.memory_store import PreparedDecision, PreparedStateEvents, Stale
from trader.risk.native_paper import (
    NativePaperBackend,
    NativePaperCalculation,
    NativePaperJournalPhysicalCommit,
    NativePaperMachineSnapshot,
    NativePaperPhysicalCommit,
    NativePaperPublicationCalculation,
    NativePaperPublicationResult,
    NativePaperRestoreData,
    NativePaperRiskRepository,
    NativePaperSystemCommitReceipt,
    NativePaperSystemPhase,
    NativePaperWork,
    NativePaperWorkKind,
    PaperDecisionCalculation,
    PaperEntryCalculation,
    PaperExpiryCalculation,
    PaperJournalCalculation,
    PaperObservedCalculation,
    PaperPrimaryEffectDebt,
    PaperStateCalculation,
    PaperSystemCalculation,
    _account_native_paper_journal,
    _account_native_paper_system,
    _check_native_paper_journal,
    _check_native_paper_system,
    _issue_native_paper_backend,
    _issue_native_paper_commit,
    _issue_native_paper_journal_commit,
    _issue_native_paper_system_commit,
    _NativePaperJournalInput,
    _NativePaperObservedInput,
    _NativePaperQueryInput,
    _primary_observed_data,
    _primary_query_data,
    _primary_reservation,
    decode_paper_root,
    encode_native_paper_genesis,
    native_paper_machine_snapshot_type,
    native_paper_query_disposition_writer,
    native_paper_system_calculation_type,
    native_paper_system_commit_type,
    paper_root_bytes,
    prepare_native_paper_decision,
    prepare_native_paper_entry,
    prepare_native_paper_expiry,
    prepare_native_paper_journal,
    prepare_native_paper_observed,
    prepare_native_paper_query,
    prepare_native_paper_states,
    prepare_native_paper_system,
)
from trader.risk.paper_config import (
    NativePaperConfigurationCommit,
    NativePaperConfigurationOwner,
    NativePaperConfigurationResult,
    NativePaperConfigurationWork,
    PaperConfigurationUnavailable,
    _issue_native_configuration_commit,
    _issue_native_configuration_result,
    _NativeConfigurationObservation,
    _NativeConfigurationRecord,
)
from trader.risk.replay_scope import _publish_job_replay_scope
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import SqlValue, WriterConnection
from trader.store.migrate import require_full
from trader.store.repos import paper_delta, paper_protection
from trader.store.repos.base import (
    RepositoryConflictError,
    RepositoryError,
    codec_payload,
    effect_hash,
    effect_key,
    insert_pending,
    load_row,
    native,
    outbox_pending,
    sql_values,
)
from trader.store.repos.events import Outbox, OutboxEvent, read_events
from trader.store.repos.models import PaperFillRow, PaperOrderRow
from trader.store.repos.paper_account import (
    PaperAccountCursorChangedError,
    PaperAccountPage,
    PaperAccountReadLimitError,
    PaperAccountUnknownScopeError,
    account_frame,
    encode_account_frame,
)
from trader_domain.paper_account_read import PaperAccountReadCut, PaperAccountSourceRef
from trader.store.repos.paper_financial import FINANCIAL_EVENT_KIND, PaperFinancialRepository
from trader.store.repos.paper_risk import (
    PAPER_CONFIGURATION_EVENT_KIND,
    PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
    PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
    PAPER_RISK_EVENT_KIND,
    NativePaperPrimaryReadDeadlineError,
    PaperConfigurationEvent,
    PaperConfigurationPublication,
    PaperRiskEvent,
    PaperRiskPublication,
    PaperRiskRepository,
    VerifiedPrimaryQuery,
    _dispatch_record_from_json,
    _native_system_journal_value,
    _PrimaryQueryFullData,
)
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord, note_payload
from trader_domain.exec_machine import (
    TERMINAL,
    EffectKind,
    EvidenceSource,
    LocalAction,
    OrderRecord,
    PendingOp,
)
from trader_domain.financial_job_scope import financial_job_scope, once_by_bytes
from trader_domain.paper_config import native_paper_configuration_bytes
from trader_domain.paper_financial import encode_financial
from trader_domain.paper_money import PAPER_MONEY_CODEC_FIELD, PaperMoneyCodec
from trader_domain.paper_native_flat import NativeFlatInstrumentGenesis
from trader_domain.paper_ports import (
    PaperFillFacts,
    PaperOrderFacts,
    PaperSaved,
    PaperTransition,
    decode_transition,
    encode_transition,
)
from trader_domain.paper_results import (
    PAPER_UNREPLAYED_GAP_KIND,
    PaperResultBatch,
    PaperUnreplayedGap,
    eligible_paper_results,
    restart_gaps,
    result_batch,
)
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import NativePaperSource, NativePaperSourceV2
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_records import JsonObject, JsonValue, canonical_json, plain_object
from trader_domain.risk_reservations import ReservationPhase
from trader_domain.venue_models import VenueOrder, VenueScope

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from trader.risk.commit_admission import CommitMoment
    from trader.risk.memory_store import _Root
    from trader.risk.native_paper import _QueryDisposition
    from trader.store.repos.paper_protection import (
        NativePaperProtectionCensus,
        ProtectionCheckpointDeliveryData,
    )
    from trader_domain.paper_financial import (
        PaperFinancialCut,
        PaperFinancialInputs,
        PaperFinancialPolicy,
        PaperFinancialSource,
    )
    from trader_domain.risk_ports import GateAnswer
    from trader_domain.risk_replay import DecisionContextV3
    from trader_domain.risk_reservations import ReservationItem, ReservationLedger

    class _NativeEconomicVenue(Protocol):
        @property
        def scope(self) -> VenueScope: ...


_KIND = "PAPER_TRANSITION_V1"
_BATCH = 256
_MONEY_CODEC = PaperMoneyCodec.DERIVED_V1
_STORAGE: Final = "PAPER_TRANSITION_DELTA_V1"
_STORED: Final = frozenset(
    {
        "scope",
        "revision",
        "storage",
        "transition_sha256",
        "base_sha256",
        "checkpoint",
        "delta",
        "effects",
    }
)


def _in_job_scope[T](read: Callable[[WriterConnection], T]) -> Callable[[WriterConnection], T]:
    """One Writer read job in the publish-job scope (VALIDATE-SOURCE-ONCE-PER-JOB-20261120).

    Measured DIAG-PERSIST-3993f00c-B / ab4037cc-B (x86): the observation's history read and
    the Stage A source read ran without a job scope, so each encoded the same immutable cut
    and policy again at every use. Inside one job each is encoded and checked once; the job
    has no await, and its entries end with it.
    """

    def job(writer: WriterConnection) -> T:
        with _publish_job_replay_scope():
            return read(writer)

    return job


def _scope(scope: VenueScope) -> str:
    if type(scope) is not VenueScope or scope.book is not RiskBook.PAPER:
        raise RepositoryError("PAPER_SCOPE_REQUIRED")
    return canonical_json(plain_object(loads_strict(scope.model_dump_json().encode("utf-8"))))


def _after_retired_economic(
    value: PaperRiskEvent, economic: PaperRiskPublication, cut: PaperFinancialCut
) -> PaperRiskEvent:
    """The retiring risk STEP follows its same-FULL ECONOMIC publication and re-saved cut."""
    return value.model_copy(
        update={
            "parent_publication_id": economic.event_id,
            "policy_sha256": cut.policy_sha256,
            "economic_event_id": economic.value.economic_event_id,
            "economic_audit_sequence": economic.value.economic_audit_sequence,
            "economic_cut_sha256": sha256(encode_financial(cut)).hexdigest(),
        }
    )


def _order(facts: PaperOrderFacts, revision: int) -> PaperOrderRow:
    normal, algo, context = facts.normal, facts.conditional, facts.context
    row = algo if algo is not None else normal
    if row is None or row.client_id is None:
        raise RepositoryError("PAPER_CLIENT_ID_REQUIRED")
    return native(
        PaperOrderRow(
            client_id=row.client_id,
            intent_id=context.dispatch_key.intent_id,
            order_id=None if normal is None else normal.order_id,
            algo_id=None if algo is None else algo.algo_id,
            kind="ORDER" if algo is None else "ALGO",
            side=row.side.value,
            order_type=row.order_type.value if isinstance(row, VenueOrder) else row.algo_type.value,
            tif=None if row.tif is None else row.tif.value,
            qty=row.quantity,
            price=row.price if isinstance(row, VenueOrder) else row.limit_price,
            trigger=None if algo is None else algo.trigger_price,
            reduce_only=row.reduce_only is True,
            close_position=None if algo is None else algo.close_position,
            state="ACKED" if row.status.value == "NEW" else row.status.value,
            pending_op="NONE",
            cum_qty=normal.executed_quantity if normal is not None else Decimal(0),
            avg_price=None if normal is None else normal.average_price,
            terminal_unfilled_qty=None,
            er=None,
            last_source=EvidenceSource.LOCAL.value,
            last_exchange_T=row.update_time_ms,
            origin=context.origin,
            purpose=context.dispatch_key.purpose.value,
            attempt=context.dispatch_key.attempt,
            book=RiskBook.PAPER,
            venue_id=row.scope.venue_id,
            venue=row.key.segment,
            symbol=row.key.symbol,
            family=row.family,
            margin_asset=None,
            limit_set_hash=context.limit_set_hash,
            verdict_id=context.verdict_id,
            reservation_id=context.reservation_id,
            strategy_version_id=context.strategy_version_id,
            decision_id=context.decision_id,
            live_stage=None,
            journal_source="DB",
            revision=revision,
            ts_utc_ns=facts.utc_ns,
        )
    )


def _fill(facts: PaperFillFacts) -> PaperFillRow:
    row = facts.fill
    return native(
        PaperFillRow(
            book=RiskBook.PAPER,
            venue_id=row.scope.venue_id,
            venue=row.key.segment,
            symbol=row.key.symbol,
            trade_id=row.trade_id,
            order_id=row.order_id,
            client_id=row.client_id,
            trade_ref=None,
            side=row.side.value,
            qty=row.quantity,
            price=row.price,
            commission=row.commission,
            commission_asset=row.commission_asset,
            realized_pnl=row.realized_pnl,
            event_time_ms=row.event_time_ms,
            ownership=row.ownership.value,
            ts_utc_ns=facts.utc_ns,
        )
    )


def _client_id(facts: PaperOrderFacts) -> str | None:
    row = facts.conditional if facts.conditional is not None else facts.normal
    return None if row is None else row.client_id


def _fill_key(row: PaperFillRow) -> tuple[str, str, str, str]:
    return (row.venue_id.value, row.venue.value, row.symbol, row.trade_id)


def _reproduces(base: JsonObject, change: list[JsonValue], digest: str) -> bool:
    """Whether a reader applying ``change`` to ``base`` re-derives the ``digest`` bytes."""
    try:
        rebuilt = paper_delta.apply(base, change)
    except AuditIntegrityError:
        return False
    return sha256(canonical_json(rebuilt).encode("ascii")).hexdigest() == digest


class _CommitAdmissionStale(Exception):  # noqa: N818 -- A no-effect refusal signal, not an error.
    """Raised inside a DECISION FULL transaction when the commit-time content admission
    refuses; the empty transaction rolls back and the Writer returns Stale DATA."""


def _require_admitted(reason: str | None) -> None:
    """Refuse the DECISION FULL (no write) when the content admission names a reason."""
    if reason is not None:
        raise _CommitAdmissionStale(reason)


def _entry_restriction(
    entry: tuple[DecisionContextV3 | None, GateAnswer], latest: _Root, moment: CommitMoment | None
) -> str | None:
    """What NOW forbids the TX1 PRIMARY dispatch of a retained approval (OQ6), judged inside
    its ENTRY FULL on the CURRENT Root; an approval without its v3 context refuses."""
    context, answer = entry
    if context is None:
        return "DECISION_CONTEXT_REQUIRED"
    return current_restriction(context, answer, latest, moment)


def _require_entry_unrestricted(reason: str | None) -> None:
    """Refuse the TX1 ENTRY FULL (the empty transaction rolls back: no FULL, no receipt).

    Fail-closed like every in-FULL refusal: the runtime's own post-return Work check re-runs
    the same restriction on an unaccounted ENTRY and retires the runtime, so a non-closing
    ENTRY result would not stay open there either (the restriction cannot be retried away).
    """
    if reason is not None:
        raise RepositoryConflictError("PAPER_ENTRY_CURRENT_RESTRICTION:" + reason)


@dataclass(frozen=True, slots=True)
class _Revision:
    operation_id: str
    sequence: int
    audit_sequence: int
    event_id: str
    sha256: str
    checkpoint: bool


@dataclass(frozen=True, slots=True)
class _Stored:
    """One audited payload re-derived into the complete canonical transition object."""

    obj: JsonObject
    raw: bytes
    sha256: str
    checkpoint: bool
    size: int


@dataclass(slots=True)
class _Chain:
    """The verified replay of one PAPER scope."""

    scope: VenueScope
    genesis: PaperSaved
    latest: PaperSaved
    obj: JsonObject
    revisions: list[_Revision] = field(default_factory=list)
    sequences: list[int] = field(default_factory=list)
    operations: dict[str, int] = field(default_factory=dict)
    checkpoint_size: int = 0
    delta_bytes: int = 0
    orders: dict[str, PaperOrderRow] = field(default_factory=dict)
    order_facts: dict[str, PaperOrderFacts] = field(default_factory=dict)
    fills: dict[str, PaperFillRow] = field(default_factory=dict)
    fill_facts: dict[str, PaperFillFacts] = field(default_factory=dict)
    changed_orders: set[str] = field(default_factory=set)
    changed_fills: set[str] = field(default_factory=set)
    fills_removed: bool = False
    mirrored: bool = False


@dataclass(frozen=True, slots=True)
class _Trust:
    """The writer state at which the replay equals the database plus own known writes."""

    writer: weakref.ref[WriterConnection]
    fingerprint: tuple[int, int]


@dataclass(frozen=True, slots=True)
class _Known:
    """An outbox payload this repository itself just committed, with what it encodes."""

    text: str
    saved: PaperSaved | None = None
    stored: _Stored | None = None
    cut: PaperFinancialCut | None = None
    checkpoint: tuple[_Trust, int, int, paper_protection.PaperProtectionOrigin, str] | None = None


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativeFlatHistory:
    """Startup census and its actual Writer/fingerprint."""

    scopes: tuple[VenueScope, ...]
    latest: tuple[PaperSaved | None, ...]
    financial: PaperFinancialCut | None
    risk: NativePaperSourceV2 | None
    fingerprint: tuple[int, int]
    writer: weakref.ReferenceType[WriterConnection] | None = None


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativePaperEventWindow:
    """Owned event read associated with its retained delivery operation."""

    scope: VenueScope
    cursor: tuple[int, int] | None
    batches: tuple[PaperSaved, ...]
    fingerprint: tuple[int, int]
    paper: weakref.ReferenceType[PaperRepository] | None = None
    operation: weakref.ReferenceType[object] | None = None
    writer: weakref.ReferenceType[WriterConnection] | None = None


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativeEconomicFull:
    """Issued immediately after the original transaction exits, before replay/install."""

    paper: weakref.ReferenceType[PaperRepository]
    operation: object
    saved: PaperSaved
    previous_digest: str
    writer: WriterConnection
    backend: NativePaperBackend
    before: object
    machine_before: NativePaperMachineSnapshot
    transition_sha256: str


@dataclass(frozen=True, slots=True, eq=False, weakref_slot=True)
class _NativeEconomicCommit:
    """Verified successor of an actual registered FULL; never a caller-made grant."""

    full: _NativeEconomicFull
    publication: object
    source: NativePaperSourceV2
    machine: NativePaperMachineSnapshot


# These entries are deliberate physical debt while an operation is retained.
# The original Store removes them only after accounting, install and Writer reap.
_ECONOMIC_FULLS: weakref.WeakKeyDictionary[
    PaperRepository, dict[int, tuple[object, _NativeEconomicFull]]
] = weakref.WeakKeyDictionary()
_ECONOMIC_COMMITS: weakref.WeakKeyDictionary[
    PaperRepository, dict[int, tuple[object, _NativeEconomicCommit]]
] = weakref.WeakKeyDictionary()


class _NativeFlatSource(Protocol):
    """Store-to-Source lifecycle interface, without importing the service layer."""

    def require_policy(self, policy: PaperFinancialPolicy) -> None: ...
    def check_economic_store(self, paper: PaperRepository) -> None: ...
    def check_economic_operation(
        self,
        paper: PaperRepository,
        venue: _NativeEconomicVenue,
        operation: object,
        writer: WriterConnection,
    ) -> None: ...
    def check_economic_retirement(self, paper: PaperRepository, operation: object) -> None: ...
    def primary_delivery_owner(
        self, paper: PaperRepository, venue: object, *, caller: bool
    ) -> tuple[object, VenueScope]: ...
    def check_primary_delivery(
        self, paper: PaperRepository, venue: object, operation: object, writer: WriterConnection
    ) -> None: ...
    def primary_observation_saved(self, reception: object) -> PaperSaved: ...
    def retired_installed(self, paper: PaperRepository, saved: PaperSaved) -> None: ...
    def economic_commit_operation(
        self, paper: PaperRepository, original: PaperTransition, proposed: PaperTransition
    ) -> object: ...
    async def prepare_commit(
        self, paper: PaperRepository, original: PaperTransition, proposed: PaperTransition
    ) -> None: ...
    def finish_commit(self, proposed: PaperTransition) -> None: ...
    def before_full(
        self, paper: PaperRepository, proposed: PaperTransition, writer: WriterConnection
    ) -> None: ...
    def economic_predecessor(
        self, paper: PaperRepository, operation: object, writer: WriterConnection
    ) -> tuple[object, str, NativePaperBackend, NativePaperMachineSnapshot]: ...
    def account_economic_commit(
        self, paper: PaperRepository, operation: object, receipt: object, writer: WriterConnection
    ) -> None: ...
    async def after_full(self, proposed: PaperTransition) -> None: ...
    def initial_state_unit(
        self, cut: object, work: NativePaperWork, writer: WriterConnection
    ) -> PreparedStateEvents: ...
    def operating_state_unit(
        self, cut: object, work: NativePaperWork, writer: WriterConnection
    ) -> PreparedStateEvents: ...
    def protection_cover_kind(self) -> type[object]: ...
    def require_protection_checkpoint(
        self, captured: object, writer: WriterConnection
    ) -> JsonObject: ...
    def protection_checkpoint_read_deadline(
        self, captured: object, writer: WriterConnection
    ) -> int: ...
    def protection_checkpoint_delivery(
        self, captured: object, writer: WriterConnection
    ) -> ProtectionCheckpointDeliveryData | None: ...
    def protection_delivery_lent(self, captured: object) -> bool: ...
    def check_protection_delivery(
        self, captured: object, writer: WriterConnection
    ) -> ProtectionCheckpointDeliveryData: ...


@dataclass(slots=True)
class _PrimaryQueryDelivery:
    writer: WriterConnection
    journal: PaperRiskRepository
    paper: PaperRepository
    work: NativePaperWork
    captured: _NativePaperQueryInput
    disposition: _QueryDisposition
    data: _PrimaryQueryFullData
    used: bool = False


def _native_flat_source_ports(source: object, policy: PaperFinancialPolicy) -> _NativeFlatSource:
    result = cast("_NativeFlatSource", source)
    result.require_policy(policy)
    return result


def _native_primary_observed_value(
    machine: NativePaperMachineSnapshot,
    captured: _NativePaperObservedInput,
    calculated: PaperObservedCalculation,
    current: PaperRiskPublication,
    cut: PaperFinancialCut,
) -> PaperRiskEvent:
    old_dispatch = dict(machine.dispatches).get(captured.record.key)
    old_order = dict(machine.orders).get(captured.record.key)
    if old_dispatch is None or old_order is None:
        raise RepositoryConflictError("PAPER_JOURNAL_EXISTING_TX1_REQUIRED")
    note = loads_strict(note_payload(captured.record.key, captured.evidence))
    if not isinstance(note, dict):
        raise RepositoryError("PAPER_JOURNAL_ORIGINAL_EVIDENCE_REQUIRED")
    step = calculated.step
    return PaperRiskEvent(
        format="trader.paper-risk-publication.v2",
        operation="JOURNAL",
        parent_publication_id=current.event_id,
        policy_sha256=cut.policy_sha256,
        economic_event_id=current.value.economic_event_id,
        economic_audit_sequence=current.value.economic_audit_sequence,
        economic_cut_sha256=sha256(encode_financial(cut)).hexdigest(),
        risk_codec="UNCHANGED" if step is None else "STEP",
        risk_json=None if step is None else step.decode("ascii"),
        risk_payload_sha256=None if step is None else sha256(step).hexdigest(),
        risk_audit_sequences=(),
        dispatch_previous_sha256=sha256(old_dispatch.encode("ascii")).hexdigest(),
        dispatch_json=canonical_bytes(captured.record.body()).decode("ascii"),
        effects={},
        order_previous_sha256=sha256(old_order.encode("ascii")).hexdigest(),
        order_json=canonical_bytes(
            loads_strict(TypeAdapter(OrderRecord).dump_json(calculated.order))
        ).decode("ascii"),
        order_evidence_json=canonical_bytes(note["evidence"]).decode("ascii"),
        plan_origin_json=calculated.origin_json,
    )


def _native_primary_query_value(
    machine: NativePaperMachineSnapshot,
    captured: _NativePaperQueryInput,
    calculated: PaperObservedCalculation,
    current: PaperRiskPublication,
    cut: PaperFinancialCut,
) -> PaperRiskEvent:
    old_dispatch = dict(machine.dispatches).get(captured.record.key)
    old_order = dict(machine.orders).get(captured.record.key)
    if old_dispatch is None or old_order is None:
        raise RepositoryConflictError("PAPER_JOURNAL_EXISTING_TX1_REQUIRED")
    note = loads_strict(note_payload(captured.record.key, captured.evidence))
    if not isinstance(note, dict):
        raise RepositoryError("PAPER_JOURNAL_ORIGINAL_EVIDENCE_REQUIRED")
    step = calculated.step
    return PaperRiskEvent(
        format="trader.paper-risk-publication.v2",
        operation="JOURNAL",
        parent_publication_id=current.event_id,
        policy_sha256=cut.policy_sha256,
        economic_event_id=current.value.economic_event_id,
        economic_audit_sequence=current.value.economic_audit_sequence,
        economic_cut_sha256=sha256(encode_financial(cut)).hexdigest(),
        risk_codec="UNCHANGED" if step is None else "STEP",
        risk_json=None if step is None else step.decode("ascii"),
        risk_payload_sha256=None if step is None else sha256(step).hexdigest(),
        risk_audit_sequences=(),
        dispatch_previous_sha256=sha256(old_dispatch.encode("ascii")).hexdigest(),
        dispatch_json=canonical_bytes(captured.record.body()).decode("ascii"),
        effects={},
        order_previous_sha256=sha256(old_order.encode("ascii")).hexdigest(),
        order_json=canonical_bytes(
            loads_strict(TypeAdapter(OrderRecord).dump_json(calculated.order))
        ).decode("ascii"),
        order_evidence_json=canonical_bytes(note["evidence"]).decode("ascii"),
        plan_origin_json=calculated.origin_json,
    )


class PaperRepository:
    """Actual schema2 paper file and original WriterThread, never a memory fallback."""

    def __init__(
        self,
        owner: WriterThread,
        *,
        financial_policy: PaperFinancialPolicy | None = None,
        financial_source: PaperFinancialSource | None = None,
    ) -> None:
        if type(owner) is not WriterThread or owner.settings.path.name != "paper.db":
            raise RepositoryError("ORIGINAL_PAPER_WRITER_REQUIRED")
        # Authenticate before the first callback, Restore or SQL effect.
        self._native_flat_ports = (
            _native_flat_source_ports(financial_source, financial_policy)
            if financial_policy is not None
            and any(
                type(row) is NativeFlatInstrumentGenesis for row in financial_policy.instruments
            )
            else None
        )
        self.owner = owner
        self.context = AuditContext("SYSTEM", "paper.venue", RiskBook.PAPER)
        self.outbox = Outbox(owner)
        owner.call(self._home)
        if (financial_policy is None) != (financial_source is None):
            raise RepositoryError("PAPER_FINANCIAL_POLICY_AND_SOURCE_REQUIRED_TOGETHER")
        self.financial = (
            None
            if financial_policy is None or financial_source is None
            else PaperFinancialRepository(owner, financial_policy, financial_source)
        )
        self._financial_scopes: tuple[VenueScope, ...] = ()
        if self.financial is not None:
            unique = {r.profile.capabilities.scope for r in self.financial.policy.instruments}
            self._financial_scopes = tuple(sorted(unique, key=_scope))
        self._financial_keys = frozenset(_scope(scope) for scope in self._financial_scopes)
        self._trust: _Trust | None = None
        self._chains: dict[str, _Chain] = {}
        self._after = 0
        self._result_gaps: list[PaperUnreplayedGap] = []
        self._result_baseline: tuple[PaperSaved, ...] | None = None
        self._result_coverage_complete = False
        self._financial_cut: PaperFinancialCut | None = None
        self._financial_cut_sha256: str | None = None
        self._financial_saved: PaperSaved | None = None
        self._unpublished: dict[int, PaperSaved] = {}
        self._known: dict[str, _Known] = {}
        self._risk: PaperRiskRepository | None = None
        self._risk_publication: PaperRiskPublication | None = None
        self._configuration_publication: PaperConfigurationPublication | None = None
        self._protection_history: dict[
            DispatchKey, list[tuple[int, paper_protection._ProtectionHistory]]
        ] = {}
        self._protection_history_head: str | None = None
        self._protection_replay_trust: _Trust | None = None
        self._native_binding_lock = Lock()
        self._primary_query_deliveries: dict[NativePaperWork, _PrimaryQueryDelivery] = {}
        self._native_backend: NativePaperBackend | None = None
        self._native_owner: NativePaperRiskRepository | None = None
        self._native_commits: dict[
            NativePaperWork,
            NativePaperPhysicalCommit
            | NativePaperJournalPhysicalCommit
            | NativePaperSystemCommitReceipt,
        ] = {}
        self._configuration_commits: dict[
            NativePaperConfigurationWork,
            tuple[NativePaperConfigurationCommit, bytes, str, _NativeConfigurationRecord],
        ] = {}
        self._configuration_returns: dict[
            NativePaperConfigurationWork, NativePaperConfigurationResult
        ] = {}
        self._configuration_current: set[NativePaperConfigurationWork] = set()
        self._configuration_read_scopes: dict[NativePaperWork, _NativeConfigurationObservation] = {}
        self._native_machine_returns: dict[NativePaperWork, NativePaperMachineSnapshot] = {}
        self._native_machine_commits: dict[
            NativePaperWork,
            tuple[
                NativePaperPhysicalCommit
                | NativePaperJournalPhysicalCommit
                | NativePaperSystemCommitReceipt,
                NativePaperMachineSnapshot,
            ],
        ] = {}
        self._native_journal_sources: dict[
            NativePaperWork, tuple[NativePaperSourceV2 | None, BaseException | None]
        ] = {}
        self._native_returns: dict[
            NativePaperWork, NativePaperPublicationCalculation | NativePaperSourceV2
        ] = {}

    def _primary_read_check(self, writer: WriterConnection, deadline_ns: int) -> Callable[[], None]:
        """Restrict the original Writer read; this grants no read or completion authority."""
        self._verify_native_owner()
        if type(deadline_ns) is not int or not self.owner.audit_connection_is_owned(writer):
            raise RepositoryConflictError("PAPER_PRIMARY_ORIGINAL_READ_DEADLINE_REQUIRED")
        clock = self.owner.clock

        def check() -> None:
            if self.owner.clock is not clock or clock.monotonic_ns() >= deadline_ns:
                raise NativePaperPrimaryReadDeadlineError(
                    "PAPER_PRIMARY_PHYSICAL_READ_DEADLINE_EXPIRED"
                )

        return check

    async def native_flat_history(self, *, deadline_ns: int | None = None) -> _NativeFlatHistory:
        """ONE actual same-Writer startup census, without blocking the caller loop."""
        owner, financial = self.owner, self.financial
        if (
            type(self) is not PaperRepository
            or type(owner) is not WriterThread
            or type(financial) is not PaperFinancialRepository
            or financial.owner is not owner
            or not all(
                type(row) is NativeFlatInstrumentGenesis for row in financial.policy.instruments
            )
        ):
            raise RepositoryError("PAPER_NATIVE_FLAT_ORIGINAL_OWNER_REQUIRED")

        def read(writer: WriterConnection) -> _NativeFlatHistory:
            try:
                with (
                    nullcontext()
                    if deadline_ns is None
                    else writer.read_budget(self._primary_read_check(writer, deadline_ns))
                ):
                    if (
                        writer.transaction_active
                        or not owner.audit_connection_is_owned(writer)
                        or self.owner is not owner
                        or self.financial is not financial
                    ):
                        raise RepositoryError("PAPER_NATIVE_FLAT_COMMITTED_READER_REQUIRED")
                    # This is the SAME original journal binding that initialization
                    # uses; binding DATA early makes an existing risk history visible.
                    if self._risk is None:
                        self.bind_native_risk(PaperRiskRepository(owner))
                    self._sync(writer, self._financial_scopes)
                    if set(self._chains) - self._financial_keys:
                        raise RepositoryConflictError("PAPER_NATIVE_FLAT_UNDECLARED_HISTORY")
                    fingerprint = self._fingerprint(writer)
                    latest = tuple(
                        None if (chain := self._chains.get(_scope(scope))) is None else chain.latest
                        for scope in self._financial_scopes
                    )
                    risk = None
                    if self._risk_publication is not None:
                        if self._risk is None or self._financial_cut is None:
                            raise RepositoryError("PAPER_NATIVE_FLAT_RISK_HISTORY_INCOMPLETE")
                        risk = self._risk.capture_source(writer, self._financial_cut)
                    if self._fingerprint(writer) != fingerprint:
                        raise RepositoryConflictError("PAPER_NATIVE_FLAT_READ_CHANGED")
                    return _NativeFlatHistory(
                        self._financial_scopes,
                        latest,
                        self._financial_cut,
                        risk,
                        fingerprint,
                        weakref.ref(writer),
                    )
            except NativePaperPrimaryReadDeadlineError:
                # A cut during capture_source is after _sync; its trust cannot survive.
                self._trust = None
                if self._risk is not None:
                    self._risk.invalidate_primary_effect_index()
                raise

        return await owner.run(_in_job_scope(read))

    def _check_native_flat_history(
        self, snapshot: _NativeFlatHistory, writer: WriterConnection
    ) -> None:
        """Recheck the same physical reader, scopes and persisted predecessor."""
        if (
            snapshot.writer is None
            or snapshot.writer() is not writer
            or not self.owner.audit_connection_is_owned(writer)
            or snapshot.scopes != self._financial_scopes
            or self._fingerprint(writer) != snapshot.fingerprint
        ):
            raise RepositoryConflictError("PAPER_NATIVE_FLAT_ORIGINAL_CURRENT_READ_REQUIRED")

    def _check_native_restored_history(
        self,
        writer: WriterConnection,
        history: _NativeFlatHistory,
        repository: NativePaperRiskRepository,
    ) -> None:
        """Join actual restored RAM to the same issued committed startup census."""

        backend = self._native_backend
        if type(backend) is not NativePaperBackend:
            raise RepositoryError("PAPER_NATIVE_RESTORE_BACKEND_REQUIRED")

        if (
            self._native_owner is not repository
            or repository._store is not backend
            or backend._source is not self
            or writer.transaction_active
            or not self.owner.audit_connection_is_owned(writer)
        ):
            raise RepositoryConflictError("PAPER_NATIVE_RESTORE_ACTUAL_OWNER_REQUIRED")
        self._check_native_flat_history(history, writer)
        for scope, saved in zip(history.scopes, history.latest, strict=True):
            chain = self._chains.get(_scope(scope))
            if chain is None or chain.latest is not saved:
                raise RepositoryConflictError("PAPER_NATIVE_RESTORE_ORIGINAL_SAVED_REQUIRED")
        journal, cut = self._risk, self._financial_cut
        if journal is None or cut is None or history.financial is None or history.risk is None:
            raise RepositoryConflictError("PAPER_NATIVE_RESTORE_COMPLETE_PAIR_REQUIRED")
        raw, digest = journal.restore_snapshot(writer)
        source = journal.capture_source(writer, cut)
        machine = self._capture_machine_pending(writer, digest)
        for saved in history.latest:
            if saved is not None and any(
                engine.orders for engine in saved.transition.state.engines
            ):
                journal.check_primary_core_projection(writer, saved)
        installed = repository.machine_snapshot()
        if (
            encode_financial(cut) != encode_financial(history.financial)
            or source != history.risk
            or repository._source != source
            or repository._digest != digest
            # JOIN-COMPARES-VALIDATED-BYTES-20261122: raw is the fully validated snapshot; equal
            # bytes need no second decode (measured 1075 ms per join, DIAG-SERVICE3-77a980c4-B).
            or paper_root_bytes(repository._root) != raw
            or any(
                getattr(installed, name) != getattr(machine, name)
                for name in (
                    "publication_id",
                    "risk_digest",
                    "dispatches",
                    "orders",
                    "dispatch_states",
                )
            )
        ):
            raise RepositoryConflictError("PAPER_NATIVE_RESTORE_FINAL_JOIN_CHANGED")
        self._check_native_flat_history(history, writer)

    def _read_native_operating_recovery(
        self,
        writer: WriterConnection,
        history: _NativeFlatHistory,
        repository: NativePaperRiskRepository,
        *,
        deadline_ns: int,
    ) -> tuple[
        NativePaperMachineSnapshot,
        tuple[PaperPrimaryEffectDebt, ...],
        tuple[DispatchKey, ...],
        NativePaperProtectionCensus,
    ]:
        """Read the complete original committed census; no effect is acknowledged here."""
        self._check_native_restored_history(writer, history, repository)
        journal = self._risk
        if journal is None:
            raise RepositoryConflictError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
        machine = repository.machine_snapshot()
        actual = self._capture_machine_pending(writer, journal.current_digest(writer))
        if actual != machine:
            raise RepositoryConflictError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
        effects = self._native_primary_effects(writer, machine)
        orders = dict(machine.orders)
        states = dict(machine.dispatch_states)
        unresolved = []
        for key, _body in machine.dispatches:
            state = states.get(key)
            if key.purpose is DispatchPurpose.PRIMARY:
                raw = orders.get(key)
                if raw is None:
                    unresolved.append(key)
                    continue
                order = TypeAdapter(OrderRecord).validate_json(raw, strict=True)
                if (
                    order.state not in TERMINAL
                    or order.pending_op is not PendingOp.NONE
                    or state not in {"SENT", "NOT_SENT"}
                ):
                    unresolved.append(key)
            elif state not in {"OUTCOME", "NOT_SENT"}:
                unresolved.append(key)
        result = tuple(unresolved)
        protection = cast(
            "NativePaperProtectionCensus",
            self._read_native_protection_census(writer, deadline_ns=deadline_ns),
        )
        # READ-CENSUS-CHECKED-ONCE-20261122 (measured DIAG-SERVICE3-77a980c4-B, trader-test, the
        # default-service reopen: 2 calls, 2948 ms): the same job, with no write or await between,
        # re-read the census it had just read. The pre-FULL operating_state_unit runs that same
        # check against this read, inside its Writer job, before any STATE is committed.
        return machine, effects, result, protection

    def _check_native_operating_recovery(
        self,
        writer: WriterConnection,
        history: _NativeFlatHistory,
        repository: NativePaperRiskRepository,
        expected_machine: NativePaperMachineSnapshot,
        expected_effects: tuple[PaperPrimaryEffectDebt, ...],
        expected_unresolved: tuple[DispatchKey, ...],
        *,
        protection: tuple[NativePaperProtectionCensus | None, int],
    ) -> None:
        """Recheck original physical DATA inside or outside the original FULL transaction."""

        backend = self._native_backend
        if type(backend) is not NativePaperBackend:
            raise RepositoryConflictError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")

        if (
            self._native_owner is not repository
            or repository._store is not backend
            or backend._source is not self
            or not self.owner.audit_connection_is_owned(writer)
        ):
            raise RepositoryConflictError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
        self._check_native_flat_history(history, writer)
        journal, publication, cut = self._risk, self._risk_publication, self._financial_cut
        if (
            journal is None
            or publication is None
            or cut is None
            or history.financial is None
            or history.risk is None
        ):
            raise RepositoryConflictError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
        # These original selectors are transaction-safe. restore_snapshot,
        # capture_source and _native_primary_effects are committed-only and
        # must never be called from this pre-FULL boundary.
        if (
            type(protection) is not tuple
            or len(protection) != len(("census", "deadline_ns"))
            or type(protection[1]) is not int
        ):
            raise RepositoryConflictError("PAPER_RECOVERY_PROTECTION_CENSUS_CHANGED")
        expected_protection, deadline_ns = protection
        current_protection = self._recheck_native_protection_census(writer, deadline_ns=deadline_ns)
        if expected_protection is not None and (
            type(expected_protection) is not type(current_protection)
            or current_protection != expected_protection
        ):
            raise RepositoryConflictError("PAPER_RECOVERY_PROTECTION_CENSUS_CHANGED")
        digest = journal.current_digest(writer)
        machine = self._capture_machine_pending(writer, digest)
        effects = journal.primary_effects_pending(writer, publication)
        orders, states = dict(machine.orders), dict(machine.dispatch_states)
        unresolved = []
        for key, _body in machine.dispatches:
            state = states.get(key)
            if key.purpose is DispatchPurpose.PRIMARY:
                raw = orders.get(key)
                if raw is None:
                    unresolved.append(key)
                    continue
                order = TypeAdapter(OrderRecord).validate_json(raw, strict=True)
                if (
                    order.state not in TERMINAL
                    or order.pending_op is not PendingOp.NONE
                    or state not in {"SENT", "NOT_SENT"}
                ):
                    unresolved.append(key)
            elif state not in {"OUTCOME", "NOT_SENT"}:
                unresolved.append(key)
        if (
            machine != expected_machine
            or repository.machine_snapshot() is not expected_machine
            or effects != expected_effects
            or tuple(unresolved) != expected_unresolved
            or history.risk.risk_publication_id != publication.event_id
            or repository._digest != digest
            or repository._source != history.risk
            or encode_financial(cut) != encode_financial(history.financial)
            or any(
                (chain := self._chains.get(_scope(scope))) is None or chain.latest is not saved
                for scope, saved in zip(history.scopes, history.latest, strict=True)
            )
        ):
            raise RepositoryConflictError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
        self._check_native_flat_history(history, writer)

    def native_binding(self) -> NativePaperBackend:
        """Bind one backend to this actual paper.db owner."""
        self._verify_native_owner()
        with self._native_binding_lock:
            if self._native_backend is None:
                self._native_backend = _issue_native_paper_backend(self)
            return self._native_backend

    def _verify_native_owner(self) -> None:
        if (
            type(self) is not PaperRepository
            or type(self.owner) is not WriterThread
            or self.owner.closed
            or self.owner.schema.database_name != "paper.db"
            or type(self.financial) is not PaperFinancialRepository
            or self.financial.owner is not self.owner
        ):
            raise RepositoryError("PAPER_NATIVE_ORIGINAL_FINANCIAL_OWNER_REQUIRED")
        self.owner.call(self._home)

    def _bind_native_owner(
        self, repository: NativePaperRiskRepository, backend: NativePaperBackend
    ) -> None:
        self._verify_native_owner()
        if (
            self._native_owner is not None
            or backend is not self._native_backend
            or type(repository) is not NativePaperRiskRepository
            or repository._store is not backend
        ):
            raise RepositoryError("PAPER_NATIVE_ROOT_BINDS_ONCE")

        def bind(writer: WriterConnection) -> None:
            if writer.transaction_active:
                raise RepositoryError("PAPER_NATIVE_COMMITTED_BINDING_REQUIRED")
            before = self._fingerprint(writer)
            self._sync(writer, self._financial_scopes)
            journal, cut = self._risk, self._financial_cut
            if (
                journal is None
                or cut is None
                or self._native_owner is not None
                or self._native_backend is not backend
                or journal.current_digest(writer) != repository._digest
                or journal.capture_source(writer, cut) != repository._source
                or self._fingerprint(writer) != before
            ):
                raise RepositoryConflictError("PAPER_NATIVE_RESTORED_ROOT_CHANGED")
            self._native_owner = repository

        # restore() already verified/decoded the complete root once. Bind its
        # actual current graph digest/source without a second full ROOT.
        self.owner.call(bind)

    def _current_native_work(self, work: NativePaperWork | NativePaperConfigurationWork) -> None:
        """RAM custody only; SQL/FULL checks remain on the actual writer callback."""
        if type(work) is NativePaperConfigurationWork:
            work.check(caller=False)
            if (
                work not in self._configuration_current
                or self._configuration_returns.get(work) is not work._physical_result
            ):
                raise RepositoryConflictError("PAPER_CONFIGURATION_CURRENT_RETURN_REQUIRED")
            return
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner
            or work._backend is not self._native_backend
            or work._publication is not self._risk_publication
            or work._cut is not self._financial_cut
        ):
            raise RepositoryConflictError("PAPER_NATIVE_COMPLETED_WORK_CHANGED")
        work.check(caller=False)

    def _verify_native_commit(
        self,
        work: NativePaperWork | NativePaperConfigurationWork,
        receipt: NativePaperPhysicalCommit
        | NativePaperJournalPhysicalCommit
        | NativePaperSystemCommitReceipt
        | NativePaperConfigurationCommit,
    ) -> None:
        """Only the actual post-FULL registry can authenticate financial accounting."""
        if (
            type(work) is NativePaperConfigurationWork
            and type(receipt) is NativePaperConfigurationCommit
        ):
            self._verify_configuration_commit(work, receipt)
            return
        if type(receipt) is NativePaperSystemCommitReceipt:
            if type(work) is not NativePaperWork:
                raise RepositoryError("PAPER_NATIVE_SYSTEM_ACTUAL_FULL_RECEIPT_REQUIRED")
            native_paper_system_commit_type().check(receipt, work)
            if (
                type(self) is not PaperRepository
                or type(work) is not NativePaperWork
                or self._native_commits.get(work) is not receipt
                or receipt.work is not work
                or receipt.capture is not work._capture
                or receipt.capture.backend._source is not self
                or receipt.writer is not receipt.capture.backend._writer
                or self._native_machine_commits.get(work, (None, None))[0] is not receipt
                or self._native_machine_commits.get(work, (None, None))[1] is not receipt.machine
                or work._machine_snapshot is not receipt.machine
                or receipt.machine.risk_digest != receipt.digest
                or (source_commit := self._native_journal_sources.get(work)) is None
                or source_commit[0] is not receipt.source
                or (receipt.source is None) != (source_commit[1] is not None)
            ):
                raise RepositoryError("PAPER_NATIVE_SYSTEM_ACTUAL_FULL_RECEIPT_REQUIRED")
            return
        if type(receipt) is NativePaperJournalPhysicalCommit:
            if (
                type(self) is not PaperRepository
                or type(work) is not NativePaperWork
                or self._native_commits.get(work) is not receipt
                or receipt.work is not work
                or receipt.capture is not work._capture
                or receipt.capture.backend._source is not self
                or receipt.writer is not receipt.capture.backend._writer
                or self._native_machine_commits.get(work, (None, None))[0] is not receipt
                or self._native_machine_commits.get(work, (None, None))[1] is not receipt.machine
                or work._machine_snapshot is not receipt.machine
                or receipt.machine.risk_digest != receipt.digest
                or (source_commit := self._native_journal_sources.get(work)) is None
                or source_commit[0] is not receipt.source
                or (receipt.source is None) != (source_commit[1] is not None)
            ):
                raise RepositoryError("PAPER_NATIVE_JOURNAL_ACTUAL_FULL_RECEIPT_REQUIRED")
            return
        if (
            type(self) is not PaperRepository
            or type(work) is not NativePaperWork
            or type(receipt) is not NativePaperPhysicalCommit
            or self._native_commits.get(work) is not receipt
            or receipt.work is not work
            or receipt.capture.backend._source is not self
            or receipt.writer is not receipt.capture.backend._writer
            or self._native_machine_commits.get(work, (None, None))[0] is not receipt
            or self._native_machine_commits.get(work, (None, None))[1] is not work._machine_snapshot
            or receipt.calculation.step is None
            or receipt.digest != sha256(receipt.calculation.step).hexdigest()
        ):
            raise RepositoryError("PAPER_NATIVE_ACTUAL_FULL_REGISTRY_RECEIPT_REQUIRED")

    def _configuration_read_observation(self, work: NativePaperWork) -> object | None:
        """Original returned read's cfg scope, or no cfg availability; never SQL here."""
        self._current_native_work(work)
        result = work._physical_result
        if result is None:
            raise RepositoryError("PAPER_CONFIGURATION_ACTUAL_READ_REQUIRED")
        self._verify_native_return(work, result)
        return self._configuration_read_scopes.get(work)

    def _native_primary_effects(
        self, writer: WriterConnection, expected_machine: NativePaperMachineSnapshot
    ) -> tuple[PaperPrimaryEffectDebt, ...]:
        self._home(writer)
        if writer.transaction_active:
            raise RepositoryError("PAPER_NATIVE_COMMITTED_SNAPSHOT_REQUIRED")
        before = self._fingerprint(writer)
        self._sync(writer, self._financial_scopes)
        journal, publication = self._risk, self._risk_publication
        if journal is None or publication is None or self._financial_cut is None:
            raise RepositoryConflictError("PAPER_PRIMARY_CURRENT_EFFECT_PUBLICATION_REQUIRED")
        actual = self._capture_machine_pending(writer, journal.current_digest(writer))
        if actual != expected_machine:
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_MACHINE_CHANGED")
        result = journal.primary_effects_pending(writer, publication)
        if self._fingerprint(writer) != before:
            self._trust = None
            raise RepositoryConflictError("PAPER_PRIMARY_EFFECT_CAPTURE_CHANGED")
        return result

    def _native_system_origin(
        self,
        writer: WriterConnection,
        key: DispatchKey,
        expected_machine: NativePaperMachineSnapshot,
    ) -> tuple[DispatchRecord, str]:
        """Same original Writer turn; returned origin is recovery DATA, not a grant."""
        self._home(writer)
        if writer.transaction_active:
            raise RepositoryError("PAPER_NATIVE_COMMITTED_SNAPSHOT_REQUIRED")
        if type(expected_machine) is not native_paper_machine_snapshot_type():
            raise RepositoryError("PAPER_SYSTEM_ORIGIN_MACHINE_REQUIRED")
        before = self._fingerprint(writer)
        self._sync(writer, self._financial_scopes)
        journal, publication = self._risk, self._risk_publication
        if journal is None or publication is None or self._financial_cut is None:
            raise RepositoryConflictError("PAPER_SYSTEM_ORIGIN_CURRENT_PUBLICATION_REQUIRED")
        actual = self._capture_machine_pending(writer, journal.current_digest(writer))
        if actual != expected_machine:
            raise RepositoryConflictError("PAPER_SYSTEM_ORIGIN_MACHINE_CHANGED")
        result = journal.system_origin_pending(writer, key, publication)
        if self._fingerprint(writer) != before:
            self._trust = None
            raise RepositoryConflictError("PAPER_SYSTEM_ORIGIN_CAPTURE_CHANGED")
        return result

    def _capture_machine_pending(
        self,
        writer: WriterConnection,
        digest: str,
    ) -> NativePaperMachineSnapshot:
        """One actual verified machine census in the same original Writer turn."""
        self._home(writer)
        journal, publication = self._risk, self._risk_publication
        if journal is None or publication is None or journal.current_digest(writer) != digest:
            raise RepositoryConflictError("PAPER_NATIVE_MACHINE_CAPTURE_NOT_CURRENT")
        machine = publication.machine
        return native_paper_machine_snapshot_type()(
            publication.event_id,
            digest,
            machine.dispatches,
            machine.orders,
            machine.dispatch_states,
        )

    def _verify_native_return(
        self,
        work: NativePaperWork | NativePaperConfigurationWork,
        result: NativePaperPublicationResult | NativePaperSourceV2,
    ) -> None:
        if type(work) is NativePaperConfigurationWork:
            if (
                type(result) is not NativePaperConfigurationResult
                or self._configuration_returns.get(work) is not result
            ):
                raise RepositoryError("PAPER_CONFIGURATION_ACTUAL_WRITER_RETURN_REQUIRED")
            work._issued()
            if result.work is not work or result.capture is not work._capture:
                raise RepositoryError("PAPER_CONFIGURATION_ACTUAL_WRITER_RETURN_REQUIRED")
            return
        if (
            type(self) is not PaperRepository
            or type(work) is not NativePaperWork
            or self._native_returns.get(work) is not result
            or work._capture.owner._works.get(work) is not work._capture
            or work._capture.backend._source is not self
        ):
            raise RepositoryError("PAPER_NATIVE_ACTUAL_WRITER_RETURN_REQUIRED")
        self._verify_native_system_return(work, result)
        if (
            type(result) is PaperDecisionCalculation
            and result.after is None
            and (
                work._publication is not self._risk_publication
                or work._cut is not self._financial_cut
            )
        ):
            raise RepositoryError("PAPER_NATIVE_NO_EFFECT_RETURN_PUBLICATION_CHANGED")
        if (
            type(result) is PaperJournalCalculation or type(result) is PaperObservedCalculation
        ) and result.applied:
            journal_receipt = self._native_commits.get(work)
            if (
                type(journal_receipt) is not NativePaperJournalPhysicalCommit
                or journal_receipt.calculation is not result
            ):
                raise RepositoryError("PAPER_NATIVE_JOURNAL_ACTUAL_FULL_RETURN_REQUIRED")
            self._verify_native_commit(work, journal_receipt)
        if type(result) is NativePaperSourceV2:
            checkpoint = self._native_machine_returns.get(work)
            if checkpoint is None or work._machine_snapshot is not checkpoint:
                raise RepositoryError("PAPER_NATIVE_ACTUAL_MACHINE_RETURN_REQUIRED")
        if (
            isinstance(
                result,
                PaperDecisionCalculation
                | PaperExpiryCalculation
                | PaperStateCalculation
                | PaperEntryCalculation,
            )
            and result.after is not None
        ):
            receipt = self._native_commits.get(work)
            if receipt is None or receipt.calculation is not result:
                raise RepositoryError("PAPER_NATIVE_ACTUAL_FULL_RETURN_REQUIRED")
            self._verify_native_commit(work, receipt)

    def _verify_native_system_return(
        self,
        work: NativePaperWork,
        result: NativePaperPublicationResult | NativePaperSourceV2,
    ) -> None:
        if work._kind is not NativePaperWorkKind.SYSTEM:
            return
        if native_paper_system_calculation_type() is not PaperSystemCalculation:
            raise RepositoryError("PAPER_SYSTEM_ORIGINAL_CALCULATION_REQUIRED")
        if type(result) is not PaperSystemCalculation:
            raise RepositoryError("PAPER_SYSTEM_ORIGINAL_CALCULATION_REQUIRED")
        if result.applied:
            system_receipt = self._native_commits.get(work)
            if (
                type(system_receipt) is not NativePaperSystemCommitReceipt
                or system_receipt.calculation is not result
            ):
                raise RepositoryError("PAPER_NATIVE_SYSTEM_ACTUAL_FULL_RETURN_REQUIRED")
            self._verify_native_commit(work, system_receipt)

    def _retire_native_commit(
        self,
        work: NativePaperWork | NativePaperConfigurationWork,
        receipt: NativePaperPhysicalCommit
        | NativePaperJournalPhysicalCommit
        | NativePaperSystemCommitReceipt
        | NativePaperConfigurationCommit
        | None,
    ) -> None:
        if type(work) is NativePaperConfigurationWork:
            if receipt is not None:
                if type(receipt) is not NativePaperConfigurationCommit:
                    raise RepositoryError("PAPER_CONFIGURATION_PHYSICAL_RECEIPT_REQUIRED")
                self._verify_configuration_commit(work, receipt)
                if not work._accounted:
                    raise RepositoryError("PAPER_CONFIGURATION_ACCOUNTING_REQUIRED")
                del self._configuration_commits[work]
            self._configuration_returns.pop(work, None)
            self._configuration_current.discard(work)
            return
        if type(work) is not NativePaperWork:
            raise RepositoryError("PAPER_NATIVE_ORIGINAL_WORK_REQUIRED")
        if receipt is not None:
            self._verify_native_commit(work, receipt)
            if work._accounted_root is None:
                raise RepositoryError(
                    "PAPER_NATIVE_FINANCIAL_ACCOUNTING_REQUIRED_BEFORE_RETIREMENT"
                )
            del self._native_commits[work]
            self._native_returns.pop(work, None)
        else:
            result = self._native_returns.get(work)
            if result is None:
                raise RepositoryError("PAPER_NATIVE_COMPLETED_RETURN_REQUIRED_BEFORE_RETIREMENT")
            self._verify_native_return(work, result)
            del self._native_returns[work]
        self._native_machine_commits.pop(work, None)
        self._native_journal_sources.pop(work, None)
        self._native_machine_returns.pop(work, None)
        self._configuration_read_scopes.pop(work, None)

    def _verify_configuration_commit(
        self,
        work: NativePaperConfigurationWork,
        receipt: NativePaperConfigurationCommit,
    ) -> None:
        witness = self._configuration_commits.get(work)
        if (
            witness is None
            or witness[0] is not receipt
            or receipt.work is not work
            or receipt.capture is not work._capture
            or receipt.capture.backend is not work._backend
            or receipt.writer is not work._backend._writer
            or receipt.record is not witness[3]
            or receipt.record.raw is not witness[1]
            or receipt.digest != witness[2]
        ):
            raise RepositoryError("PAPER_CONFIGURATION_ACTUAL_FULL_REGISTRY_REQUIRED")

    def _publish_native_configuration(  # noqa: PLR0915 -- Concrete original owner/closed work boundary; original algorithms retained.
        self, work: NativePaperConfigurationWork
    ) -> NativePaperConfigurationResult:
        if work._owner is not self._native_owner or work._backend is not self._native_backend:
            raise RepositoryError("PAPER_CONFIGURATION_ORIGINAL_OWNER_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        configured = work._configuration
        deadline = work._capture.deadline_ns
        if type(configured) is not NativePaperConfigurationOwner or deadline is None:
            raise RepositoryError("PAPER_CONFIGURATION_ORIGINAL_WORK_REQUIRED")
        configured.check_generation(deadline_ns=deadline)

        def preflight(writer: WriterConnection) -> PaperConfigurationPublication | None:
            work.check(caller=False)
            self._sync(writer, self._financial_scopes)
            return self._configuration_publication

        previous = owner.call(preflight)
        if previous is not None:
            previous_activation = previous.activation()
            configured.check_historical_origin(
                previous_activation.origins.configuration_audit_sequence,
                previous_activation.origins.configuration_audit_head,
                deadline_ns=deadline,
            )
        core_sequence, core_head = configured.configuration_audit()

        def publish(writer: WriterConnection) -> NativePaperConfigurationResult:
            work.check(caller=False)
            if writer.transaction_active or not owner.audit_connection_is_owned(writer):
                raise RepositoryError("PAPER_CONFIGURATION_COMMITTED_WRITER_REQUIRED")
            before = self._fingerprint(writer)
            self._sync(writer, self._financial_scopes)
            trusted = self._trust
            journal, current, cut = self._risk, self._risk_publication, self._financial_cut
            if journal is None or current is None or cut is None or financial is None:
                raise RepositoryError("PAPER_CONFIGURATION_CURRENT_NATIVE_ROOT_REQUIRED")
            if (
                self._configuration_publication is not previous
                or journal.current_digest(writer) != work._owner._digest
            ):
                raise RepositoryConflictError("PAPER_CONFIGURATION_CURRENT_ROOT_CHANGED")
            if previous is not None:
                activation = previous.activation()
                record = _NativeConfigurationRecord(
                    native_paper_configuration_bytes(activation),
                    previous.event_id,
                    activation,
                )
                configured._match_record(record)
                return _issue_native_configuration_result(work, record, None)
            origins = journal.configuration_origins(
                writer,
                cut,
                core_sequence=core_sequence,
                core_head=core_head,
            )
            with writer.transaction():
                work.check(caller=False)
                if (
                    self._fingerprint(writer) != before
                    or self.owner is not owner
                    or self.financial is not financial
                    or owner.clock is not clock
                    or self._risk_publication is not current
                    or self._financial_cut is not cut
                ):
                    raise RepositoryConflictError("PAPER_CONFIGURATION_CAPTURE_CHANGED")
                activation = work.activation(origins)
                raw = native_paper_configuration_bytes(activation)
                value = PaperConfigurationEvent(
                    format="trader.paper-configuration-activation.v1",
                    parent_configuration_id=origins.prior_configuration_id,
                    activation_json=raw.decode("ascii"),
                )
                configured._match_record(_NativeConfigurationRecord(raw, "0" * 64, activation))
                work.check(caller=False)
                publication_id = journal.publish_configuration_pending(
                    writer, value, cut, financial.policy
                )
            record = _NativeConfigurationRecord(raw, publication_id, activation)
            receipt = _issue_native_configuration_commit(work, record, owner)
            self._configuration_commits[work] = (receipt, raw, receipt.digest, record)
            work._physical_commit = receipt
            configured._account_physical(work, receipt)
            after = self._fingerprint(writer)
            if (
                trusted is not None
                and self._trust is trusted
                and trusted.writer() is writer
                and trusted.fingerprint == before
                and after[1] == before[1]
            ):
                # Only this original Writer's confirmed FULL append extended the
                # verified prefix. The unchanged sync verifies every new row.
                self._trust = _Trust(weakref.ref(writer), after)
            else:
                self._trust = None
            self._sync(writer, self._financial_scopes)
            return _issue_native_configuration_result(work, record, receipt)

        result = owner.call(publish)
        # Physical return and post-FULL accounting remain truthful even when the
        # subsequent current-generation observation loses caller permission.
        self._configuration_returns[work] = result
        work._physical_result = result
        configured.check_generation(deadline_ns=deadline)
        work.check(caller=False)
        self._configuration_current.add(work)
        return result

    def _publish_native_journal(  # noqa: C901, PLR0915 -- Original same-Writer/FULL/receipt boundary remains together.
        self, work: NativePaperWork
    ) -> PaperJournalCalculation | PaperObservedCalculation:
        """One original E2 and optional O2 H1 successor in paper.db FULL."""
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner
            or work._backend is not self._native_backend
            or work._kind is not NativePaperWorkKind.JOURNAL
        ):
            raise RepositoryConflictError("PAPER_JOURNAL_ORIGINAL_WORK_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        captured = _check_native_paper_journal(work._capture.journal, caller=False)
        if type(captured) is _NativePaperQueryInput:
            return self._publish_native_primary_query(work, captured)
        if type(captured) is _NativePaperObservedInput:
            return self._publish_native_primary_observed(work, captured)
        captured = cast("_NativePaperJournalInput", captured)
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        configured = work._owner.paper_configuration(RiskBook.PAPER)
        deadline = work._deadline_ns
        sending = captured.evidence.action is LocalAction.TX2_COMMITTED
        if sending:
            if type(configured) is not NativePaperConfigurationOwner or deadline is None:
                raise RepositoryConflictError("PAPER_JOURNAL_ORIGINAL_SEND_CONFIGURATION_REQUIRED")
            configured.check_generation(deadline_ns=deadline)

        def publish(writer: WriterConnection) -> PaperJournalCalculation:  # noqa: C901, PLR0912, PLR0915 -- One original FULL with post-commit capture and unconditional accounting before error propagation.
            if writer.transaction_active or not owner.audit_connection_is_owned(writer):
                raise RepositoryError("PAPER_JOURNAL_ORIGINAL_COMMITTED_WRITER_REQUIRED")
            self._sync(writer, self._financial_scopes)
            before = self._fingerprint(writer)
            trusted = self._trust
            journal, current, cut = self._risk, self._risk_publication, self._financial_cut
            if journal is None or current is None or cut is None:
                raise RepositoryError("PAPER_JOURNAL_CURRENT_PUBLICATION_REQUIRED")
            digest = work._capture.risk_digest
            machine = self._capture_machine_pending(writer, digest)
            if (
                machine != captured.machine
                or current.event_id != captured.machine.publication_id
                or captured.repository is not work._owner
                or captured.root is not work._before
            ):
                raise RepositoryConflictError("PAPER_JOURNAL_MACHINE_PREDECESSOR_CHANGED")
            source = journal.capture_source(writer, cut)
            if (
                source.risk_revision != captured.root.books[RiskBook.PAPER].revision
                or source.risk_audit_head != captured.root.head
                or source.reservation_ledger != captured.root.books[RiskBook.PAPER].ledger
            ):
                raise RepositoryConflictError("PAPER_JOURNAL_FINANCIAL_PREDECESSOR_CHANGED")
            calculated = prepare_native_paper_journal(
                captured.root,
                machine,
                captured.record,
                captured.evidence,
                parent=digest,
            )
            if not calculated.applied:
                if self._fingerprint(writer) != before:
                    raise RepositoryConflictError("PAPER_JOURNAL_NO_EFFECT_CAPTURE_CHANGED")
                work._publication, work._cut = current, cut
                return calculated
            old_dispatch = dict(machine.dispatches).get(captured.record.key)
            old_order = dict(machine.orders).get(captured.record.key)
            if old_dispatch is None or old_order is None:
                raise RepositoryConflictError("PAPER_JOURNAL_EXISTING_TX1_REQUIRED")
            note = loads_strict(note_payload(captured.record.key, captured.evidence))
            if not isinstance(note, dict):
                raise RepositoryError("PAPER_JOURNAL_ORIGINAL_EVIDENCE_REQUIRED")
            step = calculated.step
            value = PaperRiskEvent(
                format="trader.paper-risk-publication.v2",
                operation="JOURNAL",
                parent_publication_id=current.event_id,
                policy_sha256=cut.policy_sha256,
                economic_event_id=current.value.economic_event_id,
                economic_audit_sequence=current.value.economic_audit_sequence,
                economic_cut_sha256=sha256(encode_financial(cut)).hexdigest(),
                risk_codec="UNCHANGED" if step is None else "STEP",
                risk_json=None if step is None else step.decode("ascii"),
                risk_payload_sha256=None if step is None else sha256(step).hexdigest(),
                risk_audit_sequences=(),
                dispatch_previous_sha256=sha256(old_dispatch.encode("ascii")).hexdigest(),
                dispatch_json=canonical_bytes(captured.record.body()).decode("ascii"),
                effects={},
                order_previous_sha256=sha256(old_order.encode("ascii")).hexdigest(),
                order_json=canonical_bytes(
                    loads_strict(TypeAdapter(OrderRecord).dump_json(calculated.order))
                ).decode("ascii"),
                order_evidence_json=canonical_bytes(note["evidence"]).decode("ascii"),
                plan_origin_json=None,
            )
            retired: PaperSaved | None = None
            retired_trust: _Trust | None = None
            with writer.transaction():
                work.check(caller=False)
                if (
                    self._fingerprint(writer) != before
                    or self.owner is not owner
                    or self.financial is not financial
                    or owner.clock is not clock
                    or self._risk_publication is not current
                    or self._financial_cut is not cut
                ):
                    raise RepositoryConflictError("PAPER_JOURNAL_CAPTURE_CHANGED_BEFORE_EFFECT")
                publish_cut = cut
                if step is not None and calculated.after is not None:
                    # EXPIRY-REPUBLISHES-ECONOMIC-20261122: the O2 STEP (NOT_SENT or
                    # RESTART_NO_TX2) releases a never-sent reservation; the saved cut drops
                    # its margin in this same FULL unit.
                    retired, economic, publish_cut, retired_trust = (
                        self._retire_reservation_economic(
                            writer, step, calculated.after.books[RiskBook.PAPER].ledger
                        )
                    )
                    value = _after_retired_economic(value, economic, publish_cut)
                if journal.append_records_pending(writer, value):
                    raise RepositoryConflictError("PAPER_JOURNAL_CANNOT_APPEND_RISK_RECORD")
                publication_id = journal.publish_pending(writer, value, publish_cut)
                machine_after = journal.preview_machine(value)
                checkpoint = native_paper_machine_snapshot_type()(
                    publication_id,
                    digest if step is None else sha256(step).hexdigest(),
                    machine_after.dispatches,
                    machine_after.orders,
                    machine_after.dispatch_states,
                )
            post_source: NativePaperSourceV2 | None = None
            post_error: BaseException | None = None
            still_trusted = self._trust is trusted
            self._trust = None
            try:
                # INCREMENTAL-AFTER-OWN-FULL-20261122 (measured DIAG-NEVERSENT-3a6c3c58-B: the
                # never-sent JOURNAL FULL committed 2.6-2.8 s into its Writer job, then this sync
                # replayed the whole history again, 29.9-30.6 s with 9 full context replays,
                # past the 30 s job window): as the native work publish does, only this
                # original Writer's confirmed FULL append extends the verified prefix (no other
                # connection committed: data_version unchanged) and the sync verifies every new
                # row once; anything else still replays the whole history. With a retired
                # reservation the prefix is the one its in-FULL replay verified (NATIVE-PATH-
                # 4fd07ec8-B: dropping that trust kept the whole-history replay on O2).
                after = self._fingerprint(writer)
                reference = retired_trust if retired is not None else trusted
                if (
                    reference is not None
                    and (still_trusted or retired is not None)
                    and reference.writer() is writer
                    and (retired is not None or reference.fingerprint == before)
                    and after[1] == reference.fingerprint[1]
                ):
                    self._trust = _Trust(weakref.ref(writer), after)
                self._sync(writer, self._financial_scopes)
                post_cut = self._financial_cut
                if post_cut is None:
                    raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve this exact post-FULL error until committed accounting finishes.
                post_source = _native_journal_source(self, journal, writer, post_cut)
                if retired is not None:
                    self._install_retired(retired)
            except BaseException as error:  # noqa: BLE001 -- Account every committed FULL, then re-raise this same exception.
                # The FULL already committed: preserve accounting before the same error escapes.
                post_error = error
            receipt = _issue_native_paper_journal_commit(
                work, calculated, owner, publication_id, checkpoint, source=post_source
            )
            (
                self._native_commits[work],
                self._native_machine_commits[work],
                self._native_journal_sources[work],
            ) = receipt, (receipt, checkpoint), (post_source, post_error)
            work._machine_snapshot = checkpoint
            work._physical_commit = receipt
            _account_native_paper_journal(work._owner, work, receipt)
            if post_error is not None:
                raise post_error
            work._publication, work._cut = self._risk_publication, self._financial_cut
            return calculated

        result = owner.call(publish)
        self._native_returns[work] = result
        work._physical_result = result
        if sending:
            if type(configured) is not NativePaperConfigurationOwner or deadline is None:
                raise RepositoryConflictError("PAPER_JOURNAL_ORIGINAL_SEND_CONFIGURATION_REQUIRED")
            configured.check_generation(deadline_ns=deadline)
        return result

    def _read_native_primary_stage(
        self,
        writer: WriterConnection,
        history: _NativeFlatHistory,
        repository: NativePaperRiskRepository,
        *,
        deadline_ns: int,
    ) -> tuple[DispatchKey, ...]:
        if writer.transaction_active or repository is not self._native_owner:
            raise RepositoryConflictError("PAPER_PRIMARY_STAGE_ORIGINAL_COMMITTED_READER_REQUIRED")
        with writer.read_budget(self._primary_read_check(writer, deadline_ns)):
            self._sync(writer, self._financial_scopes)
            journal, current = self._risk, self._risk_publication
            if journal is None or current is None or history.risk is None:
                raise AuditIntegrityError("PAPER_PRIMARY_STAGE_NATIVE_HISTORY_REQUIRED")
            machine = repository.machine_snapshot()
            if (
                machine.publication_id != current.event_id
                or history.risk.risk_publication_id != current.event_id
            ):
                raise RepositoryConflictError("PAPER_PRIMARY_STAGE_CURRENT_HISTORY_REQUIRED")
            debts = journal.primary_effects_pending(writer, current)
            required = {
                EffectKind.VERIFY_ORDER,
                EffectKind.FREEZE_ENTRY,
                EffectKind.ADOPT,
                EffectKind.TWO_STABLE_READS,
            }
            debt_keys: set[DispatchKey] = set()
            states = dict(machine.dispatch_states)
            for debt in debts:
                writer.check_read_budget()
                if any(effect.kind in required for effect in debt.effects):
                    if states.get(debt.dispatch_key) != "SENT":
                        raise AuditIntegrityError("PAPER_PRIMARY_STAGE_UNSENT_QUERY_DEBT")
                    debt_keys.add(debt.dispatch_key)
            rows = []
            orders = dict(machine.orders)
            for key, body in machine.dispatches:
                writer.check_read_budget()
                if key.purpose is not DispatchPurpose.PRIMARY:
                    continue
                record = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
                raw = orders.get(key)
                if raw is None:
                    raise AuditIntegrityError("PAPER_PRIMARY_STAGE_ORIGINAL_ORDER_REQUIRED")
                order = TypeAdapter(OrderRecord).validate_json(raw, strict=True)
                if states.get(key) == "SENT" and (order.state not in TERMINAL or key in debt_keys):
                    queries = journal.verified_queries(writer, key)
                    last = None if not queries else queries[-1].event.sequence
                    rows.append(
                        (
                            last is not None,
                            0 if last is None else last,
                            canonical_bytes(record.body()),
                            key,
                        )
                    )
            writer.check_read_budget()
            return tuple(row[3] for row in sorted(rows, key=lambda row: row[:3]))

    def _native_primary_query_plan(
        self,
        writer: WriterConnection,
        repository: NativePaperRiskRepository,
        key: DispatchKey,
        *,
        deadline_ns: int,
    ) -> tuple[object, NativePaperMachineSnapshot, DispatchRecord, PaperSaved, NativePaperSourceV2]:
        if writer.transaction_active or repository is not self._native_owner:
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_ORIGINAL_COMMITTED_READER_REQUIRED")
        with writer.read_budget(self._primary_read_check(writer, deadline_ns)):
            self._sync(writer, self._financial_scopes)
            current, journal, cut = self._risk_publication, self._risk, self._financial_cut
            if current is None or journal is None or cut is None or type(key) is not DispatchKey:
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_CURRENT_PUBLICATION_REQUIRED")
            root, machine = repository._capture_root(), repository.machine_snapshot()
            raw = dict(machine.dispatches).get(key)
            if raw is None or dict(machine.dispatch_states).get(key) != "SENT":
                raise RepositoryConflictError("PAPER_PRIMARY_QUERY_ORIGINAL_SENT_REQUIRED")
            record = DispatchRecord.from_body(loads_strict(raw.encode("ascii")))
            chain = self._chains.get(_scope(record.scope))
            source = self._primary_query_source(writer, journal, cut)
            if (
                chain is None
                or record.key.purpose is not DispatchPurpose.PRIMARY
                or current.event_id != machine.publication_id
                or source != repository._source
                or source.risk_audit_head != root.head
                or source.risk_revision != root.books[RiskBook.PAPER].revision
                or source.reservation_ledger != root.books[RiskBook.PAPER].ledger
            ):
                raise RepositoryConflictError("PAPER_PRIMARY_QUERY_CURRENT_SOURCE_REQUIRED")
            writer.check_read_budget()
            return root, machine, record, chain.latest, source

    def _primary_query_source(
        self, writer: WriterConnection, journal: PaperRiskRepository, cut: PaperFinancialCut
    ) -> NativePaperSourceV2:
        self._verify_native_owner()
        backend = self._native_backend
        if type(backend) is not NativePaperBackend:
            raise RepositoryError("PAPER_PRIMARY_ORIGINAL_BACKEND_REQUIRED")

        return _native_journal_source(self, journal, writer, cut)

    def _native_primary_query_readback(
        self,
        writer: WriterConnection,
        repository: NativePaperRiskRepository,
        key: DispatchKey,
        origin_json: str,
        *,
        deadline_ns: int,
    ) -> None:
        if writer.transaction_active or repository is not self._native_owner:
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_ORIGINAL_READBACK_REQUIRED")
        with writer.read_budget(self._primary_read_check(writer, deadline_ns)):
            self._sync(writer, self._financial_scopes)
            journal, current = self._risk, self._risk_publication
            if journal is None or current is None:
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_VERIFIED_READBACK_REQUIRED")
            queries = journal.verified_queries(writer, key)
            if not queries:
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_VERIFIED_READBACK_REQUIRED")
            found = queries[-1]
            value = PaperRiskEvent.from_bytes(found.payload_json)
            machine = repository.machine_snapshot()
            writer.check_read_budget()
            if (
                value.plan_origin_json != origin_json
                or found.event.event_id != current.event_id
                or machine.publication_id != current.event_id
                or current.machine.dispatches != machine.dispatches
                or current.machine.orders != machine.orders
                or current.machine.dispatch_states != machine.dispatch_states
            ):
                raise AuditIntegrityError("PAPER_PRIMARY_QUERY_READBACK_CHANGED")
            writer.check_read_budget()

    def _publish_native_primary_observed(  # noqa: C901, PLR0915 -- Preserve original observed FULL, source capture and failure accounting together.
        self, work: NativePaperWork, captured: _NativePaperObservedInput
    ) -> PaperObservedCalculation:
        """One actual received PRIMARY event, original E2/H1/effect progress in FULL."""
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner
            or work._backend is not self._native_backend
            or work._kind is not NativePaperWorkKind.JOURNAL
        ):
            raise RepositoryConflictError("PAPER_JOURNAL_ORIGINAL_WORK_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        _check_native_paper_journal(work._capture.journal, caller=False)
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        source_owner, _source_methods = _native_economic_source_for(self)
        if source_owner is None:
            raise RepositoryError("PAPER_PRIMARY_ACTUAL_ACCOUNT_SOURCE_REQUIRED")
        observed_saved = source_owner.primary_observation_saved(captured.reception)

        def publish(writer: WriterConnection) -> PaperObservedCalculation:
            if writer.transaction_active or not owner.audit_connection_is_owned(writer):
                raise RepositoryError("PAPER_JOURNAL_ORIGINAL_COMMITTED_WRITER_REQUIRED")
            self._sync(writer, self._financial_scopes)
            before = self._fingerprint(writer)
            trusted = self._trust
            journal, current, cut = self._risk, self._risk_publication, self._financial_cut
            if journal is None or current is None or cut is None:
                raise RepositoryError("PAPER_JOURNAL_CURRENT_PUBLICATION_REQUIRED")
            digest = work._capture.risk_digest
            machine = self._capture_machine_pending(writer, digest)
            if (
                machine != captured.machine
                or current.event_id != captured.machine.publication_id
                or captured.repository is not work._owner
                or captured.root is not work._before
            ):
                raise RepositoryConflictError("PAPER_JOURNAL_MACHINE_PREDECESSOR_CHANGED")
            source = journal.capture_source(writer, cut)
            if (
                source.risk_revision != captured.root.books[RiskBook.PAPER].revision
                or source.risk_audit_head != captured.root.head
                or source.reservation_ledger != captured.root.books[RiskBook.PAPER].ledger
            ):
                raise RepositoryConflictError("PAPER_JOURNAL_FINANCIAL_PREDECESSOR_CHANGED")
            calculated = prepare_native_paper_observed(
                captured.root,
                machine,
                captured.record,
                captured.evidence,
                captured.origin_json,
                parent=digest,
            )
            step = calculated.step
            value = _native_primary_observed_value(machine, captured, calculated, current, cut)
            with writer.transaction():
                work.check(caller=False)
                if (
                    self._fingerprint(writer) != before
                    or self.owner is not owner
                    or self.financial is not financial
                    or owner.clock is not clock
                    or self._risk_publication is not current
                    or self._financial_cut is not cut
                ):
                    raise RepositoryConflictError("PAPER_JOURNAL_CAPTURE_CHANGED_BEFORE_EFFECT")
                if journal.append_records_pending(writer, value):
                    raise RepositoryConflictError("PAPER_JOURNAL_CANNOT_APPEND_RISK_RECORD")
                publication_id = journal.publish_pending(
                    writer,
                    value,
                    cut,
                    economic_saved=self._primary_economic_saved(writer, value.plan_origin_json),
                    observed_saved=observed_saved,
                )
                machine_after = journal.preview_machine(value)
                checkpoint = native_paper_machine_snapshot_type()(
                    publication_id,
                    digest if step is None else sha256(step).hexdigest(),
                    machine_after.dispatches,
                    machine_after.orders,
                    machine_after.dispatch_states,
                )
            post_source: NativePaperSourceV2 | None = None
            post_error: BaseException | None = None
            still_trusted = self._trust is trusted
            self._trust = None
            try:
                # OBSERVED-INCREMENTAL-AFTER-OWN-FULL-20261124: the measured TRADE
                # post-FULL full replay took10.566s before protection. Reuse the
                # SYSTEM known-append rule; unchanged sync verifies every new row.
                after = self._fingerprint(writer)
                if own_full := (
                    still_trusted
                    and trusted is not None
                    and trusted.writer() is writer
                    and trusted.fingerprint == before
                    and after[1] == before[1]
                ):
                    self._trust = _Trust(weakref.ref(writer), after)
                self._sync(writer, self._financial_scopes)
                post_cut = self._financial_cut
                if post_cut is None:
                    raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve this exact post-FULL error until committed accounting finishes.
                post_source = _native_journal_source(
                    self,
                    journal,
                    writer,
                    post_cut,
                    observed_source=(source, current, publication_id)
                    if own_full and post_cut is cut and self._trusted(writer, after)
                    else None,
                )
            except BaseException as error:  # noqa: BLE001 -- Account every committed FULL, then re-raise this same exception.
                # The FULL already committed: preserve accounting before the same error escapes.
                post_error = error
            receipt = _issue_native_paper_journal_commit(
                work, calculated, owner, publication_id, checkpoint, source=post_source
            )
            (
                self._native_commits[work],
                self._native_machine_commits[work],
                self._native_journal_sources[work],
            ) = receipt, (receipt, checkpoint), (post_source, post_error)
            work._machine_snapshot = checkpoint
            work._physical_commit = receipt
            _account_native_paper_journal(work._owner, work, receipt)
            if post_error is not None:
                raise post_error
            work._publication, work._cut = self._risk_publication, self._financial_cut
            return calculated

        # Same synchronous Writer job as the existing native decision path.
        # Pure immutable financial bytes/step preparation expire with this call.
        result = owner.call(_in_job_scope(publish))
        self._native_returns[work] = result
        work._physical_result = result
        return result

    def _publish_native_system(self, work: NativePaperWork) -> PaperSystemCalculation:  # noqa: C901, PLR0915 -- Keep actual same-Writer/FULL/receipt boundary together.
        """Actual no-order SYSTEM TX1/TX2/O2 in the same original paper.db FULL."""
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner
            or work._backend is not self._native_backend
            or work._kind is not NativePaperWorkKind.SYSTEM
        ):
            raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_WORK_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        captured = _check_native_paper_system(work._capture.system, caller=False)
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        configured = work._owner.paper_configuration(RiskBook.PAPER)
        deadline = work._deadline_ns
        sending = captured.phase is NativePaperSystemPhase.TX2
        if sending:
            if type(configured) is not NativePaperConfigurationOwner or deadline is None:
                raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_SEND_CONFIGURATION_REQUIRED")
            configured.check_generation(deadline_ns=deadline)

        def publish(writer: WriterConnection) -> PaperSystemCalculation:  # noqa: C901, PLR0912, PLR0915 -- Preserve original SYSTEM/FULL body plus protection-only physical read budgets.
            if writer.transaction_active or not owner.audit_connection_is_owned(writer):
                raise RepositoryError("PAPER_SYSTEM_ORIGINAL_COMMITTED_WRITER_REQUIRED")
            if paper_protection.system_origin_is_protection(captured.origin_json):
                with writer.read_budget(
                    paper_protection.read_check(self, writer, captured.deadline_ns)
                ):
                    self._sync(writer, self._financial_scopes)
            else:
                self._sync(writer, self._financial_scopes)
            before = self._fingerprint(writer)
            trusted = self._trust
            journal, current, cut = self._risk, self._risk_publication, self._financial_cut
            if journal is None or current is None or cut is None:
                raise RepositoryError("PAPER_SYSTEM_CURRENT_PUBLICATION_REQUIRED")
            digest = work._capture.risk_digest
            machine = self._capture_machine_pending(writer, digest)
            if (
                machine != captured.machine
                or current.event_id != captured.machine.publication_id
                or captured.repository is not work._owner
                or captured.root is not work._before
            ):
                raise RepositoryConflictError("PAPER_SYSTEM_MACHINE_PREDECESSOR_CHANGED")
            source = journal.capture_source(writer, cut)
            if (
                source.risk_revision != captured.root.books[RiskBook.PAPER].revision
                or source.risk_audit_head != captured.root.head
                or source.reservation_ledger != captured.root.books[RiskBook.PAPER].ledger
            ):
                raise RepositoryConflictError("PAPER_SYSTEM_FINANCIAL_PREDECESSOR_CHANGED")
            calculated = prepare_native_paper_system(captured, machine, parent=digest)
            if (
                type(calculated) is not native_paper_system_calculation_type()
                or calculated.before is not captured.root
                or calculated.record is not captured.record
                or calculated.phase is not captured.phase
                or calculated.evidence is not captured.evidence
            ):
                raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_CALCULATION_CHANGED")
            if not calculated.applied:
                if self._fingerprint(writer) != before:
                    raise RepositoryConflictError("PAPER_SYSTEM_NO_EFFECT_CAPTURE_CHANGED")
                work._publication, work._cut = current, cut
                return calculated
            value = _native_system_journal_value(
                current, cut, captured.record, captured.evidence, origin_json=calculated.origin_json
            )
            origin_json = calculated.origin_json
            if origin_json is None:
                raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_CALCULATION_ORIGIN_CHANGED")
            origin = loads_strict(origin_json.encode("ascii"))
            if (
                not isinstance(origin, dict)
                or origin.get("phase") != calculated.phase.value
                or origin.get("outcome_json") != calculated.outcome_json
            ):
                raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_CALCULATION_ORIGIN_CHANGED")
            protection_checkpoint: tuple[paper_protection.PaperProtectionOrigin, str] | None = None
            if origin.get("format") == "trader.native-paper-protection-origin.v1":
                with writer.read_budget(
                    paper_protection.read_check(self, writer, captured.deadline_ns)
                ):
                    protection_checkpoint = paper_protection.check_system_origin(
                        self, writer, origin_json
                    )
            with writer.transaction():
                work.check(caller=False)
                if (
                    self._fingerprint(writer) != before
                    or self.owner is not owner
                    or self.financial is not financial
                    or owner.clock is not clock
                    or self._risk_publication is not current
                    or self._financial_cut is not cut
                ):
                    raise RepositoryConflictError("PAPER_SYSTEM_CAPTURE_CHANGED_BEFORE_EFFECT")
                if journal.append_records_pending(writer, value):
                    raise RepositoryConflictError("PAPER_SYSTEM_CANNOT_APPEND_RISK_RECORD")
                publication_id = journal.publish_pending(
                    writer, value, cut, economic_saved=self._financial_saved
                )
                machine_after = journal.preview_machine(value)
                checkpoint = native_paper_machine_snapshot_type()(
                    publication_id,
                    digest,
                    machine_after.dispatches,
                    machine_after.orders,
                    machine_after.dispatch_states,
                )
            # SYSTEM-OWN-FULL-SOURCE-REUSE-20261124: keep only this job's validated DATA.
            # The original post-FULL sync still verifies every newly stored row.
            own_full_source: NativePaperSourceV2 | None = None
            post_source: NativePaperSourceV2 | None = None
            post_error: BaseException | None = None
            still_trusted = self._trust is trusted
            self._trust = None
            try:
                # INCREMENTAL-AFTER-OWN-FULL-20261122 for SYSTEM (measured DIAG-SYSPUB-cf49d1d2-B:
                # pre-sync 11-15 ms, machine/source 39-51 ms, prepare 58-70 ms, FULL 220-649 ms,
                # then this post-commit sync and source 5283-6002 ms of a 5642-6730 ms job, the
                # SYSTEM publish timeouts): as the JOURNAL and native work publishes do, only this
                # original Writer's confirmed FULL append extends the verified prefix (the trust
                # captured after the pre-sync still installed, same Writer, pre-FULL fingerprint,
                # data_version unchanged); the sync then verifies every new row once. Anything
                # else still replays the whole history.
                after = self._fingerprint(writer)
                if (
                    still_trusted
                    and trusted is not None
                    and trusted.writer() is writer
                    and trusted.fingerprint == before
                    and after[1] == before[1]
                ):
                    self._trust = _Trust(weakref.ref(writer), after)
                    own_full_source = source
                    if protection_checkpoint is not None:
                        with writer.read_budget(
                            paper_protection.read_check(self, writer, captured.deadline_ns)
                        ):
                            self._remember_checkpoint(
                                journal._event(writer, publication_id),
                                protection_checkpoint[0],
                                self._trust,
                                checkpoint_text=protection_checkpoint[1],
                            )
                if paper_protection.system_origin_is_protection(captured.origin_json):
                    with writer.read_budget(
                        paper_protection.read_check(self, writer, captured.deadline_ns)
                    ):
                        self._sync(writer, self._financial_scopes)
                        post_cut = self._financial_cut
                        if post_cut is None:
                            raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve this exact post-FULL error until committed accounting finishes.
                        post_source = _native_journal_source(
                            self,
                            journal,
                            writer,
                            post_cut,
                            system_source=(own_full_source, current, publication_id)
                            if own_full_source is not None
                            and post_cut is cut
                            and self._trusted(writer, after)
                            else None,
                        )
                else:
                    self._sync(writer, self._financial_scopes)
                    post_cut = self._financial_cut
                    if post_cut is None:
                        raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve this exact post-FULL error until committed accounting finishes.
                    post_source = _native_journal_source(
                        self,
                        journal,
                        writer,
                        post_cut,
                        system_source=(own_full_source, current, publication_id)
                        if own_full_source is not None
                        and post_cut is cut
                        and self._trusted(writer, after)
                        else None,
                    )
            except BaseException as error:  # noqa: BLE001 -- Account every committed FULL, then re-raise this same exception.
                # The FULL already committed: preserve accounting before the same error escapes.
                post_error = error
            finally:
                self._known.pop(publication_id, None)
            receipt = _issue_native_paper_system_commit(
                work, calculated, owner, publication_id, checkpoint, source=post_source
            )
            (
                self._native_commits[work],
                self._native_machine_commits[work],
                self._native_journal_sources[work],
            ) = receipt, (receipt, checkpoint), (post_source, post_error)
            work._machine_snapshot = checkpoint
            work._physical_commit = receipt
            _account_native_paper_system(work._owner, work, receipt)
            if post_error is not None:
                raise post_error
            work._publication, work._cut = self._risk_publication, self._financial_cut
            return calculated

        work.check(caller=False)
        result = owner.call(_native_system_context(_in_job_scope(publish)))
        self._native_returns[work] = result
        work._physical_result = result
        if sending:
            if type(configured) is not NativePaperConfigurationOwner or deadline is None:
                raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_SEND_CONFIGURATION_REQUIRED")
            configured.check_generation(deadline_ns=deadline)
        return result

    def _publish_native_decision(  # noqa: C901, PLR0912, PLR0915 -- Concrete original owner/closed work boundary; original algorithms retained.
        self, work: NativePaperWork | NativePaperConfigurationWork
    ) -> NativePaperPublicationResult:
        """Calculate, append original risk records and STEP in ONE original FULL unit."""
        if type(work) is NativePaperConfigurationWork:
            return self._publish_native_configuration(work)
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner
            or work._backend is not self._native_backend
        ):
            raise RepositoryError("PAPER_NATIVE_ORIGINAL_WORK_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        if work._kind is NativePaperWorkKind.SYSTEM:
            system_result = self._publish_native_system(work)
            if type(system_result) is not PaperSystemCalculation:
                raise RepositoryError("PAPER_SYSTEM_ORIGINAL_RESULT_REQUIRED")
            return system_result
        if work._kind is NativePaperWorkKind.JOURNAL:
            journal_result = self._publish_native_journal(work)
            if type(journal_result) not in (PaperJournalCalculation, PaperObservedCalculation):
                raise RepositoryError("PAPER_JOURNAL_ORIGINAL_RESULT_REQUIRED")
            return journal_result
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        configured = work._owner.paper_configuration(RiskBook.PAPER)
        initial_ports = None
        if work._kind is NativePaperWorkKind.STATE:
            if financial is None:
                raise RepositoryError("PAPER_NATIVE_INITIAL_FINANCIAL_OWNER_REQUIRED")
            initial_ports = _native_flat_source_ports(financial.source, financial.policy)
        executable = work._kind is NativePaperWorkKind.ENTRY
        if work._kind is NativePaperWorkKind.DECISION:
            unit = work.unit()
            if type(unit) is not PreparedDecision:
                raise RepositoryError("PAPER_NATIVE_ORIGINAL_DECISION_UNIT_REQUIRED")
            executable = (
                work._owner.lookup(unit.request) is None
                and unit.answer.verdict.effect is IntentEffect.RISK_INCREASING
                and (
                    unit.answer.approval is not None or unit.answer.protection_approval is not None
                )
            )
        if executable:
            if type(configured) is not NativePaperConfigurationOwner:
                raise RepositoryError("PAPER_NATIVE_ACTIVE_CONFIGURATION_REQUIRED")
            deadline = work._deadline_ns
            if deadline is None:
                raise RepositoryError("PAPER_NATIVE_CONFIGURATION_HORIZON_REQUIRED")
            configured.check_generation(deadline_ns=deadline)
            # VALIDATE-AT-BOUNDARY-20261121: check_executable (the configuration READ matched to
            # this decision, including its context replay) runs once, inside the Writer job
            # below, before any write; a second identical run here only delayed the commit.

        def publish(writer: WriterConnection) -> NativePaperCalculation:  # noqa: C901, PLR0912, PLR0915 -- Original FULL body with explicit native configuration refusal; no algorithm move.
            if writer.transaction_active or not owner.audit_connection_is_owned(writer):
                raise RepositoryError("PAPER_NATIVE_ORIGINAL_COMMITTED_WRITER_REQUIRED")
            if executable:
                # DECISION CHEAP-CHECKS-FIRST-20261120: the configuration READ's currentness
                # (record, root, epoch, coordinate and its deadline) is judged here, on this one
                # Writer, before the replay and encode work; nothing else can write between
                # this check and the FULL below. The check itself is unchanged.
                if type(configured) is not NativePaperConfigurationOwner:
                    raise RepositoryError("PAPER_NATIVE_ACTIVE_CONFIGURATION_REQUIRED")
                configured.check_executable(work)
            before = self._fingerprint(writer)
            self._sync(writer, self._financial_scopes)
            trusted = self._trust
            journal, current, cut = self._risk, self._risk_publication, self._financial_cut
            if journal is None or current is None or cut is None:
                raise RepositoryError("PAPER_NATIVE_CURRENT_PUBLICATION_REQUIRED")
            if journal.current_digest(writer) != work._owner._digest:
                raise RepositoryConflictError("PAPER_NATIVE_CURRENT_DIGEST_CHANGED")
            source = journal.capture_source(writer, cut)
            if (
                source.risk_revision != work._before.books[RiskBook.PAPER].revision
                or source.risk_audit_head != work._before.head
                or source.reservation_ledger != work._before.books[RiskBook.PAPER].ledger
            ):
                raise RepositoryConflictError("PAPER_NATIVE_CURRENT_ROOT_CHANGED")

            def stale() -> PaperDecisionCalculation:
                """No transaction, FULL or receipt: the engine collects again (bounded)."""
                if self._fingerprint(writer) != before:
                    raise RepositoryConflictError("PAPER_NATIVE_NO_EFFECT_STALE_WRITER_CHANGED")
                work._publication, work._cut = current, cut
                latest = work._owner._capture_root()
                return PaperDecisionCalculation(
                    work._before,
                    None,
                    Stale(work._owner._current(latest, RiskBook.PAPER)),
                    None,
                )

            # An ECONOMIC or JOURNAL FULL since issuance moved the durable financial
            # coordinate (the Root's financial fields can stay), or one landed between the
            # executable's configuration READ and its issuance (the READ's coordinate is not
            # the Work's): a real race, decided again with no FULL.
            if work._kind is NativePaperWorkKind.DECISION and (
                work.coordinate_moved()
                or (
                    executable
                    and type(configured) is NativePaperConfigurationOwner
                    and configured.observed_coordinate(work) != work._coordinate
                )
            ):
                return stale()
            admission: tuple[DecisionContextV3, GateAnswer] | None = None
            entry_admission: tuple[DecisionContextV3 | None, GateAnswer] | None = None
            if work._kind is NativePaperWorkKind.EXPIRY:
                expiry = work._capture.expiry
                if expiry is None:
                    raise RepositoryError("PAPER_NATIVE_ISSUED_EXPIRY_REQUIRED")
                calculated: NativePaperCalculation = prepare_native_paper_expiry(
                    work._before,
                    expiry.now_utc_ns,
                    parent=work._owner._digest,
                )
            elif work._kind is NativePaperWorkKind.STATE:
                if initial_ports is None or financial is None:
                    raise RepositoryError("PAPER_NATIVE_INITIAL_SOURCE_REQUIRED")
                operating = work._capture.operating_state
                if operating is not None:
                    state_unit = initial_ports.operating_state_unit(operating, work, writer)
                else:
                    if (
                        current.value.operation != "GENESIS"
                        or current.machine.dispatches
                        or current.machine.orders
                        or current.machine.dispatch_states
                    ):
                        raise RepositoryConflictError("PAPER_NATIVE_INITIAL_MACHINE_NOT_PRISTINE")
                    state_unit = initial_ports.initial_state_unit(
                        work._initial_state,
                        work,
                        writer,
                    )
                calculated = prepare_native_paper_states(
                    work._before,
                    state_unit,
                    parent=work._owner._digest,
                )
            elif work._kind is NativePaperWorkKind.ENTRY:
                loan = work.entry(caller=False)
                calculated = prepare_native_paper_entry(
                    work._before,
                    loan.capture.known,
                    loan.data.record,
                    loan.event,
                    source,
                    parent=work._owner._digest,
                )
                if loan.capture.known.answer.approval is not None:
                    # OQ6: the PRIMARY entry (prepare_native_paper_entry admits only a
                    # PRIMARY, non-reduce-only dispatch) is judged again inside its FULL.
                    entry_admission = loan.capture.context, loan.capture.known.answer
                if calculated.after is None and (
                    dict(current.machine.dispatches).get(loan.data.record.key)
                    != canonical_bytes(loan.data.record.body()).decode("ascii")
                    or loan.data.record.key not in dict(current.machine.orders)
                ):
                    raise RepositoryConflictError("PAPER_NATIVE_RETAINED_ENTRY_MACHINE_CHANGED")
            elif work._kind is NativePaperWorkKind.DECISION:
                decision = work.unit()
                if type(decision) is not PreparedDecision:
                    raise RepositoryError("PAPER_NATIVE_ORIGINAL_DECISION_UNIT_REQUIRED")
                decided = prepare_native_paper_decision(
                    work._before,
                    decision,
                    source,
                    parent=work._owner._digest,
                )
                if decided.context is not None:
                    admission = decided.context, decision.answer
                calculated = decided
            else:
                raise RepositoryError("PAPER_NATIVE_PUBLICATION_KIND_REQUIRED")
            if calculated.after is not None:
                raw = calculated.step
                if raw is None:
                    raise RepositoryError("PAPER_NATIVE_CALCULATED_STEP_REQUIRED")
                value = PaperRiskEvent(
                    format="trader.paper-risk-publication.v2",
                    operation=(
                        "ENTRY"
                        if work._kind is NativePaperWorkKind.ENTRY
                        else "LIFECYCLE"
                        if work._kind in (NativePaperWorkKind.EXPIRY, NativePaperWorkKind.STATE)
                        else "RISK"
                    ),
                    parent_publication_id=current.event_id,
                    policy_sha256=cut.policy_sha256,
                    economic_event_id=current.value.economic_event_id,
                    economic_audit_sequence=current.value.economic_audit_sequence,
                    economic_cut_sha256=sha256(encode_financial(cut)).hexdigest(),
                    risk_codec="STEP",
                    risk_json=raw.decode("ascii"),
                    risk_payload_sha256=sha256(raw).hexdigest(),
                    risk_audit_sequences=(),
                    dispatch_previous_sha256=None,
                    dispatch_json=(
                        canonical_bytes(work.entry(caller=False).data.record.body()).decode("ascii")
                        if work._kind is NativePaperWorkKind.ENTRY
                        else None
                    ),
                    effects={},
                    order_previous_sha256=None,
                    order_json=(
                        canonical_bytes(
                            loads_strict(
                                TypeAdapter(OrderRecord).dump_json(
                                    work.entry(caller=False).data.order
                                )
                            )
                        ).decode("ascii")
                        if work._kind is NativePaperWorkKind.ENTRY
                        else None
                    ),
                    order_evidence_json=None,
                    plan_origin_json=(
                        work.entry(caller=False).data.origin.decode("ascii")
                        if work._kind is NativePaperWorkKind.ENTRY
                        else None
                    ),
                )
                retired: PaperSaved | None = None
                try:
                    with writer.transaction():
                        work.check(caller=False)
                        if work._kind is NativePaperWorkKind.STATE:
                            if initial_ports is None or financial is None:
                                raise RepositoryError("PAPER_NATIVE_INITIAL_SOURCE_REQUIRED")
                            operating = work._capture.operating_state
                            if operating is not None:
                                initial_ports.operating_state_unit(operating, work, writer)
                            else:
                                initial_ports.initial_state_unit(work._initial_state, work, writer)
                        if admission is not None or entry_admission is not None:
                            # PRICE-MOVES-LIMIT-ORDERS-20261119: the CURRENT Root the Writer sees
                            # inside this FULL unit, one owned corrected moment, by content.
                            latest = work._owner._capture_root()
                            moment = commit_moment(
                                latest,
                                work._owner._clock_controller._clock,
                            )
                            if admission is not None:
                                _require_admitted(
                                    commit_admission(admission[0], admission[1], latest, moment)
                                )
                            if entry_admission is not None:
                                _require_entry_unrestricted(
                                    _entry_restriction(entry_admission, latest, moment)
                                )
                        captured = work._capture
                        if (
                            self._fingerprint(writer) != before
                            or self.owner is not owner
                            or self.financial is not financial
                            or owner.clock is not clock
                            or self._risk_publication is not current
                            or self._financial_cut is not cut
                        ):
                            raise RepositoryConflictError(
                                "PAPER_NATIVE_PUBLICATION_CAPTURE_CHANGED"
                            )
                        publish_cut = cut
                        if work._kind is NativePaperWorkKind.EXPIRY:
                            # EXPIRY-REPUBLISHES-ECONOMIC-20261122: the expired never-sent
                            # reservation leaves the saved cut in this same FULL unit.
                            retired, economic, publish_cut, _own = (
                                self._retire_reservation_economic(
                                    writer, raw, calculated.after.books[RiskBook.PAPER].ledger
                                )
                            )
                            value = _after_retired_economic(value, economic, publish_cut)
                        sequences = journal.append_records_pending(writer, value)
                        value = value.model_copy(update={"risk_audit_sequences": sequences})
                        publication_id = journal.publish_pending(writer, value, publish_cut)
                        machine_after = journal.preview_machine(value)
                        checkpoint = native_paper_machine_snapshot_type()(
                            publication_id,
                            sha256(raw).hexdigest(),
                            machine_after.dispatches,
                            machine_after.orders,
                            machine_after.dispatch_states,
                        )
                except _CommitAdmissionStale:
                    return stale()
                # Context return proves actual FULL. Issue/account BEFORE any
                # fallible replay, caller observation, expiry or cancellation.
                receipt = _issue_native_paper_commit(
                    work, captured, calculated, owner, publication_id
                )
                self._native_commits[work] = receipt
                self._native_machine_commits[work] = receipt, checkpoint
                work._machine_snapshot = checkpoint
                work._physical_commit = receipt
                captured.owner._account_physical(work, receipt)
                after = self._fingerprint(writer)
                if (
                    trusted is not None
                    and self._trust is trusted
                    and trusted.writer() is writer
                    and trusted.fingerprint == before
                    and after[1] == before[1]
                ):
                    # Only this original Writer's confirmed FULL append extended the verified
                    # prefix (no other connection committed: data_version unchanged); the
                    # unchanged sync verifies every new row once instead of replaying the whole
                    # history again (measured 1063-1077 ms after a decision FULL).
                    self._trust = _Trust(weakref.ref(writer), after)
                else:
                    self._trust = None
                self._sync(writer, self._financial_scopes)
                if retired is not None:
                    self._install_retired(retired)
            elif self._fingerprint(writer) != before:
                raise RepositoryConflictError("PAPER_NATIVE_NO_CHANGE_CAPTURE_CHANGED")
            work._publication, work._cut = self._risk_publication, self._financial_cut
            return calculated

        def publish_job(writer: WriterConnection) -> NativePaperCalculation:
            # REPLAY-ONCE-PER-PUBLISH-20261120: inside this one Writer job each durable
            # receipt/context's original replay is verified once and reused; the scope's
            # entries are discarded when the job returns.
            with _publish_job_replay_scope():
                return publish(writer)

        result = owner.call(publish_job)
        # Only return from the original Writer call establishes physical completion.
        self._native_returns[work] = result
        work._physical_result = result
        if executable:
            NativePaperWork.check_returned(work, result, caller=False)
            if type(configured) is not NativePaperConfigurationOwner:
                raise RepositoryError("PAPER_NATIVE_ACTIVE_CONFIGURATION_REQUIRED")
            deadline = work._deadline_ns
            if deadline is None:
                raise RepositoryError("PAPER_NATIVE_CONFIGURATION_HORIZON_REQUIRED")
            configured.check_generation(deadline_ns=deadline)
            work.check(caller=False)
        return result

    def _capture_native_work(self, work: NativePaperWork) -> NativePaperSourceV2:
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner
            or work._backend is not self._native_backend
            or work._kind is not NativePaperWorkKind.READ
            or work._unit_json is not None
        ):
            raise RepositoryError("PAPER_NATIVE_ORIGINAL_READ_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        configured = work._owner.paper_configuration(RiskBook.PAPER)
        cfg_scope = False
        deadline = work._deadline_ns
        if (
            type(configured) is NativePaperConfigurationOwner
            and configured._record is not None
            and deadline is not None
        ):
            try:
                configured.check_generation(deadline_ns=deadline)
                cfg_scope = True
            except PaperConfigurationUnavailable:
                pass

        def read(writer: WriterConnection) -> NativePaperSourceV2:
            if writer.transaction_active:
                raise RepositoryError("PAPER_NATIVE_COMMITTED_SNAPSHOT_REQUIRED")
            before = self._fingerprint(writer)
            self._sync(writer, self._financial_scopes)
            journal, cut = self._risk, self._financial_cut
            if (
                journal is None
                or cut is None
                or journal.current_digest(writer) != work._owner._digest
            ):
                raise RepositoryConflictError("PAPER_NATIVE_SOURCE_ROOT_CHANGED")
            result = journal.capture_source(writer, cut)
            work.check(caller=False)
            if self._fingerprint(writer) != before:
                self._trust = None
                raise RepositoryConflictError("PAPER_NATIVE_SOURCE_CAPTURE_CHANGED")
            work._publication, work._cut = self._risk_publication, self._financial_cut
            checkpoint = self._capture_machine_pending(writer, journal.current_digest(writer))
            self._native_machine_returns[work] = checkpoint
            work._machine_snapshot = checkpoint

            return result

        result = self.owner.call(_in_job_scope(read))
        self._native_returns[work] = result
        work._physical_result = result
        if cfg_scope and type(configured) is NativePaperConfigurationOwner and deadline is not None:
            try:
                configured.check_generation(deadline_ns=deadline)
            except PaperConfigurationUnavailable:
                pass
            else:
                record = configured._record
                checkpoint = self._native_machine_returns.get(work)
                if record is not None and checkpoint is not None:
                    self._configuration_read_scopes[work] = _NativeConfigurationObservation(
                        work._before,
                        configured._epoch,
                        record,
                        deadline,
                        result,
                        # The physical coordinate this READ's source was taken at.
                        coordinate=(checkpoint.risk_digest, checkpoint.publication_id),
                    )
        return result

    def bind_native_risk(self, repository: PaperRiskRepository) -> None:
        """Bind the same original journal, never issue risk or runtime authority."""
        if (
            self._risk is not None
            or type(repository) is not PaperRiskRepository
            or repository.owner is not self.owner
        ):
            raise RepositoryError("PAPER_NATIVE_RISK_JOURNAL_OWNER_REQUIRED")

        def bind(writer: WriterConnection) -> None:
            self._home(writer)
            if self._risk is not None or self.owner.clock is not repository.owner.clock:
                raise RepositoryError("PAPER_NATIVE_RISK_JOURNAL_ALREADY_BOUND")
            self._risk = repository
            repository._protection_completion = self._check_protection_completion
            # The next original sync replays the complete actual audit/outbox.
            # No previously ignored combined event can become a trusted prefix.
            self._trust = None

        self.owner.call(bind)

    def _check_protection_completion(
        self, writer: WriterConnection, row: OutboxEvent, debt: OutboxEvent
    ) -> object:
        return paper_protection.completion_proof(self, writer, row, debt)

    def risk_publication(self) -> PaperRiskPublication | None:
        """Verified journal coordinates/graph DATA, never an installed Risk owner."""

        def read(writer: WriterConnection) -> PaperRiskPublication | None:
            if self._risk is None:
                raise RepositoryError("PAPER_NATIVE_RISK_JOURNAL_NOT_BOUND")
            self._sync(writer, self._financial_scopes)
            return self._risk_publication

        return self.owner.call(read)

    @staticmethod
    def _home(writer: WriterConnection) -> None:
        require_full(writer)
        if writer.settings.path.name != "paper.db":
            raise RepositoryError("PAPER_DATABASE_HOME_REFUSED")

    # -- verified replay -------------------------------------------------------------

    @staticmethod
    def _fingerprint(writer: WriterConnection) -> tuple[int, int]:
        changes = writer.query("SELECT total_changes()")
        version = writer.query("PRAGMA data_version")
        values = (changes[0][0] if changes else None, version[0][0] if version else None)
        if type(values[0]) is not int or type(values[1]) is not int:
            raise AuditIntegrityError("PAPER_WRITER_FINGERPRINT_REFUSED")
        return values[0], values[1]

    def _trusted(self, writer: WriterConnection, fingerprint: tuple[int, int]) -> bool:
        trust = self._trust
        return trust is not None and trust.writer() is writer and trust.fingerprint == fingerprint

    def _remember_checkpoint(
        self,
        event: OutboxEvent,
        origin: paper_protection.PaperProtectionOrigin,
        trust: _Trust,
        *,
        checkpoint_text: str | None = None,
    ) -> None:
        """Plain own-commit DATA, retained only through its post-FULL sync."""
        text = canonical_json(event.payload)
        self._known[event.event_id] = _Known(
            text,
            checkpoint=(
                trust,
                event.sequence,
                event.audit_sequence,
                origin,
                text if checkpoint_text is None else checkpoint_text,
            ),
        )

    def _known_checkpoint_origin(
        self,
        writer: WriterConnection,
        event: OutboxEvent,
        payload: object,
        current: PaperRiskPublication,
    ) -> paper_protection.PaperProtectionOrigin | None:
        known = self._known.get(event.event_id)
        if known is None or known.checkpoint is None:
            return None
        trust, sequence, audit_sequence, origin, checkpoint_text = known.checkpoint
        if (
            trust.writer() is not writer
            or (sequence, audit_sequence) != (event.sequence, event.audit_sequence)
            or known.text != canonical_json(event.payload)
            or checkpoint_text != canonical_json(payload)
            or self._risk is None
            or current is not self._risk._publication
            or self._risk._risk_graph is None
            or current.event_id != origin.current_publication_id
            or self._fingerprint(writer) != trust.fingerprint
        ):
            return None
        return origin

    def _reset(self) -> None:
        self._chains = {}
        self._after = 0
        self._financial_cut = None
        self._financial_cut_sha256 = None
        self._financial_saved = None
        self._unpublished = {}
        self._known = {}
        self._risk_publication = None
        self._configuration_publication = None
        self._result_gaps = []
        self._protection_history = {}
        self._protection_history_head = None
        self._protection_replay_trust = None

    def _scopes(self, scope: VenueScope) -> tuple[VenueScope, ...]:
        return (scope, *self._financial_scopes)

    def _sync(self, writer: WriterConnection, scopes: Iterable[VenueScope]) -> None:
        """Bring the verified replay to the database's current end, or refuse."""
        try:
            self._home(writer)
            requested = {_scope(scope) for scope in scopes}
            fingerprint = self._fingerprint(writer)
            trusted = self._trust
            incremental = self._trusted(writer, fingerprint)
            # Only this original incremental prefix may serve predecessor DATA.
            # A nested sync discards, and never restores, an outer replay mark.
            self._protection_replay_trust = (
                trusted if incremental and self._protection_replay_trust is None else None
            )
            self._trust = None
            audit = AuditLog(writer, self.owner.clock)
            if incremental:
                audit.verify_new()
            else:
                if self._risk is not None:
                    self._risk.reset_replay(writer)
                self._reset()
                audit.verify()
            self._consume(writer)
            for key, chain in self._chains.items():
                if chain.mirrored:
                    self._verify_changed(writer, chain)
                elif key in requested:
                    self._verify_mirrors(writer, chain)
                    chain.mirrored = True
                chain.changed_orders.clear()
                chain.changed_fills.clear()
                chain.fills_removed = False
            self._trust = _Trust(weakref.ref(writer), fingerprint)
        except BaseException:
            self._trust = None
            if self._risk is not None:
                self._risk.invalidate_primary_effect_index()
            raise
        finally:
            self._protection_replay_trust = None

    def _index_protection_history(
        self, event: OutboxEvent, publication: PaperRiskPublication
    ) -> None:
        """Project only after the original physical Risk verifier accepted this row."""
        value = publication.value
        if value.dispatch_json is not None:
            record = _dispatch_record_from_json(value.dispatch_json.encode("ascii"))
            if record.key.purpose is DispatchPurpose.PRIMARY:
                rows = self._protection_history.setdefault(record.key, [])
                before = rows[-1][1] if rows else paper_protection._ProtectionHistory()
                state = paper_protection._fold_protection_history(before, value)
                if state != before:
                    rows.append((event.sequence, state))
        self._protection_history_head = event.event_id

    def _protection_history_at(
        self, writer: WriterConnection, key: DispatchKey, limit: int
    ) -> paper_protection._ProtectionHistory | None:
        current, journal = self._risk_publication, self._risk
        trust = self._trust if self._trust is not None else self._protection_replay_trust
        if (
            trust is None
            or current is None
            or journal is None
            or current is not journal._publication
            or current.event_id != self._protection_history_head
            or self._after < limit
        ):
            return None
        rows = self._protection_history.get(key, ())
        index = bisect_right(rows, limit, key=lambda row: row[0]) - 1
        state = rows[index][1] if index >= 0 else paper_protection._ProtectionHistory()
        if state.error is not None:
            return None
        # Autocommit/read_budget does not pin a snapshot. Recheck at the reuse read.
        if trust.writer() is not writer or trust.fingerprint != self._fingerprint(writer):
            return None
        return state

    def _configuration_event(self, writer: WriterConnection, event: OutboxEvent) -> None:
        if self._risk is None or self.financial is None or self._financial_cut is None:
            raise AuditIntegrityError("PAPER_CONFIGURATION_NATIVE_OWNER_NOT_BOUND")
        self._configuration_publication = self._risk.verify_configuration(
            writer,
            event,
            self._financial_cut,
            self.financial.policy,
            self._configuration_publication,
        )

    def _read_native_protection_origin(
        self, writer: WriterConnection, publication_id: str, event_ordinal: int, *, deadline_ns: int
    ) -> object:
        with (
            writer.read_budget(paper_protection.read_check(self, writer, deadline_ns)),
            _publish_job_replay_scope(),
        ):
            return paper_protection.capture_protection_origin(
                self, writer, publication_id, event_ordinal
            )

    def _read_native_protection_checkpoint(
        self, writer: WriterConnection, origin: object, *, deadline_ns: int
    ) -> object:
        self._verify_native_owner()
        if writer.transaction_active or not self.owner.audit_connection_is_owned(writer):
            raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COMMITTED_WRITER_REQUIRED")
        with (
            writer.read_budget(paper_protection.read_check(self, writer, deadline_ns)),
            financial_job_scope(),
        ):
            self._sync(writer, self._financial_scopes)
            if not isinstance(origin, paper_protection.PaperProtectionOrigin):
                raise RepositoryConflictError("PAPER_PROTECTION_ORIGIN_REQUIRED")
            return paper_protection.latest_checkpoint(self, writer, origin)

    def _read_native_protection_delivery(
        self, writer: WriterConnection, captured: object
    ) -> object:
        source = paper_protection._checkpoint_source(self)
        data = source.check_protection_delivery(captured, writer)
        if not isinstance(data, paper_protection.ProtectionCheckpointDeliveryData):
            raise RepositoryConflictError("PAPER_PROTECTION_DELIVERY_DATA_REQUIRED")
        with (
            writer.read_budget(paper_protection.read_check(self, writer, data.deadline_ns)),
            financial_job_scope(),
        ):
            self._sync(writer, self._financial_scopes)
            if source.check_protection_delivery(captured, writer) != data:
                raise RepositoryConflictError("PAPER_PROTECTION_DELIVERY_CHANGED")
            return paper_protection.capture_delivery_protection_origin(self, writer, data), data

    def _read_native_protection_delivery_receipt(
        self, writer: WriterConnection, captured: object
    ) -> str | None:
        source = paper_protection._checkpoint_source(self)
        data = source.check_protection_delivery(captured, writer)
        with (
            writer.read_budget(paper_protection.read_check(self, writer, data.deadline_ns)),
            financial_job_scope(),
        ):
            self._sync(writer, self._financial_scopes)
            if source.check_protection_delivery(captured, writer) != data:
                raise RepositoryConflictError("PAPER_PROTECTION_DELIVERY_CHANGED")
            rows = writer.query(
                "SELECT event_id FROM event_outbox WHERE kind=? AND "
                "json_extract(payload_json,'$.transition_event_id')=? AND "
                "json_extract(payload_json,'$.event_ordinal')=?",
                (
                    paper_protection.PROTECTION_CONSUMPTION_KIND,
                    data.saved.event_id,
                    data.event_ordinal,
                ),
            )
            if len(rows) > 1:
                raise AuditIntegrityError("PAPER_PROTECTION_DUPLICATE_DELIVERY_CONSUMPTION")
            return None if not rows else cast("str", rows[0][0])

    def _publish_native_protection_checkpoint(
        self, writer: WriterConnection, captured: object
    ) -> str:
        with financial_job_scope():
            return paper_protection.publish_checkpoint(self, writer, captured)

    def _read_native_protection_census(
        self, writer: WriterConnection, *, deadline_ns: int
    ) -> object:
        with writer.read_budget(paper_protection.read_check(self, writer, deadline_ns)):
            return paper_protection.read_protection_census(self, writer)

    def _recheck_native_protection_census(
        self, writer: WriterConnection, *, deadline_ns: int
    ) -> object:
        with writer.read_budget(paper_protection.read_check(self, writer, deadline_ns)):
            return paper_protection.recheck_protection_census(self, writer)

    def _native_protection_cover_type(self) -> type[object]:
        return paper_protection.protection_cover_kind(self)

    def _consume(self, writer: WriterConnection) -> None:  # noqa: C901, PLR0912 -- Preserve original replay branches and add authenticated protection consumers.
        journal = self._risk
        with (
            nullcontext()
            if journal is None
            else journal.replay_primary_effects(writer, self._after)
        ):
            while events := read_events(writer, after=self._after, limit=_BATCH):
                for event in events:
                    writer.check_read_budget()
                    risk_publication: PaperRiskPublication | None = None
                    with (
                        nullcontext()
                        if journal is None
                        else journal.replay_primary_effect_event(writer, event)
                    ):
                        if event.kind == _KIND:
                            self._transition_event(event)
                        elif event.kind == PAPER_UNREPLAYED_GAP_KIND:
                            self._result_gap_event(writer, event)
                        elif event.kind == FINANCIAL_EVENT_KIND and self.financial is not None:
                            self._financial_event(writer, event)
                        elif event.kind == "PAPER_RISK_PUBLICATION_V1":
                            raise AuditIntegrityError("PAPER_UNQUALIFIED_RISK_V1_REFUSED")
                        elif event.kind == PAPER_RISK_EVENT_KIND:
                            if self._risk is None or self._financial_cut is None:
                                raise AuditIntegrityError("PAPER_NATIVE_RISK_OWNER_NOT_BOUND")
                            protection_text = event.payload.get("plan_origin_json")
                            if type(protection_text) is str:
                                protection_origin = loads_strict(protection_text.encode("ascii"))
                                if (
                                    type(protection_origin) is dict
                                    and protection_origin.get("format")
                                    == "trader.native-paper-protection-origin.v1"
                                ):
                                    paper_protection.check_system_origin(
                                        self, writer, protection_text, checkpoint=event
                                    )
                            risk_publication = self._risk.verify(
                                writer,
                                event,
                                self._financial_cut,
                                self._risk_publication,
                                economic_saved=self._primary_economic_saved(
                                    writer, event.payload.get("plan_origin_json")
                                ),
                                observed_saved=self._primary_observed_saved(writer, event.payload),
                                query_served=self._primary_query_saved(writer, event.payload),
                            )
                            self._risk_publication = risk_publication
                        elif event.kind in {
                            PAPER_PRIMARY_EFFECT_COMPLETION_KIND,
                            PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
                        }:
                            if self._risk is None:
                                raise AuditIntegrityError(
                                    "PAPER_PRIMARY_EFFECT_COMPLETION_OWNER_REQUIRED"
                                )
                            # The event scope re-verifies this actual row before its index update.
                        elif event.kind == "PAPER_PROTECTION_CHECKPOINT_V1":
                            paper_protection.consume_checkpoint(self, writer, event)
                        elif event.kind == paper_protection.PROTECTION_CONSUMPTION_KIND:
                            paper_protection.consume_delivery(self, writer, event)
                        elif event.kind == PAPER_CONFIGURATION_EVENT_KIND:
                            self._configuration_event(writer, event)
                        self._after = event.sequence
                    if risk_publication is not None:
                        self._index_protection_history(event, risk_publication)
            if self._risk is not None:
                self._risk.check_complete(writer)
            if self.financial is not None and self._unpublished:
                raise AuditIntegrityError("PAPER_FINANCIAL_NATIVE_HISTORY_NOT_FULLY_PUBLISHED")
            if self._risk_publication is not None and (
                self._financial_cut is None
                or self._risk_publication.value.economic_cut_sha256 != self._financial_cut_sha256
            ):
                raise AuditIntegrityError("PAPER_ECONOMIC_RISK_PAIR_NOT_FULLY_PUBLISHED")

    def _primary_query_saved(
        self, writer: WriterConnection, payload: Mapping[str, JsonValue]
    ) -> PaperSaved | None:
        text = payload.get("plan_origin_json")
        if type(text) is not str:
            return None
        origin = loads_strict(text.encode("ascii"))
        if (
            type(origin) is not dict
            or origin.get("format") != "trader.native-paper-primary-query.v1"
        ):
            return None
        writer.check_read_budget()
        origin = _primary_query_data(text)
        record = DispatchRecord.from_body(loads_strict(origin["dispatch_json"].encode("ascii")))
        chain = self._chains.get(_scope(record.scope))
        if chain is None:
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_SCOPE_HISTORY_REQUIRED")
        saved = chain.latest
        if (
            saved.event_id != origin["served_event_id"]
            or saved.sequence != origin["served_sequence"]
            or saved.revision != origin["served_revision"]
            or saved.audit_sequence != origin["served_audit_sequence"]
            or sha256(encode_transition(saved.transition)).hexdigest()
            != origin["served_transition_sha256"]
        ):
            raise AuditIntegrityError("PAPER_PRIMARY_QUERY_CURRENT_SAVED_REQUIRED")
        writer.check_read_budget()
        return saved

    def _primary_economic_saved(self, writer: WriterConnection, text: object) -> PaperSaved | None:
        if not isinstance(text, str):
            return self._financial_saved
        origin = loads_strict(text.encode("ascii"))
        if (
            not isinstance(origin, dict)
            or origin.get("format") != "trader.native-paper-primary-observed.v1"
        ):
            return self._financial_saved
        journal = self._risk
        if journal is None:
            raise AuditIntegrityError("PAPER_PRIMARY_NATIVE_HISTORY_REQUIRED")
        parent = journal._event(writer, origin["economic_publication_id"])
        value = PaperRiskEvent.from_bytes(canonical_bytes(parent.payload))
        financial = journal._event(writer, value.economic_event_id)
        matches = tuple(
            self._saved_at(writer, chain, index)
            for chain in self._chains.values()
            for index, revision in enumerate(chain.revisions)
            if revision.audit_sequence == financial.payload["transition_audit_sequence"]
        )
        if len(matches) != 1:
            raise AuditIntegrityError("PAPER_PRIMARY_ORIGINAL_ECONOMIC_SAVED_REQUIRED")
        return matches[0]

    def _primary_observed_saved(
        self, writer: WriterConnection, payload: Mapping[str, JsonValue]
    ) -> PaperSaved | None:
        text = payload.get("plan_origin_json")
        if type(text) is not str:
            return None
        origin = loads_strict(text.encode("ascii"))
        if (
            type(origin) is not dict
            or origin.get("format") != "trader.native-paper-primary-observed.v1"
        ):
            return None
        origin = _primary_observed_data(text)
        record = DispatchRecord.from_body(loads_strict(origin["dispatch_json"].encode("ascii")))
        chain = self._chains.get(_scope(record.scope))
        if chain is None:
            raise AuditIntegrityError("PAPER_PRIMARY_OBSERVED_SCOPE_HISTORY_REQUIRED")
        matches: list[int] = []
        for index, revision in enumerate(chain.revisions):
            writer.check_read_budget()
            if revision.event_id == origin["transition_event_id"]:
                matches.append(index)
        if len(matches) != 1:
            raise AuditIntegrityError("PAPER_PRIMARY_OBSERVED_TRANSITION_ANCESTRY_REQUIRED")
        return self._saved_at(writer, chain, matches[0])

    def _stored(
        self, payload: Mapping[str, JsonValue], base: JsonObject | None, base_sha256: str | None
    ) -> _Stored:
        """Re-derive the complete canonical transition bytes from one audited payload."""
        if "storage" not in payload:
            # A row written before delta storage: one complete transition object.
            whole = payload.get("transition")
            if not isinstance(whole, dict):
                raise AuditIntegrityError("PAPER_JOURNAL_LINEAGE_CHANGED")
            raw = canonical_json(whole).encode("ascii")
            return _Stored(whole, raw, sha256(raw).hexdigest(), checkpoint=True, size=len(raw))
        if set(payload) - {PAPER_MONEY_CODEC_FIELD} != _STORED or payload["storage"] != _STORAGE:
            raise AuditIntegrityError("PAPER_TRANSITION_STORAGE_REFUSED")
        digest = payload["transition_sha256"]
        whole, change = payload["checkpoint"], payload["delta"]
        if type(digest) is not str or payload["base_sha256"] != base_sha256:
            raise AuditIntegrityError("PAPER_TRANSITION_BASE_CHANGED")
        if isinstance(whole, dict) and change is None:
            obj, size = whole, None
        elif whole is None and base is not None:
            obj, size = paper_delta.apply(base, change), len(canonical_json(change))
        else:
            raise AuditIntegrityError("PAPER_TRANSITION_STORAGE_REFUSED")
        raw = canonical_json(obj).encode("ascii")
        if sha256(raw).hexdigest() != digest:
            raise AuditIntegrityError("PAPER_TRANSITION_DIGEST_CHANGED")
        return _Stored(
            obj, raw, digest, checkpoint=size is None, size=len(raw) if size is None else size
        )

    def _transition_event(self, event: OutboxEvent) -> None:
        payload = event.payload
        marker = payload.get(PAPER_MONEY_CODEC_FIELD)
        if PAPER_MONEY_CODEC_FIELD in payload and (
            type(marker) is not str or marker != _MONEY_CODEC.value
        ):
            raise AuditIntegrityError("PAPER_MONEY_CODEC_VERSION_REFUSED")
        key, revision = payload.get("scope"), payload.get("revision")
        chain = self._chains.get(key) if type(key) is str else None
        if type(key) is not str or type(revision) is not int:
            raise AuditIntegrityError("PAPER_JOURNAL_LINEAGE_CHANGED")
        if revision != (1 if chain is None else len(chain.revisions) + 1):
            raise AuditIntegrityError("PAPER_JOURNAL_LINEAGE_CHANGED")
        known = self._known.pop(event.event_id, None)
        if (
            known is not None
            and known.saved is not None
            and known.stored is not None
            and known.text == canonical_json(payload)
            and (known.saved.sequence, known.saved.audit_sequence, known.saved.revision)
            == (event.sequence, event.audit_sequence, revision)
        ):
            # This exact payload: _storage proved it re-derives these bytes from the replay.
            stored, saved = known.stored, known.saved
        else:
            stored = self._stored(
                payload,
                None if chain is None else chain.obj,
                None if chain is None else chain.revisions[-1].sha256,
            )
            saved = PaperSaved(
                transition=decode_transition(stored.raw),
                revision=revision,
                sequence=event.sequence,
                audit_sequence=event.audit_sequence,
                event_id=event.event_id,
            )
        transition = saved.transition
        if transition.expected_revision != revision - 1 or _scope(transition.scope) != key:
            raise AuditIntegrityError("PAPER_JOURNAL_LINEAGE_CHANGED")
        if chain is None:
            chain = _Chain(scope=transition.scope, genesis=saved, latest=saved, obj=stored.obj)
            self._chains[key] = chain
        elif transition.operation_id in chain.operations:
            raise AuditIntegrityError("PAPER_OPERATION_ID_REPEATED")
        chain.operations[transition.operation_id] = len(chain.revisions)
        chain.revisions.append(
            _Revision(
                transition.operation_id,
                event.sequence,
                event.audit_sequence,
                event.event_id,
                stored.sha256,
                stored.checkpoint,
            )
        )
        chain.sequences.append(event.sequence)
        chain.latest, chain.obj = saved, stored.obj
        if stored.checkpoint:
            chain.checkpoint_size, chain.delta_bytes = stored.size, 0
        else:
            chain.delta_bytes += stored.size
        self._replay_mirrors(chain, transition)
        if self.financial is not None and key in self._financial_keys:
            if saved.audit_sequence in self._unpublished:
                raise AuditIntegrityError("PAPER_FINANCIAL_NATIVE_AUDIT_ID_REPEATED")
            self._unpublished[saved.audit_sequence] = saved

    def _financial_event(self, writer: WriterConnection, event: OutboxEvent) -> None:
        if self.financial is None:
            raise RepositoryError("PAPER_FINANCIAL_NOT_BOUND")
        payload = event.payload
        identity = payload.get("transition_audit_sequence")
        saved = self._unpublished.pop(identity, None) if type(identity) is int else None
        if saved is None:
            raise AuditIntegrityError("PAPER_FINANCIAL_NATIVE_TRANSITION_MISSING")
        known = self._known.pop(event.event_id, None)
        if known is not None and known.cut is not None and known.text == canonical_json(payload):
            self._financial_cut = known.cut
            self._financial_cut_sha256 = cast("str", payload["cut_sha256"])
            self._financial_saved = saved
            return
        self._financial_cut = self.financial.verify(
            writer, payload, saved, self._financial_cut, event.audit_sequence
        )
        # The original financial verifier established these canonical bytes and digest.
        # Reuse that verified pair DATA until the next actual financial event or reset.
        self._financial_cut_sha256 = cast("str", payload["cut_sha256"])
        self._financial_saved = saved

    def _replay_mirrors(self, chain: _Chain, transition: PaperTransition) -> None:
        """Native row revisions, advanced only for the facts this transition changed."""
        for facts in transition.orders:
            client_id = _client_id(facts)
            if client_id is not None and chain.order_facts.get(client_id) == facts:
                continue
            candidate = _order(facts, 1)
            prior = chain.orders.get(candidate.client_id)
            if prior is not None:
                self._lineage(prior, candidate)
                candidate = _order(facts, prior.revision)
                if candidate != prior:
                    candidate = _order(facts, prior.revision + 1)
            chain.orders[candidate.client_id] = candidate
            chain.order_facts[candidate.client_id] = facts
            chain.changed_orders.add(candidate.client_id)
        present: set[str] = set()
        for fill_facts in transition.fills:
            trade_id = fill_facts.fill.trade_id
            present.add(trade_id)
            if chain.fill_facts.get(trade_id) == fill_facts:
                continue
            chain.fills[trade_id] = _fill(fill_facts)
            chain.fill_facts[trade_id] = fill_facts
            chain.changed_fills.add(trade_id)
        if len(present) != len(chain.fills):
            for trade_id in set(chain.fills) - present:
                del chain.fills[trade_id]
                del chain.fill_facts[trade_id]
            chain.fills_removed = True

    def _verify_mirrors(self, writer: WriterConnection, chain: _Chain) -> None:
        """Verify every actual generic audited materialization against the replay."""
        scope = chain.scope
        actual_order_ids = {
            row[0]
            for row in writer.query(
                "SELECT client_id FROM paper_order WHERE book=? AND venue_id=? AND venue=?",
                (RiskBook.PAPER.value, scope.venue_id.value, scope.segment.value),
            )
        }
        if actual_order_ids != set(chain.orders):
            raise AuditIntegrityError("PAPER_ORDER_MIRROR_SET_CHANGED")
        for client_id in chain.orders:
            self._verify_order(writer, chain, client_id)
        actual_fill_ids = {
            row[0]
            for row in writer.query(
                "SELECT trade_id FROM paper_fill WHERE book=? AND venue_id=? AND venue=?",
                (RiskBook.PAPER.value, scope.venue_id.value, scope.segment.value),
            )
        }
        if actual_fill_ids != set(chain.fills):
            raise AuditIntegrityError("PAPER_FILL_MIRROR_SET_CHANGED")
        for trade_id in chain.fills:
            self._verify_fill(writer, chain, trade_id)

    def _verify_changed(self, writer: WriterConnection, chain: _Chain) -> None:
        """Rows the transitions appended since the last verification changed."""
        if chain.fills_removed:
            self._verify_mirrors(writer, chain)
            return
        for client_id in sorted(chain.changed_orders):
            self._verify_order(writer, chain, client_id)
        for trade_id in sorted(chain.changed_fills):
            self._verify_fill(writer, chain, trade_id)

    def _verify_order(self, writer: WriterConnection, chain: _Chain, client_id: str) -> None:
        actual = load_row(
            writer, PaperOrderRow, (client_id,), self.owner.clock, money_codec=_MONEY_CODEC
        )
        if actual != chain.orders[client_id]:
            raise AuditIntegrityError("PAPER_ORDER_MIRROR_CHANGED")

    def _verify_fill(self, writer: WriterConnection, chain: _Chain, trade_id: str) -> None:
        expected = chain.fills[trade_id]
        actual = load_row(
            writer, PaperFillRow, _fill_key(expected), self.owner.clock, money_codec=_MONEY_CODEC
        )
        if actual != expected:
            raise AuditIntegrityError("PAPER_FILL_MIRROR_CHANGED")

    def _rebuild(
        self, writer: WriterConnection, chain: _Chain, start: int, stop: int
    ) -> list[PaperSaved]:
        """Revisions [start, stop) from the nearest checkpoint, each digest re-proven."""
        writer.check_read_budget()
        if start == len(chain.revisions) - 1:
            return [chain.latest]
        first = start
        while not chain.revisions[first].checkpoint:
            writer.check_read_budget()
            first -= 1
        audit = AuditLog(writer, self.owner.clock)
        obj: JsonObject | None = None
        result: list[PaperSaved] = []
        for index in range(first, stop):
            writer.check_read_budget()
            revision = chain.revisions[index]
            if index == len(chain.revisions) - 1 and index >= start:
                result.append(chain.latest)
                break
            base_sha256 = None if index == 0 else chain.revisions[index - 1].sha256
            stored = self._stored(audit.payload(revision.audit_sequence), obj, base_sha256)
            if stored.sha256 != revision.sha256:
                raise AuditIntegrityError("PAPER_TRANSITION_DIGEST_CHANGED")
            obj = stored.obj
            if index >= start:
                result.append(
                    PaperSaved(
                        # Re-read and prove every audit row/digest above. Only the
                        # target bytes are reused as DATA inside an incremental job;
                        # full replay adds no retained historical targets here.
                        transition=(
                            decode_transition(stored.raw)
                            if self._trust is None and self._protection_replay_trust is None
                            else once_by_bytes(
                                "paper.historical_transition",
                                stored.raw,
                                partial(decode_transition, stored.raw),
                            )
                        ),
                        revision=index + 1,
                        sequence=revision.sequence,
                        audit_sequence=revision.audit_sequence,
                        event_id=revision.event_id,
                    )
                )
        return result

    def _saved_at(self, writer: WriterConnection, chain: _Chain, index: int) -> PaperSaved:
        if index == len(chain.revisions) - 1:
            return chain.latest
        if index == 0:
            return chain.genesis
        return self._rebuild(writer, chain, index, index + 1)[0]

    # -- reads -----------------------------------------------------------------------

    def initialize_native_risk(self) -> NativePaperSourceV2:  # noqa: C901, PLR0915 -- One original GENESIS-only source/FULL/replay sequence.
        """Establish only native UNRESTORED bookkeeping from actual empty GR1 history.

        Existing roots are verified/reused. Legacy work is never reconstructed,
        upgraded or replaced, and neither a native risk approval nor S9 is issued.
        """
        try:
            get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RepositoryError("PAPER_NATIVE_GENESIS_WORKER_REQUIRED")
        owner, financial = self.owner, self.financial
        clock = owner.clock
        if (
            type(self) is not PaperRepository
            or type(financial) is not PaperFinancialRepository
            or financial.owner is not owner
        ):
            raise RepositoryError("PAPER_NATIVE_ORIGINAL_FINANCIAL_OWNER_REQUIRED")
        if self._risk is None:
            self.bind_native_risk(PaperRiskRepository(self.owner))

        def initialize(writer: WriterConnection) -> NativePaperSourceV2:
            if (
                self.owner is not owner
                or self.financial is not financial
                or owner.clock is not clock
            ):
                raise RepositoryConflictError("PAPER_NATIVE_GENESIS_OWNER_CHANGED")
            if writer.transaction_active:
                raise RepositoryError("PAPER_NATIVE_COMMITTED_SNAPSHOT_REQUIRED")
            before = self._fingerprint(writer)
            self._sync(writer, self._financial_scopes)
            journal, cut = self._risk, self._financial_cut
            if journal is None or cut is None:
                raise RepositoryError("PAPER_NATIVE_ORIGINAL_FINANCIAL_GENESIS_REQUIRED")
            if self._risk_publication is not None:
                raw, _digest = journal.restore_snapshot(writer)
                installed = decode_paper_root(raw).financial.books[0]
                expected_scopes = {RiskScope.of_venue(row.venue) for row in financial.policy.pools}
                expected_scopes.add(RiskScope.aggregate())
                if {state.scope for state in installed.states} != expected_scopes:
                    raise RepositoryConflictError(
                        "PAPER_NATIVE_EXISTING_SCOPE_CONFIGURATION_CHANGED"
                    )
                current = journal.capture_source(writer, cut)
                if self._fingerprint(writer) != before:
                    self._trust = None
                    raise RepositoryConflictError("PAPER_NATIVE_GENESIS_SOURCE_CHANGED")
                return current
            if set(self._chains) != self._financial_keys or any(
                chain.latest.revision != 1
                or chain.latest.transition.operation != "GENESIS"
                or chain.orders
                or chain.fills
                for chain in self._chains.values()
            ):
                raise RepositoryError("PAPER_NATIVE_GENESIS_REQUIRES_ORIGINAL_EMPTY_HISTORY")
            rows = writer.query(
                "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq DESC LIMIT 1",
                (FINANCIAL_EVENT_KIND,),
            )
            if len(rows) != 1 or type(rows[0][0]) is not str:
                raise AuditIntegrityError("PAPER_NATIVE_ORIGINAL_ECONOMIC_EVENT_REQUIRED")
            economic = journal._event(writer, rows[0][0])
            policy_json = economic.payload.get("policy_json")
            if type(policy_json) is not str:
                raise AuditIntegrityError("PAPER_NATIVE_ORIGINAL_POLICY_REQUIRED")
            financial_json = encode_financial(cut)
            source = NativePaperSource(
                version=1, cut_json=financial_json.decode("ascii"), policy_json=policy_json
            )
            root = encode_native_paper_genesis(source)
            value = PaperRiskEvent(
                format="trader.paper-risk-publication.v2",
                operation="GENESIS",
                parent_publication_id=None,
                policy_sha256=cut.policy_sha256,
                economic_event_id=economic.event_id,
                economic_audit_sequence=economic.audit_sequence,
                economic_cut_sha256=sha256(financial_json).hexdigest(),
                risk_codec="ROOT",
                risk_json=root.decode("ascii"),
                risk_payload_sha256=sha256(root).hexdigest(),
                risk_audit_sequences=(),
                dispatch_previous_sha256=None,
                dispatch_json=None,
                effects={},
                order_previous_sha256=None,
                order_json=None,
                order_evidence_json=None,
                plan_origin_json=None,
            )
            with writer.transaction():
                if (
                    self._fingerprint(writer) != before
                    or self.owner is not owner
                    or self.financial is not financial
                    or owner.clock is not clock
                ):
                    raise RepositoryConflictError("PAPER_NATIVE_GENESIS_SOURCE_CHANGED")
                journal.publish_pending(writer, value, cut)
            self._trust = None
            self._sync(writer, self._financial_scopes)
            return journal.capture_source(writer, cut)

        return owner.call(_in_job_scope(initialize))

    def restore_native_risk(self) -> NativePaperRestoreData:
        """One off-loop actual paper.db capture, never a full ROOT per event."""
        try:
            get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RepositoryError("PAPER_NATIVE_RESTORE_WORKER_REQUIRED")

        def restore(writer: WriterConnection) -> NativePaperRestoreData:
            if writer.transaction_active:
                raise RepositoryError("PAPER_NATIVE_COMMITTED_SNAPSHOT_REQUIRED")
            before = self._fingerprint(writer)
            self._sync(writer, self._financial_scopes)
            if self._risk is None or self._financial_cut is None:
                raise RepositoryError("PAPER_NATIVE_RISK_OWNER_NOT_BOUND")
            risk, digest = self._risk.restore_snapshot(writer)
            source = self._risk.capture_source(writer, self._financial_cut)
            if self._fingerprint(writer) != before:
                self._trust = None
                raise AuditIntegrityError("PAPER_NATIVE_RESTORE_CAPTURE_CHANGED")
            machine = self._capture_machine_pending(writer, digest)
            return NativePaperRestoreData(risk, source, digest, machine)

        return self.owner.call(_in_job_scope(restore))

    def native_risk_source(self) -> NativePaperSourceV2:
        """Capture only actual audited economic/risk roots in the same Writer view."""
        try:
            get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RepositoryError("PAPER_NATIVE_SOURCE_WORKER_REQUIRED")

        def read(writer: WriterConnection) -> NativePaperSourceV2:
            if writer.transaction_active:
                raise RepositoryError("PAPER_NATIVE_COMMITTED_SNAPSHOT_REQUIRED")
            before = self._fingerprint(writer)
            self._sync(writer, self._financial_scopes)
            if self._risk is None or self._financial_cut is None:
                raise RepositoryError("PAPER_NATIVE_RISK_OWNER_NOT_BOUND")
            source = self._risk.capture_source(writer, self._financial_cut)
            if self._fingerprint(writer) != before:
                self._trust = None
                raise AuditIntegrityError("PAPER_NATIVE_SOURCE_CAPTURE_CHANGED")
            return source

        return self.owner.call(read)

    @staticmethod
    def _account_count(writer: WriterConnection, sql: str, values: tuple[SqlValue, ...]) -> int:
        writer.check_read_budget()
        rows = writer.query(sql, values)
        if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not int or rows[0][0] < 0:
            raise AuditIntegrityError("PAPER_ACCOUNT_SOURCE_LENGTH_CHANGED")
        return rows[0][0]

    def _account_prefix_bytes(
        self, writer: WriterConnection, scopes: tuple[VenueScope, ...], *, trusted: bool, max_source_bytes: int
    ) -> tuple[int, int]:
        """Admit original verifier/outbox ranges and affected mirror source rows.

        Existing verified prefixes stay reusable. A cold original replay still
        requires its full audit/outbox prefix; this is never an O(page) claim.
        Mirror sums are the original changed scopes' full-verification upper
        bound, not physical database/WAL/slack bytes or an unrelated-table census.
        """
        audit_start = AuditLog(writer, self.owner.clock).verification_start().sequence if trusted else 0
        after = self._after if trusted else 0
        total = self._account_count(
            writer,
            "SELECT COALESCE(SUM(length(CAST(payload_json AS BLOB))),0) FROM audit_log WHERE seq>?",
            (audit_start,),
        )
        total += self._account_count(
            writer,
            "SELECT COALESCE(SUM(length(CAST(payload_json AS BLOB))),0) FROM event_outbox WHERE seq>?",
            (after,),
        )
        if total > max_source_bytes:
            raise PaperAccountReadLimitError("PAPER_ACCOUNT_SOURCE_BYTES_EXCEEDED")
        for scope in scopes:
            writer.check_read_budget()
            chain = self._chains.get(_scope(scope))
            changed = not trusted or chain is None or not chain.mirrored
            if not changed:
                changed = bool(
                    writer.query(
                        "SELECT 1 FROM event_outbox WHERE seq>? AND kind=? AND "
                        "json_extract(payload_json,'$.scope')=? LIMIT 1",
                        (after, _KIND, _scope(scope)),
                    )
                )
            if changed:
                total += self._account_mirror_bytes(writer, scope)
                if total > max_source_bytes:
                    raise PaperAccountReadLimitError("PAPER_ACCOUNT_SOURCE_BYTES_EXCEEDED")
        return total, audit_start

    def _account_mirror_bytes(self, writer: WriterConnection, scope: VenueScope) -> int:
        total = 0
        for table, model in (("paper_order", PaperOrderRow), ("paper_fill", PaperFillRow)):
            writer.check_read_budget()
            columns = tuple(field.alias or name for name, field in model.model_fields.items())
            lengths = "+".join(
                'COALESCE(length(CAST("' + name + '" AS BLOB)),0)' for name in columns
            )
            where = "book=? AND venue_id=? AND venue=?"
            values = (RiskBook.PAPER.value, scope.venue_id.value, scope.segment.value)
            # Fixed original model columns/table constants, never caller SQL identifiers.
            total += self._account_count(
                writer,
                'SELECT COALESCE(SUM(' + lengths + '),0) FROM "' + table + '" WHERE ' + where,
                values,
            )
            total += self._account_count(
                writer,
                "SELECT COALESCE(SUM(length(CAST(payload_json AS BLOB))),0) FROM audit_log "
                'WHERE seq IN (SELECT audit_seq FROM "' + table + '" WHERE ' + where + ')',
                values,
            )
        return total

    @staticmethod
    def _account_ref(
        writer: WriterConnection, event_id: str, *, saved: PaperSaved | None = None,
        transition_sha256: str | None = None,
    ) -> PaperAccountSourceRef:
        writer.check_read_budget()
        rows = writer.query(
            "SELECT o.seq,o.event_id,o.kind,o.audit_seq,a.row_hash,o.payload_hash "
            "FROM event_outbox o JOIN audit_log a ON a.seq=o.audit_seq WHERE o.event_id=?",
            (event_id,),
        )
        if len(rows) != 1:
            raise AuditIntegrityError("PAPER_ACCOUNT_ORIGINAL_SOURCE_MISSING")
        sequence, identity, kind, audit_sequence, audit_hash, payload_hash = rows[0]
        if (
            type(sequence) is not int or type(audit_sequence) is not int
            or any(type(value) is not str for value in (identity, kind, audit_hash, payload_hash))
        ):
            raise AuditIntegrityError("PAPER_ACCOUNT_ORIGINAL_SOURCE_CHANGED")
        if saved is not None and (
            sequence, audit_sequence, identity
        ) != (saved.sequence, saved.audit_sequence, saved.event_id):
            raise AuditIntegrityError("PAPER_ACCOUNT_SAVED_SOURCE_CHANGED")
        return PaperAccountSourceRef(
            sequence, cast("str", identity), cast("str", kind), audit_sequence,
            cast("str", audit_hash), cast("str", payload_hash),
            None if saved is None else saved.revision, transition_sha256,
        )

    def _account_cut(
        self, writer: WriterConnection, scope: VenueScope, chain: _Chain | None
    ) -> PaperAccountReadCut:
        head = AuditLog(writer, self.owner.clock).head()
        source_sequence = self._account_count(
            writer,
            "SELECT COALESCE(MAX(seq),0) FROM event_outbox WHERE kind IN (?,?,?)",
            (_KIND, FINANCIAL_EVENT_KIND, PAPER_UNREPLAYED_GAP_KIND),
        )
        financial_source = None
        if self._financial_cut is not None:
            rows = writer.query(
                "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq DESC LIMIT 1",
                (FINANCIAL_EVENT_KIND,),
            )
            if len(rows) != 1 or type(rows[0][0]) is not str:
                raise AuditIntegrityError("PAPER_ACCOUNT_FINANCIAL_SOURCE_MISSING")
            financial_source = self._account_ref(writer, rows[0][0])
        scope_head = None if chain is None else self._account_ref(
            writer, chain.latest.event_id, saved=chain.latest,
            transition_sha256=chain.revisions[-1].sha256,
        )
        financial = self._financial_cut
        return PaperAccountReadCut(
            scope.venue_id.value, scope.segment.value, source_sequence,
            None if financial is None else financial.revision,
            self._financial_cut_sha256,
            None if financial is None else financial.inputs.utc_ns,
            scope_head, financial_source, self._result_coverage_complete,
            head.database_name, head.sequence, head.row_hash,
        )

    def _account_history_bytes(
        self, writer: WriterConnection, chain: _Chain, start: int, stop: int
    ) -> int:
        if start >= stop or start == len(chain.revisions) - 1:
            return 0
        first = start
        while not chain.revisions[first].checkpoint:
            writer.check_read_budget()
            first -= 1
        total = 0
        for index in range(first, stop):
            writer.check_read_budget()
            if index == len(chain.revisions) - 1 and index >= start:
                break  # The original rebuilder reuses chain.latest without another raw read.
            total += self._account_count(
                writer, "SELECT length(CAST(payload_json AS BLOB)) FROM audit_log WHERE seq=?",
                (chain.revisions[index].audit_sequence,),
            )
        return total

    async def account_page(
        self, scope: VenueScope, *, after_sequence: int = 0, limit: int,
        cut: PaperAccountReadCut | None = None, max_source_bytes: int,
        max_frame_bytes: int, deadline_ns: int,
    ) -> PaperAccountPage:
        """One unchanged-H, same-owner read of original financial/result facts.

        This never constructs a Venue/Repository, writes GENESIS, consumes the
        execution delivery cursor, or publishes a financial/Risk effect.
        """
        if not isinstance(scope, VenueScope) or scope.book is not RiskBook.PAPER:
            raise ValueError("PAPER_ACCOUNT_NATIVE_SCOPE_REQUIRED")
        if (
            type(after_sequence) is not int or after_sequence < 0
            or type(limit) is not int or not 1 <= limit <= _BATCH
            or type(max_source_bytes) is not int or max_source_bytes <= 0
            or type(max_frame_bytes) is not int or max_frame_bytes <= 0
            or type(deadline_ns) is not int or deadline_ns < 0
            or (cut is not None and not isinstance(cut, PaperAccountReadCut))
            or (after_sequence > 0 and cut is None)
        ):
            raise ValueError("PAPER_ACCOUNT_ORIGINAL_READ_BOUNDS_REQUIRED")
        owner, clock = self.owner, self.owner.clock

        def deadline() -> None:
            if self.owner is not owner or owner.clock is not clock:
                raise RepositoryError("PAPER_ACCOUNT_ORIGINAL_OWNER_CHANGED")
            if clock.monotonic_ns() >= deadline_ns:
                raise TimeoutError("PAPER_ACCOUNT_ORIGINAL_READ_DEADLINE_EXPIRED")

        def read(writer: WriterConnection) -> PaperAccountPage:
            deadline()
            if not owner.audit_connection_is_owned(writer):
                raise RepositoryError("PAPER_ACCOUNT_ORIGINAL_WRITER_REQUIRED")
            context = writer.narrow_read_budget(deadline) if writer._active_read_budget() is not None else writer.read_budget(deadline)
            with context:
                self._home(writer)
                scopes = self._financial_scopes or (scope,)
                trusted = self._trusted(writer, self._fingerprint(writer))
                source_bytes, _audit_start = self._account_prefix_bytes(
                    writer, scopes, trusted=trusted, max_source_bytes=max_source_bytes,
                )
                if source_bytes > max_source_bytes:
                    raise PaperAccountReadLimitError("PAPER_ACCOUNT_SOURCE_BYTES_EXCEEDED")
                self._sync(writer, scopes)
                writer.check_read_budget()
                chain = self._chains.get(_scope(scope))
                if chain is None and _scope(scope) not in self._financial_keys:
                    raise PaperAccountUnknownScopeError("PAPER_ACCOUNT_SCOPE_NOT_FOUND")
                current_cut = self._account_cut(writer, scope, chain)
                if cut is not None and cut.source_identity() != current_cut.source_identity():
                    raise PaperAccountCursorChangedError("PAPER_ACCOUNT_CUT_CHANGED")
                if after_sequence > (0 if chain is None else chain.latest.sequence):
                    raise PaperAccountCursorChangedError("PAPER_ACCOUNT_CURSOR_OUTSIDE_CUT")
                batches: tuple[PaperResultBatch, ...] = ()
                references: tuple[PaperAccountSourceRef, ...] = ()
                has_more = False
                latest = None if chain is None else chain.latest
                if chain is not None:
                    start = bisect_right(chain.sequences, after_sequence)
                    stop = min(start + limit, len(chain.revisions))
                    source_bytes += self._account_history_bytes(writer, chain, start, stop)
                    if source_bytes > max_source_bytes:
                        raise PaperAccountReadLimitError("PAPER_ACCOUNT_SOURCE_BYTES_EXCEEDED")
                    saved_rows = () if start >= stop else tuple(self._rebuild(writer, chain, start, stop))
                    result_rows: list[PaperResultBatch] = []
                    refs: list[PaperAccountSourceRef] = []
                    gaps = tuple(self._result_gaps)
                    for saved in saved_rows:
                        writer.check_read_budget()
                        result_rows.append(result_batch(
                            saved, from_utc_ns=chain.genesis.transition.utc_ns,
                            gaps=gaps, coverage_complete=self._result_coverage_complete,
                        ))
                        refs.append(self._account_ref(
                            writer, saved.event_id, saved=saved,
                            transition_sha256=chain.revisions[saved.revision - 1].sha256,
                        ))
                    batches, references = tuple(result_rows), tuple(refs)
                    has_more = stop < len(chain.revisions)
                frame = account_frame(
                    self._financial_cut, latest, batches, references, current_cut,
                    after_sequence=after_sequence, has_more=has_more,
                    source_bytes=source_bytes, check=writer.check_read_budget,
                )
                encoded = encode_account_frame(
                    frame, max_frame_bytes=max_frame_bytes, check=writer.check_read_budget,
                )
                writer.check_read_budget()
                return PaperAccountPage(
                    self._financial_cut, batches, AuditLog(writer, clock).head(), frame, encoded,
                )

        deadline()  # No new job is admitted after the caller's unchanged H.
        task = asyncio.create_task(owner.run(_in_job_scope(read)), name="paper-account-read")
        result = await self._settle_account_read(task)
        deadline()
        return result

    @staticmethod
    async def _settle_account_read(task: asyncio.Task[PaperAccountPage]) -> PaperAccountPage:
        cancelled: asyncio.CancelledError | None = None
        while True:
            try:
                result = await asyncio.shield(task)
            except asyncio.CancelledError as error:
                if task.cancelled():
                    raise
                if cancelled is None:
                    cancelled = error
            except BaseException as error:
                if cancelled is not None:
                    raise BaseExceptionGroup(
                        "PAPER account read cancellation and original Store failure",
                        [cancelled, error],
                    ) from None
                raise
            else:
                if cancelled is not None:
                    raise cancelled
                return result

    def financial_cut(self) -> PaperFinancialCut | None:
        if self.financial is None:
            raise RepositoryError("PAPER_FINANCIAL_NOT_BOUND")

        def read(writer: WriterConnection) -> PaperFinancialCut | None:
            self._sync(writer, self._financial_scopes)
            return self._financial_cut

        return self.owner.call(read)

    def latest(self, scope: VenueScope) -> PaperSaved | None:
        def read(writer: WriterConnection) -> PaperSaved | None:
            self._sync(writer, self._scopes(scope))
            chain = self._chains.get(_scope(scope))
            return None if chain is None else chain.latest

        return self.owner.call(read)

    def operation(self, scope: VenueScope, operation_id: str) -> PaperSaved | None:
        def read(writer: WriterConnection) -> PaperSaved | None:
            self._sync(writer, self._scopes(scope))
            chain = self._chains.get(_scope(scope))
            if chain is None or type(operation_id) is not str:
                return None
            index = chain.operations.get(operation_id)
            return None if index is None else self._saved_at(writer, chain, index)

        return self.owner.call(read)

    async def operation_with_deadline(
        self, scope: VenueScope, operation_id: str, *, deadline_ns: int
    ) -> PaperSaved | None:
        """Read the checked original receipt on this owner within the caller's H.

        The old synchronous operation executes inline on its actual Writer,
        under this read lease. No event-loop call(), new thread, write, Store,
        clock or replacement deadline is introduced. Cancellation settles this
        same original submitted read before it is propagated.
        """
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise RepositoryError("PAPER_OPERATION_ORIGINAL_READ_DEADLINE_REQUIRED")
        owner, clock = self.owner, self.owner.clock

        def deadline() -> None:
            if self.owner is not owner or owner.clock is not clock:
                raise RepositoryError("PAPER_OPERATION_ORIGINAL_OWNER_CHANGED")
            if clock.monotonic_ns() >= deadline_ns:
                raise TimeoutError("PAPER_OPERATION_ORIGINAL_READ_DEADLINE_EXPIRED")

        def read(writer: WriterConnection) -> PaperSaved | None:
            def check() -> None:
                deadline()
                if not owner.audit_connection_is_owned(writer):
                    raise RepositoryError("PAPER_OPERATION_ORIGINAL_WRITER_REQUIRED")

            check()
            active = writer._active_read_budget() is not None
            with writer.narrow_read_budget(check) if active else writer.read_budget(check):
                writer.check_read_budget()
                # WriterThread.call is inline on this SAME actual owner thread.
                # This keeps the existing operation body/call shape unchanged.
                result = self.operation(scope, operation_id)
                writer.check_read_budget()
                return result

        deadline()
        task = asyncio.create_task(owner.run(_in_job_scope(read)), name="paper-operation-read")
        result = await self._settle_operation_read(task)
        deadline()
        return result

    @staticmethod
    async def _settle_operation_read(
        task: asyncio.Task[PaperSaved | None],
    ) -> PaperSaved | None:
        """Settle the same original read before propagating any caller withdrawal."""
        cancelled: asyncio.CancelledError | None = None
        while True:
            try:
                result = await asyncio.shield(task)
            except asyncio.CancelledError as error:
                if task.cancelled():
                    raise
                if cancelled is None:
                    cancelled = error
            except BaseException as error:
                if cancelled is not None:
                    raise BaseExceptionGroup(
                        "PAPER receipt read cancellation and original Store failure",
                        [cancelled, error],
                    ) from None
                raise
            else:
                if cancelled is not None:
                    raise cancelled
                return result

    def batches(self, scope: VenueScope, *, after: int, limit: int) -> tuple[PaperSaved, ...]:
        if (
            type(after) is not int
            or after < 0
            or type(limit) is not int
            or not 1 <= limit <= _BATCH
        ):
            raise RepositoryError("PAPER_BATCH_BOUNDS_REFUSED")

        def read(writer: WriterConnection) -> tuple[PaperSaved, ...]:
            self._sync(writer, self._scopes(scope))
            chain = self._chains.get(_scope(scope))
            if chain is None:
                return ()
            start = bisect_right(chain.sequences, after)
            stop = min(start + limit, len(chain.revisions))
            if start >= stop:
                return ()
            return tuple(self._rebuild(writer, chain, start, stop))

        return self.owner.call(read)

    def _result_gap_event(self, writer: WriterConnection, event: OutboxEvent) -> None:
        gap = PaperUnreplayedGap.model_validate_json(canonical_bytes(event.payload), strict=True)
        chain = self._chains.get(_scope(gap.scope))
        if chain is None or gap.saved_revision > len(chain.revisions):
            raise AuditIntegrityError("PAPER_RESULT_GAP_ORIGINAL_CUT_MISSING")
        saved = self._saved_at(writer, chain, gap.saved_revision - 1)
        if (
            saved.event_id != gap.saved_event_id
            or saved.sequence != gap.saved_sequence
            or saved.sequence >= event.sequence
            or gap not in restart_gaps(saved, gap.restart_utc_ns)
        ):
            raise AuditIntegrityError("PAPER_RESULT_GAP_ORIGINAL_CUT_CHANGED")
        if gap in self._result_gaps:
            raise AuditIntegrityError("PAPER_RESULT_GAP_DUPLICATE")
        self._result_gaps.append(gap)

    def result_baseline(self) -> tuple[PaperSaved, ...]:
        """Capture original startup cuts before any resumed consumer runs."""

        def read(writer: WriterConnection) -> tuple[PaperSaved, ...]:
            self._sync(writer, self._financial_scopes)
            if self._result_baseline is None:
                self._result_baseline = tuple(chain.latest for chain in self._chains.values())
            return self._result_baseline

        return self.owner.call(read)

    def record_restart_results(self, restart_utc_ns: int, *, deadline_ns: int) -> None:
        """One same-Writer FULL annotates actual unprocessed exposure, never money."""

        def write(writer: WriterConnection) -> None:
            def check() -> None:
                if self.owner.clock.monotonic_ns() >= deadline_ns:
                    raise TimeoutError("PAPER_RESULT_GAP_WRITE_DEADLINE")

            check()
            self._sync(writer, self._financial_scopes)
            baseline = self._result_baseline
            if baseline is None:
                raise RepositoryError("PAPER_RESULT_ORIGINAL_STARTUP_CENSUS_REQUIRED")
            # A current flat census cannot certify an unproved cumulative
            # history. Only GENESIS captured before the first consumer covers
            # that history from its beginning; legacy prefixes stay UNKNOWN.
            coverage_complete = bool(baseline)
            proposed: list[PaperUnreplayedGap] = []
            for saved in baseline:
                chain = self._chains.get(_scope(saved.transition.scope))
                if chain is None or saved.revision > len(chain.revisions):
                    raise RepositoryConflictError("PAPER_RESULT_GAP_ORIGINAL_CUT_MISSING")
                actual = self._saved_at(writer, chain, saved.revision - 1)
                if encode_transition(actual.transition) != encode_transition(saved.transition) or (
                    actual.sequence,
                    actual.event_id,
                ) != (saved.sequence, saved.event_id):
                    raise RepositoryConflictError("PAPER_RESULT_GAP_ORIGINAL_CUT_CHANGED")
                coverage_complete = coverage_complete and (
                    actual.revision == 1
                    and actual.transition.operation == "GENESIS"
                    and actual.transition.state.wire_counter == 0
                )
                proposed.extend(
                    gap
                    for gap in restart_gaps(actual, restart_utc_ns)
                    if gap not in self._result_gaps
                )
            if proposed:
                with writer.transaction():
                    check()
                    for gap in proposed:
                        check()
                        payload = gap.model_dump(mode="json")
                        head = AuditLog(writer, self.owner.clock).append_pending(
                            PAPER_UNREPLAYED_GAP_KIND, payload, self.context
                        )
                        outbox_pending(
                            writer,
                            self.owner.clock,
                            self.context,
                            PAPER_UNREPLAYED_GAP_KIND,
                            payload,
                            head.sequence,
                        )
                    check()
                # Verify the new full audit/outbox prefix; do not borrow a stale
                # financial Root/fingerprint or pretend this was a money FULL.
                self._sync(writer, self._financial_scopes)
            check()
            self._result_coverage_complete = coverage_complete

        # Reuse exact-byte/anchor replay checks only inside this synchronous
        # Writer job; the metadata FULL and its following audit sync stay real.
        self.owner.call(_in_job_scope(write))

    def result_batches(
        self, scope: VenueScope, *, after: int, limit: int, deadline_ns: int | None = None
    ) -> tuple[PaperResultBatch, ...]:
        """Original result/gap export, optionally bounded by the unchanged read horizon."""
        if (
            type(after) is not int
            or after < 0
            or type(limit) is not int
            or not 1 <= limit <= _BATCH
        ):
            raise RepositoryError("PAPER_BATCH_BOUNDS_REFUSED")
        if deadline_ns is not None and (type(deadline_ns) is not int or deadline_ns < 0):
            raise RepositoryError("PAPER_RESULT_ORIGINAL_READ_DEADLINE_REQUIRED")
        owner, clock = self.owner, self.owner.clock

        def read(writer: WriterConnection) -> tuple[PaperResultBatch, ...]:
            def check() -> None:
                if (
                    self.owner is not owner
                    or owner.clock is not clock
                    or not owner.audit_connection_is_owned(writer)
                ):
                    raise RepositoryError("PAPER_RESULT_ORIGINAL_WRITER_REQUIRED")
                if deadline_ns is not None and clock.monotonic_ns() >= deadline_ns:
                    raise TimeoutError("PAPER_RESULT_ORIGINAL_READ_DEADLINE_EXPIRED")

            with nullcontext() if deadline_ns is None else writer.read_budget(check):
                writer.check_read_budget()
                self._sync(writer, self._scopes(scope))
                writer.check_read_budget()
                chain = self._chains.get(_scope(scope))
                if chain is None:
                    return ()
                start = bisect_right(chain.sequences, after)
                stop = min(start + limit, len(chain.revisions))
                if start >= stop:
                    return ()
                gaps = []
                for gap in self._result_gaps:
                    writer.check_read_budget()
                    gaps.append(gap)
                result = []
                for saved in self._rebuild(writer, chain, start, stop):
                    writer.check_read_budget()
                    result.append(
                        result_batch(
                            saved,
                            from_utc_ns=chain.genesis.transition.utc_ns,
                            gaps=tuple(gaps),
                            coverage_complete=self._result_coverage_complete,
                        )
                    )
                    writer.check_read_budget()
                return tuple(result)

        return owner.call(_in_job_scope(read))

    def learning_batches(
        self, scope: VenueScope, *, after: int, limit: int
    ) -> tuple[PaperResultBatch, ...]:
        """Lab/Learn ingestion must use this shared fail-closed export."""
        return eligible_paper_results(self.result_batches(scope, after=after, limit=limit))

    # -- commit ----------------------------------------------------------------------

    @staticmethod
    def _lineage(prior: PaperOrderRow, proposed: PaperOrderRow) -> None:
        names = ("intent_id", "book", "venue_id", "venue", "symbol", "family", "origin")
        if any(getattr(prior, name) != getattr(proposed, name) for name in names):
            raise RepositoryConflictError("PAPER_CLIENT_LINEAGE_CHANGED")
        if (prior.order_id is not None and prior.order_id != proposed.order_id) or (
            prior.algo_id is not None and prior.algo_id != proposed.algo_id
        ):
            raise RepositoryConflictError("PAPER_NATIVE_IDENTITY_CHANGED")

    def _changes(
        self, writer: WriterConnection, chain: _Chain | None, proposed: PaperTransition
    ) -> tuple[list[tuple[PaperOrderRow, PaperOrderRow | None]], list[PaperFillRow]]:
        """Rows to write; the verified replay stands for every row it already holds."""
        orders: list[tuple[PaperOrderRow, PaperOrderRow | None]] = []
        for facts in proposed.orders:
            client_id = _client_id(facts)
            if (
                chain is not None
                and client_id is not None
                and chain.order_facts.get(client_id) == facts
            ):
                continue
            candidate = _order(facts, 1)
            prior = None if chain is None else chain.orders.get(candidate.client_id)
            if prior is None:
                prior = load_row(
                    writer,
                    PaperOrderRow,
                    (candidate.client_id,),
                    self.owner.clock,
                    money_codec=_MONEY_CODEC,
                )
            if prior is not None:
                self._lineage(prior, candidate)
                candidate = _order(facts, prior.revision)
                if candidate == prior:
                    continue
                candidate = _order(facts, prior.revision + 1)
            orders.append((candidate, prior))
        fills: list[PaperFillRow] = []
        for facts_fill in proposed.fills:
            trade_id = facts_fill.fill.trade_id
            if chain is not None and chain.fill_facts.get(trade_id) == facts_fill:
                continue
            candidate_fill = _fill(facts_fill)
            prior_fill = None if chain is None else chain.fills.get(trade_id)
            if prior_fill is None:
                prior_fill = load_row(
                    writer,
                    PaperFillRow,
                    _fill_key(candidate_fill),
                    self.owner.clock,
                    money_codec=_MONEY_CODEC,
                )
            if prior_fill is not None:
                if prior_fill != candidate_fill:
                    raise RepositoryConflictError("PAPER_FILL_CONTENT_CHANGED")
            else:
                fills.append(candidate_fill)
        return orders, fills

    @staticmethod
    def _apply_order(
        writer: WriterConnection,
        record: PaperOrderRow,
        prior: PaperOrderRow | None,
        audit_sequence: int,
    ) -> None:
        if prior is None:
            insert_pending(writer, record, audit_sequence, money_codec=_MONEY_CODEC)
            return
        values = sql_values(record, money_codec=_MONEY_CODEC)
        changed = {name: value for name, value in values.items() if name != "client_id"}
        changed["audit_seq"] = audit_sequence
        updated = writer.execute(
            'UPDATE paper_order SET "intent_id"=?,"order_id"=?,"algo_id"=?,"kind"=?,"side"=?,"t'
            'ype"=?,"tif"=?,"qty"=?,"price"=?,"trigger"=?,"reduce_only"=?,"close_position"=?,"s'
            'tate"=?,"pending_op"=?,"cum_qty"=?,"avg_price"=?,"terminal_unfilled_qty"=?,"er"=?,'
            '"last_source"=?,"last_exchange_T"=?,"origin"=?,"purpose"=?,"attempt"=?,"book"=?,"v'
            'enue_id"=?,"venue"=?,"symbol"=?,"family"=?,"margin_asset"=?,"limit_set_hash"=?,"ve'
            'rdict_id"=?,"reservation_id"=?,"strategy_version_id"=?,"decision_id"=?,"live_stage'
            '"=?,"journal_source"=?,"revision"=?,"ts_utc_ns"=?,"audit_seq"=? WHERE client_id=? '
            "AND revision=?",
            (*changed.values(), record.client_id, prior.revision),
        )
        if updated.rowcount != 1:
            raise RepositoryConflictError("PAPER_ORDER_CAS_LOST")

    @staticmethod
    def _storage(
        chain: _Chain | None, obj: JsonObject, raw: bytes, digest: str
    ) -> tuple[dict[str, JsonValue], _Stored]:
        """A delta against the previous revision, or a checkpoint when deltas add up.

        Either row is proven exactly as ``_stored`` reads it before it is written.
        """
        base = None if chain is None else chain.revisions[-1].sha256
        change = [] if chain is None else paper_delta.diff(chain.obj, obj)
        size = len(canonical_json(change))
        body: dict[str, JsonValue]
        if (
            chain is not None
            and change
            and chain.delta_bytes + size < chain.checkpoint_size
            and _reproduces(chain.obj, change, digest)
        ):
            body = {"checkpoint": None, "delta": change}
            stored = _Stored(obj, raw, digest, checkpoint=False, size=size)
        else:
            if sha256(canonical_json(obj).encode("ascii")).hexdigest() != digest:
                raise AuditIntegrityError("PAPER_TRANSITION_NOT_REPRODUCIBLE")
            body = {"checkpoint": obj, "delta": None}
            stored = _Stored(obj, raw, digest, checkpoint=True, size=len(raw))
        return {
            "storage": _STORAGE,
            "transition_sha256": digest,
            "base_sha256": base,
            **body,
        }, stored

    def _pair_native_economic(
        self, writer: WriterConnection, cut: PaperFinancialCut, event_id: str
    ) -> None:
        if self._risk is not None:
            self._risk.publish_economic_pending(writer, cut, event_id)

    def _retire_reservation_economic(
        self, writer: WriterConnection, step: bytes, ledger: ReservationLedger
    ) -> tuple[PaperSaved, PaperRiskPublication, PaperFinancialCut, _Trust | None]:
        """EXPIRY-REPUBLISHES-ECONOMIC-20261122: re-save the economic cut in the FULL unit that
        retires a never-sent reservation (EXPIRED by the expiry work, RELEASED by NOT_SENT).

        Runs inside the caller's open transaction, before the risk STEP. One RESERVATION_RETIRED
        venue transition repeats the latest saved venue state and the latest market inputs (the
        same instant, nothing re-stamped) with the reservation ledger the STEP produces, so the
        saved cut's undispatched margin matches the risk ledger. This Writer's own new rows are
        then replayed in the same transaction so the STEP publishes after the paired ECONOMIC
        publication; that replay is never left trusted, so the next sync replays fully whether
        the transaction commits or rolls back.
        """
        saved, cut = self._financial_saved, self._financial_cut
        if saved is None or cut is None or not writer.transaction_active:
            raise RepositoryError("PAPER_RESERVATION_RETIRED_ECONOMIC_PREDECESSOR_REQUIRED")
        chain = self._chains.get(_scope(saved.transition.scope))
        if (
            chain is None
            or chain.latest.event_id != saved.event_id
            or cut.inputs.utc_ns != saved.transition.utc_ns
        ):
            raise RepositoryConflictError("PAPER_RESERVATION_RETIRED_LATEST_SAVED_REQUIRED")
        before = saved.transition
        digest = sha256(step).hexdigest()
        transition = PaperTransition(
            format_version=before.format_version,
            scope=before.scope,
            operation_id="RESERVATION_RETIRED:" + digest,
            operation="RESERVATION_RETIRED",
            input_digest=digest,
            expected_revision=saved.revision,
            utc_ns=before.utc_ns,
            state=before.state,
            orders=before.orders,
            fills=before.fills,
            events=(),
            wire_fault="NONE",
            reply_kind="NONE",
            reply_json="null",
        )
        inputs = cut.inputs.model_copy(update={"reservation_ledger": ledger})
        retired_saved, known = self._commit_pending(writer, transition, inputs)
        # Same-transaction replay of exactly these own rows (commit()'s trust extension) ...
        self._trust = _Trust(weakref.ref(writer), self._fingerprint(writer))
        self._known.update(known)
        self._sync(writer, self._financial_scopes)
        # ... which never stays trusted: committed or rolled back, the next sync replays fully,
        # unless the caller confirms this same Writer's FULL committed (its own extension).
        own = self._trust
        self._trust = None
        current, retired = self._risk_publication, self._financial_cut
        if (
            current is None
            or retired is None
            or current.value.operation != "ECONOMIC"
            or retired.inputs.reservation_ledger != ledger
        ):
            raise RepositoryConflictError("PAPER_RESERVATION_RETIRED_ECONOMIC_PAIR_REQUIRED")
        return retired_saved, current, retired, own

    def _install_retired(self, saved: PaperSaved) -> None:
        """After the FULL commits, the bound venue's installed row follows the retired row."""
        source, _methods = _native_economic_source_for(self)
        if source is not None:
            source.retired_installed(self, saved)

    def _commit_pending(
        self,
        writer: WriterConnection,
        proposed: PaperTransition,
        financial_inputs: PaperFinancialInputs | None = None,
    ) -> tuple[PaperSaved, dict[str, _Known]]:
        self._sync(writer, self._scopes(proposed.scope))
        key = _scope(proposed.scope)
        chain = self._chains.get(key)
        raw = encode_transition(proposed)
        digest = sha256(raw).hexdigest()
        duplicate = None if chain is None else chain.operations.get(proposed.operation_id)
        if chain is not None and duplicate is not None:
            if chain.revisions[duplicate].sha256 != digest:
                raise RepositoryConflictError("PAPER_OPERATION_CONTENT_CHANGED")
            return self._saved_at(writer, chain, duplicate), {}
        previous = None if chain is None else chain.latest
        revision = 1 if previous is None else previous.revision + 1
        if proposed.expected_revision != revision - 1 or (previous is None) != (
            proposed.operation == "GENESIS"
        ):
            raise RepositoryConflictError("PAPER_REVISION_OR_GENESIS_REFUSED")
        if previous is not None and proposed.utc_ns < previous.transition.utc_ns:
            raise RepositoryConflictError("PAPER_TIME_REGRESSION")
        financial_cut = None
        if self.financial is not None:
            if financial_inputs is None:
                raise RepositoryError("PAPER_FINANCIAL_CAPTURE_MISSING")
            financial_cut = self.financial.propose(self._financial_cut, proposed, financial_inputs)
        elif financial_inputs is not None:
            raise RepositoryError("PAPER_FINANCIAL_CAPTURE_WITHOUT_OWNER")
        orders, fills = self._changes(writer, chain, proposed)
        effects = {
            effect_key(row, money_codec=_MONEY_CODEC): effect_hash(row, money_codec=_MONEY_CODEC)
            for row, _ in orders
        }
        effects.update(
            {
                effect_key(row, money_codec=_MONEY_CODEC): effect_hash(
                    row, money_codec=_MONEY_CODEC
                )
                for row in fills
            }
        )
        body, stored = self._storage(chain, plain_object(loads_strict(raw)), raw, digest)
        payload = codec_payload(
            {"scope": key, "revision": revision, **body, "effects": effects}, _MONEY_CODEC
        )
        audit = AuditLog(writer, self.owner.clock).append_pending(
            "PAPER_TRANSITION", payload, self.context
        )
        for record, prior in orders:
            self._apply_order(writer, record, prior, audit.sequence)
        for fill in fills:
            insert_pending(writer, fill, audit.sequence, money_codec=_MONEY_CODEC)
        event_id = outbox_pending(
            writer, self.owner.clock, self.context, _KIND, payload, audit.sequence
        )
        sequence = writer.query("SELECT seq FROM event_outbox WHERE event_id=?", (event_id,))[0][0]
        if type(sequence) is not int:
            raise AuditIntegrityError("PAPER_EVENT_SEQUENCE_CHANGED")
        saved = PaperSaved(
            transition=proposed,
            revision=revision,
            sequence=sequence,
            audit_sequence=audit.sequence,
            event_id=event_id,
        )
        known = {event_id: _Known(canonical_json(payload), saved=saved, stored=stored)}
        if self.financial is not None and financial_cut is not None:
            published, financial_payload = self.financial.publish_pending(
                writer, saved, financial_cut
            )
            known[published] = _Known(canonical_json(financial_payload), cut=financial_cut)
            self._pair_native_economic(writer, financial_cut, published)
        return saved, known

    async def native_economic_operation(
        self, venue: _NativeEconomicVenue, identity: str, operation: object
    ) -> PaperSaved | None:
        """Read the original duplicate on this SAME Writer, never on the Core loop."""
        source, _methods = _native_economic_source_for(self)
        if source is None:
            raise RepositoryError("PAPER_ECONOMIC_NATIVE_SOURCE_REQUIRED")

        def read(writer: WriterConnection) -> PaperSaved | None:
            self._home(writer)
            source.check_economic_operation(self, venue, operation, writer)
            # operation() re-enters the actual Writer inline; no second queue/pool.
            return self.operation(venue.scope, identity)

        return await self.owner.run(read)

    def economic_full_pending(self, operation: object) -> bool:
        """Metadata only: an actual completed FULL remains debt until accounted/install/reap."""

        pending = _ECONOMIC_FULLS.get(self, {}).get(id(operation))
        return pending is not None and pending[0] is operation

    def retire_economic_operation(self, operation: object) -> None:
        """Retire only the actual Source's accounted, installed and physically reaped loan."""
        source, _methods = _native_economic_source_for(self)
        if source is None:
            raise RepositoryError("PAPER_ECONOMIC_ACTUAL_SOURCE_REQUIRED")
        source.check_economic_retirement(self, operation)
        for registry in (_ECONOMIC_COMMITS, _ECONOMIC_FULLS):
            pending = registry.get(self)
            if pending is not None:
                entry = pending.get(id(operation))
                if entry is not None:
                    if entry[0] is not operation:
                        raise RepositoryError("PAPER_ECONOMIC_RETIREMENT_IDENTITY_CHANGED")
                    del pending[id(operation)]
                if not pending:
                    del registry[self]

    def verify_economic_commit(self, receipt: object) -> tuple[object, ...]:
        """Authenticate the immutable actual transaction result, independent of its observer."""

        if type(receipt) is not _NativeEconomicCommit:
            raise RepositoryError("PAPER_ECONOMIC_ACTUAL_COMMIT_REQUIRED")
        machine_kind = native_paper_machine_snapshot_type()
        if type(receipt.machine) is not machine_kind:
            raise RepositoryError("PAPER_ECONOMIC_ORIGINAL_MACHINE_REQUIRED")
        full = receipt.full
        if type(full) is not _NativeEconomicFull:
            raise RepositoryError("PAPER_ECONOMIC_ACTUAL_FULL_REQUIRED")
        registered = _ECONOMIC_FULLS.get(self, {}).get(id(full.operation))
        completed = _ECONOMIC_COMMITS.get(self, {}).get(id(full.operation))
        if (
            registered is None
            or registered[0] is not full.operation
            or registered[1] is not full
            or completed is None
            or completed[0] is not full.operation
            or completed[1] is not receipt
            or full.paper() is not self
        ):
            raise RepositoryError("PAPER_ECONOMIC_UNISSUED_OR_CHANGED_COMMIT")
        if type(receipt.publication) is not PaperRiskPublication:
            raise RepositoryError("PAPER_ECONOMIC_ORIGINAL_PUBLICATION_REQUIRED")
        value = receipt.publication.value
        digest_length = 64
        if (
            value.operation != "ECONOMIC"
            or value.risk_codec != "UNCHANGED"
            or value.parent_publication_id != full.machine_before.publication_id
            or type(full.machine_before.publication_id) is not str
            or len(full.machine_before.publication_id) != digest_length
            or any(c not in "0123456789abcdef" for c in full.machine_before.publication_id)
            or type(receipt.publication.event_id) is not str
            or len(receipt.publication.event_id) != digest_length
            or any(c not in "0123456789abcdef" for c in receipt.publication.event_id)
            or receipt.publication.event_id == full.machine_before.publication_id
            or full.machine_before.risk_digest != full.previous_digest
            or receipt.source.risk_publication_id != receipt.publication.event_id
            or receipt.machine.publication_id != receipt.publication.event_id
            or receipt.machine.risk_digest != full.previous_digest
        ):
            raise RepositoryError("PAPER_ECONOMIC_ORIGINAL_UNCHANGED_PAIR_REQUIRED")
        return (
            full.before,
            full.previous_digest,
            receipt.machine.risk_digest,
            receipt.source,
            full.machine_before,
            receipt.machine,
            full.writer,
            full.backend,
        )

    @staticmethod
    def _check_commit_deadline(check: Callable[[], None] | None) -> None:
        if check is not None:
            check()

    async def commit(self, transition: PaperTransition) -> PaperSaved:
        return await self._commit(transition)

    async def commit_with_deadline(
        self, transition: PaperTransition, *, deadline_ns: int
    ) -> PaperSaved:
        """Original commit restricted by H in this SAME owner's monotonic domain."""
        if type(deadline_ns) is not int or deadline_ns < 0:
            raise RepositoryError("PAPER_COMMIT_ORIGINAL_DEADLINE_REQUIRED")
        clock = self.owner.clock

        def check() -> None:
            if clock.monotonic_ns() >= deadline_ns:
                raise TimeoutError("PAPER_COMMIT_DEADLINE")

        check()
        return await self._commit(transition, check=check)

    async def _commit(  # noqa: C901, PLR0915 -- Preserve original FULL/accounting body.
        self, transition: PaperTransition, *, check: Callable[[], None] | None = None
    ) -> PaperSaved:
        # The venue already constructed this typed transition. Its canonical/semantic
        # encoding belongs to _commit_pending's actual Writer job before authored SQL;
        # do not serialize/decode an in-process copy in another job first. Measured
        # native original protection: _persist consumed 2.058 s of the same deadline.
        self._check_commit_deadline(check)
        proposed = transition
        financial_inputs = None
        ports = self._native_flat_ports
        source = cast(
            "_NativeFlatSource", None if self.financial is None else self.financial.source
        )
        economic = (
            None
            if ports is None or proposed.operation == "GENESIS"
            else source.economic_commit_operation(self, transition, proposed)
        )
        if self.financial is not None:
            if ports is None:
                known = self.operation(proposed.scope, proposed.operation_id)
            else:
                source.require_policy(self.financial.policy)
                # Scoped here, not inside operation(): within an already scoped Writer job
                # (the venue install's GENESIS lookup) a nested scope would drop the outer
                # job's validated entries (measured DIAG-AFTER-18182472-B: +12-16 ms).
                known = await self.owner.run(
                    _in_job_scope(
                        lambda _writer: self.operation(proposed.scope, proposed.operation_id)
                    )
                )
            if known is not None:
                if encode_transition(known.transition) != encode_transition(proposed):
                    raise RepositoryConflictError("PAPER_OPERATION_CONTENT_CHANGED")
                return known
            if ports is not None:
                await source.prepare_commit(self, transition, proposed)
            try:
                financial_inputs = self.financial.capture(proposed)
            except BaseException:
                if ports is not None:
                    source.finish_commit(proposed)
                raise

        def apply(writer: WriterConnection) -> PaperSaved:
            full: _NativeEconomicFull | None = None
            self._home(writer)
            if ports is not None:
                financial = self.financial
                if financial is None:
                    raise RepositoryConflictError("PAPER_NATIVE_FINANCIAL_OWNER_REQUIRED")
                source.require_policy(financial.policy)
                source.before_full(self, proposed, writer)
            economic_before = (
                None if economic is None else source.economic_predecessor(self, economic, writer)
            )
            try:
                transaction = (
                    writer.transaction() if check is None else writer.transaction(check=check)
                )
                with transaction:
                    saved, known = self._commit_pending(writer, proposed, financial_inputs)
            except BaseException:
                self._trust = None
                raise
            if economic is not None:
                # No await, observation/currentness check, or replay precedes
                # this witness of the original successful transaction exit.

                if type(economic_before) is not tuple or len(economic_before) != len(
                    ("root", "digest", "backend", "machine")
                ):
                    raise RepositoryError("PAPER_ECONOMIC_ORIGINAL_PREDECESSOR_REQUIRED")
                previous, previous_digest, backend, previous_machine = economic_before
                full = _NativeEconomicFull(
                    weakref.ref(self),
                    economic,
                    saved,
                    previous_digest,
                    writer,
                    backend,
                    previous,
                    previous_machine,
                    # The financial payload already encoded this exact Saved.transition
                    # in this Writer job. Carry its cached canonical digest to the
                    # outcome observer instead of revalidating the FULL on the loop.
                    sha256(encode_transition(saved.transition)).hexdigest(),
                )
                _ECONOMIC_FULLS.setdefault(self, {})[id(economic)] = (economic, full)
            if self._trust is not None:
                # The replay plus this commit's own rows, verified incrementally next read.
                self._trust = _Trust(weakref.ref(writer), self._fingerprint(writer))
                self._known.update(known)
            if economic is not None:
                if full is None:
                    raise RepositoryError("PAPER_ECONOMIC_ACTUAL_FULL_RECEIPT_REQUIRED")
                self._sync(writer, self._financial_scopes)
                journal, cut, publication = self._risk, self._financial_cut, self._risk_publication
                if journal is None or cut is None or publication is None:
                    raise RepositoryError("PAPER_ECONOMIC_ACTUAL_SUCCESSOR_PAIR_REQUIRED")
                captured = journal.capture_source(writer, cut)
                machine = self._capture_machine_pending(writer, journal.current_digest(writer))
                receipt = _NativeEconomicCommit(full, publication, captured, machine)
                _ECONOMIC_COMMITS.setdefault(self, {})[id(economic)] = (economic, receipt)
                source.account_economic_commit(self, economic, receipt, writer)
            return saved

        def apply_job(writer: WriterConnection) -> PaperSaved:
            self._check_commit_deadline(check)
            # VALIDATE-SOURCE-ONCE-PER-JOB-20261120: inside this one Writer job each immutable
            # cut, policy and transition is encoded once (measured DIAG-LAT-c01b6c46-B: the
            # observation commit encoded the cut/policy 21 times and the transition 7 times).
            with _publish_job_replay_scope():
                return apply(writer)

        # WriterThread delivers only after the original FULL transaction exits.
        try:
            self._check_commit_deadline(check)
            saved = await self.owner.run(apply_job)
            if ports is not None:
                await source.after_full(proposed)
            return saved
        finally:
            if ports is not None:
                source.finish_commit(proposed)

    async def _native_event_window(self, venue: object) -> _NativePaperEventWindow:
        """Read original cursor and batches on the SAME existing Writer worker."""
        source, _methods = _native_economic_source_for(self)
        if source is None:
            raise RepositoryError("PAPER_NATIVE_EVENT_SOURCE_REQUIRED")
        operation, scope = source.primary_delivery_owner(self, venue, caller=True)

        def read(writer: WriterConnection) -> _NativePaperEventWindow:
            source.check_primary_delivery(self, venue, operation, writer)
            if writer.transaction_active or not self.owner.audit_connection_is_owned(writer):
                raise RepositoryError("PAPER_NATIVE_EVENT_COMMITTED_WRITER_REQUIRED")
            self._sync(writer, self._scopes(scope))
            before = self._fingerprint(writer)
            cursor = _native_event_cursor_pending(writer, scope)
            after = 0 if cursor is None else cursor[0]
            chain = self._chains.get(_scope(scope))
            batches: tuple[PaperSaved, ...] = ()
            if chain is not None:
                start = bisect_right(chain.sequences, after)
                stop = min(start + 256, len(chain.revisions))
                if start < stop:
                    batches = tuple(self._rebuild(writer, chain, start, stop))
            if self._fingerprint(writer) != before:
                raise RepositoryConflictError("PAPER_NATIVE_EVENT_READ_CHANGED")
            return _NativePaperEventWindow(
                scope,
                cursor,
                batches,
                before,
                weakref.ref(self),
                weakref.ref(operation),
                weakref.ref(writer),
            )

        return await self.owner.run(read)

    async def _native_event_cursor(self, venue: object) -> tuple[int, int] | None:
        source, _methods = _native_economic_source_for(self)
        if source is None:
            raise RepositoryError("PAPER_NATIVE_EVENT_SOURCE_REQUIRED")
        operation, scope = source.primary_delivery_owner(self, venue, caller=True)

        def read(writer: WriterConnection) -> tuple[int, int] | None:
            source.check_primary_delivery(self, venue, operation, writer)
            self._sync(writer, self._scopes(scope))
            return _native_event_cursor_pending(writer, scope)

        return await self.owner.run(read)

    def _check_native_event_window(
        self, window: object, operation: object
    ) -> _NativePaperEventWindow:
        if (
            not isinstance(window, _NativePaperEventWindow)
            or window.paper is None
            or window.paper() is not self
            or window.operation is None
            or window.operation() is not operation
            or window.writer is None
            or window.writer() is None
        ):
            raise RepositoryError("PAPER_NATIVE_EVENT_WINDOW_CHANGED")
        return window

    def cursor(self, scope: VenueScope) -> tuple[int, int] | None:
        return self.outbox.cursor("paper-events:" + _scope(scope))

    async def acknowledge(
        self, scope: VenueScope, *, sequence: int, expected_revision: int | None
    ) -> None:
        consumer = "paper-events:" + _scope(scope)

        def apply(writer: WriterConnection) -> None:
            trusted = self._trusted(writer, self._fingerprint(writer))
            self._trust = None
            # Execute on the same single writer; Outbox.call re-enters only its owner.
            self.outbox.acknowledge(consumer, through=sequence, expected_revision=expected_revision)
            if trusted:
                # Only the cursor row and its audit row were added; the next read verifies it.
                self._trust = _Trust(weakref.ref(writer), self._fingerprint(writer))

        await self.owner.run(apply)

    def _native_primary_stage_debts(
        self: PaperRepository, writer: WriterConnection, *, deadline_ns: int
    ) -> tuple[tuple[PaperPrimaryEffectDebt, ...], tuple[DispatchKey, ...]]:
        if writer.transaction_active:
            raise RepositoryConflictError("PAPER_PRIMARY_STAGE_ORIGINAL_COMMITTED_READER_REQUIRED")
        with (
            writer.read_budget(self._primary_read_check(writer, deadline_ns)),
            _publish_job_replay_scope(),
        ):
            self._sync(writer, self._financial_scopes)
            journal, current = self._risk, self._risk_publication
            repository = self._native_owner
            if journal is None or current is None or repository is None:
                raise AuditIntegrityError("PAPER_PRIMARY_STAGE_NATIVE_HISTORY_REQUIRED")
            machine = repository.machine_snapshot()
            root = repository._capture_root()
            if machine.publication_id != current.event_id:
                raise RepositoryConflictError("PAPER_PRIMARY_STAGE_CURRENT_HISTORY_REQUIRED")
            orders, states = dict(machine.orders), dict(machine.dispatch_states)
            unknown = []
            for key, raw in machine.dispatches:
                writer.check_read_budget()
                if key.purpose is not DispatchPurpose.PRIMARY or states.get(key) != "SENT":
                    continue
                record = DispatchRecord.from_body(loads_strict(raw.encode("ascii")))
                order = TypeAdapter(OrderRecord).validate_json(orders[key], strict=True)
                if order.state in TERMINAL:
                    continue
                reservation = cast(
                    "ReservationItem",
                    _primary_reservation(root.books[RiskBook.PAPER].ledger, record, order),
                )
                if reservation.phase is ReservationPhase.UNKNOWN:
                    unknown.append(key)
            writer.check_read_budget()
            return journal.primary_effects_pending(writer, current), tuple(unknown)

    def _validate_primary_query_delivery(
        self, record: _PrimaryQueryDelivery
    ) -> _PrimaryQueryFullData:
        writer, journal, paper = record.writer, record.journal, record.paper
        work, captured, disposition, data = (
            record.work,
            record.captured,
            record.disposition,
            record.data,
        )
        work.check(caller=False)
        if (
            type(writer) is not WriterConnection
            or type(paper) is not PaperRepository
            or type(data) is not _PrimaryQueryFullData
            or work._capture.journal is not captured
            or work._capture.backend._source is not paper
            or paper._risk is not journal
            or journal.owner is not paper.owner
            or not WriterThread.audit_connection_is_owned(paper.owner, writer)
            or not writer.transaction_active
            or writer._read_budget_token is None
            or work._physical_commit is not None
            or work._accounted_root is not None
            or journal._publication is not data.current
            or data.current.event_id != captured.machine.publication_id
        ):
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_FULL_CUSTODY_CHANGED")
        with disposition.lock:
            if disposition.body_error is not None or disposition.markers not in {
                ("ENTERED",),
                ("ENTERED", "BODY_DONE"),
            }:
                raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_FULL_CUSTODY_CHANGED")
        actual = journal._event(writer, data.query.event.event_id)
        if actual != data.query.event or canonical_bytes(actual.payload) != data.query.payload_json:
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_EVENT_CHANGED")
        tail = writer.query(
            "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq DESC LIMIT 1",
            (PAPER_RISK_EVENT_KIND,),
        )
        if tail != [(actual.event_id,)]:
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_PENDING_HEAD_CHANGED")
        anchors = writer.query(
            "SELECT action,book,component,database_name,actor,risk_record_hash "
            "FROM audit_log WHERE seq=?",
            (actual.audit_sequence,),
        )
        if anchors != [
            ("PAPER_RISK_PUBLICATION", "PAPER", "paper.risk", "paper.db", "SYSTEM", None)
        ] or (AuditLog(writer, paper.owner.clock).payload(actual.audit_sequence) != actual.payload):
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_AUDIT_CHANGED")
        value = PaperRiskEvent.from_bytes(data.query.payload_json)
        if (
            value.parent_publication_id != data.current.event_id
            or value.plan_origin_json != captured.origin_json
        ):
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_SOURCE_CHANGED")
        if (
            data.served is not captured.served
            or PaperRepository._primary_query_saved(paper, writer, actual.payload)
            is not data.served
        ):
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_SAVED_CHANGED")
        journal._check_primary_query(writer, value, data.served)
        writer.check_read_budget()
        checked_data: _PrimaryQueryFullData = data
        return checked_data

    def _issue_primary_query_delivery(
        self,
        writer: WriterConnection,
        work: NativePaperWork,
        captured: _NativePaperQueryInput,
        disposition: _QueryDisposition,
        plan: tuple[PaperRiskPublication, str, tuple[PaperPrimaryEffectDebt, ...]],
    ) -> NativePaperWork:
        work.check(caller=False)
        if work in self._primary_query_deliveries:
            raise RepositoryConflictError("PAPER_PRIMARY_QUERY_COMPLETION_DELIVERY_ALREADY_ISSUED")
        journal = self._risk
        if journal is None:
            raise RepositoryConflictError(
                "PAPER_PRIMARY_QUERY_COMPLETION_ORIGINAL_JOURNAL_REQUIRED"
            )
        current, publication_id, planned = plan
        actual = journal._event(writer, publication_id)
        data = _PrimaryQueryFullData(
            current,
            VerifiedPrimaryQuery(actual, canonical_bytes(actual.payload), captured.record.key),
            captured.served,
            planned,
        )
        record = _PrimaryQueryDelivery(writer, journal, self, work, captured, disposition, data)
        self._validate_primary_query_delivery(record)
        self._primary_query_deliveries[work] = record
        return work

    def _complete_primary_effects_with_query(
        self, writer: WriterConnection, delivery: NativePaperWork
    ) -> tuple[tuple[str, str], ...]:
        record = self._primary_query_deliveries.get(delivery)
        if (
            record is None
            or record.writer is not writer
            or record.journal is not self._risk
            or record.used
        ):
            raise RepositoryConflictError(
                "PAPER_PRIMARY_QUERY_UNISSUED_OR_USED_COMPLETION_DELIVERY"
            )
        check = self._primary_read_check(writer, record.captured.deadline_ns)
        with writer.read_budget(check):
            data = self._validate_primary_query_delivery(record)
            record.used = True
        return record.journal._complete_primary_effects_with_query_pending(
            writer, data, read_check=check
        )

    def _release_primary_query_delivery(self, delivery: NativePaperWork | None) -> None:
        if delivery is not None:
            self._primary_query_deliveries.pop(delivery, None)

    def _publish_native_primary_query(  # noqa: C901, PLR0915 -- One original Writer FULL and physical-result accounting boundary.
        self,
        work: NativePaperWork,
        captured: _NativePaperQueryInput,
    ) -> PaperObservedCalculation:
        """Same owned Writer FULL for one authenticated QUERY, without a venue write."""
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner
            or work._backend is not self._native_backend
            or work._kind is not NativePaperWorkKind.JOURNAL
        ):
            raise RepositoryConflictError("PAPER_JOURNAL_ORIGINAL_WORK_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        _check_native_paper_journal(work._capture.journal, caller=False)
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        disposition = native_paper_query_disposition_writer(work, captured)

        def publish(writer: WriterConnection) -> PaperObservedCalculation:  # noqa: C901, PLR0912, PLR0915 -- Keep original FULL and postcommit accounting together.
            if writer.transaction_active or not owner.audit_connection_is_owned(writer):
                raise RepositoryError("PAPER_JOURNAL_ORIGINAL_COMMITTED_WRITER_REQUIRED")
            check = self._primary_read_check(writer, captured.deadline_ns)
            with writer.read_budget(check):
                self._sync(writer, self._financial_scopes)
                before, trusted = self._fingerprint(writer), self._trust
                journal, current, cut = self._risk, self._risk_publication, self._financial_cut
                if journal is None or current is None or cut is None:
                    raise RepositoryError("PAPER_JOURNAL_CURRENT_PUBLICATION_REQUIRED")
                digest = work._capture.risk_digest
                machine = self._capture_machine_pending(writer, digest)
                served = self._primary_query_saved(
                    writer, {"plan_origin_json": captured.origin_json}
                )
                if (
                    machine != captured.machine
                    or current.event_id != captured.machine.publication_id
                    or captured.repository is not work._owner
                    or captured.root is not work._before
                    or served is not captured.served
                    or self._primary_query_source(writer, journal, cut) != captured.source_before
                ):
                    raise RepositoryConflictError("PAPER_PRIMARY_QUERY_CURRENT_CAPTURE_CHANGED")
                calculated = prepare_native_paper_query(
                    captured.root,
                    machine,
                    captured.record,
                    captured.evidence,
                    captured.origin_json,
                    captured.served,
                    parent=digest,
                )
                value = _native_primary_query_value(machine, captured, calculated, current, cut)
                step = calculated.step
                # Identity-only eligible debt plan; no prospective Q/completion id.
                planned = tuple(
                    debt
                    for debt in journal.primary_effects_pending(writer, current)
                    if debt.dispatch_key == captured.record.key
                )
            try:
                with writer.transaction():
                    with disposition.lock:
                        disposition.markers += ("ENTERED",)
                    try:
                        with writer.read_budget(check):
                            work.check(caller=False)
                            if (
                                self._fingerprint(writer) != before
                                or self.owner is not owner
                                or self.financial is not financial
                                or owner.clock is not clock
                                or self._risk_publication is not current
                                or self._financial_cut is not cut
                                or self._primary_query_saved(
                                    writer, {"plan_origin_json": captured.origin_json}
                                )
                                is not captured.served
                                or captured.repository._source != captured.source_before
                            ):
                                raise RepositoryConflictError(  # noqa: TRY301 -- Preserve original FULL/post-FULL failure and physical accounting.
                                    "PAPER_PRIMARY_QUERY_CAPTURE_CHANGED_BEFORE_EFFECT"
                                )
                            journal._check_primary_query(writer, value, captured.served)
                        if journal.append_records_pending(
                            writer, value, query_served=captured.served
                        ):
                            raise RepositoryConflictError(  # noqa: TRY301 -- Preserve original FULL/post-FULL failure and physical accounting.
                                "PAPER_JOURNAL_CANNOT_APPEND_RISK_RECORD"
                            )
                        publication_id = journal.publish_pending(
                            writer,
                            value,
                            cut,
                            query_served=captured.served,
                            read_check=check,
                        )
                        delivery = None
                        try:
                            with writer.read_budget(check):
                                delivery = self._issue_primary_query_delivery(
                                    writer,
                                    work,
                                    captured,
                                    disposition,
                                    (current, publication_id, planned),
                                )
                            self._complete_primary_effects_with_query(writer, delivery)
                        finally:
                            self._release_primary_query_delivery(delivery)
                        with writer.read_budget(check):
                            machine_after = journal.preview_machine(value)
                            checkpoint = native_paper_machine_snapshot_type()(
                                publication_id,
                                digest if step is None else sha256(step).hexdigest(),
                                machine_after.dispatches,
                                machine_after.orders,
                                machine_after.dispatch_states,
                            )
                        with disposition.lock:
                            disposition.markers += ("BODY_DONE",)
                    except BaseException as body_error:
                        with disposition.lock:
                            disposition.body_error = body_error
                        raise
            except (
                BaseException
            ) as full_error:  # Distinguish actual body rollback from unproved COMMIT outcome.
                if (
                    full_error is disposition.body_error
                    and not writer.transaction_active  # type: ignore[redundant-expr]  # The original transaction context changes this property after the pre-FULL check.
                    and disposition.markers == ("ENTERED",)
                ):
                    with disposition.lock:
                        disposition.markers += ("ROLLED_BACK",)
                raise
            else:
                with disposition.lock:
                    disposition.markers += ("COMMITTED",)
            post_source: NativePaperSourceV2 | None = None
            post_error: BaseException | None = None
            try:
                with writer.read_budget(check):
                    after = self._fingerprint(writer)
                    if (
                        trusted is not None
                        and self._trust is trusted
                        and trusted.writer() is writer
                        and trusted.fingerprint == before
                        and after[1] == before[1]
                    ):
                        self._trust = _Trust(weakref.ref(writer), after)
                    else:
                        self._trust = None
                    self._sync(writer, self._financial_scopes)
                    post_cut = self._financial_cut
                    if post_cut is None:
                        raise RepositoryError(  # noqa: TRY301 -- Preserve original FULL/post-FULL failure and physical accounting.
                            "PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED"
                        )
                    post_source = _native_journal_source(self, journal, writer, post_cut)
            except BaseException as failure:  # noqa: BLE001 -- Preserve the actual post-FULL error while accounting the real commit.
                post_error = failure
            receipt = _issue_native_paper_journal_commit(
                work, calculated, owner, publication_id, checkpoint, source=post_source
            )
            self._native_commits[work] = receipt
            self._native_machine_commits[work] = receipt, checkpoint
            self._native_journal_sources[work] = post_source, post_error
            work._machine_snapshot, work._physical_commit = checkpoint, receipt
            with disposition.lock:
                disposition.markers += ("RECEIPT",)
            _account_native_paper_journal(work._owner, work, receipt)
            if post_error is not None:
                raise post_error
            work._publication, work._cut = self._risk_publication, self._financial_cut
            return calculated

        result = owner.call(publish)
        self._native_returns[work] = result
        work._physical_result = result
        return result


def _native_event_cursor_pending(
    writer: WriterConnection, scope: VenueScope
) -> tuple[int, int] | None:
    # Exact original Outbox.cursor query/type predicate, inside the owned turn.
    rows = writer.query(
        "SELECT last_seq,revision FROM event_cursor WHERE consumer=?",
        ("paper-events:" + _scope(scope),),
    )
    if not rows:
        return None
    sequence, revision = rows[0]
    if type(sequence) is not int or type(revision) is not int:
        raise AuditIntegrityError("CURSOR_ROW_CHANGED")
    return sequence, revision


def _native_economic_source_for(paper: object) -> tuple[_NativeFlatSource | None, dict[str, Any]]:
    if not isinstance(paper, PaperRepository) or paper._native_flat_ports is None:
        return None, {}
    if paper.financial is None or paper._native_backend is None:
        raise RepositoryError("PAPER_ECONOMIC_ORIGINAL_FINANCIAL_REPOSITORY_REQUIRED")
    source = cast("_NativeFlatSource", paper.financial.source)
    source.check_economic_store(paper)
    return source, {
        name: getattr(type(source), name)
        for name in (
            "capture_economic_clock",
            "check_economic_lock",
            "economic_in_task",
            "economic_install_clock",
            "economic_installed",
            "economic_operation",
            "enroll",
            "enroll_economic",
            "install",
            "latest",
            "market_operation_clock",
            "primary_batch_completed",
            "primary_delivery_owner",
            "primary_event_cursor",
            "primary_event_received",
            "primary_event_window",
            "primary_event_window_parts",
            "primary_order_data",
            "protection_algo_data",
            "protection_cover_kind",
            "protection_in_task",
            "protection_order_data",
            "require_primary_envelope",
            "require_protection_envelope",
            "retire_transition",
            "setting_operation_clock",
            "submit_economic",
            "submit_protection",
            "submit_setting",
        )
    }


def _native_system_context(
    publish: Callable[[WriterConnection], PaperSystemCalculation],
) -> Callable[[WriterConnection], PaperSystemCalculation]:
    context = copy_context()
    return lambda writer: context.run(publish, writer)


# One actual loaded Store declaration; no runtime caller registration.


def _native_journal_source(
    paper: PaperRepository,
    journal: PaperRiskRepository,
    writer: WriterConnection,
    cut: PaperFinancialCut,
    *,
    system_source: tuple[NativePaperSourceV2, PaperRiskPublication, str] | None = None,
    observed_source: tuple[NativePaperSourceV2, PaperRiskPublication, str] | None = None,
) -> NativePaperSourceV2:
    if (
        paper._risk is not journal
        or paper._financial_cut is not cut
        or journal.owner is not paper.owner
        or not paper.owner.audit_connection_is_owned(writer)
    ):
        raise RepositoryError("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")
    if system_source is not None:
        source, previous, publication_id = system_source
        return journal.capture_source_after_system(writer, cut, source, previous, publication_id)
    if observed_source is not None:
        source, previous, publication_id = observed_source
        return journal.capture_source_after_observed(writer, cut, source, previous, publication_id)
    return journal.capture_source(writer, cut)


# Existing consumers use these ordinary startup read operations directly.
_NATIVE_FLAT_HISTORY = PaperRepository.native_flat_history
_NATIVE_FLAT_CHECK_HISTORY = PaperRepository._check_native_flat_history


# Defining-module originals for the finite new startup read/physical predicate.


# Defining original helper only; actual issued work/backend/FULL registries remain mandatory.


# One original defining completion, not a runtime caller registration.
