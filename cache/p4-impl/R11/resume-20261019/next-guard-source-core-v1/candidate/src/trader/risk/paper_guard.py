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
from types import FunctionType, GetSetDescriptorType, MappingProxyType, MemberDescriptorType, MethodType, ModuleType
from typing import TYPE_CHECKING, Concatenate, Literal, cast

from pydantic import BaseModel

from trader.risk.memory_store import AdmissionStamp, MemoryRiskRepository, _Book, _Root
from trader.risk.paper_config import _ConfigActive, _ConfigClosed, _ConfigUnavailable, _NativeIdentityLink, _NativePaperConfigLoad, _NativeStorage
from trader.risk.virtual_account import VirtualGenesisReceipt, _OwnedVirtual
from trader_domain import clock as _clock_module
from trader_domain import guard_wire as _wire_module
from trader_domain import paper_config as _config_module
from trader_domain import risk_ceilings as _ceilings_module
from trader_domain import virtual_account as _virtual_module
from trader_domain.clock import ClockBracketRead, ClockOffsetPolicy, SystemClock
from trader_domain.contract_family import ContractFamily
from trader_domain.guard_wire import BandToleranceRule, B3Steps, CanaryFacts, CeilingKey, CeilingView, GlobalSteps, GuardFacts, LiquidityLimits, MarginMode, StepsPending, VenueSteps
from trader_domain.paper_config import PaperConfigActivation, PaperConfigUnavailableReason, PaperRiskSelection, copy_paper_risk_selection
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
_GUARD_OWNER_FIELDS = ("_repository", "_book", "_shells", "_core_guards", "_control_guards", "_core_check", "_dispatch", "_load", "_binding", "_binding_started", "_attempted", "_attempt_token", "_prepared")


class PaperGuardUnavailable(GuardUnavailable):  # noqa: N818 - adopted source API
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


def _native_composition_descriptor(producer_type: type[object], validate: FunctionType) -> GetSetDescriptorType:
    module_name = "trader.admin.ctl.virtual_account"
    module = sys.modules.get(module_name)
    if (type(producer_type) is not type or type(validate) is not FunctionType or type(module) is not ModuleType or producer_type.__module__ != module_name or validate.__module__ != module_name or validate.__globals__ is not vars(module) or vars(module).get("_NativePaperConfiguration") is not producer_type or vars(producer_type).get("validate_guard") is not validate):
        raise TypeError("guard composition requires its original canonical native producer")
    descriptor = vars(producer_type).get("__dict__")
    if type(descriptor) is not GetSetDescriptorType:
        raise TypeError("guard producer requires its builtin dictionary descriptor")
    return descriptor


def _make_native_guard_composition(producer_type: type[object], validate: FunctionType) -> _NativeGuardCompositionSeal:
    """Return immutable composition metadata; no module state or registration changes."""
    return _NativeGuardCompositionSeal(producer_type=producer_type, validate=validate, dict_descriptor=_native_composition_descriptor(producer_type, validate))


def _checked_composition(load: _NativePaperGuardLoad) -> _NativeGuardCompositionSeal:
    seal = load.composition
    if type(seal) is not _NativeGuardCompositionSeal:
        raise TypeError("guard composition requires its exact original immutable seal")
    descriptor = _native_composition_descriptor(seal.producer_type, seal.validate)
    module = sys.modules.get("trader.admin.ctl.virtual_account")
    if type(module) is not ModuleType or vars(module).get("_NATIVE_GUARD_COMPOSITION") is not seal or seal.dict_descriptor is not descriptor:
        raise TypeError("guard composition is not the canonical immutable native constant")
    return seal


def _make_profile_builder() -> Callable[[PaperRiskSelection, RiskBook, SystemClock], PaperGuardProfile]:
    """Capture the finite original builder call chain before native callbacks."""
    copy_selection, read, make_hash = copy_paper_risk_selection, _READ_BRACKET, content_hash
    profile_kind, event_kind, ceiling_kind = PaperGuardProfile, PaperGuardEvent, CeilingView
    liquidity_kind, rule_kind, steps_kind = LiquidityLimits, BandToleranceRule, PaperSteps
    venue_steps, global_steps, pending_steps, b3_steps = VenueSteps, GlobalSteps, StepsPending, B3Steps
    decimal, proxy, clock_kind = Decimal, MappingProxyType, SystemClock
    domain, basis = _PROFILE_DOMAIN, _EVENT_BASIS
    families = (ContractFamily.CRYPTO_PERPETUAL, ContractFamily.QUARTERLY_DELIVERY, ContractFamily.TRADIFI_PERPETUAL, ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY)
    family_tokens = ("CRYPTO_PERPETUAL", "QUARTERLY_DELIVERY", "TRADIFI_PERPETUAL", "COIN_M_PERPETUAL", "COIN_M_DELIVERY")
    cap_keys = (CeilingKey.RISK_PER_TRADE, CeilingKey.DAILY_LOSS, CeilingKey.DRAWDOWN_FLATTEN, CeilingKey.DRAWDOWN_REST_S, CeilingKey.TOTAL_LOSS, CeilingKey.LEVERAGE, CeilingKey.LIQ_BUFFER_MULT, CeilingKey.FAST_DAILY_LOSS, CeilingKey.OPEN_POSITIONS, CeilingKey.MARGIN_MODE)
    cap_tokens = ("RISK_PER_TRADE", "DAILY_LOSS", "DRAWDOWN_FLATTEN", "DRAWDOWN_REST_S", "TOTAL_LOSS", "LEVERAGE", "LIQ_BUFFER_MULT", "FAST_DAILY_LOSS", "OPEN_POSITIONS", "MARGIN_MODE")
    paper, simulation, venue, isolated, unavailable = RiskBook.PAPER, RiskBook.SIMULATION, VenueId.BINANCE, MarginMode.ISOLATED, CanarySource.UNAVAILABLE

    def build(selection: PaperRiskSelection, book: RiskBook, clock: SystemClock) -> PaperGuardProfile:
        if type(clock) is not clock_kind or book not in (paper, simulation):
            raise PaperGuardUnavailable("initial local profile needs its original supported clock/book")
        selected = copy_selection(selection)
        if selected.book is not book:
            raise ValueError("initial profile selected another book")
        configured = selected.configured_limits
        reading = read(clock)
        event = event_kind(monotonic_before_ns=reading.monotonic_before_ns, host_utc_ns=reading.host_utc_ns, monotonic_after_ns=reading.monotonic_after_ns, basis=basis)
        values: tuple[Decimal | MarginMode, ...] = (decimal(".10"), decimal(".20"), decimal(".25"), decimal(86400), decimal(".40"), decimal(50), decimal(3), decimal(".10"), decimal(10), isolated)
        caps = proxy(dict(zip(cap_keys, values, strict=True)))
        spreads = proxy({entry.family: decimal(entry.max_spread_bps.as_tuple()) for entry in configured.families})
        slippage = proxy(dict(zip(families, (decimal(15), decimal(25), decimal(30), decimal(20), decimal(20)), strict=True)))
        allowed = tuple(configured.allowed_families)
        liquidity = liquidity_kind(min_quote_volume_24h=decimal(configured.min_quote_volume_24h.as_tuple()), max_notional_share_of_volume_24h=decimal(configured.max_notional_share_of_volume_24h.as_tuple()), new_listing_cooldown_hours=configured.new_listing_cooldown_hours, max_spread_bps=spreads)
        rule = rule_kind(min_bps=decimal(5), min_ticks=2)
        logical = {"domain": domain, "book": "PAPER" if book is paper else "SIMULATION", "venues": ("BINANCE",), "values": dict(zip(cap_tokens, (*values[:-1], "ISOLATED"), strict=True)), "liquidity": {"min_quote_volume_24h": liquidity.min_quote_volume_24h, "max_notional_share_of_volume_24h": liquidity.max_notional_share_of_volume_24h, "new_listing_cooldown_hours": liquidity.new_listing_cooldown_hours, "max_spread_bps": {token: spreads[family] for family, token in zip(families, family_tokens, strict=True)}}, "max_slippage_bps": {token: slippage[family] for family, token in zip(families, family_tokens, strict=True)}, "allowed_families": tuple(token for family, token in zip(families, family_tokens, strict=True) if family in allowed), "gap_budget_on": True, "f_v": {"BINANCE": decimal(".0006")}, "slippage_allowance": decimal(".002"), "m_min": decimal(".005"), "band_tol_bps": {"min_bps": rule.min_bps, "min_ticks": rule.min_ticks}}
        ceilings = ceiling_kind(values=caps, liquidity=liquidity, max_slippage_bps=slippage, allowed_families=allowed, gap_budget_on=True, f_v=proxy({venue: decimal(".0006")}), slippage_allowance=decimal(".002"), m_min=decimal(".005"), band_tol_bps=rule, version=1, sha256=make_hash(logical), as_of_ns=event.host_utc_ns)
        steps = steps_kind(venues=proxy({venue: venue_steps(risk_per_trade=decimal(".005"), daily_loss=decimal(".10"), drawdown=decimal(".15"), last_up_ns=None)}), fast=global_steps(fast=decimal(".02"), last_up_ns=None), pending=proxy({venue: pending_steps(daily=None, drawdown=None)}), b3=proxy({venue: b3_steps(daily_loss=decimal(".10"), drawdown=decimal(".15"))}))
        return profile_kind(ceilings=ceilings, steps=steps, canary=None, canary_source=unavailable, canary_other_venues=None, event=event, hash_domain=domain)

    return build


_build_initial_profile = _make_profile_builder()



def _make_retained_copier() -> Callable[[object], object]:
    """Detach only already validated private graphs through held native storage.

    The finite class list is fixed here, before callbacks. No current constructors,
    model factories, registry, hash, GR1 or clock functions participate in copies.
    """
    record_kinds: tuple[type[object], ...] = (
        PaperGuardCoordinate, PaperGuardEvent, PaperGuardProfile,
        PaperGuardActivationPayload, PaperGuardActivation, PaperGuardClosure,
        PaperGuardView, PaperGuardInitialResult, AdmissionStamp, RiskScope,
        VirtualGenesisReceipt, _virtual_module.VirtualGenesis,
        _virtual_module.VirtualSeedOrigin, PaperAccount, PaperSteps,
        _ceilings_module.PaperVenueAccount, _ceilings_module.PaperPool,
        *_RETAINED_CLOCK_RECORDS, *_RETAINED_CONFIG_RECORDS,
        *_RETAINED_WIRE_RECORDS,
    )
    models: tuple[type[BaseModel], ...] = (
        *_virtual_module._FLAT_MODELS, RiskLimitSet, RiskMethod, FamilyLimits,
        ClockOffsetPolicy, GuardOrigin,
    )
    allocate, descriptor = object.__new__, BaseModel.__dict__["__dict__"]
    metadata = tuple(BaseModel.__dict__[name] for name in (
        "__pydantic_fields_set__", "__pydantic_extra__", "__pydantic_private__",
    ))
    slots = {
        kind: tuple((field.name, cast("MemberDescriptorType", vars(kind)[field.name]))
                    for field in fields(kind))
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
            return proxy({clone(key): clone(item) for key, item in
                          cast("Mapping[object, object]", value).items()})
        if kind in (set, frozenset):
            return kind(clone(item) for item in cast("set[object]", value))
        if kind in slots:
            result = allocate(kind)
            for _, slot in slots[kind]:
                slot.__set__(result, clone(slot.__get__(value, kind)))
            return result
        if kind in model_fields:
            source: object = descriptor.__get__(value, kind)
            if type(source) is not dict or tuple(source) != model_fields[kind]:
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
    _clock_module.ClockBracketRead, _clock_module.OffsetSample,
    _clock_module.OffsetEstimate, _clock_module.OffsetObservation,
    _clock_module.ClockOffsetSnapshot, _clock_module.OffsetBracketObservation,
)
_RETAINED_CONFIG_RECORDS = (
    _config_module.PaperConfigRowOrigin, _config_module.PaperConfigKeyOrigin,
    _config_module.PaperFeeSelection, _config_module.PaperRiskRowOrigin,
    _config_module.PaperRiskKeyOrigin, _config_module.PaperRiskControls,
    _config_module.PaperRiskSelection, _config_module.PaperConfigCoordinate,
    _config_module.PaperConfigActivationPayload, _config_module.PaperConfigFinalTime,
    _config_module.PaperConfigActivation,
)
_RETAINED_WIRE_RECORDS = (
    CeilingView, LiquidityLimits, BandToleranceRule, VenueSteps, StepsPending,
    B3Steps, GlobalSteps, CanaryFacts, GuardFacts, _wire_module.VenueGuardFacts,
    _wire_module.VenueSwitch, _wire_module.PositionFact,
    _wire_module.RegisteredAuthority, _wire_module.HumanResume,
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
    links: tuple[tuple[_NativeIdentityLink, dict[str, object] | MappingProxyType[str, object], str, object], ...]
    storages: tuple[tuple[_NativeStorage, object, type[object], GetSetDescriptorType, dict[str, object]], ...]
    profile_slots: tuple[_GuardSlot, ...]
    profile_maps: tuple[_GuardMap, ...]


@dataclass(frozen=True, slots=True)
class _GuardDispatch:
    prepare: Callable[[PaperGuardOwner, _Root, _Book, _OwnedVirtual, _NativePaperGuardLoad, object], _Prepared]
    publish: Callable[[PaperGuardOwner, _Prepared], PaperGuardInitialResult]
    historical: Callable[[PaperGuardOwner, _Root, PaperGuardInitialStatus, PaperGuardActivation | None, PaperGuardUnavailableReason | None], PaperGuardInitialResult]
    retire: Callable[[PaperGuardOwner, object], None]
    registered: Callable[[PaperGuardOwner, _Root], bool]
    core: Callable[[_CoreGuards], bool]


@dataclass(frozen=True, slots=True)
class _Shells:
    root: type[_Root]
    book: type[_Book]
    virtual: type[_OwnedVirtual]
    dispatch: _GuardDispatch


@dataclass(frozen=True, slots=True)
class _Prepared:
    association: _PreparedAssociation
    token: object
    private_payload: PaperGuardActivationPayload
    public_payload: PaperGuardActivationPayload
    coordinate: PaperGuardCoordinate
    slots: tuple[tuple[RiskBook, _Book], ...]


type _CoreGuards = tuple[tuple[dict[str, object] | MappingProxyType[str, object], str, object], ...]
_LOAD_FIELDS = ("composition", "producer", "invocation", "terminal", "configuration_load", "configuration_activation", "genesis", "risk_selection", "profile", "clock", "validate", "identity_links", "identity_storages")
_LOAD_DESCRIPTORS = tuple(cast("MemberDescriptorType", vars(_NativePaperGuardLoad)[name]) for name in _LOAD_FIELDS)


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


def _capture_profile(profile: PaperGuardProfile | None) -> tuple[tuple[_GuardSlot, ...], tuple[_GuardMap, ...]]:
    """The bounded initial profile only; no histories or donated guard tables."""
    slots: list[_GuardSlot] = []
    maps: list[_GuardMap] = []
    kinds = (PaperGuardProfile, PaperGuardEvent, CeilingView, LiquidityLimits,
             BandToleranceRule, PaperSteps, VenueSteps, StepsPending, B3Steps, GlobalSteps)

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
    if type(load.producer) is not seal.producer_type or type(load.validate) is not MethodType or load.validate.__self__ is not load.producer or load.validate.__func__ is not seal.validate:
        raise TypeError("guard requires its sealed actual native validator")
    storage: object = seal.dict_descriptor.__get__(load.producer, seal.producer_type)
    if type(storage) is not dict or storage.get("_guard_binding") is not load:
        raise TypeError("guard requires the producer-retained exact binding")
    if type(load.identity_links) is not tuple or not load.identity_links or type(load.identity_storages) is not tuple or not load.identity_storages:
        raise TypeError("guard requires fixed original native cutset tuples")
    storages: list[tuple[_NativeStorage, object, type[object], GetSetDescriptorType, dict[str, object]]] = []
    for row in load.identity_storages:
        _record(row, _NativeStorage)
        if type(row.kind) is not type or type(row.descriptor) is not GetSetDescriptorType or type(row.storage) is not dict or row.descriptor.__name__ != "__dict__":
            raise TypeError("guard storage requires its native dictionary descriptor")
        storages.append((row, row.owner, row.kind, row.descriptor, row.storage))
    if sum(owner is load.producer for _, owner, _, _, _ in storages) != 1:
        raise TypeError("guard cutset requires exactly one original producer storage")
    links: list[tuple[_NativeIdentityLink, dict[str, object] | MappingProxyType[str, object], str, object]] = []
    for row in load.identity_links:
        _record(row, _NativeIdentityLink)
        if type(row.storage) not in (dict, MappingProxyType) or type(row.name) is not str:
            raise TypeError("guard native identity links require dictionary/text fields")
        links.append((row, row.storage, row.name, row.expected))
    profile_slots, profile_maps = _capture_profile(load.profile)
    binding = _NativeBinding(load, tuple(descriptor.__get__(load, _NativePaperGuardLoad) for descriptor in _LOAD_DESCRIPTORS), seal, seal.producer_type, seal.validate, seal.dict_descriptor, load.producer, load.clock, load.profile, tuple(links), tuple(storages), profile_slots, profile_maps)
    if not _binding_current(binding):
        raise PaperGuardUnavailable("initial guard binding is not current")
    return binding


def _binding_current(binding: _NativeBinding) -> bool:
    if any(descriptor.__get__(binding.load, _NativePaperGuardLoad) is not expected for descriptor, expected in zip(_LOAD_DESCRIPTORS, binding.values, strict=True)):
        return False
    seal = binding.composition
    if seal.producer_type is not binding.producer_type or seal.validate is not binding.validator or seal.dict_descriptor is not binding.descriptor or type(binding.producer) is not binding.producer_type:
        return False
    raw: object = binding.descriptor.__get__(binding.producer, binding.producer_type)
    if type(raw) is not dict or raw.get("_guard_binding") is not binding.load:
        return False
    for row, owner, kind, descriptor, storage in binding.storages:
        if row.owner is not owner or row.kind is not kind or row.descriptor is not descriptor or row.storage is not storage or type(owner) is not kind or descriptor.__get__(owner, kind) is not storage:
            return False
    for row, storage, name, expected in binding.links:
        if row.storage is not storage or row.name is not name or row.expected is not expected or storage.get(name, _NATIVE_ABSENT) is not expected:
            return False
    for row in binding.profile_slots:
        if type(row.owner) is not row.kind or vars(row.kind).get(row.name) is not row.descriptor or row.descriptor.__get__(row.owner, row.kind) is not row.expected:
            return False
    return all(len(row.owner) == len(row.items) and all(row.owner.get(key, _NATIVE_ABSENT) is expected for key, expected in row.items) for row in binding.profile_maps)


def _native_validate(binding: _NativeBinding) -> None:
    if not _binding_current(binding):
        raise PaperGuardUnavailable("initial guard source cutset changed")
    _checked_composition(binding.load)
    cast("Callable[[object, _NativePaperGuardLoad], None]", binding.validator)(binding.producer, binding.load)
