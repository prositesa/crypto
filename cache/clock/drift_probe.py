"""Scratch (reviewer): public GET /fapi/v1/time on one kept connection, bursts, to see the drift of
the PC clock against the exchange and whether any caching header shows up. No key, no signature."""

import http.client
import json
import ssl
import sys
import time

HOST = "fapi.binance.com"
PATH = "/fapi/v1/time"
BURSTS = int(sys.argv[1])
PER_BURST = int(sys.argv[2])
GAP_S = float(sys.argv[3])
OUT = sys.argv[4]

ctx = ssl.create_default_context()
rows = []
first_headers = None
for burst in range(BURSTS):
    conn = http.client.HTTPSConnection(HOST, 443, timeout=10, context=ctx)
    conn.connect()
    # warm-up request, thrown away
    conn.request("GET", PATH, headers={"Connection": "keep-alive"})
    conn.getresponse().read()
    for index in range(PER_BURST):
        t_send_w = time.time_ns()
        t_send_m = time.monotonic_ns()
        conn.request("GET", PATH, headers={"Connection": "keep-alive"})
        resp = conn.getresponse()
        body = resp.read()
        t_recv_m = time.monotonic_ns()
        t_recv_w = time.time_ns()
        st = json.loads(body)["serverTime"]
        if first_headers is None:
            first_headers = {k.lower(): v for k, v in resp.getheaders()}
        rows.append(
            {
                "burst": burst,
                "i": index,
                "t_send_w": t_send_w,
                "t_recv_w": t_recv_w,
                "rtt_ns": t_recv_m - t_send_m,
                "wall_ns": t_recv_w - t_send_w,
                "st": st,
                "age": resp.getheader("Age"),
                "x_cache": resp.getheader("X-Cache"),
            }
        )
    conn.close()
    time.sleep(GAP_S)
with open(OUT, "w", encoding="utf-8") as handle:
    json.dump({"headers": first_headers, "rows": rows}, handle)
print("done", len(rows))
