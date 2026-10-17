"""CPU cost per frame on THIS laptop (i9-12900H, CPython 3.14, one core): stdlib json, the Phase 3
strict decoder, and a float prototype of the incremental scanner features. Router figures are
estimated from these by a factor that must be measured on the CCR2116 (see the report)."""

import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from trader.adapters.binance.parse_stream import BinanceStreamDecoder  # noqa: E402

HERE = Path(__file__).parent
frames: dict[str, list[str]] = defaultdict(list)
for name in ("f_market", "f_public"):
    for line in (HERE / "cap" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
        x = json.loads(line)
        if "m" in x:
            d = json.loads(x["m"])
            if "stream" in d:
                frames[d["stream"]].append(x["m"])


def per_frame_us(fn, items, repeat=3) -> float:
    best = math.inf
    for _ in range(repeat):
        t0 = time.perf_counter()
        for it in items:
            fn(it)
        best = min(best, time.perf_counter() - t0)
    return best / len(items) * 1e6


results = {}
dec = BinanceStreamDecoder()
for stream, items in sorted(frames.items()):
    items = items[:2000]
    row = {"json_us": round(per_frame_us(json.loads, items), 1)}
    if any(k in stream for k in ("markPrice", "bookTicker", "kline", "@depth@")):
        row["phase3_decoder_us"] = round(per_frame_us(dec.decode, items), 1)
    results[stream] = row


# ---- float prototype of the incremental features over the ticker array --------------------------
class Feat:
    __slots__ = ("px", "head", "last_L", "tc_ewma", "tc_var", "q_last", "ret1", "ret5", "ret60", "z_tc")

    def __init__(self) -> None:
        self.px = [0.0] * 64  # one price per second, ring of 64
        self.head = -1
        self.last_L = -1
        self.tc_ewma = 0.0
        self.tc_var = 1.0
        self.q_last = 0.0
        self.ret1 = self.ret5 = self.ret60 = self.z_tc = 0.0


state: dict[str, Feat] = {}
ALPHA = 2 / (300 + 1)


def ingest_ticker(text: str) -> int:
    doc = json.loads(text)
    flagged = 0
    for r in doc["data"]:
        f = state.get(r["s"])
        if f is None:
            f = state[r["s"]] = Feat()
        c = float(r["c"])
        f.head = (f.head + 1) & 63
        f.px[f.head] = c
        p1 = f.px[(f.head - 1) & 63] or c
        p5 = f.px[(f.head - 5) & 63] or c
        p60 = f.px[(f.head - 60) & 63] or c
        f.ret1 = c / p1 - 1.0
        f.ret5 = c / p5 - 1.0
        f.ret60 = c / p60 - 1.0
        L = r["L"]
        tc = 0 if f.last_L < 0 else L - f.last_L
        f.last_L = L
        d = tc - f.tc_ewma
        f.tc_ewma += ALPHA * d
        f.tc_var = (1 - ALPHA) * (f.tc_var + ALPHA * d * d)
        f.z_tc = d / math.sqrt(f.tc_var + 1e-9)
        if abs(f.ret5) > 0.01 and f.z_tc > 4:
            flagged += 1
    return flagged


def ingest_aggtrade(text: str) -> None:
    d = json.loads(text)["data"]
    f = state.get(d["s"])
    if f is None:
        f = state[d["s"]] = Feat()
    px = float(d["p"])
    qty = float(d["q"])
    f.q_last += px * qty * (-1.0 if d["m"] else 1.0)


def ingest_kline(text: str) -> None:
    k = json.loads(text)["data"]["k"]
    f = state.get(k["s"]) if "s" in k else None
    if f is None:
        f = state.setdefault(k.get("s", "X"), Feat())
    c = float(k["c"])
    v = float(k["q"])
    tb = float(k["Q"])
    f.q_last = v
    f.ret1 = c / (f.px[f.head] or c) - 1.0
    f.tc_ewma = tb / v if v else 0.5


results["proto_ticker_arr_frame_us"] = round(per_frame_us(ingest_ticker, frames["!ticker@arr"]), 1)
results["proto_ticker_rows_per_frame"] = round(
    sum(len(json.loads(t)["data"]) for t in frames["!ticker@arr"]) / len(frames["!ticker@arr"]), 1
)
results["proto_aggtrade_msg_us"] = round(per_frame_us(ingest_aggtrade, frames["btcusdt@aggTrade"]), 1)
results["proto_kline_msg_us"] = round(per_frame_us(ingest_kline, frames["btcusdt@kline_1m"]), 1)
print(json.dumps(results, indent=1))
(HERE / "bench.json").write_text(json.dumps(results, indent=1))
