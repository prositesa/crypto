# ruff: noqa: INP001 -- Existing deploy tests are standalone Linux namespace modules.
"""REC1/MIR1: one original-tool SIGKILL/restart each; runtime remains UNRUN.

These are Linux component controls, not whole-container or power-loss evidence.
The original tape stream talks to a real localhost WebSocket. The original mirror
lists/fetches a real localhost HTTP archive under its unchanged filesystem guard.
Only native file writes are intercepted: a genuine prefix reaches the kernel,
then the parent kills the original process through its retained kernel handle.
No replacement recorder, fabricated torn file, receipt or COMPLETE mark is used.
"""

from __future__ import annotations

import asyncio
import contextlib
import gzip
import hashlib
import io
import json
import os
import select
import signal
import socket
import sys
import tempfile
import threading
import traceback
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[3]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.support.owned_subprocess import DescendantOwner, run_owned  # noqa: E402

if TYPE_CHECKING:
    from typing import IO, Self, TextIO

    from websockets.asyncio.server import ServerConnection

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
LM = "2026-09-01T03:00:00.000Z"
KEYS = tuple(
    f"data/futures/um/monthly/klines/{symbol}/1m/{symbol}-1m-2026-09.zip"
    for symbol in ("BTCUSDT", "ETHUSDT")
)
pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="actual Linux pidfd/session custody"
)


def _archive(symbol: str) -> bytes:
    # The second genuine ZIP exceeds a normal download chunk, without changing
    # the tool's chunk size, floor, checksum or publication rules.
    rows = (symbol + ",2026-09-01,1.25\n").encode("ascii")
    with io.BytesIO() as output:
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as zipped:
            entry = zipfile.ZipInfo("data.csv", date_time=(2026, 9, 1, 0, 0, 0))
            zipped.writestr(entry, rows * (20_000 if symbol == "ETHUSDT" else 1))
        return output.getvalue()


def _barrier(endpoint: str, value: dict[str, object]) -> None:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
        peer.settimeout(WAIT_S)
        peer.connect(endpoint)
        peer.sendall(json.dumps(value).encode("utf-8") + b"\n")
        if peer.recv(1):
            raise AssertionError("the selected write prefix was released instead of SIGKILL")
        raise AssertionError("the parent closed the write barrier without SIGKILL")


def _emit(value: dict[str, object]) -> None:
    sys.stdout.write(json.dumps(value) + "\n")
    sys.stdout.flush()


def _command(tool: str, base: Path, phase: str, endpoint: str) -> list[str]:
    # This file is the child program; compile its exact committed input before launch.
    compile(Path(__file__).read_bytes(), str(Path(__file__)), "exec", dont_inherit=True)
    return [sys.executable, "-I", str(Path(__file__).resolve()), tool, str(base), phase, endpoint]


def _kill_once(tool: str, base: Path) -> dict[str, Any]:
    with (
        tempfile.TemporaryDirectory(prefix="p19-archive-") as channel_home,
        socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server,
        contextlib.closing(DescendantOwner()) as owner,
    ):
        endpoint = str(Path(channel_home) / "write.sock")
        server.settimeout(WAIT_S)
        server.bind(endpoint)
        server.listen(1)
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                run_owned, _command(tool, base, "cut", endpoint), timeout_s=WAIT_S, owner=owner
            )
            handles: list[int] = []
            try:
                peer, _address = server.accept()
                with peer:
                    peer.settimeout(WAIT_S)
                    with peer.makefile("rb") as incoming:
                        line = incoming.readline(65_536)
                    assert line.endswith(b"\n")
                    value = json.loads(line)
                    assert isinstance(value, dict)
                    assert value["cut"] == tool
                    # The private broker obtains these from its actual children,
                    # not a PID or session identity claimed in the message.
                    handles = owner.handles()
                    assert len(handles) == 1
                    signal.pidfd_send_signal(handles[0], signal.SIGKILL)
                    assert select.select(handles, [], [], WAIT_S)[0] == handles
                result = future.result(timeout=WAIT_S)
                assert result.returncode == -signal.SIGKILL, result.stdout + result.stderr
                assert not owner.handles()
                return cast("dict[str, Any]", value)
            finally:
                try:
                    owner.stop()  # Also retires an admitted child if a parent assertion failed.
                finally:
                    for descriptor in handles:
                        os.close(descriptor)


def _restart(tool: str, base: Path) -> dict[str, Any]:
    with contextlib.closing(DescendantOwner()) as owner:
        result = run_owned(_command(tool, base, "restart", "unused"), timeout_s=WAIT_S, owner=owner)
        assert result.returncode == 0, result.stdout + result.stderr
        assert not owner.handles()
        value = json.loads(result.stdout)
        assert isinstance(value, dict)
        return cast("dict[str, Any]", value)


def _jsonl_bytes(folder: Path) -> bytes:
    data = b""
    for path in sorted(folder.glob("*.jsonl*")):
        if path.name.endswith(".jsonl.gz"):
            data += gzip.decompress(path.read_bytes())
        elif path.name.endswith(".jsonl"):
            data += path.read_bytes()
    return data


def _jsonl(folder: Path) -> tuple[list[dict[str, Any]], bytes]:
    data = _jsonl_bytes(folder)
    assert data.endswith(b"\n")
    rows = [json.loads(line) for line in data.splitlines()]
    assert all(isinstance(row, dict) for row in rows)
    return rows, data


def _recorder_child(base: Path, phase: str, endpoint: str) -> None:  # noqa: C901 -- One original stream and native prefix chronology.
    import websockets  # noqa: PLC0415 -- The actual child owns the localhost protocol peer.
    from deploy.router import tape_recorder as tape  # noqa: PLC0415

    root = base / "tape"
    root.mkdir(exist_ok=True)
    tape.ROOT = root
    tape.GUARD = tape.ReserveGuard(path_of=lambda: root)
    assert tape.GUARD.allow(force=True), "actual tape reserve refuses this test filesystem"
    lock = tape.take_lock(root / ".lock")
    assert lock is not None
    opened = Path.open
    sync = os.fsync
    synced: dict[tuple[int, int], int] = {}
    data_handle: TextIO | None = None
    acknowledged = False

    def observed_sync(descriptor: int) -> None:
        sync(descriptor)
        info = os.fstat(descriptor)
        synced[(info.st_dev, info.st_ino)] = info.st_size

    class PrefixText:
        def __init__(self, native: TextIO) -> None:
            nonlocal data_handle
            self.native = native
            data_handle = native

        def write(self, text: str) -> int:
            row = json.loads(text)
            if phase == "cut" and row["m"]["seq"] == 2:
                assert acknowledged
                prefix = text[: len(text) // 2]
                assert "\n" not in prefix
                assert self.native.write(prefix) == len(prefix)
                self.native.flush()
                _barrier(endpoint, {"cut": "recorder", "received_ms": row["rt"]})
            return self.native.write(text)

        def flush(self) -> None:
            self.native.flush()

        def fileno(self) -> int:
            return self.native.fileno()

        def close(self) -> None:
            self.native.close()

    def observed_open(path: Path, *args: Any, **kwargs: Any) -> IO[Any]:
        native = cast("IO[Any]", opened(path, *args, **kwargs))
        if args and args[0] == "a" and path.parent == root / "liquidations/fn29":
            return cast("IO[Any]", PrefixText(cast("TextIO", native)))
        return native

    async def scenario() -> None:
        stop = asyncio.Event()

        async def feed(peer: ServerConnection) -> None:
            for sequence in (1, 2) if phase == "cut" else (3,):
                await peer.send(json.dumps({"seq": sequence, "symbol": "BTCUSDT"}))
            await peer.wait_closed()

        def observed(message: object, _size: int) -> None:
            nonlocal acknowledged
            assert isinstance(message, dict)
            if message["seq"] == 1:
                assert data_handle is not None
                info = os.fstat(data_handle.fileno())
                assert info.st_size > 0
                assert synced[(info.st_dev, info.st_ino)] == info.st_size
                acknowledged = True
            if phase == "restart" and message["seq"] == 3:
                stop.set()

        async with websockets.serve(feed, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            await asyncio.wait_for(
                tape.record_stream(
                    "fn29", lambda: f"ws://127.0.0.1:{port}", stop, observe=observed
                ),
                WAIT_S,
            )

    try:
        with patch.object(Path, "open", observed_open), patch("os.fsync", observed_sync):
            asyncio.run(scenario())
    finally:
        lock.close()
    _emit({"tool": "recorder", "phase": phase})


def _mirror_child(base: Path, phase: str, endpoint: str) -> None:  # noqa: C901 -- One original guarded list/fetch with real HTTP and native write prefix.
    from deploy.router import history_move, mirror  # noqa: PLC0415
    from tests.unit.scaffold.test_history_guard import make_disk  # noqa: PLC0415

    if phase == "cut":
        disk = make_disk(base)
        history_move.SRC = str(base / "absent-source")
        assert not Path(history_move.SRC).exists()
        assert history_move.init(disk.cfg, lambda _line: None) == 0
    config = base / "history.json"
    bodies = dict(zip(KEYS, (_archive("BTCUSDT"), _archive("ETHUSDT")), strict=True))
    requests: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: PLR0912 -- Closed localhost listing/catalogue/archive/checksum fixture.
            parsed = urllib.parse.urlsplit(self.path)
            requests.append(self.path)
            if parsed.path == "/list":
                if phase == "restart":
                    self.send_error(500, "an unfinished manifest must not be re-listed")
                    return
                prefix = urllib.parse.parse_qs(parsed.query)["prefix"][0]
                node = ET.Element(
                    "ListBucketResult", xmlns="http://s3.amazonaws.com/doc/2006-03-01/"
                )
                ET.SubElement(node, "IsTruncated").text = "false"
                folders: set[str] = set()
                for key, body in bodies.items():
                    if not key.startswith(prefix):
                        continue
                    tail = key[len(prefix) :]
                    if "/" in tail:
                        folders.add(prefix + tail.split("/", 1)[0] + "/")
                    else:
                        item = ET.SubElement(node, "Contents")
                        for tag, value in (
                            ("Key", key),
                            ("Size", str(len(body))),
                            ("LastModified", LM),
                        ):
                            ET.SubElement(item, tag).text = value
                for folder in sorted(folders):
                    ET.SubElement(ET.SubElement(node, "CommonPrefixes"), "Prefix").text = folder
                body = ET.tostring(node)
            elif parsed.path == "/fapi/v1/exchangeInfo":
                symbols = ["BTCUSDT", "ETHUSDT", *(f"S{i:02}USDT" for i in range(30))]
                body = json.dumps(
                    {
                        "symbols": [
                            {
                                "symbol": name,
                                "status": "TRADING",
                                "contractType": "PERPETUAL",
                                "quoteAsset": "USDT",
                            }
                            for name in symbols
                        ]
                    }
                ).encode("utf-8")
            else:
                key = urllib.parse.unquote(parsed.path.lstrip("/"))
                if key.endswith(".CHECKSUM") and key.removesuffix(".CHECKSUM") in bodies:
                    original = key.removesuffix(".CHECKSUM")
                    body = (
                        hashlib.sha256(bodies[original]).hexdigest()
                        + "  "
                        + original.rsplit("/", 1)[-1]
                        + "\n"
                    ).encode("ascii")
                elif key in bodies:
                    body = bodies[key]
                else:
                    self.send_error(404)
                    return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format: str, *args: object) -> None:
            del args

    opened = Path.open
    root = base / "history/archive"
    pending = root / (KEYS[1] + ".part")

    class PrefixBinary:
        def __init__(self, native: IO[bytes]) -> None:
            self.native = native

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_error: object) -> None:
            self.native.close()

        def write(self, data: bytes) -> int:
            first = root / KEYS[0]
            assert first.read_bytes() == bodies[KEYS[0]]
            assert mirror.read_mark(mirror.mark_of(first)) == (
                hashlib.sha256(bodies[KEYS[0]]).hexdigest(),
                LM,
            )
            prefix = data[: len(data) // 2]
            assert prefix
            assert self.native.write(prefix) == len(prefix)
            self.native.flush()
            _barrier(endpoint, {"cut": "mirror", "partial_bytes": len(prefix)})
            raise AssertionError("the partial archive write returned")

        def flush(self) -> None:
            self.native.flush()

        def fileno(self) -> int:
            return self.native.fileno()

    def observed_open(path: Path, *args: Any, **kwargs: Any) -> IO[Any]:
        native = cast("IO[Any]", opened(path, *args, **kwargs))
        if phase == "cut" and path == pending and args and args[0] == "wb":
            return cast("IO[Any]", PrefixBinary(cast("IO[bytes]", native)))
        return native

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    address = f"http://127.0.0.1:{server.server_port}"
    mirror.GET_URL, mirror.LIST_URL, mirror.FAPI_URL = address + "/", address + "/list", address
    # MIRROR_WORKERS is the original tool's supported startup option. One worker
    # gives this single cut a known first-file/second-file chronology.
    assert mirror.WORKERS == 1
    try:
        if phase == "cut":
            assert mirror.main(["list", "1", "--config", str(config)]) == 0
        with patch.object(Path, "open", observed_open):
            assert mirror.main(["fetch", "1", "--config", str(config)]) == 0
        assert mirror.history_guard(mirror.CFG, need_receipt=True) == ""
    finally:
        server.shutdown()
        worker.join(WAIT_S)
        assert not worker.is_alive()
        server.server_close()
    _emit({"tool": "mirror", "requests": requests})


def test_original_recorder_sigkill_repairs_actual_tail_and_records_restart_gap(
    tmp_path: Path,
) -> None:
    observed = _kill_once("recorder", tmp_path)
    folder = tmp_path / "tape/liquidations/fn29"
    raw = _jsonl_bytes(folder)
    complete, torn = raw.rsplit(b"\n", 1)
    assert complete
    assert torn
    assert not raw.endswith(b"\n")
    before = json.loads(complete)
    assert before["m"] == {"seq": 1, "symbol": "BTCUSDT"}
    assert type(observed["received_ms"]) is int
    _restart("recorder", tmp_path)
    rows, repaired = _jsonl(folder)
    assert [row["m"]["seq"] for row in rows] == [1, 3]
    assert repaired.startswith(complete + b"\n")
    gaps, _data = _jsonl(tmp_path / "tape/liquidations/fn29-gaps")
    assert len(gaps) == 2
    assert gaps[-1] == {"from": before["rt"], "to": rows[-1]["rt"]}
    assert not list((tmp_path / "tape").rglob("*.gz.tmp"))


def test_original_mirror_sigkill_resumes_manifest_without_publishing_partial_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MIRROR_WORKERS", "1")
    observed = _kill_once("mirror", tmp_path)
    root = tmp_path / "history/archive"
    first, second = (root / key for key in KEYS)
    first_bytes, first_mark = first.read_bytes(), first.with_name(first.name + ".ok").read_bytes()
    assert first_bytes == _archive("BTCUSDT")
    assert not second.exists()
    pending = second.with_name(second.name + ".part").read_bytes()
    assert 0 < len(pending) == observed["partial_bytes"] < len(_archive("ETHUSDT"))
    assert pending == _archive("ETHUSDT")[: len(pending)]
    manifest = root / "manifests/stage1.tsv"
    summary = root / "manifests/stage1.summary.json"
    original_manifest, original_summary = manifest.read_bytes(), summary.read_bytes()
    assert json.loads(original_summary)["sha256"] == hashlib.sha256(original_manifest).hexdigest()
    assert not (root / "manifests/stage1.complete").exists()
    result = _restart("mirror", tmp_path)
    assert all(not path.startswith("/list") for path in result["requests"])
    assert "/" + KEYS[0] not in result["requests"]
    assert "/" + KEYS[1] in result["requests"]
    assert manifest.read_bytes() == original_manifest
    assert summary.read_bytes() == original_summary
    assert first.read_bytes() == first_bytes
    assert first.with_name(first.name + ".ok").read_bytes() == first_mark
    for key, symbol in zip(KEYS, ("BTCUSDT", "ETHUSDT"), strict=True):
        path = root / key
        assert path.read_bytes() == _archive(symbol)
        assert (
            path.with_name(path.name + ".ok").read_text(encoding="ascii")
            == hashlib.sha256(path.read_bytes()).hexdigest() + " " + LM + "\n"
        )
        with zipfile.ZipFile(path) as archive:
            assert archive.testzip() is None
    assert b"2 rows" in (root / "manifests/stage1.complete").read_bytes()
    assert not list(root.rglob("*.part"))
    assert not list(root.rglob("*.tmp"))


if __name__ == "__main__":
    try:
        tool, target, phase, endpoint = sys.argv[1:]
        {"recorder": _recorder_child, "mirror": _mirror_child}[tool](Path(target), phase, endpoint)
    except BaseException:  # noqa: BLE001 -- Preserve actual child failure in its owned stderr capture.
        traceback.print_exc()
        raise SystemExit(1) from None
