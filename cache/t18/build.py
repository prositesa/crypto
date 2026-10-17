"""Scratch (T18): build tests/integration/marketdata/data from the design captures.

Run: python -I -X utf8 .cache/t18/build.py
The captures are under .cache/design (git-ignored scratch); the tests read only the copies this writes.
"""

import gzip
import json
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DESIGN, ROOT, read_log, read_w  # noqa: E402

OUT = ROOT / "tests" / "integration" / "marketdata" / "data"
MS = 1_000_000
WINDOW_MS = 78_000
USDM_WINDOW_MS = 20_000
MAX_DEVIATION_BPS = Decimal(25)

FIXED_USDM = [
    "BTCUSDT", "ETHUSDT", "BTCUSDC", "XAUUSDT", "NVDAUSDT", "NAVERUSDT", "TSLAUSDT",
    "BTCUSDT_261225", "ETHUSDT_261225", "BTCUSDT_270326", "ETHUSDT_270326", "LGELECTRONICSUSDT",
]
CHINESE = ["币安人生USDT", "牛来USDT", "龙虾USDT"]
GHOSTS = [
    "AERGOUSDT", "BDXNUSDT", "BNBBTC", "BTCSTUSDT", "EOSUSDT", "FRONTUSDT", "MATICUSDT", "SXPUSDT",
]
C2_SYMBOLS = {"NVDAUSDT", "NAVERUSDT"}
C2_HEAVY = {"BTCUSDT"}
COINM_FIXED = ["BTCUSD_PERP", "ETHUSD_PERP"]
CRYPTO_PICKS = 14
TRADIFI_PICKS = 8


def load_json(path: Path) -> Any:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_gz(path: Path, document: Any) -> int:
    text = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
    with gzip.open(path, "wt", encoding="utf-8", newline="\n", compresslevel=9) as handle:
        handle.write(text)
    print(path.name, path.stat().st_size, "bytes gz,", len(text), "raw")
    return len(text)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    classification = load_json(ROOT / "tests/unit/domain/data/exchange_rows_fapi.json")["rows"]
    cls = {row["symbol"]: row for row in classification}
    trading_tradifi = sorted(
        s for s, r in cls.items() if r["contractType"] == "TRADIFI_PERPETUAL" and r["status"] == "TRADING"
    )

    # ---- w3: the all-symbol bookTicker window ------------------------------------------------
    w3: list[tuple[int, dict[str, Any]]] = []
    for stamp, text in read_w("w3_allbook.jsonl.gz"):
        document = json.loads(text)
        if document.get("stream") == "!bookTicker":
            w3.append((stamp, document["data"]))
    origin_ns = w3[0][0]
    spoke: dict[str, list[int]] = defaultdict(list)
    for stamp, data in w3:
        spoke[data["s"]].append(stamp)
    quiet_tradifi = [s for s in trading_tradifi if s not in spoke]
    print("w3 rows", len(w3), "symbols", len(spoke), "quiet tradifi", len(quiet_tradifi))

    def rel_ms(stamp_ns: int, shift_ms: int) -> int:
        return (stamp_ns + shift_ms * MS - origin_ns) // MS

    def shift_for(first_ns: int) -> int:
        return -(((first_ns - origin_ns) // (1000 * MS)) * 1000)

    # ---- w4: marks and sessions, on the common axis --------------------------------------------
    w4_frames = []
    for stamp, text in read_w("w4_allmarket.jsonl.gz"):
        document = json.loads(text)
        stream = document.get("stream")
        if stream in ("!markPrice@arr@1s", "tradingSession"):
            w4_frames.append((stamp, stream, document["data"]))
    d4 = shift_for(next(st for st, sm, _ in w4_frames if sm == "!markPrice@arr@1s"))
    mark_at: dict[str, list[tuple[int, Decimal]]] = defaultdict(list)
    for stamp, stream, data in w4_frames:
        t = rel_ms(stamp, d4)
        if stream == "!markPrice@arr@1s" and 0 <= t <= WINDOW_MS:
            for row in data:
                mark_at[row["s"]].append((t, Decimal(row["p"])))

    def mark_near(symbol: str, t_ms: int) -> Decimal | None:
        series = mark_at.get(symbol)
        if not series:
            return None
        best = series[0][1]
        for when, value in series:
            if when > t_ms:
                break
            best = value
        return best

    # ---- pre-window REST rows ------------------------------------------------------------------
    fapi_rows = {r["symbol"]: r for r in load_json(DESIGN / "usdm-rest" / "out" / "31_bookTicker_all.json")}
    dapi_rows = {r["symbol"]: r for r in load_json(DESIGN / "coinm" / "out" / "08_bookTicker_all.json")}
    by_symbol_rows: dict[str, list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    for stamp, data in w3:
        by_symbol_rows[data["s"]].append((rel_ms(stamp, 0), data))

    def deviation_bps(symbol: str) -> Decimal:
        """The largest |mid - mark| / mark (bps) while a top is current: from each stream row (or the
        pre-window REST row) to the next row, against every mark of that span."""
        rows = [(t, (Decimal(d["b"]) + Decimal(d["a"])) / 2) for t, d in by_symbol_rows.get(symbol, [])]
        row = fapi_rows.get(symbol) or dapi_rows.get(symbol)
        if row is not None:  # the REST row of the last read before the window is the top until the first row
            rows.insert(0, (-1, (Decimal(row["bidPrice"]) + Decimal(row["askPrice"])) / 2))
        if not rows:
            return Decimal(0)
        series = mark_at.get(symbol, [])
        worst = Decimal(0)
        for index, (start, mid) in enumerate(rows):
            end = rows[index + 1][0] if index + 1 < len(rows) else WINDOW_MS + 1
            for when, mark in series:
                if start <= when < end and mark:
                    worst = max(worst, abs(mid - mark) / mark * 10000)
        return worst

    # ---- the universe --------------------------------------------------------------------------
    quiet_ok = [s for s in quiet_tradifi if deviation_bps(s) <= MAX_DEVIATION_BPS]
    print("quiet tradifi", len(quiet_tradifi), "kept", len(quiet_ok), "dropped",
          [(s, float(deviation_bps(s))) for s in quiet_tradifi if s not in quiet_ok])
    perps = sorted(
        (s for s, r in cls.items() if r["contractType"] == "PERPETUAL" and r["status"] == "TRADING"
         and s in spoke and s.isascii() and s not in FIXED_USDM and deviation_bps(s) <= MAX_DEVIATION_BPS),
        key=lambda s: (-len(spoke[s]), s),
    )
    crypto = perps[:: max(1, len(perps) // CRYPTO_PICKS)][:CRYPTO_PICKS]
    tradifi_spoke = sorted(
        (s for s in trading_tradifi if s in spoke and s not in FIXED_USDM and deviation_bps(s) <= MAX_DEVIATION_BPS),
        key=lambda s: (spoke[s][-1], s),
    )
    tradifi_pick = tradifi_spoke[:: max(1, len(tradifi_spoke) // TRADIFI_PICKS)][:TRADIFI_PICKS]
    settling = sorted(s for s, r in cls.items() if r["status"] == "SETTLING" and r["contractType"] == "PERPETUAL")[:3]
    pending = [s for s, r in cls.items() if r["status"] == "PENDING_TRADING"]
    for symbol in FIXED_USDM + CHINESE:
        deviation = deviation_bps(symbol)
        if deviation > 15:
            print("fixed symbol with a deviation", symbol.encode("unicode_escape").decode(), float(deviation))
    universe_usdm = list(dict.fromkeys(
        FIXED_USDM + CHINESE + crypto + tradifi_pick + quiet_ok + settling + pending
    ))
    dapi_full = load_json(ROOT / "tests/unit/binance_market/rest_data/exchange_info_dapi.json")
    coinm_all = [row["symbol"] for row in dapi_full["symbols"]]
    coinm = [s for s in coinm_all if s in COINM_FIXED or deviation_bps(s) <= MAX_DEVIATION_BPS]
    print("universe usdm", len(universe_usdm), "coinm", len(coinm), "of", len(coinm_all),
          "dropped", [(s, float(deviation_bps(s))) for s in coinm_all if s not in coinm])

    # ---- exchangeInfo subsets (real bodies, fewer rows) ----------------------------------------
    full = load_json(DESIGN / "usdm-rest" / "out" / "02_exchangeInfo.json")
    by_symbol = {row["symbol"]: row for row in full["symbols"]}
    body = {key: value for key, value in full.items() if key != "symbols"}
    body["symbols"] = [by_symbol[s] for s in universe_usdm]
    write_gz(OUT / "exchange_info_fapi.json.gz", body)
    dapi_body = {key: value for key, value in dapi_full.items() if key != "symbols"}
    dapi_body["symbols"] = [row for row in dapi_full["symbols"] if row["symbol"] in coinm]
    write_gz(OUT / "exchange_info_dapi.json.gz", dapi_body)

    keep_usdm = set(universe_usdm)
    keep_coinm = set(coinm)
    frames: list[list[Any]] = []

    # ---- universe top rows (w3) ------------------------------------------------------------------
    for stamp, data in w3:
        symbol = data["s"]
        if symbol in keep_usdm or symbol in keep_coinm:
            t = rel_ms(stamp, 0)
            if t <= WINDOW_MS:
                frames.append([t, "fstream/public", "!bookTicker", data, "universe"])

    # ---- marks and sessions (w4) -----------------------------------------------------------------
    keep_marks = keep_usdm | keep_coinm | set(GHOSTS)
    mark_frames: dict[str, list[list[int]]] = {"a": [], "b": []}
    mark_series: dict[str, dict[str, Any]] = {}
    order: dict[str, list[str]] = {"a": [], "b": []}
    for stamp, stream, data in w4_frames:
        t = rel_ms(stamp, d4)
        if t < 0 or t > WINDOW_MS:
            continue
        if stream == "tradingSession":
            data = dict(data)
            data["E"] += d4
            frames.append([t, "fstream/market", "tradingSession", data, "universe"])
            continue
        group = "b" if len(data) < 400 else "a"
        index = len(mark_frames[group])
        mark_frames[group].append([t, data[0]["E"] + d4])
        for row in data:
            symbol = row["s"]
            if symbol not in keep_marks:
                continue
            series = mark_series.get(symbol)
            if series is None:
                series = mark_series[symbol] = {
                    "g": group, "e": row["e"], "T": row["T"], "st": row["st"],
                    "n": [], "p": [], "P": [], "i": [], "r": [],
                }
                order[group].append(symbol)
            if not (row["ap"] == row["p"] and row["e"] == series["e"]
                    and row["T"] == series["T"] and row["st"] == series["st"]):
                raise SystemExit(f"mark row of {symbol} is not constant in a field that is stored once")
            assert row["E"] + d4 == mark_frames[group][index][1]
            series["n"].append(index)
            series["p"].append(row["p"])
            series["P"].append(row["P"])
            series["i"].append(row["i"])
            series["r"].append(row["r"])
    marks = {"frames": mark_frames, "order": order, "series": mark_series}
    print("mark rows", sum(len(v["n"]) for v in mark_series.values()), "d4", d4)

    # ---- c2: per-symbol streams of fstream public ------------------------------------------------
    c2_ctl, c2_frames = read_log("c2.log")
    first_c2 = next(st for st, tx in c2_frames if "bookTicker" in tx or "depth" in tx)
    d2 = shift_for(first_c2)
    snapshots: list[dict[str, Any]] = []
    for stamp, text in c2_frames:
        try:
            document = json.loads(text)
        except ValueError:
            continue
        stream = document.get("stream")
        if stream is None:
            continue
        symbol = stream.split("@", 1)[0].upper()
        data = dict(document["data"])
        if data.get("e") not in ("bookTicker", "depthUpdate"):
            continue
        group = "universe" if symbol in C2_SYMBOLS else "usdm" if symbol in C2_HEAVY else None
        if group is None:
            continue
        t = rel_ms(stamp, d2)
        limit = WINDOW_MS if group == "universe" else USDM_WINDOW_MS
        if t < 0 or t > limit:
            continue
        data["E"] += d2
        data["T"] += d2
        frames.append([t, "fstream/public", stream, data, group])
    for stamp, entry in c2_ctl:
        if entry.get("k") == "snap_done":
            label = entry["label"]
            group = "universe" if label in C2_SYMBOLS else "usdm" if label in C2_HEAVY else None
            if group is None:
                continue
            snap = load_json(DESIGN / "live-shapes" / "captures" / f"c2-snap-{label}.json")
            snap["E"] += d2
            snap["T"] += d2
            snapshots.append({
                "symbol": label, "venue": "USD_M", "limit": 1000,
                "response_ms": rel_ms(entry["t_recv_ns"], d2), "group": group, "body": snap,
            })
    print("d2", d2, "snapshots", [(s["symbol"], s["response_ms"]) for s in snapshots])

    # ---- c3: BTCUSD_PERP on dstream --------------------------------------------------------------
    c3_ctl, c3_frames = read_log("c3.log")
    d3 = shift_for(c3_frames[0][0])
    for stamp, text in c3_frames:
        try:
            document = json.loads(text)
        except ValueError:
            continue
        stream = document.get("stream")
        if stream is None:
            continue
        data = dict(document["data"])
        kind = data.get("e")
        if kind in ("bookTicker", "depthUpdate"):
            link = "dstream/public"
            data["E"] += d3
            data["T"] += d3
        elif kind == "markPriceUpdate":
            link = "dstream/market"
            data["E"] += d3
        else:
            continue
        t = rel_ms(stamp, d3)
        if 0 <= t <= WINDOW_MS:
            frames.append([t, link, stream, data, "universe"])
    for stamp, entry in c3_ctl:
        if entry.get("k") == "snap_done":
            snap = load_json(DESIGN / "live-shapes" / "captures" / "c3-snap-BTCUSD_PERP.json")
            snap["E"] += d3
            snap["T"] += d3
            snapshots.append({
                "symbol": "BTCUSD_PERP", "venue": "COIN_M", "limit": 1000,
                "response_ms": rel_ms(entry["t_recv_ns"], d3), "group": "universe", "body": snap,
            })
    print("d3", d3)

    # ---- c1: the 1m kline stream of BTCUSDT, moved back by five minutes ----------------------------
    c1_ctl, c1_frames = read_log("c1.log")
    kline_shift_ms = -5 * 60_000
    klines = []
    first_c1 = c1_frames[0][0]
    for stamp, text in c1_frames:
        try:
            document = json.loads(text)
        except ValueError:
            continue
        if document.get("stream") != "btcusdt@kline_1m":
            continue
        data = document["data"]
        data["E"] += kline_shift_ms
        data["k"]["t"] += kline_shift_ms
        data["k"]["T"] += kline_shift_ms
        klines.append([(stamp - first_c1) // MS, data])
    kline_origin_ms = first_c1 // MS + kline_shift_ms
    write_gz(
        OUT / "klines_btcusdt.json.gz",
        {"origin_utc_ms": kline_origin_ms, "shift_ms": kline_shift_ms, "frames": klines},
    )
    print("kline frames", len(klines), "closed", sum(1 for _, d in klines if d["k"]["x"]))

    frames.sort(key=lambda f: (f[0], f[2]))
    pre_rest = {
        "fapi": [fapi_rows[s] for s in universe_usdm if s in fapi_rows],
        "dapi": [dapi_rows[s] for s in coinm if s in dapi_rows],
    }
    meta = {
        "origin_utc_ms": origin_ns // MS,
        "window_ms": WINDOW_MS,
        "usdm_window_ms": USDM_WINDOW_MS,
        "shifts_ms": {"w3": 0, "w4": d4, "c2": d2, "c3": d3},
        "ghosts": GHOSTS,
    }
    write_gz(
        OUT / "weekend.json.gz",
        {"meta": meta, "frames": frames, "marks": marks, "snapshots": snapshots, "pre_rest": pre_rest},
    )
    print(Counter((f[1], f[4]) for f in frames))
    (Path(__file__).resolve().parent / "universe.json").write_text(
        json.dumps(
            {"usdm": universe_usdm, "coinm": coinm, "quiet_tradifi": quiet_ok, "crypto": crypto,
             "tradifi_pick": tradifi_pick, "settling": settling, "pending": pending},
            ensure_ascii=True, indent=1,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
