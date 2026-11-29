"""Actual compressed publication, source schemas and capture/recovery boundaries."""

from __future__ import annotations

import asyncio
import contextlib
import copy
import datetime as dt
import gzip
import hashlib
import heapq
import http.client
import itertools
import json
import logging
import os
import secrets
import urllib.request
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self, TextIO

import pytest
import websockets
from scripts import public_market_recorder as recorder
from websockets.protocol import State

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Collection, Coroutine, Iterator

    from websockets.asyncio.server import ServerConnection

PROJECT_ROOT = Path(__file__).resolve().parents[3]
LIVE_JSON = PROJECT_ROOT / "deploy" / "router" / "live.json"
WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
REAL_SELECTOR_LOOP = asyncio.SelectorEventLoop
# The real sleep, kept before any test patches asyncio.sleep with a fake clock.
REAL_SLEEP = asyncio.sleep
# The shipped settings (LIVE-DESIGN 6), written out: today's scope, Binance pinned, Bybit
# taker buckets without raw rows, OKX idle; every other key at its design default.
LIVE_DEFAULT: dict[str, Any] = {
    "schema": 1,
    "catalogue_refresh_s": 300,
    "max_drop_fraction": 0.1,
    "binance": {
        "state": "pinned",
        "classes": ["crypto"],
        "streams_per_connection": 250,
        "subscribe_batch": 200,
        "rotate_after_s": 82_800,
        "overlap_s": 30,
    },
    "bybit": {"raw": "off", "classes": ["crypto"], "args_chars_per_connection": 15_000},
    "okx": {"state": "off", "classes": ["crypto"], "requests_per_hour": 400},
    "storage": {"warn_days": 60},
    "prune": {"binance": {"enabled": False, "min_age_days": 7}},
}
DROP = object()


def _instrument(row: tuple[str, str, str, str, str, str, str, str]) -> dict[str, Any]:
    """One instruments-info linear row with the fields measured on 2026-11-29 that identify and
    classify it (the filters and limits of the real row are left out); settleCoin = quoteCoin
    on every linear perpetual measured."""
    symbol, contract, status, base, coin, kind, launch, delivery = row
    return {
        "symbol": symbol,
        "contractType": contract,
        "status": status,
        "baseCoin": base,
        "quoteCoin": coin,
        "settleCoin": coin,
        "symbolType": kind,
        "launchTime": launch,
        "deliveryTime": delivery,
        "isPreListing": status == "PreLaunch",
    }


def _instruments_page(
    rows: list[dict[str, Any]], *, cursor: str = "", stamp: int = 1_795_959_483_015
) -> dict[str, Any]:
    """The instruments-info response envelope as measured (retCode, result, retExtInfo, time)."""
    return {
        "retCode": 0,
        "retMsg": "OK",
        "result": {"category": "linear", "list": rows, "nextPageCursor": cursor},
        "retExtInfo": {},
        "time": stamp,
    }


# The default read of instruments-info linear, rows taken from the 2026-11-29 measurement (.cache/
# claude-85437152/live-gap-20261129/bybit-catalogue-measure.json): the default read serves Trading
# rows only. Live scope: crypto (symbolType '' or 'innovation') USDT and USDC perpetuals; the
# TradFi types (stock, ETF, commodity, forex) and dated LinearFutures stay out.
BYBIT_INSTRUMENTS = _instruments_page(
    [
        _instrument(row)
        for row in [
            ("1000TAGUSDT", "LinearPerpetual", "Trading", "1000TAG", "USDT", "innovation",
             "1753691858000", "0"),
            ("AAPLUSDT", "LinearPerpetual", "Trading", "AAPL", "USDT", "stock", "1777364510000",
             "0"),
            ("ARKKUSDT", "LinearPerpetual", "Trading", "ARKK", "USDT", "ETF", "1784538556000", "0"),
            ("BTCPERP", "LinearPerpetual", "Trading", "BTC", "USDC", "", "1610604231000", "0"),
            ("BTCUSDT", "LinearPerpetual", "Trading", "BTC", "USDT", "", "1584230400000", "0"),
            ("BTCUSDT-25DEC26", "LinearFutures", "Trading", "BTC", "USDT", "", "1767945600000",
             "1798185600000"),
            ("EURUSDUSDT", "LinearPerpetual", "Trading", "EURUSD", "USDT", "forex",
             "1788858596000", "0"),
            ("XAUUSDT", "LinearPerpetual", "Trading", "XAU", "USDT", "commodity",
             "1773022440000", "0"),
        ]
    ]
)  # fmt: skip
# The status=PreLaunch read (measured: 2 crypto and 5 stock pre-launch perpetuals).
BYBIT_PRELAUNCH = _instruments_page(
    [
        _instrument(row)
        for row in [
            ("BPUSDT", "LinearPerpetual", "PreLaunch", "BP", "USDT", "", "1773639914000", "0"),
            ("OPENAIUSDT", "LinearPerpetual", "PreLaunch", "OPENAI", "USDT", "stock",
             "1783934700000", "0"),
        ]
    ],
    stamp=1_795_959_495_782,
)  # fmt: skip
BYBIT_LIVE_SCOPE = ["1000TAGUSDT", "BPUSDT", "BTCPERP", "BTCUSDT"]
# The two reads of every live catalogue: status=PreLaunch, then the default status filter.
BYBIT_READS = [
    (
        "bybit",
        "/v5/market/instruments-info",
        {"category": "linear", "limit": "1000", "cursor": "", "status": "PreLaunch"},
    ),
    ("bybit", "/v5/market/instruments-info", {"category": "linear", "limit": "1000", "cursor": ""}),
]
# The live catalogue's answers in read order.
BYBIT_LIVE_PAGES = [BYBIT_PRELAUNCH, BYBIT_INSTRUMENTS]
# One public trade frame (two fills of one closed five-minute bucket) after the subscribe ack.
BYBIT_TRADE_FRAME = {
    "topic": "publicTrade.BTCUSDT",
    "type": "snapshot",
    "data": [
        {"T": 1_700_000_100_000, "s": "BTCUSDT", "S": "Buy", "v": "0.003", "p": "100.01", "i": "a"},
        {
            "T": 1_700_000_100_001,
            "s": "BTCUSDT",
            "S": "Sell",
            "v": "0.001",
            "p": "100.02",
            "i": "b",
        },
    ],
}


def _room(monkeypatch: pytest.MonkeyPatch) -> None:
    class Space:
        f_bavail = 800 * 10**9
        f_blocks = 1000 * 10**9
        f_frsize = 1

    monkeypatch.setattr(os, "statvfs", lambda _root: Space())


def _rows(root: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for path in sorted(root.rglob("*.jsonl.gz"))
        for line in gzip.decompress(path.read_bytes()).splitlines()
    ]


def test_compressed_batches_preserve_payload_split_days_and_reuse_exact_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    journal = recorder.Journal(tmp_path)
    rows = [
        {"ts": 0, "data": {"buyRatio": "0.5000000001"}},
        {"ts": 86_400_000, "data": {"buyRatio": "0.4999999999"}},
    ]
    assert journal.publish("ratios/bybit/long_short/BTCUSDT/5min", rows) == 2
    journal.publish("ratios/bybit/long_short/BTCUSDT/5min", rows)
    assert len(list(tmp_path.rglob("*.jsonl.gz"))) == 2
    assert _rows(tmp_path) == rows
    assert not list(tmp_path.rglob(".publish-*"))


def test_existing_publication_conflict_preserves_original_and_cleans_own_temporary(
    tmp_path: Path,
) -> None:
    target = tmp_path / "saved"
    target.write_bytes(b"original")
    with pytest.raises(OSError, match="existing publication differs"):
        recorder.publish_bytes(target, b"other")
    assert target.read_bytes() == b"original"
    assert not list(tmp_path.glob(".publish-*"))


def test_publish_fsync_failure_cannot_issue_final_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(_fd: int) -> None:
        raise OSError("controlled fsync failure")

    monkeypatch.setattr(os, "fsync", refused)
    with pytest.raises(OSError, match="controlled fsync failure"):
        recorder.publish_bytes(tmp_path / "saved", b"new bytes")
    assert not list(tmp_path.iterdir())


def test_reserve_refusal_preserves_existing_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Full:
        f_bavail = 110 * 10**9
        f_blocks = 1000 * 10**9
        f_frsize = 1

    original = tmp_path / "earlier.gz"
    original.write_bytes(b"preserved")
    monkeypatch.setattr(os, "statvfs", lambda _root: Full())
    with pytest.raises(OSError, match="free-space floor"):
        recorder.Journal(tmp_path).publish("trades/binance", [{"ts": 0, "data": {}}])
    assert original.read_bytes() == b"preserved"
    assert list(tmp_path.iterdir()) == [original]


class PublicPeer:
    def __init__(self, replies: list[object]) -> None:
        self.replies = replies
        self.calls: list[tuple[str, str, dict[str, str] | None]] = []

    async def get(self, venue: str, path: str, params: dict[str, str] | None = None) -> object:
        self.calls.append((venue, path, params))
        reply = self.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply


def test_ratio_wire_contracts_keep_exact_values_and_page_before_boundary() -> None:
    bybit = PublicPeer(
        [
            {
                "result": {
                    "list": [
                        {
                            "symbol": "BTCUSDT",
                            "buyRatio": "0.5027",
                            "sellRatio": "0.4973",
                            "timestamp": "1696089600000",
                        }
                    ]
                }
            }
        ]
    )
    okx = PublicPeer([{"data": [["1630425600000", "7596.2651", "7149.4855"]]}])

    async def run() -> None:
        by_rows = await recorder.Ratio("bybit", "BTCUSDT", "long_short", "5min").page(
            bybit, before=1696262400000
        )
        ok_rows = await recorder.Ratio("okx", "BTC", "taker", "5m").page(okx, before=1630502400000)
        assert by_rows[0]["data"]["buyRatio"] == "0.5027"
        assert by_rows[0]["ts"] == 1696089600000
        assert ok_rows == [
            {"ts": 1630425600000, "data": ["1630425600000", "7596.2651", "7149.4855"]}
        ]

    asyncio.run(run())
    assert bybit.calls[0][1] == "/v5/market/account-ratio"
    assert bybit.calls[0][2] == {
        "category": "linear",
        "symbol": "BTCUSDT",
        "period": "5min",
        "limit": "500",
        "endTime": "1696262400000",
    }
    assert okx.calls[0][1] == "/api/v5/rubik/stat/taker-volume"
    assert okx.calls[0][2] == {
        "ccy": "BTC",
        "period": "5m",
        "instType": "CONTRACTS",
        "end": "1630502400000",
    }


@pytest.mark.parametrize(
    "row",
    [[], ["1630425600000"], ["1630425600000", "1.25", "extra"], None, {"ts": "1630425600000"}],
)
def test_malformed_okx_ratio_rows_refuse_before_cursor_or_cross_venue_escape(row: object) -> None:
    peer = PublicPeer([{"data": [row]}])
    with pytest.raises((TypeError, ValueError), match=r"array|ratio"):
        asyncio.run(recorder.Ratio("okx", "BTC", "long_short", "5m").page(peer))


@pytest.mark.parametrize("symbol", ["../outside", "/absolute", "BTC/../../outside", "BTC\\other"])
def test_external_ratio_symbols_cannot_escape_journal(symbol: str) -> None:
    with pytest.raises(ValueError, match="unsupported"):
        recorder.Ratio("okx", symbol, "taker", "5m")


def test_pinned_inventory_requires_fifty_distinct_usdt_symbols(tmp_path: Path) -> None:
    selected: dict[str, Any] = {
        "schema": 1,
        "symbols": [f"C{i}USDT" for i in range(59, 9, -1)],
    }
    path = tmp_path / "symbols.json"
    recorder.publish_bytes(path, recorder.canonical(selected))
    assert recorder.inventory(path) == selected["symbols"]
    selected["symbols"][1] = selected["symbols"][0]
    path.write_bytes(recorder.canonical(selected))
    with pytest.raises(ValueError, match="fifty-symbol"):
        recorder.inventory(path)


def test_bybit_repeated_catalogue_cursor_refuses_instead_of_looping() -> None:
    peer = PublicPeer([{"result": {"list": [], "nextPageCursor": "same"}}] * 2)
    with pytest.raises(ValueError, match="cursor did not advance"):
        asyncio.run(recorder.bybit_symbols(peer))
    assert len(peer.calls) == 2


def test_taker_amounts_use_taker_side_and_trade_identity_without_inventing_coverage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    buckets = recorder.TakerBuckets()
    buy = {"T": 1000, "s": "BTCUSDT", "S": "Buy", "v": "0.003", "p": "100.01", "i": "first"}
    sell = {"T": 1001, "s": "BTCUSDT", "S": "Sell", "v": "0.001", "p": "100.02", "i": "second"}
    buckets.observe({"data": [buy, sell, buy]})
    buckets.flush(recorder.Journal(tmp_path), all_rows=True)
    assert not buckets.buckets
    row = _rows(tmp_path)[0]
    assert row["buy_base"] == "0.003"
    assert row["sell_base"] == "0.001"
    assert row["buy_quote"] == "0.30003"
    assert row["sell_quote"] == "0.10002"
    assert row["buy_sell_base_ratio"] == "3"
    assert row["observed_trades"] == 2
    assert row["coverage"] == "observed_live_stream"


def test_actual_process_lock_prevents_second_recorder_and_releases_on_close(tmp_path: Path) -> None:
    with recorder.take_lock(tmp_path, "live"), pytest.raises(BlockingIOError):
        recorder.take_lock(tmp_path, "live")
    with recorder.take_lock(tmp_path, "live") as acquired:
        assert not acquired.closed


def test_cursor_never_advances_when_actual_data_publication_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    peer = PublicPeer([{"data": [["1630425600000", "1.25"]]}])

    async def catalogue(
        _http: object, *, history: bool, venue: str | None = None
    ) -> list[recorder.Ratio]:
        assert history is False
        return [] if venue == "bybit" else [recorder.Ratio("okx", "BTC", "long_short", "5m")]

    def refused(*_args: object) -> int:
        raise OSError("controlled data publication failure")

    monkeypatch.setattr(recorder, "PublicHTTP", lambda: peer)
    monkeypatch.setattr(recorder, "ratio_catalogue", catalogue)
    monkeypatch.setattr(recorder.Journal, "publish", refused)
    with pytest.raises(RuntimeError, match="1 public ratio jobs failed"):
        asyncio.run(recorder.ratios(tmp_path, once=True, history=False))
    assert not list(tmp_path.rglob("*.json"))


@pytest.mark.parametrize(
    ("venue", "symbol", "period"), [("okx", "BTC", "5m"), ("bybit", "BTCUSDT", "5min")]
)
def test_handed_over_five_minute_history_leaves_newer_rows_to_the_latest_worker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    venue: str,
    symbol: str,
    period: str,
) -> None:
    _room(monkeypatch)
    monkeypatch.setattr(recorder, "now_ms", lambda: 22 * 3_600_000)
    spec = recorder.Ratio(venue, symbol, "long_short", period)
    cursor = tmp_path / "progress/history" / (spec.area + ".json")
    state = {"latest": 3_000_000, "before": 0, "complete": True, "handed_over": True}
    recorder.publish_bytes(cursor, recorder.canonical(state))
    peer = PublicPeer([])
    asyncio.run(recorder._record_ratio(recorder.Journal(tmp_path), peer, spec, history=True))
    assert peer.calls == []
    assert not list(tmp_path.rglob("*.jsonl.gz"))
    assert json.loads(cursor.read_bytes()) == state


@pytest.mark.parametrize("latest_frontier", [True, False])
def test_one_five_minute_catchup_bridges_to_the_latest_worker_frontier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, latest_frontier: bool
) -> None:
    _room(monkeypatch)
    monkeypatch.setattr(recorder, "now_ms", lambda: 22 * 3_600_000)
    spec = recorder.Ratio("okx", "BTC", "long_short", "5m")
    journal = recorder.Journal(tmp_path)
    cursor = tmp_path / "progress/history" / (spec.area + ".json")
    recorder.publish_bytes(
        cursor, recorder.canonical({"latest": 600_000, "before": 0, "complete": True})
    )
    if latest_frontier:
        recorder.publish_bytes(
            tmp_path / "progress/latest" / (spec.area + ".json"),
            recorder.canonical({"latest": 900_000, "checked_ms": 1}),
        )
    page = {"data": [["900000", "1.25"], ["600000", "1.20"]]}
    peer = PublicPeer([page, page])
    asyncio.run(recorder._record_ratio(journal, peer, spec, history=True))
    state = json.loads(cursor.read_bytes())
    assert state["complete"] is True
    assert state["latest"] == 900_000
    assert state.get("handed_over", False) is latest_frontier
    assert {row["ts"] for row in _rows(tmp_path / spec.area)} == {600_000, 900_000}
    # Only without a 'ratios' frontier does a later night catch up again.
    asyncio.run(recorder._record_ratio(journal, peer, spec, history=True))
    assert [call[2] for call in peer.calls] == [{"ccy": "BTC", "period": "5m"}] * (
        1 if latest_frontier else 2
    )


def test_resumed_five_minute_catchup_finishes_before_its_bridge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    monkeypatch.setattr(recorder, "now_ms", lambda: 22 * 3_600_000)
    spec = recorder.Ratio("okx", "BTC", "long_short", "5m")
    journal = recorder.Journal(tmp_path)
    cursor = tmp_path / "progress/history" / (spec.area + ".json")
    pending = {"frontier": 300_000, "before": 599_999, "latest": 900_000}
    recorder.publish_bytes(
        cursor,
        recorder.canonical({"latest": 300_000, "complete": False, "catchup": pending}),
    )
    recorder.publish_bytes(
        tmp_path / "progress/latest" / (spec.area + ".json"),
        recorder.canonical({"latest": 900_000, "checked_ms": 1}),
    )
    peer = PublicPeer(
        [{"data": [["300000", "1.15"]]}, {"data": [["900000", "1.25"], ["600000", "1.20"]]}]
    )
    asyncio.run(recorder._record_ratio(journal, peer, spec, history=True))
    state = json.loads(cursor.read_bytes())
    assert state["complete"] is True
    assert state["latest"] == 900_000
    assert "handed_over" not in state
    # The next catchup starts with the 'ratios' frontier present and bridges.
    asyncio.run(recorder._record_ratio(journal, peer, spec, history=True))
    assert json.loads(cursor.read_bytes())["handed_over"] is True
    assert [call[2] for call in peer.calls] == [
        {"ccy": "BTC", "period": "5m", "end": "599999"},
        {"ccy": "BTC", "period": "5m"},
    ]


def test_latest_worker_reads_one_page_when_it_reaches_its_frontier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    spec = recorder.Ratio("okx", "BTC", "long_short", "5m")
    cursor = tmp_path / "progress/latest" / (spec.area + ".json")
    recorder.publish_bytes(cursor, recorder.canonical({"latest": 600_000, "checked_ms": 1}))
    peer = PublicPeer([{"data": [["900000", "1.25"], ["600000", "1.21"], ["300000", "1.20"]]}])
    asyncio.run(recorder._record_ratio(recorder.Journal(tmp_path), peer, spec, history=False))
    assert [call[2] for call in peer.calls] == [{"ccy": "BTC", "period": "5m"}]
    # The frontier bucket is written again: OKX revises its newest value.
    assert [row["ts"] for row in _rows(tmp_path / spec.area)] == [900_000, 600_000]
    state = json.loads(cursor.read_bytes())
    assert state["latest"] == 900_000
    assert state["complete"] is True
    assert "catchup" not in state


def test_incomplete_five_minute_history_still_backfills_older_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    monkeypatch.setattr(recorder, "now_ms", lambda: 22 * 3_600_000)
    spec = recorder.Ratio("okx", "BTC", "long_short", "5m")
    peer = PublicPeer([{"data": [["600000", "1.25"], ["300000", "1.20"]]}, {"data": []}])
    asyncio.run(recorder._record_ratio(recorder.Journal(tmp_path), peer, spec, history=True))
    assert [call[2] for call in peer.calls] == [
        {"ccy": "BTC", "period": "5m"},
        {"ccy": "BTC", "period": "5m", "end": "299999"},
    ]
    assert {row["ts"] for row in _rows(tmp_path / spec.area)} == {300_000, 600_000}
    state = json.loads((tmp_path / "progress/history" / (spec.area + ".json")).read_bytes())
    assert state["complete"] is True


def test_gzip_serialization_failure_keeps_buffer_for_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    buffer = recorder.StreamBatch(recorder.Journal(tmp_path), "trades/binance")
    buffer.append({"e": "aggTrade", "s": "BTCUSDT", "a": 123})
    real = gzip.compress

    def refused(*_args: object, **_kwargs: object) -> bytes:
        raise OSError("controlled compressor failure")

    monkeypatch.setattr(gzip, "compress", refused)
    with pytest.raises(OSError, match="controlled compressor failure"):
        buffer.flush()
    assert len(buffer.rows) == 1
    assert not list(tmp_path.rglob("*.gz"))
    monkeypatch.setattr(gzip, "compress", real)
    buffer.flush()
    assert not buffer.rows
    assert _rows(tmp_path)[0]["data"]["a"] == 123


def _pinned_binance(root: Path, *, worker: bool) -> Coroutine[Any, Any, None]:
    """Today's stream() or the 'live --venue binance' worker in its 'pinned' state."""
    if not worker:
        return recorder.stream(root, ["BTCUSDT"], "binance")
    settings = recorder.LiveSettings(_write_live(root / "settings", LIVE_DEFAULT))
    return recorder.live_worker(root, "binance", settings, ["BTCUSDT"])


# The same connection, frames and durable gap under today's stream() and the venue worker.
@pytest.mark.parametrize("worker", [False, True], ids=["stream", "live-venue-binance"])
def test_real_websocket_reconnects_malformed_frame_and_recovers_durable_gap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, worker: bool
) -> None:
    _room(monkeypatch)
    old_stamp = 1_600_000_000_000
    recorder.Journal(tmp_path).publish(
        "trades/binance", [{"ts": old_stamp, "data": {"archived": True}}]
    )
    recorder.publish_bytes(
        tmp_path / "progress/streams/binance.json", recorder.canonical({"latest_ms": old_stamp})
    )

    async def run() -> None:
        saved = asyncio.Event()
        connections = 0
        original_publish = recorder.Journal.publish

        def observed_publish(owner: recorder.Journal, area: str, rows: list[dict[str, Any]]) -> int:
            count = original_publish(owner, area, rows)
            if area == "trades/binance":
                saved.set()
            return count

        monkeypatch.setattr(recorder.Journal, "publish", observed_publish)

        async def peer(ws: ServerConnection) -> None:
            nonlocal connections
            connections += 1
            if connections == 1:
                await ws.send("[]")
            else:
                for aggregate_id in range(500):
                    await ws.send(
                        json.dumps(
                            {
                                "stream": "btcusdt@aggTrade",
                                "data": {
                                    "e": "aggTrade",
                                    "s": "BTCUSDT",
                                    "a": aggregate_id,
                                    "p": "100.01",
                                    "q": "0.001",
                                    "f": aggregate_id,
                                    "l": aggregate_id,
                                    "T": 1_700_000_000_000,
                                    "m": False,
                                },
                            }
                        )
                    )
            await ws.wait_closed()

        real_connect = websockets.connect
        async with websockets.serve(peer, "127.0.0.1", 0) as server:
            address = server.sockets[0].getsockname()
            local_url = f"ws://127.0.0.1:{address[1]}"

            def connect(url: str, **kwargs: Any) -> Any:
                assert url == "wss://fstream.binance.com/market/stream?streams=btcusdt@aggTrade"
                return real_connect(local_url, **kwargs)

            monkeypatch.setattr(websockets, "connect", connect)
            stream = asyncio.create_task(_pinned_binance(tmp_path, worker=worker))
            observer = asyncio.create_task(saved.wait())
            try:
                done, _pending = await asyncio.wait(
                    {stream, observer},
                    timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if stream in done:
                    await stream
                    pytest.fail("stream ended before a durable aggregate batch")
                assert observer in done
            finally:
                stream.cancel()
                observer.cancel()
                await asyncio.gather(stream, observer, return_exceptions=True)
        assert connections == 2

    asyncio.run(run())
    rows = _rows(tmp_path / "trades/binance")
    actual = [row["data"]["data"]["a"] for row in rows if "archived" not in row["data"]]
    assert sorted(actual) == list(range(500))
    gaps = _rows(tmp_path / "gaps/binance")
    assert len(gaps) == 1
    assert gaps[0]["data"]["from_ms"] == old_stamp
    assert gaps[0]["data"]["to_ms"] >= old_stamp


def _outside_window() -> recorder.PublicRefusalError:
    # The venue's measured answer (router, 2026-11-28), written out: never the code's constant.
    return recorder.PublicRefusalError("50030", "Illegal time range")


@pytest.mark.parametrize(("metric", "period"), [("long_short", "1H"), ("taker", "5m")])
def test_okx_history_backfill_completes_at_the_served_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, metric: str, period: str
) -> None:
    """OKX answers an end time older than its served window with 50030 'Illegal time range'
    (measured on the router 2026-11-28), not an empty page; the backfill ends there."""
    _room(monkeypatch)
    monkeypatch.setattr(recorder, "now_ms", lambda: 22 * 3_600_000)
    spec = recorder.Ratio("okx", "YGG", metric, period)
    rows = (
        [["7200000", "1.25", "1"], ["3600000", "1.20", "1"]]
        if metric == "taker"
        else [
            ["7200000", "1.25"],
            ["3600000", "1.20"],
        ]
    )
    peer = PublicPeer([{"data": rows}, _outside_window()])
    asyncio.run(recorder._record_ratio(recorder.Journal(tmp_path), peer, spec, history=True))
    assert [call[2].get("end") if call[2] else None for call in peer.calls] == [None, "3599999"]
    assert {row["ts"] for row in _rows(tmp_path / spec.area)} == {3_600_000, 7_200_000}
    state = json.loads((tmp_path / "progress/history" / (spec.area + ".json")).read_bytes())
    assert state["complete"] is True
    assert state["latest"] == 7_200_000


@pytest.mark.parametrize(
    ("before", "refusal"),
    [
        (None, ("50030", "Illegal time range")),
        (3_599_999, ("50011", "Illegal time range")),
        (3_599_999, ("50030", "Too Many Requests")),
    ],
)
def test_okx_other_refusals_still_fail_loudly(before: int | None, refusal: tuple[str, str]) -> None:
    spec = recorder.Ratio("okx", "YGG", "long_short", "1H")
    peer = PublicPeer([recorder.PublicRefusalError(*refusal)])
    with pytest.raises(recorder.PublicRefusalError) as caught:
        asyncio.run(spec.page(peer, before=before))
    assert (caught.value.code, caught.value.message) == refusal
    assert caught.value.args == (f"public API refused: {refusal[0]}",)


@pytest.mark.parametrize(
    ("body", "code", "message"),
    [
        (b'{"code":"50030","msg":"Illegal time range","data":[]}', "50030", "Illegal time range"),
        (b'{"retCode":10001,"retMsg":"params error","result":{}}', "10001", "params error"),
    ],
)
def test_public_refusal_keeps_the_venue_code_and_message(
    monkeypatch: pytest.MonkeyPatch, body: bytes, code: str, message: str
) -> None:
    class Response:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_exc: object) -> None:
            return None

        def read(self, _limit: int) -> bytes:
            return body

    monkeypatch.setattr(urllib.request, "urlopen", lambda *_a, **_k: Response())
    url = recorder.HOSTS["okx"] + "/api/v5/rubik/stat/contracts/long-short-account-ratio"
    with pytest.raises(recorder.PublicRefusalError) as caught:
        recorder.PublicHTTP._get(url)
    assert (caught.value.code, caught.value.message) == (code, message)
    assert isinstance(caught.value, ValueError)


def _set(config: dict[str, Any], dotted: str, value: object) -> None:
    *parents, key = dotted.split(".")
    section = config
    for part in parents:
        section = section[part]
    if value is DROP:
        del section[key]
    else:
        section[key] = value


def _mutated(dotted: str, value: object) -> dict[str, Any]:
    config = copy.deepcopy(LIVE_DEFAULT)
    _set(config, dotted, value)
    return config


def _write_live(folder: Path, config: object) -> Path:
    path = folder / "live.json"
    recorder.publish_bytes(path, json.dumps(config).encode(), replace=True)
    return path


def _main(monkeypatch: pytest.MonkeyPatch, argv: list[str]) -> int:
    # Always a fresh real loop: after an earlier call in the same test the patched name returns
    # that call's loop, already closed by its finally.
    loop = REAL_SELECTOR_LOOP()
    monkeypatch.setattr(asyncio, "SelectorEventLoop", lambda: loop)
    monkeypatch.setattr(loop, "add_signal_handler", lambda *_args: None)
    monkeypatch.setattr("sys.argv", ["public-market", *argv])
    try:
        return recorder.main()
    finally:
        if not loop.is_closed():
            loop.close()


def _refuse_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(*_args: object) -> TextIO:
        raise AssertionError("this command line must not take a recording lock")

    monkeypatch.setattr(recorder, "take_lock", refused)
    monkeypatch.setattr(recorder, "share_lock", refused)


def test_shipped_live_settings_keep_todays_scope_and_pass_check_config(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert json.loads(LIVE_JSON.read_bytes()) == LIVE_DEFAULT
    assert recorder.load_live_config(LIVE_JSON) == LIVE_DEFAULT
    _refuse_lock(monkeypatch)
    assert _main(monkeypatch, ["check-config", str(LIVE_JSON)]) == 0
    assert capsys.readouterr().out == f"LIVE CONFIG OK: {LIVE_JSON}\n"


@pytest.mark.parametrize(
    ("dotted", "value", "section"),
    [
        ("extra", 1, "the settings"),
        ("storage", DROP, "the settings"),
        ("binance.extra", True, "binance"),
        ("okx.requests_per_hour", DROP, "okx"),
        ("bybit", "off", "bybit"),
        ("storage.warn_days", DROP, "storage"),
        ("prune.binance", DROP, "prune"),
        ("prune.binance", [], "prune.binance"),
        ("prune.binance.extra", 1, "prune.binance"),
    ],
)
def test_live_settings_refuse_an_unknown_or_missing_key(
    dotted: str, value: object, section: str
) -> None:
    problem = recorder.live_config_problem(_mutated(dotted, value))
    assert problem.startswith(f"{section} must be an object with exactly the keys [")


@pytest.mark.parametrize("value", [[], None, "settings", 1])
def test_live_settings_refuse_a_non_object_file(value: object) -> None:
    assert recorder.live_config_problem(value).startswith(
        "the settings must be an object with exactly the keys ["
    )


@pytest.mark.parametrize(
    ("dotted", "value", "message"),
    [
        ("schema", 2, "schema must be 1"),
        ("schema", True, "schema must be 1"),
        ("schema", 1.0, "schema must be 1"),
        ("binance.state", "measure", 'binance.state must be "pinned"'),
        ("binance.state", "on", 'binance.state must be "pinned"'),
        ("bybit.raw", "measure", 'bybit.raw must be "off"'),
        ("bybit.raw", "on", 'bybit.raw must be "off"'),
        ("okx.state", "measure", 'okx.state must be "off"'),
        ("okx.state", "on", 'okx.state must be "off"'),
        ("binance.classes", "crypto", 'binance.classes must be ["crypto"]'),
        ("bybit.classes", [], 'bybit.classes must be ["crypto"]'),
        ("okx.classes", ["crypto", "tradfi"], 'okx.classes must be ["crypto"]'),
        ("prune.binance.enabled", True, "prune.binance.enabled must be false"),
        ("prune.binance.enabled", 0, "prune.binance.enabled must be false"),
        ("catalogue_refresh_s", 59, "catalogue_refresh_s must be an integer in 60..86400"),
        ("catalogue_refresh_s", 86_401, "catalogue_refresh_s must be an integer in 60..86400"),
        ("catalogue_refresh_s", 300.0, "catalogue_refresh_s must be an integer in 60..86400"),
        (
            "binance.streams_per_connection",
            0,
            "binance.streams_per_connection must be an integer in 1..1024",
        ),
        (
            "binance.streams_per_connection",
            1_025,
            "binance.streams_per_connection must be an integer in 1..1024",
        ),
        (
            "binance.streams_per_connection",
            True,
            "binance.streams_per_connection must be an integer in 1..1024",
        ),
        ("binance.subscribe_batch", 0, "binance.subscribe_batch must be an integer in 1..1024"),
        (
            "binance.subscribe_batch",
            251,
            "binance.subscribe_batch must not exceed binance.streams_per_connection",
        ),
        (
            "binance.rotate_after_s",
            3_599,
            "binance.rotate_after_s must be an integer in 3600..86399",
        ),
        (
            "binance.rotate_after_s",
            86_400,
            "binance.rotate_after_s must be an integer in 3600..86399",
        ),
        (
            "binance.rotate_after_s",
            86_370,
            "binance.rotate_after_s + binance.overlap_s must stay below the 24 h connection life",
        ),
        ("binance.overlap_s", 0, "binance.overlap_s must be an integer in 1..300"),
        ("binance.overlap_s", 301, "binance.overlap_s must be an integer in 1..300"),
        (
            "bybit.args_chars_per_connection",
            999,
            "bybit.args_chars_per_connection must be an integer in 1000..21000",
        ),
        (
            "bybit.args_chars_per_connection",
            21_001,
            "bybit.args_chars_per_connection must be an integer in 1000..21000",
        ),
        ("okx.requests_per_hour", 0, "okx.requests_per_hour must be an integer in 1..480"),
        ("okx.requests_per_hour", 481, "okx.requests_per_hour must be an integer in 1..480"),
        ("storage.warn_days", 0, "storage.warn_days must be an integer in 1..3650"),
        ("storage.warn_days", "60", "storage.warn_days must be an integer in 1..3650"),
        (
            "prune.binance.min_age_days",
            0,
            "prune.binance.min_age_days must be an integer in 1..3650",
        ),
        ("max_drop_fraction", 0.0, "max_drop_fraction must be a number strictly between 0 and 1"),
        ("max_drop_fraction", 1.0, "max_drop_fraction must be a number strictly between 0 and 1"),
        ("max_drop_fraction", 1, "max_drop_fraction must be a number strictly between 0 and 1"),
        ("max_drop_fraction", "0.1", "max_drop_fraction must be a number strictly between 0 and 1"),
        ("max_drop_fraction", True, "max_drop_fraction must be a number strictly between 0 and 1"),
        ("max_drop_fraction", None, "max_drop_fraction must be a number strictly between 0 and 1"),
    ],
)
def test_live_settings_refuse_each_value_out_of_its_range(
    tmp_path: Path, dotted: str, value: object, message: str
) -> None:
    config = _mutated(dotted, value)
    assert recorder.live_config_problem(config) == message
    path = _write_live(tmp_path, config)
    with pytest.raises(recorder.LiveConfigError) as caught:
        recorder.load_live_config(path)
    assert str(caught.value) == f"{path}: {message}"


@pytest.mark.parametrize(
    "changes",
    [
        {"catalogue_refresh_s": 60, "max_drop_fraction": 0.999},
        {"catalogue_refresh_s": 86_400, "max_drop_fraction": 1e-9},
        {"binance.streams_per_connection": 1_024, "binance.subscribe_batch": 1_024},
        {"binance.streams_per_connection": 1, "binance.subscribe_batch": 1},
        {"binance.rotate_after_s": 86_369, "binance.overlap_s": 30},
        {"binance.rotate_after_s": 86_398, "binance.overlap_s": 1},
        {"binance.rotate_after_s": 3_600, "binance.overlap_s": 300},
        {"bybit.args_chars_per_connection": 1_000, "okx.requests_per_hour": 1},
        {"bybit.args_chars_per_connection": 21_000, "okx.requests_per_hour": 480},
        {"storage.warn_days": 3_650, "prune.binance.min_age_days": 1},
        {"storage.warn_days": 1, "prune.binance.min_age_days": 3_650},
    ],
)
def test_live_settings_accept_every_range_boundary(changes: dict[str, object]) -> None:
    config = copy.deepcopy(LIVE_DEFAULT)
    for dotted, value in changes.items():
        _set(config, dotted, value)
    assert recorder.live_config_problem(config) == ""


def test_live_settings_file_refuses_unreadable_text_and_duplicate_keys(tmp_path: Path) -> None:
    text = json.dumps(LIVE_DEFAULT)
    duplicate = text.replace('"schema": 1,', '"schema": 1, "schema": 1,', 1)
    assert duplicate != text
    cases: dict[str, tuple[bytes | None, str]] = {
        "malformed.json": (b"{", ""),
        "empty.json": (b"", ""),
        "duplicate.json": (duplicate.encode(), "duplicate key in the live settings file"),
        "list.json": (b"[]", "the settings must be an object with exactly the keys ["),
        "missing.json": (None, ""),
    }
    for name, (body, fragment) in cases.items():
        path = tmp_path / name
        if body is not None:
            path.write_bytes(body)
        with pytest.raises(recorder.LiveConfigError) as caught:
            recorder.load_live_config(path)
        assert str(caught.value).startswith(f"{path}: ")
        assert fragment in str(caught.value)
    assert not (tmp_path / "missing.json").exists()


def test_check_config_exit_codes_and_takes_no_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _refuse_lock(monkeypatch)
    valid = _write_live(tmp_path / "valid", LIVE_DEFAULT)
    invalid = _write_live(tmp_path / "invalid", _mutated("binance.state", "on"))
    absent = tmp_path / "absent.json"
    assert _main(monkeypatch, ["check-config", str(valid)]) == 0
    assert capsys.readouterr().out == f"LIVE CONFIG OK: {valid}\n"
    assert _main(monkeypatch, ["check-config", str(invalid)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f'LIVE CONFIG INVALID: {invalid}: binance.state must be "pinned"\n'
    assert _main(monkeypatch, ["check-config", str(absent)]) == 1
    assert capsys.readouterr().err.startswith(f"LIVE CONFIG INVALID: {absent}: ")
    assert sorted(path.name for path in tmp_path.iterdir()) == ["invalid", "valid"]


@pytest.mark.parametrize(
    "argv",
    [
        ["live", "--venue", "okx"],
        ["live", "--config", "live.json"],
        ["ratios", "--venue", "bybit", "--config", "live.json"],
        ["history", "--config", "live.json"],
        ["live", "--venue", "kraken", "--config", "live.json"],
        ["check-config"],
        ["check-config", "live.json", "--venue", "okx", "--config", "live.json"],
        ["history", "live.json"],
    ],
)
def test_live_venue_cli_refuses_foreign_or_incomplete_arguments(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    _refuse_lock(monkeypatch)
    monkeypatch.setattr("sys.argv", ["public-market", *argv])
    with pytest.raises(SystemExit) as exited:
        recorder.main()
    assert exited.value.code == 2
    assert "error:" in capsys.readouterr().err


def _inventory(folder: Path) -> tuple[Path, list[str]]:
    pinned = [f"C{i}USDT" for i in range(59, 9, -1)]
    path = folder / "symbols.json"
    recorder.publish_bytes(path, recorder.canonical({"schema": 1, "symbols": pinned}))
    return path, pinned


@pytest.mark.parametrize("venue", [None, "binance", "bybit", "okx"])
def test_main_runs_each_venue_worker_under_its_own_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, venue: str | None
) -> None:
    root = tmp_path / "recording"
    symbols, pinned = _inventory(tmp_path)
    config = _write_live(tmp_path / "settings", LIVE_DEFAULT)
    events: list[str] = []
    calls: list[tuple[Path, str | None, object, list[str] | None]] = []
    real_take, real_share = recorder.take_lock, recorder.share_lock

    @contextlib.contextmanager
    def exclusive(path: Path, name: str) -> Iterator[TextIO]:
        with real_take(path, name) as handle:
            events.append(f"exclusive {name}")
            yield handle
        events.append(f"released {name}")

    @contextlib.contextmanager
    def shared(path: Path, name: str) -> Iterator[TextIO]:
        with real_share(path, name) as handle:
            events.append(f"shared {name}")
            yield handle
        events.append(f"released shared {name}")

    async def worker(
        root: Path, venue: str, settings: recorder.LiveSettings, symbols: list[str] | None
    ) -> None:
        events.append("recording")
        calls.append((root, venue, settings.current, symbols))

    async def combined(root: Path, symbols: list[str]) -> None:
        events.append("recording")
        calls.append((root, None, None, symbols))

    monkeypatch.setattr(recorder, "take_lock", exclusive)
    monkeypatch.setattr(recorder, "share_lock", shared)
    monkeypatch.setattr(recorder, "live_worker", worker)
    monkeypatch.setattr(recorder, "live", combined)
    argv = ["live", "--root", str(root), "--inventory", str(symbols)]
    if venue is not None:
        argv += ["--venue", venue, "--config", str(config)]
    assert _main(monkeypatch, argv) == 0
    # The shared .live.lock is taken before the venue lock, held for the worker's whole life
    # and released last; the combined live takes only its exclusive .live.lock, as before.
    assert events == (
        ["exclusive live", "recording", "released live"]
        if venue is None
        else [
            "shared live",
            f"exclusive live-{venue}",
            "recording",
            f"released live-{venue}",
            "released shared live",
        ]
    )
    lock = "live" if venue is None else f"live-{venue}"
    assert {path.name for path in root.iterdir()} == {f".{lock}.lock", ".live.lock"}
    expected_symbols = pinned if venue in (None, "binance") else None
    expected_settings = None if venue is None else LIVE_DEFAULT
    assert calls == [(root, venue, expected_settings, expected_symbols)]


@pytest.mark.parametrize(
    ("venue", "other"), [("binance", "bybit"), ("bybit", "okx"), ("okx", "binance")]
)
def test_combined_live_and_venue_workers_refuse_each_other_before_any_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, venue: str, other: str
) -> None:
    """Both would write trades/gaps/progress of the same venue and compact the same closed day,
    which only the process lock makes theirs (review of 1f6d08d566)."""
    root = tmp_path / "recording"
    symbols, _pinned = _inventory(tmp_path)
    config = _write_live(tmp_path / "settings", LIVE_DEFAULT)
    combined = ["live", "--root", str(root), "--inventory", str(symbols)]
    started: list[str | None] = []

    def refused(*_args: object) -> object:
        raise AssertionError("a refused recorder must not start recording")

    async def worker(_root: Path, venue: str, *_args: object) -> None:
        started.append(venue)

    def run_worker(name: str) -> int:
        return _main(monkeypatch, [*combined, "--venue", name, "--config", str(config)])

    monkeypatch.setattr(recorder, "live", refused)
    monkeypatch.setattr(recorder, "live_worker", refused)
    with recorder.take_lock(root, "live"), pytest.raises(BlockingIOError):
        run_worker(venue)
    # Refused at its shared hold, before its own venue lock file existed.
    assert [path.name for path in root.iterdir()] == [".live.lock"]
    with recorder.share_lock(root, "live"), recorder.take_lock(root, f"live-{venue}"):
        with pytest.raises(BlockingIOError):
            _main(monkeypatch, combined)
        with pytest.raises(BlockingIOError):
            run_worker(venue)
        monkeypatch.setattr(recorder, "live_worker", worker)
        assert run_worker(other) == 0
    assert started == [other]
    assert {path.name for path in root.iterdir()} == {
        ".live.lock",
        f".live-{venue}.lock",
        f".live-{other}.lock",
    }


def test_venue_worker_with_invalid_settings_refuses_before_its_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _refuse_lock(monkeypatch)
    config = _write_live(tmp_path, _mutated("bybit.raw", "on"))
    root = tmp_path / "recording"
    argv = ["live", "--venue", "bybit", "--config", str(config), "--root", str(root)]
    assert _main(monkeypatch, argv) == 1
    assert capsys.readouterr().err == f'LIVE CONFIG INVALID: {config}: bybit.raw must be "off"\n'
    assert not root.exists()


def test_venue_worker_locks_coexist_but_exclude_the_combined_live_and_their_own_venue(
    tmp_path: Path,
) -> None:
    # A running combined live refuses every venue worker's shared hold.
    with recorder.mode_locks(tmp_path, "live", None):
        for venue in ("binance", "bybit", "okx"):
            with pytest.raises(BlockingIOError), recorder.mode_locks(tmp_path, "live", venue):
                pass
    # Workers of different venues coexist; the combined live and the same venue are refused.
    with (
        recorder.mode_locks(tmp_path, "live", "binance"),
        recorder.mode_locks(tmp_path, "live", "bybit"),
    ):
        with pytest.raises(BlockingIOError), recorder.mode_locks(tmp_path, "live", None):
            pass
        with pytest.raises(BlockingIOError), recorder.mode_locks(tmp_path, "live", "binance"):
            pass
        with recorder.mode_locks(tmp_path, "live", "okx"):
            pass
    # One worker left still refuses the combined live; with none left it starts again.
    with recorder.mode_locks(tmp_path, "live", "okx"), pytest.raises(BlockingIOError):
        recorder.take_lock(tmp_path, "live")
    with recorder.mode_locks(tmp_path, "live", None):
        pass
    # Every other mode keeps its own exclusive lock only.
    with recorder.mode_locks(tmp_path, "ratios", None), pytest.raises(BlockingIOError):
        recorder.take_lock(tmp_path, "ratios")
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        ".live-binance.lock",
        ".live-bybit.lock",
        ".live-okx.lock",
        ".live.lock",
        ".ratios.lock",
    ]


@pytest.mark.parametrize(
    ("venue", "dotted", "value", "symbols"),
    [
        ("binance", None, None, None),
        ("binance", "binance.state", "on", ["BTCUSDT"]),
        ("bybit", "bybit.raw", "on", None),
        ("okx", "okx.state", "measure", None),
    ],
)
def test_venue_scope_this_release_does_not_implement_is_refused_before_any_job(
    tmp_path: Path, venue: str, dotted: str | None, value: object, symbols: list[str] | None
) -> None:
    config = copy.deepcopy(LIVE_DEFAULT) if dotted is None else _mutated(dotted, value)
    with pytest.raises(ValueError, match=r"is not implemented by this release"):
        recorder._venue_job(tmp_path, venue, config, symbols)
    assert not list(tmp_path.iterdir())


def test_invalid_settings_reread_keeps_the_last_valid_settings(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = _write_live(tmp_path, LIVE_DEFAULT)
    settings = recorder.LiveSettings(path)
    bodies = [
        b"{",
        b"",
        json.dumps(_mutated("okx.state", "on")).encode(),
        json.dumps(_mutated("binance.extra", 1)).encode(),
    ]
    with caplog.at_level(logging.WARNING, logger="public-market"):
        for body in bodies:
            recorder.publish_bytes(path, body, replace=True)
            assert settings.reload() is False
            assert settings.current == LIVE_DEFAULT
        path.unlink()
        assert settings.reload() is False
        assert settings.current == LIVE_DEFAULT
    assert caplog.text.count("keeping the last valid settings") == len(bodies) + 1
    changed = _mutated("storage.warn_days", 30)
    _write_live(tmp_path, changed)
    assert settings.reload() is True
    assert settings.current == changed
    assert settings.reload() is False


def test_okx_off_worker_stays_idle_and_rereads_its_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert recorder.SETTINGS_REREAD_S == 60
    path = _write_live(tmp_path / "settings", LIVE_DEFAULT)
    settings = recorder.LiveSettings(path)
    changed = _mutated("okx.requests_per_hour", 300)
    real_reload = recorder.LiveSettings.reload
    reloads: list[bool] = []
    root = tmp_path / "recording"

    def refused(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("an idle OKX worker must not connect or request")

    async def run() -> None:
        loop = asyncio.get_running_loop()
        seen = asyncio.Event()

        def observed(owner: recorder.LiveSettings) -> bool:
            result = real_reload(owner)
            reloads.append(result)
            if result:
                loop.call_soon_threadsafe(seen.set)
            return result

        monkeypatch.setattr(recorder.LiveSettings, "reload", observed)
        # Functional re-read interval instead of the production minute (golden rule 3).
        monkeypatch.setattr(recorder, "SETTINGS_REREAD_S", 0.001)
        worker = asyncio.create_task(recorder.live_worker(root, "okx", settings, None))
        try:
            await asyncio.to_thread(
                recorder.publish_bytes, path, json.dumps(changed).encode(), replace=True
            )
            await asyncio.wait_for(seen.wait(), WAIT_S)
            assert not worker.done()
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    monkeypatch.setattr(websockets, "connect", refused)
    monkeypatch.setattr(recorder, "PublicHTTP", refused)
    asyncio.run(run())
    assert settings.current == changed
    assert True in reloads
    assert not root.exists()


def _bybit_takers(folder: Path, root: Path, *, worker: bool) -> Coroutine[Any, Any, None]:
    """The combined live's bybit_stream or the 'live --venue bybit' worker with raw 'off'."""
    if not worker:
        return recorder.bybit_stream(root)
    settings = recorder.LiveSettings(_write_live(folder / "settings", LIVE_DEFAULT))
    return recorder.live_worker(root, "bybit", settings, None)


def _digest(symbols: list[str]) -> str:
    """sha256 of the canonical JSON symbol list, written out (not the recorder's helper)."""
    body = json.dumps(symbols, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(body).hexdigest()


def _assert_taker_buckets_only(root: Path, *, worker: bool = False) -> None:
    """Today's Bybit output: one observed taker bucket, its connection's progress, a first-start
    gap and no trades/bybit rows (raw 'off'); the four crypto symbols fit one connection (c00).
    The venue worker also keeps its status beside the progress files (LIVE-DESIGN 5.3)."""
    symbols = BYBIT_LIVE_SCOPE
    assert _rows(root / "ratios/bybit/taker_observed/BTCUSDT/5min") == [
        {
            "ts": 1_700_000_100_000,
            "symbol": "BTCUSDT",
            "buy_base": "0.003",
            "sell_base": "0.001",
            "buy_quote": "0.30003",
            "sell_quote": "0.10002",
            "observed_trades": 2,
            "first_trade_ms": 1_700_000_100_000,
            "last_trade_ms": 1_700_000_100_001,
            "coverage": "observed_live_stream",
            "buy_sell_base_ratio": "3",
        }
    ]
    assert sorted(path.name for path in root.iterdir()) == [
        "catalogue",
        "gaps",
        "progress",
        "ratios",
    ]
    # The first layout is generation 1: progress/streams/bybit/c00-1.json.
    assert sorted(path.name for path in (root / "progress/streams/bybit").iterdir()) == [
        "c00-1.json",
        *(["status.json"] if worker else []),
    ]
    progress = json.loads((root / "progress/streams/bybit/c00-1.json").read_bytes())
    assert type(progress["opened_ms"]) is int
    # A first start's connection saves the start as its coverage (no member was recorded
    # before); the fixture's trade (2023) is older, so it does not move it.
    assert progress == {
        "latest_ms": json.loads((root / "progress/catalogue/bybit.json").read_bytes())["change"][
            "ms"
        ],
        "symbols": symbols,
        "symbols_sha256": _digest(symbols),
        "opened_ms": progress["opened_ms"],
        "refused": {},
    }
    assert not (root / "progress/streams/bybit.json").exists()
    assignment = json.loads((root / "progress/catalogue/bybit.json").read_bytes())
    change = assignment.pop("change")
    assert assignment == {
        "schema": 1,
        "args_chars_per_connection": 15_000,
        "generation": 1,
        "connections": {"c00": symbols},
    }
    # The first start carries and journals its set as added, with the catalogue's digest.
    source = _canonical_sha256(BYBIT_LIVE_PAGES)
    assert type(change["ms"]) is int
    assert change == {"ms": change["ms"], "added": symbols, "removed": [], "source_sha256": source}
    assert _rows(root / "catalogue/bybit") == [
        {
            "ts": change["ms"],
            "data": {
                "added": symbols,
                "removed": [],
                "assignment_sha256": _assignment_sha256(root),
                "source_sha256": source,
            },
        }
    ]
    [gap] = _rows(root / "gaps/bybit")
    assert gap["data"]["to_ms"] >= gap["data"]["from_ms"]
    assert gap["data"]["conn"] == "c00"
    assert gap["data"]["symbols"] == symbols
    assert gap["data"]["symbols_sha256"] == _digest(symbols)


# Today's Bybit recording under the combined live's bybit_stream and under the venue worker:
# one publicTrade subscription of the crypto scope (DATA-TOOLS-DESIGN-ANSWERS-20261127 (1): the
# stock, ETF, commodity and forex perpetuals are not subscribed) feeding the taker buckets.
@pytest.mark.parametrize("worker", [False, True], ids=["bybit_stream", "live-venue-bybit"])
def test_bybit_taker_buckets_from_one_subscription_without_raw_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, worker: bool
) -> None:
    _room(monkeypatch)
    root = tmp_path / "recording"
    catalogue = PublicPeer(list(BYBIT_LIVE_PAGES))
    subscriptions: list[object] = []
    connections = 0

    async def run() -> None:
        saved = asyncio.Event()
        original_publish = recorder.Journal.publish

        def observed_publish(owner: recorder.Journal, area: str, rows: list[dict[str, Any]]) -> int:
            count = original_publish(owner, area, rows)
            if area.startswith("ratios/bybit/taker_observed/"):
                saved.set()
            return count

        monkeypatch.setattr(recorder.Journal, "publish", observed_publish)

        async def peer(ws: ServerConnection) -> None:
            nonlocal connections
            connections += 1
            subscriptions.append(json.loads(await ws.recv()))
            await ws.send(json.dumps({"success": True, "ret_msg": "", "op": "subscribe"}))
            await ws.send(json.dumps(BYBIT_TRADE_FRAME))
            await ws.wait_closed()

        real_connect = websockets.connect
        async with websockets.serve(peer, "127.0.0.1", 0) as server:
            local_url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"

            def connect(url: str, **kwargs: Any) -> Any:
                assert url == "wss://stream.bybit.com/v5/public/linear"
                return real_connect(local_url, **kwargs)

            monkeypatch.setattr(websockets, "connect", connect)
            monkeypatch.setattr(recorder, "PublicHTTP", lambda: catalogue)
            task = asyncio.create_task(_bybit_takers(tmp_path, root, worker=worker))
            observer = asyncio.create_task(saved.wait())
            try:
                done, _pending = await asyncio.wait(
                    {task, observer}, timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
                )
                if task in done:
                    await task
                    pytest.fail("Bybit recording ended before a durable taker bucket")
                assert observer in done
            finally:
                task.cancel()
                observer.cancel()
                await asyncio.gather(task, observer, return_exceptions=True)

    asyncio.run(run())
    assert connections == 1
    assert subscriptions == [
        {
            "op": "subscribe",
            "args": [f"publicTrade.{symbol}" for symbol in BYBIT_LIVE_SCOPE],
            "req_id": "c00-1",
        }
    ]
    assert catalogue.calls == BYBIT_READS
    _assert_taker_buckets_only(root, worker=worker)
    if worker:
        _assert_bybit_worker_counts(root)


def _assert_bybit_worker_counts(root: Path) -> None:
    """The worker's status counts the pool's two frames and every publication of the pool's
    Journal (catalogue change, gap, taker bucket); its storage file holds the same bytes."""
    hours = _status(root, "bybit")["hours"]
    assert sum(hour["messages"] for hour in hours) == 2
    assert sum(hour["rows"] for hour in hours) == len(_rows(root)) == 3
    published = sum(hour["compressed_bytes"] for hour in hours)
    assert published == _gz_bytes(root, ".")
    assert sum(_storage(root, "bybit")["days"].values()) == published


def _catalogue_rows(names: list[str]) -> list[dict[str, Any]]:
    return [
        _instrument((name, "LinearPerpetual", "Trading", name[:-4], "USDT", "", "0", "0"))
        for name in names
    ]


def test_empty_bybit_catalogue_never_connects_and_is_retried_by_the_venue_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    root = tmp_path / "recording"
    settings = recorder.LiveSettings(_write_live(tmp_path / "settings", LIVE_DEFAULT))
    requests = 0
    sleep = asyncio.sleep

    def refused(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("an empty Bybit catalogue must never connect")

    async def run() -> None:
        retried = asyncio.Event()

        class Catalogue:
            async def get(
                self, venue: str, path: str, _params: dict[str, str] | None = None
            ) -> object:
                nonlocal requests
                assert (venue, path) == ("bybit", "/v5/market/instruments-info")
                requests += 1
                # Each catalogue read is two requests (default and PreLaunch): the third is the
                # retry, after the first read's refusal was logged.
                if requests == 3:
                    retried.set()
                return {"result": {"list": [], "nextPageCursor": ""}}

        async def functional_sleep(_seconds: float) -> None:
            await sleep(0.001)

        monkeypatch.setattr(recorder, "PublicHTTP", Catalogue)
        monkeypatch.setattr(asyncio, "sleep", functional_sleep)
        worker = asyncio.create_task(recorder.live_worker(root, "bybit", settings, None))
        try:
            await asyncio.wait_for(retried.wait(), WAIT_S)
            assert not worker.done()
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    monkeypatch.setattr(websockets, "connect", refused)
    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(run())
    assert requests >= 3
    assert "Bybit subscription requires a nonempty instrument catalogue" in caplog.text
    # Only the worker's status and storage files, written at its stop: no connection, no row.
    files = sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())
    assert files == ["progress/storage/bybit.json", "progress/streams/bybit/status.json"]
    assert all(hour["messages"] == hour["rows"] == 0 for hour in _status(root, "bybit")["hours"])


def test_combined_live_still_runs_pinned_binance_and_bybit_takers_in_one_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pinned = [f"C{i}USDT" for i in range(59, 9, -1)]
    started: dict[str, tuple[Path, list[str]]] = {}
    caps: list[int] = []
    rules: list[recorder.CatalogueRules] = []
    catalogue = PublicPeer(list(BYBIT_LIVE_PAGES))

    async def run() -> None:
        both = asyncio.Event()

        async def fake_stream(root: Path, symbols: list[str], venue: str) -> None:
            started[venue] = (root, list(symbols))
            if len(started) == 2:
                both.set()
            await asyncio.Event().wait()

        async def fake_pool(pool: recorder.BybitPool) -> None:
            caps.append(pool.cap)
            rules.append(pool.rules())
            await fake_stream(pool.root, pool.symbols, "bybit")

        monkeypatch.setattr(recorder, "stream", fake_stream)
        monkeypatch.setattr(recorder.BybitPool, "run", fake_pool)
        monkeypatch.setattr(recorder, "PublicHTTP", lambda: catalogue)
        task = asyncio.create_task(recorder.live(tmp_path, pinned))
        try:
            await asyncio.wait_for(both.wait(), WAIT_S)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
    assert started == {
        "binance": (tmp_path, pinned),
        "bybit": (tmp_path, BYBIT_LIVE_SCOPE),
    }
    # The combined live reads no settings file: its Bybit pool keeps the shipped default cap and
    # catalogue rules (300 s, 0.10).
    assert caps == [15_000]
    assert rules == [recorder.CatalogueRules(300, 0.1)]


def test_stream_records_binance_only_and_leaves_bybit_to_its_pool(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Bybit runs on BybitPool"):
        asyncio.run(recorder.stream(tmp_path / "recording", ["BTCUSDT"], "bybit"))
    assert not (tmp_path / "recording").exists()


# --- Bybit connection pool (LIVE-DESIGN 4.1 Bybit, 4.2, 4.4, 5.3) ------------------------------
# Every topic '"publicTrade.C0000USDT"' is 23 characters and json.dumps separates two by ", ", so
# a list of n such topics is exactly 25 n characters: the arithmetic below is written out.
SYNTHETIC = [f"C{i:04d}USDT" for i in range(1000)]
# A topic '"publicTrade.AAAUSDT"' is 21 characters, a list of n of them 23 n characters: a cap of
# 100 holds four symbols per connection and a cap of 50 holds two.
FIVE = ["AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT", "EEEUSDT"]
TRADE_MS = 1_700_000_100_000
# The documented linear subscribe acknowledgement (docs/v5/ws/connect).
BYBIT_ACK = {"success": True, "ret_msg": "", "conn_id": "test", "req_id": "", "op": "subscribe"}
# The same answer shape with success false; the page shows no failure text, so ret_msg is a sample.
BYBIT_REFUSAL = {
    "success": False,
    "ret_msg": "error:handler not found",
    "conn_id": "test",
    "req_id": "",
    "op": "subscribe",
}


class _StopDriveError(Exception):
    """Ends a driven reconnect loop from inside its sleep."""


def _trade_frame(symbol: str, identity: str, stamp: int = TRADE_MS) -> dict[str, Any]:
    """One publicTrade frame (by default of a closed five-minute bucket): a buy, a sell one
    millisecond later and a repeated id."""
    buy = {"T": stamp, "s": symbol, "S": "Buy", "v": "0.003", "p": "100.01", "i": identity + "a"}
    sell = {
        "T": stamp + 1,
        "s": symbol,
        "S": "Sell",
        "v": "0.001",
        "p": "100.02",
        "i": identity + "b",
    }
    return {"topic": f"publicTrade.{symbol}", "type": "snapshot", "data": [buy, sell, buy]}


class BybitPeer:
    """A fake Bybit public linear endpoint. Per connection it records the subscribe request, sends
    the next scripted answer (default the documented ack) and, after an ack, one trade frame per
    subscribed topic whose ids carry the connection number, so no trade repeats across them.

    At each acknowledged subscription it also records which of its topics are already subscribed
    on a connection that is still OPEN on the server side (a closing client has sent its close
    frame, so the server sees CLOSING or CLOSED before the client may open a successor). A
    subscription holding one of refused_topics is refused every time (counted in refusals)."""

    def __init__(
        self,
        answers: list[dict[str, Any]] | None = None,
        *,
        trades: bool = True,
        trade_ms: int = TRADE_MS,
        refused_topics: frozenset[str] = frozenset(),
    ) -> None:
        self.answers = list(answers or [])
        self.trades = trades
        self.trade_ms = trade_ms
        self.refused_topics = refused_topics
        self.refusals = 0
        self.connections = 0
        self.subscriptions: list[dict[str, Any]] = []
        self.sent: list[dict[str, Any]] = []
        self.sockets: dict[int, tuple[ServerConnection, list[str]]] = {}
        self.overlaps: list[list[str]] = []

    async def serve(self, ws: ServerConnection) -> None:
        self.connections += 1
        number = self.connections
        request = json.loads(await ws.recv())
        if self.refused_topics & set(request["args"]):
            self.refusals += 1
            answer = BYBIT_REFUSAL
        else:
            answer = self.answers.pop(0) if self.answers else BYBIT_ACK
        await ws.send(json.dumps(answer))
        if answer["success"]:
            topics = list(request["args"])
            self.overlaps.append(sorted(set(self.open_topics()) & set(topics)))
            self.sockets[number] = (ws, topics)
            self.subscriptions.append(request)
            if self.trades:
                for topic in topics:
                    symbol = topic.removeprefix("publicTrade.")
                    frame = _trade_frame(symbol, f"{number}-", self.trade_ms)
                    self.sent.append(frame)
                    await ws.send(json.dumps(frame))
        await ws.wait_closed()

    def topics(self) -> list[str]:
        return [topic for request in self.subscriptions for topic in request["args"]]

    def open_topics(self) -> list[str]:
        """The topics of every subscribed connection still OPEN on the server side."""
        return [
            topic
            for ws, topics in self.sockets.values()
            if ws.state is State.OPEN
            for topic in topics
        ]


@contextlib.asynccontextmanager
async def _bybit_endpoint(
    monkeypatch: pytest.MonkeyPatch, peer: BybitPeer | RefreshPeer
) -> AsyncIterator[None]:
    """Serve peer on 127.0.0.1 and route the recorder's Bybit stream URL to it."""
    real_connect = websockets.connect
    async with websockets.serve(peer.serve, "127.0.0.1", 0) as server:
        local_url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"

        def connect(url: str, **kwargs: Any) -> Any:
            assert url == "wss://stream.bybit.com/v5/public/linear"
            return real_connect(local_url, **kwargs)

        monkeypatch.setattr(websockets, "connect", connect)
        yield


def _functional_pacing(monkeypatch: pytest.MonkeyPatch) -> None:
    # Functional flush tick and attempt spacing instead of the production second (golden rule 3).
    monkeypatch.setattr(recorder, "POOL_TICK_S", 0.01)
    monkeypatch.setattr(recorder, "CONNECT_SPACING_S", 0.01)


async def _until(condition: Callable[[], bool], task: asyncio.Task[None]) -> None:
    """Wait with a real tick (lesson 5) until condition holds; a recording task that ends first
    fails the test with its own error."""

    async def poll() -> None:
        while not condition():
            if task.done():
                await task
                pytest.fail("the Bybit recording ended before the awaited state")
            await asyncio.sleep(0.01)

    await asyncio.wait_for(poll(), WAIT_S)


async def _stop(task: asyncio.Task[None]) -> None:
    """Cancel the recording and require that it ends cancelled, within the functional wait (a
    recording that turns the cancellation into a retry times out here)."""
    task.cancel()
    [outcome] = await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), WAIT_S)
    if not isinstance(outcome, asyncio.CancelledError):
        pytest.fail(f"the Bybit recording ended with {outcome!r}")


def _gap_rows(root: Path) -> list[dict[str, Any]]:
    return [row["data"] for row in _rows(root / "gaps/bybit")]


def _progress(root: Path, key: str) -> dict[str, Any]:
    """A connection's progress file in the generation the durable assignment names ({} while
    either is missing): progress/streams/bybit/<conn>-<generation>.json."""
    try:
        generation = _assignment(root)["generation"]
    except FileNotFoundError:
        return {}
    path = root / "progress/streams/bybit" / f"{key}-{generation}.json"
    value: dict[str, Any] = json.loads(path.read_bytes()) if path.exists() else {}
    return value


def _progress_files(root: Path) -> list[str]:
    return sorted(path.name for path in (root / "progress/streams/bybit").iterdir())


def _assignment(root: Path) -> dict[str, Any]:
    value: dict[str, Any] = json.loads((root / "progress/catalogue/bybit.json").read_bytes())
    return value


def _layout_record(root: Path) -> dict[str, Any]:
    """The assignment without the change of the recorded set it carries."""
    value = _assignment(root)
    del value["change"]
    return value


def _taker_files(root: Path) -> int:
    return len(list((root / "ratios/bybit/taker_observed").rglob("*.jsonl.gz")))


def _layout(pool: recorder.BybitPool) -> dict[str, list[str]]:
    return {key: connection.symbols for key, connection in pool.connections.items()}


@pytest.mark.parametrize("cap", [1_000, 5_000, 15_000, 21_000])
def test_bybit_split_keeps_each_connection_under_the_cap_and_every_topic_once(cap: int) -> None:
    layout = recorder.split_connections(list(reversed(SYNTHETIC)), cap)
    per_connection = (cap - 1) // 25
    assert list(layout) == [f"c{index:02d}" for index in range(len(layout))]
    assert len(layout) == -(-len(SYNTHETIC) // per_connection)
    for members in layout.values():
        chars = len(json.dumps([f"publicTrade.{symbol}" for symbol in members]))
        assert chars < cap
        assert chars < 21_000
    # Filled in sorted order, every connection but the last full; each symbol exactly once.
    sizes = [len(members) for members in layout.values()]
    assert sizes[:-1] == [per_connection] * (len(layout) - 1)
    assert [symbol for members in layout.values() for symbol in members] == SYNTHETIC


def test_catalogue_above_bybits_limit_is_split_instead_of_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Today's catalogue is 20,182 of Bybit's 21,000 characters (2026-11-29); a larger one used to
    stop Bybit recording. The worker now splits it at the setting (15,000): 599 + 401 topics."""
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    root = tmp_path / "recording"
    settings = recorder.LiveSettings(_write_live(tmp_path / "settings", LIVE_DEFAULT))
    assert len(json.dumps([f"publicTrade.{name}" for name in SYNTHETIC])) == 25_000
    page = _instruments_page(_catalogue_rows(SYNTHETIC))
    catalogue = PublicPeer([_instruments_page([]), page])
    peer = BybitPeer(trades=False)

    async def run() -> None:
        monkeypatch.setattr(recorder, "PublicHTTP", lambda: catalogue)
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(recorder.live_worker(root, "bybit", settings, None))
            try:
                await _until(lambda: len(peer.subscriptions) == 2, task)
            finally:
                await _stop(task)

    asyncio.run(run())
    assert peer.connections == 2
    assert all(request["op"] == "subscribe" for request in peer.subscriptions)
    assert sorted(len(request["args"]) for request in peer.subscriptions) == [401, 599]
    assert all(len(json.dumps(request["args"])) < 15_000 for request in peer.subscriptions)
    assert Counter(peer.topics()) == Counter(f"publicTrade.{name}" for name in SYNTHETIC)
    assert _layout_record(root) == {
        "schema": 1,
        "args_chars_per_connection": 15_000,
        "generation": 1,
        "connections": {"c00": SYNTHETIC[:599], "c01": SYNTHETIC[599:]},
    }
    assert _assignment(root)["change"]["added"] == SYNTHETIC
    # Neither connection delivered a trade: each stopped with its own open gap row.
    stopped = sorted((row["conn"], row["to_ms"], len(row["symbols"])) for row in _gap_rows(root))
    assert stopped == [("c00", None, 599), ("c01", None, 401)]


def test_stable_assignment_keeps_symbols_moves_none_on_removal_and_fills_the_roomiest() -> None:
    previous = {"c00": ["AAAUSDT", "BBBUSDT", "CCCUSDT"], "c01": ["DDDUSDT"]}
    added = ["EEEUSDT", "FFFUSDT", "GGGUSDT", "HHHUSDT", "IIIUSDT", "JJJUSDT"]
    symbols = ["AAAUSDT", "CCCUSDT", "DDDUSDT", *added]
    # BBB removed; each new symbol joins the connection with the most room (the lower key on a
    # tie) while it stays under 100 characters (four symbols); JJJ fits neither, so c02 opens.
    assert recorder.assign_connections(previous, symbols, 100) == {
        "c00": ["AAAUSDT", "CCCUSDT", "FFFUSDT", "HHHUSDT"],
        "c01": ["DDDUSDT", "EEEUSDT", "GGGUSDT", "IIIUSDT"],
        "c02": ["JJJUSDT"],
    }
    # Removing every symbol of a connection drops only that connection.
    assert recorder.assign_connections(previous, ["AAAUSDT", "BBBUSDT", "CCCUSDT"], 100) == {
        "c00": ["AAAUSDT", "BBBUSDT", "CCCUSDT"]
    }


def test_assignment_survives_a_restart_and_a_symbol_add_or_remove(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    first = recorder.BybitPool(tmp_path, FIVE, lambda: 100)
    first.plan()
    layout = {"c00": FIVE[:4], "c01": FIVE[4:]}
    assert _layout(first) == layout
    assert _layout_record(tmp_path) == {
        "schema": 1,
        "args_chars_per_connection": 100,
        "generation": 1,
        "connections": layout,
    }
    again = recorder.BybitPool(tmp_path, list(reversed(FIVE)), lambda: 100)
    again.plan()
    assert _layout(again) == layout
    # AAA removed, FFF and GGG new: kept symbols keep their keys, the new ones go to c01 (room).
    changed = recorder.BybitPool(tmp_path, [*FIVE[1:], "FFFUSDT", "GGGUSDT"], lambda: 100)
    changed.plan()
    expected = {"c00": FIVE[1:4], "c01": ["EEEUSDT", "FFFUSDT", "GGGUSDT"]}
    assert _layout(changed) == expected
    assert _assignment(tmp_path)["connections"] == expected
    # Every start publishes a new generation and removes the older generations' files.
    assert _assignment(tmp_path)["generation"] == 3
    assert _progress_files(tmp_path) == ["c00-3.json", "c01-3.json"]
    for key, members in expected.items():
        assert _progress(tmp_path, key)["symbols"] == members
        assert _progress(tmp_path, key)["symbols_sha256"] == _digest(members)


def test_cap_change_at_start_resplits_from_each_symbols_saved_coverage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _room(monkeypatch)
    first = recorder.BybitPool(tmp_path, FIVE, lambda: 100)
    first.plan()
    for key, latest in (("c00", 1_000), ("c01", 2_000)):
        first.connections[key].latest = latest
        first._save(first.connections[key])
    resplit = recorder.BybitPool(tmp_path, FIVE, lambda: 50)
    with caplog.at_level(logging.WARNING, logger="public-market"):
        resplit.plan()
    assert "bybit args cap 100 -> 50: full re-split" in caplog.text
    # Each new connection's gap starts at the oldest saved coverage of its symbols.
    assert {key: (c.symbols, c.latest, c.down_since) for key, c in resplit.connections.items()} == {
        "c00": (FIVE[:2], 1_000, 1_000),
        "c01": (FIVE[2:4], 1_000, 1_000),
        "c02": (FIVE[4:], 2_000, 2_000),
    }
    assert _assignment(tmp_path)["args_chars_per_connection"] == 50
    assert _progress_files(tmp_path) == ["c00-2.json", "c01-2.json", "c02-2.json"]
    assert _progress(tmp_path, "c02") == {
        "latest_ms": 2_000,
        "symbols": FIVE[4:],
        "symbols_sha256": _digest(FIVE[4:]),
        "opened_ms": None,
        "refused": {},
    }


def _slow_resplit_stops(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Make a re-split's stop of its affected connections take 50 ms more (a slow close
    handshake) and record the time each such stop began."""
    real_stop = recorder.BybitPool._stop
    begun: list[int] = []

    async def slow_stop(pool: recorder.BybitPool, keys: Collection[str] | None = None) -> None:
        if keys is not None:
            begun.append(recorder.now_ms())
            await asyncio.sleep(0.05)
        await real_stop(pool, keys)

    monkeypatch.setattr(recorder.BybitPool, "_stop", slow_stop)
    return begun


def _topic_lists(layout: dict[str, list[str]]) -> list[list[str]]:
    return sorted([f"publicTrade.{symbol}" for symbol in members] for members in layout.values())


def _split_gap_rows(
    root: Path, old_layout: dict[str, list[str]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The gap rows of today's shape plus conn/symbols, split into those of the old layout's
    connections and those written after the re-split."""
    rows = _gap_rows(root)
    assert all(
        set(row) == {"from_ms", "to_ms", "conn", "symbols_sha256", "symbols"} for row in rows
    )
    assert all(row["symbols_sha256"] == _digest(row["symbols"]) for row in rows)
    assert all(row["to_ms"] >= row["from_ms"] for row in rows)
    old = [row for row in rows if old_layout.get(row["conn"]) == row["symbols"]]
    return old, [row for row in rows if row not in old]


def test_cap_change_while_running_reopens_every_changed_connection_with_gap_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    stops = _slow_resplit_stops(monkeypatch)
    root = tmp_path / "recording"
    caps = [100]
    peer = BybitPeer()
    open_at_end: list[str] = []

    async def run() -> None:
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(recorder.BybitPool(root, FIVE, lambda: caps[0]).run())
            try:
                await _until(lambda: len(_gap_rows(root)) == 2, task)
                caps[0] = 50
                await _until(lambda: len(_gap_rows(root)) == 5, task)
                open_at_end.extend(peer.open_topics())
            finally:
                await _stop(task)

    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(run())
    assert (
        "bybit args cap 100 -> 50: re-split, 3 connections change (2 before, 3 after)"
        in caplog.text
    )
    old_layout = {"c00": FIVE[:4], "c01": FIVE[4:]}
    new_layout = {"c00": FIVE[:2], "c01": FIVE[2:4], "c02": FIVE[4:]}
    # A re-split changes no symbol of the recorded set: it carries no change.
    assert _assignment(root) == {
        "schema": 1,
        "args_chars_per_connection": 50,
        "generation": 2,
        "connections": new_layout,
        "change": None,
    }
    # The re-split is generation 2; generation 1's files are gone.
    assert _progress_files(root) == ["c00-2.json", "c01-2.json", "c02-2.json"]
    assert peer.connections == 5
    assert sorted(request["args"] for request in peer.subscriptions[:2]) == _topic_lists(old_layout)
    assert sorted(request["args"] for request in peer.subscriptions[2:]) == _topic_lists(new_layout)
    # Every old socket was closed before a successor subscribed: no topic was ever subscribed on
    # two open connections, and at the end each is on exactly one open connection.
    assert peer.overlaps == [[]] * 5
    assert Counter(open_at_end) == Counter(f"publicTrade.{symbol}" for symbol in FIVE)
    old, new = _split_gap_rows(root, old_layout)
    assert sorted(row["conn"] for row in old) == ["c00", "c01"]
    assert sorted((row["conn"], row["symbols"]) for row in new) == sorted(new_layout.items())
    # The re-split follows every old connection's first frame, and the new gaps start before the
    # old connections' close handshakes began (they stopped recording there).
    assert len(stops) == 1
    assert min(row["from_ms"] for row in new) >= max(row["to_ms"] for row in old)
    assert max(row["from_ms"] for row in new) <= stops[0]


def test_cap_change_with_an_identical_layout_reconnects_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    root = tmp_path / "recording"
    caps = [100]
    peer = BybitPeer()
    # 99 still holds c00's four symbols (92 characters): the same layout as at 100.
    assert len(json.dumps([f"publicTrade.{symbol}" for symbol in FIVE[:4]])) == 92
    pool = recorder.BybitPool(root, FIVE, lambda: caps[0])

    async def run() -> None:
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(pool.run())
            try:
                await _until(lambda: len(_gap_rows(root)) == 2, task)
                before = dict(pool.tasks)
                caps[0] = 99
                await _until(lambda: _assignment(root)["args_chars_per_connection"] == 99, task)
                assert pool.tasks.keys() == before.keys()
                assert all(pool.tasks[key] is before[key] for key in before)
                assert not any(job.done() for job in pool.tasks.values())
                assert Counter(peer.open_topics()) == Counter(f"publicTrade.{s}" for s in FIVE)
            finally:
                await _stop(task)

    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(run())
    assert (
        "bybit args cap 100 -> 99: re-split, 0 connections change (2 before, 2 after)"
        in caplog.text
    )
    assert peer.connections == 2
    assert len(_gap_rows(root)) == 2
    # The new cap is still recorded, as generation 2 of the unchanged layout.
    assert _assignment(root)["connections"] == {"c00": FIVE[:4], "c01": FIVE[4:]}
    assert _assignment(root)["generation"] == 2
    assert _progress_files(root) == ["c00-2.json", "c01-2.json"]


def test_cap_change_reopens_only_the_connections_whose_members_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    stops = _slow_resplit_stops(monkeypatch)
    root = tmp_path / "recording"
    caps = [100]
    peer = BybitPeer()
    long = ["A" * 19 + "USDT", "A" + "B" * 18 + "USDT"]
    short = ["CCCUSDT", "DDDUSDT", "EEEUSDT", "FFFUSDT"]

    def chars(symbols: list[str]) -> int:
        return len(json.dumps([f"publicTrade.{symbol}" for symbol in symbols]))

    # At 100: c00 = the two long symbols (78; one short more makes 101), c01 = the four short ones
    # (92). At 80: c00 is unchanged (78 < 80), c01 keeps three short ones (69), c02 opens for FFF.
    assert (chars(long), chars([*long, short[0]]), chars(short), chars(short[:3])) == (
        78,
        101,
        92,
        69,
    )
    old_layout = {"c00": long, "c01": short}
    new_layout = {"c00": long, "c01": short[:3], "c02": short[3:]}
    pool = recorder.BybitPool(root, long + short, lambda: caps[0])
    kept: list[asyncio.Task[None]] = []
    open_at_end: list[str] = []

    async def run() -> None:
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(pool.run())
            try:
                await _until(lambda: len(_gap_rows(root)) == 2, task)
                kept.append(pool.tasks["c00"])
                caps[0] = 80
                await _until(lambda: len(_gap_rows(root)) == 4, task)
                assert pool.tasks["c00"] is kept[0]
                assert not kept[0].done()
                open_at_end.extend(peer.open_topics())
            finally:
                await _stop(task)

    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(run())
    assert (
        "bybit args cap 100 -> 80: re-split, 2 connections change (2 before, 3 after)"
        in caplog.text
    )
    assert _assignment(root) == {
        "schema": 1,
        "args_chars_per_connection": 80,
        "generation": 2,
        "connections": new_layout,
        "change": None,
    }
    # c00 kept its socket and subscription; only c01 reopened and c02 opened.
    assert peer.connections == 4
    assert sorted(request["args"] for request in peer.subscriptions[:2]) == _topic_lists(old_layout)
    changed = {"c01": new_layout["c01"], "c02": new_layout["c02"]}
    assert sorted(request["args"] for request in peer.subscriptions[2:]) == _topic_lists(changed)
    assert peer.overlaps == [[]] * 4
    assert Counter(open_at_end) == Counter(f"publicTrade.{symbol}" for symbol in long + short)
    old, new = _split_gap_rows(root, old_layout)
    assert sorted(row["conn"] for row in old) == ["c00", "c01"]
    assert sorted((row["conn"], row["symbols"]) for row in new) == sorted(changed.items())
    assert len(stops) == 1
    assert min(row["from_ms"] for row in new) >= max(row["to_ms"] for row in old)
    assert max(row["from_ms"] for row in new) <= stops[0]


def test_each_connection_keeps_its_own_progress_file_and_gap_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    root = tmp_path / "recording"
    layout = {"c00": FIVE[:2], "c01": FIVE[2:4]}
    # Trades after the start (a first start's connection saves the start as its coverage): their
    # buckets stay open until the shutdown's final flush, which saves each connection's latest.
    trade_ms = recorder.now_ms() + 600_000
    peer = BybitPeer(trade_ms=trade_ms)

    async def run() -> None:
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(recorder.BybitPool(root, FIVE[:4], lambda: 50).run())
            try:
                await _until(lambda: len(_gap_rows(root)) == 2, task)
            finally:
                await _stop(task)

    asyncio.run(run())
    for key, members in layout.items():
        progress = _progress(root, key)
        assert type(progress["opened_ms"]) is int
        assert progress == {
            "latest_ms": trade_ms + 1,
            "symbols": members,
            "symbols_sha256": _digest(members),
            "opened_ms": progress["opened_ms"],
            "refused": {},
        }
    # Connected at the stop, so no stopped rows: one first-start gap row per connection.
    rows = sorted(_gap_rows(root), key=lambda row: row["conn"])
    assert [(row["conn"], row["symbols"], row["symbols_sha256"]) for row in rows] == [
        (key, members, _digest(members)) for key, members in layout.items()
    ]
    assert all(row["to_ms"] >= row["from_ms"] for row in rows)
    assert not (root / "progress/streams/bybit.json").exists()
    assert _assignment(root)["connections"] == layout


def test_legacy_progress_is_every_connections_first_gap_start_then_never_read_or_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    root = tmp_path / "recording"
    legacy = root / "progress/streams/bybit.json"
    old_stamp = 1_600_000_000_000
    recorder.publish_bytes(legacy, b'{"latest_ms":1600000000000}')
    peer = BybitPeer()

    def recorded() -> bool:
        latest = [_progress(root, key).get("latest_ms") for key in ("c00", "c01")]
        return latest == [TRADE_MS + 1] * 2 and len(_gap_rows(root)) == 2

    async def run() -> None:
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(recorder.BybitPool(root, FIVE[:4], lambda: 50).run())
            try:
                await _until(recorded, task)
            finally:
                await _stop(task)

    asyncio.run(run())
    rows = _gap_rows(root)
    assert sorted((row["conn"], row["from_ms"]) for row in rows) == [
        ("c00", old_stamp),
        ("c01", old_stamp),
    ]
    assert legacy.read_bytes() == b'{"latest_ms":1600000000000}'
    # Every connection now has its own file: a later start ignores the legacy file entirely.
    recorder.publish_bytes(legacy, b'{"latest_ms":1500000000000}', replace=True)
    restart = recorder.BybitPool(root, FIVE[:4], lambda: 50)
    restart.plan()
    assert {key: c.down_since for key, c in restart.connections.items()} == {
        "c00": TRADE_MS + 1,
        "c01": TRADE_MS + 1,
    }
    assert legacy.read_bytes() == b'{"latest_ms":1500000000000}'


def test_reconnect_jitter_stays_within_zero_and_one_second(monkeypatch: pytest.MonkeyPatch) -> None:
    draws = [recorder.reconnect_jitter() for _ in range(2_000)]
    assert all(0.0 <= draw <= 1.0 for draw in draws)
    assert len(set(draws)) > 1
    monkeypatch.setattr(secrets, "randbelow", lambda bound: bound - 1)
    assert recorder.reconnect_jitter() == 1.0
    monkeypatch.setattr(secrets, "randbelow", lambda _bound: 0)
    assert recorder.reconnect_jitter() == 0.0


def test_reconnect_backoff_doubles_from_one_to_sixty_seconds_plus_jitter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    clock = [1_000.0]
    backoffs: list[float] = []
    attempts: list[float] = []

    async def driven_sleep(seconds: float) -> None:
        clock[0] += seconds
        if seconds > 0:
            backoffs.append(seconds)
        if len(backoffs) == 8:
            raise _StopDriveError

    def refused(url: str, **_kwargs: Any) -> Any:
        assert url == "wss://stream.bybit.com/v5/public/linear"
        attempts.append(clock[0])
        raise OSError("connection refused")

    pool = recorder.BybitPool(tmp_path, ["BTCUSDT"], lambda: 15_000)
    connection = recorder.BybitConnection("c00", ["BTCUSDT"], None, None)
    monkeypatch.setattr(recorder, "monotonic_s", lambda: clock[0])
    monkeypatch.setattr(secrets, "randbelow", lambda _bound: 250)
    monkeypatch.setattr(websockets, "connect", refused)
    monkeypatch.setattr(asyncio, "sleep", driven_sleep)
    with (
        caplog.at_level(logging.WARNING, logger="public-market"),
        pytest.raises(_StopDriveError),
    ):
        asyncio.run(pool._connection(connection))
    # The attempt-slot waits are zero here (each backoff already exceeds one second).
    assert backoffs == [1.25, 2.25, 4.25, 8.25, 16.25, 32.25, 60.25, 60.25]
    assert len(attempts) == 8
    assert connection.down_since is not None
    assert caplog.text.count("bybit c00 stream disconnected: connection refused") == 8


class VirtualTime:
    """A fake monotonic clock whose sleeps overlap, as real time does: it moves to the earliest
    wake-up only after every task has reached its next sleep, so connections that are ready at
    the same instant try at the same instant unless the worker-wide attempt slot spaces them."""

    def __init__(self, start: float) -> None:
        self.now = start
        self.sleepers: list[tuple[float, int, asyncio.Future[None]]] = []
        self.order = itertools.count()

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        wake = self.now + max(0.0, seconds)
        heapq.heappush(self.sleepers, (wake, next(self.order), future))
        await future

    async def drive(self) -> None:
        while True:
            await REAL_SLEEP(0.005)
            if self.sleepers:
                self.now = max(self.now, self.sleepers[0][0])
                while self.sleepers and self.sleepers[0][0] <= self.now:
                    future = heapq.heappop(self.sleepers)[2]
                    if not future.done():
                        future.set_result(None)


def test_one_connection_attempt_per_second_for_the_whole_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    # Not named 'time': the clock tripwire reads time.monotonic / time.sleep as the host clock.
    virtual = VirtualTime(1_000.0)
    attempts: list[float] = []

    def refused(url: str, **_kwargs: Any) -> Any:
        assert url == "wss://stream.bybit.com/v5/public/linear"
        attempts.append(virtual.now)
        raise OSError("connection refused")

    pool = recorder.BybitPool(tmp_path, FIVE, lambda: 50)
    pool.plan()
    assert len(pool.connections) == 3

    async def run() -> None:
        async def attempted() -> None:
            while len(attempts) < 9:
                await REAL_SLEEP(0.01)

        driver = asyncio.create_task(virtual.drive())
        pool._start()
        try:
            await asyncio.wait_for(attempted(), WAIT_S)
        finally:
            await pool._stop()
            driver.cancel()
            await asyncio.gather(driver, return_exceptions=True)

    monkeypatch.setattr(recorder, "monotonic_s", virtual.monotonic)
    monkeypatch.setattr(recorder, "reconnect_jitter", lambda: 0.0)
    monkeypatch.setattr(websockets, "connect", refused)
    monkeypatch.setattr(asyncio, "sleep", virtual.sleep)
    asyncio.run(run())
    # The three connections start at the same instant and, with no jitter, are ready to retry
    # at the same instants after one-second backoffs: only the shared slot spaces the attempts
    # (without it the first three would all be at 1000.0).
    assert attempts[:3] == [1_000.0, 1_001.0, 1_002.0]
    assert len(attempts) >= 9
    assert all(later - earlier >= 0.999 for earlier, later in itertools.pairwise(attempts))


class _ScriptedSocket:
    """A connected socket for the pool's session: each recv advances the fake clock by its delay
    and returns the scripted frame or raises the scripted error."""

    def __init__(self, clock: list[float], script: list[tuple[float, object]]) -> None:
        self.clock, self.script = clock, script
        self.sent: list[str] = []

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        return None

    async def send(self, message: str) -> None:
        self.sent.append(message)

    async def recv(self) -> str:
        delay, item = self.script.pop(0)
        self.clock[0] += delay
        if isinstance(item, BaseException):
            raise item
        return json.dumps(item)


# The documented linear heartbeat answer (docs/v5/ws/connect): neither a trade nor a refusal.
BYBIT_PONG = {"success": True, "ret_msg": "pong", "conn_id": "test", "req_id": "", "op": "ping"}


def _driven_backoffs(
    monkeypatch: pytest.MonkeyPatch, clock: list[float], count: int
) -> list[float]:
    """Patch the clock and sleep so a connection loop runs in fake time; every nonzero sleep (a
    backoff: the attempt-slot waits are zero here) is recorded, and the count-th ends the loop."""
    backoffs: list[float] = []

    async def driven_sleep(seconds: float) -> None:
        clock[0] += seconds
        if seconds > 0:
            backoffs.append(seconds)
        if len(backoffs) == count:
            raise _StopDriveError

    monkeypatch.setattr(recorder, "monotonic_s", lambda: clock[0])
    monkeypatch.setattr(recorder, "reconnect_jitter", lambda: 0.0)
    monkeypatch.setattr(asyncio, "sleep", driven_sleep)
    return backoffs


def test_backoff_returns_to_one_second_only_after_a_stable_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert recorder.STABLE_STREAM_S == 60
    clock = [1_000.0]
    reset = OSError("connection reset")
    # Two refusals, a session that drops after 10 s (unstable), one that drops after 61 s
    # (stable), then a refusal: the backoff doubles through the unstable session and is back to
    # one second only after the stable one.
    plans: list[OSError | _ScriptedSocket] = [
        OSError("connection refused"),
        OSError("connection refused"),
        _ScriptedSocket(clock, [(10.0, BYBIT_PONG), (0.0, reset)]),
        _ScriptedSocket(clock, [(61.0, BYBIT_PONG), (0.0, reset)]),
        OSError("connection refused"),
    ]
    sessions = [plan for plan in plans if isinstance(plan, _ScriptedSocket)]
    backoffs = _driven_backoffs(monkeypatch, clock, 5)

    def connect(url: str, **_kwargs: Any) -> Any:
        assert url == "wss://stream.bybit.com/v5/public/linear"
        plan = plans.pop(0)
        if isinstance(plan, OSError):
            raise plan
        return plan

    monkeypatch.setattr(websockets, "connect", connect)
    pool = recorder.BybitPool(tmp_path, ["BTCUSDT"], lambda: 15_000)
    connection = recorder.BybitConnection("c00", ["BTCUSDT"], None, None)
    with pytest.raises(_StopDriveError):
        asyncio.run(pool._connection(connection))
    assert backoffs == [1.0, 2.0, 4.0, 1.0, 2.0]
    assert not plans
    assert [json.loads(session.sent[0])["op"] for session in sessions] == ["subscribe"] * 2


def test_refusal_answers_back_off_like_any_disconnect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    clock = [1_000.0]
    # The documented answer shape with success false; the page shows no failure text, so this
    # ret_msg is a sample.
    refusal = {
        "success": False,
        "ret_msg": "error:handler not found",
        "conn_id": "test",
        "req_id": "",
        "op": "subscribe",
    }
    backoffs = _driven_backoffs(monkeypatch, clock, 8)

    def connect(url: str, **_kwargs: Any) -> Any:
        assert url == "wss://stream.bybit.com/v5/public/linear"
        return _ScriptedSocket(clock, [(0.5, refusal)])

    monkeypatch.setattr(websockets, "connect", connect)
    pool = recorder.BybitPool(tmp_path, ["BTCUSDT"], lambda: 15_000)
    connection = recorder.BybitConnection("c00", ["BTCUSDT"], None, None)
    with (
        caplog.at_level(logging.WARNING, logger="public-market"),
        pytest.raises(_StopDriveError),
    ):
        asyncio.run(pool._connection(connection))
    # A refused subscription is answered at once, yet the loop backs off 1 -> 60 s, never every
    # second.
    assert backoffs == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0]
    refused = "bybit c00 stream disconnected: Bybit refused subscribe: error:handler not found"
    assert caplog.text.count(refused) == 8


def test_cancelled_pool_whose_final_flush_fails_still_ends_cancelled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """At the disk floor the final flush raises OSError; SIGTERM must still end the worker (the
    TaskGroup cancels a child once) instead of a catalogue retry and a new pool."""
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    root = tmp_path / "recording"
    requests: list[str] = []
    attempts: list[str] = []

    class Catalogue:
        async def get(self, venue: str, path: str, _params: dict[str, str] | None = None) -> object:
            requests.append(f"{venue} {path}")
            return BYBIT_INSTRUMENTS

    def refused(url: str, **_kwargs: Any) -> Any:
        attempts.append(url)
        raise OSError("connection refused")

    def floor(_pool: recorder.BybitPool) -> None:
        raise OSError("disk free-space floor reached; recording paused, nothing deleted")

    async def run() -> None:
        task = asyncio.create_task(recorder.bybit_stream(root))
        try:
            await _until(lambda: bool(attempts), task)
        finally:
            await _stop(task)

    monkeypatch.setattr(recorder, "PublicHTTP", Catalogue)
    monkeypatch.setattr(recorder.BybitPool, "_final", floor)
    monkeypatch.setattr(websockets, "connect", refused)
    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(run())
    assert requests == ["bybit /v5/market/instruments-info"] * 2
    assert "bybit final flush failed while cancelled; its gaps stay open" in caplog.text
    assert "Bybit catalogue unavailable" not in caplog.text


def test_bybit_stream_never_turns_a_failing_stop_into_a_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Any error raised while the pool is cancelled (here its whole shutdown) ends the worker."""
    requests: list[str] = []
    started: list[bool] = []

    class Catalogue:
        async def get(self, venue: str, path: str, _params: dict[str, str] | None = None) -> object:
            requests.append(f"{venue} {path}")
            return BYBIT_INSTRUMENTS

    async def failing_stop(_pool: recorder.BybitPool) -> None:
        started.append(True)
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            raise OSError("disk free-space floor reached; recording paused") from None

    async def run() -> None:
        task = asyncio.create_task(recorder.bybit_stream(tmp_path / "recording"))
        try:
            await _until(lambda: bool(started), task)
        finally:
            await _stop(task)

    monkeypatch.setattr(recorder, "PublicHTTP", Catalogue)
    monkeypatch.setattr(recorder.BybitPool, "run", failing_stop)
    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(run())
    assert requests == ["bybit /v5/market/instruments-info"] * 2
    assert "Bybit catalogue unavailable" not in caplog.text


def test_bybit_refusal_answer_reconnects_with_backoff_and_logs_its_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    monkeypatch.setattr(recorder, "reconnect_jitter", lambda: 0.0)
    root = tmp_path / "recording"
    # The documented answer shape (docs/v5/ws/connect) with success false. It names a topic but
    # carries no req_id of a subscribe this socket sent, so it cannot be attributed to topics and
    # reconnects the connection (a refusal of a sent request is handled per topic).
    message = "error:already subscribed,topic:publicTrade.BTCUSDT"
    refusal = {
        "success": False,
        "ret_msg": message,
        "conn_id": "test",
        "req_id": "",
        "op": "subscribe",
    }
    peer = BybitPeer([refusal])

    async def run() -> None:
        async with _bybit_endpoint(monkeypatch, peer):
            pool = recorder.BybitPool(root, ["BTCUSDT"], lambda: 15_000)
            task = asyncio.create_task(pool.run())
            try:
                await _until(lambda: _taker_files(root) == 1 and len(_gap_rows(root)) == 1, task)
            finally:
                await _stop(task)

    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(run())
    assert peer.connections == 2
    assert len(peer.subscriptions) == 1
    assert f"bybit c00 stream disconnected: Bybit refused subscribe: {message}" in caplog.text
    [gap] = _gap_rows(root)
    assert gap["conn"] == "c00"
    assert gap["to_ms"] >= gap["from_ms"]


def test_pool_taker_buckets_equal_one_connections_for_the_same_frames(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    root = tmp_path / "recording"
    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    peer = BybitPeer()

    async def run() -> None:
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(recorder.BybitPool(root, symbols, lambda: 50).run())
            try:
                await _until(lambda: _taker_files(root) == 3, task)
            finally:
                await _stop(task)

    asyncio.run(run())
    # Two connections (two topics fit under 50 characters), each topic subscribed exactly once.
    assert peer.connections == 2
    assert Counter(peer.topics()) == Counter(f"publicTrade.{symbol}" for symbol in symbols)
    single = recorder.TakerBuckets()
    for frame in peer.sent:
        single.observe(frame)
    reference = tmp_path / "single"
    single.flush(recorder.Journal(reference), all_rows=True)

    def buckets(folder: Path) -> list[dict[str, Any]]:
        rows = _rows(folder / "ratios/bybit/taker_observed")
        return sorted(rows, key=lambda row: row["symbol"])

    assert buckets(root) == buckets(reference)
    assert [row["observed_trades"] for row in buckets(root)] == [2, 2, 2]


def test_cap_increase_merges_connections_and_drops_the_vanished_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    stops = _slow_resplit_stops(monkeypatch)
    root = tmp_path / "recording"
    caps = [80]
    peer = BybitPeer()
    long = ["A" * 19 + "USDT", "A" + "B" * 18 + "USDT"]
    short = ["CCCUSDT", "DDDUSDT", "EEEUSDT", "FFFUSDT"]
    # At 80: c00 = the two long symbols (78), c01 = three short ones (69; a fourth makes 92),
    # c02 = FFF. At 100: c00 is unchanged (one short more makes 101), c01 takes all four short
    # ones (92) and c02 disappears.
    old_layout = {"c00": long, "c01": short[:3], "c02": short[3:]}
    new_layout = {"c00": long, "c01": short}
    pool = recorder.BybitPool(root, long + short, lambda: caps[0])
    kept: list[asyncio.Task[None]] = []
    open_at_end: list[str] = []

    async def run() -> None:
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(pool.run())
            try:
                await _until(lambda: len(_gap_rows(root)) == 3, task)
                kept.append(pool.tasks["c00"])
                caps[0] = 100
                await _until(lambda: len(_gap_rows(root)) == 4, task)
                assert pool.tasks["c00"] is kept[0]
                assert sorted(pool.tasks) == sorted(pool.connections) == ["c00", "c01"]
                open_at_end.extend(peer.open_topics())
            finally:
                await _stop(task)

    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(run())
    assert "bybit args cap 80 -> 100: re-split, 2 connections change (3 before, 2 after)" in (
        caplog.text
    )
    assert _assignment(root) == {
        "schema": 1,
        "args_chars_per_connection": 100,
        "generation": 2,
        "connections": new_layout,
        "change": None,
    }
    assert _progress_files(root) == ["c00-2.json", "c01-2.json"]
    # c00 kept its socket; the old c01 and the vanished c02 were closed before the merged c01
    # subscribed, so their symbols moved without loss or a second subscription.
    assert peer.connections == 4
    assert sorted(request["args"] for request in peer.subscriptions[:3]) == _topic_lists(old_layout)
    assert [request["args"] for request in peer.subscriptions[3:]] == _topic_lists({"c01": short})
    assert peer.overlaps == [[]] * 4
    assert Counter(open_at_end) == Counter(f"publicTrade.{symbol}" for symbol in long + short)
    old, new = _split_gap_rows(root, old_layout)
    assert sorted(row["conn"] for row in old) == ["c00", "c01", "c02"]
    # Exactly the affected symbols (those of the old c01 and c02) get a new gap row.
    assert [(row["conn"], row["symbols"]) for row in new] == [("c01", short)]
    assert len(stops) == 1
    assert new[0]["from_ms"] >= max(row["to_ms"] for row in old)
    assert new[0]["from_ms"] <= stops[0]


class _KilledError(Exception):
    """A hard kill (power cut, OOM) simulated at one write."""


def _kill_at_durable_write(
    patch: pytest.MonkeyPatch, root: Path, index: int, writes: list[str]
) -> None:
    """Raise _KilledError (a hard kill) instead of the index-th durable write of the Bybit
    layout: a progress or assignment publication, or a progress file deletion. Each one seen
    before it is recorded in writes; publication temporaries are not durable writes."""
    real_publish, real_unlink = recorder.publish_bytes, Path.unlink
    watched = (root / "progress/streams/bybit", root / "progress/catalogue")

    def durable(path: Path) -> None:
        if path.parent in watched and not path.name.startswith(".publish-"):
            if len(writes) == index:
                raise _KilledError
            writes.append(f"{path.parent.name}/{path.name}")

    def publish(path: Path, body: bytes, *, replace: bool = False) -> None:
        durable(path)
        real_publish(path, body, replace=replace)

    def unlink(path: Path, missing_ok: bool = False) -> None:
        durable(path)
        real_unlink(path, missing_ok=missing_ok)

    patch.setattr(recorder, "publish_bytes", publish)
    patch.setattr(Path, "unlink", unlink)


# Two layout changes of FIVE, each with a connection down: the caps before and after, every
# connection's durable coverage before the change, and each symbol's true loss point (where its
# recording stopped: a live connection's latest, a down one's down_since).
LAYOUT_CHANGES = {
    # cap 100 -> 50: c00 = AAA..DDD live to 5,000; c01 = EEE down since 2,000.
    "split": (100, 50, {"c00": 5_000, "c01": 2_000}, [5_000] * 4 + [2_000]),
    # cap 50 -> 100: c00 = AAA,BBB live to 5,000; c01 = CCC,DDD down since 2,000; c02 = EEE
    # live to 6,000.
    "merge": (
        50,
        100,
        {"c00": 5_000, "c01": 2_000, "c02": 6_000},
        [5_000] * 2 + [2_000] * 2 + [6_000],
    ),
}


@pytest.mark.parametrize("direction", sorted(LAYOUT_CHANGES))
# Six durable writes each: split = 3 progress files, the assignment, 2 old-generation deletes;
# merge = 2 progress files, the assignment, 3 old-generation deletes.
@pytest.mark.parametrize("kill_at", range(6))
def test_a_kill_at_any_durable_write_of_a_layout_change_never_hides_a_gap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, direction: str, kill_at: int
) -> None:
    _room(monkeypatch)
    before, after, coverage, loss_points = LAYOUT_CHANGES[direction]
    loss = dict(zip(FIVE, loss_points, strict=True))
    first = recorder.BybitPool(tmp_path, FIVE, lambda: before)
    first.plan()
    for key, latest in coverage.items():
        first.connections[key].latest = latest
        first._save(first.connections[key])
    writes: list[str] = []
    changing = recorder.BybitPool(tmp_path, FIVE, lambda: after)
    with pytest.MonkeyPatch.context() as patch:
        _kill_at_durable_write(patch, tmp_path, kill_at, writes)
        with pytest.raises(_KilledError):
            changing.plan()
    assert len(writes) == kill_at
    restart = recorder.BybitPool(tmp_path, FIVE, lambda: after)
    restart.plan()
    starts = {s: c.down_since for c in restart.connections.values() for s in c.symbols}
    # Every symbol is on exactly one connection (none lost) and its gap starts at or before the
    # point where its recording really stopped.
    assert sorted(s for c in restart.connections.values() for s in c.symbols) == FIVE
    late = {s: start for s, start in starts.items() if start is None or start > loss[s]}
    assert late == {}


@pytest.mark.parametrize(
    ("down_since", "saved"),
    [(1_000, 1_000), (TRADE_MS + 10, TRADE_MS + 1)],
    ids=["bucket-after-down-since", "bucket-before-down-since"],
)
def test_saved_coverage_never_passes_down_since_until_the_first_frame(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, down_since: int, saved: int
) -> None:
    _room(monkeypatch)
    symbols = ["AAAUSDT", "BBBUSDT"]
    pool = recorder.BybitPool(tmp_path, symbols, lambda: 15_000)
    pool.plan()
    connection = pool.connections["c00"]
    # As after a re-split: AAA was on a live connection whose bucket (last trade TRADE_MS + 1) is
    # still in the shared TakerBuckets, while BBB's old connection is down since down_since. The
    # saved coverage is the bucket's own stamp, but never beyond down_since.
    connection.latest, connection.down_since = 500, down_since
    pool.takers.observe(_trade_frame("AAAUSDT", "old-"))
    pool.flush()
    assert connection.latest == saved
    assert _progress(tmp_path, "c00")["latest_ms"] == saved
    # A hard kill before the connection's first frame: the restart's gap starts there, so BBB's
    # uncovered interval keeps its gap.
    restart = recorder.BybitPool(tmp_path, symbols, lambda: 15_000)
    restart.plan()
    reopened = restart.connections["c00"]
    assert reopened.down_since == saved
    # After its first frame the saved coverage follows the trades again.
    reopened.down_since = None
    restart.takers.observe(_trade_frame("BBBUSDT", "new-"))
    restart.flush()
    assert reopened.latest == TRADE_MS + 1
    assert _progress(tmp_path, "c00")["latest_ms"] == TRADE_MS + 1


def _fail_publication_at(
    patch: pytest.MonkeyPatch, root: Path, index: int, writes: list[str]
) -> None:
    """Raise OSError (a full disk) instead of the index-th publication of the Bybit layout (a
    progress file or the assignment); each one seen before it is recorded in writes."""
    real_publish = recorder.publish_bytes
    watched = (root / "progress/streams/bybit", root / "progress/catalogue")

    def publish(path: Path, body: bytes, *, replace: bool = False) -> None:
        if path.parent in watched:
            if len(writes) == index:
                raise OSError("No space left on device")
            writes.append(f"{path.parent.name}/{path.name}")
        real_publish(path, body, replace=replace)

    patch.setattr(recorder, "publish_bytes", publish)


def _publication_failing_at(
    root: Path, index: int, writes: list[str]
) -> Callable[[recorder.BybitPool, dict[str, recorder.BybitConnection], int], None]:
    """BybitPool._publish_layout with its index-th durable publication failing (OSError)."""
    real_publish_layout = recorder.BybitPool._publish_layout

    def failing(
        owner: recorder.BybitPool, connections: dict[str, recorder.BybitConnection], cap: int
    ) -> None:
        with pytest.MonkeyPatch.context() as patch:
            _fail_publication_at(patch, root, index, writes)
            real_publish_layout(owner, connections, cap)

    return failing


def _seed_coverage(root: Path, cap: int, coverage: dict[str, int]) -> None:
    """Start FIVE once at cap and save each named connection's durable coverage (generation 1)."""
    seed = recorder.BybitPool(root, FIVE, lambda: cap)
    seed.plan()
    for key, latest in coverage.items():
        seed.connections[key].latest = latest
        seed._save(seed.connections[key])


# The running re-split cap 100 -> 50 publishes three progress files, then the assignment.
@pytest.mark.parametrize("fail_at", range(4))
def test_a_failed_running_resplit_publication_keeps_the_durable_layout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fail_at: int
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    monkeypatch.setattr(recorder, "reconnect_jitter", lambda: 0.0)
    root = tmp_path / "recording"
    # Cap 100: c00 = AAA..DDD covered to 5,000 and live again; c01 = EEE covered to 2,000, whose
    # subscription Bybit keeps refusing, so it stays down since 2,000.
    _seed_coverage(root, 100, {"c00": 5_000, "c01": 2_000})
    # Trades ten minutes ahead keep their buckets open until the shutdown's final flush, which
    # then saves every connection holding them.
    trade_ms = recorder.now_ms() + 600_000
    peer = BybitPeer(trade_ms=trade_ms, refused_topics=frozenset({"publicTrade.EEEUSDT"}))
    caps = [100]
    pool = recorder.BybitPool(root, FIVE, lambda: caps[0])
    real_publish_layout = recorder.BybitPool._publish_layout
    writes: list[str] = []
    failing_publication = _publication_failing_at(root, fail_at, writes)
    held: dict[str, recorder.BybitConnection] = {}
    errors: list[BaseException | None] = []

    async def run() -> None:
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(pool.run())
            try:
                await _until(lambda: len(_gap_rows(root)) == 1 and peer.refusals >= 1, task)
                held.update(pool.connections)
                monkeypatch.setattr(recorder.BybitPool, "_publish_layout", failing_publication)
                caps[0] = 50
                await asyncio.wait({task}, timeout=WAIT_S)
                assert task.done()
                assert not task.cancelled()
                errors.append(task.exception())
            finally:
                if not task.done():
                    await _stop(task)

    asyncio.run(run())
    monkeypatch.setattr(recorder.BybitPool, "_publish_layout", real_publish_layout)
    # The publication failed at the intended write; the run ended with that error (the worker's
    # retry path, as for any failed durable write).
    assert len(writes) == fail_at
    [error] = errors
    assert isinstance(error, OSError)
    assert str(error) == "No space left on device"
    # Nothing of the new layout was installed: the same connection objects with the same members,
    # the old cap and the old generation (the start published generation 2).
    assert pool.connections.keys() == held.keys()
    assert all(pool.connections[key] is held[key] for key in held)
    assert _layout(pool) == {"c00": FIVE[:4], "c01": FIVE[4:]}
    assert (pool.cap, pool.generation) == (100, 2)
    # After the shutdown's final flush the stored generation still names exactly its members, at
    # their true points: c00 up to its last trade, EEE at 2,000 with its open gap row.
    assert _assignment(root)["generation"] == 2
    assert _assignment(root)["connections"] == {"c00": FIVE[:4], "c01": FIVE[4:]}
    saved = {key: _progress(root, key) for key in ("c00", "c01")}
    assert {key: (value["symbols"], value["latest_ms"]) for key, value in saved.items()} == {
        "c00": (FIVE[:4], trade_ms + 1),
        "c01": (FIVE[4:], 2_000),
    }
    stopped = [(row["conn"], row["from_ms"]) for row in _gap_rows(root) if row["to_ms"] is None]
    assert stopped == [("c01", 2_000)]
    # A restart (at the new cap) gives EEE a gap from 2,000, never later.
    restart = recorder.BybitPool(root, FIVE, lambda: 50)
    restart.plan()
    [eee] = [c for c in restart.connections.values() if "EEEUSDT" in c.symbols]
    assert eee.down_since == 2_000


@pytest.mark.parametrize("legacy", [None, 1_000], ids=["no-legacy", "legacy-1000"])
@pytest.mark.parametrize("damage", ["deleted", "other-members"])
def test_a_missing_or_foreign_connection_file_gives_its_members_the_oldest_known_point(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str, legacy: int | None
) -> None:
    _room(monkeypatch)
    _seed_coverage(tmp_path, 50, {"c00": 5_000, "c01": 2_000, "c02": 6_000})
    legacy_path = tmp_path / "progress/streams/bybit.json"
    if legacy is not None:
        recorder.publish_bytes(legacy_path, recorder.canonical({"latest_ms": legacy}))
    damaged = tmp_path / "progress/streams/bybit/c00-1.json"
    if damage == "deleted":
        damaged.unlink()
    else:
        foreign = {
            "latest_ms": 9_000,
            "symbols": ["AAAUSDT"],
            "symbols_sha256": _digest(["AAAUSDT"]),
            "opened_ms": None,
        }
        recorder.publish_bytes(damaged, recorder.canonical(foreign), replace=True)
    # c00's members get the minimum over the stored generation's files and the legacy file: 2,000
    # (c01), or the legacy 1,000; never None and never a later 5,000, 6,000 or 9,000.
    oldest = 2_000 if legacy is None else legacy
    stored = recorder._stored_assignment(tmp_path / "progress/catalogue/bybit.json")
    folder = tmp_path / "progress/streams/bybit"
    assert recorder._prior_latest(FIVE, stored, folder, legacy_path) == {
        "AAAUSDT": oldest,
        "BBBUSDT": oldest,
        "CCCUSDT": 2_000,
        "DDDUSDT": 2_000,
        "EEEUSDT": 6_000,
    }
    restart = recorder.BybitPool(tmp_path, FIVE, lambda: 50)
    restart.plan()
    assert {key: (c.symbols, c.down_since) for key, c in restart.connections.items()} == {
        "c00": (FIVE[:2], oldest),
        "c01": (FIVE[2:4], 2_000),
        "c02": (FIVE[4:], 6_000),
    }


# --- Bybit live catalogue and its refresh (LIVE-DESIGN 1 Bybit row, 3) -------------------------
# Live recording is crypto only (DATA-TOOLS-DESIGN-ANSWERS-20261127 (1)). Fixture rows come from
# the 2026-11-29 measurement, .cache/claude-85437152/live-gap-20261129/bybit-catalogue-measure.json.


def _topics(symbols: list[str]) -> list[str]:
    return [f"publicTrade.{symbol}" for symbol in symbols]


def _live_catalogue(symbols: list[str], label: str = "refresh") -> recorder.BybitCatalogue:
    """A live catalogue read of these symbols with a stand-in source digest."""
    digest = hashlib.sha256(label.encode()).hexdigest()
    return recorder.BybitCatalogue(tuple(sorted(symbols)), digest)


def _rules(*, max_drop: float = 0.1, refresh_s: int = 0) -> Callable[[], recorder.CatalogueRules]:
    """A test pool's catalogue rules; refresh_s 0 starts a read at every tick (functional pacing:
    each read then waits for the catalogue the test hands it)."""
    rules = recorder.CatalogueRules(refresh_s, max_drop)
    return lambda: rules


def _canonical_sha256(value: object) -> str:
    """sha256 of canonical JSON, written out (not the recorder's helper)."""
    body = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(body).hexdigest()


def _catalogue_journal(root: Path) -> list[dict[str, Any]]:
    """The catalogue/bybit rows, in a fixed order (their file names are content digests)."""
    rows = [row["data"] for row in _rows(root / "catalogue/bybit")]
    return sorted(rows, key=lambda row: json.dumps(row, sort_keys=True))


def _taker_rows(root: Path, symbol: str) -> list[dict[str, Any]]:
    return _rows(root / f"ratios/bybit/taker_observed/{symbol}/5min")


def _assignment_sha256(root: Path) -> str:
    return hashlib.sha256((root / "progress/catalogue/bybit.json").read_bytes()).hexdigest()


class CatalogueFeed:
    """The pool's catalogue source: each read waits for the catalogue (or error) the test hands
    it, so a refresh is applied exactly when the test says."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[recorder.BybitCatalogue | Exception] = asyncio.Queue()
        self.reads = 0

    async def read(self) -> recorder.BybitCatalogue:
        self.reads += 1
        item = await self.queue.get()
        if isinstance(item, Exception):
            raise item
        return item


# The stamps of RefreshPeer's frames after an unsubscribe: in TRADE_MS's closed five-minute bucket,
# but distinct, so each gives its own bucket row (and Journal file).
LATE_TRADE_MS = TRADE_MS + 60_000
MARK_TRADE_MS = TRADE_MS + 120_000


class RefreshPeer:
    """A fake Bybit public linear endpoint that keeps serving each connection, with the answers
    measured on 2026-11-29: every subscribe is acked and followed by one trade frame per topic;
    every unsubscribe is answered by one more trade frame of each dropped topic at LATE_TRADE_MS
    (frames still arrive after an unsubscribe), the ack, then one trade frame at MARK_TRADE_MS of
    a topic still held (a marker: once its bucket is published the late frame was read); a ping
    gets the pong. Each answer echoes the request's req_id. A subscribe holding a topic of
    unserved is refused as measured for an unknown topic: 'error:handler not found,topic:<its
    first unserved topic>', and nothing of that request is subscribed.

    It records each request with its connection number and, at each subscribe, the topics already
    held by another connection that is still OPEN on the server side."""

    def __init__(self, *, unserved: frozenset[str] = frozenset()) -> None:
        self.connections = 0
        self.requests: list[tuple[int, str, list[str]]] = []
        self.held: dict[int, tuple[ServerConnection, set[str]]] = {}
        self.overlaps: list[list[str]] = []
        self.late: list[str] = []
        self.unserved = set(unserved)
        self.refused: list[str] = []

    async def serve(self, ws: ServerConnection) -> None:
        self.connections += 1
        number = self.connections
        topics: set[str] = set()
        self.held[number] = (ws, topics)
        with contextlib.suppress(websockets.ConnectionClosed):
            async for message in ws:
                request = json.loads(message)
                if request["op"] == "ping":
                    await ws.send(json.dumps(BYBIT_PONG))
                    continue
                args = list(request["args"])
                self.requests.append((number, request["op"], args))
                if request["op"] == "subscribe":
                    await self._subscribe(ws, number, topics, args, str(request.get("req_id")))
                else:
                    await self._unsubscribe(ws, number, topics, args)

    async def _subscribe(
        self, ws: ServerConnection, number: int, topics: set[str], args: list[str], req_id: str
    ) -> None:
        unknown = [topic for topic in args if topic in self.unserved]
        if unknown:
            self.refused.append(unknown[0])
            message = f"error:handler not found,topic:{unknown[0]}"
            refusal = {**BYBIT_ACK, "success": False, "ret_msg": message, "req_id": req_id}
            await ws.send(json.dumps(refusal))
            return
        elsewhere = {
            topic
            for other, (socket, held) in self.held.items()
            if other != number and socket.state is State.OPEN
            for topic in held
        }
        self.overlaps.append(sorted(elsewhere & set(args)))
        topics.update(args)
        await ws.send(json.dumps({**BYBIT_ACK, "req_id": req_id}))
        for topic in args:
            identity = f"{number}-{len(self.requests)}-"
            await ws.send(json.dumps(_trade_frame(topic.removeprefix("publicTrade."), identity)))

    async def _unsubscribe(
        self, ws: ServerConnection, number: int, topics: set[str], args: list[str]
    ) -> None:
        # Own trade stamps: a bucket row holds no trade id, so a frame with the subscribe frame's
        # stamps would give a byte-identical row, which the content-addressed Journal stores once.
        for topic in args:
            self.late.append(topic)
            symbol = topic.removeprefix("publicTrade.")
            await ws.send(json.dumps(_trade_frame(symbol, f"late-{number}-", LATE_TRADE_MS)))
        topics.difference_update(args)
        await ws.send(json.dumps({**BYBIT_ACK, "op": "unsubscribe"}))
        for topic in sorted(topics)[:1]:
            symbol = topic.removeprefix("publicTrade.")
            await ws.send(json.dumps(_trade_frame(symbol, f"mark-{number}-", MARK_TRADE_MS)))

    def open_topics(self) -> list[str]:
        return [
            topic for ws, topics in self.held.values() if ws.state is State.OPEN for topic in topics
        ]


def test_live_catalogue_keeps_crypto_usdt_and_usdc_perpetuals_trading_or_prelaunch() -> None:
    peer = PublicPeer(list(BYBIT_LIVE_PAGES))
    catalogue = asyncio.run(recorder.bybit_live_catalogue(peer))
    # Kept: the '' and 'innovation' USDT perpetuals, the USDC ...PERP and the PreLaunch '' row,
    # which only the status=PreLaunch read serves. Out: stock, ETF, commodity and forex (also a
    # PreLaunch stock) and the dated LinearFutures contract.
    assert catalogue.symbols == tuple(BYBIT_LIVE_SCOPE)
    assert peer.calls == BYBIT_READS
    assert catalogue.source_sha256 == _canonical_sha256(BYBIT_LIVE_PAGES)
    # The ratio catalogue keeps its own scope (unchanged in this train): USDT LinearPerpetual
    # Trading of every symbolType, from the default read only (no status filter), which is the
    # live catalogue's second read.
    ratio = PublicPeer([BYBIT_INSTRUMENTS])
    assert asyncio.run(recorder.bybit_symbols(ratio)) == [
        "1000TAGUSDT",
        "AAPLUSDT",
        "ARKKUSDT",
        "BTCUSDT",
        "EURUSDUSDT",
        "XAUUSDT",
    ]
    assert ratio.calls == BYBIT_READS[1:]


# One row per measured class (2026-11-29): (symbol, contractType, status, baseCoin, coin,
# symbolType, launchTime, deliveryTime) and whether the live scope keeps it.
LIVE_SCOPE_ROWS = {
    "usdt-crypto": (("BTCUSDT", "LinearPerpetual", "Trading", "BTC", "USDT", "", "1", "0"), True),
    "usdt-innovation": (
        ("1000TAGUSDT", "LinearPerpetual", "Trading", "1000TAG", "USDT", "innovation", "1", "0"),
        True,
    ),
    "prelaunch-crypto": (
        ("BPUSDT", "LinearPerpetual", "PreLaunch", "BP", "USDT", "", "1", "0"),
        True,
    ),
    "usdc-perp": (("BTCPERP", "LinearPerpetual", "Trading", "BTC", "USDC", "", "1", "0"), True),
    "stock": (("AAPLUSDT", "LinearPerpetual", "Trading", "AAPL", "USDT", "stock", "1", "0"), False),
    "etf": (("ARKKUSDT", "LinearPerpetual", "Trading", "ARKK", "USDT", "ETF", "1", "0"), False),
    "commodity": (
        ("XAUUSDT", "LinearPerpetual", "Trading", "XAU", "USDT", "commodity", "1", "0"),
        False,
    ),
    "forex": (
        ("EURUSDUSDT", "LinearPerpetual", "Trading", "EURUSD", "USDT", "forex", "1", "0"),
        False,
    ),
    "prelaunch-stock": (
        ("OPENAIUSDT", "LinearPerpetual", "PreLaunch", "OPENAI", "USDT", "stock", "1", "0"),
        False,
    ),
    "dated-future": (
        ("BTCUSDT-25DEC26", "LinearFutures", "Trading", "BTC", "USDT", "", "1", "1798185600000"),
        False,
    ),
    # Rows of the measured status=Closed read (it also serves PendingOpen): never live.
    "closed": (
        ("AIDOGEUSDT", "LinearPerpetual", "Closed", "AIDOGE", "USDT", "", "1", "1745809200000"),
        False,
    ),
    "pending-open": (
        ("LITENTRYUSDT", "LinearPerpetual", "PendingOpen", "LITENTRY", "USDT", "", "1", "2"),
        False,
    ),
}


@pytest.mark.parametrize("case", sorted(LIVE_SCOPE_ROWS))
def test_live_scope_is_crypto_trading_or_prelaunch_by_symbol_type(case: str) -> None:
    row, kept = LIVE_SCOPE_ROWS[case]
    assert recorder.bybit_live_scope(_instrument(row)) is kept
    # A settlement coin other than the quote coin is not a USDT- or USDC-margined contract.
    assert recorder.bybit_live_scope({**_instrument(row), "settleCoin": "BTC"}) is False


def _single_row_page(symbol: str, coin: str) -> dict[str, Any]:
    return _instruments_page(
        [_instrument((symbol, "LinearPerpetual", "Trading", "BTC", coin, "", "1", "0"))]
    )


@pytest.mark.parametrize(
    ("pages", "message"),
    [
        ([_instruments_page([], cursor="same")] * 2, "cursor did not advance"),
        (
            [BYBIT_PRELAUNCH, *[_instruments_page([], cursor="again")] * 2],
            "cursor did not advance",
        ),
        ([BYBIT_PRELAUNCH, _single_row_page("BTC-USDT", "USDT")], "live symbol 'BTC-USDT'"),
        ([BYBIT_PRELAUNCH, _single_row_page("BTCUSDC", "USDC")], "live symbol 'BTCUSDC'"),
    ],
    ids=["prelaunch-read-cursor", "default-read-cursor", "usdt-name", "usdc-name"],
)
def test_live_catalogue_refuses_a_repeated_cursor_or_a_foreign_symbol_name(
    pages: list[object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        asyncio.run(recorder.bybit_live_catalogue(PublicPeer(list(pages))))


@pytest.mark.parametrize(
    "page",
    [
        {"retCode": 0, "result": []},
        {"retCode": 0, "result": {"list": {}, "nextPageCursor": ""}},
        {"retCode": 0, "result": {"list": [["BTCUSDT"]], "nextPageCursor": ""}},
        _instruments_page([{"symbol": "BTCUSDT", "contractType": "LinearPerpetual"}]),
        _instruments_page([{**BYBIT_INSTRUMENTS["result"]["list"][4], "status": ["Trading"]}]),
    ],
    ids=[
        "result-not-object",
        "list-not-array",
        "row-not-object",
        "row-fields-missing",
        "status-not-text",
    ],
)
def test_a_malformed_catalogue_fails_with_an_error_the_refresh_keeps_the_last_set_on(
    page: dict[str, Any],
) -> None:
    # The pool's refresh catches exactly OSError, ValueError, KeyError and TypeError (keeping its
    # set); any other type would stop the whole pool.
    with pytest.raises((KeyError, TypeError)):
        asyncio.run(recorder.bybit_live_catalogue(PublicPeer([BYBIT_PRELAUNCH, page])))


def test_refresh_read_retries_like_the_ratio_catalogue_then_raises_its_last_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delays: list[float] = []

    async def recorded_sleep(seconds: float) -> None:
        delays.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", recorded_sleep)
    replies: list[object] = [
        http.client.IncompleteRead(b'{"retCode":0'),
        BYBIT_PRELAUNCH,
        KeyError("result"),
        BYBIT_PRELAUNCH,
        BYBIT_INSTRUMENTS,
    ]
    peer = PublicPeer(replies)
    # A cut body on the first attempt (http.client raises IncompleteRead, not OSError) and a
    # malformed page on the second are retried after 5 s and 10 s; the third attempt succeeds.
    catalogue = asyncio.run(recorder._catalogue_source(peer)())
    assert catalogue.symbols == tuple(BYBIT_LIVE_SCOPE)
    assert delays == [5, 10]
    assert len(peer.calls) == 5
    delays.clear()
    failing = PublicPeer([OSError("down 1"), OSError("down 2"), OSError("down 3")])
    with pytest.raises(OSError, match="down 3"):
        asyncio.run(recorder._catalogue_source(failing)())
    assert delays == [5, 10]


def test_taker_writer_keeps_only_its_own_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    pool = recorder.BybitPool(tmp_path, ["BTCUSDT"], lambda: 15_000)
    pool.plan()
    connection = pool.connections["c00"]
    # A frame of a symbol outside the taker scope (here a stock perpetual) is not bucketed and
    # does not close the connection's gap.
    pool._frame(connection, _trade_frame("AAPLUSDT", "tradfi-"))
    down_since = connection.down_since
    assert pool.takers.buckets == {}
    assert down_since is not None
    assert not (tmp_path / "gaps").exists()
    pool._frame(connection, _trade_frame("BTCUSDT", "crypto-"))
    assert list(pool.takers.buckets) == [("BTCUSDT", TRADE_MS // 300_000 * 300_000)]
    assert connection.down_since is None
    assert [row["symbols"] for row in _gap_rows(tmp_path)] == [["BTCUSDT"]]


def _assert_listing_and_removal_journal(
    root: Path, digests: dict[int, str], listed: list[str], delisted: list[str]
) -> None:
    """One catalogue/bybit row per change of the recorded set: the start's (a pool without a
    catalogue digest), the listing's and the removal's, each naming the assignment carrying it;
    the last assignment carries the removal."""
    removal = _live_catalogue(delisted, "delisting").source_sha256
    change = _assignment(root)["change"]
    assert change == {
        "ms": change["ms"],
        "added": [],
        "removed": ["CCCUSDT"],
        "source_sha256": removal,
    }
    assert sorted(digests) == [1, 2]
    expected = [
        {"added": FIVE, "removed": [], "assignment_sha256": digests[1], "source_sha256": ""},
        {
            "added": ["FFFUSDT"],
            "removed": [],
            "assignment_sha256": digests[2],
            "source_sha256": _live_catalogue(listed, "listing").source_sha256,
        },
        {
            "added": [],
            "removed": ["CCCUSDT"],
            "assignment_sha256": _assignment_sha256(root),
            "source_sha256": removal,
        },
    ]
    assert _catalogue_journal(root) == sorted(
        expected, key=lambda row: json.dumps(row, sort_keys=True)
    )


def test_refresh_subscribes_a_listing_and_unsubscribes_a_removal_on_the_open_connections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    root = tmp_path / "recording"
    peer = RefreshPeer()
    listed = [*FIVE, "FFFUSDT"]
    delisted = [symbol for symbol in listed if symbol != "CCCUSDT"]
    open_at_end: list[str] = []
    pools: list[recorder.BybitPool] = []
    # The assignment's sha256 at each generation, read while it is the durable one.
    digests: dict[int, str] = {}

    async def run() -> None:
        feed = CatalogueFeed()
        # Cap 100: c00 = AAA..DDD (92 characters, full), c01 = EEE.
        pool = recorder.BybitPool(root, FIVE, lambda: 100, _rules(max_drop=0.5), source=feed.read)
        pools.append(pool)
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(pool.run())
            try:
                await _until(lambda: len(_gap_rows(root)) == 2, task)
                digests[_assignment(root)["generation"]] = _assignment_sha256(root)
                feed.queue.put_nowait(_live_catalogue(listed, "listing"))
                await _until(lambda: len(_taker_rows(root, "FFFUSDT")) == 1, task)
                digests[_assignment(root)["generation"]] = _assignment_sha256(root)
                feed.queue.put_nowait(_live_catalogue(delisted, "delisting"))
                await _until(lambda: len(_taker_rows(root, "AAAUSDT")) == 2, task)
                open_at_end.extend(peer.open_topics())
            finally:
                await _stop(task)

    asyncio.run(run())
    [pool] = pools
    # No reconnect: the two first sockets carried every change.
    assert peer.connections == 2
    starts = {tuple(args): number for number, _op, args in peer.requests[:2]}
    c00, c01 = starts[tuple(_topics(FIVE[:4]))], starts[tuple(_topics(FIVE[4:]))]
    # FFF joined c01 (the most room) and CCC left c00, each by one request on its open socket.
    assert peer.requests[2:] == [
        (c01, "subscribe", ["publicTrade.FFFUSDT"]),
        (c00, "unsubscribe", ["publicTrade.CCCUSDT"]),
    ]
    assert peer.overlaps == [[], [], []]
    assert Counter(open_at_end) == Counter(_topics(delisted))
    # No gap row: only each connection's first-start row.
    assert sorted((row["conn"], row["symbols"]) for row in _gap_rows(root)) == [
        ("c00", FIVE[:4]),
        ("c01", FIVE[4:]),
    ]
    layout = {"c00": ["AAAUSDT", "BBBUSDT", "DDDUSDT"], "c01": ["EEEUSDT", "FFFUSDT"]}
    assert _layout_record(root) == {
        "schema": 1,
        "args_chars_per_connection": 100,
        "generation": 3,
        "connections": layout,
    }
    assert _progress_files(root) == ["c00-3.json", "c01-3.json"]
    assert [_progress(root, key)["symbols"] for key in layout] == list(layout.values())
    _assert_listing_and_removal_journal(root, digests, listed, delisted)
    # The CCC frame that arrived after its unsubscribe (read before AAA's marker) was not bucketed:
    # CCC keeps only its subscribe frame's row, while AAA's marker gave AAA its own second row.
    assert peer.late == ["publicTrade.CCCUSDT"]

    def first_trades(symbol: str) -> list[int]:
        return sorted(row["first_trade_ms"] for row in _taker_rows(root, symbol))

    assert first_trades("AAAUSDT") == [TRADE_MS, MARK_TRADE_MS]
    assert first_trades("CCCUSDT") == [TRADE_MS]
    assert [row["observed_trades"] for row in _taker_rows(root, "FFFUSDT")] == [2]
    assert pool.taker_scope == frozenset(delisted)
    # Every socket is closed after the stop: no connection holds a topic.
    assert all(not connection.subscribed for connection in pool.connections.values())


@pytest.mark.parametrize(
    "failure",
    [
        OSError("catalogue unreachable"),
        ValueError("Bybit instrument cursor did not advance"),
        KeyError("result"),
        TypeError("public JSON object required"),
        http.client.IncompleteRead(b'{"retCode":0'),
    ],
    ids=["unreachable", "cursor", "malformed-key", "malformed-type", "cut-body"],
)
def test_failed_refresh_keeps_the_last_set_and_a_later_refresh_still_applies(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    failure: Exception,
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    root = tmp_path / "recording"
    peer = RefreshPeer()
    kept: list[tuple[list[str], frozenset[str], int, int]] = []

    async def run() -> None:
        feed = CatalogueFeed()
        pool = recorder.BybitPool(root, FIVE, lambda: 100, _rules(), source=feed.read)
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(pool.run())
            try:
                await _until(lambda: len(_gap_rows(root)) == 2, task)
                feed.queue.put_nowait(failure)
                # The failure was handled once the next read has started.
                await _until(lambda: feed.reads == 2, task)
                generation = _assignment(root)["generation"]
                kept.append((list(pool.symbols), pool.taker_scope, generation, len(peer.requests)))
                feed.queue.put_nowait(_live_catalogue([*FIVE, "FFFUSDT"]))
                await _until(lambda: len(_taker_rows(root, "FFFUSDT")) == 1, task)
            finally:
                await _stop(task)

    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(run())
    assert f"bybit catalogue refresh failed; keeping the last 5 symbols: {failure}" in caplog.text
    # Nothing changed on the failure: the same set, scope, generation and requests.
    assert kept == [(FIVE, frozenset(FIVE), 1, 2)]
    # The next refresh applied on the same open connection.
    assert peer.connections == 2
    assert [args for _number, _op, args in peer.requests[2:]] == [["publicTrade.FFFUSDT"]]
    assert _assignment(root)["generation"] == 2
    # The start's row and the applied refresh's row; none for the failed read.
    assert sorted(row["added"] for row in _catalogue_journal(root)) == [FIVE, ["FFFUSDT"]]


@pytest.mark.parametrize(
    ("removed", "applied"),
    [(1, True), (2, False), (10, False)],
    ids=["ten-percent-applied", "twenty-percent-refused", "empty-catalogue-refused"],
)
def test_refresh_refuses_a_drop_above_max_drop_fraction_and_keeps_the_set(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    removed: int,
    applied: bool,
) -> None:
    _room(monkeypatch)
    ten = [f"S{index:02d}USDT" for index in range(10)]
    # The shipped rules: max_drop_fraction 0.10.
    pool = recorder.BybitPool(tmp_path, ten, lambda: 15_000)
    pool.plan()
    stored = (tmp_path / "progress/catalogue/bybit.json").read_bytes()
    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(pool._apply(_live_catalogue(ten[removed:])))
    refusal = (
        f"bybit catalogue refresh refused: it removes {removed} of 10 symbols (limit 0.1); "
        "the last set is kept"
    )
    removed_rows = sorted(row["removed"] for row in _catalogue_journal(tmp_path))
    if applied:
        assert refusal not in caplog.text
        assert pool.symbols == ten[1:]
        assert _assignment(tmp_path)["connections"] == {"c00": ten[1:]}
        assert _assignment(tmp_path)["generation"] == 2
        assert removed_rows == [[], ten[:1]]
        assert pool.connections["c00"].resubscribe
    else:
        assert refusal in caplog.text
        assert (pool.symbols, pool.taker_scope) == (ten, frozenset(ten))
        assert (tmp_path / "progress/catalogue/bybit.json").read_bytes() == stored
        # Only the start's row.
        assert removed_rows == [[]]
        assert not pool.connections["c00"].resubscribe


def test_assignment_and_generation_stay_consistent_across_a_refresh_and_a_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    pool = recorder.BybitPool(tmp_path, FIVE, lambda: 100, _rules(max_drop=0.5))
    pool.plan()
    for key, latest in (("c00", 5_000), ("c01", 6_000)):
        pool.connections[key].latest = latest
        pool._save(pool.connections[key])
    refreshed = ["AAAUSDT", "CCCUSDT", "DDDUSDT", "EEEUSDT", "FFFUSDT"]  # BBB out, FFF in
    asyncio.run(pool._apply(_live_catalogue(refreshed)))
    layout = {"c00": ["AAAUSDT", "CCCUSDT", "DDDUSDT"], "c01": ["EEEUSDT", "FFFUSDT"]}
    assert _layout(pool) == layout
    assert _layout_record(tmp_path) == {
        "schema": 1,
        "args_chars_per_connection": 100,
        "generation": 2,
        "connections": layout,
    }
    assert _assignment(tmp_path)["change"]["added"] == ["FFFUSDT"]
    assert _assignment(tmp_path)["change"]["removed"] == ["BBBUSDT"]
    assert pool.assignment_sha256 == _assignment_sha256(tmp_path)
    # The refresh is a new generation whose files name the new members and keep each
    # connection's coverage; generation 1's files are gone.
    assert _progress_files(tmp_path) == ["c00-2.json", "c01-2.json"]
    saved = {key: _progress(tmp_path, key) for key in layout}
    assert {key: (value["symbols"], value["latest_ms"]) for key, value in saved.items()} == {
        "c00": (layout["c00"], 5_000),
        "c01": (layout["c01"], 6_000),
    }
    # A restart with the same catalogue keeps every symbol on its connection (generation 3) and
    # starts each gap at that connection's saved coverage; every symbol is on one connection.
    restart = recorder.BybitPool(tmp_path, list(reversed(refreshed)), lambda: 100)
    restart.plan()
    assert _layout(restart) == layout
    assert _assignment(tmp_path)["generation"] == 3
    # The same set: the restart carries no change and adds no journal row.
    assert _assignment(tmp_path)["change"] is None
    assert len(_catalogue_journal(tmp_path)) == 2
    assert _progress_files(tmp_path) == ["c00-3.json", "c01-3.json"]
    assert {key: c.down_since for key, c in restart.connections.items()} == {
        "c00": 5_000,
        "c01": 6_000,
    }
    assert sorted(s for c in restart.connections.values() for s in c.symbols) == refreshed


# A refresh of FIVE at cap 100 publishes the new generation's two progress files, then the
# assignment.
@pytest.mark.parametrize("fail_at", range(3))
def test_a_failed_refresh_publication_keeps_the_durable_layout_and_the_members(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fail_at: int
) -> None:
    _room(monkeypatch)
    pool = recorder.BybitPool(tmp_path, FIVE, lambda: 100, _rules(max_drop=0.5))
    pool.plan()
    stored = (tmp_path / "progress/catalogue/bybit.json").read_bytes()
    held = dict(pool.connections)
    writes: list[str] = []
    refreshed = ["AAAUSDT", "CCCUSDT", "DDDUSDT", "EEEUSDT", "FFFUSDT"]
    with pytest.MonkeyPatch.context() as patch:
        _fail_publication_at(patch, tmp_path, fail_at, writes)
        with pytest.raises(OSError, match="No space left on device"):
            asyncio.run(pool._apply(_live_catalogue(refreshed)))
    assert len(writes) == fail_at
    # The same connection objects with their old members, set, scope and generation.
    assert pool.connections.keys() == held.keys()
    assert all(pool.connections[key] is held[key] for key in held)
    assert _layout(pool) == {"c00": FIVE[:4], "c01": FIVE[4:]}
    assert (pool.symbols, pool.taker_scope, pool.generation) == (FIVE, frozenset(FIVE), 1)
    assert not any(connection.resubscribe for connection in pool.connections.values())
    assert (tmp_path / "progress/catalogue/bybit.json").read_bytes() == stored
    # Only the start's row: the refresh's change was not committed.
    assert [row["added"] for row in _catalogue_journal(tmp_path)] == [FIVE]


def test_a_symbol_still_held_by_a_socket_is_never_placed_on_another_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _room(monkeypatch)
    pool = recorder.BybitPool(tmp_path, FIVE, lambda: 100, _rules(max_drop=0.5))
    pool.plan()
    c00 = pool.connections["c00"]
    # c00's socket holds its four topics; BBB is delisted, and listed again before c00's session
    # has sent its unsubscribe.
    c00.subscribed = frozenset(FIVE[:4])
    asyncio.run(pool._apply(_live_catalogue([s for s in FIVE if s != "BBBUSDT"], "delisted")))
    assert c00.symbols == ["AAAUSDT", "CCCUSDT", "DDDUSDT"]
    assert c00.resubscribe
    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(pool._apply(_live_catalogue(FIVE, "relisted")))
    assert (
        "bybit symbols ['BBBUSDT'] are still held by a socket that dropped them; "
        "they are added at the next refresh"
    ) in caplog.text
    assert "BBBUSDT" not in pool.symbols
    assert _layout(pool) == {"c00": ["AAAUSDT", "CCCUSDT", "DDDUSDT"], "c01": ["EEEUSDT"]}
    # The start's row and the delisting's; the deferred listing changed nothing.
    assert len(_catalogue_journal(tmp_path)) == 2
    # Once the unsubscribe is sent, the next refresh places BBB on c01, the one with most room.
    c00.subscribed = frozenset(c00.symbols)
    asyncio.run(pool._apply(_live_catalogue(FIVE, "relisted")))
    assert _layout(pool) == {
        "c00": ["AAAUSDT", "CCCUSDT", "DDDUSDT"],
        "c01": ["BBBUSDT", "EEEUSDT"],
    }


def test_resubscribe_unsubscribes_first_and_holds_a_topic_while_it_may_be_on_the_wire() -> None:
    connection = recorder.BybitConnection(
        "c00",
        ["AAAUSDT", "CCCUSDT", "DDDUSDT"],
        None,
        None,
        subscribed=frozenset({"AAAUSDT", "BBBUSDT", "CCCUSDT"}),
        resubscribe=True,
    )
    sent: list[tuple[dict[str, Any], frozenset[str]]] = []

    class Socket:
        async def send(self, message: str) -> None:
            sent.append((json.loads(message), connection.subscribed))

    asyncio.run(recorder.BybitPool._resubscribe(Socket(), connection))
    # BBB stays held while its unsubscribe is sent; DDD is held before its subscribe is sent.
    assert sent == [
        ({"op": "unsubscribe", "args": ["publicTrade.BBBUSDT"]}, frozenset(FIVE[:3])),
        (
            {"op": "subscribe", "args": ["publicTrade.DDDUSDT"], "req_id": "c00-1"},
            frozenset({"AAAUSDT", "CCCUSDT", "DDDUSDT"}),
        ),
    ]
    assert connection.subscribed == frozenset(connection.symbols)
    assert connection.pending == {"c00-1": ["DDDUSDT"]}
    assert not connection.resubscribe


def test_a_listing_with_no_room_opens_one_new_connection_and_its_removal_closes_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    root = tmp_path / "recording"
    peer = RefreshPeer()
    open_at_end: list[str] = []

    async def run() -> None:
        feed = CatalogueFeed()
        # Cap 100: AAA..DDD fill c00 (92 characters; EEE would make 115).
        rules = _rules(max_drop=0.5)
        pool = recorder.BybitPool(root, FIVE[:4], lambda: 100, rules, source=feed.read)
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(pool.run())
            try:
                await _until(lambda: len(_gap_rows(root)) == 1, task)
                first = pool.tasks["c00"]
                feed.queue.put_nowait(_live_catalogue(FIVE, "listing"))
                await _until(lambda: len(_gap_rows(root)) == 2, task)
                feed.queue.put_nowait(_live_catalogue(FIVE[:4], "delisting"))
                await _until(lambda: _assignment(root)["generation"] == 3, task)
                assert list(pool.tasks) == ["c00"]
                assert pool.tasks["c00"] is first
                await _until(lambda: peer.held[2][0].state is State.CLOSED, task)
                open_at_end.extend(peer.open_topics())
            finally:
                await _stop(task)

    asyncio.run(run())
    # c00 kept its socket; EEE got the new connection c01 and nothing else moved.
    assert peer.connections == 2
    assert peer.requests == [
        (1, "subscribe", _topics(FIVE[:4])),
        (2, "subscribe", ["publicTrade.EEEUSDT"]),
    ]
    assert all(len(json.dumps(args)) < 100 for _number, _op, args in peer.requests)
    assert peer.overlaps == [[], []]
    assert Counter(open_at_end) == Counter(_topics(FIVE[:4]))
    # c01 opened like any first connection, its first gap from the refresh to its first trade;
    # its removal closed it while connected, so no stopped row.
    rows = _gap_rows(root)
    assert sorted((row["conn"], row["symbols"]) for row in rows) == [
        ("c00", FIVE[:4]),
        ("c01", ["EEEUSDT"]),
    ]
    assert all(row["to_ms"] is not None for row in rows)
    assert _layout_record(root) == {
        "schema": 1,
        "args_chars_per_connection": 100,
        "generation": 3,
        "connections": {"c00": FIVE[:4]},
    }
    assert _progress_files(root) == ["c00-3.json"]
    assert sorted((row["added"], row["removed"]) for row in _catalogue_journal(root)) == [
        ([], ["EEEUSDT"]),
        (FIVE[:4], []),
        (["EEEUSDT"], []),
    ]


def test_a_down_connection_losing_symbols_stops_their_gap_at_the_removal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    pool = recorder.BybitPool(tmp_path, FIVE, lambda: 100, _rules(max_drop=0.5))
    pool.plan()
    # c00 is down since 2,000 (never connected) when CCC leaves the scope: CCC's uncovered
    # interval gets a stopped row of its own, and c00's remaining members keep their open gap.
    pool.connections["c00"].down_since = 2_000
    pool.connections["c01"].down_since = None
    asyncio.run(pool._apply(_live_catalogue([s for s in FIVE if s != "CCCUSDT"])))
    [row] = _gap_rows(tmp_path)
    assert type(row.pop("stopped_ms")) is int
    assert row == {
        "from_ms": 2_000,
        "to_ms": None,
        "conn": "c00",
        "symbols_sha256": _digest(["CCCUSDT"]),
        "symbols": ["CCCUSDT"],
    }
    assert pool.connections["c00"].down_since == 2_000
    assert pool.connections["c00"].symbols == ["AAAUSDT", "BBBUSDT", "DDDUSDT"]


def test_refresh_reads_the_catalogue_once_per_refresh_period_from_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    clock = [1_000.0]
    reads: list[float] = []
    ticks: list[float] = []

    def refused(url: str, **_kwargs: Any) -> Any:
        assert url == "wss://stream.bybit.com/v5/public/linear"
        raise OSError("connection refused")

    def cap() -> int:
        # The pool reads its cap at every tick: a tick counter.
        ticks.append(clock[0])
        return 100

    async def source() -> recorder.BybitCatalogue:
        reads.append(clock[0])
        return _live_catalogue(FIVE)

    async def run() -> None:
        pool = recorder.BybitPool(tmp_path, FIVE, cap, _rules(refresh_s=300), source=source)
        task = asyncio.create_task(pool.run())

        async def ticked(count: int) -> None:
            mark = len(ticks)
            await _until(lambda: len(ticks) >= mark + count, task)

        try:
            await _until(lambda: pool.next_refresh == 1_300.0, task)
            clock[0] = 1_299.0
            await ticked(5)
            assert reads == []
            clock[0] = 1_300.0
            await _until(lambda: len(reads) == 1, task)
            await ticked(5)
            assert reads == [1_300.0]
            assert pool.next_refresh == 1_600.0
            clock[0] = 1_600.0
            await _until(lambda: len(reads) == 2, task)
            await ticked(5)
            assert reads == [1_300.0, 1_600.0]
        finally:
            await _stop(task)

    monkeypatch.setattr(recorder, "monotonic_s", lambda: clock[0])
    monkeypatch.setattr(recorder, "reconnect_jitter", lambda: 0.0)
    monkeypatch.setattr(websockets, "connect", refused)
    asyncio.run(run())


def test_venue_worker_pool_rereads_the_catalogue_rules_of_the_current_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "settings"
    config = _mutated("catalogue_refresh_s", 120)
    _set(config, "max_drop_fraction", 0.25)
    settings = recorder.LiveSettings(_write_live(folder, config))
    pools: list[recorder.BybitPool] = []

    async def run() -> None:
        started = asyncio.Event()

        async def fake_run(pool: recorder.BybitPool) -> None:
            pools.append(pool)
            started.set()
            await asyncio.Event().wait()

        monkeypatch.setattr(recorder.BybitPool, "run", fake_run)
        monkeypatch.setattr(recorder, "PublicHTTP", lambda: PublicPeer(list(BYBIT_LIVE_PAGES)))
        root = tmp_path / "recording"
        worker = asyncio.create_task(recorder.live_worker(root, "bybit", settings, None))
        try:
            await asyncio.wait_for(started.wait(), WAIT_S)
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    asyncio.run(run())
    [pool] = pools
    assert pool.symbols == BYBIT_LIVE_SCOPE
    assert pool.source is not None
    assert pool.rules() == recorder.CatalogueRules(120, 0.25)
    # The worker re-reads its settings every minute; the pool takes the current rules each time.
    _set(config, "catalogue_refresh_s", 600)
    _set(config, "max_drop_fraction", 0.05)
    _write_live(folder, config)
    assert settings.reload()
    assert pool.rules() == recorder.CatalogueRules(600, 0.05)


# --- Review round 1 of the live catalogue (record review-round1-4c8610.json): A-G ---------------


def _no_sockets(started: list[list[str]]) -> Callable[..., None]:
    """BybitPool._start replaced: records the keys it would start, opens no socket."""

    def start(_pool: recorder.BybitPool, keys: Collection[str] | None = None) -> None:
        started.append(sorted(keys or []))

    return start


def test_a_connection_a_refresh_opens_saves_its_coverage_from_the_refresh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A: a kill before the first flush of a connection the refresh opened (no room) still gives
    the restart a gap from the refresh, never from the restart."""
    _room(monkeypatch)
    clock = [10_000]
    started: list[list[str]] = []
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    monkeypatch.setattr(recorder.BybitPool, "_start", _no_sockets(started))
    # Cap 100: AAA..DDD fill c00, so EEE opens c01.
    pool = recorder.BybitPool(tmp_path, FIVE[:4], lambda: 100, _rules(max_drop=0.5))
    pool.plan()
    clock[0] = 20_000
    asyncio.run(pool._apply(_live_catalogue(FIVE)))
    # _apply starts each layout key without a task. plan() alone starts none (run() starts c00
    # before any refresh), so c00 is listed here too; the subject is c01's saved coverage.
    assert "c01" in started[0]
    assert _progress(tmp_path, "c01")["latest_ms"] == 20_000
    clock[0] = 30_000
    restart = recorder.BybitPool(tmp_path, FIVE, lambda: 100)
    restart.plan()
    assert restart.connections["c01"].symbols == ["EEEUSDT"]
    assert restart.connections["c01"].down_since == 20_000


def test_a_refused_topic_is_handled_per_topic_and_the_other_members_stay_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """B: two topics Bybit does not serve in a session's first subscribe. Measured: each answer
    names the first unknown topic and subscribes nothing, so the rest is sent again until AAA
    alone is subscribed, on the same socket. Each refused topic gets a stopped gap row; the next
    refresh tries them again (refused again: no second row); once served they are recorded and
    their gap ends."""
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    root = tmp_path / "recording"
    unserved = frozenset({"publicTrade.NEWAUSDT", "publicTrade.NEWBUSDT"})
    peer = RefreshPeer(unserved=unserved)
    members = ["AAAUSDT", "NEWAUSDT", "NEWBUSDT"]
    refused_rows: list[dict[str, Any]] = []

    async def run() -> None:
        feed = CatalogueFeed()
        pool = recorder.BybitPool(root, members, lambda: 15_000, _rules(), source=feed.read)
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(pool.run())
            try:
                await _until(lambda: len(_taker_rows(root, "AAAUSDT")) == 1, task)
                refused_rows.extend(row for row in _gap_rows(root) if row["to_ms"] is None)
                feed.queue.put_nowait(_live_catalogue(members, "unchanged"))
                # Both retries refused again and handled by the pool (the peer counts a refusal
                # before it answers): both topics are blocked again.
                c00 = pool.connections["c00"]
                both = {"NEWAUSDT", "NEWBUSDT"}
                await _until(lambda: len(peer.refused) == 4 and c00.blocked == both, task)
                peer.unserved.clear()
                feed.queue.put_nowait(_live_catalogue(members, "unchanged"))
                await _until(
                    lambda: all(len(_taker_rows(root, s)) == 1 for s in ("NEWAUSDT", "NEWBUSDT")),
                    task,
                )
            finally:
                await _stop(task)

    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(run())
    # One socket throughout: no reconnect.
    assert peer.connections == 1
    assert "stream disconnected" not in caplog.text
    assert [args for _number, _op, args in peer.requests] == [
        _topics(members),
        _topics(["AAAUSDT", "NEWBUSDT"]),
        _topics(["AAAUSDT"]),
        _topics(["NEWAUSDT", "NEWBUSDT"]),
        _topics(["NEWBUSDT"]),
        _topics(["NEWAUSDT", "NEWBUSDT"]),
    ]
    assert peer.refused == _topics(["NEWAUSDT", "NEWBUSDT", "NEWAUSDT", "NEWBUSDT"])
    message = "error:handler not found,topic:publicTrade.NEWAUSDT"
    assert f"bybit c00 subscribe refused ({message})" in caplog.text
    # The first refusals stopped each topic's coverage; the repeated ones wrote nothing more.
    assert sorted(row["symbols"] for row in refused_rows) == [["NEWAUSDT"], ["NEWBUSDT"]]
    rows = _gap_rows(root)
    for symbol in ("NEWAUSDT", "NEWBUSDT"):
        [stopped] = [row for row in rows if row["symbols"] == [symbol] and row["to_ms"] is None]
        [ended] = [row for row in rows if row["symbols"] == [symbol] and row["to_ms"] is not None]
        assert ended["from_ms"] == stopped["from_ms"] <= ended["to_ms"]
        assert ended["conn"] == stopped["conn"] == "c00"
    # The connection's own first-start gap ended at AAA's first trade; AAA was never resent.
    [first] = [row for row in rows if row["symbols"] == members]
    assert first["to_ms"] is not None
    assert len(_taker_rows(root, "AAAUSDT")) == 1


def test_an_already_subscribed_refusal_sends_again_only_the_topics_after_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B: measured, the topics before an already subscribed one were subscribed and those after
    it were not; the connection is not reconnected and nothing is blocked."""
    _room(monkeypatch)
    pool = recorder.BybitPool(tmp_path, FIVE[:3], lambda: 15_000)
    pool.plan()
    c00 = pool.connections["c00"]
    c00.pending = {"c00-2": FIVE[:3]}
    c00.subscribed = frozenset(FIVE[:3])
    message = "error:already subscribed,topic:publicTrade.BBBUSDT"
    pool._frame(c00, {**BYBIT_ACK, "success": False, "ret_msg": message, "req_id": "c00-2"})
    assert c00.subscribed == frozenset({"AAAUSDT", "BBBUSDT"})
    assert (c00.pending, c00.blocked, c00.resubscribe) == ({}, set(), True)
    assert not (tmp_path / "gaps").exists()


@pytest.mark.parametrize(
    "answer",
    [
        {"req_id": "", "ret_msg": "error:handler not found,topic:publicTrade.AAAUSDT"},
        {"req_id": "c00-1", "ret_msg": "error:handler not found"},
        {"req_id": "c00-1", "ret_msg": "Invalid symbol :[publicTrade.AAAUSDT]"},
        {"req_id": "c00-1", "ret_msg": "error:handler not found,topic:publicTrade.ZZZUSDT"},
        {"req_id": "c00-1", "ret_msg": "error:handler not found,topic:orderbook.50.AAAUSDT"},
        {
            "req_id": "c00-1",
            "ret_msg": "error:handler not found,topic:publicTrade.AAAUSDT",
            "op": "unsubscribe",
        },
    ],
    ids=[
        "no-request-of-this-socket",
        "no-topic",
        "unmeasured-format",
        "topic-not-in-the-request",
        "other-channel",
        "not-a-subscribe",
    ],
)
def test_a_refusal_that_cannot_be_attributed_to_a_sent_topic_reconnects(
    tmp_path: Path, answer: dict[str, str]
) -> None:
    pool = recorder.BybitPool(tmp_path, FIVE[:3], lambda: 15_000)
    connection = recorder.BybitConnection(
        "c00", FIVE[:3], None, None, subscribed=frozenset(FIVE[:3]), pending={"c00-1": FIVE[:3]}
    )
    with pytest.raises(recorder.BybitRefusalError):
        pool._frame(connection, {**BYBIT_ACK, "success": False, **answer})
    assert connection.pending == {"c00-1": FIVE[:3]}
    assert connection.subscribed == frozenset(FIVE[:3])
    assert (connection.blocked, connection.resubscribe) == (set(), False)


def test_a_start_journals_its_change_and_stops_the_gap_of_each_member_it_drops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """C (1) and F: symbols removed or added while the recorder was down are journaled by the
    start, and each dropped member gets a stopped gap row from its prior coverage."""
    _room(monkeypatch)
    clock = [10_000]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    # Cap 50: c00 = AAA, BBB covered to 5,000; c01 = CCC, DDD with no trade since the first
    # start (its saved coverage is that start, 10,000); c02 = EEE covered to 6,000.
    first = recorder.BybitPool(tmp_path, FIVE, lambda: 50, source_sha256="a" * 64)
    first.plan()
    first_sha256 = _assignment_sha256(tmp_path)
    for key, latest in (("c00", 5_000), ("c02", 6_000)):
        first.connections[key].latest = latest
        first._save(first.connections[key])
    clock[0] = 20_000
    kept = ["AAAUSDT", "CCCUSDT", "FFFUSDT"]
    restart = recorder.BybitPool(tmp_path, kept, lambda: 50, source_sha256="b" * 64)
    restart.plan()
    # Each dropped member stops at its connection's saved coverage.
    assert sorted(_gap_rows(tmp_path), key=lambda row: row["conn"]) == [
        {
            "from_ms": 5_000,
            "to_ms": None,
            "conn": "c00",
            "symbols_sha256": _digest(["BBBUSDT"]),
            "symbols": ["BBBUSDT"],
            "stopped_ms": 20_000,
        },
        {
            "from_ms": 10_000,
            "to_ms": None,
            "conn": "c01",
            "symbols_sha256": _digest(["DDDUSDT"]),
            "symbols": ["DDDUSDT"],
            "stopped_ms": 20_000,
        },
        {
            "from_ms": 6_000,
            "to_ms": None,
            "conn": "c02",
            "symbols_sha256": _digest(["EEEUSDT"]),
            "symbols": ["EEEUSDT"],
            "stopped_ms": 20_000,
        },
    ]
    rows = sorted(_rows(tmp_path / "catalogue/bybit"), key=lambda row: row["ts"])
    assert rows == [
        {
            "ts": 10_000,
            "data": {
                "added": FIVE,
                "removed": [],
                "assignment_sha256": first_sha256,
                "source_sha256": "a" * 64,
            },
        },
        {
            "ts": 20_000,
            "data": {
                "added": ["FFFUSDT"],
                "removed": ["BBBUSDT", "DDDUSDT", "EEEUSDT"],
                "assignment_sha256": _assignment_sha256(tmp_path),
                "source_sha256": "b" * 64,
            },
        },
    ]


@pytest.mark.parametrize("failure", ["kill", "disk-floor"])
def test_a_committed_change_whose_row_is_missing_is_journaled_once_by_the_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """C (2): a kill or a refused write between the refresh's assignment commit and its journal
    row loses no row: the restart writes it from the assignment, and writing it again (a second
    restart over the same assignment) adds no second row."""
    _room(monkeypatch)
    pool = recorder.BybitPool(tmp_path, FIVE, lambda: 100, _rules(max_drop=0.5))
    pool.plan()
    real_journal, real_publish_layout = (
        recorder.BybitPool._journal_change,
        recorder.BybitPool._publish_layout,
    )

    def lost_row(
        owner: recorder.BybitPool, change: dict[str, Any] | None, assignment_sha256: str
    ) -> None:
        if change is not None and change["added"] == ["FFFUSDT"]:
            if failure == "kill":
                raise _KilledError
            raise OSError("disk free-space floor reached; recording paused, nothing deleted")
        real_journal(owner, change, assignment_sha256)

    listed = [*FIVE, "FFFUSDT"]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(recorder.BybitPool, "_journal_change", lost_row)
        with pytest.raises((_KilledError, OSError)):
            asyncio.run(pool._apply(_live_catalogue(listed, "listing")))
    committed = _assignment_sha256(tmp_path)
    assert _assignment(tmp_path)["change"]["added"] == ["FFFUSDT"]
    assert [row["added"] for row in _catalogue_journal(tmp_path)] == [FIVE]

    def killed_after_journal(*_args: object) -> None:
        raise _KilledError

    # A restart killed before its own commit has already written the missing row ...
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(recorder.BybitPool, "_publish_layout", killed_after_journal)
        with pytest.raises(_KilledError):
            recorder.BybitPool(tmp_path, listed, lambda: 100).plan()
    assert _assignment_sha256(tmp_path) == committed
    # ... and the next restart, over the same assignment, writes it again: still one row.
    assert recorder.BybitPool._publish_layout is real_publish_layout
    recorder.BybitPool(tmp_path, listed, lambda: 100).plan()
    rows = _catalogue_journal(tmp_path)
    assert sorted(row["added"] for row in rows) == [FIVE, ["FFFUSDT"]]
    [listing] = [row for row in rows if row["added"] == ["FFFUSDT"]]
    assert listing["assignment_sha256"] == committed
    assert len(list((tmp_path / "catalogue/bybit").rglob("*.jsonl.gz"))) == 2


def test_a_failure_after_the_refresh_commit_keeps_the_new_layout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D: a step after the assignment commit fails (here the old files' clean-up): the new layout
    is the durable one, so the pool keeps it, and a later save of a connection writes its new
    members into its new generation's file."""
    _room(monkeypatch)
    # A start before the fixture's trades: its seeded coverage (the start) stays below them.
    monkeypatch.setattr(recorder, "now_ms", lambda: 10_000)
    pool = recorder.BybitPool(tmp_path, FIVE, lambda: 100, _rules(max_drop=0.5))
    pool.plan()
    refreshed = ["AAAUSDT", "CCCUSDT", "DDDUSDT", "EEEUSDT", "FFFUSDT"]

    def cleanup_failed(_pool: recorder.BybitPool) -> None:
        raise OSError("iterdir failed")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(recorder.BybitPool, "_remove_other_generations", cleanup_failed)
        with pytest.raises(OSError, match="iterdir failed"):
            asyncio.run(pool._apply(_live_catalogue(refreshed)))
    layout = {"c00": ["AAAUSDT", "CCCUSDT", "DDDUSDT"], "c01": ["EEEUSDT", "FFFUSDT"]}
    assert _assignment(tmp_path)["generation"] == 2
    assert _assignment(tmp_path)["connections"] == layout
    assert _layout(pool) == layout
    assert (pool.generation, pool.symbols, pool.taker_scope) == (2, refreshed, frozenset(refreshed))
    assert all(connection.resubscribe for connection in pool.connections.values())
    c00 = pool.connections["c00"]
    c00.down_since = None
    pool.takers.observe(_trade_frame("AAAUSDT", "after-"))
    pool.flush(final=True)
    assert _progress(tmp_path, "c00")["symbols"] == layout["c00"]
    assert _progress(tmp_path, "c00")["latest_ms"] == TRADE_MS + 1


class _SwitchingCatalogue:
    """instruments-info linear for one listing that switches from PreLaunch to Trading once the
    first read is answered: the default read serves Trading rows only, the PreLaunch read
    PreLaunch rows only (measured 2026-11-29)."""

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []

    async def get(self, venue: str, path: str, params: dict[str, str] | None = None) -> object:
        assert (venue, path) == ("bybit", "/v5/market/instruments-info")
        self.calls.append(dict(params or {}))
        trading = len(self.calls) > 1
        prelaunch_read = (params or {}).get("status") == "PreLaunch"
        status = "Trading" if trading else "PreLaunch"
        listing = _instrument(("NEWUSDT", "LinearPerpetual", status, "NEW", "USDT", "", "1", "0"))
        btc = _instrument(("BTCUSDT", "LinearPerpetual", "Trading", "BTC", "USDT", "", "1", "0"))
        rows = [] if prelaunch_read else [btc]
        if prelaunch_read != trading:
            rows.append(listing)
        return _instruments_page(rows)


def test_a_listing_that_starts_trading_between_the_two_reads_stays_in_the_catalogue() -> None:
    """E: the PreLaunch read runs first, so a listing that switches between the reads is in the
    second one (read in the other order it would be in neither)."""
    peer = _SwitchingCatalogue()
    catalogue = asyncio.run(recorder.bybit_live_catalogue(peer))
    assert [call.get("status", "") for call in peer.calls] == ["PreLaunch", ""]
    assert catalogue.symbols == ("BTCUSDT", "NEWUSDT")


def test_a_cut_catalogue_body_at_start_is_retried_like_any_catalogue_outage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """G: http.client.IncompleteRead (a cut body) is not an OSError; at start it takes the
    catalogue retry instead of ending the worker."""
    replies: list[object] = [http.client.IncompleteRead(b"{"), *BYBIT_LIVE_PAGES]
    pools: list[recorder.BybitPool] = []

    async def run() -> None:
        started = asyncio.Event()

        async def fake_run(pool: recorder.BybitPool) -> None:
            pools.append(pool)
            started.set()
            await asyncio.Event().wait()

        async def functional_sleep(_seconds: float) -> None:
            await REAL_SLEEP(0.001)

        monkeypatch.setattr(recorder.BybitPool, "run", fake_run)
        monkeypatch.setattr(recorder, "PublicHTTP", lambda: PublicPeer(replies))
        monkeypatch.setattr(asyncio, "sleep", functional_sleep)
        task = asyncio.create_task(recorder.bybit_stream(tmp_path / "recording"))
        try:
            await asyncio.wait_for(started.wait(), WAIT_S)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    with caplog.at_level(logging.WARNING, logger="public-market"):
        asyncio.run(run())
    assert "Bybit catalogue unavailable: IncompleteRead(1 bytes read)" in caplog.text
    [pool] = pools
    assert pool.symbols == BYBIT_LIVE_SCOPE
    assert pool.source_sha256 == _canonical_sha256(BYBIT_LIVE_PAGES)


# --- Review round 2 (record review-round2-a4099b.json): items 1-3 ------------------------------
# Item 1 (rounds 2 and 3): a refused topic is tracked per symbol, never on its connection's shared
# coverage. The pool starts and the refusals happen before the fixture's trades (TRADE_MS).
START_MS = TRADE_MS - 100_000
REFUSAL_MS = TRADE_MS - 50_000


def _refusal_of(symbol: str, req_id: str) -> dict[str, Any]:
    """Bybit's measured answer to a subscribe holding a topic its stream does not serve."""
    message = f"error:handler not found,topic:publicTrade.{symbol}"
    return {**BYBIT_ACK, "success": False, "ret_msg": message, "req_id": req_id}


def _open_pool(root: Path, members: list[str], cap: Callable[[], int]) -> recorder.BybitPool:
    """A started pool whose c00 holds its members on an open socket, one subscribe pending."""
    pool = recorder.BybitPool(root, members, cap)
    pool.plan()
    c00 = pool.connections["c00"]
    c00.down_since = None
    c00.pending = {"c00-1": list(c00.symbols)}
    c00.subscribed = frozenset(c00.symbols)
    return pool


def _floor_on_gaps(real: Callable[..., int]) -> Callable[..., int]:
    """Journal.publish refusing the gaps area (the disk floor) and writing every other area."""

    def publish(journal: recorder.Journal, area: str, rows: list[dict[str, Any]]) -> int:
        if area == "gaps/bybit":
            raise OSError("disk free-space floor reached; recording paused, nothing deleted")
        return real(journal, area, rows)

    return publish


def test_each_refusal_is_its_own_symbols_and_co_members_keep_their_real_coverage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refusals at R1 < R2 on one connection, then AAA trades: c00's saved coverage follows AAA
    (no shared cap), the refusals are saved per symbol, and a restart gives each refused symbol
    its own stopped row from its own refusal while c00's gap starts at its real coverage."""
    _room(monkeypatch)
    clock = [START_MS]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    members = ["AAAUSDT", "NEWAUSDT", "NEWBUSDT"]
    pool = _open_pool(tmp_path, members, lambda: 15_000)
    c00 = pool.connections["c00"]
    clock[0] = REFUSAL_MS
    pool._frame(c00, _refusal_of("NEWAUSDT", "c00-1"))
    c00.pending = {"c00-2": ["AAAUSDT", "NEWBUSDT"]}
    clock[0] = REFUSAL_MS + 1_000
    pool._frame(c00, _refusal_of("NEWBUSDT", "c00-2"))
    pool.takers.observe(_trade_frame("AAAUSDT", "later-"))
    pool.flush(final=True)
    assert _progress(tmp_path, "c00")["latest_ms"] == TRADE_MS + 1
    assert _progress(tmp_path, "c00")["refused"] == {
        "NEWAUSDT": REFUSAL_MS,
        "NEWBUSDT": REFUSAL_MS + 1_000,
    }
    restart_ms = TRADE_MS + 60_000
    clock[0] = restart_ms
    restart = recorder.BybitPool(tmp_path, members, lambda: 15_000)
    restart.plan()
    assert restart.connections["c00"].down_since == TRADE_MS + 1
    rows = [row for row in _gap_rows(tmp_path) if row.get("stopped_ms") == restart_ms]
    assert sorted((row["symbols"], row["from_ms"], row["conn"]) for row in rows) == [
        (["NEWAUSDT"], REFUSAL_MS, "c00"),
        (["NEWBUSDT"], REFUSAL_MS + 1_000, "c00"),
    ]
    assert all(row["to_ms"] is None for row in rows)
    # The restart's generation starts with no refusal: a later restart repeats no such row.
    assert _progress(tmp_path, "c00")["refused"] == {}


def test_an_acknowledged_subscribe_ends_the_refusal_of_its_topic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After a refusal, the next subscribe of NEW is acknowledged (no trade yet): NEW is covered
    from the ack, so its own gap row ends there and the progress file drops the refusal."""
    _room(monkeypatch)
    clock = [START_MS]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    pool = _open_pool(tmp_path, ["AAAUSDT", "NEWUSDT"], lambda: 15_000)
    c00 = pool.connections["c00"]
    clock[0] = REFUSAL_MS
    pool._frame(c00, _refusal_of("NEWUSDT", "c00-1"))
    assert _progress(tmp_path, "c00")["refused"] == {"NEWUSDT": REFUSAL_MS}
    c00.pending = {"c00-2": ["NEWUSDT"]}
    clock[0] = REFUSAL_MS + 5_000
    pool._frame(c00, {**BYBIT_ACK, "req_id": "c00-2"})
    assert (c00.refused_since, c00.pending) == ({}, {})
    assert _progress(tmp_path, "c00")["refused"] == {}
    rows = [row for row in _gap_rows(tmp_path) if row["symbols"] == ["NEWUSDT"]]
    assert len(rows) == 2
    assert {(row["from_ms"], row["to_ms"]) for row in rows} == {
        (REFUSAL_MS, None),
        (REFUSAL_MS, REFUSAL_MS + 5_000),
    }


def test_a_refused_topic_with_no_ack_ends_its_refusal_at_its_first_trade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The measured 'already subscribed' case: a request [BBB, CCC] where BBB was refused before
    and CCC is already subscribed. Bybit subscribes BBB (it comes before CCC) but answers with the
    refusal of CCC, so BBB gets no success ack: only its first trade, through _frame, ends its
    refusal, with its own row closed, the refusal gone from the progress file and no stopped row
    for it after a restart."""
    _room(monkeypatch)
    clock = [START_MS]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    pool = _open_pool(tmp_path, ["BBBUSDT", "CCCUSDT"], lambda: 15_000)
    c00 = pool.connections["c00"]
    clock[0] = REFUSAL_MS
    pool._frame(c00, _refusal_of("BBBUSDT", "c00-1"))
    # The next refresh lifts the block and the socket sends BBB with CCC, already subscribed.
    c00.blocked.clear()
    c00.pending = {"c00-3": ["BBBUSDT", "CCCUSDT"]}
    c00.subscribed = frozenset({"BBBUSDT", "CCCUSDT"})
    message = "error:already subscribed,topic:publicTrade.CCCUSDT"
    pool._frame(c00, {**BYBIT_ACK, "success": False, "ret_msg": message, "req_id": "c00-3"})
    assert c00.refused_since == {"BBBUSDT": REFUSAL_MS}
    assert c00.subscribed == frozenset({"BBBUSDT", "CCCUSDT"})
    first_trade_ms = REFUSAL_MS + 5_000
    clock[0] = first_trade_ms
    pool._frame(c00, _trade_frame("BBBUSDT", "first-"))
    assert c00.refused_since == {}
    assert _progress(tmp_path, "c00")["refused"] == {}
    rows = [row for row in _gap_rows(tmp_path) if row["symbols"] == ["BBBUSDT"]]
    assert len(rows) == 2
    assert {(row["from_ms"], row["to_ms"]) for row in rows} == {
        (REFUSAL_MS, None),
        (REFUSAL_MS, first_trade_ms),
    }
    restart_ms = TRADE_MS + 60_000
    clock[0] = restart_ms
    recorder.BybitPool(tmp_path, ["BBBUSDT", "CCCUSDT"], lambda: 15_000).plan()
    assert [row for row in _gap_rows(tmp_path) if row.get("stopped_ms") == restart_ms] == []


def test_a_late_refusal_of_a_symbol_the_refresh_removed_leaves_no_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A refresh removed NEW while the subscribe holding it was out: its refusal is logged and
    ignored (no block, no refusal, no row), and the rest of the request is sent again."""
    _room(monkeypatch)
    pool = _open_pool(tmp_path, ["AAAUSDT", "NEWUSDT"], lambda: 15_000)
    c00 = pool.connections["c00"]
    c00.symbols = ["AAAUSDT"]
    with caplog.at_level(logging.WARNING, logger="public-market"):
        pool._frame(c00, _refusal_of("NEWUSDT", "c00-1"))
    assert "bybit c00 refused NEWUSDT, no longer one of its members: ignored" in caplog.text
    assert (c00.refused_since, c00.blocked, c00.pending) == ({}, set(), {})
    assert (c00.subscribed, c00.resubscribe) == (frozenset(), True)
    assert not (tmp_path / "gaps").exists()
    assert _progress(tmp_path, "c00")["refused"] == {}


def test_a_resplit_carries_a_refusal_with_its_symbol_to_its_new_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ZZZ is refused on c00; a re-split moves ZZZ to c01: its refusal moves with it (in memory and
    in c01's progress file), c00 keeps none, and a restart writes ZZZ's row under c01."""
    _room(monkeypatch)
    clock = [START_MS]
    caps = [15_000]
    started: list[list[str]] = []
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    monkeypatch.setattr(recorder.BybitPool, "_start", _no_sockets(started))
    members = ["AAAUSDT", "BBBUSDT", "ZZZUSDT"]
    pool = _open_pool(tmp_path, members, lambda: caps[0])
    clock[0] = REFUSAL_MS
    pool._frame(pool.connections["c00"], _refusal_of("ZZZUSDT", "c00-1"))
    # Cap 50 holds two topics: c00 = AAA, BBB and ZZZ moves to c01.
    clock[0] = REFUSAL_MS + 10_000
    caps[0] = 50
    asyncio.run(pool._resplit(50))
    c00, c01 = pool.connections["c00"], pool.connections["c01"]
    assert (c00.symbols, c01.symbols) == (["AAAUSDT", "BBBUSDT"], ["ZZZUSDT"])
    assert (c01.refused_since, c01.blocked) == ({"ZZZUSDT": REFUSAL_MS}, {"ZZZUSDT"})
    assert (c00.refused_since, c00.blocked) == ({}, set())
    assert _progress(tmp_path, "c01")["refused"] == {"ZZZUSDT": REFUSAL_MS}
    assert _progress(tmp_path, "c00")["refused"] == {}
    clock[0] = TRADE_MS
    recorder.BybitPool(tmp_path, members, lambda: 50).plan()
    [row] = [row for row in _gap_rows(tmp_path) if row.get("stopped_ms") == TRADE_MS]
    assert (row["conn"], row["symbols"], row["from_ms"], row["to_ms"]) == (
        "c01",
        ["ZZZUSDT"],
        REFUSAL_MS,
        None,
    )


def test_a_refusal_row_refused_by_the_disk_floor_is_written_once_before_the_refusal_is_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The disk floor refuses the refusal's row: the refusal stays in memory (a repeated refusal
    queues no second row) but not in the progress file; the next save writes the row first, then
    the refusal, and AAA's coverage is not held back by it."""
    _room(monkeypatch)
    clock = [START_MS]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    pool = _open_pool(tmp_path, ["AAAUSDT", "NEWUSDT"], lambda: 15_000)
    c00 = pool.connections["c00"]
    clock[0] = REFUSAL_MS
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(recorder.Journal, "publish", _floor_on_gaps(recorder.Journal.publish))
        with pytest.raises(OSError, match="free-space floor"):
            pool._frame(c00, _refusal_of("NEWUSDT", "c00-1"))
        c00.pending = {"c00-2": ["NEWUSDT"]}
        pool._frame(c00, _refusal_of("NEWUSDT", "c00-2"))
    assert (c00.refused_since, c00.blocked) == ({"NEWUSDT": REFUSAL_MS}, {"NEWUSDT"})
    assert [row["data"]["symbols"] for row in pool.gaps.rows] == [["NEWUSDT"]]
    assert _progress(tmp_path, "c00")["refused"] == {}
    pool.takers.observe(_trade_frame("AAAUSDT", "later-"))
    pool.flush(final=True)
    [row] = _gap_rows(tmp_path)
    assert (row["symbols"], row["from_ms"], row["to_ms"]) == (["NEWUSDT"], REFUSAL_MS, None)
    assert _progress(tmp_path, "c00")["refused"] == {"NEWUSDT": REFUSAL_MS}
    assert _progress(tmp_path, "c00")["latest_ms"] == TRADE_MS + 1


@pytest.mark.parametrize("plain", ["same", "other"])
def test_a_start_takes_its_stored_change_row_in_other_gzip_bytes_as_journaled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, plain: str
) -> None:
    """Item 2: every start re-writes the stored change's row. The file under the row's name may
    hold other gzip bytes of the same row (another zlib build): that is the row, the start goes
    on and writes nothing. Another row under that name is still refused."""
    _room(monkeypatch)
    recorder.BybitPool(tmp_path, FIVE, lambda: 100).plan()
    [path] = list((tmp_path / "catalogue/bybit").rglob("*.jsonl.gz"))
    content = gzip.decompress(path.read_bytes()) if plain == "same" else b'{"ts":0}\n'
    other = gzip.compress(content, compresslevel=9, mtime=1)
    assert other != path.read_bytes()
    path.write_bytes(other)
    restart = recorder.BybitPool(tmp_path, FIVE, lambda: 100)
    if plain == "same":
        restart.plan()
        assert _assignment(tmp_path)["generation"] == 2
    else:
        with pytest.raises(OSError, match="existing publication differs"):
            restart.plan()
        assert _assignment(tmp_path)["generation"] == 1
    assert list((tmp_path / "catalogue/bybit").rglob("*.jsonl.gz")) == [path]
    assert path.read_bytes() == other


def test_a_connection_a_start_opens_with_only_new_members_saves_its_coverage_from_that_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Item 3: a start's connections whose members were never recorded save the start as their
    coverage: a kill before their first flush gives the restart a gap from that start (not the
    restart), and a member dropped then gets a stopped row from it."""
    _room(monkeypatch)
    clock = [10_000]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    recorder.BybitPool(tmp_path, FIVE, lambda: 100).plan()
    assert [_progress(tmp_path, key)["latest_ms"] for key in ("c00", "c01")] == [10_000] * 2
    # A kill before any flush; the restart drops EEE and adds five symbols. c00 is full, so FFF
    # to III fill a new c01 and JJJ overflows onto a new c02: both all new, from this start.
    clock[0] = 30_000
    added = ["FFFUSDT", "GGGUSDT", "HHHUSDT", "IIIUSDT", "JJJUSDT"]
    restart = recorder.BybitPool(tmp_path, [*FIVE[:4], *added], lambda: 100)
    restart.plan()
    starts = {key: (c.symbols, c.latest, c.down_since) for key, c in restart.connections.items()}
    assert starts == {
        "c00": (FIVE[:4], 10_000, 10_000),
        "c01": (added[:4], 30_000, 30_000),
        "c02": (added[4:], 30_000, 30_000),
    }
    assert [_progress(tmp_path, key)["latest_ms"] for key in ("c01", "c02")] == [30_000] * 2
    [row] = _gap_rows(tmp_path)
    assert (row["conn"], row["symbols"], row["from_ms"], row["to_ms"]) == (
        "c01",
        ["EEEUSDT"],
        10_000,
        None,
    )


# --- Venue worker status and storage files (LIVE-DESIGN 5.3 status, 8) -------------------------
# 2026-11-29 10:00:00 UTC and 2026-11-29 00:00:00 UTC, written out.
STATUS_HOUR_MS = 1_795_946_400_000
STATUS_DAY_MS = 1_795_910_400_000
HOUR = 3_600_000
DAY = 86_400_000


def _fake_proc(folder: Path, utime: int, stime: int, rss_kb: int = 12_345) -> tuple[Path, Path]:
    """Fake /proc/self/stat and /proc/self/status. The command name holds spaces and parentheses
    and every other stat field holds its own field number, so a neighbour of utime (field 14) or
    stime (field 15) reads another value; VmPeak (999,999 kB) and VmRSS (rss_kb) differ from
    VmHWM (54,321 kB)."""
    folder.mkdir(parents=True, exist_ok=True)
    fields = ["S", *map(str, range(4, 14)), str(utime), str(stime), *map(str, range(16, 53))]
    stat_path, status_path = folder / "stat", folder / "status"
    stat_path.write_text(f"4242 (live (x) worker) {' '.join(fields)}\n", encoding="utf-8")
    status_path.write_text(
        f"Name:\tpython3\nVmPeak:\t  999999 kB\nVmHWM:\t   54321 kB\nVmRSS:\t{rss_kb:>8} kB\n",
        encoding="utf-8",
    )
    return stat_path, status_path


def _clock_ticks(monkeypatch: pytest.MonkeyPatch, per_second: int) -> None:
    real = os.sysconf
    monkeypatch.setattr(
        os, "sysconf", lambda name: per_second if name == "SC_CLK_TCK" else real(name)
    )


def _venue_status(root: Path, venue: str, proc: Path) -> recorder.VenueStatus:
    stat_path, status_path = _fake_proc(proc, 1, 1)
    return recorder.VenueStatus(root, venue, proc_stat=stat_path, proc_status=status_path)


def _status(root: Path, venue: str) -> dict[str, Any]:
    path = root / "progress/streams" / venue / "status.json"
    value: dict[str, Any] = json.loads(path.read_bytes())
    return value


def _storage(root: Path, venue: str) -> dict[str, Any]:
    value: dict[str, Any] = json.loads((root / "progress/storage" / f"{venue}.json").read_bytes())
    return value


def _gz_bytes(root: Path, *areas: str) -> int:
    return sum(path.stat().st_size for area in areas for path in (root / area).rglob("*.jsonl.gz"))


class _MovingSpace:
    """statvfs of a 1,000 GB filesystem whose free bytes the test moves (its floor: 120 GB)."""

    f_blocks = 1000 * 10**9
    f_frsize = 1

    def __init__(self, free: list[int]) -> None:
        self.free = free

    @property
    def f_bavail(self) -> int:
        return self.free[0]


def test_status_window_counts_a_fake_stream_and_reads_cpu_and_peak_rss_from_proc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every field of a closed window from a fake stream: frames and raw bytes per connection (a
    bytes frame and a non-ASCII text frame count their wire bytes), receive lags (one ahead of the
    host clock; a frame without an integer event time adds none), reconnects, the Journal's rows,
    compressed bytes and gap rows (an open gap row has no length), and the CPU seconds and peak
    RSS read from the injected /proc files; the storage file gets the same bytes and a sample."""
    _room(monkeypatch)
    _clock_ticks(monkeypatch, 250)
    opened = STATUS_HOUR_MS + 600_000
    clock = [opened]
    elapsed = [500.0]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    monkeypatch.setattr(recorder, "monotonic_s", lambda: elapsed[0])
    stat_path, status_path = _fake_proc(tmp_path / "proc", 1_000, 800)
    root = tmp_path / "recording"
    status = recorder.VenueStatus(root, "binance", proc_stat=stat_path, proc_status=status_path)
    journal = recorder.Journal(root, status)
    frames: list[tuple[str, str | bytes]] = [
        ("c00", '{"e":"aggTrade"}'),
        ("c00", b"\x00\x01\x02"),
        ("c00", '{"s":"é"}'),
        ("c01", "x" * 40),
    ]
    for key, frame in frames:
        status.received(key, frame)
    events: list[tuple[str, object]] = [
        ("c00", opened - 120),
        ("c00", opened - 4_000),
        ("c00", None),
        ("c00", str(opened)),
        ("c00", True),
        ("c01", opened + 3),
    ]
    for key, event in events:
        status.lag(key, opened, event)
    status.disconnected("c01")
    status.disconnected("c01")
    journal.publish("trades/binance", [{"ts": opened, "data": {"a": 1}}, {"ts": opened, "data": 2}])
    closed = {"from_ms": opened - 5_000, "to_ms": opened - 1_000}
    stopped = {"from_ms": opened - 500, "to_ms": None, "stopped_ms": opened}
    journal.publish(
        "gaps/binance", [{"ts": opened, "data": closed}, {"ts": opened, "data": stopped}]
    )
    # At the close the process holds 23,456 kB (VmRSS), below its earlier peak (VmHWM).
    _fake_proc(tmp_path / "proc", 1_700, 900, rss_kb=23_456)
    clock[0] = STATUS_HOUR_MS + HOUR + 2_000
    # The monotonic clock closes the window (3,600.25 s); the wall readings, information only,
    # span 3,002 s.
    elapsed[0] += 3_600.25
    status.tick()
    published = _gz_bytes(root, "trades", "gaps")
    assert _status(root, "binance") == {
        "schema": 1,
        "venue": "binance",
        "written_ms": STATUS_HOUR_MS + HOUR + 2_000,
        "started_ms": opened,
        "floor": False,
        "floor_ms": None,
        "hours": [
            {
                "from_ms": opened,
                "to_ms": STATUS_HOUR_MS + HOUR + 2_000,
                "messages": 4,
                # The UTF-8 frame is 10 bytes for its 9 characters.
                "raw_bytes": 16 + 3 + 10 + 40,
                "rows": 4,
                "compressed_bytes": published,
                "duration_s": 3_600.25,
                # (1,700 + 900) - (1,000 + 800) = 800 clock ticks at 250 per second.
                "cpu_s": 3.2,
                "max_rss_bytes": 54_321 * 1024,
                "rss_bytes": 23_456 * 1024,
                "reconnects": 2,
                "gaps": 2,
                "gap_ms": 4_000,
                "floor_refusals": 0,
                "connections": {
                    # Lags 120 and 4,000: p50 is the bound of 120's bucket, p99 is 4,000.
                    "c00": {
                        "messages": 3,
                        "raw_bytes": 29,
                        "reconnects": 0,
                        "lag_samples": 2,
                        "lag_p50_ms": 200,
                        "lag_p99_ms": 4_000,
                        "lag_max_ms": 4_000,
                    },
                    "c01": {
                        "messages": 1,
                        "raw_bytes": 40,
                        "reconnects": 2,
                        "lag_samples": 1,
                        "lag_p50_ms": -3,
                        "lag_p99_ms": -3,
                        "lag_max_ms": -3,
                    },
                },
            }
        ],
    }
    assert _storage(root, "binance") == {
        "schema": 1,
        "venue": "binance",
        "days": {"2026-11-29": published},
        "free": [[STATUS_HOUR_MS + HOUR + 2_000, 800 * 10**9]],
    }


def test_receive_lag_histogram_keeps_a_fixed_size_and_never_reports_below_the_true_lag() -> None:
    """100,000 lags leave the histogram at its fixed bucket count, never a list of samples; a
    percentile is the bound of the nearest-rank lag's bucket, capped by the largest lag."""
    assert 5_000 in recorder.LAG_BOUNDS_MS
    histogram = recorder.LagHistogram()
    assert histogram.summary() == {
        "lag_samples": 0,
        "lag_p50_ms": None,
        "lag_p99_ms": None,
        "lag_max_ms": None,
    }
    buckets = len(histogram.counts)
    for index in range(100_000):
        histogram.add(index % 10_000)
    assert set(vars(histogram)) == {"counts", "maximum"}
    assert len(histogram.counts) == buckets
    # Each lag 0..9,999 ten times: the true p50 (rank 50,000) is 4,999 and p99 (rank 99,000)
    # 9,899, shown as their buckets' bounds 5,000 and 10,000, the second capped by the maximum.
    assert histogram.summary() == {
        "lag_samples": 100_000,
        "lag_p50_ms": 5_000,
        "lag_p99_ms": 9_999,
        "lag_max_ms": 9_999,
    }


@pytest.mark.parametrize(
    ("lags", "p50", "p99"),
    [
        # Nearest rank: p50 of three is the 2nd (ceil 1.5), p99 the 3rd (ceil 2.97).
        ([10, 20, 30], 20, 30),
        # A lag on a bound counts in that bound's bucket (lag <= bound).
        ([5_000, 6_000], 5_000, 6_000),
        # Within one bucket above the true lag (4,200), never below it.
        ([4_100, 4_200, 9_000], 5_000, 9_000),
        # Ahead of the host clock: the bucket <= 0, capped by the largest lag.
        ([-40, -3], -3, -3),
        # Above the last bound: the largest lag itself.
        ([400_000], 400_000, 400_000),
    ],
)
def test_receive_lag_percentiles_use_the_nearest_rank_bucket_bound(
    lags: list[int], p50: int, p99: int
) -> None:
    histogram = recorder.LagHistogram()
    for lag in lags:
        histogram.add(lag)
    summary = histogram.summary()
    assert (summary["lag_p50_ms"], summary["lag_p99_ms"]) == (p50, p99)


def _line(start: int, steps: int, first: int, change_per_day: int) -> list[tuple[int, int]]:
    """Free-bytes samples every six hours from start, changing by exactly change_per_day."""
    quarter = DAY // 4
    return [(start + n * quarter, first + n * change_per_day // 4) for n in range(steps)]


TREND_AT_MS = 30 * DAY
# Outside the week before TREND_AT_MS (one older, one later): either would break every line.
OUTSIDE = [(TREND_AT_MS - 8 * DAY, 1), (TREND_AT_MS + HOUR, 10**15)]


@pytest.mark.parametrize(
    ("samples", "free", "expected"),
    [
        pytest.param(
            [*OUTSIDE, *_line(TREND_AT_MS - 5 * DAY, 21, 500 * 10**9, -10 * 10**9)],
            400 * 10**9,
            {"samples": 21, "span_days": 5.0, "trend": "decreasing"}
            | {"decrease_bytes_per_day": 10 * 10**9, "days_to_floor": 30.0},
            id="steady-decrease",
        ),
        pytest.param(
            _line(TREND_AT_MS - 2 * DAY, 9, 300 * 10**9, 5 * 10**9),
            400 * 10**9,
            {"samples": 9, "span_days": 2.0, "trend": "not decreasing"}
            | {"decrease_bytes_per_day": -5 * 10**9, "days_to_floor": None},
            id="increase",
        ),
        pytest.param(
            _line(TREND_AT_MS - 2 * DAY, 9, 300 * 10**9, 0),
            400 * 10**9,
            {"samples": 9, "span_days": 2.0, "trend": "not decreasing"}
            | {"decrease_bytes_per_day": 0, "days_to_floor": None},
            id="no-decrease",
        ),
        pytest.param(
            [(TREND_AT_MS, 300 * 10**9)],
            400 * 10**9,
            {"samples": 1, "span_days": 0.0, "trend": "not enough samples"}
            | {"decrease_bytes_per_day": None, "days_to_floor": None},
            id="one-sample",
        ),
        pytest.param(
            [(TREND_AT_MS - 23 * HOUR, 310 * 10**9), (TREND_AT_MS, 300 * 10**9)],
            400 * 10**9,
            {"samples": 2, "span_days": 0.96, "trend": "not enough samples"}
            | {"decrease_bytes_per_day": None, "days_to_floor": None},
            id="under-a-day",
        ),
        pytest.param(
            [(TREND_AT_MS - DAY, 310 * 10**9), (TREND_AT_MS, 300 * 10**9)],
            300 * 10**9,
            {"samples": 2, "span_days": 1.0, "trend": "decreasing"}
            | {"decrease_bytes_per_day": 10 * 10**9, "days_to_floor": 20.0},
            id="exactly-a-day",
        ),
        # Days are rounded to one decimal: 4 GB above the floor at 10 GB a day is 0.4 (not 0 or
        # 1), and 24.6 GB is 2.46 days, shown as 2.5 (not 2.4, 2 or 3).
        pytest.param(
            [(TREND_AT_MS - DAY, 114 * 10**9), (TREND_AT_MS, 104 * 10**9)],
            104 * 10**9,
            {"samples": 2, "span_days": 1.0, "trend": "decreasing"}
            | {"decrease_bytes_per_day": 10 * 10**9, "days_to_floor": 0.4},
            id="under-a-day-to-the-floor",
        ),
        pytest.param(
            [(TREND_AT_MS - DAY, 134_600_000_000), (TREND_AT_MS, 124_600_000_000)],
            124_600_000_000,
            {"samples": 2, "span_days": 1.0, "trend": "decreasing"}
            | {"decrease_bytes_per_day": 10 * 10**9, "days_to_floor": 2.5},
            id="a-fraction-rounded-to-one-decimal",
        ),
        pytest.param(
            _line(TREND_AT_MS - 5 * DAY, 21, 500 * 10**9, -10 * 10**9),
            90 * 10**9,
            {"samples": 21, "span_days": 5.0, "trend": "decreasing"}
            | {"decrease_bytes_per_day": 10 * 10**9, "days_to_floor": 0},
            id="below-the-floor",
        ),
        pytest.param(
            [(TREND_AT_MS, 100 * 10**9)],
            100 * 10**9,
            {"samples": 1, "span_days": 0.0, "trend": "not enough samples"}
            | {"decrease_bytes_per_day": None, "days_to_floor": 0},
            id="at-the-floor-without-a-trend",
        ),
        # Samples stamped after the forecast's own time (a wall clock that ran ahead) count none.
        pytest.param(
            [(TREND_AT_MS + HOUR, 310 * 10**9), (TREND_AT_MS + 2 * DAY, 300 * 10**9)],
            400 * 10**9,
            {"samples": 0, "span_days": 0.0, "trend": "not enough samples"}
            | {"decrease_bytes_per_day": None, "days_to_floor": None},
            id="only-future-samples",
        ),
    ],
)
def test_days_to_floor_from_the_filesystems_own_free_bytes_trend(
    samples: list[tuple[int, int]], free: int, expected: dict[str, Any]
) -> None:
    """The pure forecast: the least-squares trend of the week's samples (never those outside it),
    from at least a day of samples; no date for a trend that does not decrease; 0 days at or below
    the floor (100 GB here)."""
    assert recorder.STORAGE_MIN_SPAN_MS == 86_400_000
    floor = 100 * 10**9
    result = recorder.days_to_floor(samples, free, floor, TREND_AT_MS, 7 * DAY, 86_400_000)
    first = {"free_bytes": free, "floor_bytes": floor, "above_floor_bytes": free - floor}
    assert result == first | expected


def _agg_frame(aggregate: int, event_ms: int) -> dict[str, Any]:
    """A Binance aggTrade stream frame with its event time E; its trade time T is 100 s earlier,
    so a lag taken from T instead of E shows."""
    data = {"e": "aggTrade", "E": event_ms, "s": "BTCUSDT", "a": aggregate, "p": "100.01"}
    return {"stream": "btcusdt@aggTrade", "data": data | {"q": "0.001", "T": event_ms - 100_000}}


async def _record_until_the_floor(
    monkeypatch: pytest.MonkeyPatch,
    worker: Coroutine[Any, Any, None],
    frames: list[dict[str, Any]],
    free: list[int],
) -> BaseException | None:
    """Serve the Binance worker its first frame, then, once that trade is durable, bring the disk
    to the floor (110 of 1,000 GB free) and serve the second; return how the worker ended."""
    saved = asyncio.Event()
    original_publish = recorder.Journal.publish

    def observed_publish(owner: recorder.Journal, area: str, rows: list[dict[str, Any]]) -> int:
        count = original_publish(owner, area, rows)
        if area == "trades/binance":
            saved.set()
        return count

    async def peer(ws: ServerConnection) -> None:
        await ws.send(json.dumps(frames[0]))
        await asyncio.wait_for(saved.wait(), WAIT_S)
        free[0] = 110 * 10**9
        await ws.send(json.dumps(frames[1]))
        await ws.wait_closed()

    monkeypatch.setattr(recorder.Journal, "publish", observed_publish)
    real_connect = websockets.connect
    async with websockets.serve(peer, "127.0.0.1", 0) as server:
        local_url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"

        def connect(url: str, **kwargs: Any) -> Any:
            assert url == "wss://fstream.binance.com/market/stream?streams=btcusdt@aggTrade"
            return real_connect(local_url, **kwargs)

        monkeypatch.setattr(websockets, "connect", connect)
        task = asyncio.create_task(worker)
        [outcome] = await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), WAIT_S)
    return outcome


def _assert_every_file_kept(root: Path, before: dict[Path, bytes]) -> None:
    """Nothing deleted or changed at the floor; the worker added only its day files of frame 1
    (trade and gap row), its progress, status and storage files."""
    assert all(path.read_bytes() == body for path, body in before.items())
    added = [
        path.relative_to(root).as_posix()
        for path in sorted(root.rglob("*"))
        if path.is_file() and path not in before
    ]
    folders = [name.rsplit("/", 1)[0] if name.endswith(".jsonl.gz") else name for name in added]
    assert sorted(folders) == [
        "gaps/binance/2026-11-29",
        "progress/storage/binance.json",
        "progress/streams/binance.json",
        "progress/streams/binance/status.json",
        "trades/binance/2026-11-29",
    ]


def test_binance_worker_at_the_floor_exits_showing_floor_and_keeps_every_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The floor path is unchanged (LIVE-DESIGN 8): a refused flush re-raises and the worker exits
    for its supervisor to retry, deleting nothing. Its status is written at the first refusal and
    again with the closed window at the exit, both showing FLOOR."""
    root = tmp_path / "recording"
    fixed = STATUS_HOUR_MS + 1_234
    free = [800 * 10**9]
    monkeypatch.setattr(os, "statvfs", lambda _root: _MovingSpace(free))
    monkeypatch.setattr(recorder, "now_ms", lambda: fixed)
    monkeypatch.setattr(recorder, "REST_PAGE_SIZE", 1)
    # An earlier day's gap row (gap areas are never compacted), kept through the floor.
    earlier = {"from_ms": fixed - DAY - 9, "to_ms": fixed - DAY}
    recorder.Journal(root).publish("gaps/binance", [{"ts": fixed - DAY, "data": earlier}])
    before = {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}
    settings = recorder.LiveSettings(_write_live(tmp_path / "settings", LIVE_DEFAULT))
    frames = [_agg_frame(1, fixed - 250), _agg_frame(2, fixed - 6_000)]
    status_writes: list[dict[str, Any]] = []
    real_publish_bytes = recorder.publish_bytes

    def observed_bytes(path: Path, body: bytes, *, replace: bool = False) -> None:
        if path.name == "status.json":
            status_writes.append(json.loads(body))
        real_publish_bytes(path, body, replace=replace)

    monkeypatch.setattr(recorder, "publish_bytes", observed_bytes)
    worker = recorder.live_worker(root, "binance", settings, ["BTCUSDT"])
    outcome = asyncio.run(_record_until_the_floor(monkeypatch, worker, frames, free))
    assert isinstance(outcome, ExceptionGroup)
    [error] = outcome.exceptions
    assert isinstance(error, OSError)
    assert "free-space floor" in str(error)
    _assert_every_file_kept(root, before)
    assert _rows(root / "trades/binance") == [{"ts": fixed, "data": frames[0]}]
    # Written at once at the first refusal (no window closed yet), then at the exit.
    assert [
        (write["floor"], write["floor_ms"], len(write["hours"])) for write in status_writes
    ] == [
        (True, fixed, 0),
        (True, fixed, 1),
    ]
    [hour] = _status(root, "binance")["hours"]
    assert type(hour.pop("cpu_s")) is float
    assert hour.pop("duration_s") >= 0
    assert hour.pop("max_rss_bytes") >= hour.pop("rss_bytes") > 0
    raw = sum(len(json.dumps(frame)) for frame in frames)
    assert hour == {
        "from_ms": fixed,
        "to_ms": fixed,
        "messages": 2,
        "raw_bytes": raw,
        # The gap row and frame 1's trade; frame 2's flush was refused in the try, again in the
        # except (which re-raises) and in the final flush.
        "rows": 2,
        "compressed_bytes": _gz_bytes(root, "trades", "gaps") - sum(map(len, before.values())),
        "reconnects": 1,
        "gaps": 1,
        "gap_ms": 0,
        "floor_refusals": 3,
        "connections": {
            # Lags 250 and 6,000: E against the receive time (T would give 100,250 and 106,000).
            "c00": {
                "messages": 2,
                "raw_bytes": raw,
                "reconnects": 1,
                "lag_samples": 2,
                "lag_p50_ms": 500,
                "lag_p99_ms": 6_000,
                "lag_max_ms": 6_000,
            }
        },
    }
    assert _storage(root, "binance")["free"] == [[fixed, 110 * 10**9]]


def test_floor_state_is_written_when_it_starts_and_ends_and_carries_across_a_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FLOOR starts at a refusal (status written at once), stays through a restart (a later
    refusal keeps it, with its time), and ends at the next durable publication (written at once)."""
    free = [110 * 10**9]
    monkeypatch.setattr(os, "statvfs", lambda _root: _MovingSpace(free))
    clock = [STATUS_HOUR_MS]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    root = tmp_path / "recording"
    status = _venue_status(root, "bybit", tmp_path / "proc")
    row = [{"ts": STATUS_HOUR_MS, "data": {"from_ms": 1, "to_ms": 2}}]
    with pytest.raises(OSError, match="free-space floor"):
        recorder.Journal(root, status).publish("gaps/bybit", row)
    written = _status(root, "bybit")
    assert (written["floor"], written["floor_ms"], written["hours"]) == (True, STATUS_HOUR_MS, [])
    assert not (root / "gaps").exists()
    clock[0] += 30_000
    restarted = _venue_status(root, "bybit", tmp_path / "proc")
    assert (restarted.floor, restarted.floor_ms) == (True, STATUS_HOUR_MS)
    journal = recorder.Journal(root, restarted)
    with pytest.raises(OSError, match="free-space floor"):
        journal.publish("gaps/bybit", row)
    assert restarted.floor_ms == STATUS_HOUR_MS + 30_000
    free[0] = 800 * 10**9
    clock[0] += 30_000
    journal.publish("gaps/bybit", row)
    written = _status(root, "bybit")
    assert (written["floor"], written["floor_ms"], written["written_ms"]) == (
        False,
        STATUS_HOUR_MS + 30_000,
        STATUS_HOUR_MS + 60_000,
    )
    assert len(_rows(root / "gaps/bybit")) == 1


def test_status_closes_one_window_per_hour_of_the_monotonic_clock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With both clocks normal a window closes exactly once per STATUS_WINDOW_S of monotonic time
    and never earlier (ticks at 3,590 and 3,599 s close nothing, a second tick at 3,600 s nothing
    more); the worker's loop ticks every STATUS_TICK_S; the status keeps the newest 48 windows.
    No real sleep: the loop's sleep moves both fake clocks."""
    assert (recorder.STATUS_TICK_S, recorder.STATUS_WINDOW_S, recorder.STATUS_HOURS) == (
        10,
        3_600,
        48,
    )
    _room(monkeypatch)
    opened = STATUS_HOUR_MS + 600_000
    clock = [opened]
    elapsed = [1_000.0]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    monkeypatch.setattr(recorder, "monotonic_s", lambda: elapsed[0])
    root = tmp_path / "recording"
    status = _venue_status(root, "bybit", tmp_path / "proc")
    status.received("c00", "a")
    for seconds in (3_590, 3_599):
        clock[0], elapsed[0] = opened + seconds * 1_000, 1_000.0 + seconds
        status.tick()
    assert not (root / "progress/streams/bybit/status.json").exists()
    clock[0], elapsed[0] = opened + HOUR, 4_600.0
    status.tick()
    status.tick()
    hours = _status(root, "bybit")["hours"]
    windows = [(h["from_ms"], h["to_ms"], h["duration_s"], h["raw_bytes"]) for h in hours]
    assert windows == [(opened, opened + HOUR, 3_600.0, 1)]
    sleeps: list[float] = []
    calls = 360 * 49 + 5

    async def driven_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) == calls:
            raise _StopDriveError
        clock[0] += int(seconds * 1_000)
        elapsed[0] += seconds

    monkeypatch.setattr(asyncio, "sleep", driven_sleep)
    with pytest.raises(_StopDriveError):
        asyncio.run(status.run())
    assert sleeps == [10] * calls
    # 17,644 ticks of 10 s close 49 more windows, one per 360 ticks: 50, the newest 48 kept.
    hours = _status(root, "bybit")["hours"]
    assert [hour["duration_s"] for hour in hours] == [3_600.0] * 48
    assert [hour["to_ms"] for hour in hours] == [opened + n * HOUR for n in range(3, 51)]


def test_wall_clock_steps_neither_add_nor_miss_a_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The wall clock never decides a close: stepped 5 h ahead or behind, oscillating across an
    hour boundary every tick, then stopped, a window still closes exactly once per
    STATUS_WINDOW_S of monotonic time. from_ms and to_ms are its raw wall readings (to_ms below
    from_ms after a step back); duration_s is the monotonic time it counted."""
    _room(monkeypatch)
    start = STATUS_HOUR_MS + 600_000
    eleven = STATUS_HOUR_MS + HOUR
    # One reading per 10 s tick, cycling until tick 720; then the wall clock stops.
    walls = [start, start + 5 * HOUR, start - 5 * HOUR, eleven - 1, eleven, eleven - 1, start - 1]
    clock = [start]
    elapsed = [1_000.0]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    monkeypatch.setattr(recorder, "monotonic_s", lambda: elapsed[0])
    status = _venue_status(tmp_path / "recording", "bybit", tmp_path / "proc")
    closes: list[int] = []
    for tick in range(1, 1_260):
        clock[0] = walls[tick % len(walls)] if tick <= 720 else start - 1
        elapsed[0] = 1_000.0 + 10 * tick
        before = len(status.hours)
        status.tick()
        if len(status.hours) > before:
            closes.append(tick)
    assert closes == [360, 720, 1_080]
    # Readings at ticks 360 (360 % 7 = 3) and 720 (% 7 = 6), then the stopped clock.
    assert [(h["from_ms"], h["to_ms"], h["duration_s"]) for h in status.hours] == [
        (start, eleven - 1, 3_600.0),
        (eleven - 1, start - 1, 3_600.0),
        (start - 1, start - 1, 3_600.0),
    ]


def test_venue_worker_runs_its_hourly_status_writer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """live_worker starts the status writer beside its job: each STATUS_WINDOW_S of monotonic time
    closes a window and adds a free-bytes sample while the job still records (before its stop).
    Fake clocks and sleeps: each status tick moves both clocks one hour; the settings re-read and
    the status loop after its second tick wait for ever."""
    _room(monkeypatch)
    opened = STATUS_HOUR_MS + 600_000
    clock = [opened]
    elapsed = [1_000.0]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    monkeypatch.setattr(recorder, "monotonic_s", lambda: elapsed[0])
    root = tmp_path / "recording"
    settings = recorder.LiveSettings(_write_live(tmp_path / "settings", LIVE_DEFAULT))
    meters: list[recorder.StreamMeter | None] = []
    ticks: list[float] = []

    async def recording(
        _root: Path, _symbols: list[str], _venue: str, meter: recorder.StreamMeter | None = None
    ) -> None:
        meters.append(meter)
        await asyncio.Event().wait()

    async def run() -> tuple[list[int], list[int]]:
        written = asyncio.Event()

        async def driven_sleep(seconds: float) -> None:
            if seconds == recorder.STATUS_TICK_S and len(ticks) < 2:
                ticks.append(seconds)
                clock[0] += HOUR
                elapsed[0] += recorder.STATUS_WINDOW_S
                return
            if seconds == recorder.STATUS_TICK_S:
                written.set()
            await asyncio.Event().wait()

        monkeypatch.setattr(asyncio, "sleep", driven_sleep)
        worker = asyncio.create_task(recorder.live_worker(root, "binance", settings, ["BTCUSDT"]))
        try:
            await asyncio.wait_for(written.wait(), WAIT_S)
            assert not worker.done()
            ends = [hour["to_ms"] for hour in _status(root, "binance")["hours"]]
            samples = [sample[0] for sample in _storage(root, "binance")["free"]]
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
        return ends, samples

    monkeypatch.setattr(recorder, "stream", recording)
    ends, samples = asyncio.run(run())
    assert ends == samples == [opened + HOUR, opened + 2 * HOUR]
    assert len(meters) == 1
    assert isinstance(meters[0], recorder.VenueStatus)
    # The stop then closes the last window too.
    assert len(_status(root, "binance")["hours"]) == 3


def test_storage_file_adds_each_days_published_bytes_across_restarts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each UTC day holds exactly the bytes published under it, a restarted worker adding to the
    days already stored; each close adds one free-bytes sample; the closed windows carry over."""
    _room(monkeypatch)
    clock = [STATUS_DAY_MS - 60_000]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    root = tmp_path / "recording"
    area = "ratios/bybit/taker_observed/BTCUSDT/5min"
    first = _venue_status(root, "bybit", tmp_path / "proc")
    rows = [{"ts": STATUS_DAY_MS - 1, "data": 1}, {"ts": STATUS_DAY_MS, "data": 2}]
    recorder.Journal(root, first).publish(area, rows)
    first.stop()
    clock[0] = STATUS_DAY_MS + 60_000
    second = _venue_status(root, "bybit", tmp_path / "proc")
    recorder.Journal(root, second).publish(area, [{"ts": STATUS_DAY_MS + 5, "data": 3}])
    second.stop()
    folders = sorted((root / area).iterdir())
    on_disk = {day.name: sum(path.stat().st_size for path in day.iterdir()) for day in folders}
    assert [len(list(day.iterdir())) for day in folders] == [1, 2]
    stored = _storage(root, "bybit")
    assert sorted(on_disk) == ["2026-11-28", "2026-11-29"]
    assert stored["days"] == on_disk
    assert stored["free"] == [
        [STATUS_DAY_MS - 60_000, 800 * 10**9],
        [STATUS_DAY_MS + 60_000, 800 * 10**9],
    ]
    assert len(_status(root, "bybit")["hours"]) == 2


def test_storage_file_keeps_sixty_days_and_a_bounded_number_of_free_samples(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert (recorder.STORAGE_DAYS, recorder.STORAGE_SAMPLES) == (60, 2_880)
    _room(monkeypatch)
    newest = STATUS_HOUR_MS
    monkeypatch.setattr(recorder, "now_ms", lambda: newest)
    root = tmp_path / "recording"
    seventy = {(dt.date(2026, 9, 1) + dt.timedelta(days=n)).isoformat(): n for n in range(70)}
    sparse = [[newest - n * DAY, n] for n in range(70, 0, -1)]
    dense = [[newest - n * 1_200_000, n] for n in range(3_000, 0, -1)]
    for venue, samples in (("okx", sparse), ("binance", dense)):
        body = recorder.canonical({"schema": 1, "venue": venue, "days": seventy, "free": samples})
        recorder.publish_bytes(root / "progress/storage" / f"{venue}.json", body)
        _venue_status(root, venue, tmp_path / "proc").stop()
    sample = [newest, 800 * 10**9]
    # One sample a day: those sixty days or more before the newest are dropped.
    assert _storage(root, "okx") == {
        "schema": 1,
        "venue": "okx",
        "days": dict(sorted(seventy.items())[-60:]),
        "free": [*sparse[-59:], sample],
    }
    # One every twenty minutes, all within sixty days: the newest 2,880 are kept.
    assert _storage(root, "binance")["free"] == [*dense[-2_879:], sample]


def test_a_write_with_the_wall_clock_far_behind_deletes_no_newer_free_sample(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Free-bytes samples are trimmed by age from each write's own stamp, with no upper bound
    (QUAL-SS review rounds 3 and 4: a router booting with a stale clock before NTP must not wipe
    the history). A write stamped 30 or 400 days behind is appended and deletes none of the ten
    newer samples."""
    _room(monkeypatch)
    clock = [STATUS_HOUR_MS]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    root = tmp_path / "recording"
    history = [[STATUS_HOUR_MS - n * DAY, n] for n in range(10, 0, -1)]
    for venue, behind in (("okx", 30 * DAY), ("bybit", 400 * DAY)):
        body = recorder.canonical({"schema": 1, "venue": venue, "days": {}, "free": history})
        recorder.publish_bytes(root / "progress/storage" / f"{venue}.json", body)
        clock[0] = STATUS_HOUR_MS - behind
        _venue_status(root, venue, tmp_path / "proc").stop()
    assert _storage(root, "okx")["free"] == [*history, [STATUS_HOUR_MS - 30 * DAY, 800 * 10**9]]
    assert _storage(root, "bybit")["free"] == [*history, [STATUS_HOUR_MS - 400 * DAY, 800 * 10**9]]


def test_one_close_a_year_ahead_then_corrected_keeps_samples_and_the_forecast_working(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """QUAL-SS review round 4: one close with the wall clock 365 days ahead (a mistyped year),
    then the clock is corrected. Every later real sample is kept (each write trims by age from
    its own stamp), so storage-report has a trend again after a day of hourly closes; the
    forecast ignores the future sample, which stays until the count bound pushes it out."""
    assert recorder.STORAGE_SAMPLES == 2_880
    free = [501 * 10**9]
    monkeypatch.setattr(os, "statvfs", lambda _root: _MovingSpace(free))
    clock = [STATUS_HOUR_MS]
    elapsed = [1_000.0]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    monkeypatch.setattr(recorder, "monotonic_s", lambda: elapsed[0])
    root = tmp_path / "recording"
    status = _venue_status(root, "bybit", tmp_path / "proc")
    ahead = STATUS_HOUR_MS + 365 * DAY
    for hour in range(1, 27):
        # The disk loses 1 GB an hour (24 GB a day); hour 1's close reads the year-ahead clock.
        clock[0] = ahead if hour == 1 else STATUS_HOUR_MS + hour * HOUR
        elapsed[0] += 3_600
        free[0] -= 10**9
        status.tick()
    stamps = [sample[0] for sample in _storage(root, "bybit")["free"]]
    assert stamps == [ahead, *(STATUS_HOUR_MS + hour * HOUR for hour in range(2, 27))]
    report = recorder.storage_report(root)
    # 25 real samples spanning a day; 475 GB free now, 355 GB above the 120 GB floor.
    assert {key: report[key] for key in ("samples", "span_days", "trend")} == {
        "samples": 25,
        "span_days": 1.0,
        "trend": "decreasing",
    }
    assert (report["decrease_bytes_per_day"], report["days_to_floor"]) == (24 * 10**9, 14.8)
    # Each write appends after the future sample: 2,880 later ones push it out.
    later = [[STATUS_HOUR_MS + n * HOUR, n] for n in range(2_880)]
    kept = recorder.trimmed_samples([[ahead, 1], *later], STATUS_HOUR_MS + 2_879 * HOUR)
    assert kept == later


def test_pool_session_counts_frames_raw_bytes_lag_and_reconnects_into_its_meter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each frame a Bybit session receives counts with its bytes; a recorded trade frame adds its
    receive lag against the push's ts (not its fills' T); the drop is one reconnect."""
    _room(monkeypatch)
    clock = [1_000.0]
    backoffs = _driven_backoffs(monkeypatch, clock, 1)
    monkeypatch.setattr(recorder, "now_ms", lambda: TRADE_MS + 2_000)
    ack = {**BYBIT_ACK, "req_id": "c00-1"}
    trade = {**_trade_frame("BTCUSDT", "x-"), "ts": TRADE_MS + 500}
    script: list[tuple[float, object]] = [
        (0.0, ack),
        (0.0, trade),
        (0.0, BYBIT_PONG),
        (0.0, OSError("connection reset")),
    ]
    socket = _ScriptedSocket(clock, script)
    monkeypatch.setattr(websockets, "connect", lambda _url, **_kwargs: socket)
    meter = recorder.StreamMeter()
    pool = recorder.BybitPool(tmp_path, ["BTCUSDT"], lambda: 15_000, meter=meter)
    connection = recorder.BybitConnection("c00", ["BTCUSDT"], None, None)
    with pytest.raises(_StopDriveError):
        asyncio.run(pool._connection(connection))
    assert backoffs == [1.0]
    assert meter.window.connections["c00"].summary() == {
        "messages": 3,
        "raw_bytes": sum(len(json.dumps(item)) for item in (ack, trade, BYBIT_PONG)),
        "reconnects": 1,
        # Received at TRADE_MS + 2,000, pushed at TRADE_MS + 500 (its fills' T from TRADE_MS).
        "lag_samples": 1,
        "lag_p50_ms": 1_500,
        "lag_p99_ms": 1_500,
        "lag_max_ms": 1_500,
    }


def test_a_status_or_storage_write_that_fails_is_logged_and_written_at_the_next_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A report never stops the recording: a failed write is logged, and the closed window and
    the free-bytes sample are written with the next close."""
    _room(monkeypatch)
    clock = [STATUS_HOUR_MS]
    elapsed = [1_000.0]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    monkeypatch.setattr(recorder, "monotonic_s", lambda: elapsed[0])
    root = tmp_path / "recording"
    status = _venue_status(root, "okx", tmp_path / "proc")
    real = recorder.publish_bytes

    def refused(path: Path, body: bytes, *, replace: bool = False) -> None:
        if path.parent.name in ("okx", "storage"):
            raise OSError("controlled write failure")
        real(path, body, replace=replace)

    clock[0], elapsed[0] = STATUS_HOUR_MS + HOUR, elapsed[0] + 3_600
    with (
        pytest.MonkeyPatch.context() as patch,
        caplog.at_level(logging.WARNING, logger="public-market"),
    ):
        patch.setattr(recorder, "publish_bytes", refused)
        status.tick()
    assert not (root / "progress/streams/okx/status.json").exists()
    assert not (root / "progress/storage/okx.json").exists()
    assert "okx status not written, kept for the next write: controlled write" in caplog.text
    assert "okx storage not written, kept for the next write: controlled write" in caplog.text
    clock[0], elapsed[0] = STATUS_HOUR_MS + 2 * HOUR, elapsed[0] + 3_600
    status.tick()
    closes = [STATUS_HOUR_MS + HOUR, STATUS_HOUR_MS + 2 * HOUR]
    assert [hour["to_ms"] for hour in _status(root, "okx")["hours"]] == closes
    assert [sample[0] for sample in _storage(root, "okx")["free"]] == closes


def test_a_first_close_on_a_root_nothing_has_made_yet_writes_both_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """QUAL-SS-07f5a0: the storage write took statvfs of a root no file had made yet ([Errno 2])
    and was only logged. It makes its own folder first, whichever file is written first."""
    clock = [STATUS_HOUR_MS]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    root = tmp_path / "recording"
    status = _venue_status(root, "bybit", tmp_path / "proc")
    with caplog.at_level(logging.WARNING, logger="public-market"):
        status.stop()
    assert "not written" not in caplog.text
    assert _storage(root, "bybit")["free"][0][0] == STATUS_HOUR_MS
    assert len(_status(root, "bybit")["hours"]) == 1


def test_unreadable_previous_files_or_proc_start_afresh_and_never_stop_the_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _room(monkeypatch)
    clock = [STATUS_HOUR_MS]
    elapsed = [1_000.0]
    monkeypatch.setattr(recorder, "now_ms", lambda: clock[0])
    monkeypatch.setattr(recorder, "monotonic_s", lambda: elapsed[0])
    root = tmp_path / "recording"
    recorder.publish_bytes(root / "progress/streams/okx/status.json", b"{")
    invalid = {"schema": 1, "venue": "okx", "days": {"2026-13-01": 1}, "free": []}
    recorder.publish_bytes(root / "progress/storage/okx.json", recorder.canonical(invalid))
    with caplog.at_level(logging.WARNING, logger="public-market"):
        status = recorder.VenueStatus(
            root, "okx", proc_stat=tmp_path / "no-stat", proc_status=tmp_path / "no-status"
        )
        assert (status.hours, status.floor, status.days, status.free) == ([], False, {}, [])
        clock[0], elapsed[0] = STATUS_HOUR_MS + HOUR, elapsed[0] + 3_600
        status.tick()
    assert caplog.text.count("unreadable, started afresh") == 2
    assert caplog.text.count("okx status: process usage unreadable") == 2
    [hour] = _status(root, "okx")["hours"]
    assert (hour["cpu_s"], hour["max_rss_bytes"], hour["rss_bytes"]) == (None, None, None)
    assert _storage(root, "okx")["days"] == {}


def test_storage_report_forecasts_from_every_venues_free_bytes_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """storage-report reads the storage files of every venue: Binance's samples span 12 hours and
    Bybit's the next 12, so only together do they reach a day. The floor is Journal.publish's
    (1,000 GB / 10 + 20 GB); bytes per closed day of the last week are information; an unreadable
    file is named; nothing is written, no lock is taken, and the exit is 0."""
    _refuse_lock(monkeypatch)
    at = STATUS_DAY_MS + 12 * HOUR
    monkeypatch.setattr(recorder, "now_ms", lambda: at)
    monkeypatch.setattr(os, "statvfs", lambda _root: _MovingSpace([400 * 10**9]))
    root = tmp_path / "recording"
    line = [list(sample) for sample in _line(at - 30 * HOUR, 6, 500 * 10**9, -10 * 10**9)]
    binance = {"2026-11-26": 3, "2026-11-27": 5, "2026-11-28": 4, "2026-11-29": 1}
    bybit = {"2026-11-20": 9, "2026-11-27": 2}
    for venue, days, samples in (("binance", binance, line[:3]), ("bybit", bybit, line[3:])):
        gigabytes = {day: size * 10**9 for day, size in days.items()}
        body = {"schema": 1, "venue": venue, "days": gigabytes, "free": samples}
        recorder.publish_bytes(
            root / "progress/storage" / f"{venue}.json", recorder.canonical(body)
        )
    recorder.publish_bytes(root / "progress/storage/okx.json", b"{")
    before = sorted(root.rglob("*"))
    assert _main(monkeypatch, ["storage-report", "--root", str(root)]) == 0
    report = json.loads(capsys.readouterr().out)
    [unreadable] = report.pop("unreadable")
    assert unreadable.startswith("okx.json: ")
    assert report == {
        "free_bytes": 400 * 10**9,
        "floor_bytes": 120 * 10**9,
        "above_floor_bytes": 280 * 10**9,
        "samples": 6,
        "span_days": 1.25,
        "trend": "decreasing",
        "decrease_bytes_per_day": 10 * 10**9,
        "days_to_floor": 28.0,
        "at_ms": at,
        "total_bytes": 1000 * 10**9,
        "venues": {
            "binance": {
                "closed_days": {
                    "2026-11-26": 3 * 10**9,
                    "2026-11-27": 5 * 10**9,
                    "2026-11-28": 4 * 10**9,
                },
                "bytes_per_day": 4 * 10**9,
            },
            "bybit": {"closed_days": {"2026-11-27": 2 * 10**9}, "bytes_per_day": 2 * 10**9},
        },
    }
    assert sorted(root.rglob("*")) == before


@pytest.mark.parametrize(
    "tail",
    [
        ["live.json"],
        ["--venue", "okx", "--config", "live.json"],
        ["--config", "live.json"],
        ["--root", "{root}/absent"],
    ],
    ids=["path", "venue", "config", "absent-root"],
)
def test_storage_report_refuses_bad_arguments_with_exit_2(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tail: list[str],
) -> None:
    _refuse_lock(monkeypatch)
    argv = [part.format(root=tmp_path) for part in ["storage-report", "--root", "{root}", *tail]]
    monkeypatch.setattr("sys.argv", ["public-market", *argv])
    with pytest.raises(SystemExit) as exited:
        recorder.main()
    assert exited.value.code == 2
    assert "error:" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
