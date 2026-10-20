"""One original offline guard profile on the same nondurable virtual root.

The local initial source grants no safe-box, signing, ENTRY or LIVE authority.
Public records and hashes carry inspection values, never native completion.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields
from decimal import Decimal
from enum import Enum, StrEnum
from math import isfinite
from types import (
    FunctionType,
    GetSetDescriptorType,
    MappingProxyType,
    MemberDescriptorType,
    MethodType,
    ModuleType,
)
from typing import TYPE_CHECKING, Concatenate, Literal, cast

from pydantic import BaseModel

from trader.risk.memory_store import AdmissionStamp, MemoryRiskRepository, _Book, _Root
from trader.risk.paper_config import (
    _ConfigActive,
    _ConfigClosed,
    _ConfigUnavailable,
    _NativeIdentityLink,
    _NativePaperConfigLoad,
    _NativeStorage,
)
from trader.risk.virtual_account import VirtualGenesisReceipt, _OwnedVirtual
from trader_domain import clock as _clock_module
from trader_domain import guard_wire as _wire_module
from trader_domain import paper_config as _config_module
from trader_domain import risk_ceilings as _ceilings_module
from trader_domain import risk_inputs as _inputs_module
from trader_domain import risk_limits as _limits_module
from trader_domain import risk_records as _records_module
from trader_domain import virtual_account as _virtual_module
from trader_domain.clock import ClockBracketRead, ClockOffsetPolicy, SystemClock
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import (
    B3Steps,
    BandToleranceRule,
    CanaryFacts,
    CeilingKey,
    CeilingView,
    GlobalSteps,
    GuardFacts,
    LiquidityLimits,
    MarginMode,
    StepsPending,
    VenueSteps,
)
from trader_domain.paper_config import (
    PaperConfigActivation,
    PaperConfigUnavailableReason,
    PaperRiskSelection,
    copy_paper_risk_selection,
)
from trader_domain.risk_book import RiskScope
from trader_domain.risk_ceilings import PaperAccount, PaperSteps, paper_guard_snapshot
from trader_domain.risk_inputs import CanaryOtherVenues, CanarySource, GuardOrigin
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import FamilyLimits, RiskLimitSet, RiskMethod
from trader_domain.risk_ports import GuardUnavailable
from trader_domain.risk_records import content_hash
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader_domain.clock import Clock

_NATIVE_ABSENT = object()
_READ_BRACKET = SystemClock.read_bracket
_PAPER_GUARD_SNAPSHOT = paper_guard_snapshot
_BOOKS = (RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER, RiskBook.LIVE)
_PROFILE_DOMAIN = "trader.paper.offline-ceiling-profile/v1"
_EVENT_BASIS = "HOST_UTC_LOCAL_PROFILE_CREATION"
_GUARD_OWNER_FIELDS = (
    "_repository",
    "_book",
    "_shells",
    "_core_guards",
    "_control_guards",
    "_core_check",
    "_dispatch",
    "_load",
    "_binding",
    "_binding_started",
    "_attempted",
    "_attempt_token",
    "_prepared",
)


class PaperGuardUnavailable(GuardUnavailable):
    """The finite local initial guard source has no current usable view."""


class PaperGuardAvailability(StrEnum):
    ACTIVE = "ACTIVE"
    UNAVAILABLE = "UNAVAILABLE"
    CLOSED = "CLOSED"


class PaperGuardUnavailableReason(StrEnum):
    NOT_ACTIVATED = "NOT_ACTIVATED"
    UNSUPPORTED_CLOCK = "UNSUPPORTED_CLOCK"
    ATTEMPT_FAILED = "ATTEMPT_FAILED"
    CONFIG_UNAVAILABLE = "CONFIG_UNAVAILABLE"
    CONFIG_CLOSED = "CONFIG_CLOSED"
    FINANCIAL_PREDECESSOR_CHANGED = "FINANCIAL_PREDECESSOR_CHANGED"
    SOURCE_CHANGED = "SOURCE_CHANGED"


class PaperGuardInitialStatus(StrEnum):
    INSTALLED = "INSTALLED"
    ORIGINAL_DUPLICATE = "ORIGINAL_DUPLICATE"
    UNAVAILABLE = "UNAVAILABLE"
    CLOSED = "CLOSED"
    STALE = "STALE"


class PaperGuardCloseReason(StrEnum):
    CALLER_CLOSED = "CALLER_CLOSED"


class PaperGuardReloadStatus(StrEnum):
    UNSUPPORTED = "UNSUPPORTED"


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperGuardCoordinate:
    book: RiskBook
    revision: int
    audit_head: str


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperGuardEvent:
    monotonic_before_ns: int
    host_utc_ns: int
    monotonic_after_ns: int
    basis: Literal["HOST_UTC_LOCAL_PROFILE_CREATION"]


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperGuardProfile:
    ceilings: CeilingView
    steps: PaperSteps
    canary: CanaryFacts | None
    canary_source: CanarySource
    canary_other_venues: CanaryOtherVenues | None
    event: PaperGuardEvent
    hash_domain: Literal["trader.paper.offline-ceiling-profile/v1"]


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperGuardActivationPayload:
    genesis: VirtualGenesisReceipt
    configuration: PaperConfigActivation
    profile: PaperGuardProfile
    facts: GuardFacts
    origin: GuardOrigin


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperGuardActivation:
    payload: PaperGuardActivationPayload
    coordinate: PaperGuardCoordinate


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperGuardClosure:
    reason: PaperGuardCloseReason
    coordinate: PaperGuardCoordinate


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperGuardView:
    availability: PaperGuardAvailability
    reason: PaperGuardUnavailableReason | None
    coordinate: PaperGuardCoordinate
    activation: PaperGuardActivation | None
    closure: PaperGuardClosure | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperGuardInitialResult:
    status: PaperGuardInitialStatus
    activation: PaperGuardActivation | None
    coordinate: PaperGuardCoordinate
    reason: PaperGuardUnavailableReason | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _NativeGuardCompositionSeal:
    producer_type: type[object]
    validate: FunctionType
    dict_descriptor: GetSetDescriptorType


@dataclass(frozen=True, slots=True, kw_only=True)
class _NativePaperGuardLoad:
    composition: _NativeGuardCompositionSeal
    producer: object
    invocation: object
    terminal: object
    configuration_load: _NativePaperConfigLoad
    configuration_activation: PaperConfigActivation | None
    genesis: VirtualGenesisReceipt
    risk_selection: PaperRiskSelection
    profile: PaperGuardProfile | None
    clock: Clock
    validate: Callable[[], None]
    identity_links: tuple[_NativeIdentityLink, ...]
    identity_storages: tuple[_NativeStorage, ...]


def _native_composition_descriptor(
    producer_type: type[object], validate: FunctionType
) -> GetSetDescriptorType:
    module_name = "trader.admin.ctl.virtual_account"
    module = sys.modules.get(module_name)
    if (
        type(producer_type) is not type
        or type(validate) is not FunctionType
        or type(module) is not ModuleType
        or producer_type.__module__ != module_name
        or validate.__module__ != module_name
        or validate.__globals__ is not vars(module)
        or vars(module).get("_NativePaperConfiguration") is not producer_type
        or vars(producer_type).get("validate_guard") is not validate
    ):
        raise TypeError("guard composition requires its original canonical native producer")
    descriptor = vars(producer_type).get("__dict__")
    if type(descriptor) is not GetSetDescriptorType:
        raise TypeError("guard producer requires its builtin dictionary descriptor")
    return descriptor


def _make_native_guard_composition(
    producer_type: type[object], validate: FunctionType
) -> _NativeGuardCompositionSeal:
    """Return immutable composition metadata; no module state or registration changes."""
    return _NativeGuardCompositionSeal(
        producer_type=producer_type,
        validate=validate,
        dict_descriptor=_native_composition_descriptor(producer_type, validate),
    )


def _checked_composition(load: _NativePaperGuardLoad) -> _NativeGuardCompositionSeal:
    seal = load.composition
    if type(seal) is not _NativeGuardCompositionSeal:
        raise TypeError("guard composition requires its exact original immutable seal")
    descriptor = _native_composition_descriptor(seal.producer_type, seal.validate)
    module = sys.modules.get("trader.admin.ctl.virtual_account")
    if (
        type(module) is not ModuleType
        or vars(module).get("_NATIVE_GUARD_COMPOSITION") is not seal
        or seal.dict_descriptor is not descriptor
    ):
        raise TypeError("guard composition is not the canonical immutable native constant")
    return seal


def _make_profile_builder() -> Callable[
    [PaperRiskSelection, RiskBook, SystemClock], PaperGuardProfile
]:
    """Capture the finite original builder call chain before native callbacks."""
    copy_selection, read, make_hash = copy_paper_risk_selection, _READ_BRACKET, content_hash
    profile_kind, event_kind, ceiling_kind = PaperGuardProfile, PaperGuardEvent, CeilingView
    liquidity_kind, rule_kind, steps_kind = LiquidityLimits, BandToleranceRule, PaperSteps
    venue_steps, global_steps, pending_steps, b3_steps = (
        VenueSteps,
        GlobalSteps,
        StepsPending,
        B3Steps,
    )
    decimal, proxy, clock_kind = Decimal, MappingProxyType, SystemClock
    domain, basis = _PROFILE_DOMAIN, _EVENT_BASIS
    original_check, source_guards = _core_current, _PROFILE_SOURCE_GUARDS
    families = (
        ContractFamily.CRYPTO_PERPETUAL,
        ContractFamily.QUARTERLY_DELIVERY,
        ContractFamily.TRADIFI_PERPETUAL,
        ContractFamily.COIN_M_PERPETUAL,
        ContractFamily.COIN_M_DELIVERY,
    )
    family_tokens = (
        "CRYPTO_PERPETUAL",
        "QUARTERLY_DELIVERY",
        "TRADIFI_PERPETUAL",
        "COIN_M_PERPETUAL",
        "COIN_M_DELIVERY",
    )
    cap_keys = (
        CeilingKey.RISK_PER_TRADE,
        CeilingKey.DAILY_LOSS,
        CeilingKey.DRAWDOWN_FLATTEN,
        CeilingKey.DRAWDOWN_REST_S,
        CeilingKey.TOTAL_LOSS,
        CeilingKey.LEVERAGE,
        CeilingKey.LIQ_BUFFER_MULT,
        CeilingKey.FAST_DAILY_LOSS,
        CeilingKey.OPEN_POSITIONS,
        CeilingKey.MARGIN_MODE,
    )
    cap_tokens = (
        "RISK_PER_TRADE",
        "DAILY_LOSS",
        "DRAWDOWN_FLATTEN",
        "DRAWDOWN_REST_S",
        "TOTAL_LOSS",
        "LEVERAGE",
        "LIQ_BUFFER_MULT",
        "FAST_DAILY_LOSS",
        "OPEN_POSITIONS",
        "MARGIN_MODE",
    )
    paper, simulation, venue, isolated, unavailable = (
        RiskBook.PAPER,
        RiskBook.SIMULATION,
        VenueId.BINANCE,
        MarginMode.ISOLATED,
        CanarySource.UNAVAILABLE,
    )

    def build(
        selection: PaperRiskSelection, book: RiskBook, clock: SystemClock
    ) -> PaperGuardProfile:
        if not original_check(source_guards):
            raise PaperGuardUnavailable("initial profile original call chain changed")
        if type(clock) is not clock_kind or book not in (paper, simulation):
            raise PaperGuardUnavailable(
                "initial local profile needs its original supported clock/book"
            )
        selected = copy_selection(selection)
        if selected.book is not book:
            raise ValueError("initial profile selected another book")
        configured = selected.configured_limits
        if not original_check(source_guards):
            raise PaperGuardUnavailable("initial profile original copy dependencies changed")
        reading = read(clock)
        event = event_kind(
            monotonic_before_ns=reading.monotonic_before_ns,
            host_utc_ns=reading.host_utc_ns,
            monotonic_after_ns=reading.monotonic_after_ns,
            basis=basis,
        )
        values: tuple[Decimal | MarginMode, ...] = (
            decimal(".10"),
            decimal(".20"),
            decimal(".25"),
            decimal(86400),
            decimal(".40"),
            decimal(50),
            decimal(3),
            decimal(".10"),
            decimal(10),
            isolated,
        )
        caps = proxy(dict(zip(cap_keys, values, strict=True)))
        spreads = proxy(
            {
                entry.family: decimal(entry.max_spread_bps.as_tuple())
                for entry in configured.families
            }
        )
        slippage = proxy(
            dict(
                zip(
                    families,
                    (decimal(15), decimal(25), decimal(30), decimal(20), decimal(20)),
                    strict=True,
                )
            )
        )
        allowed = tuple(configured.allowed_families)
        liquidity = liquidity_kind(
            min_quote_volume_24h=decimal(configured.min_quote_volume_24h.as_tuple()),
            max_notional_share_of_volume_24h=decimal(
                configured.max_notional_share_of_volume_24h.as_tuple()
            ),
            new_listing_cooldown_hours=configured.new_listing_cooldown_hours,
            max_spread_bps=spreads,
        )
        rule = rule_kind(min_bps=decimal(5), min_ticks=2)
        logical = {
            "domain": domain,
            "book": "PAPER" if book is paper else "SIMULATION",
            "venues": ("BINANCE",),
            "values": dict(zip(cap_tokens, (*values[:-1], "ISOLATED"), strict=True)),
            "liquidity": {
                "min_quote_volume_24h": liquidity.min_quote_volume_24h,
                "max_notional_share_of_volume_24h": liquidity.max_notional_share_of_volume_24h,
                "new_listing_cooldown_hours": liquidity.new_listing_cooldown_hours,
                "max_spread_bps": {
                    token: spreads[family]
                    for family, token in zip(families, family_tokens, strict=True)
                },
            },
            "max_slippage_bps": {
                token: slippage[family]
                for family, token in zip(families, family_tokens, strict=True)
            },
            "allowed_families": tuple(
                token
                for family, token in zip(families, family_tokens, strict=True)
                if family in allowed
            ),
            "gap_budget_on": True,
            "f_v": {"BINANCE": decimal(".0006")},
            "slippage_allowance": decimal(".002"),
            "m_min": decimal(".005"),
            "band_tol_bps": {"min_bps": rule.min_bps, "min_ticks": rule.min_ticks},
        }
        ceilings = ceiling_kind(
            values=caps,
            liquidity=liquidity,
            max_slippage_bps=slippage,
            allowed_families=allowed,
            gap_budget_on=True,
            f_v=proxy({venue: decimal(".0006")}),
            slippage_allowance=decimal(".002"),
            m_min=decimal(".005"),
            band_tol_bps=rule,
            version=1,
            sha256=make_hash(logical),
            as_of_ns=event.host_utc_ns,
        )
        steps = steps_kind(
            venues=proxy(
                {
                    venue: venue_steps(
                        risk_per_trade=decimal(".005"),
                        daily_loss=decimal(".10"),
                        drawdown=decimal(".15"),
                        last_up_ns=None,
                    )
                }
            ),
            fast=global_steps(fast=decimal(".02"), last_up_ns=None),
            pending=proxy({venue: pending_steps(daily=None, drawdown=None)}),
            b3=proxy({venue: b3_steps(daily_loss=decimal(".10"), drawdown=decimal(".15"))}),
        )
        return profile_kind(
            ceilings=ceilings,
            steps=steps,
            canary=None,
            canary_source=unavailable,
            canary_other_venues=None,
            event=event,
            hash_domain=domain,
        )

    return build


def _make_retained_copier() -> Callable[[object], object]:
    """Detach only already validated private graphs through held native storage.

    The finite class list is fixed here, before callbacks. No current constructors,
    model factories, registry, hash, GR1 or clock functions participate in copies.
    """
    record_kinds: tuple[type[object], ...] = (
        PaperGuardCoordinate,
        PaperGuardEvent,
        PaperGuardProfile,
        PaperGuardActivationPayload,
        PaperGuardActivation,
        PaperGuardClosure,
        PaperGuardView,
        PaperGuardInitialResult,
        AdmissionStamp,
        RiskScope,
        VirtualGenesisReceipt,
        _virtual_module.VirtualGenesis,
        _virtual_module.VirtualSeedOrigin,
        PaperAccount,
        PaperSteps,
        _ceilings_module.PaperVenueAccount,
        _ceilings_module.PaperPool,
        *_RETAINED_CLOCK_RECORDS,
        *_RETAINED_CONFIG_RECORDS,
        *_RETAINED_WIRE_RECORDS,
    )
    models: tuple[type[BaseModel], ...] = (
        *_virtual_module._FLAT_MODELS,
        RiskLimitSet,
        RiskMethod,
        FamilyLimits,
        ClockOffsetPolicy,
        GuardOrigin,
    )
    allocate, descriptor = object.__new__, BaseModel.__dict__["__dict__"]
    metadata = tuple(
        BaseModel.__dict__[name]
        for name in (
            "__pydantic_fields_set__",
            "__pydantic_extra__",
            "__pydantic_private__",
        )
    )
    slots = {
        kind: tuple(
            (field.name, cast("MemberDescriptorType", vars(kind)[field.name]))
            for field in fields(kind)
        )
        for kind in record_kinds
    }
    model_fields = {kind: tuple(kind.model_fields) for kind in models}
    decimal, enum, proxy, finite = Decimal, Enum, MappingProxyType, isfinite

    def clone(value: object) -> object:
        kind = type(value)
        if value is None or kind in (str, int, bool, bytes):
            return value
        if kind is decimal:
            number = cast("Decimal", value)
            if not number.is_finite():
                raise ValueError("retained guard numbers must be finite")
            return decimal(number.as_tuple())
        if kind is float:
            if not finite(cast("float", value)):
                raise ValueError("retained guard floats must be finite")
            return float.fromhex(cast("float", value).hex())
        if isinstance(value, enum):
            return value
        if kind is tuple:
            return tuple(clone(item) for item in cast("tuple[object, ...]", value))
        if kind in (dict, proxy):
            return proxy(
                {
                    clone(key): clone(item)
                    for key, item in cast("Mapping[object, object]", value).items()
                }
            )
        if kind in (set, frozenset):
            return kind(clone(item) for item in cast("set[object]", value))
        if kind in slots:
            result = allocate(kind)
            for _, slot in slots[kind]:
                slot.__set__(result, clone(slot.__get__(value, kind)))
            return result
        if kind in model_fields:
            source: object = descriptor.__get__(value, kind)
            if (
                type(source) is not dict
                or set(source) != set(model_fields[kind])
                or any(type(name) is not str for name in source)
            ):
                raise ValueError("retained guard model fields must be complete and exact")
            result = allocate(kind)
            raw = {name: clone(source[name]) for name in model_fields[kind]}
            descriptor.__set__(result, raw)
            for slot in metadata:
                slot.__set__(result, clone(slot.__get__(value, kind)))
            return result
        raise TypeError("unsupported native value in retained initial guard evidence")

    return clone


_RETAINED_CLOCK_RECORDS = (
    _clock_module.ClockBracketRead,
    _clock_module.OffsetSample,
    _clock_module.OffsetEstimate,
    _clock_module.OffsetObservation,
    _clock_module.ClockOffsetSnapshot,
    _clock_module.OffsetBracketObservation,
)
_RETAINED_CONFIG_RECORDS = (
    _config_module.PaperConfigRowOrigin,
    _config_module.PaperConfigKeyOrigin,
    _config_module.PaperFeeSelection,
    _config_module.PaperRiskRowOrigin,
    _config_module.PaperRiskKeyOrigin,
    _config_module.PaperRiskControls,
    _config_module.PaperRiskSelection,
    _config_module.PaperConfigCoordinate,
    _config_module.PaperConfigActivationPayload,
    _config_module.PaperConfigFinalTime,
    _config_module.PaperConfigActivation,
)
_RETAINED_WIRE_RECORDS = (
    CeilingView,
    LiquidityLimits,
    BandToleranceRule,
    VenueSteps,
    StepsPending,
    B3Steps,
    GlobalSteps,
    CanaryFacts,
    GuardFacts,
    _wire_module.VenueGuardFacts,
    _wire_module.VenueSwitch,
    _wire_module.PositionFact,
    _wire_module.RegisteredAuthority,
    _wire_module.HumanResume,
    _wire_module.ReleaseSuspect,
)
_RAW_COPY = _make_retained_copier()


def _make_typed_copier[T](kind: type[T]) -> Callable[[T], T]:
    clone = _RAW_COPY

    def copy(original: T) -> T:
        if type(original) is not kind:
            raise TypeError("guard evidence requires its exact native record")
        return cast("T", clone(original))

    return copy


_copy_guard_activation_payload = _make_typed_copier(PaperGuardActivationPayload)
_copy_guard_activation = _make_typed_copier(PaperGuardActivation)
_copy_guard_view = _make_typed_copier(PaperGuardView)


@dataclass(frozen=True, slots=True)
class _GuardUnavailable:
    reason: PaperGuardUnavailableReason
    registration: _NativePaperGuardLoad | None


@dataclass(frozen=True, slots=True)
class _FinancialAnchor:
    head: str
    revision: int
    states: object
    ledger: object
    cash_holds: object


@dataclass(frozen=True, slots=True)
class _PreparedAssociation:
    base: _Root
    book: _Book
    virtual: _OwnedVirtual
    configuration: _ConfigActive
    registration: _NativePaperGuardLoad
    binding: _NativeBinding
    anchor: _FinancialAnchor


@dataclass(frozen=True, slots=True)
class _GuardActive:
    registration: _NativePaperGuardLoad
    activation: PaperGuardActivation
    prepared_association: _PreparedAssociation


@dataclass(frozen=True, slots=True)
class _GuardClosed:
    registration: _NativePaperGuardLoad
    previous_active: _GuardActive | None
    closure: PaperGuardClosure


type _GuardState = _GuardUnavailable | _GuardActive | _GuardClosed


def _unregistered_guard() -> _GuardState:
    return _GuardUnavailable(PaperGuardUnavailableReason.NOT_ACTIVATED, None)


@dataclass(frozen=True, slots=True)
class _GuardSlot:
    owner: object
    kind: type[object]
    name: str
    descriptor: MemberDescriptorType
    expected: object


@dataclass(frozen=True, slots=True)
class _GuardMap:
    owner: Mapping[object, object]
    items: tuple[tuple[object, object], ...]


@dataclass(frozen=True, slots=True)
class _NativeBinding:
    load: _NativePaperGuardLoad
    values: tuple[object, ...]
    composition: _NativeGuardCompositionSeal
    producer_type: type[object]
    validator: FunctionType
    descriptor: GetSetDescriptorType
    producer: object
    clock: Clock
    profile: PaperGuardProfile | None
    links: tuple[
        tuple[_NativeIdentityLink, dict[str, object] | MappingProxyType[str, object], str, object],
        ...,
    ]
    storages: tuple[
        tuple[_NativeStorage, object, type[object], GetSetDescriptorType, dict[str, object]], ...
    ]
    profile_slots: tuple[_GuardSlot, ...]
    profile_maps: tuple[_GuardMap, ...]


@dataclass(frozen=True, slots=True)
class _GuardDispatch:
    prepare: Callable[
        [PaperGuardOwner, _Root, _Book, _OwnedVirtual, _NativePaperGuardLoad, object], _Prepared
    ]
    publish: Callable[[PaperGuardOwner, _Prepared], PaperGuardInitialResult]
    historical: Callable[
        [
            PaperGuardOwner,
            _Root,
            PaperGuardInitialStatus,
            PaperGuardActivation | None,
            PaperGuardUnavailableReason | None,
        ],
        PaperGuardInitialResult,
    ]
    retire: Callable[[PaperGuardOwner, object], None]
    registered: Callable[[PaperGuardOwner, _Root], bool]
    core: Callable[[_CoreGuards], bool]


@dataclass(frozen=True, slots=True)
class _HistoricalCopies:
    raw: Callable[[object], object]
    view: Callable[[PaperGuardView], PaperGuardView]
    activation: Callable[[PaperGuardActivation], PaperGuardActivation]


@dataclass(frozen=True, slots=True)
class _Shells:
    root: type[_Root]
    book: type[_Book]
    virtual: type[_OwnedVirtual]
    dispatch: _GuardDispatch
    copies: _HistoricalCopies


@dataclass(frozen=True, slots=True)
class _Prepared:
    association: _PreparedAssociation
    token: object
    private_payload: PaperGuardActivationPayload
    public_payload: PaperGuardActivationPayload
    coordinate: PaperGuardCoordinate
    slots: tuple[tuple[RiskBook, _Book], ...]


type _CoreGuards = tuple[tuple[dict[str, object] | MappingProxyType[str, object], str, object], ...]
_LOAD_FIELDS = (
    "composition",
    "producer",
    "invocation",
    "terminal",
    "configuration_load",
    "configuration_activation",
    "genesis",
    "risk_selection",
    "profile",
    "clock",
    "validate",
    "identity_links",
    "identity_storages",
)
_LOAD_DESCRIPTORS = tuple(
    cast("MemberDescriptorType", vars(_NativePaperGuardLoad)[name]) for name in _LOAD_FIELDS
)


def _record[T](original: T, kind: type[T]) -> dict[str, object]:
    if type(original) is not kind:
        raise TypeError("guard evidence requires exact native record types")
    names = tuple(field.name for field in fields(kind))
    if vars(kind).get("__slots__") != names:
        raise TypeError("guard evidence requires exact native slots")
    try:
        return {name: object.__getattribute__(original, name) for name in names}
    except AttributeError as exc:
        raise ValueError("guard evidence native fields are incomplete") from exc


def _capture_profile(
    profile: PaperGuardProfile | None,
) -> tuple[tuple[_GuardSlot, ...], tuple[_GuardMap, ...]]:
    """The bounded initial profile only; no histories or donated guard tables."""
    slots: list[_GuardSlot] = []
    maps: list[_GuardMap] = []
    kinds = (
        PaperGuardProfile,
        PaperGuardEvent,
        CeilingView,
        LiquidityLimits,
        BandToleranceRule,
        PaperSteps,
        VenueSteps,
        StepsPending,
        B3Steps,
        GlobalSteps,
    )

    def visit(value: object) -> None:
        kind = type(value)
        if kind in kinds:
            for field in fields(kind):
                descriptor = vars(kind).get(field.name)
                if type(descriptor) is not MemberDescriptorType:
                    raise TypeError("initial guard profile requires native slots")
                item = descriptor.__get__(value, kind)
                slots.append(_GuardSlot(value, kind, field.name, descriptor, item))
                visit(item)
        elif kind in (dict, MappingProxyType):
            mapping = cast("Mapping[object, object]", value)
            rows = tuple(mapping.items())
            maps.append(_GuardMap(mapping, rows))
            for _, item in rows:
                visit(item)
        elif kind is tuple:
            for item in cast("tuple[object, ...]", value):
                visit(item)

    visit(profile)
    return tuple(slots), tuple(maps)


def _checked_load(load: _NativePaperGuardLoad) -> _NativeBinding:
    _record(load, _NativePaperGuardLoad)
    seal = _checked_composition(load)
    if (
        type(load.producer) is not seal.producer_type
        or type(load.validate) is not MethodType
        or load.validate.__self__ is not load.producer
        or load.validate.__func__ is not seal.validate
    ):
        raise TypeError("guard requires its sealed actual native validator")
    storage: object = seal.dict_descriptor.__get__(load.producer, seal.producer_type)
    if type(storage) is not dict or storage.get("_guard_binding") is not load:
        raise TypeError("guard requires the producer-retained exact binding")
    if (
        type(load.identity_links) is not tuple
        or not load.identity_links
        or type(load.identity_storages) is not tuple
        or not load.identity_storages
    ):
        raise TypeError("guard requires fixed original native cutset tuples")
    storages: list[
        tuple[_NativeStorage, object, type[object], GetSetDescriptorType, dict[str, object]]
    ] = []
    for row in load.identity_storages:
        _record(row, _NativeStorage)
        if (
            type(row.kind) is not type
            or type(row.descriptor) is not GetSetDescriptorType
            or type(row.storage) is not dict
            or row.descriptor.__name__ != "__dict__"
        ):
            raise TypeError("guard storage requires its native dictionary descriptor")
        storages.append((row, row.owner, row.kind, row.descriptor, row.storage))
    if sum(owner is load.producer for _, owner, _, _, _ in storages) != 1:
        raise TypeError("guard cutset requires exactly one original producer storage")
    links: list[
        tuple[_NativeIdentityLink, dict[str, object] | MappingProxyType[str, object], str, object]
    ] = []
    for row in load.identity_links:
        _record(row, _NativeIdentityLink)
        if type(row.storage) not in (dict, MappingProxyType) or type(row.name) is not str:
            raise TypeError("guard native identity links require dictionary/text fields")
        links.append((row, row.storage, row.name, row.expected))
    profile_slots, profile_maps = _capture_profile(load.profile)
    binding = _NativeBinding(
        load,
        tuple(descriptor.__get__(load, _NativePaperGuardLoad) for descriptor in _LOAD_DESCRIPTORS),
        seal,
        seal.producer_type,
        seal.validate,
        seal.dict_descriptor,
        load.producer,
        load.clock,
        load.profile,
        tuple(links),
        tuple(storages),
        profile_slots,
        profile_maps,
    )
    if not _binding_current(binding):
        raise PaperGuardUnavailable("initial guard binding is not current")
    return binding


def _binding_current(binding: _NativeBinding) -> bool:
    if any(
        descriptor.__get__(binding.load, _NativePaperGuardLoad) is not expected
        for descriptor, expected in zip(_LOAD_DESCRIPTORS, binding.values, strict=True)
    ):
        return False
    seal = binding.composition
    if (
        seal.producer_type is not binding.producer_type
        or seal.validate is not binding.validator
        or seal.dict_descriptor is not binding.descriptor
        or type(binding.producer) is not binding.producer_type
    ):
        return False
    raw: object = binding.descriptor.__get__(binding.producer, binding.producer_type)
    if type(raw) is not dict or raw.get("_guard_binding") is not binding.load:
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
    for row, storage, name, expected in binding.links:
        if (
            row.storage is not storage
            or row.name is not name
            or row.expected is not expected
            or storage.get(name, _NATIVE_ABSENT) is not expected
        ):
            return False
    for row in binding.profile_slots:
        if (
            type(row.owner) is not row.kind
            or vars(row.kind).get(row.name) is not row.descriptor
            or row.descriptor.__get__(row.owner, row.kind) is not row.expected
        ):
            return False
    return all(
        len(row.owner) == len(row.items)
        and all(row.owner.get(key, _NATIVE_ABSENT) is expected for key, expected in row.items)
        for row in binding.profile_maps
    )


def _native_validate(binding: _NativeBinding) -> None:
    if not _binding_current(binding):
        raise PaperGuardUnavailable("initial guard source cutset changed")
    _checked_composition(binding.load)
    cast("Callable[[object, _NativePaperGuardLoad], None]", binding.validator)(
        binding.producer, binding.load
    )


def _core_current(guards: _CoreGuards) -> bool:
    return all(storage.get(name, _NATIVE_ABSENT) is expected for storage, name, expected in guards)


def _class_guards(kind: type[object], names: tuple[str, ...] = ()) -> _CoreGuards:
    namespace = vars(kind)
    slots = namespace.get("__slots__", ())
    if type(slots) is not tuple or any(type(name) is not str for name in slots):
        raise TypeError("initial guard native slots must be fixed")
    keys = (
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
        *names,
    )
    return tuple((namespace, name, namespace.get(name, _NATIVE_ABSENT)) for name in keys)


def _capture_core_guards(shells: _Shells, *, positive: bool) -> _CoreGuards:
    original = _POSITIVE_IMPORT_GUARDS if positive else _CONTROL_IMPORT_GUARDS
    return (
        *original,
        *_class_guards(shells.root),
        *_class_guards(shells.book),
        *_class_guards(shells.virtual),
        (globals(), "_Root", shells.root),
        (globals(), "_Book", shells.book),
        (globals(), "_OwnedVirtual", shells.virtual),
    )


def _state(virtual: _OwnedVirtual) -> _GuardState:
    value: object = object.__getattribute__(virtual, "guard")
    if type(value) not in (_GuardUnavailable, _GuardActive, _GuardClosed):
        raise PaperGuardUnavailable("owned virtual guard state is not native")
    return cast("_GuardState", value)


def _active(state: _GuardState) -> _GuardActive | None:
    if type(state) is _GuardActive:
        return state
    return state.previous_active if type(state) is _GuardClosed else None


def _coordinate(root: _Root, book: RiskBook) -> PaperGuardCoordinate:
    return PaperGuardCoordinate(book=book, revision=root.books[book].revision, audit_head=root.head)


def _slots(root: _Root) -> tuple[tuple[RiskBook, _Book], ...]:
    return tuple((book, root.books[book]) for book in _BOOKS if book in root.books)


def _install_state(
    shells: _Shells,
    root: _Root,
    book: RiskBook,
    state: _GuardState,
    slots: tuple[tuple[RiskBook, _Book], ...],
) -> _Root:
    previous = root.books[book]
    virtual = cast("_OwnedVirtual", previous.virtual)
    owned = shells.virtual(virtual.receipt, virtual.config, state)
    changed = shells.book(
        previous.revision, previous.states, previous.ledger, previous.cash_holds, owned
    )
    books = MappingProxyType({key: changed if key is book else value for key, value in slots})
    return shells.root(
        root.head, books, root.receipts, root.contexts, root.records, root.clock, root.market
    )


def _financial_anchor(root: _Root, book: _Book) -> _FinancialAnchor:
    return _FinancialAnchor(root.head, book.revision, book.states, book.ledger, book.cash_holds)


def _current_reason(
    root: _Root, book: RiskBook, active: _GuardActive
) -> PaperGuardUnavailableReason | None:
    current = root.books[book]
    virtual = cast("_OwnedVirtual", current.virtual)
    configuration = virtual.config
    if type(configuration) is _ConfigClosed:
        return PaperGuardUnavailableReason.CONFIG_CLOSED
    association = active.prepared_association
    if (
        type(configuration) is not _ConfigActive
        or configuration is not association.configuration
        or configuration.activation is not association.registration.configuration_activation
    ):
        return PaperGuardUnavailableReason.CONFIG_UNAVAILABLE
    anchor = association.anchor
    if (
        root.head != anchor.head
        or current.revision != anchor.revision
        or current.states is not anchor.states
        or current.ledger is not anchor.ledger
        or current.cash_holds is not anchor.cash_holds
    ):
        return PaperGuardUnavailableReason.FINANCIAL_PREDECESSOR_CHANGED
    return None


def _view(root: _Root, book: RiskBook) -> PaperGuardView:
    state = _state(cast("_OwnedVirtual", root.books[book].virtual))
    previous = _active(state)
    reason = (
        state.reason
        if type(state) is _GuardUnavailable
        else None
        if previous is None
        else _current_reason(root, book, previous)
    )
    availability = (
        PaperGuardAvailability.CLOSED
        if type(state) is _GuardClosed
        else PaperGuardAvailability.ACTIVE
        if type(state) is _GuardActive and reason is None
        else PaperGuardAvailability.UNAVAILABLE
    )
    return PaperGuardView(
        availability=availability,
        reason=reason,
        coordinate=_coordinate(root, book),
        activation=None if previous is None else previous.activation,
        closure=state.closure if type(state) is _GuardClosed else None,
    )


def _owner_storage_preflight(owner: PaperGuardOwner) -> bool:
    if type(owner) is not PaperGuardOwner:
        return False
    namespace = vars(PaperGuardOwner)
    names = (
        "_repository",
        "_book",
        "_shells",
        "_core_guards",
        "_control_guards",
        "_core_check",
        "_dispatch",
        "_load",
        "_binding",
        "_binding_started",
        "_attempted",
        "_attempt_token",
        "_prepared",
        "__getattribute__",
        "__getattr__",
        "__setattr__",
        "__delattr__",
    )
    return all(name not in namespace for name in names)


def _hold_owner_core[Result, **P](
    method: Callable[Concatenate[PaperGuardOwner, Callable[[_CoreGuards], bool], P], Result],
) -> Callable[Concatenate[PaperGuardOwner, P], Result]:
    original_core, original_preflight = _core_current, _owner_storage_preflight

    def invoke(owner: PaperGuardOwner, /, *args: P.args, **kwargs: P.kwargs) -> Result:
        if not original_preflight(owner):
            raise PaperGuardUnavailable("initial guard owner native storage changed")
        return method(owner, original_core, *args, **kwargs)

    return invoke


class PaperGuardOwner:
    """Fixed one-shot local guard owner; obtain it from the original repository."""

    def __init__(self, repository: MemoryRiskRepository, book: RiskBook) -> None:
        if (
            type(self) is not PaperGuardOwner
            or type(repository) is not MemoryRiskRepository
            or hasattr(repository, "_paper_guards")
            or hasattr(self, "_repository")
        ):
            raise TypeError("the repository constructs its fixed initial guard owners")
        if (
            type(book) is not RiskBook
            or book not in (RiskBook.PAPER, RiskBook.SIMULATION)
            or book not in repository._virtual_accounts
        ):
            raise TypeError("initial guard requires the actual configured virtual owner")
        if not _core_current(_POSITIVE_IMPORT_GUARDS):
            raise PaperGuardUnavailable("initial guard original composition changed")
        self._repository = repository
        self._book = book
        self._dispatch = _GUARD_DISPATCH_NATIVE
        self._shells = _Shells(
            _Root, _Book, _OwnedVirtual, self._dispatch, _HISTORICAL_COPIES_NATIVE
        )
        self._core_guards = _capture_core_guards(self._shells, positive=True)
        self._control_guards = _capture_core_guards(self._shells, positive=False)
        self._core_check = self._dispatch.core
        self._load: _NativePaperGuardLoad | None = None
        self._binding: _NativeBinding | None = None
        self._binding_started = False
        self._attempted = False
        self._attempt_token: object | None = None
        self._prepared: _Prepared | None = None

    def _registered_in(self, root: _Root) -> bool:
        if type(root) is not self._shells.root or self._load is None:
            return False
        book = root.books.get(self._book)
        return (
            book is not None
            and type(book.virtual) is self._shells.virtual
            and _state(book.virtual).registration is self._load
        )

    @_hold_owner_core
    def _register_native(
        self, core: Callable[[_CoreGuards], bool], load: _NativePaperGuardLoad
    ) -> None:
        repository, guards = self._repository, self._core_guards
        with repository._publication:
            if not core(guards) or self._binding_started or self._load is not None:
                raise PaperGuardUnavailable("initial guard native registration is one-shot")
            self._binding_started = True
            base = repository._root
            current = base.books[self._book]
            virtual = current.virtual
            if (
                type(virtual) is not self._shells.virtual
                or _state(virtual).registration is not None
            ):
                raise PaperGuardUnavailable("initial guard requires unregistered owned genesis")
        binding = _checked_load(load)
        _native_validate(binding)
        if (
            load.genesis is not virtual.receipt
            or load.configuration_load is not virtual.config.registration
            or load.clock is not repository._clock_controller._clock
            or load.risk_selection.book is not self._book
        ):
            raise PaperGuardUnavailable("initial guard source belongs to another original owner")
        if type(binding.clock) is SystemClock:
            if (
                type(virtual.config) is not _ConfigActive
                or load.configuration_activation is not virtual.config.activation
                or binding.profile is None
            ):
                raise PaperGuardUnavailable(
                    "supported initial guard requires actual private active configuration"
                )
            reason = PaperGuardUnavailableReason.NOT_ACTIVATED
        else:
            if (
                type(virtual.config) is not _ConfigUnavailable
                or virtual.config.reason is not PaperConfigUnavailableReason.UNSUPPORTED_CLOCK
                or load.configuration_activation is not None
                or binding.profile is not None
            ):
                raise PaperGuardUnavailable(
                    "unsupported guard must retain genuine unavailable configuration"
                )
            reason = PaperGuardUnavailableReason.UNSUPPORTED_CLOCK
        candidate = _install_state(
            self._shells, base, self._book, _GuardUnavailable(reason, load), _slots(base)
        )
        _native_validate(binding)
        with repository._publication:
            if not core(guards) or repository._root is not base or not _binding_current(binding):
                raise PaperGuardUnavailable("initial guard registration is stale")
            self._load, self._binding = load, binding
            repository._root = candidate

    @_hold_owner_core
    def capture(self, core: Callable[[_CoreGuards], bool]) -> PaperGuardView:
        if not core(self._control_guards):
            raise PaperGuardUnavailable("initial guard control constructors changed")
        root = self._repository._capture_root()
        if not self._shells.dispatch.registered(self, root):
            raise PaperGuardUnavailable("initial guard has no actual native registration")
        return self._shells.copies.view(_view(root, self._book))

    @_hold_owner_core
    def ceilings(self, core: Callable[[_CoreGuards], bool]) -> CeilingView:
        if not core(self._control_guards):
            raise PaperGuardUnavailable("initial guard control constructors changed")
        root = self._repository._capture_root()
        if not self._shells.dispatch.registered(self, root):
            raise PaperGuardUnavailable("initial guard has no native ceiling source")
        view = _view(root, self._book)
        if view.availability is not PaperGuardAvailability.ACTIVE or view.activation is None:
            raise PaperGuardUnavailable("initial guard ceiling source is unavailable")
        return cast(
            "CeilingView", self._shells.copies.raw(view.activation.payload.profile.ceilings)
        )

    @_hold_owner_core
    def facts(self, core: Callable[[_CoreGuards], bool]) -> GuardFacts:
        if not core(self._control_guards):
            raise PaperGuardUnavailable("initial guard control constructors changed")
        root = self._repository._capture_root()
        if not self._shells.dispatch.registered(self, root):
            raise PaperGuardUnavailable("initial guard has no native facts source")
        view = _view(root, self._book)
        if view.availability is not PaperGuardAvailability.ACTIVE or view.activation is None:
            raise PaperGuardUnavailable("initial guard facts source is unavailable")
        return cast("GuardFacts", self._shells.copies.raw(view.activation.payload.facts))

    @_hold_owner_core
    def close(
        self, core: Callable[[_CoreGuards], bool], reason: PaperGuardCloseReason
    ) -> PaperGuardView:
        if type(reason) is not PaperGuardCloseReason:
            raise TypeError("initial guard closure needs its original exact native reason")
        repository, guards = self._repository, self._control_guards
        with repository._publication:
            if not core(guards):
                raise PaperGuardUnavailable("initial guard control constructors changed")
            root = repository._root
            if not self._shells.dispatch.registered(self, root):
                raise PaperGuardUnavailable("initial guard closure requires native registration")
            state = _state(cast("_OwnedVirtual", root.books[self._book].virtual))
            if type(state) is not _GuardClosed:
                registration = cast("_NativePaperGuardLoad", state.registration)
                closed = _GuardClosed(
                    registration,
                    _active(state),
                    PaperGuardClosure(reason=reason, coordinate=_coordinate(root, self._book)),
                )
                root = _install_state(self._shells, root, self._book, closed, _slots(root))
                repository._root = root
        return self._shells.copies.view(_view(root, self._book))

    def reload(self, *args: object, **kwargs: object) -> PaperGuardReloadStatus:
        return PaperGuardReloadStatus.UNSUPPORTED

    @_hold_owner_core
    def _prepare(
        self,
        core: Callable[[_CoreGuards], bool],
        root: _Root,
        current: _Book,
        virtual: _OwnedVirtual,
        load: _NativePaperGuardLoad,
        token: object,
    ) -> _Prepared:
        binding = self._binding
        if binding is None or not core(self._core_guards):
            raise PaperGuardUnavailable("initial guard native composition changed")
        _native_validate(binding)
        profile = binding.profile
        configuration = virtual.config
        if (
            type(binding.clock) is not SystemClock
            or profile is None
            or type(configuration) is not _ConfigActive
            or load.configuration_activation is not configuration.activation
            or load.genesis is not virtual.receipt
        ):
            raise PaperGuardUnavailable("initial guard has no supported original positive source")
        facts, origin = _PAPER_GUARD_SNAPSHOT(
            virtual.receipt.genesis.paper_account,
            profile.ceilings,
            profile.steps,
            profile.canary,
            canary_source=profile.canary_source,
            canary_other_venues=profile.canary_other_venues,
        )
        payload = PaperGuardActivationPayload(
            genesis=virtual.receipt,
            configuration=configuration.activation,
            profile=profile,
            facts=facts,
            origin=origin,
        )
        private = _copy_guard_activation_payload(payload)
        public = _copy_guard_activation_payload(payload)
        if not core(self._core_guards) or not _binding_current(binding):
            raise PaperGuardUnavailable(
                "initial guard original evidence changed during preparation"
            )
        return _Prepared(
            _PreparedAssociation(
                root,
                current,
                virtual,
                configuration,
                load,
                binding,
                _financial_anchor(root, current),
            ),
            token,
            private,
            public,
            _coordinate(root, self._book),
            _slots(root),
        )

    def _historical_result(
        self,
        root: _Root,
        status: PaperGuardInitialStatus,
        activation: PaperGuardActivation | None,
        reason: PaperGuardUnavailableReason | None,
    ) -> PaperGuardInitialResult:
        return PaperGuardInitialResult(
            status=status,
            activation=None if activation is None else self._shells.copies.activation(activation),
            coordinate=_coordinate(root, self._book),
            reason=reason,
        )

    @_hold_owner_core
    def _retire(self, core: Callable[[_CoreGuards], bool], token: object) -> None:
        repository = self._repository
        with repository._publication:
            if not core(self._control_guards) or self._attempt_token is not token:
                return
            root = repository._root
            if not self._shells.dispatch.registered(self, root):
                return
            state = _state(cast("_OwnedVirtual", root.books[self._book].virtual))
            if (
                type(state) is _GuardUnavailable
                and state.reason is not PaperGuardUnavailableReason.UNSUPPORTED_CLOCK
            ):
                failed = _GuardUnavailable(
                    PaperGuardUnavailableReason.ATTEMPT_FAILED, state.registration
                )
                repository._root = _install_state(
                    self._shells, root, self._book, failed, _slots(root)
                )

    @_hold_owner_core
    def _activate_initial_native(
        self, core: Callable[[_CoreGuards], bool]
    ) -> PaperGuardInitialResult:
        repository = self._repository
        with repository._publication:
            if not core(self._control_guards):
                raise PaperGuardUnavailable("initial guard control constructors changed")
            dispatch = self._shells.dispatch
            root = repository._root
            if not dispatch.registered(self, root):
                raise PaperGuardUnavailable("initial guard activation requires native registration")
            state = _state(cast("_OwnedVirtual", root.books[self._book].virtual))
            historical = _active(state)
            if historical is not None:
                status, activation, reason = (
                    PaperGuardInitialStatus.ORIGINAL_DUPLICATE,
                    historical.activation,
                    _current_reason(root, self._book, historical),
                )
            elif type(state) is _GuardClosed:
                status, activation, reason = PaperGuardInitialStatus.CLOSED, None, None
            elif state.reason is PaperGuardUnavailableReason.UNSUPPORTED_CLOCK or self._attempted:
                status, activation, reason = PaperGuardInitialStatus.UNAVAILABLE, None, state.reason
            else:
                status, activation, reason = None, None, None
                self._attempted = True
                token = object()
                self._attempt_token = token
        if status is not None:
            return dispatch.historical(self, root, status, activation, reason)
        binding, guards = self._binding, self._core_guards
        try:
            if (
                not core(guards)
                or self._dispatch is not dispatch
                or binding is None
                or not _binding_current(binding)
            ):
                raise PaperGuardUnavailable("initial guard original dispatch changed")
            prepared = _prepare_guard_activation(self)
            if (
                not core(guards)
                or self._dispatch is not dispatch
                or self._binding is not binding
                or not _binding_current(binding)
            ):
                raise PaperGuardUnavailable(
                    "initial guard original dispatch changed during preparation"
                )
            return dispatch.publish(self, prepared)
        finally:
            dispatch.retire(self, token)

    @_hold_owner_core
    def _publish_initial(
        self, core: Callable[[_CoreGuards], bool], prepared: _Prepared
    ) -> PaperGuardInitialResult:
        repository = self._repository
        association = prepared.association
        dispatch = self._shells.dispatch
        with repository._publication:
            if not core(self._core_guards):
                raise PaperGuardUnavailable("initial guard original constructors changed")
            root = repository._root
            virtual = cast("_OwnedVirtual", root.books[self._book].virtual)
            state = _state(virtual)
            historical = _active(state)
            if historical is not None:
                status, activation, reason = (
                    PaperGuardInitialStatus.ORIGINAL_DUPLICATE,
                    historical.activation,
                    _current_reason(root, self._book, historical),
                )
            elif type(state) is _GuardClosed:
                status, activation, reason = PaperGuardInitialStatus.CLOSED, None, None
            elif (
                root is not association.base
                or root.books[self._book] is not association.book
                or virtual is not association.virtual
                or virtual.config is not association.configuration
                or state.registration is not association.registration
                or self._binding is not association.binding
                or self._attempt_token is not prepared.token
                or self._prepared is not prepared
            ):
                status, activation, reason = (
                    PaperGuardInitialStatus.STALE,
                    None,
                    PaperGuardUnavailableReason.ATTEMPT_FAILED,
                )
            elif not _binding_current(association.binding):
                status, activation, reason = (
                    PaperGuardInitialStatus.UNAVAILABLE,
                    None,
                    PaperGuardUnavailableReason.SOURCE_CHANGED,
                )
            else:
                private_coordinate = _coordinate(root, self._book)
                public_coordinate = _coordinate(root, self._book)
                private = PaperGuardActivation(
                    payload=prepared.private_payload, coordinate=private_coordinate
                )
                public = PaperGuardActivation(
                    payload=prepared.public_payload, coordinate=public_coordinate
                )
                returned = PaperGuardInitialResult(
                    status=PaperGuardInitialStatus.INSTALLED,
                    activation=public,
                    coordinate=prepared.coordinate,
                    reason=None,
                )
                active = _GuardActive(association.registration, private, association)
                candidate = _install_state(self._shells, root, self._book, active, prepared.slots)
                repository._root = candidate
                return returned
        return dispatch.historical(self, root, status, activation, reason)


def _make_prepare_guard_activation() -> Callable[[PaperGuardOwner], _Prepared]:
    dispatch, check, preflight, binding_current = (
        _GUARD_DISPATCH_NATIVE,
        _core_current,
        _owner_storage_preflight,
        _binding_current,
    )

    def prepare(owner: PaperGuardOwner) -> _Prepared:
        if not preflight(owner) or not check(owner._core_guards):
            raise PaperGuardUnavailable("initial guard preparation native storage changed")
        binding = owner._binding
        if owner._dispatch is not dispatch or binding is None or not binding_current(binding):
            raise PaperGuardUnavailable("initial guard preparation native binding changed")
        repository = owner._repository
        root = repository._capture_root()
        current = root.books[owner._book]
        virtual = current.virtual
        load, token = owner._load, owner._attempt_token
        if (
            type(virtual) is not _OwnedVirtual
            or load is None
            or token is None
            or not dispatch.registered(owner, root)
        ):
            raise PaperGuardUnavailable("initial guard preparation has no owned registration")
        prepared = dispatch.prepare(owner, root, current, virtual, load, token)
        owner._prepared = prepared
        return prepared

    return prepare


_GUARD_DISPATCH_NATIVE = _GuardDispatch(
    prepare=vars(PaperGuardOwner)["_prepare"],
    publish=vars(PaperGuardOwner)["_publish_initial"],
    historical=vars(PaperGuardOwner)["_historical_result"],
    retire=vars(PaperGuardOwner)["_retire"],
    registered=vars(PaperGuardOwner)["_registered_in"],
    core=_core_current,
)
_prepare_guard_activation = _make_prepare_guard_activation()


_MODEL_SOURCE_NAMES = (
    "_storage",
    "_text",
    "_integer",
    "_tuple",
    "_book",
    "_actor_kind",
    "_none",
    "_origin_source",
    "_default_kind",
    "_risk_decimal",
    "_risk_enum_tuple",
    "_risk_field_kind",
    "_risk_key_shape",
    "_risk_value",
    "_risk_model_storage",
    "_risk_limit_values",
    "_risk_method_values",
    "_same_risk_scalar",
    "_same_risk_objects",
    "_same_risk_native",
    "_risk_control_values",
    "_risk_controls_from_values",
    "_risk_default_matches",
    "copy_paper_risk_row",
    "copy_paper_risk_key_origin",
    "copy_paper_risk_controls",
    "copy_paper_risk_selection",
    "same_paper_risk_selection",
    "_clone_retained_risk_model",
    "_copy_retained_paper_risk_selection",
    "_make_retained_enum_copier",
    "_make_retained_family_copier",
    "_make_retained_leaf_copier",
    "_make_retained_model_cloner",
    "_make_retained_paper_risk_copier",
    "_BASE_MODEL_DICT_DESCRIPTOR",
    "_LIMIT_FROM_VALUES",
    "_METHOD_FROM_VALUES",
    "_LIMIT_MODEL_FIELDS",
    "_METHOD_MODEL_FIELDS",
    "_FAMILY_MODEL_FIELDS",
    "_LIMIT_INTEGER_FIELDS",
    "_METHOD_INTEGER_FIELDS",
    "_RISK_DURATION_FIELDS",
    "_MAX_JSON_INTEGER",
    "PAPER_RISK_CONTROL_KEYS",
    "PAPER_RISK_KEYS",
    "LIMIT_KEYS",
    "METHOD_KEYS",
    "SCALAR_LIMIT_FIELDS",
    "LIMIT_PREFIX",
    "FAMILY_LIMIT_NAMES",
    "LIMIT_FAMILIES",
    "NS_PER_MS",
    "NS_PER_S",
    "Decimal",
    "isfinite",
    "cast",
    "fields",
    "is_dataclass",
    "family_key",
    "GetSetDescriptorType",
    "BaseModel",
    "Timeframe",
    "ContractFamily",
    "MarginType",
    "DrawdownAction",
    "FamilyLimits",
    "LimitSetStatus",
    "RiskLimitSet",
    "RiskMethod",
    "RiskBook",
    "PaperRiskSelection",
    "PaperRiskControls",
    "PaperRiskKeyOrigin",
    "PaperRiskRowOrigin",
    "MemberDescriptorType",
    "_MODEL_ALLOCATOR",
    "_BASE_MODEL_FIELDS_SET_DESCRIPTOR",
    "_BASE_MODEL_EXTRA_DESCRIPTOR",
    "_BASE_MODEL_PRIVATE_DESCRIPTOR",
)
_GR1_SOURCE_NAMES = (
    "B3Steps",
    "CanaryFacts",
    "CanaryOtherVenues",
    "CanarySource",
    "CeilingKey",
    "CeilingView",
    "Decimal",
    "FenceLeg",
    "Fraction",
    "GlobalSteps",
    "GuardFacts",
    "GuardOrigin",
    "GuardSource",
    "Mapping",
    "MappingProxyType",
    "PaperAccount",
    "PaperPendingEntry",
    "PaperPool",
    "PaperPosition",
    "PaperSteps",
    "PaperVenueAccount",
    "PermissionState",
    "PositionDirection",
    "PositionFact",
    "RegisteredAuthority",
    "RiskBook",
    "StepsPending",
    "StrEnum",
    "VenueGuardFacts",
    "VenueId",
    "VenueSteps",
    "VenueSwitch",
    "VenueSwitchState",
    "_EXACT",
    "_MONEY_QUANTUM",
    "_NS_PER_SECOND",
    "_PaperAmounts",
    "_TWO",
    "_boolean",
    "_ceiling_fraction",
    "_coin_pool_k",
    "_decimal",
    "_integer",
    "_label",
    "_money",
    "_next_funding",
    "_nonnegative",
    "_paper_amounts",
    "_paper_collateral_stop",
    "_paper_projection",
    "_paper_venue_facts",
    "_pending_n",
    "_pending_w",
    "_positive",
    "_records",
    "_require_type",
    "_share",
    "_side",
    "content_hash",
    "dataclass",
    "field",
    "fields",
    "is_dataclass",
    "math",
    "paper_guard_facts",
    "replace",
    "paper_guard_snapshot",
)


def _capture_source_guards() -> _CoreGuards:
    guards: list[tuple[dict[str, object] | MappingProxyType[str, object], str, object]] = []
    for module, names in (
        (_config_module, _MODEL_SOURCE_NAMES),
        (_ceilings_module, _GR1_SOURCE_NAMES),
    ):
        namespace = vars(module)
        guards.extend((namespace, name, namespace[name]) for name in names)
    for kind in (
        *_RETAINED_WIRE_RECORDS,
        PaperSteps,
        PaperAccount,
        _ceilings_module.PaperPool,
        _ceilings_module.PaperVenueAccount,
        cast("type[object]", vars(_ceilings_module)["_PaperAmounts"]),
    ):
        guards.extend(_class_guards(kind))
    for kind in (
        RiskLimitSet,
        FamilyLimits,
        RiskMethod,
        GuardOrigin,
        cast("type[BaseModel]", vars(_limits_module)["_Limits"]),
        cast("type[BaseModel]", vars(_inputs_module)["_Input"]),
        BaseModel,
    ):
        guards.extend(
            _class_guards(
                kind,
                (
                    "model_validate",
                    "model_construct",
                    "model_config",
                    "__pydantic_validator__",
                    *kind.model_fields,
                ),
            )
        )
    for kind in (RiskBook, VenueId, CeilingKey, ContractFamily, MarginMode, CanarySource):
        guards.extend(_class_guards(kind, ("value",)))
    for namespace, names in (
        (
            vars(_records_module),
            ("content_hash", "plain", "_plain_object", "decimal_text", "canonical_sha256"),
        ),
        (vars(_clock_module), ("SystemClock", "ClockBracketRead", "time")),
        (vars(_clock_module.time), ("monotonic_ns", "time_ns")),
    ):
        guards.extend((namespace, name, namespace[name]) for name in names)
    guards.extend(_class_guards(SystemClock, ("read_bracket",)))
    guards.extend(_class_guards(ClockBracketRead))
    return tuple(guards)


_PROFILE_SOURCE_GUARDS = _capture_source_guards()
_build_initial_profile = _make_profile_builder()
_HISTORICAL_COPIES_NATIVE = _HistoricalCopies(_RAW_COPY, _copy_guard_view, _copy_guard_activation)


def _capture_import_guards(*, positive: bool) -> _CoreGuards:
    kinds: tuple[type[object], ...] = (
        PaperGuardCoordinate,
        PaperGuardClosure,
        PaperGuardView,
        PaperGuardInitialResult,
        _GuardUnavailable,
        _GuardActive,
        _GuardClosed,
        _FinancialAnchor,
        _PreparedAssociation,
        _GuardDispatch,
        _Shells,
        _HistoricalCopies,
        PaperGuardOwner,
        RiskBook,
        VenueId,
        ContractFamily,
        CeilingKey,
        MarginMode,
    )
    if positive:
        kinds += (
            PaperGuardEvent,
            PaperGuardProfile,
            PaperGuardActivationPayload,
            PaperGuardActivation,
            _NativeGuardCompositionSeal,
            _NativePaperGuardLoad,
            _NativeBinding,
            _NativeIdentityLink,
            _NativeStorage,
            _GuardSlot,
            _GuardMap,
            _Prepared,
        )
    rows: list[tuple[dict[str, object] | MappingProxyType[str, object], str, object]] = []
    for kind in kinds:
        extra: tuple[str, ...] = ()
        if kind is PaperGuardOwner:
            extra = _GUARD_OWNER_FIELDS
            if positive:
                extra += (
                    "_registered_in",
                    "_register_native",
                    "_activate_initial_native",
                    "_prepare",
                    "_publish_initial",
                    "_historical_result",
                    "_retire",
                    "capture",
                    "close",
                    "ceilings",
                    "facts",
                )
        rows.extend(_class_guards(kind, extra))
    common = (
        "_NATIVE_ABSENT",
        "cast",
        "MappingProxyType",
        "_BOOKS",
        "_state",
        "_active",
        "_coordinate",
        "_slots",
        "_install_state",
        "_current_reason",
        "_view",
        "_FinancialAnchor",
        "PaperGuardCoordinate",
        "PaperGuardClosure",
        "PaperGuardView",
        "PaperGuardInitialResult",
        "PaperGuardAvailability",
        "PaperGuardUnavailableReason",
        "PaperGuardInitialStatus",
        "PaperGuardCloseReason",
        "_GuardUnavailable",
        "_GuardActive",
        "_GuardClosed",
        "_GuardDispatch",
        "_HistoricalCopies",
        "_Shells",
        "PaperGuardOwner",
    )
    extra_names = (
        (
            "_GUARD_DISPATCH_NATIVE",
            "_NativeGuardCompositionSeal",
            "_NativePaperGuardLoad",
            "_NativeBinding",
            "_NativeIdentityLink",
            "_NativeStorage",
            "_GuardSlot",
            "_GuardMap",
            "_Prepared",
            "_PreparedAssociation",
            "_checked_composition",
            "_native_composition_descriptor",
            "_checked_load",
            "_binding_current",
            "_native_validate",
            "_record",
            "_capture_profile",
            "_financial_anchor",
            "_prepare_guard_activation",
            "_copy_guard_activation_payload",
            "_LOAD_FIELDS",
            "_LOAD_DESCRIPTORS",
            "_PAPER_GUARD_SNAPSHOT",
            "_PROFILE_SOURCE_GUARDS",
        )
        if positive
        else ()
    )
    namespace = globals()
    rows.extend((namespace, name, namespace[name]) for name in (*common, *extra_names))
    if positive:
        rows.extend(_PROFILE_SOURCE_GUARDS)
    return tuple(rows)


_CONTROL_IMPORT_GUARDS = _capture_import_guards(positive=False)
_POSITIVE_IMPORT_GUARDS = _capture_import_guards(positive=True)
