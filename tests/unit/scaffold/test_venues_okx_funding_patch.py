"""Observed OKX50025 family limit through real TLS, manifests and verified archives.

The peer reproduces the observed five-family acceptance boundary. This does not
claim that OKX's documented maximum is five; the production documentation says ten.
The archive lives on a real history disk on the test filesystem (history_disk: the
guard's positive control, a disk UUID built to match statvfs f_fsid, and a complete
move receipt), configured through history.json like the router.
"""

from __future__ import annotations

import base64
import contextlib
import fcntl
import hashlib
import http.client
import io
import json
import os
import ssl
import threading
import urllib.parse
import zipfile
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import pairwise
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from deploy.router import venues

from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
HIGH = 0x0123456789ABCDEF
MONTH = "2022-01"
BEGIN = 1_640_966_400_000  # 2022-01-01 00:00UTC+8.
FAMILIES = {"BTC-USDT", "ANC-USDT", "ENJ-USDT", "AAPL-USDT"} | {
    f"C{number}-USDT" for number in range(8)
}
CANDLE_KEY = "okx/candles_1m/ALLSWAP/allswap-candlesticks-2022-01-01.zip"
CANDLE_URL = (
    "https://static.okx.com/cdn/okex/traderecords/candlesticks/daily/20220101/"
    "allswap-candlesticks-2022-01-01.zip"
)


def uuid_for(fsid: int) -> str:
    """A disk UUID whose ext4 fsid (low 8 bytes XOR high 8 bytes, little-endian) is fsid."""
    raw = (fsid ^ HIGH).to_bytes(8, "little") + HIGH.to_bytes(8, "little")
    text = raw.hex()
    return f"{text[:8]}-{text[8:12]}-{text[12:16]}-{text[16:20]}-{text[20:]}"


@dataclass
class HistoryDisk:
    """A history disk on the test filesystem: mount, root, run dir and the history.json config."""

    mount: Path
    root: Path
    run: Path
    config: Path
    cfg: dict[str, Any]

    def write_config(self) -> None:
        self.config.write_text(json.dumps(self.cfg), encoding="utf-8")

    def argv(self, *command: str) -> list[str]:
        return [*command, "--config", str(self.config)]


def history_disk(
    tmp_path: Path,
    *,
    enabled: tuple[str, ...] = ("bybit", "okx", "kraken"),
    okx_from: str = "earliest",
) -> HistoryDisk:
    """The guard passes for real: canonical root inside a 0755 mount owned by this uid, a marker
    naming a UUID whose fsid rule equals statvfs(mount).f_fsid, /proc as the separate filesystem,
    and the complete move receipt of item 7."""
    base = tmp_path.resolve()
    mount = base / "history"
    mount.mkdir()
    mount.chmod(0o755)
    root = mount / "archive"
    root.mkdir()
    root.chmod(0o755)
    uuid = uuid_for(os.statvfs(mount).f_fsid)
    (mount / ".trader-history-disk").write_text(uuid + "\n", encoding="utf-8")
    move = root / "manifests" / "move"
    move.mkdir(parents=True)
    # completed_ms 0: the move completed before every period a test lands (growth counters)
    receipt = {"status": "complete", "root": str(root), "disk_uuid": uuid, "completed_ms": 0}
    (move / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    cfg: dict[str, Any] = {
        "schema": 1,
        "root": str(root),
        "run_dir": str(base / "run"),
        "disk": {
            "mount": str(mount),
            "marker": ".trader-history-disk",
            "uuid": uuid,
            "min_bytes": 1,
            "separate_from": ["/proc"],
        },
        "floor": {"share": 0, "extra_bytes": 1000},
        "trades": {venue: {"from": "earliest"} for venue in ("binance", "bybit", "okx", "kraken")},
        "venues": {venue: {"enabled": venue in enabled} for venue in ("bybit", "okx", "kraken")},
        "mbit": {"archive": 0, "venues": 0, "mirror": 0},
        "rolling": {"forecast_days": 60, "growth_window_days": 30, "full_margin_bytes": 20 * 10**9},
    }
    cfg["trades"]["okx"]["from"] = okx_from
    disk = HistoryDisk(mount, root, base / "run", base / "history.json", cfg)
    disk.run.mkdir(mode=0o700)
    disk.write_config()
    return disk


def use_disk(monkeypatch: pytest.MonkeyPatch, disk: HistoryDisk) -> None:
    """The module state main() sets from the config, set for direct calls (restored afterwards)."""
    monkeypatch.setattr(venues, "CFG", disk.cfg)
    monkeypatch.setattr(venues, "ROOT", disk.root)
    monkeypatch.setattr(venues, "RUN_DIR", disk.run)
    monkeypatch.setattr(venues, "GROWTH", None)  # the growth counters of this test's root only


def packed(member: str, body: str) -> bytes:
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member, body)
    return result.getvalue()


class Clock(venues.Clock):
    """Controlled archive time; original Pacer and byte Bucket advance it normally."""

    def __init__(self) -> None:
        self.elapsed = 0.0
        self.lock = threading.Lock()

    def now(self) -> float:
        return 1_795_564_800.0 + self.mono()

    def mono(self) -> float:
        with self.lock:
            return self.elapsed

    def sleep(self, seconds: float) -> None:
        assert seconds >= 0
        with self.lock:
            self.elapsed += seconds


class Peer:
    def __init__(self, disk: HistoryDisk, clock: Clock, tls: ssl.SSLContext) -> None:
        self.disk, self.root, self.run, self.clock = disk, disk.root, disk.run, clock
        self.listings: list[tuple[list[str], float, str, str, str]] = []
        self.file_gets: list[str] = []
        self.lock_observations: list[bool] = []
        self.files: dict[str, bytes] = {}
        self.corrupt: set[str] = set()
        for family in FAMILIES:
            name = f"{family}-SWAP-fundingrates-{MONTH}.zip"
            path = f"/cdn/okex/traderecords/swaprates/monthly/202201/{name}"
            self.files[path] = packed(
                name.removesuffix(".zip") + ".csv",
                "instrument_name,funding_rate,funding_time\n"
                f"{family}-SWAP,0.0002,{BEGIN + 28_800_000}\n",
            )
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _format: str, *_args: object) -> None:
                pass

            def do_GET(self) -> None:
                owner.lock_observations.append(owner.work_lock_held())
                request = urllib.parse.urlsplit(self.path)
                if request.path == "/api/v5/public/market-data-history":
                    query = urllib.parse.parse_qs(request.query)
                    expected = {"module": "3", "instType": "SWAP", "dateAggrType": "monthly"}
                    if any(query.get(key) != [value] for key, value in expected.items()):
                        self.send_error(400, "Unexpected funding listing request")
                        return
                    families = query["instFamilyList"][0].split(",")
                    code = "50025" if len(families) > 5 else "0"
                    owner.listings.append(
                        (families, owner.clock.mono(), query["begin"][0], query["end"][0], code)
                    )
                    if code != "0":
                        self.reply(
                            json.dumps(
                                {"code": code, "msg": "Maximum5 families", "data": []}
                            ).encode()
                        )
                        return
                    details = []
                    for family in families:
                        name = f"{family}-SWAP-fundingrates-{MONTH}.zip"
                        path = f"/cdn/okex/traderecords/swaprates/monthly/202201/{name}"
                        details.append(
                            {
                                "instFamily": family,
                                "instType": "SWAP",
                                "groupDetails": [
                                    {
                                        "filename": name,
                                        "dateTs": str(BEGIN),
                                        "sizeMB": "0.001",
                                        "url": "https://static.okx.com" + path,
                                    }
                                ],
                            }
                        )
                    self.reply(
                        json.dumps(
                            {
                                "code": "0",
                                "msg": "",
                                "data": [
                                    {
                                        "dateAggrType": "monthly",
                                        "details": details,
                                        "ts": "1",
                                    }
                                ],
                            }
                        ).encode()
                    )
                    return
                original = owner.files.get(request.path)
                if original is None:
                    self.send_error(404)
                    return
                owner.file_gets.append(request.path)
                body = (
                    bytes(value ^ 0xFF for value in original)
                    if request.path in owner.corrupt
                    else original
                )
                checksum = base64.b64encode(
                    hashlib.md5(original, usedforsecurity=False).digest()
                ).decode("ascii")
                self.reply(body, checksum)

            def reply(self, body: bytes, checksum: str | None = None) -> None:
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                if checksum is not None:
                    self.send_header("Content-MD5", checksum)
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        try:
            self.server.socket = tls.wrap_socket(self.server.socket, server_side=True)
            self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
            self.thread.start()
        except BaseException:
            self.server.server_close()
            raise

    def work_lock_held(self) -> bool:
        try:
            with (self.run / ".venues.lock").open("rb") as descriptor:
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return True
        except FileNotFoundError:
            return False
        return False

    def main(self, *command: str) -> int:
        return venues.main(self.disk.argv(*command))

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(WAIT_S)
        assert not self.thread.is_alive()


@pytest.fixture
def peer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    # OKX only; its trade months lie outside the scope here (the trade stage has its own tests).
    disk = history_disk(tmp_path, enabled=("okx",), okx_from="2099-01")
    use_disk(monkeypatch, disk)
    clock = Clock()
    material = make_server_certificate(
        tmp_path, "funding", make_ca(tmp_path, "funding"), loopback_names()
    )
    original = http.client.HTTPSConnection
    trusted = ssl.create_default_context(cafile=str(material.ca_file))
    with contextlib.ExitStack() as cleanup:
        server = Peer(disk, clock, material.server_context())
        cleanup.callback(server.close)

        def connect(host: str, *, timeout: float) -> http.client.HTTPSConnection:
            assert host in {"www.okx.com", "static.okx.com"}
            connection = original(
                "127.0.0.1",
                server.server.server_address[1],
                timeout=min(timeout, WAIT_S),
                context=trusted,
            )
            cleanup.callback(connection.close)
            return connection

        # HTTPSConnection.__init__ resolves its own class through the stdlib's globals.
        # Keep that module intact and route only this producer's connection lookup.
        client = SimpleNamespace(**vars(http.client))
        client.HTTPSConnection = connect
        monkeypatch.setattr(venues, "http", SimpleNamespace(client=client))
        monkeypatch.setattr(venues, "CLOCK", clock)
        monkeypatch.setattr(
            venues,
            "RESERVE",
            venues.ReserveGuard(
                statvfs=lambda _path: SimpleNamespace(
                    f_frsize=1,
                    f_blocks=10**12,
                    f_bavail=800 * 10**9,
                )
            ),
        )
        seed_candles()
        yield server


def seed_candles() -> None:
    rows = []
    for family in sorted(FAMILIES):
        suffix = "#OLD#1716451253696" if family == "ENJ-USDT" else ""
        rows.append(f"{family}-SWAP{suffix},1.0,1.1,0.9,1.05,10,1,10.5,{BEGIN},1\n")
    body = packed(
        "allswap-candlesticks-2022-01-01.csv",
        "instrument_name,open,high,low,close,vol,vol_ccy,vol_quote,open_time,confirm\n"
        + "".join(rows),
    )
    target = venues.safe_path(CANDLE_KEY)
    assert target is not None
    venues.write_atomic(target, body)
    ledger = venues.Ledger("okx", "candles_1m")
    try:
        ledger.add({"key": CANDLE_KEY, "url": CANDLE_URL, "bytes": len(body)})
    finally:
        ledger.close()
    venues.write_manifest(
        "okx",
        "candles_1m",
        [
            {
                "key": CANDLE_KEY,
                "url": CANDLE_URL,
                "size_mib": 0.001,
                "period": "2022-01-01",
            }
        ],
    )
    venues.write_manifest("okx", "funding", [])
    venues.write_atomic(venues.mfile("okx", "universe", ".json"), b"{}")


def assert_batches(peer: Peer, *, offset: int = 0) -> None:
    calls = peer.listings[offset:]
    assert [len(families) for families, _at, _begin, _end, _code in calls] == [5, 5, 2]
    admitted = [family for families, _at, _begin, _end, _code in calls for family in families]
    assert set(admitted) == FAMILIES
    assert len(admitted) == len(set(admitted)) == 12
    assert all(
        begin == end == str(BEGIN) and code == "0" for _families, _at, begin, end, code in calls
    )
    moments = [at for _families, at, _begin, _end, _code in calls]
    assert [right - left for left, right in pairwise(moments)] == [1.5, 1.5]


def assert_funding_files(peer: Peer) -> None:
    manifest = venues.read_manifest("okx", "funding")
    assert manifest is not None
    assert len(manifest) == 12
    assert {row["key"].split("/")[2].removesuffix("-SWAP") for row in manifest} == FAMILIES
    ledger = venues.Ledger("okx", "funding")
    try:
        for row in manifest:
            path = venues.safe_path(row["key"])
            assert path is not None
            expected = peer.files[urllib.parse.urlsplit(row["url"]).path]
            assert path.read_bytes() == expected
            with zipfile.ZipFile(path) as archive:
                assert archive.testzip() is None
                lines = archive.read(archive.namelist()[0]).decode("utf-8").splitlines()
                assert lines[0] == "instrument_name,funding_rate,funding_time"
                assert lines[1].split(",")[0] == path.parent.name
            saved = ledger.get(row["key"])
            assert saved is not None
            assert saved["checksum"] == "content-md5"
            assert saved["md5"] == hashlib.md5(expected, usedforsecurity=False).hexdigest()
    finally:
        ledger.close()
    checkpoint = venues.load_json(venues.mfile("okx", "funding-patch", ".json"))
    assert isinstance(checkpoint, dict)
    month = checkpoint[MONTH]
    assert isinstance(month, dict)
    assert month["families"] == 12
    assert month["files"] == 12
    assert not list(peer.root.rglob("*.part"))
    assert not list(peer.root.rglob("*.tmp"))
    assert peer.lock_observations
    assert all(peer.lock_observations)


def test_actual50025_boundary_produces_complete12_family_files_and_resumes(peer: Peer) -> None:
    assert peer.main("fetch", "okx") == 0
    assert_funding_files(peer)
    assert_batches(peer)
    before = {path: path.read_bytes() for path in peer.root.glob("okx/funding/*/*.zip")}
    listings, gets = len(peer.listings), len(peer.file_gets)
    assert peer.main("fetch", "okx") == 0
    assert len(peer.listings) == listings
    assert len(peer.file_gets) == gets
    assert all(path.read_bytes() == body for path, body in before.items())


def test_a_family_that_is_not_crypto_gets_no_patch_file(peer: Peer) -> None:
    """PR2 integrated review (data-safety 2): decision 1 (crypto only) covers the non-trade history
    too, so the funding patch lists only the families okx_family_class calls crypto (instCategory
    "1", or none recorded, and never tokenized gold); the month records the families it left out
    with their rule."""
    universe = {"AAPL-USDT-SWAP": {"category": "3", "listTime": 0, "state": "live"}}
    venues.write_atomic(venues.mfile("okx", "universe", ".json"), venues.dump_json(universe))
    assert peer.main("fetch", "okx") == 0
    assert [len(families) for families, *_rest in peer.listings] == [5, 5, 1]
    admitted = {family for families, *_rest in peer.listings for family in families}
    assert admitted == FAMILIES - {"AAPL-USDT"}
    manifest = venues.read_manifest("okx", "funding")
    assert manifest is not None
    assert {row["key"].split("/")[2].removesuffix("-SWAP") for row in manifest} == admitted
    checkpoint = venues.load_json(venues.mfile("okx", "funding-patch", ".json"))
    assert isinstance(checkpoint, dict)
    assert checkpoint[MONTH]["families"] == 11
    assert checkpoint[MONTH]["excluded"] == {"AAPL-USDT": "okx-instCategory:3"}


def test_checkpoint_failure_after_manifest_publication_relists_without_omission(
    peer: Peer, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = venues.write_atomic
    checkpoint = venues.mfile("okx", "funding-patch", ".json")

    def broken(path: Path, data: bytes) -> None:
        if path == checkpoint:
            raise OSError("checkpoint publication interrupted")
        original(path, data)

    with monkeypatch.context() as fault:
        fault.setattr(venues, "write_atomic", broken)
        assert peer.main("fetch", "okx") == 1
    assert_batches(peer)
    manifest = venues.read_manifest("okx", "funding")
    assert manifest is not None
    assert len(manifest) == 12
    assert not checkpoint.exists()
    assert peer.file_gets == []
    count = len(peer.listings)
    assert peer.main("fetch", "okx") == 0
    assert_batches(peer, offset=count)
    assert_funding_files(peer)


def test_reserve_refusal_keeps_complete_plan_then_recovers_without_relisting(
    peer: Peer, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as fault:
        fault.setattr(
            venues,
            "RESERVE",
            venues.ReserveGuard(
                statvfs=lambda _path: SimpleNamespace(
                    f_frsize=1,
                    f_blocks=10**12,
                    f_bavail=1,
                )
            ),
        )
        assert peer.main("fetch", "okx") == 1
    assert_batches(peer)
    assert peer.file_gets == []
    assert not list(peer.root.glob("okx/funding/*/*.zip"))
    assert not venues.complete_mark("okx").exists()
    count = len(peer.listings)
    assert peer.main("fetch", "okx") == 0
    assert len(peer.listings) == count
    assert_funding_files(peer)


def test_corrupt_archive_is_not_adopted_and_checkpoint_allows_retry(peer: Peer) -> None:
    damaged = min(peer.files)
    peer.corrupt.add(damaged)
    assert peer.main("fetch", "okx") == 1
    assert_batches(peer)
    key = (
        "okx/funding/"
        + damaged.rsplit("/", 1)[-1].split("-fundingrates", 1)[0]
        + "/"
        + damaged.rsplit("/", 1)[-1]
    )
    target = venues.safe_path(key)
    assert target is not None
    assert not target.exists()
    peer.corrupt.clear()
    count = len(peer.listings)
    assert peer.main("fetch", "okx") == 0
    assert len(peer.listings) == count
    assert_funding_files(peer)
