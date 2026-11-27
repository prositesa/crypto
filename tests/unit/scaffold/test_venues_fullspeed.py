"""Immediate bounded archive passes through real TLS, files and Linux flocks.

The archive root is a real history disk (history_disk) configured by history.json; the
locks live in the config's run dir.
"""

from __future__ import annotations

import fcntl
import io
import json
import os
import sys
import urllib.parse
import zipfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import venues

from tests.support.owned_subprocess import run_owned
from tests.unit.scaffold.test_venues_okx_funding_patch import (
    BEGIN,
    Clock,
    assert_batches,
    assert_funding_files,
)
from tests.unit.scaffold.test_venues_okx_funding_patch import peer as peer  # noqa: PLC0414 -- Re-export the shared pytest fixture explicitly.

if TYPE_CHECKING:
    from collections.abc import Callable
    from http.server import BaseHTTPRequestHandler

    from tests.unit.scaffold.test_venues_okx_funding_patch import HistoryDisk, Peer


IMPORT = """import importlib.util,json,sys
spec=importlib.util.spec_from_file_location('archive_probe',sys.argv[1])
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)
args=[sys.argv[2],'okx'] if sys.argv[2]=='fetch' else ['loop']
print(json.dumps({'code':module.main([*args,'--config',sys.argv[3]])}))
"""
LOCK_PROBE = """import fcntl,sys
with open(sys.argv[1],'a') as descriptor:
    try:
        fcntl.flock(descriptor,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        print('held')
    else:
        print('free')
"""


class EndLoop(BaseException):
    """Finish only at a real, unlocked inter-pass wait."""


def child_main(disk: HistoryDisk, command: str, code: int = 0) -> str:
    """main(command) in a child process; its stdout, with main's exit code checked against code."""
    result = run_owned(
        [sys.executable, "-I", "-c", IMPORT, str(Path(venues.__file__)), command, str(disk.config)]
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout.splitlines()[-1]) == {"code": code}
    return result.stdout


def lock_state(path: Path) -> str:
    result = run_owned([sys.executable, "-I", "-c", LOCK_PROBE, str(path)])
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


class PassClock(Clock):
    def __init__(self, server: Peer, at_poll: Callable[[float, int], None]) -> None:
        super().__init__()
        self.server, self.at_poll = server, at_poll
        self.polls: list[float] = []
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        assert seconds > 0
        self.sleeps.append(seconds)
        if not self.server.work_lock_held():
            self.polls.append(seconds)
            self.at_poll(seconds, len(self.polls))
        super().sleep(seconds)


class RecordingClock(Clock):
    def __init__(self) -> None:
        super().__init__()
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        assert seconds > 0
        self.sleeps.append(seconds)
        super().sleep(seconds)


class SyncPeer:
    """Add genuine sync discovery responses; keep original monthly/file transport."""

    def __init__(self, server: Peer, monkeypatch: pytest.MonkeyPatch) -> None:
        self.server = server
        self.discovery: list[tuple[str, float, int]] = []
        self.universe_failures: list[int] = []
        self.jump_after_universe = 0.0
        original = cast(
            "Callable[[BaseHTTPRequestHandler], None]",
            vars(server.server.RequestHandlerClass)["do_GET"],
        )

        def get(request: BaseHTTPRequestHandler) -> None:
            path = urllib.parse.urlsplit(request.path)
            query = urllib.parse.parse_qs(path.query)
            universe = path.path == "/api/v5/public/instruments"
            daily = path.path == "/api/v5/public/market-data-history" and query.get(
                "dateAggrType"
            ) == ["daily"]
            if not universe and not daily:
                original(request)
                return
            server.lock_observations.append(server.work_lock_held())
            assert query.get("instType") == ["SWAP"]
            status = self.universe_failures.pop(0) if universe and self.universe_failures else 200
            self.discovery.append((path.path, server.clock.mono(), status))
            if universe and self.jump_after_universe:
                server.clock.sleep(self.jump_after_universe)
                self.jump_after_universe = 0.0
            body = json.dumps({"code": "0", "msg": "", "data": []}).encode()
            request.send_response(status)
            request.send_header("Content-Length", str(len(body)))
            request.end_headers()
            request.wfile.write(body)

        monkeypatch.setattr(server.server.RequestHandlerClass, "do_GET", get)
        assert venues.enabled_venues() == ["okx"]  # the config switch (venues.enabled is gone)


def run_loop(server: Peer, monkeypatch: pytest.MonkeyPatch, clock: PassClock) -> None:
    server.clock = clock
    monkeypatch.setattr(venues, "CLOCK", clock)
    with pytest.raises(EndLoop):
        server.main("loop")
    assert not server.work_lock_held()
    assert lock_state(server.run / ".venues-loop.lock") == "free"
    assert not (server.root / ".venues.lock").exists()
    assert not (server.root / ".venues-loop.lock").exists()
    assert not (server.root / "venues.log").exists()


def test_immediate_loop_commits_before_poll_and_reopens_only_damaged_file(
    peer: Peer, monkeypatch: pytest.MonkeyPatch
) -> None:
    transport = SyncPeer(peer, monkeypatch)
    saved: dict[Path, bytes] = {}
    damaged: list[Path] = []
    initial_gets: list[str] = []

    def at_poll(seconds: float, number: int) -> None:
        assert seconds == 3600
        assert_funding_files(peer)
        assert transport.discovery
        assert lock_state(peer.run / ".venues.lock") == "free"
        assert lock_state(peer.run / ".venues-loop.lock") == "held"
        assert (peer.run / ".venues.lock").read_text(encoding="utf-8").strip() == str(os.getpid())
        if number == 1:
            assert_batches(peer)
            # A held loop lock exits 1 like the other tools, so the supervisor backs off instead
            # of respawning every second (PR2 integrated review, contracts 5).
            assert "another venues loop runs" in child_main(peer.disk, "loop", code=1)
            saved.update(
                {path: path.read_bytes() for path in peer.root.glob("okx/funding/*/*.zip")}
            )
            initial_gets.extend(peer.file_gets)
            damaged.append(min(saved))
            damaged[0].write_bytes(b"interrupted stored file")
            return
        assert number == 2
        assert len(peer.listings) == 3
        assert len(peer.file_gets) == len(initial_gets) + 1
        repeated = Counter(peer.file_gets) - Counter(initial_gets)
        assert list(repeated.values()) == [1]
        assert next(iter(repeated)).endswith(damaged[0].name)
        assert all(path.read_bytes() == body for path, body in saved.items())
        raise EndLoop

    clock = PassClock(peer, at_poll)
    run_loop(peer, monkeypatch, clock)
    assert clock.polls == [3600, 3600]


@pytest.mark.parametrize("failure", ["corrupt", "reserve", "budget"])
def test_failed_real_pass_waits_then_recovers_files_without_relisting(
    peer: Peer, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    transport = SyncPeer(peer, monkeypatch)
    free = [800 * 10**9]
    monkeypatch.setattr(
        venues.RESERVE,
        "statvfs",
        lambda _root: SimpleNamespace(f_frsize=1, f_blocks=10**12, f_bavail=free[0]),
    )
    if failure == "corrupt":
        peer.corrupt.add(min(peer.files))
    elif failure == "reserve":
        free[0] = 1
    else:
        transport.jump_after_universe = 20 * 3600 + 1

    def at_poll(seconds: float, number: int) -> None:
        assert lock_state(peer.run / ".venues.lock") == "free"
        if number == 1:
            assert seconds == 900
            assert not venues.complete_mark("okx").exists()
            manifest = venues.read_manifest("okx", "funding")
            assert manifest is not None
            assert len(manifest) == 12
            assert_batches(peer)
            if failure in {"reserve", "budget"}:
                assert peer.file_gets == []
            if failure == "reserve":
                gap = peer.root / "venues-gaps.jsonl"
                assert any(
                    json.loads(line)["reason"] == "disk_reserve"
                    for line in gap.read_text(encoding="utf-8").splitlines()
                )
            peer.corrupt.clear()
            free[0] = 800 * 10**9
            return
        assert number == 2
        assert seconds == 3600
        assert_funding_files(peer)
        assert len(peer.listings) == 3
        assert venues.complete_mark("okx").exists()
        raise EndLoop

    clock = PassClock(peer, at_poll)
    run_loop(peer, monkeypatch, clock)
    assert clock.polls == [900, 3600]


def test_malformed_config_waits_unlocked_without_requests_then_resumes(
    peer: Peer, monkeypatch: pytest.MonkeyPatch
) -> None:
    transport = SyncPeer(peer, monkeypatch)
    seen: list[int] = []

    def at_poll(seconds: float, number: int) -> None:
        assert lock_state(peer.run / ".venues.lock") == "free"
        if number == 1:
            assert seconds == 3600
            assert_funding_files(peer)
            seen.append(len(transport.discovery))
            peer.disk.config.write_bytes(b"\xff")  # the loop reads the config at every pass
            return
        if number == 2:
            assert seconds == 900
            assert len(transport.discovery) == seen[0]  # no request while the config is refused
            peer.disk.write_config()
            return
        assert number == 3
        assert seconds == 3600
        assert len(transport.discovery) > seen[0]
        raise EndLoop

    clock = PassClock(peer, at_poll)
    run_loop(peer, monkeypatch, clock)
    assert clock.polls == [3600, 900, 3600]


def test_server_retry_keeps_request_backoff_before_complete_pass_poll(
    peer: Peer, monkeypatch: pytest.MonkeyPatch
) -> None:
    transport = SyncPeer(peer, monkeypatch)
    transport.universe_failures.append(503)

    def at_poll(seconds: float, number: int) -> None:
        assert number == 1
        assert seconds == 3600
        first, second = transport.discovery[:2]
        assert first[0] == second[0] == "/api/v5/public/instruments"
        assert (first[2], second[2]) == (503, 200)
        assert 10 <= second[1] - first[1] <= 12.5
        assert_funding_files(peer)
        assert_batches(peer)
        raise EndLoop

    run_loop(peer, monkeypatch, PassClock(peer, at_poll))


@pytest.mark.parametrize("configured", [0, 8])
def test_actual_verified_download_has_no_default_byte_debt_but_keeps_explicit_cap(
    peer: Peer, monkeypatch: pytest.MonkeyPatch, configured: int
) -> None:
    peer.disk.cfg["mbit"]["venues"] = configured  # config mbit.venues replaces VENUES_MBIT
    peer.disk.write_config()
    clock = RecordingClock()
    peer.clock = clock
    monkeypatch.setattr(venues, "CLOCK", clock)
    name = min(peer.files).rsplit("/", 1)[-1]
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as zipped:
        zipped.writestr(
            name.removesuffix(".zip") + ".csv",
            "instrument_name,funding_rate,funding_time\n"
            + name.split("-fundingrates", 1)[0]
            + ","
            + "0" * 8_000_000
            + f",{BEGIN + 28_800_000}\n",
        )
    peer.files[min(peer.files)] = archive.getvalue()
    assert peer.main("fetch", "okx") == 0
    assert_funding_files(peer)
    assert_batches(peer)
    # Begin at the first real TLS response. A connection retained by an earlier
    # fixture may first exercise the producer's original reconnect/backoff.
    offset, elapsed = 0, 0.0
    while elapsed < peer.listings[0][1]:
        elapsed += clock.sleeps[offset]
        offset += 1
    assert elapsed == peer.listings[0][1]
    observed = clock.sleeps[offset:]
    if configured == 0:
        assert observed == [1.5, 1.5, *([0.5] * 11)]
    else:
        assert any(seconds not in {0.5, 1.5} for seconds in observed)


def test_actual_competing_fetch_preserves_foreign_open_file_description(
    peer: Peer,
) -> None:
    path = peer.run / ".venues.lock"
    with path.open("a+", encoding="utf-8") as owner:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        owner.write(f"{os.getpid()}\n")
        owner.flush()
        before = path.read_bytes()
        output = child_main(peer.disk, "fetch")
        assert "another venues process runs" in output
        assert path.read_bytes() == before
        assert lock_state(path) == "held"
        assert not peer.listings
        assert not peer.file_gets
    assert lock_state(path) == "free"
    assert peer.main("fetch", "okx") == 0
    assert_funding_files(peer)
