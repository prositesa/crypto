"""H1: every captured REST body through the Phase 3 parsers (review scratch, not product code).

Run: python -I -X utf8 rest_replay.py
"""

from __future__ import annotations

import collections
import glob
import json
import os
import sys
import traceback
from decimal import Decimal

from trader.adapters.binance.parsing import ParseFailure
from trader.adapters.binance.parse_market_rest import (
    parse_book_tickers_all,
    parse_depth_snapshot,
    parse_klines,
    parse_listing,
    parse_mark_prices,
    parse_trading_schedule,
)
from trader_domain.contract_family import ContractVenue

D = "C:/Users/NSDAA/CRYPTO/.cache/design"
FETCHED = 1_791_619_800_000_000_000


def load(path: str):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle, parse_float=Decimal)


def venue_of(path: str) -> ContractVenue:
    p = path.replace("\\", "/")
    if "/coinm/" in p and "UM_" not in os.path.basename(p) and "/x_" not in p:
        return ContractVenue.COIN_M
    base = os.path.basename(p)
    if base.startswith(("dapi", "x_dapi")):
        return ContractVenue.COIN_M
    return ContractVenue.USD_M


def symbol_of_depth(path: str, body: dict) -> str:
    if isinstance(body, dict) and "symbol" in body:
        return body["symbol"]
    base = os.path.basename(path)
    for key in ("BTCUSDT_261225", "BTCUSD_261225", "BTCUSD_PERP", "NAVERUSDT", "NVDAUSDT", "BTCUSDT", "ATOMUSDT", "XAUUSDT",
                "NETUSDT", "PUNDIXUSDT", "LGELECTRONICSUSDT", "USDBRLUSDT", "ETHUSDT_270326", "ETHU"):
        if key in base:
            return key
    return "BTCUSDT"


OUT: list[str] = []


def say(*parts) -> None:
    OUT.append(" ".join(str(p) for p in parts))
    print(OUT[-1])


def try_(label: str, fn):
    try:
        return fn()
    except ParseFailure as exc:
        say(f"  {label}: ParseFailure {exc.location}: {exc.reason}")
    except Exception:  # noqa: BLE001 - scratch: this is what we hunt
        say(f"  {label}: EXCEPTION {traceback.format_exc(limit=3)}")
    return None


def main() -> None:
    # --- exchangeInfo ----------------------------------------------------------------------
    infos = [
        ("usdm-rest/02", f"{D}/usdm-rest/out/02_exchangeInfo.json", ContractVenue.USD_M),
        ("coinm/05", f"{D}/coinm/out/05_exchangeInfo.json", ContractVenue.COIN_M),
        ("coinm/42", f"{D}/coinm/out/42_CM_exchangeInfo_uses.json", ContractVenue.COIN_M),
        ("arch/fapi", f"{D}/architect-module-plan/fapi_exchange_info.json", ContractVenue.USD_M),
        ("arch/dapi", f"{D}/architect-module-plan/dapi_exchange_info.json", ContractVenue.COIN_M),
        ("dq/fapi", f"{D}/dq-rules/fapi_exchangeInfo.json", ContractVenue.USD_M),
        ("dq/dapi", f"{D}/dq-rules/dapi_exchangeInfo.json", ContractVenue.COIN_M),
        ("wire/fapi-2026-10-11", "C:/Users/NSDAA/CRYPTO/.cache/review/wire/live/fapi_exchangeInfo_live.json", ContractVenue.USD_M),
        ("wire/dapi-2026-10-11", "C:/Users/NSDAA/CRYPTO/.cache/review/wire/live/dapi_exchangeInfo_live.json", ContractVenue.COIN_M),
    ]
    listings = {}
    say("== exchangeInfo")
    for label, path, venue in infos:
        if not os.path.exists(path):
            say(" ", label, "MISSING")
            continue
        body = load(path)
        if not isinstance(body, dict) or "symbols" not in body:
            say(" ", label, "no symbols key; keys:", list(body)[:5] if isinstance(body, dict) else type(body))
            continue
        res = try_(label, lambda: parse_listing(venue, body, FETCHED))
        if res is None:
            continue
        lst = res.value
        listings[label] = lst
        counts = collections.Counter((r.family.value, r.status_raw) for r in lst.records)
        say(" ", label, venue.value, "raw symbols", len(body["symbols"]), "records", len(lst.records), "skipped", len(lst.skipped_symbols), "rejected", res.rejected, res.samples)
        trading = collections.Counter(r.family.value for r in lst.records if r.is_trading)
        say("    trading by family:", dict(trading), "total trading", sum(trading.values()))
        unk = [r.symbol for r in lst.records if not r.family.is_known]
        if unk:
            say("    UNKNOWN family:", unk[:10], len(unk))
        statuses = collections.Counter(r.status_raw for r in lst.records)
        say("    statuses:", dict(statuses))
        # symbol name properties
        names = [r.symbol for r in lst.records]
        nonascii = [n for n in names if not n.isascii()]
        longest = max(names, key=len)
        say("    non-ascii symbols:", nonascii, "longest:", longest, len(longest))
        weird = [n for n in names if not all(ch.isalnum() or ch == "_" for ch in n)]
        say("    symbols with chars outside alnum/_:", weird[:5])
        # contract types / underlying distribution
        say("    contract types:", dict(collections.Counter(r.contract_type_raw for r in lst.records)))
        say("    underlying:", dict(collections.Counter(r.underlying_raw for r in lst.records)))
        # first-onboard/delivery fields
        dl = [r for r in lst.records if r.family.is_delivery]
        say("    delivery:", [(r.symbol, r.status_raw, r.delivery_ms) for r in dl][:14])

    # --- bookTicker -------------------------------------------------------------------------
    say("== bookTicker (bulk and single)")
    bt = []
    bt += glob.glob(f"{D}/usdm-rest/out/31_*.json") + glob.glob(f"{D}/usdm-rest/out/50_*bookTicker*.json")
    bt += [f"{D}/coinm/out/07_bookTicker_sym.json", f"{D}/coinm/out/08_bookTicker_all.json",
           f"{D}/coinm/out/28_bookTicker_pair.json", f"{D}/coinm/out/37_CM_bookTicker.json", f"{D}/coinm/out/50_UM_bookTicker.json"]
    bt += glob.glob(f"{D}/dq-rules/*bookTicker*.json") + glob.glob(f"{D}/dq-rules/restbt_*.json")
    bt += [f"{D}/architect-module-plan/dapi_book.json", f"{D}/architect-module-plan/fapi_book_cn.json",
           f"{D}/architect-module-plan/fapi_book_xau.json", f"{D}/live-shapes/out/rest-bookTicker-fapi.json",
           f"{D}/architect-module-plan/x_fapi_book_coinm.json"]
    for path in bt:
        if not os.path.exists(path):
            continue
        body = load(path)
        venue = venue_of(path)
        if "37_CM_bookTicker" in path or "08_bookTicker" in path or "07_bookTicker" in path or "28_bookTicker" in path or "dapi_book" in path or "dapi_bookTicker" in path:
            venue = ContractVenue.COIN_M
        res = try_(os.path.basename(path), lambda: parse_book_tickers_all(venue, body, FETCHED))
        if res is None:
            continue
        batch = res.value
        zero = [t.symbol for t in batch.tops if not t.is_two_sided]
        crossed = [t.symbol for t in batch.tops if t.is_crossed]
        nrows = len(body) if isinstance(body, list) else 1
        say(" ", os.path.basename(path), venue.value, "rows", nrows, "tops", len(batch.tops), "rejected", res.rejected, res.samples, "not-two-sided", zero[:6], len(zero), "crossed", crossed[:3])

    # --- premiumIndex -----------------------------------------------------------------------
    say("== premiumIndex")
    pi = glob.glob(f"{D}/usdm-rest/out/30_*.json") + glob.glob(f"{D}/usdm-rest/out/34_*.json") + glob.glob(f"{D}/usdm-rest/out/35_*.json")
    pi += [f"{D}/coinm/out/10_premiumIndex_all.json", f"{D}/coinm/out/11_premiumIndex_pair.json", f"{D}/coinm/out/27_premiumIndex_sym.json",
           f"{D}/coinm/out/38_CM_premiumIndex.json", f"{D}/coinm/out/49_UM_premiumIndex.json"]
    pi += glob.glob(f"{D}/dq-rules/*premiumIndex*.json")
    pi += [f"{D}/architect-module-plan/fapi_premium.json", f"{D}/architect-module-plan/dapi_premium.json",
           f"{D}/architect-module-plan/fapi_premium_q.json", f"{D}/architect-module-plan/x_fapi_premium_coinm.json"]
    for path in pi:
        if not os.path.exists(path):
            continue
        body = load(path)
        venue = venue_of(path)
        if any(k in path for k in ("10_premiumIndex", "11_premiumIndex", "27_premiumIndex", "38_CM", "dapi_premium")):
            venue = ContractVenue.COIN_M
        res = try_(os.path.basename(path), lambda: parse_mark_prices(venue, body, FETCHED))
        if res is None:
            continue
        batch = res.value
        nrows = len(body) if isinstance(body, list) else 1
        t0 = [t.symbol for t in batch.ticks if t.next_funding_ms == 0]
        nofr = [t.symbol for t in batch.ticks if t.funding_rate is None]
        nose = [t.symbol for t in batch.ticks if t.estimated_settle is None]
        say(" ", os.path.basename(path), venue.value, "rows", nrows, "ticks", len(batch.ticks), "rejected", res.rejected, res.samples, "T==0:", len(t0), "no-rate:", len(nofr), "no-settle:", len(nose))

    # --- depth -------------------------------------------------------------------------------
    say("== depth snapshots")
    dp = []
    dp += [p for p in glob.glob(f"{D}/usdm-rest/out/*depth*.json")]
    dp += [p for p in glob.glob(f"{D}/coinm/out/*depth*.json") + glob.glob(f"{D}/coinm/out/*snap*.json")]
    dp += glob.glob(f"{D}/dq-rules/snap_*.json")
    dp += glob.glob(f"{D}/ws-streams/ob_snap_*.json")
    dp += glob.glob(f"{D}/live-shapes/captures/c*-snap-*.json")
    dp += glob.glob(f"{D}/architect-module-plan/*depth*.json")
    dp += [f"{D}/coinm/out/06_depth5.json", f"{D}/coinm/out/36_CM_depth.json", f"{D}/coinm/out/48_UM_depth.json"]
    seen = set()
    for path in sorted(dp):
        if path in seen or not os.path.exists(path):
            continue
        seen.add(path)
        body = load(path)
        if not isinstance(body, dict):
            say(" ", os.path.basename(path), "not an object", type(body))
            continue
        if "bids" not in body:
            # wrapper (c2-snap...) ?
            say(" ", os.path.basename(path), "keys", list(body)[:8])
            inner = body.get("body") or body.get("data")
            if isinstance(inner, dict) and "bids" in inner:
                body = inner
            else:
                continue
        sym = symbol_of_depth(path, body)
        lim = max(len(body["bids"]), len(body["asks"]))
        req = next((v for v in (5, 10, 20, 50, 100, 500, 1000) if lim <= v), 1000)
        try:
            snap = parse_depth_snapshot(body, symbol=sym, requested_limit=req)
        except ParseFailure as exc:
            say(" ", os.path.basename(path), sym, "ParseFailure", exc.location, exc.reason, "bids", len(body["bids"]), "asks", len(body["asks"]))
            continue
        except Exception:  # noqa: BLE001
            say(" ", os.path.basename(path), "EXCEPTION", traceback.format_exc(limit=3))
            continue
        top = (snap.bids[0][0], snap.asks[0][0]) if snap.bids and snap.asks else None
        say(" ", os.path.basename(path), sym, "L", snap.last_update_id, "bids", len(snap.bids), "asks", len(snap.asks), "top", top)

    # --- klines ------------------------------------------------------------------------------
    say("== klines")
    kl = glob.glob(f"{D}/usdm-rest/out/*klines*.json") + glob.glob(f"{D}/usdm-rest/out/*Kl_*.json") + glob.glob(f"{D}/coinm/out/*lines*.json") + glob.glob(f"{D}/coinm/out/*Klines*.json")
    kl += glob.glob(f"{D}/dq-rules/klines_*.json") + glob.glob(f"{D}/architect-module-plan/*klines*.json")
    total_rows = 0
    for path in sorted(set(kl)):
        body = load(path)
        if not isinstance(body, list):
            say(" ", os.path.basename(path), "not a list:", str(body)[:100])
            continue
        res = try_(os.path.basename(path), lambda: parse_klines(body))
        if res is None:
            continue
        total_rows += len(res)
        bad = [b for b in res if not (b.low <= b.open and b.low <= b.close)]
        say(" ", os.path.basename(path), "rows", len(body), "bars", len(res))
    say("  total klines bars parsed", total_rows)

    # --- tradingSchedule ---------------------------------------------------------------------
    say("== tradingSchedule")
    for path in [f"{D}/usdm-rest/out/43_tradingSchedule.json", f"{D}/dq-rules/fapi_tradingSchedule.json"]:
        body = load(path)
        res = try_(os.path.basename(path), lambda: parse_trading_schedule(body, FETCHED))
        if res is None:
            continue
        sched = res.value
        say(" ", os.path.basename(path), "sessions", len(sched.sessions), "rejected", res.rejected, res.samples, "update", sched.update_ms)
        by = collections.Counter((s.group.value, s.session_type.value) for s in sched.sessions)
        say("   ", dict(by))
        # overlap analysis
        multi = 0
        zero = 0
        for group in {s.group for s in sched.sessions}:
            starts = sorted({s.start_ms for s in sched.sessions if s.group is group} | {s.end_ms for s in sched.sessions if s.group is group})
            for a, b in zip(starts, starts[1:]):
                mid = (a + b) // 2
                n = sum(1 for s in sched.sessions if s.group is group and s.contains(mid))
                if n == 0:
                    zero += 1
                elif n > 1:
                    multi += 1
        say("    intervals with 0 sessions:", zero, "with >1 sessions:", multi)
    with open("C:/Users/NSDAA/CRYPTO/.cache/review/h1r/rest_replay_out.txt", "w", encoding="utf-8") as handle:
        handle.write("\n".join(OUT))


if __name__ == "__main__":
    main()
