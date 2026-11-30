# ruff: noqa: SLF001 -- The guard owns these repository publication/resource links.
"""One original offline guard profile on the same nondurable virtual root.

The local initial source grants no safe-box, signing, ENTRY or LIVE authority.
Public records and hashes carry inspection values, never native completion.

The profile (ceilings, steps, canary) is activated once. Guard facts are not:
every read derives them with the unchanged L0 paper_guard_snapshot over
paper_account_of(the current root) at the owned exchange-corrected clock, and
a commit binds only facts re-derived from the root it replaces (R11, P4 PLAN:1653,
1766, 1774). PAPER may be given the canary block copied from the last safe-box
facts; with none the canary is inactive and L0 notes "guard facts: PAPER (sbox
unavailable)".
"""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass, replace
from decimal import Decimal
from enum import Enum, StrEnum
from math import isfinite
from types import (
    MappingProxyType,
    MemberDescriptorType,
)
from typing import TYPE_CHECKING, Literal, cast

from pydantic import BaseModel

from trader.risk.commit_admission import same_financial_root
from trader.risk.memory_store import (
    AdmissionStamp,
    MemoryRiskRepository,
    _Book,
    _Root,
)
from trader.risk.paper_config import (
    _ConfigActive,
    _ConfigClosed,
    _ConfigUnavailable,
    _NativePaperConfigLoad,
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
class _NativePaperGuardLoad:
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
            fast_by_venue=proxy({venue: global_steps(fast=decimal(".02"), last_up_ns=None)}),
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


@dataclass(frozen=True, slots=True, repr=False)
class _PreparedAssociation:
    base: _Root
    virtual: _OwnedVirtual
    configuration: _ConfigActive
    registration: _NativePaperGuardLoad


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


@dataclass(frozen=True, slots=True)
class _Prepared:
    association: _PreparedAssociation
    token: object
    private_payload: PaperGuardActivationPayload
    public_payload: PaperGuardActivationPayload


def _unregistered_guard() -> _GuardState:
    return _GuardUnavailable(PaperGuardUnavailableReason.NOT_ACTIVATED, None)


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


def _install_state(root: _Root, book: RiskBook, state: _GuardState) -> _Root:
    """Publish one guard slot while preserving every latest financial/volatile slot."""
    previous = root.books[book]
    virtual = cast("_OwnedVirtual", previous.virtual)
    changed = replace(previous, virtual=replace(virtual, guard=state))
    return replace(root, books=MappingProxyType({**root.books, book: changed}))


def _initial_financial_current(root: _Root, book: _Book, receipt: VirtualGenesisReceipt) -> bool:
    return root.head == receipt.after.audit_head and book.revision == receipt.after.revision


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
) -> tuple[
    Mapping[VenueId, CanaryFacts] | CanaryFacts | None, CanarySource, CanaryOtherVenues | None
]:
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


def _declared_canary(
    facts: GuardFacts, origin: GuardOrigin
) -> MappingProxyType[VenueId, CanaryFacts] | None:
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


def _derive_facts(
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


class PaperGuardOwner:
    """One local guard activation; facts follow each current financial root."""

    def __init__(self, repository: MemoryRiskRepository, book: RiskBook) -> None:
        if (
            type(repository) is not MemoryRiskRepository
            or type(book) is not RiskBook
            or book not in (RiskBook.PAPER, RiskBook.SIMULATION)
            or book not in repository._virtual_accounts
        ):
            raise TypeError("initial guard requires the actual configured virtual owner")
        self._repository = repository
        self._book = book
        self._load: _NativePaperGuardLoad | None = None
        self._binding_started = False
        self._attempted = False
        self._attempt_token: object | None = None
        self._prepared: _Prepared | None = None
        self._static_positions = repository._virtual_accounts[book].static_positions()

    def _registered_in(self, root: _Root) -> bool:
        book = root.books.get(self._book)
        return (
            self._load is not None
            and book is not None
            and type(book.virtual) is _OwnedVirtual
            and _state(book.virtual).registration is self._load
        )

    def _register_native(self, load: _NativePaperGuardLoad) -> None:
        repository = self._repository
        with repository._publication:
            if self._binding_started or self._load is not None:
                raise PaperGuardUnavailable("initial guard registration is one-shot")
            self._binding_started = True
            base = repository._root
            current = base.books[self._book]
            virtual = current.virtual
            if type(virtual) is not _OwnedVirtual or _state(virtual).registration is not None:
                raise PaperGuardUnavailable("initial guard requires unregistered owned genesis")
        load.validate()
        if (
            not _initial_financial_current(base, current, virtual.receipt)
            or load.genesis is not virtual.receipt
            or load.configuration_load is not virtual.config.registration
            or load.clock is not repository._clock_controller._clock
            or load.risk_selection.book is not self._book
        ):
            raise PaperGuardUnavailable("initial guard source belongs to another owner")
        if type(load.clock) is SystemClock:
            if (
                type(virtual.config) is not _ConfigActive
                or load.configuration_activation is not virtual.config.activation
                or load.profile is None
            ):
                raise PaperGuardUnavailable("supported guard requires active configuration")
            reason = PaperGuardUnavailableReason.NOT_ACTIVATED
        else:
            if (
                type(virtual.config) is not _ConfigUnavailable
                or virtual.config.reason is not PaperConfigUnavailableReason.UNSUPPORTED_CLOCK
                or load.configuration_activation is not None
                or load.profile is not None
            ):
                raise PaperGuardUnavailable("unsupported guard requires unavailable configuration")
            reason = PaperGuardUnavailableReason.UNSUPPORTED_CLOCK
        load.validate()
        with repository._publication:
            latest = repository._root
            if (
                not same_financial_root(latest, base)
                or latest.books[self._book].virtual is not virtual
                or virtual.config.registration is not load.configuration_load
            ):
                raise PaperGuardUnavailable("initial guard registration is stale")
            self._load = load
            repository._root = _install_state(latest, self._book, _GuardUnavailable(reason, load))

    def capture(self) -> PaperGuardView:
        root = self._repository._capture_root()
        if not self._registered_in(root):
            raise PaperGuardUnavailable("initial guard has no registration")
        return _copy_guard_view(_view(root, self._book))

    def ceilings(self) -> CeilingView:
        view = self.capture()
        if view.availability is not PaperGuardAvailability.ACTIVE or view.activation is None:
            raise PaperGuardUnavailable("initial guard ceiling source is unavailable")
        return cast("CeilingView", _RAW_COPY(view.activation.payload.profile.ceilings))

    def guard_snapshot(
        self,
        canary: Mapping[VenueId, CanaryFacts] | None,
        canary_other_venues: CanaryOtherVenues | None,
    ) -> tuple[GuardFacts, GuardOrigin]:
        """Derive facts from the current owned root at one corrected clock read."""
        root = self._repository._capture_root()
        load = self._load
        if not self._registered_in(root) or load is None:
            raise PaperGuardUnavailable("initial guard has no facts source")
        view = _view(root, self._book)
        if view.availability is not PaperGuardAvailability.ACTIVE or view.activation is None:
            raise PaperGuardUnavailable("initial guard facts source is unavailable")
        facts, origin = _derive_facts(
            root,
            self._book,
            view.activation.payload.profile,
            self._static_positions,
            _guard_now(root, load.clock),
            canary,
            canary_other_venues,
        )
        return cast("GuardFacts", _RAW_COPY(facts)), cast("GuardOrigin", _RAW_COPY(origin))

    def snapshot(self) -> tuple[GuardFacts, GuardOrigin]:
        return self.guard_snapshot(None, None)

    def facts(self) -> GuardFacts:
        return self.snapshot()[0]

    def _guard_current(
        self, root: _Root, active: _GuardActive, _unused: object, _slots: tuple[()]
    ) -> bool:
        """The same actual owner, active configuration and financial publication."""
        repository, load = self._repository, self._load
        latest = repository._root
        if (
            load is None
            or not same_financial_root(latest, root)
            or repository._paper_guards.get(self._book) is not self
            or not self._registered_in(root)
        ):
            return False
        virtual = cast("_OwnedVirtual", root.books[self._book].virtual)
        association = active.prepared_association
        return (
            _state(virtual) is active
            and active.registration is load
            and virtual.receipt is association.virtual.receipt
            and virtual.receipt is load.genesis
            and virtual.config is association.configuration
            and type(virtual.config) is _ConfigActive
            and virtual.config.activation is load.configuration_activation
        )

    def _check_guard_model(
        self,
        root: _Root,
        ceiling: CeilingView | None,
        facts: GuardFacts | None,
        origin: GuardOrigin | None,
    ) -> tuple[_GuardActive, None, tuple[()]]:
        """Match the full declared financial operand to this root's derived facts."""
        if (
            type(ceiling) is not CeilingView
            or type(facts) is not GuardFacts
            or type(origin) is not GuardOrigin
        ):
            raise PaperGuardUnavailable("guard commit requires complete source types")
        book = root.books.get(self._book)
        if book is None or type(book.virtual) is not _OwnedVirtual:
            raise PaperGuardUnavailable("guard commit has no owned virtual source")
        active = _state(book.virtual)
        if type(active) is not _GuardActive:
            raise PaperGuardUnavailable("guard commit source is unavailable or closed")
        if (
            not self._guard_current(root, active, None, ())
            or _current_reason(root, self._book, active) is not None
        ):
            raise PaperGuardUnavailable("guard commit source or predecessor changed")
        payload = active.activation.payload
        encode = _wire_module.encode
        owned_facts, owned_origin = _derive_facts(
            root,
            self._book,
            payload.profile,
            self._static_positions,
            facts.as_of_ns,
            _declared_canary(facts, origin),
            origin.canary_other_venues,
        )
        if (
            encode(ceiling) != encode(payload.profile.ceilings)
            or encode(facts) != encode(owned_facts)
            or origin.book is not owned_origin.book
            or origin.source is not owned_origin.source
            or origin.virtual_account_hash != owned_origin.virtual_account_hash
            or origin.canary_source is not owned_origin.canary_source
            or origin.canary_other_venues is not owned_origin.canary_other_venues
        ):
            raise PaperGuardUnavailable("declared guard differs from this root's derived source")
        if not self._guard_current(root, active, None, ()):
            raise PaperGuardUnavailable("guard commit source changed during context matching")
        # Empty compatibility cells retain the caller's commit ABI, not authentication.
        return active, None, ()

    def close(self, reason: PaperGuardCloseReason) -> PaperGuardView:
        if type(reason) is not PaperGuardCloseReason:
            raise TypeError("initial guard closure requires its native reason")
        repository = self._repository
        with repository._publication:
            root = repository._root
            if not self._registered_in(root):
                raise PaperGuardUnavailable("initial guard closure requires registration")
            state = _state(cast("_OwnedVirtual", root.books[self._book].virtual))
            if type(state) is not _GuardClosed:
                registration = cast("_NativePaperGuardLoad", state.registration)
                closed = _GuardClosed(
                    registration,
                    _active(state),
                    PaperGuardClosure(reason=reason, coordinate=_coordinate(root, self._book)),
                )
                root = _install_state(root, self._book, closed)
                repository._root = root
        return _copy_guard_view(_view(root, self._book))

    def reload(self, *_args: object, **_kwargs: object) -> PaperGuardReloadStatus:
        return PaperGuardReloadStatus.UNSUPPORTED

    def _prepare(
        self,
        root: _Root,
        current: _Book,
        virtual: _OwnedVirtual,
        load: _NativePaperGuardLoad,
        token: object,
    ) -> _Prepared:
        load.validate()
        profile, configuration = load.profile, virtual.config
        if (
            not _initial_financial_current(root, current, virtual.receipt)
            or type(load.clock) is not SystemClock
            or profile is None
            or type(configuration) is not _ConfigActive
            or load.configuration_activation is not configuration.activation
            or load.genesis is not virtual.receipt
        ):
            raise PaperGuardUnavailable("initial guard has no supported positive source")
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
        return _Prepared(
            _PreparedAssociation(root, virtual, configuration, load),
            token,
            _copy_guard_activation_payload(payload),
            _copy_guard_activation_payload(payload),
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
            activation=None if activation is None else _copy_guard_activation(activation),
            coordinate=_coordinate(root, self._book),
            reason=reason,
        )

    def _retire(self, token: object) -> None:
        repository = self._repository
        with repository._publication:
            if self._attempt_token is not token:
                return
            root = repository._root
            if not self._registered_in(root):
                return
            state = _state(cast("_OwnedVirtual", root.books[self._book].virtual))
            if (
                type(state) is _GuardUnavailable
                and state.reason is not PaperGuardUnavailableReason.UNSUPPORTED_CLOCK
            ):
                repository._root = _install_state(
                    root,
                    self._book,
                    _GuardUnavailable(
                        PaperGuardUnavailableReason.ATTEMPT_FAILED, state.registration
                    ),
                )

    def _activate_initial_native(self) -> PaperGuardInitialResult:
        repository = self._repository
        token: object | None = None
        with repository._publication:
            root = repository._root
            if not self._registered_in(root):
                raise PaperGuardUnavailable("initial guard activation requires registration")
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
            return self._historical_result(root, status, activation, reason)
        if token is None:
            raise PaperGuardUnavailable("initial guard has no reserved attempt")
        try:
            return self._publish_initial(_prepare_guard_activation(self))
        finally:
            self._retire(token)

    def _publish_initial(self, prepared: _Prepared) -> PaperGuardInitialResult:
        repository, association = self._repository, prepared.association
        with repository._publication:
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
                not same_financial_root(root, association.base)
                or virtual is not association.virtual
                or virtual.config is not association.configuration
                or state.registration is not association.registration
                or self._load is not association.registration
                or self._attempt_token is not prepared.token
                or self._prepared is not prepared
            ):
                status, activation, reason = (
                    PaperGuardInitialStatus.STALE,
                    None,
                    PaperGuardUnavailableReason.ATTEMPT_FAILED,
                )
            else:
                coordinate = _coordinate(root, self._book)
                private = PaperGuardActivation(
                    payload=prepared.private_payload, coordinate=coordinate
                )
                public = PaperGuardActivation(
                    payload=prepared.public_payload, coordinate=coordinate
                )
                active = _GuardActive(association.registration, private, association)
                repository._root = _install_state(root, self._book, active)
                return PaperGuardInitialResult(
                    status=PaperGuardInitialStatus.INSTALLED,
                    activation=public,
                    coordinate=coordinate,
                    reason=None,
                )
        return self._historical_result(root, status, activation, reason)


def _prepare_guard_activation(owner: PaperGuardOwner) -> _Prepared:
    repository = owner._repository
    root = repository._capture_root()
    current = root.books[owner._book]
    virtual = current.virtual
    load, token = owner._load, owner._attempt_token
    if (
        type(virtual) is not _OwnedVirtual
        or load is None
        or token is None
        or not owner._registered_in(root)
    ):
        raise PaperGuardUnavailable("initial guard preparation has no owned registration")
    prepared = owner._prepare(root, current, virtual, load, token)
    owner._prepared = prepared
    return prepared


_build_initial_profile = _make_profile_builder()
