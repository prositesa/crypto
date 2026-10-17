"""H1: every timed capture through FrameIngest and the real MarketStateStore (review scratch).

Run: python -I -X utf8 store_replay.py
"""

from __future__ import annotations

import collections
import json
import sys
from decimal import Decimal

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h1r")

from loader import all_timed  # noqa: E402
from replay import synthesize  # noqa: E402

from tests.unit.marketdata.support import estimate, make_policy  # noqa: E402
from trader.adapters.binance.parse_market_rest import parse_listing  # noqa: E402
from trader.adapters.binance.parse_stream import BinanceStreamDecoder  # noqa: E402
from trader.marketdata.ingest import FrameIngest, IngestSource, LinkCounters  # noqa: E402
from trader.marketdata.loopmon import LagMonitor  # noqa: E402
from trader.marketdata.state import MarketStateStore  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402
from trader_domain.contract_family import ContractVenue  # noqa: E402
from trader_domain.stream_seam import StreamFrame  # noqa: E402

D = "C:/Users/NSDAA/CRYPTO/.cache/design"


def listings():
    out = []
    for venue, path in ((ContractVenue.USD_M, f"{D}/usdm-rest/out/02_exchangeInfo.json"), (ContractVenue.COIN_M, f"{D}/coinm/out/05_exchangeInfo.json")):
        body = json.load(open(path, encoding="utf-8"), parse_float=Decimal)
        out.append(parse_listing(venue, body, 1_791_619_800_000_000_000).value)
    return out


LIST = listings()


def run_capture(src: str, frames, throttled: frozenset[str]):
    clock = ManualClock(1_791_619_000_000_000_000, 10_000_000_000_000)
    policy = make_policy()
    lag = LagMonitor(policy)
    lag.set_estimate(estimate(offset_ms=-120, uncertainty_ms=147))
    store = MarketStateStore(clock, policy, lag)
    for lst in LIST:
        store.set_listing(lst)
    ingest = FrameIngest(BinanceStreamDecoder(), store)
    counters = LinkCounters()
    source = IngestSource(src, 1, "none", throttled, counters)
    seq = 0
    base_r = frames[0][0]
    for r_ns, text in frames:
        seq += 1
        mono = 10_000_000_000_000 + (r_ns - base_r)
        frame = StreamFrame(text=text, received_mono_ns=mono, received_utc_ns=r_ns, sequence=seq, size_bytes=len(text.encode("utf-8")))
        ingest.handle(frame, source)
    return counters, store.counters, store


def main() -> None:
    by_src: dict[str, list[tuple[int, str]]] = collections.defaultdict(list)
    synth_by_src: dict[str, list[tuple[int, str]]] = collections.defaultdict(list)
    for fr in all_timed():
        if fr.r_ns == 0:
            continue
        by_src[fr.src].append((fr.r_ns, fr.text))
        if fr.mode in ("raw", "unknown"):
            wrapped = synthesize(fr.text)
            if wrapped is not None:
                synth_by_src[fr.src + "~synth"].append((fr.r_ns, wrapped))
    for src, frames in sorted({**by_src, **synth_by_src}.items()):
        if src.endswith("~synth") is False and src in synth_by_src:
            pass
        counters, store_counters, store = run_capture(src, frames, frozenset({"!bookTicker"}))
        sc = store_counters
        interesting = {
            "frames": counters.frames,
            "book_tops": counters.book_tops,
            "depth": counters.depth_events,
            "marks": counters.mark_frames,
            "klines": counters.klines,
            "sessions": counters.sessions,
            "unknown": counters.unknown,
            "malformed": counters.malformed,
            "tops_applied": sc.tops_applied,
            "marks_applied": sc.marks_applied,
            "ghost_rows": sc.ghost_rows,
            "st_mismatches": sc.st_mismatches,
            "overage": sc.overage_dropped,
            "nonpositive": sc.nonpositive_quotes,
            "id_regress": sc.id_regressions,
            "dup_tops": sc.duplicate_tops,
            "mark_regress": sc.mark_regressions,
            "age_unchecked": sc.age_unchecked,
        }
        print(src, json.dumps(interesting))
        if sc.ghost_rows:
            print("   ghost samples:", store.counters.ghost_samples if hasattr(store.counters, "ghost_samples") else "")


if __name__ == "__main__":
    main()
