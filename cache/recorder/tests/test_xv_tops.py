"""Offline tests of xv_tops.py (RC-KR4): fakes for the four venues (frames in the shapes captured live on
2026-10-15/16: .cache/mv-design/fixtures/{bybit,okx}, .cache/kr-design/kraken-api/fixtures), a Kraken book seq gap
leading to a resubscribe, the 100 ms conflation, gap rows, the start price check of the name table, the flock,
the gzip of finished days and the 90-day prune. No network: websockets.connect and the REST fetch are fakes."""

import asyncio
import contextlib
import datetime as dt
import gzip
import json
import logging
import os
import random
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "stub"))  # the websockets stand-in
sys.path.insert(0, str(HERE.parent))
import xv_tops as xv  # noqa: E402

xv.log.addHandler(logging.NullHandler())  # quiet unless a test asks with assertLogs

MS = 1_000_000  # ns per ms
T0 = 1_792_105_644_350 * MS  # 2026-10-15T23:07:24.350Z, the Bybit capture


def ms(text):
    return int(dt.datetime.fromisoformat(text).replace(tzinfo=dt.UTC).timestamp() * 1000)


class FakeFiles:
    """The DayFile interface, in memory; ``clock`` is read at each write (the time the row left the sink)."""

    def __init__(self, clock=None):
        self.lines, self.at, self.written_when = [], [], []
        self.clock = clock if clock is not None else [0]
        self.syncs = 0
        self.closed = False

    def write(self, line, at_ms):
        self.lines.append(json.loads(line))
        self.at.append(at_ms)
        self.written_when.append(self.clock[0])

    def sync(self, force=False):
        self.syncs += 1

    def close(self):
        self.closed = True


def top(bid, ask, bq="1", aq="2"):
    return (bid, ask, bq, aq)


# ---------------------------------------------------------------------------------------------------------------
# Frames of the four venues, in the live shapes
# ---------------------------------------------------------------------------------------------------------------

def binance_frame(symbol, bid, ask, bq="6.401", aq="5.654", t=1792105642998, u=1):
    return {"stream": f"{symbol.lower()}@bookTicker",
            "data": {"e": "bookTicker", "u": u, "s": symbol, "b": bid, "B": bq, "a": ask, "A": aq, "T": t, "E": t + 1}}


def bybit_frame(symbol, bid, ask, bq="3.249", aq="11.858", ts=1792105642999, u=126041820):
    return {"topic": f"orderbook.1.{symbol}", "ts": ts, "type": "snapshot",
            "data": {"s": symbol, "b": [[bid, bq]], "a": [[ask, aq]], "u": u, "seq": 826695181092}, "cts": ts - 1}


def okx_frame(inst, bid, ask, bq="2824.94", aq="20.64", ts="1792105733401"):
    return {"arg": {"channel": "bbo-tbt", "instId": inst},
            "data": [{"asks": [[ask, aq, "0", "7"]], "bids": [[bid, bq, "0", "84"]], "ts": ts, "seqId": 346454241601}]}


# The first frames of the live PF_SOLUSD book session (ws_errors_and_book_sol.json), the snapshot cut to 5 levels.
SOL_SNAPSHOT = {
    "feed": "book_snapshot", "product_id": "PF_SOLUSD", "timestamp": 1792123260709, "seq": 9609382, "tickSize": None,
    "bids": [{"price": 105.05, "qty": 3.57}, {"price": 105.04, "qty": 10.0}, {"price": 105.03, "qty": 124.33},
             {"price": 105.02, "qty": 33.48}, {"price": 105.01, "qty": 56.3}],
    "asks": [{"price": 105.06, "qty": 16.5}, {"price": 105.07, "qty": 21.99}, {"price": 105.08, "qty": 22.7},
             {"price": 105.09, "qty": 58.28}, {"price": 105.1, "qty": 52.22}],
}


def kraken_delta(seq, side, price, qty, product="PF_SOLUSD", ts=1792123260808):
    return {"feed": "book", "product_id": product, "side": side, "seq": seq, "price": price, "qty": qty, "timestamp": ts}


SOL_DELTAS = [  # the live deltas 9609383..9609387 that follow the snapshot
    kraken_delta(9609383, "buy", 105.05, 0.0),
    kraken_delta(9609384, "buy", 105.04, 13.57, ts=1792123260811),
    kraken_delta(9609385, "buy", 105.04, 3.57, ts=1792123260813),
    kraken_delta(9609386, "buy", 104.36, 3454.63, ts=1792123260821),
    kraken_delta(9609387, "buy", 104.46, 14087.33, ts=1792123260821),
]


# ---------------------------------------------------------------------------------------------------------------
# Name table and start check
# ---------------------------------------------------------------------------------------------------------------

# Bids of the four venues on 2026-10-16 (.cache/kr-design/integration/live/snap_*.json); asks a tick above.
LIVE_BIDS = {
    "BTC": (81939.5, 81934.5, 81934.8, 81871), "ETH": (2434.19, 2434.31, 2434.18, 2432.1),
    "ZEC": (1203.42, 1204.05, 1203.99, 1202.05), "SOL": (104.99, 105.0, 105.0, 104.91),
    "XRP": (1.3312, 1.3315, 1.3316, 1.3303), "NEAR": (5.198, 5.2, 5.201, 5.1925),
    "HYPE": (80.904, 80.891, 80.919, 80.858), "DOGE": (0.08147, 0.08147, 0.08147, 0.08142),
    "STRK": (0.08506, 0.08506, 0.0851, 0.08509), "LINK": (12.41, 12.411, 12.413, 12.402),
    "BNB": (728.13, 727.43, 727.4, 726.95), "TAO": (283.01, 283.1, 283.1, 282.65),
    "ADA": (0.2286, 0.2287, 0.2287, 0.22861),
}


def live_mids():
    return {venue: {xv.NAME_TABLE[coin][venue]: bids[i] for coin, bids in LIVE_BIDS.items()}
            for i, venue in enumerate(xv.VENUES)}


class NameTableTests(unittest.TestCase):
    def test_thirteen_kraken_floor_coins_on_four_venues(self):
        self.assertEqual(list(xv.NAME_TABLE), ["BTC", "ETH", "ZEC", "SOL", "XRP", "NEAR", "HYPE", "DOGE", "STRK",
                                               "LINK", "BNB", "TAO", "ADA"])
        grammar = {"binance": r"[A-Z0-9]+USDT", "bybit": r"[A-Z0-9]+USDT", "okx": r"[A-Z0-9]+-USDT-SWAP",
                   "kraken": r"PF_[A-Z0-9]{1,30}USD"}
        for coin, names in xv.NAME_TABLE.items():
            self.assertEqual(tuple(names), xv.VENUES)
            for venue, symbol in names.items():
                self.assertRegex(symbol, f"^{grammar[venue]}$")
        self.assertEqual(xv.NAME_TABLE["BTC"]["kraken"], "PF_XBTUSD")  # the only stem that is not the coin
        for venue in xv.VENUES:
            self.assertEqual(len({names[venue] for names in xv.NAME_TABLE.values()}), 13)
        self.assertEqual(xv.MULTIPLIERS, {})  # no 1000x unit among the 13 today

    def test_endpoints(self):
        self.assertEqual(xv.OKX_WS, "wss://ws.okx.com:443/ws/v5/public")
        self.assertNotIn("8443", xv.OKX_WS)
        self.assertEqual(xv.BYBIT_WS, "wss://stream.bybit.com/v5/public/linear")
        self.assertEqual(xv.KRAKEN_WS, "wss://futures.kraken.com/ws/v1")
        self.assertTrue(xv.BINANCE_WS.startswith("wss://fstream.binance.com/public/"))  # bookTicker's route
        self.assertEqual((xv.TOP_EVERY_NS, xv.KEEP_DAYS, xv.LOCK_NAME, xv.FOLDER), (100 * MS, 90, ".xv.lock", "xv"))


class PriceCheckTests(unittest.TestCase):
    def judge(self, venue, mids):
        return xv.judge(venue, mids[venue], {v: m for v, m in mids.items() if v != venue})

    def test_every_live_name_passes(self):
        mids = live_mids()
        for venue in xv.VENUES:
            accepted, problems = self.judge(venue, mids)
            self.assertEqual(problems, [])
            self.assertEqual(accepted, [names[venue] for names in xv.NAME_TABLE.values()])

    def test_kraken_usd_against_usdt_is_inside_two_percent(self):
        mids = live_mids()  # Kraken quotes USD and is about 0.1 % under the USDT venues
        self.assertIn("PF_XBTUSD", self.judge("kraken", mids)[0])

    def test_a_missing_1000x_unit_is_refused_and_the_multiplier_fixes_it(self):
        mids = live_mids()
        mids["binance"]["BTCUSDT"] *= 1000
        with self.assertLogs("xv", "ERROR") as logs:
            accepted, problems = self.judge("binance", mids)
        self.assertNotIn("BTCUSDT", accepted)
        self.assertEqual(len(accepted), 12)
        self.assertIn("BTCUSDT: price ratio 1000", problems[0])
        self.assertIn("not recorded until the next start", logs.output[0])
        for venue in ("bybit", "okx", "kraken"):  # one wrong venue does not move the others' reference (median)
            self.assertIn(xv.NAME_TABLE["BTC"][venue], self.judge(venue, mids)[0])
        with mock.patch.dict(xv.MULTIPLIERS, {("binance", "BTCUSDT"): 1000}):
            self.assertIn("BTCUSDT", self.judge("binance", mids)[0])
            self.assertIn("BTC-USDT-SWAP", self.judge("okx", mids)[0])  # the reference side is divided too

    def test_two_percent_bound(self):
        mids = live_mids()
        ref = 1.3315  # the median of the other venues for XRP when Kraken is judged... set them equal
        for venue in ("binance", "bybit", "okx"):
            mids[venue]["XRP" + ("-USDT-SWAP" if venue == "okx" else "USDT")] = ref
        mids["kraken"]["PF_XRPUSD"] = ref * 1.019
        self.assertIn("PF_XRPUSD", self.judge("kraken", mids)[0])
        mids["kraken"]["PF_XRPUSD"] = ref * 0.979
        with self.assertLogs("xv", "ERROR"):
            self.assertNotIn("PF_XRPUSD", self.judge("kraken", mids)[0])

    def test_unlisted_name_and_no_reference(self):
        mids = live_mids()
        del mids["okx"]["TAO-USDT-SWAP"]
        with self.assertLogs("xv", "ERROR"):
            accepted, problems = self.judge("okx", mids)
        self.assertNotIn("TAO-USDT-SWAP", accepted)
        self.assertIn("not listed", problems[0])
        only_binance = {"binance": mids["binance"], "okx": mids["okx"]}
        del only_binance["okx"]["ADA-USDT-SWAP"]
        with self.assertLogs("xv", "ERROR"):
            accepted, problems = xv.judge("binance", only_binance["binance"], {"okx": only_binance["okx"]})
        self.assertTrue(any("ADAUSDT: no price of ADA on another venue" in p for p in problems))

    def test_reference_bodies_of_the_four_venues(self):
        self.assertEqual(xv.reference_mids("binance", [
            {"symbol": "BTCUSDT", "bidPrice": "81939.50", "bidQty": "1", "askPrice": "81939.60", "askQty": "2"},
            {"symbol": "OLDUSDT_230331", "bidPrice": "0", "askPrice": "0"}]), {"BTCUSDT": 81939.55})
        self.assertEqual(xv.reference_mids("bybit", {"retCode": 0, "retMsg": "OK", "result": {"category": "linear", "list": [
            {"symbol": "BTCUSDT", "bid1Price": "81934.5", "ask1Price": "81934.6"},
            {"symbol": "PRELAUNCHUSDT", "bid1Price": "", "ask1Price": ""}]}}), {"BTCUSDT": 81934.55})
        self.assertEqual(xv.reference_mids("okx", {"code": "0", "msg": "", "data": [
            {"instId": "BTC-USDT-SWAP", "bidPx": "81934.8", "askPx": "81934.9"}]}), {"BTC-USDT-SWAP": 81934.85})
        self.assertEqual(xv.reference_mids("kraken", {"result": "success", "serverTime": "2026-10-16T03:51:10.024Z",
                                                      "tickers": [{"symbol": "PF_XBTUSD", "bid": 81871, "ask": 81872},
                                                                  {"symbol": "FI_XBTUSD_261030", "bid": None}]}),
                         {"PF_XBTUSD": 81871.5})
        for venue, body in (("bybit", {"retCode": 10001, "retMsg": "Illegal category", "result": {}}),
                            ("okx", {"code": "51000", "msg": "bad"}),
                            ("kraken", {"result": "error", "error": "apiLimitExceeded"}),
                            ("binance", {"code": -1003})):
            with self.subTest(venue=venue), self.assertRaises(ValueError):
                xv.reference_mids(venue, body)


class NameCheckTests(unittest.TestCase):
    def run_check(self, fetch, venues=xv.VENUES):
        async def scenario():
            check = xv.NameCheck(fetch)
            stop = asyncio.Event()
            return [await check.accepted(v, stop) for v in venues]
        with mock.patch.object(xv, "CHECK_RETRY_S", 0.0):
            return asyncio.run(asyncio.wait_for(scenario(), 10))

    def test_four_gets_in_all_and_every_venue_gets_its_names(self):
        calls = []
        mids = live_mids()

        def fetch(venue):
            calls.append(venue)
            return mids[venue]

        result = self.run_check(fetch)
        self.assertEqual(sorted(calls), sorted(xv.VENUES))
        self.assertEqual(result[3][0], "PF_XBTUSD")
        self.assertEqual([len(r) for r in result], [13, 13, 13, 13])

    def test_a_venue_waits_until_its_own_snapshot_arrives(self):
        calls = []
        mids = live_mids()

        def fetch(venue):
            calls.append(venue)
            if venue == "kraken" and calls.count("kraken") < 3:
                raise OSError("HTTP 503")
            return mids[venue]

        with self.assertLogs("xv", "WARNING") as logs:
            result = self.run_check(fetch, venues=("kraken",))
        self.assertEqual(len(result[0]), 13)
        self.assertEqual(calls.count("kraken"), 3)
        self.assertEqual(sorted(set(calls)), sorted(xv.VENUES))
        self.assertTrue(any("retry" in line for line in logs.output))

    def test_a_failed_snapshot_of_another_venue_is_not_needed_when_one_other_answers(self):
        mids = live_mids()

        def fetch(venue):
            if venue in ("bybit", "okx"):
                raise OSError("timed out")
            return mids[venue]

        with self.assertLogs("xv", "WARNING"):
            result = self.run_check(fetch, venues=("binance",))
        self.assertEqual(len(result[0]), 13)


# ---------------------------------------------------------------------------------------------------------------
# Feeds
# ---------------------------------------------------------------------------------------------------------------

class FeedTests(unittest.TestCase):
    def setUp(self):
        self.files = FakeFiles()
        self.sink = xv.Sink(self.files)

    def tops(self):
        return [(r["venue"], r["symbol"], r["bid"], r["ask"], r["bid_qty"], r["ask_qty"], r["exchange_ts"])
                for r in self.files.lines if "bid" in r]

    def test_binance_book_ticker_on_the_public_route(self):
        feed = xv.BinanceFeed(["ETHUSDT", "BTCUSDT"])
        self.assertEqual(feed.url, "wss://fstream.binance.com/public/stream?streams=btcusdt@bookTicker/ethusdt@bookTicker")
        self.assertEqual(feed.subscribe_messages(), [])
        feed.handle(binance_frame("BTCUSDT", "82784.30", "82784.40"), T0, self.sink)
        feed.handle(binance_frame("SOLUSDT", "1", "2"), T0 + 200 * MS, self.sink)  # not ours
        feed.handle({"result": None, "id": 1}, T0 + 300 * MS, self.sink)
        self.assertEqual(self.tops(), [("binance", "BTCUSDT", "82784.30", "82784.40", "6.401", "5.654", 1792105642998)])
        self.assertEqual(self.files.lines[0]["rt_ns"], T0)

    def test_bybit_level_one_snapshots_and_subscribe_chunks(self):
        symbols = [n["bybit"] for n in xv.NAME_TABLE.values()]
        feed = xv.BybitFeed(symbols)
        messages = [json.loads(m) for m in feed.subscribe_messages()]
        self.assertEqual([len(m["args"]) for m in messages], [10, 3])
        self.assertEqual({a for m in messages for a in m["args"]}, {f"orderbook.1.{s}" for s in symbols})
        self.assertTrue(all(m["op"] == "subscribe" for m in messages))
        self.assertEqual((feed.ping_text, feed.ping_every_s), ('{"op":"ping"}', 20.0))
        feed.handle(bybit_frame("BTCUSDT", "82259.2", "82259.3"), T0, self.sink)
        feed.handle(bybit_frame("BTCUSDT", "82259.2", "82259.3", aq="11.859"), T0 + 150 * MS, self.sink)
        feed.handle({"topic": "orderbook.1.BTCUSDT", "ts": 1, "type": "delta",
                     "data": {"s": "BTCUSDT", "b": [["82259.2", "0"], ["82259.1", "4"]], "a": []}}, T0 + 300 * MS, self.sink)
        self.assertEqual(self.tops(), [
            ("bybit", "BTCUSDT", "82259.2", "82259.3", "3.249", "11.858", 1792105642998),
            ("bybit", "BTCUSDT", "82259.2", "82259.3", "3.249", "11.859", 1792105642998),
            ("bybit", "BTCUSDT", "82259.1", "82259.3", "4", "11.859", 1),
        ])
        with self.assertLogs("xv", "WARNING"):
            feed.handle({"success": False, "ret_msg": "error:handler not found,topic:x", "op": "subscribe"}, T0, self.sink)
        feed.handle({"success": True, "ret_msg": "pong", "op": "ping"}, T0, self.sink)
        self.assertEqual(len(self.tops()), 3)

    def test_okx_bbo_tbt(self):
        feed = xv.OkxFeed(["BTC-USDT-SWAP", "ETH-USDT-SWAP"])
        self.assertEqual(json.loads(feed.subscribe_messages()[0]), {"id": "xv1", "op": "subscribe", "args": [
            {"channel": "bbo-tbt", "instId": "BTC-USDT-SWAP"}, {"channel": "bbo-tbt", "instId": "ETH-USDT-SWAP"}]})
        self.assertEqual((feed.ping_text, feed.ping_every_s), ("ping", 25.0))
        self.assertIsNone(xv.decode("pong"))
        feed.handle({"id": "xv1", "event": "subscribe", "arg": {"channel": "bbo-tbt", "instId": "BTC-USDT-SWAP"}},
                    T0, self.sink)
        feed.handle(okx_frame("BTC-USDT-SWAP", "82243.1", "82243.2"), T0, self.sink)
        self.assertEqual(self.tops(), [("okx", "BTC-USDT-SWAP", "82243.1", "82243.2", "2824.94", "20.64", 1792105733401)])
        with self.assertLogs("xv", "WARNING"):
            feed.handle({"event": "error", "code": "60018", "msg": "Subscribe failed"}, T0, self.sink)

    def test_kraken_subscriptions(self):
        feed = xv.KrakenFeed(["PF_XBTUSD", "PF_ETHUSD"])
        self.assertEqual([json.loads(m) for m in feed.subscribe_messages()], [
            {"event": "subscribe", "feed": "heartbeat"},
            {"event": "subscribe", "feed": "book", "product_ids": ["PF_ETHUSD", "PF_XBTUSD"]},
            {"event": "subscribe", "feed": "ticker", "product_ids": ["PF_USDTUSD"]},
        ])

    def test_kraken_local_book_gives_the_top_and_writes_only_on_a_top_change(self):
        feed = xv.KrakenFeed(["PF_SOLUSD"])
        sink = xv.Sink(self.files, top_every_ns=0)  # every change is a row here; conflation is tested apart
        feed.handle(SOL_SNAPSHOT, T0, sink)
        for i, delta in enumerate(SOL_DELTAS):
            self.assertEqual(feed.handle(delta, T0 + (i + 1) * MS, sink), [])
        feed.handle(kraken_delta(9609388, "sell", 105.63, 44.21), T0 + 10 * MS, sink)  # deep in the book: no row
        feed.handle(kraken_delta(9609389, "sell", 105.06, 0.0), T0 + 11 * MS, sink)  # the best ask leaves
        self.assertEqual(self.tops(), [
            ("kraken", "PF_SOLUSD", "105.05", "105.06", "3.57", "16.5", 1792123260709),
            ("kraken", "PF_SOLUSD", "105.04", "105.06", "10.0", "16.5", 1792123260808),  # 105.05 deleted
            ("kraken", "PF_SOLUSD", "105.04", "105.06", "13.57", "16.5", 1792123260811),
            ("kraken", "PF_SOLUSD", "105.04", "105.06", "3.57", "16.5", 1792123260813),
            ("kraken", "PF_SOLUSD", "105.04", "105.07", "3.57", "21.99", 1792123260808),
        ])
        book = feed.books["PF_SOLUSD"]
        self.assertEqual((book.seq, book.best_bid, book.best_ask, book.bids[104.36]), (9609389, 105.04, 105.07, 3454.63))

    def test_a_book_seq_gap_resubscribes_that_product_and_writes_a_gap_row(self):
        feed = xv.KrakenFeed(["PF_SOLUSD", "PF_XBTUSD"], clock=lambda: 100.0)
        files = self.files
        sink = xv.Sink(files, top_every_ns=0)
        btc = dict(SOL_SNAPSHOT, product_id="PF_XBTUSD", seq=500, bids=[{"price": 82037.0, "qty": 1.0}],
                   asks=[{"price": 82038.0, "qty": 2.0}])
        feed.handle(btc, T0, sink)
        feed.handle(SOL_SNAPSHOT, T0 + 1 * MS, sink)
        feed.handle(SOL_DELTAS[0], T0 + 2 * MS, sink)
        # the live session's last frame jumped from 9609421 to 9610355; here from 9609383 to 9609390
        out = feed.handle(kraken_delta(9609390, "buy", 105.01, 454.51), T0 + 3 * MS, sink)
        self.assertEqual([json.loads(m) for m in out], [
            {"event": "unsubscribe", "feed": "book", "product_ids": ["PF_SOLUSD"]},
            {"event": "subscribe", "feed": "book", "product_ids": ["PF_SOLUSD"]},
        ])
        self.assertNotIn("PF_SOLUSD", feed.books)
        self.assertIn("PF_XBTUSD", feed.books)  # the other book is untouched
        self.assertEqual(feed.resyncs, 1)
        # deltas of the old subscription before the new snapshot are ignored
        self.assertEqual(feed.handle(kraken_delta(9609391, "buy", 105.0, 1.0), T0 + 4 * MS, sink), [])
        feed.handle(kraken_delta(501, "sell", 82038.0, 3.0, product="PF_XBTUSD"), T0 + 5 * MS, sink)
        snapshot = dict(SOL_SNAPSHOT, seq=9610400, timestamp=1792123272321)
        feed.handle(snapshot, T0 + 6 * MS, sink)
        feed.handle(kraken_delta(9610401, "buy", 105.05, 9.0), T0 + 7 * MS, sink)
        kinds = [("gap" if "gap" in r else r["symbol"]) for r in files.lines]
        self.assertEqual(kinds, ["PF_XBTUSD", "PF_SOLUSD", "PF_SOLUSD", "PF_XBTUSD", "gap", "PF_SOLUSD", "PF_SOLUSD"])
        gap = files.lines[4]
        self.assertEqual(gap, {"gap": "kraken", "symbol": "PF_SOLUSD", "from": (T0 + 2 * MS) // MS,
                               "to": (T0 + 6 * MS) // MS, "why": "seq", "rt_ns": T0 + 6 * MS})
        # the first top after the gap is written although it equals the last one before it (105.04 / 105.06)
        self.assertEqual((files.lines[2]["bid"], files.lines[5]["bid"]), ("105.04", "105.05"))
        self.assertEqual(files.lines[5]["exchange_ts"], 1792123272321)
        self.assertEqual(feed.resyncing, {})

    def test_a_repeated_frame_is_ignored_and_a_late_snapshot_reconnects(self):
        clock = [100.0]
        feed = xv.KrakenFeed(["PF_SOLUSD"], clock=lambda: clock[0])
        feed.handle(SOL_SNAPSHOT, T0, self.sink)
        feed.handle(SOL_DELTAS[0], T0, self.sink)
        self.assertEqual(feed.handle(SOL_DELTAS[0], T0, self.sink), [])
        self.assertEqual((feed.stale, feed.resyncs), (1, 0))
        with self.assertLogs("xv", "WARNING"):
            self.assertEqual(len(feed.handle(kraken_delta(9609383 + 5, "buy", 1.0, 1.0), T0, self.sink)), 2)
        clock[0] += xv.RESYNC_TIMEOUT_S - 1
        feed.handle({"feed": "heartbeat", "time": 1792122985816}, T0, self.sink)
        clock[0] += 2
        with self.assertRaises(xv.StreamStale):
            feed.handle({"feed": "heartbeat", "time": 1792122985816}, T0, self.sink)
        feed.reset()
        self.assertEqual((feed.books, feed.resyncing), ({}, {}))

    def test_a_malformed_delta_resyncs_and_a_malformed_snapshot_raises(self):
        feed = xv.KrakenFeed(["PF_SOLUSD"])
        feed.handle(SOL_SNAPSHOT, T0, self.sink)
        with self.assertLogs("xv", "WARNING"):
            out = feed.handle(dict(SOL_DELTAS[0], side="both"), T0, self.sink)
        self.assertEqual(len(out), 2)
        with self.assertRaises(ValueError):
            feed.handle(dict(SOL_SNAPSHOT, seq="9609382"), T0, self.sink)

    def test_kraken_usdt_index_at_most_once_a_second(self):
        feed = xv.KrakenFeed(["PF_SOLUSD"])
        ticker = {"feed": "ticker", "product_id": "PF_USDTUSD", "index": 0.99863, "time": 1792122978712}
        feed.handle(ticker, T0, self.sink)
        feed.handle(dict(ticker, index=0.99864), T0 + 400 * MS, self.sink)
        feed.handle(dict(ticker, index=0.99865), T0 + 800 * MS, self.sink)
        self.sink.flush(T0 + 900 * MS)
        self.sink.flush(T0 + 1000 * MS)
        feed.handle(dict(ticker, product_id="PF_XBTUSD", index=82088.21), T0, self.sink)  # another ticker: ignored
        self.assertEqual([(r["index"], r["rt_ns"]) for r in self.files.lines],
                         [("0.99863", T0), ("0.99865", T0 + 800 * MS)])
        self.assertEqual(self.files.lines[0], {"venue": "kraken", "symbol": "PF_USDTUSD", "index": "0.99863",
                                               "exchange_ts": 1792122978712, "rt_ns": T0})

    def test_kraken_alert_is_logged(self):
        feed = xv.KrakenFeed(["PF_SOLUSD"])
        with self.assertLogs("xv", "WARNING") as logs:
            feed.handle({"event": "alert", "message": "Couldn't subscribe to invalid product `PF_NOSUCHUSD`"}, T0, self.sink)
            feed.handle({"event": "error", "message": "Invalid product id"}, T0, self.sink)  # the documented name
        self.assertIn("PF_NOSUCHUSD", logs.output[0])
        self.assertIn("kraken: error: Invalid product id", logs.output[1])


# ---------------------------------------------------------------------------------------------------------------
# Conflation and gap rows
# ---------------------------------------------------------------------------------------------------------------

class ConflationTests(unittest.TestCase):
    def setUp(self):
        self.clock = [0]
        self.files = FakeFiles(self.clock)
        self.sink = xv.Sink(self.files)

    def offer(self, at_ms, state, symbol="BTCUSDT", venue="binance"):
        self.clock[0] = T0 + at_ms * MS
        self.sink.top(venue, symbol, state, 1, T0 + at_ms * MS)

    def flush(self, at_ms):
        self.clock[0] = T0 + at_ms * MS
        self.sink.flush(T0 + at_ms * MS)

    def rows(self):
        return [((r["rt_ns"] - T0) // MS, r.get("bid", "gap")) for r in self.files.lines]

    def test_first_change_at_once_then_one_merged_row_per_100_ms(self):
        self.offer(0, top("1", "2"))
        self.offer(30, top("1.1", "2"))
        self.offer(60, top("1.2", "2"))
        self.flush(90)
        self.assertEqual(self.rows(), [(0, "1")])
        self.flush(100)
        self.assertEqual(self.rows(), [(0, "1"), (60, "1.2")])  # the latest state, with its own receive time
        self.offer(150, top("1.3", "2"))
        self.flush(199)
        self.assertEqual(len(self.rows()), 2)
        self.flush(200)
        self.offer(320, top("1.4", "2"))  # more than 100 ms after the last write: at once
        self.assertEqual(self.rows(), [(0, "1"), (60, "1.2"), (150, "1.3"), (320, "1.4")])

    def test_only_changes_are_written(self):
        self.offer(0, top("1", "2"))
        self.offer(500, top("1", "2"))
        self.offer(600, top("1", "2", aq="3"))  # a size change is a change
        self.offer(650, top("1", "2", aq="4"))
        self.offer(680, top("1", "2", aq="3"))  # back to what is on disk inside the window: nothing to write
        self.flush(800)
        self.assertEqual([(t, r["ask_qty"]) for (t, _), r in zip(self.rows(), self.files.lines)], [(0, "2"), (600, "3")])

    def test_symbols_and_venues_are_conflated_apart(self):
        self.offer(0, top("1", "2"))
        self.offer(10, top("5", "6"), symbol="ETHUSDT")
        self.offer(20, top("1", "2"), venue="bybit")
        self.offer(30, top("1.5", "2"))
        self.assertEqual([(r["venue"], r["symbol"]) for r in self.files.lines],
                         [("binance", "BTCUSDT"), ("binance", "ETHUSDT"), ("bybit", "BTCUSDT")])

    def test_never_more_than_one_row_per_100_ms_per_key(self):
        rng = random.Random(7)
        offered = {}
        at = 0
        for _ in range(5000):
            at += rng.choice((1, 2, 5, 13, 40, 90, 140))
            key = rng.choice(("BTCUSDT", "ETHUSDT", "SOLUSDT"))
            state = top(str(rng.randint(1, 4)), "9", aq=str(rng.randint(1, 3)))
            offered.setdefault(key, []).append(state)
            self.offer(at, state, symbol=key)
            if rng.random() < 0.3:
                self.flush(at)
        self.flush(at + 1000)
        for key in offered:
            when = [w for r, w in zip(self.files.lines, self.files.written_when) if r["symbol"] == key]
            self.assertTrue(all(b - a >= 100 * MS for a, b in zip(when, when[1:])), key)
            rows = [r for r in self.files.lines if r["symbol"] == key]
            self.assertEqual((rows[-1]["bid"], rows[-1]["ask"], rows[-1]["bid_qty"], rows[-1]["ask_qty"]),
                             offered[key][-1])  # nothing is lost at the end
            states = [(r["bid"], r["ask"], r["bid_qty"], r["ask_qty"]) for r in rows]
            self.assertTrue(all(a != b for a, b in zip(states, states[1:])))  # every row is a change

    def test_gap_rows_write_merged_rows_first_and_the_next_top_even_if_unchanged(self):
        self.offer(0, top("1", "2"))
        self.offer(10, top("1.1", "2"))
        self.sink.open_gap("binance", None, (T0 + 10 * MS) // MS, "reconnect")
        self.assertEqual(self.rows(), [(0, "1"), (10, "1.1")])  # the merged row was seen before the gap
        self.offer(5000, top("1.1", "2"))  # same as before the gap, but the gap ended: written
        self.offer(5010, top("7", "8"), symbol="ETHUSDT")
        gap = self.files.lines[2]
        self.assertEqual(gap, {"gap": "binance", "symbol": None, "from": (T0 + 10 * MS) // MS,
                               "to": (T0 + 5000 * MS) // MS, "why": "reconnect", "rt_ns": T0 + 5000 * MS})
        self.assertEqual(self.rows()[3:], [(5000, "1.1"), (5010, "7")])

    def test_close_writes_merged_rows_and_open_gaps(self):
        self.offer(0, top("1", "2"))
        self.offer(10, top("1.1", "2"))
        self.sink.open_gap("okx", None, 123, "start")
        self.sink.close(T0 + 50 * MS)
        self.assertEqual(self.rows()[:2], [(0, "1"), (10, "1.1")])
        self.assertEqual(self.files.lines[2], {"gap": "okx", "symbol": None, "from": 123, "to": (T0 + 50 * MS) // MS,
                                               "why": "start", "rt_ns": T0 + 50 * MS})
        self.assertTrue(self.files.closed)

    def test_a_clock_stepped_back_does_not_hold_rows_back(self):
        self.offer(1000, top("1", "2"))
        self.offer(200, top("1.1", "2"))  # the wall clock stepped back 0.8 s: written at once, not held
        self.offer(230, top("1.2", "2"))
        self.flush(330)
        self.assertEqual(self.rows(), [(1000, "1"), (200, "1.1"), (230, "1.2")])

    def test_the_earliest_open_gap_is_kept(self):
        self.sink.open_gap("kraken", None, 100, "start")
        self.sink.open_gap("kraken", None, 200, "reconnect")
        self.offer(0, top("1", "2"), venue="kraken", symbol="PF_XBTUSD")
        self.assertEqual((self.files.lines[0]["from"], self.files.lines[0]["why"]), (100, "start"))


# ---------------------------------------------------------------------------------------------------------------
# The venue loop with fake sockets: gap rows across a reconnect, subscriptions, the resubscribe on the same socket
# ---------------------------------------------------------------------------------------------------------------

class FakeSocket:
    """One connection: each recv moves the clock to the frame's time; at the end it closes (and may set stop)."""

    def __init__(self, clock, frames, stop=None, end_clock=None):
        self.clock, self.frames, self.stop, self.end_clock = clock, list(frames), stop, end_clock
        self.sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def send(self, text):
        self.sent.append(text)

    async def recv(self):
        if not self.frames:
            if self.end_clock is not None:
                self.clock[0] = self.end_clock
            if self.stop is not None:
                self.stop.set()
            raise xv.websockets.WebSocketException("closed by the fake venue")
        at_ms, frame = self.frames.pop(0)
        self.clock[0] = at_ms * MS
        return frame if isinstance(frame, str) else json.dumps(frame)


class FixedCheck:
    def __init__(self, symbols):
        self.symbols = symbols

    async def accepted(self, venue, stop):
        return self.symbols


class FakeVenue:
    """A venue that serves scripted connections and records what the client sent and where it connected."""

    def __init__(self, connections):
        self.connections = list(connections)
        self.urls, self.options, self.sockets = [], [], []

    def connect(self, url, **options):
        if not self.connections:
            raise OSError("the fake venue refuses further connections")
        self.urls.append(url)
        self.options.append(options)
        socket = self.connections.pop(0)
        self.sockets.append(socket)
        return socket


class HookSocket(FakeSocket):
    """A FakeSocket that runs hooks[i]() just before it hands out frame i (a disk that fills, then frees)."""

    def __init__(self, clock, frames, hooks, stop=None):
        super().__init__(clock, frames, stop)
        self.hooks, self.served = hooks, 0

    async def recv(self):
        hook = self.hooks.get(self.served)
        self.served += 1
        if hook is not None:
            hook()
        return await super().recv()


class SilentSocket(FakeSocket):
    """A connection that stays open and never sends a frame."""

    async def recv(self):
        await asyncio.Event().wait()


class DiskFiles(FakeFiles):
    """FakeFiles whose writes fail with ENOSPC while ``full`` is set."""

    full = False

    def write(self, line, at_ms):
        if self.full:
            raise OSError(28, "No space left on device")
        super().write(line, at_ms)


class VenueLoopTests(unittest.TestCase):
    START = ms("2026-10-15T23:00:00")

    def run_venue(self, venue, symbols, sockets_of):
        clock = [self.START * MS]
        files = FakeFiles(clock)
        sink = xv.Sink(files)

        async def scenario():
            stop = asyncio.Event()
            fake = FakeVenue(sockets_of(clock, stop))
            with mock.patch.object(xv.websockets, "connect", fake.connect), \
                    mock.patch.object(xv, "now_ns", lambda: clock[0]), \
                    mock.patch.object(xv, "RECONNECT_FIRST_S", 0.0):
                await asyncio.wait_for(xv.run_venue(venue, FixedCheck(symbols), sink, stop, self.START - 60_000), 10)
            return fake

        fake = asyncio.run(scenario())
        sink.close(clock[0])
        return fake, files.lines

    def test_binance_start_gap_rows_and_a_reconnect_gap(self):
        t = self.START
        fake, lines = self.run_venue("binance", ["BTCUSDT"], lambda clock, stop: [
            FakeSocket(clock, [(t + 1000, binance_frame("BTCUSDT", "1", "2")),
                               (t + 1500, binance_frame("BTCUSDT", "1", "3"))], end_clock=(t + 1600) * MS),
            FakeSocket(clock, [(t + 4000, {"result": None, "id": 1}),
                               (t + 4200, binance_frame("BTCUSDT", "1", "3"))], stop),
        ])
        self.assertEqual(fake.urls, [xv.BINANCE_WS + "btcusdt@bookTicker"] * 2)
        self.assertEqual(fake.options[0], xv.WS_OPTIONS)
        shape = [("gap", r["from"], r["to"], r["why"]) if "gap" in r else ("top", r["rt_ns"] // MS, r["ask"]) for r in lines]
        self.assertEqual(shape, [
            ("gap", t - 60_000, t + 1000, "start"),  # from the previous run's last record to the first data
            ("top", t + 1000, "2"),
            ("top", t + 1500, "3"),
            ("gap", t + 1500, t + 4200, "reconnect"),  # from the last frame to the first DATA of the new connection
            ("top", t + 4200, "3"),  # unchanged, but the first after a gap
        ])

    def test_a_connection_that_fails_keeps_the_start_gap_open(self):
        t = self.START

        def sockets(clock, stop):
            failing = FakeSocket(clock, [], end_clock=(t + 100) * MS)
            return [failing, FakeSocket(clock, [(t + 9000, bybit_frame("BTCUSDT", "1", "2"))], stop)]

        fake, lines = self.run_venue("bybit", ["BTCUSDT"], sockets)
        self.assertEqual([(r.get("why"), r.get("from"), r.get("to")) for r in lines if "gap" in r],
                         [("start", t - 60_000, t + 9000)])
        self.assertEqual([json.loads(m) for m in fake.sockets[1].sent],
                         [{"op": "subscribe", "req_id": "xv0", "args": ["orderbook.1.BTCUSDT"]}])

    def test_okx_subscribes_on_port_443_and_skips_pong(self):
        t = self.START
        fake, lines = self.run_venue("okx", ["BTC-USDT-SWAP"], lambda clock, stop: [
            FakeSocket(clock, [(t + 10, "pong"), (t + 20, okx_frame("BTC-USDT-SWAP", "1", "2"))], stop)])
        self.assertEqual(fake.urls, ["wss://ws.okx.com:443/ws/v5/public"])
        self.assertEqual(json.loads(fake.sockets[0].sent[0])["args"], [{"channel": "bbo-tbt", "instId": "BTC-USDT-SWAP"}])
        self.assertEqual([r["bid"] for r in lines if "bid" in r], ["1"])

    def test_kraken_seq_gap_resubscribes_on_the_same_connection(self):
        t = self.START
        fake, lines = self.run_venue("kraken", ["PF_SOLUSD"], lambda clock, stop: [
            FakeSocket(clock, [
                (t + 5, {"event": "info", "version": 1}),
                (t + 6, {"event": "subscribed", "feed": "book", "product_ids": ["PF_SOLUSD"]}),
                (t + 10, SOL_SNAPSHOT),
                (t + 20, SOL_DELTAS[0]),
                (t + 30, kraken_delta(9609400, "buy", 105.01, 454.51)),  # a jump: resubscribe
                (t + 35, {"event": "unsubscribed", "feed": "book", "product_ids": ["PF_SOLUSD"]}),
                (t + 40, dict(SOL_SNAPSHOT, seq=9610000)),
                (t + 300, kraken_delta(9610001, "sell", 105.06, 0.0)),
            ], stop)])
        self.assertEqual(len(fake.urls), 1)  # no reconnect
        sent = [json.loads(m) for m in fake.sockets[0].sent]
        self.assertEqual(sent[:3], [json.loads(m) for m in xv.KrakenFeed(["PF_SOLUSD"]).subscribe_messages()])
        self.assertEqual(sent[3:], [{"event": "unsubscribe", "feed": "book", "product_ids": ["PF_SOLUSD"]},
                                    {"event": "subscribe", "feed": "book", "product_ids": ["PF_SOLUSD"]}])
        shape = [("gap", r["symbol"], r["from"], r["to"], r["why"]) if "gap" in r else ("top", r["rt_ns"] // MS, r["bid"], r["ask"])
                 for r in lines]
        self.assertEqual(shape, [
            ("gap", None, t - 60_000, t + 10, "start"),
            ("top", t + 10, "105.05", "105.06"),
            ("top", t + 20, "105.04", "105.06"),
            ("gap", "PF_SOLUSD", t + 20, t + 40, "seq"),
            ("top", t + 40, "105.05", "105.06"),
            ("top", t + 300, "105.05", "105.07"),
        ])

    def test_a_frame_that_is_not_understood_is_skipped(self):
        t = self.START
        with self.assertLogs("xv", "WARNING") as logs:
            fake, lines = self.run_venue("bybit", ["BTCUSDT"], lambda clock, stop: [
                FakeSocket(clock, [(t + 1, {"topic": "orderbook.1.BTCUSDT", "type": "snapshot",
                                            "data": {"s": "BTCUSDT", "b": [["1", "x"]], "a": []}}),
                                   (t + 2, bybit_frame("BTCUSDT", "1", "2"))], stop)])
        self.assertEqual(len(fake.urls), 1)
        self.assertEqual([r["bid"] for r in lines if "bid" in r], ["1"])
        self.assertTrue(any("not understood" in line for line in logs.output))

    def test_no_name_passed_the_check_means_no_connection(self):
        async def scenario():
            with mock.patch.object(xv.websockets, "connect", side_effect=AssertionError("must not connect")):
                await xv.run_venue("okx", FixedCheck([]), xv.Sink(FakeFiles()), asyncio.Event(), 0)
        with self.assertLogs("xv", "ERROR"):
            asyncio.run(scenario())

    def test_keepalive_sends_the_venue_ping(self):
        class Socket:
            sent = []

            async def send(self, text):
                self.sent.append(text)

        class Feed:
            ping_text, ping_every_s = "ping", 0.001

        async def scenario():
            task = asyncio.create_task(xv.keepalive(Socket(), Feed()))
            await asyncio.sleep(0.05)
            task.cancel()
        asyncio.run(scenario())
        self.assertGreaterEqual(len(Socket.sent), 2)
        self.assertEqual(set(Socket.sent), {"ping"})

    def pauses(self, outcomes, waits_wanted, stable_s):
        """The reconnect pauses for a series of connection outcomes: an exception (connect refused) or None (a
        connection that opens and closes at once)."""
        waits = []

        async def scenario():
            stop = asyncio.Event()
            queue = list(outcomes)

            def connect(url, **options):
                item = queue.pop(0) if queue else OSError("refused")
                if isinstance(item, Exception):
                    raise item
                return FakeSocket([0], [])

            async def wait(stop_event, seconds):
                waits.append(seconds)
                if len(waits) >= waits_wanted:
                    stop_event.set()

            with mock.patch.object(xv.websockets, "connect", connect), mock.patch.object(xv, "wait_stop", wait), \
                    mock.patch.object(xv, "STABLE_CONNECTION_S", stable_s):
                await asyncio.wait_for(xv.run_venue("okx", FixedCheck(["BTC-USDT-SWAP"]), xv.Sink(FakeFiles()), stop, 0), 10)

        with self.assertLogs("xv", "WARNING"):
            asyncio.run(scenario())
        return waits

    def test_the_reconnect_pause_doubles_up_to_60_s(self):
        self.assertEqual(self.pauses([], 9, 1e9), [1, 2, 4, 8, 16, 32, 60, 60, 60])

    def test_the_reconnect_pause_starts_again_only_after_a_stable_connection(self):
        refused = OSError("refused")
        self.assertEqual(self.pauses([refused] * 3 + [None], 6, 0.0), [1, 2, 4, 1, 2, 4])  # it opened: at once again
        self.assertEqual(self.pauses([refused] * 3 + [None], 6, 1e9), [1, 2, 4, 8, 16, 32])  # too short to count

    def test_a_silent_connection_is_replaced(self):
        t = self.START
        with mock.patch.object(xv, "SILENCE_S", 0.05), self.assertLogs("xv", "WARNING") as logs:
            fake, lines = self.run_venue("okx", ["BTC-USDT-SWAP"], lambda clock, stop: [
                SilentSocket(clock, []), FakeSocket(clock, [(t + 20, okx_frame("BTC-USDT-SWAP", "1", "2"))], stop)])
        self.assertEqual(len(fake.urls), 2)
        self.assertTrue(any("TimeoutError" in line for line in logs.output))
        self.assertEqual([r["bid"] for r in lines if "bid" in r], ["1"])

    def test_a_full_disk_while_reconnecting_keeps_the_venue_alive(self):
        t = self.START
        clock = [self.START * MS]
        files = DiskFiles(clock)
        sink = xv.Sink(files)

        def full(value):
            def hook():
                files.full = value
            return hook

        async def scenario():
            stop = asyncio.Event()
            fake = FakeVenue([
                HookSocket(clock, [(t + 1000, binance_frame("BTCUSDT", "1", "2")),
                                   (t + 1010, binance_frame("BTCUSDT", "1", "3")),  # merged, not yet written
                                   (t + 1020, binance_frame("ETHUSDT", "5", "6"))], {2: full(True)}),
                HookSocket(clock, [(t + 3000, binance_frame("BTCUSDT", "1", "5"))], {}),  # still full: lost
                HookSocket(clock, [(t + 5000, binance_frame("BTCUSDT", "1", "4"))], {0: full(False)}, stop),
            ])
            with mock.patch.object(xv.websockets, "connect", fake.connect), \
                    mock.patch.object(xv, "now_ns", lambda: clock[0]), mock.patch.object(xv, "RECONNECT_FIRST_S", 0.0):
                await asyncio.wait_for(xv.run_venue("binance", FixedCheck(["BTCUSDT", "ETHUSDT"]), sink, stop, t - 1), 10)
            return fake

        with self.assertLogs("xv", "WARNING") as logs:
            fake = asyncio.run(scenario())
        self.assertEqual(len(fake.urls), 3)  # it reconnected after the failed writes instead of ending
        self.assertTrue(any("writing the day file failed" in line for line in logs.output))
        shape = [("gap", r["from"], r["to"], r["why"]) if "gap" in r else ("top", r["symbol"], r["ask"]) for r in files.lines]
        self.assertEqual(shape, [
            ("gap", t - 1, t + 1000, "start"),
            ("top", "BTCUSDT", "2"),
            # one gap over the whole time the disk was full: it survived the failed write of the merged row and
            # the failed write of its own row at t + 3000
            ("gap", t + 1020, t + 5000, "reconnect"),
            ("top", "BTCUSDT", "4"),
        ])


class FinishTests(unittest.TestCase):
    def test_the_lock_is_let_go_only_after_the_worker_threads(self):
        events = []

        class Lock:
            def close(self):
                events.append("lock closed")

        def slow_gzip():
            time.sleep(0.3)
            events.append("thread done")

        async def scenario():
            files = FakeFiles()
            sink = xv.Sink(files)
            sink.open_gap("okx", None, 5, "reconnect")
            task = asyncio.create_task(asyncio.to_thread(slow_gzip))
            await asyncio.sleep(0.05)
            task.cancel()  # as at shutdown: the coroutine is cancelled, its thread runs on
            with contextlib.suppress(asyncio.CancelledError):
                await task
            await xv.finish(sink, Lock())
            return files

        files = asyncio.run(scenario())
        self.assertEqual(events, ["thread done", "lock closed"])
        self.assertTrue(files.closed)
        self.assertEqual(files.lines[0]["why"], "reconnect")  # the open gap was written at the stop


# ---------------------------------------------------------------------------------------------------------------
# Day files, gzip, prune, lock
# ---------------------------------------------------------------------------------------------------------------

class TempCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "xv"
        self.folder.mkdir()


class DayFileTests(TempCase):
    def test_rollover_is_forward_only_and_a_torn_tail_is_cut(self):
        (self.folder / "2026-10-15.jsonl").write_bytes(b'{"rt_ns":1}\n{"rt_ns":2,"bi')
        files = xv.DayFile(self.folder)
        with self.assertLogs("xv", "WARNING"):
            files.write('{"rt_ns":3}', ms("2026-10-15T23:59:59.900"))
        files.write('{"rt_ns":4}', ms("2026-10-16T00:00:00.050"))
        files.write('{"rt_ns":5}', ms("2026-10-15T23:59:59.990"))  # a merged row written after midnight
        files.close()
        files.write('{"rt_ns":6}', ms("2026-10-15T23:59:59.999"))  # reopened (after a failed open): still forward
        files.close()
        self.assertEqual((self.folder / "2026-10-15.jsonl").read_bytes(), b'{"rt_ns":1}\n{"rt_ns":3}\n')
        self.assertEqual((self.folder / "2026-10-16.jsonl").read_bytes(), b'{"rt_ns":4}\n{"rt_ns":5}\n{"rt_ns":6}\n')
        self.assertEqual(files.day, "2026-10-16")

    def test_sync_flushes_and_fsyncs_at_most_once_a_second(self):
        files = xv.DayFile(self.folder)
        path = self.folder / "2026-10-16.jsonl"
        clock = [100.0, 100.3, 100.9, 101.2, 101.4, 101.5]  # the last one is read by close
        with mock.patch.object(xv.time, "monotonic", side_effect=clock), \
                mock.patch.object(xv.os, "fsync", wraps=os.fsync) as fsync:
            for i in range(len(clock) - 1):
                files.write(json.dumps({"rt_ns": i}), ms("2026-10-16T10:00:00") + i)
                files.sync()
                self.assertEqual(len(path.read_bytes().splitlines()), i + 1)  # flushed at every sync
            self.assertEqual(fsync.call_count, 2)  # at 100.0 and 101.2
            files.close()
            self.assertEqual(fsync.call_count, 3)

    def test_sink_on_a_real_day_file(self):
        files = xv.DayFile(self.folder)
        sink = xv.Sink(files)
        at = ms("2026-10-16T12:00:00") * MS
        sink.top("okx", "BTC-USDT-SWAP", top("1", "2"), 5, at)
        sink.close(at + 10)
        row = json.loads((self.folder / "2026-10-16.jsonl").read_text())
        self.assertEqual(row, {"venue": "okx", "symbol": "BTC-USDT-SWAP", "bid": "1", "ask": "2", "bid_qty": "1",
                               "ask_qty": "2", "exchange_ts": 5, "rt_ns": at})
        self.assertEqual(xv.last_record_ms(self.folder), at // MS)


class LastRecordTests(TempCase):
    def test_last_record_of_the_newest_file(self):
        self.assertIsNone(xv.last_record_ms(self.folder))
        self.assertIsNone(xv.last_record_ms(self.root / "missing"))
        old = b'{"venue":"okx","rt_ns":10000000}\n{"gap":"okx","rt_ns":20000000}\n'
        (self.folder / "2026-10-14.jsonl.gz").write_bytes(gzip.compress(old))
        self.assertEqual(xv.last_record_ms(self.folder), 20)
        (self.folder / "2026-10-15.jsonl").write_bytes(b'{"rt_ns":30000000}\n{"rt_ns":40000000,"bi')
        (self.folder / "2026-10-15.jsonl.gz.tmp").write_bytes(b"junk")
        self.assertEqual(xv.last_record_ms(self.folder), 30)
        (self.folder / "2026-10-16.jsonl").write_bytes(b"")
        self.assertEqual(xv.last_record_ms(self.folder), 30)


class GzipAndPruneTests(TempCase):
    BODY = b"".join(json.dumps({"rt_ns": i, "bid": "1" * 40}).encode() + b"\n" for i in range(5000))

    def test_finished_days_are_gzipped_and_the_current_day_is_not(self):
        for day in ("2026-10-14", "2026-10-15", "2026-10-16"):
            (self.folder / f"{day}.jsonl").write_bytes(self.BODY)
        (self.folder / "notes.txt").write_text("keep")
        xv.maintain(self.folder, "2026-10-16", dt.date(2026, 10, 16))
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()),
                         ["2026-10-14.jsonl.gz", "2026-10-15.jsonl.gz", "2026-10-16.jsonl", "notes.txt"])
        self.assertEqual(gzip.decompress((self.folder / "2026-10-15.jsonl.gz").read_bytes()), self.BODY)

    def test_a_gzip_that_reads_back_different_keeps_the_plain_file(self):
        plain = self.folder / "2026-10-14.jsonl"
        plain.write_bytes(self.BODY)
        broken = mock.MagicMock()
        broken.__enter__.return_value.read.side_effect = [b"other", b""]
        with mock.patch.object(xv.gzip, "open", return_value=broken), self.assertLogs("xv", "ERROR"):
            self.assertFalse(xv.gzip_day(plain))
        self.assertEqual([p.name for p in self.folder.iterdir()], ["2026-10-14.jsonl"])

    def test_a_gzip_stopped_by_shutdown_keeps_the_plain_file(self):
        plain = self.folder / "2026-10-14.jsonl"
        plain.write_bytes(self.BODY)
        stopping = xv.threading.Event()
        stopping.set()
        self.assertFalse(xv.gzip_day(plain, cancel=stopping))
        self.assertEqual([p.name for p in self.folder.iterdir()], ["2026-10-14.jsonl"])

    def test_a_day_written_again_after_its_gzip_never_replaces_the_archive(self):
        archived = gzip.compress(self.BODY)
        (self.folder / "2026-10-14.jsonl.gz").write_bytes(archived)
        again = b'{"rt_ns":1}\n'  # a start whose clock was behind the last rollover wrote the finished day again
        (self.folder / "2026-10-14.jsonl").write_bytes(again)
        with mock.patch.object(xv, "KEPT_BESIDE_ARCHIVE", set()), self.assertLogs("xv", "ERROR") as logs:
            xv.maintain(self.folder, "2026-10-16", dt.date(2026, 10, 16))
            xv.maintain(self.folder, "2026-10-16", dt.date(2026, 10, 16))  # the next minute: no second line
        self.assertEqual(len(logs.output), 1)
        self.assertIn("both are kept", logs.output[0])
        self.assertEqual((self.folder / "2026-10-14.jsonl.gz").read_bytes(), archived)
        self.assertEqual((self.folder / "2026-10-14.jsonl").read_bytes(), again)
        self.assertEqual(xv.prune(self.folder, dt.date(2027, 1, 13)), ["2026-10-14.jsonl", "2026-10-14.jsonl.gz"])

    def test_a_shutdown_during_the_read_back_keeps_the_plain_file(self):
        plain = self.folder / "2026-10-14.jsonl"
        plain.write_bytes(self.BODY)  # one 1 MB chunk: the first is_set is the write, the second the read-back

        class SetAtSecondLook:
            looks = 0

            def is_set(self):
                self.looks += 1
                return self.looks >= 2

        cancel = SetAtSecondLook()
        self.assertFalse(xv.gzip_day(plain, cancel=cancel))
        self.assertEqual(cancel.looks, 2)
        self.assertEqual([p.name for p in self.folder.iterdir()], ["2026-10-14.jsonl"])
        self.assertEqual(plain.read_bytes(), self.BODY)

    def test_prune_keeps_ninety_days(self):
        today = dt.date(2026, 10, 16)
        names = []
        for back in (0, 1, 89, 90, 91, 120):
            day = (today - dt.timedelta(days=back)).isoformat()
            names.append(f"{day}.jsonl.gz")
            (self.folder / names[-1]).write_bytes(b"x")
        (self.folder / "2026-01-01.jsonl").write_bytes(b"x")  # a plain file of an old day
        (self.folder / "2026-01-02.jsonl.gz.tmp").write_bytes(b"x")
        (self.folder / "2026-01-03.txt").write_bytes(b"x")  # not a day file: kept
        (self.folder / "1999-01-01.jsonl.gz.bak").write_bytes(b"x")
        removed = xv.prune(self.folder, today)
        self.assertEqual(removed, ["2026-01-01.jsonl", "2026-01-02.jsonl.gz.tmp", "2026-06-18.jsonl.gz",
                                   "2026-07-17.jsonl.gz"])
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()),
                         ["1999-01-01.jsonl.gz.bak", "2026-01-03.txt", "2026-07-18.jsonl.gz", "2026-07-19.jsonl.gz",
                          "2026-10-15.jsonl.gz", "2026-10-16.jsonl.gz"])

    def test_maintain_prunes_before_it_gzips(self):
        (self.folder / "2026-07-01.jsonl").write_bytes(self.BODY)
        with mock.patch.object(xv, "gzip_day", side_effect=AssertionError("pruned files are not gzipped")):
            with self.assertLogs("xv", "INFO"):
                xv.maintain(self.folder, "2026-10-16", dt.date(2026, 10, 16))
        self.assertEqual(list(self.folder.iterdir()), [])


class FakeFcntl:
    """flock on paths: a second exclusive lock of a held path raises BlockingIOError, like fcntl.flock."""

    LOCK_EX, LOCK_NB = 2, 4

    def __init__(self):
        self.held = set()

    def flock(self, handle, flags):
        if not flags & self.LOCK_NB:
            raise AssertionError("a flock without LOCK_NB would wait for the holder instead of exiting")
        path = os.path.abspath(handle.name)
        if path in self.held:
            raise BlockingIOError("held")
        self.held.add(path)


class LockTests(TempCase):
    def test_one_instance_only_with_a_fake_flock(self):
        with mock.patch.object(xv, "fcntl", FakeFcntl()):
            first = xv.take_lock(self.root / ".xv.lock")
            self.addCleanup(first.close)
            self.assertIsNotNone(first)
            self.assertIsNone(xv.take_lock(self.root / ".xv.lock"))
        self.assertEqual((self.root / ".xv.lock").read_text(), f"{os.getpid()}\n")  # the holder's pid is kept

    @unittest.skipUnless(hasattr(os, "fork") and xv.fcntl is not None, "a real flock needs Linux")
    def test_one_instance_only_with_the_real_flock(self):
        first = xv.take_lock(self.root / ".xv.lock")
        self.assertIsNotNone(first)
        self.assertIsNone(xv.take_lock(self.root / ".xv.lock"))  # a second open file description is refused
        self.assertEqual((self.root / ".xv.lock").read_text(), f"{os.getpid()}\n")
        first.close()
        again = xv.take_lock(self.root / ".xv.lock")
        self.assertIsNotNone(again)
        again.close()

    def test_main_exits_when_the_lock_is_held(self):
        with mock.patch.object(xv, "ROOT", self.root), mock.patch.object(xv, "setup_logging"), \
                mock.patch.object(xv, "take_lock", return_value=None), \
                mock.patch.object(xv, "DayFile", side_effect=AssertionError("must not open a day file")), \
                mock.patch.object(xv, "run_venue", side_effect=AssertionError("must not start")), \
                self.assertLogs("xv", "ERROR") as logs:
            asyncio.run(xv.main())
        self.assertIn("another xv tops recorder holds", logs.output[0])


if __name__ == "__main__":
    unittest.main()
