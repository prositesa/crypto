# Scratch benchmark (round 2, platform lens). Stdlib only, no network, no keys.
# Question: does the guard's public market view "in its own thread" (PLAN 4.4 PLAT-19) keep
# gate work from waiting behind all-market frames? In CPython (GIL build) a second thread does
# not run in parallel: json.loads holds the GIL for the whole decode, and Python-level
# processing yields only every sys.getswitchinterval() (5 ms default).
import json, random, statistics, sys, threading, time, hashlib
from decimal import Decimal
from collections import deque

random.seed(7)
N_MARK = 700   # Binance USD-M symbols in !markPrice@arr@1s (823 total pairs incl. COIN-M/TradFi on 2026-10-15)
N_TICK = 700

def mark_frame(ts):
    data = []
    for i in range(N_MARK):
        p = f"{random.uniform(0.001, 70000):.8f}"
        data.append({"e": "markPriceUpdate", "E": ts, "s": f"SYM{i}USDT", "p": p, "ap": p,
                     "P": p, "i": p, "r": f"{random.uniform(-0.001, 0.001):.8f}", "T": ts + 3600000})
    return json.dumps({"stream": "!markPrice@arr@1s", "data": data}).encode()

def ticker_frame(ts):
    data = []
    for i in range(N_TICK):
        p = f"{random.uniform(0.001, 70000):.8f}"
        data.append({"e": "24hrTicker", "E": ts, "s": f"SYM{i}USDT", "p": p, "P": "1.23", "w": p, "c": p,
                     "Q": "10", "o": p, "h": p, "l": p, "v": "123456.7", "q": "98765432.1", "O": ts - 86400000,
                     "C": ts, "F": 1, "L": 2, "n": 3})
    return json.dumps({"stream": "!ticker@arr", "data": data}).encode()

MF = mark_frame(1_700_000_000_000)
TF = ticker_frame(1_700_000_000_000)

view = {}
rings = {}

def process_mark(raw):
    d = json.loads(raw)
    for e in d["data"]:
        s = e["s"]
        m = Decimal(e["p"])
        view[s] = (m, Decimal(e["r"]), int(e["T"]), int(e["E"]))
        r = rings.get(s)
        if r is None:
            r = rings[s] = deque(maxlen=10)
        r.append((int(e["E"]), m))

def process_ticker(raw):
    d = json.loads(raw)
    for e in d["data"]:
        view[e["s"] + "#t"] = (Decimal(e["q"]), Decimal(e["c"]), int(e["O"]))

def timed(fn, raw, n=50):
    ts = []
    for _ in range(n):
        t = time.perf_counter(); fn(raw); ts.append(time.perf_counter() - t)
    return statistics.median(ts)

t_dec_m = timed(lambda r: json.loads(r), MF)
t_dec_t = timed(lambda r: json.loads(r), TF)
t_all_m = timed(process_mark, MF)
t_all_t = timed(process_ticker, TF)
print(f"python {sys.version.split()[0]} switchinterval {sys.getswitchinterval()*1e3:.1f} ms")
print(f"frame sizes: markPrice {len(MF)} B, ticker {len(TF)} B")
print(f"laptop json.loads only: markPrice {t_dec_m*1e3:.3f} ms, ticker {t_dec_t*1e3:.3f} ms")
print(f"laptop decode+process:  markPrice {t_all_m*1e3:.3f} ms, ticker {t_all_t*1e3:.3f} ms")
print(f"router decode LIVE (P10 E16): markPrice 2.565 ms, ticker 1.721 ms -> factor {2.565/(t_dec_m*1e3):.1f}x / {1.721/(t_dec_t*1e3):.1f}x")

def gate_work():
    # guard-like check: JSON parse of a small request, Decimal rule arithmetic, canonical sha256 (E22 ~12 us)
    req = json.loads(b'{"venue":"binance","endpoint_id":"order","params":{"symbol":"BTCUSDT","price":"60000.1","quantity":"0.002","side":"BUY"}}')
    P = Decimal(req["params"]["price"]); q = Decimal(req["params"]["quantity"]); S = P * Decimal("0.99")
    u = abs(P - S) + Decimal("0.0006") * (P + S) + Decimal("0.002") * S
    w = q * u
    hashlib.sha256(json.dumps(req, sort_keys=True).encode()).hexdigest()
    return w

def run(seconds, with_market, speedup):
    stop = threading.Event()
    def market():
        nxt = time.perf_counter()
        while not stop.is_set():
            process_mark(MF); process_ticker(TF)
            nxt += 1.0 / speedup
            d = nxt - time.perf_counter()
            if d > 0:
                time.sleep(d)
    th = None
    if with_market:
        th = threading.Thread(target=market, daemon=True); th.start()
    lat = []
    period = 0.002
    t_end = time.perf_counter() + seconds
    target = time.perf_counter() + period
    while time.perf_counter() < t_end:
        d = target - time.perf_counter()
        if d > 0:
            time.sleep(d)
        gate_work()
        lat.append(time.perf_counter() - target)
        target += period
        if target < time.perf_counter():
            target = time.perf_counter() + period
    stop.set()
    if th: th.join()
    lat.sort()
    q = lambda f: lat[min(len(lat) - 1, int(len(lat) * f))] * 1e3
    return len(lat), q(0.5), q(0.99), q(0.999), lat[-1] * 1e3

secs = float(sys.argv[1]) if len(sys.argv) > 1 else 20
if len(sys.argv) > 2: sys.setswitchinterval(float(sys.argv[2])); print("switchinterval set", sys.getswitchinterval())
# speedup s: frames arrive s times a second, to emulate the router's ~5-6x slower CPU on the laptop
for label, wm, sp in (("no market thread", False, 1), ("market thread, 1 frame pair/s (laptop speed)", True, 1),
                      ("market thread, 6 frame pairs/s (~router CPU share)", True, 6)):
    n, p50, p99, p999, mx = run(secs, wm, sp)
    print(f"{label:55s} n={n:6d} p50 {p50:.3f} p99 {p99:.3f} p99.9 {p999:.3f} max {mx:.3f} ms (sleep-jitter included)")
