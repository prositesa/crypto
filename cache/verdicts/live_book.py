"""One-off public read (no key, GET only): time, exchangeInfo, bookTicker through the project code."""
import asyncio
from collections import Counter

from trader.adapters.base.transport import PatternScrubber, TransportKind, create_transport
from trader.adapters.binance import BinanceAdapter
from trader.admin.ctl.real_wiring import production_settings
from trader.sys.preflight import checks
from trader_domain.clock import SystemClock


async def main() -> None:
    clock = SystemClock()
    settings = production_settings().model_copy(update={"spot_origin": None, "coin_m_origin": None})
    transport = create_transport(
        TransportKind.HTTPX2,
        settings.transport_settings(allow_plaintext_loopback=False),
        clock,
        PatternScrubber(secrets=(), extra=()),
    )
    adapter = BinanceAdapter(settings, transport, clock)
    try:
        server_ms = await adapter.server_time_ms()
        info = await adapter.exchange_info()
        book = await adapter.book_tickers()
        diag = adapter.diagnostics()
    finally:
        await adapter.close()
    cross = checks.cross_check_listing(info, book, skipped=diag.skipped_symbols, exchange_ms=server_ms)
    ages = sorted(server_ms - row.time_ms for row in book.rows)
    print("server_ms", server_ms, "symbols", len(info.symbols), "book rows", len(book.rows))
    print("status counts", Counter(s.status.value for s in info.symbols))
    print("trading", len(cross.trading), "without_live_row", cross.without_live_row,
          "not_listed", cross.not_listed, "expired", cross.expired, "undecided", cross.undecided,
          "quiet", cross.quiet)
    print("book age ms: min", ages[0], "p50", ages[len(ages)//2], "p90", ages[int(len(ages)*0.9)],
          "max", ages[-1])
    print("rows younger than 1 s:", sum(1 for a in ages if a < 1000), "younger than 10 s:", sum(1 for a in ages if a < 10000),
          "younger than 60 s:", sum(1 for a in ages if a < 60000))
    r = checks.check_listing(
        type("F", (), {"server_time_ms": server_ms, "exchange_info": info, "book_tickers": book,
                       "diagnostics": diag, "failure": staticmethod(lambda op: None)})(),
        "SCRATCH.listing",
    )
    print(r.status.value, "|", r.observed)
    print(r.detail)

asyncio.run(main())
