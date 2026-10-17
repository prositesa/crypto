"""ONE read-only public WebSocket connection with the project's own stream transport.

Limits (G7): one connection, at most 90 s (this one lasts about 10 s), ONE control frame
(SUBSCRIBE !bookTicker), public route only, no key, nothing signed.
"""

import asyncio
import collections
import sys

sys.path.insert(0, "src")

from trader.adapters.base.transport import PatternScrubber, StreamSettings, create_stream_transport
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.admin.ctl.market_real_wiring import PRODUCTION_FUTURES_STREAM_ORIGIN
from trader_domain.clock import SystemClock
from trader_domain.stream_seam import (
    ControlMethod,
    StreamControl,
    StreamDeadlines,
    StreamFault,
    StreamRoute,
    StreamTarget,
)

WINDOW_S = 8


async def main() -> None:
    clock = SystemClock()
    transport = create_stream_transport(
        StreamSettings(allowed_origins=frozenset({PRODUCTION_FUTURES_STREAM_ORIGIN})),
        clock,
        PatternScrubber(),
    )
    decoder = BinanceStreamDecoder()
    kinds: collections.Counter[str] = collections.Counter()
    first_data_ms = None
    try:
        started = clock.monotonic_ns()
        session = await transport.connect(
            StreamTarget(PRODUCTION_FUTURES_STREAM_ORIGIN, StreamRoute.PUBLIC),
            StreamDeadlines(connect_ms=10_000, close_ms=2_000),
        )
        print("connected in", round((clock.monotonic_ns() - started) / 1e6), "ms",
              "compression:", session.negotiated_compression)
        await session.send_control(StreamControl(ControlMethod.SUBSCRIBE, ("!bookTicker",), 1))
        deadline = clock.monotonic_ns() + WINDOW_S * 1_000_000_000
        while clock.monotonic_ns() < deadline:
            try:
                frame = await asyncio.wait_for(session.receive(), timeout=5)
            except TimeoutError:
                print("no frame within 5 s")
                break
            decoded = decoder.decode(frame.text)
            kinds[type(decoded).__name__] += 1
            if first_data_ms is None and type(decoded).__name__ not in {"ControlReply"}:
                first_data_ms = round((clock.monotonic_ns() - started) / 1e6)
        print("frames by kind:", dict(kinds), "first data after", first_data_ms, "ms")
        print("frames", session.frames_received, "bytes", session.bytes_received)
        info = await session.close()
        print("closed:", info)
    except StreamFault as fault:
        print("FAULT", fault.phase, fault.fault_class, fault.reason, fault.close_code, fault.http_status)
    finally:
        await transport.aclose()


asyncio.run(main())
