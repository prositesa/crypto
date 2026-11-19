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
import sys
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
    MethodType,
    ModuleType,
)
from typing import TYPE_CHECKING, cast

from pydantic import BaseModel

from trader.risk.clock_source import _copy_clock_snapshot
from trader_domain import clock_plan as _clock_plan_module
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
    _BASE_MODEL_DICT_DESCRIPTOR,
    _BASE_MODEL_EXTRA_DESCRIPTOR,
    _BASE_MODEL_FIELDS_SET_DESCRIPTOR,
    _BASE_MODEL_PRIVATE_DESCRIPTOR,
    _FAMILY_MODEL_FIELDS,
    _LIMIT_MODEL_FIELDS,
    _METHOD_MODEL_FIELDS,
    PAPER_RISK_KEYS,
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
    PaperConfigKeyOrigin,
    PaperConfigReloadStatus,
    PaperConfigRowOrigin,
    PaperConfigUnavailableReason,
    PaperConfigView,
    PaperFeeSelection,
    PaperRiskControls,
    PaperRiskKeyOrigin,
    PaperRiskRowOrigin,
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
from trader_domain.paper_financial import _NATIVE_PAPER_PROJECTION_DEFINITION
from trader_domain.risk_book import BookTerms
from trader_domain.risk_evaluate import EvaluationPolicy, GatePolicy
from trader_domain.risk_inputs import FeeRates, NativePaperSourceV2
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import LIMIT_FAMILIES, FamilyLimits, RiskLimitSet, RiskMethod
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
    from typing import Concatenate

    from trader.risk.memory_store import MemoryRiskRepository, _Book, _OwnedClock, _Root
    from trader.risk.native_paper import NativePaperRiskRepository, NativePaperWork
    from trader.risk.paper_guard import _GuardState
    from trader.risk.virtual_account import VirtualGenesisReceipt, _OwnedVirtual
    from trader_domain.clock import Clock

_NATIVE_ABSENT = object()
_READ_BRACKET = SystemClock.read_bracket
_COMPILE_PLAN = compile_clock_plan
_CHECK_PLAN = check_clock_plan
_PROJECT_BRACKET = ClockOffsetSnapshot.project_bracket
_BOOKS = (RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER, RiskBook.LIVE)


@dataclass(frozen=True, slots=True, kw_only=True)
class _NativeCompositionSeal:
    producer_type: type[object]
    validate: FunctionType
    dict_descriptor: GetSetDescriptorType


def _native_function(value: object) -> FunctionType:
    if type(value) is not FunctionType:
        raise TypeError("native composition requires an original Python function")
    return value


def _native_composition_descriptor(
    producer_type: type[object], validate: FunctionType
) -> GetSetDescriptorType:
    """Check native composition metadata without changing module state."""
    module_name = "trader.admin.ctl.virtual_account"
    module = sys.modules.get(module_name)
    validate = _native_function(validate)
    if (
        type(producer_type) is not type
        or type(module) is not ModuleType
        or producer_type.__module__ != module_name
        or validate.__module__ != module_name
        or validate.__globals__ is not vars(module)
        or vars(module).get("_NativePaperConfiguration") is not producer_type
        or vars(producer_type).get("validate") is not validate
    ):
        raise TypeError("only the actual loaded native composition can seal its producer")
    descriptor = vars(producer_type).get("__dict__")
    if type(descriptor) is not GetSetDescriptorType:
        raise TypeError("native producer must retain its original builtin dictionary descriptor")
    return descriptor


def _make_native_composition(
    producer_type: type[object], validate: FunctionType
) -> _NativeCompositionSeal:
    """Return immutable metadata for the canonical native module declaration."""
    descriptor = _native_composition_descriptor(producer_type, validate)
    return _NativeCompositionSeal(
        producer_type=producer_type, validate=validate, dict_descriptor=descriptor
    )


def _checked_composition(load: _NativePaperConfigLoad) -> _NativeCompositionSeal:
    seal = load.composition
    _record(seal, _NativeCompositionSeal)
    descriptor = _native_composition_descriptor(seal.producer_type, seal.validate)
    module = sys.modules.get("trader.admin.ctl.virtual_account")
    if type(module) is not ModuleType:
        raise TypeError("native configuration requires its canonical immutable composition")
    canonical: object = vars(module).get("_NATIVE_COMPOSITION")
    if canonical is not seal or seal.dict_descriptor is not descriptor:
        raise TypeError("native configuration requires its canonical immutable composition")
    return seal


def _native_record_current(load: _NativePaperConfigLoad) -> bool:
    seal = load.composition
    if type(load.producer) is not seal.producer_type:
        return False
    storage: object = seal.dict_descriptor.__get__(load.producer, seal.producer_type)
    return type(storage) is dict and storage.get("_binding", _NATIVE_ABSENT) is load


def _native_validate(binding: _NativeBinding) -> None:
    if not _binding_current(binding):
        raise TypeError("native configuration requires its sealed original producer validator")
    _checked_composition(binding.load)
    cast("Callable[[object, _NativePaperConfigLoad], None]", binding.validator)(
        binding.producer, binding.load
    )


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
    composition: _NativeCompositionSeal
    producer: object
    invocation: object
    terminal: object
    loader_result: object
    genesis: object
    selection: PaperFeeSelection
    risk_selection: PaperRiskSelection
    clock: Clock
    validate: Callable[[], None]
    identity_links: tuple[_NativeIdentityLink, ...]
    identity_storages: tuple[_NativeStorage, ...]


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
    composition: _NativeCompositionSeal
    producer: object
    invocation: object
    terminal: object
    loader_result: object
    genesis: object
    selection: PaperFeeSelection
    risk_selection: PaperRiskSelection
    clock: Clock
    validate: Callable[[], None]
    identity_links: tuple[_NativeIdentityLink, ...]
    identity_storages: tuple[_NativeStorage, ...]
    producer_type: type[object]
    validator: FunctionType
    dict_descriptor: GetSetDescriptorType
    links: tuple[
        tuple[_NativeIdentityLink, dict[str, object] | MappingProxyType[str, object], str, object],
        ...,
    ]
    storages: tuple[
        tuple[_NativeStorage, object, type[object], GetSetDescriptorType, dict[str, object]], ...
    ]
    risk_slots: tuple[_RiskSlotSnapshot, ...]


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
    dispatch: _OwnerDispatch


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


def _capture_core_guards(shells: _Shells, *, positive: bool) -> _CoreGuards:
    """Fixed owned classes/helpers only; no user class or hierarchy discovery."""
    kinds: tuple[type[object], ...] = (
        shells.root,
        shells.book,
        shells.virtual_class,
        PaperConfigCoordinate,
        PaperConfigClosure,
        _ConfigUnavailable,
        _ConfigActive,
        _ConfigClosed,
        _Shells,
        _OwnerDispatch,
        PaperConfigurationOwner,
        RiskBook,
    )
    if positive:
        kinds += (
            PaperConfigFinalTime,
            PaperConfigActivation,
            PaperConfigActivationPayload,
            PaperConfigView,
            PaperConfigInitialResult,
            _Prepared,
            _PreparedAssociation,
            _NativeIdentityLink,
            _NativeStorage,
            _NativePaperConfigLoad,
            _NativeCompositionSeal,
            _NativeBinding,
            _RiskSlotSnapshot,
            PaperRiskSelection,
            PaperRiskControls,
            PaperRiskKeyOrigin,
            PaperRiskRowOrigin,
            PaperFeeSelection,
            PaperConfigKeyOrigin,
            PaperConfigRowOrigin,
            FeeRates,
            EvaluationPolicy,
            GatePolicy,
            BookTerms,
            InstrumentKey,
            ClockBracketRead,
            CompiledClockPlan,
            cast("type[object]", vars(_clock_plan_module)["_ClockPlanOperands"]),
            cast("type[object]", vars(_clock_plan_module)["_ClockSampleScalars"]),
        )
    guards: list[tuple[dict[str, object] | MappingProxyType[str, object], str, object]] = []
    for kind in kinds:
        namespace = vars(kind)
        slots = namespace.get("__slots__", ())
        if type(slots) is not tuple or any(type(name) is not str for name in slots):
            raise TypeError("owned constructor slots must remain native and fixed")
        names = (
            "__init__",
            "__new__",
            "__post_init__",
            "__getattribute__",
            "__getattr__",
            "__setattr__",
            "__delattr__",
            "__hash__",
            "__eq__",
            "__slots__",
            *slots,
        )
        if kind is PaperConfigurationOwner:
            names += (
                "_repository",
                "_book",
                "_shells",
                "_dispatch",
                "_load",
                "_binding",
                "_selection",
                "_binding_started",
                "_attempted",
                "_attempt_token",
                "_prepared",
                "_core_guards",
                "_control_guards",
                "_core_check",
            )
            if positive:
                names += (
                    "_registered_in",
                    "_register_native",
                    "_activate_initial_native",
                    "_prepare",
                    "_publish_initial",
                    "_historical_result",
                    "_retire",
                    "capture",
                    "close",
                    "fee_rates",
                    "risk_selection",
                    "_read_risk_selection",
                    "_check_fee_model",
                    "_fee_current",
                    "_check_risk_model",
                    "_risk_current",
                )
        guards.extend((namespace, name, namespace.get(name, _NATIVE_ABSENT)) for name in names)
    module_namespace = globals()
    helper_names: tuple[str, ...] = (
        "_NATIVE_ABSENT",
        "cast",
        "MappingProxyType",
        "_BOOKS",
        "_core_current",
        "_state",
        "_slots",
        "_coordinate",
        "_replace_books",
        "_install_state",
        "_active",
        "PaperConfigCoordinate",
        "PaperConfigClosure",
        "_ConfigUnavailable",
        "_ConfigActive",
        "_ConfigClosed",
        "_OwnerDispatch",
    )
    if positive:
        helper_names += (
            "PaperConfigurationOwner",
            "_OWNER_DISPATCH_NATIVE",
            "_NativeCompositionSeal",
            "_native_composition_descriptor",
            "_checked_composition",
            "_native_record_current",
            "_binding_current",
            "_retained_model_links_current",
            "PaperConfigActivationPayload",
            "_risk_read_slots",
            "_risk_read_model_guards",
            "_risk_read_models_current",
            "_RISK_READ_ROW_FIELDS",
            "_RISK_READ_MODEL_FIELDS",
            "BaseModel",
            "RiskLimitSet",
            "RiskMethod",
            "FamilyLimits",
            "LIMIT_FAMILIES",
            "_BASE_MODEL_DICT_DESCRIPTOR",
            "_BASE_MODEL_EXTRA_DESCRIPTOR",
            "_BASE_MODEL_FIELDS_SET_DESCRIPTOR",
            "_BASE_MODEL_PRIVATE_DESCRIPTOR",
            "_FAMILY_MODEL_FIELDS",
            "_LIMIT_MODEL_FIELDS",
            "_METHOD_MODEL_FIELDS",
            "_risk_read_model_storage",
            "_same_context_risk_value",
            "_same_risk_native",
            "_NativeBinding",
            "_RiskSlotSnapshot",
            "PaperRiskSelection",
            "PaperRiskControls",
            "PaperRiskKeyOrigin",
            "PaperRiskRowOrigin",
            "PAPER_RISK_KEYS",
            "MemberDescriptorType",
            "_RISK_SELECTION_FIELDS",
            "_FEE_SELECTION_FIELDS",
            "_capture_fee_slots",
            "PaperFeeSelection",
            "PaperConfigKeyOrigin",
            "PaperConfigRowOrigin",
            "copy_paper_fee_selection",
            "paper_fee_model_record",
            "FeeRates",
            "EvaluationPolicy",
            "GatePolicy",
            "BookTerms",
            "InstrumentKey",
            "require_binance_segment",
            "_RISK_CONTROL_FIELDS",
            "_RISK_ORIGIN_FIELDS",
            "_risk_slot_rows",
            "_capture_risk_slots",
            "_risk_slots_current",
            "copy_paper_risk_selection",
            "same_paper_risk_selection",
            "_native_validate",
            "_check_owner_dispatch",
            "_READ_BRACKET",
            "_CHECK_PLAN",
            "_COMPILE_PLAN",
            "_PROJECT_BRACKET",
            "_prepare_config_activation",
            "_copy_payload",
            "_make_payload_copier",
            "_make_activation_copier",
            "_copy_retained_paper_risk_selection",
            "_copy_activation_payload",
            "_copy_activation",
            "_copy_view",
            "PaperConfigFinalTime",
            "PaperConfigActivation",
            "PaperConfigView",
            "PaperConfigInitialResult",
            "ClockMismatch",
        )
    guards.extend((module_namespace, name, module_namespace[name]) for name in helper_names)
    for kind in (shells.root, shells.book, shells.virtual_class):
        owner_namespace = vars(sys.modules[kind.__module__])
        guards.append((owner_namespace, kind.__name__, kind))
    return tuple(guards)


def _core_current(guards: _CoreGuards) -> bool:
    """Native tuple/dictionary reads only, before touching guarded record fields."""
    return all(storage.get(name, _NATIVE_ABSENT) is expected for storage, name, expected in guards)


def _check_owner_dispatch(
    owner: PaperConfigurationOwner,
    dispatch: _OwnerDispatch,
    binding: _NativeBinding | None,
    core_check: Callable[[_CoreGuards], bool],
    guards: _CoreGuards,
) -> None:
    """Reject changed positive dispatch before touching a collaborator method."""
    if (
        not core_check(guards)
        or owner._dispatch is not dispatch  # noqa: SLF001 - native immutable call references
        or binding is None
        or owner._binding is not binding  # noqa: SLF001 - independently retained cutset
        or not _binding_current(binding)
    ):
        raise PaperConfigurationUnavailable("native configuration dispatch changed")


def _record[T](original: T, kind: type[T]) -> dict[str, object]:
    if type(original) is not kind or not is_dataclass(original) or isinstance(original, type):
        raise TypeError("paper configuration evidence requires exact native records")
    names = tuple(field.name for field in fields(original))
    if vars(kind).get("__slots__") != names:
        raise TypeError("paper configuration evidence requires exact native slots")
    try:
        return {name: object.__getattribute__(original, name) for name in names}
    except AttributeError as exc:
        raise ValueError("paper configuration evidence fields are incomplete") from exc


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


def _risk_slot_rows(
    owner: object, kind: type[object], names: tuple[str, ...]
) -> tuple[_RiskSlotSnapshot, ...]:
    """Capture a fixed native DTO's original C slots entirely off-lock."""
    if type(owner) is not kind:
        raise TypeError("native risk projection requires its exact neutral DTO types")
    namespace = vars(kind)
    rows: list[_RiskSlotSnapshot] = []
    for name in names:
        descriptor = namespace.get(name)
        if (
            type(descriptor) is not MemberDescriptorType
            or descriptor.__objclass__ is not kind
            or descriptor.__name__ != name
        ):
            raise TypeError("native risk projection requires original builtin slots")
        rows.append(
            _RiskSlotSnapshot(owner, kind, name, descriptor, descriptor.__get__(owner, kind))
        )
    return tuple(rows)


def _capture_fee_slots(selection: PaperFeeSelection) -> tuple[_RiskSlotSnapshot, ...]:
    """Fixed fee scalars/origins only; histories are held by tuple identity.

    Full row validation/copying stays off-lock. No history-length-dependent
    traversal is added to a final publication check.
    """
    selected = _risk_slot_rows(selection, PaperFeeSelection, _FEE_SELECTION_FIELDS)
    rows = list(selected)
    for origin in (selected[4].expected, selected[5].expected):
        rows.extend(_risk_slot_rows(origin, PaperConfigKeyOrigin, _RISK_ORIGIN_FIELDS))
    return tuple(rows)


def _capture_risk_slots(
    selection: PaperRiskSelection, fees: PaperFeeSelection | None = None
) -> tuple[_RiskSlotSnapshot, ...]:
    """Retain fixed selection/control/origin slots, never a donated guard table."""
    selected = _risk_slot_rows(selection, PaperRiskSelection, _RISK_SELECTION_FIELDS)
    controls = selected[4].expected
    origins = selected[5].expected
    if type(origins) is not tuple or len(origins) != len(PAPER_RISK_KEYS):
        raise TypeError("native risk projection requires the complete fixed origin tuple")
    rows = [*selected, *_risk_slot_rows(controls, PaperRiskControls, _RISK_CONTROL_FIELDS)]
    for key, origin in zip(PAPER_RISK_KEYS, origins, strict=True):
        original = _risk_slot_rows(origin, PaperRiskKeyOrigin, _RISK_ORIGIN_FIELDS)
        if type(original[0].expected) is not str or original[0].expected != key:
            raise ValueError("native risk projection origins must retain fixed key order")
        rows.extend(original)
    if fees is not None:
        rows.extend(_capture_fee_slots(fees))
    return tuple(rows)


def _risk_slots_current(rows: tuple[_RiskSlotSnapshot, ...]) -> bool:
    """Only held native field identities; no deep copier or model dispatch."""
    for row in rows:
        if (
            type(row.owner) is not row.kind
            or vars(row.kind).get(row.name) is not row.descriptor
            or row.descriptor.__get__(row.owner, row.kind) is not row.expected
        ):
            return False
    return True


def _risk_read_slots(selection: PaperRiskSelection) -> tuple[_RiskSlotSnapshot, ...]:
    """Getter-only history checks; never added to the final publication cutset."""
    rows = list(_capture_risk_slots(selection))
    for origin in selection.origins:
        if type(origin.history) is not tuple:
            raise TypeError("retained risk history requires its original native tuple")
        for row in origin.history:
            rows.extend(_risk_slot_rows(row, PaperRiskRowOrigin, _RISK_READ_ROW_FIELDS))
    return tuple(rows)


def _risk_read_model_storage(
    original: object,
    kind: type[BaseModel],
    names: tuple[str, ...],
) -> dict[str, object]:
    """Reject foreign keys before hashing/equality or native binding lookups."""
    descriptor = _BASE_MODEL_DICT_DESCRIPTOR
    if (
        not any(kind is expected for expected, _names in _RISK_READ_MODEL_FIELDS)
        or type(original) is not kind
        or type(descriptor) is not GetSetDescriptorType
    ):
        raise TypeError("retained risk model requires its original native storage")
    raw: object = descriptor.__get__(original, kind)
    if (
        type(raw) is not dict
        or any(type(name) is not str for name in raw)
        or set(raw) != set(names)
    ):
        raise TypeError("retained risk model requires exact native field names")
    return cast("dict[str, object]", raw)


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
            mine = _risk_read_model_storage(left, kind, names)
            theirs = _risk_read_model_storage(right, kind, names)
            return all(_same_context_risk_value(mine[name], theirs[name]) for name in names)
    if type(left) is tuple and type(right) is tuple:
        return len(left) == len(right) and all(
            _same_context_risk_value(a, b) for a, b in zip(left, right, strict=True)
        )
    return _same_risk_native(left, right)


def _risk_read_model_guards(
    selection: PaperRiskSelection,
) -> tuple[tuple[_NativeStorage, ...], tuple[_NativeIdentityLink, ...]]:
    """Capture the active copy's fixed native model dictionaries off-lock."""
    selected = _risk_slot_rows(selection, PaperRiskSelection, _RISK_SELECTION_FIELDS)
    limits = selected[2].expected
    raw = _risk_read_model_storage(limits, RiskLimitSet, _LIMIT_MODEL_FIELDS)
    families = raw["families"]
    if type(families) is not tuple or len(families) != len(LIMIT_FAMILIES):
        raise TypeError("retained risk source requires every original family model")
    models = (limits, selected[3].expected, *families)
    shapes = (*_RISK_READ_MODEL_FIELDS[:2], *(_RISK_READ_MODEL_FIELDS[2:] * len(families)))
    storages = []
    links = []
    for model, (kind, names) in zip(models, shapes, strict=True):
        storage = _risk_read_model_storage(model, kind, names)
        storages.append(
            _NativeStorage(
                owner=model,
                kind=kind,
                descriptor=_BASE_MODEL_DICT_DESCRIPTOR,
                storage=storage,
            )
        )
        for name in names:
            links.append(_NativeIdentityLink(storage=storage, name=name, expected=storage[name]))
            links.append(
                _NativeIdentityLink(
                    storage=vars(kind),
                    name=name,
                    expected=vars(kind).get(name, _NATIVE_ABSENT),
                )
            )
    return tuple(storages), tuple(links)


def _risk_read_models_current(
    storages: tuple[_NativeStorage, ...],
    links: tuple[_NativeIdentityLink, ...],
) -> bool:
    """Recheck private captured leaves/storage with no model or validator dispatch."""
    if (
        vars(BaseModel).get("__dict__") is not _BASE_MODEL_DICT_DESCRIPTOR
        or vars(BaseModel).get("__pydantic_fields_set__") is not _BASE_MODEL_FIELDS_SET_DESCRIPTOR
        or vars(BaseModel).get("__pydantic_extra__") is not _BASE_MODEL_EXTRA_DESCRIPTOR
        or vars(BaseModel).get("__pydantic_private__") is not _BASE_MODEL_PRIVATE_DESCRIPTOR
    ):
        return False
    for row in storages:
        shape = next(
            ((kind, names) for kind, names in _RISK_READ_MODEL_FIELDS if row.kind is kind), None
        )
        if shape is None or row.descriptor is not _BASE_MODEL_DICT_DESCRIPTOR:
            return False
        kind, names = shape
        if _risk_read_model_storage(row.owner, kind, names) is not row.storage:
            return False
        field_set: object = _BASE_MODEL_FIELDS_SET_DESCRIPTOR.__get__(row.owner, kind)
        if (
            type(field_set) is not set
            or any(type(name) is not str for name in field_set)
            or field_set != set(names)
            or _BASE_MODEL_EXTRA_DESCRIPTOR.__get__(row.owner, kind) is not None
            or _BASE_MODEL_PRIVATE_DESCRIPTOR.__get__(row.owner, kind) is not None
        ):
            return False
    return all(link.storage.get(link.name, _NATIVE_ABSENT) is link.expected for link in links)


def _checked_load(load: _NativePaperConfigLoad) -> _NativeBinding:
    raw = _record(load, _NativePaperConfigLoad)
    seal = _checked_composition(load)
    if (
        type(load.producer) is not seal.producer_type
        or type(load.validate) is not MethodType
        or load.validate.__self__ is not load.producer
        or load.validate.__func__ is not seal.validate
        or not _native_record_current(load)
    ):
        raise TypeError("native configuration requires its actual sealed native producer")
    if type(raw["identity_links"]) is not tuple or not load.identity_links:
        raise TypeError("native configuration requires its fixed original identity links")
    if type(raw["identity_storages"]) is not tuple or not load.identity_storages:
        raise TypeError("native configuration requires its fixed original storage guards")
    producer_count = 0
    for row in load.identity_storages:
        storage_raw = _record(row, _NativeStorage)
        if (
            not isinstance(storage_raw["kind"], type)
            or type(row.descriptor) is not GetSetDescriptorType
            or row.descriptor.__name__ != "__dict__"
            or type(row.storage) is not dict
        ):
            raise TypeError("native configuration requires builtin dictionary storage guards")
        if row.owner is load.producer:
            producer_count += 1
    if producer_count != 1:
        raise TypeError("native configuration requires its one actual producer storage guard")
    for link in load.identity_links:
        _record(link, _NativeIdentityLink)
        if type(link.storage) not in (dict, MappingProxyType) or type(link.name) is not str:
            raise TypeError("native configuration links require native dictionaries and text")
    binding = _NativeBinding(
        load,
        seal,
        load.producer,
        load.invocation,
        load.terminal,
        load.loader_result,
        load.genesis,
        load.selection,
        load.risk_selection,
        load.clock,
        load.validate,
        load.identity_links,
        load.identity_storages,
        seal.producer_type,
        seal.validate,
        seal.dict_descriptor,
        tuple((row, row.storage, row.name, row.expected) for row in load.identity_links),
        tuple(
            (row, row.owner, row.kind, cast("GetSetDescriptorType", row.descriptor), row.storage)
            for row in load.identity_storages
        ),
        _capture_risk_slots(load.risk_selection, load.selection),
    )
    if not _binding_current(binding):
        raise PaperConfigurationUnavailable("native configuration identity changed")
    return binding


def _retained_model_links_current(
    binding: _NativeBinding, producer_storage: dict[str, object]
) -> bool:
    """Recognize only the original producer's two completed lifecycle links."""
    alive_links, stage_links = 0, 0
    for link, link_storage, name, expected in binding.links:
        if (
            link.storage is not link_storage
            or link.name is not name
            or link.expected is not expected
        ):
            return False
        current = link_storage.get(name, _NATIVE_ABSENT)
        if link_storage is producer_storage and name == "alive":
            if expected is not True or current is not False:
                return False
            alive_links += 1
        elif link_storage is producer_storage and name == "stage":
            if (
                type(expected) is not str
                or expected != "COMPLETE"
                or type(current) is not str
                or current != "ENDED"
            ):
                return False
            stage_links += 1
        elif current is not expected:
            return False
    return alive_links == 1 and stage_links == 1


def _binding_current(binding: _NativeBinding, *, retained_model: bool = False) -> bool:
    """Check initial invocation or the retained model's exact native cutset.

    The retained mode recognizes the two original producer lifecycle links after
    the installed native finalizer. The False/ENDED pair is not an execution
    receipt against arbitrary rewriting of private storage. All other original
    fields, link records and storage associations remain exact.
    """
    load = binding.load
    if (
        load.composition is not binding.composition
        or load.producer is not binding.producer
        or load.invocation is not binding.invocation
        or load.terminal is not binding.terminal
        or load.loader_result is not binding.loader_result
        or load.genesis is not binding.genesis
        or load.selection is not binding.selection
        or load.risk_selection is not binding.risk_selection
        or load.clock is not binding.clock
        or load.validate is not binding.validate
        or load.identity_links is not binding.identity_links
        or load.identity_storages is not binding.identity_storages
    ):
        return False
    seal = binding.composition
    if (
        seal.producer_type is not binding.producer_type
        or seal.validate is not binding.validator
        or seal.dict_descriptor is not binding.dict_descriptor
        or type(binding.producer) is not binding.producer_type
    ):
        return False
    producer_storage: object = binding.dict_descriptor.__get__(
        binding.producer, binding.producer_type
    )
    if (
        type(producer_storage) is not dict
        or producer_storage.get("_binding", _NATIVE_ABSENT) is not load
        or not _risk_slots_current(binding.risk_slots)
    ):
        return False
    for row, owner, kind, descriptor, storage in binding.storages:
        if (
            row.owner is not owner
            or row.kind is not kind
            or row.descriptor is not descriptor
            or row.storage is not storage
            or type(owner) is not kind
            or descriptor.__get__(owner, kind) is not storage
        ):
            return False

    if not retained_model:
        for link, link_storage, name, expected in binding.links:
            if (
                link.storage is not link_storage
                or link.name is not name
                or link.expected is not expected
                or link_storage.get(name, _NATIVE_ABSENT) is not expected
            ):
                return False
    return _retained_model_links_current(binding, producer_storage) if retained_model else True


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
    observed = _PROJECT_BRACKET(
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
        plan = _COMPILE_PLAN(
            payload.clock_snapshot,
            reference=payload.preparation_read,
            dependency=ClockDependency.SELECTED_BRANCH,
        )
        match = _CHECK_PLAN(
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


def _owner_storage_preflight(owner: PaperConfigurationOwner) -> bool:
    """Reject native class field descriptors before reading any owned instance field."""
    kind = type(owner)
    if kind is not PaperConfigurationOwner:
        return False
    namespace = kind.__dict__
    return all(
        name not in namespace
        for name in (
            "_repository",
            "_book",
            "_shells",
            "_core_guards",
            "_control_guards",
            "_core_check",
            "_dispatch",
            "_load",
            "_binding",
            "_selection",
            "_binding_started",
            "_attempted",
            "_attempt_token",
            "_prepared",
            "__getattribute__",
            "__getattr__",
            "__setattr__",
            "__delattr__",
        )
    )


def _hold_owner_core[Result, **P](
    method: Callable[
        Concatenate[PaperConfigurationOwner, Callable[[_CoreGuards], bool], P], Result
    ],
) -> Callable[Concatenate[PaperConfigurationOwner, P], Result]:
    """Capture the original checker when the native class is defined, before callbacks."""
    original_core = _core_current
    original_preflight = _owner_storage_preflight

    def invoke(owner: PaperConfigurationOwner, /, *args: P.args, **kwargs: P.kwargs) -> Result:
        if not original_preflight(owner):
            raise PaperConfigurationUnavailable("owned configuration native storage changed")
        return method(owner, original_core, *args, **kwargs)

    return invoke


class PaperConfigurationOwner:
    """One fixed initial model owner; obtain it only from native repository lookup."""

    def __init__(self, repository: MemoryRiskRepository, book: RiskBook) -> None:
        from trader.risk.memory_store import MemoryRiskRepository, _Book, _Root  # noqa: PLC0415
        from trader.risk.virtual_account import _copy_receipt, _OwnedVirtual  # noqa: PLC0415

        if (
            type(self) is not PaperConfigurationOwner
            or type(repository) is not MemoryRiskRepository
            or hasattr(repository, "_paper_configurations")
            or hasattr(self, "_repository")
        ):
            raise TypeError("the repository constructs its fixed paper configuration owners")
        if type(book) is not RiskBook or book not in (RiskBook.PAPER, RiskBook.SIMULATION):
            raise TypeError("paper configuration owns only an explicit configured virtual book")
        base = repository._capture_root()  # noqa: SLF001 - same-root owner
        if book not in base.books or book not in repository._virtual_accounts:  # noqa: SLF001
            raise TypeError("paper configuration requires its actual configured virtual owner")
        self._repository = repository
        self._book = book
        # This explicit callable ABI is the sole planned required _OwnedVirtual extension.
        constructor = cast(
            "Callable[[VirtualGenesisReceipt, _ConfigState, _GuardState], _OwnedVirtual]",
            _OwnedVirtual,
        )
        self._dispatch = _OWNER_DISPATCH_NATIVE
        self._shells = _Shells(
            _Root, _Book, constructor, _OwnedVirtual, _copy_receipt, self._dispatch
        )
        self._load: _NativePaperConfigLoad | None = None
        self._binding: _NativeBinding | None = None
        self._selection: PaperFeeSelection | None = None
        self._binding_started = False
        self._attempted = False
        self._attempt_token: object | None = None
        self._prepared: _Prepared | None = None
        self._core_check = self._dispatch.core
        self._core_guards = _capture_core_guards(self._shells, positive=True)
        self._control_guards = _capture_core_guards(self._shells, positive=False)

    def _registered_in(self, root: _Root) -> bool:
        if type(root) is not self._shells.root or self._load is None:
            return False
        book = root.books.get(self._book)
        if book is None or type(book.virtual) is not self._shells.virtual_class:
            return False
        return _state(book.virtual).registration is self._load

    @_hold_owner_core
    def _register_native(
        self, core_check: Callable[[_CoreGuards], bool], load: _NativePaperConfigLoad
    ) -> None:
        repository = self._repository
        guards = self._core_guards
        with repository._publication:  # noqa: SLF001 - pinned scalar observation and one swap
            if not core_check(guards):
                raise PaperConfigurationUnavailable("owned configuration constructors changed")
            if self._binding_started or self._load is not None:
                raise PaperConfigurationUnavailable("native configuration binding is one-shot")
            self._binding_started = True
            base = repository._root  # noqa: SLF001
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
            or binding.clock is not repository._clock_controller._clock  # noqa: SLF001 - fixed native owner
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
        if not core_check(self._core_guards):
            raise PaperConfigurationUnavailable("owned configuration constructors changed")
        with repository._publication:  # noqa: SLF001 - pinned scalar observation and one swap
            if not core_check(guards):
                raise PaperConfigurationUnavailable("owned configuration constructors changed")
            if repository._root is not base or not _binding_current(binding):  # noqa: SLF001
                raise PaperConfigurationUnavailable("native configuration registration is stale")
            self._load, self._binding, self._selection = load, binding, selection
            repository._root = candidate  # noqa: SLF001 - one registration publication

    @_hold_owner_core
    def _fee_current(
        self,
        core_check: Callable[[_CoreGuards], bool],
        root: _Root,
        active: _ConfigActive,
        slots: tuple[_RiskSlotSnapshot, ...],
    ) -> bool:
        """Bounded original identities only; usable under the existing final CAS.

        The held private check operation constructs slots off-lock; callers
        cannot supply this table to commit or donate a positive source.
        """
        if not core_check(self._core_guards):
            return False
        binding = self._binding
        if (
            type(root) is not self._shells.root
            or type(active) is not _ConfigActive
            or self._repository._root is not root  # noqa: SLF001 - held same-root integration
            or self._repository._paper_configurations.get(self._book) is not self  # noqa: SLF001 - actual fixed owner
            or self._dispatch is not self._shells.dispatch
            or type(binding) is not _NativeBinding
            or type(self._load) is not _NativePaperConfigLoad
            or binding.load is not self._load
            or not _binding_current(binding, retained_model=True)
            or not _risk_slots_current(slots)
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
            and association.registration is self._load
            and association.binding is binding
            and binding.genesis is virtual.receipt
            and association.virtual.receipt is virtual.receipt
        )

    @_hold_owner_core
    def _check_fee_model(
        self,
        core_check: Callable[[_CoreGuards], bool],
        root: _Root,
        selection: PaperFeeSelection,
        effective_at_utc_ns: int,
        fees: tuple[FeeRates, ...],
    ) -> tuple[_ConfigActive, tuple[_RiskSlotSnapshot, ...]]:
        """Bind declared math to this actual source entirely outside the lock."""
        if not core_check(self._core_guards):
            raise PaperConfigurationUnavailable("owned fee source constructors changed")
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
        # Exact native fields are captured before copy/hash can run collaborators.
        slots = (
            *_risk_slot_rows(
                active, _ConfigActive, ("registration", "activation", "prepared_association")
            ),
            *_risk_slot_rows(activation, PaperConfigActivation, ("payload", "final_time")),
            *_risk_slot_rows(payload, PaperConfigActivationPayload, ("selection",)),
            *_risk_slot_rows(final_time, PaperConfigFinalTime, ("activation_utc_ns",)),
            *_risk_slot_rows(
                association, _PreparedAssociation, ("registration", "binding", "virtual")
            ),
            *_risk_slot_rows(association.virtual, self._shells.virtual_class, ("receipt",)),
            *_capture_fee_slots(payload.selection),
        )
        if not self._fee_current(root, active, slots):
            raise PaperConfigurationUnavailable("owned fee model original association changed")
        owned = copy_paper_fee_selection(payload.selection)
        if self._selection is None or self._binding is None:
            raise PaperConfigurationUnavailable("owned fee model original selection is absent")
        # These finite records validate and copy full histories off-lock only.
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
        return active, slots

    @_hold_owner_core
    def _risk_current(
        self,
        core_check: Callable[[_CoreGuards], bool],
        root: _Root,
        active: _ConfigActive,
        slots: tuple[_RiskSlotSnapshot, ...],
        storages: tuple[_NativeStorage, ...],
        links: tuple[_NativeIdentityLink, ...],
    ) -> bool:
        """Recheck only held finite source fields and model leaves under final CAS."""
        if not core_check(self._core_guards):
            return False
        try:
            return self._fee_current(root, active, slots) and _risk_read_models_current(
                storages, links
            )
        except (AttributeError, KeyError, TypeError, ValueError):
            return False

    @_hold_owner_core
    def _check_risk_model(
        self,
        core_check: Callable[[_CoreGuards], bool],
        root: _Root,
        limits: RiskLimitSet,
        policy: EvaluationPolicy,
    ) -> tuple[
        _ConfigActive,
        tuple[_RiskSlotSnapshot, ...],
        tuple[_NativeStorage, ...],
        tuple[_NativeIdentityLink, ...],
    ]:
        """Match known configured operands; no complete native policy is produced."""
        if not core_check(self._core_guards):
            raise PaperConfigurationUnavailable("owned risk policy constructors changed")
        if (
            type(limits) is not RiskLimitSet
            or type(policy) is not EvaluationPolicy
            or type(policy.book_terms) is not BookTerms
            or type(policy.gate_policy) is not GatePolicy
        ):
            raise PaperConfigurationUnavailable("configured policy has no exact known shape")
        # The original getter checks both graphs and complete provenance off-lock.
        owned = self._read_risk_selection()
        if self._repository._capture_root() is not root:  # noqa: SLF001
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
        slots = (
            *_risk_slot_rows(current.virtual, self._shells.virtual_class, ("config",)),
            *_risk_slot_rows(
                active, _ConfigActive, ("registration", "activation", "prepared_association")
            ),
            *_risk_slot_rows(activation, PaperConfigActivation, ("payload",)),
            *_risk_slot_rows(payload, PaperConfigActivationPayload, ("risk_selection",)),
            *_risk_slot_rows(binding, _NativeBinding, ("risk_selection",)),
            *_capture_risk_slots(selected),
            *_capture_risk_slots(binding.risk_selection),
        )
        storages, links = _risk_read_model_guards(selected)
        original_storages, original_links = _risk_read_model_guards(binding.risk_selection)
        storages += original_storages
        links += original_links
        if not self._risk_current(root, active, slots, storages, links):
            raise PaperConfigurationUnavailable("configured risk source changed")
        if (
            not _same_risk_native(selected, owned)
            or not _same_risk_native(binding.risk_selection, owned)
            or not _same_context_risk_value(limits, owned.configured_limits)
            or not _same_context_risk_value(policy.method, owned.method)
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
        if any(not _same_context_risk_value(actual, expected) for actual, expected in pairs):
            raise PaperConfigurationUnavailable("declared controls differ from owned configuration")
        if not self._risk_current(root, active, slots, storages, links):
            raise PaperConfigurationUnavailable("configured risk source changed during matching")
        return active, slots, storages, links

    @_hold_owner_core
    def fee_rates(
        self, core_check: Callable[[_CoreGuards], bool], key: InstrumentKey
    ) -> FeeRates | None:
        """Return detached configured rates at their original local activation effect.

        as_of_utc_ns retains that effect T, without a numeric expiration or an
        exchange observation claim. Reads require the actual ACTIVE configuration
        and retained native association; sticky closure makes them unavailable.
        The same-root commit checks the actual source again before publication.
        No clock, loader or exchange fee tier is refreshed. Changed native
        class/owner storage may raise PaperConfigurationUnavailable in preflight.
        """
        if not core_check(self._core_guards) or type(key) is not InstrumentKey:
            return None
        try:
            require_binance_segment(key.segment)
            InstrumentKey(key.segment, key.symbol)
            root = self._repository._capture_root()  # noqa: SLF001 - pointer capture only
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

    @_hold_owner_core
    def _read_risk_selection(
        self,
        core_check: Callable[[_CoreGuards], bool],
    ) -> PaperRiskSelection:
        """Collect and recheck this private original source entirely off-lock."""
        if not core_check(self._core_guards):
            raise PaperConfigurationUnavailable("owned risk source constructors changed")
        source_current = PaperConfigurationOwner._fee_current
        copy_selection = _copy_retained_paper_risk_selection
        same_selection = _same_risk_native
        models_current = _risk_read_models_current
        root = self._repository._capture_root()  # noqa: SLF001 - same-lock pointer only
        if type(root) is not self._shells.root or type(root.books) is not MappingProxyType:
            raise PaperConfigurationUnavailable("owned risk source root changed")
        current = root.books.get(self._book)
        if type(current) is not self._shells.book:
            raise PaperConfigurationUnavailable("owned risk source book is absent")
        virtual = current.virtual
        if type(virtual) is not self._shells.virtual_class:
            raise PaperConfigurationUnavailable("owned risk source virtual book is absent")
        state = _state(virtual)
        if type(state) is not _ConfigActive:
            raise PaperConfigurationUnavailable("owned risk source is not active")
        active = state
        active_slots = _risk_slot_rows(
            active, _ConfigActive, ("registration", "activation", "prepared_association")
        )
        activation = cast("PaperConfigActivation", active_slots[1].expected)
        activation_slots = _risk_slot_rows(activation, PaperConfigActivation, ("payload",))
        payload = cast("PaperConfigActivationPayload", activation_slots[0].expected)
        payload_slots = _risk_slot_rows(payload, PaperConfigActivationPayload, ("risk_selection",))
        selected = cast("PaperRiskSelection", payload_slots[0].expected)
        association = active.prepared_association
        if (
            type(association) is not _PreparedAssociation
            or type(association.virtual) is not self._shells.virtual_class
        ):
            raise PaperConfigurationUnavailable("owned risk source association changed")
        slots = (
            *_risk_slot_rows(root, self._shells.root, ("books",)),
            *_risk_slot_rows(current, self._shells.book, ("virtual",)),
            *_risk_slot_rows(virtual, self._shells.virtual_class, ("receipt", "config")),
            *active_slots,
            *activation_slots,
            *payload_slots,
            *_risk_slot_rows(
                association, _PreparedAssociation, ("registration", "binding", "virtual")
            ),
            *_risk_slot_rows(association.virtual, self._shells.virtual_class, ("receipt",)),
            *_risk_read_slots(selected),
        )
        storages, links = _risk_read_model_guards(selected)
        binding = self._binding
        if type(binding) is not _NativeBinding:
            raise PaperConfigurationUnavailable("owned risk source native binding is absent")
        binding_slots = _risk_slot_rows(binding, _NativeBinding, ("risk_selection",))
        registered = cast("PaperRiskSelection", binding_slots[0].expected)
        slots += (*binding_slots, *_risk_read_slots(registered))
        original_storages, original_links = _risk_read_model_guards(registered)
        storages += original_storages
        links += original_links
        # Exact-key scans precede every retained binding lookup. The private
        # original graph and active copy are both checked again after copying.
        if (
            not core_check(self._core_guards)
            or self._binding is not binding
            or not models_current(storages, links)
            or not source_current(self, root, active, slots)
        ):
            raise PaperConfigurationUnavailable("owned risk source originals changed")
        result = copy_selection(selected)
        original = copy_selection(registered)
        if result.book is not self._book or not same_selection(result, original):
            raise PaperConfigurationUnavailable(
                "owned risk selection differs from native originals"
            )
        if (
            not core_check(self._core_guards)
            or self._binding is not binding
            or not models_current(storages, links)
            or not source_current(self, root, active, slots)
        ):
            raise PaperConfigurationUnavailable("owned risk source changed during copying")
        return result

    @_hold_owner_core
    def risk_selection(
        self,
        core_check: Callable[[_CoreGuards], bool],
    ) -> PaperRiskSelection | None:
        """Read detached configured risk facts from this actual ACTIVE initial model.

        Complete original selection metadata is retained; these historical
        operands grant no admission authority or complete effective policy.
        Sticky closure, changed native originals or a changed root return None.
        No loader, validator, clock, fee-usability or WorkingLimits is read.
        Changed class/owner storage may raise PaperConfigurationUnavailable in
        the native preflight. All copying and historical-row checks are off-lock;
        the existing bounded fee publication check is unchanged.
        """

        if not core_check(self._core_guards):
            return None
        read_selection = PaperConfigurationOwner._read_risk_selection
        try:
            result = read_selection(self)
        except (AttributeError, KeyError, TypeError, ValueError, PaperConfigurationUnavailable):
            return None
        else:
            return result

    @_hold_owner_core
    def capture(self, core_check: Callable[[_CoreGuards], bool]) -> PaperConfigView:
        root = self._repository._capture_root()  # noqa: SLF001 - same-lock pointer only
        if not core_check(self._control_guards):
            raise PaperConfigurationUnavailable("owned configuration constructors changed")
        dispatch = self._shells.dispatch
        if not dispatch.registered(self, root):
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

    @_hold_owner_core
    def close(
        self, core_check: Callable[[_CoreGuards], bool], reason: PaperConfigCloseReason
    ) -> PaperConfigView:
        if type(reason) is not PaperConfigCloseReason:
            raise TypeError("paper configuration close requires its fixed native reason")
        repository = self._repository
        guards = self._control_guards
        with repository._publication:  # noqa: SLF001 - pinned scalar observation and one swap
            if not core_check(guards):
                raise PaperConfigurationUnavailable("owned configuration constructors changed")
            dispatch = self._shells.dispatch
            latest = repository._root  # noqa: SLF001
            if not dispatch.registered(self, latest):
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
                repository._root = _install_state(  # noqa: SLF001
                    self._shells, latest, self._book, closed, _slots(latest)
                )
        return self.capture()

    def reload(self, *args: object, **kwargs: object) -> PaperConfigReloadStatus:  # noqa: ARG002
        """Unsupported before inspecting arguments or running any collaborator."""
        return PaperConfigReloadStatus.UNSUPPORTED

    @_hold_owner_core
    def _prepare(
        self,
        core_check: Callable[[_CoreGuards], bool],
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
            or binding.genesis is not virtual.receipt
        ):
            raise PaperConfigurationUnavailable("native configuration original selection changed")
        if type(binding.clock) is not SystemClock or SystemClock.read_bracket is not _READ_BRACKET:
            raise PaperConfigurationUnavailable(
                "native configuration has no fixed SystemClock primitive"
            )
        owned_clock = base.clock
        if owned_clock.source is not VenueId.BINANCE:
            raise PaperConfigurationUnavailable("native configuration has another clock source")
        snapshot = _copy_clock_snapshot(owned_clock.snapshot)
        reading = _READ_BRACKET(binding.clock)
        observed = _PROJECT_BRACKET(
            snapshot,
            host_utc_ns=reading.host_utc_ns,
            monotonic_before_ns=reading.monotonic_before_ns,
            monotonic_after_ns=reading.monotonic_after_ns,
        )
        index = observed.selected_sample_index
        if (
            index is None
            or not observed.selection_stable
            or not observed.state_reasons_stable
            or not observed.before.estimate.usable_for_signing
            or not observed.after.estimate.usable_for_signing
        ):
            raise PaperConfigurationUnavailable(
                "native configuration preparation is not signing usable"
            )
        plan = _COMPILE_PLAN(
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
        if not core_check(self._core_guards):
            raise PaperConfigurationUnavailable("owned configuration constructors changed")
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

    @_hold_owner_core
    def _retire(self, core_check: Callable[[_CoreGuards], bool], token: object) -> None:
        repository = self._repository
        guards = self._control_guards
        with repository._publication:  # noqa: SLF001 - pinned scalar observation and one swap
            if not core_check(guards):
                # A changed native constructor cannot safely publish a new
                # negative shell. Preserve the old unavailable root and the
                # one-shot fence, rather than invoke that changed constructor.
                return
            dispatch = self._shells.dispatch
            if self._attempt_token is not token:
                return
            self._attempt_token = None
            self._prepared = None
            latest = repository._root  # noqa: SLF001
            if dispatch.registered(self, latest):
                virtual = cast("_OwnedVirtual", latest.books[self._book].virtual)
                state = _state(virtual)
                if type(state) is _ConfigUnavailable:
                    repository._root = _install_state(  # noqa: SLF001
                        self._shells,
                        latest,
                        self._book,
                        _ConfigUnavailable(
                            PaperConfigUnavailableReason.ATTEMPT_FAILED, state.registration
                        ),
                        _slots(latest),
                    )

    @_hold_owner_core
    def _activate_initial_native(
        self, core_check: Callable[[_CoreGuards], bool]
    ) -> PaperConfigInitialResult:
        repository = self._repository
        control_guards = self._control_guards
        core_guards, dispatch_check = self._core_guards, _check_owner_dispatch
        prepare_activation = _prepare_config_activation
        token: object | None = None
        binding: _NativeBinding | None = None
        with repository._publication:  # noqa: SLF001 - pinned scalar observation and one swap
            if not core_check(control_guards):
                raise PaperConfigurationUnavailable("owned configuration constructors changed")
            dispatch = self._shells.dispatch
            base = repository._root  # noqa: SLF001
            if not dispatch.registered(self, base):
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
                status, old, reason = PaperConfigInitialStatus.CLOSED, None, None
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
                binding = self._binding
                self._attempted, self._attempt_token = True, token
                status, old, reason = PaperConfigInitialStatus.UNAVAILABLE, None, None
        if token is None:
            return dispatch.historical(self, base, status, old, reason)
        try:
            dispatch_check(self, dispatch, binding, core_check, core_guards)
            prepared = prepare_activation(self)
            dispatch_check(self, dispatch, binding, core_check, core_guards)
            return dispatch.publish(self, prepared)
        except (TypeError, ValueError, RuntimeError, AttributeError):
            dispatch.retire(self, token)
            root = repository._capture_root()  # noqa: SLF001
            latest_virtual = cast("_OwnedVirtual", root.books[self._book].virtual)
            latest_state = _state(latest_virtual)
            prior = _active(latest_state)
            if prior is not None:
                return dispatch.historical(
                    self, root, PaperConfigInitialStatus.ORIGINAL_DUPLICATE, prior.activation, None
                )
            if type(latest_state) is _ConfigClosed:
                return dispatch.historical(self, root, PaperConfigInitialStatus.CLOSED, None, None)
            return dispatch.historical(
                self,
                root,
                PaperConfigInitialStatus.UNAVAILABLE,
                None,
                cast("_ConfigUnavailable", latest_state).reason,
            )
        finally:
            dispatch.retire(self, token)

    @_hold_owner_core
    def _publish_initial(
        self, core_check: Callable[[_CoreGuards], bool], prepared: _Prepared
    ) -> PaperConfigInitialResult:
        repository = self._repository
        guards = self._core_guards
        association = prepared.association
        load = association.registration
        with repository._publication:  # noqa: SLF001 - pinned scalar observation and one swap
            if not core_check(guards):
                raise PaperConfigurationUnavailable("owned configuration constructors changed")
            dispatch = self._shells.dispatch
            latest = repository._root  # noqa: SLF001
            latest_virtual = cast("_OwnedVirtual", latest.books[self._book].virtual)
            state = _state(latest_virtual)
            installed = _active(state)
            if installed is not None:
                status, historical = (
                    PaperConfigInitialStatus.ORIGINAL_DUPLICATE,
                    installed.activation,
                )
            elif type(state) is _ConfigClosed:
                status, historical = PaperConfigInitialStatus.CLOSED, None
            elif (
                latest is not association.base
                or latest.books[self._book] is not association.book
                or latest_virtual is not association.virtual
                or latest.clock is not association.clock
                or state.registration is not load
                or self._binding is not association.binding
                or self._attempt_token is not prepared.token
                or self._prepared is not prepared
            ):
                status, historical = PaperConfigInitialStatus.STALE, None
            elif (
                not _binding_current(association.binding)
                or SystemClock.read_bracket is not _READ_BRACKET
            ):
                status, historical = PaperConfigInitialStatus.UNAVAILABLE, None
            else:
                reading = _READ_BRACKET(cast("SystemClock", association.binding.clock))
                match = _CHECK_PLAN(association.plan, reading=reading)
                if (
                    isinstance(match, ClockMismatch)
                    or match[0] < 0
                    or match[2] >= prepared.signing_cap_ns
                ):
                    status, historical = PaperConfigInitialStatus.UNAVAILABLE, None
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
                    repository._root = candidate  # noqa: SLF001 - sole positive linearization
                    return returned
        return dispatch.historical(
            self,
            latest,
            status,
            historical,
            PaperConfigUnavailableReason.ATTEMPT_FAILED
            if status is PaperConfigInitialStatus.UNAVAILABLE
            else None,
        )


_OWNER_DISPATCH_NATIVE = _OwnerDispatch(
    PaperConfigurationOwner.__dict__["_prepare"],
    PaperConfigurationOwner.__dict__["_publish_initial"],
    PaperConfigurationOwner.__dict__["_historical_result"],
    PaperConfigurationOwner.__dict__["_retire"],
    PaperConfigurationOwner.__dict__["_registered_in"],
    _core_current,
)


def _make_prepare_config_activation(
    dispatch: _OwnerDispatch,
    core_check: Callable[[_CoreGuards], bool],
    binding_check: Callable[[_NativeBinding], bool],
    storage_check: Callable[[PaperConfigurationOwner], bool],
) -> Callable[[PaperConfigurationOwner], _Prepared]:
    """Close the canonical seam over original immutable guards, never current globals."""

    def prepare_config_activation(owner: PaperConfigurationOwner) -> _Prepared:
        """Capture the actual predecessor inside the canonical preparation seam."""
        if not storage_check(owner):
            raise PaperConfigurationUnavailable("owned configuration native storage changed")
        if not core_check(owner._core_guards):  # noqa: SLF001 - before helper dispatch
            raise PaperConfigurationUnavailable("owned configuration constructors changed")
        binding = owner._binding  # noqa: SLF001 - independently retained original cutset
        if binding is None or not binding_check(binding):
            raise PaperConfigurationUnavailable("native configuration dispatch changed")
        if owner._dispatch is not dispatch or owner._shells.dispatch is not dispatch:  # noqa: SLF001
            raise PaperConfigurationUnavailable("native configuration dispatch changed")
        token = owner._attempt_token  # noqa: SLF001 - fixed owned initial invocation
        load = owner._load  # noqa: SLF001
        if token is None or load is None:
            raise PaperConfigurationUnavailable("configuration has no reserved initial attempt")
        root = owner._repository._capture_root()  # noqa: SLF001 - capture is INSIDE this seam
        if not dispatch.registered(owner, root):
            raise PaperConfigurationUnavailable("configuration native registration changed")
        current = root.books[owner._book]  # noqa: SLF001
        virtual = cast("_OwnedVirtual", current.virtual)
        state = _state(virtual)
        if (
            type(state) is not _ConfigUnavailable
            or state.reason is not PaperConfigUnavailableReason.NOT_ACTIVATED
        ):
            raise PaperConfigurationUnavailable("configuration initial source is no longer open")
        return dispatch.prepare(owner, root, current, virtual, load, token)

    return prepare_config_activation


_prepare_config_activation = _make_prepare_config_activation(
    _OWNER_DISPATCH_NATIVE, _core_current, _binding_current, _owner_storage_preflight
)


_NATIVE_CONFIGURATION_INPUTS = 2


def _native_configuration_source(source: object) -> MappingProxyType[str, object]:
    """Actual closed service composition, following the original loaded-module boundary."""
    module = sys.modules.get("trader.sys.service.paper_configuration")
    if type(module) is not ModuleType:
        raise PaperConfigurationUnavailable("native configuration producer is not loaded")
    namespace = vars(module)
    capsule = namespace.get("_NATIVE_CONFIGURATION_COMPOSITION")
    kind = namespace.get("NativePaperConfiguration")
    if type(capsule) is not MappingProxyType or type(kind) is not type or type(source) is not kind:
        raise PaperConfigurationUnavailable("native configuration requires its actual producer")
    methods = (
        "check_capture",
        "check_generation",
        "close",
        "fee_selection",
        "risk_selection",
        "historical_settings",
        "repository",
        "runtime",
        "publication_inputs",
        "configuration_audit",
        "check_historical_origin",
    )
    if set(capsule) != {"kind", "constructor", "construct", "check", *methods}:
        raise PaperConfigurationUnavailable("native configuration composition changed")
    if capsule["kind"] is not kind or capsule["constructor"] is not vars(kind).get("__init__"):
        raise PaperConfigurationUnavailable("native configuration constructor changed")
    for name in ("constructor", *methods, "construct", "check"):
        operation = capsule[name]
        if type(operation) is not FunctionType or operation.__globals__ is not namespace:
            raise PaperConfigurationUnavailable("native configuration original operation changed")
        if name in methods and vars(kind).get(name) is not operation:
            raise PaperConfigurationUnavailable("native configuration original method changed")
    if capsule["construct"] is not namespace.get("_CONSTRUCT_CONFIGURATION") or capsule[
        "check"
    ] is not namespace.get("_CHECK_CONFIGURATION"):
        raise PaperConfigurationUnavailable("native configuration closed registry changed")
    cast("Callable[[object], None]", capsule["check"])(source)
    cast("Callable[[object], None]", capsule["check_capture"])(source)
    return cast("MappingProxyType[str, object]", capsule)


@dataclass(frozen=True, slots=True)
class _NativeConfigurationRecord:
    """Detached historical activation DATA; no Task, Source or Runtime reference."""

    raw: bytes
    publication_id: str
    activation: NativePaperConfigActivation


@dataclass(frozen=True, slots=True)
class _NativeConfigurationObservation:
    """Only immutable DATA in a weak Task association, never a Task back-reference."""

    root: _Root
    epoch: object
    record: _NativeConfigurationRecord
    deadline_ns: int
    source: NativePaperSourceV2 | None = None


class NativePaperConfigurationOwner:
    """Native PAPER configured-model owner, distinct from the original Memory owner."""

    def __init__(self, repository: NativePaperRiskRepository, source: object) -> None:
        from trader.risk.native_paper import NativePaperRiskRepository  # noqa: PLC0415 -- Concrete original owner/closed work boundary; original algorithms retained.

        if type(repository) is not NativePaperRiskRepository:
            raise PaperConfigurationUnavailable("native configuration requires its original root")
        capsule = _native_configuration_source(source)
        actual = cast("Callable[[object], object]", capsule["repository"])(source)
        if actual is not repository:
            raise PaperConfigurationUnavailable("native configuration belongs to another root")
        inputs_raw = cast("Callable[[object], object]", capsule["publication_inputs"])(source)
        if (
            type(inputs_raw) is not tuple
            or len(inputs_raw) != _NATIVE_CONFIGURATION_INPUTS
            or any(type(raw) is not bytes for raw in inputs_raw)
        ):
            raise PaperConfigurationUnavailable(
                "native configuration original compiler inputs lost"
            )
        self._repository, self._source, self._capsule = repository, source, capsule
        self._inputs = cast("tuple[bytes, bytes]", inputs_raw)
        self._epoch: object = object()
        self._closed = self._attempted = False
        self._record: _NativeConfigurationRecord | None = None
        self._historical: _NativeConfigurationRecord | None = None
        self._works: dict[NativePaperConfigurationWork, _ConfigurationWorkCapture] = {}
        self._observations: weakref.WeakKeyDictionary[
            asyncio.Task[object], _NativeConfigurationObservation
        ] = weakref.WeakKeyDictionary()
        # The SAME entry's original READ lineage, paired by proof identity; never rebased.
        self._observation_lineages: weakref.WeakKeyDictionary[
            asyncio.Task[object], tuple[_NativeConfigurationObservation, object]
        ] = weakref.WeakKeyDictionary()

    def _current(self) -> None:
        repository = self._repository
        if (
            type(self) is not NativePaperConfigurationOwner
            or self._closed
            or repository._closed  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or repository._paper_configurations.get(RiskBook.PAPER) is not self  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or _native_configuration_source(self._source) is not self._capsule
        ):
            raise PaperConfigurationUnavailable("native configuration is not this current source")
        if (
            cast("Callable[[object], object]", self._capsule["repository"])(self._source)
            is not repository
        ):
            raise PaperConfigurationUnavailable("native configuration root was replaced")

    def check_generation(self, *, deadline_ns: int) -> None:
        self._current()
        operation = cast("Callable[..., None]", self._capsule["check_generation"])
        operation(self._source, deadline_ns=deadline_ns)
        self._current()

    def configuration_audit(self) -> tuple[int, str]:
        self._current()
        return cast("Callable[[object], tuple[int, str]]", self._capsule["configuration_audit"])(
            self._source
        )

    def check_historical_origin(self, sequence: int, row_hash: str, *, deadline_ns: int) -> None:
        self._current()
        cast("Callable[..., None]", self._capsule["check_historical_origin"])(
            self._source,
            sequence,
            row_hash,
            deadline_ns=deadline_ns,
        )
        self._current()

    def capture(self) -> NativePaperConfigView:
        """Only an actual same-task read/activation observation supplies ACTIVE DATA."""
        try:
            self._current()
            task = asyncio.current_task()
            observed = None if task is None else self._observations.get(task)
            clock = self._repository._store._clock  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            record = self._record
            if (
                observed is None
                or record is None
                or observed.record is not record
                or observed.epoch is not self._epoch
                or self._repository._configuration is not self._epoch  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                or (
                    self._repository._capture_root() is not observed.root  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                    and not self._volatile_observation(task, observed)
                )
                or type(clock) is not SystemClock
                or SystemClock.monotonic_ns is not _NATIVE_MONOTONIC
                or type(now := _NATIVE_MONOTONIC(clock)) is not int
                or now >= observed.deadline_ns
            ):
                raise PaperConfigurationUnavailable("native configuration has no current task read")  # noqa: TRY301 -- Concrete original owner/closed work boundary; original algorithms retained.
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
            or work._configuration is not self  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or receipt.work is not work
            or receipt.capture is not self._works.get(work)
        ):
            raise PaperConfigurationUnavailable("native configuration accounting source changed")
        work._backend.verify_physical(work, receipt)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        self._historical = receipt.record
        work._accounted = True  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.

    async def activate_initial_async(self) -> NativePaperConfigView:
        from trader.risk.native_paper import NativePaperPublisher  # noqa: PLC0415 -- Concrete original owner/closed work boundary; original algorithms retained.

        self._current()
        if self._attempted:
            return self.capture()
        self._attempted = True
        repository = self._repository
        publisher = repository._publisher  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        actual_runtime = cast("Callable[[object], object]", self._capsule["runtime"])(self._source)
        if (
            type(publisher) is not NativePaperPublisher
            or publisher._configuration is None  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or publisher._source is not actual_runtime  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or repository._works  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or self._works
        ):
            raise PaperConfigurationUnavailable(
                "native configuration retained publisher unavailable"
            )
        publisher.check(repository)
        work = NativePaperConfigurationWork(self, seal=_CONFIGURATION_WORK_SEAL)
        self._works[work] = work._capture  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        try:
            result = await publisher._configuration(work)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            work._issued()  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            work._backend._returned(work, result)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            work.check(caller=True)
            publisher.check(repository)
            work._backend._current(work)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            if result.work is not work or result.capture is not work._capture:  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                raise PaperConfigurationUnavailable("native configuration result identity changed")  # noqa: TRY301 -- Concrete original owner/closed work boundary; original algorithms retained.
            record = result.record
            self._match_record(record)
            self._record = self._historical = record
            self._epoch = record
            repository._configuration = record  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            deadline = work._capture.deadline_ns  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            if deadline is None:
                raise PaperConfigurationUnavailable("native configuration horizon missing")  # noqa: TRY301 -- Concrete original owner/closed work boundary; original algorithms retained.
            self._observation_lineages.pop(work._task, None)  # noqa: SLF001 -- No READ lineage pairs an activation observation.
            self._observations[work._task] = _NativeConfigurationObservation(  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                work._before,  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                record,
                record,
                deadline,
            )
            work._consumed = True  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            work._backend._retire(work, result.commit)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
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
            receipt = work._physical_commit  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            if receipt is not None:
                if not work._accounted:  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                    self._account_physical(work, receipt)
                work._backend._retire(work, receipt)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                del self._works[work]
            elif work._physical_result is not None:  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                work._backend._returned(work, work._physical_result)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                work._backend._retire(work, None)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
                del self._works[work]

    def observe_native_read(self, work: object, result: NativePaperSourceV2) -> None:
        from trader.risk.memory_store import _Root  # noqa: PLC0415 -- Exact original Root type, after the existing model cycle has completed.
        from trader.risk.native_paper import NativePaperWork, NativePaperWorkKind  # noqa: PLC0415 -- Concrete original owner/closed work boundary; original algorithms retained.

        if type(work) is not NativePaperWork or work._owner is not self._repository:  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            raise PaperConfigurationUnavailable(
                "native configuration needs its original source read"
            )
        work._issued()  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        work._backend._returned(work, result)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        work._backend._current(work)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        task = asyncio.current_task()
        record, deadline = self._record, work._deadline_ns  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        if record is None:
            return
        proof = work._backend.configuration_observation(work)  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        if proof is None:
            return
        self._current()
        if (
            type(proof) is not _NativeConfigurationObservation
            or work._kind is not NativePaperWorkKind.READ  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or task is not work._task  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or deadline is None
            or (
                (current := self._repository._capture_root()) is not work._before  # noqa: SLF001 -- Actual original observation point; never rebase its proof.
                and (
                    type(current) is not _Root
                    or type(work._before) is not _Root  # noqa: SLF001 -- Same original registered READ capture.
                    or type(current.head) is not str
                    or type(work._before.head) is not str  # noqa: SLF001
                    or current.head != work._before.head  # noqa: SLF001
                    or current.books is not work._before.books  # noqa: SLF001
                    or current.receipts is not work._before.receipts  # noqa: SLF001
                    or current.contexts is not work._before.contexts  # noqa: SLF001
                    or current.records is not work._before.records  # noqa: SLF001
                )
            )
            or self._repository._configuration is not self._epoch  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or proof.root is not work._before  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or proof.record is not record
            or proof.epoch is not self._epoch
            or proof.deadline_ns != deadline
            or proof.source is not result
        ):
            raise PaperConfigurationUnavailable("native configuration read task/root was replaced")
        lineage = work._capture.lineage  # noqa: SLF001 -- The READ's own issued capture lineage, never rebased.
        if current is not work._before and not _native_volatile_accepts(  # noqa: SLF001 -- Committed DATA is not a current configuration/ENTRY observation.
            self._repository, lineage
        ):
            self._observations.pop(task, None)
            self._observation_lineages.pop(task, None)
            return
        self._observations[task] = proof
        self._observation_lineages[task] = (proof, lineage)

    def begin_native_read(self) -> None:
        task = asyncio.current_task()
        if task is not None:
            self._observations.pop(task, None)
            self._observation_lineages.pop(task, None)

    def _volatile_observation(
        self,
        task: asyncio.Task[object] | None,
        observed: _NativeConfigurationObservation,
        current: object = None,
    ) -> bool:
        """The same entry's original READ lineage, joined only by the closed predicate."""
        pair = None if task is None else self._observation_lineages.get(task)
        return (
            type(pair) is tuple
            and len(pair) == len(("proof", "lineage"))
            and pair[0] is observed
            and _native_volatile_accepts(self._repository, pair[1], current)
        )

    def check_executable(self, work: NativePaperWork) -> None:
        """Match the actual issued decision to its original same-task configuration read."""
        from trader.risk.memory_store import _replayed_context  # noqa: PLC0415 -- Original anchored replay validator.

        self._current()
        work._issued()  # noqa: SLF001 -- Actual registered decision, not caller context DATA.
        observed = self._observations.get(work._task)  # noqa: SLF001
        record = self._record
        clock = self._repository._store._clock  # noqa: SLF001 -- Original actual native backend clock.
        if (
            type(clock) is not SystemClock
            or observed is None
            or record is None
            or observed.record is not record
            or (
                observed.root is not work._before  # noqa: SLF001
                and not self._volatile_observation(
                    work._task,  # noqa: SLF001
                    observed,
                    work._capture.lineage,  # noqa: SLF001 -- The decision's own issued anchor.
                )
            )
            or observed.epoch is not self._epoch
            or _NATIVE_MONOTONIC(clock) >= observed.deadline_ns
        ):
            raise PaperConfigurationUnavailable("native executable configuration read unavailable")
        unit = work.unit()
        self._match_record(record)
        if unit.context is None or not unit.records:
            raise PaperConfigurationUnavailable("native executable original context unavailable")
        context = _replayed_context(unit.context, unit.records[-1], unit.answer)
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
        if any(not _same_context_risk_value(actual, expected) for actual, expected in pairs):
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
        if view.activation is None or self._repository._capture_root() is not root:  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            raise PaperConfigurationUnavailable("native configured Stage A has no same-task source")
        settings = cast("Callable[[object], object]", self._capsule["historical_settings"])(
            self._source
        )
        return view.activation.risk_selection.method, settings

    def read_account_keys(self, root: _Root) -> tuple[InstrumentKey, ...]:
        """Economic inventory from this Task's actual current physical READ."""
        view = self.capture()
        task = asyncio.current_task()
        observed = None if task is None else self._observations.get(task)
        if (
            view.activation is None
            or observed is None
            or observed.root is not root
            or self._repository._capture_root() is not root  # noqa: SLF001 -- Same original Root checked by the configured Stage A read.
            or type(observed.source) is not NativePaperSourceV2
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
        self._observation_lineages.clear()
        if self._repository._configuration is self._epoch:  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            self._epoch = object()
            self._repository._configuration = self._epoch  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.


def _make_native_paper_account_reader() -> Callable[
    [NativePaperConfigurationOwner, _Root], tuple[InstrumentKey, ...]
]:
    """Freeze only the introduced account reader's actual defining operations."""
    kind = NativePaperConfigurationOwner
    mro = kind.__mro__
    names = ("read_account_keys", "capture", "_current", "__getattribute__", "__getattr__")
    definitions = tuple((name, vars(kind).get(name)) for name in (*names, "__dict__"))
    descriptor = vars(kind)["__dict__"]
    if type(descriptor) is not GetSetDescriptorType or descriptor.__objclass__ is not kind:
        raise TypeError("native account reader requires its original instance storage")
    read = kind.read_account_keys
    projection = _NATIVE_PAPER_ACCOUNT_PROJECTION
    original_projection, projection_code, projection_globals = _NATIVE_PAPER_PROJECTION_DEFINITION
    codes = tuple(
        (method, method.__code__, method.__globals__)
        for method in (read, kind.capture, kind._current, projection)  # noqa: SLF001 -- Finite defining operations of this introduced reader only.
    )

    def account_keys(
        owner: NativePaperConfigurationOwner, root: _Root
    ) -> tuple[InstrumentKey, ...]:
        if (
            type(owner) is not kind
            or kind.__mro__ != mro
            or any(vars(kind).get(name) is not original for name, original in definitions)
            or _NATIVE_PAPER_ACCOUNT_PROJECTION is not projection
            or projection is not original_projection
            or projection.__code__ is not projection_code
            or projection.__globals__ is not projection_globals
            or projection_globals.get("native_paper_projection") is not projection
            or any(
                method.__code__ is not code or method.__globals__ is not globals_
                for method, code, globals_ in codes
            )
        ):
            raise PaperConfigurationUnavailable("native account reader definition changed")
        namespace = descriptor.__get__(owner, kind)
        if type(namespace) is not dict or any(name in namespace for name in names):
            raise PaperConfigurationUnavailable("native account reader instance changed")
        return read(owner, root)

    return account_keys


_NATIVE_PAPER_ACCOUNT_KEYS = _make_native_paper_account_reader()
_NATIVE_PAPER_ACCOUNT_KEYS_DEFINITION = (
    _NATIVE_PAPER_ACCOUNT_KEYS,
    _NATIVE_PAPER_ACCOUNT_KEYS.__code__,
    _NATIVE_PAPER_ACCOUNT_KEYS.__globals__,
)

_VOLATILE_ORIGIN_FIELDS = ("module", "namespace", "kind", "mro", "image", "operations", "helpers")
_VOLATILE_WITNESS_FIELDS = ("module", "namespace", "completion", "roles")
_VOLATILE_NAMES = ("_native_volatile_successor", "_capture_lineage")


def _volatile_role_intact(role: object) -> bool:
    """An original role tuple: function plus its Code/globals/closure cells/defaults."""
    if type(role) is not tuple or len(role) < len(("fn", "code", "globals", "closure", "cells")):
        return False
    function, code, home, closure, cells = role[:5]
    return (
        type(function) is FunctionType
        and function.__code__ is code
        and function.__globals__ is home
        and function.__closure__ is closure
        and type(cells) is tuple
        and len(closure or ()) == len(cells)
        and all(
            cell.cell_contents is value for cell, value in zip(closure or (), cells, strict=True)
        )
        and len(role) > len(("fn", "code", "globals", "closure", "cells", "defaults", "kw"))
        and function.__defaults__ is role[5]
        and function.__kwdefaults__ is role[6]
    )


def _make_native_volatile_operations() -> Callable[[], tuple[FunctionType, FunctionType]]:
    """Freeze the EARLIER parent origin of the native census at this module's completion.

    The parent package declares its origin metadata before any risk child is
    imported. The returned accessor re-authenticates that parent, the issued
    native witness and its census roles before asking the census for the closed
    volatile predicate; the census itself rechecks every consumed definition.
    """
    parent = sys.modules.get("trader.risk")
    if type(parent) is not ModuleType:
        raise TypeError("native volatile predicate requires its earlier parent origin")
    home = vars(parent)
    metadata = home.get("_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA")
    if (
        type(metadata) is not tuple
        or len(metadata) != len(_VOLATILE_ORIGIN_FIELDS)
        or metadata[0] is not parent
        or metadata[1] is not home
        or type(metadata[5]) is not tuple
    ):
        raise TypeError("native volatile predicate requires its earlier parent origin")
    require_role = next(
        (
            role
            for name, role in metadata[5]
            if name == "_require_native_operating_execution_origin"
        ),
        None,
    )
    if not _volatile_role_intact(require_role):
        raise TypeError("native volatile predicate requires its earlier parent origin")
    origin_role = cast("tuple[Callable[[], tuple[object, ...]], ...]", require_role)
    role_check, kind = _volatile_role_intact, metadata[2]

    def operations() -> tuple[FunctionType, FunctionType]:
        if (
            sys.modules.get("trader.risk") is not parent
            or vars(parent) is not home
            or home.get("_NATIVE_OPERATING_EXECUTION_ORIGIN_METADATA") is not metadata
            or home.get("_require_native_operating_execution_origin") is not origin_role[0]
            or not role_check(origin_role)
        ):
            raise PaperConfigurationUnavailable("native volatile parent origin changed")
        witness = origin_role[0]()
        child = sys.modules.get("trader.risk.native_paper")
        if (
            type(child) is not ModuleType
            or type(witness) is not kind
            or len(witness) != len(_VOLATILE_WITNESS_FIELDS)
            or witness[0] is not child
            or witness[1] is not vars(child)
            or vars(child).get("_NATIVE_OPERATING_EXECUTION_ORIGIN") is not witness
            or type(witness[3]) is not tuple
            or len(witness[3]) != len(("check", "require"))
            or not all(role_check(role) for role in witness[3])
        ):
            raise PaperConfigurationUnavailable("native volatile census witness changed")
        require = cast("Callable[[object, str], object]", witness[3][1][0])
        successor, capture = (require(witness[2], name) for name in _VOLATILE_NAMES)
        if type(successor) is not FunctionType or type(capture) is not FunctionType:
            raise PaperConfigurationUnavailable("native volatile predicate unavailable")
        return successor, capture

    return operations


_NATIVE_VOLATILE_OPERATIONS = _make_native_volatile_operations()


def _native_volatile_accepts(
    repository: NativePaperRiskRepository, anchor: object, current: object = None
) -> bool:
    """The authenticated closed predicate (V) accepts ``current`` (default: now).

    A supplied ``current`` is an issued historical capture lineage (not live).
    A refusal or a failed authentication is False; nothing is assigned or rebased.
    """
    try:
        successor, capture = _NATIVE_VOLATILE_OPERATIONS()
        return (
            successor(
                anchor,
                capture(repository) if current is None else current,
                repository._clock_controller,  # noqa: SLF001 -- V authenticates its issuance.
                repository,
                financial=True,
                live=current is None,
            )
            is None
        )
    except Exception:  # noqa: BLE001 -- Fail closed: a refused/failed predicate never accepts.
        return False


_CONFIGURATION_WORK_SEAL = object()
_CONFIGURATION_COMMIT_SEAL = object()
_CONFIGURATION_RESULT_SEAL = object()
_NATIVE_MONOTONIC = SystemClock.monotonic_ns


@dataclass(frozen=True, slots=True)
class _ConfigurationWorkCapture:
    configuration: NativePaperConfigurationOwner
    registry: dict[NativePaperConfigurationWork, _ConfigurationWorkCapture]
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
    seal: object


class NativePaperConfigurationWork:
    """A separate actual configuration operation, never a fabricated risk STEP."""

    def __init__(self, configuration: NativePaperConfigurationOwner, *, seal: object) -> None:
        configuration._current()  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        task = asyncio.current_task()
        repository = configuration._repository  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        clock = repository._store._clock  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        if (
            seal is not _CONFIGURATION_WORK_SEAL
            or type(configuration) is not NativePaperConfigurationOwner
            or task is None
            or type(clock) is not SystemClock
            or SystemClock.read_bracket is not _READ_BRACKET
            or SystemClock.monotonic_ns is not _NATIVE_MONOTONIC
        ):
            raise PaperConfigurationUnavailable("native configuration original operation required")
        root = repository._capture_root()  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        if root.clock.source is not VenueId.BINANCE:
            raise PaperConfigurationUnavailable(
                "native configuration original clock source missing"
            )
        snapshot = _copy_clock_snapshot(root.clock.snapshot)
        reading = _READ_BRACKET(clock)
        projected = _PROJECT_BRACKET(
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
        self._backend = repository._store  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        self._consumed = self._accounted = False
        self._physical_result: NativePaperConfigurationResult | None = None
        self._physical_commit: NativePaperConfigurationCommit | None = None
        self._capture = _ConfigurationWorkCapture(
            configuration=configuration,
            registry=configuration._works,  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            root=root,
            task=task,
            backend=self._backend,
            epoch=repository._configuration,  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            clock=clock,
            controller=repository._clock_controller,  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            inputs=configuration._inputs,  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            snapshot=snapshot,
            reading=reading,
            plan=_COMPILE_PLAN(
                snapshot, reference=reading, dependency=ClockDependency.SELECTED_BRANCH
            ),
            selected_index=index,
            publisher=repository._original_publisher,  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            deadline_ns=None,
            seal=seal,
        )

    def _issued(self) -> None:
        captured = self._capture
        if (
            type(self) is not NativePaperConfigurationWork
            or type(captured) is not _ConfigurationWorkCapture
            or captured.seal is not _CONFIGURATION_WORK_SEAL
            or captured.registry.get(self) is not captured
            or captured.registry is not self._configuration._works  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or captured.configuration is not self._configuration
            or captured.configuration._repository is not self._owner  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or captured.task is not self._task
            or captured.root is not self._before
            or captured.clock is not self._clock
            or captured.backend is not self._backend
            or captured.inputs is not self._configuration._inputs  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        ):
            raise PaperConfigurationUnavailable("native configuration work was not issued")

    def arm(self, publisher: object, deadline_ns: int) -> None:
        self._issued()
        if (
            self._capture.deadline_ns is not None
            or publisher is not self._capture.publisher
            or type(deadline_ns) is not int
            or deadline_ns <= _NATIVE_MONOTONIC(self._clock)
        ):
            raise PaperConfigurationUnavailable("native configuration horizon changed")
        captured = replace(self._capture, deadline_ns=deadline_ns)
        self._capture = captured
        captured.registry[self] = captured

    def check(self, *, caller: bool) -> None:
        self._issued()
        captured = self._capture
        self._configuration._current()  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        if (
            self._consumed
            or self._owner._capture_root() is not captured.root  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or self._owner._configuration is not captured.epoch  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or self._owner._clock_controller is not captured.controller  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or self._owner._store is not captured.backend  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or self._owner._original_publisher is not captured.publisher  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            or SystemClock.monotonic_ns is not _NATIVE_MONOTONIC
            or (caller and asyncio.current_task() is not captured.task)
            or (
                captured.deadline_ns is not None
                and _NATIVE_MONOTONIC(captured.clock) >= captured.deadline_ns
            )
        ):
            raise PaperConfigurationUnavailable(
                "native configuration operation is no longer current"
            )

    def activation(self, origins: NativePaperConfigOrigins) -> NativePaperConfigActivation:
        """Original final bracket/plan math at the actual publisher's effect point."""
        self.check(caller=False)
        captured = self._capture
        if SystemClock.read_bracket is not _READ_BRACKET:
            raise PaperConfigurationUnavailable("native configuration bracket primitive changed")
        reading = _READ_BRACKET(captured.clock)
        match = _CHECK_PLAN(captured.plan, reading=reading)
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
    _seal: object

    def __init__(
        self,
        work: NativePaperConfigurationWork,
        record: _NativeConfigurationRecord,
        writer: object,
        *,
        seal: object,
    ) -> None:
        work._issued()  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        if seal is not _CONFIGURATION_COMMIT_SEAL or type(record) is not _NativeConfigurationRecord:
            raise PaperConfigurationUnavailable("native configuration physical receipt required")
        if native_paper_configuration_bytes(record.activation) != record.raw:
            raise PaperConfigurationUnavailable("native configuration receipt DATA changed")
        for name, value in (
            ("work", work),
            ("capture", work._capture),  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            ("record", record),
            ("writer", writer),
            ("digest", sha256(record.raw).hexdigest()),
            ("_seal", seal),
        ):
            object.__setattr__(self, name, value)


@dataclass(frozen=True, slots=True, init=False)
class NativePaperConfigurationResult:
    """An actual returned configuration operation; model shape is never return proof."""

    work: NativePaperConfigurationWork
    capture: _ConfigurationWorkCapture
    record: _NativeConfigurationRecord
    commit: NativePaperConfigurationCommit | None
    _seal: object

    def __init__(
        self,
        work: NativePaperConfigurationWork,
        record: _NativeConfigurationRecord,
        commit: NativePaperConfigurationCommit | None,
        *,
        seal: object,
    ) -> None:
        work._issued()  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
        if seal is not _CONFIGURATION_RESULT_SEAL or type(record) is not _NativeConfigurationRecord:
            raise PaperConfigurationUnavailable("native configuration actual return required")
        for name, value in (
            ("work", work),
            ("capture", work._capture),  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.
            ("record", record),
            ("commit", commit),
            ("_seal", seal),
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
    return NativePaperConfigurationCommit(work, record, writer, seal=_CONFIGURATION_COMMIT_SEAL)


def _issue_native_configuration_result(
    work: NativePaperConfigurationWork,
    record: _NativeConfigurationRecord,
    commit: NativePaperConfigurationCommit | None,
) -> NativePaperConfigurationResult:
    return NativePaperConfigurationResult(work, record, commit, seal=_CONFIGURATION_RESULT_SEAL)
