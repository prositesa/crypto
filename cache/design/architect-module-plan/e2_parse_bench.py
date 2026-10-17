"""Cost of decoding and applying a depth diff: json+Decimal, pydantic vs slots dataclass, dict book."""
import json, time, random
from decimal import Decimal
from dataclasses import dataclass
from pydantic import BaseModel, ConfigDict

random.seed(7)
def level(i, base):
    return [f"{base + i * 0.1:.1f}", f"{random.random()*10:.3f}"]
msg = {
    "stream": "btcusdt@depth@100ms",
    "data": {"e": "depthUpdate", "E": 1760000000123, "T": 1760000000120, "s": "BTCUSDT",
             "U": 1000, "u": 1010, "pu": 999,
             "b": [level(i, 100000.0) for i in range(20)], "a": [level(i, 100002.0) for i in range(20)]},
}
raw = json.dumps(msg)
print("message bytes", len(raw))

N = 20000
def bench(label, fn):
    t0 = time.perf_counter_ns()
    for _ in range(N):
        fn()
    dt = (time.perf_counter_ns() - t0) / N / 1000
    print(f"{label:48s} {dt:8.1f} us/msg  -> {1e6/dt:9.0f} msg/s")

bench("json.loads (floats as float)", lambda: json.loads(raw))
bench("json.loads parse_float=Decimal", lambda: json.loads(raw, parse_float=Decimal))

@dataclass(frozen=True, slots=True)
class DepthEvent:
    symbol: str; first_id: int; last_id: int; prev_id: int; event_ms: int
    bids: tuple; asks: tuple

def to_dataclass():
    d = json.loads(raw)["data"]
    return DepthEvent(d["s"], d["U"], d["u"], d["pu"], d["E"],
                      tuple((Decimal(p), Decimal(q)) for p, q in d["b"]),
                      tuple((Decimal(p), Decimal(q)) for p, q in d["a"]))
bench("json + slots dataclass + Decimal levels", to_dataclass)

class PLevel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    price: Decimal; qty: Decimal
class PDepth(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    symbol: str; first_id: int; last_id: int; prev_id: int; event_ms: int
    bids: tuple[PLevel, ...]; asks: tuple[PLevel, ...]
def to_pydantic():
    d = json.loads(raw)["data"]
    return PDepth(symbol=d["s"], first_id=d["U"], last_id=d["u"], prev_id=d["pu"], event_ms=d["E"],
                  bids=tuple(PLevel(price=p, qty=q) for p, q in d["b"]),
                  asks=tuple(PLevel(price=p, qty=q) for p, q in d["a"]))
bench("json + pydantic frozen models (str -> Decimal)", to_pydantic)
class PDepth2(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    symbol: str; first_id: int; last_id: int; prev_id: int; event_ms: int
    bids: tuple[tuple[Decimal, Decimal], ...]; asks: tuple[tuple[Decimal, Decimal], ...]
def to_pydantic2():
    d = json.loads(raw)["data"]
    return PDepth2(symbol=d["s"], first_id=d["U"], last_id=d["u"], prev_id=d["pu"], event_ms=d["E"], bids=d["b"], asks=d["a"])
bench("json + pydantic, tuple levels validated in one go", to_pydantic2)

# apply to a dict book of 1000 levels per side
bids = {Decimal(f"{100000.0 - i*0.1:.1f}"): Decimal("1") for i in range(1000)}
asks = {Decimal(f"{100002.0 + i*0.1:.1f}"): Decimal("1") for i in range(1000)}
ev = to_dataclass()
def apply():
    for p, q in ev.bids:
        if q == 0: bids.pop(p, None)
        else: bids[p] = q
    for p, q in ev.asks:
        if q == 0: asks.pop(p, None)
        else: asks[p] = q
bench("apply 40 levels to dict book", apply)
import bisect
def top_of_book():
    return max(bids), min(asks)
bench("best bid/ask via max/min on 1000-level dict", top_of_book)
