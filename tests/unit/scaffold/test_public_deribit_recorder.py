# ruff: noqa: ASYNC240 -- Small synchronous file assertions deliberately inspect the real completed writer output.
"""Real public-response shapes, loopback transports, durable I/O and cancellation."""

from __future__ import annotations

import asyncio
import contextlib
import gzip
import json
import os
import threading
import urllib.error
import urllib.parse
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest
import websockets
from scripts import public_deribit_recorder as deribit
from scripts import public_market_recorder as shared

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from pathlib import Path

    from websockets.asyncio.server import ServerConnection

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
STAMP = 1795493485710
NAME = "BTC-24NOV26-60000-P"
# Exact observed public trade fields, including nanosecond causal timestamps.
TRADE: dict[str, Any] = {
    "timestamp": STAMP,
    "iv": 62.95,
    "price": 0.0022,
    "direction": "sell",
    "index_price": 60482.74,
    "instrument_name": NAME,
    "trade_seq": 192,
    "amount": 0.1,
    "mark_price": 0.00203788,
    "tick_direction": 2,
    "starbase_match_id": 250835677049008128,
    "trade_id": "474342714",
    "contracts": 0.1,
    "starbase_timestamp": 1795493485710434923,
}
SUMMARY: dict[str, Any] = {
    "high": None,
    "low": None,
    "last": 0.3765,
    "instrument_name": "BTC-26MAR27-40000-C",
    "bid_price": None,
    "ask_price": 0.368,
    "open_interest": 104.1,
    "mark_price": 0.36566542,
    "interest_rate": 0.0,
    "creation_timestamp": 1795493477815,
    "mark_iv": 62.47,
    "underlying_price": 61469.45,
    "underlying_index": "BTC-26MAR27",
    "base_currency": "BTC",
    "quote_currency": "BTC",
}


def clock() -> deribit.Clock:
    return deribit.Clock(lambda: STAMP + 999, lambda: 0.0)


def room(monkeypatch: pytest.MonkeyPatch, *, enough: bool = True) -> None:
    monkeypatch.setattr(
        os,
        "statvfs",
        lambda _path: SimpleNamespace(
            f_bavail=800 * 10**9 if enough else 1,
            f_blocks=1000 * 10**9,
            f_frsize=1,
        ),
    )


def rows(root: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for path in sorted(root.rglob("*.jsonl.gz"))
        for line in gzip.decompress(path.read_bytes()).splitlines()
    ]


def notification(trades: list[dict[str, Any]], currency: str = "BTC") -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "method": "subscription",
        "params": {
            "channel": f"trades.option.{currency}.100ms",
            "data": trades,
        },
    }


async def acknowledge(ws: ServerConnection) -> str:
    subscribe = json.loads(await ws.recv())
    heartbeat = json.loads(await ws.recv())
    assert subscribe["method"] == "public/subscribe"
    assert heartbeat == {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "public/set_heartbeat",
        "params": {"interval": 10},
    }
    channels = subscribe["params"]["channels"]
    await ws.send(json.dumps({"jsonrpc": "2.0", "id": 1, "result": channels}))
    await ws.send(json.dumps({"jsonrpc": "2.0", "id": 2, "result": "ok"}))
    return cast("str", channels[0])


def connection(server: Any) -> deribit.Connect:
    port = server.sockets[0].getsockname()[1]

    def connect() -> contextlib.AbstractAsyncContextManager[deribit.Socket]:
        return cast(
            "contextlib.AbstractAsyncContextManager[deribit.Socket]",
            websockets.connect(f"ws://127.0.0.1:{port}"),
        )

    return connect


async def cancel(task: asyncio.Task[None]) -> None:
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await asyncio.wait_for(task, WAIT_S)


HTTPReply = Callable[[str], tuple[int, dict[str, str], bytes]]


@contextlib.contextmanager
def http_server(reply: HTTPReply) -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            code, headers, body = reply(self.path)
            self.send_response(code)
            for key, value in headers.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(WAIT_S)
        assert not thread.is_alive()


def test_actual_trade_frames_heartbeat_late_publication_and_raw_gzip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    room(monkeypatch)

    async def exercise() -> None:
        received: list[dict[str, Any]] = []
        done = asyncio.Event()
        old = {
            **TRADE,
            "timestamp": STAMP - 28_800_000,
            "trade_seq": 5,
            "trade_id": "old-block",
            "block_delayed": STAMP + 500,
        }

        async def peer(ws: ServerConnection) -> None:
            await acknowledge(ws)
            await ws.send(
                json.dumps(
                    {"jsonrpc": "2.0", "method": "heartbeat", "params": {"type": "test_request"}}
                )
            )
            test = json.loads(await ws.recv())
            assert test == {"jsonrpc": "2.0", "id": 3, "method": "public/test", "params": {}}
            await ws.send(json.dumps({"jsonrpc": "2.0", "id": 3, "result": {"version": "1.2.26"}}))
            await ws.send(json.dumps(notification([TRADE, old])))
            await ws.wait_closed()

        async def emit(row: dict[str, Any]) -> None:
            received.append(row)
            if row["kind"] == "trades":
                done.set()

        async with websockets.serve(peer, "127.0.0.1", 0) as server:
            async with connection(server)() as ws:
                task = asyncio.create_task(
                    deribit.session("BTC", ws, emit, clock(), deribit.Catalogue())
                )
                try:
                    await asyncio.wait_for(done.wait(), WAIT_S)
                finally:
                    await cancel(task)
        trade = next(row for row in received if row["kind"] == "trades")
        assert trade["data"] == notification([TRADE, old])
        assert trade["ts"] == STAMP + 999
        assert trade["catalogue_received_ms"] is None
        assert trade["unknown_instruments"] == [NAME]
        assert trade["heartbeat_acknowledged"] is True
        assert trade["continuous_coverage"] is False
        journal = shared.Journal(tmp_path)
        buffer = deribit.Buffer(journal)
        for row in received:
            await buffer.emit(row)
        await buffer.flush()
        assert rows(tmp_path) == received

    asyncio.run(exercise())


def test_malformed_and_wrong_channel_frames_do_not_kill_following_valid_trade() -> None:
    async def exercise() -> None:
        captured: list[dict[str, Any]] = []
        done = asyncio.Event()

        async def peer(ws: ServerConnection) -> None:
            await acknowledge(ws)
            for raw in (
                "{broken",
                json.dumps(notification([TRADE], "ETH")),
                json.dumps(notification([{**TRADE, "price": float("nan")}])),
            ):
                await ws.send(raw)
            await ws.send(json.dumps(notification([TRADE])))
            await ws.wait_closed()

        async def emit(row: dict[str, Any]) -> None:
            captured.append(row)
            if row["kind"] == "trades":
                done.set()

        async with websockets.serve(peer, "127.0.0.1", 0) as server:
            async with connection(server)() as ws:
                task = asyncio.create_task(
                    deribit.session("BTC", ws, emit, clock(), deribit.Catalogue())
                )
                try:
                    await asyncio.wait_for(done.wait(), WAIT_S)
                finally:
                    await cancel(task)
        invalid = [r for r in captured if r["kind"] == "invalid_frame"]
        assert len(invalid) == 3
        assert invalid[0]["data"] == "{broken"
        assert all(row["observed_gap"] for row in invalid)
        assert [r["data"] for r in captured if r["kind"] == "trades"] == [notification([TRADE])]

    asyncio.run(exercise())


def test_real_disconnect_resubscribes_with_gap_and_catalogue_failure_is_independent() -> None:
    async def exercise() -> None:
        connects = 0
        captured: list[dict[str, Any]] = []
        done = asyncio.Event()

        async def peer(ws: ServerConnection) -> None:
            nonlocal connects
            connects += 1
            await acknowledge(ws)
            if connects == 1:
                await ws.close(code=1012, reason="fixture restart")
            else:
                await ws.send(json.dumps(notification([TRADE])))
                await ws.wait_closed()

        async def emit(row: dict[str, Any]) -> None:
            captured.append(row)
            if row["kind"] == "trades":
                done.set()

        async with websockets.serve(peer, "127.0.0.1", 0) as server:
            task = asyncio.create_task(
                deribit.stream("BTC", connection(server), emit, clock(), deribit.Catalogue())
            )
            try:
                await asyncio.wait_for(done.wait(), WAIT_S)
            finally:
                await cancel(task)
        assert connects == 2
        assert len([r for r in captured if r["kind"] == "connection_attempt"]) == 2
        assert any(r["kind"] == "disconnected" and r["observed_gap"] for r in captured)

    asyncio.run(exercise())


def test_real_ws_refusal_preserves_provider_error_and_never_claims_subscription() -> None:
    async def exercise() -> None:
        captured: list[dict[str, Any]] = []

        async def peer(ws: ServerConnection) -> None:
            await ws.recv()
            await ws.recv()
            await ws.send(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "error": {"code": 10028, "message": "too_many_requests"},
                    }
                )
            )
            await ws.wait_closed()

        async def emit(row: dict[str, Any]) -> None:
            captured.append(row)

        async with websockets.serve(peer, "127.0.0.1", 0) as server:
            async with connection(server)() as ws:
                with pytest.raises(deribit.PublicRefusalError):
                    await asyncio.wait_for(
                        deribit.session("BTC", ws, emit, clock(), deribit.Catalogue()), WAIT_S
                    )
        assert [r["kind"] for r in captured] == ["refusal"]
        assert captured[0]["data"]["error"]["code"] == 10028
        assert captured[0]["observed_gap"] is True

    asyncio.run(exercise())


def test_actual_http_summary_preserves_null_quotes_iv_and_delayed_open_interest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = {"jsonrpc": "2.0", "result": [SUMMARY], "usIn": 1795493477000000}

    async def exercise() -> None:
        captured: list[dict[str, Any]] = []
        ready = asyncio.Event()

        async def emit(row: dict[str, Any]) -> None:
            captured.append(row)
            ready.set()

        with http_server(lambda _path: (200, {}, json.dumps(body).encode())) as url:
            monkeypatch.setattr(deribit, "HTTP_URL", url)
            task = asyncio.create_task(
                deribit.snapshots(
                    "BTC",
                    "get_book_summary_by_currency",
                    deribit.PublicHTTP(clock()),
                    emit,
                    clock(),
                    deribit.Catalogue(),
                )
            )
            try:
                await asyncio.wait_for(ready.wait(), WAIT_S)
            finally:
                await cancel(task)
        assert captured[0]["kind"] == "get_book_summary_by_currency"
        assert captured[0]["data"] == body
        assert captured[0]["open_interest_delay_ms"] == 28_800_000
        assert captured[0]["row_count"] == 1
        assert captured[0]["continuous_coverage"] is False

    asyncio.run(exercise())


def test_real_http_bad_catalogue_then_late_instrument_refresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        calls = 0
        captured: list[dict[str, Any]] = []
        ready = asyncio.Event()
        catalogue = deribit.Catalogue()
        mono = [0.0]
        injected = deribit.Clock(lambda: STAMP, lambda: mono[0])

        def response(_path: str) -> tuple[int, dict[str, str], bytes]:
            nonlocal calls
            calls += 1
            mono[0] += 100
            instrument = {
                "instrument_name": NAME,
                "kind": "future" if calls == 1 else "option",
                "settlement_currency": "BTC",
                "is_active": False,
                "contract_size": 1.0,
                "min_trade_amount": 0.1,
            }
            return 200, {}, json.dumps({"jsonrpc": "2.0", "result": [instrument]}).encode()

        async def emit(row: dict[str, Any]) -> None:
            captured.append(row)
            if row["kind"] == "get_instruments":
                ready.set()

        with http_server(response) as url:
            monkeypatch.setattr(deribit, "HTTP_URL", url)
            task = asyncio.create_task(
                deribit.snapshots(
                    "BTC",
                    "get_instruments",
                    deribit.PublicHTTP(injected),
                    emit,
                    injected,
                    catalogue,
                )
            )
            try:
                await asyncio.wait_for(ready.wait(), WAIT_S)
            finally:
                await cancel(task)
        assert calls == 2
        assert [r["kind"] for r in captured] == ["snapshot_failure", "get_instruments"]
        assert captured[0]["data"]["result"][0]["kind"] == "future"
        assert captured[0]["observed_gap"] is True
        assert catalogue.names == {NAME}
        assert catalogue.received_ms == STAMP
        assert captured[1]["data"]["result"][0]["is_active"] is False

    asyncio.run(exercise())


@pytest.mark.parametrize("code", [403, 429])
def test_real_http_refusal_respects_retry_after_and_closed_methods(
    monkeypatch: pytest.MonkeyPatch,
    code: int,
) -> None:
    async def exercise() -> None:
        with http_server(lambda _path: (code, {"Retry-After": "1200"}, b"rate limited")) as url:
            monkeypatch.setattr(deribit, "HTTP_URL", url)
            client = deribit.PublicHTTP(clock())
            with pytest.raises(urllib.error.HTTPError) as error:
                await client.get("BTC", "get_instruments")
            assert error.value.code == code
            assert client.next_at == 1200
            with pytest.raises(ValueError, match="closed public"):
                await client.get("BTC", "private/get_positions")
            with pytest.raises(ValueError, match="closed public"):
                deribit.PublicHTTP.read("USDC", "get_instruments")

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, 600),
        ("nonsense", 600),
        ("30", 600),
        ("NaN", 600),
        ("Thu, 01 Jan 1970 00:20:00 GMT", 1200),
    ],
)
def test_retry_after_date_and_malformed_values(header: str | None, expected: float) -> None:
    assert deribit.retry_after(header, 0) == expected


def test_real_http_redirect_is_refused_without_contacting_other_destination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contacts: list[str] = []

    def destination(path: str) -> tuple[int, dict[str, str], bytes]:
        contacts.append(path)
        return 200, {}, b"{}"

    with (
        http_server(destination) as other,
        http_server(lambda _path: (302, {"Location": other}, b"")) as origin,
    ):
        monkeypatch.setattr(deribit, "HTTP_URL", origin)
        with pytest.raises(urllib.error.HTTPError) as error:
            deribit.PublicHTTP.read("BTC", "get_instruments")
    assert error.value.code == 302
    assert contacts == []


@pytest.mark.parametrize("body", [b"{broken", b'{"jsonrpc":"2.0","result":[NaN]}'])
def test_bad_http_raw_response_is_preserved_not_silently_counted(
    monkeypatch: pytest.MonkeyPatch, body: bytes
) -> None:
    async def exercise() -> None:
        captured: list[dict[str, Any]] = []
        done = asyncio.Event()

        async def emit(row: dict[str, Any]) -> None:
            captured.append(row)
            done.set()

        with http_server(lambda _path: (200, {}, body)) as url:
            monkeypatch.setattr(deribit, "HTTP_URL", url)
            task = asyncio.create_task(
                deribit.snapshots(
                    "BTC",
                    "get_instruments",
                    deribit.PublicHTTP(clock()),
                    emit,
                    clock(),
                    deribit.Catalogue(),
                )
            )
            try:
                await asyncio.wait_for(done.wait(), WAIT_S)
            finally:
                await cancel(task)
        assert captured[0]["kind"] == "snapshot_failure"
        assert captured[0]["data"] == body.decode()
        assert captured[0]["observed_gap"] is True

    asyncio.run(exercise())


def test_durable_retry_reuses_identical_batch_after_lost_ack_and_new_arrival(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    room(monkeypatch)
    journal = shared.Journal(tmp_path)

    class LostAck:
        def __init__(self) -> None:
            self.first = True

        def publish(self, area: str, batch: list[dict[str, Any]]) -> int:
            count = journal.publish(area, batch)
            if self.first:
                self.first = False
                raise OSError("ack lost after durable publication")
            return count

    async def exercise() -> None:
        buffer = deribit.Buffer(LostAck())
        first = {"ts": STAMP, "data": TRADE}
        second = {"ts": STAMP + 1, "data": SUMMARY}
        await buffer.emit(first)
        with pytest.raises(OSError, match="ack lost"):
            await buffer.flush()
        await buffer.emit(second)
        await buffer.flush()
        assert len(buffer.pending) == 1
        assert buffer.pending[0][0] == second
        await buffer.flush()
        assert buffer.pending_bytes == 0
        assert len(list(tmp_path.rglob("*.jsonl.gz"))) == 2
        assert sorted(rows(tmp_path), key=lambda row: row["ts"]) == [first, second]
        assert not list(tmp_path.rglob(".publish-*"))

    asyncio.run(exercise())


def test_reserve_failure_retains_backlog_without_deleting_prior_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    room(monkeypatch)
    journal = shared.Journal(tmp_path)
    sentinel = tmp_path / "user-history.zip"
    sentinel.write_bytes(b"keep actual user history")

    async def exercise() -> None:
        buffer = deribit.Buffer(journal)
        row = {"ts": STAMP, "data": TRADE}
        await buffer.emit(row)
        room(monkeypatch, enough=False)
        with pytest.raises(OSError, match="floor"):
            await buffer.flush()
        assert buffer.pending[0][0] == row
        assert buffer.pending_bytes > 0
        assert sentinel.read_bytes() == b"keep actual user history"
        assert not list(tmp_path.rglob("*.jsonl.gz"))
        room(monkeypatch)
        await buffer.flush()
        assert rows(tmp_path) == [row]

    asyncio.run(exercise())


def test_bounded_backlog_backpressures_then_releases_after_actual_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    room(monkeypatch)

    async def exercise() -> None:
        row = {"ts": STAMP, "data": "bounded"}
        size = len(json.dumps(row, separators=(",", ":")).encode())
        buffer = deribit.Buffer(shared.Journal(tmp_path), limit=size)
        await buffer.emit(row)
        entered = asyncio.Event()

        async def add() -> None:
            entered.set()
            await buffer.emit({**row, "ts": STAMP + 1})

        task = asyncio.create_task(add())
        await asyncio.wait_for(entered.wait(), WAIT_S)
        assert not task.done()
        await buffer.flush()
        await asyncio.wait_for(task, WAIT_S)
        await buffer.flush()
        assert len(rows(tmp_path)) == 2
        assert buffer.pending_bytes == 0

    asyncio.run(exercise())


def test_cancellation_joins_real_writer_before_retry_and_never_loses_pending_bytes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    room(monkeypatch)
    entered = threading.Event()
    release = threading.Event()
    journal = shared.Journal(tmp_path)

    class BlockedWriter:
        def publish(self, area: str, batch: list[dict[str, Any]]) -> int:
            entered.set()
            assert release.wait(WAIT_S)
            return journal.publish(area, batch)

    async def exercise() -> None:
        buffer = deribit.Buffer(BlockedWriter())
        await buffer.emit({"ts": STAMP, "data": TRADE})
        task = asyncio.create_task(buffer.flush())
        assert await asyncio.to_thread(entered.wait, WAIT_S)
        task.cancel()
        # A separate ready callback proves cancellation has reached the shielded await.
        ready = asyncio.Event()
        asyncio.get_running_loop().call_soon(ready.set)
        await asyncio.wait_for(ready.wait(), WAIT_S)
        assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, WAIT_S)
        assert buffer.pending_bytes > 0
        await buffer.flush()
        assert buffer.pending_bytes == 0
        assert len(rows(tmp_path)) == 1

    try:
        asyncio.run(exercise())
    finally:
        release.set()


def test_run_stop_joins_real_http_and_flushes_other_currency_stream(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    room(monkeypatch)
    entered = threading.Event()
    release = threading.Event()

    def reply(path: str) -> tuple[int, dict[str, str], bytes]:
        assert urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)["kind"] == ["option"]
        entered.set()
        assert release.wait(WAIT_S)
        return 200, {}, b'{"jsonrpc":"2.0","result":[]}'

    async def exercise() -> None:
        trade_sent = asyncio.Event()
        stop = asyncio.Event()

        async def peer(ws: ServerConnection) -> None:
            channel = await acknowledge(ws)
            currency = channel.split(".")[2]
            trade = (
                TRADE
                if currency == "BTC"
                else {**TRADE, "instrument_name": "ETH-24NOV26-1700-P", "trade_id": "ETH-320536256"}
            )
            await ws.send(json.dumps(notification([trade], currency)))
            trade_sent.set()
            await ws.wait_closed()

        with http_server(reply) as url:
            monkeypatch.setattr(deribit, "HTTP_URL", url)
            async with websockets.serve(peer, "127.0.0.1", 0) as server:
                task = asyncio.create_task(
                    deribit.run(shared.Journal(tmp_path), clock(), stop, connect=connection(server))
                )
                try:
                    assert await asyncio.to_thread(entered.wait, WAIT_S)
                    await asyncio.wait_for(trade_sent.wait(), WAIT_S)
                    stop.set()
                    ready = asyncio.Event()
                    asyncio.get_running_loop().call_soon(ready.set)
                    await asyncio.wait_for(ready.wait(), WAIT_S)
                    assert not task.done()
                    release.set()
                    await asyncio.wait_for(task, WAIT_S)
                finally:
                    release.set()
                    if not task.done():
                        await cancel(task)
        stored = rows(tmp_path)
        assert any(row["kind"] == "trades" for row in stored)
        assert {row["settlement_currency"] for row in stored if row["kind"] == "subscribed"} == {
            "BTC",
            "ETH",
        }

    try:
        asyncio.run(exercise())
    finally:
        release.set()


def test_actual_flock_prevents_duplicate_recorder_without_touching_shared_locks(
    tmp_path: Path,
) -> None:
    with deribit.lock(tmp_path), pytest.raises(BlockingIOError), deribit.lock(tmp_path):
        pytest.fail("duplicate lock accepted")
    with deribit.lock(tmp_path):
        assert (tmp_path / ".deribit-options.lock").is_file()
    assert not (tmp_path / ".live.lock").exists()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("trade_seq", True),
        ("timestamp", -1),
        ("amount", float("inf")),
        ("iv", "62.95"),
        ("direction", "unknown"),
    ],
)
def test_invalid_trade_values_are_not_accepted_as_valid_option_data(
    field: str, value: object
) -> None:
    with pytest.raises((ValueError, TypeError)):
        deribit.trade_names([{**TRADE, field: value}])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("base_currency", "ETH"),
        ("creation_timestamp", True),
        ("mark_iv", float("nan")),
        ("underlying_price", -1),
    ],
)
def test_summary_validation_rejects_cross_currency_and_nonfinite_values(
    field: str, value: object
) -> None:
    with pytest.raises(ValueError, match="summary"):
        deribit.validate_snapshot(
            [{**SUMMARY, field: value}], "BTC", "get_book_summary_by_currency"
        )
