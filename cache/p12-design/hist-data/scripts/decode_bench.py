"""Time decoding one synthetic month of 1m kline CSV (43,200 rows, archive layout) from a zip.

No downloaded data: the CSV is generated here with realistic magnitudes (BTC-like prices).
Measures: zip size, csv-module parse to numpy columns, and numpy.loadtxt-free fast path.
"""

import csv
import io
import random
import time
import zipfile

import numpy as np

random.seed(1)
rows = []
t = 1756684800000
p = 108000.0
for _ in range(43200):
    o = p
    h = o * (1 + random.random() * 0.002)
    lo = o * (1 - random.random() * 0.002)
    c = lo + (h - lo) * random.random()
    v = random.random() * 300
    rows.append(f"{t},{o:.1f},{h:.1f},{lo:.1f},{c:.1f},{v:.3f},{t + 59999},{v * c:.5f},{random.randint(500, 9000)},{v / 2:.3f},{v * c / 2:.5f},0")
    t += 60000
    p = c
raw = ("open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore\n" + "\n".join(rows) + "\n").encode()
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("X-1m-2025-09.csv", raw)
zbytes = buf.getvalue()
print(f"raw CSV {len(raw) / 1e6:.2f} MB, zipped {len(zbytes) / 1e6:.2f} MB (real BTCUSDT month ~1.8 MB zipped)")

N = 10
t0 = time.perf_counter()
for _ in range(N):
    with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
        data = z.read(z.namelist()[0])
    lines = data.decode().splitlines()
    start = 1 if not lines[0][:1].isdigit() else 0
    r = list(csv.reader(lines[start:]))
    a = np.array(r, dtype=object)
    ot = a[:, 0].astype(np.int64)
    ohlc = a[:, 1:5].astype(np.float64)
    vol = a[:, 5].astype(np.float64)
    tb = a[:, 9].astype(np.float64)
dt1 = (time.perf_counter() - t0) / N
t0 = time.perf_counter()
for _ in range(N):
    with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
        data = z.read(z.namelist()[0])
    nl = data.index(b"\n") + 1 if not data[:1].isdigit() else 0
    arr = np.genfromtxt(io.BytesIO(data[nl:]), delimiter=",", usecols=(0, 1, 2, 3, 4, 5, 9), dtype=np.float64)
dt2 = (time.perf_counter() - t0) / N
t0 = time.perf_counter()
for _ in range(N):
    with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
        data = z.read(z.namelist()[0])
    nl = data.index(b"\n") + 1 if not data[:1].isdigit() else 0
    flat = np.array(data[nl:].replace(b"\n", b",").split(b",")[:-1], dtype=object)
    m = flat.reshape(-1, 12)
    cols = m[:, [1, 2, 3, 4, 5, 9]].astype(np.float64)
    ot2 = m[:, 0].astype(np.int64)
dt3 = (time.perf_counter() - t0) / N
print(f"per month-file decode: csv+numpy {dt1 * 1000:.0f} ms, genfromtxt {dt2 * 1000:.0f} ms, split+reshape {dt3 * 1000:.0f} ms")
months = 28526
print(f"all {months} symbol-months (UM+CM) at the fastest: {months * min(dt1, dt2, dt3) / 60:.1f} min on one laptop core")
assert np.allclose(cols[:, 0], ohlc[:, 0])
