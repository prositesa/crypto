"""Throw-away: four UNAUTHENTICATED public GETs through the transport (two per implementation).

Phase 2 network law: at most 20 unauthenticated GETs to Binance public futures endpoints, each
recorded. This script sends exactly 4 and prints what is needed for the record. It sends no key,
no signature and no secret, and it prints no response body other than its size and key names.
"""

import asyncio
import json
import sys

from trader_domain.clock import SystemClock

from trader.adapters.base.transport import (
    Deadlines,
    HttpRequest,
    HttpResponse,
    TransportFault,
    TransportKind,
    TransportSettings,
    create_transport,
    extract_rate_limit_headers,
)

ORIGIN = "https://fapi.binance.com"
PATHS = ["/fapi/v1/time"]
CAP = 64 * 1024 * 1024  # probe only: measure the real size


def summarize(response: HttpResponse) -> dict[str, object]:
    limits = extract_rate_limit_headers(response)
    names = sorted({name.lower() for name, _ in response.headers})
    info: dict[str, object] = {
        "status": response.status,
        "reason": response.reason,
        "http_version": response.http_version,
        "body_bytes": len(response.body),
        "elapsed_ms": response.elapsed_ms,
        "content_length": response.header("content-length"),
        "transfer_encoding": response.header("transfer-encoding"),
        "content_encoding": response.header("content-encoding"),
        "content_type": response.header("content-type"),
        "connection": response.header("connection"),
        "header_names": names,
        "rate_limit": [(r.kind.value, f"{r.interval_number}{r.interval_unit}", r.value) for r in limits.readings],
        "rate_limit_malformed": list(limits.malformed),
    }
    try:
        parsed = json.loads(response.body)
        if isinstance(parsed, dict):
            info["json_top_level_keys"] = sorted(parsed.keys())[:30]
            symbols = parsed.get("symbols")
            if isinstance(symbols, list):
                info["symbols_count"] = len(symbols)
    except ValueError:
        info["json"] = "unparsable"
    return info


async def one(kind: TransportKind, path: str) -> dict[str, object]:
    clock = SystemClock()
    settings = TransportSettings(
        allowed_origins=frozenset({ORIGIN}), max_response_bytes=CAP, max_concurrent_requests=1
    )
    transport = create_transport(kind, settings, clock)
    started = clock.now_utc().isoformat(timespec="seconds")
    try:
        response = await transport.send(
            HttpRequest(origin=ORIGIN, path=path),
            Deadlines(connect_ms=10_000, write_ms=10_000, read_ms=20_000, total_ms=60_000),
        )
        return {"utc": started, "impl": kind.value, "path": path, **summarize(response)}
    except TransportFault as fault:
        return {"utc": started, "impl": kind.value, "path": path, "fault": str(fault)}
    finally:
        await transport.aclose()


async def main() -> None:
    for path in PATHS:
        for kind in (TransportKind.HTTPX2, TransportKind.STDLIB):
            print(json.dumps(await one(kind, path), sort_keys=True))
            sys.stdout.flush()


asyncio.run(main())
