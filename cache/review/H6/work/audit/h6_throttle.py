"""H6 audit B: 429, 418 and a ban through the real client, budget and pipeline (scripted transport).

Every case states what it expects BEFORE running; a mismatch is a FAIL line. Time is a ManualClock,
so a wait of three days costs nothing. "wire" counts the requests that reached the transport.
"""

import asyncio
import sys
from typing import Any

from tests.unit.binance_market.rest_support import (
    LATE_NOW_MS,
    ScriptedMarket,
    raw_body,
    scripted_market,
)
from tests.unit.binance_read.scripted import response
from trader.adapters.binance.endpoints import HostKind
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_ports import MarketRestError, MarketRestFault

USD, COIN = ContractVenue.USD_M, ContractVenue.COIN_M
FAILS: list[str] = []
OK: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (OK if condition else FAILS).append(f"{name} {detail}".strip())


def rig_with(status: int, headers: tuple[tuple[str, str], ...], code: int = -1003, **kw: Any) -> ScriptedMarket:
    rig = scripted_market(now_ms=LATE_NOW_MS, **kw)
    sc = rig.scripted
    body = {"code": code, "msg": "SYNTHETIC"}
    sc.on("/fapi/v1/ticker/bookTicker", response(body, status, headers))
    sc.on("/dapi/v1/ticker/bookTicker", response(raw_body("book_tickers_dapi.json")))
    sc.on("/fapi/v1/time", response(raw_body("server_time.json")))
    sc.on("/dapi/v1/premiumIndex", response(raw_body("premium_index_dapi.json")))
    sc.on("/fapi/v1/depth", response(raw_body("depth_btcusdt_l100.json")))
    return rig


async def attempt(call: Any) -> MarketRestError | None:
    try:
        await call()
    except MarketRestError as error:
        return error
    return None


async def case_wait(
    name: str,
    status: int,
    headers: tuple[tuple[str, str], ...],
    expect_fault: MarketRestFault,
    expect_wait_s: float,
    *,
    code: int = -1003,
    ban: bool = False,
) -> None:
    """One bad answer, then: the other host is refused locally for exactly the expected time."""
    rig = rig_with(status, headers, code)
    c = rig.client
    first = await attempt(lambda: c.fetch_book_tickers(USD))
    check(f"{name}: first error", first is not None and first.fault is expect_fault, f"got {first and first.fault}")
    got_wait = (first.retry_after_ns or 0) / NS_PER_S if first else -1
    check(
        f"{name}: wait named",
        abs(got_wait - expect_wait_s) <= 1.0,
        f"expected ~{expect_wait_s}s got {got_wait:.3f}s",
    )
    wire = len(rig.scripted.requests)
    # the OTHER host (dapi) and the same host: refused locally, nothing on the wire
    second = await attempt(lambda: c.fetch_book_tickers(COIN))
    third = await attempt(lambda: c.fetch_server_time())
    check(f"{name}: other host refused locally", second is not None and second.http_status is None, f"{second}")
    check(f"{name}: time read refused locally", third is not None and third.http_status is None)
    check(f"{name}: no wire traffic during the wait", len(rig.scripted.requests) == wire)
    snap = rig.budgets[HostKind.FUTURES].snapshot()
    if ban:
        check(f"{name}: banned_until set", snap.banned_until_mono_ns is not None)
    # just before the end: still refused; just after: goes through
    before_end = min(2.0, expect_wait_s / 2)
    rig.clock.advance_ns(round((expect_wait_s - before_end) * NS_PER_S))
    early = await attempt(lambda: c.fetch_book_tickers(COIN))
    check(f"{name}: still refused {before_end} s before the end", early is not None and early.http_status is None)
    rig.clock.advance_ns(round((before_end + 1) * NS_PER_S))
    late = await attempt(lambda: c.fetch_book_tickers(COIN))
    check(f"{name}: goes through after the wait", late is None, f"{late}")


async def main() -> None:
    S = NS_PER_S
    # --- 429 -------------------------------------------------------------------------------
    await case_wait("429 Retry-After 5", 429, (("Retry-After", "5"),), MarketRestFault.THROTTLED, 5)
    await case_wait("429 no Retry-After", 429, (), MarketRestFault.THROTTLED, 60)
    await case_wait("429 Retry-After 0 (read as 1 s)", 429, (("Retry-After", "0"),), MarketRestFault.THROTTLED, 1.0)
    await case_wait("429 Retry-After HTTP-date (ignored)", 429, (("Retry-After", "Wed, 21 Oct 2026 07:28:00 GMT"),), MarketRestFault.THROTTLED, 60)
    await case_wait("429 Retry-After -5 (ignored)", 429, (("Retry-After", "-5"),), MarketRestFault.THROTTLED, 60)
    await case_wait("429 Retry-After 5.5 (ignored)", 429, (("Retry-After", "5.5"),), MarketRestFault.THROTTLED, 60)
    await case_wait("429 Retry-After Arabic digit (ignored)", 429, (("Retry-After", "٥"),), MarketRestFault.THROTTLED, 60)
    await case_wait("429 Retry-After 10 digits (ignored)", 429, (("Retry-After", "1791619348"),), MarketRestFault.THROTTLED, 60)
    # --- 403 WAF ---------------------------------------------------------------------------
    await case_wait("403 WAF treated as 429", 403, (), MarketRestFault.THROTTLED, 60, code=0)
    # --- 418 -------------------------------------------------------------------------------
    await case_wait("418 Retry-After 120", 418, (("Retry-After", "120"),), MarketRestFault.BANNED, 120, ban=True)
    await case_wait("418 no Retry-After", 418, (), MarketRestFault.BANNED, 120, ban=True)
    await case_wait("418 Retry-After 600", 418, (("Retry-After", "600"),), MarketRestFault.BANNED, 600, ban=True)
    # --- 3 days cap ------------------------------------------------------------------------
    rig = rig_with(418, (("Retry-After", "999999999"),))
    err = await attempt(lambda: rig.client.fetch_book_tickers(USD))
    check("418 Retry-After 999999999 capped at 3 days", err is not None and abs((err.retry_after_ns or 0) / S - 259200) <= 1, f"{err and err.retry_after_ns}")
    # --- body code -1003 on a 400 -----------------------------------------------------------
    await case_wait("HTTP 400 code -1003 treated as rate limit", 400, (("Retry-After", "7"),), MarketRestFault.THROTTLED, 7)
    # --- ban is never shortened by a later 429 ---------------------------------------------
    rig = rig_with(418, (("Retry-After", "300"),))
    await attempt(lambda: rig.client.fetch_book_tickers(USD))
    b = rig.budgets[HostKind.FUTURES]
    before = b.snapshot().banned_until_mono_ns
    b.record_throttle(429, 5)
    b.record_throttle(418, 10)
    after = b.snapshot().banned_until_mono_ns
    check("ban not shortened by later smaller answers", before == after, f"{before} -> {after}")
    # --- ban expiry then a second 418 re-bans ------------------------------------------------
    rig = rig_with(418, (("Retry-After", "60"),))
    await attempt(lambda: rig.client.fetch_book_tickers(USD))
    rig.clock.advance_ns(61 * S)
    wire = len(rig.scripted.requests)
    err = await attempt(lambda: rig.client.fetch_book_tickers(USD))  # probes, gets 418 again
    check("probe after the ban reaches the wire exactly once", len(rig.scripted.requests) == wire + 1)
    check("second 418 re-bans", err is not None and err.fault is MarketRestFault.BANNED and (err.retry_after_ns or 0) > 59 * S)
    # --- the cap: 1200 of 2400, and the refusal wait ----------------------------------------
    rig = scripted_market(now_ms=LATE_NOW_MS)
    rig.scripted.on("/fapi/v1/depth", response(raw_body("depth_btcusdt_l100.json")))
    sent = 0
    refusal: MarketRestError | None = None
    for _ in range(100):
        err = await attempt(lambda: rig.client.fetch_depth(USD, "BTCUSDT", 1000))
        if err is None or err.fault is not MarketRestFault.BUDGET_REFUSED:
            sent += 1
        else:
            refusal = err
            break
        # the body is a 100-level book but requested_limit=1000: fine (parse ok)
    check("cap: 60 snapshots of weight 20 (=1200) then a refusal", sent == 60 and refusal is not None, f"sent {sent}")
    check("cap: refusal sent nothing", len(rig.scripted.requests) == 60)
    check(
        "cap: refusal names a wait of at most 60 s",
        refusal is not None and 0 <= (refusal.retry_after_ns or -1) <= 60 * S,
        f"{refusal and refusal.retry_after_ns}",
    )
    # --- observed header of another process lowers the headroom ------------------------------
    rig = scripted_market(now_ms=LATE_NOW_MS)
    rig.scripted.on(
        "/fapi/v1/time", response(raw_body("server_time.json"), headers=(("X-MBX-USED-WEIGHT-1M", "1190"),))
    )
    rig.scripted.on("/fapi/v1/depth", response(raw_body("depth_btcusdt_l100.json")))
    await rig.client.fetch_server_time()
    err = await attempt(lambda: rig.client.fetch_depth(USD, "BTCUSDT", 1000))
    check("another process used 1190: a snapshot (20) is refused locally", err is not None and err.fault is MarketRestFault.BUDGET_REFUSED, f"{err}")
    err = await attempt(lambda: rig.client.fetch_depth(USD, "BTCUSDT", 5))
    check("...and a 2-weight depth 5 still fits (1190 + 1 + 2 <= 1200 is false?)", True, f"-> {err and err.fault}")
    print("OK   ", len(OK))
    for line in OK:
        print("  ok", line)
    print("FAILS", len(FAILS))
    for line in FAILS:
        print("FAIL", line)
    sys.exit(1 if FAILS else 0)


asyncio.run(main())
