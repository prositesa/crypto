# ruff: noqa: ASYNC240 -- Small synchronous file assertions deliberately inspect the real completed writer output.
"""Real public-response shapes, loopback transports, durable I/O and cancellation."""

from __future__ import annotations

import asyncio
import contextlib
import gzip
import json
import os
import shutil
import signal
import sys
import threading
import urllib.error
import urllib.parse
from collections.abc import Callable, Iterator
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest
import websockets
from scripts import public_deribit_recorder as deribit
from scripts import public_market_recorder as shared

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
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

        async with websockets.serve(peer, "127.0.0.1", 0) as server, connection(server)() as ws:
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
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "method": "subscription",
                        "params": {"channel": "trades.option.BTC.100ms"},
                    }
                ),
            ):
                await ws.send(raw)
            await ws.send(json.dumps(notification([TRADE])))
            await ws.wait_closed()

        async def emit(row: dict[str, Any]) -> None:
            captured.append(row)
            if row["kind"] == "trades":
                done.set()

        async with websockets.serve(peer, "127.0.0.1", 0) as server, connection(server)() as ws:
            task = asyncio.create_task(
                deribit.session("BTC", ws, emit, clock(), deribit.Catalogue())
            )
            try:
                await asyncio.wait_for(done.wait(), WAIT_S)
            finally:
                await cancel(task)
        invalid = [r for r in captured if r["kind"] == "invalid_frame"]
        assert len(invalid) == 4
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

        async with websockets.serve(peer, "127.0.0.1", 0) as server, connection(server)() as ws:
            with pytest.raises(deribit.PublicRefusalError):
                await asyncio.wait_for(
                    deribit.session("BTC", ws, emit, clock(), deribit.Catalogue()), WAIT_S
                )
        assert [r["kind"] for r in captured] == ["refusal"]
        assert captured[0]["data"]["error"]["code"] == 10028
        assert captured[0]["observed_gap"] is True

    asyncio.run(exercise())


def test_real_ws_handshake_rate_limit_preserves_retry_after() -> None:
    async def exercise() -> None:
        captured: list[dict[str, Any]] = []
        delays: list[float] = []

        def reject(conn: ServerConnection, _request: object) -> Any:
            response = conn.respond(HTTPStatus.TOO_MANY_REQUESTS, "limited")
            response.headers["Retry-After"] = "1200"
            return response

        async def peer(ws: ServerConnection) -> None:
            await ws.wait_closed()

        async def emit(row: dict[str, Any]) -> None:
            captured.append(row)

        async def pause(seconds: float) -> None:
            delays.append(seconds)
            raise asyncio.CancelledError

        async with websockets.serve(peer, "127.0.0.1", 0, process_request=reject) as server:
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(
                    deribit.stream(
                        "BTC", connection(server), emit, clock(), deribit.Catalogue(), pause=pause
                    ),
                    WAIT_S,
                )
        assert delays == [1200]
        assert [row["kind"] for row in captured] == ["connection_attempt", "disconnected"]
        assert captured[-1]["observed_gap"] is True

    asyncio.run(exercise())


def test_heartbeat_without_subscription_ack_does_not_extend_handshake_forever() -> None:
    async def exercise() -> None:
        captured: list[dict[str, Any]] = []
        times = iter([0.0, 0.0, 31.0])
        injected = deribit.Clock(lambda: STAMP, lambda: next(times))

        async def peer(ws: ServerConnection) -> None:
            await ws.recv()
            await ws.recv()
            await ws.send(
                json.dumps(
                    {"jsonrpc": "2.0", "method": "heartbeat", "params": {"type": "heartbeat"}}
                )
            )
            await ws.wait_closed()

        async def emit(row: dict[str, Any]) -> None:
            captured.append(row)

        async with websockets.serve(peer, "127.0.0.1", 0) as server, connection(server)() as ws:
            with pytest.raises(TimeoutError, match="acknowledgement missing"):
                await asyncio.wait_for(
                    deribit.session("BTC", ws, emit, injected, deribit.Catalogue()), WAIT_S
                )
        assert captured == []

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
                "base_currency": "BTC",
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
            with pytest.raises(deribit.HTTPFailureError) as error:
                await client.get("BTC", "get_instruments")
            assert error.value.status == code
            assert error.value.payload == "rate limited"
            original = error.value.__cause__
            assert isinstance(original, urllib.error.HTTPError)
            assert original.fp.closed
            assert client.next_at == 1200
            with pytest.raises(ValueError, match="closed public"):
                await client.get("BTC", "private/get_positions")
            with pytest.raises(ValueError, match="closed public"):
                deribit.PublicHTTP.read("USDT", "get_instruments")
            captured: list[dict[str, Any]] = []
            ready = asyncio.Event()

            async def emit(row: dict[str, Any]) -> None:
                captured.append(row)
                ready.set()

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
                await asyncio.wait_for(ready.wait(), WAIT_S)
            finally:
                await cancel(task)
            assert captured[0]["kind"] == "snapshot_failure"
            assert captured[0]["http_status"] == code
            assert captured[0]["data"] == "rate limited"
            assert captured[0]["response_truncated"] is False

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
        with pytest.raises(deribit.HTTPFailureError) as error:
            deribit.PublicHTTP.read("BTC", "get_instruments")
    assert error.value.status == 302
    original = error.value.__cause__
    assert isinstance(original, urllib.error.HTTPError)
    assert original.fp.closed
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


def test_run_stop_drains_new_rows_behind_a_frozen_lost_ack_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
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
        writer = LostAck()
        buffer = deribit.Buffer(writer)
        first = {"ts": STAMP, "data": TRADE}
        second = {"ts": STAMP + 1, "data": SUMMARY}
        await buffer.emit(first)
        with pytest.raises(OSError, match="ack lost"):
            await buffer.flush()
        await buffer.emit(second)
        monkeypatch.setattr(deribit, "Buffer", lambda _writer: buffer)
        blocked = asyncio.Event()
        stop = asyncio.Event()
        stop.set()

        class WaitingHTTP:
            async def get(self, _currency: str, _method: str) -> object:
                await blocked.wait()
                raise AssertionError("stop must cancel the waiting HTTP worker")

        @contextlib.asynccontextmanager
        async def waiting_socket() -> Any:
            await blocked.wait()
            raise AssertionError("stop must cancel the waiting socket connection")
            yield  # pragma: no cover -- Defines an async context manager; no connection is admitted.

        await asyncio.wait_for(
            deribit.run(writer, clock(), stop, http=WaitingHTTP(), connect=waiting_socket), WAIT_S
        )
        stored = rows(tmp_path)
        assert stored.count(first) == 1
        assert stored.count(second) == 1
        assert not buffer.pending and buffer.pending_bytes == 0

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
        durable_streams = asyncio.Event()
        stop = asyncio.Event()
        persisted_currencies: set[str] = set()
        journal = shared.Journal(tmp_path)
        loop = asyncio.get_running_loop()

        class ObservedWriter:
            def publish(self, area: str, batch: list[dict[str, Any]]) -> int:
                count = journal.publish(area, batch)
                persisted_currencies.update(
                    row["settlement_currency"] for row in batch if row["kind"] == "trades"
                )
                if persisted_currencies >= {"BTC", "ETH"}:
                    loop.call_soon_threadsafe(durable_streams.set)
                return count

        async def peer(ws: ServerConnection) -> None:
            channel = await acknowledge(ws)
            currency = channel.split(".")[2]
            trade = (
                TRADE
                if currency == "BTC"
                else {**TRADE, "instrument_name": "ETH-24NOV26-1700-P", "trade_id": "ETH-320536256"}
            )
            await ws.send(json.dumps(notification([trade], currency)))
            await ws.wait_closed()

        with http_server(reply) as url:
            monkeypatch.setattr(deribit, "HTTP_URL", url)
            async with websockets.serve(peer, "127.0.0.1", 0) as server:
                task = asyncio.create_task(
                    deribit.run(ObservedWriter(), clock(), stop, connect=connection(server))
                )
                try:
                    assert await asyncio.to_thread(entered.wait, WAIT_S)
                    await asyncio.wait_for(durable_streams.wait(), WAIT_S)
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
            "USDC",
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


def test_isolated_installed_cli_with_actual_sibling_locks_flushes_and_stops(tmp_path: Path) -> None:
    installed = tmp_path / "installed"
    installed.mkdir()
    for module in (deribit, shared):
        module_file = module.__file__
        assert module_file is not None
        shutil.copyfile(module_file, installed / Path(module_file).name)
    root = tmp_path / "new-parent" / "new-child" / "capture"
    program = r"""
import importlib.util,os,sys
from pathlib import Path
from types import SimpleNamespace
spec=importlib.util.spec_from_file_location('installed_options',sys.argv[1])
module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
module.WS_URL=sys.argv[3];module.HTTP_URL=sys.argv[4]
os.statvfs=lambda _path:SimpleNamespace(f_bavail=800*10**9,f_blocks=1000*10**9,f_frsize=1)
missing_parents=set()
current=Path(sys.argv[2])
while not current.exists():
    missing_parents.add(str(current.parent))
    current=current.parent
synced_directories=set()
real_fsync=os.fsync
def observed_fsync(fd):
    real_fsync(fd)
    target=Path(os.readlink('/proc/self/fd/'+str(fd)))
    if target.is_dir():
        synced_directories.add(str(target))
os.fsync=observed_fsync
real_run=module.run
async def observed_run(writer,clock,stop):
    class ObservedWriter:
        def publish(self,area,rows):
            assert missing_parents <= synced_directories, (missing_parents,synced_directories)
            count=writer.publish(area,rows)
            os.write(1,b'durable\n')
            return count
    await real_run(ObservedWriter(),clock,stop)
module.run=observed_run
sys.argv=[sys.argv[1],'--root',sys.argv[2]]
raise SystemExit(module.main())
"""

    def reply(path: str) -> tuple[int, dict[str, str], bytes]:
        parsed = urllib.parse.urlsplit(path)
        currency = urllib.parse.parse_qs(parsed.query)["currency"][0]
        base = "ETH" if currency == "ETH" else "BTC"
        name = f"{base}_USDC-26NOV26-70000-P" if currency == "USDC" else f"{base}-26NOV26-70000-P"
        if parsed.path.endswith("get_instruments"):
            result = [
                {
                    "instrument_name": name,
                    "kind": "option",
                    "settlement_currency": currency,
                    "base_currency": base,
                }
            ]
        else:
            result = [
                {
                    **SUMMARY,
                    "instrument_name": name,
                    "quote_currency": currency,
                    "base_currency": base,
                }
            ]
        return 200, {}, json.dumps({"jsonrpc": "2.0", "result": result}).encode()

    async def exercise() -> None:
        async def peer(ws: ServerConnection) -> None:
            channel = await acknowledge(ws)
            currency = channel.split(".")[2]
            await ws.send(json.dumps(notification([TRADE], currency)))
            await ws.wait_closed()

        with http_server(reply) as url:
            async with websockets.serve(peer, "127.0.0.1", 0) as server:
                port = server.sockets[0].getsockname()[1]
                process = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-I",
                    "-X",
                    "utf8",
                    "-c",
                    program,
                    str(installed / "public_deribit_recorder.py"),
                    str(root),
                    f"ws://127.0.0.1:{port}",
                    url,
                    cwd=installed,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    start_new_session=True,
                )
                try:
                    assert process.stdout is not None
                    assert await asyncio.wait_for(process.stdout.readline(), WAIT_S) == b"durable\n"
                    with pytest.raises(BlockingIOError), deribit.lock(root):
                        pytest.fail("installed CLI did not retain its actual OS lock")
                    os.killpg(process.pid, signal.SIGTERM)
                    stdout, stderr = await asyncio.wait_for(process.communicate(), WAIT_S)
                    assert process.returncode == 0, (stdout, stderr)
                finally:
                    if process.returncode is None:
                        os.killpg(process.pid, signal.SIGKILL)
                        await asyncio.wait_for(process.communicate(), WAIT_S)
        assert any(row["kind"] == "trades" for row in rows(root))
        assert all(path.stat().st_mode & 0o077 == 0 for path in root.rglob("*.jsonl.gz"))
        with deribit.lock(root):
            pass

    asyncio.run(exercise())


def test_usdc_http_selects_btc_eth_by_metadata_and_preserves_source_envelope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected = {**SUMMARY, "instrument_name": "BTC_USDC-26NOV26-70000-P", "quote_currency": "USDC"}
    other = {
        **SUMMARY,
        "instrument_name": "SOL_USDC-27NOV26-154-P",
        "base_currency": "SOL",
        "quote_currency": "USDC",
    }
    eth = {**selected, "instrument_name": "ETH_USDC-26NOV26-1700-P", "base_currency": "ETH"}
    response = {
        "jsonrpc": "2.0",
        "id": 42,
        "result": [other, selected, eth],
        "usIn": 1795494060000000,
        "usOut": 1795494061000000,
        "testnet": False,
    }
    with http_server(lambda _path: (200, {}, json.dumps(response).encode())) as url:
        monkeypatch.setattr(deribit, "HTTP_URL", url)
        raw = deribit.PublicHTTP.read("USDC", "get_book_summary_by_currency")
    filtered, input_rows, output_rows = deribit.snapshot_scope(
        raw, "USDC", "get_book_summary_by_currency"
    )
    assert len(input_rows) == 3
    assert output_rows == [selected, eth]
    assert filtered == {**response, "result": [selected, eth]}
    assert raw == response


def test_usdc_unclassified_trade_is_retained_until_real_catalogue_refresh(  # noqa: PLR0915 -- Real HTTP refresh coordinated with two real websocket observations.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    btc = {**TRADE, "instrument_name": "BTC_USDC-26NOV26-70000-P", "price": 9616.47}
    eth = {
        **TRADE,
        "instrument_name": "ETH_USDC-26NOV26-1700-P",
        "trade_id": "ETH-USDC-observed-shape",
    }
    sol = {**TRADE, "instrument_name": "SOL_USDC-27NOV26-154-P", "trade_id": "other-underlying"}
    new = {
        **TRADE,
        "instrument_name": "BTC_USDC-27NOV26-71000-P",
        "trade_id": "not-yet-in-catalogue",
    }
    metadata = {
        "jsonrpc": "2.0",
        "result": [
            {
                "instrument_name": btc["instrument_name"],
                "kind": "option",
                "settlement_currency": "USDC",
                "base_currency": "BTC",
            },
            {
                "instrument_name": eth["instrument_name"],
                "kind": "option",
                "settlement_currency": "USDC",
                "base_currency": "ETH",
            },
            {
                "instrument_name": sol["instrument_name"],
                "kind": "option",
                "settlement_currency": "USDC",
                "base_currency": "SOL",
            },
        ],
        "usIn": 1795494060000000,
    }

    async def exercise() -> None:
        captured: list[dict[str, Any]] = []
        first = asyncio.Event()
        refreshed = asyncio.Event()
        done = asyncio.Event()
        catalogue = deribit.Catalogue()

        async def peer(ws: ServerConnection) -> None:
            await acknowledge(ws)
            await ws.send(json.dumps(notification([btc], "USDC")))
            await refreshed.wait()
            await ws.send(json.dumps(notification([sol, btc, eth, new], "USDC")))
            await ws.wait_closed()

        async def emit(row: dict[str, Any]) -> None:
            captured.append(row)
            if row["kind"] == "unclassified_trades":
                if not first.is_set():
                    first.set()
                else:
                    done.set()
            elif row["kind"] == "get_instruments":
                refreshed.set()

        with http_server(lambda _path: (200, {}, json.dumps(metadata).encode())) as url:
            monkeypatch.setattr(deribit, "HTTP_URL", url)
            async with websockets.serve(peer, "127.0.0.1", 0) as server, connection(server)() as ws:
                task = asyncio.create_task(deribit.session("USDC", ws, emit, clock(), catalogue))
                polling: asyncio.Task[None] | None = None
                try:
                    await asyncio.wait_for(first.wait(), WAIT_S)
                    polling = asyncio.create_task(
                        deribit.snapshots(
                            "USDC",
                            "get_instruments",
                            deribit.PublicHTTP(clock()),
                            emit,
                            clock(),
                            catalogue,
                        )
                    )
                    await asyncio.wait_for(done.wait(), WAIT_S)
                finally:
                    await cancel(task)
                    if polling is not None:
                        await cancel(polling)
        unclassified = [row for row in captured if row["kind"] == "unclassified_trades"]
        assert [row["data"]["params"]["data"] for row in unclassified] == [[btc], [new]]
        assert all(row["observed_gap"] for row in unclassified)
        selected = next(row for row in captured if row["kind"] == "trades")
        assert selected["data"]["params"]["data"] == [btc, eth]
        assert selected["source_trade_count"] == 4
        assert selected["excluded_other_underlyings"] == 1
        assert selected["unclassified_count"] == 1
        assert selected["continuous_coverage"] is False
        saved_catalogue = next(row for row in captured if row["kind"] == "get_instruments")
        assert saved_catalogue["row_count"] == 2
        assert saved_catalogue["source_row_count"] == 3
        assert saved_catalogue["excluded_other_underlyings"] == 1
        assert [row["base_currency"] for row in saved_catalogue["data"]["result"]] == ["BTC", "ETH"]

    asyncio.run(exercise())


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
