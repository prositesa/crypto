"""Causal public-data recovery, directory durability and owned day-compaction controls."""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import gzip
import json
import os
import urllib.parse
import zlib
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, Any, TextIO

import pytest
from scripts import public_market_recorder as recorder

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Iterator

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
LIVE_JSON = Path(__file__).resolve().parents[3] / "deploy" / "router" / "live.json"
NIGHT = int(dt.datetime(2026, 1, 3, 22, tzinfo=dt.UTC).timestamp() * 1000)
DAY = "2026-01-01"
STAMP = int(dt.datetime(2026, 1, 1, 12, tzinfo=dt.UTC).timestamp() * 1000)
# Each writer catches up to its own durable frontier: the 'ratios' worker on its
# five-minute series (seeded with the cursor it writes today, before a catchup),
# the 'history' worker on a period the 'ratios' worker does not poll.
WRITERS: dict[str, tuple[str, dict[str, Any]]] = {
    "latest": ("5m", {"latest": 3_000_000, "checked_ms": 1}),
    "history": ("1H", {"latest": 3_000_000, "before": 0, "complete": True}),
}


def _room(monkeypatch: pytest.MonkeyPatch) -> None:
    class Space:
        f_bavail = 800 * 10**9
        f_blocks = 1000 * 10**9
        f_frsize = 1

    monkeypatch.setattr(os, "statvfs", lambda _root: Space())
    monkeypatch.setattr(recorder, "now_ms", lambda: NIGHT)


def _rows(root: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for path in sorted(root.rglob("*.jsonl.gz"))
        for line in gzip.decompress(path.read_bytes()).splitlines()
    ]


class Pages:
    def __init__(self, first: int = 10, last: int = 1510) -> None:
        self.stamps = [number * 300_000 for number in range(first, last + 1)]
        self.before: list[int | None] = []

    async def get(self, venue: str, path: str, params: dict[str, str] | None = None) -> object:
        assert venue == "okx"
        assert path.endswith("long-short-account-ratio")
        assert params is not None
        end = int(params["end"]) if "end" in params else None
        self.before.append(end)
        stamps = [stamp for stamp in self.stamps if end is None or stamp <= end]
        return {"data": [[str(stamp), "0.5027000001"] for stamp in reversed(stamps[-500:])]}


class RefusingPages(Pages):
    """The real OKX answer outside its served window: 50030 'Illegal time range', no page
    (measured on the router 2026-11-28)."""

    async def get(self, venue: str, path: str, params: dict[str, str] | None = None) -> object:
        assert params is not None
        if "end" in params and int(params["end"]) < self.stamps[0]:
            self.before.append(int(params["end"]))
            raise recorder.PublicRefusalError("50030", "Illegal time range")
        return await super().get(venue, path, params)


def _spec(writer: str) -> recorder.Ratio:
    return recorder.Ratio("okx", "BTC", "long_short", WRITERS[writer][0])


def _seed(root: Path, writer: str) -> Path:
    area = _spec(writer).area
    recorder.Journal(root).publish(area, [{"ts": 3_000_000, "data": ["3000000", "0.50"]}])
    cursor = root / "progress" / writer / (area + ".json")
    recorder.publish_bytes(cursor, recorder.canonical(WRITERS[writer][1]))
    return cursor


def _catch_up(root: Path, peer: Pages, writer: str) -> None:
    asyncio.run(
        recorder._record_ratio(
            recorder.Journal(root), peer, _spec(writer), history=writer == "history"
        )
    )


@pytest.mark.parametrize("writer", sorted(WRITERS))
def test_downtime_larger_than_three_pages_walks_to_durable_frontier(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    writer: str,
) -> None:
    _room(monkeypatch)
    cursor = _seed(tmp_path, writer)
    peer = Pages()
    _catch_up(tmp_path, peer, writer)
    state = json.loads(cursor.read_bytes())
    assert len(peer.before) == 4
    assert peer.before[0] is None
    assert all(
        after is not None and (before is None or after < before)
        for before, after in zip(peer.before, peer.before[1:], strict=False)
    )
    assert state["complete"] is True
    assert state["latest"] == peer.stamps[-1]
    assert "catchup" not in state
    assert "gaps" not in state
    assert {row["ts"] for row in _rows(tmp_path / _spec(writer).area)} == set(peer.stamps)


@pytest.mark.parametrize("writer", sorted(WRITERS))
@pytest.mark.parametrize("stop", ["before_cursor", "after_cursor", "second_cursor"])
def test_interrupted_catchup_keeps_frontier_and_resumes_actual_saved_page(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stop: str,
    writer: str,
) -> None:
    _room(monkeypatch)
    cursor = _seed(tmp_path, writer)
    real = recorder.publish_bytes
    writes = 0

    def interrupted(path: Path, body: bytes, *, replace: bool = False) -> None:
        nonlocal writes
        if path == cursor:
            writes += 1
            if stop == "before_cursor":
                raise OSError("controlled stop before cursor publication")
        real(path, body, replace=replace)
        if path == cursor and writes == (2 if stop == "second_cursor" else 1):
            raise OSError("controlled stop after durable cursor publication")

    with monkeypatch.context() as patch:
        patch.setattr(recorder, "publish_bytes", interrupted)
        with pytest.raises(OSError, match="controlled stop"):
            _catch_up(tmp_path, Pages(), writer)
    saved = json.loads(cursor.read_bytes())
    assert saved["latest"] == 3_000_000
    if stop == "before_cursor":
        # The seeded cursor is untouched: no catchup and its original completion.
        assert saved == WRITERS[writer][1]
        assert "catchup" not in saved
    else:
        assert saved["complete"] is False
        assert saved["catchup"]["frontier"] == 3_000_000
    peer = Pages(last=1710)
    _catch_up(tmp_path, peer, writer)
    if stop != "before_cursor":
        assert peer.before[0] == saved["catchup"]["before"]
        assert json.loads(cursor.read_bytes())["latest"] == 1510 * 300_000
        _catch_up(tmp_path, peer, writer)
    state = json.loads(cursor.read_bytes())
    assert state["complete"] is True
    assert state["latest"] == peer.stamps[-1]
    assert {row["ts"] for row in _rows(tmp_path / _spec(writer).area)} == set(peer.stamps)


def test_retention_exhaustion_never_claims_an_unbridged_history_gap_complete(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    cursor = _seed(tmp_path, "history")
    with pytest.raises(ValueError, match="did not reach durable frontier"):
        _catch_up(tmp_path, Pages(first=500), "history")
    saved = json.loads(cursor.read_bytes())
    assert saved["latest"] == 3_000_000
    assert saved["complete"] is False
    assert saved["gap"] == "durable_frontier_not_available"
    assert saved["catchup"]["before"] == 500 * 300_000 - 1


def test_retention_exhaustion_keeps_the_missing_five_minute_range_and_keeps_recording(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    cursor = _seed(tmp_path, "latest")
    with pytest.raises(ValueError, match="did not reach durable frontier"):
        _catch_up(tmp_path, Pages(first=500), "latest")
    saved = json.loads(cursor.read_bytes())
    missing = [{"after_ms": 3_000_000, "before_ms": 500 * 300_000}]
    assert saved["latest"] == 1510 * 300_000
    assert saved["complete"] is False
    assert saved["gap"] == "durable_frontier_not_available"
    assert saved["gaps"] == missing
    assert "catchup" not in saved
    # The next poll records the newer rows in one request and keeps the missing range.
    peer = Pages(first=500, last=1520)
    _catch_up(tmp_path, peer, "latest")
    state = json.loads(cursor.read_bytes())
    assert peer.before == [None]
    assert state["complete"] is True
    assert state["latest"] == 1520 * 300_000
    assert state["gaps"] == missing
    assert "gap" not in state
    assert {row["ts"] for row in _rows(tmp_path / _spec("latest").area)} == {
        3_000_000,
        *peer.stamps,
    }


def test_directory_links_are_durable_parent_first_before_file_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, Path]] = []
    mkdir, sync, link = Path.mkdir, recorder.fsync_directory, os.link
    target = tmp_path / "one/two/day/progress.json"

    def created(path: Path, *args: Any, **kwargs: Any) -> None:
        mkdir(path, *args, **kwargs)
        events.append(("mkdir", path))

    def synced(path: Path) -> None:
        sync(path)
        events.append(("sync", path))

    def linked(source: Path, destination: Path) -> None:
        link(source, destination)
        events.append(("link", destination))

    monkeypatch.setattr(Path, "mkdir", created)
    monkeypatch.setattr(recorder, "fsync_directory", synced)
    monkeypatch.setattr(os, "link", linked)
    recorder.publish_bytes(target, b"durable bytes")
    for parent, child in (
        (tmp_path, tmp_path / "one"),
        (tmp_path / "one", tmp_path / "one/two"),
        (tmp_path / "one/two", target.parent),
    ):
        made = events.index(("mkdir", child))
        synced_link = events.index(("sync", parent), made)
        assert made < synced_link < events.index(("link", target))
        if child != target.parent:
            next_child = tmp_path / "one/two" if child == tmp_path / "one" else target.parent
            assert synced_link < events.index(("mkdir", next_child))
    assert events[-1] == ("sync", target.parent)
    assert target.read_bytes() == b"durable bytes"


def test_failed_new_parent_link_fsync_is_retried_before_cursor_file_exists(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "one/two/day/progress.json"
    real = recorder.fsync_directory
    failed = False
    retried: list[Path] = []

    def sync(path: Path) -> None:
        nonlocal failed
        if path == tmp_path / "one" and not failed:
            failed = True
            raise OSError("controlled parent link fsync failure")
        real(path)
        retried.append(path)

    monkeypatch.setattr(recorder, "fsync_directory", sync)
    with pytest.raises(OSError, match="parent link fsync failure"):
        recorder.publish_bytes(target, b"cursor")
    assert (tmp_path / "one/two").is_dir()
    assert not target.exists()
    assert not list(tmp_path.rglob(".publish-*"))
    recorder.publish_bytes(target, b"cursor")
    assert tmp_path / "one" in retried
    assert target.read_bytes() == b"cursor"


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        "bad",
        [None],
        [[]],
        [{"T": 1, "s": "BTCUSDT", "S": "Buy", "v": "1", "p": "100", "i": "valid"}, []],
    ],
)
def test_malformed_bybit_arrays_never_partially_consume_a_frame(data: object) -> None:
    buckets = recorder.TakerBuckets()
    with pytest.raises((TypeError, KeyError)):
        buckets.observe({"data": data})
    assert not buckets.ids
    assert not buckets.buckets


def _seed_day(root: Path) -> tuple[Path, list[Path], bytes]:
    journal = recorder.Journal(root)
    for index in range(3):
        journal.publish(
            "trades/binance", [{"ts": STAMP + index, "data": {"e": "aggTrade", "a": index}}]
        )
    folder = root / "trades/binance" / DAY
    paths = sorted(folder.glob("*.jsonl.gz"))
    return folder, paths, b"".join(gzip.decompress(path.read_bytes()) for path in paths)


def test_closed_stream_day_compacts_exact_members_and_leaves_other_data_alone(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    folder, chunks, expected = _seed_day(tmp_path)
    other = tmp_path / "ratios/okx/taker/BTC/5m/external.txt"
    other.parent.mkdir(parents=True)
    other.write_bytes(b"other writer")
    external = folder / "manual.gz"
    external.write_bytes(b"external bytes")
    assert recorder.compact_stream_day(tmp_path, DAY) == len(chunks)
    sealed = folder / "sealed.jsonl.gz"
    assert gzip.decompress(sealed.read_bytes()) == expected
    assert not any(path.exists() for path in chunks)
    assert other.read_bytes() == b"other writer"
    assert external.read_bytes() == b"external bytes"
    assert recorder.compact_stream_day(tmp_path, DAY) == 0
    assert len(list(folder.glob("*.jsonl.gz"))) == 1


def test_compaction_directory_failure_retains_chunks_and_restart_reuses_verified_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    folder, chunks, expected = _seed_day(tmp_path)
    real = recorder.fsync_directory

    def refused(path: Path) -> None:
        if path == folder:
            raise OSError("controlled sealed directory fsync failure")
        real(path)

    with monkeypatch.context() as patch:
        patch.setattr(recorder, "fsync_directory", refused)
        with pytest.raises(OSError, match="sealed directory fsync failure"):
            recorder.compact_stream_day(tmp_path, DAY)
    assert all(path.exists() for path in chunks)
    sealed = folder / "sealed.jsonl.gz"
    first = sealed.read_bytes()
    assert gzip.decompress(first) == expected
    assert recorder.compact_stream_day(tmp_path, DAY) == len(chunks)
    assert sealed.read_bytes() == first
    assert not any(path.exists() for path in chunks)


def test_interrupted_retirement_is_idempotent_and_preserves_every_original_record(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    folder, chunks, expected = _seed_day(tmp_path)
    unlink = Path.unlink
    stopped = False

    def interrupted(path: Path, *args: Any, **kwargs: Any) -> None:
        nonlocal stopped
        unlink(path, *args, **kwargs)
        if path in chunks and not stopped:
            stopped = True
            raise OSError("controlled stop after one chunk retirement")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", interrupted)
        with pytest.raises(OSError, match="after one chunk retirement"):
            recorder.compact_stream_day(tmp_path, DAY)
    sealed = folder / "sealed.jsonl.gz"
    first = sealed.read_bytes()
    assert gzip.decompress(first) == expected
    assert sum(path.exists() for path in chunks) == len(chunks) - 1
    assert recorder.compact_stream_day(tmp_path, DAY) == len(chunks) - 1
    assert sealed.read_bytes() == first


def test_new_chunk_arriving_during_seal_is_retained_then_merged_without_duplicates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    folder, chunks, expected = _seed_day(tmp_path)
    sync = recorder.fsync_directory
    added = False

    def arrive(path: Path) -> None:
        nonlocal added
        sync(path)
        if path == folder and (folder / "sealed.jsonl.gz").exists() and not added:
            added = True
            recorder.Journal(tmp_path).publish(
                "trades/binance", [{"ts": STAMP + 10, "data": {"a": 99}}]
            )

    with monkeypatch.context() as patch:
        patch.setattr(recorder, "fsync_directory", arrive)
        assert recorder.compact_stream_day(tmp_path, DAY) == len(chunks)
    remaining = recorder.stream_chunks(folder)
    assert len(remaining) == 1
    assert added
    assert gzip.decompress((folder / "sealed.jsonl.gz").read_bytes()) == expected
    new = gzip.decompress(remaining[0].read_bytes())
    assert recorder.compact_stream_day(tmp_path, DAY) == 1
    assert gzip.decompress((folder / "sealed.jsonl.gz").read_bytes()) == expected + new


def test_compaction_crc_failure_keeps_all_original_inputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    folder, chunks, _expected = _seed_day(tmp_path)
    original = chunks[0].read_bytes()
    chunks[0].write_bytes(original[:-1])
    before = {path: path.read_bytes() for path in chunks}
    with pytest.raises((ValueError, zlib.error)):
        recorder.compact_stream_day(tmp_path, DAY)
    assert {path: path.read_bytes() for path in chunks} == before
    assert not (folder / "sealed.jsonl.gz").exists()
    assert not list(folder.glob(".compact-*"))


def test_compactor_has_one_physical_job_and_joins_it_despite_observer_cancellation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    _seed_day(tmp_path)
    started, release, exited = Event(), Event(), Event()
    real = recorder.compact_stream_day
    calls: list[str] = []

    def held(root: Path, day: str, venue: str = "binance") -> int:
        calls.append(day)
        started.set()
        try:
            if not release.wait(WAIT_S):
                raise TimeoutError("functional compaction release was not signalled")
            return real(root, day, venue)
        finally:
            exited.set()

    monkeypatch.setattr(recorder, "compact_stream_day", held)

    async def scenario() -> None:
        compactor = recorder.StreamCompactor(tmp_path)
        try:
            with recorder.take_lock(tmp_path, "live"):
                compactor.schedule({DAY})
                assert await asyncio.to_thread(started.wait, WAIT_S)
                compactor.schedule({DAY})
                assert calls == [DAY]
                closing = asyncio.create_task(compactor.close())
                await asyncio.sleep(0.001)
                closing.cancel()
                await asyncio.sleep(0.001)
                assert not closing.done()
                assert not exited.is_set()
                with pytest.raises(BlockingIOError):
                    recorder.take_lock(tmp_path, "live")
                release.set()
                await asyncio.wait_for(closing, WAIT_S)
                assert exited.is_set()
        finally:
            release.set()
            await compactor.close()
        with recorder.take_lock(tmp_path, "live") as unlocked:
            assert not unlocked.closed

    asyncio.run(scenario())


# The combined live (.live.lock) and a 'live --venue' worker (.live-<venue>.lock) alike.
@pytest.mark.parametrize("venue", [None, "binance"])
def test_main_failure_drains_actual_default_writer_before_mode_lock_release(  # noqa: PLR0915 -- One actual executor failure and lock lifetime control.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    venue: str | None,
) -> None:
    _room(monkeypatch)
    loop = asyncio.SelectorEventLoop()
    release, exited = Event(), Event()
    ready = asyncio.Event()
    real_lock = recorder.take_lock
    real_shutdown = loop.shutdown_default_executor
    root = tmp_path / "recording"
    lock = "live" if venue is None else f"live-{venue}"
    inventory = tmp_path / "inventory.json"
    inventory.write_bytes(
        recorder.canonical({"schema": 1, "symbols": [f"C{i}USDT" for i in range(50)]})
    )
    argv = ["public-market", "live", "--root", str(root), "--inventory", str(inventory)]
    if venue is not None:
        argv += ["--venue", venue, "--config", str(LIVE_JSON)]

    def writer() -> None:
        loop.call_soon_threadsafe(ready.set)
        try:
            if not release.wait(WAIT_S):
                raise TimeoutError("functional writer release was not signalled")
        finally:
            exited.set()

    async def failed(*_args: object) -> None:
        work = asyncio.create_task(asyncio.to_thread(writer))
        await ready.wait()
        work.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await work
        raise OSError("controlled live mode failure")

    @contextlib.contextmanager
    def tracked_lock(path: Path, name: str) -> Iterator[TextIO]:
        with real_lock(path, name) as handle:
            try:
                yield handle
            finally:
                reaped = exited.is_set()
                release.set()
                assert reaped, "mode lock released with actual writer still alive"

    async def shutdown() -> None:
        with pytest.raises(BlockingIOError):
            real_lock(root, lock)
        # A venue worker's shared .live.lock still refuses the combined live here.
        with pytest.raises(BlockingIOError):
            real_lock(root, "live")
        assert not exited.is_set()
        release.set()
        await real_shutdown()
        assert exited.is_set()

    monkeypatch.setattr(recorder, "live" if venue is None else "live_worker", failed)
    monkeypatch.setattr(recorder, "take_lock", tracked_lock)
    monkeypatch.setattr(asyncio, "SelectorEventLoop", lambda: loop)
    monkeypatch.setattr(loop, "add_signal_handler", lambda *_args: None)
    monkeypatch.setattr(loop, "shutdown_default_executor", shutdown)
    monkeypatch.setattr("sys.argv", argv)
    try:
        with pytest.raises(OSError, match="controlled live mode failure"):
            recorder.main()
    finally:
        release.set()
        if not loop.is_closed():
            loop.close()
    assert exited.is_set()
    assert {path.name for path in root.iterdir()} == {f".{lock}.lock", ".live.lock"}
    with real_lock(root, "live") as combined:
        assert not combined.closed
    with real_lock(root, lock) as unlocked:
        assert not unlocked.closed


class CataloguePeer:
    """Actual loopback HTTP responses behind the public-GET test boundary."""

    def __init__(self, *, retain: bool = False) -> None:
        self.port = 0
        self.catalogues = 0
        self.metrics = 0
        self.retain = retain
        self.resumed = Event()

    async def respond(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = (await reader.readline()).decode().split()[1]
            await reader.readuntil(b"\r\n\r\n")
            venue, endpoint = line.split("/", 2)[1:]
            status = 200
            value: object
            if endpoint.startswith("v5/market/instruments-info"):
                self.catalogues += 1
                if not self.retain or self.catalogues > 1:
                    status, value = 429, {"error": "controlled transient catalogue refusal"}
                else:
                    value = {
                        "result": {
                            "list": [
                                {
                                    "symbol": "BTCUSDT",
                                    "status": "Trading",
                                    "contractType": "LinearPerpetual",
                                    "quoteCoin": "USDT",
                                }
                            ]
                        }
                    }
            elif "support-coin" in endpoint:
                value = {"data": {"contract": ["BTC"]}}
            elif venue == "bybit":
                self.metrics += 1
                # A newest page holds the earlier rows too, so it reaches the frontier.
                value = {
                    "result": {
                        "list": [
                            {
                                "timestamp": str(STAMP + number),
                                "buyRatio": "0.51",
                                "sellRatio": "0.49",
                            }
                            for number in range(self.metrics, 0, -1)
                        ]
                    }
                }
            elif "taker-volume" in endpoint:
                value = {"data": [[str(STAMP), "0.51", "0.49"]]}
            else:
                value = {"data": [[str(STAMP), "1.25"]]}
            body = json.dumps(value).encode()
            writer.write(
                (
                    f"HTTP/1.1 {status} Test\r\nContent-Length: {len(body)}\r\n"
                    "Connection: close\r\n\r\n"
                ).encode()
                + body
            )
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    async def get(self, venue: str, path: str, params: dict[str, str] | None = None) -> object:
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            query = "?" + urllib.parse.urlencode(params) if params else ""
            writer.write(f"GET /{venue}{path}{query} HTTP/1.1\r\nHost: loopback\r\n\r\n".encode())
            await writer.drain()
            status = int((await reader.readline()).split()[1])
            await reader.readuntil(b"\r\n\r\n")
            body = await reader.read()
            if status != 200:
                raise OSError(f"actual HTTP catalogue refusal {status}")
            value: object = json.loads(body)
            return value
        finally:
            writer.close()
            await writer.wait_closed()


def test_catalogue_http_refusal_is_bounded_and_does_not_block_other_venue(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    peer = CataloguePeer()
    sleep = asyncio.sleep

    async def functional_sleep(_seconds: float) -> None:
        await sleep(0.001)

    async def scenario() -> None:
        server = await asyncio.start_server(peer.respond, "127.0.0.1", 0)
        async with server:
            peer.port = server.sockets[0].getsockname()[1]
            monkeypatch.setattr(recorder, "PublicHTTP", lambda: peer)
            monkeypatch.setattr(asyncio, "sleep", functional_sleep)
            with pytest.raises(RuntimeError, match="1 public ratio jobs failed"):
                await asyncio.wait_for(recorder.ratios(tmp_path, once=True, history=False), WAIT_S)

    asyncio.run(scenario())
    assert peer.catalogues == recorder.CATALOGUE_ATTEMPTS
    for metric in ("long_short", "taker"):
        area = f"ratios/okx/{metric}/BTC/5m"
        assert _rows(tmp_path / area)[0]["ts"] == STAMP
        assert (
            json.loads((tmp_path / "progress/latest" / (area + ".json")).read_bytes())["latest"]
            == STAMP
        )
    assert not (tmp_path / "progress/latest/ratios/bybit").exists()


def test_catalogue_refresh_failure_retains_last_validated_scope_and_keeps_recording(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    peer = CataloguePeer(retain=True)
    sleep, publish = asyncio.sleep, recorder.publish_bytes

    async def functional_sleep(_seconds: float) -> None:
        await sleep(0.001)

    def published(path: Path, body: bytes, *, replace: bool = False) -> None:
        publish(path, body, replace=replace)
        if (
            "progress/latest/ratios/bybit" in path.as_posix()
            and json.loads(body)["latest"] >= STAMP + 2
        ):
            peer.resumed.set()

    async def scenario() -> None:
        server = await asyncio.start_server(peer.respond, "127.0.0.1", 0)
        async with server:
            peer.port = server.sockets[0].getsockname()[1]
            monkeypatch.setattr(recorder, "PublicHTTP", lambda: peer)
            monkeypatch.setattr(asyncio, "sleep", functional_sleep)
            monkeypatch.setattr(recorder, "publish_bytes", published)
            task = asyncio.create_task(recorder.ratios(tmp_path, once=False, history=False))
            try:
                assert await asyncio.wait_for(asyncio.to_thread(peer.resumed.wait, WAIT_S), WAIT_S)
            finally:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    asyncio.run(scenario())
    assert peer.catalogues >= recorder.CATALOGUE_ATTEMPTS + 1
    assert peer.metrics >= 2
    state = tmp_path / "progress/latest/ratios/bybit/long_short/BTCUSDT/5min.json"
    assert json.loads(state.read_bytes())["latest"] >= STAMP + 2
    assert {row["ts"] for row in _rows(tmp_path / "ratios/bybit")} >= {STAMP + 1, STAMP + 2}


def test_compaction_crc_readback_bounds_highly_compressible_member_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    row = {"ts": STAMP, "data": "a" * (recorder.COPY_BLOCK * 3)}
    recorder.Journal(tmp_path).publish("trades/binance", [row])
    assert recorder.compact_stream_day(tmp_path, DAY) == 1
    assert _rows(tmp_path / "trades/binance") == [row]


def test_compaction_refuses_external_symlink_day_or_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    root, external = tmp_path / "owned", tmp_path / "external"
    folder, chunks, _expected = _seed_day(external)
    target = root / "trades/binance"
    target.mkdir(parents=True)
    (target / DAY).symlink_to(folder, target_is_directory=True)
    with pytest.raises(ValueError, match="must not be a symlink"):
        recorder.compact_stream_day(root, DAY)
    assert all(path.exists() for path in chunks)
    artifact = tmp_path / "external.gz"
    artifact.write_bytes(b"external artifact")
    (folder / "sealed.jsonl.gz").symlink_to(artifact)
    with pytest.raises(ValueError, match="artifact must not be a symlink"):
        recorder.compact_stream_day(external, DAY)
    assert artifact.read_bytes() == b"external artifact"
    assert all(path.exists() for path in chunks)


def test_okx_window_refusal_keeps_the_missing_range_and_keeps_recording(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    cursor = _seed(tmp_path, "latest")
    with pytest.raises(ValueError, match="did not reach durable frontier"):
        _catch_up(tmp_path, RefusingPages(first=500), "latest")
    saved = json.loads(cursor.read_bytes())
    missing = [{"after_ms": 3_000_000, "before_ms": 500 * 300_000}]
    assert saved["latest"] == 1510 * 300_000
    assert saved["gaps"] == missing
    assert "catchup" not in saved
    peer = RefusingPages(first=500, last=1520)
    _catch_up(tmp_path, peer, "latest")
    state = json.loads(cursor.read_bytes())
    assert peer.before == [None]
    assert state["complete"] is True
    assert state["latest"] == 1520 * 300_000
    assert state["gaps"] == missing


def test_okx_window_refusal_never_claims_an_unbridged_history_gap_complete(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _room(monkeypatch)
    cursor = _seed(tmp_path, "history")
    with pytest.raises(ValueError, match="did not reach durable frontier"):
        _catch_up(tmp_path, RefusingPages(first=500), "history")
    saved = json.loads(cursor.read_bytes())
    assert saved["latest"] == 3_000_000
    assert saved["complete"] is False
    assert saved["gap"] == "durable_frontier_not_available"
    assert saved["catchup"]["before"] == 500 * 300_000 - 1


@pytest.mark.parametrize("latest_frontier", [True, False])
def test_stuck_five_minute_history_hands_over_at_the_okx_window(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    latest_frontier: bool,
) -> None:
    """The router's stuck OKX 5m history cursors (backfill 'before' and frontier older than
    the 48 h window): the first pass ends the backfill, the next catchup cannot reach the old
    frontier; with a 'ratios' frontier it hands over with the missing range recorded, without
    one it keeps failing loudly as before."""
    _room(monkeypatch)
    monkeypatch.setattr(recorder, "now_ms", lambda: 22 * 3_600_000)
    spec = recorder.Ratio("okx", "BTC", "long_short", "5m")
    journal = recorder.Journal(tmp_path)
    journal.publish(spec.area, [{"ts": 3_000_000, "data": ["3000000", "0.50"]}])
    cursor = tmp_path / "progress/history" / (spec.area + ".json")
    stuck = {"before": 400 * 300_000 - 1, "latest": 3_000_000, "complete": False}
    recorder.publish_bytes(cursor, recorder.canonical(stuck))
    if latest_frontier:
        recorder.publish_bytes(
            tmp_path / "progress/latest" / (spec.area + ".json"),
            recorder.canonical({"latest": 1510 * 300_000, "checked_ms": 1}),
        )
    # Pass 1: the backfill page is outside the window and ends the backfill.
    peer = RefusingPages(first=500)
    asyncio.run(recorder._record_ratio(journal, peer, spec, history=True))
    assert peer.before == [400 * 300_000 - 1]
    ended = json.loads(cursor.read_bytes())
    assert ended["complete"] is True
    assert ended["latest"] == 3_000_000
    # Pass 2: the catchup walks to the window edge and cannot reach the old frontier.
    peer = RefusingPages(first=500)
    missing = [{"after_ms": 3_000_000, "before_ms": 500 * 300_000}]
    if latest_frontier:
        asyncio.run(recorder._record_ratio(journal, peer, spec, history=True))
        state = json.loads(cursor.read_bytes())
        assert state["handed_over"] is True
        assert state["complete"] is False
        assert state["gaps"] == missing
        assert state["latest"] == 1510 * 300_000
        assert "catchup" not in state
        # Later passes leave the series to the 'ratios' worker.
        later = RefusingPages(first=500)
        asyncio.run(recorder._record_ratio(journal, later, spec, history=True))
        assert later.before == []
    else:
        with pytest.raises(ValueError, match="did not reach durable frontier"):
            asyncio.run(recorder._record_ratio(journal, peer, spec, history=True))
        state = json.loads(cursor.read_bytes())
        assert "handed_over" not in state
        assert state["complete"] is False
        assert state["catchup"]["before"] == 500 * 300_000 - 1
        # A fresh catchup without a 'ratios' frontier stores no bridge.
        assert "bridge" not in state["catchup"]
    assert peer.before[0] is None
    assert peer.before[-1] == 500 * 300_000 - 1
    assert {row["ts"] for row in _rows(tmp_path / spec.area)} == {3_000_000, *peer.stamps}


@pytest.mark.parametrize("bridged", [True, False])
def test_resumed_five_minute_catchup_hands_over_only_with_its_proven_bridge(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    bridged: bool,
) -> None:
    """A catchup resumed on a later night hands over at the window only when it started
    fresh while 'ratios' held its frontier (the bridge kept in its pending state); a catchup
    that started before 'ratios' had a frontier keeps failing loudly even after that
    frontier appears, so no range is left to neither worker unrecorded."""
    _room(monkeypatch)
    monkeypatch.setattr(recorder, "now_ms", lambda: 22 * 3_600_000)
    spec = recorder.Ratio("okx", "BTC", "long_short", "5m")
    journal = recorder.Journal(tmp_path)
    cursor = tmp_path / "progress/history" / (spec.area + ".json")
    pending: dict[str, Any] = {
        "frontier": 3_000_000,
        "before": 600 * 300_000 - 1,
        "latest": 1510 * 300_000,
    }
    if bridged:
        pending["bridge"] = True
    recorder.publish_bytes(
        cursor,
        recorder.canonical({"latest": 3_000_000, "complete": False, "catchup": pending}),
    )
    # The 'ratios' frontier exists now in both cases.
    recorder.publish_bytes(
        tmp_path / "progress/latest" / (spec.area + ".json"),
        recorder.canonical({"latest": 1510 * 300_000, "checked_ms": 1}),
    )
    peer = RefusingPages(first=500)
    missing = [{"after_ms": 3_000_000, "before_ms": 500 * 300_000}]
    if bridged:
        asyncio.run(recorder._record_ratio(journal, peer, spec, history=True))
        state = json.loads(cursor.read_bytes())
        assert state["handed_over"] is True
        assert state["gaps"] == missing
        assert "catchup" not in state
    else:
        with pytest.raises(ValueError, match="did not reach durable frontier"):
            asyncio.run(recorder._record_ratio(journal, peer, spec, history=True))
        state = json.loads(cursor.read_bytes())
        assert "handed_over" not in state
        assert "gaps" not in state
        assert state["catchup"]["before"] == 500 * 300_000 - 1
        assert "bridge" not in state["catchup"]
    assert peer.before == [600 * 300_000 - 1, 500 * 300_000 - 1]


@pytest.mark.parametrize("latest_frontier", [True, False])
def test_fresh_catchup_keeps_only_a_proven_bridge_in_the_pending_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    latest_frontier: bool,
) -> None:
    """A fresh catchup cut off by the end of the night keeps its bridge in the pending state
    only when it started while 'ratios' held its frontier. Without that proof, a 'ratios'
    frontier that appears before the next night does not let the resumed catchup hand over."""
    _room(monkeypatch)
    clock = {"now": 22 * 3_600_000}
    monkeypatch.setattr(recorder, "now_ms", lambda: clock["now"])
    spec = recorder.Ratio("okx", "BTC", "long_short", "5m")
    journal = recorder.Journal(tmp_path)
    cursor = tmp_path / "progress/history" / (spec.area + ".json")
    recorder.publish_bytes(
        cursor, recorder.canonical({"latest": 3_000_000, "before": 0, "complete": True})
    )
    latest_cursor = tmp_path / "progress/latest" / (spec.area + ".json")
    if latest_frontier:
        recorder.publish_bytes(
            latest_cursor,
            recorder.canonical({"latest": 1510 * 300_000, "checked_ms": 1}),
        )

    class NightEnds(RefusingPages):
        async def get(self, venue: str, path: str, params: dict[str, str] | None = None) -> object:
            page = await super().get(venue, path, params)
            clock["now"] = 4 * 3_600_000  # 04:00 UTC: the next page waits for the night
            return page

    peer = NightEnds(first=500)
    asyncio.run(recorder._record_ratio(journal, peer, spec, history=True))
    state = json.loads(cursor.read_bytes())
    assert peer.before == [None]
    assert ("bridge" in state["catchup"]) is latest_frontier
    assert state["catchup"].get("bridge", False) is latest_frontier
    assert state["catchup"]["before"] == 1011 * 300_000 - 1
    assert "handed_over" not in state
    if latest_frontier:
        return
    # The 'ratios' frontier appears before the next night; the resumed catchup reaches the
    # window edge and must keep failing loudly instead of handing over.
    recorder.publish_bytes(
        latest_cursor, recorder.canonical({"latest": 1510 * 300_000, "checked_ms": 1})
    )
    clock["now"] = 22 * 3_600_000
    resumed = RefusingPages(first=500)
    with pytest.raises(ValueError, match="did not reach durable frontier"):
        asyncio.run(recorder._record_ratio(journal, resumed, spec, history=True))
    state = json.loads(cursor.read_bytes())
    assert "handed_over" not in state
    assert "gaps" not in state
    assert "bridge" not in state["catchup"]
    assert resumed.before[0] == 1011 * 300_000 - 1
