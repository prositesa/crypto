"""H1: REST bookTicker lastUpdateId vs the per-symbol stream u (plan D12) on the dq-rules c7 capture."""

from __future__ import annotations

import bisect
import collections
import json

D = "C:/Users/NSDAA/CRYPTO/.cache/design/dq-rules"

rows = collections.defaultdict(list)  # symbol -> [(rw, u, E, b, B, a, A)]
with open(f"{D}/ws_c7.jsonl", encoding="utf-8") as handle:
    for line in handle:
        if '"kind": "msg"' not in line:
            continue
        row = json.loads(line)
        if row["e"] != "bookTicker":
            continue
        rows[row["s"]].append((row["rw"], row["u"], row["E"], row["b"], row["B"], row["a"], row["A"]))

reads = {}
with open(f"{D}/rest_log.jsonl", encoding="utf-8") as handle:
    for line in handle:
        row = json.loads(line)
        if row.get("n") in (20, 21, 22):
            reads[row["n"] - 20] = (row["t0_wall_ns"], row["t1_wall_ns"])

tot = collections.Counter()
for k in (0, 1, 2):
    body = json.load(open(f"{D}/restbt_c7_{k}.json", encoding="utf-8"))
    by_sym = {r["symbol"]: r for r in body}
    t0, t1 = reads[k]
    print(f"read {k}: t0..t1 = {(t1 - t0) / 1e6:.0f} ms round trip")
    for sym, lst in sorted(rows.items()):
        rest = by_sym.get(sym)
        if rest is None:
            print("  no REST row for", sym)
            continue
        us = [r[1] for r in lst]
        i = bisect.bisect_right([r[0] for r in lst], t1)  # stream rows received before the REST response arrived
        last_before = lst[i - 1] if i else None
        L = rest["lastUpdateId"]
        # exact id match anywhere in the stream
        match = [r for r in lst if r[1] == L]
        if match:
            m = match[0]
            same = (str(m[3]), str(m[4]), str(m[5]), str(m[6])) == (rest["bidPrice"], rest["bidQty"], rest["askPrice"], rest["askQty"])
            tot["u-match"] += 1
            tot["u-match-prices-equal" if same else "u-match-PRICES-DIFFER"] += 1
            when = (m[0] - t1) / 1e6
            tot["match arrived before REST response" if m[0] <= t1 else "match arrived AFTER REST response"] += 1
            print(f"  {sym:16s} L={L} == stream u (arrived {when:+.0f} ms vs REST response) prices_equal={same} REST time={rest['time']}")
        else:
            # REST id not in stream: newer, older, or between stream rows
            if last_before is None:
                print(f"  {sym:16s} L={L}: no stream row before the response")
                continue
            rel = "NEWER than last stream row" if L > last_before[1] else "OLDER than last stream row" if L < last_before[1] else "same"
            nxt = next((r for r in lst if r[1] > L), None)
            lag_txt = ""
            if rel.startswith("NEWER"):
                # when did the stream catch up?
                catch = next((r for r in lst if r[1] >= L), None)
                lag_txt = f" stream caught up at {(catch[0] - t1) / 1e6:+.0f} ms after the response" if catch else " stream never caught up in the capture"
            tot[rel] += 1
            print(f"  {sym:16s} L={L} not seen in stream; {rel} (last before response u={last_before[1]}, dt {(t1 - last_before[0]) / 1e6:.0f} ms){lag_txt}")
print(dict(tot))
