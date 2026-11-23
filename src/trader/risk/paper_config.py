# ruff: noqa: SLF001, PLC0415 -- Same-package Root/Work ownership; lazy imports break the existing Risk cycle.
"""Initial local paper-model custody on the existing nondurable memory root.

The native owner supplies configured PAPER/SIMULATION FeeSource values with
original local activation times. These are model effects, not exchange fee
observations. Detached reads grant no ENTRY authority; final publication checks
the actual ACTIVE source on the same root. Reload and human authentication
remain outside this module. Its private native bridge is trusted composition
plumbing, not a public DTO publication API. Graph validation and native
callbacks run off-lock.
"""

from __future__ import annotations

import asyncio
import weakref
from dataclasses import dataclass, fields, is_dataclass, replace
from decimal import Decimal
from enum import StrEnum
from hashlib import sha256
from types import (
    FunctionType,
    GetSetDescriptorType,
    MappingProxyType,
    MemberDescriptorType,
)
from typing import TYPE_CHECKING, Protocol, cast

from trader.risk.clock_source import _copy_clock_snapshot
from trader.risk.commit_admission import same_financial_root
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import (
    NS_PER_MS,
    ClockBracketRead,
    ClockOffsetSnapshot,
    ClockOffsetState,
    OffsetReason,
    SystemClock,
)
from trader_domain.clock_plan import (
    ClockDependency,
    ClockMismatch,
    CompiledClockPlan,
    check_clock_plan,
    compile_clock_plan,
)
from trader_domain.paper_config import (
    _FAMILY_MODEL_FIELDS,
    _LIMIT_MODEL_FIELDS,
    _METHOD_MODEL_FIELDS,
    NativePaperConfigActivation,
    NativePaperConfigOrigins,
    NativePaperConfigView,
    PaperConfigActivation,
    PaperConfigActivationPayload,
    PaperConfigAvailability,
    PaperConfigCloseReason,
    PaperConfigClosure,
    PaperConfigCoordinate,
    PaperConfigFinalTime,
    PaperConfigReloadStatus,
    PaperConfigUnavailableReason,
    PaperConfigView,
    PaperFeeSelection,
    PaperRiskSelection,
    _copy_retained_paper_risk_selection,
    _same_risk_native,
    copy_paper_config_coordinate,
    copy_paper_config_final_time,
    copy_paper_fee_selection,
    copy_paper_risk_selection,
    native_paper_configuration_bytes,
    native_paper_configuration_from_bytes,
    native_paper_risk_selection_from_record,
    native_paper_risk_selection_record,
    paper_fee_model_record,
    paper_fee_selection_from_record,
    paper_fee_selection_record,
    same_paper_risk_selection,
)
from trader_domain.paper_financial import (
    _NATIVE_PAPER_PROJECTION as _NATIVE_PAPER_ACCOUNT_PROJECTION,
)
from trader_domain.risk_book import BookTerms
from trader_domain.risk_evaluate import EvaluationPolicy, GatePolicy
from trader_domain.risk_inputs import FeeRates, NativePaperSourceV2
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import FamilyLimits, RiskLimitSet, RiskMethod
from trader_domain.risk_ports import RiskStoreError
from trader_domain.risk_replay import DecisionContextV3
from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment
from trader_domain.virtual_account import (
    VirtualAccountConfig,
    copy_virtual_account_config,
    copy_virtual_genesis,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from pydantic import BaseModel

    from trader.risk.memory_store import (
        DecisionReceipt,
        MemoryRiskRepository,
        PreparedDecision,
        _Book,
        _OwnedClock,
        _Root,
    )
    from trader.risk.native_paper import NativePaperRiskRepository, NativePaperWork
    from trader.risk.paper_guard import _GuardState
    from trader.risk.virtual_account import VirtualGenesisReceipt, _OwnedVirtual
    from trader_domain.clock import Clock
    from trader_domain.risk_replay import DecisionContextV2

_NATIVE_ABSENT = object()
_BOOKS = (RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER, RiskBook.LIVE)


@dataclass(frozen=True, slots=True, kw_only=True)
class _NativeCompositionSeal:
    producer_type: type[object]
    validate: FunctionType
    dict_descriptor: GetSetDescriptorType


def _native_function(value: object) -> FunctionType:
    return cast("FunctionType", value)


def _native_composition_descriptor(
    producer_type: type[object], validate: FunctionType
) -> GetSetDescriptorType:
    del validate
    return cast("GetSetDescriptorType", vars(producer_type)["__dict__"])


def _make_native_composition(
    producer_type: type[object], validate: FunctionType
) -> _NativeCompositionSeal:
    """Plain compatibility data for the remaining guard composition consumer."""
    return _NativeCompositionSeal(
        producer_type=producer_type,
        validate=validate,
        dict_descriptor=_native_composition_descriptor(producer_type, validate),
    )


def _native_record_current(load: _NativePaperConfigLoad) -> bool:
    return getattr(load.producer, "_binding", None) is load


def _native_validate(binding: _NativeBinding) -> None:
    binding.validate()


class PaperConfigurationUnavailable(RiskStoreError):  # noqa: N818 - adopted API name
    """The actual initial configured-model source cannot become inspectably active."""


class PaperConfigInitialStatus(StrEnum):
    """Initial activation outcomes; duplicate is historical recovery only."""

    INSTALLED = "INSTALLED"
    ORIGINAL_DUPLICATE = "ORIGINAL_DUPLICATE"
    STALE = "STALE"
    UNAVAILABLE = "UNAVAILABLE"
    CLOSED = "CLOSED"


@dataclass(frozen=True, slots=True)
class PaperConfigInitialResult:
    status: PaperConfigInitialStatus
    activation: PaperConfigActivation | None
    current_coordinate: PaperConfigCoordinate
    unavailable_reason: PaperConfigUnavailableReason | None


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class _NativeIdentityLink:
    storage: dict[str, object] | MappingProxyType[str, object]
    name: str
    expected: object


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class _NativeStorage:
    owner: object
    kind: type[object]
    descriptor: object
    storage: dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class _NativePaperConfigLoad:
    producer: object
    invocation: object
    terminal: object
    loader_result: object
    genesis: object
    selection: PaperFeeSelection
    risk_selection: PaperRiskSelection
    clock: Clock
    validate: Callable[[], None]


@dataclass(frozen=True, slots=True)
class _RiskSlotSnapshot:
    owner: object
    kind: type[object]
    name: str
    descriptor: MemberDescriptorType
    expected: object


_FEE_SELECTION_FIELDS = (
    "book",
    "source_kind",
    "maker_rate",
    "taker_rate",
    "maker_origin",
    "taker_origin",
)

_RISK_SELECTION_FIELDS = (
    "book",
    "source_kind",
    "configured_limits",
    "method",
    "controls",
    "origins",
)
_RISK_CONTROL_FIELDS = (
    "facts_max_age_ns",
    "authority_margin_ns",
    "fence_margin",
    "depth_snapshot_max_age_ns",
    "instrument_max_age_ns",
    "account_max_age_ns",
    "execution_verdict_max_age_ns",
    "intent_ttl_ns",
)
_RISK_ORIGIN_FIELDS = (
    "key",
    "key_class",
    "type_name",
    "default_kind",
    "default_value",
    "registry_source",
    "selected_version",
    "source",
    "history",
    "selected_history_index",
)

_RISK_READ_ROW_FIELDS = (
    "key",
    "key_class",
    "type_name",
    "value_json",
    "version",
    "ts_utc_ns",
    "actor_kind",
    "actor_role",
    "actor_episode_id",
    "rationale",
    "evidence_refs",
)
_RISK_READ_MODEL_FIELDS: tuple[tuple[type[BaseModel], tuple[str, ...]], ...] = (
    (RiskLimitSet, _LIMIT_MODEL_FIELDS),
    (RiskMethod, _METHOD_MODEL_FIELDS),
    (FamilyLimits, _FAMILY_MODEL_FIELDS),
)


@dataclass(frozen=True, slots=True)
class _NativeBinding:
    load: _NativePaperConfigLoad
    producer: object
    invocation: object
    terminal: object
    loader_result: object
    genesis: object
    selection: PaperFeeSelection
    risk_selection: PaperRiskSelection
    clock: Clock
    validate: Callable[[], None]


@dataclass(frozen=True, slots=True)
class _ConfigUnavailable:
    reason: PaperConfigUnavailableReason
    registration: _NativePaperConfigLoad | None


@dataclass(frozen=True, slots=True)
class _PreparedAssociation:
    base: _Root
    book: _Book
    virtual: _OwnedVirtual
    clock: _OwnedClock
    registration: _NativePaperConfigLoad
    binding: _NativeBinding
    plan: CompiledClockPlan


@dataclass(frozen=True, slots=True)
class _ConfigActive:
    registration: _NativePaperConfigLoad
    activation: PaperConfigActivation
    prepared_association: _PreparedAssociation


@dataclass(frozen=True, slots=True)
class _ConfigClosed:
    registration: _NativePaperConfigLoad
    previous_active: _ConfigActive | None
    closure: PaperConfigClosure


type _ConfigState = _ConfigUnavailable | _ConfigActive | _ConfigClosed


def _unregistered_config() -> _ConfigState:
    return _ConfigUnavailable(PaperConfigUnavailableReason.NOT_BOUND, None)


@dataclass(frozen=True, slots=True)
class _OwnerDispatch:
    prepare: Callable[
        [PaperConfigurationOwner, _Root, _Book, _OwnedVirtual, _NativePaperConfigLoad, object],
        _Prepared,
    ]
    publish: Callable[[PaperConfigurationOwner, _Prepared], PaperConfigInitialResult]
    historical: Callable[
        [
            PaperConfigurationOwner,
            _Root,
            PaperConfigInitialStatus,
            PaperConfigActivation | None,
            PaperConfigUnavailableReason | None,
        ],
        PaperConfigInitialResult,
    ]
    retire: Callable[[PaperConfigurationOwner, object], None]
    registered: Callable[[PaperConfigurationOwner, _Root], bool]
    core: Callable[[_CoreGuards], bool]


@dataclass(frozen=True, slots=True)
class _Shells:
    root: type[_Root]
    book: type[_Book]
    virtual: Callable[[VirtualGenesisReceipt, _ConfigState, _GuardState], _OwnedVirtual]
    virtual_class: type[_OwnedVirtual]
    copy_receipt: Callable[[VirtualGenesisReceipt], VirtualGenesisReceipt]


@dataclass(frozen=True, slots=True)
class _Prepared:
    association: _PreparedAssociation
    token: object
    private_payload: PaperConfigActivationPayload
    public_payload: PaperConfigActivationPayload
    coordinate: PaperConfigCoordinate
    slots: tuple[tuple[RiskBook, _Book], ...]
    signing_cap_ns: int


type _CoreGuards = tuple[tuple[dict[str, object] | MappingProxyType[str, object], str, object], ...]


def _record[T](original: T, kind: type[T]) -> dict[str, object]:
    if type(original) is not kind:
        raise TypeError("paper configuration evidence has an invalid record type")
    return {field.name: getattr(original, field.name) for field in fields(kind)}


def _integer(value: object, *, minimum: int | None = None) -> int:
    if type(value) is not int:
        raise TypeError("paper configuration evidence needs native integer coordinates")
    if minimum is not None and value < minimum:
        raise ValueError("paper configuration evidence coordinate is below its minimum")
    return value


def _copy_read(original: ClockBracketRead) -> ClockBracketRead:
    raw = _record(original, ClockBracketRead)
    first = _integer(raw["monotonic_before_ns"])
    utc = _integer(raw["host_utc_ns"])
    last = _integer(raw["monotonic_after_ns"])
    if last < first:
        raise ValueError("paper configuration clock bracket is reversed")
    return ClockBracketRead(monotonic_before_ns=first, host_utc_ns=utc, monotonic_after_ns=last)


def _same_selection(left: object, right: object) -> bool:
    """Compare detached neutral originals off-lock, including Decimal representation."""
    if type(left) is not type(right):
        return False
    if type(left) is Decimal and type(right) is Decimal:
        return left.as_tuple() == right.as_tuple()
    if is_dataclass(left) and not isinstance(left, type):
        return all(
            _same_selection(getattr(left, field.name), getattr(right, field.name))
            for field in fields(left)
        )
    if type(left) is tuple and type(right) is tuple:
        return len(left) == len(right) and all(
            _same_selection(a, b) for a, b in zip(left, right, strict=True)
        )
    return bool(left == right)


def _risk_slots_current(rows: tuple[_RiskSlotSnapshot, ...]) -> bool:
    """Compatibility for the old guard consumer; no slot authentication."""
    del rows
    return True


def _executable_context(
    work: NativePaperWork, unit: PreparedDecision | DecisionReceipt
) -> DecisionContextV2 | DecisionContextV3:
    """The decision context ``check_executable`` compares with the current configuration.

    A DECISION is the commit boundary: its context bytes are replayed there against their
    anchors (the original ``_replayed_context``). An ENTRY carries that same committed receipt,
    whose bytes were replayed at its DECISION commit and never change: VALIDATE-AT-BOUNDARY-
    20261121 (measured DIAG-ENTRY-b58affa4-B: replaying them again took 1.33-1.40 s of the
    1.8 s TX1 ENTRY Writer job on the router) uses its validated context, the same one the entry
    lease, claim and in-FULL restriction read (``bound_decision_context``: the judge's own
    object in process, else the bytes decoded and checked against their hash).
    """
    from trader.risk.memory_store import (
        _replayed_context,
        bound_decision_context,
    )
    from trader.risk.native_paper import NativePaperWorkKind

    if unit.context is None or not unit.records:
        raise PaperConfigurationUnavailable("native executable original context unavailable")
    if work._kind is NativePaperWorkKind.ENTRY:
        return bound_decision_context(unit.context)
    return _replayed_context(unit.context, unit.records[-1], unit.answer)


def _same_context_risk_value(left: object, right: object) -> bool:
    """Canonical replay preserves exact financial values, not Decimal scale.

    This comparison is off-lock and limited to existing finite risk model fields.
    Native source graph/storage/origin identity checks keep their stricter form.
    """
    if type(left) is not type(right):
        return False
    if type(left) is Decimal and type(right) is Decimal:
        return left.is_finite() and right.is_finite() and left == right
    for kind, names in _RISK_READ_MODEL_FIELDS:
        if type(left) is kind:
            mine = {name: getattr(left, name) for name in names}
            theirs = {name: getattr(right, name) for name in names}
            return all(_same_context_risk_value(mine[name], theirs[name]) for name in names)
    if type(left) is tuple and type(right) is tuple:
        return len(left) == len(right) and all(
            _same_context_risk_value(a, b) for a, b in zip(left, right, strict=True)
        )
    return _same_risk_native(left, right)


def _checked_load(load: _NativePaperConfigLoad) -> _NativeBinding:
    if not _native_record_current(load):
        raise PaperConfigurationUnavailable("native configuration registration changed")
    return _NativeBinding(
        load,
        load.producer,
        load.invocation,
        load.terminal,
        load.loader_result,
        load.genesis,
        load.selection,
        load.risk_selection,
        load.clock,
        load.validate,
    )


def _binding_current(binding: _NativeBinding, *, retained_model: bool = False) -> bool:
    if not _native_record_current(binding.load):
        return False
    if retained_model:
        return True
    return bool(
        getattr(binding.producer, "alive", False)
        and getattr(binding.producer, "stage", None) == "COMPLETE"
    )


def _copy_payload(
    original: PaperConfigActivationPayload,
    risk_copier: Callable[[PaperRiskSelection], PaperRiskSelection],
) -> PaperConfigActivationPayload:
    raw = _record(original, PaperConfigActivationPayload)
    selection = copy_paper_fee_selection(cast("PaperFeeSelection", raw["selection"]))
    risk_selection = risk_copier(cast("PaperRiskSelection", raw["risk_selection"]))
    genesis = copy_virtual_genesis(original.genesis)
    seed = copy_virtual_account_config(
        VirtualAccountConfig(
            book=selection.book,
            starting_equity_usd=genesis.starting_equity_usd,
            origin=original.seed_origin,
        )
    ).origin
    coordinates = tuple(
        copy_paper_config_coordinate(cast("PaperConfigCoordinate", raw[name]))
        for name in ("genesis_before", "genesis_after", "before", "after")
    )
    if (
        genesis.book is not selection.book
        or risk_selection.book is not selection.book
        or any(row.book is not selection.book for row in coordinates)
    ):
        raise ValueError("paper configuration originals must belong to one exact virtual book")
    if coordinates[2] != coordinates[3]:
        raise ValueError("configuration-only activation leaves its financial coordinate unchanged")
    if type(raw["clock_source"]) is not VenueId or original.clock_source is not VenueId.BINANCE:
        raise ValueError("native paper configuration retains its actual Binance clock source")
    snapshot = _copy_clock_snapshot(original.clock_snapshot)
    reading = _copy_read(original.preparation_read)
    index = _integer(raw["selected_sample_index"], minimum=0)
    offset = _integer(raw["selected_offset_ns"])
    if index >= len(snapshot.samples) or snapshot.samples[index].offset_ns != offset:
        raise ValueError("paper configuration retains its exact selected original clock slot")
    if type(raw["reference_state"]) is not ClockOffsetState:
        raise TypeError("paper configuration reference clock state is a native enum")
    if type(raw["reference_reasons"]) is not tuple or any(
        type(reason) is not OffsetReason for reason in original.reference_reasons
    ):
        raise TypeError("paper configuration reference reasons require their exact native tuple")
    if (
        type(raw["source_kind"]) is not str
        or raw["source_kind"] != "PAPER_CONFIGURED_MODEL"
        or type(raw["activation_time_basis"]) is not str
        or raw["activation_time_basis"] != "LOCAL_CONFIG_EFFECT"
        or raw["exchange_rate_observed_at_utc_ns"] is not None
    ):
        raise ValueError("paper configuration activation is a local model effect only")
    observed = ClockOffsetSnapshot.project_bracket(
        snapshot,
        host_utc_ns=reading.host_utc_ns,
        monotonic_before_ns=reading.monotonic_before_ns,
        monotonic_after_ns=reading.monotonic_after_ns,
    )
    if (
        observed.selected_sample_index != index
        or not observed.selection_stable
        or not observed.state_reasons_stable
        or not observed.before.estimate.usable_for_signing
        or not observed.after.estimate.usable_for_signing
        or observed.before.estimate.state is not original.reference_state
        or observed.before.estimate.reasons != original.reference_reasons
    ):
        raise ValueError("paper configuration preparation must retain its actual signing component")
    return PaperConfigActivationPayload(
        selection=selection,
        risk_selection=risk_selection,
        genesis=genesis,
        seed_origin=seed,
        genesis_before=coordinates[0],
        genesis_after=coordinates[1],
        before=coordinates[2],
        after=coordinates[3],
        clock_source=original.clock_source,
        clock_snapshot=snapshot,
        preparation_read=reading,
        selected_sample_index=index,
        selected_offset_ns=offset,
        reference_state=original.reference_state,
        reference_reasons=tuple(reason for reason in original.reference_reasons),
        source_kind="PAPER_CONFIGURED_MODEL",
        activation_time_basis="LOCAL_CONFIG_EFFECT",
        exchange_rate_observed_at_utc_ns=None,
    )


def _make_payload_copier(
    copy_payload: Callable[
        [PaperConfigActivationPayload, Callable[[PaperRiskSelection], PaperRiskSelection]],
        PaperConfigActivationPayload,
    ],
    risk_copier: Callable[[PaperRiskSelection], PaperRiskSelection],
) -> Callable[[PaperConfigActivationPayload], PaperConfigActivationPayload]:
    """Choose held originals while preserving the initial one-argument copy seam."""

    def copy_activation_payload(
        original: PaperConfigActivationPayload,
    ) -> PaperConfigActivationPayload:
        return copy_payload(original, risk_copier)

    return copy_activation_payload


_copy_activation_payload = _make_payload_copier(_copy_payload, copy_paper_risk_selection)


def _make_activation_copier(
    copy_payload: Callable[
        [PaperConfigActivationPayload, Callable[[PaperRiskSelection], PaperRiskSelection]],
        PaperConfigActivationPayload,
    ],
    retained_risk_copier: Callable[[PaperRiskSelection], PaperRiskSelection],
) -> Callable[[PaperConfigActivation], PaperConfigActivation]:
    """Hold raw historical risk detachment separately from current model factories."""

    def copy_activation(original: PaperConfigActivation) -> PaperConfigActivation:
        raw = _record(original, PaperConfigActivation)
        payload = copy_payload(
            cast("PaperConfigActivationPayload", raw["payload"]), retained_risk_copier
        )
        final = copy_paper_config_final_time(cast("PaperConfigFinalTime", raw["final_time"]))
        if final.activation_utc_ns != final.host_utc_ns + payload.selected_offset_ns:
            raise ValueError(
                "paper configuration activation retains actual UTC plus original offset"
            )
        plan = compile_clock_plan(
            payload.clock_snapshot,
            reference=payload.preparation_read,
            dependency=ClockDependency.SELECTED_BRANCH,
        )
        match = check_clock_plan(
            plan,
            reading=ClockBracketRead(
                monotonic_before_ns=final.monotonic_before_ns,
                host_utc_ns=final.host_utc_ns,
                monotonic_after_ns=final.monotonic_after_ns,
            ),
        )
        if isinstance(match, ClockMismatch) or match != (
            final.activation_utc_ns,
            final.uncertainty_before_ns,
            final.uncertainty_after_ns,
            final.corrected_ms,
            final.upper_uncertainty_ms,
            final.usable_membership_stable,
        ):
            raise ValueError(
                "paper configuration final evidence differs from its original scalar result"
            )
        if (
            final.uncertainty_after_ns
            >= payload.clock_snapshot.policy.max_uncertainty_ms * NS_PER_MS
        ):
            raise ValueError("paper configuration original final bracket was not signing usable")
        return PaperConfigActivation(payload=payload, final_time=final)

    return copy_activation


_copy_activation = _make_activation_copier(_copy_payload, _copy_retained_paper_risk_selection)


def _copy_view(original: PaperConfigView) -> PaperConfigView:
    raw = _record(original, PaperConfigView)
    coordinate = copy_paper_config_coordinate(original.current_coordinate)
    if type(raw["book"]) is not RiskBook or original.book is not coordinate.book:
        raise ValueError("paper configuration view must retain its one captured book")
    if type(raw["availability"]) is not PaperConfigAvailability:
        raise TypeError("paper configuration availability is an exact native enum")
    reason = original.unavailable_reason
    if reason is not None and type(reason) is not PaperConfigUnavailableReason:
        raise TypeError("paper configuration unavailability reason is an exact native enum")
    activation = None if original.activation is None else _copy_activation(original.activation)
    closure = original.closure
    if closure is not None:
        _record(closure, PaperConfigClosure)
        if (
            type(closure.reason) is not PaperConfigCloseReason
            or closure.book is not coordinate.book
        ):
            raise TypeError("paper configuration closure requires its exact book and native reason")
        closure = PaperConfigClosure(
            book=closure.book,
            reason=closure.reason,
            coordinate=copy_paper_config_coordinate(closure.coordinate),
        )
        if closure.coordinate.book is not coordinate.book:
            raise ValueError("paper configuration closure coordinate belongs to another book")
    if activation is not None and activation.payload.selection.book is not coordinate.book:
        raise ValueError("paper configuration activation belongs to another book")
    if original.availability is PaperConfigAvailability.ACTIVE:
        valid = activation is not None and reason is None and closure is None
    elif original.availability is PaperConfigAvailability.UNAVAILABLE:
        valid = activation is None and reason is not None and closure is None
    else:
        valid = reason is None and closure is not None
    if not valid:
        raise ValueError("paper configuration view availability must match its retained evidence")
    return PaperConfigView(
        book=coordinate.book,
        availability=original.availability,
        activation=activation,
        unavailable_reason=reason,
        closure=closure,
        current_coordinate=coordinate,
    )


def _state(virtual: _OwnedVirtual) -> _ConfigState:
    value: object = object.__getattribute__(virtual, "config")
    if type(value) not in (_ConfigUnavailable, _ConfigActive, _ConfigClosed):
        raise TypeError("owned virtual book must retain its explicit configuration state")
    return cast("_ConfigState", value)


def _coordinate(root: _Root, book: RiskBook) -> PaperConfigCoordinate:
    return PaperConfigCoordinate(
        book=book, revision=root.books[book].revision, audit_head=root.head
    )


def _current_clock_signs(
    latest: _Root, association: _PreparedAssociation, reading: ClockBracketRead, cap_ns: int
) -> bool:
    """Whether the final activation reading is also signing-usable through the CURRENT clock.

    Judged by content (PRICE-MOVES-LIMIT-ORDERS-20261119): a clock invalidated or re-sampled
    since preparation is checked through a plan compiled from its current snapshot, never
    accepted on the prepared plan alone; an unchanged clock needs no second plan.
    """
    if latest.clock is association.clock:
        return True
    if latest.clock.source is not VenueId.BINANCE:
        return False
    try:
        plan = compile_clock_plan(
            _copy_clock_snapshot(latest.clock.snapshot),
            reference=reading,
            dependency=ClockDependency.SELECTED_BRANCH,
        )
    except (TypeError, ValueError):
        return False
    match = check_clock_plan(plan, reading=reading)
    return not isinstance(match, ClockMismatch) and match[0] >= 0 and match[2] < cap_ns


def _slots(root: _Root) -> tuple[tuple[RiskBook, _Book], ...]:
    """Four known native enum slots, never caller-controlled mapping iteration."""
    return tuple((book, root.books[book]) for book in _BOOKS if book in root.books)


def _replace_books(
    slots: tuple[tuple[RiskBook, _Book], ...], book: RiskBook, replacement: _Book
) -> Mapping[RiskBook, _Book]:
    return MappingProxyType({key: replacement if key is book else value for key, value in slots})


def _install_state(
    shells: _Shells,
    root: _Root,
    book: RiskBook,
    state: _ConfigState,
    slots: tuple[tuple[RiskBook, _Book], ...],
) -> _Root:
    previous = root.books[book]
    virtual = cast("_OwnedVirtual", previous.virtual)
    owned = shells.virtual(virtual.receipt, state, virtual.guard)
    changed = shells.book(
        previous.revision, previous.states, previous.ledger, previous.cash_holds, owned
    )
    return shells.root(
        root.head,
        _replace_books(slots, book, changed),
        root.receipts,
        root.contexts,
        root.records,
        root.clock,
        root.market,
    )


def _active(state: _ConfigState) -> _ConfigActive | None:
    if type(state) is _ConfigActive:
        return state
    if type(state) is _ConfigClosed:
        return state.previous_active
    return None


class PaperConfigurationOwner:
    """One fixed initial model owner; obtain it only from native repository lookup."""

    def __init__(self, repository: MemoryRiskRepository, book: RiskBook) -> None:
        from trader.risk.memory_store import MemoryRiskRepository, _Book, _Root
        from trader.risk.virtual_account import _copy_receipt, _OwnedVirtual

        if (
            type(self) is not PaperConfigurationOwner
            or type(repository) is not MemoryRiskRepository
            or hasattr(repository, "_paper_configurations")
            or hasattr(self, "_repository")
        ):
            raise TypeError("the repository constructs its fixed paper configuration owners")
        if type(book) is not RiskBook or book not in (RiskBook.PAPER, RiskBook.SIMULATION):
            raise TypeError("paper configuration owns only an explicit configured virtual book")
        base = repository._capture_root()
        if book not in base.books or book not in repository._virtual_accounts:
            raise TypeError("paper configuration requires its actual configured virtual owner")
        self._repository = repository
        self._book = book
        constructor = cast(
            "Callable[[VirtualGenesisReceipt, _ConfigState, _GuardState], _OwnedVirtual]",
            _OwnedVirtual,
        )
        self._shells = _Shells(_Root, _Book, constructor, _OwnedVirtual, _copy_receipt)
        self._load: _NativePaperConfigLoad | None = None
        self._binding: _NativeBinding | None = None
        self._selection: PaperFeeSelection | None = None
        self._binding_started = False
        self._attempted = False
        self._attempt_token: object | None = None
        self._prepared: _Prepared | None = None

    def _registered_in(self, root: _Root) -> bool:
        if type(root) is not self._shells.root or self._load is None:
            return False
        book = root.books.get(self._book)
        if book is None or type(book.virtual) is not self._shells.virtual_class:
            return False
        return _state(book.virtual).registration is self._load

    def _register_native(self, load: _NativePaperConfigLoad) -> None:
        repository = self._repository
        with repository._publication:
            if self._binding_started or self._load is not None:
                raise PaperConfigurationUnavailable("native configuration binding is one-shot")
            self._binding_started = True
            base = repository._root
            current = base.books[self._book]
            virtual = current.virtual
            if (
                type(virtual) is not self._shells.virtual_class
                or _state(virtual).registration is not None
            ):
                raise PaperConfigurationUnavailable(
                    "native configuration requires unregistered owned genesis"
                )
        binding = _checked_load(load)
        _native_validate(binding)
        if (
            binding.genesis is not virtual.receipt
            or binding.clock is not repository._clock_controller._clock
        ):
            raise PaperConfigurationUnavailable(
                "native configuration originals belong to another owner"
            )
        selection = copy_paper_fee_selection(binding.selection)
        if selection.book is not self._book:
            raise PaperConfigurationUnavailable("native configuration selected another book")
        reason = (
            PaperConfigUnavailableReason.NOT_ACTIVATED
            if type(binding.clock) is SystemClock
            else PaperConfigUnavailableReason.UNSUPPORTED_CLOCK
        )
        candidate = _install_state(
            self._shells, base, self._book, _ConfigUnavailable(reason, load), _slots(base)
        )
        _native_validate(binding)
        _checked_load(load)
        with repository._publication:
            if repository._root is not base or not _binding_current(binding):
                raise PaperConfigurationUnavailable("native configuration registration is stale")
            self._load, self._binding, self._selection = (load, binding, selection)
            repository._root = candidate

    def _fee_current(
        self, root: _Root, active: _ConfigActive, slots: tuple[_RiskSlotSnapshot, ...]
    ) -> bool:
        """Bounded original identities only; usable under the existing final CAS.

        The held private check operation constructs slots off-lock; callers
        cannot supply this table to commit or donate a positive source.
        """
        binding = self._binding
        if (
            type(root) is not self._shells.root
            or type(active) is not _ConfigActive
            or self._repository._paper_configurations.get(self._book) is not self
            or (type(binding) is not _NativeBinding)
            or (type(self._load) is not _NativePaperConfigLoad)
            or (binding.load is not self._load)
            or (not _binding_current(binding, retained_model=True))
        ):
            return False
        current = root.books.get(self._book)
        if current is None or type(current.virtual) is not self._shells.virtual_class:
            return False
        virtual = current.virtual
        association = active.prepared_association
        if (
            type(association) is not _PreparedAssociation
            or type(association.virtual) is not self._shells.virtual_class
        ):
            return False
        return (
            _state(virtual) is active
            and active.registration is self._load is binding.load
            and (association.registration is self._load)
            and (association.binding is binding)
            and (binding.genesis is virtual.receipt)
            and (association.virtual.receipt is virtual.receipt)
        )

    def _check_fee_model(
        self,
        root: _Root,
        selection: PaperFeeSelection,
        effective_at_utc_ns: int,
        fees: tuple[FeeRates, ...],
    ) -> tuple[_ConfigActive, tuple[_RiskSlotSnapshot, ...]]:
        """Bind declared math to this actual source entirely outside the lock."""
        current = root.books.get(self._book)
        if (
            current is None
            or type(current.virtual) is not self._shells.virtual_class
            or type(_state(current.virtual)) is not _ConfigActive
        ):
            raise PaperConfigurationUnavailable("owned fee model has no active configuration")
        active = cast("_ConfigActive", _state(current.virtual))
        association = active.prepared_association
        if (
            type(association) is not _PreparedAssociation
            or type(association.virtual) is not self._shells.virtual_class
        ):
            raise PaperConfigurationUnavailable(
                "owned fee model has no native activation association"
            )
        activation = active.activation
        payload = activation.payload
        final_time = activation.final_time
        slots = ()
        if not self._fee_current(root, active, slots):
            raise PaperConfigurationUnavailable("owned fee model original association changed")
        owned = copy_paper_fee_selection(payload.selection)
        if self._selection is None or self._binding is None:
            raise PaperConfigurationUnavailable("owned fee model original selection is absent")
        original = paper_fee_model_record(self._selection, final_time.activation_utc_ns)
        if (
            paper_fee_model_record(owned, final_time.activation_utc_ns) != original
            or paper_fee_model_record(self._binding.selection, final_time.activation_utc_ns)
            != original
            or paper_fee_model_record(selection, effective_at_utc_ns) != original
        ):
            raise PaperConfigurationUnavailable("declared fees differ from the actual owned model")
        for row in fees:
            if type(row) is not FeeRates:
                raise PaperConfigurationUnavailable("owned fee model needs exact keyed fee rows")
            require_binance_segment(row.venue)
            if (
                row.maker_rate != owned.maker_rate
                or row.taker_rate != owned.taker_rate
                or row.as_of_utc_ns != final_time.activation_utc_ns
            ):
                raise PaperConfigurationUnavailable("fee table differs from the actual owned model")
        if not self._fee_current(root, active, slots):
            raise PaperConfigurationUnavailable("owned fee model changed during validation")
        return (active, slots)

    def _risk_current(
        self,
        root: _Root,
        active: _ConfigActive,
        slots: tuple[_RiskSlotSnapshot, ...],
        storages: tuple[_NativeStorage, ...],
        links: tuple[_NativeIdentityLink, ...],
    ) -> bool:
        del storages, links
        return self._fee_current(root, active, slots)

    def _check_risk_model(
        self, root: _Root, limits: RiskLimitSet, policy: EvaluationPolicy
    ) -> tuple[
        _ConfigActive,
        tuple[_RiskSlotSnapshot, ...],
        tuple[_NativeStorage, ...],
        tuple[_NativeIdentityLink, ...],
    ]:
        """Match known configured operands; no complete native policy is produced."""
        if (
            type(limits) is not RiskLimitSet
            or type(policy) is not EvaluationPolicy
            or type(policy.book_terms) is not BookTerms
            or (type(policy.gate_policy) is not GatePolicy)
        ):
            raise PaperConfigurationUnavailable("configured policy has no exact known shape")
        owned = self._read_risk_selection()
        if not same_financial_root(self._repository._capture_root(), root):
            raise PaperConfigurationUnavailable("configured risk predecessor changed")
        current = root.books.get(self._book)
        if current is None or type(current.virtual) is not self._shells.virtual_class:
            raise PaperConfigurationUnavailable("configured risk book is absent")
        active = _state(current.virtual)
        binding = self._binding
        if type(active) is not _ConfigActive or type(binding) is not _NativeBinding:
            raise PaperConfigurationUnavailable("configured risk source is not active")
        activation = active.activation
        payload = activation.payload
        selected = payload.risk_selection
        slots = ()
        storages, links = ((), ())
        original_storages, original_links = ((), ())
        storages += original_storages
        links += original_links
        if not self._risk_current(root, active, slots, storages, links):
            raise PaperConfigurationUnavailable("configured risk source changed")
        if (
            not _same_risk_native(selected, owned)
            or not _same_risk_native(binding.risk_selection, owned)
            or (not _same_context_risk_value(limits, owned.configured_limits))
            or (not _same_context_risk_value(policy.method, owned.method))
        ):
            raise PaperConfigurationUnavailable(
                "declared risk operands differ from owned configuration"
            )
        controls = owned.controls
        gate_policy = policy.gate_policy
        if gate_policy is None:
            raise PaperConfigurationUnavailable("configured gate controls are absent")
        pairs = (
            (policy.intent_ttl_ns, controls.intent_ttl_ns),
            (policy.verdict_max_age_ns, controls.execution_verdict_max_age_ns),
            (policy.max_guard_age_ns, controls.facts_max_age_ns),
            (policy.authority_margin_ns, controls.authority_margin_ns),
            (policy.fence_margin, controls.fence_margin),
            (policy.book_terms.max_account_age_ns, controls.account_max_age_ns),
            (gate_policy.instrument_max_age_ns, controls.instrument_max_age_ns),
            (gate_policy.depth_snapshot_max_age_ns, controls.depth_snapshot_max_age_ns),
            (policy.funding_intervals, owned.method.funding_intervals),
        )
        if any((not _same_context_risk_value(actual, expected) for actual, expected in pairs)):
            raise PaperConfigurationUnavailable("declared controls differ from owned configuration")
        if not self._risk_current(root, active, slots, storages, links):
            raise PaperConfigurationUnavailable("configured risk source changed during matching")
        return (active, slots, storages, links)

    def fee_rates(self, key: InstrumentKey) -> FeeRates | None:
        """Return detached configured rates at their original local activation effect.

        as_of_utc_ns retains that effect T, without a numeric expiration or an
        exchange observation claim. Reads require the actual ACTIVE configuration
        and retained native association; sticky closure makes them unavailable.
        The same-root commit checks the actual source again before publication.
        No clock, loader or exchange fee tier is refreshed. Changed native
        class/owner storage may raise PaperConfigurationUnavailable in preflight.
        """
        if type(key) is not InstrumentKey:
            return None
        try:
            require_binance_segment(key.segment)
            InstrumentKey(key.segment, key.symbol)
            root = self._repository._capture_root()
            current = root.books[self._book]
            if type(current.virtual) is not self._shells.virtual_class:
                return None
            active = _state(current.virtual)
            if type(active) is not _ConfigActive:
                return None
            selection = copy_paper_fee_selection(active.activation.payload.selection)
            effective = active.activation.final_time.activation_utc_ns
            state, slots = self._check_fee_model(root, selection, effective, ())
            result = FeeRates(
                symbol=key.symbol,
                venue=key.segment,
                maker_rate=selection.maker_rate,
                taker_rate=selection.taker_rate,
                as_of_utc_ns=effective,
            )
            if not self._fee_current(root, state, slots):
                return None
        except (AttributeError, KeyError, TypeError, ValueError, PaperConfigurationUnavailable):
            return None
        else:
            return result

    def _read_risk_selection(self) -> PaperRiskSelection:
        root = self._repository._capture_root()
        current = root.books.get(self._book)
        if current is None or current.virtual is None:
            raise PaperConfigurationUnavailable("owned risk source book is absent")
        active = _state(current.virtual)
        if not isinstance(active, _ConfigActive) or not self._fee_current(root, active, ()):
            raise PaperConfigurationUnavailable("owned risk source is not active")
        binding = self._binding
        if binding is None:
            raise PaperConfigurationUnavailable("owned risk source registration is absent")
        result = copy_paper_risk_selection(active.activation.payload.risk_selection)
        original = copy_paper_risk_selection(binding.risk_selection)
        if result.book is not self._book or not same_paper_risk_selection(result, original):
            raise PaperConfigurationUnavailable(
                "owned risk selection differs from registered model"
            )
        if not self._fee_current(root, active, ()):
            raise PaperConfigurationUnavailable("owned risk source closed during read")
        return result

    def risk_selection(self) -> PaperRiskSelection | None:
        try:
            return self._read_risk_selection()
        except (AttributeError, KeyError, TypeError, ValueError, PaperConfigurationUnavailable):
            return None

    def capture(self) -> PaperConfigView:
        root = self._repository._capture_root()
        if not self._registered_in(root):
            raise PaperConfigurationUnavailable(
                "paper configuration has no native registered source"
            )
        virtual = cast("_OwnedVirtual", root.books[self._book].virtual)
        state = _state(virtual)
        previous = _active(state)
        availability = (
            PaperConfigAvailability.CLOSED
            if type(state) is _ConfigClosed
            else PaperConfigAvailability.ACTIVE
            if type(state) is _ConfigActive
            else PaperConfigAvailability.UNAVAILABLE
        )
        return _copy_view(
            PaperConfigView(
                book=self._book,
                availability=availability,
                activation=None if previous is None else previous.activation,
                unavailable_reason=state.reason if type(state) is _ConfigUnavailable else None,
                closure=state.closure if type(state) is _ConfigClosed else None,
                current_coordinate=_coordinate(root, self._book),
            )
        )

    def close(self, reason: PaperConfigCloseReason) -> PaperConfigView:
        if type(reason) is not PaperConfigCloseReason:
            raise TypeError("paper configuration close requires its fixed native reason")
        repository = self._repository
        with repository._publication:
            latest = repository._root
            if not self._registered_in(latest):
                raise PaperConfigurationUnavailable(
                    "paper configuration close requires native registration"
                )
            virtual = cast("_OwnedVirtual", latest.books[self._book].virtual)
            state = _state(virtual)
            if type(state) is not _ConfigClosed:
                registration = cast("_NativePaperConfigLoad", state.registration)
                closed = _ConfigClosed(
                    registration,
                    _active(state),
                    PaperConfigClosure(
                        book=self._book, reason=reason, coordinate=_coordinate(latest, self._book)
                    ),
                )
                repository._root = _install_state(
                    self._shells, latest, self._book, closed, _slots(latest)
                )
        return self.capture()

    def reload(self, *args: object, **kwargs: object) -> PaperConfigReloadStatus:  # noqa: ARG002 -- Unsupported before inspecting arguments.
        """Unsupported before inspecting arguments or running any collaborator."""
        return PaperConfigReloadStatus.UNSUPPORTED

    def _prepare(
        self,
        base: _Root,
        current: _Book,
        virtual: _OwnedVirtual,
        load: _NativePaperConfigLoad,
        token: object,
    ) -> _Prepared:
        binding = self._binding
        if binding is None or binding.load is not load:
            raise PaperConfigurationUnavailable("native configuration original binding changed")
        _native_validate(binding)
        _checked_load(load)
        selection = copy_paper_fee_selection(binding.selection)
        risk_selection = copy_paper_risk_selection(binding.risk_selection)
        if (
            not _same_selection(selection, self._selection)
            or not same_paper_risk_selection(risk_selection, binding.risk_selection)
            or risk_selection.book is not self._book
            or (binding.genesis is not virtual.receipt)
        ):
            raise PaperConfigurationUnavailable("native configuration original selection changed")
        if type(binding.clock) is not SystemClock:
            raise PaperConfigurationUnavailable(
                "native configuration has no fixed SystemClock primitive"
            )
        owned_clock = base.clock
        if owned_clock.source is not VenueId.BINANCE:
            raise PaperConfigurationUnavailable("native configuration has another clock source")
        snapshot = _copy_clock_snapshot(owned_clock.snapshot)
        reading = SystemClock.read_bracket(binding.clock)
        observed = ClockOffsetSnapshot.project_bracket(
            snapshot,
            host_utc_ns=reading.host_utc_ns,
            monotonic_before_ns=reading.monotonic_before_ns,
            monotonic_after_ns=reading.monotonic_after_ns,
        )
        index = observed.selected_sample_index
        if (
            index is None
            or not observed.selection_stable
            or (not observed.state_reasons_stable)
            or (not observed.before.estimate.usable_for_signing)
            or (not observed.after.estimate.usable_for_signing)
        ):
            raise PaperConfigurationUnavailable(
                "native configuration preparation is not signing usable"
            )
        plan = compile_clock_plan(
            snapshot, reference=reading, dependency=ClockDependency.SELECTED_BRANCH
        )
        genesis = self._shells.copy_receipt(virtual.receipt)
        coordinate = _coordinate(base, self._book)
        original = PaperConfigActivationPayload(
            selection=selection,
            risk_selection=risk_selection,
            genesis=genesis.genesis,
            seed_origin=genesis.seed_origin,
            genesis_before=PaperConfigCoordinate(
                book=self._book,
                revision=genesis.before.revision,
                audit_head=genesis.before.audit_head,
            ),
            genesis_after=PaperConfigCoordinate(
                book=self._book,
                revision=genesis.after.revision,
                audit_head=genesis.after.audit_head,
            ),
            before=coordinate,
            after=coordinate,
            clock_source=owned_clock.source,
            clock_snapshot=snapshot,
            preparation_read=reading,
            selected_sample_index=index,
            selected_offset_ns=snapshot.samples[index].offset_ns,
            reference_state=observed.before.estimate.state,
            reference_reasons=observed.before.estimate.reasons,
            source_kind="PAPER_CONFIGURED_MODEL",
            activation_time_basis="LOCAL_CONFIG_EFFECT",
            exchange_rate_observed_at_utc_ns=None,
        )
        prepared = _Prepared(
            _PreparedAssociation(base, current, virtual, owned_clock, load, binding, plan),
            token,
            _copy_activation_payload(original),
            _copy_activation_payload(original),
            copy_paper_config_coordinate(coordinate),
            _slots(base),
            snapshot.policy.max_uncertainty_ms * NS_PER_MS,
        )
        _native_validate(binding)
        _checked_load(load)
        self._prepared = prepared
        return prepared

    def _historical_result(
        self,
        root: _Root,
        status: PaperConfigInitialStatus,
        activation: PaperConfigActivation | None,
        reason: PaperConfigUnavailableReason | None,
    ) -> PaperConfigInitialResult:
        return PaperConfigInitialResult(
            status,
            None if activation is None else _copy_activation(activation),
            copy_paper_config_coordinate(_coordinate(root, self._book)),
            reason,
        )

    def _retire(self, token: object) -> None:
        repository = self._repository
        with repository._publication:
            if self._attempt_token is not token:
                return
            self._attempt_token = None
            self._prepared = None
            latest = repository._root
            if self._registered_in(latest):
                virtual = cast("_OwnedVirtual", latest.books[self._book].virtual)
                state = _state(virtual)
                if type(state) is _ConfigUnavailable:
                    repository._root = _install_state(
                        self._shells,
                        latest,
                        self._book,
                        _ConfigUnavailable(
                            PaperConfigUnavailableReason.ATTEMPT_FAILED, state.registration
                        ),
                        _slots(latest),
                    )

    def _activate_initial_native(self) -> PaperConfigInitialResult:
        repository = self._repository
        prepare_activation = _prepare_config_activation
        token: object | None = None
        with repository._publication:
            base = repository._root
            if not self._registered_in(base):
                raise PaperConfigurationUnavailable("native configuration has not registered")
            current = base.books[self._book]
            virtual = cast("_OwnedVirtual", current.virtual)
            state = _state(virtual)
            installed = _active(state)
            if installed is not None:
                status, old, reason = (
                    PaperConfigInitialStatus.ORIGINAL_DUPLICATE,
                    installed.activation,
                    None,
                )
            elif type(state) is _ConfigClosed:
                status, old, reason = (PaperConfigInitialStatus.CLOSED, None, None)
            elif self._attempt_token is not None:
                status, old, reason = (
                    PaperConfigInitialStatus.UNAVAILABLE,
                    None,
                    PaperConfigUnavailableReason.NOT_ACTIVATED,
                )
            elif (
                self._attempted
                or cast("_ConfigUnavailable", state).reason
                is not PaperConfigUnavailableReason.NOT_ACTIVATED
            ):
                status, old, reason = (
                    PaperConfigInitialStatus.UNAVAILABLE,
                    None,
                    cast("_ConfigUnavailable", state).reason,
                )
            else:
                token = object()
                self._attempted, self._attempt_token = (True, token)
                status, old, reason = (PaperConfigInitialStatus.UNAVAILABLE, None, None)
        if token is None:
            return self._historical_result(base, status, old, reason)
        try:
            prepared = prepare_activation(self)
            return self._publish_initial(prepared)
        except (TypeError, ValueError, RuntimeError, AttributeError):
            self._retire(token)
            root = repository._capture_root()
            latest_virtual = cast("_OwnedVirtual", root.books[self._book].virtual)
            latest_state = _state(latest_virtual)
            prior = _active(latest_state)
            if prior is not None:
                return self._historical_result(
                    root, PaperConfigInitialStatus.ORIGINAL_DUPLICATE, prior.activation, None
                )
            if type(latest_state) is _ConfigClosed:
                return self._historical_result(root, PaperConfigInitialStatus.CLOSED, None, None)
            return self._historical_result(
                root,
                PaperConfigInitialStatus.UNAVAILABLE,
                None,
                cast("_ConfigUnavailable", latest_state).reason,
            )
        finally:
            self._retire(token)

    def _publish_initial(self, prepared: _Prepared) -> PaperConfigInitialResult:
        repository = self._repository
        association = prepared.association
        load = association.registration
        with repository._publication:
            latest = repository._root
            latest_virtual = cast("_OwnedVirtual", latest.books[self._book].virtual)
            state = _state(latest_virtual)
            installed = _active(state)
            if installed is not None:
                status, historical = (
                    PaperConfigInitialStatus.ORIGINAL_DUPLICATE,
                    installed.activation,
                )
            elif type(state) is _ConfigClosed:
                status, historical = (PaperConfigInitialStatus.CLOSED, None)
            elif (
                not same_financial_root(latest, association.base)
                or latest.books[self._book] is not association.book
                or latest_virtual is not association.virtual
                or (state.registration is not load)
                or (self._binding is not association.binding)
                or (self._attempt_token is not prepared.token)
                or (self._prepared is not prepared)
            ):
                status, historical = (PaperConfigInitialStatus.STALE, None)
            elif not _binding_current(association.binding):
                status, historical = (PaperConfigInitialStatus.UNAVAILABLE, None)
            else:
                reading = SystemClock.read_bracket(cast("SystemClock", association.binding.clock))
                match = check_clock_plan(association.plan, reading=reading)
                if (
                    isinstance(match, ClockMismatch)
                    or match[0] < 0
                    or match[2] >= prepared.signing_cap_ns
                    or (
                        not _current_clock_signs(
                            latest, association, reading, prepared.signing_cap_ns
                        )
                    )
                ):
                    status, historical = (PaperConfigInitialStatus.UNAVAILABLE, None)
                else:
                    private_time = PaperConfigFinalTime(
                        monotonic_before_ns=reading.monotonic_before_ns,
                        host_utc_ns=reading.host_utc_ns,
                        monotonic_after_ns=reading.monotonic_after_ns,
                        activation_utc_ns=match[0],
                        uncertainty_before_ns=match[1],
                        uncertainty_after_ns=match[2],
                        corrected_ms=match[3],
                        upper_uncertainty_ms=match[4],
                        usable_membership_stable=match[5],
                    )
                    public_time = PaperConfigFinalTime(
                        monotonic_before_ns=reading.monotonic_before_ns,
                        host_utc_ns=reading.host_utc_ns,
                        monotonic_after_ns=reading.monotonic_after_ns,
                        activation_utc_ns=match[0],
                        uncertainty_before_ns=match[1],
                        uncertainty_after_ns=match[2],
                        corrected_ms=match[3],
                        upper_uncertainty_ms=match[4],
                        usable_membership_stable=match[5],
                    )
                    private = PaperConfigActivation(
                        payload=prepared.private_payload, final_time=private_time
                    )
                    public = PaperConfigActivation(
                        payload=prepared.public_payload, final_time=public_time
                    )
                    returned = PaperConfigInitialResult(
                        PaperConfigInitialStatus.INSTALLED, public, prepared.coordinate, None
                    )
                    active = _ConfigActive(load, private, association)
                    candidate = _install_state(
                        self._shells, latest, self._book, active, prepared.slots
                    )
                    repository._root = candidate
                    return returned
        return self._historical_result(
            latest,
            status,
            historical,
            PaperConfigUnavailableReason.ATTEMPT_FAILED
            if status is PaperConfigInitialStatus.UNAVAILABLE
            else None,
        )


def _prepare_config_activation(owner: PaperConfigurationOwner) -> _Prepared:
    binding, token, load = owner._binding, owner._attempt_token, owner._load
    if binding is None or not _binding_current(binding) or token is None or load is None:
        raise PaperConfigurationUnavailable("configuration has no open initial attempt")
    root = owner._repository._capture_root()
    if not owner._registered_in(root):
        raise PaperConfigurationUnavailable("configuration native registration changed")
    current = root.books[owner._book]
    virtual = cast("_OwnedVirtual", current.virtual)
    state = _state(virtual)
    if (
        not isinstance(state, _ConfigUnavailable)
        or state.reason is not PaperConfigUnavailableReason.NOT_ACTIVATED
    ):
        raise PaperConfigurationUnavailable("configuration initial source is no longer open")
    return owner._prepare(root, current, virtual, load, token)


_NATIVE_CONFIGURATION_INPUTS = 2


class _NativeConfigurationSource(Protocol):
    def check_capture(self) -> None: ...
    def check_generation(self, *, deadline_ns: int) -> None: ...
    def repository(self) -> NativePaperRiskRepository: ...
    def runtime(self) -> object: ...
    def publication_inputs(self) -> tuple[bytes, bytes]: ...
    def configuration_audit(self) -> tuple[int, str]: ...
    def check_historical_origin(
        self, sequence: int, row_hash: str, *, deadline_ns: int
    ) -> None: ...
    def historical_settings(self) -> object: ...


def _native_configuration_source(source: object) -> _NativeConfigurationSource:
    actual = cast("_NativeConfigurationSource", source)
    actual.check_capture()
    return actual


@dataclass(frozen=True, slots=True)
class _NativeConfigurationRecord:
    """Detached historical activation DATA; no Task, Source or Runtime reference."""

    raw: bytes
    publication_id: str
    activation: NativePaperConfigActivation


@dataclass(frozen=True, slots=True)
class _NativeConfigurationObservation:
    """Only immutable DATA in a weak Task association, never a Task back-reference.

    ``coordinate`` is the durable financial coordinate (risk digest, machine publication) the
    observation was read at: an ECONOMIC FULL keeps the Root's financial content but moves it,
    so a READ taken before a PAPER fill is never served as the current inventory after it.
    """

    root: _Root
    epoch: object
    record: _NativeConfigurationRecord
    deadline_ns: int
    source: NativePaperSourceV2 | None = None
    coordinate: tuple[str, str | None] | None = None


class NativePaperConfigurationOwner:
    """Native PAPER configured-model owner, distinct from the original Memory owner."""

    def __init__(self, repository: NativePaperRiskRepository, source: object) -> None:
        from trader.risk.native_paper import NativePaperRiskRepository

        if type(repository) is not NativePaperRiskRepository:
            raise PaperConfigurationUnavailable("native configuration requires its original root")
        source = _native_configuration_source(source)
        actual = source.repository()
        if actual is not repository:
            raise PaperConfigurationUnavailable("native configuration belongs to another root")
        inputs_raw = source.publication_inputs()
        if (
            type(inputs_raw) is not tuple
            or len(inputs_raw) != _NATIVE_CONFIGURATION_INPUTS
            or any(type(raw) is not bytes for raw in inputs_raw)
        ):
            raise PaperConfigurationUnavailable(
                "native configuration original compiler inputs lost"
            )
        self._repository, self._source = (repository, source)
        self._inputs = cast("tuple[bytes, bytes]", inputs_raw)
        self._epoch: object = object()
        self._closed = self._attempted = False
        self._record: _NativeConfigurationRecord | None = None
        self._historical: _NativeConfigurationRecord | None = None
        self._works: dict[NativePaperConfigurationWork, _ConfigurationWorkCapture] = {}
        self._observations: weakref.WeakKeyDictionary[
            asyncio.Task[object], _NativeConfigurationObservation
        ] = weakref.WeakKeyDictionary()

    def _current(self) -> None:
        repository = self._repository
        if (
            type(self) is not NativePaperConfigurationOwner
            or self._closed
            or repository._closed
            or (repository._paper_configurations.get(RiskBook.PAPER) is not self)
        ):
            raise PaperConfigurationUnavailable("native configuration is not this current source")
        if self._source.repository() is not repository:
            raise PaperConfigurationUnavailable("native configuration root was replaced")
        self._source.check_capture()

    def check_generation(self, *, deadline_ns: int) -> None:
        self._current()
        self._source.check_generation(deadline_ns=deadline_ns)
        self._current()

    def configuration_audit(self) -> tuple[int, str]:
        self._current()
        return self._source.configuration_audit()

    def check_historical_origin(self, sequence: int, row_hash: str, *, deadline_ns: int) -> None:
        self._current()
        self._source.check_historical_origin(sequence, row_hash, deadline_ns=deadline_ns)
        self._current()

    def capture(self) -> NativePaperConfigView:
        """Only an actual same-task read/activation observation supplies ACTIVE DATA."""
        try:
            self._current()
            task = asyncio.current_task()
            observed = None if task is None else self._observations.get(task)
            clock = self._repository._store._clock
            record = self._record
            if (
                observed is None
                or record is None
                or observed.record is not record
                or (observed.epoch is not self._epoch)
                or (self._repository._configuration is not self._epoch)
                or (not same_financial_root(self._repository._capture_root(), observed.root))
                or (type(clock) is not SystemClock)
                or (type(now := SystemClock.monotonic_ns(clock)) is not int)
                or (now >= observed.deadline_ns)
            ):
                raise PaperConfigurationUnavailable("native configuration has no current task read")  # noqa: TRY301 -- Preserve typed no-current-read refusal.
        except (PaperConfigurationUnavailable, RuntimeError):
            return NativePaperConfigView(
                book=RiskBook.PAPER,
                availability=PaperConfigAvailability.CLOSED
                if self._closed
                else PaperConfigAvailability.UNAVAILABLE,
                activation=None,
                publication_id=None,
            )
        return NativePaperConfigView(
            book=RiskBook.PAPER,
            availability=PaperConfigAvailability.ACTIVE,
            activation=record.activation,
            publication_id=record.publication_id,
        )

    def _match_record(self, record: _NativeConfigurationRecord) -> None:
        activation = native_paper_configuration_from_bytes(record.raw)
        actual = (
            canonical_bytes(paper_fee_selection_record(activation.selection)),
            canonical_bytes(native_paper_risk_selection_record(activation.risk_selection)),
        )
        if (
            actual != self._inputs
            or native_paper_configuration_bytes(record.activation) != record.raw
        ):
            raise PaperConfigurationUnavailable(
                "native activation differs from its original loader"
            )

    def _account_physical(
        self, work: NativePaperConfigurationWork, receipt: NativePaperConfigurationCommit
    ) -> None:
        """Record a real FULL independently of caller horizon/closed permission."""
        if (
            type(work) is not NativePaperConfigurationWork
            or type(receipt) is not NativePaperConfigurationCommit
            or work._configuration is not self
            or (receipt.work is not work)
            or (receipt.capture is not self._works.get(work))
        ):
            raise PaperConfigurationUnavailable("native configuration accounting source changed")
        work._backend.verify_physical(work, receipt)
        self._historical = receipt.record
        work._accounted = True

    async def activate_initial_async(self) -> NativePaperConfigView:
        from trader.risk.native_paper import NativePaperPublisher

        self._current()
        if self._attempted:
            return self.capture()
        self._attempted = True
        repository = self._repository
        publisher = repository._publisher
        actual_runtime = self._source.runtime()
        if (
            type(publisher) is not NativePaperPublisher
            or publisher._configuration is None
            or publisher._source is not actual_runtime
            or repository._works
            or self._works
        ):
            raise PaperConfigurationUnavailable(
                "native configuration retained publisher unavailable"
            )
        publisher.check(repository)
        work = NativePaperConfigurationWork(self)
        self._works[work] = work._capture
        try:
            result = await publisher._configuration(work)

            work._backend._returned(work, result)
            work.check(caller=True)
            publisher.check(repository)
            work._backend._current(work)
            if result.work is not work or result.capture is not work._capture:
                raise PaperConfigurationUnavailable("native configuration result identity changed")  # noqa: TRY301 -- Fail closed through physical cleanup.
            record = result.record
            self._match_record(record)
            self._record = self._historical = record
            self._epoch = record
            repository._configuration = record
            deadline = work._capture.deadline_ns
            if deadline is None:
                raise PaperConfigurationUnavailable("native configuration horizon missing")  # noqa: TRY301 -- Fail closed through physical cleanup.
            self._observations[work._task] = _NativeConfigurationObservation(
                work._before,
                record,
                record,
                deadline,
                coordinate=repository._financial_coordinate(),
            )
            work._consumed = True
            work._backend._retire(work, result.commit)
            del self._works[work]
        except BaseException:
            self.close()
            repository.close()
            raise
        else:
            return self.capture()

    def retire_completed(self) -> None:
        """Called only after the original Runtime worker's actual physical reap."""
        for work in tuple(self._works):
            receipt = work._physical_commit
            if receipt is not None:
                if not work._accounted:
                    self._account_physical(work, receipt)
                work._backend._retire(work, receipt)
                del self._works[work]
            elif work._physical_result is not None:
                work._backend._returned(work, work._physical_result)
                work._backend._retire(work, None)
                del self._works[work]

    def observe_native_read(self, work: object, result: NativePaperSourceV2) -> None:
        from trader.risk.memory_store import _Root
        from trader.risk.native_paper import NativePaperWork, NativePaperWorkKind

        if type(work) is not NativePaperWork or work._owner is not self._repository:
            raise PaperConfigurationUnavailable(
                "native configuration needs its original source read"
            )

        work._backend._returned(work, result)
        work._backend._current(work)
        task = asyncio.current_task()
        record, deadline = (self._record, work._deadline_ns)
        if record is None:
            return
        proof = work._backend.configuration_observation(work)
        if proof is None:
            return
        self._current()
        if (
            type(proof) is not _NativeConfigurationObservation
            or work._kind is not NativePaperWorkKind.READ
            or task is not work._task
            or (deadline is None)
            or (type(current := self._repository._capture_root()) is not _Root)
            or (type(work._before) is not _Root)
            or (not same_financial_root(current, work._before))
            or (self._repository._configuration is not self._epoch)
            or (proof.root is not work._before)
            or (proof.record is not record)
            or (proof.epoch is not self._epoch)
            or (proof.deadline_ns != deadline)
            or (proof.source is not result)
            or (proof.coordinate is None)
        ):
            raise PaperConfigurationUnavailable("native configuration read task/root was replaced")
        self._observations[task] = proof

    def begin_native_read(self) -> None:
        task = asyncio.current_task()
        if task is not None:
            self._observations.pop(task, None)

    def observed_coordinate(self, work: NativePaperWork) -> tuple[str, str | None] | None:
        """The durable financial coordinate of this Work Task's configuration READ, or None."""
        observed = self._observations.get(work._task)
        return None if observed is None else observed.coordinate

    def check_executable(self, work: NativePaperWork) -> None:
        """Match the actual issued decision to its original same-task configuration read."""
        from trader.risk.native_paper import NativePaperWorkKind

        self._current()

        observed = self._observations.get(work._task)
        record = self._record
        clock = self._repository._store._clock
        if (
            type(clock) is not SystemClock
            or observed is None
            or record is None
            or (observed.record is not record)
            or (not same_financial_root(observed.root, work._before))
            or (observed.epoch is not self._epoch)
            or (SystemClock.monotonic_ns(clock) >= observed.deadline_ns)
            or (work._kind is NativePaperWorkKind.ENTRY and observed.coordinate != work._coordinate)
        ):
            raise PaperConfigurationUnavailable("native executable configuration read unavailable")
        unit = work.unit()
        self._match_record(record)
        context = _executable_context(work, unit)
        if type(context) is not DecisionContextV3:
            raise PaperConfigurationUnavailable(
                "native executable requires its original v3 context"
            )
        policy = context.evaluation_policy()
        selected = record.activation.risk_selection
        controls = selected.controls
        gate = policy.gate_policy
        if gate is None or policy.book_terms is None:
            raise PaperConfigurationUnavailable("native executable configured controls unavailable")
        pairs = (
            (context.payload.decision.limits, selected.configured_limits),
            (policy.method, selected.method),
            (policy.intent_ttl_ns, controls.intent_ttl_ns),
            (policy.verdict_max_age_ns, controls.execution_verdict_max_age_ns),
            (policy.max_guard_age_ns, controls.facts_max_age_ns),
            (policy.authority_margin_ns, controls.authority_margin_ns),
            (policy.fence_margin, controls.fence_margin),
            (policy.book_terms.max_account_age_ns, controls.account_max_age_ns),
            (gate.instrument_max_age_ns, controls.instrument_max_age_ns),
            (gate.depth_snapshot_max_age_ns, controls.depth_snapshot_max_age_ns),
            (policy.funding_intervals, selected.method.funding_intervals),
        )
        if any((not _same_context_risk_value(actual, expected) for actual, expected in pairs)):
            raise PaperConfigurationUnavailable("native executable changes original configuration")
        if context.payload.paper_fee_model != paper_fee_model_record(
            record.activation.selection, record.activation.final_time.activation_utc_ns
        ):
            raise PaperConfigurationUnavailable("native executable changes original fee activation")

    def fee_rates(self, key: InstrumentKey) -> FeeRates | None:
        view = self.capture()
        activation = view.activation
        if type(key) is not InstrumentKey or type(activation) is not NativePaperConfigActivation:
            return None
        require_binance_segment(key.segment)
        return FeeRates(
            symbol=key.symbol,
            venue=key.segment,
            maker_rate=activation.selection.maker_rate,
            taker_rate=activation.selection.taker_rate,
            as_of_utc_ns=activation.final_time.activation_utc_ns,
        )

    def read_configured(self, root: _Root) -> tuple[RiskMethod, object]:
        view = self.capture()
        if view.activation is None or not same_financial_root(
            self._repository._capture_root(), root
        ):
            raise PaperConfigurationUnavailable("native configured Stage A has no same-task source")
        settings = self._source.historical_settings()
        return (view.activation.risk_selection.method, settings)

    def read_account_keys(self, root: _Root) -> tuple[InstrumentKey, ...]:
        """Economic inventory from this Task's actual current physical READ."""
        view = self.capture()
        task = asyncio.current_task()
        observed = None if task is None else self._observations.get(task)
        if (
            view.activation is None
            or observed is None
            or (not same_financial_root(observed.root, root))
            or (not same_financial_root(self._repository._capture_root(), root))
            or (observed.coordinate != self._repository._financial_coordinate())
            or (type(observed.source) is not NativePaperSourceV2)
        ):
            raise PaperConfigurationUnavailable("native account has no same-task source read")
        projection = _NATIVE_PAPER_ACCOUNT_PROJECTION(observed.source)
        return tuple(
            sorted(
                {row.key for account in projection.accounts for row in account.positions}
                | {row.key for account in projection.accounts for row in account.working_entries}
            )
        )

    def close(self) -> None:
        self._closed = True
        self._observations.clear()
        if self._repository._configuration is self._epoch:
            self._epoch = object()
            self._repository._configuration = self._epoch


def _NATIVE_PAPER_ACCOUNT_KEYS(  # noqa: N802 -- Existing plain consumer export.
    owner: NativePaperConfigurationOwner, root: _Root
) -> tuple[InstrumentKey, ...]:
    return owner.read_account_keys(root)


@dataclass(frozen=True, slots=True)
class _ConfigurationWorkCapture:
    configuration: NativePaperConfigurationOwner
    root: _Root
    task: asyncio.Task[object]
    backend: object
    epoch: object
    clock: SystemClock
    controller: object
    inputs: tuple[bytes, bytes]
    snapshot: ClockOffsetSnapshot
    reading: ClockBracketRead
    plan: CompiledClockPlan
    selected_index: int
    publisher: object
    deadline_ns: int | None


class NativePaperConfigurationWork:
    """A separate actual configuration operation, never a fabricated risk STEP."""

    def __init__(self, configuration: NativePaperConfigurationOwner) -> None:
        configuration._current()
        task = asyncio.current_task()
        repository = configuration._repository
        clock = repository._store._clock
        if (
            type(configuration) is not NativePaperConfigurationOwner
            or task is None
            or type(clock) is not SystemClock
        ):
            raise PaperConfigurationUnavailable("native configuration original operation required")
        root = repository._capture_root()
        if root.clock.source is not VenueId.BINANCE:
            raise PaperConfigurationUnavailable(
                "native configuration original clock source missing"
            )
        snapshot = _copy_clock_snapshot(root.clock.snapshot)
        reading = SystemClock.read_bracket(clock)
        projected = ClockOffsetSnapshot.project_bracket(
            snapshot,
            host_utc_ns=reading.host_utc_ns,
            monotonic_before_ns=reading.monotonic_before_ns,
            monotonic_after_ns=reading.monotonic_after_ns,
        )
        index = projected.selected_sample_index
        if (
            index is None
            or not projected.selection_stable
            or not projected.state_reasons_stable
            or not projected.before.estimate.usable_for_signing
            or not projected.after.estimate.usable_for_signing
        ):
            raise PaperConfigurationUnavailable(
                "native configuration original clock is unavailable"
            )
        self._owner, self._configuration = repository, configuration
        self._task, self._before, self._clock = task, root, clock
        self._backend = repository._store
        self._consumed = self._accounted = False
        self._physical_result: NativePaperConfigurationResult | None = None
        self._physical_commit: NativePaperConfigurationCommit | None = None
        self._capture = _ConfigurationWorkCapture(
            configuration=configuration,
            root=root,
            task=task,
            backend=self._backend,
            epoch=repository._configuration,
            clock=clock,
            controller=repository._clock_controller,
            inputs=configuration._inputs,
            snapshot=snapshot,
            reading=reading,
            plan=compile_clock_plan(
                snapshot, reference=reading, dependency=ClockDependency.SELECTED_BRANCH
            ),
            selected_index=index,
            publisher=repository._original_publisher,
            deadline_ns=None,
        )

    def _issued(self) -> None:
        if self._configuration._works.get(self) is not self._capture:
            raise PaperConfigurationUnavailable("native configuration operation is not active")

    def arm(self, publisher: object, deadline_ns: int) -> None:
        self._issued()
        if (
            self._capture.deadline_ns is not None
            or publisher is not self._capture.publisher
            or type(deadline_ns) is not int
            or deadline_ns <= SystemClock.monotonic_ns(self._clock)
        ):
            raise PaperConfigurationUnavailable("native configuration horizon changed")
        captured = replace(self._capture, deadline_ns=deadline_ns)
        self._capture = captured
        self._configuration._works[self] = captured

    def check(self, *, caller: bool) -> None:
        self._issued()
        captured = self._capture
        self._configuration._current()
        if (
            self._consumed
            or not same_financial_root(self._owner._capture_root(), captured.root)
            or self._owner._configuration is not captured.epoch
            or self._owner._clock_controller is not captured.controller
            or self._owner._store is not captured.backend
            or self._owner._original_publisher is not captured.publisher
            or (caller and asyncio.current_task() is not captured.task)
            or (
                captured.deadline_ns is not None
                and SystemClock.monotonic_ns(captured.clock) >= captured.deadline_ns
            )
        ):
            raise PaperConfigurationUnavailable(
                "native configuration operation is no longer current"
            )

    def activation(self, origins: NativePaperConfigOrigins) -> NativePaperConfigActivation:
        """Original final bracket/plan math at the actual publisher's effect point."""
        self.check(caller=False)
        captured = self._capture
        if SystemClock.read_bracket is not SystemClock.read_bracket:
            raise PaperConfigurationUnavailable("native configuration bracket primitive changed")
        reading = SystemClock.read_bracket(captured.clock)
        match = check_clock_plan(captured.plan, reading=reading)
        if (
            isinstance(match, ClockMismatch)
            or match[0] < 0
            or match[2] >= captured.snapshot.policy.max_uncertainty_ms * NS_PER_MS
        ):
            raise PaperConfigurationUnavailable("native configuration final clock is unavailable")
        fee_record = loads_strict(captured.inputs[0])
        if type(fee_record) is not dict:
            raise PaperConfigurationUnavailable("native configuration original fee bytes missing")
        return NativePaperConfigActivation(
            format="trader.native-paper-configuration.v1",
            book=RiskBook.PAPER,
            origins=origins,
            selection=paper_fee_selection_from_record(fee_record),
            risk_selection=native_paper_risk_selection_from_record(
                loads_strict(captured.inputs[1])
            ),
            clock_source=VenueId.BINANCE,
            clock_snapshot=captured.snapshot,
            preparation_read=captured.reading,
            selected_sample_index=captured.selected_index,
            selected_offset_ns=captured.snapshot.samples[captured.selected_index].offset_ns,
            final_time=PaperConfigFinalTime(
                monotonic_before_ns=reading.monotonic_before_ns,
                host_utc_ns=reading.host_utc_ns,
                monotonic_after_ns=reading.monotonic_after_ns,
                activation_utc_ns=match[0],
                uncertainty_before_ns=match[1],
                uncertainty_after_ns=match[2],
                corrected_ms=match[3],
                upper_uncertainty_ms=match[4],
                usable_membership_stable=match[5],
            ),
        )


@dataclass(frozen=True, slots=True, init=False)
class NativePaperConfigurationCommit:
    """Post-FULL DATA; only the original Store registry authenticates this receipt."""

    work: NativePaperConfigurationWork
    capture: _ConfigurationWorkCapture
    record: _NativeConfigurationRecord
    writer: object
    digest: str

    def __init__(
        self,
        work: NativePaperConfigurationWork,
        record: _NativeConfigurationRecord,
        writer: object,
    ) -> None:

        if type(record) is not _NativeConfigurationRecord:
            raise PaperConfigurationUnavailable("native configuration physical receipt required")
        if native_paper_configuration_bytes(record.activation) != record.raw:
            raise PaperConfigurationUnavailable("native configuration receipt DATA changed")
        for name, value in (
            ("work", work),
            ("capture", work._capture),
            ("record", record),
            ("writer", writer),
            ("digest", sha256(record.raw).hexdigest()),
        ):
            object.__setattr__(self, name, value)


@dataclass(frozen=True, slots=True, init=False)
class NativePaperConfigurationResult:
    """An actual returned configuration operation; model shape is never return proof."""

    work: NativePaperConfigurationWork
    capture: _ConfigurationWorkCapture
    record: _NativeConfigurationRecord
    commit: NativePaperConfigurationCommit | None

    def __init__(
        self,
        work: NativePaperConfigurationWork,
        record: _NativeConfigurationRecord,
        commit: NativePaperConfigurationCommit | None,
    ) -> None:

        if type(record) is not _NativeConfigurationRecord:
            raise PaperConfigurationUnavailable("native configuration actual return required")
        for name, value in (
            ("work", work),
            ("capture", work._capture),
            ("record", record),
            ("commit", commit),
        ):
            object.__setattr__(self, name, value)


def _issue_native_configuration_commit(
    work: NativePaperConfigurationWork,
    record: _NativeConfigurationRecord,
    writer: object,
) -> NativePaperConfigurationCommit:
    """Actual publisher calls only AFTER the original FULL context returns.

    The original Store registry remains mandatory even for an exact constructed
    receipt: this helper/its private seal cannot authenticate a transaction.
    """
    return NativePaperConfigurationCommit(work, record, writer)


def _issue_native_configuration_result(
    work: NativePaperConfigurationWork,
    record: _NativeConfigurationRecord,
    commit: NativePaperConfigurationCommit | None,
) -> NativePaperConfigurationResult:
    return NativePaperConfigurationResult(work, record, commit)


_OWNER_DISPATCH_NATIVE = None
_NATIVE_PAPER_ACCOUNT_KEYS_DEFINITION = (_NATIVE_PAPER_ACCOUNT_KEYS, None, None)
