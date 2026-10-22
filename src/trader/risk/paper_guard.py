"""One original offline guard profile on the same nondurable virtual root.

The local initial source grants no safe-box, signing, ENTRY or LIVE authority.
Public records and hashes carry inspection values, never native completion.

The profile (ceilings, steps, canary) is activated once. Guard facts are not:
every read derives them with the unchanged L0 paper_guard_snapshot over
paper_account_of(the current root) at the owned exchange-corrected clock, and
a commit binds only facts re-derived from the root it replaces (R11, P4 PLAN:1653,
1766, 1774). PAPER may be given the canary block copied from the last safe-box
facts; with none the canary is inactive and the selection notes "guard facts:
PAPER (sbox unavailable)".
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, fields, is_dataclass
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

from trader.risk.memory_store import (
    _BIND_GUARD_COMMIT_OPERATIONS,
    AdmissionStamp,
    MemoryRiskRepository,
    _Book,
    _Root,
)
from trader.risk.paper_config import (
    _NATIVE_ABSENT,
    _ConfigActive,
    _ConfigClosed,
    _ConfigUnavailable,
    _NativeIdentityLink,
    _NativePaperConfigLoad,
    _NativeStorage,
    _risk_slots_current,
    _RiskSlotSnapshot,
)
from trader.risk.virtual_account import (
    VirtualGenesisReceipt,
    VirtualGenesisUnavailable,
    _corrected_point,
    _OwnedVirtual,
)
from trader_domain import clock as _clock_module
from trader_domain import guard_wire as _wire_module
from trader_domain import paper_config as _config_module
from trader_domain import risk_ceilings as _ceilings_module
from trader_domain import virtual_account as _virtual_module
from trader_domain.clock import ClockOffsetPolicy, SystemClock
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
from trader_domain.virtual_account import VirtualStaticPosition, paper_account_of

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader_domain.clock import Clock

_READ_BRACKET = SystemClock.read_bracket
_PAPER_GUARD_SNAPSHOT = paper_guard_snapshot
_PAPER_ACCOUNT_OF = paper_account_of
_BOOKS = (RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER, RiskBook.LIVE)
_PROFILE_DOMAIN: Literal["trader.paper.offline-ceiling-profile/v1"] = (
    "trader.paper.offline-ceiling-profile/v1"
)
_EVENT_BASIS: Literal["HOST_UTC_LOCAL_PROFILE_CREATION"] = "HOST_UTC_LOCAL_PROFILE_CREATION"
_GUARD_OWNER_FIELDS = (
    "_repository",
    "_book",
    "_shells",
    "_core_guards",
    "_control_guards",
    "_dispatch",
    "_load",
    "_binding",
    "_binding_started",
    "_attempted",
    "_attempt_token",
    "_prepared",
    "_commit_source",
    "_static_positions",
)


class PaperGuardUnavailable(GuardUnavailable):
    """The finite local initial guard source has no current usable view."""


class PaperGuardAvailability(StrEnum):
    ACTIVE = "ACTIVE"
    UNAVAILABLE = "UNAVAILABLE"
    CLOSED = "CLOSED"


class PaperGuardUnavailableReason(StrEnum):
    """Why the activated source is unusable.

    FINANCIAL_PREDECESSOR_CHANGED is retained for the append-only name list; since
    R11 a financial commit no longer closes the source (facts are re-derived per root).
    """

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
    producer_type: type[object], validate: object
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
    canonical: object = (
        None if type(module) is not ModuleType else vars(module).get("_NATIVE_GUARD_COMPOSITION")
    )
    if (
        type(module) is not ModuleType
        or canonical is not seal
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
    copy_decimal = _COPY_DECIMAL
    domain, basis = _PROFILE_DOMAIN, _EVENT_BASIS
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
        if type(clock) is not clock_kind or book not in (paper, simulation):
            raise PaperGuardUnavailable(
                "initial local profile needs its original supported clock/book"
            )
        selected = copy_selection(selection)
        if selected.book is not book:
            raise ValueError("initial profile selected another book")
        configured = selected.configured_limits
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
            {entry.family: copy_decimal(entry.max_spread_bps) for entry in configured.families}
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
            min_quote_volume_24h=copy_decimal(configured.min_quote_volume_24h),
            max_notional_share_of_volume_24h=copy_decimal(
                configured.max_notional_share_of_volume_24h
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
                next(
                    token
                    for family, token in zip(families, family_tokens, strict=True)
                    if family is selected_family
                )
                for selected_family in allowed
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


def _make_decimal_copier() -> Callable[[Decimal], Decimal]:
    decimal = Decimal

    def copy(value: Decimal) -> Decimal:
        if type(value) is not decimal or not value.is_finite():
            raise TypeError("guard numbers require original native finite Decimals")
        parts = value.as_tuple()
        if type(parts.exponent) is not int:
            raise ValueError("guard Decimal exponent must be finite")
        return decimal((parts.sign, parts.digits, parts.exponent))

    return copy


_COPY_DECIMAL = _make_decimal_copier()


def _make_leaf_copier() -> Callable[[object], object]:
    decimal, copy_decimal, enum, finite = Decimal, _COPY_DECIMAL, Enum, isfinite
    typed, float_from_hex = cast, float.fromhex

    def copy(value: object) -> object:
        kind = type(value)
        if value is None or kind in (str, int, bool, bytes) or isinstance(value, enum):
            result = value
        elif kind is decimal:
            result = copy_decimal(typed("Decimal", value))
        elif kind is float:
            number = typed("float", value)
            if not finite(number):
                raise ValueError("retained guard floats must be finite")
            result = float_from_hex(number.hex())
        else:
            raise TypeError("unsupported leaf in retained initial guard evidence")
        return result

    return copy


_LEAF_COPY = _make_leaf_copier()


def _record_descriptors(kind: type[object]) -> tuple[tuple[str, MemberDescriptorType], ...]:
    if not is_dataclass(kind):
        raise TypeError("retained guard records must be original dataclasses")
    return tuple(
        (field.name, cast("MemberDescriptorType", vars(kind)[field.name])) for field in fields(kind)
    )


def _read_retained_slots(
    value: object,
    kind: type[object],
    descriptors: tuple[tuple[str, MemberDescriptorType], ...],
) -> tuple[tuple[MemberDescriptorType, object], ...]:
    try:
        return tuple((slot, slot.__get__(value, kind)) for _, slot in descriptors)
    except AttributeError as exc:
        raise ValueError("retained guard native record fields are incomplete") from exc


def _make_retained_copier() -> Callable[[object], object]:
    """Detach only already validated private graphs through held native storage.

    Fixed record/model schemas are captured before source callbacks. Historical
    copies invoke no current constructor, model factory, registry, GR1 or clock.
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
        *cast("tuple[type[BaseModel], ...]", vars(_virtual_module)["_FLAT_MODELS"]),
        RiskLimitSet,
        RiskMethod,
        FamilyLimits,
        ClockOffsetPolicy,
        GuardOrigin,
    )
    allocate, descriptor = object.__new__, BaseModel.__dict__["__dict__"]
    metadata = tuple(
        BaseModel.__dict__[name]
        for name in ("__pydantic_fields_set__", "__pydantic_extra__", "__pydantic_private__")
    )
    slots = {kind: _record_descriptors(kind) for kind in record_kinds}
    model_fields = {kind: tuple(kind.model_fields) for kind in models}
    proxy, leaf_copy, typed = MappingProxyType, _LEAF_COPY, cast
    read_slots = _read_retained_slots

    def copy_record(value: object, kind: type[object]) -> object:
        result = allocate(kind)
        values = read_slots(value, kind, slots[kind])
        for slot, original in values:
            slot.__set__(result, clone(original))
        return result

    def copy_model(value: object, kind: type[object]) -> object:
        source: object = descriptor.__get__(value, kind)
        names = model_fields[typed("type[BaseModel]", kind)]
        if (
            type(source) is not dict
            or set(source) != set(names)
            or any(type(name) is not str for name in source)
        ):
            raise ValueError("retained guard model fields must be complete and exact")
        result = allocate(kind)
        descriptor.__set__(result, {name: clone(source[name]) for name in names})
        for slot in metadata:
            slot.__set__(result, clone(slot.__get__(value, kind)))
        return result

    def clone(value: object) -> object:
        kind = type(value)
        if kind in slots:
            result = copy_record(value, kind)
        elif kind in model_fields:
            result = copy_model(value, kind)
        elif kind is tuple:
            result = tuple(clone(item) for item in typed("tuple[object, ...]", value))
        elif kind in (dict, proxy):
            result = proxy(
                {
                    clone(key): clone(item)
                    for key, item in typed("Mapping[object, object]", value).items()
                }
            )
        elif kind in (set, frozenset):
            result = kind(clone(item) for item in typed("set[object]", value))
        else:
            result = leaf_copy(value)
        return result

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


@dataclass(frozen=True, slots=True, repr=False)
class _PreparedAssociation:
    base: _Root
    book: _Book
    virtual: _OwnedVirtual
    configuration: _ConfigActive
    registration: _NativePaperGuardLoad
    binding: _NativeBinding
    anchor: _FinancialAnchor
    commit_cutset: _GuardCommitCutset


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


@dataclass(frozen=True, slots=True, repr=False)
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
    profile_slots: tuple[_RiskSlotSnapshot, ...]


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
    if type(original) is not kind or not is_dataclass(original) or isinstance(original, type):
        raise TypeError("guard evidence requires exact native record types")
    names = tuple(field.name for field in fields(original))
    if vars(kind).get("__slots__") != names:
        raise TypeError("guard evidence requires exact native slots")
    try:
        return {name: object.__getattribute__(original, name) for name in names}
    except AttributeError as exc:
        raise ValueError("guard evidence native fields are incomplete") from exc


def _capture_profile_slots(profile: PaperGuardProfile | None) -> tuple[_RiskSlotSnapshot, ...]:
    """Retain only fixed original profile/step/event C slots, entirely off-lock."""
    rows: list[_RiskSlotSnapshot] = []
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
                    raise TypeError("initial guard profile requires original C slots")
                original = descriptor.__get__(value, kind)
                rows.append(_RiskSlotSnapshot(value, kind, field.name, descriptor, original))
                visit(original)
        elif kind in (dict, MappingProxyType):
            for item in cast("Mapping[object, object]", value).values():
                visit(item)
        elif kind is tuple:
            for item in cast("tuple[object, ...]", value):
                visit(item)

    visit(profile)
    return tuple(rows)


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
            not isinstance(row.kind, type)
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
    profile_slots = _capture_profile_slots(load.profile)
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
    for link, link_storage, name, expected in binding.links:
        if (
            link.storage is not link_storage
            or link.name is not name
            or link.expected is not expected
            or link_storage.get(name, _NATIVE_ABSENT) is not expected
        ):
            return False
    return _PROFILE_SLOTS_CURRENT(binding.profile_slots)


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


def _initial_financial_current(root: _Root, book: _Book, receipt: VirtualGenesisReceipt) -> bool:
    return root.head == receipt.after.audit_head and book.revision == receipt.after.revision


def _financial_anchor(root: _Root, book: _Book) -> _FinancialAnchor:
    return _FinancialAnchor(root.head, book.revision, book.states, book.ledger, book.cash_holds)


def _current_reason(
    root: _Root, book: RiskBook, active: _GuardActive
) -> PaperGuardUnavailableReason | None:
    """The activated source's configuration state; a financial commit keeps it usable.

    The activation anchor stays retained evidence of the pristine genesis it was
    prepared on. Facts are re-derived from each root, so a later root never
    reuses the activation's facts (R11).
    """
    current = root.books[book]
    virtual = cast("_OwnedVirtual", current.virtual)
    configuration = virtual.config
    if type(configuration) is _ConfigClosed:
        return PaperGuardUnavailableReason.CONFIG_CLOSED
    association = active.prepared_association
    if type(configuration) is not _ConfigActive or configuration is not association.configuration:
        return PaperGuardUnavailableReason.CONFIG_UNAVAILABLE
    return None


def _copied_canary(
    book: RiskBook,
    profile: PaperGuardProfile,
    canary: Mapping[VenueId, CanaryFacts] | None,
    scope: CanaryOtherVenues | None,
) -> tuple[Mapping[VenueId, CanaryFacts] | CanaryFacts | None, CanarySource, CanaryOtherVenues | None]:
    """The canary operands of one derivation (P4:1766, R10, V).

    None keeps the profile's own: no safe-box facts, so the canary is inactive and
    L0 notes "sbox unavailable". Otherwise only PAPER takes the canary block copied
    from the last safe-box facts, scoped by SI28's canary.other_venues policy.
    """
    if canary is None:
        if scope is not None:
            raise ValueError("a canary scope needs a copied canary")
        return profile.canary, profile.canary_source, profile.canary_other_venues
    if book is not RiskBook.PAPER:
        raise ValueError("only PAPER copies the safe-box canary block")
    if type(canary) not in (dict, MappingProxyType) or (
        scope is not None and type(scope) is not CanaryOtherVenues
    ):
        raise TypeError("a copied canary is an exact venue map with its exact scope")
    rows = tuple(canary.items())
    if any(type(venue) is not VenueId or type(block) is not CanaryFacts for venue, block in rows):
        raise TypeError("a copied canary maps exact venues to exact canary blocks")
    return MappingProxyType(dict(rows)), CanarySource.SBOX_LAST, scope


def _declared_canary(facts: GuardFacts, origin: GuardOrigin) -> MappingProxyType[VenueId, CanaryFacts] | None:
    """The canary a decision context declares: its origin names it, its facts carry it.

    The commit reads no safe box. It re-derives every account fact from the root it
    replaces and binds the copied block exactly as the context carries it; a copied
    canary can only tighten what "sbox unavailable" (an inactive canary) allows.
    """
    if origin.canary_source is CanarySource.UNAVAILABLE:
        return None
    if origin.canary_source is not CanarySource.SBOX_LAST:
        raise PaperGuardUnavailable("a virtual guard copies no canary but the safe box's last")
    return MappingProxyType({venue: item.canary for venue, item in facts.venues.items()})


def _derive_facts(  # noqa: PLR0913 - one root, its profile and static book, one time, one canary
    root: _Root,
    book: RiskBook,
    profile: PaperGuardProfile,
    static: tuple[VirtualStaticPosition, ...],
    now_ns: int,
    canary: Mapping[VenueId, CanaryFacts] | None,
    canary_other_venues: CanaryOtherVenues | None,
) -> tuple[GuardFacts, GuardOrigin]:
    """GR-1 facts of this root's virtual state at one time; formulas stay L0's (R10).

    Raises PaperGuardUnavailable when the current state has no projection.
    """
    current = root.books[book]
    virtual = cast("_OwnedVirtual", current.virtual)
    try:
        block, source, scope = _copied_canary(book, profile, canary, canary_other_venues)
        account = _PAPER_ACCOUNT_OF(virtual.receipt.genesis, static, current.ledger, now_ns)
        return _PAPER_GUARD_SNAPSHOT(
            account,
            profile.ceilings,
            profile.steps,
            block,
            canary_source=source,
            canary_other_venues=scope,
        )
    except (TypeError, ValueError) as exc:
        raise PaperGuardUnavailable("the current virtual state has no guard projection") from exc


def _guard_now(root: _Root, clock: Clock) -> int:
    """The owned exchange-corrected time of one original SystemClock bracket read."""
    if type(clock) is not SystemClock:
        raise PaperGuardUnavailable("current guard facts need the original supported clock")
    try:
        return _corrected_point(root, _READ_BRACKET(clock))[3]
    except VirtualGenesisUnavailable as exc:
        raise PaperGuardUnavailable("no usable owned clock for current guard facts") from exc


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


_GUARD_COMMIT_CELL_PARTS = 2
_GUARD_COMMIT_CUTSET_PARTS = 9
_GUARD_COMMIT_FINANCIAL_PARTS = 5
_GUARD_COMMIT_OWNER_VALUES = len(_GUARD_OWNER_FIELDS)


type _GuardCommitSlot = tuple[object, type[object], str, MemberDescriptorType, object]
type _GuardCommitSlots = tuple[_GuardCommitSlot, ...]
type _GuardCommitStorage = tuple[
    _NativeStorage, object, type[object], GetSetDescriptorType, dict[str, object]
]
type _GuardCommitLink = tuple[
    _NativeIdentityLink, dict[str, object] | MappingProxyType[str, object], str, object
]
type _GuardCommitModel = tuple[GuardOrigin, dict[str, object], tuple[object, ...], set[str]]
type _GuardCommitEvidenceMap = tuple[
    MappingProxyType[object, object], tuple[object, ...], tuple[object, ...]
]
type _GuardCommitCutset = tuple[
    _GuardCommitSlots,
    tuple[_GuardCommitStorage, ...],
    tuple[_GuardCommitLink, ...],
    tuple[tuple[dict[str, object] | MappingProxyType[str, object], int], ...],
    tuple[_GuardCommitModel, ...],
    dict[str, object],
    tuple[object, ...],
    tuple[object, ...],
    tuple[_GuardCommitEvidenceMap, ...],
]


def _guard_commit_slots(
    value: object, kind: type[object], names: tuple[str, ...]
) -> _GuardCommitSlots:
    if type(value) is not kind:
        raise TypeError("guard commit requires its original native record")
    result: list[_GuardCommitSlot] = []
    namespace = vars(kind)
    for name in names:
        descriptor = namespace.get(name)
        if (
            type(descriptor) is not MemberDescriptorType
            or descriptor.__objclass__ is not kind
            or descriptor.__name__ != name
        ):
            raise TypeError("guard commit requires original C slots")
        result.append((value, kind, name, descriptor, descriptor.__get__(value, kind)))
    return tuple(result)


def _guard_commit_native_keys(storage: object, maximum: int) -> bool:
    return (
        (type(storage) is dict or type(storage) is MappingProxyType)
        and len(cast("Mapping[object, object]", storage)) <= maximum
        and all(type(name) is str for name in cast("Mapping[object, object]", storage))
    )


def _make_guard_map_retainer(
    native_keys: Callable[[object, int], bool],
    maps: list[tuple[dict[str, object] | MappingProxyType[str, object], int]],
) -> Callable[[dict[str, object] | MappingProxyType[str, object]], None]:
    seen: set[int] = set()

    def remember(storage: dict[str, object] | MappingProxyType[str, object]) -> None:
        if id(storage) in seen:
            return
        maximum = len(storage)
        if not native_keys(storage, maximum):
            raise TypeError("guard commit storage keys must be native text")
        seen.add(id(storage))
        maps.append((storage, maximum))

    return remember


def _make_guard_origin_retention() -> tuple[
    Callable[
        [object, Callable[[dict[str, object] | MappingProxyType[str, object]], None]],
        _GuardCommitModel,
    ],
    Callable[[_GuardCommitModel], bool],
]:
    model_dict = cast("GetSetDescriptorType", BaseModel.__dict__["__dict__"])
    fields_set = BaseModel.__dict__["__pydantic_fields_set__"]
    extra = BaseModel.__dict__["__pydantic_extra__"]
    private = BaseModel.__dict__["__pydantic_private__"]
    kind = GuardOrigin
    names = ("book", "source", "virtual_account_hash", "canary_source", "canary_other_venues")
    native_keys = _guard_commit_native_keys

    def capture(
        value: object,
        remember: Callable[[dict[str, object] | MappingProxyType[str, object]], None],
    ) -> _GuardCommitModel:
        storage: object = model_dict.__get__(value, kind)
        field_set: object = fields_set.__get__(value, kind)
        if (
            type(storage) is not dict
            or not native_keys(storage, len(names))
            or set(cast("dict[str, object]", storage)) != set(names)
        ):
            raise TypeError("guard origin requires complete original native fields")
        raw = cast("dict[str, object]", storage)
        if not metadata(value, field_set):
            raise TypeError("guard origin requires complete original model metadata")
        remember(raw)
        return (
            cast("GuardOrigin", value),
            raw,
            tuple(raw[name] for name in names),
            cast("set[str]", field_set),
        )

    def metadata(value: object, field_set: object) -> bool:
        return (
            type(field_set) is set
            and len(cast("set[object]", field_set)) == len(names)
            and all(type(name) is str for name in cast("set[object]", field_set))
            and all(name in cast("set[str]", field_set) for name in names)
            and extra.__get__(value, kind) is None
            and private.__get__(value, kind) is None
        )

    def current(row: _GuardCommitModel) -> bool:
        value, storage, values, original_fields = row
        return (
            type(value) is kind
            and model_dict.__get__(value, kind) is storage
            and native_keys(storage, len(names))
            and len(storage) == len(names)
            and all(
                storage.get(name, _NATIVE_ABSENT) is expected
                for name, expected in zip(names, values, strict=True)
            )
            and fields_set.__get__(value, kind) is original_fields
            and metadata(value, original_fields)
        )

    return capture, current


def _guard_commit_record_slots(
    value: object,
    schemas: tuple[tuple[type[object], tuple[str, ...]], ...],
    slots: Callable[[object, type[object], tuple[str, ...]], _GuardCommitSlots],
) -> _GuardCommitSlots:
    kind = type(value)
    selected = next((names for known, names in schemas if kind is known), None)
    if selected is None:
        raise TypeError("guard commit record has no finite original schema")
    return slots(value, kind, selected)


def _guard_commit_evidence_keys(keys: tuple[object, ...]) -> bool:
    kinds = str, CeilingKey, ContractFamily, VenueId
    return all(any(type(key) is kind for kind in kinds) for key in keys)


def _guard_commit_require_finite(value: object) -> None:
    if not cast("Decimal", value).is_finite():
        raise TypeError("guard commit retains only original finite Decimal leaves")


def _guard_commit_cutset_shape(cutset: object, raw: object) -> bool:
    if type(cutset) is not tuple or len(cutset) != _GUARD_COMMIT_CUTSET_PARTS:
        return False
    values = cast("tuple[object, ...]", cutset)
    owner, financial = values[6], values[7]
    return (
        type(owner) is tuple
        and len(owner) == _GUARD_COMMIT_OWNER_VALUES
        and owner[0] is raw
        and type(financial) is tuple
        and len(financial) == _GUARD_COMMIT_FINANCIAL_PARTS
        and type(financial[0]) is str
        and type(financial[1]) is int
    )


def _guard_commit_evidence_entry(value: object) -> _GuardCommitEvidenceMap:
    evidence = cast("MappingProxyType[object, object]", value)
    keys = tuple(evidence)
    if not _guard_commit_evidence_keys(keys):
        raise TypeError("guard commit mapping key has no original native type")
    return evidence, keys, tuple(evidence[key] for key in keys)


def _make_guard_evidence_visitor(
    record_kinds: tuple[type[object], ...],
    record: Callable[[object], _GuardCommitSlots],
    capture_origin: Callable[
        [object, Callable[[dict[str, object] | MappingProxyType[str, object]], None]],
        _GuardCommitModel,
    ],
    remember: Callable[[dict[str, object] | MappingProxyType[str, object]], None],
    rows: list[_GuardCommitSlot],
    models: list[_GuardCommitModel],
    evidence_maps: list[_GuardCommitEvidenceMap],
) -> Callable[[object], None]:
    seen: set[int] = set()
    entry, finite = _guard_commit_evidence_entry, _guard_commit_require_finite
    origin_kind, proxy = GuardOrigin, MappingProxyType

    def visit(value: object) -> None:
        if id(value) in seen:
            return
        seen.add(id(value))
        kind = type(value)
        if any(kind is known for known in record_kinds):
            added = record(value)
            rows.extend(added)
            for _value, _kind, _name, _descriptor, item in added:
                visit(item)
        elif kind is origin_kind:
            models.append(capture_origin(value, remember))
        elif kind is tuple:
            for item in cast("tuple[object, ...]", value):
                visit(item)
        elif kind is proxy:
            evidence, keys, values = entry(value)
            evidence_maps.append((evidence, keys, values))
            for item in values:
                visit(item)
        elif kind is dict:
            raise TypeError("guard commit evidence mappings must be privately frozen")
        elif kind is Decimal:
            finite(value)

    return visit


def _guard_commit_capture_native(
    binding: _NativeBinding,
    record: Callable[[object], _GuardCommitSlots],
    remember: Callable[[dict[str, object] | MappingProxyType[str, object]], None],
) -> _GuardCommitSlots:
    rows: list[_GuardCommitSlot] = []
    for value in (binding, binding.load, binding.composition):
        rows.extend(record(value))
    for row, _owned, _kind, _descriptor, storage in binding.storages:
        rows.extend(record(row))
        remember(storage)
    for link_row, link_storage, _name, _expected in binding.links:
        rows.extend(record(link_row))
        remember(link_storage)
    for profile_row in binding.profile_slots:
        rows.extend(record(profile_row))
    return tuple(rows)


def _guard_commit_slots_current(rows: _GuardCommitSlots) -> bool:
    return all(
        type(value) is kind
        and vars(kind).get(name) is descriptor
        and descriptor.__get__(value, kind) is expected
        for value, kind, name, descriptor, expected in rows
    )


def _guard_commit_storages_current(storages: tuple[_GuardCommitStorage, ...]) -> bool:
    return all(
        row.owner is owned
        and row.kind is kind
        and row.descriptor is descriptor
        and row.storage is storage
        and type(owned) is kind
        and descriptor.__get__(owned, kind) is storage
        for row, owned, kind, descriptor, storage in storages
    )


def _guard_commit_completion(name: str, expected: object, actual: object) -> bool:
    if name == "alive":
        return expected is True and actual is False
    return (
        type(expected) is str
        and expected == "COMPLETE"
        and type(actual) is str
        and actual == "ENDED"
    )


def _make_guard_link_current() -> Callable[[tuple[_GuardCommitLink, ...], dict[str, object]], bool]:
    completion = _guard_commit_completion
    absent = _NATIVE_ABSENT

    def current(links: tuple[_GuardCommitLink, ...], producer: dict[str, object]) -> bool:
        count = 0
        seen: set[str] = set()
        for row, storage, name, expected in links:
            if row.storage is not storage or row.name is not name or row.expected is not expected:
                return False
            actual = storage.get(name, absent)
            if storage is producer and name in ("alive", "stage"):
                if not completion(name, expected, actual):
                    return False
                count += 1
                seen.add(name)
            elif actual is not expected:
                return False
        return count == _GUARD_COMMIT_CELL_PARTS and seen == {"alive", "stage"}

    return current


def _make_guard_evidence_current() -> Callable[[_GuardCommitEvidenceMap], bool]:
    proxy = MappingProxyType
    valid_keys = _guard_commit_evidence_keys

    def current(row: _GuardCommitEvidenceMap) -> bool:
        evidence, keys, values = row
        if type(evidence) is not proxy or len(evidence) != len(keys):
            return False
        actual_keys = tuple(evidence)
        return (
            valid_keys(actual_keys)
            and all(actual is expected for actual, expected in zip(actual_keys, keys, strict=True))
            and all(evidence[key] is expected for key, expected in zip(keys, values, strict=True))
        )

    return current


def _make_guard_owner_current(
    names: tuple[str, ...],
) -> Callable[[tuple[object, ...]], bool]:
    native_keys, absent = _guard_commit_native_keys, _NATIVE_ABSENT
    maximum = len(_GUARD_OWNER_FIELDS)

    def current(values: tuple[object, ...]) -> bool:
        storage = cast("dict[str, object]", values[0])
        return native_keys(storage, maximum) and all(
            storage.get(name, absent) is expected
            for name, expected in zip(names, values[1:], strict=True)
        )

    return current


def _make_guard_commit_cutset(
    owner_kind: type[PaperGuardOwner],
) -> tuple[
    Callable[
        [PaperGuardOwner, _Root, _Book, _NativeBinding, PaperGuardActivationPayload],
        _GuardCommitCutset,
    ],
    Callable[[_GuardCommitCutset], bool],
    Callable[[object, type[object], tuple[str, ...]], _GuardCommitSlots],
]:
    """Hold finite native readers before any source callback; no live lookup at CAS."""
    record_kinds = (
        PaperGuardActivationPayload,
        PaperGuardProfile,
        PaperGuardEvent,
        VirtualGenesisReceipt,
        _virtual_module.VirtualGenesis,
        PaperAccount,
        _ceilings_module.PaperVenueAccount,
        _ceilings_module.PaperPool,
        PaperSteps,
        *_RETAINED_WIRE_RECORDS,
    )
    native_kinds = (
        _NativeBinding,
        _NativePaperGuardLoad,
        _NativeGuardCompositionSeal,
        _NativeStorage,
        _NativeIdentityLink,
        _RiskSlotSnapshot,
    )
    schemas = tuple(
        (kind, tuple(field.name for field in fields(kind)))
        for kind in (*record_kinds, *native_kinds)
    )
    slots, record_slots = _guard_commit_slots, _guard_commit_record_slots
    native_keys, capture_native = _guard_commit_native_keys, _guard_commit_capture_native
    map_retainer, make_visitor = _make_guard_map_retainer, _make_guard_evidence_visitor
    capture_origin, origin_current = _make_guard_origin_retention()
    slot_current, storage_current = _guard_commit_slots_current, _guard_commit_storages_current
    link_current, evidence_current = _make_guard_link_current(), _make_guard_evidence_current()
    owner_names = tuple(name for name in _GUARD_OWNER_FIELDS if name != "_prepared")
    owner_current = _make_guard_owner_current(owner_names)
    owner_descriptor = vars(owner_kind)["__dict__"]

    def record(value: object) -> _GuardCommitSlots:
        return record_slots(value, schemas, slots)

    def capture(
        owner: PaperGuardOwner,
        root: _Root,
        book: _Book,
        binding: _NativeBinding,
        payload: PaperGuardActivationPayload,
    ) -> _GuardCommitCutset:
        maps: list[tuple[dict[str, object] | MappingProxyType[str, object], int]] = []
        models: list[_GuardCommitModel] = []
        evidence_maps: list[_GuardCommitEvidenceMap] = []
        remember = map_retainer(native_keys, maps)
        rows = list(capture_native(binding, record, remember))
        visit = make_visitor(
            record_kinds, record, capture_origin, remember, rows, models, evidence_maps
        )
        visit(binding.profile)
        visit(binding.load.genesis)
        visit(payload)
        producer_raw: object = binding.descriptor.__get__(binding.producer, binding.producer_type)
        owner_raw: object = owner_descriptor.__get__(owner, owner_kind)
        if type(producer_raw) is not dict or type(owner_raw) is not dict:
            raise TypeError("guard commit needs original source and owner native storage")
        producer = cast("dict[str, object]", producer_raw)
        owner_storage = cast("dict[str, object]", owner_raw)
        remember(producer)
        remember(owner_storage)
        if producer.get("alive") is not True or producer.get("stage") != "COMPLETE":
            raise PaperGuardUnavailable("guard commit cutset must originate before finalization")
        owner_values = tuple(owner_storage[name] for name in owner_names)
        financial = (root.head, book.revision, book.states, book.ledger, book.cash_holds)
        return (
            tuple(rows),
            tuple(binding.storages),
            tuple(binding.links),
            tuple(maps),
            tuple(models),
            producer,
            (owner_storage, *owner_values),
            financial,
            tuple(evidence_maps),
        )

    def current(cutset: _GuardCommitCutset) -> bool:
        rows, storages, links, maps, models, producer, owner_values, _financial, evidence_maps = (
            cutset
        )
        return (
            owner_current(owner_values)
            and all(native_keys(storage, maximum) for storage, maximum in maps)
            and slot_current(rows)
            and storage_current(storages)
            and link_current(links, producer)
            and all(evidence_current(row) for row in evidence_maps)
            and all(origin_current(row) for row in models)
        )

    return capture, current, slots


type _GuardCommitCell = tuple[
    Callable[[_GuardCommitCutset], None], Callable[[], _GuardCommitCutset | None]
]


def _make_guard_commit_cell() -> _GuardCommitCell:
    """One owner-local original tuple; no caller or repeated binding is accepted."""
    original: _GuardCommitCutset | None = None

    def bind(cutset: _GuardCommitCutset) -> None:
        nonlocal original
        if original is not None:
            raise PaperGuardUnavailable("initial guard commit source is already retained")
        original = cutset

    def read() -> _GuardCommitCutset | None:
        return original

    return bind, read


def _make_guard_commit_cell_reader(
    owner_kind: type[PaperGuardOwner],
) -> Callable[[PaperGuardOwner], _GuardCommitCell]:
    """Hold the actual cell function code before any native source callback."""
    sample = _make_guard_commit_cell()
    bind_code, read_code = sample[0].__code__, sample[1].__code__
    function_kind = FunctionType
    absent = _NATIVE_ABSENT

    def read(owner: PaperGuardOwner) -> _GuardCommitCell:
        kind = owner_kind
        descriptor = vars(kind).get("__dict__")
        if type(owner) is not kind or type(descriptor) is not GetSetDescriptorType:
            raise PaperGuardUnavailable("guard commit owner storage is not original")
        raw: object = descriptor.__get__(owner, kind)
        if type(raw) is not dict or any(type(name) is not str for name in raw):
            raise PaperGuardUnavailable("guard commit owner storage keys changed")
        found = cast("dict[str, object]", raw).get("_commit_source", absent)
        if type(found) is not tuple or len(found) != _GUARD_COMMIT_CELL_PARTS:
            raise PaperGuardUnavailable("guard commit original cell was replaced")
        cell = cast("_GuardCommitCell", found)
        if (
            type(cell[0]) is not function_kind
            or type(cell[1]) is not function_kind
            or cell[0].__code__ is not bind_code
            or cell[1].__code__ is not read_code
        ):
            raise PaperGuardUnavailable("guard commit cell function was replaced")
        return cell

    return read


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
        "_dispatch",
        "_load",
        "_binding",
        "_binding_started",
        "_attempted",
        "_attempt_token",
        "_prepared",
        "_static_positions",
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
    """Fixed local guard owner, activated once; obtain it from the original repository.

    Its facts are re-derived from the current root on every read (R11).
    """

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
            or book not in repository._virtual_accounts  # noqa: SLF001 - fixed same-root owned integration
        ):
            raise TypeError("initial guard requires the actual configured virtual owner")
        if not _core_current(_POSITIVE_IMPORT_GUARDS):
            raise PaperGuardUnavailable("initial guard original composition changed")
        # Runtime owner construction resolves metadata before source callbacks.
        # Importing this module alone must not install cross-module state.
        _BIND_GUARD_COMMIT_OPERATIONS(
            PaperGuardOwner,
            vars(PaperGuardOwner)["_check_guard_model"],
            vars(PaperGuardOwner)["_guard_current"],
        )
        self._repository = repository
        self._book = book
        self._dispatch = _GUARD_DISPATCH_NATIVE
        self._shells = _Shells(
            _Root, _Book, _OwnedVirtual, self._dispatch, _HISTORICAL_COPIES_NATIVE
        )
        self._core_guards = _capture_core_guards(self._shells, positive=True)
        self._control_guards = _capture_core_guards(self._shells, positive=False)
        self._load: _NativePaperGuardLoad | None = None
        self._binding: _NativeBinding | None = None
        self._binding_started = False
        self._attempted = False
        self._attempt_token: object | None = None
        self._prepared: _Prepared | None = None
        self._commit_source = _make_guard_commit_cell()
        # The same book's fixed static book, detached once; every derivation uses it.
        accounts = repository._virtual_accounts  # noqa: SLF001 - fixed same-root owned integration
        self._static_positions: tuple[VirtualStaticPosition, ...] = accounts[
            book
        ].static_positions()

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
        with repository._publication:  # noqa: SLF001 - fixed same-root owned integration
            if not core(guards) or self._binding_started or self._load is not None:
                raise PaperGuardUnavailable("initial guard native registration is one-shot")
            self._binding_started = True
            base = repository._root  # noqa: SLF001 - fixed same-root owned integration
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
            not _initial_financial_current(base, current, virtual.receipt)
            or load.genesis is not virtual.receipt
            or load.configuration_load is not virtual.config.registration
            or load.clock is not repository._clock_controller._clock  # noqa: SLF001 - fixed same-root owned integration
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
        with repository._publication:  # noqa: SLF001 - fixed same-root owned integration
            if not core(guards) or repository._root is not base or not _binding_current(binding):  # noqa: SLF001 - fixed same-root owned integration
                raise PaperGuardUnavailable("initial guard registration is stale")
            self._load, self._binding = load, binding
            repository._root = candidate  # noqa: SLF001 - fixed same-root owned integration

    @_hold_owner_core
    def capture(self, core: Callable[[_CoreGuards], bool]) -> PaperGuardView:
        if not core(self._control_guards):
            raise PaperGuardUnavailable("initial guard control constructors changed")
        root = self._repository._capture_root()  # noqa: SLF001 - fixed same-root owned integration
        if not self._shells.dispatch.registered(self, root):
            raise PaperGuardUnavailable("initial guard has no actual native registration")
        return self._shells.copies.view(_view(root, self._book))

    @_hold_owner_core
    def ceilings(self, core: Callable[[_CoreGuards], bool]) -> CeilingView:
        if not core(self._control_guards):
            raise PaperGuardUnavailable("initial guard control constructors changed")
        root = self._repository._capture_root()  # noqa: SLF001 - fixed same-root owned integration
        if not self._shells.dispatch.registered(self, root):
            raise PaperGuardUnavailable("initial guard has no native ceiling source")
        view = _view(root, self._book)
        if view.availability is not PaperGuardAvailability.ACTIVE or view.activation is None:
            raise PaperGuardUnavailable("initial guard ceiling source is unavailable")
        return cast(
            "CeilingView", self._shells.copies.raw(view.activation.payload.profile.ceilings)
        )

    @_hold_owner_core
    def guard_snapshot(
        self,
        core: Callable[[_CoreGuards], bool],
        canary: Mapping[VenueId, CanaryFacts] | None,
        canary_other_venues: CanaryOtherVenues | None,
    ) -> tuple[GuardFacts, GuardOrigin]:
        """VirtualGuardSource: facts and origin of the current root now (one clock read).

        ``canary`` is the canary block copied from the last safe-box facts (PAPER
        only), None when there is none; the origin records it and its scope exactly.
        The commit re-derives both from the root it replaces at the facts' own time
        and binds only an exact match.
        """
        if not core(self._control_guards):
            raise PaperGuardUnavailable("initial guard control constructors changed")
        root = self._repository._capture_root()  # noqa: SLF001 - fixed same-root owned integration
        if not self._shells.dispatch.registered(self, root):
            raise PaperGuardUnavailable("initial guard has no native facts source")
        view = _view(root, self._book)
        binding = self._binding
        if (
            view.availability is not PaperGuardAvailability.ACTIVE
            or view.activation is None
            or binding is None
        ):
            raise PaperGuardUnavailable("initial guard facts source is unavailable")
        facts, origin = _derive_facts(
            root,
            self._book,
            view.activation.payload.profile,
            self._static_positions,
            _guard_now(root, binding.clock),
            canary,
            canary_other_venues,
        )
        copy = self._shells.copies.raw
        return cast("GuardFacts", copy(facts)), cast("GuardOrigin", copy(origin))

    def snapshot(self) -> tuple[GuardFacts, GuardOrigin]:
        """guard_snapshot with no safe-box facts: "guard facts: <book> (sbox unavailable)"."""
        return self.guard_snapshot(None, None)

    def facts(self) -> GuardFacts:
        """GuardFactsSource: the facts of snapshot(); a decision also needs its origin."""
        return self.snapshot()[0]

    @_hold_owner_core
    def _guard_current(
        self,
        core: Callable[[_CoreGuards], bool],
        root: _Root,
        active: _GuardActive,
        cutset: _GuardCommitCutset,
        header: _GuardCommitSlots,
    ) -> bool:
        """Check held original fields before dereferencing any changed source."""
        source_current, read_cell = _GUARD_COMMIT_SOURCE_CURRENT, _GUARD_COMMIT_READ_CELL
        state, shape = _state, _guard_commit_cutset_shape
        descriptor = vars(type(self)).get("__dict__")
        raw: object = None
        if type(descriptor) is GetSetDescriptorType:
            raw = descriptor.__get__(self, type(self))
        if (
            type(raw) is not dict
            or any(type(name) is not str for name in raw)
            or not core(self._core_guards)
            or not shape(cutset, raw)
            or not source_current(cutset)
        ):
            return False
        repository, binding, prepared = self._repository, self._binding, self._prepared
        if (
            type(root) is not self._shells.root
            or repository._root is not root  # noqa: SLF001 - final actual root
            or repository._paper_guards.get(self._book) is not self  # noqa: SLF001
            or self._dispatch is not self._shells.dispatch
            or type(active) is not _GuardActive
            or type(prepared) is not _Prepared
            or type(binding) is not _NativeBinding
            or type(self._load) is not _NativePaperGuardLoad
        ):
            return False
        # Original held C slots are checked before reading the replaced
        # association/activation/payload object, even if both references agree.
        for value, kind, name, original_descriptor, expected in header:
            if (
                type(value) is not kind
                or vars(kind).get(name) is not original_descriptor
                or original_descriptor.__get__(value, kind) is not expected
            ):
                return False
        association, activation = active.prepared_association, active.activation
        book = root.books.get(self._book)
        if (
            type(association) is not _PreparedAssociation
            or type(activation) is not PaperGuardActivation
            or type(activation.payload) is not PaperGuardActivationPayload
            or type(association.anchor) is not _FinancialAnchor
            or prepared.association is not association
            or prepared.private_payload is not activation.payload
            or prepared.token is not self._attempt_token
            or association.commit_cutset is not cutset
            or association.binding is not binding
            or association.registration is not self._load
            or binding.load is not self._load
            or active.registration is not self._load
            or book is None
            or type(book.virtual) is not self._shells.virtual
        ):
            return False
        virtual, anchor, financial = book.virtual, association.anchor, cutset[7]
        # The retained activation anchor must still equal its cutset copy. The
        # current root may differ from it: facts are re-derived from each root
        # and this check runs on the very root the commit replaces (R11).
        association_changed = (
            state(virtual) is not active
            or virtual.receipt is not association.virtual.receipt
            or virtual.receipt is not binding.load.genesis
            or virtual.config is not association.configuration
            or type(virtual.config) is not _ConfigActive
            or virtual.config.activation is not binding.load.configuration_activation
            or anchor.head is not financial[0]
            or anchor.revision is not financial[1]
            or anchor.states is not financial[2]
            or anchor.ledger is not financial[3]
            or anchor.cash_holds is not financial[4]
            or type(root.head) is not str
            or type(book.revision) is not int
        )
        try:
            # This is the initial tuple from the actual owner cell. Its first
            # slot checks reject binding.links/container replacement before any
            # backup link or evidence mapping is traversed.
            cell = read_cell(self)
            return not association_changed and source_current(cutset) and cell[1]() is cutset
        except (AttributeError, KeyError, TypeError, ValueError):
            return False

    @_hold_owner_core
    def _check_guard_model(
        self,
        core: Callable[[_CoreGuards], bool],
        root: _Root,
        ceiling: CeilingView | None,
        facts: GuardFacts | None,
        origin: GuardOrigin | None,
    ) -> tuple[_GuardActive, _GuardCommitCutset, _GuardCommitSlots]:
        """Bind an existing complete guard context; no policy is manufactured."""
        slots, encode, state, current = (
            _GUARD_COMMIT_SLOTS,
            _GUARD_COMMIT_ENCODE,
            _state,
            vars(type(self)).get("_guard_current"),
        )
        current_reason, read_cell = _current_reason, _GUARD_COMMIT_READ_CELL
        shape, source_current = _guard_commit_cutset_shape, _GUARD_COMMIT_SOURCE_CURRENT
        descriptor = vars(type(self)).get("__dict__")
        if type(descriptor) is not GetSetDescriptorType:
            raise PaperGuardUnavailable("guard commit owner storage changed")
        raw: object = descriptor.__get__(self, type(self))
        if (
            type(raw) is not dict
            or any(type(name) is not str for name in raw)
            or not core(self._core_guards)
        ):
            raise PaperGuardUnavailable(
                "guard commit original source functions or native keys changed"
            )
        current = cast(
            "Callable[[PaperGuardOwner, _Root, _GuardActive, "
            "_GuardCommitCutset, _GuardCommitSlots], bool]",
            current,
        )
        if (
            type(ceiling) is not CeilingView
            or type(facts) is not GuardFacts
            or type(origin) is not GuardOrigin
        ):
            raise PaperGuardUnavailable("guard commit requires complete exact source types")
        cell = read_cell(self)
        cutset = cell[1]()
        if not shape(cutset, raw) or not source_current(cast("_GuardCommitCutset", cutset)):
            raise PaperGuardUnavailable("guard commit original retained source changed")
        cutset = cast("_GuardCommitCutset", cutset)
        book = root.books.get(self._book)
        if book is None or type(book.virtual) is not self._shells.virtual:
            raise PaperGuardUnavailable("guard commit has no owned virtual source")
        active = state(book.virtual)
        if type(active) is not _GuardActive:
            raise PaperGuardUnavailable("guard commit source is unavailable or closed")
        association = active.prepared_association
        binding = self._binding
        if type(association) is not _PreparedAssociation or type(binding) is not _NativeBinding:
            raise PaperGuardUnavailable("guard commit has no original native binding")
        if association.commit_cutset is not cutset:
            raise PaperGuardUnavailable("guard commit association lost its original tuple")
        header = (
            *slots(active, _GuardActive, ("registration", "activation", "prepared_association")),
            *slots(active.activation, PaperGuardActivation, ("payload", "coordinate")),
            *slots(self._prepared, _Prepared, ("association", "private_payload", "token")),
            *slots(
                association,
                _PreparedAssociation,
                (
                    "base",
                    "book",
                    "virtual",
                    "configuration",
                    "registration",
                    "binding",
                    "anchor",
                    "commit_cutset",
                ),
            ),
            *slots(
                association.anchor,
                _FinancialAnchor,
                ("head", "revision", "states", "ledger", "cash_holds"),
            ),
        )
        if (
            not current(self, root, active, cutset, header)
            or current_reason(root, self._book, active) is not None
        ):
            raise PaperGuardUnavailable("guard commit original source or predecessor changed")
        payload = active.activation.payload
        declared = encode(facts)
        # Re-derive from the root this commit replaces, at the declared facts' own
        # time with their declared canary; no clock is read here (a non-native time
        # has no projection). Facts of any other root (another ledger revision or
        # static book) never match.
        owned_facts, owned_origin = _derive_facts(
            root,
            self._book,
            payload.profile,
            self._static_positions,
            facts.as_of_ns,
            _declared_canary(facts, origin),
            origin.canary_other_venues,
        )
        # Full existing canonical wire includes hashes, timestamps, sequence and
        # every unused field as well as exact financial Decimal values.
        if (
            encode(ceiling) != encode(payload.profile.ceilings)
            or declared != encode(owned_facts)
            or origin.book is not owned_origin.book
            or origin.source is not owned_origin.source
            or origin.virtual_account_hash != owned_origin.virtual_account_hash
            or origin.canary_source is not owned_origin.canary_source
            or origin.canary_other_venues is not owned_origin.canary_other_venues
        ):
            raise PaperGuardUnavailable("declared guard differs from this root's derived source")
        if not current(self, root, active, cutset, header):
            raise PaperGuardUnavailable("guard commit source changed during context matching")
        return active, cutset, header

    @_hold_owner_core
    def close(
        self, core: Callable[[_CoreGuards], bool], reason: PaperGuardCloseReason
    ) -> PaperGuardView:
        if type(reason) is not PaperGuardCloseReason:
            raise TypeError("initial guard closure needs its original exact native reason")
        repository, guards = self._repository, self._control_guards
        with repository._publication:  # noqa: SLF001 - fixed same-root owned integration
            if not core(guards):
                raise PaperGuardUnavailable("initial guard control constructors changed")
            root = repository._root  # noqa: SLF001 - fixed same-root owned integration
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
                repository._root = root  # noqa: SLF001 - fixed same-root owned integration
        return self._shells.copies.view(_view(root, self._book))

    def reload(self, *_args: object, **_kwargs: object) -> PaperGuardReloadStatus:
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
        capture_commit, read_commit_cell = _CAPTURE_GUARD_COMMIT, _GUARD_COMMIT_READ_CELL
        binding = self._binding
        if binding is None or not core(self._core_guards):
            raise PaperGuardUnavailable("initial guard native composition changed")
        _native_validate(binding)
        profile = binding.profile
        configuration = virtual.config
        if (
            not _initial_financial_current(root, current, virtual.receipt)
            or type(binding.clock) is not SystemClock
            or profile is None
            or type(configuration) is not _ConfigActive
            or load.configuration_activation is not configuration.activation
            or load.genesis is not virtual.receipt
        ):
            raise PaperGuardUnavailable("initial guard has no supported original positive source")
        # The genesis root's own facts at the creation time: its ledger and this
        # owner's static book, through the same derivation every later read uses.
        facts, origin = _derive_facts(
            root,
            self._book,
            profile,
            self._static_positions,
            virtual.receipt.genesis.as_of_utc_ns,
            None,
            None,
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
        commit_cutset = capture_commit(self, root, current, binding, private)
        if not core(self._core_guards) or not _binding_current(binding):
            raise PaperGuardUnavailable(
                "initial guard original evidence changed during preparation"
            )
        commit_cell = read_commit_cell(self)
        commit_cell[0](commit_cutset)
        return _Prepared(
            _PreparedAssociation(
                root,
                current,
                virtual,
                configuration,
                load,
                binding,
                _financial_anchor(root, current),
                commit_cutset,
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
        with repository._publication:  # noqa: SLF001 - fixed same-root owned integration
            if not core(self._control_guards) or self._attempt_token is not token:
                return
            root = repository._root  # noqa: SLF001 - fixed same-root owned integration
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
                repository._root = _install_state(  # noqa: SLF001 - fixed same-root owned integration
                    self._shells, root, self._book, failed, _slots(root)
                )

    @_hold_owner_core
    def _activate_initial_native(
        self, core: Callable[[_CoreGuards], bool]
    ) -> PaperGuardInitialResult:
        repository = self._repository
        token: object | None = None
        with repository._publication:  # noqa: SLF001 - fixed same-root owned integration
            if not core(self._control_guards):
                raise PaperGuardUnavailable("initial guard control constructors changed")
            dispatch = self._shells.dispatch
            root = repository._root  # noqa: SLF001 - fixed same-root owned integration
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
            elif type(state) is _GuardUnavailable and (
                state.reason is PaperGuardUnavailableReason.UNSUPPORTED_CLOCK or self._attempted
            ):
                status, activation, reason = PaperGuardInitialStatus.UNAVAILABLE, None, state.reason
            else:
                status, activation, reason = None, None, None
                self._attempted = True
                token = object()
                self._attempt_token = token
        if status is not None:
            return dispatch.historical(self, root, status, activation, reason)
        if token is None:
            raise PaperGuardUnavailable("initial guard has no reserved original attempt")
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
        with repository._publication:  # noqa: SLF001 - fixed same-root owned integration
            if not core(self._core_guards):
                raise PaperGuardUnavailable("initial guard original constructors changed")
            root = repository._root  # noqa: SLF001 - fixed same-root owned integration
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
                repository._root = candidate  # noqa: SLF001 - fixed same-root owned integration
                return returned
        return dispatch.historical(self, root, status, activation, reason)


_CAPTURE_GUARD_COMMIT, _GUARD_COMMIT_SOURCE_CURRENT, _GUARD_COMMIT_SLOTS = (
    _make_guard_commit_cutset(PaperGuardOwner)
)
_GUARD_COMMIT_ENCODE = _wire_module.encode

_GUARD_COMMIT_READ_CELL = _make_guard_commit_cell_reader(PaperGuardOwner)


def _make_prepare_guard_activation() -> Callable[[PaperGuardOwner], _Prepared]:
    dispatch = _GUARD_DISPATCH_NATIVE
    check, preflight, binding_current = (
        dispatch.core,
        _owner_storage_preflight,
        _binding_current,
    )

    def prepare(owner: PaperGuardOwner) -> _Prepared:
        if not preflight(owner) or not check(owner._core_guards):  # noqa: SLF001 - fixed same-root owned integration
            raise PaperGuardUnavailable("initial guard preparation native storage changed")
        binding = owner._binding  # noqa: SLF001 - fixed same-root owned integration
        if owner._dispatch is not dispatch or binding is None or not binding_current(binding):  # noqa: SLF001 - fixed same-root owned integration
            raise PaperGuardUnavailable("initial guard preparation native binding changed")
        repository = owner._repository  # noqa: SLF001 - fixed same-root owned integration
        root = repository._capture_root()  # noqa: SLF001 - fixed same-root owned integration
        current = root.books[owner._book]  # noqa: SLF001 - fixed same-root owned integration
        virtual = current.virtual
        load, token = owner._load, owner._attempt_token  # noqa: SLF001 - fixed same-root owned integration
        if (
            type(virtual) is not _OwnedVirtual
            or load is None
            or token is None
            or not dispatch.registered(owner, root)
        ):
            raise PaperGuardUnavailable("initial guard preparation has no owned registration")
        prepared = dispatch.prepare(owner, root, current, virtual, load, token)
        owner._prepared = prepared  # noqa: SLF001 - fixed same-root owned integration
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


_PROFILE_SLOTS_CURRENT = _risk_slots_current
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
        _ConfigActive,
        _ConfigClosed,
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
            VirtualGenesisReceipt,
            AdmissionStamp,
            _NativeIdentityLink,
            _NativeStorage,
            _RiskSlotSnapshot,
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
                    "snapshot",
                    "guard_snapshot",
                    "_check_guard_model",
                    "_guard_current",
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
        "_derive_facts",
        "_copied_canary",
        "_declared_canary",
        "_guard_now",
        "_corrected_point",
        "_READ_BRACKET",
        "_PAPER_ACCOUNT_OF",
        "_PAPER_GUARD_SNAPSHOT",
        "VirtualGenesisUnavailable",
        "SystemClock",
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
            "_RiskSlotSnapshot",
            "_Prepared",
            "_PreparedAssociation",
            "_checked_composition",
            "_native_composition_descriptor",
            "_checked_load",
            "_binding_current",
            "_native_validate",
            "_record",
            "_capture_profile_slots",
            "_PROFILE_SLOTS_CURRENT",
            "_financial_anchor",
            "_initial_financial_current",
            "_prepare_guard_activation",
            "_copy_guard_activation_payload",
            "_LOAD_FIELDS",
            "_LOAD_DESCRIPTORS",
            "_GUARD_COMMIT_CELL_PARTS",
            "_GUARD_COMMIT_CUTSET_PARTS",
            "_GUARD_COMMIT_FINANCIAL_PARTS",
            "_GUARD_COMMIT_OWNER_VALUES",
            "_guard_commit_slots",
            "_guard_commit_native_keys",
            "_make_guard_map_retainer",
            "_make_guard_origin_retention",
            "_guard_commit_record_slots",
            "_guard_commit_evidence_keys",
            "_make_guard_evidence_visitor",
            "_guard_commit_capture_native",
            "_guard_commit_slots_current",
            "_guard_commit_storages_current",
            "_guard_commit_completion",
            "_make_guard_link_current",
            "_make_guard_evidence_current",
            "_make_guard_owner_current",
            "_guard_commit_require_finite",
            "_guard_commit_cutset_shape",
            "_guard_commit_evidence_entry",
            "_make_guard_commit_cutset",
            "_CAPTURE_GUARD_COMMIT",
            "_GUARD_COMMIT_SOURCE_CURRENT",
            "_GUARD_COMMIT_SLOTS",
            "_GUARD_COMMIT_ENCODE",
            "_make_guard_commit_cell",
            "_make_guard_commit_cell_reader",
            "_GUARD_COMMIT_READ_CELL",
            "_BIND_GUARD_COMMIT_OPERATIONS",
        )
        if positive
        else ()
    )
    namespace = globals()
    rows.extend((namespace, name, namespace[name]) for name in (*common, *extra_names))
    return tuple(rows)


_CONTROL_IMPORT_GUARDS = _capture_import_guards(positive=False)
_POSITIVE_IMPORT_GUARDS = _capture_import_guards(positive=True)
