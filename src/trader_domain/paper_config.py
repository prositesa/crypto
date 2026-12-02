"""Detached paper configured values; construction establishes no source custody.

Pure explicit copiers validate original storage before reconstruction. Call them
off-lock. Heavy clock/genesis/payload/activation/view copying belongs to the
application owner, which must retain the actual native loader association.
Final-time, activation and view constructors perform no graph work or I/O.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields, is_dataclass
from decimal import Decimal
from enum import StrEnum
from math import isfinite
from types import GetSetDescriptorType, MemberDescriptorType
from typing import Final, Literal, cast

from pydantic import BaseModel, TypeAdapter

from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockBracketRead,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ClockOffsetState,
    OffsetReason,
    OffsetSample,
    _bracket_snapshot,
)
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType
from trader_domain.market_models import MAX_INT64
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import (
    FAMILY_LIMIT_NAMES,
    FAST_LIMIT_KEYS,
    LIMIT_FAMILIES,
    LIMIT_KEYS,
    LIMIT_PREFIX,
    METHOD_KEYS,
    SCALAR_LIMIT_FIELDS,
    DrawdownAction,
    FamilyLimits,
    FastLimits,
    LimitSetStatus,
    RiskLimitSet,
    RiskMethod,
    family_key,
    fast_limit_contradictions,
)
from trader_domain.risk_records import JsonObject, exact_decimal, plain_object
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
    bool
    | int
    | Decimal
    | str
    | DrawdownAction
    | tuple[ContractFamily, ...]
    | tuple[MarginType, ...]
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
# Optional extension: old recorded selections retain their exact original values/hash.
PAPER_OP2_KEYS: Final = (*FAST_LIMIT_KEYS, "data.max_age_ms.partial_depth")
PAPER_RISK_OP2_KEYS: Final = (*PAPER_RISK_KEYS, *PAPER_OP2_KEYS)
_FAST_MODEL_FIELDS: Final = ("risk_fraction_of_normal", "max_open_positions", "daily_loss_fraction")


def _risk_selection_keys(values: Mapping[str, object]) -> tuple[str, ...]:
    present = tuple(key for key in PAPER_OP2_KEYS if key in values)
    if present and len(present) != len(PAPER_OP2_KEYS):
        raise ValueError("OP2 configured selection requires the complete extension")
    return PAPER_RISK_OP2_KEYS if present else PAPER_RISK_KEYS


# I-JSON's exact integer range is a representation bound, never a configured default.
_MAX_JSON_INTEGER: Final = (1 << 53) - 1
_BASE_MODEL_DICT_DESCRIPTOR: Final = cast("GetSetDescriptorType", BaseModel.__dict__["__dict__"])
_MODEL_ALLOCATOR: Final = object.__new__
_BASE_MODEL_FIELDS_SET_DESCRIPTOR: Final = cast(
    "MemberDescriptorType", BaseModel.__dict__["__pydantic_fields_set__"]
)
_BASE_MODEL_EXTRA_DESCRIPTOR: Final = cast(
    "MemberDescriptorType", BaseModel.__dict__["__pydantic_extra__"]
)
_BASE_MODEL_PRIVATE_DESCRIPTOR: Final = cast(
    "MemberDescriptorType", BaseModel.__dict__["__pydantic_private__"]
)
_LIMIT_FROM_VALUES: Final = RiskLimitSet.from_values
_METHOD_FROM_VALUES: Final = RiskMethod.from_values
_LIMIT_MODEL_FIELDS: Final = ("status", *SCALAR_LIMIT_FIELDS, "families")
_METHOD_MODEL_FIELDS: Final = (*METHOD_KEYS.values(), "ewma_lambda")
_FAMILY_MODEL_FIELDS: Final = ("family", *FAMILY_LIMIT_NAMES)
_LIMIT_INTEGER_FIELDS: Final = (
    "max_open_positions",
    "max_leverage",
    "loss_velocity_window_s",
    "max_consecutive_losses",
    "data_outage_trip_s",
    "data_outage_trip_episodes",
    "ai_invalid_trip_count",
    "ai_malformed_trip_count",
    "engine_fault_trip_count",
    "min_time_to_delivery_s",
    "tradfi_pre_close_cutoff_s",
    "new_listing_cooldown_hours",
)
_METHOD_INTEGER_FIELDS: Final = (
    "vol_half_life_bars",
    "vol_reference_days",
    "min_1h_bars",
    "corr_1h_bars",
    "corr_1h_min_bars",
    "corr_1d_bars",
    "corr_1d_min_bars",
    "cvar_max_days",
    "cvar_min_days",
    "funding_intervals",
    "kelly_n_min",
    "kelly_step_up_period_s",
    "kelly_recent_trades",
    "martingale_window_s",
    "verdict_max_age_ms",
    "brake_streak_losses",
    "brake_resume_trades",
    "brake_session_window_s",
    "trip_ai_window_s",
    "trip_engine_window_s",
)
_RISK_DURATION_FIELDS: Final = (
    ("facts_max_age_ns", NS_PER_MS, 1),
    ("authority_margin_ns", NS_PER_MS, 0),
    ("depth_snapshot_max_age_ns", NS_PER_MS, 1),
    ("instrument_max_age_ns", NS_PER_MS, 1),
    ("account_max_age_ns", NS_PER_MS, 1),
    ("execution_verdict_max_age_ns", NS_PER_MS, 1),
    ("intent_ttl_ns", NS_PER_S, 1),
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
    partial_depth_max_age_ns: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PaperRiskSelection:
    """Configured hard limits/method/control values; construction grants no custody."""

    book: RiskBook
    source_kind: Literal["PAPER_CONFIGURED_MODEL"]
    configured_limits: RiskLimitSet
    method: RiskMethod
    controls: PaperRiskControls
    origins: tuple[PaperRiskKeyOrigin, ...]
    fast_limits: FastLimits | None = None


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


@dataclass(frozen=True, slots=True, kw_only=True)
class NativePaperConfigOrigins:
    """Audited native coordinates; their representation never establishes custody."""

    economic_genesis_id: str
    risk_genesis_id: str
    risk_publication_id: str
    risk_audit_sequence: int
    risk_payload_sha256: str
    economic_event_id: str
    economic_audit_sequence: int
    economic_cut_sha256: str
    policy_sha256: str
    configuration_audit_sequence: int
    configuration_audit_head: str
    prior_configuration_id: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class NativePaperConfigActivation:
    """A distinct native activation, with no invented virtual-account genesis.

    The original native owner must authenticate the loaded configuration, actual
    clock operation and successful FULL publication. This codec supplies none of
    those permissions, including when every supplied digest agrees.
    """

    format: Literal["trader.native-paper-configuration.v1"]
    book: RiskBook
    origins: NativePaperConfigOrigins
    selection: PaperFeeSelection
    risk_selection: PaperRiskSelection
    clock_source: VenueId
    clock_snapshot: ClockOffsetSnapshot
    preparation_read: ClockBracketRead
    selected_sample_index: int
    selected_offset_ns: int
    final_time: PaperConfigFinalTime


@dataclass(frozen=True, slots=True, kw_only=True)
class NativePaperConfigView:
    """Current inspection from an actual owner, never an entry approval."""

    book: RiskBook
    availability: PaperConfigAvailability
    activation: NativePaperConfigActivation | None
    publication_id: str | None


# These schemas are fixed code metadata. Every call still validates/serializes its
# actual DATA; a Writer job must not rebuild each schema for every clock sample.
_NATIVE_ORIGINS_ADAPTER: Final = TypeAdapter(NativePaperConfigOrigins)
_NATIVE_BRACKET_ADAPTER: Final = TypeAdapter(ClockBracketRead)
_NATIVE_FINAL_TIME_ADAPTER: Final = TypeAdapter(PaperConfigFinalTime)
_NATIVE_OFFSET_SAMPLE_ADAPTER: Final = TypeAdapter(OffsetSample)
_NATIVE_RISK_ROW_ADAPTER: Final = TypeAdapter(PaperRiskRowOrigin)


def native_paper_configuration_bytes(value: NativePaperConfigActivation) -> bytes:  # noqa: C901, PLR0912 -- Closed finite DATA validation, not an authority check.
    """Closed canonical DATA encoding; preserve every original legacy codec."""
    if type(value) is not NativePaperConfigActivation or value.book is not RiskBook.PAPER:
        raise ValueError("native configuration requires its distinct PAPER record")
    selection = copy_paper_fee_selection(value.selection)
    risk = copy_paper_risk_selection(value.risk_selection)
    final_time = copy_paper_config_final_time(value.final_time)
    preparation = value.preparation_read
    if type(preparation) is not ClockBracketRead:
        raise ValueError("native configuration requires an original bracket record")
    preparation = ClockBracketRead(
        monotonic_before_ns=preparation.monotonic_before_ns,
        host_utc_ns=preparation.host_utc_ns,
        monotonic_after_ns=preparation.monotonic_after_ns,
    )
    if selection.book is not value.book or risk.book is not value.book:
        raise ValueError("native configuration selections belong to another book")
    origins = value.origins
    if type(origins) is not NativePaperConfigOrigins:
        raise ValueError("native configuration requires exact origin records")
    for name in (
        "economic_genesis_id",
        "risk_genesis_id",
        "risk_publication_id",
        "risk_payload_sha256",
        "economic_event_id",
        "economic_cut_sha256",
        "policy_sha256",
        "configuration_audit_head",
    ):
        digest = getattr(origins, name)
        if (
            type(digest) is not str
            or len(digest) != _SHA256_HEX_LENGTH
            or any(char not in "0123456789abcdef" for char in digest)
        ):
            raise ValueError("native configuration origin must retain its exact digest")
    for sequence in (origins.risk_audit_sequence, origins.economic_audit_sequence):
        if type(sequence) is not int or not 0 < sequence <= MAX_INT64:
            raise ValueError("native configuration needs original audit coordinates")
    if (
        type(origins.configuration_audit_sequence) is not int
        or not 0 <= origins.configuration_audit_sequence <= MAX_INT64
    ):
        raise ValueError("native configuration needs its original Core audit coordinate")
    prior = origins.prior_configuration_id
    if prior is not None and (
        type(prior) is not str
        or len(prior) != _SHA256_HEX_LENGTH
        or any(char not in "0123456789abcdef" for char in prior)
    ):
        raise ValueError("native configuration predecessor is malformed")
    # The original model/copiers validate snapshot/sample and selected config
    # DATA; the actual native publisher separately checks the original plan.
    snapshot = value.clock_snapshot
    if type(snapshot) is not ClockOffsetSnapshot or value.clock_source is not VenueId.BINANCE:
        raise ValueError("native configuration requires the original clock source")
    if (
        type(value.selected_sample_index) is not int
        or not 0 <= value.selected_sample_index < len(snapshot.samples)
        or type(value.selected_offset_ns) is not int
        or snapshot.samples[value.selected_sample_index].offset_ns != value.selected_offset_ns
        or type(value.final_time) is not PaperConfigFinalTime
        or value.final_time.usable_membership_stable is not True
        or not 0 <= value.final_time.activation_utc_ns <= MAX_INT64
    ):
        raise ValueError("native configuration clock DATA is incoherent")
    if type(value.format) is not str or value.format != "trader.native-paper-configuration.v1":
        raise ValueError("native configuration requires its exact DATA format")
    return canonical_bytes(
        plain_object(
            {
                "format": value.format,
                "book": value.book,
                "origins": loads_strict(
                    _NATIVE_ORIGINS_ADAPTER.dump_json(origins, warnings="error")
                ),
                "selection": paper_fee_selection_record(selection),
                "risk_selection": native_paper_risk_selection_record(risk),
                "clock_source": value.clock_source,
                "clock_snapshot": _native_configuration_clock_record(snapshot),
                "preparation_read": loads_strict(
                    _NATIVE_BRACKET_ADAPTER.dump_json(preparation, warnings="error")
                ),
                "selected_sample_index": value.selected_sample_index,
                "selected_offset_ns": value.selected_offset_ns,
                "final_time": loads_strict(
                    _NATIVE_FINAL_TIME_ADAPTER.dump_json(final_time, warnings="error")
                ),
            }
        )
    )


def native_paper_configuration_from_bytes(raw: bytes) -> NativePaperConfigActivation:
    """Strict round-trip rejects ignored extra fields at every original nesting."""
    if type(raw) is not bytes or canonical_bytes(loads_strict(raw)) != raw:
        raise ValueError("native configuration requires canonical bytes")
    record = _fee_record(
        loads_strict(raw), tuple(field.name for field in fields(NativePaperConfigActivation))
    )
    value = NativePaperConfigActivation(
        format=cast('Literal["trader.native-paper-configuration.v1"]', _text(record["format"])),
        book=RiskBook(_text(record["book"])),
        origins=_NATIVE_ORIGINS_ADAPTER.validate_json(
            canonical_bytes(record["origins"]), strict=True
        ),
        selection=paper_fee_selection_from_record(
            _fee_record(record["selection"], _FEE_SELECTION_RECORD_FIELDS)
        ),
        risk_selection=native_paper_risk_selection_from_record(record["risk_selection"]),
        clock_source=VenueId(_text(record["clock_source"])),
        clock_snapshot=_native_configuration_clock_from_record(record["clock_snapshot"]),
        preparation_read=_NATIVE_BRACKET_ADAPTER.validate_json(
            canonical_bytes(record["preparation_read"]), strict=True
        ),
        selected_sample_index=_integer(record["selected_sample_index"], minimum=0),
        selected_offset_ns=cast("int", record["selected_offset_ns"]),
        final_time=_NATIVE_FINAL_TIME_ADAPTER.validate_json(
            canonical_bytes(record["final_time"]), strict=True
        ),
    )
    if native_paper_configuration_bytes(value) != raw:
        raise ValueError("native configuration contains non-original DATA")
    return value


def _native_configuration_clock_record(snapshot: ClockOffsetSnapshot) -> JsonObject:
    original = _bracket_snapshot(snapshot)
    policy = original.policy.model_dump(mode="python", warnings="error")
    fraction = policy.pop("degraded_fraction")
    if type(fraction) is not float or not isfinite(fraction):
        raise ValueError("native clock policy requires its exact finite original float")
    policy["degraded_fraction_hex"] = fraction.hex()
    return plain_object(
        {
            "policy": policy,
            "samples": [
                loads_strict(_NATIVE_OFFSET_SAMPLE_ADAPTER.dump_json(sample, warnings="error"))
                for sample in original.samples
            ],
            "invalidated": original.invalidated,
        }
    )


def _native_configuration_clock_from_record(value: object) -> ClockOffsetSnapshot:
    record = _fee_record(value, ("policy", "samples", "invalidated"))
    names = tuple(name for name in ClockOffsetPolicy.model_fields if name != "degraded_fraction")
    policy = _fee_record(record["policy"], (*names, "degraded_fraction_hex"))
    fraction = float.fromhex(_text(policy.pop("degraded_fraction_hex")))
    policy["degraded_fraction"] = fraction
    original_policy = ClockOffsetPolicy.model_validate(policy, strict=True)
    samples = tuple(
        _NATIVE_OFFSET_SAMPLE_ADAPTER.validate_json(canonical_bytes(item), strict=True)
        for item in _fee_record_rows(record["samples"])
    )
    invalidated = record["invalidated"]
    if type(invalidated) is not bool:
        raise ValueError("native clock invalidation is an original bool")
    return ClockOffsetSnapshot(policy=original_policy, samples=samples, invalidated=invalidated)


def _native_risk_value_from_record(key: str, value: object) -> PaperRiskValue:
    _, kind = _risk_key_shape(key)
    if kind == "decimal":
        decoded: object = Decimal(_text(value))
    elif kind == "enum:DrawdownAction":
        decoded = DrawdownAction(_text(value))
    elif kind == "list[enum:ContractFamily]":
        decoded = tuple(ContractFamily(_text(item)) for item in _fee_record_rows(value))
    elif kind == "list[enum:MarginType]":
        decoded = tuple(MarginType(_text(item)) for item in _fee_record_rows(value))
    else:
        decoded = value
    return _risk_value(key, decoded)


def native_paper_risk_selection_record(original: PaperRiskSelection) -> JsonObject:
    """Persist original finite compiler INPUTS, never derived EWMA float/math."""
    selected = copy_paper_risk_selection(original)
    limits, status = _risk_limit_values(selected.configured_limits)
    values = {
        **limits,
        **_risk_method_values(selected.method),
        **_risk_control_values(selected.controls),
        **({} if selected.fast_limits is None else selected.fast_limits.to_values()),
    }
    values = {key: str(value) if type(value) is Decimal else value for key, value in values.items()}
    origins = []
    for origin in selected.origins:
        record = {field.name: getattr(origin, field.name) for field in fields(PaperRiskKeyOrigin)}
        if type(origin.default_value) is Decimal:
            record["default_value"] = str(origin.default_value)
        record["history"] = [
            loads_strict(_NATIVE_RISK_ROW_ADAPTER.dump_json(row, warnings="error"))
            for row in origin.history
        ]
        origins.append(plain_object(record))
    return plain_object(
        {
            "book": selected.book,
            "source_kind": selected.source_kind,
            "status": status,
            "values": values,
            "origins": origins,
        }
    )


def native_paper_risk_selection_from_record(value: object) -> PaperRiskSelection:
    record = _fee_record(value, ("book", "source_kind", "status", "values", "origins"))
    if type(record["values"]) is not dict:
        raise TypeError("native risk values require an object")
    raw_values = cast("dict[str, object]", record["values"])
    selected_keys = _risk_selection_keys(raw_values)
    raw_values = _fee_record(raw_values, selected_keys)
    values = {key: _native_risk_value_from_record(key, raw_values[key]) for key in selected_keys}
    origins = []
    for item in _fee_record_rows(record["origins"]):
        raw = _fee_record(item, tuple(field.name for field in fields(PaperRiskKeyOrigin)))
        key = _text(raw["key"])
        cls, kind = _risk_key_shape(key)
        if raw["key_class"] != cls or raw["type_name"] != kind:
            raise ValueError("native risk origin changed its original finite type")
        history = tuple(
            _NATIVE_RISK_ROW_ADAPTER.validate_json(canonical_bytes(row), strict=True)
            for row in _fee_record_rows(raw["history"])
        )
        selected_index = raw["selected_history_index"]
        origin = PaperRiskKeyOrigin(
            key=key,
            key_class=cast('Literal["H", "C"]', cls),
            type_name=kind,
            default_kind=_default_kind(raw["default_kind"]),
            default_value=_native_risk_value_from_record(key, raw["default_value"]),
            registry_source=_text(raw["registry_source"]),
            selected_version=_integer(raw["selected_version"], minimum=0),
            source=_origin_source(raw["source"]),
            history=history,
            selected_history_index=None
            if selected_index is None
            else _integer(selected_index, minimum=0),
        )
        origins.append(copy_paper_risk_key_origin(origin))
    if record["source_kind"] != "PAPER_CONFIGURED_MODEL":
        raise ValueError("native risk selection requires original configured basis")
    return copy_paper_risk_selection(
        PaperRiskSelection(
            book=RiskBook(_text(record["book"])),
            source_kind="PAPER_CONFIGURED_MODEL",
            configured_limits=_LIMIT_FROM_VALUES(
                values, status=LimitSetStatus(_text(record["status"]))
            ),
            method=_METHOD_FROM_VALUES(values),
            controls=_risk_controls_from_values(values),
            origins=tuple(origins),
            fast_limits=FastLimits.from_values(values) if FAST_LIMIT_KEYS[0] in values else None,
        )
    )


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


_FEE_SELECTION_RECORD_FIELDS = (
    "book",
    "source_kind",
    "maker_rate",
    "taker_rate",
    "maker_origin",
    "taker_origin",
)
_FEE_ORIGIN_RECORD_FIELDS = (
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
_FEE_ROW_RECORD_FIELDS = (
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


def _fee_record(value: object, names: tuple[str, ...]) -> dict[str, object]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise TypeError("paper fee records require exact plain string-keyed objects")
    raw = cast("dict[str, object]", value)
    if set(raw) != set(names):
        raise ValueError("paper fee record members must be exact and complete")
    return raw


def _fee_record_rows(value: object) -> list[object]:
    if type(value) is not list:
        raise TypeError("paper fee record arrays require their original JSON list")
    return cast("list[object]", value)


def _fee_record_rate(value: object) -> Decimal:
    return _rate(exact_decimal(_text(value)))


def _fee_row_record(row: PaperConfigRowOrigin) -> dict[str, object]:
    return {
        "key": row.key,
        "key_class": row.key_class,
        "type_name": row.type_name,
        "value_json": row.value_json,
        "version": row.version,
        "ts_utc_ns": row.ts_utc_ns,
        "actor_kind": row.actor_kind,
        "actor_role": row.actor_role,
        "actor_episode_id": row.actor_episode_id,
        "rationale": row.rationale,
        "evidence_refs": row.evidence_refs,
    }


def _fee_origin_record(origin: PaperConfigKeyOrigin) -> dict[str, object]:
    return {
        "key": origin.key,
        "key_class": origin.key_class,
        "type_name": origin.type_name,
        "default_kind": origin.default_kind,
        "default_value": origin.default_value,
        "registry_source": origin.registry_source,
        "selected_version": origin.selected_version,
        "source": origin.source,
        "history": [_fee_row_record(row) for row in origin.history],
        "selected_history_index": origin.selected_history_index,
    }


def paper_fee_selection_record(selection: PaperFeeSelection) -> JsonObject:
    """Encode the six existing members; this is historical evidence, not custody."""
    selected = copy_paper_fee_selection(selection)
    return plain_object(
        {
            "book": selected.book,
            "source_kind": selected.source_kind,
            "maker_rate": selected.maker_rate,
            "taker_rate": selected.taker_rate,
            "maker_origin": _fee_origin_record(selected.maker_origin),
            "taker_origin": _fee_origin_record(selected.taker_origin),
        }
    )


def _fee_row_from_record(value: object) -> PaperConfigRowOrigin:
    raw = _fee_record(value, _FEE_ROW_RECORD_FIELDS)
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
        rationale=None if raw["rationale"] is None else _text(raw["rationale"]),
        evidence_refs=tuple(
            _text(item, nonempty=True) for item in _fee_record_rows(raw["evidence_refs"])
        ),
    )


def _fee_origin_from_record(value: object) -> PaperConfigKeyOrigin:
    raw = _fee_record(value, _FEE_ORIGIN_RECORD_FIELDS)
    selected = raw["selected_history_index"]
    return PaperConfigKeyOrigin(
        key=_fee_key(raw["key"]),
        key_class=_class_label(raw["key_class"]),
        type_name=_type_name(raw["type_name"]),
        default_kind=_default_kind(raw["default_kind"]),
        default_value=_fee_record_rate(raw["default_value"]),
        registry_source=_text(raw["registry_source"]),
        selected_version=_integer(raw["selected_version"], minimum=0),
        source=_origin_source(raw["source"]),
        history=tuple(_fee_row_from_record(row) for row in _fee_record_rows(raw["history"])),
        selected_history_index=None if selected is None else _integer(selected, minimum=0),
    )


def paper_fee_selection_from_record(record: Mapping[str, object]) -> PaperFeeSelection:
    """Decode complete original metadata; never parse historical value_json or load config."""
    raw = _fee_record(record, _FEE_SELECTION_RECORD_FIELDS)
    if _text(raw["source_kind"]) != "PAPER_CONFIGURED_MODEL":
        raise ValueError("paper fee record retains its configured model basis")
    return copy_paper_fee_selection(
        PaperFeeSelection(
            book=RiskBook(_text(raw["book"])),
            source_kind="PAPER_CONFIGURED_MODEL",
            maker_rate=_fee_record_rate(raw["maker_rate"]),
            taker_rate=_fee_record_rate(raw["taker_rate"]),
            maker_origin=_fee_origin_from_record(raw["maker_origin"]),
            taker_origin=_fee_origin_from_record(raw["taker_origin"]),
        )
    )


def paper_fee_model_record(selection: PaperFeeSelection, effective_at_utc_ns: int) -> JsonObject:
    """A finite local-model declaration; no ACTIVE status or exchange observation."""
    selected = copy_paper_fee_selection(selection)
    if selected.book not in (RiskBook.PAPER, RiskBook.SIMULATION):
        raise ValueError("this local fee model supports PAPER and SIMULATION only")
    at = _integer(effective_at_utc_ns, minimum=0)
    if at > MAX_INT64:
        raise ValueError("local fee effect must fit the existing FeeRates time type")
    return plain_object(
        {
            "basis": "LOCAL_CONFIG_EFFECT",
            "selection": paper_fee_selection_record(selected),
            "effective_at_utc_ns": at,
        }
    )


def paper_fee_model_from_record(record: Mapping[str, object]) -> tuple[PaperFeeSelection, int]:
    """Restore a declared model only; ownership/current source needs its native owner."""
    raw = _fee_record(record, ("basis", "selection", "effective_at_utc_ns"))
    if _text(raw["basis"]) != "LOCAL_CONFIG_EFFECT":
        raise ValueError("paper model effect is never an exchange fee observation")
    selected = paper_fee_selection_from_record(
        _fee_record(raw["selection"], _FEE_SELECTION_RECORD_FIELDS)
    )
    at = _integer(raw["effective_at_utc_ns"], minimum=0)
    paper_fee_model_record(selected, at)
    return selected, at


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


def _risk_decimal(value: object) -> Decimal:
    if type(value) is not Decimal or not value.is_finite():
        raise TypeError("paper risk numbers require exact native finite Decimal")
    parts = value.as_tuple()
    if type(parts.exponent) is not int:
        raise TypeError("paper risk decimal exponent must remain native")
    return Decimal((parts.sign, parts.digits, parts.exponent))


def _risk_enum_tuple[E: StrEnum](
    value: object, kind: type[E], allowed: tuple[E, ...]
) -> tuple[E, ...]:
    items = _tuple(value)
    if not items or any(type(item) is not kind for item in items):
        raise TypeError("paper risk lists require a native tuple of exact enum members")
    if len(set(items)) != len(items) or any(item not in allowed for item in items):
        raise ValueError("paper risk lists require distinct supported members")
    return tuple(cast("E", item) for item in items)


def _risk_field_kind(name: str, *, method: bool = False) -> str:
    if method:
        return (
            "str"
            if name == "stats_timeframe"
            else "int"
            if name in _METHOD_INTEGER_FIELDS
            else "decimal"
        )
    if name in _LIMIT_INTEGER_FIELDS or name == "max_leverage":
        kind = "int"
    elif name == "allowed_families":
        kind = "list[enum:ContractFamily]"
    elif name == "allowed_margin_types":
        kind = "list[enum:MarginType]"
    elif name == "drawdown_breach_action":
        kind = "enum:DrawdownAction"
    elif name == "tradfi_closed_session_entries":
        kind = "bool"
    else:
        kind = "decimal"
    return kind


def _risk_key_shape(key: object) -> tuple[str, str]:
    name = _text(key)
    if name in FAST_LIMIT_KEYS:
        return "H", "int" if name.endswith("max_open_positions") else "decimal"
    if name == "data.max_age_ms.partial_depth":
        return "H", "int"
    if name in LIMIT_KEYS:
        return "H", _risk_field_kind(name.rsplit(".", 1)[-1])
    if name in METHOD_KEYS:
        return "C", _risk_field_kind(METHOD_KEYS[name], method=True)
    if name in PAPER_RISK_CONTROL_KEYS:
        return "H", "decimal" if name == "risk.guard.fence_margin" else "int"
    raise ValueError("paper risk origins require the exact finite selected key set")


def _risk_value(key: str, value: object) -> PaperRiskValue:
    _, kind = _risk_key_shape(key)
    result: PaperRiskValue
    if kind == "decimal":
        result = _risk_decimal(value)
    elif kind == "int":
        result = _integer(value, minimum=0)
    elif kind == "bool":
        if type(value) is not bool:
            raise TypeError("paper risk flags require exact native bool")
        result = value
    elif kind == "str":
        if type(value) is not str or value != "1h":
            raise TypeError("paper risk method retains its original native 1h text")
        result = value
    elif kind == "enum:DrawdownAction":
        if type(value) is not DrawdownAction:
            raise TypeError("paper risk action requires its exact native enum")
        result = value
    elif kind == "list[enum:ContractFamily]":
        result = _risk_enum_tuple(value, ContractFamily, LIMIT_FAMILIES)
    else:
        result = _risk_enum_tuple(value, MarginType, (MarginType.ISOLATED, MarginType.CROSSED))
    return result


def _risk_model_storage(
    original: object, kind: type[BaseModel], names: tuple[str, ...]
) -> dict[str, object]:
    if (
        kind not in (RiskLimitSet, RiskMethod, FamilyLimits, FastLimits)
        or type(original) is not kind
        or type(_BASE_MODEL_DICT_DESCRIPTOR) is not GetSetDescriptorType
    ):
        raise TypeError("paper risk models require exact native classes and dictionary storage")
    raw: object = _BASE_MODEL_DICT_DESCRIPTOR.__get__(original, kind)
    if type(raw) is not dict or set(raw) != set(names):
        raise ValueError("paper risk original model fields must remain complete and exact")
    return cast("dict[str, object]", raw)


def _risk_limit_values(original: RiskLimitSet) -> tuple[dict[str, object], LimitSetStatus]:
    raw = _risk_model_storage(original, RiskLimitSet, _LIMIT_MODEL_FIELDS)
    status = raw["status"]
    if type(status) is not LimitSetStatus or status not in (
        LimitSetStatus.REGISTRY_DEFAULT,
        LimitSetStatus.USER_SET,
    ):
        raise ValueError("paper configured hard limits cannot mint LIVE confirmation")
    values: dict[str, object] = {
        LIMIT_PREFIX + name: _risk_value(LIMIT_PREFIX + name, raw[name])
        for name in SCALAR_LIMIT_FIELDS
    }
    families = _tuple(raw["families"])
    if len(families) != len(LIMIT_FAMILIES):
        raise ValueError("paper risk model requires every declared family")
    for family, entry in zip(LIMIT_FAMILIES, families, strict=True):
        fields = _risk_model_storage(entry, FamilyLimits, _FAMILY_MODEL_FIELDS)
        if type(fields["family"]) is not ContractFamily or fields["family"] is not family:
            raise ValueError("paper risk families retain their canonical typed order")
        for name in FAMILY_LIMIT_NAMES:
            key = family_key(family, name)
            values[key] = _risk_value(key, fields[name])
    return values, status


def _risk_method_values(original: RiskMethod) -> dict[str, object]:
    raw = _risk_model_storage(original, RiskMethod, _METHOD_MODEL_FIELDS)
    if type(raw["stats_timeframe"]) is not Timeframe or raw["stats_timeframe"] is not Timeframe.H1:
        raise TypeError("paper risk typed timeframe remains exact native H1")
    decay = raw["ewma_lambda"]
    if type(decay) is not float or not isfinite(decay):
        raise TypeError("paper risk derived EWMA requires exact native finite float")
    return {
        key: _risk_value(key, "1h" if name == "stats_timeframe" else raw[name])
        for key, name in METHOD_KEYS.items()
    }


def _same_risk_scalar(left: object, right: object) -> bool:
    if left is None or type(left) in (bool, int, str):
        return bool(left == right)
    if type(left) is Decimal and type(right) is Decimal:
        return left.is_finite() and right.is_finite() and left.as_tuple() == right.as_tuple()
    if type(left) is float and type(right) is float:
        return isfinite(left) and isfinite(right) and left.hex() == right.hex()
    return left is right


def _same_risk_objects(left: object, right: object) -> bool:
    for kind, names in (
        (RiskLimitSet, _LIMIT_MODEL_FIELDS),
        (RiskMethod, _METHOD_MODEL_FIELDS),
        (FamilyLimits, _FAMILY_MODEL_FIELDS),
        (FastLimits, _FAST_MODEL_FIELDS),
    ):
        if type(left) is kind:
            mine = _risk_model_storage(left, kind, names)
            theirs = _risk_model_storage(right, kind, names)
            return all(_same_risk_native(mine[name], theirs[name]) for name in names)
    for record in (PaperRiskSelection, PaperRiskControls, PaperRiskKeyOrigin, PaperRiskRowOrigin):
        if type(left) is record:
            mine, theirs = _storage(left, record), _storage(right, record)
            return all(_same_risk_native(value, theirs[name]) for name, value in mine.items())
    raise TypeError("paper risk equality supports only its finite native field shapes")


def _same_risk_native(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if left is None or type(left) in (
        bool,
        int,
        str,
        Decimal,
        float,
        RiskBook,
        DrawdownAction,
        ContractFamily,
        MarginType,
        LimitSetStatus,
        Timeframe,
    ):
        return _same_risk_scalar(left, right)
    if type(left) is tuple and type(right) is tuple:
        return len(left) == len(right) and all(
            _same_risk_native(a, b) for a, b in zip(left, right, strict=True)
        )
    return _same_risk_objects(left, right)


def copy_paper_risk_row(original: PaperRiskRowOrigin) -> PaperRiskRowOrigin:
    """Copy finite class-H row labels without parsing historical value JSON."""
    raw = _storage(original, PaperRiskRowOrigin)
    key = _text(raw["key"])
    cls, kind = _risk_key_shape(key)
    if cls != "H" or _text(raw["key_class"]) != cls or _text(raw["type_name"]) != kind:
        raise ValueError("paper risk rows retain their exact class-H key shape")
    actor = _actor_kind(raw["actor_kind"])
    if (key in LIMIT_KEYS or key.startswith("risk.guard.")) and actor != "HUMAN":
        raise ValueError("hard-limit and guard rows retain HUMAN-only declared metadata")
    _none(raw["actor_role"])
    _none(raw["actor_episode_id"])
    rationale = raw["rationale"]
    return PaperRiskRowOrigin(
        key=key,
        key_class="H",
        type_name=kind,
        value_json=_text(raw["value_json"]),
        version=_integer(raw["version"], minimum=1),
        ts_utc_ns=_integer(raw["ts_utc_ns"], minimum=0),
        actor_kind=actor,
        actor_role=None,
        actor_episode_id=None,
        rationale=None if rationale is None else _text(rationale),
        evidence_refs=tuple(_text(item, nonempty=True) for item in _tuple(raw["evidence_refs"])),
    )


def copy_paper_risk_key_origin(original: PaperRiskKeyOrigin) -> PaperRiskKeyOrigin:
    """Detach finite key metadata; neutral values cannot authenticate registry lineage."""
    raw = _storage(original, PaperRiskKeyOrigin)
    key = _text(raw["key"])
    cls, kind = _risk_key_shape(key)
    if _text(raw["key_class"]) != cls or _text(raw["type_name"]) != kind:
        raise ValueError("paper risk origin class/type must match its finite key")
    source, version = _origin_source(raw["source"]), _integer(raw["selected_version"], minimum=0)
    history = tuple(
        copy_paper_risk_row(cast("PaperRiskRowOrigin", item)) for item in _tuple(raw["history"])
    )
    if any(row.key != key for row in history):
        raise ValueError("paper risk history belongs to its exact selected key")
    selected = raw["selected_history_index"]
    if source == "REGISTRY_DEFAULT":
        if version != 0 or history or selected is not None:
            raise ValueError("paper risk default has version0 and no row history")
        index = None
    else:
        index = _integer(selected, minimum=0)
        if (
            cls == "C"
            or not history
            or sorted(row.version for row in history) != list(range(1, len(history) + 1))
            or version != len(history)
            or index >= len(history)
            or history[index].version != version
        ):
            raise ValueError("paper risk selected row must retain its complete actual history")
    return PaperRiskKeyOrigin(
        key=key,
        key_class=cast('Literal["H", "C"]', cls),
        type_name=kind,
        default_kind=_default_kind(raw["default_kind"]),
        default_value=_risk_value(key, raw["default_value"]),
        registry_source=_text(raw["registry_source"]),
        selected_version=version,
        source=source,
        history=history,
        selected_history_index=index,
    )


def copy_paper_risk_controls(original: PaperRiskControls) -> PaperRiskControls:
    """Copy declared duration units exactly; never infer observed freshness or policy."""
    raw = _storage(original, PaperRiskControls)
    for name, unit, minimum in _RISK_DURATION_FIELDS:
        value = _integer(raw[name], minimum=minimum * unit)
        if value % unit or value // unit > _MAX_JSON_INTEGER:
            raise ValueError("paper risk durations retain whole original units within I-JSON")
    partial = raw["partial_depth_max_age_ns"]
    if partial is not None:
        partial = _integer(partial, minimum=NS_PER_MS)
        if partial % NS_PER_MS or partial // NS_PER_MS > _MAX_JSON_INTEGER:
            raise ValueError("partial depth age retains whole original milliseconds")
    margin = _risk_decimal(raw["fence_margin"])
    if not Decimal(0) <= margin < Decimal(1):
        raise ValueError("paper risk fence margin is a fraction in [0,1)")
    if cast("int", raw["depth_snapshot_max_age_ns"]) > cast(
        "int", raw["execution_verdict_max_age_ns"]
    ):
        raise ValueError("depth snapshot age cannot exceed execution verdict age")
    return PaperRiskControls(
        facts_max_age_ns=cast("int", raw["facts_max_age_ns"]),
        authority_margin_ns=cast("int", raw["authority_margin_ns"]),
        fence_margin=margin,
        depth_snapshot_max_age_ns=cast("int", raw["depth_snapshot_max_age_ns"]),
        instrument_max_age_ns=cast("int", raw["instrument_max_age_ns"]),
        account_max_age_ns=cast("int", raw["account_max_age_ns"]),
        execution_verdict_max_age_ns=cast("int", raw["execution_verdict_max_age_ns"]),
        intent_ttl_ns=cast("int", raw["intent_ttl_ns"]),
        partial_depth_max_age_ns=partial,
    )


def _risk_control_values(controls: PaperRiskControls) -> dict[str, object]:
    values: dict[str, object] = dict(
        zip(
            PAPER_RISK_CONTROL_KEYS,
            (
                controls.facts_max_age_ns // NS_PER_MS,
                controls.authority_margin_ns // NS_PER_MS,
                controls.fence_margin,
                controls.depth_snapshot_max_age_ns // NS_PER_MS,
                controls.instrument_max_age_ns // NS_PER_MS,
                controls.account_max_age_ns // NS_PER_MS,
                controls.execution_verdict_max_age_ns // NS_PER_MS,
                controls.intent_ttl_ns // NS_PER_S,
            ),
            strict=True,
        )
    )

    if controls.partial_depth_max_age_ns is not None:
        values["data.max_age_ms.partial_depth"] = controls.partial_depth_max_age_ns // NS_PER_MS
    return values


def _risk_controls_from_values(values: Mapping[str, object]) -> PaperRiskControls:
    return copy_paper_risk_controls(
        PaperRiskControls(
            facts_max_age_ns=_integer(values["risk.guard.facts_max_age_ms"], minimum=1) * NS_PER_MS,
            authority_margin_ns=_integer(values["risk.guard.authority_margin_ms"], minimum=0)
            * NS_PER_MS,
            fence_margin=_risk_decimal(values["risk.guard.fence_margin"]),
            depth_snapshot_max_age_ns=_integer(values["data.max_age_ms.depth_snapshot"], minimum=1)
            * NS_PER_MS,
            instrument_max_age_ns=_integer(values["data.max_age_ms.instrument_spec"], minimum=1)
            * NS_PER_MS,
            account_max_age_ns=_integer(values["recon.account_max_age_ms"], minimum=1) * NS_PER_MS,
            execution_verdict_max_age_ns=_integer(values["exec.risk.max_verdict_age_ms"], minimum=1)
            * NS_PER_MS,
            intent_ttl_ns=_integer(values["exec.intent.ttl_s"], minimum=1) * NS_PER_S,
            partial_depth_max_age_ns=(
                _integer(values["data.max_age_ms.partial_depth"], minimum=1) * NS_PER_MS
                if "data.max_age_ms.partial_depth" in values
                else None
            ),
        )
    )


def _risk_default_matches(selected: object, default: PaperRiskValue) -> bool:
    if type(selected) is tuple and type(default) is tuple:
        return len(selected) == len(default) and all(item in default for item in selected)
    return _same_risk_native(selected, default)


def copy_paper_risk_selection(original: PaperRiskSelection) -> PaperRiskSelection:
    """Detach strict configured values using held factories; establish no loader custody."""
    raw = _storage(original, PaperRiskSelection)
    book = _book(raw["book"])
    if _text(raw["source_kind"]) != "PAPER_CONFIGURED_MODEL":
        raise ValueError("paper risk selection retains configured-model basis only")
    limits = cast("RiskLimitSet", raw["configured_limits"])
    method = cast("RiskMethod", raw["method"])
    limit_values, status = _risk_limit_values(limits)
    method_values = _risk_method_values(method)
    detached_limits = _LIMIT_FROM_VALUES(limit_values, status=status)
    detached_method = _METHOD_FROM_VALUES(method_values)
    if not _same_risk_native(limits, detached_limits) or not _same_risk_native(
        method, detached_method
    ):
        raise ValueError(
            "paper risk typed reconstruction must preserve every represented native leaf"
        )
    controls = copy_paper_risk_controls(cast("PaperRiskControls", raw["controls"]))
    origins = tuple(
        copy_paper_risk_key_origin(cast("PaperRiskKeyOrigin", item))
        for item in _tuple(raw["origins"])
    )
    original_fast = cast("FastLimits | None", raw["fast_limits"])
    fast_values = {} if original_fast is None else original_fast.to_values()
    fast_limits = None if original_fast is None else FastLimits.from_values(fast_values)
    if fast_limits is not None and fast_limit_contradictions(fast_limits, detached_limits):
        raise ValueError("configured FAST limits cannot exceed the normal hard limits")
    values = {**limit_values, **method_values, **_risk_control_values(controls), **fast_values}
    selected_keys = _risk_selection_keys(values)
    if tuple(origin.key for origin in origins) != selected_keys:
        raise ValueError("paper risk origins require the complete exact declared key order")
    for origin in origins:
        if origin.source == "REGISTRY_DEFAULT" and not _risk_default_matches(
            values[origin.key], origin.default_value
        ):
            raise ValueError("paper risk default selection must match its declared origin value")
    row_limits = any(
        origin.source == "CONFIG_ROW" for origin in origins if origin.key in LIMIT_KEYS
    )
    expected_status = LimitSetStatus.USER_SET if row_limits else LimitSetStatus.REGISTRY_DEFAULT
    if status is not expected_status:
        raise ValueError("configured limit status must retain its declared local row provenance")
    default_values = {origin.key: origin.default_value for origin in origins}
    _LIMIT_FROM_VALUES(default_values, status=LimitSetStatus.REGISTRY_DEFAULT)
    _METHOD_FROM_VALUES(default_values)
    _risk_controls_from_values(default_values)
    if fast_limits is not None:
        FastLimits.from_values(default_values)
    return PaperRiskSelection(
        book=book,
        source_kind="PAPER_CONFIGURED_MODEL",
        configured_limits=detached_limits,
        method=detached_method,
        controls=controls,
        origins=origins,
        fast_limits=fast_limits,
    )


def same_paper_risk_selection(left: PaperRiskSelection, right: PaperRiskSelection) -> bool:
    """Compare validated exact native representations OFFLOCK, never BaseModel equality."""
    return _same_risk_native(copy_paper_risk_selection(left), copy_paper_risk_selection(right))


def _make_retained_enum_copier() -> Callable[[object, str], object]:
    enum_shapes = (
        ("status", LimitSetStatus, (LimitSetStatus.REGISTRY_DEFAULT, LimitSetStatus.USER_SET)),
        (
            "enum:DrawdownAction",
            DrawdownAction,
            (DrawdownAction.FLATTEN, DrawdownAction.BLOCK_ONLY),
        ),
        ("family", ContractFamily, LIMIT_FAMILIES),
        ("timeframe", Timeframe, (Timeframe.H1,)),
    )
    tuple_shapes = (
        ("list[enum:ContractFamily]", ContractFamily, LIMIT_FAMILIES),
        ("list[enum:MarginType]", MarginType, (MarginType.ISOLATED, MarginType.CROSSED)),
    )

    def enum_leaf(value: object, label: str) -> object:
        for name, kind, allowed in enum_shapes:
            if name == label:
                if type(value) is not kind or value not in allowed:
                    raise TypeError("retained risk model enum must keep exact native kind")
                return value
        shape = next(
            ((kind, allowed) for name, kind, allowed in tuple_shapes if name == label), None
        )
        if shape is None:
            raise TypeError("retained risk model has an unsupported field shape")
        tuple_kind, tuple_allowed = shape
        if (
            type(value) is not tuple
            or not value
            or any(type(item) is not tuple_kind for item in value)
        ):
            raise TypeError("retained risk enum lists require native tuples")
        if len(set(value)) != len(value) or any(item not in tuple_allowed for item in value):
            raise ValueError("retained risk enum lists need supported distinct members")
        if value != tuple(item for item in tuple_allowed if item in value):
            raise ValueError("retained typed enum lists keep canonical model order")
        return tuple(item for item in value)

    return enum_leaf


def _make_retained_family_copier(
    clone_model: Callable[[object], BaseModel],
    dict_slot: GetSetDescriptorType,
    family_kind: type[BaseModel],
    families: tuple[ContractFamily, ...],
) -> Callable[[object], object]:
    def copy_families(value: object) -> object:
        if type(value) is not tuple or len(value) != len(families):
            raise TypeError("retained risk model needs every original family")
        copied = []
        for family, item in zip(families, value, strict=True):
            if type(item) is not family_kind:
                raise TypeError("retained risk family type changed")
            raw: object = dict_slot.__get__(item, family_kind)
            if type(raw) is not dict or raw.get("family") is not family:
                raise TypeError("retained risk family storage/order changed")
            copied.append(clone_model(item))
        return tuple(copied)

    return copy_families


def _make_retained_leaf_copier(
    copy_families: Callable[[object], object],
) -> Callable[[object, str], object]:
    decimal_kind, finite = Decimal, isfinite
    enum_leaf = _make_retained_enum_copier()

    def copy_leaf(value: object, label: str) -> object:
        result: object
        if label in ("int", "bool"):
            expected = int if label == "int" else bool
            if type(value) is not expected:
                raise TypeError("retained risk model primitive kind changed")
            result = value
        elif label == "decimal":
            if type(value) is not decimal_kind or not value.is_finite():
                raise TypeError("retained risk model needs native finite Decimal")
            parts = value.as_tuple()
            if type(parts.exponent) is not int:
                raise TypeError("retained risk Decimal exponent is native")
            result = decimal_kind((parts.sign, parts.digits, parts.exponent))
        elif label == "float":
            if type(value) is not float or not finite(value):
                raise TypeError("retained risk model needs native finite float")
            result = value
        elif label == "families":
            result = copy_families(value)
        else:
            result = enum_leaf(value, label)
        return result

    return copy_leaf


def _make_retained_model_cloner() -> Callable[[object], BaseModel]:
    """Bind literal native types/storage/allocator before any supplied callback."""
    allocate = _MODEL_ALLOCATOR
    dict_slot = _BASE_MODEL_DICT_DESCRIPTOR
    fields_slot = _BASE_MODEL_FIELDS_SET_DESCRIPTOR
    extra_slot = _BASE_MODEL_EXTRA_DESCRIPTOR
    private_slot = _BASE_MODEL_PRIVATE_DESCRIPTOR
    model_types = (RiskLimitSet, RiskMethod, FamilyLimits, FastLimits)
    cast_native = cast
    getset_kind, member_kind = GetSetDescriptorType, MemberDescriptorType
    schemas = (
        (
            model_types[0],
            (
                ("status", "status"),
                *((name, _risk_field_kind(name)) for name in SCALAR_LIMIT_FIELDS),
                ("families", "families"),
            ),
        ),
        (
            model_types[1],
            (
                *(
                    (
                        name,
                        "timeframe"
                        if name == "stats_timeframe"
                        else _risk_field_kind(name, method=True),
                    )
                    for name in METHOD_KEYS.values()
                ),
                ("ewma_lambda", "float"),
            ),
        ),
        (
            model_types[2],
            (
                ("family", "family"),
                *((name, _risk_field_kind(name)) for name in FAMILY_LIMIT_NAMES),
            ),
        ),
        (
            model_types[3],
            tuple(
                (name, "int" if name == "max_open_positions" else "decimal")
                for name in _FAST_MODEL_FIELDS
            ),
        ),
    )

    def clone_model(original: object) -> BaseModel:
        schema = next((fields for kind, fields in schemas if type(original) is kind), None)
        if schema is None or type(dict_slot) is not getset_kind:
            raise TypeError("retained risk models need exact original native classes/storage")
        if any(type(slot) is not member_kind for slot in (fields_slot, extra_slot, private_slot)):
            raise TypeError("retained risk metadata slots must remain original native members")
        kind = cast_native("type[BaseModel]", type(original))
        raw: object = dict_slot.__get__(original, kind)
        names = tuple(name for name, _label in schema)
        if type(raw) is not dict or set(raw) != set(names):
            raise ValueError("retained risk model fields must remain complete without extras")
        field_set: object = fields_slot.__get__(original, kind)
        if (
            type(field_set) is not set
            or any(type(name) is not str for name in field_set)
            or field_set != set(names)
        ):
            raise ValueError("retained risk native field-set metadata must remain complete")
        if (
            extra_slot.__get__(original, kind) is not None
            or private_slot.__get__(original, kind) is not None
        ):
            raise ValueError("retained risk models have no extra/private data")
        storage = cast_native("dict[str, object]", raw)
        values = {name: copy_leaf(storage[name], label) for name, label in schema}
        detached: BaseModel = cast_native("BaseModel", allocate(kind))
        dict_slot.__set__(detached, values)
        fields_slot.__set__(detached, set(names))
        extra_slot.__set__(detached, None)
        private_slot.__set__(detached, None)
        return detached

    family_copier = _make_retained_family_copier(
        clone_model, dict_slot, model_types[2], LIMIT_FAMILIES
    )
    copy_leaf = _make_retained_leaf_copier(family_copier)
    return clone_model


_clone_retained_risk_model = _make_retained_model_cloner()


def _make_retained_paper_risk_copier() -> Callable[[PaperRiskSelection], PaperRiskSelection]:
    clone_model = _clone_retained_risk_model
    storage, book, text, native_tuple = _storage, _book, _text, _tuple
    copy_controls, copy_origin = copy_paper_risk_controls, copy_paper_risk_key_origin
    selection_kind, cast_native = PaperRiskSelection, cast
    legacy_keys, op2_keys, fast_kind = PAPER_RISK_KEYS, PAPER_RISK_OP2_KEYS, FastLimits
    limit_kind, method_kind = RiskLimitSet, RiskMethod

    def copy_retained(original: PaperRiskSelection) -> PaperRiskSelection:
        """Detach OWNED validated historical evidence; grant no authority or revalidation.

        Only the actual owner may rely on this precondition. No current model
        factory, registry, source or validator is read; public copies validate.
        """
        raw = storage(original, selection_kind)
        selected_book = book(raw["book"])
        if text(raw["source_kind"]) != "PAPER_CONFIGURED_MODEL":
            raise ValueError("retained risk selection keeps configured-model basis")
        if (
            type(raw["configured_limits"]) is not limit_kind
            or type(raw["method"]) is not method_kind
        ):
            raise TypeError("retained risk selection requires its exact model roles")
        controls = copy_controls(cast_native("PaperRiskControls", raw["controls"]))
        origins = tuple(
            copy_origin(cast_native("PaperRiskKeyOrigin", item))
            for item in native_tuple(raw["origins"])
        )
        original_fast = raw["fast_limits"]
        if original_fast is not None and type(original_fast) is not fast_kind:
            raise TypeError("retained FAST limits require their original model role")
        keys = legacy_keys if original_fast is None else op2_keys
        if (controls.partial_depth_max_age_ns is None) != (original_fast is None):
            raise ValueError("retained OP2 selection requires all original extension values")
        if tuple(origin.key for origin in origins) != keys:
            raise ValueError("retained risk selection keeps complete original key order")
        return selection_kind(
            book=selected_book,
            source_kind="PAPER_CONFIGURED_MODEL",
            configured_limits=cast_native("RiskLimitSet", clone_model(raw["configured_limits"])),
            method=cast_native("RiskMethod", clone_model(raw["method"])),
            controls=controls,
            origins=origins,
            fast_limits=(
                None
                if original_fast is None
                else cast_native("FastLimits", clone_model(original_fast))
            ),
        )

    return copy_retained


_copy_retained_paper_risk_selection = _make_retained_paper_risk_copier()
