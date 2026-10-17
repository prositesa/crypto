"""FX-4 fetcher (Phase 10-11 lane P0-5, scratch only): crash-day 1m klines and 1m mark-price klines.

Public USD-M REST, GET only, no key, nothing signed:
    /fapi/v1/klines          interval 1m, limit 1500 -> weight 10 (limit 1..99: 1, 100..499: 2, 500..1000: 5, >1000: 10)
    /fapi/v1/markPriceKlines interval 1m, limit 1500 -> weight 10 (same table)

Days (plan OP18 X-M1..X-M3): 2020-03-12, 2021-05-19, 2025-10-10. Each request starts at 00:00 UTC of the day and
asks 1500 bars, so it runs to 01:00 UTC of the next day (same weight as 1440). For 2020-03-12 one extra request per
symbol and kind (startTime 2020-03-13 01:00 UTC, limit 180, weight 2) reaches 04:00 UTC, because that cascade ended
in the first UTC hours of 03-13; the manifest records the time of each symbol's low so the choice can be checked.

Symbols: the eight of the P4 plan's 2025-10-10 crash constant table (.cache/p4-design/PLAN.md:754): BTC, ETH, BNB,
SOL, XRP, LINK, DOGE, AVAX (USDT perpetuals). A symbol not yet listed on a day (onboardDate from the saved
exchangeInfo of the sibling capture) is NOT requested and is recorded as NOT_LISTED.

Budget (task): at most 25 requests a minute, at most 480 weight in total; another job shares the IP. This script
sends one request every 2.6 s (at most 23 a minute), keeps a weight ledger and refuses to send a request that would
take it over 480, pauses 60 s when the IP's X-MBX-USED-WEIGHT-1M passes 1200, and stops at the first 418 or 429.
Resumable: a body already on disk is not requested again.

Run (paths are arguments; nothing is imported from the data directory):
    C:/Python314/python.exe -I fetch_fx4.py <exchangeInfo.json> <out_dir>
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HOST = "https://fapi.binance.com"
SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "LINKUSDT", "DOGEUSDT", "AVAXUSDT")
DAYS = ("2020-03-12", "2021-05-19", "2025-10-10")
KINDS = (("klines", "/fapi/v1/klines"), ("markPriceKlines", "/fapi/v1/markPriceKlines"))
WEIGHT_CAP = 480
SPACING_S = 2.6
IP_WEIGHT_PAUSE = 1200
MIN_MS = 60_000


def weight_for_limit(limit: int) -> int:
    if limit < 100:
        return 1
    if limit < 500:
        return 2
    if limit <= 1000:
        return 5
    return 10


def day_ms(day: str) -> int:
    d = dt.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
    return int(d.timestamp() * 1000)


def plan_requests(onboard: dict[str, int]) -> tuple[list[dict], list[dict]]:
    reqs: list[dict] = []
    skipped: list[dict] = []
    for day in DAYS:
        start = day_ms(day)
        for sym in SYMBOLS:
            ob = onboard.get(sym)
            if ob is None or ob >= start:
                skipped.append({"day": day, "symbol": sym, "reason": "NOT_LISTED", "onboard_ms": ob})
                continue
            for kind, path in KINDS:
                parts = [(start, 1500, "a")]
                if day == "2020-03-12":
                    parts.append((start + 1500 * MIN_MS, 180, "b"))
                for st, limit, part in parts:
                    reqs.append({
                        "day": day, "symbol": sym, "kind": kind, "path": path, "part": part,
                        "params": {"symbol": sym, "interval": "1m", "startTime": st, "limit": limit},
                        "weight": weight_for_limit(limit),
                        "file": f"{day}/{sym}_{kind}_1m_{part}.json",
                    })
    # Second pass (added after the first run): BtcState needs sigma_1m over at least 1440 closed 1m bars (plan OP7),
    # but the cascades start 790 (2021-05-19) to 1280 (2025-10-10) bars into their day, so a replay that starts at
    # 00:00 would still be warming up at the crash and could never show the BTC-shock veto (G-S03, OP18). One request
    # per day gives BTCUSDT the 1440 trade bars of the previous UTC day (weight 10 each, 30 in all; 470 cumulative).
    for day in DAYS:
        start = day_ms(day) - 1440 * MIN_MS
        reqs.append({
            "day": day, "symbol": "BTCUSDT", "kind": "klines", "path": "/fapi/v1/klines", "part": "warmup",
            "params": {"symbol": "BTCUSDT", "interval": "1m", "startTime": start, "limit": 1440},
            "weight": weight_for_limit(1440),
            "file": f"{day}/BTCUSDT_klines_1m_warmup.json",
        })
    return reqs, skipped


def spent_so_far(log_path: Path) -> int:
    if not log_path.exists():
        return 0
    total = 0
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if line:
            rec = json.loads(line)
            if rec.get("status") is not None:  # any request that reached the server counts
                total += int(rec["weight_doc"])
    return total


def main() -> int:
    info_path, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    info = json.loads(info_path.read_text(encoding="utf-8"))
    onboard = {s["symbol"]: int(s["onboardDate"]) for s in info["symbols"] if s["symbol"] in SYMBOLS}
    reqs, skipped = plan_requests(onboard)
    log_path = out_dir / "fetch_log.jsonl"
    already = spent_so_far(log_path)
    todo = [r for r in reqs if not (out_dir / r["file"]).exists()]
    planned_weight = already + sum(r["weight"] for r in todo)
    print(f"requests to send {len(todo)}, weight already spent {already}, cumulative planned weight {planned_weight}, "
          f"skipped {len(skipped)}", flush=True)
    if planned_weight > WEIGHT_CAP:
        print("REFUSED: cumulative planned weight over the cap", flush=True)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)
    spent = already
    sent = 0
    last_send = 0.0
    with log_path.open("a", encoding="utf-8") as log:
        for r in reqs:
            target = out_dir / r["file"]
            if target.exists():
                continue
            if spent + r["weight"] > WEIGHT_CAP:
                print("STOP: weight cap would be passed", flush=True)
                return 3
            wait = SPACING_S - (time.time() - last_send)
            if wait > 0:
                time.sleep(wait)
            url = f"{HOST}{r['path']}?{urllib.parse.urlencode(r['params'])}"
            req = urllib.request.Request(url, headers={"User-Agent": "p10-fixtures-fx4/1"}, method="GET")
            last_send = time.time()
            rec = {"file": r["file"], "url": url, "weight_doc": r["weight"], "sent_utc_ms": int(last_send * 1000)}
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - fixed public https host
                    body = resp.read()
                    rec["status"] = resp.status
                    rec["used_weight_1m"] = resp.headers.get("X-MBX-USED-WEIGHT-1M")
                    rec["date"] = resp.headers.get("Date")
            except urllib.error.HTTPError as e:
                rec["status"] = e.code
                rec["error"] = e.read()[:300].decode("utf-8", "replace")
                log.write(json.dumps(rec) + "\n")
                log.flush()
                print("HTTP", e.code, r["file"], rec["error"], flush=True)
                return 4
            except OSError as e:
                rec["status"] = None
                rec["error"] = repr(e)
                log.write(json.dumps(rec) + "\n")
                log.flush()
                print("NETWORK ERROR", r["file"], repr(e), flush=True)
                return 5
            spent += r["weight"]
            sent += 1
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            rows = json.loads(body)
            rec.update({"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "rows": len(rows),
                        "first_open_ms": rows[0][0] if rows else None, "last_open_ms": rows[-1][0] if rows else None})
            log.write(json.dumps(rec) + "\n")
            log.flush()
            print(f"{sent:2d} {r['file']} rows {len(rows)} w1m {rec['used_weight_1m']} spent {spent}", flush=True)
            used = int(rec["used_weight_1m"] or 0)
            if used > IP_WEIGHT_PAUSE:
                print(f"IP weight {used} > {IP_WEIGHT_PAUSE}: pausing 60 s", flush=True)
                time.sleep(60)
    (out_dir / "skipped.json").write_text(json.dumps(skipped, indent=1), encoding="utf-8")
    print(f"done: sent {sent}, weight spent {spent}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
