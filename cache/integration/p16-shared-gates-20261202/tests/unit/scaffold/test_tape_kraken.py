"""The kept Kraken logic of the tape recorder, with no network: the trade stream's ready rule,
the per-product trade_snapshot gap rows, the subscription refresh, the live crypto PF_ list and
the shared REST pause. These were the Kraken checks of the deleted --selftest."""

from __future__ import annotations

import ast
import asyncio
import contextlib
import json
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Self

import pytest
import websockets
from deploy.router import tape_recorder as tape

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
T = 1_792_200_000_000
MONO = 5_000.0
SUBSCRIBE_XBT = {"event": "subscribe", "feed": "trade", "product_ids": ["PF_XBTUSD"]}


@dataclass(frozen=True)
class Space:
    f_frsize: int
    f_blocks: int
    f_bavail: int


@pytest.fixture(autouse=True)
def environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tape, "ROOT", tmp_path)
    monkeypatch.setattr(
        tape,
        "GUARD",
        tape.ReserveGuard(statvfs=lambda _path: Space(1, 10**12, 800 * 10**9)),
    )


def read_rows(folder: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for path in sorted(folder.glob("*.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


class Socket:
    """The subscribe side of one Kraken connection: records each (event, product_ids)."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, list[str]]] = []
        self.grew = asyncio.Event()

    async def send(self, text: str, /) -> None:
        message = json.loads(text)
        assert message["feed"] == "trade"
        self.sent.append((message["event"], message["product_ids"]))
        self.grew.set()

    async def until(self, count: int) -> None:
        while len(self.sent) < count:
            self.grew.clear()
            await self.grew.wait()


async def retire(task: asyncio.Task[None]) -> None:
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await asyncio.wait_for(task, WAIT_S)


@pytest.mark.parametrize(
    "message",
    [
        {"feed": "trade", "product_id": "PF_XBTUSD", "time": T},
        {"feed": "trade_snapshot", "product_id": "PF_XBTUSD", "trades": []},
    ],
    ids=["trade", "trade_snapshot"],
)
def test_kraken_ready_closes_a_gap_at_a_trade_or_trade_snapshot(message: object) -> None:
    assert tape.kraken_ready(message)


@pytest.mark.parametrize(
    "message",
    [
        {"event": "info", "version": 1},
        {"event": "subscribed", "feed": "trade", "product_ids": ["PF_XBTUSD"]},
        {"event": "alert", "message": "Bad request"},
        {"feed": "heartbeat"},
        [{"feed": "trade"}],
        "trade",
    ],
    ids=["info", "subscribed", "alert", "heartbeat", "array", "text"],
)
def test_kraken_ready_never_closes_a_gap_at_another_frame(message: object) -> None:
    assert not tape.kraken_ready(message)


def test_trade_snapshot_gap_row_only_when_it_does_not_reach_back_to_the_last_trade() -> None:
    kraken = tape.KrakenTrades()
    trade = {"feed": "trade", "product_id": "PF_XBTUSD", "time": 1000}
    assert kraken.observe(trade, 1) is None

    def snapshot(product: str, times: list[object]) -> dict[str, Any]:
        trades = [{"time": value} for value in times]
        return {"feed": "trade_snapshot", "product_id": product, "trades": trades}

    # The snapshot reaches back to the last recorded trade: no gap.
    assert kraken.observe(snapshot("PF_XBTUSD", [1500, 1000]), 1) is None
    # It starts after the last recorded trade (1500): one gap row for that product.
    assert kraken.observe(snapshot("PF_XBTUSD", [2500, 2000]), 1) == [
        {"product": "PF_XBTUSD", "from": 1500, "to": 2000}
    ]
    # A product without a recorded trade in this run, an empty snapshot and untimed trades: none.
    assert kraken.observe(snapshot("PF_ETHUSD", [9]), 1) is None
    assert kraken.observe(snapshot("PF_XBTUSD", []), 1) is None
    assert kraken.observe(snapshot("PF_XBTUSD", [True, "3000", None]), 1) is None
    assert kraken.last_trade == {"PF_XBTUSD": 2500, "PF_ETHUSD": 9}


def test_subscribe_sends_the_whole_list_then_each_listing_diff_on_the_open_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tape, "KRAKEN_SUBSCRIBE_CHUNK", 2)

    async def scenario() -> list[tuple[str, list[str]]]:
        kraken = tape.KrakenTrades()
        kraken.update({"PF_XBTUSD", "PF_OLDUSD", "PF_ETHUSD"})
        socket = Socket()
        task = asyncio.create_task(kraken.subscribe(socket))
        try:
            await asyncio.wait_for(socket.until(2), WAIT_S)
            unchanged = kraken.changed
            kraken.update({"PF_XBTUSD", "PF_OLDUSD", "PF_ETHUSD"})
            assert kraken.changed is unchanged
            assert not unchanged.is_set()
            kraken.update({"PF_XBTUSD", "PF_ETHUSD", "PF_NEWUSD"})
            await asyncio.wait_for(socket.until(4), WAIT_S)
            kraken.update({"PF_XBTUSD", "PF_ETHUSD", "PF_NEWUSD", "PF_ADDUSD"})
            await asyncio.wait_for(socket.until(5), WAIT_S)
        finally:
            await retire(task)
        return socket.sent

    assert asyncio.run(scenario()) == [
        ("subscribe", ["PF_ETHUSD", "PF_OLDUSD"]),
        ("subscribe", ["PF_XBTUSD"]),
        ("subscribe", ["PF_NEWUSD"]),
        ("unsubscribe", ["PF_OLDUSD"]),
        ("subscribe", ["PF_ADDUSD"]),
    ]


def test_a_failed_subscribe_send_ends_only_the_subscriber() -> None:
    class Closed:
        async def send(self, _text: str, /) -> None:
            raise OSError("connection lost")

    async def scenario() -> None:
        kraken = tape.KrakenTrades()
        kraken.update({"PF_XBTUSD"})
        await asyncio.wait_for(kraken.subscribe(Closed()), WAIT_S)

    asyncio.run(scenario())


class ScriptedRest(tape.KrakenRest):
    def __init__(self, answers: list[dict[str, Any] | None]) -> None:
        super().__init__()
        self.answers = answers
        self.paths: list[str] = []

    async def get(self, path: str) -> dict[str, Any] | None:
        self.paths.append(path)
        return self.answers.pop(0)


def instruments(*rows: dict[str, Any]) -> dict[str, Any]:
    return {"result": "success", "instruments": list(rows)}


def test_instrument_refresh_updates_the_open_subscription(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tape, "time", SimpleNamespace(monotonic=lambda: MONO))
    rest = ScriptedRest(
        [
            instruments(
                {"symbol": "PF_XBTUSD", "category": "Layer 1"},
                {"symbol": "PF_OLDUSD", "category": "DeFi"},
                {"symbol": "PF_AAPLXUSD", "category": "xStocks"},  # TradFi: never subscribed
                {"symbol": "PF_XAUTUSD", "category": "Commodities"},  # tokenized gold
                {"symbol": "PI_XBTUSD", "category": "Layer 1"},
                {"symbol": "PF_GONEUSD", "category": "Meme", "isExpired": True},
            ),
            None,  # a failed or paused read keeps the list and retries in a minute
            instruments(),  # no live PF_ perpetual: the list is kept, never emptied
            instruments(
                {"symbol": "PF_XBTUSD", "category": "Layer 1"},
                {"symbol": "PF_NEWUSD", "category": "AI"},
                {"symbol": "PF_HALTUSD", "category": "DeFi", "tradeable": False},
            ),
        ]
    )
    sends_by_round = [1, 1, 1, 3]

    async def scenario() -> tuple[list[float], list[frozenset[str]], list[tuple[str, list[str]]]]:
        stop = asyncio.Event()
        kraken = tape.KrakenTrades()
        socket = Socket()
        waits: list[float] = []
        lists: list[frozenset[str]] = []

        async def wait_until(_stop: asyncio.Event, deadline: float) -> None:
            waits.append(deadline - MONO)
            await asyncio.wait_for(socket.until(sends_by_round[len(waits) - 1]), WAIT_S)
            lists.append(kraken.symbols)
            if len(waits) == len(sends_by_round):
                stop.set()

        monkeypatch.setattr(tape, "wait_until", wait_until)
        subscriber = asyncio.create_task(kraken.subscribe(socket))
        try:
            await asyncio.wait_for(tape.poll_kraken_instruments(stop, rest, kraken), WAIT_S)
        finally:
            await retire(subscriber)
        return waits, lists, socket.sent

    waits, lists, sent = asyncio.run(scenario())
    refresh, minute = tape.KRAKEN_INSTRUMENTS_EVERY_S, tape.KRAKEN_RETRY_S
    assert waits == [refresh, minute, minute, refresh]
    first, second = frozenset({"PF_XBTUSD", "PF_OLDUSD"}), frozenset({"PF_XBTUSD", "PF_NEWUSD"})
    assert lists == [first, first, first, second]
    assert sent == [
        ("subscribe", ["PF_OLDUSD", "PF_XBTUSD"]),
        ("subscribe", ["PF_NEWUSD"]),
        ("unsubscribe", ["PF_OLDUSD"]),
    ]
    assert rest.paths == ["/instruments"] * 4


def test_live_perpetuals_are_tradeable_unexpired_non_tradfi_pf_names() -> None:
    """Crypto only (decision 1 of DATA-TOOLS-DESIGN-ANSWERS-20261127): TradFi categories (as
    measured on 2026-11-28, /derivatives/api/v3/instruments) and tokenized gold are not recorded;
    the instrument's own tradfi flag is ignored (it was false for xStocks). An unclassified
    category or none is recorded live and reported (LIVE-DESIGN 1: crypto is a category outside
    the TradFi set; a missed live receive time cannot be fetched later)."""
    answer = [
        {"symbol": "PF_XBTUSD", "category": "Layer 1", "tradfi": False},
        {"symbol": "PF_USDCUSD", "category": "Stablecoin"},
        {"symbol": "PF_GONEUSD", "category": "Meme", "isExpired": True},
        {"symbol": "PI_XBTUSD", "category": "Layer 1"},
        {"symbol": "FF_XBTUSD_261225", "category": "Layer 1"},
        {"symbol": "PF_HALTUSD", "category": "DeFi", "tradeable": False},
        {"symbol": "PF_AAPLXUSD", "category": "xStocks", "tradfi": False},
        {"symbol": "PF_EURUSD", "category": "Forex", "tradfi": True},
        {"symbol": "PF_PAXGUSD", "category": "Real-world assets"},  # tokenized gold
        {"symbol": "PF_QBITUSD", "category": "Quantum"},  # a category nobody measured
        {"symbol": "PF_BARECATUSD"},
        {"symbol": 7},
        "PF_TEXTUSD",
    ]
    assert tape.live_perpetuals(answer) == {
        "PF_XBTUSD",
        "PF_USDCUSD",
        "PF_QBITUSD",
        "PF_BARECATUSD",
    }
    assert tape.unclassified_perpetuals(answer) == {"PF_QBITUSD": "Quantum", "PF_BARECATUSD": ""}
    assert tape.live_perpetuals(None) == set()
    assert tape.unclassified_perpetuals(None) == {}
    # Kraken renames its crypto taxonomy: every live contract stays recorded and is reported.
    renamed = [
        {"symbol": "PF_XBTUSD", "category": "Layer-1"},
        {"symbol": "PF_ETHUSD", "category": "Layer-1"},
        {"symbol": "PF_AAPLXUSD", "category": "xStocks"},
    ]
    assert tape.live_perpetuals(renamed) == {"PF_XBTUSD", "PF_ETHUSD"}
    assert set(tape.unclassified_perpetuals(renamed)) == {"PF_XBTUSD", "PF_ETHUSD"}


def test_the_crypto_rule_is_venues_py_rule() -> None:
    """One classification for the history (venues.py) and the live feed (tape_recorder.py): the
    copied constants are equal and kraken_class is AST-identical (the selections differ only for an
    unclassified category: recorded live, planned for history once classified)."""
    from deploy.router import venues  # noqa: PLC0415 -- only this test reads the history tool.

    for name in ("KRAKEN_TRADFI", "TOKENIZED_GOLD", "TOKENIZED_GOLD_RULE", "KRAKEN_CRYPTO"):
        assert getattr(tape, name) == getattr(venues, name), name
    assert tape.KRAKEN_CRYPTO_SEEN == venues.KRAKEN_CRYPTO_SEEN

    def dump(path: Path) -> str:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        (node,) = [
            n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "kraken_class"
        ]
        return ast.dump(node, include_attributes=False)

    assert dump(Path(tape.__file__)) == dump(Path(venues.__file__))


def test_instruments_are_read_every_five_minutes() -> None:
    assert tape.KRAKEN_INSTRUMENTS_EVERY_S == 300.0  # LIVE-DESIGN 3


def test_an_unclassified_category_is_recorded_and_warned_once_per_change(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The unclassified contracts are subscribed; the warning comes when their set changes, not
    on every read, and a failed read neither resets that set nor warns."""
    monkeypatch.setattr(tape, "time", SimpleNamespace(monotonic=lambda: MONO))
    crypto = {"symbol": "PF_XBTUSD", "category": "Layer 1"}
    odd = {"symbol": "PF_QBITUSD", "category": "Quantum"}
    odd2 = {"symbol": "PF_ZETAUSD", "category": "Robotics"}
    rest = ScriptedRest(
        [
            instruments(crypto, odd),  # warns (QBIT)
            None,  # a failed read: nothing reset, nothing warned
            instruments(),  # an empty answer is not applied either: nothing reset, nothing warned
            instruments(crypto, odd),  # same set: no warning
            instruments(crypto, odd2),  # changed set: warns (ZETA)
            instruments(crypto),  # empty set: no warning
        ]
    )
    rounds = len(rest.answers)

    async def scenario() -> list[frozenset[str]]:
        stop = asyncio.Event()
        kraken = tape.KrakenTrades()
        lists: list[frozenset[str]] = []

        async def wait_until(_stop: asyncio.Event, _deadline: float) -> None:
            lists.append(kraken.symbols)
            if len(lists) == rounds:
                stop.set()

        monkeypatch.setattr(tape, "wait_until", wait_until)
        await asyncio.wait_for(tape.poll_kraken_instruments(stop, rest, kraken), WAIT_S)
        return lists

    with caplog.at_level("WARNING", logger=tape.log.name):
        lists = asyncio.run(scenario())
    both, other = frozenset({"PF_XBTUSD", "PF_QBITUSD"}), frozenset({"PF_XBTUSD", "PF_ZETAUSD"})
    assert lists == [both, both, both, both, other, frozenset({"PF_XBTUSD"})]
    warned = [r.getMessage() for r in caplog.records if "unclassified" in r.getMessage()]
    assert len(warned) == 2
    assert "PF_QBITUSD" in warned[0]
    assert "Quantum" in warned[0]
    assert "PF_ZETAUSD" in warned[1]
    assert "Robotics" in warned[1]


class StreamSocket:
    """One scripted Kraken connection: opening moves the clock to `opened`, each message to its
    time and the end to `closed`. The first message waits for the connection's subscribe."""

    def __init__(
        self,
        clock: list[int],
        opened: int,
        messages: list[tuple[int, dict[str, Any]]],
        closed: int,
        stop: asyncio.Event | None = None,
    ) -> None:
        self.clock = clock
        self.opened = opened
        self.messages = messages
        self.closed = closed
        self.stop = stop
        self.sent: list[dict[str, Any]] = []
        self.subscribed = asyncio.Event()

    async def __aenter__(self) -> Self:
        self.clock[0] = self.opened
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    async def send(self, text: str, /) -> None:
        self.sent.append(json.loads(text))
        self.subscribed.set()

    def __aiter__(self) -> AsyncIterator[str]:
        return self.receive()

    async def receive(self) -> AsyncIterator[str]:
        await self.subscribed.wait()
        for at, message in self.messages:
            self.clock[0] = at
            yield json.dumps(message)
        self.clock[0] = self.closed
        if self.stop is not None:
            self.stop.set()


def test_trade_stream_keeps_every_message_and_closes_gaps_at_the_first_trade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = [T]
    info = {"event": "info", "version": 1}
    fill = {"feed": "trade", "product_id": "PF_XBTUSD", "time": T, "uid": "u1"}
    snapshot = {
        "feed": "trade_snapshot",
        "product_id": "PF_XBTUSD",
        "trades": [{"time": T + 8000, "uid": "u3"}, {"time": T + 7000, "uid": "u2"}],
    }
    connected: list[tuple[str, object]] = []
    pauses: list[float] = []
    sockets: list[StreamSocket] = []
    real_sleep = asyncio.sleep

    async def pause(seconds: float) -> None:
        pauses.append(seconds)
        await real_sleep(0.001)

    async def scenario() -> None:
        stop = asyncio.Event()
        sockets.extend(
            [
                StreamSocket(clock, T + 1000, [(T + 1100, info), (T + 1200, fill)], T + 2000),
                StreamSocket(
                    clock, T + 9000, [(T + 9100, info), (T + 9200, snapshot)], T + 9500, stop
                ),
            ]
        )
        scripted = iter(sockets)

        def connect(url: str, **options: object) -> StreamSocket:
            connected.append((url, options.get("ping_interval")))
            return next(scripted)

        kraken = tape.KrakenTrades()
        kraken.update({"PF_XBTUSD"})
        monkeypatch.setattr(websockets, "connect", connect)
        monkeypatch.setattr(asyncio, "sleep", pause)
        await asyncio.wait_for(
            tape.record_stream(
                "trades",
                lambda: tape.KRAKEN_WS,
                stop,
                kraken.subscribe,
                base="kraken",
                options={"ping_interval": tape.KRAKEN_PING_S},
                observe=kraken.observe,
                files_class=tape.BackgroundDayFiles,
                stable_s=tape.KRAKEN_STABLE_S,
                ready=tape.kraken_ready,
            ),
            WAIT_S,
        )

    monkeypatch.setattr(tape, "now_ms", lambda: clock[0])
    try:
        asyncio.run(scenario())
    finally:
        tape.join_gzip_workers(WAIT_S)
    assert connected == [(tape.KRAKEN_WS, tape.KRAKEN_PING_S)] * 2
    assert [socket.sent for socket in sockets] == [[SUBSCRIBE_XBT], [SUBSCRIBE_XBT]]
    assert pauses == [1.0]
    rows = read_rows(tmp_path / "kraken" / "trades")
    assert [(row["rt"], row["m"]) for row in rows] == [
        (T + 1100, info),
        (T + 1200, fill),
        (T + 9100, info),
        (T + 9200, snapshot),
    ]
    # The start gap and the reconnect gap close at the first trade or snapshot, never at the info
    # frame; the snapshot that starts after the last recorded trade adds its product's gap row.
    assert read_rows(tmp_path / "kraken" / "trades-gaps") == [
        {"from": T, "to": T + 1200},
        {"from": T + 2000, "to": T + 9200},
        {"product": "PF_XBTUSD", "from": T, "to": T + 7000},
    ]


@pytest.mark.parametrize(
    ("status", "body", "headers", "pause"),
    [
        (429, "<html>error code: 1015</html>", {"Retry-After": "30"}, 600.0),
        (403, {"result": "error"}, {}, 600.0),
        (200, {"result": "error", "error": "apiLimitExceeded"}, {"retry-after": "1200"}, 1200.0),
        (429, "", {"Retry-After": "999999"}, 3600.0),
    ],
    ids=["cloudflare-1015", "forbidden", "api-limit-retry-after", "retry-after-cap"],
)
def test_a_rate_limit_answer_pauses_all_kraken_rest(
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    body: object,
    headers: dict[str, str],
    pause: float,
) -> None:
    calls: list[str] = []

    def answer(url: str) -> tuple[int, object, dict[str, str]]:
        calls.append(url)
        return status, body, headers

    monkeypatch.setattr(tape, "time", SimpleNamespace(monotonic=lambda: MONO))
    monkeypatch.setattr(tape, "http_get_json", answer)
    rest = tape.KrakenRest()

    async def scenario() -> tuple[object, object]:
        return await rest.get("/tickers"), await rest.get("/instruments")

    assert asyncio.run(scenario()) == (None, None)
    assert calls == [tape.KRAKEN_API + "/tickers"]
    assert rest.paused_until == MONO + pause
