"""Self-test of the FX-1 outputs (reads only the files in this directory, never .cache sources).

Checks the facts the plan's tests will lean on (OP4 decoders, OP5 dedupe, OP7 feature goldens):
  1. the window holds COIN-M rows (st 2) in !ticker@arr, !miniTicker@arr and !markPrice@arr@1s;
  2. every forceOrder row carries st and ps inside "o" (never at the top level);
  3. one btcusdt kline frame closes a bar (x true) inside the window;
  4. the dstream copy of !forceOrder@arr equals the fstream copy row for row (cross-host dedupe on (st, s, T));
  5. the REST 1m row of BTCUSDT 18:53 (fx1_k40, W1) equals the closed WebSocket kline of the same bar, field by field;
  6. fx1_k40 has 40 symbols with 75 contiguous rows in each window, and W2 holds the NXPCUSDT and AGTUSDT pump minutes;
  7. every gzip member decompresses to the sha256 recorded in fx1_manifest.json.

Run: C:/Python314/python.exe -I verify_fx1.py <fx1 dir>
"""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
from pathlib import Path


def frames(path: Path) -> list[tuple[float, dict]]:
    out = []
    for line in gzip.decompress(path.read_bytes()).decode("utf-8").splitlines():
        rec = json.loads(line)
        out.append((rec["rt"], json.loads(rec["m"])))
    return out


def main() -> int:
    d = Path(sys.argv[1])
    fails = 0

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal fails
        print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if not cond:
            fails += 1

    man = json.loads((d / "fx1_manifest.json").read_text(encoding="utf-8"))
    fm = frames(d / "fx1_u20_f_market.jsonl.gz")
    st2 = {}
    for _, m in fm:
        s = m.get("stream")
        if s in ("!ticker@arr", "!miniTicker@arr", "!markPrice@arr@1s"):
            st2[s] = st2.get(s, 0) + sum(1 for r in m["data"] if r.get("st") == 2)
    check("1 COIN-M rows (st 2) present in the ticker, miniTicker and mark arrays",
          all(st2.get(k, 0) > 0 for k in ("!ticker@arr", "!miniTicker@arr", "!markPrice@arr@1s")), str(st2))
    fo = [m["data"] for _, m in fm if m.get("stream") == "!forceOrder@arr"]
    check("2 forceOrder: st and ps inside 'o', not at the top level",
          fo and all("st" in r["o"] and "ps" in r["o"] and "st" not in r and "ps" not in r for r in fo),
          f"{len(fo)} rows, st values {sorted({r['o']['st'] for r in fo})}")
    closed = [m["data"] for _, m in fm if m.get("stream") == "btcusdt@kline_1m" and m["data"]["k"]["x"]]
    check("3 one closed btcusdt 1m kline in the window", len(closed) == 1,
          f"bar {closed[0]['k']['t'] if closed else None}, E {closed[0]['E'] if closed else None}")
    dm = frames(d / "fx1_u20_d_market.jsonl.gz")
    fo_d = [m["data"] for _, m in dm if m.get("stream") == "!forceOrder@arr"]
    key = lambda r: (r["o"]["st"], r["o"]["s"], r["o"]["T"])  # noqa: E731
    check("4 dstream forceOrder equals fstream forceOrder on (st, s, T)", [key(r) for r in fo] == [key(r) for r in fo_d],
          f"{len(fo_d)} rows")
    k40 = json.loads(gzip.decompress((d / "fx1_k40.json.gz").read_bytes()))
    if closed:
        k = closed[0]["k"]
        rest = next(r for r in k40["windows"]["W1"]["rows"]["BTCUSDT"] if r[0] == k["t"])
        same = [rest[1], rest[2], rest[3], rest[4], rest[5], rest[7], rest[8], rest[9], rest[10]] == \
            [k["o"], k["h"], k["l"], k["c"], k["v"], k["q"], k["n"], k["V"], k["Q"]]
        check("5 REST 1m row of BTCUSDT equals the closed WebSocket kline (o h l c v q n V Q)", same,
              f"REST {rest[1:6]} WS {[k['o'], k['h'], k['l'], k['c'], k['v']]}")
    ok6 = len(k40["symbols"]) == 40
    for w in ("W1", "W2"):
        for s, rows in k40["windows"][w]["rows"].items():
            ok6 &= len(rows) == 75 and all(b[0] - a[0] == 60_000 for a, b in zip(rows, rows[1:]))
    w2 = k40["windows"]["W2"]
    pumps = {s: max(rows[60:], key=lambda r: float(r[2]) / float(r[3]))[0] for s, rows in w2["rows"].items()
             if s in ("NXPCUSDT", "AGTUSDT")}
    check("6 40 symbols x 75 contiguous rows per window; W2 holds the pump minutes", ok6 and len(pumps) == 2,
          f"largest-range bars {pumps}")
    ok7 = True
    for part, info in list(man["u20"]["connections"].items()) + [("k40", man["k40"]), ("pump_agg", man["pump_agg"])]:
        raw = gzip.decompress((d / info["file"]).read_bytes())
        ok7 &= hashlib.sha256(raw).hexdigest() == info["sha256_raw"]
    check("7 every file decompresses to its manifest sha256", ok7)
    print("verify_fx1:", "ALL PASS" if fails == 0 else f"{fails} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
