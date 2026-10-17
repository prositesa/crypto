"""Build FX-1 (Phase 10-11 lane P0-5, scratch) from the sibling market-data capture of 2026-10-15.

Source (read only): .cache/p10-design/marketdata-feasibility/
  cap/f_market.jsonl, cap/f_public.jsonl, cap/d_market.jsonl   WebSocket frames, one JSON line each:
                                                                {"rt": local receive ms, "n": bytes, "m": wire text}
  rest/k1000/<SYMBOL>.json                                      1000 one-minute klines per symbol (REST, 22:07-22:22
                                                                local, 19:07-19:22 UTC), 370 symbols
  rest/agg2/<SYMBOL>_<t0>.json                                  REST aggTrades of whole pump minutes
  rest/fapi_exchangeInfo.json, rest/fapi_24hr.json              REST bodies of the same capture

Output (this directory), every gzip written with mtime 0 so the bytes are reproducible:
  fx1_u20_f_market.jsonl.gz   20 s of fstream /market/stream (all-market arrays, forceOrder, 3 aggTrade, btc kline)
  fx1_u20_f_public.jsonl.gz   20 s of fstream /public/stream (!bookTicker of the universe, 3 bookTicker, depth20, depth)
  fx1_u20_d_market.jsonl.gz   20 s of dstream /market/stream (merged !bookTicker, !miniTicker@arr, !forceOrder@arr)
  fx1_k40.json.gz             40 symbols x two 15-bar windows of 1m klines (+ 60 bars of look-back each)
  fx1_pump_agg.json.gz        REST aggTrades of the three pump minutes inside window W2
  fx1_manifest.json           counts, spans, sha256 of every output (compressed and uncompressed)

Every frame and row is copied byte for byte (the JSONL lines are the capture's own lines). Nothing is edited, shifted
or re-serialised except the outer container of fx1_k40 and fx1_pump_agg (json.dumps of the parsed REST rows, whose
values are strings and integers, so nothing is lost).

Run: C:/Python314/python.exe -I build_fx1.py <marketdata-feasibility dir> <output dir>
"""

from __future__ import annotations

import collections
import datetime as dt
import gzip
import hashlib
import io
import json
import sys
from pathlib import Path

# The 20 s universe window, on the capture's receive clock (rt, ms). 18:53:47.000 to 18:54:07.000 UTC. It holds the
# close of the 18:53 btcusdt kline (x true, E 18:54:00.124), six forceOrder frames, COIN-M (st 2) rows in the ticker
# and mark arrays, and two full seconds of mark arrays on either side of the minute.
U20_START_MS = 1792090427000
U20_END_MS = U20_START_MS + 20_000  # exclusive

MIN = 60_000
# Window W1: the 15 bars 18:40..18:54 UTC (the WebSocket capture runs 18:53:01-18:54:30 inside it).
W1_FIRST_OPEN = 1792089600000
# Window W2: the 15 bars 16:45..16:59 UTC, which hold the NXPCUSDT pump minutes 16:45 and 16:59 and AGTUSDT 16:50.
W2_FIRST_OPEN = 1792082700000
WINDOW_BARS = 15
LOOKBACK_BARS = 60

DUP_SAMPLE_END_MS = U20_START_MS + 2_000
DIFF_DEPTH = "btcusdt@depth@100ms"

# (file, capture, tier, selector(rt, stream)). CORE is the proposed fixture; OPTIONAL parts are kept apart so the lead
# can drop them against the 3.5 MB budget (plan L11). dstream /market carries exactly the same merged !bookTicker and
# !miniTicker@arr rows as fstream (checked: 2271 and 3100 rows in the window, all identical), so only its first 2 s
# are CORE (enough to prove it), plus every forceOrder frame (the cross-host dedupe of OP5).
U20_PARTS = (
    ("fx1_u20_f_market.jsonl.gz", "f_market", "CORE", lambda rt, st: True),
    ("fx1_u20_f_public.jsonl.gz", "f_public", "CORE", lambda rt, st: st != DIFF_DEPTH),
    ("fx1_u20_d_market.jsonl.gz", "d_market", "CORE",
     lambda rt, st: st == "!forceOrder@arr" or rt < DUP_SAMPLE_END_MS),
    ("fx1_u20_opt_f_public_diffdepth.jsonl.gz", "f_public", "OPTIONAL", lambda rt, st: st == DIFF_DEPTH),
    ("fx1_u20_opt_d_market_dup.jsonl.gz", "d_market", "OPTIONAL",
     lambda rt, st: st != "!forceOrder@arr" and rt >= DUP_SAMPLE_END_MS),
)

FIXED = (
    # pins and the sibling's pump symbols
    "BTCUSDT", "ETHUSDT", "AGTUSDT", "NXPCUSDT", "GOATUSDT", "SIRENUSDT", "ZEREBROUSDT", "AKEUSDT",
    # one of each other family / quote shape present in the capture
    "XAUUSDT",          # TradFi COMMODITY
    "NVDAUSDT",         # TradFi EQUITY
    "SKHYNIXUSDT",      # TradFi KR_EQUITY
    "ZHIPUUSDT",        # TradFi HK_EQUITY
    "OPENAIUSDT",       # TradFi PREMARKET
    "BTCUSDC",          # USDC quote
    "BTCUSD1",          # USD1 quote
    "BTCUSDT_261225",   # CURRENT_QUARTER
    "BTCUSDT_270326",   # NEXT_QUARTER
    "BTCDOMUSDT",       # PERPETUAL on an INDEX underlying
)
TOTAL_SYMBOLS = 40
PUMP_AGG = ("NXPCUSDT_1792082700000.json", "AGTUSDT_1792083000000.json", "NXPCUSDT_1792083540000.json")


def utc(ms: float) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).isoformat(timespec="milliseconds")


def gz_bytes(raw: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as fh:
        fh.write(raw)
    return buf.getvalue()


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def trim_ws(src: Path, select) -> tuple[bytes, dict]:
    keep: list[str] = []
    control: list[dict] = []
    per_stream: dict[str, dict] = collections.defaultdict(lambda: {"frames": 0, "rows": 0, "st": collections.Counter(),
                                                                  "symbols": set(), "bytes": 0})
    first_frame_rt = None
    with src.open(encoding="utf-8", newline="") as fh:
        for line in fh:
            rec = json.loads(line)
            if "m" not in rec:
                control.append(rec)
                continue
            if first_frame_rt is None:
                first_frame_rt = rec["rt"]
            if not (U20_START_MS <= rec["rt"] < U20_END_MS):
                continue
            msg = json.loads(rec["m"])
            stream = msg.get("stream", "_control")
            if not select(rec["rt"], stream):
                continue
            keep.append(line if line.endswith("\n") else line + "\n")
            data = msg.get("data")
            rows = data if isinstance(data, list) else [data]
            ps = per_stream[stream]
            ps["frames"] += 1
            ps["bytes"] += len(line)
            for r in rows:
                if not isinstance(r, dict):
                    continue
                ps["rows"] += 1
                body = r.get("o") if isinstance(r.get("o"), dict) else r
                st = body.get("st")
                ps["st"][str(st)] += 1
                if "s" in body:
                    ps["symbols"].add(body["s"])
    raw = "".join(keep).encode("utf-8")
    info = {
        "source": src.name,
        "control_lines_before_window": control,
        "capture_first_frame_utc": utc(first_frame_rt) if first_frame_rt else None,
        "frames": len(keep),
        "first_rt_utc": utc(json.loads(keep[0])["rt"]) if keep else None,
        "last_rt_utc": utc(json.loads(keep[-1])["rt"]) if keep else None,
        "streams": {
            k: {"frames": v["frames"], "rows": v["rows"], "symbols": len(v["symbols"]), "st": dict(sorted(v["st"].items())),
                "line_bytes": v["bytes"]}
            for k, v in sorted(per_stream.items())
        },
    }
    return raw, info


def pick_symbols(k1000: Path, info: dict, t24: dict) -> list[str]:
    have = {p.stem for p in k1000.glob("*.json")}
    fixed = [s for s in FIXED if s in have]
    rest = sorted((s for s in have if s not in fixed), key=lambda s: (-float(t24[s]["quoteVolume"]), s))
    need = TOTAL_SYMBOLS - len(fixed)
    step = len(rest) / need
    spread = [rest[int(i * step + step / 2)] for i in range(need)]
    return fixed + spread


def window_rows(rows: list[list], first_open: int) -> tuple[list[list], list[str]]:
    lo = first_open - LOOKBACK_BARS * MIN
    hi = first_open + WINDOW_BARS * MIN
    out = [r for r in rows if lo <= r[0] < hi]
    problems = []
    if len(out) != LOOKBACK_BARS + WINDOW_BARS:
        problems.append(f"expected {LOOKBACK_BARS + WINDOW_BARS} rows, got {len(out)}")
    for a, b in zip(out, out[1:]):
        if b[0] - a[0] != MIN:
            problems.append(f"gap between {a[0]} and {b[0]}")
    return out, problems


def main() -> int:
    src = Path(sys.argv[1])
    out = Path(sys.argv[2])
    manifest: dict = {
        "fixture": "FX-1",
        "label": "CAPTURED",
        "built_by": "build_fx1.py (lane P0-5)",
        "source_dir": ".cache/p10-design/marketdata-feasibility/",
        "capture": "2026-10-15, user's PC (laptop), public Binance USD-M/COIN-M endpoints, no key, nothing signed",
        "files": {},
    }

    # 1. the 20 s full-universe window
    u20 = {"window_rt_ms": [U20_START_MS, U20_END_MS], "window_utc": [utc(U20_START_MS), utc(U20_END_MS)],
           "end": "exclusive", "connections": {}}
    for name, conn, tier, select in U20_PARTS:
        raw, info = trim_ws(src / "cap" / f"{conn}.jsonl", select)
        gz = gz_bytes(raw)
        (out / name).write_bytes(gz)
        info.update({"file": name, "tier": tier, "raw_bytes": len(raw), "gz_bytes": len(gz), "sha256_raw": sha(raw),
                     "sha256_gz": sha(gz)})
        u20["connections"][name] = info
    manifest["u20"] = u20

    # 2. 40 symbols x two windows of 1m klines
    xinfo = json.loads((src / "rest" / "fapi_exchangeInfo.json").read_text(encoding="utf-8"))
    meta = {s["symbol"]: s for s in xinfo["symbols"]}
    t24 = {r["symbol"]: r for r in json.loads((src / "rest" / "fapi_24hr.json").read_text(encoding="utf-8"))}
    k1000 = src / "rest" / "k1000"
    symbols = pick_symbols(k1000, xinfo, t24)
    k40: dict = {
        "label": "CAPTURED",
        "source": "rest/k1000/<SYMBOL>.json (GET /fapi/v1/klines 1m limit 1000, fetched 2026-10-15 19:07-19:22 UTC)",
        "row_format": "Binance kline row, unedited: [open_ms, o, h, l, c, v, close_ms, q, n, V(taker buy base), "
                      "Q(taker buy quote), ignore]",
        "lookback_bars": LOOKBACK_BARS,
        "window_bars": WINDOW_BARS,
        "windows": {},
        "symbols": {},
    }
    problems_all: dict[str, list[str]] = {}
    for wname, first in (("W1", W1_FIRST_OPEN), ("W2", W2_FIRST_OPEN)):
        k40["windows"][wname] = {
            "lookback_first_open_ms": first - LOOKBACK_BARS * MIN,
            "window_first_open_ms": first,
            "window_last_open_ms": first + (WINDOW_BARS - 1) * MIN,
            "window_utc": [utc(first), utc(first + WINDOW_BARS * MIN)],
            "rows": {},
        }
    for s in symbols:
        rows = json.loads((k1000 / f"{s}.json").read_text(encoding="utf-8"))
        m = meta[s]
        k40["symbols"][s] = {
            "contractType": m["contractType"], "underlyingType": m.get("underlyingType"),
            "underlyingSubType": m.get("underlyingSubType"), "quoteAsset": m["quoteAsset"],
            "marginAsset": m["marginAsset"], "status": m["status"], "onboardDate": m["onboardDate"],
            "quoteVolume24h": t24[s]["quoteVolume"],
            "pick": "fixed" if s in FIXED else "volume-rank stride",
        }
        for wname, first in (("W1", W1_FIRST_OPEN), ("W2", W2_FIRST_OPEN)):
            sel, probs = window_rows(rows, first)
            k40["windows"][wname]["rows"][s] = sel
            if probs:
                problems_all[f"{wname}/{s}"] = probs
    k40["problems"] = problems_all
    raw = json.dumps(k40, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    gz = gz_bytes(raw)
    (out / "fx1_k40.json.gz").write_bytes(gz)
    manifest["k40"] = {"file": "fx1_k40.json.gz", "symbols": symbols, "raw_bytes": len(raw), "gz_bytes": len(gz),
                       "sha256_raw": sha(raw), "sha256_gz": sha(gz), "problems": problems_all,
                       "windows": {k: {kk: vv for kk, vv in v.items() if kk != "rows"} for k, v in k40["windows"].items()}}

    # 3. aggTrades of the three pump minutes inside W2
    agg: dict = {"label": "CAPTURED",
                 "source": "rest/agg2/<SYMBOL>_<t0>.json (GET /fapi/v1/aggTrades startTime t0-20 s, endTime t0+60 s, "
                           "paged by fromId, at most 4 pages, so a busy minute is cut at 4000 trades)",
                 "row_format": "Binance aggTrade REST row, unedited: a, p, q, nq, f, l, T, m",
                 "windows": {}}
    for name in PUMP_AGG:
        rows = json.loads((src / "rest" / "agg2" / name).read_text(encoding="utf-8"))
        key = name[:-5]
        agg["windows"][key] = {"t0_ms": int(key.split("_")[1]), "t0_utc": utc(int(key.split("_")[1])),
                               "trades": len(rows), "first_T_utc": utc(rows[0]["T"]), "last_T_utc": utc(rows[-1]["T"]),
                               "cut_at_4000": len(rows) == 4000, "rows": rows}
    raw = json.dumps(agg, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    gz = gz_bytes(raw)
    (out / "fx1_pump_agg.json.gz").write_bytes(gz)
    manifest["pump_agg"] = {"file": "fx1_pump_agg.json.gz", "raw_bytes": len(raw), "gz_bytes": len(gz),
                            "sha256_raw": sha(raw), "sha256_gz": sha(gz),
                            "windows": {k: {kk: vv for kk, vv in v.items() if kk != "rows"}
                                        for k, v in agg["windows"].items()}}

    manifest["k40"]["tier"] = "CORE"
    manifest["pump_agg"]["tier"] = "OPTIONAL"
    core = sum(c["gz_bytes"] for c in u20["connections"].values() if c["tier"] == "CORE") + manifest["k40"]["gz_bytes"]
    optional = sum(c["gz_bytes"] for c in u20["connections"].values() if c["tier"] == "OPTIONAL") + \
        manifest["pump_agg"]["gz_bytes"]
    total = core + optional
    manifest["core_gz_bytes"] = core
    manifest["optional_gz_bytes"] = optional
    manifest["total_gz_bytes"] = total
    (out / "fx1_manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=False), encoding="utf-8")
    print(json.dumps({k: (v["gz_bytes"] if isinstance(v, dict) and "gz_bytes" in v else None)
                      for k, v in manifest.items() if k in ("k40", "pump_agg")}))
    for c, v in u20["connections"].items():
        print(c, v["frames"], "frames", v["raw_bytes"], "raw", v["gz_bytes"], "gz")
    print("core gz", core, "optional gz", optional, "total gz", total, "problems", problems_all)
    return 0


if __name__ == "__main__":
    sys.exit(main())
