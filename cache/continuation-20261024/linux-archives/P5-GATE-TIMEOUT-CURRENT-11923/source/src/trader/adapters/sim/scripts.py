"""Deterministic public price/fault scripts (P5 E10, RC9.1 and AMEND5).

Scripts contain no authority and perform no I/O. An unused fault never changes a
request. Unknown kinds, operations, quantities and times are refused explicitly.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Protocol

from trader_domain.guard_wire import GuardCode, RefusalKind, kind_of
from trader_domain.venue_core import MarketFrame
from trader_domain.venues import InstrumentKey


class FaultKind(StrEnum):
    DROP_RESPONSE = "DROP_RESPONSE"
    HTTP_503_UNKNOWN = "HTTP_503_UNKNOWN"
    HTTP_408 = "HTTP_408"
    ERROR_1006 = "ERROR_1006"
    ERROR_1007 = "ERROR_1007"
    REFUSE_503 = "REFUSE_503"
    REFUSE_1008 = "REFUSE_1008"
    REFUSE_1001 = "REFUSE_1001"
    CONNECT_FAIL = "CONNECT_FAIL"
    QUERY_LAG = "QUERY_LAG"
    STREAM_DROP = "STREAM_DROP"
    STREAM_DUP = "STREAM_DUP"
    STREAM_REORDER = "STREAM_REORDER"
    STREAM_DELAY = "STREAM_DELAY"
    LISTENKEY_EXPIRE = "LISTENKEY_EXPIRE"
    DISCONNECT_24H = "DISCONNECT_24H"
    ALGO_REJECT = "ALGO_REJECT"
    CLOCK_SKEW = "CLOCK_SKEW"
    RATE_429 = "RATE_429"
    BAN_418 = "BAN_418"
    SYMBOL_RESTRICT = "SYMBOL_RESTRICT"
    PERMISSION_FLIP = "PERMISSION_FLIP"
    GATE_REFUSED = "GATE_REFUSED"
    GATE_DOWN = "GATE_DOWN"
    NOT_READY_CLOCK = "NOT_READY_CLOCK"
    WRITE_UNKNOWN = "WRITE_UNKNOWN"


OPERATIONS: Final[frozenset[str]] = frozenset(
    {
        "order_by_client_id",
        "algo_by_client_id",
        "working_orders",
        "working_algos",
        "positions",
        "balances",
        "fills_since",
        "orders_since",
        "algos_since",
        "liquidations_since",
        "income_window",
        "symbol_config",
        "account_config",
        "position_mode",
        "asset_mode",
        "trading_status",
        "brackets",
        "commission",
        "submit_order",
        "submit_algo",
        "cancel_order",
        "cancel_algo",
        "amend_order",
        "set_leverage",
        "set_margin_type",
        "events",
        "write_status",
    }
)
STREAM_KINDS: Final[frozenset[FaultKind]] = frozenset(
    {
        FaultKind.STREAM_DROP,
        FaultKind.STREAM_DUP,
        FaultKind.STREAM_REORDER,
        FaultKind.STREAM_DELAY,
        FaultKind.LISTENKEY_EXPIRE,
        FaultKind.DISCONNECT_24H,
    }
)
AFTER_EXECUTION: Final[frozenset[FaultKind]] = frozenset(
    {
        FaultKind.DROP_RESPONSE,
        FaultKind.HTTP_503_UNKNOWN,
        FaultKind.HTTP_408,
        FaultKind.ERROR_1006,
        FaultKind.ERROR_1007,
        FaultKind.WRITE_UNKNOWN,
    }
)


@dataclass(frozen=True, slots=True)
class Fault:
    kind: FaultKind
    operation: str
    value: int
    guard_code: GuardCode | None

    def __post_init__(self) -> None:
        if type(self.kind) is not FaultKind or self.operation not in OPERATIONS:
            raise ValueError("fault kind and operation must be explicitly known")
        if type(self.value) is not int or self.value < 0:
            raise ValueError("fault value is a native nonnegative integer")
        if (self.guard_code is not None) != (self.kind is FaultKind.GATE_REFUSED):
            raise ValueError("only GATE_REFUSED carries its exact guard code")
        if self.guard_code is not None and type(self.guard_code) is not GuardCode:
            raise TypeError("guard code must retain its native type")
        if (
            self.guard_code is not None
            and kind_of(self.guard_code) is RefusalKind.CATEGORICAL
            and self.value
        ):
            # AMEND5: only a race refusal carries retry_after_ms (the value of a race fault).
            raise ValueError("a categorical guard refusal carries no retry delay")
        if (self.operation == "events") != (self.kind in STREAM_KINDS):
            raise ValueError("stream faults belong exclusively to events")
        if (self.kind is FaultKind.ALGO_REJECT) and self.operation != "submit_algo":
            raise ValueError("ALGO_REJECT refuses a submitted conditional at its trigger")
        if self.operation == "write_status" and self.kind is not FaultKind.WRITE_UNKNOWN:
            raise ValueError("write.status is scripted only as its UNKNOWN answer")


class FaultScript:
    """Consume exactly one explicitly scheduled fault for a matching operation."""

    def __init__(self, faults: tuple[Fault, ...]) -> None:
        if type(faults) is not tuple or any(type(row) is not Fault for row in faults):
            raise TypeError("fault script is an immutable tuple of validated faults")
        self._pending = list(faults)

    def take(self, operation: str) -> Fault | None:
        if operation not in OPERATIONS:
            raise ValueError("unknown scripted operation")
        for index, row in enumerate(self._pending):
            if row.operation == operation:
                return self._pending.pop(index)
        return None

    @property
    def remaining(self) -> tuple[Fault, ...]:
        return tuple(self._pending)


@dataclass(frozen=True, slots=True)
class PriceStep:
    key: InstrumentKey
    frame: MarketFrame

    def __post_init__(self) -> None:
        if type(self.key) is not InstrumentKey or type(self.frame) is not MarketFrame:
            raise TypeError("a price step has a native instrument and immutable frame")


class ScriptSink(Protocol):
    def advance_to(self, utc_ns: int) -> None: ...
    def observe(self, key: InstrumentKey, frame: MarketFrame) -> None: ...


@dataclass(frozen=True, slots=True)
class PriceScript:
    steps: tuple[PriceStep, ...]

    def __post_init__(self) -> None:
        if type(self.steps) is not tuple or any(type(row) is not PriceStep for row in self.steps):
            raise TypeError("price script requires native immutable steps")
        if any(
            after.frame.utc_ns < before.frame.utc_ns
            for before, after in zip(self.steps, self.steps[1:], strict=False)
        ):
            raise ValueError("script time never goes backwards")

    def play(self, sink: ScriptSink) -> None:
        """Observe each step in order; SimExchange.observe first matches every order that became
        ready before the step's instant against the book current then (section 8)."""
        for row in self.steps:
            sink.observe(row.key, row.frame)
