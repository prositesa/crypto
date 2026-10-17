"""Targeted reproductions at the hub level (H2 order-book adversary).

R1  a depth frame the decoder refuses (the same price twice in one event) is dropped by FrameIngest
    and nobody tells the book: the book stays SYNCED, its top is wrong, evaluate_book says FRESH,
    for as long as the depth stream is silent (LIVE: 46 s seen on a healthy quiet stream).
R2  a proactive REFRESH build loads a snapshot OLDER than the serving book (REST lagging) while no
    event was buffered: it becomes SEEDED and REPLACES the newer serving book (last_update_id goes
    back, the shown levels are the old ones) until the next depth event.
"""

import json
import sys
from decimal import Decimal as D

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/.cache/review/h2-ob/adv")
import _boot  # noqa: E402,F401
from tests.unit.marketdata.bookkit import BTC, PUBLIC, make_sync_world, ok, single_world, snapshot  # noqa: E402
from trader.adapters.binance.parse_stream import BinanceStreamDecoder  # noqa: E402
from trader.marketdata.ingest import FrameIngest, IngestSource, LinkCounters  # noqa: E402
from trader.marketdata.settings import MarketSettings  # noqa: E402,F401
from trader_domain.clock import NS_PER_S  # noqa: E402
from trader_domain.market_quality import BookPolicy, evaluate_book  # noqa: E402
from trader_domain.stream_seam import StreamFrame  # noqa: E402

E_MS = 1_791_600_000_000


def depth(first, last, prev, bids=(), asks=()):
    data = {"e": "depthUpdate", "E": E_MS, "T": E_MS - 1, "s": BTC, "U": first, "u": last,
            "pu": prev, "b": [[str(p), str(q)] for p, q in bids],
            "a": [[str(p), str(q)] for p, q in asks], "st": 1}
    return json.dumps({"stream": "btcusdt@depth@100ms", "data": data})


def ticker(uid, bid, bq, ask, aq):
    data = {"e": "bookTicker", "u": uid, "s": BTC, "b": str(bid), "B": str(bq), "a": str(ask),
            "A": str(aq), "T": E_MS, "E": E_MS, "st": 1}
    return json.dumps({"stream": "btcusdt@bookTicker", "data": data})


class Wire:
    def __init__(self, sw):
        self.sw = sw
        self.counters = LinkCounters()
        self.src = IngestSource(PUBLIC, 1, "!bookTicker", frozenset({"!bookTicker"}), self.counters)
        self.ingest = FrameIngest(BinanceStreamDecoder(), sw.world.store, depth_sink=sw.sync.on_depth,
                                  book_top_sink=sw.sync.on_book_top,
                                  sink_failure=lambda k, s: sw.sync.on_sink_failure(k, s))
        self.seq = 0

    def send(self, text):
        self.seq += 1
        frame = StreamFrame(text, self.sw.now, self.sw.world.clock.now_utc_ns(), self.seq,
                            len(text.encode("utf-8")))
        return self.ingest.handle(frame, self.src)


def verdict(sw, symbol=BTC):
    facts = sw.sync.facts(symbol, sw.now)
    policy = BookPolicy(max_resyncs_per_hour=sw.settings.book_max_resyncs_per_hour,
                        verify_max_age_s=sw.settings.book_verify_max_age_s)
    v = evaluate_book(facts, policy, sw.now)
    return v.state.value, tuple(r.value for r in v.reasons)


def r1():
    print("R1: a malformed depth frame is dropped and the book is not told")
    sw = single_world()
    wire = Wire(sw)
    sync = sw.sync
    sync.link_live(PUBLIC, 1)
    wire.send(depth(90, 105, 80))  # straddles the snapshot id 100
    req = [r for r in sync.poll(sw.now) if r.symbol == BTC][0]
    sync.snapshot_arrived(req, ok(snapshot(100)))
    book = sync._active_entry(BTC).reported()  # noqa: SLF001
    print("  after join:", book.state.value, book.last_update_id, book.top())
    # a healthy event and its ticker: the top check matches
    wire.send(ticker(110, 100, 1, 101, 1))
    wire.send(depth(106, 110, 105, bids=[(D(96), D(2))]))
    wire.send(ticker(111, 100, 1, 101, 1))
    print("  top check:", sync._active_entry(BTC).topcheck.counters)  # noqa: SLF001
    # the exchange moves the best bid: the ticker arrives, the depth frame is malformed
    sw.advance(0.05)
    print("  ticker u=120 says best bid 100.5 x 3:", wire.send(ticker(120, D("100.5"), 3, 101, 1)).kind)
    bad = depth(120, 121, 110, bids=[(D("100.5"), D(3)), (D("100.5"), D(3))])
    print("  depth u=121 (same price twice):", wire.send(bad).kind, "malformed counted:",
          wire.counters.malformed)
    for wait in (1, 10, 46):
        sw.advance(wait - (0 if wait == 1 else 0))
        book = sync._active_entry(BTC).reported()  # noqa: SLF001
        top = book.top()
        view = sw.world.store.book_view(BTC, 5)
        print(f"  +{wait:>2}s  state={book.state.value} last_id={book.last_update_id} "
              f"book best bid={top.bid}x{top.bid_quantity} (exchange: 100.5x3) "
              f"store view best bid={view.bids[0] if view else None} verdict={verdict(sw)}")
    # what finally notices it: the next depth event of the stream
    wire.send(depth(130, 131, 121, asks=[(D(105), D(2))]))
    book = sync._active_entry(BTC).reported()  # noqa: SLF001
    print("  next depth event (pu=121):", book.state.value, sync.counters.desyncs)


def r2():
    print("R2: a REFRESH build seeded from a lagging snapshot replaces a newer serving book")
    sw = make_sync_world(targets=[(BTC, __import__("trader_domain.contract_family", fromlist=["x"]).ContractVenue.USD_M, PUBLIC)],
                         book_snapshot_limit=10)
    sync = sw.sync
    bids10 = tuple((D(100 - i), D(1)) for i in range(10))
    asks10 = tuple((D(101 + i), D(1)) for i in range(10))
    sync.link_live(PUBLIC, 1)
    sw.feed(BTC, 90, 105, 80)
    req = [r for r in sync.poll(sw.now) if r.symbol == BTC][0]
    sync.snapshot_arrived(req, ok(snapshot(100, bids=bids10, asks=asks10, limit=10)))
    serving = sync._active_entry(BTC).reported()  # noqa: SLF001
    print("  serving:", serving.state.value, serving.last_update_id, "bids", len(serving.view(None).bids))
    # the market removes five bids inside the known range: the censored bid side erodes to 5 < 2*3
    sw.feed(BTC, 106, 110, 105, bids=[(D(95 - i), D(0)) for i in range(5)])
    sw.feed(BTC, 111, 115, 110, bids=[(D(100), D(7))])
    print("  serving after erosion:", serving.state.value, serving.last_update_id,
          "bids", len(serving.view(None).bids), "best", serving.top().bid, serving.top().bid_quantity)
    sw.advance(1.1)
    sync.poll(sw.now)  # erosion check starts a REFRESH build
    entry = sync._active_entry(BTC)  # noqa: SLF001
    print("  refresh build started:", entry.build is not None and entry.build.purpose.value)
    # the symbol is quiet: no event; after 5 s the build asks for its snapshot
    req2 = None
    for _ in range(40):
        sw.advance(0.25)
        found = [r for r in sync.poll(sw.now) if r.symbol == BTC]
        if found:
            req2 = found[0]
            break
    print("  refresh request issued:", req2 is not None)
    # the REST answer lags the stream: the state at id 100 (before the five removals and the 7)
    sync.snapshot_arrived(req2, ok(snapshot(100, bids=bids10, asks=asks10, limit=10)))
    book = sync._active_entry(BTC).reported()  # noqa: SLF001
    top = book.top()
    print(f"  serving now: {book.state.value} last_id={book.last_update_id} (was 115) "
          f"best bid={top.bid}x{top.bid_quantity} (exchange: 100x7) bids={len(book.view(None).bids)} "
          f"verdict={verdict(sw)} same object as before: {book is serving}")
    sw.advance(20)
    print("  +20 s quiet:", book.state.value, verdict(sw))
    sw.feed(BTC, 116, 117, 115, asks=[(D(110), D(3))])
    print("  next event (pu=115):", book.state.value, sync.counters.desyncs)


def r1b():
    print("R1b: every depth frame is refused (a wire change: a third field in each level)")
    sw = single_world()
    wire = Wire(sw)
    sync = sw.sync
    sync.link_live(PUBLIC, 1)
    req = None
    for _ in range(40):  # no event ever reaches the book: the quiet seed time asks anyway
        sw.advance(0.25)
        found = [r for r in sync.poll(sw.now) if r.symbol == BTC]
        if found:
            req = found[0]
            break
    sync.snapshot_arrived(req, ok(snapshot(100)))
    uid = 101
    for second in range(1, 181):
        for _ in range(10):  # ten depth frames a second, each with [price, qty, count] levels
            text = depth(uid, uid + 3, uid - 1, bids=[(D(100), D(second))])
            text = text.replace('["100", "' + str(second) + '"]', '["100", "' + str(second) + '", "7"]')
            wire.send(text)
            wire.send(ticker(uid + 3, 100, second, 101, 1))
            uid += 4
            sw.advance(0.1)
        sync.poll(sw.now)
        if second in (1, 30, 120, 179, 180):
            book = sync._active_entry(BTC).reported()  # noqa: SLF001
            top = book.top()
            print(f"  +{second:>3}s state={book.state.value} last_id={book.last_update_id} "
                  f"book bid qty={top.bid_quantity} (exchange: {second}) verdict={verdict(sw)} "
                  f"malformed={wire.counters.malformed} desyncs={sync.counters.desyncs}")


if __name__ == "__main__":
    r1()
    print()
    r1b()
    print()
    r2()
