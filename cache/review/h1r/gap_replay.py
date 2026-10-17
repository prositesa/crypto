"""H1r: does a HEALTHY throttled feed produce a GAP verdict? (real hub, T18 replay harness).

The recording is ws-streams/w1_public_ctl (one connection that carried BOTH the all-symbol
!bookTicker and the per-symbol real-time bookTicker of 9 symbols, 08:02:59 UTC 2026-10-10), with
the mark arrays of ws-streams/w4_allmarket moved onto the same axis (only to keep the mark
heartbeat alive; price-deviation findings MD-24 that this composition creates are ignored).

The hub watches no book (book.watch_symbols names a SETTLING symbol, so no per-symbol stream is
subscribed): the 9 symbols reach it ONLY through !bookTicker, exactly like ~800 symbols of the real
universe. The exchange's REST bookTicker answers (Truth) come from the REAL-TIME rows (plan D12:
the REST lastUpdateId is the stream u), which the hub is not subscribed to. Nothing is faulted:
every frame is delivered as captured.

Run: python -I -X utf8 gap_replay.py ORIGIN_SHIFT_MS VERIFY_INTERVAL_S
"""

from __future__ import annotations

import collections
import gzip
import json
import sys

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")

import tests.integration.marketdata.replay_rest as replay_rest  # noqa: E402
import tests.integration.marketdata.truth as truth_module  # noqa: E402
from tests.integration.marketdata.recording import ALL_BOOK_TICKER, Recording, make_frame  # noqa: E402
from tests.integration.marketdata.replay import Replay  # noqa: E402
from trader_domain.clock import NS_PER_MS  # noqa: E402
from trader_domain.contract_family import ContractVenue  # noqa: E402

D = "C:/Users/NSDAA/CRYPTO/.cache/design"
DAPI_INFO = "C:/Users/NSDAA/CRYPTO/tests/unit/binance_market/rest_data/exchange_info_dapi.json"
W1 = f"{D}/ws-streams/w1_public_ctl.jsonl.gz"
W4 = f"{D}/ws-streams/w4_allmarket.jsonl.gz"
WINDOW_MS = 82_000


def load_json(path: str):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def build(origin_shift_ms: int) -> tuple[Recording, frozenset[str]]:
    first_ms = None
    raw_w1 = []
    for line in gzip.open(W1, "rt", encoding="utf-8"):
        obj = json.loads(line)
        first_ms = obj["r"] // 1_000_000 if first_ms is None else first_ms
        doc = json.loads(obj["m"])
        data = doc.get("data")
        if isinstance(data, dict) and data.get("e") == "bookTicker":
            raw_w1.append((obj["r"] // 1_000_000, doc["stream"], data))
    origin = first_ms + origin_shift_ms
    realtime = frozenset(d["s"] for _, s, d in raw_w1 if s != ALL_BOOK_TICKER)
    frames = []
    for r_ms, stream, data in raw_w1:
        t_ms = r_ms - origin
        if 0 <= t_ms <= WINDOW_MS:
            frames.append(make_frame(t_ms, "fstream/public", stream, data, "universe"))
    # mark arrays of w4 moved onto the axis (arrival and E), only for the heartbeat
    w4 = []
    for line in gzip.open(W4, "rt", encoding="utf-8"):
        obj = json.loads(line)
        doc = json.loads(obj["m"])
        if doc.get("stream") == "!markPrice@arr@1s":
            w4.append((obj["r"] // 1_000_000, doc["data"]))
    shift = (w4[0][0] - origin) - 300  # first array 0.3 s before the origin
    for r_ms, rows in w4:
        t_ms = r_ms - origin - shift
        if 0 <= t_ms <= WINDOW_MS:
            moved = [{**row, "E": row["E"] - shift} for row in rows]
            frames.append(make_frame(t_ms, "fstream/market", "!markPrice@arr@1s", moved, "universe"))
    frames.sort(key=lambda frame: (frame.t_ms, frame.link, frame.stream))
    rec = Recording(
        name="w1-throttled-only",
        origin_utc_ms=origin,
        window_ms=WINDOW_MS,
        frames=tuple(frames),
        snapshots=(),
        pre_rest={ContractVenue.USD_M: (), ContractVenue.COIN_M: ()},  # the captured REST read (08:05) is AFTER w1
        shifts_ms={},
        ghosts=(),
        tracked=frozenset(),
        watch=(),
    )
    return rec, realtime


def main() -> None:
    origin_shift_ms = int(sys.argv[1])
    interval_s = int(sys.argv[2])
    replay_rest.fapi_info_body = lambda: load_json(f"{D}/usdm-rest/out/02_exchangeInfo.json")
    replay_rest.dapi_info_body = lambda: load_json(DAPI_INFO)
    rec, realtime = build(origin_shift_ms)
    original_index = truth_module.Truth._index

    def index_realtime_truth(self, frame):  # the exchange's REST rows = the real-time rows
        if frame.stream == ALL_BOOK_TICKER and frame.data["s"] in realtime:
            return None
        return original_index(self, frame)

    truth_module.Truth._index = index_realtime_truth
    rp = Replay(
        rec,
        watch=("BTCSTUSDT",),  # not TRADING (SETTLING): no per-symbol stream, no book
        policy_overrides={"verify_interval_s": interval_s},
    )
    import trader.marketdata.state as state_module
    log = []
    original_publish = state_module.MarketStateStore.publish_verdicts

    def publish(self, verdicts, global_verdict):
        v = verdicts.get("TSLAUSDT")
        snap = self.snapshot("TSLAUSDT")
        if v is not None:
            w1_ms = rp.now_ms + origin_shift_ms
            ev = [(i.kind.value, i.state.value, tuple(str(r.value) for r in i.reasons), dict(i.evidence)) for i in v.inputs if i.kind.value == "BOOK_TOP"]
            log.append((w1_ms, v.state.value, snap.top.update_id if snap and snap.top else None, snap.top_throttled if snap else None, ev))
        return original_publish(self, verdicts, global_verdict)

    state_module.MarketStateStore.publish_verdicts = publish
    res = rp.run()
    for row in log:
        if 40000 <= row[0] <= 60000:
            print("TSLA", row)
    print("delivered", res.delivered, "unsubscribed (real-time rows, not delivered)", res.dropped_unsubscribed)
    calls = [c for c in res.rest.calls if c.name == "book_tickers"]
    t0 = rp.rig.clock  # noqa: F841
    from tests.integration.marketdata.replay import PRE_ROLL_MS
    from tests.unit.marketdata.support import NOW
    print("bookTicker reads (replay ms of the call, on the w1 axis):", [
        (c.argument.value, (c.at_mono_ns - NOW) // NS_PER_MS - PRE_ROLL_MS + origin_shift_ms) for c in calls
    ])
    trace = res.trace
    bad = collections.defaultdict(list)
    for second in trace.seconds:
        for symbol in sorted(realtime):
            verdict = trace.symbols[second].get(symbol)
            if verdict is None:
                continue
            reasons = [str(r.value) for r in verdict.reasons if not str(r.value).startswith("MD-24.")]
            if second >= 6000 and (verdict.state.value in ("GAP", "DESYNC", "STALE", "CROSSED", "INVALID") or any("REST_AHEAD" in r for r in reasons)):
                bad[symbol].append((second // 1000, verdict.state.value, tuple(reasons)))
    for symbol, items in sorted(bad.items()):
        print(symbol, items[:12])
    rec_diag = res.diagnostics.reconcile
    print("reconcile:", rec_diag)


if __name__ == "__main__":
    main()
