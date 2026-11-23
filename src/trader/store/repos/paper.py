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

import _contextvars
import sys
import weakref
from asyncio import get_running_loop
from bisect import bisect_right
from contextlib import nullcontext
from contextvars import Context, copy_context
from dataclasses import dataclass, field
from decimal import Decimal
from hashlib import sha256
from sys import _getframe
from types import (
    BuiltinFunctionType,
    FunctionType,
    MemberDescriptorType,
    MethodDescriptorType,
    ModuleType,
)
from typing import TYPE_CHECKING, Any, Final, cast

from pydantic import TypeAdapter

from trader.risk.commit_admission import commit_admission, commit_moment, current_restriction
from trader.risk.durable_repository import native_method_matches
from trader.risk.memory_store import PreparedDecision, Stale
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
    _journal_receipt_originals,
    _journal_repository_definition,
    _make_native_paper_issuer,
    _NativePaperJournalInput,
    _NativePaperObservedInput,
    _NativePaperQueryInput,
    _primary_observed_data,
    _primary_query_data,
    _primary_reservation,
    _system_receipt_originals,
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
    _CONFIGURATION_COMMIT_SEAL,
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
from trader.store.connection import WriterConnection
from trader.store.migrate import require_full
from trader.store.repos import paper_delta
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
from trader.store.repos.paper_financial import FINANCIAL_EVENT_KIND, PaperFinancialRepository
from trader.store.repos.paper_risk import (
    _DECLARE_NATIVE_PRIMARY_QUERY_COMPLETION,
    _DECLARE_PRIMARY_EFFECT_REPLAY,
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
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import NativePaperSource, NativePaperSourceV2
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_records import JsonObject, JsonValue, canonical_json, plain_object
from trader_domain.risk_reservations import ReservationItem, ReservationPhase
from trader_domain.venue_models import VenueOrder, VenueScope

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping
    from typing import Protocol

    from trader.risk.commit_admission import CommitMoment
    from trader.risk.memory_store import _Root
    from trader.risk.native_paper import _QueryDisposition
    from trader.store.repos.paper_protection import NativePaperProtectionCensus
    from trader_domain.paper_financial import (
        PaperFinancialCut,
        PaperFinancialInputs,
        PaperFinancialPolicy,
        PaperFinancialSource,
    )
    from trader_domain.risk_ports import GateAnswer
    from trader_domain.risk_replay import DecisionContextV3
    from trader_domain.risk_reservations import ReservationLedger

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


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativeFlatHistory:
    """Original startup read DATA. Copies never carry its actual read witness."""

    scopes: tuple[VenueScope, ...]
    latest: tuple[PaperSaved | None, ...]
    financial: PaperFinancialCut | None
    risk: NativePaperSourceV2 | None
    fingerprint: tuple[int, int]


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _NativePaperEventWindow:
    """Original owned event read; copies are DATA, never reception provenance."""

    scope: VenueScope
    cursor: tuple[int, int] | None
    batches: tuple[PaperSaved, ...]
    fingerprint: tuple[int, int]


_NATIVE_EVENT_WINDOW_CLASS = _NativePaperEventWindow
_NATIVE_EVENT_WINDOW_LAYOUT = tuple(vars(_NativePaperEventWindow).items())
_NATIVE_EVENT_WINDOW_INIT = _NativePaperEventWindow.__init__
_NATIVE_EVENT_WINDOW_CODE = _NATIVE_EVENT_WINDOW_INIT.__code__
_NATIVE_EVENT_WINDOW_GLOBALS = _NATIVE_EVENT_WINDOW_INIT.__globals__
_NATIVE_EVENT_WINDOWS: weakref.WeakKeyDictionary[
    _NativePaperEventWindow, tuple[object, object, object, tuple[object, ...], bytes]
] = weakref.WeakKeyDictionary()


def _native_event_window_originals() -> None:
    kind = _NATIVE_EVENT_WINDOW_CLASS
    if (
        _NativePaperEventWindow is not kind
        or kind.__bases__ != (object,)
        or any(vars(kind).get(name) is not value for name, value in _NATIVE_EVENT_WINDOW_LAYOUT)
        or any(
            name not in dict(_NATIVE_EVENT_WINDOW_LAYOUT)
            and not (
                name == "__slotnames__"
                and type(value) is list
                and tuple(value)
                == tuple(
                    slot
                    for slot in dict(_NATIVE_EVENT_WINDOW_LAYOUT)["__slots__"]
                    if slot not in {"__weakref__", "__dict__"}
                )
            )
            for name, value in vars(kind).items()
        )
        or _NATIVE_EVENT_WINDOW_INIT.__code__ is not _NATIVE_EVENT_WINDOW_CODE
        or _NATIVE_EVENT_WINDOW_INIT.__globals__ is not _NATIVE_EVENT_WINDOW_GLOBALS
    ):
        raise RepositoryError("PAPER_NATIVE_EVENT_WINDOW_ORIGINAL_REQUIRED")


def _native_event_window_bytes(window: _NativePaperEventWindow) -> bytes:
    return canonical_bytes(
        {
            "scope": _scope(window.scope),
            "cursor": window.cursor,
            "batches": tuple(
                (
                    saved.event_id,
                    saved.sequence,
                    saved.audit_sequence,
                    saved.revision,
                    sha256(encode_transition(saved.transition)).hexdigest(),
                )
                for saved in window.batches
            ),
            "fingerprint": window.fingerprint,
        }
    )


def _native_flat_history_bytes(snapshot: _NativeFlatHistory) -> bytes:
    return canonical_bytes(
        {
            "scopes": tuple(_scope(scope) for scope in snapshot.scopes),
            "latest": tuple(
                None
                if row is None
                else {
                    "event_id": row.event_id,
                    "sequence": row.sequence,
                    "audit_sequence": row.audit_sequence,
                    "revision": row.revision,
                    "transition": sha256(encode_transition(row.transition)).hexdigest(),
                }
                for row in snapshot.latest
            ),
            "financial": None
            if snapshot.financial is None
            else sha256(encode_financial(snapshot.financial)).hexdigest(),
            "risk": None if snapshot.risk is None else snapshot.risk.model_dump_json(),
            "fingerprint": snapshot.fingerprint,
        }
    )


class _NativeFlatSourcePorts(tuple[Any, ...]):
    """One concrete Source declaration, never a donated tuple/callback grant."""

    __slots__ = ()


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
    PaperRepository, dict[int, tuple[object, _NativeEconomicFull, tuple[object, ...]]]
] = weakref.WeakKeyDictionary()
_ECONOMIC_COMMITS: weakref.WeakKeyDictionary[
    PaperRepository, dict[int, tuple[object, _NativeEconomicCommit, tuple[object, ...], bytes]]
] = weakref.WeakKeyDictionary()


_NATIVE_FLAT_PORTS_KIND = _NativeFlatSourcePorts


def _make_native_flat_ports_canonical(
    issued: list[tuple[_NativeFlatSourcePorts, dict[str, Any], FunctionType, tuple[Any, ...]]],
) -> Callable[[_NativeFlatSourcePorts], None]:
    def _native_flat_ports_canonical(ports: _NativeFlatSourcePorts) -> None:
        module = sys.modules.get("trader.sys.service.paper_financial_source")
        witness = next((row for row in issued if row[0] is ports), None)
        if (
            type(module) is not ModuleType
            or type(ports) is not _NATIVE_FLAT_PORTS_KIND
            or witness is None
        ):
            raise RepositoryError("PAPER_NATIVE_FLAT_CANONICAL_SOURCE_REQUIRED")
        namespace, constructor = witness[1], witness[2]
        kind, check, require, methods = (tuple.__getitem__(ports, i) for i in range(4))
        if (
            type(kind) is not type
            or type(check) is not FunctionType
            or type(require) is not FunctionType
        ):
            raise RepositoryError("PAPER_NATIVE_FLAT_CANONICAL_SOURCE_REQUIRED")
        check_globals, require_globals = check.__globals__, require.__globals__
        if (
            vars(module) is not namespace
            or namespace.get("_NATIVE_FLAT_SOURCE_PORTS") is not ports
            or namespace.get("NativePaperFinancialSource") is not kind
            or namespace.get("_CHECK_SOURCE") is not check
            or namespace.get("_require_source_policy") is not require
            or constructor.__globals__ is not namespace
            or vars(kind).get("__init__") is not constructor
            or check_globals is not namespace
            or require_globals is not namespace
            or any(
                type(method) is not FunctionType
                or method.__globals__ is not namespace
                or vars(kind).get(name) is not method
                for name, method in methods
            )
        ):
            raise RepositoryError("PAPER_NATIVE_FLAT_CANONICAL_SOURCE_REQUIRED")

        for name, fn, code, globals_, closure, cells, defaults, kwdefaults in witness[3]:
            if (
                type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not globals_
                or fn.__closure__ is not closure
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                or namespace.get(name) is not fn
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(closure or (), cells, strict=True)
                )
            ):
                raise RepositoryError("PAPER_PROTECTION_SOURCE_RESOLVER_CHANGED")

    return _native_flat_ports_canonical


def _make_native_flat_declaration_factory(
    issued: list[tuple[_NativeFlatSourcePorts, dict[str, Any], FunctionType, tuple[Any, ...]]],
) -> Callable[[], _NativeFlatSourcePorts]:
    kind = _NATIVE_FLAT_PORTS_KIND

    def declare() -> _NativeFlatSourcePorts:
        module = sys.modules.get("trader.sys.service.paper_financial_source")
        if type(module) is not ModuleType:
            raise RepositoryError("PAPER_NATIVE_FLAT_SOURCE_MODULE_REQUIRED")
        namespace = vars(module)
        source, check, require = (
            namespace.get("NativePaperFinancialSource"),
            namespace.get("_CHECK_SOURCE"),
            namespace.get("_require_source_policy"),
        )
        if (
            "_NATIVE_FLAT_SOURCE_PORTS" in namespace
            or type(source) is not type
            or type(check) is not FunctionType
            or type(require) is not FunctionType
            or type(vars(source).get("__init__")) is not FunctionType
        ):
            raise RepositoryError("PAPER_NATIVE_FLAT_SOURCE_DECLARATION_REFUSED")
        result = tuple.__new__(
            kind,
            (
                source,
                check,
                require,
                tuple(
                    (name, method)
                    for name, method in vars(source).items()
                    if type(method) is FunctionType
                ),
                tuple(
                    (name, method, method.__code__, method.__globals__, True)
                    for name, method in vars(source).items()
                    if type(method) is FunctionType
                )
                + tuple(
                    (name, method, method.__code__, method.__globals__, False)
                    for name, method in namespace.items()
                    if type(method) is FunctionType and method.__globals__ is namespace
                ),
            ),
        )
        protection_roles = tuple(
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
            for name in (
                "_DECLARE_PROTECTION_SOURCE",
                "_protection_operation",
                "_primary_query_order",
                "_CHECK_SOURCE",
            )
            for fn in (cast("FunctionType", namespace[name]),)
        )
        issued.append((result, namespace, vars(source)["__init__"], protection_roles))
        return result

    return declare


def _complete_native_flat_source_declaration() -> tuple[
    Callable[[_NativeFlatSourcePorts], None], Callable[[], _NativeFlatSourcePorts]
]:
    """Complete the original two operations over one private module declaration list."""
    issued: list[tuple[_NativeFlatSourcePorts, dict[str, Any], FunctionType, tuple[Any, ...]]] = []
    canonical = _make_native_flat_ports_canonical(issued)
    declare = _make_native_flat_declaration_factory(issued)
    namespace = globals()
    for name in (
        "_make_native_flat_ports_canonical",
        "_make_native_flat_declaration_factory",
        "_complete_native_flat_source_declaration",
    ):
        del namespace[name]
    return canonical, declare


_native_flat_ports_canonical, _DECLARE_NATIVE_FLAT_SOURCE = (
    _complete_native_flat_source_declaration()
)
_NATIVE_FLAT_PORTS_CANONICAL = _native_flat_ports_canonical


def _make_native_operating_recovery_completion() -> tuple[
    Callable[[], object], Callable[[object], object]
]:
    """One fixed defining DATA module; never caller registration or a financial grant."""
    issued: list[
        tuple[object, dict[str, Any], tuple[Any, ...], tuple[Any, ...], tuple[Any, ...]]
    ] = []
    frame = _getframe
    if (
        type(frame) is not BuiltinFunctionType
        or frame.__name__ != "_getframe"
        or frame.__self__ is not sys
    ):
        raise RepositoryError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")

    def canonical(candidate: object) -> object:
        module = sys.modules.get("trader.sys.service.paper_recovery")
        if type(module) is not ModuleType or len(issued) != 1 or candidate is not issued[0][0]:
            raise RepositoryError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        result, namespace, classes, functions, members = issued[0]
        if (
            vars(module) is not namespace
            or namespace.get("_NATIVE_OPERATING_RECOVERY_COMPLETION") is not result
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
                        and tuple(value) == tuple(dict(layout).get("__slots__", ()))
                    )
                    for key, value in vars(kind).items()
                )
                for name, kind, mro, layout in classes
            )
        ):
            raise RepositoryError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        if any(
            (name is not None and namespace.get(name) is not fn)
            or fn.__code__ is not code
            or fn.__globals__ is not scope
            or fn.__closure__ is not closure
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), cells, strict=True)
            )
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not kwdefaults
            for name, fn, code, scope, closure, cells, defaults, kwdefaults in functions
        ) or any(slot.__get__(result, type(result)) is not original for slot, original in members):
            raise RepositoryError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        return result

    def declare() -> object:
        module = sys.modules.get("trader.sys.service.paper_recovery")
        caller = frame(1)
        if (
            type(module) is not ModuleType
            or issued
            or caller.f_globals is not vars(module)
            or caller.f_code.co_name != "<module>"
            or caller.f_code.co_filename != vars(module).get("__file__")
        ):
            raise RepositoryError("PAPER_RECOVERY_DEFINING_COMPLETION_REQUIRED_ONCE")
        namespace = vars(module)
        names = (
            "NativePaperRecoveryObservation",
            "NativePaperRecoveryCut",
            "NativePaperRecoveryOperations",
        )
        candidates = tuple(namespace.get(name) for name in names)
        helpers = (
            "_original_recovery_math",
            "_joined_flat_census",
            "_nonflat_covers",
            "_nonflat_primary_join",
            "_nonflat_open_cover",
            "_nonflat_positions",
            "_joined_nonflat_census",
            "_saved_income",
            "_flow_income",
            "_income",
            "recovery_book_facts",
            "prepare_operating_recovery",
        )
        if (
            "_NATIVE_OPERATING_RECOVERY_COMPLETION" in namespace
            or any(
                type(kind) is not type or kind.__module__ != "trader.sys.service.paper_recovery"
                for kind in candidates
            )
            or any(
                type(namespace.get(name)) is not FunctionType
                or namespace[name].__globals__ is not namespace
                for name in helpers
            )
        ):
            raise RepositoryError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
        kinds = cast("tuple[type[Any], ...]", candidates)
        classes = tuple(
            (name, kind, kind.__mro__, tuple(vars(kind).items()))
            for name, kind in zip(names, kinds, strict=True)
        )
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
                *((name, namespace[name]) for name in helpers),
                *(
                    (None, fn)
                    for kind in kinds
                    for fn in vars(kind).values()
                    if type(fn) is FunctionType
                ),
            )
        )
        observation, cut, operations = kinds
        fields = tuple(vars(cut)["__annotations__"])
        observation_fields = tuple(vars(observation)["__annotations__"])
        if any(
            type(slot) is not MemberDescriptorType
            or slot.__objclass__ is not kind
            or slot.__name__ != name
            for kind in kinds
            for name in vars(kind)["__annotations__"]
            for slot in (vars(kind).get(name),)
        ):
            raise RepositoryError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")

        def check(value: object) -> None:
            canonical(result)
            if type(value) is not cut:
                raise RepositoryError("PAPER_RECOVERY_ISSUED_CUT_REQUIRED")
            # Canonical class/slot/hash checks dominate every field and any
            # later Source dictionary lookup. DATA still does not issue a cut.

        result = operations(
            observation,
            cut,
            namespace["prepare_operating_recovery"],
            check,
            fields,
            observation_fields,
        )
        members = tuple(
            (vars(operations)[name], value)
            for name, value in zip(
                vars(operations)["__annotations__"],
                (
                    observation,
                    cut,
                    namespace["prepare_operating_recovery"],
                    check,
                    fields,
                    observation_fields,
                ),
                strict=True,
            )
        )
        functions = (
            *functions,
            (
                None,
                check,
                check.__code__,
                check.__globals__,
                check.__closure__,
                tuple(cell.cell_contents for cell in check.__closure__ or ()),
                check.__defaults__,
                check.__kwdefaults__,
            ),
        )
        issued.append((result, namespace, classes, functions, members))
        return result

    return declare, canonical


_DECLARE_NATIVE_OPERATING_RECOVERY, _NATIVE_OPERATING_RECOVERY_CANONICAL = (
    _make_native_operating_recovery_completion()
)
del _make_native_operating_recovery_completion


def _native_flat_source_ports(
    source: object, policy: PaperFinancialPolicy
) -> _NativeFlatSourcePorts:
    # The canonical trusted loaded module is only an address to its closed
    # original constructor registry; there is no type/callback registration.
    module = sys.modules.get("trader.sys.service.paper_financial_source")
    ports = None if module is None else vars(module).get("_NATIVE_FLAT_SOURCE_PORTS")
    if type(ports) is not _NATIVE_FLAT_PORTS_KIND:
        raise RepositoryError("PAPER_NATIVE_FLAT_CLOSED_SOURCE_REQUIRED")
    _NATIVE_FLAT_PORTS_CANONICAL(ports)
    if type(source) is not tuple.__getitem__(ports, 0):
        raise RepositoryError("PAPER_NATIVE_FLAT_CLOSED_SOURCE_REQUIRED")
    tuple.__getitem__(ports, 1)(source)
    tuple.__getitem__(ports, 2)(source, policy)
    return ports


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


def _make_primary_unknown_reservation() -> tuple[  # noqa: C901 -- One finite original supplier/schema/primitive closure, never caller registration.
    Callable[[], None], Callable[[ReservationLedger, DispatchRecord, OrderRecord], bool]
]:
    """Close the exact H1 supplier and phase schema before any final-census getter."""
    paper_scope = globals()
    kind_of, fields_of, any_true, dict_of, paired = type, vars, any, dict, zip
    list_kind, module_kind, error_kind, tuple_of = list, ModuleType, RepositoryError, tuple
    mapping_get = dict.get
    absent = object()
    system, modules = sys, sys.modules
    original, item_kind, phase_kind = _primary_reservation, ReservationItem, ReservationPhase
    native_scope = original.__globals__
    module = mapping_get(modules, "trader_domain.risk_reservations")
    if kind_of(module) is not module_kind:
        raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_RESERVATION_SUPPLIER_REQUIRED")
    scope = fields_of(module)
    if (
        mapping_get(scope, "ReservationItem") is not item_kind
        or mapping_get(scope, "ReservationPhase") is not phase_kind
    ):
        raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_RESERVATION_SUPPLIER_REQUIRED")
    phase = fields_of(item_kind)["phase"]
    if kind_of(phase) is not property or kind_of(phase.fget) is not FunctionType:
        raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_RESERVATION_SUPPLIER_REQUIRED")
    getter, unknown = phase.fget, phase_kind.UNKNOWN
    lookup_aliases = tuple(
        (name, mapping_get(paper_scope, name, absent))
        for name in (
            "globals",
            "type",
            "vars",
            "any",
            "dict",
            "zip",
            "list",
            "tuple",
            "sys",
            "RepositoryError",
            "FunctionType",
        )
    )
    native_builtins = native_scope["__builtins__"]
    if kind_of(native_builtins) is dict_of:
        builtin_scope = native_builtins
    elif kind_of(native_builtins) is module_kind:
        builtin_scope = fields_of(native_builtins)
    else:
        raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_RESERVATION_SUPPLIER_REQUIRED")
    native_operands = tuple(
        (name, mapping_get(native_scope, name, absent), mapping_get(builtin_scope, name, absent))
        for name in (
            "_primary_reservation",
            "Fraction",
            "RiskBook",
            "tuple",
            "len",
            "InvalidCommit",
        )
    )
    bindings = tuple((name, value) for name, value in scope.items() if not name.startswith("__"))
    classes = tuple(
        (
            kind,
            kind.__mro__,
            tuple(fields_of(kind).items()),
            tuple(fields_of(kind).get("__slots__", ())),
        )
        for kind in (item_kind, phase_kind)
    )
    functions = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in (
            original,
            getter,
            *(
                fn
                for fn in scope.values()
                if kind_of(fn) is FunctionType and fn.__globals__ is scope
            ),
        )
    )

    def authenticate() -> None:
        if (
            mapping_get(paper_scope, "_primary_reservation") is not original
            or mapping_get(paper_scope, "_primary_reservation_originals") is not authenticate
            or mapping_get(paper_scope, "_primary_unknown_reservation") is not supplied
            or mapping_get(paper_scope, "ReservationItem") is not item_kind
            or mapping_get(paper_scope, "ReservationPhase") is not phase_kind
            or any_true(
                mapping_get(paper_scope, name, absent) is not value
                for name, value in lookup_aliases
            )
            or mapping_get(fields_of(system), "modules") is not modules
            or mapping_get(modules, "trader_domain.risk_reservations") is not module
            or kind_of(module) is not module_kind
            or fields_of(module) is not scope
            or mapping_get(native_scope, "__builtins__") is not native_builtins
            or any_true(
                mapping_get(native_scope, name, absent) is not value
                or mapping_get(builtin_scope, name, absent) is not builtin
                for name, value, builtin in native_operands
            )
            or any_true(mapping_get(scope, name) is not value for name, value in bindings)
        ):
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_RESERVATION_SUPPLIER_REQUIRED")
        for kind, mro, layout, slots in classes:
            actual, expected = fields_of(kind), dict_of(layout)
            cache = actual.get("__slotnames__", absent)
            if (
                kind.__mro__ != mro
                or (
                    cache is not absent
                    and (kind_of(cache) is not list_kind or tuple_of(cache) != slots)
                )
                or any_true(actual.get(name) is not value for name, value in layout)
                or any_true(
                    name not in expected
                    and not (
                        name == "__slotnames__"
                        and kind_of(value) is list_kind
                        and tuple_of(value) == slots
                    )
                    for name, value in actual.items()
                )
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_RESERVATION_SUPPLIER_REQUIRED")
        for fn, code, namespace, closure, cells, defaults, keywords in functions:
            if (
                fn.__code__ is not code
                or fn.__globals__ is not namespace
                or fn.__closure__ is not closure
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or any_true(
                    cell.cell_contents is not value
                    for cell, value in paired(closure or (), cells, strict=True)
                )
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_RESERVATION_SUPPLIER_REQUIRED")

    def supplied(ledger: ReservationLedger, record: DispatchRecord, order: OrderRecord) -> bool:
        authenticate()
        item = original(ledger, record, order)
        if kind_of(item) is not item_kind:
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_RESERVATION_SUPPLIER_REQUIRED")
        return getter(item) is unknown

    return authenticate, supplied


_primary_reservation_originals, _primary_unknown_reservation = _make_primary_unknown_reservation()


def _make_primary_stage_census() -> Callable[
    ..., tuple[tuple[PaperPrimaryEffectDebt, ...], tuple[DispatchKey, ...]]
]:
    """One defining method closure, not caller registration or a borrowed resolver."""
    authenticate, supplied = _primary_reservation_originals, _primary_unknown_reservation
    kind_of, paired, any_true, error_kind, function_kind = (
        type,
        zip,
        any,
        RepositoryError,
        FunctionType,
    )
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
        for fn in (authenticate, supplied)
    )

    def _native_primary_stage_debts(
        self: PaperRepository, writer: WriterConnection, *, deadline_ns: int
    ) -> tuple[tuple[PaperPrimaryEffectDebt, ...], tuple[DispatchKey, ...]]:
        for fn, code, scope, closure, cells, defaults, keywords in roles:
            if (
                kind_of(fn) is not function_kind
                or fn.__code__ is not code
                or fn.__globals__ is not scope
                or fn.__closure__ is not closure
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or any_true(
                    cell.cell_contents is not value
                    for cell, value in paired(closure or (), cells, strict=True)
                )
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_RESERVATION_SUPPLIER_REQUIRED")
        authenticate()
        if writer.transaction_active:
            raise RepositoryConflictError("PAPER_PRIMARY_STAGE_ORIGINAL_COMMITTED_READER_REQUIRED")
        with writer.read_budget(self._primary_read_check(writer, deadline_ns)):
            self._sync(writer, self._financial_scopes)
            journal, current = self._risk, self._risk_publication
            repository = self._native_owner
            if journal is None or current is None or repository is None:
                raise AuditIntegrityError("PAPER_PRIMARY_STAGE_NATIVE_HISTORY_REQUIRED")
            machine = repository.machine_snapshot()
            root = repository._capture_root()  # noqa: SLF001 -- Actual original final census root, never caller DATA.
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
                if supplied(root.books[RiskBook.PAPER].ledger, record, order):
                    unknown.append(key)
            writer.check_read_budget()
            return journal.primary_effects_pending(writer, current), tuple(unknown)

    return _native_primary_stage_debts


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
        self._financial_cut: PaperFinancialCut | None = None
        self._financial_saved: PaperSaved | None = None
        self._unpublished: dict[int, PaperSaved] = {}
        self._known: dict[str, _Known] = {}
        self._risk: PaperRiskRepository | None = None
        self._risk_publication: PaperRiskPublication | None = None
        self._configuration_publication: PaperConfigurationPublication | None = None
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
        self._native_flat_reads: weakref.WeakKeyDictionary[
            _NativeFlatHistory, tuple[weakref.ReferenceType[WriterConnection], bytes]
        ] = weakref.WeakKeyDictionary()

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
                    snapshot = _NativeFlatHistory(
                        self._financial_scopes, latest, self._financial_cut, risk, fingerprint
                    )
                    self._native_flat_reads[snapshot] = (
                        weakref.ref(writer),
                        _native_flat_history_bytes(snapshot),
                    )
                    return snapshot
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
        """Authenticate the actual read AND recheck its physical predecessor."""
        issued = (
            self._native_flat_reads.get(snapshot) if type(snapshot) is _NativeFlatHistory else None
        )
        if (
            issued is None
            or issued[0]() is not writer
            or not self.owner.audit_connection_is_owned(writer)
            or snapshot.scopes != self._financial_scopes
            or issued[1] != _native_flat_history_bytes(snapshot)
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
        _native_system_return_owner(self)
        _journal_repository_definition(repository)
        backend = self._native_backend
        if type(backend) is not NativePaperBackend:
            raise RepositoryError("PAPER_NATIVE_RESTORE_BACKEND_REQUIRED")
        NativePaperBackend.check_metadata(backend)
        if (
            self._native_owner is not repository
            or repository._store is not backend  # noqa: SLF001 -- Original same-owner restore join, no DATA authority.
            or backend._source is not self  # noqa: SLF001 -- Original same-owner restore join, no DATA authority.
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
            or repository._source != source  # noqa: SLF001 -- Original same-owner restore join, no DATA authority.
            or repository._digest != digest  # noqa: SLF001 -- Original same-owner restore join, no DATA authority.
            # JOIN-COMPARES-VALIDATED-BYTES-20261122: raw is the fully validated snapshot; equal
            # bytes need no second decode (measured 1075 ms per join, DIAG-SERVICE3-77a980c4-B).
            or paper_root_bytes(repository._root) != raw  # noqa: SLF001 -- Original same-owner restore join, no DATA authority.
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
        _native_system_return_owner(self)
        _journal_repository_definition(repository)
        backend = self._native_backend
        if type(backend) is not NativePaperBackend:
            raise RepositoryConflictError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
        NativePaperBackend.check_metadata(backend)
        if (
            self._native_owner is not repository
            or repository._store is not backend  # noqa: SLF001 -- Exact original physical owner, never a supplied STATE grant.
            or backend._source is not self  # noqa: SLF001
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
            or repository._digest != digest  # noqa: SLF001 -- Original graph SHA and publication ID remain separate.
            or repository._source != history.risk  # noqa: SLF001
            or encode_financial(cut) != encode_financial(history.financial)
            or any(
                (chain := self._chains.get(_scope(scope))) is None or chain.latest is not saved
                for scope, saved in zip(history.scopes, history.latest, strict=True)
            )
        ):
            raise RepositoryConflictError("PAPER_RECOVERY_CURRENT_COMPLETE_JOIN_REQUIRED")
        self._check_native_flat_history(history, writer)

    def native_binding(self) -> NativePaperBackend:
        """Issue only the original repository methods over this same paper.db owner."""
        self._verify_native_owner()
        if self._native_backend is None:
            methods = (
                self.restore_native_risk,
                self._publish_native_decision,
                self._bind_native_owner,
                self._verify_native_owner,
                self._current_native_work,
                self._capture_native_work,
                self._verify_native_commit,
                self._retire_native_commit,
                self._verify_native_return,
                self._configuration_read_observation,
            )
            originals = (
                PaperRepository.restore_native_risk,
                PaperRepository._publish_native_decision,
                PaperRepository._bind_native_owner,
                PaperRepository._verify_native_owner,
                PaperRepository._current_native_work,
                PaperRepository._capture_native_work,
                PaperRepository._verify_native_commit,
                PaperRepository._retire_native_commit,
                PaperRepository._verify_native_return,
                PaperRepository._configuration_read_observation,
            )
            if any(
                not native_method_matches(op, self, original)
                for op, original in zip(methods, originals, strict=True)
            ):
                raise RepositoryError("PAPER_NATIVE_ORIGINAL_METHOD_REQUIRED")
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
            or not native_method_matches(self.owner.call, self.owner, WriterThread.call)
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
            or repository._store is not backend  # noqa: SLF001 -- Exact original native owner/work custody.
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
                or journal.current_digest(writer) != repository._digest  # noqa: SLF001 -- Original actual work/receipt and failure-retirement boundary.
                or journal.capture_source(writer, cut) != repository._source  # noqa: SLF001 -- Original actual work/receipt and failure-retirement boundary.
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
                or self._configuration_returns.get(work) is not work._physical_result  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            ):
                raise RepositoryConflictError("PAPER_CONFIGURATION_CURRENT_RETURN_REQUIRED")
            return
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner  # noqa: SLF001 -- Exact original native owner/work custody.
            or work._backend is not self._native_backend  # noqa: SLF001 -- Exact original native owner/work custody.
            or work._publication is not self._risk_publication  # noqa: SLF001 -- Exact original native owner/work custody.
            or work._cut is not self._financial_cut  # noqa: SLF001 -- Exact original native owner/work custody.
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
            _system_receipt_originals()
            if type(work) is not NativePaperWork:
                raise RepositoryError("PAPER_NATIVE_SYSTEM_ACTUAL_FULL_RECEIPT_REQUIRED")
            native_paper_system_commit_type().check(receipt, work)
            if (
                type(self) is not PaperRepository
                or type(work) is not NativePaperWork
                or self._native_commits.get(work) is not receipt
                or receipt.work is not work
                or receipt.capture is not work._capture  # noqa: SLF001 -- Registered exact actual work, independent of observer lifetime.
                or receipt.capture.backend._source is not self  # noqa: SLF001
                or receipt.writer is not receipt.capture.backend._writer  # noqa: SLF001
                or receipt.capture.registry.get(work) is not receipt.capture
                or self._native_machine_commits.get(work, (None, None))[0] is not receipt
                or self._native_machine_commits.get(work, (None, None))[1] is not receipt.machine
                or work._machine_snapshot is not receipt.machine  # noqa: SLF001
                or receipt.machine.risk_digest != receipt.digest
                or (source_commit := self._native_journal_sources.get(work)) is None
                or source_commit[0] is not receipt.source
                or (receipt.source is None) != (source_commit[1] is not None)
            ):
                raise RepositoryError("PAPER_NATIVE_SYSTEM_ACTUAL_FULL_RECEIPT_REQUIRED")
            return
        if type(receipt) is NativePaperJournalPhysicalCommit:
            _journal_receipt_originals()
            if (
                type(self) is not PaperRepository
                or type(work) is not NativePaperWork
                or self._native_commits.get(work) is not receipt
                or receipt.work is not work
                or receipt.capture is not work._capture  # noqa: SLF001 -- Registered exact actual work, independent of observer lifetime.
                or receipt.capture.backend._source is not self  # noqa: SLF001
                or receipt.writer is not receipt.capture.backend._writer  # noqa: SLF001
                or receipt.capture.registry.get(work) is not receipt.capture
                or self._native_machine_commits.get(work, (None, None))[0] is not receipt
                or self._native_machine_commits.get(work, (None, None))[1] is not receipt.machine
                or work._machine_snapshot is not receipt.machine  # noqa: SLF001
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
            or receipt.capture.backend._source is not self  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or receipt.writer is not receipt.capture.backend._writer  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or receipt.capture.registry.get(work) is not receipt.capture
            or self._native_machine_commits.get(work, (None, None))[0] is not receipt
            or self._native_machine_commits.get(work, (None, None))[1] is not work._machine_snapshot  # noqa: SLF001 -- Actual registered FULL checkpoint identity.
            or receipt.calculation.step is None
            or receipt.digest != sha256(receipt.calculation.step).hexdigest()
        ):
            raise RepositoryError("PAPER_NATIVE_ACTUAL_FULL_REGISTRY_RECEIPT_REQUIRED")

    def _configuration_read_observation(self, work: NativePaperWork) -> object | None:
        """Original returned read's cfg scope, or no cfg availability; never SQL here."""
        self._current_native_work(work)
        result = work._physical_result  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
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
            work._issued()  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            if result.work is not work or result.capture is not work._capture:  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                raise RepositoryError("PAPER_CONFIGURATION_ACTUAL_WRITER_RETURN_REQUIRED")
            return
        if (
            type(self) is not PaperRepository
            or type(work) is not NativePaperWork
            or self._native_returns.get(work) is not result
            or work._capture.owner._works.get(work) is not work._capture  # noqa: SLF001 -- Original issued work/Store receipt custody.
            or work._capture.backend._source is not self  # noqa: SLF001 -- Original issued work/Store receipt custody.
        ):
            raise RepositoryError("PAPER_NATIVE_ACTUAL_WRITER_RETURN_REQUIRED")
        _PAPER_SYSTEM_RETURN(_native_system_return_owner(self), work, result)
        if (
            type(result) is PaperDecisionCalculation
            and result.after is None
            and (
                work._publication is not self._risk_publication  # noqa: SLF001 -- Actual original no-FULL return publication.
                or work._cut is not self._financial_cut  # noqa: SLF001 -- Actual original no-FULL return financial cut.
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
            if checkpoint is None or work._machine_snapshot is not checkpoint:  # noqa: SLF001 -- Actual native return registry, not a supplied field alone.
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
        if work._kind is not NativePaperWorkKind.SYSTEM:  # noqa: SLF001 -- Existing actual work registry selected this return.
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
                if not work._accounted:  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                    raise RepositoryError("PAPER_CONFIGURATION_ACCOUNTING_REQUIRED")
                del self._configuration_commits[work]
            self._configuration_returns.pop(work, None)
            self._configuration_current.discard(work)
            return
        if type(work) is not NativePaperWork:
            raise RepositoryError("PAPER_NATIVE_ORIGINAL_WORK_REQUIRED")
        if receipt is not None:
            self._verify_native_commit(work, receipt)
            if work._accounted_root is None:  # noqa: SLF001 -- Original issued work/Store receipt custody.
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
            or receipt._seal is not _CONFIGURATION_COMMIT_SEAL  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or receipt.work is not work
            or receipt.capture is not work._capture  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or receipt.capture.registry.get(work) is not receipt.capture
            or receipt.capture.backend is not work._backend  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or receipt.writer is not work._backend._writer  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or receipt.record is not witness[3]
            or receipt.record.raw is not witness[1]
            or receipt.digest != witness[2]
        ):
            raise RepositoryError("PAPER_CONFIGURATION_ACTUAL_FULL_REGISTRY_REQUIRED")

    def _publish_native_configuration(  # noqa: PLR0915 -- Concrete original owner/closed work boundary; original algorithms retained.
        self, work: NativePaperConfigurationWork
    ) -> NativePaperConfigurationResult:
        if (
            work._owner is not self._native_owner  # noqa: SLF001 -- Exact actual registered owner before any Writer observation.
            or work._backend is not self._native_backend  # noqa: SLF001 -- Same backend that issued the original work.
        ):
            raise RepositoryError("PAPER_CONFIGURATION_ORIGINAL_OWNER_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        configured = work._configuration  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        deadline = work._capture.deadline_ns  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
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
                or journal.current_digest(writer) != work._owner._digest  # noqa: SLF001 -- Exact original native owner/work custody.
            ):
                raise RepositoryConflictError("PAPER_CONFIGURATION_CURRENT_ROOT_CHANGED")
            if previous is not None:
                activation = previous.activation()
                record = _NativeConfigurationRecord(
                    native_paper_configuration_bytes(activation),
                    previous.event_id,
                    activation,
                )
                configured._match_record(record)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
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
                configured._match_record(_NativeConfigurationRecord(raw, "0" * 64, activation))  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                work.check(caller=False)
                publication_id = journal.publish_configuration_pending(
                    writer, value, cut, financial.policy
                )
            record = _NativeConfigurationRecord(raw, publication_id, activation)
            receipt = _issue_native_configuration_commit(work, record, owner)
            self._configuration_commits[work] = (receipt, raw, receipt.digest, record)
            work._physical_commit = receipt  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            configured._account_physical(work, receipt)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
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
        work._physical_result = result  # noqa: SLF001 -- Exact original native owner/work custody.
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
            or work._owner is not self._native_owner  # noqa: SLF001 -- Exact same original owner before any effect.
            or work._backend is not self._native_backend  # noqa: SLF001
            or work._kind is not NativePaperWorkKind.JOURNAL  # noqa: SLF001
        ):
            raise RepositoryConflictError("PAPER_JOURNAL_ORIGINAL_WORK_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        captured = _check_native_paper_journal(work._capture.journal, caller=False)  # noqa: SLF001 -- Actual actor/Task loan before Writer queue.
        if type(captured) is _NativePaperQueryInput:
            backend = self._native_backend
            if type(backend) is not NativePaperBackend:
                raise RepositoryError("PAPER_PRIMARY_ORIGINAL_BACKEND_REQUIRED")
            NativePaperBackend.check_metadata(backend)
            for name, _original, _code, _globals, bound in backend._issuer.economic:  # noqa: SLF001 -- Fixed original issuer methods, not dynamic publisher authority.
                if name == "_publish_native_primary_query" and bound:
                    break
            else:
                raise RepositoryError("PAPER_PRIMARY_ORIGINAL_QUERY_PUBLISHER_REQUIRED")
            query_result: PaperObservedCalculation = _original(self, work, captured)
            return query_result
        if type(captured) is _NativePaperObservedInput:
            backend = self._native_backend
            if type(backend) is not NativePaperBackend:
                raise RepositoryError("PAPER_PRIMARY_ORIGINAL_BACKEND_REQUIRED")
            NativePaperBackend.check_metadata(backend)
            original = next(
                method
                for name, method, _code, _globals, bound in backend._issuer.economic  # noqa: SLF001 -- Actual completed defining role before binding.
                if name == "_publish_native_primary_observed" and bound
            )
            return cast("PaperObservedCalculation", original(self, work, captured))
        captured = cast("_NativePaperJournalInput", captured)
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        configured = work._owner.paper_configuration(RiskBook.PAPER)  # noqa: SLF001 -- Actual currently bound native configuration, never a settings DTO.
        deadline = work._deadline_ns  # noqa: SLF001 -- Once-armed original observation/send minimum.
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
            digest = work._capture.risk_digest  # noqa: SLF001 -- Original immutable predecessor, never observer state.
            machine = self._capture_machine_pending(writer, digest)
            if (
                machine != captured.machine
                or current.event_id != captured.machine.publication_id
                or captured.repository is not work._owner  # noqa: SLF001 -- Original actual work owner join.
                or captured.root is not work._before  # noqa: SLF001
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
                work._publication, work._cut = current, cut  # noqa: SLF001 -- Actual original same-Writer no-effect observation.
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
                issuer = work._capture.backend._issuer  # noqa: SLF001 -- Actual completed work/backend, authenticated in physical mode after FULL.
                issuer.canonical(current=False)
                for name, _capture_source, _code, _globals, _bound in issuer.economic:
                    if name == "_native_journal_source":
                        break
                else:
                    raise RepositoryError("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve the actual post-FULL refusal through committed accounting.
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
                post_source = _capture_source(self, journal, writer, post_cut)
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
            work._machine_snapshot = checkpoint  # noqa: SLF001 -- Registry authenticates actual post-FULL machine.
            work._physical_commit = receipt  # noqa: SLF001
            _account_native_paper_journal(work._owner, work, receipt)  # noqa: SLF001 -- Original accounting consumes Store-registered source or preserved post-FULL error.
            if post_error is not None:
                raise post_error
            work._publication, work._cut = self._risk_publication, self._financial_cut  # noqa: SLF001
            return calculated

        result = owner.call(publish)
        self._native_returns[work] = result
        work._physical_result = result  # noqa: SLF001 -- Original Writer callback actually returned.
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
            root, machine = repository._capture_root(), repository.machine_snapshot()  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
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
                or source != repository._source  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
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
        NativePaperBackend.check_metadata(backend)
        issuer = backend._issuer  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
        issuer.canonical(current=False)
        for name, _capture, _code, _globals, _bound in issuer.economic:
            if name == "_native_journal_source":
                break
        else:
            raise RepositoryError("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")
        source: NativePaperSourceV2 = _capture(self, journal, writer, cut)
        return source

    _native_primary_stage_debts = _make_primary_stage_census()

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

    def _publish_native_primary_query(  # noqa: C901, PLR0915 -- One original Writer FULL and physical-result accounting boundary.
        self,
        work: NativePaperWork,
        captured: _NativePaperQueryInput,
    ) -> PaperObservedCalculation:
        """Same owned Writer FULL for one authenticated QUERY, without a venue write."""
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
            or work._backend is not self._native_backend  # noqa: SLF001 -- Same original NativeWork/issuer custody.
            or work._kind is not NativePaperWorkKind.JOURNAL  # noqa: SLF001 -- Same original NativeWork kind.
        ):
            raise RepositoryConflictError("PAPER_JOURNAL_ORIGINAL_WORK_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        _check_native_paper_journal(work._capture.journal, caller=False)  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        disposition = _native_query_disposition_writer(work, captured)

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
                digest = work._capture.risk_digest  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
                machine = self._capture_machine_pending(writer, digest)
                served = self._primary_query_saved(
                    writer, {"plan_origin_json": captured.origin_json}
                )
                if (
                    machine != captured.machine
                    or current.event_id != captured.machine.publication_id
                    or captured.repository is not work._owner  # noqa: SLF001 -- Same original NativeWork owner.
                    or captured.root is not work._before  # noqa: SLF001 -- Same original NativeWork predecessor.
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
                                or captured.repository._source != captured.source_before  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
                            ):
                                raise RepositoryConflictError(  # noqa: TRY301 -- Preserve original FULL/post-FULL failure and physical accounting.
                                    "PAPER_PRIMARY_QUERY_CAPTURE_CHANGED_BEFORE_EFFECT"
                                )
                            journal._check_primary_query(writer, value, captured.served)  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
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
                    except (
                        BaseException
                    ) as body_error:  # Keep the exact FULL-body exception for rollback identity.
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
                issuer = work._capture.backend._issuer  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
                issuer.canonical(current=False)
                for name, _capture_source, _code, _globals, _bound in issuer.economic:
                    if name == "_native_journal_source":
                        break
                else:
                    raise RepositoryError(  # noqa: TRY301 -- Preserve actual post-FULL supplier refusal for physical accounting.
                        "PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED"
                    )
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
                    post_source = _capture_source(self, journal, writer, post_cut)
            except BaseException as failure:  # noqa: BLE001 -- Preserve the actual post-FULL error while accounting the real commit.
                post_error = failure
            receipt = _issue_native_paper_journal_commit(
                work, calculated, owner, publication_id, checkpoint, source=post_source
            )
            self._native_commits[work] = receipt
            self._native_machine_commits[work] = receipt, checkpoint
            self._native_journal_sources[work] = post_source, post_error
            work._machine_snapshot, work._physical_commit = checkpoint, receipt  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
            with disposition.lock:
                disposition.markers += ("RECEIPT",)
            _account_native_paper_journal(work._owner, work, receipt)  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
            if post_error is not None:
                raise post_error
            work._publication, work._cut = self._risk_publication, self._financial_cut  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
            return calculated

        result = owner.call(publish)
        self._native_returns[work] = result
        work._physical_result = result  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
        return result

    def _publish_native_primary_observed(  # noqa: C901, PLR0915 -- Preserve original observed FULL, source capture and failure accounting together.
        self, work: NativePaperWork, captured: _NativePaperObservedInput
    ) -> PaperObservedCalculation:
        """One actual received PRIMARY event, original E2/H1/effect progress in FULL."""
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner  # noqa: SLF001 -- Exact same original owner before any effect.
            or work._backend is not self._native_backend  # noqa: SLF001
            or work._kind is not NativePaperWorkKind.JOURNAL  # noqa: SLF001
        ):
            raise RepositoryConflictError("PAPER_JOURNAL_ORIGINAL_WORK_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        _check_native_paper_journal(work._capture.journal, caller=False)  # noqa: SLF001 -- Actual retained Source capture, not Engine impersonation.
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        source_owner, source_methods = _native_economic_source_for(self)
        if source_owner is None:
            raise RepositoryError("PAPER_PRIMARY_ACTUAL_ACCOUNT_SOURCE_REQUIRED")
        observed_saved = source_methods["primary_observation_saved"](
            source_owner, captured.reception
        )

        def publish(writer: WriterConnection) -> PaperObservedCalculation:
            if writer.transaction_active or not owner.audit_connection_is_owned(writer):
                raise RepositoryError("PAPER_JOURNAL_ORIGINAL_COMMITTED_WRITER_REQUIRED")
            self._sync(writer, self._financial_scopes)
            before = self._fingerprint(writer)
            journal, current, cut = self._risk, self._risk_publication, self._financial_cut
            if journal is None or current is None or cut is None:
                raise RepositoryError("PAPER_JOURNAL_CURRENT_PUBLICATION_REQUIRED")
            digest = work._capture.risk_digest  # noqa: SLF001 -- Original immutable predecessor, never observer state.
            machine = self._capture_machine_pending(writer, digest)
            if (
                machine != captured.machine
                or current.event_id != captured.machine.publication_id
                or captured.repository is not work._owner  # noqa: SLF001 -- Original actual work owner join.
                or captured.root is not work._before  # noqa: SLF001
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
                    economic_saved=self._financial_saved,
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
            self._trust = None
            try:
                issuer = work._capture.backend._issuer  # noqa: SLF001 -- Actual completed work/backend, authenticated in physical mode after FULL.
                issuer.canonical(current=False)
                for name, _capture_source, _code, _globals, _bound in issuer.economic:
                    if name == "_native_journal_source":
                        break
                else:
                    raise RepositoryError("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve the actual post-FULL refusal through committed accounting.
                self._sync(writer, self._financial_scopes)
                post_cut = self._financial_cut
                if post_cut is None:
                    raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve this exact post-FULL error until committed accounting finishes.
                post_source = _capture_source(self, journal, writer, post_cut)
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
            work._machine_snapshot = checkpoint  # noqa: SLF001 -- Registry authenticates actual post-FULL machine.
            work._physical_commit = receipt  # noqa: SLF001
            _account_native_paper_journal(work._owner, work, receipt)  # noqa: SLF001 -- Original accounting consumes Store-registered source or preserved post-FULL error.
            if post_error is not None:
                raise post_error
            work._publication, work._cut = self._risk_publication, self._financial_cut  # noqa: SLF001
            return calculated

        result = owner.call(publish)
        self._native_returns[work] = result
        work._physical_result = result  # noqa: SLF001 -- Original Writer callback actually returned.
        return result

    def _publish_native_system(self, work: NativePaperWork) -> PaperSystemCalculation:  # noqa: C901, PLR0915 -- Keep actual same-Writer/FULL/receipt boundary together.
        """Actual no-order SYSTEM TX1/TX2/O2 in the same original paper.db FULL."""
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner  # noqa: SLF001 -- Exact same original owner before any effect.
            or work._backend is not self._native_backend  # noqa: SLF001
            or work._kind is not NativePaperWorkKind.SYSTEM  # noqa: SLF001
        ):
            raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_WORK_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        captured = _check_native_paper_system(work._capture.system, caller=False)  # noqa: SLF001 -- Actual actor/Task loan before Writer queue.
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        configured = work._owner.paper_configuration(RiskBook.PAPER)  # noqa: SLF001 -- Actual currently bound native configuration, never a settings DTO.
        deadline = work._deadline_ns  # noqa: SLF001 -- Once-armed original observation/send minimum.
        sending = captured.phase is NativePaperSystemPhase.TX2
        if sending:
            if type(configured) is not NativePaperConfigurationOwner or deadline is None:
                raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_SEND_CONFIGURATION_REQUIRED")
            configured.check_generation(deadline_ns=deadline)

        def publish(writer: WriterConnection) -> PaperSystemCalculation:  # noqa: C901, PLR0912, PLR0915 -- Preserve original SYSTEM/FULL body plus protection-only physical read budgets.
            if writer.transaction_active or not owner.audit_connection_is_owned(writer):
                raise RepositoryError("PAPER_SYSTEM_ORIGINAL_COMMITTED_WRITER_REQUIRED")
            import time as _diag_time  # noqa: PLC0415 -- DIAG (temporary, to be reverted)

            _diag_t = [("start", _diag_time.perf_counter())]
            if _protection_store_operation("system_origin_is_protection")(captured.origin_json):
                with writer.read_budget(
                    _protection_store_operation("read_check")(self, writer, captured.deadline_ns)
                ):
                    self._sync(writer, self._financial_scopes)
            else:
                self._sync(writer, self._financial_scopes)
            _diag_t.append(("pre_sync", _diag_time.perf_counter()))
            before = self._fingerprint(writer)
            trusted = self._trust
            journal, current, cut = self._risk, self._risk_publication, self._financial_cut
            if journal is None or current is None or cut is None:
                raise RepositoryError("PAPER_SYSTEM_CURRENT_PUBLICATION_REQUIRED")
            digest = work._capture.risk_digest  # noqa: SLF001 -- Original immutable predecessor, never observer state.
            machine = self._capture_machine_pending(writer, digest)
            if (
                machine != captured.machine
                or current.event_id != captured.machine.publication_id
                or captured.repository is not work._owner  # noqa: SLF001 -- Original actual work owner join.
                or captured.root is not work._before  # noqa: SLF001
            ):
                raise RepositoryConflictError("PAPER_SYSTEM_MACHINE_PREDECESSOR_CHANGED")
            source = journal.capture_source(writer, cut)
            if (
                source.risk_revision != captured.root.books[RiskBook.PAPER].revision
                or source.risk_audit_head != captured.root.head
                or source.reservation_ledger != captured.root.books[RiskBook.PAPER].ledger
            ):
                raise RepositoryConflictError("PAPER_SYSTEM_FINANCIAL_PREDECESSOR_CHANGED")
            _diag_t.append(("machine_and_source", _diag_time.perf_counter()))
            calculated = prepare_native_paper_system(captured, machine, parent=digest)
            _diag_t.append(("prepare_system", _diag_time.perf_counter()))
            if not calculated.applied:
                print(  # noqa: T201 -- DIAG (temporary, to be reverted)
                    "DIAG_SYSTEM_PUBLISH_MS",
                    {
                        "phase": str(captured.phase),
                        "no_effect": True,
                        **{
                            name: round((at - _diag_t[i][1]) * 1000, 1)
                            for i, (name, at) in enumerate(_diag_t[1:])
                        },
                    },
                    flush=True,
                )
            if (
                type(calculated) is not native_paper_system_calculation_type()
                or calculated.before is not captured.root
                or object.__getattribute__(calculated, "after") is not None
                or object.__getattribute__(calculated, "step") is not None
                or calculated.record is not captured.record
                or calculated.phase is not captured.phase
                or calculated.evidence is not captured.evidence
            ):
                raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_CALCULATION_CHANGED")
            if not calculated.applied:
                if self._fingerprint(writer) != before:
                    raise RepositoryConflictError("PAPER_SYSTEM_NO_EFFECT_CAPTURE_CHANGED")
                work._publication, work._cut = current, cut  # noqa: SLF001 -- Actual original same-Writer no-effect observation.
                return calculated
            value = _native_system_journal_value(
                current, cut, captured.record, captured.evidence, origin_json=calculated.origin_json
            )
            origin = (
                loads_strict(calculated.origin_json.encode("ascii"))
                if calculated.origin_json is not None
                else None
            )
            if (
                not isinstance(origin, dict)
                or origin.get("phase") != calculated.phase.value
                or origin.get("outcome_json") != calculated.outcome_json
            ):
                raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_CALCULATION_ORIGIN_CHANGED")
            if origin.get("format") == "trader.native-paper-protection-origin.v1":
                with writer.read_budget(
                    _protection_store_operation("read_check")(self, writer, captured.deadline_ns)
                ):
                    _protection_store_operation("check_system_origin")(
                        self, writer, calculated.origin_json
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
            _diag_t.append(("full_tx", _diag_time.perf_counter()))
            post_source: NativePaperSourceV2 | None = None
            post_error: BaseException | None = None
            still_trusted = self._trust is trusted
            self._trust = None
            try:
                issuer = work._capture.backend._issuer  # noqa: SLF001 -- Actual completed work/backend, never a current observation grant.
                issuer.canonical(current=False)
                for name, _capture_source, _code, _globals, _bound in issuer.economic:
                    if name == "_native_journal_source":
                        break
                else:
                    raise RepositoryError("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve the actual post-FULL refusal through committed accounting.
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
                if _protection_store_operation("system_origin_is_protection")(captured.origin_json):
                    with writer.read_budget(
                        _protection_store_operation("read_check")(
                            self, writer, captured.deadline_ns
                        )
                    ):
                        self._sync(writer, self._financial_scopes)
                        post_cut = self._financial_cut
                        if post_cut is None:
                            raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve this exact post-FULL error until committed accounting finishes.
                        post_source = _capture_source(self, journal, writer, post_cut)
                else:
                    self._sync(writer, self._financial_scopes)
                    post_cut = self._financial_cut
                    if post_cut is None:
                        raise RepositoryError("PAPER_JOURNAL_POST_COMMIT_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve this exact post-FULL error until committed accounting finishes.
                    post_source = _capture_source(self, journal, writer, post_cut)
            except BaseException as error:  # noqa: BLE001 -- Account every committed FULL, then re-raise this same exception.
                # The FULL already committed: preserve accounting before the same error escapes.
                post_error = error
            _diag_t.append(("post_sync_and_source", _diag_time.perf_counter()))
            print(  # noqa: T201 -- DIAG (temporary, to be reverted)
                "DIAG_SYSTEM_PUBLISH_MS",
                {
                    "phase": str(captured.phase),
                    **{
                        name: round((at - _diag_t[i][1]) * 1000, 1)
                        for i, (name, at) in enumerate(_diag_t[1:])
                    },
                    "total": round((_diag_t[-1][1] - _diag_t[0][1]) * 1000, 1),
                },
                flush=True,
            )
            receipt = _issue_native_paper_system_commit(
                work, calculated, owner, publication_id, checkpoint, source=post_source
            )
            (
                self._native_commits[work],
                self._native_machine_commits[work],
                self._native_journal_sources[work],
            ) = receipt, (receipt, checkpoint), (post_source, post_error)
            work._machine_snapshot = checkpoint  # noqa: SLF001 -- Registry authenticates actual post-FULL machine.
            work._physical_commit = receipt  # noqa: SLF001
            _account_native_paper_system(work._owner, work, receipt)  # noqa: SLF001 -- Original accounting consumes Store-registered source or preserved post-FULL error.
            if post_error is not None:
                raise post_error
            work._publication, work._cut = self._risk_publication, self._financial_cut  # noqa: SLF001
            return calculated

        # The existing completed issuer authenticates the fixed defining wrapper,
        # including its original C primitives, BEFORE any current alias is invoked.
        work.check(caller=False)
        issuer = work._capture.backend._issuer  # noqa: SLF001 -- Original work/backend issuer already authenticated above.
        operation = next(
            (
                operation
                for name, operation, _code, _globals, bound in issuer.economic
                if name == "_native_system_context" and not bound
            ),
            None,
        )
        if type(operation) is not FunctionType:
            raise RepositoryError("PAPER_SYSTEM_ORIGINAL_CONTEXT_REQUIRED")
        contextualize = cast(
            "Callable[[Callable[[WriterConnection], PaperSystemCalculation]], "
            "Callable[[WriterConnection], PaperSystemCalculation]]",
            operation,
        )
        result = owner.call(contextualize(publish))
        self._native_returns[work] = result
        work._physical_result = result  # noqa: SLF001 -- Original Writer callback actually returned.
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
            or work._owner is not self._native_owner  # noqa: SLF001 -- Exact original native owner/work custody.
            or work._backend is not self._native_backend  # noqa: SLF001 -- Exact original native owner/work custody.
        ):
            raise RepositoryError("PAPER_NATIVE_ORIGINAL_WORK_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        if work._kind is NativePaperWorkKind.SYSTEM:  # noqa: SLF001 -- Distinct issued no-order SYSTEM work.
            if (
                PaperRepository is not _PAPER_JOURNAL_CLASS
                or vars(_PAPER_JOURNAL_CLASS).get("_publish_native_system")
                is not _PAPER_SYSTEM_PUBLISH
                or _PAPER_SYSTEM_PUBLISH.__code__ is not _PAPER_SYSTEM_CODE
                or _PAPER_SYSTEM_PUBLISH.__globals__ is not _PAPER_SYSTEM_GLOBALS
                or "_publish_native_system" in object.__getattribute__(self, "__dict__")
            ):
                raise RepositoryConflictError("PAPER_SYSTEM_ORIGINAL_PUBLISHER_REQUIRED")
            result = _PAPER_SYSTEM_PUBLISH(self, work)
            if type(result) is not PaperSystemCalculation:
                raise RepositoryError("PAPER_SYSTEM_ORIGINAL_RESULT_REQUIRED")
            return result
        if work._kind is NativePaperWorkKind.JOURNAL:  # noqa: SLF001 -- Distinct actual actor-owned work variant.
            if (
                PaperRepository is not _PAPER_JOURNAL_CLASS
                or vars(_PAPER_JOURNAL_CLASS).get("_publish_native_journal")
                is not _PAPER_JOURNAL_PUBLISH
                or _PAPER_JOURNAL_PUBLISH.__code__ is not _PAPER_JOURNAL_CODE
                or _PAPER_JOURNAL_PUBLISH.__globals__ is not _PAPER_JOURNAL_GLOBALS
                or "_publish_native_journal" in object.__getattribute__(self, "__dict__")
            ):
                raise RepositoryConflictError(
                    "PAPER_JOURNAL_ORIGINAL_PUBLICATION_OPERATION_REQUIRED"
                )
            result = _PAPER_JOURNAL_PUBLISH(self, work)
            if type(result) not in (PaperJournalCalculation, PaperObservedCalculation):
                raise RepositoryError("PAPER_JOURNAL_ORIGINAL_RESULT_REQUIRED")
            return cast("PaperJournalCalculation | PaperObservedCalculation", result)
        owner, financial, clock = self.owner, self.financial, self.owner.clock
        configured = work._owner.paper_configuration(RiskBook.PAPER)  # noqa: SLF001 -- Actual original native configuration owner.
        initial_ports = None
        if work._kind is NativePaperWorkKind.STATE:  # noqa: SLF001 -- Original issued operation.
            if financial is None:
                raise RepositoryError("PAPER_NATIVE_INITIAL_FINANCIAL_OWNER_REQUIRED")
            initial_ports = _native_flat_source_ports(financial.source, financial.policy)
        executable = work._kind is NativePaperWorkKind.ENTRY  # noqa: SLF001 -- Every new retained ENTRY requires actual ACTIVE configuration.
        if work._kind is NativePaperWorkKind.DECISION:  # noqa: SLF001
            unit = work.unit()
            if type(unit) is not PreparedDecision:
                raise RepositoryError("PAPER_NATIVE_ORIGINAL_DECISION_UNIT_REQUIRED")
            executable = (
                work._owner.lookup(unit.request) is None  # noqa: SLF001 -- Original exact request/duplicate algorithm; no new publication for a duplicate.
                and unit.answer.verdict.effect is IntentEffect.RISK_INCREASING
                and (
                    unit.answer.approval is not None or unit.answer.protection_approval is not None
                )
            )
        if executable:
            if type(configured) is not NativePaperConfigurationOwner:
                raise RepositoryError("PAPER_NATIVE_ACTIVE_CONFIGURATION_REQUIRED")
            deadline = work._deadline_ns  # noqa: SLF001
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
            if journal.current_digest(writer) != work._owner._digest:  # noqa: SLF001 -- Exact original native owner/work custody.
                raise RepositoryConflictError("PAPER_NATIVE_CURRENT_DIGEST_CHANGED")
            source = journal.capture_source(writer, cut)
            if (
                source.risk_revision != work._before.books[RiskBook.PAPER].revision  # noqa: SLF001 -- Exact original native owner/work custody.
                or source.risk_audit_head != work._before.head  # noqa: SLF001 -- Exact original native owner/work custody.
                or source.reservation_ledger != work._before.books[RiskBook.PAPER].ledger  # noqa: SLF001 -- Exact original native owner/work custody.
            ):
                raise RepositoryConflictError("PAPER_NATIVE_CURRENT_ROOT_CHANGED")

            def stale() -> PaperDecisionCalculation:
                """No transaction, FULL or receipt: the engine collects again (bounded)."""
                if self._fingerprint(writer) != before:
                    raise RepositoryConflictError("PAPER_NATIVE_NO_EFFECT_STALE_WRITER_CHANGED")
                work._publication, work._cut = current, cut  # noqa: SLF001 -- Same actual Writer return, with no transaction/FULL/receipt.
                latest = work._owner._capture_root()  # noqa: SLF001 -- Current stamp for the retry.
                return PaperDecisionCalculation(
                    work._before,  # noqa: SLF001 -- Same immutable issued predecessor.
                    None,
                    Stale(work._owner._current(latest, RiskBook.PAPER)),  # noqa: SLF001
                    None,
                )

            # An ECONOMIC or JOURNAL FULL since issuance moved the durable financial
            # coordinate (the Root's financial fields can stay), or one landed between the
            # executable's configuration READ and its issuance (the READ's coordinate is not
            # the Work's): a real race, decided again with no FULL.
            if work._kind is NativePaperWorkKind.DECISION and (  # noqa: SLF001
                work.coordinate_moved()
                or (
                    executable
                    and type(configured) is NativePaperConfigurationOwner
                    and configured.observed_coordinate(work) != work._coordinate  # noqa: SLF001
                )
            ):
                return stale()
            admission: tuple[DecisionContextV3, GateAnswer] | None = None
            entry_admission: tuple[DecisionContextV3 | None, GateAnswer] | None = None
            if work._kind is NativePaperWorkKind.EXPIRY:  # noqa: SLF001 -- Actual immutable issued kind.
                work._issued()  # noqa: SLF001 -- Validate original registered clock cut before calculation.
                expiry = work._capture.expiry  # noqa: SLF001
                if expiry is None:
                    raise RepositoryError("PAPER_NATIVE_ISSUED_EXPIRY_REQUIRED")
                calculated: NativePaperCalculation = prepare_native_paper_expiry(
                    work._before,  # noqa: SLF001 -- Original issued native work custody.
                    expiry.now_utc_ns,
                    parent=work._owner._digest,  # noqa: SLF001
                )
            elif work._kind is NativePaperWorkKind.STATE:  # noqa: SLF001
                if initial_ports is None or financial is None:
                    raise RepositoryError("PAPER_NATIVE_INITIAL_SOURCE_REQUIRED")
                operating = work._capture.operating_state  # noqa: SLF001 -- Original immutable registered STATE variant.
                if operating is not None:
                    for name, fn, code, namespace, bound in tuple.__getitem__(initial_ports, 4):
                        if (
                            type(fn) is not FunctionType
                            or fn.__code__ is not code
                            or fn.__globals__ is not namespace
                            or (
                                vars(tuple.__getitem__(initial_ports, 0)).get(name)
                                if bound
                                else namespace.get(name)
                            )
                            is not fn
                        ):
                            raise RepositoryError("PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED")
                    state_unit = dict(tuple.__getitem__(initial_ports, 3))["operating_state_unit"](
                        financial.source, operating, work, writer
                    )
                else:
                    if (
                        current.value.operation != "GENESIS"
                        or current.machine.dispatches
                        or current.machine.orders
                        or current.machine.dispatch_states
                    ):
                        raise RepositoryConflictError("PAPER_NATIVE_INITIAL_MACHINE_NOT_PRISTINE")
                    state_unit = dict(tuple.__getitem__(initial_ports, 3))["initial_state_unit"](
                        financial.source,
                        work._initial_state,  # noqa: SLF001 -- Original Source-issued work/cut.
                        work,
                        writer,
                    )
                calculated = prepare_native_paper_states(
                    work._before,  # noqa: SLF001 -- Original immutable native root.
                    state_unit,
                    parent=work._owner._digest,  # noqa: SLF001
                )
            elif work._kind is NativePaperWorkKind.ENTRY:  # noqa: SLF001
                loan = work.entry(caller=False)
                calculated = prepare_native_paper_entry(
                    work._before,  # noqa: SLF001 -- Same immutable issued root.
                    loan.capture.known,
                    loan.data.record,
                    loan.event,
                    source,
                    parent=work._owner._digest,  # noqa: SLF001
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
            elif work._kind is NativePaperWorkKind.DECISION:  # noqa: SLF001
                decision = work.unit()
                if type(decision) is not PreparedDecision:
                    raise RepositoryError("PAPER_NATIVE_ORIGINAL_DECISION_UNIT_REQUIRED")
                decided = prepare_native_paper_decision(
                    work._before,  # noqa: SLF001 -- Original issued native work custody.
                    decision,
                    source,
                    parent=work._owner._digest,  # noqa: SLF001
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
                        if work._kind is NativePaperWorkKind.ENTRY  # noqa: SLF001
                        else "LIFECYCLE"
                        if work._kind in (NativePaperWorkKind.EXPIRY, NativePaperWorkKind.STATE)  # noqa: SLF001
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
                        if work._kind is NativePaperWorkKind.ENTRY  # noqa: SLF001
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
                        if work._kind is NativePaperWorkKind.ENTRY  # noqa: SLF001
                        else None
                    ),
                    order_evidence_json=None,
                    plan_origin_json=(
                        work.entry(caller=False).data.origin.decode("ascii")
                        if work._kind is NativePaperWorkKind.ENTRY  # noqa: SLF001
                        else None
                    ),
                )
                retired: PaperSaved | None = None
                try:
                    with writer.transaction():
                        work.check(caller=False)
                        if work._kind is NativePaperWorkKind.STATE:  # noqa: SLF001
                            if initial_ports is None or financial is None:
                                raise RepositoryError("PAPER_NATIVE_INITIAL_SOURCE_REQUIRED")
                            _NATIVE_FLAT_PORTS_CANONICAL(initial_ports)
                            operating = work._capture.operating_state  # noqa: SLF001 -- Same issued STATE cut, rechecked before FULL.
                            if operating is not None:
                                for name, fn, code, namespace, bound in tuple.__getitem__(
                                    initial_ports, 4
                                ):
                                    if (
                                        type(fn) is not FunctionType
                                        or fn.__code__ is not code
                                        or fn.__globals__ is not namespace
                                        or (
                                            vars(tuple.__getitem__(initial_ports, 0)).get(name)
                                            if bound
                                            else namespace.get(name)
                                        )
                                        is not fn
                                    ):
                                        raise RepositoryError(
                                            "PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED"
                                        )
                                dict(tuple.__getitem__(initial_ports, 3))["operating_state_unit"](
                                    financial.source, operating, work, writer
                                )
                            else:
                                dict(tuple.__getitem__(initial_ports, 3))["initial_state_unit"](
                                    financial.source,
                                    work._initial_state,  # noqa: SLF001 -- Original Source-issued work/cut.
                                    work,
                                    writer,
                                )
                        if admission is not None or entry_admission is not None:
                            # PRICE-MOVES-LIMIT-ORDERS-20261119: the CURRENT Root the Writer sees
                            # inside this FULL unit, one owned corrected moment, by content.
                            latest = work._owner._capture_root()  # noqa: SLF001
                            moment = commit_moment(
                                latest,
                                work._owner._clock_controller._clock,  # noqa: SLF001 -- Same owned Clock.
                            )
                            if admission is not None:
                                _require_admitted(
                                    commit_admission(admission[0], admission[1], latest, moment)
                                )
                            if entry_admission is not None:
                                _require_entry_unrestricted(
                                    _entry_restriction(entry_admission, latest, moment)
                                )
                        captured = work._capture  # noqa: SLF001 -- Original issued work/Store receipt custody.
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
                        if work._kind is NativePaperWorkKind.EXPIRY:  # noqa: SLF001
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
                work._machine_snapshot = checkpoint  # noqa: SLF001 -- Actual prepared checkpoint is authenticated by the FULL registry.
                work._physical_commit = receipt  # noqa: SLF001 -- Original issued work/Store receipt custody.
                captured.owner._account_physical(work, receipt)  # noqa: SLF001 -- Original issued work/Store receipt custody.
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
            work._publication, work._cut = self._risk_publication, self._financial_cut  # noqa: SLF001 -- Exact original native owner/work custody.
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
        work._physical_result = result  # noqa: SLF001 -- Exact original native owner/work custody.
        if executable:
            NativePaperWork.check_returned(work, result, caller=False)
            if type(configured) is not NativePaperConfigurationOwner:
                raise RepositoryError("PAPER_NATIVE_ACTIVE_CONFIGURATION_REQUIRED")
            deadline = work._deadline_ns  # noqa: SLF001
            if deadline is None:
                raise RepositoryError("PAPER_NATIVE_CONFIGURATION_HORIZON_REQUIRED")
            configured.check_generation(deadline_ns=deadline)
            work.check(caller=False)
        return result

    def _capture_native_work(self, work: NativePaperWork) -> NativePaperSourceV2:
        if (
            type(work) is not NativePaperWork
            or work._owner is not self._native_owner  # noqa: SLF001 -- Exact original native owner/work custody.
            or work._backend is not self._native_backend  # noqa: SLF001 -- Exact original native owner/work custody.
            or work._kind is not NativePaperWorkKind.READ  # noqa: SLF001 -- Exact original read-only operation kind.
            or work._unit_json is not None  # noqa: SLF001 -- Exact original native owner/work custody.
        ):
            raise RepositoryError("PAPER_NATIVE_ORIGINAL_READ_REQUIRED")
        work.check(caller=False)
        self._verify_native_owner()
        configured = work._owner.paper_configuration(RiskBook.PAPER)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        cfg_scope = False
        deadline = work._deadline_ns  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        if (
            type(configured) is NativePaperConfigurationOwner
            and configured._record is not None  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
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
                or journal.current_digest(writer) != work._owner._digest  # noqa: SLF001 -- Exact original native owner/work custody.
            ):
                raise RepositoryConflictError("PAPER_NATIVE_SOURCE_ROOT_CHANGED")
            result = journal.capture_source(writer, cut)
            work.check(caller=False)
            if self._fingerprint(writer) != before:
                self._trust = None
                raise RepositoryConflictError("PAPER_NATIVE_SOURCE_CAPTURE_CHANGED")
            work._publication, work._cut = self._risk_publication, self._financial_cut  # noqa: SLF001 -- Exact original native owner/work custody.
            checkpoint = self._capture_machine_pending(writer, journal.current_digest(writer))
            self._native_machine_returns[work] = checkpoint
            work._machine_snapshot = checkpoint  # noqa: SLF001 -- Actual same-turn returned checkpoint, independently attested by return registry.

            return result

        result = self.owner.call(_in_job_scope(read))
        self._native_returns[work] = result
        work._physical_result = result  # noqa: SLF001 -- Exact original native owner/work custody.
        if cfg_scope and type(configured) is NativePaperConfigurationOwner and deadline is not None:
            try:
                configured.check_generation(deadline_ns=deadline)
            except PaperConfigurationUnavailable:
                pass
            else:
                record = configured._record  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                checkpoint = self._native_machine_returns.get(work)
                if record is not None and checkpoint is not None:
                    self._configuration_read_scopes[work] = _NativeConfigurationObservation(
                        work._before,  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                        configured._epoch,  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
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
            # The next original sync replays the complete actual audit/outbox.
            # No previously ignored combined event can become a trusted prefix.
            self._trust = None

        self.owner.call(bind)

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

    def _reset(self) -> None:
        self._chains = {}
        self._after = 0
        self._financial_cut = None
        self._financial_saved = None
        self._unpublished = {}
        self._known = {}
        self._risk_publication = None
        self._configuration_publication = None

    def _scopes(self, scope: VenueScope) -> tuple[VenueScope, ...]:
        return (scope, *self._financial_scopes)

    def _sync(self, writer: WriterConnection, scopes: Iterable[VenueScope]) -> None:
        """Bring the verified replay to the database's current end, or refuse."""
        try:
            self._home(writer)
            requested = {_scope(scope) for scope in scopes}
            fingerprint = self._fingerprint(writer)
            incremental = self._trusted(writer, fingerprint)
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
        with writer.read_budget(
            _protection_store_operation("read_check")(self, writer, deadline_ns)
        ):
            return _protection_store_operation("capture_protection_origin")(
                self, writer, publication_id, event_ordinal
            )

    def _read_native_protection_checkpoint(
        self, writer: WriterConnection, origin: object, *, deadline_ns: int
    ) -> object:
        self._verify_native_owner()
        if writer.transaction_active or not self.owner.audit_connection_is_owned(writer):
            raise RepositoryConflictError("PAPER_PROTECTION_ORIGINAL_COMMITTED_WRITER_REQUIRED")
        with writer.read_budget(
            _protection_store_operation("read_check")(self, writer, deadline_ns)
        ):
            self._sync(writer, self._financial_scopes)
            return _protection_store_operation("latest_checkpoint")(self, writer, origin)

    def _publish_native_protection_checkpoint(
        self, writer: WriterConnection, captured: object
    ) -> str:
        return cast(
            "str", _protection_store_operation("publish_checkpoint")(self, writer, captured)
        )

    def _read_native_protection_census(
        self, writer: WriterConnection, *, deadline_ns: int
    ) -> object:
        with writer.read_budget(
            _protection_store_operation("read_check")(self, writer, deadline_ns)
        ):
            return _protection_store_operation("read_protection_census")(self, writer)

    def _recheck_native_protection_census(
        self, writer: WriterConnection, *, deadline_ns: int
    ) -> object:
        with writer.read_budget(
            _protection_store_operation("read_check")(self, writer, deadline_ns)
        ):
            return _protection_store_operation("recheck_protection_census")(self, writer)

    def _native_protection_cover_type(self) -> type[object]:
        return cast("type[object]", _protection_store_operation("protection_cover_kind")(self))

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
                    with (
                        nullcontext()
                        if journal is None
                        else journal.replay_primary_effect_event(writer, event)
                    ):
                        if event.kind == _KIND:
                            self._transition_event(event)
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
                                    _protection_store_operation("check_system_origin")(
                                        self, writer, protection_text
                                    )
                            self._risk_publication = self._risk.verify(
                                writer,
                                event,
                                self._financial_cut,
                                self._risk_publication,
                                economic_saved=self._financial_saved,
                                observed_saved=self._primary_observed_saved(writer, event.payload),
                                query_served=self._primary_query_saved(writer, event.payload),
                            )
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
                            _protection_store_operation("consume_checkpoint")(self, writer, event)
                        elif event.kind == PAPER_CONFIGURATION_EVENT_KIND:
                            self._configuration_event(writer, event)
                        self._after = event.sequence
            if self._risk is not None:
                self._risk.check_complete(writer)
            if self.financial is not None and self._unpublished:
                raise AuditIntegrityError("PAPER_FINANCIAL_NATIVE_HISTORY_NOT_FULLY_PUBLISHED")
            if self._risk_publication is not None and (
                self._financial_cut is None
                or self._risk_publication.value.economic_cut_sha256
                != sha256(encode_financial(self._financial_cut)).hexdigest()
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
            self._financial_saved = saved
            return
        self._financial_cut = self.financial.verify(
            writer, payload, saved, self._financial_cut, event.audit_sequence
        )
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
                        transition=decode_transition(stored.raw),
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
            economic = journal._event(writer, rows[0][0])  # noqa: SLF001 -- Same package's original audited outbox lookup.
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
        source, methods = _native_economic_source_for(self)
        if source is not None:
            methods["retired_installed"](source, self, saved)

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
        source, methods = _native_economic_source_for(self)
        if source is None:
            raise RepositoryError("PAPER_ECONOMIC_NATIVE_SOURCE_REQUIRED")

        def read(writer: WriterConnection) -> PaperSaved | None:
            self._home(writer)
            methods["check_economic_operation"](source, self, venue, operation, writer)
            # operation() re-enters the actual Writer inline; no second queue/pool.
            return self.operation(venue.scope, identity)

        return await self.owner.run(read)

    def economic_full_pending(self, operation: object) -> bool:
        """Metadata only: an actual completed FULL remains debt until accounted/install/reap."""
        _economic_receipt_originals()
        pending = _ECONOMIC_FULLS.get(self, {}).get(id(operation))
        return pending is not None and pending[0] is operation

    def retire_economic_operation(self, operation: object) -> None:
        """Retire only the actual Source's accounted, installed and physically reaped loan."""
        source, methods = _native_economic_source_for(self)
        if source is None:
            raise RepositoryError("PAPER_ECONOMIC_ACTUAL_SOURCE_REQUIRED")
        methods["check_economic_retirement"](source, self, operation)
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
        _economic_receipt_originals()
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
            or any(
                actual is not original
                for actual, original in zip(
                    (
                        full.paper,
                        full.operation,
                        full.saved,
                        full.previous_digest,
                        full.writer,
                        full.backend,
                        full.before,
                        full.machine_before,
                    ),
                    registered[2],
                    strict=True,
                )
            )
            or any(
                actual is not original
                for actual, original in zip(
                    (
                        receipt.full,
                        receipt.publication,
                        receipt.source,
                        receipt.machine,
                        receipt.machine.publication_id,
                        receipt.machine.risk_digest,
                        receipt.machine.dispatches,
                        receipt.machine.orders,
                        receipt.machine.dispatch_states,
                    ),
                    completed[2],
                    strict=True,
                )
            )
            or completed[3] != canonical_bytes(receipt.source.model_dump())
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

    async def commit(self, transition: PaperTransition) -> PaperSaved:  # noqa: C901, PLR0915 -- Keep the original FULL/accounting algorithm in its original method.
        # SAVE-ENCODE-IN-WRITER-20261121: the transition's one canonical encode and lossless
        # decode (the boundary check of its state too) run in a Writer job, off the event loop
        # (measured DIAG-NATIVE-WATCH-3d04dd4d-B: ~0.9 s loop blocks per MARKET save).
        proposed = await self.owner.run(
            _in_job_scope(lambda _writer: decode_transition(encode_transition(transition)))
        )
        financial_inputs = None
        ports = self._native_flat_ports
        source = None if self.financial is None else self.financial.source
        methods = {} if ports is None else dict(tuple.__getitem__(ports, 3))
        economic = (
            None
            if ports is None or proposed.operation == "GENESIS"
            else methods["economic_commit_operation"](source, self, transition, proposed)
        )
        if self.financial is not None:
            if ports is None:
                known = self.operation(proposed.scope, proposed.operation_id)
            else:
                tuple.__getitem__(ports, 1)(source)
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
                await methods["prepare_commit"](source, self, transition, proposed)
            try:
                financial_inputs = self.financial.capture(proposed)
            except BaseException:
                if ports is not None:
                    methods["finish_commit"](source, proposed)
                raise

        def apply(writer: WriterConnection) -> PaperSaved:
            full: _NativeEconomicFull | None = None
            self._home(writer)
            if ports is not None:
                tuple.__getitem__(ports, 1)(source)
                methods["before_full"](source, self, proposed, writer)
            economic_before = (
                None
                if economic is None
                else methods["economic_predecessor"](source, self, economic, writer)
            )
            try:
                with writer.transaction():
                    saved, known = self._commit_pending(writer, proposed, financial_inputs)
            except BaseException:
                self._trust = None
                raise
            if economic is not None:
                # No await, observation/currentness check, or replay precedes
                # this witness of the original successful transaction exit.
                _economic_receipt_originals()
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
                )
                _ECONOMIC_FULLS.setdefault(self, {})[id(economic)] = (
                    economic,
                    full,
                    (
                        full.paper,
                        economic,
                        saved,
                        previous_digest,
                        writer,
                        backend,
                        previous,
                        previous_machine,
                    ),
                )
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
                _ECONOMIC_COMMITS.setdefault(self, {})[id(economic)] = (
                    economic,
                    receipt,
                    (
                        full,
                        publication,
                        captured,
                        machine,
                        machine.publication_id,
                        machine.risk_digest,
                        machine.dispatches,
                        machine.orders,
                        machine.dispatch_states,
                    ),
                    canonical_bytes(captured.model_dump()),
                )
                methods["account_economic_commit"](source, self, economic, receipt, writer)
            return saved

        def apply_job(writer: WriterConnection) -> PaperSaved:
            # VALIDATE-SOURCE-ONCE-PER-JOB-20261120: inside this one Writer job each immutable
            # cut, policy and transition is encoded once (measured DIAG-LAT-c01b6c46-B: the
            # observation commit encoded the cut/policy 21 times and the transition 7 times).
            with _publish_job_replay_scope():
                return apply(writer)

        # WriterThread delivers only after the original FULL transaction exits.
        try:
            saved = await self.owner.run(apply_job)
            if ports is not None:
                await methods["after_full"](source, proposed)
            return saved
        finally:
            if ports is not None:
                methods["finish_commit"](source, proposed)

    async def _native_event_window(self, venue: object) -> _NativePaperEventWindow:
        """Read original cursor and batches on the SAME existing Writer worker."""
        source, methods = _native_economic_source_for(self)
        if source is None:
            raise RepositoryError("PAPER_NATIVE_EVENT_SOURCE_REQUIRED")
        operation, scope = methods["primary_delivery_owner"](source, self, venue, caller=True)

        def read(writer: WriterConnection) -> _NativePaperEventWindow:
            methods["check_primary_delivery"](source, self, venue, operation, writer)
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
            _native_event_window_originals()
            window = _NATIVE_EVENT_WINDOW_CLASS(scope, cursor, batches, before)
            _NATIVE_EVENT_WINDOWS[window] = (
                weakref.ref(self),
                weakref.ref(operation),
                weakref.ref(writer),
                (window.scope, window.cursor, window.batches, window.fingerprint),
                _native_event_window_bytes(window),
            )
            return window

        return await self.owner.run(read)

    async def _native_event_cursor(self, venue: object) -> tuple[int, int] | None:
        source, methods = _native_economic_source_for(self)
        if source is None:
            raise RepositoryError("PAPER_NATIVE_EVENT_SOURCE_REQUIRED")
        operation, scope = methods["primary_delivery_owner"](source, self, venue, caller=True)

        def read(writer: WriterConnection) -> tuple[int, int] | None:
            methods["check_primary_delivery"](source, self, venue, operation, writer)
            self._sync(writer, self._scopes(scope))
            return _native_event_cursor_pending(writer, scope)

        return await self.owner.run(read)

    def _check_native_event_window(
        self, window: object, operation: object
    ) -> _NativePaperEventWindow:
        _native_event_window_originals()
        if type(window) is not _NATIVE_EVENT_WINDOW_CLASS:
            raise RepositoryError("PAPER_NATIVE_EVENT_WINDOW_UNISSUED")
        witness = _NATIVE_EVENT_WINDOWS.get(window)
        if (
            witness is None
            or cast("Any", witness[0])() is not self
            or cast("Any", witness[1])() is not operation
            or cast("Any", witness[2])() is None
            or any(
                left is not right
                for left, right in zip(
                    (window.scope, window.cursor, window.batches, window.fingerprint),
                    witness[3],
                    strict=True,
                )
            )
            or witness[4] != _native_event_window_bytes(window)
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


def _native_economic_source_for(
    paper: object,
) -> tuple[object | None, dict[str, Any]]:
    """Closed concrete Store/source join; a generic PaperStore remains legacy."""
    if type(paper) is not PaperRepository:
        return None, {}
    namespace = object.__getattribute__(paper, "__dict__")
    ports = namespace.get("_native_flat_ports")
    if ports is None:
        return None, {}
    _NATIVE_FLAT_PORTS_CANONICAL(ports)
    for name, method, code, globals_, bound in tuple.__getitem__(ports, 4):
        if (
            type(method) is not FunctionType
            or method.__code__ is not code
            or method.__globals__ is not globals_
            or (vars(tuple.__getitem__(ports, 0)).get(name) if bound else globals_.get(name))
            is not method
        ):
            raise RepositoryError("PAPER_ECONOMIC_ORIGINAL_SOURCE_CODE_REQUIRED")
    backend = namespace.get("_native_backend")
    if type(backend) is not NativePaperBackend:
        raise RepositoryError("PAPER_ECONOMIC_ORIGINAL_NATIVE_BACKEND_REQUIRED")
    NativePaperBackend.check_metadata(backend)
    financial = namespace.get("financial")
    if type(financial) is not PaperFinancialRepository:
        raise RepositoryError("PAPER_ECONOMIC_ORIGINAL_FINANCIAL_REPOSITORY_REQUIRED")
    source = financial.source
    methods = dict(tuple.__getitem__(ports, 3))
    methods["_economic_metadata_check"](source)
    tuple.__getitem__(ports, 1)(source, allow_closed=True)
    methods["check_economic_store"](source, paper)
    return source, methods


_ECONOMIC_RECEIPT_LAYOUTS = tuple(
    (kind, kind.__mro__, tuple(vars(kind).items()), kind.__init__.__code__)
    for kind in (_NativeEconomicFull, _NativeEconomicCommit)
)


def _economic_receipt_originals() -> None:
    for current, captured in zip(
        (_NativeEconomicFull, _NativeEconomicCommit), _ECONOMIC_RECEIPT_LAYOUTS, strict=True
    ):
        kind, mro, namespace, code = captured
        actual = vars(kind)
        expected = dict(namespace)
        if (
            current is not kind
            or kind.__mro__ != mro
            or any(actual.get(name) is not value for name, value in namespace)
            or any(
                name not in dict(namespace)
                and not (
                    name == "__slotnames__"
                    and type(value) is list
                    and tuple(value) == tuple(kind.__slots__)
                )
                for name, value in actual.items()
            )
        ):
            raise RepositoryError("PAPER_ECONOMIC_ORIGINAL_RECEIPT_DEFINITION_REQUIRED")
        if expected["__init__"].__code__ is not code:
            raise RepositoryError("PAPER_ECONOMIC_ORIGINAL_RECEIPT_CONSTRUCTOR_REQUIRED")


def _make_native_system_context() -> tuple[
    Callable[
        [Callable[[WriterConnection], PaperSystemCalculation]],
        Callable[[WriterConnection], PaperSystemCalculation],
    ],
    MethodDescriptorType,
]:
    """Defining completion of stdlib originals only; never work/actor authority."""
    copier = copy_context
    kind = Context
    module = _contextvars
    if (
        type(copier) is not BuiltinFunctionType
        or type(module) is not ModuleType
        or type(vars(module).get("__name__")) is not str
        or vars(module).get("__name__") != "_contextvars"
    ):
        raise RepositoryError("PAPER_SYSTEM_ORIGINAL_CONTEXT_REQUIRED")
    metadata = copier
    if (
        type(metadata.__module__) is not str
        or metadata.__module__ != "_contextvars"
        or metadata.__name__ != "copy_context"
        or metadata.__self__ is not module
        or type(kind) is not type
        or not type.__getattribute__(kind, "__flags__") & (1 << 8)
        or kind.__module__ != "_contextvars"
        or kind.__name__ != "Context"
    ):
        raise RepositoryError("PAPER_SYSTEM_ORIGINAL_CONTEXT_REQUIRED")
    descriptor = vars(kind).get("run")
    if (
        type(descriptor) is not MethodDescriptorType
        or descriptor.__objclass__ is not kind
        or descriptor.__name__ != "run"
    ):
        raise RepositoryError("PAPER_SYSTEM_ORIGINAL_CONTEXT_REQUIRED")
    runner = cast(
        "Callable[[Context, Callable[[WriterConnection], PaperSystemCalculation], "
        "WriterConnection], PaperSystemCalculation]",
        descriptor,
    )

    def contextualize(
        publish: Callable[[WriterConnection], PaperSystemCalculation],
    ) -> Callable[[WriterConnection], PaperSystemCalculation]:
        # These are closed original C values, checked before donated aliases.
        primitives: tuple[object, object] = (copier, descriptor)
        copy_value, run_value = primitives
        if (
            type(copy_value) is not BuiltinFunctionType
            or type(run_value) is not MethodDescriptorType
            or type(copy_value.__module__) is not str
            or copy_value.__module__ != "_contextvars"
            or copy_value.__name__ != "copy_context"
            or copy_value.__self__ is not module
            or type(kind) is not type
            or not type.__getattribute__(kind, "__flags__") & (1 << 8)
            or kind.__module__ != "_contextvars"
            or kind.__name__ != "Context"
            or run_value.__objclass__ is not kind
            or vars(kind).get("run") is not descriptor
            or copy_context is not copier
            or Context is not kind
            or _NATIVE_SYSTEM_CONTEXT_RUN is not descriptor
        ):
            raise RepositoryError("PAPER_SYSTEM_ORIGINAL_CONTEXT_REQUIRED")
        context = copier()  # Actual retained caller context, never a module-load context.
        if type(context) is not kind:
            raise RepositoryError("PAPER_SYSTEM_ORIGINAL_CONTEXT_REQUIRED")

        def run(writer: WriterConnection) -> PaperSystemCalculation:
            return runner(context, publish, writer)

        return run

    return contextualize, descriptor


_native_system_context, _NATIVE_SYSTEM_CONTEXT_RUN = _make_native_system_context()


# One actual loaded Store declaration; no runtime caller registration.


def _make_protection_store_operations() -> object:
    from trader.store.repos import paper_protection as module  # noqa: PLC0415 -- Defining Store class completes before the closed helper capture.

    namespace = vars(module)
    resolver = namespace["_access_require"]
    if type(resolver) is not FunctionType:
        raise RepositoryError("PAPER_PROTECTION_ORIGINAL_SOURCE_RESOLVER_REQUIRED")
    resolver_token = namespace["_ACCESS_TOKEN"]
    resolver_code, resolver_scope = resolver.__code__, resolver.__globals__
    resolver_closure = resolver.__closure__
    resolver_cells = tuple(cell.cell_contents for cell in resolver_closure or ())
    resolver_defaults, resolver_kwdefaults = resolver.__defaults__, resolver.__kwdefaults__
    functions = tuple(
        (name, fn, fn.__code__, fn.__globals__)
        for name, fn in namespace.items()
        if type(fn) is FunctionType
        and (
            fn.__globals__ is namespace
            or name in {"protection_journal_data", "_NATIVE_STORE_HEALTH_CONNECTION"}
        )
    )
    ordering = tuple((name, namespace[name]) for name in ("heappush", "heappop"))
    domain = sys.modules["trader_domain.paper_protection"]
    domain_scope = vars(domain)
    domain_functions = tuple(
        (name, fn, fn.__code__, fn.__globals__)
        for name, fn in domain_scope.items()
        if type(fn) is FunctionType and fn.__globals__ is domain_scope
    )
    classes = tuple(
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
        for name, kind in namespace.items()
        if isinstance(kind, type)
        and (
            kind.__module__ == module.__name__
            or name
            in {
                "Fraction",
                "AlgoRecord",
                "AlgoState",
                "PendingOp",
                "TradeState",
                "AlgoStatus",
                "AlgoType",
                "OrderStatus",
                "Side",
                "WorkingType",
                "GateOrigin",
                "PaperSaved",
                "AlgoEvent",
                "OrderEvent",
                "OrderEffect",
            }
        )
    )

    def operation(name: str) -> FunctionType:
        if (
            resolver.__code__ is not resolver_code
            or resolver.__globals__ is not resolver_scope
            or resolver.__closure__ is not resolver_closure
            or resolver.__defaults__ is not resolver_defaults
            or resolver.__kwdefaults__ is not resolver_kwdefaults
            or any(
                cell.cell_contents is not value
                for cell, value in zip(resolver_closure or (), resolver_cells, strict=True)
            )
            or namespace.get("_access_require") is not resolver
            or namespace.get("_ACCESS_TOKEN") is not resolver_token
        ):
            raise RepositoryError("PAPER_PROTECTION_ORIGINAL_SOURCE_RESOLVER_CHANGED")
        if sys.modules.get("trader.store.repos.paper_protection") is not module or any(
            namespace.get(label) is not original for label, original in ordering
        ):
            raise RepositoryError("PAPER_PROTECTION_ORIGINAL_STORE_HELPER_REQUIRED")
        if sys.modules.get("trader_domain.paper_protection") is not domain or any(
            domain_scope.get(label) is not fn
            or fn.__code__ is not code
            or fn.__globals__ is not globals_
            for label, fn, code, globals_ in domain_functions
        ):
            raise RepositoryError("PAPER_PROTECTION_ORIGINAL_DOMAIN_CODEC_CHANGED")
        for label, fn, code, globals_ in functions:
            if (
                fn.__code__ is not code
                or fn.__globals__ is not globals_
                or namespace.get(label) is not fn
            ):
                raise RepositoryError("PAPER_PROTECTION_ORIGINAL_STORE_OPERATION_CHANGED")
        for label, kind, mro, layout, methods in classes:
            if (
                namespace.get(label) is not kind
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
            ):
                raise RepositoryError("PAPER_PROTECTION_ORIGINAL_CENSUS_CLASS_CHANGED")
            if any(
                fn.__code__ is not code or fn.__globals__ is not globals_
                for fn, code, globals_ in methods
            ):
                raise RepositoryError("PAPER_PROTECTION_ORIGINAL_CENSUS_METHOD_CHANGED")
        matches = tuple(fn for label, fn, _code, _globals in functions if label == name)
        if len(matches) != 1:
            raise RepositoryError("PAPER_PROTECTION_UNKNOWN_STORE_OPERATION")
        return matches[0]

    return operation


_protection_store_operation = cast(
    "Callable[[str], FunctionType]", _make_protection_store_operations()
)


def _make_native_query_disposition_writer() -> Callable[
    [NativePaperWork, _NativePaperQueryInput], _QueryDisposition
]:
    """Pin the one defining marker cell getter before a physical Writer callback."""
    original = native_paper_query_disposition_writer
    namespace = original.__globals__
    module = sys.modules.get("trader.risk.native_paper")
    if type(module) is not ModuleType or vars(module) is not namespace:
        raise RepositoryError("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_OPERATION_REQUIRED")
    repository_kind = namespace["NativePaperRiskRepository"]
    operations = tuple(
        (
            repository_kind
            if name in {"commit_primary_query_async", "release_primary_query_disposition"}
            else None,
            name,
            fn,
            code,
            scope,
            closure,
            cells,
            defaults,
            keywords,
        )
        for name, fn, code, scope, closure, cells, defaults, keywords in namespace[
            "_QUERY_DISPOSITION_FUNCTIONS"
        ]
    )
    fixed = tuple(
        (name, namespace[name])
        for name in (
            "NativePaperRiskRepository",
            "_QueryDisposition",
            "_QUERY_DISPOSITION_FUNCTIONS",
        )
    )

    def require(work: NativePaperWork, captured: _NativePaperQueryInput) -> _QueryDisposition:
        if (
            globals().get("native_paper_query_disposition_writer") is not original
            or sys.modules.get("trader.risk.native_paper") is not module
            or vars(module) is not namespace
            or any(namespace.get(name) is not value for name, value in fixed)
        ):
            raise RepositoryError("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_OPERATION_REQUIRED")
        for owner, name, fn, code, scope, closure, cells, defaults, keywords in operations:
            if type(fn) is not FunctionType:
                raise RepositoryError("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_OPERATION_REQUIRED")
            function: FunctionType = fn
            if (
                (namespace.get(name) if owner is None else vars(owner).get(name)) is not function
                or function.__code__ is not code
                or function.__globals__ is not scope
                or function.__closure__ is not closure
                or function.__defaults__ is not defaults
                or function.__kwdefaults__ is not keywords
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(closure or (), cells, strict=True)
                )
            ):
                raise RepositoryError("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_OPERATION_REQUIRED")
        result: _QueryDisposition = original(work, captured)
        return result

    return require


_native_query_disposition_writer = _make_native_query_disposition_writer()


def _make_native_journal_source_capture() -> Callable[
    [PaperRepository, PaperRiskRepository, WriterConnection, PaperFinancialCut], NativePaperSourceV2
]:
    """Close the defining source supplier once; never register a caller callback."""
    module = sys.modules.get("trader.store.repos.paper_risk")
    if type(module) is not ModuleType:
        raise RepositoryError("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")
    namespace = vars(module)
    kind = PaperRiskRepository
    if namespace.get("PaperRiskRepository") is not kind:
        raise RepositoryError("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")
    scope = globals()
    kind_of, fields_of, any_true = type, vars, any
    own_fields = object.__getattribute__
    dict_kind, list_kind, tuple_of = dict, list, tuple
    system, modules = sys, sys.modules
    paper_kind, writer_kind = PaperRepository, WriterThread
    owner_lookups = tuple(
        (
            owner,
            owner.__mro__,
            tuple(
                (base, name, vars(base).get(name))
                for base in owner.__mro__
                for name in ("__getattribute__", "__getattr__", "__dict__")
            ),
        )
        for owner in (paper_kind, writer_kind)
    )
    mro = kind.__mro__
    lookups = tuple(
        (base, name, vars(base).get(name))
        for base in mro
        for name in ("__getattribute__", "__getattr__", "__dict__")
    )
    layout = tuple(vars(kind).items())
    layout_names = frozenset(name for name, _value in layout)
    methods = tuple(
        (name, fn, fn.__code__, fn.__globals__, fn.__closure__, fn.__defaults__, fn.__kwdefaults__)
        for name, fn in layout
        if type(fn) is FunctionType
    )
    bindings = tuple(namespace.items())
    functions = tuple(
        (fn, fn.__code__, fn.__globals__, fn.__closure__, fn.__defaults__, fn.__kwdefaults__)
        for _name, fn in bindings
        if type(fn) is FunctionType and fn.__globals__ is namespace
    )
    original_value = vars(kind).get("capture_source")
    writer_value = vars(writer_kind).get("audit_connection_is_owned")
    if type(original_value) is not FunctionType or type(writer_value) is not FunctionType:
        raise RepositoryError("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")
    original = cast(
        "Callable[[PaperRiskRepository, WriterConnection, PaperFinancialCut], NativePaperSourceV2]",
        original_value,
    )
    writer_check = writer_value
    writer_code, writer_globals, error_kind = (
        writer_check.__code__,
        writer_check.__globals__,
        RepositoryError,
    )
    graph_kind = namespace["PaperRiskGraph"]
    graph_module_name = graph_kind.__module__
    graph_module = modules[graph_module_name]
    graph_scope = vars(graph_module)
    head_kind = graph_scope["FinancialHead"]
    data_classes = tuple(
        (
            item,
            item.__mro__,
            tuple(vars(item).items()),
            tuple(
                (base, name, vars(base).get(name))
                for base in item.__mro__
                for name in ("__getattribute__", "__getattr__", "__dict__")
            ),
            tuple(
                (
                    fn,
                    fn.__code__,
                    fn.__globals__,
                    fn.__closure__,
                    fn.__defaults__,
                    fn.__kwdefaults__,
                )
                for value in vars(item).values()
                for fn in (
                    (value,)
                    if type(value) is FunctionType
                    else (value.fget, value.fset, value.fdel)
                    if type(value) is property
                    else (value.__func__,)
                    if type(value) in (classmethod, staticmethod)
                    else ()
                )
                if fn is not None
            ),
        )
        for item in (graph_kind, head_kind)
    )

    def capture(
        paper: PaperRepository,
        journal: PaperRiskRepository,
        writer: WriterConnection,
        cut: PaperFinancialCut,
    ) -> NativePaperSourceV2:
        if (
            scope.get("_native_journal_source") is not capture
            or capture.__code__ is not capture_code
            or system.modules is not modules
            or modules.get("trader.store.repos.paper_risk") is not module
            or fields_of(module) is not namespace
            or scope.get("PaperRiskRepository") is not kind
            or kind_of(journal) is not kind
            or kind_of(paper) is not paper_kind
            or scope.get("PaperRepository") is not paper_kind
            or any_true(
                owner.__mro__ != expected_mro
                or any_true(fields_of(base).get(name) is not value for base, name, value in roots)
                for owner, expected_mro, roots in owner_lookups
            )
            or kind.__mro__ != mro
            or any_true(fields_of(base).get(name) is not value for base, name, value in lookups)
            or any_true(fields_of(kind).get(name) is not value for name, value in layout)
            or any_true(
                name not in layout_names
                and not (name == "__slotnames__" and kind_of(value) is list_kind and not value)
                for name, value in fields_of(kind).items()
            )
            or any_true(namespace.get(name) is not value for name, value in bindings)
            or any_true(
                fn.__code__ is not code
                or fn.__globals__ is not scope
                or fn.__closure__ is not closure
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                for _name, fn, code, scope, closure, defaults, keywords in methods
            )
            or any_true(
                fn.__code__ is not code
                or fn.__globals__ is not scope
                or fn.__closure__ is not closure
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                for fn, code, scope, closure, defaults, keywords in functions
            )
            or modules.get(graph_module_name) is not graph_module
            or graph_scope.get("PaperRiskGraph") is not graph_kind
            or graph_scope.get("FinancialHead") is not head_kind
            or any_true(
                item.__mro__ != expected_mro
                or any_true(fields_of(base).get(name) is not value for base, name, value in roots)
                or any_true(fields_of(item).get(name) is not value for name, value in expected)
                or any_true(
                    name not in dict_kind(expected)
                    and not (
                        name == "__slotnames__"
                        and kind_of(value) is list_kind
                        and tuple_of(value) == tuple_of(fields_of(item).get("__slots__", ()))
                    )
                    for name, value in fields_of(item).items()
                )
                or any_true(
                    fn.__code__ is not code
                    or fn.__globals__ is not namespace
                    or fn.__closure__ is not closure
                    or fn.__defaults__ is not defaults
                    or fn.__kwdefaults__ is not keywords
                    for fn, code, namespace, closure, defaults, keywords in operations
                )
                for item, expected_mro, expected, roots, operations in data_classes
            )
        ):
            raise error_kind("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")
        # Authenticate defining lookup roots BEFORE reading any supplier member.
        members = own_fields(journal, "__dict__")
        home = own_fields(paper, "__dict__")
        owner = home.get("owner")
        if (
            kind_of(members) is not dict_kind
            or any_true(name in members for name, *_rest in methods)
            or home.get("_risk") is not journal
            or home.get("_financial_cut") is not cut
            or kind_of(owner) is not writer_kind
            or scope.get("WriterThread") is not writer_kind
            or fields_of(writer_kind).get("audit_connection_is_owned") is not writer_check
            or writer_check.__code__ is not writer_code
            or writer_check.__globals__ is not writer_globals
            or "audit_connection_is_owned" in own_fields(owner, "__dict__")
            or members.get("owner") is not owner
            or members.get("_owner") is not owner
            or not writer_check(owner, writer)
        ):
            raise error_kind("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")
        graph = members.get("_risk_graph")
        if kind_of(graph) is not graph_kind:
            raise error_kind("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")
        graph_members = own_fields(graph, "__dict__")
        if (
            any_true(name in graph_members for name, _value in data_classes[0][2])
            or kind_of(graph_members.get("_head")) is not head_kind
        ):
            raise error_kind("PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED")
        return original(journal, writer, cut)

    capture_code = capture.__code__
    return capture


def _make_primary_query_completion_guard() -> Callable[[], None]:
    """Freeze new bookkeeping operands at the defining Store declaration."""
    module = sys.modules["trader.store.repos.paper_risk"]
    namespace = vars(module)
    source_namespace = globals()
    source_bindings = tuple(
        (name, value)
        for name, value in source_namespace.items()
        if not name.startswith(("_build_primary_query_", "_make_primary_query_completion_"))
    )
    kind = PaperRiskRepository
    bindings = tuple(namespace.items())
    functions = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for _name, fn in bindings
        if type(fn) is FunctionType
    )
    source_functions = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for name, fn in source_bindings
        if type(fn) is FunctionType
        and name not in {"_native_query_completion_inputs", "_primary_query_completion_originals"}
    )
    layout = tuple(vars(kind).items())
    methods = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for _name, fn in layout
        if type(fn) is FunctionType
    )
    source_kind = PaperRepository
    source_layout = tuple(
        (name, value)
        for name, value in vars(source_kind).items()
        if name
        not in {
            "__init__",
            "native_binding",
            "_publish_native_primary_query",
            "_complete_primary_effects_with_query",
        }
    )
    source_methods = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for name, value in vars(source_kind).items()
        if name
        not in {
            "__init__",
            "native_binding",
            "_publish_native_primary_query",
            "_complete_primary_effects_with_query",
        }
        for fn in (
            (value,)
            if type(value) is FunctionType
            else (value.__func__,)
            if type(value) in (staticmethod, classmethod)
            else ()
        )
    )
    schemas = tuple(
        (
            value,
            value.__mro__,
            tuple(vars(value).items()),
            tuple(
                (base, key, vars(base).get(key))
                for base in value.__mro__
                for key in ("__getattribute__", "__getattr__", "__dict__")
            ),
        )
        for label, value in bindings
        if label
        in {
            "PaperPrimaryEffectCompletion",
            "PaperPrimaryEffectCompletionV2",
            "VerifiedPrimaryQuery",
            "_CompletionQueryData",
            "_PrimaryQueryFullData",
            "EffectKind",
            "OrderEffect",
            "OrderRecord",
            "OrderEvidence",
            "DispatchKey",
            "DispatchRecord",
            "OutboxEvent",
            "PaperRiskEvent",
            "PaperRiskPublication",
            "TypeAdapter",
            "BaseModel",
            "Fraction",
            "WriterConnection",
            "WriterThread",
            "AuditLog",
            "PaperFinancialCut",
            "PaperPrimaryEffectDebt",
            "PaperRiskGraph",
            "_PaperMachineState",
            "PaperRiskRepository",
        }
        and isinstance(value, type)
    )
    adapters = tuple(
        (value, tuple(vars(value).items()))
        for label, value in bindings
        if label in {"_EFFECTS", "_ORDER", "_EVIDENCE"}
    )
    schema_functions = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for schema, _mro, _fields, _lookups in schemas
        for base in schema.__mro__
        for value in vars(base).values()
        for fn in (
            (value,)
            if type(value) is FunctionType
            else (value.__func__,)
            if type(value) in (classmethod, staticmethod)
            else (value.fget, value.fset, value.fdel)
            if type(value) is property
            else ()
        )
        if type(fn) is FunctionType
    )
    missing = object()
    primitives = tuple(
        (name, namespace.get(name, missing))
        for name in (
            "type",
            "vars",
            "any",
            "all",
            "len",
            "tuple",
            "dict",
            "list",
            "set",
            "zip",
            "enumerate",
            "next",
            "str",
            "int",
            "bool",
            "bytes",
            "isinstance",
            "getattr",
            "hasattr",
            "range",
            "min",
            "max",
            "sum",
        )
    )
    kind_of, fields_of, paired, any_true = type, vars, zip, any
    tuple_of, dict_of, list_kind, set_of = tuple, dict, list, set
    own_fields = object.__getattribute__
    error_kind, modules, system = RepositoryError, sys.modules, sys

    def current() -> None:
        if (
            system.modules is not modules
            or modules.get("trader.store.repos.paper_risk") is not module
            or fields_of(module) is not namespace
            or any_true(source_namespace.get(name) is not value for name, value in source_bindings)
            or any_true(
                fields_of(source_kind).get(name) is not value for name, value in source_layout
            )
            or any_true(namespace.get(name) is not value for name, value in bindings)
            or any_true(namespace.get(name, missing) is not value for name, value in primitives)
            or any_true(fields_of(kind).get(name) is not value for name, value in layout)
            or any_true(
                name not in dict_of(layout)
                and not (name == "__slotnames__" and kind_of(value) is list_kind and not value)
                for name, value in fields_of(kind).items()
            )
            or any_true(
                fn.__code__ is not code
                or fn.__globals__ is not scope
                or fn.__closure__ is not closure
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or any_true(
                    cell.cell_contents is not value
                    for cell, value in paired(closure or (), cells, strict=True)
                )
                for fn, code, scope, closure, cells, defaults, keywords in (
                    *functions,
                    *source_functions,
                    *source_methods,
                    *methods,
                    *schema_functions,
                )
            )
            or any_true(
                schema.__mro__ != mro
                or any_true(fields_of(base).get(key) is not value for base, key, value in lookups)
                or any_true(fields_of(schema).get(key) is not value for key, value in fields)
                or any_true(
                    key not in dict_of(fields)
                    and not (
                        key == "__slotnames__"
                        and kind_of(value) is list_kind
                        and tuple_of(value) == tuple_of(fields_of(schema).get("__slots__", ()))
                    )
                    for key, value in fields_of(schema).items()
                )
                for schema, mro, fields, lookups in schemas
            )
            or any_true(
                set_of(own_fields(adapter, "__dict__")) != set_of(dict_of(fields))
                or any_true(
                    own_fields(adapter, "__dict__").get(key) is not value for key, value in fields
                )
                for adapter, fields in adapters
            )
        ):
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_OPERANDS_REQUIRED")

    return current


def _build_primary_query_validate(
    values: tuple[Any, ...],
) -> Callable[..., Any]:
    (
        any_true,
        connection_kind,
        data_kind,
        dict_of,
        error_kind,
        journal_kind,
        journal_methods,
        kind_of,
        own_fields,
        paper_kind,
        query_kind,
        saved_fn,
        str_kind,
        work_check,
        work_code,
        work_kind,
        work_scope,
        writer_owns,
    ) = values

    class _Implementation:
        @staticmethod
        def validate(record: tuple[Any, ...]) -> _PrimaryQueryFullData:
            writer, journal, paper, work, captured, disposition, data, _used = record
            if (
                kind_of(work) is not work_kind
                or kind_of(captured) is not query_kind
                or work_check.__code__ is not work_code
                or work_check.__globals__ is not work_scope
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_WORK_REQUIRED")
            work_check(work, caller=False)
            if kind_of(journal) is not journal_kind:
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_JOURNAL_REQUIRED")
            members = own_fields(journal, "__dict__")
            if (
                kind_of(members) is not dict_of
                or any_true(kind_of(name) is not str_kind for name in members)
                or any_true(name in members for name in journal_methods)
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_JOURNAL_REQUIRED")
            if (
                kind_of(writer) is not connection_kind
                or kind_of(paper) is not paper_kind
                or kind_of(data) is not data_kind
                or work._capture.journal is not captured  # noqa: SLF001 -- Same original issued query capture.
                or work._capture.backend._source is not paper  # noqa: SLF001 -- Same registered producer/source.
                or own_fields(paper, "__dict__").get("_risk") is not journal
                or journal.owner is not paper.owner
                or not writer_owns(paper.owner, writer)
                or not writer.transaction_active
                or writer._read_budget_token is None  # noqa: SLF001 -- Original sequential physical-read budget is mandatory.
                or work._physical_commit is not None  # noqa: SLF001 -- Original issued Work/Store custody.
                or work._accounted_root is not None  # noqa: SLF001 -- Restrictive no-commit custody.
                or journal._publication is not data.current  # noqa: SLF001 -- Actual predecessor remains installed until replay.
                or data.current.event_id != captured.machine.publication_id
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_FULL_CUSTODY_CHANGED")
            with disposition.lock:
                if disposition.body_error is not None or disposition.markers not in {
                    ("ENTERED",),
                    ("ENTERED", "BODY_DONE"),
                }:
                    raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_FULL_CUSTODY_CHANGED")
            actual = journal._event(writer, data.query.event.event_id)  # noqa: SLF001 -- Actual same-Writer row, not a prospective id.
            if (
                actual != data.query.event
                or canonical_bytes(actual.payload) != data.query.payload_json
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_EVENT_CHANGED")
            tail = writer.query(
                "SELECT event_id FROM event_outbox WHERE kind=? ORDER BY seq DESC LIMIT 1",
                (PAPER_RISK_EVENT_KIND,),
            )
            if tail != [(actual.event_id,)]:
                raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_PENDING_HEAD_CHANGED")
            anchors = writer.query(
                "SELECT action,book,component,database_name,actor,risk_record_hash "
                "FROM audit_log WHERE seq=?",
                (actual.audit_sequence,),
            )
            if anchors != [
                ("PAPER_RISK_PUBLICATION", "PAPER", "paper.risk", "paper.db", "SYSTEM", None)
            ] or (
                AuditLog(writer, paper.owner.clock).payload(actual.audit_sequence) != actual.payload
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_AUDIT_CHANGED")
            value = PaperRiskEvent.from_bytes(data.query.payload_json)
            if (
                value.parent_publication_id != data.current.event_id
                or value.plan_origin_json != captured.origin_json
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_SOURCE_CHANGED")
            if (
                data.served is not captured.served
                or saved_fn(paper, writer, actual.payload) is not data.served
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_SAVED_CHANGED")
            journal._check_primary_query(writer, value, data.served)  # noqa: SLF001 -- Original Q13/Saved/projection/machine/E2/H1 checker.
            writer.check_read_budget()
            checked_data: _PrimaryQueryFullData = data
            return checked_data

    return _Implementation.validate


def _build_primary_query_issue(
    values: tuple[Any, ...],
) -> Callable[..., Any]:
    (
        delivery_kind,
        active,
        active_pop,
        data_kind,
        error_kind,
        id_of,
        issued,
        key_get,
        key_pop,
        keys,
        kind_of,
        original,
        reference,
        validate,
        verified_query_kind,
        work_check,
        work_code,
        work_kind,
        work_scope,
    ) = values

    class _Implementation:
        @staticmethod
        def issue(
            paper: PaperRepository,
            writer: WriterConnection,
            work: NativePaperWork,
            captured: _NativePaperQueryInput,
            disposition: _QueryDisposition,
            plan: tuple[PaperRiskPublication, str, tuple[PaperPrimaryEffectDebt, ...]],
        ) -> object:
            if (
                kind_of(work) is not work_kind
                or work_check.__code__ is not work_code
                or work_check.__globals__ is not work_scope
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_WORK_REQUIRED")
            work_check(work, caller=False)
            original()
            current, publication_id, planned = plan
            if work in issued:
                raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_DELIVERY_ALREADY_ISSUED")
            journal = paper._risk  # noqa: SLF001 -- Original producer's own journal.
            if journal is None:
                raise error_kind("PAPER_PRIMARY_QUERY_COMPLETION_ORIGINAL_JOURNAL_REQUIRED")
            actual = journal._event(writer, publication_id)  # noqa: SLF001 -- Actual id returned by this original append.
            data = data_kind(
                current,
                verified_query_kind(actual, canonical_bytes(actual.payload), captured.record.key),
                captured.served,
                planned,
            )
            delivery = delivery_kind()
            record = (writer, journal, paper, work, captured, disposition, data, False)
            validate(record)
            identity = id_of(delivery)

            def discard(key: weakref.ReferenceType[object]) -> None:
                active_pop(key, None)
                if key_get(identity) is key:
                    key_pop(identity, None)

            key = reference(delivery, discard)
            active[key] = record
            keys[identity] = key
            issued[work] = reference(delivery)
            return delivery

    return _Implementation.issue


def _build_primary_query_native_query_completion_inputs(
    values: tuple[Any, ...],
) -> Callable[..., Any]:
    (
        delivery_kind,
        active,
        active_values,
        error_kind,
        id_of,
        key_get,
        kind_of,
        length_of,
        original,
        tuple_of,
        validate,
        work_check,
        work_code,
        work_kind,
        work_scope,
    ) = values

    class _Implementation:
        @staticmethod
        def _native_query_completion_inputs(
            writer: WriterConnection, journal: PaperRiskRepository, delivery: object | None = None
        ) -> _PrimaryQueryFullData | None:
            if delivery is None:
                candidates = tuple_of(
                    record
                    for record in active_values()
                    if record[0] is writer and record[1] is journal
                )
                if not candidates:
                    return None
                if length_of(candidates) != 1:
                    raise error_kind("PAPER_PRIMARY_QUERY_ONE_ORIGINAL_FULL_REQUIRED")
                record = candidates[0]
            else:
                if kind_of(delivery) is not delivery_kind:
                    raise error_kind("PAPER_PRIMARY_QUERY_UNISSUED_COMPLETION_DELIVERY")
                key = key_get(id_of(delivery))
                record = None if key is None or key() is not delivery else active.get(key)
                if record is None or record[0] is not writer or record[1] is not journal:
                    raise error_kind("PAPER_PRIMARY_QUERY_UNISSUED_COMPLETION_DELIVERY")
            if (
                kind_of(record[3]) is not work_kind
                or work_check.__code__ is not work_code
                or work_check.__globals__ is not work_scope
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_WORK_REQUIRED")
            work_check(record[3], caller=False)
            original()
            if record is None:
                return None
            if not writer.transaction_active:
                if delivery is None:
                    return None
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_FULL_REQUIRED")
            if delivery is not None and not record[-1]:
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_CONSUMER_REQUIRED")
            checked_data: _PrimaryQueryFullData = validate(record)
            return checked_data

    return _Implementation._native_query_completion_inputs  # noqa: SLF001 -- Defining callback construction only.


def _build_primary_query_complete_primary_effects_with_query(
    values: tuple[Any, ...],
) -> Callable[..., Any]:
    (
        delivery_kind,
        active,
        active_get,
        append_completion,
        error_kind,
        id_of,
        key_get,
        kind_of,
        original,
        own_fields,
        paper_kind,
        read_check_fn,
        validate,
        work_check,
        work_code,
        work_kind,
        work_scope,
    ) = values

    class _Implementation:
        @staticmethod
        def _complete_primary_effects_with_query(
            self: PaperRepository,  # noqa: PLW0211 -- Installed original PaperRepository method.
            writer: WriterConnection,
            delivery: object,
        ) -> tuple[tuple[str, str], ...]:
            if kind_of(self) is not paper_kind:
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_SOURCE_REQUIRED")
            journal = own_fields(self, "__dict__").get("_risk")
            if kind_of(delivery) is not delivery_kind:
                raise error_kind("PAPER_PRIMARY_QUERY_UNISSUED_COMPLETION_DELIVERY")
            key = key_get(id_of(delivery))
            record = None if key is None or key() is not delivery else active_get(key)
            if record is None or record[1] is not journal or record[2] is not self or record[-1]:
                raise error_kind("PAPER_PRIMARY_QUERY_UNISSUED_OR_USED_COMPLETION_DELIVERY")
            if (
                kind_of(record[3]) is not work_kind
                or work_check.__code__ is not work_code
                or work_check.__globals__ is not work_scope
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_WORK_REQUIRED")
            work_check(record[3], caller=False)
            original()
            check = read_check_fn(self, writer, record[4].deadline_ns)
            with writer.read_budget(check):
                validate(record)
                key = key_get(id_of(delivery))
                if key is None or key() is not delivery:
                    raise error_kind("PAPER_PRIMARY_QUERY_UNISSUED_COMPLETION_DELIVERY")
                active[key] = (*record[:-1], True)
            completed: tuple[tuple[str, str], ...] = append_completion(
                record[1], writer, delivery, read_check=check
            )
            return completed

    return _Implementation._complete_primary_effects_with_query  # noqa: SLF001 -- Defining callback construction only.


def _build_primary_query_release(
    values: tuple[Any, ...],
) -> Callable[..., Any]:
    (
        active_pop,
        id_of,
        key_pop,
    ) = values

    class _Implementation:
        @staticmethod
        def release(delivery: object | None) -> None:
            if delivery is not None:
                identity = id_of(delivery)
                key = key_pop(identity, None)
                if key is not None:
                    active_pop(key, None)

    return _Implementation.release


def _build_primary_query_publish_native_primary_query(  # noqa: C901 -- One original publisher/physical-accounting callback.
    values: tuple[Any, ...],
) -> Callable[..., Any]:
    (
        _complete_primary_effects_with_query,
        any_true,
        error_kind,
        issue,
        kind_of,
        original,
        own_fields,
        paper_methods,
        release,
        work_check,
        work_code,
        work_kind,
        work_scope,
    ) = values

    class _Implementation:
        @staticmethod
        def _publish_native_primary_query(  # noqa: C901, PLR0915 -- One original Writer FULL and physical-result accounting boundary.
            self: PaperRepository,  # noqa: PLW0211 -- Installed original PaperRepository method.
            work: NativePaperWork,
            captured: _NativePaperQueryInput,
        ) -> PaperObservedCalculation:
            """Same owned Writer FULL for one authenticated QUERY, without a venue write."""
            if (
                kind_of(work) is not work_kind
                or work_check.__code__ is not work_code
                or work_check.__globals__ is not work_scope
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_WORK_REQUIRED")
            work_check(work, caller=False)
            original()
            if any_true(name in own_fields(self, "__dict__") for name in paper_methods):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_SOURCE_REQUIRED")
            if (
                type(work) is not NativePaperWork
                or work._owner is not self._native_owner  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
                or work._backend is not self._native_backend  # noqa: SLF001 -- Same original NativeWork/issuer custody.
                or work._kind is not NativePaperWorkKind.JOURNAL  # noqa: SLF001 -- Same original NativeWork kind.
            ):
                raise RepositoryConflictError("PAPER_JOURNAL_ORIGINAL_WORK_REQUIRED")
            work.check(caller=False)
            self._verify_native_owner()
            _check_native_paper_journal(work._capture.journal, caller=False)  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
            owner, financial, clock = self.owner, self.financial, self.owner.clock
            disposition = _native_query_disposition_writer(work, captured)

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
                    digest = work._capture.risk_digest  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
                    machine = self._capture_machine_pending(writer, digest)
                    served = self._primary_query_saved(
                        writer, {"plan_origin_json": captured.origin_json}
                    )
                    if (
                        machine != captured.machine
                        or current.event_id != captured.machine.publication_id
                        or captured.repository is not work._owner  # noqa: SLF001 -- Same original NativeWork owner.
                        or captured.root is not work._before  # noqa: SLF001 -- Same original NativeWork predecessor.
                        or served is not captured.served
                        or self._primary_query_source(writer, journal, cut)
                        != captured.source_before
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
                                    or captured.repository._source != captured.source_before  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
                                ):
                                    raise RepositoryConflictError(  # noqa: TRY301 -- Preserve original FULL/post-FULL failure and physical accounting.
                                        "PAPER_PRIMARY_QUERY_CAPTURE_CHANGED_BEFORE_EFFECT"
                                    )
                                journal._check_primary_query(writer, value, captured.served)  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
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
                                    delivery = issue(
                                        self,
                                        writer,
                                        work,
                                        captured,
                                        disposition,
                                        (current, publication_id, planned),
                                    )
                                _complete_primary_effects_with_query(self, writer, delivery)
                            finally:
                                release(delivery)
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
                    issuer = work._capture.backend._issuer  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
                    issuer.canonical(current=False)
                    for name, _capture_source, _code, _globals, _bound in issuer.economic:
                        if name == "_native_journal_source":
                            break
                    else:
                        raise RepositoryError(  # noqa: TRY301 -- Preserve actual post-FULL supplier refusal for physical accounting.
                            "PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED"
                        )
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
                        post_source = _capture_source(self, journal, writer, post_cut)
                except BaseException as failure:  # noqa: BLE001 -- Preserve the actual post-FULL error while accounting the real commit.
                    post_error = failure
                receipt = _issue_native_paper_journal_commit(
                    work, calculated, owner, publication_id, checkpoint, source=post_source
                )
                self._native_commits[work] = receipt
                self._native_machine_commits[work] = receipt, checkpoint
                self._native_journal_sources[work] = post_source, post_error
                work._machine_snapshot, work._physical_commit = checkpoint, receipt  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
                with disposition.lock:
                    disposition.markers += ("RECEIPT",)
                _account_native_paper_journal(work._owner, work, receipt)  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
                if post_error is not None:
                    raise post_error
                work._publication, work._cut = self._risk_publication, self._financial_cut  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
                return calculated

            result = owner.call(publish)
            self._native_returns[work] = result
            work._physical_result = result  # noqa: SLF001 -- Same original NativeWork/issuer/journal custody.
            return result

    return _Implementation._publish_native_primary_query  # noqa: SLF001 -- Defining callback construction only.


def _make_primary_query_completion_family(
    _guard_factory: Callable[[], Callable[[], None]] = _make_primary_query_completion_guard,
    _builders: tuple[Callable[[tuple[Any, ...]], Any], ...] = (
        _build_primary_query_validate,
        _build_primary_query_issue,
        _build_primary_query_native_query_completion_inputs,
        _build_primary_query_complete_primary_effects_with_query,
        _build_primary_query_release,
        _build_primary_query_publish_native_primary_query,
    ),
) -> tuple[Any, Any, Any, Any]:
    """One defining producer owns opaque same-FULL deliveries; no registration API."""

    class Delivery:
        __slots__ = ("__weakref__",)

    active: dict[weakref.ReferenceType[Delivery], tuple[Any, ...]] = {}
    keys: dict[int, weakref.ReferenceType[Delivery]] = {}
    issued: weakref.WeakKeyDictionary[NativePaperWork, weakref.ReferenceType[Delivery]] = (
        weakref.WeakKeyDictionary()
    )
    source_scope = globals()
    paper_kind = PaperRepository
    length_of = len
    journal_kind = PaperRiskRepository
    read_check_fn = PaperRepository._primary_read_check  # noqa: SLF001 -- Original issued Work/Store custody.
    saved_fn = PaperRepository._primary_query_saved  # noqa: SLF001 -- Original issued Work/Store custody.
    writer_owns = WriterThread.audit_connection_is_owned
    paper_methods = tuple(
        name
        for name, value in vars(paper_kind).items()
        if type(value) in (FunctionType, staticmethod, classmethod)
    )
    append_completion = PaperRiskRepository._complete_primary_effects_with_query_pending  # noqa: SLF001 -- Original issued Work/Store custody.
    verified_query_kind = VerifiedPrimaryQuery
    str_kind = str
    journal_methods = tuple(
        name
        for name, value in vars(journal_kind).items()
        if type(value) in (FunctionType, staticmethod, classmethod)
    )
    work_kind, query_kind = NativePaperWork, _NativePaperQueryInput
    connection_kind, data_kind = WriterConnection, _PrimaryQueryFullData
    kind_of, fields_of, own_fields, id_of = type, vars, object.__getattribute__, id
    paired, any_true, tuple_of, dict_of, list_kind = zip, any, tuple, dict, list
    error_kind = RepositoryConflictError
    active_pop, key_get, key_pop, reference = active.pop, keys.get, keys.pop, weakref.ref
    key_layout = tuple(vars(Delivery).items())
    key_mro, key_bases = Delivery.__mro__, Delivery.__bases__
    owner_lookups = tuple(
        (base, name, vars(base).get(name))
        for base in paper_kind.__mro__
        for name in ("__getattribute__", "__getattr__", "__dict__")
    )
    missing = object()
    primitive_bindings = tuple(
        (name, source_scope.get(name, missing))
        for name in (
            "type",
            "vars",
            "any",
            "all",
            "len",
            "tuple",
            "dict",
            "list",
            "set",
            "zip",
            "enumerate",
            "next",
            "str",
            "int",
            "bool",
            "bytes",
            "isinstance",
            "getattr",
            "hasattr",
            "range",
            "min",
            "max",
            "sum",
            "cast",
        )
    )
    surfaces: tuple[tuple[Any, ...], ...] = ()
    closed_role_width = length_of(("code", "closure", "cells", "defaults", "keywords"))
    work_check = NativePaperWork.check
    work_code, work_scope = work_check.__code__, work_check.__globals__
    active_get, active_values = active.get, active.values

    class _Operations:
        @staticmethod
        def original() -> None:
            # Work.check already enters the authentic issuer. Missing closed roles
            # remain a typed no-effect refusal until the separate Native lease joins them.
            issuer: Any = source_scope.get("_NATIVE_PAPER_ISSUER")
            expected = (
                ("_publish_native_primary_query", _publish_native_primary_query, True),
                (
                    "_complete_primary_effects_with_query",
                    _complete_primary_effects_with_query,
                    True,
                ),
                ("_native_query_completion_inputs", _native_query_completion_inputs, False),
                ("_primary_query_completion_originals", original, False),
            )
            rows = tuple_of(
                row for row in issuer.economic if any_true(row[0] == item[0] for item in expected)
            )
            if (
                length_of(rows) != length_of(expected)
                or any_true(
                    not any_true(
                        name == row[0]
                        and fn is row[1]
                        and method is row[4]
                        and kind_of(row[2]) is tuple_of
                        and length_of(row[2]) == closed_role_width
                        for row in rows
                    )
                    for name, fn, method in expected
                )
                or source_scope.get("_primary_query_completion_originals") is not original
                or (
                    source_scope.get("PaperRepository") is not paper_kind
                    or source_scope.get("_native_query_completion_inputs")
                    is not _native_query_completion_inputs
                    or fields_of(paper_kind).get("_publish_native_primary_query")
                    is not _publish_native_primary_query
                    or fields_of(paper_kind).get("_complete_primary_effects_with_query")
                    is not _complete_primary_effects_with_query
                    or any_true(
                        fields_of(base).get(name) is not value
                        for base, name, value in owner_lookups
                    )
                    or any_true(
                        source_scope.get(name, missing) is not value
                        for name, value in primitive_bindings
                    )
                    or Delivery.__mro__ is not key_mro
                    or Delivery.__bases__ is not key_bases
                    or any_true(
                        fields_of(Delivery).get(name) is not value for name, value in key_layout
                    )
                    or any_true(
                        name not in dict_of(key_layout)
                        and not (
                            name == "__slotnames__" and kind_of(value) is list_kind and not value
                        )
                        for name, value in fields_of(Delivery).items()
                    )
                    or any_true(
                        fn.__code__ is not code
                        or fn.__globals__ is not namespace
                        or fn.__closure__ is not closure
                        or fn.__defaults__ is not defaults
                        or fn.__kwdefaults__ is not keywords
                        or any_true(
                            cell.cell_contents is not value
                            for cell, value in paired(closure or (), cells, strict=True)
                        )
                        for fn, code, namespace, closure, cells, defaults, keywords in surfaces
                    )
                )
            ):
                raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_PRODUCER_REQUIRED")
            operands_current()

    original = _Operations.original
    validate = _builders[0](
        (
            any_true,
            connection_kind,
            data_kind,
            dict_of,
            error_kind,
            journal_kind,
            journal_methods,
            kind_of,
            own_fields,
            paper_kind,
            query_kind,
            saved_fn,
            str_kind,
            work_check,
            work_code,
            work_kind,
            work_scope,
            writer_owns,
        )
    )
    issue = _builders[1](
        (
            Delivery,
            active,
            active_pop,
            data_kind,
            error_kind,
            id_of,
            issued,
            key_get,
            key_pop,
            keys,
            kind_of,
            original,
            reference,
            validate,
            verified_query_kind,
            work_check,
            work_code,
            work_kind,
            work_scope,
        )
    )
    _native_query_completion_inputs = _builders[2](
        (
            Delivery,
            active,
            active_values,
            error_kind,
            id_of,
            key_get,
            kind_of,
            length_of,
            original,
            tuple_of,
            validate,
            work_check,
            work_code,
            work_kind,
            work_scope,
        )
    )
    _complete_primary_effects_with_query = _builders[3](
        (
            Delivery,
            active,
            active_get,
            append_completion,
            error_kind,
            id_of,
            key_get,
            kind_of,
            original,
            own_fields,
            paper_kind,
            read_check_fn,
            validate,
            work_check,
            work_code,
            work_kind,
            work_scope,
        )
    )
    release = _builders[4](
        (
            active_pop,
            id_of,
            key_pop,
        )
    )
    _publish_native_primary_query = _builders[5](
        (
            _complete_primary_effects_with_query,
            any_true,
            error_kind,
            issue,
            kind_of,
            original,
            own_fields,
            paper_methods,
            release,
            work_check,
            work_code,
            work_kind,
            work_scope,
        )
    )

    # One completed defining reader, before the canonical Native issuer exists.
    source_scope["_native_query_completion_inputs"] = _native_query_completion_inputs
    source_scope["_primary_query_completion_originals"] = original
    type.__setattr__(paper_kind, "_publish_native_primary_query", _publish_native_primary_query)
    type.__setattr__(
        paper_kind, "_complete_primary_effects_with_query", _complete_primary_effects_with_query
    )
    _DECLARE_NATIVE_PRIMARY_QUERY_COMPLETION()
    operands_current = _guard_factory()
    surfaces = tuple_of(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple_of(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for fn in (
            validate,
            issue,
            _native_query_completion_inputs,
            _complete_primary_effects_with_query,
            release,
            _publish_native_primary_query,
            operands_current,
        )
    )
    return (
        _publish_native_primary_query,
        _complete_primary_effects_with_query,
        _native_query_completion_inputs,
        original,
    )


(
    _PRIMARY_QUERY_PUBLISH,
    _PRIMARY_QUERY_COMPLETE,
    _native_query_completion_inputs,
    _primary_query_completion_originals,
) = _make_primary_query_completion_family()
del _make_primary_query_completion_family
del _make_primary_query_completion_guard
del (
    _build_primary_query_validate,
    _build_primary_query_issue,
    _build_primary_query_native_query_completion_inputs,
    _build_primary_query_complete_primary_effects_with_query,
    _build_primary_query_release,
    _build_primary_query_publish_native_primary_query,
)

_native_journal_source = _make_native_journal_source_capture()

_NATIVE_PAPER_ISSUER = _make_native_paper_issuer()

# Defining-module originals for the finite new startup read/physical predicate.
_NATIVE_FLAT_HISTORY = PaperRepository.native_flat_history
_NATIVE_FLAT_CHECK_HISTORY = PaperRepository._check_native_flat_history  # noqa: SLF001


# Defining original helper only; actual issued work/backend/FULL registries remain mandatory.
_PAPER_JOURNAL_CLASS = PaperRepository
_PAPER_JOURNAL_PUBLISH = PaperRepository._publish_native_journal  # noqa: SLF001 -- Defining original, no callable donation.
_PAPER_JOURNAL_CODE = _PAPER_JOURNAL_PUBLISH.__code__
_PAPER_JOURNAL_GLOBALS = _PAPER_JOURNAL_PUBLISH.__globals__

_PAPER_SYSTEM_PUBLISH = PaperRepository._publish_native_system  # noqa: SLF001 -- Defining original, never current consumer capture.
_PAPER_SYSTEM_CODE = _PAPER_SYSTEM_PUBLISH.__code__
_PAPER_SYSTEM_GLOBALS = _PAPER_SYSTEM_PUBLISH.__globals__

_PAPER_SYSTEM_RETURN = PaperRepository._verify_native_system_return  # noqa: SLF001 -- Original defining verifier, no dynamic method callback.
_PAPER_SYSTEM_RETURN_CODE = _PAPER_SYSTEM_RETURN.__code__
_PAPER_SYSTEM_RETURN_GLOBALS = _PAPER_SYSTEM_RETURN.__globals__

_PAPER_SYSTEM_SOURCE_MRO = _PAPER_JOURNAL_CLASS.__mro__
_PAPER_SYSTEM_SOURCE_LOOKUPS = tuple(
    (base, name, vars(base).get(name))
    for base in _PAPER_SYSTEM_SOURCE_MRO
    for name in ("__getattribute__", "__getattr__", "__dict__")
)


def _native_system_return_owner(value: PaperRepository) -> PaperRepository:
    """Fixed defining fence BEFORE the new return callback; identity only, not permission."""
    if (
        type(value) is not _PAPER_JOURNAL_CLASS
        or PaperRepository is not _PAPER_JOURNAL_CLASS
        or _PAPER_JOURNAL_CLASS.__mro__ != _PAPER_SYSTEM_SOURCE_MRO
        or any(
            vars(base).get(name) is not original
            for base, name, original in _PAPER_SYSTEM_SOURCE_LOOKUPS
        )
        or vars(_PAPER_JOURNAL_CLASS).get("_verify_native_system_return")
        is not _PAPER_SYSTEM_RETURN
        or _PAPER_SYSTEM_RETURN.__code__ is not _PAPER_SYSTEM_RETURN_CODE
        or _PAPER_SYSTEM_RETURN.__globals__ is not _PAPER_SYSTEM_RETURN_GLOBALS
        or "_verify_native_system_return" in object.__getattribute__(value, "__dict__")
    ):
        raise RepositoryError("PAPER_SYSTEM_ORIGINAL_RETURN_VERIFIER_REQUIRED")
    return value


# One original defining completion, not a runtime caller registration.
_DECLARE_PRIMARY_EFFECT_REPLAY()
