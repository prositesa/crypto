"""FX-4 checker and trimmer (lane P0-5, scratch). Reads the bodies fetched by fetch_fx4.py; never touches the network.

Checks every body: a JSON array of 12-field rows, open times contiguous at 60,000 ms, the expected first open time
and row count, parts a and b of 2020-03-12 joined without a gap or overlap, and the mark-price klines aligned bar for
bar with the trade klines (same open times). Records per symbol and day: the first and last open time, the lowest
low and its time, the high-to-low drawdown before the low, the largest one-minute range, and the largest gap between
the trade low and the mark low of the same minute (where a wick on LAST did not happen on MARK).

Writes, beside data/:
  manifest.json                 every request (url, status, used weight, sha256), checks, statistics, NOT_LISTED rows
  fx4_<day>.json.gz             the trimmed candidate fixture: per symbol {klines, markPriceKlines} with the rows
                                unedited except that each row keeps only [open_ms, o, h, l, c, v, q, n, V, Q] for trade
                                klines and [open_ms, o, h, l, c] for mark klines (the other fields are a derived close
                                time or a constant "0"); gzip with mtime 0

Run: C:/Python314/python.exe -I build_fx4.py <fx4 dir>
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import io
import json
import sys
from decimal import Decimal
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))  # tools/ holds only this lane's own code (fx4_codec.py)
from fx4_codec import decode_series, encode_series  # noqa: E402

MIN = 60_000


def utc(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%d %H:%M")


def gz_bytes(raw: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as fh:
        fh.write(raw)
    return buf.getvalue()


def day_ms(day: str) -> int:
    return int(dt.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp() * 1000)


def load_rows(data: Path, day: str, sym: str, kind: str) -> tuple[list[list], list[str]]:
    probs: list[str] = []
    rows: list[list] = []
    for part in ("a", "b"):
        p = data / day / f"{sym}_{kind}_1m_{part}.json"
        if not p.exists():
            if part == "a":
                probs.append(f"missing {p.name}")
            continue
        body = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(body, list):
            probs.append(f"{p.name}: not a list")
            continue
        for r in body:
            if not (isinstance(r, list) and len(r) == 12):
                probs.append(f"{p.name}: a row is not 12 fields")
                break
        rows.extend(body)
    for a, b in zip(rows, rows[1:]):
        if b[0] - a[0] != MIN:
            probs.append(f"{kind}: step {b[0] - a[0]} at {utc(a[0])}")
            break
    if rows and rows[0][0] != day_ms(day):
        probs.append(f"{kind}: first open {utc(rows[0][0])}, expected {day}")
    return rows, probs


def stats(k: list[list], m: list[list]) -> dict:
    lows = [(Decimal(r[3]), r[0]) for r in k]
    low, low_t = min(lows)
    pre = [r for r in k if r[0] <= low_t]
    peak = max(Decimal(r[2]) for r in pre)
    rng = max(((Decimal(r[2]) - Decimal(r[3])) / Decimal(r[1]), r[0]) for r in k)
    mlow, mlow_t = min((Decimal(r[3]), r[0]) for r in m) if m else (None, None)
    by_t = {r[0]: r for r in m}
    wick = max((((Decimal(by_t[r[0]][3]) - Decimal(r[3])) / Decimal(by_t[r[0]][3]), r[0])
                for r in k if r[0] in by_t), default=(None, None))
    return {
        "first_open_utc": utc(k[0][0]), "last_open_utc": utc(k[-1][0]), "bars": len(k),
        "low": str(low), "low_utc": utc(low_t),
        "drawdown_peak_to_low_pct": str(((low / peak - 1) * 100).quantize(Decimal("0.01"))),
        "max_1m_range_pct": str((rng[0] * 100).quantize(Decimal("0.01"))), "max_1m_range_utc": utc(rng[1]),
        "mark_low": str(mlow) if mlow is not None else None, "mark_low_utc": utc(mlow_t) if mlow_t else None,
        "max_last_below_mark_low_pct": str((wick[0] * 100).quantize(Decimal("0.01"))) if wick[0] is not None else None,
        "max_last_below_mark_low_utc": utc(wick[1]) if wick[1] else None,
    }


LEAN_PRE_MIN = 60       # bars kept before BTC first falls 3% below its running high
LEAN_POST_MIN = 240     # bars kept after BTC's low (clipped to the fetched range)
LEAN_DD = Decimal("0.03")
LEAN_KF = ["o", "h", "l", "c", "q"]
LEAN_MF = ["o", "h", "l", "c"]


def build_lean(day: str, trimmed: dict) -> tuple[dict, dict]:
    """The crash window only, by a fixed rule on BTCUSDT trade klines of the fetched range:
    start = (first bar whose low is 3% or more below the running high since 00:00) - 60 bars;
    end   = BTC's lowest low + 240 bars (exclusive), clipped to the data.
    Trade klines keep o, h, l, c, q; mark klines keep o, h, l, c. BTCUSDT also keeps the 1440 trade bars before the
    window start (o, h, l, c, q) for the sigma_1m warm-up of BtcState. Values are the fetched strings, unedited."""
    btc = trimmed["symbols"]["BTCUSDT"]["klines"]
    hi = Decimal(btc[0][2])
    first_dd = None
    for r in btc:
        hi = max(hi, Decimal(r[2]))
        if Decimal(r[3]) <= hi * (1 - LEAN_DD):
            first_dd = r[0]
            break
    low_t = min(btc, key=lambda r: (Decimal(r[3]), r[0]))[0]
    start = max(btc[0][0], first_dd - LEAN_PRE_MIN * MIN)
    end = min(btc[-1][0] + MIN, low_t + LEAN_POST_MIN * MIN)
    out = {"label": "CAPTURED", "day": day, "interval": "1m", "codec": "fx4_codec v1 (lossless on kept fields)",
           "window_open_ms": [start, end], "rule": build_lean.__doc__.strip(), "symbols": {}}

    def pick(rows: list[list], idx: list[int], lo: int, hi_: int) -> list[list]:
        return [[r[0]] + [r[i] for i in idx] for r in rows if lo <= r[0] < hi_]

    kidx = [1, 2, 3, 4, 6]  # o h l c q in the trimmed row layout [open, o, h, l, c, v, q, n, V, Q]
    midx = [1, 2, 3, 4]
    for s, v in trimmed["symbols"].items():
        out["symbols"][s] = {"klines": encode_series(pick(v["klines"], kidx, start, end), LEAN_KF),
                             "markPriceKlines": encode_series(pick(v["markPriceKlines"], midx, start, end), LEAN_MF)}
        if s == "BTCUSDT":
            allk = v.get("klines_warmup", []) + v["klines"]
            out["symbols"][s]["klines_warmup"] = encode_series(pick(allk, kidx, start - 1440 * MIN, start), LEAN_KF)
    info = {"window_utc": [utc(start), utc(end)], "bars": (end - start) // MIN, "btc_first_3pct_utc": utc(first_dd),
            "btc_low_utc": utc(low_t)}
    return out, info


def main() -> int:
    root = Path(sys.argv[1])
    data = root / "data"
    log = [json.loads(line) for line in (data / "fetch_log.jsonl").read_text(encoding="utf-8").splitlines() if line]
    skipped = json.loads((data / "skipped.json").read_text(encoding="utf-8"))
    days = sorted({p.name for p in data.iterdir() if p.is_dir()})
    manifest: dict = {
        "fixture": "FX-4",
        "label": "CAPTURED",
        "source": "GET https://fapi.binance.com/fapi/v1/klines and /fapi/v1/markPriceKlines, interval 1m, no key",
        "fetched_by": "tools/fetch_fx4.py",
        "requests": len(log),
        "weight_documented": sum(r["weight_doc"] for r in log),
        "max_ip_used_weight_1m_seen": max(int(r.get("used_weight_1m") or 0) for r in log),
        "statuses": sorted({r["status"] for r in log}),
        "first_sent_utc": dt.datetime.fromtimestamp(log[0]["sent_utc_ms"] / 1000, dt.timezone.utc).isoformat(),
        "last_sent_utc": dt.datetime.fromtimestamp(log[-1]["sent_utc_ms"] / 1000, dt.timezone.utc).isoformat(),
        "max_requests_in_any_60s": max(sum(1 for r in log if 0 <= r["sent_utc_ms"] - a["sent_utc_ms"] < 60_000)
                                       for a in log),
        "not_listed": skipped,
        "request_log": log,
        "days": {},
    }
    kf = ["o", "h", "l", "c", "v", "q", "n", "V", "Q"]
    mf = ["o", "h", "l", "c"]
    for day in days:
        syms = sorted({p.name.split("_")[0] for p in (data / day).glob("*.json")})
        dd: dict = {"symbols": {}, "problems": {}}
        trimmed: dict = {"label": "CAPTURED", "day": day, "interval": "1m",
                         "klines_fields": ["open_ms"] + kf, "mark_fields": ["open_ms"] + mf, "symbols": {}}
        cols: dict = {"label": "CAPTURED", "day": day, "interval": "1m", "codec": "fx4_codec v1 (lossless)",
                      "symbols": {}}
        for s in syms:
            k, pk = load_rows(data, day, s, "klines")
            m, pm = load_rows(data, day, s, "markPriceKlines")
            probs = pk + pm
            if [r[0] for r in k] != [r[0] for r in m]:
                probs.append("mark and trade klines have different open times")
            kt = [[r[0], r[1], r[2], r[3], r[4], r[5], r[7], r[8], r[9], r[10]] for r in k]
            mt = [[r[0], r[1], r[2], r[3], r[4]] for r in m]
            trimmed["symbols"][s] = {"klines": kt, "markPriceKlines": mt}
            cols["symbols"][s] = {"klines": encode_series(kt, kf), "markPriceKlines": encode_series(mt, mf)}
            wp = data / day / f"{s}_klines_1m_warmup.json"
            if wp.exists():
                w = json.loads(wp.read_text(encoding="utf-8"))
                wt = [[r[0], r[1], r[2], r[3], r[4], r[5], r[7], r[8], r[9], r[10]] for r in w]
                if not w or w[-1][0] + MIN != day_ms(day) or len(w) != 1440:
                    probs.append("warm-up does not end exactly at the day start with 1440 bars")
                trimmed["symbols"][s]["klines_warmup"] = wt
                cols["symbols"][s]["klines_warmup"] = encode_series(wt, kf)
                dd.setdefault("warmup", {})[s] = {"bars": len(w), "first_open_utc": utc(w[0][0]),
                                                  "last_open_utc": utc(w[-1][0])}
            for key, enc in cols["symbols"][s].items():
                if decode_series(enc) != trimmed["symbols"][s][key]:
                    probs.append(f"codec round trip failed for {key}")
            if probs:
                dd["problems"][s] = probs
            dd["symbols"][s] = stats(k, m)
        raw = json.dumps(trimmed, separators=(",", ":")).encode("ascii")
        gz = gz_bytes(raw)
        craw = json.dumps(cols, separators=(",", ":")).encode("ascii")
        cgz = gz_bytes(craw)
        name = f"fx4_{day}.rows.json.gz"
        cname = f"fx4_{day}.cols.json.gz"
        (root / name).write_bytes(gz)
        (root / cname).write_bytes(cgz)
        dd.update({"rows_file": name, "rows_raw_bytes": len(raw), "rows_gz_bytes": len(gz),
                   "rows_sha256_raw": hashlib.sha256(raw).hexdigest(), "rows_sha256_gz": hashlib.sha256(gz).hexdigest(),
                   "cols_file": cname, "cols_raw_bytes": len(craw), "cols_gz_bytes": len(cgz),
                   "cols_sha256_raw": hashlib.sha256(craw).hexdigest(),
                   "cols_sha256_gz": hashlib.sha256(cgz).hexdigest()})
        lean, lean_info = build_lean(day, trimmed)
        lraw = json.dumps(lean, separators=(",", ":")).encode("ascii")
        lgz = gz_bytes(lraw)
        lname = f"fx4_{day}.lean.json.gz"
        (root / lname).write_bytes(lgz)
        dd.update({"lean_file": lname, "lean_raw_bytes": len(lraw), "lean_gz_bytes": len(lgz),
                   "lean_sha256_raw": hashlib.sha256(lraw).hexdigest(),
                   "lean_sha256_gz": hashlib.sha256(lgz).hexdigest(), "lean": lean_info})
        manifest["days"][day] = dd
        print(day, name, "rows gz", len(gz), "cols gz", len(cgz), "lean gz", len(lgz), lean_info["window_utc"],
              "problems", dd["problems"])
        for s, st in dd["symbols"].items():
            print(f"  {s:9s} low {st['low']:>12s} at {st['low_utc']} dd {st['drawdown_peak_to_low_pct']:>7s}% "
                  f"max1m {st['max_1m_range_pct']:>6s}% mark low {st['mark_low']} at {st['mark_low_utc']} "
                  f"last-below-mark {st['max_last_below_mark_low_pct']}%")
    manifest["total_rows_gz_bytes"] = sum(d["rows_gz_bytes"] for d in manifest["days"].values())
    manifest["total_cols_gz_bytes"] = sum(d["cols_gz_bytes"] for d in manifest["days"].values())
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print("total rows gz", manifest["total_rows_gz_bytes"], "cols gz", manifest["total_cols_gz_bytes"],
          "requests", manifest["requests"], "weight",
          manifest["weight_documented"], "max/60s", manifest["max_requests_in_any_60s"],
          "max ip weight", manifest["max_ip_used_weight_1m_seen"], "statuses", manifest["statuses"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
