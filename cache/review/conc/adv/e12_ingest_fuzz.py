"""E12: mutated wire frames through the REAL ingest path (decoder, store, book synchroniser, top check).

`FrameIngest.handle` is documented as 'never raises on bad input'. A raise kills the whole link (see
E11b). Frames are valid templates with random structural edits; the books are real and watched.
"""

import json
import random
import sys
import time
import traceback
from collections import Counter

import common
from common import run

from tests.unit.marketdata.bookrig import BTC, book_snapshot, depth_frame, make_book_rig
from tests.unit.marketdata.hubkit import (
    book_ticker_text,
    depth_text,
    error_text,
    kline_text,
    mark_array_text,
    mark_single_text,
    reply_text,
    session_text,
)
from trader.marketdata.book_sync import book_targets
from trader.marketdata.ingest import IngestSource
from trader_domain.stream_seam import StreamFrame

random.seed(1234)
JUNK = [None, "", "abc", "0", "-1", "1e400", "1E+999999999", "NaN", "Infinity", "-0", " 1", "1 ", "0x10",
        -1, 0, 1, 2**63, 2**64, -(2**63), 1.5, 1e308, float("1e-320"), 10**40, True, False, [], {}, [[]],
        [["1", "2", "3"]], [["a", "b"]], {"x": 1}, "x" * 5000, "\u0000", "😀", "٣", "１２"]


def mutate(node, depth=0):
    if isinstance(node, dict):
        out = dict(node)
        keys = list(out)
        if keys and random.random() < 0.6:
            k = random.choice(keys)
            roll = random.random()
            if roll < 0.15:
                del out[k]
            elif roll < 0.5:
                out[k] = random.choice(JUNK)
            else:
                out[k] = mutate(out[k], depth + 1)
        if random.random() < 0.05:
            out[random.choice(["u", "U", "pu", "s", "e", "E", "T", "st", "k", "b", "a"])] = random.choice(JUNK)
        return out
    if isinstance(node, list):
        out = list(node)
        if out and random.random() < 0.5:
            i = random.randrange(len(out))
            out[i] = random.choice(JUNK) if random.random() < 0.5 else mutate(out[i], depth + 1)
        if random.random() < 0.1:
            out.append(random.choice(JUNK))
        return out
    return random.choice(JUNK) if random.random() < 0.3 else node


async def main() -> int:
    books = make_book_rig(["BTCUSDT", "BTCUSD_PERP"])
    rig = books.rig
    rig.carry(["BTCUSDT", "BTCUSD_PERP"])
    books.sync.set_targets(book_targets(rig.tracker, list(rig.tracker.watched), rig.catalog, rig.settings))
    ingest = rig.supervisor._shared.ingest  # noqa: SLF001
    ms = rig.now_ms
    templates = [
        book_ticker_text("BTCUSDT", 5000, ms),
        book_ticker_text("BTCUSDT", 5001, ms, stream="!bookTicker"),
        book_ticker_text("BTCUSD_PERP", 5002, ms, venue_tag=2),
        depth_frame("BTCUSDT", 90, 105, 80),
        depth_frame("BTCUSDT", 106, 110, 105),
        depth_text("BTCUSD_PERP", ms, first_id=10, last_id=12, prev_id=9, stream="btcusd_perp@depth@100ms"),
        mark_array_text(ms, [("BTCUSDT", 1), ("ETHUSDT", 1), ("GHOSTUSDT", 1)], stream="!markPrice@arr@1s"),
        mark_single_text("BTCUSD_PERP", ms, stream="btcusd_perp@markPrice@1s", venue_tag=2),
        kline_text("BTCUSDT", ms, closed=True),
        session_text(ms),
        reply_text(1), reply_text(2, ["btcusdt@bookTicker"]), error_text(2, "bad", 3),
    ]
    docs = [json.loads(t) for t in templates]
    source = IngestSource("fstream/public", 1, "!bookTicker", frozenset({"!bookTicker"}), rig.supervisor._shared.ingest and __import__("trader.marketdata.ingest", fromlist=["LinkCounters"]).LinkCounters())  # noqa: SLF001
    books.sync.link_live("fstream/public", 1)
    exceptions: Counter = Counter()
    first: dict = {}
    n = 0
    started = time.time()
    seq = 0
    while time.time() - started < 60:
        for _ in range(500):
            base = random.choice(docs)
            doc = mutate(base)
            if random.random() < 0.5:
                doc = mutate(doc)
            text = json.dumps(doc, separators=(",", ":"), default=str)
            if random.random() < 0.1:
                pos = random.randrange(len(text))
                text = text[:pos] + random.choice(["", "}", "{", '"', "\\", "\x00", "9" * 30]) + text[pos + 1:]
            seq += 1
            frame = StreamFrame(text, rig.clock.monotonic_ns(), rig.clock.now_utc_ns(), seq, len(text.encode("utf-8", "replace")))
            n += 1
            try:
                ingest.handle(frame, source)
            except Exception as error:  # noqa: BLE001
                key = f"{type(error).__name__}: {str(error)[:80]}"
                exceptions[key] += 1
                if key not in first:
                    first[key] = (text[:300], traceback.format_exc().splitlines()[-4:])
    print(f"frames fed: {n}; counters: {rig.supervisor._shared.ingest and source.counters}")  # noqa: SLF001
    print(f"exceptions escaping handle(): {sum(exceptions.values())}")
    for key, count in exceptions.most_common(8):
        print(f"  {count}x {key}\n     frame: {first[key][0]!r}\n     {first[key][1]}")
    print("sync counters:", books.sync.counters.desyncs, "depth_events", books.sync.counters.depth_events)
    return 1 if exceptions else 0


if __name__ == "__main__":
    sys.exit(run(main()))
