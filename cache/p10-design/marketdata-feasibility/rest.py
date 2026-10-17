"""Public GET requests for the Phase 10-11 feasibility study (no key). Usage: rest.py <step>.

Every request prints the used-weight header so the shared IP budget stays visible.
"""

import json
import sys
import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).with_name("rest")
OUT.mkdir(exist_ok=True)
UA = "p10-feasibility/1"


def get(url: str, save: str | None = None) -> tuple[object, dict[str, str], float, float]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = resp.read()
        headers = {k.lower(): v for k, v in resp.headers.items()}
    t1 = time.time()
    used = {k: v for k, v in headers.items() if k.startswith("x-mbx-used-weight")}
    print(f"GET {url[:110]} -> {len(body)} B in {1000 * (t1 - t0):.0f} ms; {used}", flush=True)
    doc = json.loads(body)
    if save:
        (OUT / save).write_bytes(body)
    return doc, headers, t0, t1


def step_time() -> None:
    # clock offset of this machine against fapi: server time minus the local midpoint
    rows = []
    for _ in range(3):
        doc, _, t0, t1 = get("https://fapi.binance.com/fapi/v1/time")
        mid = (t0 + t1) / 2 * 1000
        rows.append({"rtt_ms": (t1 - t0) * 1000, "offset_ms": doc["serverTime"] - mid})
        time.sleep(0.5)
    print(json.dumps(rows))
    (OUT / "time.json").write_text(json.dumps(rows))


def step_universe() -> None:
    get("https://fapi.binance.com/fapi/v1/exchangeInfo", "fapi_exchangeInfo.json")
    get("https://dapi.binance.com/dapi/v1/exchangeInfo", "dapi_exchangeInfo.json")
    get("https://fapi.binance.com/fapi/v1/ticker/24hr", "fapi_24hr.json")
    get("https://dapi.binance.com/dapi/v1/ticker/24hr", "dapi_24hr.json")


def step_klines(symbol: str, start_ms: int, limit: int) -> None:
    get(
        f"https://fapi.binance.com/fapi/v1/klines?symbol={symbol}&interval=1m&startTime={start_ms}&limit={limit}",
        f"k_{symbol}_{start_ms}.json",
    )


def step_agg(symbol: str, start_ms: int, end_ms: int) -> None:
    get(
        f"https://fapi.binance.com/fapi/v1/aggTrades?symbol={symbol}&startTime={start_ms}&endTime={end_ms}&limit=1000",
        f"agg_{symbol}_{start_ms}.json",
    )


if __name__ == "__main__":
    step = sys.argv[1]
    if step == "time":
        step_time()
    elif step == "universe":
        step_universe()
    elif step == "klines":
        step_klines(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
    elif step == "agg":
        step_agg(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
