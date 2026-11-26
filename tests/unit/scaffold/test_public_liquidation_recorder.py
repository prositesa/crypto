# ruff: noqa: ASYNC240 -- File assertions inspect the actual completed compressed journal.
"""Published liquidation shapes, real WebSockets and durable ownership controls."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import gzip
import hashlib
import json
import os
import shutil
import signal
import sys
import threading
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest
import websockets
from scripts import public_liquidation_recorder as liquidation
from scripts import public_market_recorder as shared

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from websockets.asyncio.server import ServerConnection

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
STAMP = 1795563000000
OBSERVED_OKX_MARGIN_RAW = (
    b'{"arg":{"channel":"liquidation-orders","instType":"MARGIN"},"data":'
    b'[{"details":[{"bkLoss":"0","bkPx":"0","ccy":"","posSide":"net",'
    b'"side":"sell","sz":"1.071","ts":"1795572039158"}],"instFamily":"EIGEN-USDT",'
    b'"instId":"EIGEN-USDT","instType":"MARGIN","uly":"EIGEN-USDT"}]}'
)


def clock() -> liquidation.Clock:
    return liquidation.Clock(lambda: STAMP + 900, lambda: 0.0)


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


def bybit_frame(symbol: str = "BTCUSDT", *, stamp_ms: int = STAMP) -> dict[str, Any]:
    return {
        "topic": f"allLiquidation.{symbol}",
        "type": "snapshot",
        "ts": stamp_ms + 20,
        "data": [{"T": stamp_ms, "s": symbol, "S": "Buy", "v": "0.25", "p": "60000.5"}],
    }


def okx_frame(product: str = "SWAP") -> dict[str, Any]:
    return {
        "arg": {"channel": "liquidation-orders", "instType": product},
        "data": [
            {
                "instType": product,
                "instId": "BTC-USDT-SWAP" if product == "SWAP" else f"BTC-{product}",
                "instFamily": "BTC-USDT",
                "details": [
                    {
                        "ts": str(STAMP + 1),
                        "sz": "13",
                        "bkPx": "60000",
                        "side": "buy",
                        "posSide": "short",
                    },
                    {
                        "ts": str(STAMP),
                        "sz": "2",
                        "bkPx": "59999",
                        "side": "sell",
                        "posSide": "long",
                    },
                ],
            }
        ],
    }


def catalogue(category: str, symbols: list[str], cursor: str = "") -> dict[str, Any]:
    return {
        "retCode": 0,
        "result": {
            "category": category,
            "list": [
                {
                    "symbol": symbol,
                    "status": "Trading",
                    "contractType": "LinearPerpetual"
                    if category == "linear"
                    else "InversePerpetual",
                }
                for symbol in symbols
            ],
            "nextPageCursor": cursor,
        },
    }


class CataloguePeer:
    def __init__(self, replies: dict[tuple[str, str], dict[str, Any]]) -> None:
        self.replies = replies
        self.calls: list[tuple[str, str]] = []

    async def get(self, category: str, cursor: str) -> object:
        self.calls.append((category, cursor))
        return self.replies[category, cursor]


def test_catalogue_pages_keep_all_live_contracts_without_top50_or_quote_filter() -> None:
    category = "linear"
    first = catalogue(category, ["BTCUSDT", "BTCUSDC", "牛来USDT"], "page2")
    first["result"]["list"].append({"symbol": "OLDUSD", "status": "Settled"})
    peer = CataloguePeer(
        {(category, ""): first, (category, "page2"): catalogue(category, ["BTCUSD", "BTCUSDZ26"])}
    )
    found = asyncio.run(liquidation.bybit_catalogue(peer, category))
    assert found == sorted(["BTCUSDT", "BTCUSDC", "牛来USDT", "BTCUSD", "BTCUSDZ26"])
    assert peer.calls == [(category, ""), (category, "page2")]


def test_repeated_catalogue_cursor_refuses_without_silent_partial_coverage() -> None:
    peer = CataloguePeer(
        {
            ("linear", ""): catalogue("linear", ["BTCUSDT"], "same"),
            ("linear", "same"): catalogue("linear", ["ETHUSDT"], "same"),
        }
    )
    with pytest.raises(ValueError, match="cursor did not advance"):
        asyncio.run(liquidation.bybit_catalogue(peer, "linear"))
    assert peer.calls == [("linear", ""), ("linear", "same")]


@pytest.mark.parametrize(
    "reply",
    [
        {"retCode": 10006, "result": {"list": []}},
        catalogue("inverse", ["BTCUSD"]),
        catalogue("linear", []),
        catalogue("linear", ["BTC/USDT"]),
    ],
)
def test_refused_or_invalid_catalogue_is_not_declared_ready(reply: dict[str, Any]) -> None:
    peer = CataloguePeer({("linear", ""): reply})
    with pytest.raises((ValueError, TypeError)):
        asyncio.run(liquidation.bybit_catalogue(peer, "linear"))


def test_coin_margined_bybit_contracts_are_never_requested_or_admitted() -> None:
    # COIN-M-REMOVED-20261127: Bybit inverse contracts are not recorded live.
    assert liquidation.BYBIT_CATEGORIES == ("linear",)
    reply = catalogue("linear", ["BTCUSD"])
    reply["result"]["list"][0]["contractType"] = "InversePerpetual"
    with pytest.raises(ValueError, match="contract type differs"):
        asyncio.run(liquidation.bybit_catalogue(CataloguePeer({("linear", ""): reply}), "linear"))
    client = liquidation.PublicHTTP(clock(), lambda _url: pytest.fail("inverse was requested"))
    with pytest.raises(ValueError, match="category is not supported"):
        asyncio.run(client.get("inverse", ""))


@pytest.mark.parametrize(
    ("product", "instrument", "coin_margined"),
    [
        ("SWAP", "BTC-USD-SWAP", True),
        ("FUTURES", "BTC-USD-250328", True),
        ("SWAP", "BTC-USDT-SWAP", False),
        ("SWAP", "BTC-USDC-SWAP", False),
        ("FUTURES", "BTC-USDT-250328", False),
        ("MARGIN", "BTC-USDT", False),
        ("OPTION", "BTC-USD-250328-100000-C", False),
    ],
)
def test_okx_coin_margined_contracts_are_classified_by_their_quote_and_settlement(
    product: str, instrument: str, *, coin_margined: bool
) -> None:
    row = {"instType": product, "instId": instrument}
    assert liquidation.okx_coin_margined(row) is coin_margined


def test_large_unicode_catalogue_shards_under_documented_args_limit_without_losing_symbols() -> (
    None
):
    symbols = [f"TOKEN{index:05}USDT" for index in range(2500)] + ["牛来USDT", "BTCUSDC"]
    subscriptions = liquidation.bybit_subscriptions("linear", symbols)
    assert len(subscriptions) > 1
    assert [symbol for spec in subscriptions for symbol in spec.symbols] == symbols
    for spec in subscriptions:
        args = [f"allLiquidation.{symbol}" for symbol in spec.symbols]
        assert len(json.dumps(args, separators=(",", ":")).encode("utf-8")) <= 21_000
        assert spec.url == "wss://stream.bybit.com/v5/public/linear"


@pytest.mark.parametrize("side", ["Buy", "Sell"])
def test_bybit_keeps_liquidated_position_side_and_exact_source_decimal_text(side: str) -> None:
    frame = bybit_frame()
    frame["data"][0]["S"] = side
    original = json.dumps(frame, sort_keys=True)
    spec = liquidation.Subscription("bybit", "linear", ("BTCUSDT",))
    assert liquidation.liquidation_frame(spec, frame) == [STAMP]
    assert frame["data"][0]["S"] == side
    assert frame["data"][0]["p"] == "60000.5"
    assert json.dumps(frame, sort_keys=True) == original


@pytest.mark.parametrize("product", ["SWAP", "FUTURES", "MARGIN", "OPTION"])
def test_okx_nested_events_keep_source_order_and_raw_contract_units(product: str) -> None:
    frame = okx_frame(product)
    if product == "OPTION":
        frame["data"][0]["details"] = [{"ts": str(STAMP + 1)}, {"ts": str(STAMP)}]
    if product == "MARGIN":
        for detail in frame["data"][0]["details"]:
            detail["ccy"] = "BTC"
            detail["bkPx"] = ""
    original = json.dumps(frame, sort_keys=True)
    assert liquidation.liquidation_frame(liquidation.Subscription("okx", "all"), frame) == [
        STAMP + 1,
        STAMP,
    ]
    assert json.dumps(frame, sort_keys=True) == original


@pytest.mark.parametrize("field", ["sz", "bkPx", "side", "posSide"])
def test_okx_futures_missing_applicable_field_is_not_counted_as_liquidation(field: str) -> None:
    frame = okx_frame("FUTURES")
    del frame["data"][0]["details"][0][field]
    with pytest.raises((ValueError, TypeError)):
        liquidation.liquidation_frame(liquidation.Subscription("okx", "all"), frame)


def test_okx_margin_missing_currency_is_not_counted_as_liquidation() -> None:
    frame = okx_frame("MARGIN")
    with pytest.raises((ValueError, TypeError)):
        liquidation.liquidation_frame(liquidation.Subscription("okx", "all"), frame)


@pytest.mark.parametrize(
    "invalid", [None, 0, False, [], {}], ids=["null", "integer", "boolean", "array", "object"]
)
def test_observed_okx_margin_nonstring_currency_is_rejected(invalid: object) -> None:
    frame = json.loads(OBSERVED_OKX_MARGIN_RAW)
    frame["data"][0]["details"][0]["ccy"] = invalid
    with pytest.raises((ValueError, TypeError)):
        liquidation.liquidation_frame(liquidation.Subscription("okx", "all"), frame)


@pytest.mark.parametrize(
    ("field", "invalid"), [("T", True), ("S", "buy"), ("v", "NaN"), ("p", "0"), ("s", "ETHUSDT")]
)
def test_bybit_external_row_failures_never_become_valid_liquidations(
    field: str, invalid: object
) -> None:
    frame = bybit_frame()
    frame["data"][0][field] = invalid
    with pytest.raises((ValueError, TypeError)):
        liquidation.liquidation_frame(
            liquidation.Subscription("bybit", "linear", ("BTCUSDT",)), frame
        )


def connector(server: Any) -> liquidation.Connect:
    port = server.sockets[0].getsockname()[1]

    def connect(
        _spec: liquidation.Subscription,
    ) -> contextlib.AbstractAsyncContextManager[liquidation.Socket]:
        return cast(
            "contextlib.AbstractAsyncContextManager[liquidation.Socket]",
            websockets.connect(f"ws://127.0.0.1:{port}"),
        )

    return connect


async def cancel(task: asyncio.Task[None]) -> None:
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await asyncio.wait_for(task, WAIT_S)


async def acknowledge(ws: ServerConnection, venue: str) -> None:
    request = json.loads(await ws.recv())
    if venue == "bybit":
        assert request == {
            "req_id": "liquidations",
            "op": "subscribe",
            "args": ["allLiquidation.BTCUSDT"],
        }
        await ws.send(json.dumps({"req_id": "liquidations", "op": "subscribe", "success": True}))
    else:
        assert request == {
            "id": "liquidations",
            "op": "subscribe",
            "args": [
                {"channel": "liquidation-orders", "instType": product}
                for product in ("SWAP", "FUTURES", "MARGIN", "OPTION")
            ],
        }
        for product in ("SWAP", "FUTURES", "MARGIN", "OPTION"):
            await ws.send(
                json.dumps(
                    {
                        "event": "subscribe",
                        "arg": {"channel": "liquidation-orders", "instType": product},
                    }
                )
            )


@pytest.mark.parametrize("venue", ["bybit", "okx"])
def test_real_socket_retains_malformed_bytes_then_durably_records_valid_liquidation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, venue: str
) -> None:
    room(monkeypatch)
    frame = bybit_frame() if venue == "bybit" else okx_frame()
    spec = liquidation.Subscription(venue, "linear" if venue == "bybit" else "all", ("BTCUSDT",))

    async def exercise() -> None:
        observed = asyncio.Event()
        buffer = liquidation.Buffer(shared.Journal(tmp_path))

        async def emit(area: str, row: dict[str, Any]) -> None:
            await buffer.emit(area, row)
            if row["kind"] == "liquidations":
                observed.set()

        async def peer(ws: ServerConnection) -> None:
            await acknowledge(ws, venue)
            await ws.send(b"\xff{")
            await ws.send(json.dumps(frame))
            await ws.wait_closed()

        async with (
            websockets.serve(peer, "127.0.0.1", 0) as server,
            connector(server)(spec) as socket,
        ):
            task = asyncio.create_task(liquidation.session(spec, socket, emit, clock()))
            try:
                await asyncio.wait_for(observed.wait(), WAIT_S)
                await buffer.flush()
            finally:
                await cancel(task)
        stored = rows(tmp_path)
        invalid = next(row for row in stored if row["kind"] == "invalid_frame")
        valid = next(row for row in stored if row["kind"] == "liquidations")
        assert base64.b64decode(invalid["data"]["raw_base64"]) == b"\xff{"
        assert invalid["observed_gap"] is True
        assert valid["data"] == frame
        assert valid["ts"] == STAMP + 900
        assert valid["complete_market_coverage"] is False
        assert valid["source_timestamps_ms"] == (
            [STAMP] if venue == "bybit" else [STAMP + 1, STAMP]
        )

    asyncio.run(exercise())


def test_observed_okx_margin_empty_currency_reaches_durable_gzip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Exact text frame retained from the real production public feed, not the decoder.
    assert hashlib.sha256(OBSERVED_OKX_MARGIN_RAW).hexdigest() == (
        "cdb5d380f9c564bda776e74f07bde1a107bcb8756a8ae4b01a66ba51a6029455"
    )
    frame = json.loads(OBSERVED_OKX_MARGIN_RAW)
    room(monkeypatch)
    spec = liquidation.Subscription("okx", "all")

    async def exercise() -> None:
        classified = asyncio.Event()
        buffer = liquidation.Buffer(shared.Journal(tmp_path))

        async def emit(area: str, row: dict[str, Any]) -> None:
            await buffer.emit(area, row)
            if row["kind"] in ("liquidations", "invalid_frame"):
                classified.set()

        async def peer(ws: ServerConnection) -> None:
            await acknowledge(ws, "okx")
            await ws.send(OBSERVED_OKX_MARGIN_RAW.decode("utf-8"))
            await ws.wait_closed()

        async with (
            websockets.serve(peer, "127.0.0.1", 0) as server,
            connector(server)(spec) as socket,
        ):
            task = asyncio.create_task(
                liquidation.session(
                    spec,
                    socket,
                    emit,
                    liquidation.Clock(lambda: 1795572041634, shared.monotonic_s),
                )
            )
            try:
                await asyncio.wait_for(classified.wait(), WAIT_S)
                await buffer.flush()
            finally:
                await cancel(task)
        stored = rows(tmp_path)
        invalid = [row for row in stored if row["kind"] == "invalid_frame"]
        assert not invalid, invalid
        valid = [row for row in stored if row["kind"] == "liquidations"]
        assert len(valid) == 1
        assert valid[0]["data"] == frame
        assert valid[0]["source_timestamps_ms"] == [1795572039158]
        assert valid[0]["ts"] == 1795572041634
        assert valid[0]["complete_market_coverage"] is False
        detail = valid[0]["data"]["data"][0]["details"][0]
        assert detail["ccy"] == ""
        assert detail["sz"] == "1.071"
        assert detail["bkPx"] == "0"

    asyncio.run(exercise())


@pytest.mark.parametrize("venue", ["bybit", "okx"])
def test_real_socket_heartbeat_request_and_reply_are_observed(venue: str) -> None:
    async def exercise() -> None:
        mono = [0.0]
        done = asyncio.Event()
        spec = liquidation.Subscription(
            venue, "linear" if venue == "bybit" else "all", ("BTCUSDT",)
        )
        observed: list[dict[str, Any]] = []

        async def emit(_area: str, row: dict[str, Any]) -> None:
            observed.append(row)
            if row["kind"] == "subscribed" and row["ready"]:
                mono[0] = 20.0
            if row["kind"] == "heartbeat":
                done.set()

        async def peer(ws: ServerConnection) -> None:
            await acknowledge(ws, venue)
            ping = await ws.recv()
            if venue == "bybit":
                assert json.loads(ping) == {"req_id": "heartbeat", "op": "ping"}
                await ws.send(
                    json.dumps(
                        {"req_id": "heartbeat", "op": "ping", "success": True, "ret_msg": "pong"}
                    )
                )
            else:
                assert ping == "ping"
                await ws.send("pong")
            await ws.wait_closed()

        async with (
            websockets.serve(peer, "127.0.0.1", 0) as server,
            connector(server)(spec) as socket,
        ):
            task = asyncio.create_task(
                liquidation.session(
                    spec, socket, emit, liquidation.Clock(lambda: STAMP, lambda: mono[0])
                )
            )
            try:
                await asyncio.wait_for(done.wait(), WAIT_S)
            finally:
                await cancel(task)
        assert any(row["kind"] == "subscribed" and row["ready"] for row in observed)
        assert observed[-1]["kind"] == "heartbeat"

    asyncio.run(exercise())


@pytest.mark.parametrize("venue", ["bybit", "okx"])
def test_malformed_heartbeat_does_not_clear_real_pending_ping_deadline(venue: str) -> None:
    async def exercise() -> None:
        mono = [0.0]
        observed: list[dict[str, Any]] = []
        spec = liquidation.Subscription(
            venue, "linear" if venue == "bybit" else "all", ("BTCUSDT",)
        )

        async def emit(_area: str, row: dict[str, Any]) -> None:
            observed.append(row)
            if row["kind"] == "subscribed" and row["ready"]:
                mono[0] = 20.0

        async def peer(ws: ServerConnection) -> None:
            await acknowledge(ws, venue)
            await ws.recv()
            mono[0] = 31.0
            await ws.send(
                json.dumps({"op": "ping", "success": True, "ret_msg": "not a pong"})
                if venue == "bybit"
                else "not-pong"
            )
            await ws.wait_closed()

        async with (
            websockets.serve(peer, "127.0.0.1", 0) as server,
            connector(server)(spec) as socket,
        ):
            task = asyncio.create_task(
                liquidation.session(
                    spec, socket, emit, liquidation.Clock(lambda: STAMP, lambda: mono[0])
                )
            )
            try:
                with pytest.raises(TimeoutError, match="heartbeat acknowledgement missing"):
                    await asyncio.wait_for(task, WAIT_S)
            finally:
                if not task.done():
                    await cancel(task)
        assert any(row["kind"] == "invalid_frame" for row in observed)
        assert not any(row["kind"] == "heartbeat" for row in observed)

    asyncio.run(exercise())


def test_actual_disconnect_reconnect_records_gap_and_new_payload_without_erasing_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    room(monkeypatch)

    async def exercise() -> None:
        buffer = liquidation.Buffer(shared.Journal(tmp_path))
        done = asyncio.Event()
        connections = 0
        valid = 0
        pauses: list[float] = []
        spec = liquidation.Subscription("bybit", "linear", ("BTCUSDT",))

        async def emit(area: str, row: dict[str, Any]) -> None:
            nonlocal valid
            await buffer.emit(area, row)
            if row["kind"] == "liquidations":
                valid += 1
                if valid == 2:
                    done.set()

        async def pause(seconds: float) -> None:
            pauses.append(seconds)

        async def peer(ws: ServerConnection) -> None:
            nonlocal connections
            connections += 1
            count = connections
            await acknowledge(ws, "bybit")
            await ws.send(json.dumps(bybit_frame(stamp_ms=STAMP + count)))
            if count == 1:
                await ws.close()
            else:
                await ws.wait_closed()

        async with websockets.serve(peer, "127.0.0.1", 0) as server:
            task = asyncio.create_task(
                liquidation.stream(spec, connector(server), emit, clock(), pause=pause)
            )
            try:
                await asyncio.wait_for(done.wait(), WAIT_S)
            finally:
                await cancel(task)
        await buffer.flush()
        stored = rows(tmp_path)
        events = [row for row in stored if row["kind"] == "liquidations"]
        assert [row["source_timestamps_ms"] for row in events] == [[STAMP + 1], [STAMP + 2]]
        assert len([row for row in stored if row["kind"] == "connection_attempt"]) == 2
        assert any(row["kind"] == "disconnected" and row["observed_gap"] for row in stored)
        assert pauses == [1.0]

    asyncio.run(exercise())


def test_okx_acknowledged_swap_data_is_kept_before_other_subscription_acknowledgements() -> None:
    async def exercise() -> None:
        observed: list[dict[str, Any]] = []
        done = asyncio.Event()
        first = okx_frame("SWAP")
        later = okx_frame("FUTURES")
        spec = liquidation.Subscription("okx", "all")

        async def emit(_area: str, row: dict[str, Any]) -> None:
            observed.append(row)
            if row["kind"] == "liquidations" and row["data"] == later:
                done.set()

        async def peer(ws: ServerConnection) -> None:
            request = json.loads(await ws.recv())
            assert request["args"] == [
                {"channel": "liquidation-orders", "instType": product}
                for product in ("SWAP", "FUTURES", "MARGIN", "OPTION")
            ]
            await ws.send(
                json.dumps(
                    {
                        "event": "subscribe",
                        "arg": {"channel": "liquidation-orders", "instType": "SWAP"},
                    }
                )
            )
            await ws.send(json.dumps(first))
            for product in ("FUTURES", "MARGIN", "OPTION"):
                await ws.send(
                    json.dumps(
                        {
                            "event": "subscribe",
                            "arg": {"channel": "liquidation-orders", "instType": product},
                        }
                    )
                )
            await ws.send(json.dumps(later))
            await ws.wait_closed()

        async with (
            websockets.serve(peer, "127.0.0.1", 0) as server,
            connector(server)(spec) as socket,
        ):
            task = asyncio.create_task(liquidation.session(spec, socket, emit, clock()))
            try:
                await asyncio.wait_for(done.wait(), WAIT_S)
            finally:
                await cancel(task)
        accepted = [row["data"] for row in observed if row["kind"] == "liquidations"]
        assert accepted == [first, later]
        assert [row["ready"] for row in observed if row["kind"] == "subscribed"] == [
            False,
            False,
            False,
            True,
        ]
        assert not any(row["kind"] == "invalid_frame" for row in observed)

    asyncio.run(exercise())


def test_okx_coin_margined_rows_are_dropped_before_writing_and_others_kept() -> None:
    async def exercise() -> None:
        observed: list[dict[str, Any]] = []
        done = asyncio.Event()
        inverse = okx_frame("SWAP")
        inverse["data"][0].update(instId="BTC-USD-SWAP", instFamily="BTC-USD")
        dated = okx_frame("FUTURES")
        dated["data"][0].update(instId="BTC-USD-250328", instFamily="BTC-USD")
        mixed = okx_frame("SWAP")
        mixed["data"].append(json.loads(json.dumps(inverse["data"][0])))
        usdc = okx_frame("SWAP")
        usdc["data"][0].update(instId="BTC-USDC-SWAP", instFamily="BTC-USDC")
        spec = liquidation.Subscription("okx", "all")

        async def emit(_area: str, row: dict[str, Any]) -> None:
            observed.append(row)
            if row["kind"] == "liquidations" and row["data"] == usdc:
                done.set()

        async def peer(ws: ServerConnection) -> None:
            await acknowledge(ws, "okx")
            for frame in (inverse, dated, mixed, usdc):
                await ws.send(json.dumps(frame))
            await ws.wait_closed()

        async with (
            websockets.serve(peer, "127.0.0.1", 0) as server,
            connector(server)(spec) as socket,
        ):
            task = asyncio.create_task(liquidation.session(spec, socket, emit, clock()))
            try:
                await asyncio.wait_for(done.wait(), WAIT_S)
            finally:
                await cancel(task)
        written = [row for row in observed if row["kind"] == "liquidations"]
        assert [row["data"] for row in written] == [okx_frame("SWAP"), usdc]
        assert written[0]["source_timestamps_ms"] == [STAMP + 1, STAMP]
        assert all(
            item["instId"].split("-")[1] != "USD" for row in written for item in row["data"]["data"]
        )
        assert not any(row["kind"] in {"invalid_frame", "empty_snapshot"} for row in observed)

    asyncio.run(exercise())


def test_failed_bybit_catalogue_refresh_keeps_same_healthy_socket_recording(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        refresh_allowed = asyncio.Event()
        refresh_entered = asyncio.Event()
        refresh_release = asyncio.Event()
        refresh_failed = asyncio.Event()
        first_observed = asyncio.Event()
        second_observed = asyncio.Event()
        third_observed = asyncio.Event()
        connections: list[ServerConnection] = []
        captured: list[int] = []

        class RefreshTimer:
            intercepted = False

            def __getattr__(self, name: str) -> Any:
                return getattr(asyncio, name)

            async def sleep(self, seconds: float) -> None:
                if seconds == 900 and not self.intercepted:
                    self.intercepted = True
                    await refresh_allowed.wait()
                else:
                    await asyncio.sleep(seconds)

        class HTTP:
            calls = 0

            async def get(self, category: str, cursor: str) -> object:
                assert category == "linear"
                assert cursor == ""
                self.calls += 1
                if self.calls == 1:
                    return catalogue("linear", ["BTCUSDT"])
                refresh_entered.set()
                await refresh_release.wait()
                raise TimeoutError("controlled catalogue refresh outage")

        async def emit(_area: str, row: dict[str, Any]) -> None:
            if row["kind"] == "catalogue_failure":
                refresh_failed.set()
            if row["kind"] == "liquidations":
                captured.extend(row["source_timestamps_ms"])
                {STAMP: first_observed, STAMP + 1: second_observed, STAMP + 2: third_observed}[
                    row["source_timestamps_ms"][0]
                ].set()

        async def peer(ws: ServerConnection) -> None:
            connections.append(ws)
            await acknowledge(ws, "bybit")
            await ws.send(json.dumps(bybit_frame()))
            await ws.wait_closed()

        monkeypatch.setattr(liquidation, "asyncio", RefreshTimer())
        async with websockets.serve(peer, "127.0.0.1", 0) as server:
            manager = asyncio.create_task(
                liquidation.bybit(
                    "linear",
                    HTTP(),
                    connector(server),
                    emit,
                    liquidation.Clock(shared.now_ms, shared.monotonic_s),
                )
            )
            try:
                await asyncio.wait_for(first_observed.wait(), WAIT_S)
                assert len(connections) == 1
                refresh_allowed.set()
                await asyncio.wait_for(refresh_entered.wait(), WAIT_S)
                await connections[0].send(json.dumps(bybit_frame(stamp_ms=STAMP + 1)))
                await asyncio.wait_for(second_observed.wait(), WAIT_S)
                refresh_release.set()
                await asyncio.wait_for(refresh_failed.wait(), WAIT_S)
                await connections[0].send(json.dumps(bybit_frame(stamp_ms=STAMP + 2)))
                await asyncio.wait_for(third_observed.wait(), WAIT_S)
                assert len(connections) == 1
                assert captured == [STAMP, STAMP + 1, STAMP + 2]
            finally:
                refresh_allowed.set()
                refresh_release.set()
                await cancel(manager)

    asyncio.run(exercise())


class RefreshGate:
    def __init__(self, released: asyncio.Event) -> None:
        self.released = released
        self.intercepted = False

    def __getattr__(self, name: str) -> Any:
        return getattr(asyncio, name)

    async def sleep(self, seconds: float) -> None:
        if seconds == 900 and not self.intercepted:
            self.intercepted = True
            await self.released.wait()
        else:
            await asyncio.sleep(seconds)


class ChangedCatalogue:
    calls = 0

    async def get(self, category: str, cursor: str) -> object:
        assert category == "linear"
        assert cursor == ""
        self.calls += 1
        return catalogue("linear", ["BTCUSDT" if self.calls == 1 else "ETHUSDT"])


async def retain_retirement(task: asyncio.Task[Any]) -> Any:
    # Additional cancellation never releases the real context's close/gate task.
    while True:
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if task.done():
                return task.result()


async def retirement_peer(
    ws: ServerConnection, connections: list[ServerConnection], replacement: asyncio.Event
) -> None:
    connections.append(ws)
    if len(connections) > 1:
        replacement.set()
    request = json.loads(await ws.recv())
    symbol = request["args"][0].split(".", 1)[1]
    assert symbol in ("BTCUSDT", "ETHUSDT")
    await ws.send(json.dumps({"req_id": "liquidations", "op": "subscribe", "success": True}))
    await ws.send(json.dumps(bybit_frame(symbol)))
    await ws.wait_closed()


def retirement_connection(
    port: int, entered: asyncio.Event, released: asyncio.Event, joined: asyncio.Event
) -> liquidation.Connect:
    @contextlib.asynccontextmanager
    async def gated(spec: liquidation.Subscription) -> AsyncIterator[liquidation.Socket]:
        native = websockets.connect(f"ws://127.0.0.1:{port}")
        socket = await native.__aenter__()
        try:
            yield cast("liquidation.Socket", socket)
        finally:
            try:
                if spec.symbols == ("BTCUSDT",):
                    entered.set()
                    await retain_retirement(asyncio.create_task(released.wait()))
            finally:
                await retain_retirement(asyncio.create_task(native.__aexit__(None, None, None)))
                if spec.symbols == ("BTCUSDT",):
                    joined.set()

    return gated


def test_bybit_manager_cancel_during_changed_catalogue_retirement_joins_close_without_replacement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        refresh_allowed = asyncio.Event()
        first_observed = asyncio.Event()
        close_entered = asyncio.Event()
        close_release = asyncio.Event()
        close_joined = asyncio.Event()
        replacement_admitted = asyncio.Event()
        connections: list[ServerConnection] = []

        async def emit(_area: str, row: dict[str, Any]) -> None:
            if row["kind"] == "liquidations" and row["data"]["data"][0]["s"] == "BTCUSDT":
                first_observed.set()

        async def peer(ws: ServerConnection) -> None:
            await retirement_peer(ws, connections, replacement_admitted)

        monkeypatch.setattr(liquidation, "asyncio", RefreshGate(refresh_allowed))
        async with websockets.serve(peer, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            manager = asyncio.create_task(
                liquidation.bybit(
                    "linear",
                    ChangedCatalogue(),
                    retirement_connection(port, close_entered, close_release, close_joined),
                    emit,
                    liquidation.Clock(shared.now_ms, shared.monotonic_s),
                )
            )
            replacement: asyncio.Task[bool] | None = None
            try:
                await asyncio.wait_for(first_observed.wait(), WAIT_S)
                refresh_allowed.set()
                await asyncio.wait_for(close_entered.wait(), WAIT_S)
                manager.cancel()
                await cancellation_barrier()
                assert not manager.done()
                assert not close_joined.is_set()
                assert len(connections) == 1
                close_release.set()
                replacement = asyncio.create_task(replacement_admitted.wait())
                done, _pending = await asyncio.wait_for(
                    asyncio.wait({manager, replacement}, return_when=asyncio.FIRST_COMPLETED),
                    WAIT_S,
                )
                assert done
                assert not replacement_admitted.is_set(), (
                    "replacement socket admitted after manager cancellation"
                )
                with pytest.raises(asyncio.CancelledError):
                    await manager
                assert close_joined.is_set()
                assert len(connections) == 1
            finally:
                refresh_allowed.set()
                close_release.set()
                try:
                    if replacement is not None:
                        replacement.cancel()
                        with contextlib.suppress(asyncio.CancelledError):
                            await asyncio.wait_for(replacement, WAIT_S)
                finally:
                    await cancel(manager)

    asyncio.run(exercise())


def test_lost_ack_retries_same_multi_area_batch_and_later_arrival_is_not_dropped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    room(monkeypatch)
    journal = shared.Journal(tmp_path)

    class LostAck:
        failed = False

        def publish(self, area: str, batch: list[dict[str, Any]]) -> int:
            count = journal.publish(area, batch)
            if area == "liquidations/okx/all" and not self.failed:
                self.failed = True
                raise OSError("lost acknowledgement after durable second area")
            return count

    async def exercise() -> None:
        buffer = liquidation.Buffer(LostAck())
        first = {"ts": STAMP, "data": bybit_frame()}
        second = {"ts": STAMP + 1, "data": okx_frame()}
        third = {"ts": STAMP + 2, "data": "later arrival"}
        await buffer.emit("liquidations/bybit/linear", first)
        await buffer.emit("liquidations/okx/all", second)
        with pytest.raises(OSError, match="lost acknowledgement"):
            await buffer.flush()
        await buffer.emit("liquidations/bybit/linear", third)
        await buffer.flush()
        assert len(buffer.pending) == 1
        await buffer.flush()
        assert buffer.pending_bytes == 0
        assert sorted(rows(tmp_path), key=lambda row: row["ts"]) == [first, second, third]
        assert len(list(tmp_path.rglob("*.jsonl.gz"))) == 3
        assert not list(tmp_path.rglob(".publish-*"))

    asyncio.run(exercise())


def test_reserve_failure_and_existing_corruption_preserve_user_data_and_pending_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    room(monkeypatch)
    journal = shared.Journal(tmp_path)
    sentinel = tmp_path / "user-history.zip"
    sentinel.write_bytes(b"retained user history")

    async def exercise() -> None:
        buffer = liquidation.Buffer(journal)
        row = {"ts": STAMP, "data": bybit_frame()}
        await buffer.emit("liquidations/bybit/linear", row)
        room(monkeypatch, enough=False)
        with pytest.raises(OSError, match="floor"):
            await buffer.flush()
        assert sentinel.read_bytes() == b"retained user history"
        assert buffer.pending_bytes > 0
        room(monkeypatch)
        journal.publish("liquidations/bybit/linear", [row])
        artifact = next(tmp_path.rglob("*.jsonl.gz"))
        artifact.write_bytes(b"foreign corruption")
        with pytest.raises(OSError, match="differs"):
            await buffer.flush()
        assert artifact.read_bytes() == b"foreign corruption"
        assert buffer.pending_bytes > 0
        assert sentinel.read_bytes() == b"retained user history"

    asyncio.run(exercise())


def test_backpressure_waits_for_real_publication_and_oversized_row_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    room(monkeypatch)

    async def exercise() -> None:
        row = {"ts": STAMP, "data": "bounded"}
        size = len(json.dumps(row, separators=(",", ":")).encode("utf-8"))
        buffer = liquidation.Buffer(shared.Journal(tmp_path), limit=size)
        await buffer.emit("liquidations/bybit/linear", row)
        entered = asyncio.Event()

        async def add() -> None:
            entered.set()
            await buffer.emit("liquidations/bybit/linear", {**row, "ts": STAMP + 1})

        task = asyncio.create_task(add())
        try:
            await asyncio.wait_for(entered.wait(), WAIT_S)
            assert not task.done()
            await buffer.flush()
            await asyncio.wait_for(task, WAIT_S)
            await buffer.flush()
            assert len(rows(tmp_path)) == 2
            with pytest.raises(ValueError, match="exceeds bounded backlog"):
                await buffer.emit("liquidations/bybit/linear", {**row, "data": "x" * 200})
        finally:
            await cancel(task)

    asyncio.run(exercise())


async def cancellation_barrier() -> None:
    ready = asyncio.Event()
    asyncio.get_running_loop().call_soon(ready.set)
    await asyncio.wait_for(ready.wait(), WAIT_S)


def exception_leaves(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for child in error.exceptions for leaf in exception_leaves(child)]
    return [error]


async def retrieve_cancelled_io(task: asyncio.Task[Any]) -> BaseException:
    try:
        await asyncio.wait_for(task, WAIT_S)
    except (asyncio.CancelledError, OSError, BaseExceptionGroup) as error:
        if any(
            not isinstance(leaf, (asyncio.CancelledError, OSError))
            for leaf in exception_leaves(error)
        ):
            raise
        return error
    raise AssertionError("cancelled I/O owner returned successfully")


@pytest.mark.parametrize("fail_io", [False, True], ids=["success", "io-error"])
def test_cancelled_flush_joins_actual_writer_then_retry_keeps_exactly_one_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fail_io: bool
) -> None:
    room(monkeypatch)
    entered, release, finished = threading.Event(), threading.Event(), threading.Event()
    journal = shared.Journal(tmp_path)
    calls: list[str] = []

    class BlockedWriter:
        def publish(self, area: str, batch: list[dict[str, Any]]) -> int:
            calls.append(area)
            entered.set()
            try:
                assert release.wait(WAIT_S)
                if fail_io:
                    raise OSError("controlled physical writer failure")
                return journal.publish(area, batch)
            finally:
                finished.set()

    async def exercise() -> None:
        buffer = liquidation.Buffer(BlockedWriter())
        await buffer.emit("liquidations/bybit/linear", {"ts": STAMP, "data": bybit_frame()})
        task = asyncio.create_task(buffer.flush())
        terminal: BaseException | None = None
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_S)
            task.cancel()
            await cancellation_barrier()
            task.cancel()
            await cancellation_barrier()
            ownership = {
                "outer_pending": not task.done(),
                "mutex_held": buffer.flush_lock.locked(),
                "physical_calls": len(calls),
            }
            assert ownership == {"outer_pending": True, "mutex_held": True, "physical_calls": 1}
            assert calls == ["liquidations/bybit/linear"]
        finally:
            release.set()
            try:
                assert await asyncio.to_thread(finished.wait, WAIT_S)
            finally:
                terminal = await retrieve_cancelled_io(task)
        assert terminal is not None
        failures = exception_leaves(terminal)
        assert any(isinstance(error, asyncio.CancelledError) for error in failures)
        assert [str(error) for error in failures if isinstance(error, OSError)] == (
            ["controlled physical writer failure"] if fail_io else []
        )
        assert not buffer.flush_lock.locked()
        assert buffer.pending_bytes > 0
        if fail_io:
            assert rows(tmp_path) == []
        else:
            await buffer.flush()
            assert buffer.pending_bytes == 0
            assert len(rows(tmp_path)) == 1

    asyncio.run(exercise())


@pytest.mark.parametrize("fail_io", [False, True], ids=["success", "io-error"])
def test_cancelled_http_call_joins_its_real_thread_before_owner_returns(fail_io: bool) -> None:
    entered, release, finished = threading.Event(), threading.Event(), threading.Event()
    urls: list[str] = []

    def request(url: str) -> object:
        urls.append(url)
        entered.set()
        try:
            assert release.wait(WAIT_S)
            if fail_io:
                raise OSError("controlled physical HTTP failure")
            return catalogue("linear", ["BTCUSDT"])
        finally:
            finished.set()

    async def exercise() -> None:
        client = liquidation.PublicHTTP(
            liquidation.Clock(shared.now_ms, shared.monotonic_s), request
        )
        task = asyncio.create_task(client.get("linear", "cursor with space"))
        terminal: BaseException | None = None
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_S)
            task.cancel()
            await cancellation_barrier()
            task.cancel()
            await cancellation_barrier()
            ownership = {
                "outer_pending": not task.done(),
                "mutex_held": client.mutex.locked(),
                "physical_calls": len(urls),
            }
            assert ownership == {"outer_pending": True, "mutex_held": True, "physical_calls": 1}
        finally:
            release.set()
            try:
                assert await asyncio.to_thread(finished.wait, WAIT_S)
            finally:
                terminal = await retrieve_cancelled_io(task)
        assert terminal is not None
        failures = exception_leaves(terminal)
        assert any(isinstance(error, asyncio.CancelledError) for error in failures)
        assert [str(error) for error in failures if isinstance(error, OSError)] == (
            ["controlled physical HTTP failure"] if fail_io else []
        )
        assert not client.mutex.locked()

    asyncio.run(exercise())
    split = urllib.parse.urlsplit(urls[0])
    assert (split.scheme, split.netloc, split.path) == (
        "https",
        "api.bybit.com",
        "/v5/market/instruments-info",
    )
    assert urllib.parse.parse_qs(split.query) == {
        "category": ["linear"],
        "status": ["Trading"],
        "limit": ["1000"],
        "cursor": ["cursor with space"],
    }


def test_run_stop_closes_both_transports_and_keeps_actual_durable_payloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    room(monkeypatch)

    async def exercise() -> None:
        journal = shared.Journal(tmp_path)
        stored = asyncio.Event()
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        seen: set[str] = set()
        closed = 0

        class ObservedWriter:
            def publish(self, area: str, batch: list[dict[str, Any]]) -> int:
                result = journal.publish(area, batch)
                for row in batch:
                    if row["kind"] == "liquidations":
                        seen.add(area)
                if seen == {"liquidations/bybit/linear", "liquidations/okx/all"}:
                    loop.call_soon_threadsafe(stored.set)
                return result

        class HTTP:
            async def get(self, category: str, cursor: str) -> object:
                assert (category, cursor) == ("linear", "")
                return catalogue(category, ["BTCUSDT"])

        async def peer(ws: ServerConnection) -> None:
            nonlocal closed
            try:
                request = json.loads(await ws.recv())
                if isinstance(request["args"][0], str):
                    symbol = request["args"][0].split(".", 1)[1]
                    await ws.send(
                        json.dumps({"req_id": "liquidations", "op": "subscribe", "success": True})
                    )
                    await ws.send(json.dumps(bybit_frame(symbol)))
                else:
                    for product in ("SWAP", "FUTURES", "MARGIN", "OPTION"):
                        await ws.send(
                            json.dumps(
                                {
                                    "event": "subscribe",
                                    "arg": {"channel": "liquidation-orders", "instType": product},
                                }
                            )
                        )
                    await ws.send(json.dumps(okx_frame()))
                await ws.wait_closed()
            finally:
                closed += 1

        async with websockets.serve(peer, "127.0.0.1", 0) as server:
            task = asyncio.create_task(
                liquidation.run(
                    ObservedWriter(), clock(), stop, HTTP(), connector=connector(server)
                )
            )
            try:
                await asyncio.wait_for(stored.wait(), WAIT_S)
                stop.set()
                await asyncio.wait_for(task, WAIT_S)
            finally:
                stop.set()
                await cancel(task)
        assert closed == 2
        assert len([row for row in rows(tmp_path) if row["kind"] == "liquidations"]) == 2

    asyncio.run(exercise())


def test_real_flock_rejects_duplicate_recorder_without_claiming_other_workers(
    tmp_path: Path,
) -> None:
    shared.Journal(tmp_path)
    with liquidation.lock(tmp_path), pytest.raises(BlockingIOError), liquidation.lock(tmp_path):
        pytest.fail("duplicate liquidation owner admitted")
    with liquidation.lock(tmp_path):
        assert (tmp_path / ".liquidations.lock").is_file()
    assert not (tmp_path / ".live.lock").exists()
    assert not (tmp_path / ".deribit-options.lock").exists()


def test_isolated_installed_cli_loads_actual_sibling_and_owns_durable_output_until_stop(
    tmp_path: Path,
) -> None:
    installed = tmp_path / "installed"
    installed.mkdir()
    for module in (liquidation, shared):
        module_file = module.__file__
        assert module_file is not None
        shutil.copyfile(module_file, installed / Path(module_file).name)
    root = tmp_path / "new-parent" / "capture"
    program = r"""
import importlib.util,os,sys
from pathlib import Path
from types import SimpleNamespace
import websockets
spec=importlib.util.spec_from_file_location('installed_liquidations',sys.argv[1])
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)
os.statvfs=lambda _path:SimpleNamespace(f_bavail=800*10**9,f_blocks=1000*10**9,f_frsize=1)
real_run=module.run
socket_url=sys.argv[3]
async def observed_run(writer,clock,stop,http):
    seen=set()
    class ObservedWriter:
        def publish(self,area,rows):
            count=writer.publish(area,rows)
            if any(row['kind']=='liquidations' for row in rows):
                seen.add(area)
            if len(seen)==2:
                os.write(1,b'durable\n')
            return count
    class HTTP:
        async def get(self,category,cursor):
            assert (category,cursor)==('linear','')
            return {'retCode':0,'result':{'category':category,'nextPageCursor':'',
                'list':[{'symbol':'BTCUSDT','status':'Trading','contractType':'LinearPerpetual'}]}}
    def connector(subscription):
        return websockets.connect(socket_url)
    await real_run(ObservedWriter(),clock,stop,HTTP(),connector=connector)
module.run=observed_run
sys.argv=[sys.argv[1],'--root',sys.argv[2]]
raise SystemExit(module.main())
"""
    compile(program, "installed-liquidation-fixture", "exec")

    async def exercise() -> None:
        async def peer(ws: ServerConnection) -> None:
            request = json.loads(await ws.recv())
            if isinstance(request["args"][0], str):
                symbol = request["args"][0].split(".", 1)[1]
                await ws.send(
                    json.dumps({"req_id": "liquidations", "op": "subscribe", "success": True})
                )
                await ws.send(json.dumps(bybit_frame(symbol)))
            else:
                for product in ("SWAP", "FUTURES", "MARGIN", "OPTION"):
                    await ws.send(
                        json.dumps(
                            {
                                "event": "subscribe",
                                "arg": {"channel": "liquidation-orders", "instType": product},
                            }
                        )
                    )
                await ws.send(json.dumps(okx_frame()))
            await ws.wait_closed()

        async with websockets.serve(peer, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-I",
                "-X",
                "utf8",
                "-c",
                program,
                str(installed / "public_liquidation_recorder.py"),
                str(root),
                f"ws://127.0.0.1:{port}",
                cwd=installed,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
            )
            try:
                assert process.stdout is not None
                assert await asyncio.wait_for(process.stdout.readline(), WAIT_S) == b"durable\n"
                with pytest.raises(BlockingIOError), liquidation.lock(root):
                    pytest.fail("installed recorder did not retain the real liquidation lock")
                assert os.getsid(process.pid) == process.pid
                os.killpg(process.pid, signal.SIGTERM)
                stdout, stderr = await asyncio.wait_for(process.communicate(), WAIT_S)
                assert process.returncode == 0, (stdout, stderr)
            finally:
                try:
                    if process.returncode is None:
                        with contextlib.suppress(ProcessLookupError):
                            os.killpg(process.pid, signal.SIGKILL)
                finally:
                    await asyncio.wait_for(process.communicate(), WAIT_S)
        captured = [row for row in rows(root) if row["kind"] == "liquidations"]
        assert {(row["venue"], row["category"]) for row in captured} == {
            ("bybit", "linear"),
            ("okx", "all"),
        }
        assert all(path.stat().st_mode & 0o077 == 0 for path in root.rglob("*.jsonl.gz"))
        with liquidation.lock(root):
            pass

    asyncio.run(exercise())
