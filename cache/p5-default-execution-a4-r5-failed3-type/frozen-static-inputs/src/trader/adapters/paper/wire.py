"""Injected deterministic fault decisions and original measured per-host latency."""

from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from hashlib import sha256
from typing import Literal, Protocol

from trader_domain.market_quality import RestRttWindow

Fault = Literal[
    "NONE", "BEFORE_NOT_SENT", "AFTER_LOST_REPLY", "EVENT_DUPLICATE", "EVENT_DROP", "EVENT_EXPIRE"
]
_FAULTS: tuple[Fault, ...] = (
    "BEFORE_NOT_SENT",
    "AFTER_LOST_REPLY",
    "EVENT_DUPLICATE",
    "EVENT_DROP",
    "EVENT_EXPIRE",
)


class PaperFaultSource(Protocol):
    def choose(self, *, seed: int, counter: int, rate: Decimal) -> Fault: ...


class HashFaultSource:
    """Deterministic seed/counter model. No entropy, UUID, clock or hidden state."""

    def choose(self, *, seed: int, counter: int, rate: Decimal) -> Fault:
        if (
            type(seed) is not int
            or seed < 0
            or type(counter) is not int
            or counter < 0
            or type(rate) is not Decimal
            or not rate.is_finite()
            or not 0 <= rate <= 1
        ):
            raise ValueError("explicit native fault inputs required")
        digest = sha256(f"PAPER-WIRE-V1:{seed}:{counter}".encode("ascii")).digest()
        with localcontext(Context(prec=100)):
            if Decimal(int.from_bytes(digest[:16])) / Decimal(1 << 128) >= rate:
                return "NONE"
        return _FAULTS[int.from_bytes(digest[16:]) % len(_FAULTS)]


@dataclass(frozen=True, slots=True)
class WirePlan:
    rtt_ns: int
    fault: Fault

    @property
    def event_delay_ns(self) -> int:
        return self.rtt_ns // 2


class PaperWire:
    def __init__(self, samples: RestRttWindow, faults: PaperFaultSource) -> None:
        if type(samples) is not RestRttWindow:
            raise TypeError("original per-host RestRttWindow required")
        self.samples, self.faults = samples, faults

    def plan(
        self, *, host: str, mono_ns: int, max_age_ns: int, seed: int, counter: int, rate: Decimal
    ) -> WirePlan:
        median = self.samples.median_ms(host, mono_ns, max_age_ns)
        if median is None:
            raise ValueError("measured REST RTT is missing or stale; no zero latency fallback")
        with localcontext(Context(prec=100)):
            rtt = int(
                (Decimal(str(median)) * 1_000_000).to_integral_value(rounding="ROUND_CEILING")
            )
        fault = self.faults.choose(seed=seed, counter=counter, rate=rate)
        if fault not in ("NONE", *_FAULTS):
            raise ValueError("unknown injected fault decision")
        return WirePlan(rtt, fault)
