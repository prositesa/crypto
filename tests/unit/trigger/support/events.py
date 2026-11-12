"""A builder of oracle-schema event streams with increasing ``seq`` (the self-test's style)."""

from tests.unit.trigger.oracles import fraction_eval as oracle
from tests.unit.trigger.support.plans import SYMBOL, T0

DEFAULT_LAG_MS = 100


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

    def fact(
        self, e: int, name: str, value: str, *, symbol: str = SYMBOL, exact: bool = False
    ) -> "Stream":
        """A numeric fact; ``exact`` marks a DEPTH value that is not a lower bound."""
        row = oracle.Event(self._next(), "fact", e, e, symbol, name=name, value=value, exact=exact)
        self.events.append(row)
        return self

    def state(self, e: int, name: str, value: str, *, symbol: str = SYMBOL) -> "Stream":
        row = oracle.Event(self._next(), "state", e, e, symbol, name=name, value=value)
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
