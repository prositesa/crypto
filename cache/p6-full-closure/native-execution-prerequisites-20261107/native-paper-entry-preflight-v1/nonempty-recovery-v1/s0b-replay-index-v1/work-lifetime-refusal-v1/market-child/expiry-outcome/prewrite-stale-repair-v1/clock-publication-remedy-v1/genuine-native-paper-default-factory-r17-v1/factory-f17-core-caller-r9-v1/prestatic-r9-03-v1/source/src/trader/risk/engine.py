"""The risk gate of the application layer (Phase 4; ARCHITECTURE AR-P-04, task R11).

RiskEngine.evaluate is the executable path (P4:1121-1128, RK-12, INV-20): one admission
lock per book for risk increases, the SAME collector as the preview, the L0 evaluate, an
independent verify_approval, the RiskCheckRecord committed BEFORE the answer returns and,
on an approved entry, the reservation in the same memory unit. RiskEngine.recheck (RK-13,
H5-02, task R11-C8) judges an approval again before dispatch when a governing input moved,
replacing its reservation in one unit. dry_run and feasibility preview with no effect.

Across venues (multi-venue task MV14b): a packet with the AGGREGATE scope of the collector is
decided by min(VENUE layer, AGGREGATE layer) in L0 and verified with it; the engine binds the
scope to its own book (every state slot from its repository, never the provider's). The
admission lock stays ONE per BOOK, never one per (book, venue): an entry on one venue changes
what the AGGREGATE layer allows on every other, so increases of one book on any venue are
decided and committed one at a time.

The injected provider is declared read-only, not authenticated or isolated.
Packets and previews establish no native ENTRY, current fee/source evidence,
temporal admission, lifecycle execution or durable authority. The repository and
the EmergencyJournal default are Phase 4 memory sinks; the durable store is Phase 5.
Nothing here sends, dispatches or reads a host clock, id or random source.
"""

import sys
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, replace
from types import FunctionType, ModuleType
from typing import TYPE_CHECKING, Annotated, Final, Protocol, runtime_checkable

from pydantic import Field, StrictStr, TypeAdapter

from trader.risk.durable_repository import DurableRiskRepository
from trader.risk.inputs import GuardSelection, NativeStageA, RepositoryClock, RiskCollector
from trader.risk.memory_store import (
    AdmissionStamp,
    BookSnapshot,
    CashBudgetRejected,
    Committed,
    ContextBinding,
    DecisionReceipt,
    DecisionRequest,
    EvaluationRequest,
    InvalidCommit,
    NativeRiskRepository,
    PreparedDecision,
    RecheckRequest,
    RequestConflict,
    Stale,
    _model,
)
from trader.risk.native_paper import NativePaperRiskRepository
from trader.risk.paper_prepared import (
    NativePaperPreparedEntry,
    _complete_native_paper_entry_engine,
    _prepare_native_paper_entry,
)
from trader.risk.prepared import PreparedEntry, _issue_prepared_entry, _retire_prepared_entry
from trader.risk.reservations import reservation_spec_from_context
from trader_domain.candles import parse_timeframe
from trader_domain.risk_book import RiskScope
from trader_domain.risk_ceilings import guard_snapshot_hash
from trader_domain.risk_codes import RiskCode, catalogue_order
from trader_domain.risk_evaluate import (
    AggregateContext,
    DerivedInputs,
    EvaluationPolicy,
    classify_effect,
    decision_policy_hash,
    evaluate,
    evaluate_minimum,
)
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import (
    ENTRY_ACTIONS,
    IntentAction,
    IntentEffect,
    RiskBook,
    TradeIntent,
)
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_ports import AuditWriteError, GateAnswer
from trader_domain.risk_records import RiskCheckRecord, Sha256Hex, content_hash
from trader_domain.risk_replay import capture_decision_context, decode_decision_context
from trader_domain.risk_reservations import (
    ReservationLedger,
    ReservationPhase,
    ReservationSpec,
    expire,
    reservation_views,
    reserve,
    revoke,
)
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import (
    FeasibilityAnswer,
    GateReport,
    RiskVerdict,
    VerdictDecision,
    check_record,
)
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from contextlib import AbstractAsyncContextManager, _AsyncGeneratorContextManager

    from trader.risk.paper_prepared import _PreparedFunction
    from trader_domain.guard_wire import VenueGuardFacts
    from trader_domain.risk_ceilings import PaperNativeVenueFacts
    from trader_domain.venues import VenueId

    type _PreparationBoundary = tuple[
        _PreparedFunction, _PreparedFunction, _PreparedFunction, _PreparedFunction
    ]
    type _PreparationBodyBuilder = Callable[
        [_PreparationBoundary],
        Callable[[RiskEngine, TradeIntent], AsyncIterator[NativePaperPreparedEntry]],
    ]


_PREPARED_NATIVE_TYPE: Callable[[object], type[object]] = ().__class__.__class__
_PREPARED_NATIVE_TUPLE: type[tuple[object, ...]] = ().__class__

ENGINE_VERSION: Final = "p4-r11"
"""The label of the verdicts this engine makes itself (faults, duplicates); L0 labels its own."""

_ATTEMPTS: Final = 4
"""Engineering work bound on lost publication races of one evaluation (a moved book or audit
head, or any root replaced during an increase's collection): not a risk limit or a time
(precedent risk_reservations.py:41-42). Exhaustion refuses an increase (RISK.CALC_FAILURE) and
journals a reduction. Guard, paper configuration, clock and market publications replace the
root without moving the book's stamp, so an increase whose collection overlaps one is collected
again: a publisher faster than one collection can starve increases (refused, never approved)."""

_UNREAD_MOMENT: Final = 0
"""The record time of a verdict made before any decision moment was read (a request or
collection fault): the collector's own unread moment (inputs.py), never a host clock."""

_MAY_REDUCE: Final = frozenset(
    {
        IntentAction.REDUCE,
        IntentAction.CLOSE,
        IntentAction.CANCEL_ENTRY,
        IntentAction.MOVE_PROTECTION,
    }
)
"""The actions classify_effect can call reducing; every other action increases risk."""

_RECHECKABLE: Final = frozenset({ReservationPhase.RESERVED, ReservationPhase.EXPIRED})
"""The phases of a prior's reservation a recheck may supersede: never dispatched (L0 revoke).
DISPATCHED, UNKNOWN and terminal ones are refused (decision D10)."""

_SIZE_FIELDS: Final = (
    "binding_constraint",
    "binding_scope",
    "approved_quantity",
    "approved_notional_usd",
    "approved_notional_fraction",
    "effective_leverage",
    "margin_type",
    "margin_asset",
    "max_loss_fraction",
    "worst_case_loss_r",
    "risk_reward_net",
    "liq_price_estimate",
    "liq_distance_fraction",
    "liq_required_fraction",
    "cvar_contribution_fraction",
    "valid_until_utc_ns",
    "reservation_id",
)
"""The verdict fields an approval fills and a refusal empties (risk_verdict.py _SIZE_FIELDS
with the binding constraint, the validity and the reservation)."""

_HASH: Final = TypeAdapter(Sha256Hex)
_ENGINE_LABEL: Final[TypeAdapter[str]] = TypeAdapter(
    Annotated[StrictStr, Field(pattern=r"^[0-9A-Za-z][0-9A-Za-z.+_-]{0,31}$")]
)
"""RiskVerdict.engine_version's own grammar (risk_verdict.py _EngineVersion)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PreviewPacket:
    """Detached historical inputs; no approval, donated state or source grant.

    ``aggregate`` is the AGGREGATE scope of an entry on a book connected to more than one
    venue (the collector's, task MV14b; None otherwise and for every reduction). Its state slots
    are the provider's copies: the engine replaces them with its repository's own.
    """

    intent: TradeIntent
    expected: AdmissionStamp
    inputs: RiskInputs
    limits: RiskLimitSet | None
    policy: EvaluationPolicy | None
    derived: DerivedInputs | None
    stage_a: NativeStageA | None
    aggregate: AggregateContext | None = None


class PreviewSource(Protocol):
    """Supply detached, schema-valid original domain facts without any writes.

    No clock refresh, IDs, expiry or lifecycle ingestion. Reductions deliberately
    do not traverse and revalidate the whole entry graph supplied by this port.
    """

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        """Receive request/stamp copies, never the engine's private book view."""
        ...


async def _collect_preview_packet(
    engine: "RiskEngine",
    intent: TradeIntent,
    stamp: AdmissionStamp,
    offline_guard: GuardSelection | None,
) -> PreviewPacket:
    def native_collection_source() -> tuple[PreviewSource, FunctionType] | None:
        native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
        if (
            (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
            or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
            or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
            or (
                (module_kind := ModuleType) is None
                or native_type(module_kind) is not native_kinds[0]
            )
            or (not module_kind.__flags__ & 1 << 8)
            or module_kind.__flags__ & 1 << 9
            or (module_kind.__name__ != "module")
            or (module_kind.__mro__.__len__() != ("module", "object").__len__())
            or (module_kind.__mro__[1] is not ().__class__.__base__)
            or (
                (sys_module := defining_home.get("sys")) is None
                or sys_module is not sys
                or native_type(sys_module) is not module_kind
            )
            or (
                (sys_frame := sys_module.__dict__.get("_getframe")) is None
                or native_type(sys_frame) is not [].append.__class__
            )
            or (sys_frame.__name__ != "_getframe")
            or (sys_frame.__self__ is not sys_module)
            or (
                (module_cache := sys_module.__dict__.get("modules")) is None
                or native_type(module_cache) is not {}.__class__
            )
            or (
                (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                or native_type(canonical_source) is not module_kind
            )
            or (
                (canonical_parent := module_cache.get("trader.risk")) is None
                or native_type(canonical_parent) is not module_kind
            )
            or (
                (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                or native_type(canonical_native) is not module_kind
            )
            or (
                (preparation_home := canonical_source.__dict__) is None
                or native_type(preparation_home) is not {}.__class__
            )
            or (
                native_type(_prepare_native_paper_entry) is not (native_function := native_kinds[1])
            )
            or (native_type(_prepare_native_paper_entry.__dict__) is not {}.__class__)
            or (
                (source_body := _prepare_native_paper_entry.__dict__.get("__wrapped__")) is None
                or native_type(source_body) is not native_function
            )
            or (source_body.__globals__ is not preparation_home)
            or (
                "_operating_parent" not in preparation_home
                or preparation_home["_operating_parent"] is not canonical_parent
            )
            or (
                "_operating_native_module" not in preparation_home
                or preparation_home["_operating_native_module"] is not canonical_native
            )
            or ("_operating_metadata" not in preparation_home)
            or (
                (parent_metadata := preparation_home["_operating_metadata"]) is None
                or native_type(parent_metadata) is not native_tuple
            )
            or (
                parent_metadata.__len__()
                != (
                    "module",
                    "namespace",
                    "kind",
                    "mro",
                    "image",
                    "operations",
                    "helpers",
                ).__len__()
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                is not parent_metadata
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                is not preparation_home.get("_operating_origin")
            )
            or (
                "ModuleType" not in preparation_home
                or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
            )
            or (
                (parent_home := parent_metadata[1]) is None
                or native_type(parent_home) is not {}.__class__
            )
            or (parent_metadata[0] is not canonical_parent)
            or (parent_home is not canonical_parent.__dict__)
            or (parent_metadata[0].__dict__ is not parent_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
            )
            or (
                "_operating_parent" not in preparation_home
                or parent_metadata[0] is not preparation_home["_operating_parent"]
            )
            or (
                "_operating_home" not in preparation_home
                or parent_home is not preparation_home["_operating_home"]
            )
            or (native_type(parent_metadata[5]) is not native_tuple)
            or (parent_metadata[5].__len__() != ("declare", "require").__len__())
            or (native_type(parent_metadata[6]) is not native_tuple)
            or (parent_metadata[6].__len__() != ("check", "role").__len__())
            or (
                True
                in native_tuple(
                    native_type(pair) is not native_tuple
                    or pair.__len__() != ("name", "role").__len__()
                    or native_type(pair[0]) is not "".__class__
                    or (native_type(pair[1]) is not native_tuple)
                    or (
                        pair[1].__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                    )
                    or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                    for pair in parent_metadata[5]
                )
            )
            or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
            or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_tuple(pair[1] for pair in parent_metadata[5])
                    + parent_metadata[6]
                )
            )
            or (
                "_operating_origin" not in preparation_home
                or (native_origin := parent_metadata[5][1][1][0]())
                is not preparation_home["_operating_origin"]
            )
            or (native_type(native_origin) is not parent_metadata[2])
            or (
                "ModuleType" not in preparation_home
                or native_type(native_module := native_origin[0])
                is not preparation_home["ModuleType"]
            )
            or (native_module is not canonical_native)
            or (
                (native_home := native_origin[1]) is None
                or native_type(native_home) is not {}.__class__
            )
            or (native_module.__dict__ is not native_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
            )
            or (
                "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
            )
            or (native_type(native_origin[3]) is not native_tuple)
            or (native_origin[3].__len__() != ("check", "require").__len__())
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_origin[3]
                )
            )
            or (
                "_system_execution_originals" not in native_home
                or native_home["_system_execution_originals"] is not native_origin[3][0][0]
            )
            or (
                "_require_native_paper_system_execution" not in native_home
                or native_home["_require_native_paper_system_execution"]
                is not native_origin[3][1][0]
            )
            or (native_origin[3][0][0]() is not None)
            or (
                (
                    actual_native_current := native_origin[3][1][0](
                        native_origin[2], "_operating_preparation_current"
                    )
                )
                is None
                or native_type(actual_native_current) is not native_function
            )
            or (actual_native_current(), False)[1]
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        origin = preparation_home["_engine_metadata_origin"](_NATIVE_PAPER_ENTRY_PREPARATION)
        if origin is None:
            raise InvalidCommit("PAPER_PREPARATION_UNISSUED_ENGINE_METADATA")
        surface = origin[0]
        carrier = (value for name, value in surface.slots if name == "_native_collection_carrier").__next__()
        if native_type(carrier) is not preparation_home["MethodType"]:
            raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        if surface.cls.__dict__.get("_native_collection_carrier") is not carrier:
            raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
        result: tuple[PreviewSource, FunctionType] | None = carrier.__func__(engine)
        return result
    native_collection = native_collection_source()
    if native_collection is not None:
        native_source, collect_original = native_collection
        return await collect_original(native_source, intent, stamp)
    source: PreviewSource = getattr(engine, "_source")
    if offline_guard is not None and type(source) is RiskCollector:
        return await source.collect_preview(intent, stamp, offline_guard=offline_guard)
    return await source.collect(intent, stamp)


@runtime_checkable
class ReservationIds(Protocol):
    """Name the reservation of one approved entry; called once per decision, after collection,
    under the book's admission lock, and never by a preview."""

    def next_id(self, intent: TradeIntent, stamp: AdmissionStamp) -> str:
        """A reservation id (1-128 printable ASCII) for ``intent`` decided at ``stamp``."""
        ...


@dataclass(frozen=True, slots=True)
class DerivedReservationIds:
    """Reservation ids derived from the book, the intent id and the admission stamp.

    No uuid, random source or clock (test_risk_static): the same intent at the same stamp is
    the same id and two intents never share one. Each commit of an intent (its evaluation,
    then each recheck that replaces it) moves the book's revision, so a committed id is never
    derived again.
    """

    def next_id(self, intent: TradeIntent, stamp: AdmissionStamp) -> str:
        """``rsv_`` + the first 40 hex digits of the SHA-256 of the canonical coordinates."""
        if type(intent) is not TradeIntent or type(stamp) is not AdmissionStamp:
            raise TypeError("a reservation id needs an exact TradeIntent and AdmissionStamp")
        if stamp.book is not intent.book:
            raise ValueError("the stamp belongs to another book")
        digest = content_hash(
            {
                "kind": "RESERVATION_ID",
                "book": intent.book.value,
                "intent_id": intent.intent_id,
                "revision": stamp.revision,
                "audit_head": stamp.audit_head,
            }
        )
        return f"rsv_{digest[:40]}"


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditFailure:
    """One verdict whose record could not be written (INV-20).

    ``record`` is the sealed RiskCheckRecord the repository refused (linked to the head it saw),
    for Audit to merge later; ``error`` names the failure (its type and short message, which the
    ports keep free of record content).
    """

    intent: TradeIntent
    answer: GateAnswer
    record: RiskCheckRecord | None
    error: str


@runtime_checkable
class EmergencyJournalSink(Protocol):
    """The port to the EmergencyJournal: where a risk-reducing verdict whose record could not
    be written goes (INV-20, SECURITY 9.2). The component itself is Phase 5's (AR-P-05), so
    this phase names only its port (tests/architecture/rules/scope.py LATER_PHASE_CLASSES)."""

    def append(self, failure: AuditFailure) -> None:
        """Keep ``failure``; may raise, and the reduction is still returned."""
        ...


class MemoryEmergencyJournal:
    """Phase 4 memory sink; the durable store is Phase 5.

    Keeps each failure in order for the process lifetime, unlike the fsynced, hash-chained
    file of SECURITY 9.2 (P4:1143; GLOSSARY ``EmergencyJournal``).
    """

    def __init__(self) -> None:
        self._failures: list[AuditFailure] = []

    def append(self, failure: AuditFailure) -> None:
        """Keep ``failure``."""
        if type(failure) is not AuditFailure:
            raise TypeError("the journal keeps exact AuditFailure values")
        self._failures.append(failure)

    @property
    def failures(self) -> tuple[AuditFailure, ...]:
        """Every failure kept, oldest first."""
        return tuple(self._failures)


@dataclass(frozen=True, slots=True)
class _Citations:
    """The evidence references of a record (RiskCheckRecord ceiling, guard and sequence)."""

    ceiling_set_sha256: str | None = None
    guard_facts_sha256: str | None = None
    facts_seq: int | None = None


@dataclass(frozen=True, slots=True)
class _Under:
    """The request a decision commits under: an evaluation, or a recheck superseding its prior's
    reservation (None when the prior holds none)."""

    request: DecisionRequest
    superseded: str | None = None

    def base(self, ledger: ReservationLedger, at_utc_ns: int) -> ReservationLedger:
        """The ledger the decision builds on: ``ledger`` less the superseded reservation,
        revoked at the decision record's moment as the store revokes it. A reservation L0 may
        not revoke (dispatched, unknown, terminal) raises ValueError."""
        if self.superseded is None:
            return ledger
        return revoke(ledger, self.superseded, at_utc_ns).ledger

    def unit(
        self,
        expected: AdmissionStamp,
        answer: GateAnswer,
        records: tuple[RiskCheckRecord, ...],
        binding: ContextBinding | None,
        spec: ReservationSpec | None,
        ledger: ReservationLedger,
    ) -> PreparedDecision:
        """The unit of one decision under this request (no state update); the store finds the
        superseded reservation itself, from the recheck's prior."""
        return PreparedDecision(self.request, expected, answer, (), records, binding, spec, ledger)


@dataclass(frozen=True, slots=True)
class _View:
    """The operands of one increase, bound to the private book at the decision's stamp;
    ``ledger`` is the one the decision builds on (a recheck's prior revoked); ``aggregate`` the
    AGGREGATE scope bound to the book's own state slots (None without one)."""

    snapshot: BookSnapshot
    inputs: RiskInputs
    limits: RiskLimitSet | None
    state: RiskState | None
    policy: EvaluationPolicy | None
    ledger: ReservationLedger
    aggregate: AggregateContext | None = None


@dataclass(frozen=True, slots=True)
class _Retry:
    """The book or the root moved during this attempt; the decision is collected again."""


@dataclass(frozen=True, slots=True)
class _Plain:
    """A verdict without payload (a fault or a refusal) to record with a plain record, under
    ``under`` (None: the intent's evaluation)."""

    answer: GateAnswer
    at_utc_ns: int
    citations: _Citations
    under: _Under | None = None


@dataclass(frozen=True, slots=True)
class _Unit:
    """A complete decision unit for the repository's one atomic commit."""

    answer: GateAnswer
    unit: PreparedDecision
    citations: _Citations
    reducing: bool
    under: _Under | None = None  # the request it commits under (None: the evaluation)


@dataclass(frozen=True, slots=True)
class _Reading:
    """What one recheck attempt read: the root and stamp it read at, the book, the phase of the
    prior's reservation (None: it holds none) and the bound packet."""

    root: object
    expected: AdmissionStamp
    snapshot: BookSnapshot
    phase: ReservationPhase | None
    packet: PreviewPacket


_RETRY: Final = _Retry()


def _serves(value: object, port: type) -> bool:
    """True when ``value`` has every method of the runtime-checkable Protocol ``port``."""
    return isinstance(value, port)


def _require(condition: object) -> None:
    if not condition:
        raise ValueError("preview association or repository view is unavailable")


def _stamp(repository: NativeRiskRepository, book: RiskBook) -> tuple[object, AdmissionStamp]:
    root = repository._capture_root()  # noqa: SLF001 - immutable pointer capture only
    return root, repository._current(root, book)  # noqa: SLF001 - scalar coordinates, no graph read


def _increasing_view(repository: NativeRiskRepository, book: RiskBook) -> BookSnapshot:
    snapshot = repository.read(book)
    if snapshot is None:
        raise ValueError("book snapshot is unavailable")
    return snapshot


def _copied_stamp(stamp: AdmissionStamp) -> AdmissionStamp:
    """A separate copy for a provider; it never sees the engine's own stamp object."""
    return AdmissionStamp(stamp.book, stamp.revision, stamp.audit_head)


def _bind(
    packet: PreviewPacket, request_hash: str, expected: AdmissionStamp, book: RiskBook
) -> None:
    """The packet answers exactly this request at exactly this stamp and book."""
    _require(
        type(packet) is PreviewPacket
        and packet.expected == expected
        and type(packet.intent) is TradeIntent
        and content_hash(packet.intent) == request_hash
        and type(packet.inputs) is RiskInputs
        and packet.inputs.book is book
    )


def _increase_view(
    repository: NativeRiskRepository,
    original: TradeIntent,
    packet: PreviewPacket,
    expected: AdmissionStamp,
    under: _Under | None = None,
) -> _View:
    """Bind the operands of an increase to the private book (dry_run and evaluate alike).

    Every stored reservation is counted: the packet must carry exactly the ledger's own
    projection, and an unresolved commitment blocks a new increase. A recheck (``under``
    superseding its prior's reservation) is judged on that projection less exactly the prior's
    own view, against the ledger with the prior revoked at the packet's moment. The state is the
    repository's own slot of the intent's venue scope (a detached copy), never the provider's.
    """
    # This separate detached copy was never exposed to the provider.
    snapshot = _increasing_view(repository, original.book)
    _require(snapshot.stamp == expected)
    inputs = packet.inputs.canonical_snapshot()
    ledger = snapshot.ledger
    if under is not None and under.superseded is not None:
        stored = reservation_views(ledger).views
        _require(content_hash(inputs.reservations) == content_hash(stored))
        ledger = under.base(ledger, inputs.now_utc_ns)
        kept = tuple(view for view in stored if view.reservation_id != under.superseded)
        inputs = inputs.model_copy(update={"reservations": kept}).canonical_snapshot()
    projection = reservation_views(ledger)
    _require(
        not projection.blocks_new_increases
        and content_hash(inputs.reservations) == content_hash(projection.views)
    )
    scope = RiskScope.of_venue(venue_of(original.venue))
    # The repository's own detached slot (read() copies each state), never the provider's.
    state = next(
        (item for item in snapshot.states if item.book is original.book and item.scope == scope),
        None,
    )
    limits = packet.limits
    if limits is not None:
        limits = _model(RiskLimitSet, limits)
    return _View(
        snapshot, inputs, limits, state, packet.policy, ledger, _bound_scope(packet, snapshot)
    )


def _bound_scope(packet: PreviewPacket, snapshot: BookSnapshot) -> AggregateContext | None:
    """The packet's AGGREGATE scope with every state slot of the book taken from the private
    book (``read`` copies each), never the provider's copies; None without a scope."""
    scope = packet.aggregate
    if scope is None:
        return None
    _require(type(scope) is AggregateContext)
    book = snapshot.stamp.book
    return scope.with_states(tuple(item for item in snapshot.states if item.book is book))


def _verified(
    original: TradeIntent,
    view: _View,
    limits: RiskLimitSet,
    state: RiskState,
    derived: DerivedInputs,
    policy: EvaluationPolicy,
    answer: GateAnswer,
) -> bool:
    """verify_approval on the view's operands, with its AGGREGATE scope when it has one (the
    verifier then checks both layers); without one the call is the P4 call as it always was."""
    if view.aggregate is None:
        return verify_approval(original, view.inputs, limits, state, derived, policy, answer)
    return verify_approval(
        original, view.inputs, limits, state, derived, policy, answer, aggregate=view.aggregate
    )


def _public(answer: GateAnswer) -> GateAnswer:
    """Normalize reductions and early faults too, preserving calculated economics."""
    verdict = RiskVerdict.model_validate(
        {
            **answer.verdict.model_dump(exclude_computed_fields=True),
            "dry_run": True,
            "reservation_id": None,
        }
    )
    return GateAnswer(verdict=verdict, approval=None, protection_approval=None)


def _identity_answer(
    intent: TradeIntent,
    codes: tuple[RiskCode, ...],
    *,
    kind: str,
    label: str,
    stage: str,
    engine_version: str,
    dry_run: bool,
) -> GateAnswer:
    """A labelled request identity; no fabricated RiskInputs or clock reading."""
    return GateAnswer(
        verdict=RiskVerdict(
            intent_id=intent.intent_id,
            book=intent.book,
            venue=intent.venue,
            effect=IntentEffect.RISK_INCREASING,
            decision=VerdictDecision.REJECTED,
            reason_codes=catalogue_order(codes),
            binding_constraint=None,
            approved_quantity=None,
            approved_notional_usd=None,
            approved_notional_fraction=None,
            effective_leverage=None,
            margin_type=None,
            margin_asset=None,
            max_loss_fraction=None,
            worst_case_loss_r=None,
            risk_reward_net=None,
            liq_price_estimate=None,
            liq_distance_fraction=None,
            liq_required_fraction=None,
            cvar_contribution_fraction=None,
            utilization=(),
            limit_set_hash=None,
            limit_set_status=None,
            valid_until_utc_ns=None,
            inputs_hash=content_hash({"kind": kind, "stage": stage, "intent": intent}),
            derived_hash=None,
            engine_version=engine_version,
            dry_run=dry_run,
            reservation_id=None,
            gates=GateReport(
                codes=catalogue_order(codes),
                notes=(f"{label}/{stage}: fault identity hash, not source evidence",),
            ),
        ),
        approval=None,
    )


def _fault(intent: TradeIntent, stage: str) -> GateAnswer:
    """A labelled request identity; no fabricated RiskInputs or clock reading."""
    return _identity_answer(
        intent,
        (RiskCode.CALC_FAILURE,),
        kind="DRY_RUN_COLLECTION_FAULT",
        label="DRY_RUN_FAULT",
        stage=stage,
        engine_version="p4-r11-preview",
        dry_run=True,
    )


def _refused(answer: GateAnswer, code: RiskCode) -> GateAnswer:
    """``answer`` REJECTED with ``code``: no size, payload or reservation; its identity and
    evidence hashes stay. A rejection keeps its own codes; an approval keeps none."""
    verdict = answer.verdict
    kept = verdict.reason_codes if verdict.decision is VerdictDecision.REJECTED else ()
    fields = verdict.model_dump(exclude_computed_fields=True)
    fields.update(dict.fromkeys(_SIZE_FIELDS))
    fields.update(
        {
            "decision": VerdictDecision.REJECTED,
            "reason_codes": catalogue_order({*kept, code}),
            "utilization": (),
        }
    )
    return GateAnswer(
        verdict=RiskVerdict.model_validate(fields), approval=None, protection_approval=None
    )


def _citations(policy: EvaluationPolicy | None) -> _Citations:
    """The context's ceiling hash, exact guard snapshot hash and facts sequence."""
    if policy is None:
        return _Citations()
    ceiling, guard = policy.ceiling, policy.guard
    ceiling_hash = None
    if ceiling is not None:
        try:
            ceiling_hash = _HASH.validate_python(ceiling.sha256, strict=True)
        except ValueError:
            ceiling_hash = None  # a malformed claim is not a typed citation
    if guard is None:
        return _Citations(ceiling_hash)
    return _Citations(
        ceiling_hash,
        guard_snapshot_hash(guard),
        None if guard.facts_seq < 0 else guard.facts_seq,
    )


def _error(exc: BaseException) -> str:
    """The type and short message of a port error (the ports keep record content out)."""
    return f"{type(exc).__name__}: {exc}"


def _final(step: _Unit) -> RiskCheckRecord | None:
    """The check record that ends ``step``'s unit."""
    record = step.unit.records[-1]
    return record if type(record) is RiskCheckRecord else None


def _derived(packet: PreviewPacket, inputs: RiskInputs) -> DerivedInputs | None:
    retained = packet.stage_a
    result = packet.derived
    if retained is None:
        return result
    policy = packet.policy
    if (
        type(retained) is not NativeStageA
        or policy is None
        or retained.now_utc_ns != inputs.now_utc_ns
        or retained.timeframe is not parse_timeframe(packet.intent.timeframe)
        or retained.method != policy.method
    ):
        raise ValueError("retained Stage A association differs")
    if any(
        content_hash(inputs.coin_mapping(row.key)) != content_hash(row) for row in retained.mappings
    ):
        raise ValueError("retained Stage A mapping differs")
    if result is not None and result.derived_hash != retained.derived.derived_hash:
        raise ValueError("two supplied derived graphs disagree")
    return retained.derived


# --- recheck: the governing inputs of a committed answer (RK-13) ----------------------------


def _executable(answer: GateAnswer) -> bool:
    """An approved risk increase with its payload: the only answer a caller may dispatch."""
    return answer.verdict.effect is IntentEffect.RISK_INCREASING and (
        answer.approval is not None or answer.protection_approval is not None
    )


def _phase(ledger: ReservationLedger, reservation_id: str | None) -> ReservationPhase | None:
    """The phase of a prior's reservation; None when the prior holds none (a protection
    widening). One missing from its own book's ledger raises ValueError."""
    if reservation_id is None:
        return None
    for item in ledger.items:
        if item.spec.original.reservation_id == reservation_id:
            return item.phase
    raise ValueError("the prior's reservation is not in its book's ledger")


def _kill_state(state: RiskState) -> tuple[object, ...]:
    """What opens or closes the scope to increases (RiskState.blocks): status, latch, trips."""
    return state.status, state.day.latched, state.trips


def _position_of(intent: TradeIntent, inputs: RiskInputs) -> tuple[object, ...] | None:
    """The intent instrument's position as its venue's account states it, and whether the
    venue's operating facts call it unknown (no facts: unknown); None when that account is
    unknown. The exchange's liquidation estimate moves with the market and is not the
    position."""
    venue = venue_of(intent.venue)
    account = inputs.account(venue)
    if account is None:
        return None
    key = intent.instrument_key
    facts = inputs.operating_of(venue)
    held = account.position(key)
    return (
        facts is None or facts.position_unknown(key),
        None if held is None else held.model_dump(exclude={"liquidation_price"}),
    )


def _instrument_of(intent: TradeIntent, inputs: RiskInputs) -> tuple[object, ...] | None:
    """The symbol's state (decision D4; the symbol states of docs/GLOSSARY.md): the instrument's
    listing, its status and filters (REDUCE_ONLY), without the time it was read, and whether the
    symbol is EXCLUDED from the active set; None when either is unknown. FROZEN is the
    position's unknown flag (``_position_of``)."""
    spec = inputs.instrument(intent.instrument_key)
    market = inputs.market(intent.instrument_key)
    if spec is None or market is None:
        return None
    return spec.model_dump(exclude={"as_of_utc_ns"}), market.quality.excluded


def _guard_kill(
    policy: EvaluationPolicy, intent: TradeIntent, now_utc_ns: int
) -> tuple[object, ...] | None:
    """What closes the scope to increases on the guard's side (risk_evaluate guard()), read at
    ``now_utc_ns``: the guard's halt, latches, instability and LIVE switch, the intent venue's
    blocks, latches, rest, switch and canary evidence, every venue's canary and withdrawal
    permission, the fast policy and the facts' provenance. None when the facts are missing or
    too old at that moment, as L0 refuses them: they cannot show the prior still holds."""
    guard, origin = policy.guard, policy.guard_origin
    if guard is None or not 0 <= now_utc_ns - guard.as_of_ns <= policy.max_guard_age_ns:
        return None
    facts = guard.venues.get(venue_of(intent.venue))
    if facts is None:
        return None
    rest = facts.drawdown_rest_until_ns
    venues: Mapping[VenueId, VenueGuardFacts | PaperNativeVenueFacts] = guard.venues
    return (
        policy.fast,
        None
        if origin is None
        else (origin.book, origin.source, origin.canary_source, origin.canary_other_venues),
        guard.live_on,
        guard.halt,
        guard.total_latch,
        guard.sbox_unstable,
        guard.fast_latch_total,
        facts.entry_blocked,
        facts.unrestored,
        facts.stale,
        facts.daily_latch,
        facts.fast_latch,
        rest is not None and rest > now_utc_ns,
        facts.venue_switch.state,
        facts.canary.evidence_venue,
        tuple(
            (venue, item.canary.active, item.withdrawal_permission)
            for venue, item in sorted(venues.items())
        ),
    )


def _guard_terms(policy: EvaluationPolicy) -> tuple[object, ...]:
    """The ceiling set and the guard steps (P4:1776), without the facts' time, sequence and
    headroom, which move on every read."""
    guard = policy.guard
    steps = None
    if guard is not None:
        venues: Mapping[VenueId, VenueGuardFacts | PaperNativeVenueFacts] = guard.venues
        steps = (
            guard.ceiling_set_sha256,
            guard.steps.fast,
            tuple(
                (
                    venue,
                    facts.steps.risk_per_trade,
                    facts.steps.daily_loss,
                    facts.steps.drawdown,
                    facts.steps_pending.daily,
                    facts.steps_pending.drawdown,
                    facts.b3_steps.daily_loss,
                    facts.b3_steps.drawdown,
                )
                for venue, facts in sorted(venues.items())
            ),
        )
    return _citations(policy).ceiling_set_sha256, steps


def _moved(
    original: TradeIntent, prior: DecisionReceipt, packet: PreviewPacket, snapshot: BookSnapshot
) -> bool:
    """Whether a governing input of ``prior`` moved (RK-13; P4:1130, 1776; decision D4).

    The prior's facts are its own v2 context; the current ones are the packet collected at this
    stamp and the repository's state slot of the intent's venue scope. They are: the validity
    (now >= valid_until), the limit set (its hash, the composition's gate codes and the scope's
    working limits), the scope's kill state (the state slot's and the guard's), the intent
    instrument's position, the ceiling set and the guard steps, the symbol's state, and the
    AGGREGATE scope (task MV14b: the prior's verdict names its scope through its policy hash, so
    the prior's policy with the scope bound now must name the same hash; a scope that appeared,
    went or changed in any fact, another venue's stop included, has moved). A fact missing now,
    or guard facts too old now, differ from the prior's, which an approval always had, so they
    count as moved.
    """
    valid_until = prior.answer.verdict.valid_until_utc_ns
    inputs = packet.inputs.canonical_snapshot()
    binding, limits, policy = prior.context, packet.limits, packet.policy
    if (
        valid_until is None
        or inputs.now_utc_ns >= valid_until
        or binding is None
        or limits is None
        or policy is None
    ):
        return True
    context = decode_decision_context(
        binding.context_bytes, expected_context_hash=binding.context_hash
    )
    then, then_policy = context.payload.decision, context.evaluation_policy()
    scope = RiskScope.of_venue(venue_of(original.venue))
    state = next(
        (item for item in snapshot.states if item.book is original.book and item.scope == scope),
        None,
    )
    return (
        state is None
        or limits.content_hash != prior.answer.verdict.limit_set_hash
        or decision_policy_hash(then_policy, _bound_scope(packet, snapshot))
        != prior.answer.verdict.policy_hash
        or policy.gate_codes != then_policy.gate_codes
        or state.working != then.pre_state.working
        or _kill_state(state) != _kill_state(then.pre_state)
        or _guard_kill(policy, original, inputs.now_utc_ns)
        != _guard_kill(then_policy, original, then.inputs.now_utc_ns)
        or _position_of(original, inputs) != _position_of(original, then.inputs)
        or _guard_terms(policy) != _guard_terms(then_policy)
        or _instrument_of(original, inputs) != _instrument_of(original, then.inputs)
    )


class RiskEngine:
    """The RiskGate of Phase 4: evaluate and recheck (executable), dry_run and feasibility
    (previews)."""

    def __init__(
        self,
        repository: NativeRiskRepository,
        source: PreviewSource,
        *,
        reservation_ids: ReservationIds | None = None,
        journal: EmergencyJournalSink | None = None,
        release_sha256: str | None = None,
        engine_version: str = ENGINE_VERSION,
    ) -> None:
        """Without ``release_sha256`` no decision context can be bound, so evaluate refuses
        every executable answer (CALC_FAILURE); previews never need it."""
        ids = DerivedReservationIds() if reservation_ids is None else reservation_ids
        sink = MemoryEmergencyJournal() if journal is None else journal
        if not (_serves(ids, ReservationIds) and _serves(sink, EmergencyJournalSink)):
            raise TypeError("reservation_ids and journal are the ports their slots name")
        try:
            release = None if release_sha256 is None else _HASH.validate_python(release_sha256)
            label = _ENGINE_LABEL.validate_python(engine_version)
        except ValueError as exc:
            raise ValueError("release_sha256 or engine_version is malformed") from exc
        self._repository = repository
        self._source = source
        self._ids = ids
        self._journal = sink
        self._release = release
        self._engine_version = label
        self._audit_failures = 0

    @property
    def audit_failures(self) -> int:
        """How many verdicts the audit could not take (INV-20): increases refused
        SYS.AUDIT_WRITE_FAILED and reductions returned unrecorded and journaled. An increase
        whose unit the store itself refuses (InvalidCommit, a pending virtual book) is refused
        CALC_FAILURE and not counted."""
        return self._audit_failures

    @asynccontextmanager
    async def prepare_paper_entry(
        self, intent: TradeIntent
    ) -> AsyncIterator[NativePaperPreparedEntry]:
        """Lease only an actual retained PAPER receipt; no new decision or TX1."""
        async with _prepare_native_paper_entry(self, intent) as prepared:
            yield prepared

    async def read_paper_setting_inputs(
        self, intent: TradeIntent, *, deadline_ns: int
    ) -> "PaperSettingInputs":
        """Read current H5 DATA; never evaluate, reserve or approve a setting/entry."""
        try:
            operation = _require_native_paper_setting_read(_NATIVE_PAPER_SETTING_READ_COMPLETION)
        except ValueError as error:
            raise InvalidCommit("PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED") from error
        if type(operation) is not _SettingFunctionType:
            raise InvalidCommit("PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED")
        operation(self)
        return await _read_native_paper_setting_inputs(self, intent, deadline_ns=deadline_ns)

    @asynccontextmanager
    async def prepare_entry(self, intent: TradeIntent) -> AsyncIterator[PreparedEntry]:
        """Hold the native book admission lease around an uncommitted E11 entry.

        All calculations, independent approval verification and v2 context capture
        come from the original decision path. Only the native FULL publisher may
        commit this data; returning it does not grant dispatch or LIVE authority.
        """
        repository = self._repository
        if type(repository) is not DurableRiskRepository:
            raise InvalidCommit("prepared entry requires the actual native durable owner")
        original = _model(TradeIntent, intent)
        if original.action not in ENTRY_ACTIONS:
            raise InvalidCommit("native entry preparation requires an entry action")
        async with repository.admission(original.book):
            known = repository.lookup(EvaluationRequest(original))
            # Follow only the genuine retained recheck chain; ExecEngine still binds
            # this latest receipt to the exact approval returned by its intake.
            while known is not None:
                following = repository.lookup(
                    RecheckRequest(original, known.records[-1].record_hash)
                )
                if following is None:
                    break
                known = following
            root: object | None = None
            if known is not None and known.answer.approval is not None:
                root = await self._retained_entry_root(original, known)
            unit = None
            if known is None:
                for _attempt in range(_ATTEMPTS):
                    step = await self._decide(original)
                    if isinstance(step, _Unit):
                        if step.reducing:
                            raise InvalidCommit("an entry preparation cannot publish a reduction")
                        unit = step.unit
                        break
                    if isinstance(step, _Plain):
                        snapshot = _increasing_view(repository, original.book)
                        cited = step.citations
                        record = check_record(
                            original,
                            step.answer.verdict,
                            prev_hash=snapshot.stamp.audit_head,
                            at_utc_ns=step.at_utc_ns,
                            ceiling_set_sha256=cited.ceiling_set_sha256,
                            guard_facts_sha256=cited.guard_facts_sha256,
                            facts_seq=cited.facts_seq,
                        )
                        unit = _Under(EvaluationRequest(original)).unit(
                            snapshot.stamp, step.answer, (record,), None, None, snapshot.ledger
                        )
                        break
                if unit is None:
                    raise InvalidCommit("native entry preparation lost every bounded race")
            prepared = _issue_prepared_entry(
                repository,
                repository._capture_root() if root is None else root,  # noqa: SLF001 - original native owner/lease pins
                original,
                unit,
                known,
            )
            try:
                yield prepared
            finally:
                _retire_prepared_entry(prepared)

    async def _retained_entry_root(self, original: TradeIntent, known: DecisionReceipt) -> object:
        """Read-only current-input check before pinning a retained receipt for native TX1."""
        repository = self._repository
        bound = self._prior(original, known.answer)
        if bound is None:
            raise InvalidCommit("native retained entry lost its exact receipt")
        for _attempt in range(_ATTEMPTS):
            root, expected = _stamp(repository, original.book)
            snapshot = _increasing_view(repository, original.book)
            if (
                snapshot.stamp == expected
                and _phase(snapshot.ledger, bound[1].superseded) is ReservationPhase.DISPATCHED
            ):
                # Already published TX1 is retry data, not a new recheck/dispatch grant.
                # Native commit still requires its exact receipt/root/event/Store record.
                if repository._capture_root() is root:  # noqa: SLF001
                    return root
                continue
            read = await self._reread(original, bound[1])
            if not isinstance(read, _Reading):
                raise InvalidCommit("native retained entry cannot revalidate current inputs")
            if repository._capture_root() is not read.root:  # noqa: SLF001
                continue
            if (
                known.after != read.snapshot.stamp
                or self._due(read.snapshot.ledger, bound[1])
                or _moved(original, known, read.packet, read.snapshot)
            ):
                raise InvalidCommit("native retained entry governing inputs changed")
            if repository._capture_root() is read.root:  # noqa: SLF001
                return read.root
        raise InvalidCommit("native retained entry lost every current-input race")

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        """Judge ``intent``, commit its record BEFORE answering, and reserve an approved entry.

        1. A request already committed under its intent id answers with that original answer
           (never renewed). Another request under the same id is REJECTED
           RISK.DUPLICATE_INTENT (with CALC_FAILURE: DUPLICATE_INTENT alone only informs) and
           nothing new is committed.
        2. A reduction takes no lock and reads no entry fact (INV-20). If its record cannot be
           written, its verdict is returned anyway, appended to the EmergencyJournal and
           counted (decision D9).
        3. An increase holds the book's admission lock (RK-12): tombstone the reservations due
           at the owned exchange-corrected time (RepositoryClock; skipped without one, so they
           stay counted), stamp, collect with the SAME source as dry_run, take the state from
           the repository, name the reservation only now, run the L0 evaluate, verify an
           approval independently, capture the v2 context and commit the record and the
           reservation as one unit. A lost race is collected again, at most _ATTEMPTS times. A
           cash refusal is committed as a REJECTED verdict. A record the audit cannot take
           gives REJECTED SYS.AUDIT_WRITE_FAILED with no payload, counted.

        Every other answer, approved or rejected, is committed before this returns, except a
        refusal whose unit the store itself refuses (REJECTED CALC_FAILURE, nothing written).

        Raises:
            TypeError: ``intent`` is not an exact, schema-valid TradeIntent.
        """
        if type(intent) is not TradeIntent:
            raise TypeError("evaluate requires a schema-valid TradeIntent")
        try:
            original = _model(TradeIntent, intent)
        except InvalidCommit as exc:
            raise TypeError("evaluate requires a schema-valid TradeIntent") from exc
        try:
            known = self._repository.lookup(EvaluationRequest(original))
        except RequestConflict:
            return self._duplicate(original)
        if known is not None:
            return known.answer
        if original.action in _MAY_REDUCE:
            reduced = await self._reduction(original)
            if reduced is not None:
                return reduced
        return await self._increase(original)

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        """Judge ``intent`` again before dispatch when a governing input of ``prior`` moved
        (RK-13, H5-02; the RiskGate signature).

        1. ``prior`` must be a committed answer of exactly this request: its evaluation's, or
           a recheck's along its chain. Any other is REJECTED CALC_FAILURE, and another
           request under the intent id RISK.DUPLICATE_INTENT (with CALC_FAILURE); nothing is
           committed. A recheck already committed for ``prior`` answers again, never renewed,
           while it is still the one to dispatch (``_successor``); else it is refused.
        2. A prior with nothing to dispatch (a refusal, a reduction) is returned unchanged.
        3. An action that may reduce is collected first without the lock, as evaluate does: a
           widening that now tightens is a reduction (its position moved), decided afresh and
           published under the recheck with no lock (INV-20), journaled if unrecorded.
        4. An approval holds the book's admission lock (RK-12): stamp, and refuse a prior whose
           reservation was dispatched or whose outcome is unknown or final (decision D10:
           REJECTED CALC_FAILURE; nothing committed or released, so it keeps blocking new
           increases; per-slice recheck is Phase 5's). Collect with the SAME source. When no
           governing input moved (``_moved``) and the owned time does not make the prior's
           reservation due, the identical ``prior`` returns: no record and no ledger change.
        5. Otherwise the reservations due at the owned time are tombstoned and the intent is
           decided afresh as evaluate decides an increase, on the packet less exactly the
           prior's own reservation, and ONE unit commits its record, revokes the prior's
           reservation and, for an approval, reserves the replacement: the remainder Phase 5
           slices against (P5:1521). A refusal revokes the prior too, and so does a collection
           that fails (it cannot show the prior still holds). Lost races, cash refusals and
           audit failures are answered as evaluate answers them.

        Raises:
            TypeError: ``intent`` is not an exact, schema-valid TradeIntent or ``prior`` not an
                exact, schema-valid GateAnswer.
        """
        if type(intent) is not TradeIntent or type(prior) is not GateAnswer:
            raise TypeError("recheck requires a schema-valid TradeIntent and GateAnswer")
        try:
            original = _model(TradeIntent, intent)
            held = _model(GateAnswer, prior)
        except InvalidCommit as exc:
            raise TypeError("recheck requires a schema-valid TradeIntent and GateAnswer") from exc
        try:
            found = self._prior(original, held)
        except RequestConflict:
            return self._duplicate(original)
        if found is None:
            return self._recheck_refusal(original, "prior")
        receipt, under = found
        known = self._successor(original, under)
        if known is not None:
            return known
        if not _executable(receipt.answer):
            return prior
        if original.action in _MAY_REDUCE:
            reduced = await self._reduction(original, under)
            if reduced is not None:
                return reduced
        async with self._repository.admission(original.book):
            return await self._recheck_admitted(original, prior, receipt, under)

    async def dry_run(
        self, intent: TradeIntent, *, offline_guard: GuardSelection | None = None
    ) -> GateAnswer:
        """Judge the original request without effects or an executable payload.

        R12 may explicitly select its offline PAPER/SIMULATION guard. Only the real collector
        supports that entry override, before it composes limits or policy. Reductions do not
        inspect the entry-only selection, and ordinary calls retain their configured sources.
        """
        return await self._preview(intent, offline_guard=offline_guard)

    async def feasibility(self, intent: TradeIntent) -> FeasibilityAnswer:
        """Check an ENTER opportunity at its exchange minimum, without effects."""
        return FeasibilityAnswer.of((await self._preview(intent, minimum_query=True)).verdict)

    # --- evaluate ---------------------------------------------------------------------------

    def _evaluate_fault(self, intent: TradeIntent, stage: str) -> GateAnswer:
        """A fault at ``stage``: REJECTED CALC_FAILURE with a labelled identity hash."""
        return _identity_answer(
            intent,
            (RiskCode.CALC_FAILURE,),
            kind="EVALUATE_FAULT",
            label="EVALUATE_FAULT",
            stage=stage,
            engine_version=self._engine_version,
            dry_run=False,
        )

    def _duplicate(self, intent: TradeIntent) -> GateAnswer:
        """Another request already holds this intent id; nothing is committed for this one."""
        return _identity_answer(
            intent,
            (RiskCode.DUPLICATE_INTENT, RiskCode.CALC_FAILURE),
            kind="EVALUATE_DUPLICATE",
            label="EVALUATE_DUPLICATE",
            stage="request",
            engine_version=self._engine_version,
            dry_run=False,
        )

    def _unwritten(self, answer: GateAnswer) -> GateAnswer:
        """INV-20 for an increase: no record, so no approval, payload or reservation."""
        self._audit_failures += 1
        return _refused(answer, RiskCode.AUDIT_WRITE_FAILED)

    def _journaled(
        self,
        intent: TradeIntent,
        answer: GateAnswer,
        record: RiskCheckRecord | None,
        error: str,
    ) -> GateAnswer:
        """INV-20 for a reduction (decision D9): returned, journaled and counted."""
        self._audit_failures += 1
        failure = AuditFailure(intent=intent, answer=answer, record=record, error=error)
        with suppress(Exception):  # a failing journal never refuses a reduction
            self._journal.append(failure)
        return answer

    async def _commit(
        self, repository: NativeRiskRepository, unit: PreparedDecision
    ) -> Committed | Stale | CashBudgetRejected:
        """Only the genuine original PAPER owner waits its retained FULL publisher.

        Memory and LIVE execute their ORIGINAL synchronous commit unchanged;
        this seam does not supply a prepared-entry lease or relax LIVE guards.
        """
        if type(repository) is NativePaperRiskRepository:
            source = self._source
            if self._repository is not repository:
                raise InvalidCommit("native PAPER RiskEngine owner changed")
            result = await repository.commit_async(unit)
            if self._repository is not repository or self._source is not source:
                repository.close()
                raise InvalidCommit("native PAPER RiskEngine owner/source changed after FULL")
            return result
        return repository.commit(unit)

    async def _record(self, intent: TradeIntent, plain: _Plain) -> GateAnswer:
        """Commit a verdict without payload with a plain record at the current stamp, under
        ``plain.under``: a recheck's revokes its prior's reservation in the same unit.

        An AuditWriteError is the INV-20 refusal (counted). Any other refusal of the store (a
        pending virtual book refuses every increase, InvalidCommit, a prior reservation that
        can no longer be revoked) is not an audit failure: the verdict, already a refusal, is
        returned REJECTED CALC_FAILURE, uncounted.
        """
        repository = self._repository
        under = _Under(EvaluationRequest(intent)) if plain.under is None else plain.under
        for _attempt in range(_ATTEMPTS):
            try:
                snapshot = _increasing_view(repository, intent.book)
                cited = plain.citations
                record = check_record(
                    intent,
                    plain.answer.verdict,
                    prev_hash=snapshot.stamp.audit_head,
                    at_utc_ns=plain.at_utc_ns,
                    ceiling_set_sha256=cited.ceiling_set_sha256,
                    guard_facts_sha256=cited.guard_facts_sha256,
                    facts_seq=cited.facts_seq,
                )
                outcome = await self._commit(
                    repository,
                    under.unit(
                        snapshot.stamp,
                        plain.answer,
                        (record,),
                        None,
                        None,
                        under.base(snapshot.ledger, plain.at_utc_ns),
                    ),
                )
            except AuditWriteError:
                return self._unwritten(plain.answer)
            except RequestConflict:
                return self._duplicate(intent)
            except Exception:  # noqa: BLE001 - a refused record refuses, never raises
                return _refused(plain.answer, RiskCode.CALC_FAILURE)
            if isinstance(outcome, Committed):
                return outcome.receipt.answer
            if not isinstance(outcome, Stale):
                return _refused(plain.answer, RiskCode.CALC_FAILURE)
        return _refused(plain.answer, RiskCode.CALC_FAILURE)

    async def _publish_reduction(self, intent: TradeIntent, step: _Unit) -> GateAnswer | None:
        """Commit a reducing verdict; None when the book moved (collect again)."""
        try:
            outcome = await self._commit(self._repository, step.unit)
        except RequestConflict:
            return self._duplicate(intent)
        except Exception as exc:  # noqa: BLE001 - INV-20: a failed record never refuses it
            return self._journaled(intent, step.answer, _final(step), _error(exc))
        if isinstance(outcome, Committed):
            return outcome.receipt.answer
        if isinstance(outcome, Stale):
            return None
        return self._journaled(intent, step.answer, _final(step), "the repository refused it")

    def _reducing_unit(
        self,
        original: TradeIntent,
        packet: PreviewPacket,
        snapshot: BookSnapshot,
        under: _Under | None = None,
    ) -> _Unit:
        """The verdict of a reduction from the position alone (no limits, state, market,
        guard or statistics), recorded at the packet's moment against ``snapshot`` under
        ``under`` (None: the intent's evaluation)."""
        under = _Under(EvaluationRequest(original)) if under is None else under
        answer = evaluate(original, packet.inputs, None, None, None, None)
        at = packet.inputs.now_utc_ns
        record = check_record(
            original,
            answer.verdict,
            prev_hash=snapshot.stamp.audit_head,
            at_utc_ns=at,
        )
        unit = under.unit(
            snapshot.stamp, answer, (record,), None, None, under.base(snapshot.ledger, at)
        )
        return _Unit(answer, unit, _Citations(), reducing=True, under=under)

    async def _reduction(
        self, original: TradeIntent, under: _Under | None = None
    ) -> GateAnswer | None:
        """INV-20: no lock and no entry fact. None when the collected position makes the
        intent an increase (a widening MOVE_PROTECTION), which the caller then admits.
        Committed under ``under`` (None: the intent's evaluation; a recheck's otherwise)."""
        repository = self._repository
        request_hash = content_hash(original)
        attempt = 0
        while True:
            attempt += 1
            stage = "snapshot"
            try:
                snapshot = _increasing_view(repository, original.book)
                stage = "collection"
                def native_collection_source() -> tuple[PreviewSource, FunctionType] | None:
                    native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
                    if (
                        (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
                        or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
                        or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
                        or (
                            (module_kind := ModuleType) is None
                            or native_type(module_kind) is not native_kinds[0]
                        )
                        or (not module_kind.__flags__ & 1 << 8)
                        or module_kind.__flags__ & 1 << 9
                        or (module_kind.__name__ != "module")
                        or (module_kind.__mro__.__len__() != ("module", "object").__len__())
                        or (module_kind.__mro__[1] is not ().__class__.__base__)
                        or (
                            (sys_module := defining_home.get("sys")) is None
                            or sys_module is not sys
                            or native_type(sys_module) is not module_kind
                        )
                        or (
                            (sys_frame := sys_module.__dict__.get("_getframe")) is None
                            or native_type(sys_frame) is not [].append.__class__
                        )
                        or (sys_frame.__name__ != "_getframe")
                        or (sys_frame.__self__ is not sys_module)
                        or (
                            (module_cache := sys_module.__dict__.get("modules")) is None
                            or native_type(module_cache) is not {}.__class__
                        )
                        or (
                            (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                            or native_type(canonical_source) is not module_kind
                        )
                        or (
                            (canonical_parent := module_cache.get("trader.risk")) is None
                            or native_type(canonical_parent) is not module_kind
                        )
                        or (
                            (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                            or native_type(canonical_native) is not module_kind
                        )
                        or (
                            (preparation_home := canonical_source.__dict__) is None
                            or native_type(preparation_home) is not {}.__class__
                        )
                        or (
                            native_type(_prepare_native_paper_entry) is not (native_function := native_kinds[1])
                        )
                        or (native_type(_prepare_native_paper_entry.__dict__) is not {}.__class__)
                        or (
                            (source_body := _prepare_native_paper_entry.__dict__.get("__wrapped__")) is None
                            or native_type(source_body) is not native_function
                        )
                        or (source_body.__globals__ is not preparation_home)
                        or (
                            "_operating_parent" not in preparation_home
                            or preparation_home["_operating_parent"] is not canonical_parent
                        )
                        or (
                            "_operating_native_module" not in preparation_home
                            or preparation_home["_operating_native_module"] is not canonical_native
                        )
                        or ("_operating_metadata" not in preparation_home)
                        or (
                            (parent_metadata := preparation_home["_operating_metadata"]) is None
                            or native_type(parent_metadata) is not native_tuple
                        )
                        or (
                            parent_metadata.__len__()
                            != (
                                "module",
                                "namespace",
                                "kind",
                                "mro",
                                "image",
                                "operations",
                                "helpers",
                            ).__len__()
                        )
                        or (
                            "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                            or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                            is not parent_metadata
                        )
                        or (
                            "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                            or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                            is not preparation_home.get("_operating_origin")
                        )
                        or (
                            "ModuleType" not in preparation_home
                            or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
                        )
                        or (
                            (parent_home := parent_metadata[1]) is None
                            or native_type(parent_home) is not {}.__class__
                        )
                        or (parent_metadata[0] is not canonical_parent)
                        or (parent_home is not canonical_parent.__dict__)
                        or (parent_metadata[0].__dict__ is not parent_home)
                        or (
                            "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                            or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
                        )
                        or (
                            "_operating_parent" not in preparation_home
                            or parent_metadata[0] is not preparation_home["_operating_parent"]
                        )
                        or (
                            "_operating_home" not in preparation_home
                            or parent_home is not preparation_home["_operating_home"]
                        )
                        or (native_type(parent_metadata[5]) is not native_tuple)
                        or (parent_metadata[5].__len__() != ("declare", "require").__len__())
                        or (native_type(parent_metadata[6]) is not native_tuple)
                        or (parent_metadata[6].__len__() != ("check", "role").__len__())
                        or (
                            True
                            in native_tuple(
                                native_type(pair) is not native_tuple
                                or pair.__len__() != ("name", "role").__len__()
                                or native_type(pair[0]) is not "".__class__
                                or (native_type(pair[1]) is not native_tuple)
                                or (
                                    pair[1].__len__()
                                    != (
                                        "function",
                                        "code",
                                        "globals",
                                        "closure",
                                        "cells",
                                        "defaults",
                                        "keywords",
                                        "items",
                                    ).__len__()
                                )
                                or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                                for pair in parent_metadata[5]
                            )
                        )
                        or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
                        or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
                        or (
                            True
                            in native_tuple(
                                native_type(role) is not native_tuple
                                or role.__len__()
                                != (
                                    "function",
                                    "code",
                                    "globals",
                                    "closure",
                                    "cells",
                                    "defaults",
                                    "keywords",
                                    "items",
                                ).__len__()
                                or native_type(role[0]) is not native_function
                                or (role[0].__code__ is not role[1])
                                or (role[0].__globals__ is not role[2])
                                or (role[0].__closure__ is not role[3])
                                or (native_type(role[4]) is not native_tuple)
                                or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                                or (
                                    True
                                    in native_tuple(
                                        cell.cell_contents is not values.__next__()
                                        for values in (role[4].__iter__(),)
                                        for cell in role[0].__closure__ or ()
                                    )
                                )
                                or (role[0].__defaults__ is not None)
                                or (role[0].__kwdefaults__ is not None)
                                or (role[5] is not None)
                                or (role[6] is not None)
                                or (native_type(role[7]) is not native_tuple)
                                or (role[7].__len__() != 0)
                                for role in native_tuple(pair[1] for pair in parent_metadata[5])
                                + parent_metadata[6]
                            )
                        )
                        or (
                            "_operating_origin" not in preparation_home
                            or (native_origin := parent_metadata[5][1][1][0]())
                            is not preparation_home["_operating_origin"]
                        )
                        or (native_type(native_origin) is not parent_metadata[2])
                        or (
                            "ModuleType" not in preparation_home
                            or native_type(native_module := native_origin[0])
                            is not preparation_home["ModuleType"]
                        )
                        or (native_module is not canonical_native)
                        or (
                            (native_home := native_origin[1]) is None
                            or native_type(native_home) is not {}.__class__
                        )
                        or (native_module.__dict__ is not native_home)
                        or (
                            "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                            or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
                        )
                        or (
                            "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                            or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
                        )
                        or (native_type(native_origin[3]) is not native_tuple)
                        or (native_origin[3].__len__() != ("check", "require").__len__())
                        or (
                            True
                            in native_tuple(
                                native_type(role) is not native_tuple
                                or role.__len__()
                                != (
                                    "function",
                                    "code",
                                    "globals",
                                    "closure",
                                    "cells",
                                    "defaults",
                                    "keywords",
                                    "items",
                                ).__len__()
                                or native_type(role[0]) is not native_function
                                or (role[0].__code__ is not role[1])
                                or (role[0].__globals__ is not role[2])
                                or (role[0].__closure__ is not role[3])
                                or (native_type(role[4]) is not native_tuple)
                                or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                                or (
                                    True
                                    in native_tuple(
                                        cell.cell_contents is not values.__next__()
                                        for values in (role[4].__iter__(),)
                                        for cell in role[0].__closure__ or ()
                                    )
                                )
                                or (role[0].__defaults__ is not None)
                                or (role[0].__kwdefaults__ is not None)
                                or (role[5] is not None)
                                or (role[6] is not None)
                                or (native_type(role[7]) is not native_tuple)
                                or (role[7].__len__() != 0)
                                for role in native_origin[3]
                            )
                        )
                        or (
                            "_system_execution_originals" not in native_home
                            or native_home["_system_execution_originals"] is not native_origin[3][0][0]
                        )
                        or (
                            "_require_native_paper_system_execution" not in native_home
                            or native_home["_require_native_paper_system_execution"]
                            is not native_origin[3][1][0]
                        )
                        or (native_origin[3][0][0]() is not None)
                        or (
                            (
                                actual_native_current := native_origin[3][1][0](
                                    native_origin[2], "_operating_preparation_current"
                                )
                            )
                            is None
                            or native_type(actual_native_current) is not native_function
                        )
                        or (actual_native_current(), False)[1]
                    ):
                        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
                    origin = preparation_home["_engine_metadata_origin"](_NATIVE_PAPER_ENTRY_PREPARATION)
                    if origin is None:
                        raise InvalidCommit("PAPER_PREPARATION_UNISSUED_ENGINE_METADATA")
                    surface = origin[0]
                    carrier = (value for name, value in surface.slots if name == "_native_collection_carrier").__next__()
                    if native_type(carrier) is not preparation_home["MethodType"]:
                        raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
                    if surface.cls.__dict__.get("_native_collection_carrier") is not carrier:
                        raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
                    result: tuple[PreviewSource, FunctionType] | None = carrier.__func__(self)
                    return result
                native_collection = native_collection_source()
                if native_collection is None:
                    packet = await self._source.collect(
                                        _model(TradeIntent, original), _copied_stamp(snapshot.stamp)
                                    )
                else:
                    native_source, collect_original = native_collection
                    packet = await collect_original(native_source, 
                                        _model(TradeIntent, original), _copied_stamp(snapshot.stamp)
                                    )
                stage = "binding"
                _bind(packet, request_hash, snapshot.stamp, original.book)
                if classify_effect(original, packet.inputs) is not IntentEffect.RISK_REDUCING:
                    return None
                stage = "reduction"
                step = self._reducing_unit(original, packet, snapshot, under)
            except Exception:  # noqa: BLE001 - decision boundary; BaseException/cancellation propagate
                fault = self._evaluate_fault(original, stage)
                return await self._record(
                    original, _Plain(fault, _UNREAD_MOMENT, _Citations(), under)
                )
            published = await self._publish_reduction(original, step)
            if published is not None:
                return published
            if attempt >= _ATTEMPTS:
                return self._journaled(
                    original, step.answer, _final(step), "the publication lost every bounded race"
                )

    async def _increase(self, original: TradeIntent) -> GateAnswer:
        """RK-12: one risk increase of this book at a time, decided and committed in turn."""
        try:
            lease = self._repository.admission(original.book)
        except InvalidCommit:
            # An unconfigured book has no chain to record on; not an audit failure.
            return self._evaluate_fault(original, "book")
        async with lease:
            last: _Unit | None = None
            for _attempt in range(_ATTEMPTS):
                step = await self._decide(original)
                if isinstance(step, _Plain):
                    return await self._record(original, step)
                if isinstance(step, _Unit):
                    last = step
                    settled = (
                        await self._publish_reduction(original, step)
                        if step.reducing
                        else await self._settle(original, step)
                    )
                    if settled is not None:
                        return settled
                # Moved or Stale: the book, the root or the audit head moved; decide again.
            if last is None:
                plain = _Plain(
                    self._evaluate_fault(original, "publication-attempts"),
                    _UNREAD_MOMENT,
                    _Citations(),
                )
                return await self._record(original, plain)
            if last.reducing:
                # INV-20: a reduction (a tightening seen under the lock) is never refused.
                lost = "the publication lost every bounded race"
                return self._journaled(original, last.answer, _final(last), lost)
            # The latest decided unit's moment and citations: the facts it was judged on.
            fault = self._evaluate_fault(original, "publication-attempts")
            at = last.unit.records[-1].at_utc_ns
            return await self._record(original, _Plain(fault, at, last.citations))

    async def _settle(self, original: TradeIntent, step: _Unit) -> GateAnswer | None:
        """Commit one decision unit; None when the book or the audit head moved (Stale)."""
        at = step.unit.records[-1].at_utc_ns
        try:
            outcome = await self._commit(self._repository, step.unit)
        except AuditWriteError:
            return self._unwritten(step.answer)
        except RequestConflict:
            return self._duplicate(original)
        except Exception:  # noqa: BLE001 - a refused unit is a recorded fault
            fault = self._evaluate_fault(original, "publication")
            return await self._record(original, _Plain(fault, at, step.citations, step.under))
        if isinstance(outcome, Committed):
            return outcome.receipt.answer
        if isinstance(outcome, CashBudgetRejected):
            reason = outcome.reason
            code = reason if isinstance(reason, RiskCode) else RiskCode.CALC_FAILURE
            refusal = _refused(step.answer, code)
            return await self._record(original, _Plain(refusal, at, step.citations, step.under))
        return None

    def _expire(self, book: RiskBook) -> None:
        """Tombstone the reservations due at the owned exchange-corrected time (C2), before the
        stamp. The provider's moment never drives this write. Best effort: without a usable
        owned time, or when the expiry is refused, every reservation stays counted, which only
        narrows what an increase may take and never blocks a reduction (INV-20)."""
        repository = self._repository
        with suppress(Exception):
            now = RepositoryClock(repository).now_utc_ns()
            if now is not None:
                repository.expire_due(book, now)

    async def _decide(self, original: TradeIntent) -> _Retry | _Plain | _Unit:
        """One attempt under the lock: expire, collect at a fresh stamp, then judge the bound
        packet. A view that moved during the attempt (the root was replaced) is collected again,
        so the committed decision rests on the root current at its commit."""
        repository = self._repository
        from trader.risk.native_paper import NativePaperRiskRepository  # noqa: PLC0415 -- Exact native repository check; inputs cycle completes before use.

        if type(repository) is NativePaperRiskRepository:
            with suppress(Exception):
                await repository.expire_due_async(original.book)
        else:
            self._expire(original.book)
        stage = "snapshot"
        root: object = None
        try:
            root, expected = _stamp(repository, original.book)
            stage = "collection"
            def native_collection_source() -> tuple[PreviewSource, FunctionType] | None:
                native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
                if (
                    (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
                    or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
                    or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
                    or (
                        (module_kind := ModuleType) is None
                        or native_type(module_kind) is not native_kinds[0]
                    )
                    or (not module_kind.__flags__ & 1 << 8)
                    or module_kind.__flags__ & 1 << 9
                    or (module_kind.__name__ != "module")
                    or (module_kind.__mro__.__len__() != ("module", "object").__len__())
                    or (module_kind.__mro__[1] is not ().__class__.__base__)
                    or (
                        (sys_module := defining_home.get("sys")) is None
                        or sys_module is not sys
                        or native_type(sys_module) is not module_kind
                    )
                    or (
                        (sys_frame := sys_module.__dict__.get("_getframe")) is None
                        or native_type(sys_frame) is not [].append.__class__
                    )
                    or (sys_frame.__name__ != "_getframe")
                    or (sys_frame.__self__ is not sys_module)
                    or (
                        (module_cache := sys_module.__dict__.get("modules")) is None
                        or native_type(module_cache) is not {}.__class__
                    )
                    or (
                        (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                        or native_type(canonical_source) is not module_kind
                    )
                    or (
                        (canonical_parent := module_cache.get("trader.risk")) is None
                        or native_type(canonical_parent) is not module_kind
                    )
                    or (
                        (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                        or native_type(canonical_native) is not module_kind
                    )
                    or (
                        (preparation_home := canonical_source.__dict__) is None
                        or native_type(preparation_home) is not {}.__class__
                    )
                    or (
                        native_type(_prepare_native_paper_entry) is not (native_function := native_kinds[1])
                    )
                    or (native_type(_prepare_native_paper_entry.__dict__) is not {}.__class__)
                    or (
                        (source_body := _prepare_native_paper_entry.__dict__.get("__wrapped__")) is None
                        or native_type(source_body) is not native_function
                    )
                    or (source_body.__globals__ is not preparation_home)
                    or (
                        "_operating_parent" not in preparation_home
                        or preparation_home["_operating_parent"] is not canonical_parent
                    )
                    or (
                        "_operating_native_module" not in preparation_home
                        or preparation_home["_operating_native_module"] is not canonical_native
                    )
                    or ("_operating_metadata" not in preparation_home)
                    or (
                        (parent_metadata := preparation_home["_operating_metadata"]) is None
                        or native_type(parent_metadata) is not native_tuple
                    )
                    or (
                        parent_metadata.__len__()
                        != (
                            "module",
                            "namespace",
                            "kind",
                            "mro",
                            "image",
                            "operations",
                            "helpers",
                        ).__len__()
                    )
                    or (
                        "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                        or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                        is not parent_metadata
                    )
                    or (
                        "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                        or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                        is not preparation_home.get("_operating_origin")
                    )
                    or (
                        "ModuleType" not in preparation_home
                        or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
                    )
                    or (
                        (parent_home := parent_metadata[1]) is None
                        or native_type(parent_home) is not {}.__class__
                    )
                    or (parent_metadata[0] is not canonical_parent)
                    or (parent_home is not canonical_parent.__dict__)
                    or (parent_metadata[0].__dict__ is not parent_home)
                    or (
                        "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                        or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
                    )
                    or (
                        "_operating_parent" not in preparation_home
                        or parent_metadata[0] is not preparation_home["_operating_parent"]
                    )
                    or (
                        "_operating_home" not in preparation_home
                        or parent_home is not preparation_home["_operating_home"]
                    )
                    or (native_type(parent_metadata[5]) is not native_tuple)
                    or (parent_metadata[5].__len__() != ("declare", "require").__len__())
                    or (native_type(parent_metadata[6]) is not native_tuple)
                    or (parent_metadata[6].__len__() != ("check", "role").__len__())
                    or (
                        True
                        in native_tuple(
                            native_type(pair) is not native_tuple
                            or pair.__len__() != ("name", "role").__len__()
                            or native_type(pair[0]) is not "".__class__
                            or (native_type(pair[1]) is not native_tuple)
                            or (
                                pair[1].__len__()
                                != (
                                    "function",
                                    "code",
                                    "globals",
                                    "closure",
                                    "cells",
                                    "defaults",
                                    "keywords",
                                    "items",
                                ).__len__()
                            )
                            or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                            for pair in parent_metadata[5]
                        )
                    )
                    or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
                    or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
                    or (
                        True
                        in native_tuple(
                            native_type(role) is not native_tuple
                            or role.__len__()
                            != (
                                "function",
                                "code",
                                "globals",
                                "closure",
                                "cells",
                                "defaults",
                                "keywords",
                                "items",
                            ).__len__()
                            or native_type(role[0]) is not native_function
                            or (role[0].__code__ is not role[1])
                            or (role[0].__globals__ is not role[2])
                            or (role[0].__closure__ is not role[3])
                            or (native_type(role[4]) is not native_tuple)
                            or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                            or (
                                True
                                in native_tuple(
                                    cell.cell_contents is not values.__next__()
                                    for values in (role[4].__iter__(),)
                                    for cell in role[0].__closure__ or ()
                                )
                            )
                            or (role[0].__defaults__ is not None)
                            or (role[0].__kwdefaults__ is not None)
                            or (role[5] is not None)
                            or (role[6] is not None)
                            or (native_type(role[7]) is not native_tuple)
                            or (role[7].__len__() != 0)
                            for role in native_tuple(pair[1] for pair in parent_metadata[5])
                            + parent_metadata[6]
                        )
                    )
                    or (
                        "_operating_origin" not in preparation_home
                        or (native_origin := parent_metadata[5][1][1][0]())
                        is not preparation_home["_operating_origin"]
                    )
                    or (native_type(native_origin) is not parent_metadata[2])
                    or (
                        "ModuleType" not in preparation_home
                        or native_type(native_module := native_origin[0])
                        is not preparation_home["ModuleType"]
                    )
                    or (native_module is not canonical_native)
                    or (
                        (native_home := native_origin[1]) is None
                        or native_type(native_home) is not {}.__class__
                    )
                    or (native_module.__dict__ is not native_home)
                    or (
                        "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                        or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
                    )
                    or (
                        "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                        or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
                    )
                    or (native_type(native_origin[3]) is not native_tuple)
                    or (native_origin[3].__len__() != ("check", "require").__len__())
                    or (
                        True
                        in native_tuple(
                            native_type(role) is not native_tuple
                            or role.__len__()
                            != (
                                "function",
                                "code",
                                "globals",
                                "closure",
                                "cells",
                                "defaults",
                                "keywords",
                                "items",
                            ).__len__()
                            or native_type(role[0]) is not native_function
                            or (role[0].__code__ is not role[1])
                            or (role[0].__globals__ is not role[2])
                            or (role[0].__closure__ is not role[3])
                            or (native_type(role[4]) is not native_tuple)
                            or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                            or (
                                True
                                in native_tuple(
                                    cell.cell_contents is not values.__next__()
                                    for values in (role[4].__iter__(),)
                                    for cell in role[0].__closure__ or ()
                                )
                            )
                            or (role[0].__defaults__ is not None)
                            or (role[0].__kwdefaults__ is not None)
                            or (role[5] is not None)
                            or (role[6] is not None)
                            or (native_type(role[7]) is not native_tuple)
                            or (role[7].__len__() != 0)
                            for role in native_origin[3]
                        )
                    )
                    or (
                        "_system_execution_originals" not in native_home
                        or native_home["_system_execution_originals"] is not native_origin[3][0][0]
                    )
                    or (
                        "_require_native_paper_system_execution" not in native_home
                        or native_home["_require_native_paper_system_execution"]
                        is not native_origin[3][1][0]
                    )
                    or (native_origin[3][0][0]() is not None)
                    or (
                        (
                            actual_native_current := native_origin[3][1][0](
                                native_origin[2], "_operating_preparation_current"
                            )
                        )
                        is None
                        or native_type(actual_native_current) is not native_function
                    )
                    or (actual_native_current(), False)[1]
                ):
                    raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
                origin = preparation_home["_engine_metadata_origin"](_NATIVE_PAPER_ENTRY_PREPARATION)
                if origin is None:
                    raise InvalidCommit("PAPER_PREPARATION_UNISSUED_ENGINE_METADATA")
                surface = origin[0]
                carrier = (value for name, value in surface.slots if name == "_native_collection_carrier").__next__()
                if native_type(carrier) is not preparation_home["MethodType"]:
                    raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
                if surface.cls.__dict__.get("_native_collection_carrier") is not carrier:
                    raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
                result: tuple[PreviewSource, FunctionType] | None = carrier.__func__(self)
                return result
            native_collection = native_collection_source()
            if native_collection is None:
                packet = await self._source.collect(
                                _model(TradeIntent, original), _copied_stamp(expected)
                            )
            else:
                native_source, collect_original = native_collection
                packet = await collect_original(native_source, 
                                _model(TradeIntent, original), _copied_stamp(expected)
                            )
            stage = "binding"
            _bind(packet, content_hash(original), expected, original.book)
        except Exception:  # noqa: BLE001 - decision boundary; BaseException/cancellation propagate
            if stage != "snapshot" and repository._capture_root() is not root:  # noqa: SLF001
                return _RETRY
            return _Plain(self._evaluate_fault(original, stage), _UNREAD_MOMENT, _Citations())
        if repository._capture_root() is not root:  # noqa: SLF001 - pointer identity only
            return _RETRY
        step = self._judge(original, packet, expected)
        if repository._capture_root() is not root:  # noqa: SLF001 - pointer identity only
            return _RETRY
        return step

    def _judge(
        self,
        original: TradeIntent,
        packet: PreviewPacket,
        expected: AdmissionStamp,
        under: _Under | None = None,
    ) -> _Plain | _Unit:
        """Evaluate, verify, bind and reserve one bound packet (no await, no write), under
        ``under`` (None: the intent's evaluation; a recheck judges without its prior)."""
        repository = self._repository
        at = packet.inputs.now_utc_ns
        stage = "classification"
        cited = _Citations()
        try:
            if classify_effect(original, packet.inputs) is IntentEffect.RISK_REDUCING:
                stage = "reduction"
                snapshot = _increasing_view(repository, original.book)
                _require(snapshot.stamp == expected)
                return self._reducing_unit(original, packet, snapshot, under)
            stage = "increasing-view"
            # The policy's facts are cited by every record of an increase, faults included; the
            # decision's own policy below differs only in its dry_run flag and reservation.
            cited = _citations(packet.policy)
            view = _increase_view(repository, original, packet, expected, under)
            stage = "evaluation"
            derived = _derived(packet, view.inputs)
            policy = view.policy
            if policy is not None:
                policy = replace(
                    policy,
                    dry_run=False,
                    reservation_id=self._reservation_id(original, expected),
                )
            answer = evaluate(
                original,
                view.inputs,
                view.limits,
                view.state,
                derived,
                policy,
                prior=None,
                aggregate=view.aggregate,
            )
            stage = "record"
            return self._unit(original, view, derived, policy, answer, expected, under)
        except Exception:  # noqa: BLE001 - decision boundary; BaseException/cancellation propagate
            return _Plain(self._evaluate_fault(original, stage), at, cited, under)

    def _reservation_id(self, original: TradeIntent, expected: AdmissionStamp) -> str | None:
        """Named only for an entry, after collection and under the lock; previews never do."""
        if original.action not in ENTRY_ACTIONS:
            return None
        named = self._ids.next_id(_model(TradeIntent, original), _copied_stamp(expected))
        if type(named) is not str:
            raise TypeError("a reservation id is a string")
        return named

    def _unit(
        self,
        original: TradeIntent,
        view: _View,
        derived: DerivedInputs | None,
        policy: EvaluationPolicy | None,
        answer: GateAnswer,
        expected: AdmissionStamp,
        under: _Under | None = None,
    ) -> _Plain | _Unit:
        """Verify, bind the record (and the v2 context) and the reservation of one decision,
        under ``under`` (None: the intent's evaluation), on the view's own base ledger."""
        under = _Under(EvaluationRequest(original)) if under is None else under
        at = view.inputs.now_utc_ns
        cited = _citations(policy)
        limits, state = view.limits, view.state
        if answer.approval is not None or answer.protection_approval is not None:
            # Independent of the kernel's own check; a failure leaves no payload.
            checked = (
                policy
                if policy is None or answer.protection_approval is None
                else replace(policy, reservation_id=None)
            )
            if (
                limits is None
                or state is None
                or derived is None
                or checked is None
                or not _verified(original, view, limits, state, derived, checked, answer)
            ):
                return _Plain(_refused(answer, RiskCode.CALC_FAILURE), at, cited, under)
        final, binding = self._record_of(original, view, derived, policy, answer, expected)
        spec = None
        ledger = view.ledger
        if answer.approval is not None:
            if binding is None:
                raise ValueError("an approved entry needs its bound v2 context")
            spec = reservation_spec_from_context(
                binding.context_bytes,
                expected_context_hash=binding.context_hash,
                expected_release_sha256=binding.release_sha256,
                expected_record_bytes=final.to_json().encode("ascii"),
            )
            transition = reserve(ledger, spec)
            if transition.duplicate or transition.faults or not transition.changed:
                raise ValueError("an approved entry needs one novel, unfaulted reservation")
            ledger = transition.ledger
        unit = under.unit(expected, answer, (final,), binding, spec, ledger)
        return _Unit(answer, unit, cited, reducing=False, under=under)

    def _record_of(
        self,
        original: TradeIntent,
        view: _View,
        derived: DerivedInputs | None,
        policy: EvaluationPolicy | None,
        answer: GateAnswer,
        expected: AdmissionStamp,
    ) -> tuple[RiskCheckRecord, ContextBinding | None]:
        """The check record of one full decision and, with complete originals and a release,
        its v2 context binding (replayable, citing the context's references). An executable
        answer needs both; a rejection falls back to a plain record with the same citations.

        A decision on an AGGREGATE scope stores the scope bound to the book in its context,
        so its replay decides both layers again."""
        limits, state, release = view.limits, view.state, self._release
        executable = answer.approval is not None or answer.protection_approval is not None
        at = view.inputs.now_utc_ns
        if (
            limits is not None
            and state is not None
            and derived is not None
            and policy is not None
            and release is not None
        ):
            try:
                context = capture_decision_context(
                    original,
                    view.inputs,
                    limits,
                    state,
                    derived,
                    policy,
                    original_ceiling=policy.ceiling,
                    original_guard=policy.guard,
                    expected_answer=answer,
                    release_sha256=release,
                    record_prev_hash=expected.audit_head,
                    record_at_utc_ns=at,
                    aggregate=view.aggregate,
                )
                final = context.cited_record()
                binding = ContextBinding(
                    context.to_bytes(), context.context_hash, release, final.record_hash
                )
            except (ValueError, TypeError):
                if executable:
                    raise
            else:
                return final, binding
        if executable:
            raise ValueError("an executable answer needs its complete v2 context and release")
        cited = _citations(policy)
        plain = check_record(
            original,
            answer.verdict,
            prev_hash=expected.audit_head,
            at_utc_ns=at,
            ceiling_set_sha256=cited.ceiling_set_sha256,
            guard_facts_sha256=cited.guard_facts_sha256,
            facts_seq=cited.facts_seq,
        )
        return plain, None

    # --- recheck ----------------------------------------------------------------------------

    def _recheck_refusal(self, intent: TradeIntent, stage: str) -> GateAnswer:
        """A recheck that cannot proceed at ``stage`` (no such committed prior; a dispatched,
        unknown or final reservation; a committed successor that is no longer the one to
        dispatch): REJECTED CALC_FAILURE, nothing committed or released."""
        return _identity_answer(
            intent,
            (RiskCode.CALC_FAILURE,),
            kind="RECHECK_REFUSED",
            label="RECHECK_REFUSED",
            stage=stage,
            engine_version=self._engine_version,
            dry_run=False,
        )

    def _prior(
        self, original: TradeIntent, prior: GateAnswer
    ) -> tuple[DecisionReceipt, _Under] | None:
        """The committed receipt whose answer is ``prior`` along this intent's chain (its
        evaluation, then the recheck of each latest answer), with the recheck request that
        names it and the reservation that request supersedes; None when it has none.

        Raises:
            RequestConflict: another request holds the intent id.
        """
        repository = self._repository
        wanted = content_hash(prior)
        receipt = repository.lookup(EvaluationRequest(original))
        while receipt is not None:
            request = RecheckRequest(original, receipt.records[-1].record_hash)
            if content_hash(receipt.answer) == wanted:
                approval = receipt.answer.approval
                return receipt, _Under(
                    request, None if approval is None else approval.reservation_id
                )
            receipt = repository.lookup(request)
        return None

    def _successor(self, original: TradeIntent, under: _Under) -> GateAnswer | None:
        """The answer of the recheck already committed for this prior, answered again (never
        renewed) while it is still the one to dispatch: nothing to dispatch, or the intent's
        latest answer holding no reservation or a RESERVED one. One rechecked since, or whose
        reservation was tombstoned, dispatched or ended, is refused (RECHECK_REFUSED/successor):
        only the latest answer is rechecked again. The duplicate refusal when another request
        holds the intent id; None when no recheck was committed for this prior."""
        repository = self._repository
        try:
            known = repository.lookup(under.request)
            if known is None or not _executable(known.answer):
                return None if known is None else known.answer
            later = repository.lookup(RecheckRequest(original, known.records[-1].record_hash))
        except RequestConflict:
            return self._duplicate(original)
        approval = known.answer.approval
        held = None if approval is None else approval.reservation_id
        try:
            phase = _phase(_increasing_view(repository, original.book).ledger, held)
        except ValueError:
            phase = ReservationPhase.UNKNOWN  # unreadable book or ledger: never current
        if later is None and phase in (None, ReservationPhase.RESERVED):
            return known.answer
        return self._recheck_refusal(original, "successor")

    async def _recheck_admitted(
        self, original: TradeIntent, prior: GateAnswer, receipt: DecisionReceipt, under: _Under
    ) -> GateAnswer:
        """The recheck under the book's admission lock, decided and committed in turn; a
        widening that tightens under the lock is published as a reduction, as _increase does."""
        # The same recheck may have committed while this one waited for the lock.
        known = self._successor(original, under)
        if known is not None:
            return known
        last: _Unit | None = None
        for _attempt in range(_ATTEMPTS):
            step = await self._redecide(original, receipt, under)
            if step is None or isinstance(step, GateAnswer):
                return prior if step is None else step
            if isinstance(step, _Plain):
                return await self._record(original, step)
            if isinstance(step, _Unit):
                last = step
                settled = (
                    await self._publish_reduction(original, step)
                    if step.reducing
                    else await self._settle(original, step)
                )
                if settled is not None:
                    return settled
            # Moved or Stale: decide again on the latest book.
        return await self._recheck_exhausted(original, last, under)

    async def _recheck_exhausted(
        self, original: TradeIntent, last: _Unit | None, under: _Under
    ) -> GateAnswer:
        """Every bounded attempt lost its race: refused and recorded (the prior revoked), or a
        widening turned tightening returned and journaled (INV-20), as _increase does."""
        fault = self._evaluate_fault(original, "publication-attempts")
        if last is None:
            return await self._record(original, _Plain(fault, _UNREAD_MOMENT, _Citations(), under))
        if last.reducing:
            lost = "the publication lost every bounded race"
            return self._journaled(original, last.answer, _final(last), lost)
        at = last.unit.records[-1].at_utc_ns
        return await self._record(original, _Plain(fault, at, last.citations, under))

    async def _redecide(
        self, original: TradeIntent, prior: DecisionReceipt, under: _Under
    ) -> _Retry | _Plain | _Unit | GateAnswer | None:
        """One recheck attempt under the lock: read (``_reread``), then keep the prior (None)
        when no governing input moved, writing nothing, or expire and judge afresh as _decide
        does. A reservation tombstoned, or due at the owned time, has moved: its prior can no
        longer be dispatched. An expiry that wrote is collected again on the book it left."""
        repository = self._repository
        read = await self._reread(original, under)
        if not isinstance(read, _Reading):
            return read
        if repository._capture_root() is not read.root:  # noqa: SLF001 - moved: collect again
            return _RETRY
        try:
            moved = (
                read.phase is ReservationPhase.EXPIRED
                or self._due(read.snapshot.ledger, under)
                or _moved(original, prior, read.packet, read.snapshot)
            )
        except Exception:  # noqa: BLE001 - a prior that cannot be compared is not kept
            moved = True
        if not moved:
            return None
        from trader.risk.native_paper import NativePaperRiskRepository  # noqa: PLC0415 -- Exact native repository check; inputs cycle completes before use.

        if type(repository) is NativePaperRiskRepository:
            with suppress(Exception):
                await repository.expire_due_async(original.book)
        else:
            self._expire(original.book)
        if repository._capture_root() is not read.root:  # noqa: SLF001 - the expiry wrote
            return _RETRY
        step = self._judge(original, read.packet, read.expected, under)
        return _RETRY if repository._capture_root() is not read.root else step  # noqa: SLF001

    def _due(self, ledger: ReservationLedger, under: _Under) -> bool:
        """Whether the expiry would tombstone the prior's own reservation at the owned
        exchange-corrected time (read only; False without a usable owned time, as _expire then
        tombstones nothing)."""
        if under.superseded is None:
            return False
        now = RepositoryClock(self._repository).now_utc_ns()
        if now is None:
            return False
        return _phase(expire(ledger, now).ledger, under.superseded) is ReservationPhase.EXPIRED

    async def _reread(
        self, original: TradeIntent, under: _Under
    ) -> _Retry | _Plain | GateAnswer | _Reading:
        """Stamp, refuse a prior whose reservation is neither RESERVED nor EXPIRED (D10), and
        collect with the SAME source. A collection that fails on an unmoved root cannot show
        the prior still holds: it is refused, recorded and the prior revoked."""
        repository = self._repository
        stage = "snapshot"
        root: object = None
        try:
            root, expected = _stamp(repository, original.book)
            snapshot = _increasing_view(repository, original.book)
            if snapshot.stamp != expected:
                return _RETRY
            phase = _phase(snapshot.ledger, under.superseded)
            if phase is not None and phase not in _RECHECKABLE:
                return self._recheck_refusal(original, phase.value)
            stage = "collection"
            def native_collection_source() -> tuple[PreviewSource, FunctionType] | None:
                native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
                if (
                    (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
                    or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
                    or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
                    or (
                        (module_kind := ModuleType) is None
                        or native_type(module_kind) is not native_kinds[0]
                    )
                    or (not module_kind.__flags__ & 1 << 8)
                    or module_kind.__flags__ & 1 << 9
                    or (module_kind.__name__ != "module")
                    or (module_kind.__mro__.__len__() != ("module", "object").__len__())
                    or (module_kind.__mro__[1] is not ().__class__.__base__)
                    or (
                        (sys_module := defining_home.get("sys")) is None
                        or sys_module is not sys
                        or native_type(sys_module) is not module_kind
                    )
                    or (
                        (sys_frame := sys_module.__dict__.get("_getframe")) is None
                        or native_type(sys_frame) is not [].append.__class__
                    )
                    or (sys_frame.__name__ != "_getframe")
                    or (sys_frame.__self__ is not sys_module)
                    or (
                        (module_cache := sys_module.__dict__.get("modules")) is None
                        or native_type(module_cache) is not {}.__class__
                    )
                    or (
                        (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                        or native_type(canonical_source) is not module_kind
                    )
                    or (
                        (canonical_parent := module_cache.get("trader.risk")) is None
                        or native_type(canonical_parent) is not module_kind
                    )
                    or (
                        (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                        or native_type(canonical_native) is not module_kind
                    )
                    or (
                        (preparation_home := canonical_source.__dict__) is None
                        or native_type(preparation_home) is not {}.__class__
                    )
                    or (
                        native_type(_prepare_native_paper_entry) is not (native_function := native_kinds[1])
                    )
                    or (native_type(_prepare_native_paper_entry.__dict__) is not {}.__class__)
                    or (
                        (source_body := _prepare_native_paper_entry.__dict__.get("__wrapped__")) is None
                        or native_type(source_body) is not native_function
                    )
                    or (source_body.__globals__ is not preparation_home)
                    or (
                        "_operating_parent" not in preparation_home
                        or preparation_home["_operating_parent"] is not canonical_parent
                    )
                    or (
                        "_operating_native_module" not in preparation_home
                        or preparation_home["_operating_native_module"] is not canonical_native
                    )
                    or ("_operating_metadata" not in preparation_home)
                    or (
                        (parent_metadata := preparation_home["_operating_metadata"]) is None
                        or native_type(parent_metadata) is not native_tuple
                    )
                    or (
                        parent_metadata.__len__()
                        != (
                            "module",
                            "namespace",
                            "kind",
                            "mro",
                            "image",
                            "operations",
                            "helpers",
                        ).__len__()
                    )
                    or (
                        "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                        or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                        is not parent_metadata
                    )
                    or (
                        "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                        or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                        is not preparation_home.get("_operating_origin")
                    )
                    or (
                        "ModuleType" not in preparation_home
                        or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
                    )
                    or (
                        (parent_home := parent_metadata[1]) is None
                        or native_type(parent_home) is not {}.__class__
                    )
                    or (parent_metadata[0] is not canonical_parent)
                    or (parent_home is not canonical_parent.__dict__)
                    or (parent_metadata[0].__dict__ is not parent_home)
                    or (
                        "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                        or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
                    )
                    or (
                        "_operating_parent" not in preparation_home
                        or parent_metadata[0] is not preparation_home["_operating_parent"]
                    )
                    or (
                        "_operating_home" not in preparation_home
                        or parent_home is not preparation_home["_operating_home"]
                    )
                    or (native_type(parent_metadata[5]) is not native_tuple)
                    or (parent_metadata[5].__len__() != ("declare", "require").__len__())
                    or (native_type(parent_metadata[6]) is not native_tuple)
                    or (parent_metadata[6].__len__() != ("check", "role").__len__())
                    or (
                        True
                        in native_tuple(
                            native_type(pair) is not native_tuple
                            or pair.__len__() != ("name", "role").__len__()
                            or native_type(pair[0]) is not "".__class__
                            or (native_type(pair[1]) is not native_tuple)
                            or (
                                pair[1].__len__()
                                != (
                                    "function",
                                    "code",
                                    "globals",
                                    "closure",
                                    "cells",
                                    "defaults",
                                    "keywords",
                                    "items",
                                ).__len__()
                            )
                            or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                            for pair in parent_metadata[5]
                        )
                    )
                    or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
                    or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
                    or (
                        True
                        in native_tuple(
                            native_type(role) is not native_tuple
                            or role.__len__()
                            != (
                                "function",
                                "code",
                                "globals",
                                "closure",
                                "cells",
                                "defaults",
                                "keywords",
                                "items",
                            ).__len__()
                            or native_type(role[0]) is not native_function
                            or (role[0].__code__ is not role[1])
                            or (role[0].__globals__ is not role[2])
                            or (role[0].__closure__ is not role[3])
                            or (native_type(role[4]) is not native_tuple)
                            or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                            or (
                                True
                                in native_tuple(
                                    cell.cell_contents is not values.__next__()
                                    for values in (role[4].__iter__(),)
                                    for cell in role[0].__closure__ or ()
                                )
                            )
                            or (role[0].__defaults__ is not None)
                            or (role[0].__kwdefaults__ is not None)
                            or (role[5] is not None)
                            or (role[6] is not None)
                            or (native_type(role[7]) is not native_tuple)
                            or (role[7].__len__() != 0)
                            for role in native_tuple(pair[1] for pair in parent_metadata[5])
                            + parent_metadata[6]
                        )
                    )
                    or (
                        "_operating_origin" not in preparation_home
                        or (native_origin := parent_metadata[5][1][1][0]())
                        is not preparation_home["_operating_origin"]
                    )
                    or (native_type(native_origin) is not parent_metadata[2])
                    or (
                        "ModuleType" not in preparation_home
                        or native_type(native_module := native_origin[0])
                        is not preparation_home["ModuleType"]
                    )
                    or (native_module is not canonical_native)
                    or (
                        (native_home := native_origin[1]) is None
                        or native_type(native_home) is not {}.__class__
                    )
                    or (native_module.__dict__ is not native_home)
                    or (
                        "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                        or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
                    )
                    or (
                        "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                        or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
                    )
                    or (native_type(native_origin[3]) is not native_tuple)
                    or (native_origin[3].__len__() != ("check", "require").__len__())
                    or (
                        True
                        in native_tuple(
                            native_type(role) is not native_tuple
                            or role.__len__()
                            != (
                                "function",
                                "code",
                                "globals",
                                "closure",
                                "cells",
                                "defaults",
                                "keywords",
                                "items",
                            ).__len__()
                            or native_type(role[0]) is not native_function
                            or (role[0].__code__ is not role[1])
                            or (role[0].__globals__ is not role[2])
                            or (role[0].__closure__ is not role[3])
                            or (native_type(role[4]) is not native_tuple)
                            or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                            or (
                                True
                                in native_tuple(
                                    cell.cell_contents is not values.__next__()
                                    for values in (role[4].__iter__(),)
                                    for cell in role[0].__closure__ or ()
                                )
                            )
                            or (role[0].__defaults__ is not None)
                            or (role[0].__kwdefaults__ is not None)
                            or (role[5] is not None)
                            or (role[6] is not None)
                            or (native_type(role[7]) is not native_tuple)
                            or (role[7].__len__() != 0)
                            for role in native_origin[3]
                        )
                    )
                    or (
                        "_system_execution_originals" not in native_home
                        or native_home["_system_execution_originals"] is not native_origin[3][0][0]
                    )
                    or (
                        "_require_native_paper_system_execution" not in native_home
                        or native_home["_require_native_paper_system_execution"]
                        is not native_origin[3][1][0]
                    )
                    or (native_origin[3][0][0]() is not None)
                    or (
                        (
                            actual_native_current := native_origin[3][1][0](
                                native_origin[2], "_operating_preparation_current"
                            )
                        )
                        is None
                        or native_type(actual_native_current) is not native_function
                    )
                    or (actual_native_current(), False)[1]
                ):
                    raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
                origin = preparation_home["_engine_metadata_origin"](_NATIVE_PAPER_ENTRY_PREPARATION)
                if origin is None:
                    raise InvalidCommit("PAPER_PREPARATION_UNISSUED_ENGINE_METADATA")
                surface = origin[0]
                carrier = (value for name, value in surface.slots if name == "_native_collection_carrier").__next__()
                if native_type(carrier) is not preparation_home["MethodType"]:
                    raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
                if surface.cls.__dict__.get("_native_collection_carrier") is not carrier:
                    raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
                result: tuple[PreviewSource, FunctionType] | None = carrier.__func__(self)
                return result
            native_collection = native_collection_source()
            if native_collection is None:
                packet = await self._source.collect(
                                _model(TradeIntent, original), _copied_stamp(expected)
                            )
            else:
                native_source, collect_original = native_collection
                packet = await collect_original(native_source, 
                                _model(TradeIntent, original), _copied_stamp(expected)
                            )
            stage = "binding"
            _bind(packet, content_hash(original), expected, original.book)
        except Exception:  # noqa: BLE001 - decision boundary; BaseException/cancellation propagate
            moved = repository._capture_root() is not root  # noqa: SLF001 - pointer identity
            if moved and stage != "snapshot":
                return _RETRY
            fault = self._evaluate_fault(original, stage)
            return _Plain(fault, _UNREAD_MOMENT, _Citations(), under)
        return _Reading(root, expected, snapshot, phase, packet)

    # --- previews ---------------------------------------------------------------------------

    async def _preview(
        self,
        intent: TradeIntent,
        *,
        minimum_query: bool = False,
        offline_guard: GuardSelection | None = None,
    ) -> GateAnswer:
        """Read one coherent view, preserving minimal reductions and cancellation.

        Call with a schema-valid exact TradeIntent. A provider sees separate
        copies of that request and scalar stamp, never the private state/H1 view.
        """
        if type(intent) is not TradeIntent:
            raise TypeError("dry_run requires a schema-valid TradeIntent")
        original = intent
        stage = "request"
        try:
            # PriceText requires strings; this proven copier roundtrips canonical
            # JSON and verifies exact native shape instead of bypassing validation.
            original = _model(TradeIntent, intent)
            if minimum_query and original.action not in {
                IntentAction.ENTER_LONG,
                IntentAction.ENTER_SHORT,
            }:
                return _fault(original, "minimum-action")
            request_hash = content_hash(original)
            repository = self._repository
            stage = "snapshot"
            root, expected = _stamp(repository, original.book)
            supplied_intent = _model(TradeIntent, original)
            supplied_stamp = _copied_stamp(expected)
            stage = "collection"
            packet = await _collect_preview_packet(
                self, supplied_intent, supplied_stamp, offline_guard
            )
            stage = "binding"
            _bind(packet, request_hash, expected, original.book)
            _require(repository._capture_root() is root)  # noqa: SLF001
            if classify_effect(original, packet.inputs) is IntentEffect.RISK_REDUCING:
                # Do not read full state/H1, limits, market, guard or statistics.
                stage = "reduction"
                answer = evaluate(original, packet.inputs, None, None, None, None)
            else:
                stage = "increasing-view"
                if offline_guard is not None:
                    _require(type(self._source) is RiskCollector)
                view = _increase_view(repository, original, packet, expected)
                _require(repository._capture_root() is root)  # noqa: SLF001
                state = view.state
                if state is not None:
                    state = _model(RiskState, state)
                policy = view.policy
                if policy is not None:
                    policy = replace(policy, dry_run=True, reservation_id=None)
                stage = "evaluation"
                # Stage B verifies its internal candidate, then strips it. Do
                # not call verify_approval on the resulting public dry-run.
                if minimum_query:
                    answer = evaluate_minimum(
                        original,
                        view.inputs,
                        view.limits,
                        state,
                        _derived(packet, view.inputs),
                        policy,
                        aggregate=view.aggregate,
                    )
                else:
                    answer = evaluate(
                        original,
                        view.inputs,
                        view.limits,
                        state,
                        _derived(packet, view.inputs),
                        policy,
                        prior=None,
                        aggregate=view.aggregate,
                    )
            stage = "result"
            result = _public(answer)
            _require(repository._capture_root() is root)  # noqa: SLF001
        except Exception:  # noqa: BLE001 - decision boundary; BaseException/cancellation propagate
            return _fault(original, stage)
        else:
            return result


def _build_native_paper_preparation_body(
    records: "_PreparationBoundary",
) -> "Callable[[RiskEngine, TradeIntent], AsyncIterator[NativePaperPreparedEntry]]":
    guard_record, check_record, wrapper_record, inner_record = records
    guard, check, wrapper, inner = (
        guard_record[0],
        check_record[0],
        wrapper_record[0],
        inner_record[0],
    )

    async def prepared_entry(
        self: RiskEngine, intent: TradeIntent
    ) -> AsyncIterator[NativePaperPreparedEntry]:
        """Lease only an actual retained PAPER receipt; no new decision or TX1."""
        native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
        if (
            (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
            or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
            or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
            or (
                (module_kind := ModuleType) is None
                or native_type(module_kind) is not native_kinds[0]
            )
            or (not module_kind.__flags__ & 1 << 8)
            or module_kind.__flags__ & 1 << 9
            or (module_kind.__name__ != "module")
            or (module_kind.__mro__.__len__() != ("module", "object").__len__())
            or (module_kind.__mro__[1] is not ().__class__.__base__)
            or (
                (sys_module := defining_home.get("sys")) is None
                or sys_module is not sys
                or native_type(sys_module) is not module_kind
            )
            or (
                (sys_frame := sys_module.__dict__.get("_getframe")) is None
                or native_type(sys_frame) is not [].append.__class__
            )
            or (sys_frame.__name__ != "_getframe")
            or (sys_frame.__self__ is not sys_module)
            or (
                (module_cache := sys_module.__dict__.get("modules")) is None
                or native_type(module_cache) is not {}.__class__
            )
            or (
                (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                or native_type(canonical_source) is not module_kind
            )
            or (
                (canonical_parent := module_cache.get("trader.risk")) is None
                or native_type(canonical_parent) is not module_kind
            )
            or (
                (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                or native_type(canonical_native) is not module_kind
            )
            or (
                (preparation_home := canonical_source.__dict__) is None
                or native_type(preparation_home) is not {}.__class__
            )
            or (
                native_type(_prepare_native_paper_entry) is not (native_function := native_kinds[1])
            )
            or (native_type(_prepare_native_paper_entry.__dict__) is not {}.__class__)
            or (
                (source_body := _prepare_native_paper_entry.__dict__.get("__wrapped__")) is None
                or native_type(source_body) is not native_function
            )
            or (source_body.__globals__ is not preparation_home)
            or (
                "_operating_parent" not in preparation_home
                or preparation_home["_operating_parent"] is not canonical_parent
            )
            or (
                "_operating_native_module" not in preparation_home
                or preparation_home["_operating_native_module"] is not canonical_native
            )
            or ("_operating_metadata" not in preparation_home)
            or (
                (parent_metadata := preparation_home["_operating_metadata"]) is None
                or native_type(parent_metadata) is not native_tuple
            )
            or (
                parent_metadata.__len__()
                != (
                    "module",
                    "namespace",
                    "kind",
                    "mro",
                    "image",
                    "operations",
                    "helpers",
                ).__len__()
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                is not parent_metadata
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                is not preparation_home.get("_operating_origin")
            )
            or (
                "ModuleType" not in preparation_home
                or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
            )
            or (
                (parent_home := parent_metadata[1]) is None
                or native_type(parent_home) is not {}.__class__
            )
            or (parent_metadata[0] is not canonical_parent)
            or (parent_home is not canonical_parent.__dict__)
            or (parent_metadata[0].__dict__ is not parent_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
            )
            or (
                "_operating_parent" not in preparation_home
                or parent_metadata[0] is not preparation_home["_operating_parent"]
            )
            or (
                "_operating_home" not in preparation_home
                or parent_home is not preparation_home["_operating_home"]
            )
            or (native_type(parent_metadata[5]) is not native_tuple)
            or (parent_metadata[5].__len__() != ("declare", "require").__len__())
            or (native_type(parent_metadata[6]) is not native_tuple)
            or (parent_metadata[6].__len__() != ("check", "role").__len__())
            or (
                True
                in native_tuple(
                    native_type(pair) is not native_tuple
                    or pair.__len__() != ("name", "role").__len__()
                    or native_type(pair[0]) is not "".__class__
                    or (native_type(pair[1]) is not native_tuple)
                    or (
                        pair[1].__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                    )
                    or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                    for pair in parent_metadata[5]
                )
            )
            or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
            or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_tuple(pair[1] for pair in parent_metadata[5])
                    + parent_metadata[6]
                )
            )
            or (
                "_operating_origin" not in preparation_home
                or (native_origin := parent_metadata[5][1][1][0]())
                is not preparation_home["_operating_origin"]
            )
            or (native_type(native_origin) is not parent_metadata[2])
            or (
                "ModuleType" not in preparation_home
                or native_type(native_module := native_origin[0])
                is not preparation_home["ModuleType"]
            )
            or (native_module is not canonical_native)
            or (
                (native_home := native_origin[1]) is None
                or native_type(native_home) is not {}.__class__
            )
            or (native_module.__dict__ is not native_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
            )
            or (
                "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
            )
            or (native_type(native_origin[3]) is not native_tuple)
            or (native_origin[3].__len__() != ("check", "require").__len__())
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_origin[3]
                )
            )
            or (
                "_system_execution_originals" not in native_home
                or native_home["_system_execution_originals"] is not native_origin[3][0][0]
            )
            or (
                "_require_native_paper_system_execution" not in native_home
                or native_home["_require_native_paper_system_execution"]
                is not native_origin[3][1][0]
            )
            or (native_origin[3][0][0]() is not None)
            or (
                (
                    actual_native_current := native_origin[3][1][0](
                        native_origin[2], "_operating_preparation_current"
                    )
                )
                is None
                or native_type(actual_native_current) is not native_function
            )
            or (actual_native_current(), False)[1]
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        if preparation_home["_engine_metadata_origin"](_NATIVE_PAPER_ENTRY_PREPARATION) is None:
            raise InvalidCommit("PAPER_PREPARATION_UNISSUED_ENGINE_METADATA")
        if (
            check is not check_record[0]
            or check.__code__ is not check_record[1]
            or check.__globals__ is not check_record[2]
            or (check.__closure__ is not None)
            or (check.__defaults__ is not None)
            or (check.__kwdefaults__ is not None)
            or (not check(guard, guard_record))
            or (not check(wrapper, wrapper_record))
            or (not check(inner, inner_record))
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        guard()
        if _prepare_native_paper_entry is not wrapper:
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        async with _prepare_native_paper_entry(self, intent) as prepared:
            yield prepared

    return prepared_entry


def _build_native_paper_preparation_entry(
    original: FunctionType,
    records: "_PreparationBoundary",
    body_builder: "_PreparationBodyBuilder" = _build_native_paper_preparation_body,
) -> FunctionType:
    guard_record, check_record, wrapper_record, inner_record = records
    guard, check, wrapper, inner = (
        guard_record[0],
        check_record[0],
        wrapper_record[0],
        inner_record[0],
    )
    # These are the genuine original stdlib helper's constructor and full owned generator.
    context_kind: type[_AsyncGeneratorContextManager[NativePaperPreparedEntry]] = (
        original.__globals__["_AsyncGeneratorContextManager"]
    )
    actual: object = body_builder(records)
    if type(actual) is not FunctionType:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    func: FunctionType = actual
    func_record: _PreparedFunction = (
        func,
        func.__code__,
        func.__globals__,
        func.__closure__,
        tuple(cell.cell_contents for cell in func.__closure__ or ()),
        func.__defaults__,
        func.__kwdefaults__,
    )

    def prepare_paper_entry(
        *args: object, **kwds: object
    ) -> "AbstractAsyncContextManager[NativePaperPreparedEntry]":
        native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
        if (
            (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
            or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
            or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
            or (
                (module_kind := ModuleType) is None
                or native_type(module_kind) is not native_kinds[0]
            )
            or (not module_kind.__flags__ & 1 << 8)
            or module_kind.__flags__ & 1 << 9
            or (module_kind.__name__ != "module")
            or (module_kind.__mro__.__len__() != ("module", "object").__len__())
            or (module_kind.__mro__[1] is not ().__class__.__base__)
            or (
                (sys_module := defining_home.get("sys")) is None
                or sys_module is not sys
                or native_type(sys_module) is not module_kind
            )
            or (
                (sys_frame := sys_module.__dict__.get("_getframe")) is None
                or native_type(sys_frame) is not [].append.__class__
            )
            or (sys_frame.__name__ != "_getframe")
            or (sys_frame.__self__ is not sys_module)
            or (
                (module_cache := sys_module.__dict__.get("modules")) is None
                or native_type(module_cache) is not {}.__class__
            )
            or (
                (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                or native_type(canonical_source) is not module_kind
            )
            or (
                (canonical_parent := module_cache.get("trader.risk")) is None
                or native_type(canonical_parent) is not module_kind
            )
            or (
                (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                or native_type(canonical_native) is not module_kind
            )
            or (
                (preparation_home := canonical_source.__dict__) is None
                or native_type(preparation_home) is not {}.__class__
            )
            or (
                native_type(_prepare_native_paper_entry) is not (native_function := native_kinds[1])
            )
            or (native_type(_prepare_native_paper_entry.__dict__) is not {}.__class__)
            or (
                (source_body := _prepare_native_paper_entry.__dict__.get("__wrapped__")) is None
                or native_type(source_body) is not native_function
            )
            or (source_body.__globals__ is not preparation_home)
            or (
                "_operating_parent" not in preparation_home
                or preparation_home["_operating_parent"] is not canonical_parent
            )
            or (
                "_operating_native_module" not in preparation_home
                or preparation_home["_operating_native_module"] is not canonical_native
            )
            or ("_operating_metadata" not in preparation_home)
            or (
                (parent_metadata := preparation_home["_operating_metadata"]) is None
                or native_type(parent_metadata) is not native_tuple
            )
            or (
                parent_metadata.__len__()
                != (
                    "module",
                    "namespace",
                    "kind",
                    "mro",
                    "image",
                    "operations",
                    "helpers",
                ).__len__()
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                is not parent_metadata
            )
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                is not preparation_home.get("_operating_origin")
            )
            or (
                "ModuleType" not in preparation_home
                or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
            )
            or (
                (parent_home := parent_metadata[1]) is None
                or native_type(parent_home) is not {}.__class__
            )
            or (parent_metadata[0] is not canonical_parent)
            or (parent_home is not canonical_parent.__dict__)
            or (parent_metadata[0].__dict__ is not parent_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
            )
            or (
                "_operating_parent" not in preparation_home
                or parent_metadata[0] is not preparation_home["_operating_parent"]
            )
            or (
                "_operating_home" not in preparation_home
                or parent_home is not preparation_home["_operating_home"]
            )
            or (native_type(parent_metadata[5]) is not native_tuple)
            or (parent_metadata[5].__len__() != ("declare", "require").__len__())
            or (native_type(parent_metadata[6]) is not native_tuple)
            or (parent_metadata[6].__len__() != ("check", "role").__len__())
            or (
                True
                in native_tuple(
                    native_type(pair) is not native_tuple
                    or pair.__len__() != ("name", "role").__len__()
                    or native_type(pair[0]) is not "".__class__
                    or (native_type(pair[1]) is not native_tuple)
                    or (
                        pair[1].__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                    )
                    or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                    for pair in parent_metadata[5]
                )
            )
            or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
            or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_tuple(pair[1] for pair in parent_metadata[5])
                    + parent_metadata[6]
                )
            )
            or (
                "_operating_origin" not in preparation_home
                or (native_origin := parent_metadata[5][1][1][0]())
                is not preparation_home["_operating_origin"]
            )
            or (native_type(native_origin) is not parent_metadata[2])
            or (
                "ModuleType" not in preparation_home
                or native_type(native_module := native_origin[0])
                is not preparation_home["ModuleType"]
            )
            or (native_module is not canonical_native)
            or (
                (native_home := native_origin[1]) is None
                or native_type(native_home) is not {}.__class__
            )
            or (native_module.__dict__ is not native_home)
            or (
                "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
            )
            or (
                "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
            )
            or (native_type(native_origin[3]) is not native_tuple)
            or (native_origin[3].__len__() != ("check", "require").__len__())
            or (
                True
                in native_tuple(
                    native_type(role) is not native_tuple
                    or role.__len__()
                    != (
                        "function",
                        "code",
                        "globals",
                        "closure",
                        "cells",
                        "defaults",
                        "keywords",
                        "items",
                    ).__len__()
                    or native_type(role[0]) is not native_function
                    or (role[0].__code__ is not role[1])
                    or (role[0].__globals__ is not role[2])
                    or (role[0].__closure__ is not role[3])
                    or (native_type(role[4]) is not native_tuple)
                    or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                    or (
                        True
                        in native_tuple(
                            cell.cell_contents is not values.__next__()
                            for values in (role[4].__iter__(),)
                            for cell in role[0].__closure__ or ()
                        )
                    )
                    or (role[0].__defaults__ is not None)
                    or (role[0].__kwdefaults__ is not None)
                    or (role[5] is not None)
                    or (role[6] is not None)
                    or (native_type(role[7]) is not native_tuple)
                    or (role[7].__len__() != 0)
                    for role in native_origin[3]
                )
            )
            or (
                "_system_execution_originals" not in native_home
                or native_home["_system_execution_originals"] is not native_origin[3][0][0]
            )
            or (
                "_require_native_paper_system_execution" not in native_home
                or native_home["_require_native_paper_system_execution"]
                is not native_origin[3][1][0]
            )
            or (native_origin[3][0][0]() is not None)
            or (
                (
                    actual_native_current := native_origin[3][1][0](
                        native_origin[2], "_operating_preparation_current"
                    )
                )
                is None
                or native_type(actual_native_current) is not native_function
            )
            or (actual_native_current(), False)[1]
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        if preparation_home["_engine_metadata_origin"](_NATIVE_PAPER_ENTRY_PREPARATION) is None:
            raise InvalidCommit("PAPER_PREPARATION_UNISSUED_ENGINE_METADATA")
        if (
            check is not check_record[0]
            or check.__code__ is not check_record[1]
            or check.__globals__ is not check_record[2]
            or (check.__closure__ is not None)
            or (check.__defaults__ is not None)
            or (check.__kwdefaults__ is not None)
            or (not check(guard, guard_record))
            or (not check(wrapper, wrapper_record))
            or (not check(inner, inner_record))
            or (not check(func, func_record))
        ):
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        guard()
        if _prepare_native_paper_entry is not wrapper:
            raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
        # Exact original synchronous contextlib helper return; no new context policy.
        return context_kind(func, args, kwds)

    declared: object = prepare_paper_entry
    if type(declared) is not FunctionType:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    vars(declared)["__wrapped__"] = func
    return declared


_NATIVE_PAPER_ENTRY_PREPARATION = _complete_native_paper_entry_engine()
del _build_native_paper_preparation_body, _build_native_paper_preparation_entry


# Read-only setting DATA completion; no ENTRY/SYSTEM issuer is created here.
import asyncio as _setting_asyncio  # noqa: E402 - additive defining completion
import copyreg as _setting_copyreg  # noqa: E402 - defining metadata
from collections.abc import Callable as _SettingCallable  # noqa: E402 - defining metadata
from types import FunctionType as _SettingFunctionType  # noqa: E402 - defining metadata
from typing import cast as _setting_cast  # noqa: E402 - defining metadata

from trader.risk.paper_prepared import (  # noqa: E402 - original completion already loaded
    _ENGINE_METADATA_CHECK as _SETTING_ENGINE_CHECK,
)
from trader.risk.paper_prepared import (  # noqa: E402 - original completion already loaded
    _runtime_capture as _setting_runtime_capture,
)


@dataclass(frozen=True, slots=True)
class PaperSettingInputs:
    """Detached coherent H5 inputs; constructing/copying these DATA grants nothing."""

    request_hash: str
    expected: AdmissionStamp
    inputs: RiskInputs
    limits: RiskLimitSet
    is_fast: bool
    policy_hash: str


async def _read_native_paper_setting_inputs(
    engine: RiskEngine, intent: TradeIntent, *, deadline_ns: int
) -> PaperSettingInputs:
    try:
        definition = _require_native_paper_setting_read(_NATIVE_PAPER_SETTING_READ_COMPLETION)
    except ValueError as error:
        raise InvalidCommit("PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED") from error
    if type(definition) is not _SettingFunctionType:
        raise InvalidCommit("PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED")
    definition_code, definition_globals = definition.__code__, definition.__globals__
    definition_closure = definition.__closure__
    definition_contents = tuple(cell.cell_contents for cell in definition_closure or ())
    definition(engine)
    reading_kind = PaperSettingInputs
    original = _model(TradeIntent, intent)
    if original.book is not RiskBook.PAPER or original.action not in ENTRY_ACTIONS:
        raise InvalidCommit("PAPER_SETTINGS_PAPER_ENTRY_DATA_REQUIRED")
    repository, source = engine._repository, engine._source  # noqa: SLF001 - original engine storage
    if type(repository) is not NativePaperRiskRepository:
        raise InvalidCommit("PAPER_SETTINGS_ACTUAL_NATIVE_REPOSITORY_REQUIRED")
    runtime, metadata, storage, clock, wait, pins, publisher, configuration = (
        _setting_runtime_capture(repository)
    )
    task = _setting_asyncio.current_task()
    now = clock.monotonic_ns()
    if (
        task is None
        or type(deadline_ns) is not int
        or type(wait) is not int
        or wait <= 0
        or now >= deadline_ns
    ):
        raise InvalidCommit("PAPER_SETTINGS_INPUT_OBSERVATION_REFUSED")
    deadline = min(deadline_ns, now + wait * 1_000_000)
    root, expected = _stamp(repository, RiskBook.PAPER)
    async with _setting_asyncio.timeout((deadline - now) / 1_000_000_000):
        def native_collection_source() -> tuple[PreviewSource, FunctionType] | None:
            native_kinds: tuple[object, object] = (().__class__.__class__, (lambda: None).__class__)
            if (
                (native_type := _PREPARED_NATIVE_TYPE) is not ().__class__.__class__
                or (native_tuple := _PREPARED_NATIVE_TUPLE) is not ().__class__
                or native_type(defining_home := (lambda: None).__globals__) is not {}.__class__
                or (
                    (module_kind := ModuleType) is None
                    or native_type(module_kind) is not native_kinds[0]
                )
                or (not module_kind.__flags__ & 1 << 8)
                or module_kind.__flags__ & 1 << 9
                or (module_kind.__name__ != "module")
                or (module_kind.__mro__.__len__() != ("module", "object").__len__())
                or (module_kind.__mro__[1] is not ().__class__.__base__)
                or (
                    (sys_module := defining_home.get("sys")) is None
                    or sys_module is not sys
                    or native_type(sys_module) is not module_kind
                )
                or (
                    (sys_frame := sys_module.__dict__.get("_getframe")) is None
                    or native_type(sys_frame) is not [].append.__class__
                )
                or (sys_frame.__name__ != "_getframe")
                or (sys_frame.__self__ is not sys_module)
                or (
                    (module_cache := sys_module.__dict__.get("modules")) is None
                    or native_type(module_cache) is not {}.__class__
                )
                or (
                    (canonical_source := module_cache.get("trader.risk.paper_prepared")) is None
                    or native_type(canonical_source) is not module_kind
                )
                or (
                    (canonical_parent := module_cache.get("trader.risk")) is None
                    or native_type(canonical_parent) is not module_kind
                )
                or (
                    (canonical_native := module_cache.get("trader.risk.native_paper")) is None
                    or native_type(canonical_native) is not module_kind
                )
                or (
                    (preparation_home := canonical_source.__dict__) is None
                    or native_type(preparation_home) is not {}.__class__
                )
                or (
                    native_type(_prepare_native_paper_entry) is not (native_function := native_kinds[1])
                )
                or (native_type(_prepare_native_paper_entry.__dict__) is not {}.__class__)
                or (
                    (source_body := _prepare_native_paper_entry.__dict__.get("__wrapped__")) is None
                    or native_type(source_body) is not native_function
                )
                or (source_body.__globals__ is not preparation_home)
                or (
                    "_operating_parent" not in preparation_home
                    or preparation_home["_operating_parent"] is not canonical_parent
                )
                or (
                    "_operating_native_module" not in preparation_home
                    or preparation_home["_operating_native_module"] is not canonical_native
                )
                or ("_operating_metadata" not in preparation_home)
                or (
                    (parent_metadata := preparation_home["_operating_metadata"]) is None
                    or native_type(parent_metadata) is not native_tuple
                )
                or (
                    parent_metadata.__len__()
                    != (
                        "module",
                        "namespace",
                        "kind",
                        "mro",
                        "image",
                        "operations",
                        "helpers",
                    ).__len__()
                )
                or (
                    "_NATIVE_OPERATING_EXECUTION_PARENT_METADATA" not in canonical_native.__dict__
                    or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_PARENT_METADATA"]
                    is not parent_metadata
                )
                or (
                    "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in canonical_native.__dict__
                    or canonical_native.__dict__["_NATIVE_OPERATING_EXECUTION_ORIGIN"]
                    is not preparation_home.get("_operating_origin")
                )
                or (
                    "ModuleType" not in preparation_home
                    or native_type(parent_metadata[0]) is not preparation_home["ModuleType"]
                )
                or (
                    (parent_home := parent_metadata[1]) is None
                    or native_type(parent_home) is not {}.__class__
                )
                or (parent_metadata[0] is not canonical_parent)
                or (parent_home is not canonical_parent.__dict__)
                or (parent_metadata[0].__dict__ is not parent_home)
                or (
                    "_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA" not in parent_home
                    or parent_home["_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA"] is not parent_metadata
                )
                or (
                    "_operating_parent" not in preparation_home
                    or parent_metadata[0] is not preparation_home["_operating_parent"]
                )
                or (
                    "_operating_home" not in preparation_home
                    or parent_home is not preparation_home["_operating_home"]
                )
                or (native_type(parent_metadata[5]) is not native_tuple)
                or (parent_metadata[5].__len__() != ("declare", "require").__len__())
                or (native_type(parent_metadata[6]) is not native_tuple)
                or (parent_metadata[6].__len__() != ("check", "role").__len__())
                or (
                    True
                    in native_tuple(
                        native_type(pair) is not native_tuple
                        or pair.__len__() != ("name", "role").__len__()
                        or native_type(pair[0]) is not "".__class__
                        or (native_type(pair[1]) is not native_tuple)
                        or (
                            pair[1].__len__()
                            != (
                                "function",
                                "code",
                                "globals",
                                "closure",
                                "cells",
                                "defaults",
                                "keywords",
                                "items",
                            ).__len__()
                        )
                        or (pair[0] not in parent_home or parent_home[pair[0]] is not pair[1][0])
                        for pair in parent_metadata[5]
                    )
                )
                or (parent_metadata[5][0][0] != "_declare_native_operating_execution_origin")
                or (parent_metadata[5][1][0] != "_require_native_operating_execution_origin")
                or (
                    True
                    in native_tuple(
                        native_type(role) is not native_tuple
                        or role.__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                        or native_type(role[0]) is not native_function
                        or (role[0].__code__ is not role[1])
                        or (role[0].__globals__ is not role[2])
                        or (role[0].__closure__ is not role[3])
                        or (native_type(role[4]) is not native_tuple)
                        or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                        or (
                            True
                            in native_tuple(
                                cell.cell_contents is not values.__next__()
                                for values in (role[4].__iter__(),)
                                for cell in role[0].__closure__ or ()
                            )
                        )
                        or (role[0].__defaults__ is not None)
                        or (role[0].__kwdefaults__ is not None)
                        or (role[5] is not None)
                        or (role[6] is not None)
                        or (native_type(role[7]) is not native_tuple)
                        or (role[7].__len__() != 0)
                        for role in native_tuple(pair[1] for pair in parent_metadata[5])
                        + parent_metadata[6]
                    )
                )
                or (
                    "_operating_origin" not in preparation_home
                    or (native_origin := parent_metadata[5][1][1][0]())
                    is not preparation_home["_operating_origin"]
                )
                or (native_type(native_origin) is not parent_metadata[2])
                or (
                    "ModuleType" not in preparation_home
                    or native_type(native_module := native_origin[0])
                    is not preparation_home["ModuleType"]
                )
                or (native_module is not canonical_native)
                or (
                    (native_home := native_origin[1]) is None
                    or native_type(native_home) is not {}.__class__
                )
                or (native_module.__dict__ is not native_home)
                or (
                    "_NATIVE_OPERATING_EXECUTION_ORIGIN" not in native_home
                    or native_home["_NATIVE_OPERATING_EXECUTION_ORIGIN"] is not native_origin
                )
                or (
                    "_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION" not in native_home
                    or native_home["_NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION"] is not native_origin[2]
                )
                or (native_type(native_origin[3]) is not native_tuple)
                or (native_origin[3].__len__() != ("check", "require").__len__())
                or (
                    True
                    in native_tuple(
                        native_type(role) is not native_tuple
                        or role.__len__()
                        != (
                            "function",
                            "code",
                            "globals",
                            "closure",
                            "cells",
                            "defaults",
                            "keywords",
                            "items",
                        ).__len__()
                        or native_type(role[0]) is not native_function
                        or (role[0].__code__ is not role[1])
                        or (role[0].__globals__ is not role[2])
                        or (role[0].__closure__ is not role[3])
                        or (native_type(role[4]) is not native_tuple)
                        or ((role[0].__closure__ or ()).__len__() != role[4].__len__())
                        or (
                            True
                            in native_tuple(
                                cell.cell_contents is not values.__next__()
                                for values in (role[4].__iter__(),)
                                for cell in role[0].__closure__ or ()
                            )
                        )
                        or (role[0].__defaults__ is not None)
                        or (role[0].__kwdefaults__ is not None)
                        or (role[5] is not None)
                        or (role[6] is not None)
                        or (native_type(role[7]) is not native_tuple)
                        or (role[7].__len__() != 0)
                        for role in native_origin[3]
                    )
                )
                or (
                    "_system_execution_originals" not in native_home
                    or native_home["_system_execution_originals"] is not native_origin[3][0][0]
                )
                or (
                    "_require_native_paper_system_execution" not in native_home
                    or native_home["_require_native_paper_system_execution"]
                    is not native_origin[3][1][0]
                )
                or (native_origin[3][0][0]() is not None)
                or (
                    (
                        actual_native_current := native_origin[3][1][0](
                            native_origin[2], "_operating_preparation_current"
                        )
                    )
                    is None
                    or native_type(actual_native_current) is not native_function
                )
                or (actual_native_current(), False)[1]
            ):
                raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
            origin = preparation_home["_engine_metadata_origin"](_NATIVE_PAPER_ENTRY_PREPARATION)
            if origin is None:
                raise InvalidCommit("PAPER_PREPARATION_UNISSUED_ENGINE_METADATA")
            surface = origin[0]
            carrier = (value for name, value in surface.slots if name == "_native_collection_carrier").__next__()
            if native_type(carrier) is not preparation_home["MethodType"]:
                raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            if surface.cls.__dict__.get("_native_collection_carrier") is not carrier:
                raise InvalidCommit("PAPER_INPUTS_EARLIER_SERVICE_ROOT_REQUIRED")
            result: tuple[PreviewSource, FunctionType] | None = carrier.__func__(engine)
            return result
        native_collection = native_collection_source()
        if native_collection is None:
            packet = await source.collect(_model(TradeIntent, original), _copied_stamp(expected))
        else:
            native_source, collect_original = native_collection
            packet = await collect_original(native_source, _model(TradeIntent, original), _copied_stamp(expected))
    try:
        unchanged = _require_native_paper_setting_read(_NATIVE_PAPER_SETTING_READ_COMPLETION)
    except ValueError as error:
        raise InvalidCommit("PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED") from error
    if unchanged is not definition:
        raise InvalidCommit("PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED")
    if (
        definition is not _native_paper_setting_read_definition
        or definition.__code__ is not definition_code
        or definition.__globals__ is not definition_globals
        or definition.__closure__ is not definition_closure
        or any(
            cell.cell_contents is not value
            for cell, value in zip(definition_closure or (), definition_contents, strict=True)
        )
    ):
        raise InvalidCommit("PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED")
    definition(engine)
    _bind(packet, content_hash(original), expected, RiskBook.PAPER)
    if packet.limits is None or packet.policy is None:
        raise InvalidCommit("PAPER_SETTINGS_CURRENT_LIMITS_UNAVAILABLE")
    result = reading_kind(
        content_hash(original),
        _copied_stamp(expected),
        _model(RiskInputs, packet.inputs),
        _model(RiskLimitSet, packet.limits),
        packet.policy.fast,
        decision_policy_hash(packet.policy, packet.aggregate),
    )
    current = _setting_runtime_capture(repository)
    end = clock.monotonic_ns()
    if (
        _setting_asyncio.current_task() is not task
        or engine._repository is not repository  # noqa: SLF001 - same actual original owner
        or engine._source is not source  # noqa: SLF001 - same actual original source
        or repository._capture_root() is not root  # noqa: SLF001 - original pointer only
        or repository._publisher is not publisher  # noqa: SLF001 - actual native owner
        or current[0] is not runtime
        or current[1] is not metadata
        or current[2] is not storage
        or current[3] is not clock
        or current[4] != wait
        or current[6] is not publisher
        or current[7] is not configuration
        or any(storage.get(name) is not value for name, value in pins)
        or end < now
        or end >= deadline
    ):
        raise InvalidCommit("PAPER_SETTINGS_INPUT_READ_CHANGED")
    return result


def _complete_native_paper_setting_read() -> _SettingCallable[[RiskEngine], _SettingFunctionType]:
    namespace = globals()
    kind = RiskEngine
    method: _SettingFunctionType = vars(kind)["read_paper_setting_inputs"]
    method_code = method.__code__
    method_globals = method.__globals__
    reading = PaperSettingInputs
    vars(_setting_copyreg)["_slotnames"](reading)
    reading_layout = tuple(vars(reading).items())
    reading_mro = reading.__mro__
    reading_functions = tuple(
        (value, value.__code__, value.__globals__)
        for _name, value in reading_layout
        if type(value) is _SettingFunctionType
    )
    operations = tuple(
        (name, operation, operation.__code__, operation.__globals__)
        for name in (
            "_read_native_paper_setting_inputs",
            "_model",
            "_stamp",
            "_copied_stamp",
            "_bind",
            "content_hash",
            "decision_policy_hash",
            "_SETTING_ENGINE_CHECK",
            "_setting_runtime_capture",
        )
        for operation in (_setting_cast("_SettingFunctionType", namespace[name]),)
    )

    def definition(engine: RiskEngine) -> _SettingFunctionType:
        if (
            namespace.get("RiskEngine") is not kind
            or type(engine) is not kind
            or vars(kind).get("read_paper_setting_inputs") is not method
            or method.__code__ is not method_code
            or method.__globals__ is not method_globals
            or namespace.get("PaperSettingInputs") is not reading
            or reading.__mro__ != reading_mro
            or tuple(vars(reading)) != tuple(name for name, _value in reading_layout)
            or any(vars(reading).get(name) is not value for name, value in reading_layout)
            or any(
                operation.__code__ is not code or operation.__globals__ is not original_globals
                for operation, code, original_globals in reading_functions
            )
            or any(
                namespace.get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not original_globals
                for name, operation, code, original_globals in operations
            )
        ):
            raise InvalidCommit("PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED")
        _SETTING_ENGINE_CHECK(_NATIVE_PAPER_ENTRY_PREPARATION, engine)
        return _setting_cast("_SettingFunctionType", method)

    return definition


_native_paper_setting_read_definition = _complete_native_paper_setting_read()
_NATIVE_PAPER_SETTING_READ_ROLE = (
    _native_paper_setting_read_definition,
    _native_paper_setting_read_definition.__code__,
    _native_paper_setting_read_definition.__globals__,
    _native_paper_setting_read_definition.__closure__,
    tuple(cell.cell_contents for cell in _native_paper_setting_read_definition.__closure__ or ()),
)
del _complete_native_paper_setting_read


def _issue_native_paper_setting_read_completion() -> tuple[
    object, _SettingCallable[[object], _SettingFunctionType]
]:
    namespace = globals()
    original = _setting_cast("_SettingFunctionType", _native_paper_setting_read_definition)
    declaration = _NATIVE_PAPER_SETTING_READ_ROLE
    code, original_globals = original.__code__, original.__globals__
    closure = original.__closure__
    contents = tuple(cell.cell_contents for cell in closure or ())
    issued = object()

    def require(candidate: object) -> _SettingFunctionType:
        if candidate is not issued:
            raise ValueError("PAPER_SETTINGS_UNISSUED_DEFINING_COMPLETION")
        if (
            namespace.get("_NATIVE_PAPER_SETTING_READ_COMPLETION") is not issued
            or namespace.get("_native_paper_setting_read_definition") is not original
            or namespace.get("_NATIVE_PAPER_SETTING_READ_ROLE") is not declaration
            or original.__code__ is not code
            or original.__globals__ is not original_globals
            or original.__closure__ is not closure
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            )
        ):
            raise ValueError("PAPER_SETTINGS_DEFINING_COMPLETION_CHANGED")
        return _setting_cast("_SettingFunctionType", original)

    return issued, require


_NATIVE_PAPER_SETTING_READ_COMPLETION, _require_native_paper_setting_read = (
    _issue_native_paper_setting_read_completion()
)
del _issue_native_paper_setting_read_completion
