"""Pure boot, outage-window and recovery-evidence contracts (Phases 19 FN24/FN25).

All times are supplied integer Unix milliseconds; this module never reads a clock or /proc.
``None`` means UNKNOWN, while an empty event/position tuple means a known empty set.
After-position protection evidence must be dated inside this recovery; pre-outage evidence is stale.
A host reboot is not labelled a power cut: RouterOS evidence is needed for that distinction.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

_BOOT_ID: Final = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_SYMBOL: Final = re.compile(r"[A-Z0-9][A-Z0-9._:/-]{0,63}")


def _ms(value: object, what: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{what} must be a non-negative native integer")
    return value


def _optional_ms(value: object, what: str) -> int | None:
    if value is None:
        return None
    return _ms(value, what)


def _decimal(value: object, what: str) -> Decimal:
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError(f"{what} must be a native finite Decimal")
    return value


def _positive(value: object, what: str) -> Decimal:
    number = _decimal(value, what)
    if number <= 0:
        raise ValueError(f"{what} must be above zero")
    return number


class BootClass(StrEnum):
    PROCESS_RESTART = "PROCESS_RESTART"
    HOST_REBOOT = "HOST_REBOOT"


def _boot_id(value: object, what: str) -> str:
    if type(value) is not str or _BOOT_ID.fullmatch(value) is None:
        raise ValueError(f"{what} must be a canonical lowercase Linux boot UUID")
    return value


def classify_boot(previous_boot_id: str, current_boot_id: str) -> BootClass:
    """Classify by boot UUID equality, never by an assumed outage cause."""
    previous = _boot_id(previous_boot_id, "previous_boot_id")
    current = _boot_id(current_boot_id, "current_boot_id")
    return BootClass.PROCESS_RESTART if previous == current else BootClass.HOST_REBOOT


@dataclass(frozen=True, slots=True)
class OutageWindow:
    """Closed observation window [start_ms, end_ms], with explicit precision."""

    start_ms: int
    end_ms: int
    precision_s: int = 10

    def __post_init__(self) -> None:
        _ms(self.start_ms, "start_ms")
        _ms(self.end_ms, "end_ms")
        if self.end_ms <= self.start_ms:
            raise ValueError("end_ms must be after start_ms")
        if type(self.precision_s) is not int or self.precision_s <= 0:
            raise ValueError("precision_s must be a positive native integer")

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms

    def contains(self, moment_ms: int) -> bool:
        return self.start_ms <= moment_ms <= self.end_ms


class ProtectionState(StrEnum):
    VERIFIED = "VERIFIED"
    PENDING = "PENDING"
    MISSING = "MISSING"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class PositionState:
    """One position's protection evidence; absence of evidence is not VERIFIED."""

    symbol: str
    quantity: Decimal
    entry_price: Decimal
    mark_price: Decimal | None
    protection: ProtectionState
    verified_at_ms: int | None = None

    def __post_init__(self) -> None:
        if type(self.symbol) is not str or _SYMBOL.fullmatch(self.symbol) is None:
            raise ValueError("symbol must be a short uppercase exchange symbol")
        quantity = _decimal(self.quantity, "quantity")
        if quantity == 0:
            raise ValueError("quantity must not be zero")
        _positive(self.entry_price, "entry_price")
        if self.mark_price is not None:
            _positive(self.mark_price, "mark_price")
        if type(self.protection) is not ProtectionState:
            raise ValueError("protection must be a ProtectionState")
        _optional_ms(self.verified_at_ms, "verified_at_ms")
        if self.protection is ProtectionState.VERIFIED and self.verified_at_ms is None:
            raise ValueError("VERIFIED protection requires verified_at_ms")


class OutageEventKind(StrEnum):
    FILL = "FILL"
    STOP_HIT = "STOP_HIT"
    TAKE_PROFIT = "TAKE_PROFIT"
    TRAILING = "TRAILING"
    FUNDING = "FUNDING"
    LIQUIDATION = "LIQUIDATION"


@dataclass(frozen=True, slots=True)
class OutageEvent:
    kind: OutageEventKind
    at_ms: int

    def __post_init__(self) -> None:
        if type(self.kind) is not OutageEventKind:
            raise ValueError("kind must be an OutageEventKind")
        _ms(self.at_ms, "at_ms")


@dataclass(frozen=True, slots=True)
class OutageRecord:
    """S12 recovery record with explicit unknowns and checked temporal evidence."""

    boot_class: BootClass
    window: OutageWindow
    nvme_wait_ms: int | None = None
    container_start_ms: int | None = None
    recovered_ms: int | None = None
    protected_ms: int | None = None
    gap_events: tuple[OutageEvent, ...] | None = None
    positions_before: tuple[PositionState, ...] | None = None
    positions_after: tuple[PositionState, ...] | None = None

    def __post_init__(self) -> None:
        if type(self.boot_class) is not BootClass:
            raise ValueError("boot_class must be a BootClass")
        if type(self.window) is not OutageWindow:
            raise ValueError("window must be an OutageWindow")
        _optional_ms(self.nvme_wait_ms, "nvme_wait_ms")
        self._validate_times()
        self._validate_events()
        self._validate_positions()

    def _validate_times(self) -> None:
        container = _optional_ms(self.container_start_ms, "container_start_ms")
        recovered = _optional_ms(self.recovered_ms, "recovered_ms")
        protected = _optional_ms(self.protected_ms, "protected_ms")
        for name, moment in (
            ("container_start_ms", container),
            ("recovered_ms", recovered),
            ("protected_ms", protected),
        ):
            if moment is not None and not self.window.contains(moment):
                raise ValueError(f"{name} must be inside the outage window")
        if container is not None:
            for name, moment in (("recovered_ms", recovered), ("protected_ms", protected)):
                if moment is not None and moment < container:
                    raise ValueError(f"{name} cannot precede container_start_ms")
        if recovered is not None and protected is not None and recovered < protected:
            raise ValueError("recovered_ms cannot precede protected_ms")

    def _validate_events(self) -> None:
        if self.gap_events is None:
            return
        previous = self.window.start_ms
        for event in self.gap_events:
            if type(event) is not OutageEvent:
                raise ValueError("gap_events must contain only OutageEvent rows")
            if not self.window.contains(event.at_ms):
                raise ValueError("gap event must be inside the outage window")
            if event.at_ms < previous:
                raise ValueError("gap events must be chronologically ordered")
            previous = event.at_ms

    def _validate_positions(self) -> None:
        for name, positions in (
            ("positions_before", self.positions_before),
            ("positions_after", self.positions_after),
        ):
            if positions is not None and any(type(row) is not PositionState for row in positions):
                raise ValueError(f"{name} must contain only PositionState rows")
        self._validate_after_evidence()

    def _validate_after_evidence(self) -> None:
        """After-position evidence must come from this recovery, never from before the outage."""
        if self.positions_after is None:
            return
        for row in self.positions_after:
            moment = row.verified_at_ms
            if moment is None:
                continue
            if self.recovered_ms is not None and moment > self.recovered_ms:
                raise ValueError("verified_at_ms cannot be after recovered_ms")
            if self.container_start_ms is not None and moment < self.container_start_ms:
                raise ValueError("verified_at_ms cannot precede container_start_ms")
            if not self.window.contains(moment):
                raise ValueError("positions_after verified_at_ms must be inside the outage window")

    @property
    def is_recovered(self) -> bool:
        return self.recovered_ms is not None

    @property
    def all_protected(self) -> bool:
        """Only a known after-position set can prove protection; UNKNOWN never can."""
        if self.positions_after is None:
            return False
        return all(row.protection is ProtectionState.VERIFIED for row in self.positions_after)
