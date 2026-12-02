"""Real strict kline decoding into the in-process Core/Scout scan engine."""

import json
from typing import Final

from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.intel.scan_projection import ScanProjection
from trader.marketdata.state import Receipt
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    OffsetSample,
)
from trader_domain.market_ports import KlineEvent
from trader_domain.scan_features import PushOutcome, ScanFeatureParams
from trader_domain.scan_vocab import FeatureState

T0: Final = 1_800_000_000_000
MINUTE: Final = 60_000
MONO: Final = 100 * NS_PER_S


def wire(symbol: str, at_ms: int, *, quote: str = "60") -> str:
    """A strict Binance combined-stream frame with cumulative bar values."""
    return json.dumps(
        {
            "stream": f"{symbol.lower()}@kline_1m",
            "data": {
                "e": "kline",
                "E": at_ms,
                "s": symbol,
                "k": {
                    "t": T0,
                    "T": T0 + MINUTE - 1,
                    "s": symbol,
                    "i": "1m",
                    "f": 1,
                    "L": 60,
                    "o": "1",
                    "c": "1",
                    "h": "1",
                    "l": "1",
                    "v": quote,
                    "n": 60,
                    "x": False,
                    "q": quote,
                    "V": "30",
                    "Q": "30",
                    "B": "0",
                },
            },
        }
    )


def test_strict_decoder_to_projection_carries_pairs_and_original_stamps() -> None:
    decoder = BinanceStreamDecoder()
    scan = ScanProjection(
        symbols=frozenset({"BTCUSDT", "ALTUSDT", "NEWUSDT"}),
        params=ScanFeatureParams(sigma_half_life_bars=3, sigma_min_bars=2),
        max_age_ms=1_000,
    )
    clock = ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(),
        samples=(
            OffsetSample(
                offset_ns=0,
                rtt_ns=0,
                uncertainty_ns=NS_PER_MS,
                anchor_utc_ns=T0 * NS_PER_MS,
                anchor_mono_ns=MONO,
                server_time_ms=T0,
            ),
        ),
        invalidated=False,
    )
    delayed = Receipt(mono_ns=MONO + 500 * NS_PER_MS, utc_ns=(T0 + 500) * NS_PER_MS)
    for symbol in ("BTCUSDT", "ALTUSDT"):
        decoded = decoder.decode(wire(symbol, T0))
        assert isinstance(decoded, KlineEvent)
        assert scan.push(decoded, delayed, clock) is PushOutcome.ACCEPTED
    first = scan.read(clock.project(host_utc_ns=delayed.utc_ns, monotonic_ns=delayed.mono_ns))
    assert first.snapshot is not None
    assert tuple(row.symbol for row in first.snapshot.rows) == ("ALTUSDT", "BTCUSDT")
    assert all(row.age_ms == 500 for row in first.snapshot.rows)
    assert first.coverage["NEWUSDT"] is FeatureState.MISSING
    changed = decoder.decode(wire("ALTUSDT", T0 + 1_000, quote="61"))
    assert isinstance(changed, KlineEvent)
    assert scan.push(changed, delayed, clock) is PushOutcome.ACCEPTED
    current = scan.read(
        clock.project(host_utc_ns=(T0 + 1_001) * NS_PER_MS, monotonic_ns=MONO + 1_001 * NS_PER_MS)
    )
    assert current.snapshot is not None
    assert tuple(row.age_ms for row in current.snapshot.rows) == (1, 1_001)
    assert current.coverage["BTCUSDT"] is FeatureState.STALE
    assert current.originals["BTCUSDT"] is first.originals["BTCUSDT"]
    assert current.originals["ALTUSDT"].event.event_ms == T0 + 1_000
    assert current.originals["ALTUSDT"].event.bar.close_time_ms == T0 + MINUTE - 1
    assert current.originals["ALTUSDT"].receipt is delayed
    scan.invalidate(frozenset({"BTCUSDT"}))
    after_loss = scan.read(current.clock)
    assert after_loss.snapshot is not None
    assert tuple(row.symbol for row in after_loss.snapshot.rows) == ("ALTUSDT",)
    assert after_loss.coverage["BTCUSDT"] is FeatureState.MISSING
