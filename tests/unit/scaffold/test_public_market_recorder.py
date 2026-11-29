"""Actual compressed publication, source schemas and capture/recovery boundaries."""

from __future__ import annotations

import asyncio
import contextlib
import copy
import gzip
import hashlib
import heapq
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
# Response-shaped Bybit linear catalogue: today's taker scope is USDT LinearPerpetual Trading of
# every symbolType (the stock row stays in); PreLaunch, USDC and dated contracts stay out.
BYBIT_INSTRUMENTS = {
    "result": {
        "list": [
            {
                "symbol": "BTCUSDT",
                "status": "Trading",
                "contractType": "LinearPerpetual",
                "quoteCoin": "USDT",
                "symbolType": "",
            },
            {
                "symbol": "AAPLUSDT",
                "status": "Trading",
                "contractType": "LinearPerpetual",
                "quoteCoin": "USDT",
                "symbolType": "stock",
            },
            {
                "symbol": "NEWUSDT",
                "status": "PreLaunch",
                "contractType": "LinearPerpetual",
                "quoteCoin": "USDT",
                "symbolType": "",
            },
            {
                "symbol": "BTCPERP",
                "status": "Trading",
                "contractType": "LinearPerpetual",
                "quoteCoin": "USDC",
                "symbolType": "",
            },
            {
                "symbol": "BTCUSDT-26DEC26",
                "status": "Trading",
                "contractType": "LinearFutures",
                "quoteCoin": "USDT",
                "symbolType": "",
            },
        ],
        "nextPageCursor": "",
    }
}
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


def _assert_taker_buckets_only(root: Path) -> None:
    """Today's Bybit output: one observed taker bucket, its connection's progress, a first-start
    gap and no trades/bybit rows (raw 'off'); two symbols fit one connection (c00)."""
    symbols = ["AAPLUSDT", "BTCUSDT"]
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
    assert sorted(path.name for path in root.iterdir()) == ["gaps", "progress", "ratios"]
    # The first layout is generation 1: progress/streams/bybit/c00-1.json.
    assert sorted(path.name for path in (root / "progress/streams/bybit").iterdir()) == [
        "c00-1.json"
    ]
    progress = json.loads((root / "progress/streams/bybit/c00-1.json").read_bytes())
    assert type(progress["opened_ms"]) is int
    assert progress == {
        "latest_ms": 1_700_000_100_001,
        "symbols": symbols,
        "symbols_sha256": _digest(symbols),
        "opened_ms": progress["opened_ms"],
    }
    assert not (root / "progress/streams/bybit.json").exists()
    assert json.loads((root / "progress/catalogue/bybit.json").read_bytes()) == {
        "schema": 1,
        "args_chars_per_connection": 15_000,
        "generation": 1,
        "connections": {"c00": symbols},
    }
    [gap] = _rows(root / "gaps/bybit")
    assert gap["data"]["to_ms"] >= gap["data"]["from_ms"]
    assert gap["data"]["conn"] == "c00"
    assert gap["data"]["symbols"] == symbols
    assert gap["data"]["symbols_sha256"] == _digest(symbols)


# Today's Bybit recording under the combined live's bybit_stream and under the venue worker:
# one publicTrade subscription of today's scope feeding the taker buckets.
@pytest.mark.parametrize("worker", [False, True], ids=["bybit_stream", "live-venue-bybit"])
def test_bybit_taker_buckets_from_one_subscription_without_raw_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, worker: bool
) -> None:
    _room(monkeypatch)
    root = tmp_path / "recording"
    catalogue = PublicPeer([BYBIT_INSTRUMENTS])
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
        {"op": "subscribe", "args": ["publicTrade.AAPLUSDT", "publicTrade.BTCUSDT"]}
    ]
    assert catalogue.calls == [
        (
            "bybit",
            "/v5/market/instruments-info",
            {"category": "linear", "limit": "1000", "cursor": ""},
        )
    ]
    _assert_taker_buckets_only(root)


def _catalogue_rows(names: list[str]) -> list[dict[str, str]]:
    return [
        {
            "symbol": name,
            "status": "Trading",
            "contractType": "LinearPerpetual",
            "quoteCoin": "USDT",
        }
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
                if requests == 2:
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
    assert requests >= 2
    assert "Bybit subscription requires a nonempty instrument catalogue" in caplog.text
    assert not root.exists()


def test_combined_live_still_runs_pinned_binance_and_bybit_takers_in_one_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pinned = [f"C{i}USDT" for i in range(59, 9, -1)]
    started: dict[str, tuple[Path, list[str]]] = {}
    caps: list[int] = []
    catalogue = PublicPeer([BYBIT_INSTRUMENTS])

    async def run() -> None:
        both = asyncio.Event()

        async def fake_stream(root: Path, symbols: list[str], venue: str) -> None:
            started[venue] = (root, list(symbols))
            if len(started) == 2:
                both.set()
            await asyncio.Event().wait()

        async def fake_pool(pool: recorder.BybitPool) -> None:
            caps.append(pool.cap)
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
        "bybit": (tmp_path, ["AAPLUSDT", "BTCUSDT"]),
    }
    # The combined live reads no settings file: its Bybit pool keeps the shipped default cap.
    assert caps == [15_000]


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
async def _bybit_endpoint(monkeypatch: pytest.MonkeyPatch, peer: BybitPeer) -> AsyncIterator[None]:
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
    page = {"result": {"list": _catalogue_rows(SYNTHETIC), "nextPageCursor": ""}}
    catalogue = PublicPeer([page])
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
    assert _assignment(root) == {
        "schema": 1,
        "args_chars_per_connection": 15_000,
        "generation": 1,
        "connections": {"c00": SYNTHETIC[:599], "c01": SYNTHETIC[599:]},
    }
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


def test_assignment_survives_a_restart_and_a_symbol_add_or_remove(tmp_path: Path) -> None:
    first = recorder.BybitPool(tmp_path, FIVE, lambda: 100)
    first.plan()
    layout = {"c00": FIVE[:4], "c01": FIVE[4:]}
    assert _layout(first) == layout
    assert _assignment(tmp_path) == {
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
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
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
    assert _assignment(root) == {
        "schema": 1,
        "args_chars_per_connection": 50,
        "generation": 2,
        "connections": new_layout,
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
    peer = BybitPeer()

    def recorded() -> bool:
        latest = [_progress(root, key).get("latest_ms") for key in layout]
        return latest == [TRADE_MS + 1] * 2 and len(_gap_rows(root)) == 2

    async def run() -> None:
        async with _bybit_endpoint(monkeypatch, peer):
            task = asyncio.create_task(recorder.BybitPool(root, FIVE[:4], lambda: 50).run())
            try:
                await _until(recorded, task)
            finally:
                await _stop(task)

    asyncio.run(run())
    for key, members in layout.items():
        progress = _progress(root, key)
        assert type(progress["opened_ms"]) is int
        assert progress == {
            "latest_ms": TRADE_MS + 1,
            "symbols": members,
            "symbols_sha256": _digest(members),
            "opened_ms": progress["opened_ms"],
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
    assert requests == ["bybit /v5/market/instruments-info"]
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
    assert requests == ["bybit /v5/market/instruments-info"]
    assert "Bybit catalogue unavailable" not in caplog.text


def test_bybit_refusal_answer_reconnects_with_backoff_and_logs_its_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _room(monkeypatch)
    _functional_pacing(monkeypatch)
    monkeypatch.setattr(recorder, "reconnect_jitter", lambda: 0.0)
    root = tmp_path / "recording"
    # The documented answer shape (docs/v5/ws/connect) with success false; the page shows no
    # failure text, so this ret_msg is a sample of Bybit's refusal message.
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
    tmp_path: Path, direction: str, kill_at: int
) -> None:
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
    tmp_path: Path, damage: str, legacy: int | None
) -> None:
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
