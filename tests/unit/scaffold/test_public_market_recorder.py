"""Actual compressed publication, source schemas and capture/recovery boundaries."""

from __future__ import annotations

import asyncio
import gzip
import json
import os
import urllib.request
from typing import TYPE_CHECKING, Any, Self

import pytest
import websockets
from scripts import public_market_recorder as recorder

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from pathlib import Path

    from websockets.asyncio.server import ServerConnection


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


def test_real_websocket_reconnects_malformed_frame_and_recovers_durable_gap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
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
            stream = asyncio.create_task(recorder.stream(tmp_path, ["BTCUSDT"], "binance"))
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
