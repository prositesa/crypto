"""A builder of oracle-schema event streams with increasing ``seq`` (the self-test's style)."""

from typing import Final

from tests.unit.trigger.oracles import fraction_eval as oracle
from tests.unit.trigger.support.plans import SYMBOL, T0

DEFAULT_LAG_MS = 100
PUBLISHED_UNITS: Final = {
    "SIGMA_60": "FRACTION",
    "HOUR_TO_DATE": "BPS",
    "RANGE_POSITION": "FRACTION",
    "BOOK_IMBALANCE": "RATIO",
    "DEPTH": "USD",
    "LIQ_FLOW": "USD",
    "OI_CHANGE": "BPS",
    "BASIS": "BPS",
    "BREADTH": "FRACTION",
    "LIQ_CLUSTER_DIST": "BPS",
}
"""The unit a fact is published in when a test names none (PLAN amendment LR-7 item 4: each
producer publishes its kind's unit; V7 OI_CHANGE, which takes BPS or FRACTION, defaults to
BPS). The oracle's fact keeps it and the bridge hands it to the product's ``FactUpdate``."""


class Stream:
    """Appends events with the next ``seq``; ``rx`` defaults to E + 100 ms."""

    def __init__(self, seq0: int = 0) -> None:
        self.seq = seq0
        self.events: list[oracle.Event] = []

    def _next(self) -> int:
        self.seq += 1
        return self.seq

    def guards(self, symbols: tuple[str, ...] = (SYMBOL,), e: int = T0, **kw: str) -> "Stream":
        rows = oracle.ok_guards(symbols, e, self.seq + 1, **kw)
        self.seq += len(rows)
        self.events += rows
        return self

    def trade(self, e: int, p: str, *, rx: int | None = -1, symbol: str = SYMBOL) -> "Stream":
        receipt = e + DEFAULT_LAG_MS if rx == -1 else rx
        self.events.append(oracle.Event(self._next(), "trade", e, receipt, symbol, p=p))
        return self

    def book(
        self, e: int, bid: str, ask: str, *, strict: bool = True, symbol: str = SYMBOL
    ) -> "Stream":
        row = oracle.Event(self._next(), "book", e, e + 50, symbol, bid=bid, ask=ask, strict=strict)
        self.events.append(row)
        return self

    def mark(
        self,
        e: int,
        p: str,
        *,
        index: str = "2000",
        r: str = "0.0001",
        t: int = 0,
        symbol: str = SYMBOL,
    ) -> "Stream":
        row = oracle.Event(
            self._next(), "mark", e, e + DEFAULT_LAG_MS, symbol, p=p, i=index, r=r, T=t
        )
        self.events.append(row)
        return self

    def bar(
        self,
        open_ms: int,
        q: str,
        big_q: str = "0",
        *,
        tf: str = "1m",
        closed: bool = True,
        symbol: str = SYMBOL,
    ) -> "Stream":
        close_ms = open_ms + oracle.TF_MS[tf] - 1
        row = oracle.Event(
            self._next(),
            "bar",
            close_ms + 1,
            close_ms + 101,
            symbol,
            q=q,
            tf=tf,
            open_ms=open_ms,
            close_ms=close_ms,
            Q=big_q,
            closed=closed,
        )
        self.events.append(row)
        return self

    def gap(self, e: int, *sources: str, symbol: str = SYMBOL) -> "Stream":
        row = oracle.Event(self._next(), "gap", e, e + DEFAULT_LAG_MS, symbol, sources=sources)
        self.events.append(row)
        return self

    def fact(  # noqa: PLR0913 - a fact's fields and its two coordinates, keyword-only
        self,
        e: int,
        name: str,
        value: str,
        *,
        symbol: str = SYMBOL,
        exact: bool = False,
        unit: str = "",
        tf: str = "",
        window_s: int = 0,
    ) -> "Stream":
        """A numeric fact in ``unit`` (its ``PUBLISHED_UNITS`` one when empty), published at
        ``tf`` (empty: NONE) and ``window_s`` (0: none); ``exact`` marks a DEPTH value that is not
        a lower bound."""
        published = unit or PUBLISHED_UNITS[name]
        row = oracle.Event(
            self._next(),
            "fact",
            e,
            e,
            symbol,
            tf=tf,
            name=name,
            value=value,
            exact=exact,
            unit=published,
            window_s=window_s,
        )
        self.events.append(row)
        return self

    def state(
        self, e: int, name: str, value: str, *, symbol: str = SYMBOL, tf: str = ""
    ) -> "Stream":
        """A state token published at ``tf`` (empty: NONE)."""
        row = oracle.Event(self._next(), "state", e, e, symbol, tf=tf, name=name, value=value)
        self.events.append(row)
        return self

    def btc(self, e: int, state: str = "NORMAL") -> "Stream":
        """The GLOBAL BTC state again (it is read for at most 70 s: OP7 republishes it)."""
        return self.state(e, "BTC_STATE", state, symbol="GLOBAL")

    def guard(self, e: int, name: str, value: str, *, symbol: str = SYMBOL) -> "Stream":
        row = oracle.Event(self._next(), "guard", e, e, symbol, name=name, value=value)
        self.events.append(row)
        return self

    def tick(self, e: int, rx: int | None = None) -> "Stream":
        self.events.append(oracle.Event(self._next(), "tick", e, e if rx is None else rx))
        return self
