"""Detached paper fee configuration values; construction establishes no source custody.

Pure explicit copiers validate original storage before reconstruction. Call them
off-lock. Heavy clock/genesis/payload/activation/view copying belongs to the
application owner, which must retain the actual native loader association.
Final-time, activation and view constructors perform no graph work or I/O.
"""

from dataclasses import dataclass, fields, is_dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final, Literal, cast

from math import isfinite
from types import GetSetDescriptorType

from pydantic import BaseModel

from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType
from trader_domain.risk_limits import (
    FAMILY_LIMIT_NAMES,
    LIMIT_FAMILIES,
    LIMIT_KEYS,
    LIMIT_PREFIX,
    METHOD_KEYS,
    SCALAR_LIMIT_FIELDS,
    DrawdownAction,
    FamilyLimits,
    LimitSetStatus,
    RiskLimitSet,
    RiskMethod,
    family_key,
)

from trader_domain.clock import (
    NS_PER_MS,
    ClockBracketRead,
    ClockOffsetSnapshot,
    ClockOffsetState,
    OffsetReason,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId
from trader_domain.virtual_account import VirtualGenesis, VirtualSeedOrigin

type PaperFeeKey = Literal["paper.fee.maker_rate", "paper.fee.taker_rate"]
type PaperConfigOriginSource = Literal["REGISTRY_DEFAULT", "CONFIG_ROW"]
type PaperConfigActorKind = Literal["HUMAN", "SYSTEM"]

_SHA256_HEX_LENGTH: Final = 64


class PaperConfigAvailability(StrEnum):
    """Inspection of retained local configuration, never admission permission."""

    UNAVAILABLE = "UNAVAILABLE"
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"


class PaperConfigUnavailableReason(StrEnum):
    """Explicit absence of an initial configured-model activation."""

    NOT_BOUND = "NOT_BOUND"
    NOT_ACTIVATED = "NOT_ACTIVATED"
    UNSUPPORTED_CLOCK = "UNSUPPORTED_CLOCK"
    ATTEMPT_FAILED = "ATTEMPT_FAILED"


class PaperConfigCloseReason(StrEnum):
    """Sticky local source controls; no actor authentication is implied."""

    SOURCE_CHANGED = "SOURCE_CHANGED"
    SOURCE_LOST = "SOURCE_LOST"
    RETIRED = "RETIRED"


class PaperConfigReloadStatus(StrEnum):
    """No configuration reload or reopening is implemented by this slice."""

    UNSUPPORTED = "UNSUPPORTED"


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperConfigRowOrigin:
    """One original row's neutral metadata; authorship is not authenticated."""

    key: str
    key_class: Literal["H"]
    type_name: Literal["decimal"]
    value_json: str
    version: int
    ts_utc_ns: int
    actor_kind: PaperConfigActorKind
    actor_role: None
    actor_episode_id: None
    rationale: str | None
    evidence_refs: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperConfigKeyOrigin:
    """Selected version plus exact supplied history in its original input order."""

    key: PaperFeeKey
    key_class: Literal["H"]
    type_name: Literal["decimal"]
    default_kind: Literal["VALUE"]
    default_value: Decimal
    registry_source: str
    selected_version: int
    source: PaperConfigOriginSource
    history: tuple[PaperConfigRowOrigin, ...]
    selected_history_index: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperFeeSelection:
    """Two configured model rates; public values do not prove a loader call."""

    book: RiskBook
    source_kind: Literal["PAPER_CONFIGURED_MODEL"]
    maker_rate: Decimal
    taker_rate: Decimal
    maker_origin: PaperConfigKeyOrigin
    taker_origin: PaperConfigKeyOrigin


type PaperRiskValue = (
    bool | int | Decimal | str | DrawdownAction
    | tuple[ContractFamily, ...] | tuple[MarginType, ...]
)

PAPER_RISK_CONTROL_KEYS: Final = (
    "risk.guard.facts_max_age_ms",
    "risk.guard.authority_margin_ms",
    "risk.guard.fence_margin",
    "data.max_age_ms.depth_snapshot",
    "data.max_age_ms.instrument_spec",
    "recon.account_max_age_ms",
    "exec.risk.max_verdict_age_ms",
    "exec.intent.ttl_s",
)
PAPER_RISK_KEYS: Final = (*LIMIT_KEYS, *METHOD_KEYS, *PAPER_RISK_CONTROL_KEYS)

# I-JSON's exact integer range is a representation bound, never a configured default.
_MAX_JSON_INTEGER: Final = (1 << 53) - 1
_BASE_MODEL_DICT_DESCRIPTOR: Final = cast(
    "GetSetDescriptorType", BaseModel.__dict__["__dict__"]
)
_LIMIT_FROM_VALUES: Final = RiskLimitSet.from_values
_METHOD_FROM_VALUES: Final = RiskMethod.from_values
_LIMIT_MODEL_FIELDS: Final = ("status", *SCALAR_LIMIT_FIELDS, "families")
_METHOD_MODEL_FIELDS: Final = (*METHOD_KEYS.values(), "ewma_lambda")
_FAMILY_MODEL_FIELDS: Final = ("family", *FAMILY_LIMIT_NAMES)
_LIMIT_INTEGER_FIELDS: Final = (
    "max_open_positions", "max_leverage", "loss_velocity_window_s",
    "max_consecutive_losses", "data_outage_trip_s", "data_outage_trip_episodes",
    "ai_invalid_trip_count", "ai_malformed_trip_count", "engine_fault_trip_count",
    "min_time_to_delivery_s", "tradfi_pre_close_cutoff_s", "new_listing_cooldown_hours",
)
_METHOD_INTEGER_FIELDS: Final = (
    "vol_half_life_bars", "vol_reference_days", "min_1h_bars", "corr_1h_bars",
    "corr_1h_min_bars", "corr_1d_bars", "corr_1d_min_bars", "cvar_max_days",
    "cvar_min_days", "funding_intervals", "kelly_n_min", "kelly_step_up_period_s",
    "kelly_recent_trades", "martingale_window_s", "verdict_max_age_ms",
    "brake_streak_losses", "brake_resume_trades", "brake_session_window_s",
    "trip_ai_window_s", "trip_engine_window_s",
)
_RISK_DURATION_FIELDS: Final = (
    ("facts_max_age_ns", NS_PER_MS, 1),
    ("authority_margin_ns", NS_PER_MS, 0),
    ("depth_snapshot_max_age_ns", NS_PER_MS, 1),
    ("instrument_max_age_ns", NS_PER_MS, 1),
    ("account_max_age_ns", NS_PER_MS, 1),
    ("execution_verdict_max_age_ns", NS_PER_MS, 1),
    ("intent_ttl_ns", 1_000_000_000, 1),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperRiskRowOrigin:
    """Original neutral row metadata, never authenticated source ownership."""

    key: str
    key_class: Literal["H"]
    type_name: str
    value_json: str
    version: int
    ts_utc_ns: int
    actor_kind: PaperConfigActorKind
    actor_role: None
    actor_episode_id: None
    rationale: str | None
    evidence_refs: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperRiskKeyOrigin:
    """A finite selected key and its supplied history, without reparsing old JSON."""

    key: str
    key_class: Literal["H", "C"]
    type_name: str
    default_kind: Literal["VALUE"]
    default_value: PaperRiskValue
    registry_source: str
    selected_version: int
    source: PaperConfigOriginSource
    history: tuple[PaperRiskRowOrigin, ...]
    selected_history_index: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperRiskControls:
    """Eight configured controls; no observed time, effective policy or admission."""

    facts_max_age_ns: int
    authority_margin_ns: int
    fence_margin: Decimal
    depth_snapshot_max_age_ns: int
    instrument_max_age_ns: int
    account_max_age_ns: int
    execution_verdict_max_age_ns: int
    intent_ttl_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperRiskSelection:
    """Configured hard limits/method/control values; construction grants no custody."""

    book: RiskBook
    source_kind: Literal["PAPER_CONFIGURED_MODEL"]
    configured_limits: RiskLimitSet
    method: RiskMethod
    controls: PaperRiskControls
    origins: tuple[PaperRiskKeyOrigin, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperConfigCoordinate:
    """One captured financial coordinate, not a source epoch or authority."""

    book: RiskBook
    revision: int
    audit_head: str


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperConfigActivationPayload:
    """Heavy original evidence prepared and copied entirely outside publication."""

    selection: PaperFeeSelection
    risk_selection: PaperRiskSelection
    genesis: VirtualGenesis
    seed_origin: VirtualSeedOrigin
    genesis_before: PaperConfigCoordinate
    genesis_after: PaperConfigCoordinate
    before: PaperConfigCoordinate
    after: PaperConfigCoordinate
    clock_source: VenueId
    clock_snapshot: ClockOffsetSnapshot
    preparation_read: ClockBracketRead
    selected_sample_index: int
    selected_offset_ns: int
    reference_state: ClockOffsetState
    reference_reasons: tuple[OffsetReason, ...]
    source_kind: Literal["PAPER_CONFIGURED_MODEL"]
    activation_time_basis: Literal["LOCAL_CONFIG_EFFECT"]
    exchange_rate_observed_at_utc_ns: None


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperConfigFinalTime:
    """Actual final scalar observations; no constructor hooks or pre-stamping."""

    monotonic_before_ns: int
    host_utc_ns: int
    monotonic_after_ns: int
    activation_utc_ns: int
    uncertainty_before_ns: int
    uncertainty_after_ns: int
    corrected_ms: int
    upper_uncertainty_ms: int
    usable_membership_stable: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperConfigActivation:
    """Small evidence shell; only its actual private owner can establish custody."""

    payload: PaperConfigActivationPayload
    final_time: PaperConfigFinalTime


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperConfigClosure:
    """Historical local closure with no invented clock observation."""

    book: RiskBook
    reason: PaperConfigCloseReason
    coordinate: PaperConfigCoordinate


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperConfigView:
    """A captured local state and financial coordinate, never current ENTRY."""

    book: RiskBook
    availability: PaperConfigAvailability
    activation: PaperConfigActivation | None
    unavailable_reason: PaperConfigUnavailableReason | None
    closure: PaperConfigClosure | None
    current_coordinate: PaperConfigCoordinate


def _storage[T](original: T, kind: type[T]) -> dict[str, object]:
    if type(original) is not kind or not is_dataclass(original) or isinstance(original, type):
        raise TypeError("paper configuration record classes must remain exact")
    names = tuple(field.name for field in fields(original))
    if vars(kind).get("__slots__") != names:
        raise TypeError("paper configuration records require their exact native slots")
    try:
        return {name: object.__getattribute__(original, name) for name in names}
    except AttributeError as exc:
        raise ValueError("paper configuration original fields must remain complete") from exc


def _text(value: object, *, nonempty: bool = False) -> str:
    if type(value) is not str:
        raise TypeError("paper configuration text must remain a native string")
    if nonempty and not value:
        raise ValueError("paper configuration metadata requires nonempty text")
    return value


def _integer(value: object, *, minimum: int | None = None) -> int:
    if type(value) is not int:
        raise TypeError("paper configuration coordinates require native integers")
    if minimum is not None and value < minimum:
        raise ValueError("paper configuration integer is below its required minimum")
    return value


def _tuple(value: object) -> tuple[object, ...]:
    if type(value) is not tuple:
        raise TypeError("paper configuration history requires a native tuple")
    return cast("tuple[object, ...]", value)


def _book(value: object) -> RiskBook:
    if type(value) is not RiskBook:
        raise TypeError("paper configuration needs its exact native RiskBook")
    if value not in (RiskBook.PAPER, RiskBook.SIMULATION):
        raise ValueError("paper configuration supports PAPER and SIMULATION only")
    return value


def _fee_key(value: object) -> PaperFeeKey:
    text = _text(value)
    if text not in ("paper.fee.maker_rate", "paper.fee.taker_rate"):
        raise ValueError("paper configuration has exactly its two fee keys")
    return cast("PaperFeeKey", text)


def _class_label(value: object) -> Literal["H"]:
    if _text(value) != "H":
        raise ValueError("paper fee row class is H")
    return "H"


def _type_name(value: object) -> Literal["decimal"]:
    if _text(value) != "decimal":
        raise ValueError("paper fee type label is decimal")
    return "decimal"


def _default_kind(value: object) -> Literal["VALUE"]:
    if _text(value) != "VALUE":
        raise ValueError("paper fee keys retain their explicit VALUE default descriptor")
    return "VALUE"


def _actor_kind(value: object) -> PaperConfigActorKind:
    text = _text(value)
    if text not in ("HUMAN", "SYSTEM"):
        raise ValueError("paper fee rows retain a legal class-H actor kind")
    return cast("PaperConfigActorKind", text)


def _origin_source(value: object) -> PaperConfigOriginSource:
    text = _text(value)
    if text not in ("REGISTRY_DEFAULT", "CONFIG_ROW"):
        raise ValueError("paper fee origin is explicit")
    return cast("PaperConfigOriginSource", text)


def _none(value: object) -> None:
    if value is not None:
        raise TypeError("paper fee metadata must retain its original None")


def _rate(value: object) -> Decimal:
    if type(value) is not Decimal:
        raise TypeError("paper fee rates require native Decimal values")
    if not value.is_finite() or not Decimal(0) <= value <= Decimal(1):
        raise ValueError("paper fee rates must be finite fractions in [0,1]")
    parts = value.as_tuple()
    if type(parts.exponent) is not int:
        raise TypeError("a finite paper fee rate requires its native integer exponent")
    return Decimal((parts.sign, parts.digits, parts.exponent))


def copy_paper_config_row(original: PaperConfigRowOrigin) -> PaperConfigRowOrigin:
    """Detach exact metadata without parsing or repairing historical JSON text."""
    raw = _storage(original, PaperConfigRowOrigin)
    rationale = raw["rationale"]
    _none(raw["actor_role"])
    _none(raw["actor_episode_id"])
    return PaperConfigRowOrigin(
        key=_fee_key(raw["key"]),
        key_class=_class_label(raw["key_class"]),
        type_name=_type_name(raw["type_name"]),
        value_json=_text(raw["value_json"]),
        version=_integer(raw["version"], minimum=1),
        ts_utc_ns=_integer(raw["ts_utc_ns"], minimum=0),
        actor_kind=_actor_kind(raw["actor_kind"]),
        actor_role=None,
        actor_episode_id=None,
        rationale=None if rationale is None else _text(rationale),
        evidence_refs=tuple(_text(item, nonempty=True) for item in _tuple(raw["evidence_refs"])),
    )


def copy_paper_config_key_origin(original: PaperConfigKeyOrigin) -> PaperConfigKeyOrigin:
    """Preserve complete supplied history and its one actual selected association."""
    raw = _storage(original, PaperConfigKeyOrigin)
    key = _fee_key(raw["key"])
    source = _origin_source(raw["source"])
    version = _integer(raw["selected_version"], minimum=0)
    history = tuple(
        copy_paper_config_row(cast("PaperConfigRowOrigin", item)) for item in _tuple(raw["history"])
    )
    selected = raw["selected_history_index"]
    if any(row.key != key for row in history):
        raise ValueError("paper fee history belongs to its one exact key")
    if source == "REGISTRY_DEFAULT":
        if version != 0 or history or selected is not None:
            raise ValueError("paper fee default has version zero, no history and no selected row")
        index = None
    else:
        index = _integer(selected, minimum=0)
        if (
            not history
            or sorted(row.version for row in history) != list(range(1, len(history) + 1))
            or version != len(history)
            or index >= len(history)
            or history[index].version != version
        ):
            raise ValueError("paper fee history must retain its complete actual selected version")
    return PaperConfigKeyOrigin(
        key=key,
        key_class=_class_label(raw["key_class"]),
        type_name=_type_name(raw["type_name"]),
        default_kind=_default_kind(raw["default_kind"]),
        default_value=_rate(raw["default_value"]),
        registry_source=_text(raw["registry_source"]),
        selected_version=version,
        source=source,
        history=history,
        selected_history_index=index,
    )


def copy_paper_fee_selection(original: PaperFeeSelection) -> PaperFeeSelection:
    """Copy two declared configured-model values; do not mint native load lineage."""
    raw = _storage(original, PaperFeeSelection)
    if _text(raw["source_kind"]) != "PAPER_CONFIGURED_MODEL":
        raise ValueError("paper fee values retain their configured model basis")
    maker = copy_paper_config_key_origin(cast("PaperConfigKeyOrigin", raw["maker_origin"]))
    taker = copy_paper_config_key_origin(cast("PaperConfigKeyOrigin", raw["taker_origin"]))
    if maker.key != "paper.fee.maker_rate" or taker.key != "paper.fee.taker_rate":
        raise ValueError("paper fee maker and taker retain their distinct original keys")
    maker_rate, taker_rate = _rate(raw["maker_rate"]), _rate(raw["taker_rate"])
    if (maker.source == "REGISTRY_DEFAULT" and maker_rate != maker.default_value) or (
        taker.source == "REGISTRY_DEFAULT" and taker_rate != taker.default_value
    ):
        raise ValueError("paper fee default selection must match its declared default value")
    return PaperFeeSelection(
        book=_book(raw["book"]),
        source_kind="PAPER_CONFIGURED_MODEL",
        maker_rate=maker_rate,
        taker_rate=taker_rate,
        maker_origin=maker,
        taker_origin=taker,
    )


def copy_paper_config_coordinate(original: PaperConfigCoordinate) -> PaperConfigCoordinate:
    """Detach a financial inspection coordinate without source-epoch semantics."""
    raw = _storage(original, PaperConfigCoordinate)
    head = _text(raw["audit_head"])
    if len(head) != _SHA256_HEX_LENGTH or any(char not in "0123456789abcdef" for char in head):
        raise ValueError("paper configuration retains an exact lowercase SHA256 audit head")
    return PaperConfigCoordinate(
        book=_book(raw["book"]),
        revision=_integer(raw["revision"], minimum=0),
        audit_head=head,
    )


def copy_paper_config_final_time(original: PaperConfigFinalTime) -> PaperConfigFinalTime:
    """Validate/copy supplied scalars off-lock; no source or signing proof follows."""
    raw = _storage(original, PaperConfigFinalTime)
    first = _integer(raw["monotonic_before_ns"])
    utc = _integer(raw["host_utc_ns"])
    last = _integer(raw["monotonic_after_ns"])
    corrected = _integer(raw["activation_utc_ns"], minimum=0)
    lower = _integer(raw["uncertainty_before_ns"], minimum=0)
    upper = _integer(raw["uncertainty_after_ns"], minimum=0)
    corrected_ms = _integer(raw["corrected_ms"], minimum=0)
    upper_ms = _integer(raw["upper_uncertainty_ms"], minimum=0)
    stable = raw["usable_membership_stable"]
    if type(stable) is not bool:
        raise TypeError("paper configuration membership result requires a native bool")
    if last < first or upper < lower:
        raise ValueError("paper configuration final bracket and uncertainty must remain ordered")
    if corrected_ms != corrected // NS_PER_MS or upper_ms != (upper + NS_PER_MS - 1) // NS_PER_MS:
        raise ValueError("paper configuration final integer projections must remain exact")
    return PaperConfigFinalTime(
        monotonic_before_ns=first,
        host_utc_ns=utc,
        monotonic_after_ns=last,
        activation_utc_ns=corrected,
        uncertainty_before_ns=lower,
        uncertainty_after_ns=upper,
        corrected_ms=corrected_ms,
        upper_uncertainty_ms=upper_ms,
        usable_membership_stable=stable,
    )
