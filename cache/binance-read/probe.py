"""Throwaway: unauthenticated public probes (Phase 2 network law). Prints status, headers, shape."""
import asyncio
import json
import sys
from pathlib import Path

from trader.adapters.base.transport import (
    Deadlines, HttpRequest, TransportKind, TransportSettings, create_transport,
)
from trader_domain.clock import SystemClock

ORIGIN = "https://fapi.binance.com"
OUT = Path(__file__).parent


async def one(path: str, query: tuple[tuple[str, str], ...], save: str | None) -> None:
    settings = TransportSettings(
        allowed_origins=frozenset({ORIGIN}), max_response_bytes=8 * 1024 * 1024, max_concurrent_requests=2
    )
    transport = create_transport(TransportKind.STDLIB, settings, SystemClock())
    try:
        resp = await transport.send(
            HttpRequest(origin=ORIGIN, path=path, query=query),
            Deadlines(connect_ms=10000, write_ms=5000, read_ms=15000, total_ms=30000),
        )
    finally:
        await transport.aclose()
    print("STATUS", resp.status, resp.reason, resp.http_version, "elapsed_ms", resp.elapsed_ms, "bytes", len(resp.body))
    for k, v in resp.headers:
        print("  H", k, "=", v)
    if save:
        (OUT / save).write_bytes(resp.body)
    text = resp.body.decode("utf-8")
    if len(text) < 600:
        print("BODY", text)
    else:
        data = json.loads(text)
        print("TOP KEYS", list(data) if isinstance(data, dict) else type(data))


if __name__ == "__main__":
    which = sys.argv[1]
    if which == "time":
        asyncio.run(one("/fapi/v1/time", (), "time.json"))
    elif which == "info":
        asyncio.run(one("/fapi/v1/exchangeInfo", (), "exchangeInfo.json"))
    elif which == "err":
        asyncio.run(one("/fapi/v1/openInterest", (("symbol", "NOSUCHSYMBOLX"),), "err_invalid_symbol.json"))
