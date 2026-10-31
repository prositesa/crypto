"""Pure notification display decisions for FN0/FN12; no delivery or runtime I/O."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class EventKind(StrEnum):
    HUMAN_STOP = "HUMAN_STOP"
    BRAINS_DOWN = "BRAINS_DOWN"
    EXCHANGE_KEY_INVALID = "EXCHANGE_KEY_INVALID"
    RECOVERY_FAILED = "RECOVERY_FAILED"
    UNPROTECTED_POSITION = "UNPROTECTED_POSITION"
    DISK_LOW = "DISK_LOW"
    BRAIN_SIGN_IN_REQUIRED = "BRAIN_SIGN_IN_REQUIRED"
    LARGE_LOSS = "LARGE_LOSS"
    LARGE_PROFIT = "LARGE_PROFIT"
    EMERGENCY_STOP = "EMERGENCY_STOP"
    RISK_ALERT = "RISK_ALERT"
    EXCHANGE_ERROR = "EXCHANGE_ERROR"
    PROVIDER_FAILURE = "PROVIDER_FAILURE"
    LADDER_STEP = "LADDER_STEP"
    AUTOMATIC_RESUME = "AUTOMATIC_RESUME"
    STRATEGY_PROMOTION = "STRATEGY_PROMOTION"
    RECOVERY_DONE = "RECOVERY_DONE"
    UPDATE_RESULT = "UPDATE_RESULT"
    KEY_COUNTDOWN = "KEY_COUNTDOWN"
    TRADE_SUMMARY = "TRADE_SUMMARY"
    DAILY_SUMMARY = "DAILY_SUMMARY"
    WEEKLY_SUMMARY = "WEEKLY_SUMMARY"
    TEST = "TEST"


class Urgency(StrEnum):
    URGENT = "URGENT"
    IMMEDIATE = "IMMEDIATE"
    KEY_COUNTDOWN = "KEY_COUNTDOWN"
    SUMMARY = "SUMMARY"
    TEST = "TEST"


@dataclass(frozen=True, slots=True)
class EventRule:
    urgency: Urgency
    template_id: str

    def __post_init__(self) -> None:
        if type(self.urgency) is not Urgency:
            raise TypeError("a native notification urgency is required")
        if type(self.template_id) is not str or _TEMPLATE_ID.fullmatch(self.template_id) is None:
            raise ValueError("a fixed notification template id is required")


_URGENT_EVENTS: Final = frozenset(
    {
        EventKind.HUMAN_STOP,
        EventKind.BRAINS_DOWN,
        EventKind.EXCHANGE_KEY_INVALID,
        EventKind.RECOVERY_FAILED,
        EventKind.UNPROTECTED_POSITION,
        EventKind.DISK_LOW,
    }
)
_SUMMARY_EVENTS: Final = frozenset(
    {EventKind.TRADE_SUMMARY, EventKind.DAILY_SUMMARY, EventKind.WEEKLY_SUMMARY}
)
_TEMPLATE_ID: Final = re.compile(r"notify\.[a-z0-9_]{1,64}\.ar")


def _urgency(event: EventKind) -> Urgency:
    if event in _URGENT_EVENTS:
        return Urgency.URGENT
    if event is EventKind.KEY_COUNTDOWN:
        return Urgency.KEY_COUNTDOWN
    if event in _SUMMARY_EVENTS:
        return Urgency.SUMMARY
    if event is EventKind.TEST:
        return Urgency.TEST
    return Urgency.IMMEDIATE


EVENT_RULES: Final = MappingProxyType(
    {event: EventRule(_urgency(event), f"notify.{event.value.lower()}.ar") for event in EventKind}
)


def _event(value: object) -> EventKind:
    if type(value) is not EventKind:
        raise TypeError("a native notification EventKind is required")
    return value


def rule_for(event: EventKind) -> EventRule:
    return EVENT_RULES[_event(event)]


def _integer(value: object, name: str, *, positive: bool = False) -> int:
    if type(value) is not int or value < 0 or (positive and value == 0):
        suffix = ", above zero" if positive else ""
        raise ValueError(f"{name} must be a non-negative integer" + suffix)
    return value


def repeat_due(
    event: EventKind,
    *,
    condition_active: bool,
    elapsed_ns: int,
    repeat_interval_ns: int,
) -> bool:
    """Only an active URGENT condition repeats, at or after the supplied boundary."""
    kind = _event(event)
    if type(condition_active) is not bool:
        raise TypeError("condition_active must be a native bool")
    elapsed = _integer(elapsed_ns, "elapsed_ns")
    interval = _integer(repeat_interval_ns, "repeat_interval_ns", positive=True)
    return kind in _URGENT_EVENTS and condition_active and elapsed >= interval


def coalesce(
    event: EventKind,
    *,
    previous_utc_ns: int | None,
    occurred_utc_ns: int,
    window_ns: int,
) -> bool:
    """Coalesce only trade summaries wholly inside their supplied time window."""
    kind = _event(event)
    occurred = _integer(occurred_utc_ns, "occurred_utc_ns")
    window = _integer(window_ns, "window_ns", positive=True)
    if previous_utc_ns is None:
        return False
    previous = _integer(previous_utc_ns, "previous_utc_ns")
    if occurred < previous:
        raise ValueError("a notification cannot precede its previous occurrence")
    return kind is EventKind.TRADE_SUMMARY and occurred - previous < window


def delivery_key(event: EventKind, identity: str) -> str:
    """A bounded dedupe key; the caller supplies an event, threshold or window identity."""
    kind = _event(event)
    if type(identity) is not str or _IDENTITY.fullmatch(identity) is None:
        raise ValueError("a bounded notification identity is required")
    return f"{kind.value}:{identity}"


def key_countdown_due(days_remaining: int, *, already_sent: bool) -> bool:
    """The plan's countdown only; the actual expiry evidence is an upstream input."""
    days = _integer(days_remaining, "days_remaining")
    if type(already_sent) is not bool:
        raise TypeError("already_sent must be a native bool")
    return days in KEY_COUNTDOWN_DAYS and not already_sent


KEY_COUNTDOWN_DAYS: Final = frozenset({30, 14, 7, 3, 1})
MONEY_FIELDS: Final = frozenset(
    {
        "gross_pnl",
        "commission",
        "funding",
        "slippage",
        "net_pnl",
        "roe_r",
        "mark_price",
        "stop_price",
        "take_profit_prices",
        "quantity",
        "initial_margin",
        "notional",
        "risk_at_entry",
    }
)
_INTEGER_FIELDS: Final = frozenset(
    {"occurred_utc_ns", "days_remaining", "trade_count", "alert_count"}
)
_IDENTITY_FIELDS: Final = frozenset(
    {
        "event_id",
        "outage_id",
        "strategy_id",
        "release_version",
        "ladder_step",
        "provider",
        "status",
        "reason_code",
        "brain_state",
        "recovery_state",
        "protection_state",
        "update_result",
        "symbol",
    }
)
SAFE_FIELDS: Final = MONEY_FIELDS | _INTEGER_FIELDS | _IDENTITY_FIELDS | {"disk_free_gib"}
_IDENTITY: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")


def _finite(value: object, name: str, *, non_negative: bool = False) -> Decimal:
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError(f"{name} must be a native finite Decimal")
    if non_negative and value < 0:
        raise ValueError(f"{name} must not be negative")
    return value


def _field_value(name: str, value: object) -> object:
    if name in _INTEGER_FIELDS:
        return _integer(value, name)
    if name in _IDENTITY_FIELDS:
        if type(value) is not str or _IDENTITY.fullmatch(value) is None:
            raise ValueError(f"{name} must be a bounded identity, never free text")
        return value
    if name == "disk_free_gib":
        return _finite(value, name, non_negative=True)
    if name == "take_profit_prices":
        if type(value) is not tuple or any(
            type(price) is not Decimal or not price.is_finite() for price in value
        ):
            raise ValueError("take_profit_prices must be a tuple of finite Decimal values")
        return value
    return _finite(value, name)


def sanitize_fields(
    fields: Mapping[str, object], *, include_amounts: bool
) -> Mapping[str, object]:
    """Allow only known non-secret fields; amount-off removes every financial value."""
    if not isinstance(fields, Mapping):
        raise TypeError("notification fields must be a mapping")
    if type(include_amounts) is not bool:
        raise TypeError("include_amounts must be a native bool")
    safe: dict[str, object] = {}
    for name, value in fields.items():
        if type(name) is not str or name not in SAFE_FIELDS:
            raise ValueError("a field outside the never-secret allow-list is refused")
        if name in MONEY_FIELDS and not include_amounts:
            continue
        safe[name] = _field_value(name, value)
    return MappingProxyType(safe)
