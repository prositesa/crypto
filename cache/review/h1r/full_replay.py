"""H1r: the WHOLE captured universe through the real hub (the T18 replay harness, virtual time).

The T18 recording ``weekend`` keeps 97 symbols of the universe streams. Here the universe tracks are
the UNTRIMMED captures: every frame of ws-streams/w3_allbook (!bookTicker, 781 symbols, shift 0) and
of ws-streams/w4_allmarket (!markPrice@arr@1s with all 962 rows incl. the 8 ghosts, and every
tradingSession frame, shift -124 s, event times moved with it), with the per-symbol tracks and
snapshots of the T18 file (NVDAUSDT, NAVERUSDT on fstream/public; BTCUSD_PERP on dstream) unchanged.
The REST side answers with the FULL captured exchangeInfo of both hosts and the full captured
bookTicker rows of the last pre-window read. Review scratch, not product code.

Run: python -I -X utf8 full_replay.py
"""

from __future__ import annotations

import collections
import gzip
import json
import sys
import time
from typing import Any

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")

import tests.integration.marketdata.replay_rest as replay_rest  # noqa: E402
from tests.integration.marketdata.recording import (  # noqa: E402
    ALL_BOOK_TICKER,
    CapturedSnapshot,
    Recording,
    make_frame,
)
from tests.integration.marketdata.replay import Replay  # noqa: E402
from trader_domain.contract_family import ContractVenue  # noqa: E402
from trader_domain.market_quality import DataState  # noqa: E402

D = "C:/Users/NSDAA/CRYPTO/.cache/design"
T18 = "C:/Users/NSDAA/CRYPTO/tests/integration/marketdata/data/weekend.json.gz"
DAPI_INFO = "C:/Users/NSDAA/CRYPTO/tests/unit/binance_market/rest_data/exchange_info_dapi.json"
WINDOW_MS = 78_000
W4_SHIFT_MS = -124_000


def load_json(path: str) -> Any:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def build() -> Recording:
    raw = json.loads(gzip.open(T18, "rt", encoding="utf-8").read())
    meta = raw["meta"]
    origin = meta["origin_utc_ms"]
    frames = []
    # per-symbol tracks of the T18 file (group universe), unchanged
    tracked: set[str] = set()
    watch: dict[str, None] = {}
    for t_ms, link, stream, data, group in raw["frames"]:
        if group != "universe" or stream in (ALL_BOOK_TICKER, "tradingSession") or t_ms > WINDOW_MS:
            continue
        frames.append(make_frame(t_ms, link, stream, data, group))
        if stream.endswith("@bookTicker"):
            tracked.add(data["s"])
        if stream.endswith("@depth@100ms"):
            watch.setdefault(data["s"])
    # w3: every !bookTicker row, shift 0 (rows of the tracked symbols dropped, as in T18)
    with gzip.open(f"{D}/ws-streams/w3_allbook.jsonl.gz", "rt", encoding="utf-8") as handle:
        for line in handle:
            obj = json.loads(line)
            doc = json.loads(obj["m"])
            if doc.get("stream") != ALL_BOOK_TICKER:
                continue
            t_ms = obj["r"] // 1_000_000 - origin
            if t_ms < 0 or t_ms > WINDOW_MS or doc["data"]["s"] in tracked:
                continue
            frames.append(make_frame(t_ms, "fstream/public", ALL_BOOK_TICKER, doc["data"], "universe"))
    # w4: every array and session frame, shift -124 s (E moved with the arrival)
    with gzip.open(f"{D}/ws-streams/w4_allmarket.jsonl.gz", "rt", encoding="utf-8") as handle:
        for line in handle:
            obj = json.loads(line)
            doc = json.loads(obj["m"])
            stream = doc.get("stream")
            if stream not in ("!markPrice@arr@1s", "tradingSession"):
                continue
            t_ms = obj["r"] // 1_000_000 - origin + W4_SHIFT_MS
            if t_ms < 0 or t_ms > WINDOW_MS:
                continue
            data = doc["data"]
            if isinstance(data, list):
                data = [{**row, "E": row["E"] + W4_SHIFT_MS} for row in data]
            else:
                data = {**data, "E": data["E"] + W4_SHIFT_MS}
            frames.append(make_frame(t_ms, "fstream/market", stream, data, "universe"))
    frames.sort(key=lambda frame: (frame.t_ms, frame.link, frame.stream))
    snapshots = tuple(
        CapturedSnapshot(
            symbol=item["symbol"],
            venue=ContractVenue[item["venue"]],
            limit=item["limit"],
            response_ms=item["response_ms"],
            group=item["group"],
            body=item["body"],
        )
        for item in raw["snapshots"]
        if item["group"] == "universe" and item["symbol"] in watch
    )
    pre_fapi = load_json(f"{D}/usdm-rest/out/31_bookTicker_all.json")
    pre_dapi = load_json(f"{D}/coinm/out/08_bookTicker_all.json")
    return Recording(
        name="full-universe",
        origin_utc_ms=origin,
        window_ms=WINDOW_MS,
        frames=tuple(frames),
        snapshots=snapshots,
        pre_rest={ContractVenue.USD_M: tuple(pre_fapi), ContractVenue.COIN_M: tuple(pre_dapi)},
        shifts_ms=dict(meta["shifts_ms"]),
        ghosts=tuple(meta["ghosts"]),
        tracked=frozenset(tracked),
        watch=tuple(watch),
    )


def main() -> None:
    replay_rest.fapi_info_body = lambda: load_json(f"{D}/usdm-rest/out/02_exchangeInfo.json")
    replay_rest.dapi_info_body = lambda: load_json(DAPI_INFO)
    rec = build()
    print("frames", len(rec.frames), "watch", rec.watch, "tracked", sorted(rec.tracked))
    started = time.perf_counter()
    rp = Replay(rec)
    res = rp.run()
    print(f"replay took {time.perf_counter() - started:.1f} s; delivered {res.delivered} "
          f"dropped(no peer) {res.dropped_no_peer} dropped(unsubscribed) {res.dropped_unsubscribed}")
    trace = res.trace
    steady = [s for s in trace.seconds if s >= 15_000]
    state_count: collections.Counter[str] = collections.Counter()
    bad: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    first_bad: dict[str, tuple[int, str]] = {}
    dev_only: collections.Counter[str] = collections.Counter()
    for second in steady:
        for symbol, verdict in trace.symbols[second].items():
            state = "EXCLUDED" if verdict.excluded else verdict.state.value
            state_count[state] += 1
            if verdict.excluded or verdict.state in (DataState.FRESH, DataState.QUIET):
                continue
            reasons = tuple(str(r.value) for r in verdict.reasons)
            if reasons and all(r.startswith("MD-24.DEVIATION") for r in reasons):
                dev_only[symbol] += 1  # composition artifact: book and mark of different minutes
                continue
            key = f"{state} {'|'.join(reasons)}"
            bad[symbol][key] += 1
            first_bad.setdefault(symbol, (second, key))
    print("symbol-seconds by state (t >= 15 s):", dict(state_count))
    print("symbols with only MD-24 deviation findings (artifact of composing two minutes):", len(dev_only))
    print("symbols with any other non-FRESH/QUIET state:", len(bad))
    by_key: collections.Counter[str] = collections.Counter()
    for symbol, keys in bad.items():
        for key, n in keys.items():
            by_key[key] += n
    for key, n in by_key.most_common(30):
        print(f"   {n:6d}  {key}")
    for symbol, (second, key) in sorted(first_bad.items(), key=lambda kv: kv[1][0])[:40]:
        print(f"   first at {second / 1000:5.1f} s  {symbol:22s} {key}")
    feed = collections.Counter()
    for second in steady:
        g = trace.feed[second]
        feed[(g.state.value, tuple(str(r.value) for r in g.reasons))] += 1
    print("global verdict (t >= 15 s):", dict(feed))
    health = res.rig.hub.health()
    c = health.counters
    print("store counters: tops", c.tops_applied, "marks", c.marks_applied, "ghost", c.ghost_rows,
          "id_regress", c.id_regressions, "dup", c.duplicate_tops, "mark_regress", c.mark_regressions,
          "overage", c.overage_dropped, "nonpositive", c.nonpositive_quotes, "st_mismatch", c.st_mismatches)
    print("rest calls:", collections.Counter(call.name for call in res.rest.calls))
    quiet = sorted({s for sec in steady for s, v in trace.symbols[sec].items() if v.state is DataState.QUIET})
    print("QUIET symbols:", len(quiet))


if __name__ == "__main__":
    main()
