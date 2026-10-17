"""Throwaway: public probes through the REAL BinanceAdapter (Phase 2 network law, <= 20 total).

Unauthenticated GETs only: /fapi/v1/time (1 + 3 for the offset round) and /fapi/v1/exchangeInfo (1).
The adapter is the PUBLIC one (no credentials). Prints what the parsers made of the real answers.
"""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, "src")

from trader.adapters.base.transport import PatternScrubber, TransportKind, create_transport  # noqa: E402
from trader.adapters.binance import BinanceAdapter, BinanceReadSettings  # noqa: E402
from trader.adapters.binance.endpoints import HostKind  # noqa: E402
from trader_domain.clock import ClockOffsetPolicy, SystemClock  # noqa: E402

ORIGIN = "https://fapi.binance.com"
OUT = Path(".cache/binance-read")


def utc() -> str:
    return SystemClock().now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")


async def main() -> None:
    clock = SystemClock()
    settings = BinanceReadSettings(
        futures_origin=ORIGIN,
        clock_policy=ClockOffsetPolicy(sample_count=3),
        sync_clock_on_connect=False,
    )
    transport = create_transport(
        TransportKind.STDLIB, settings.transport_settings(), clock, PatternScrubber()
    )
    adapter = BinanceAdapter(settings, transport, clock)
    log: list[str] = []
    try:
        t0 = utc()
        raw = await adapter.server_time_ms()
        log.append(f"{t0} GET /fapi/v1/time -> parsed serverTime={raw}")
        print(log[-1])
        snap = adapter.budget_snapshots()[HostKind.FUTURES]
        print("budget after time:", snap.observed_used, snap.own_in_window, snap.missing_weight_headers)

        t1 = utc()
        info = await adapter.exchange_info()
        report = adapter.exchange_info_report()
        log.append(f"{t1} GET /fapi/v1/exchangeInfo -> {len(info.symbols)} symbols")
        print(log[-1])
        print("report:", report.symbol_count, len(report.skipped), report.unknown_values, report.weight_limit_adopted, report.info_lag_ms)
        print("diag:", adapter.read_diagnostics())
        snap = adapter.budget_snapshots()[HostKind.FUTURES]
        print("budget after info:", snap.limit_per_minute, snap.cap_non_protect, snap.observed_used, snap.own_in_window)
        cached = json.loads((OUT / "exchangeInfo.json").read_text(encoding="utf-8"))
        old = {s["symbol"] for s in cached["symbols"]}
        new = {s.symbol for s in info.symbols}
        print("symbols added since probe 8:", sorted(new - old)[:10], "removed:", sorted(old - new)[:10])
        btc = info.spec("BTCUSDT")
        print("BTCUSDT:", btc.status, btc.tick_size, btc.min_notional, btc.step_size)

        t2 = utc()
        estimate = await adapter.server_time_offset()
        log.append(f"{t2} 3 x GET /fapi/v1/time (offset round) -> state={estimate.state} offset_ms={(estimate.offset_ns or 0)/1e6:.1f} rtt_ms={(estimate.rtt_ns or 0)/1e6:.1f} unc_ms={(estimate.uncertainty_ns or 0)/1e6:.1f} reasons={[r.value for r in estimate.reasons]}")
        print(log[-1])
        snap = adapter.budget_snapshots()[HostKind.FUTURES]
        print("budget end:", snap.observed_used, snap.own_in_window, snap.missing_weight_headers, snap.unreadable_weight_headers)
    finally:
        await adapter.close()
    (OUT / "probe_adapter_log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")


asyncio.run(main())
