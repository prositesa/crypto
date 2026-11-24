"""B8 native MarketHub -> existing MarketFacts adapter; no second feed or network client.

Recomputes the current entry gate conservatively from the actual global view.
No old false gate is upgraded. Missing/stale native hub facts remain unavailable;
no Boolean supplied by a caller is an authenticated source or READY assertion.
"""

from dataclasses import replace

from trader.marketdata.session import MarketHub
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_targets import TARGET_HISTORY_HOURS
from trader_domain.candles import Candle, Timeframe
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import SymbolVerdict, entry_gate_open


class HubFacts:
    def __init__(self, hub: MarketHub) -> None:
        if type(hub) is not MarketHub:
            raise ValueError("NATIVE_MARKET_HUB_REQUIRED")
        self._hub = hub

    def snapshot(self, symbol: str) -> SymbolSnapshot | None:
        return self._hub.view.symbol(symbol)

    def verdict(self, symbol: str) -> SymbolVerdict:
        view = self._hub.view
        verdict = view.verdict(symbol)
        global_verdict = view.global_verdict()
        return replace(
            verdict,
            gate_open=verdict.gate_open is True
            and verdict.excluded is False
            and verdict.provisional is False
            and entry_gate_open(verdict.state, global_verdict.state),
        )

    def closed_candles(
        self, symbol: str, timeframe: Timeframe, count: int, until_exch_ms: int
    ) -> tuple[Candle, ...]:
        if (
            type(timeframe) is not Timeframe
            or type(count) is not int
            or not 0 <= count <= TARGET_HISTORY_HOURS + 1
            or type(until_exch_ms) is not int
            or not 0 <= until_exch_ms <= MAX_INT64
        ):
            raise ValueError("CANDLE_READ_SCOPE_REFUSED")
        store = self._hub.candles
        if count == 0 or store is None:
            return ()
        # Filter the bounded native store BEFORE truncation, so future arrivals
        # cannot evict historical evidence at the caller's original cut.
        held = store.closed(symbol, timeframe)
        return tuple(
            b for b in held if b.closed and b.open_time_ms + timeframe.milliseconds <= until_exch_ms
        )[-count:]
