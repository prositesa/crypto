"""deploy/router/history_move.py: the move to the USB history disk and the rolling years.

HISTORY-DESIGN 4.2 and 6.2 (history_move list) and decision HISTORY-ROLLING-YEARS-20261127. Linux
legs only; every path is under tmp_path (the source /data/archive is replaced by a test folder,
the disk is the real test filesystem with a constructed marker UUID). No test reads the host
clock: the tool's wall and monotonic clocks are replaced by a test clock. The old-writer controls
are real processes holding real flocks with exact command lines; each runs in its own session and
is killed with its whole session at the end of the test.
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import hashlib
import json
import os
import select
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from deploy.router import history_move

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_history_guard import (
    Disk,
    make_disk,
    separate_history_device,
    tree,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
DAY_MS = 86_400_000
NOW_MS = 1_781_481_600_000  # 2026-06-15T00:00:00Z
MTIME_NS = 1_700_000_000_500_000_000
OWNER = "public-market-history-v1"
KLINES = "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2025-01.zip"
KLINES_FEB = "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2025-02.zip"
DAILY = "data/futures/um/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2025-02-03.zip"
AGG = "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2025-01.zip"
BYBIT = "bybit/klines_1m/BTCUSDT/BTCUSDT-2025-01.csv.gz"
OKX = "okx/candles/ALLSWAP/allswap-candlesticks-2025-01-01.zip"
DVOL = "public-dvol/BTC/1/page.json.gz"
CM_FILE = "data/futures/cm/monthly/klines/BTCUSD_PERP/1m/BTCUSD_PERP-1m-2025-01.zip"
PLAN = "manifests/public-history/aggTrades-plan.json"
PROGRAMS = ("mirror.py", "venues.py", "start-venues.sh", "venues.enabled")
HOLDER = """import fcntl, os, signal, sys
got = []
if os.environ.get("HOLD_MODE") == "record":
    signal.signal(signal.SIGTERM, lambda number, frame: got.append(number))
handles = []
for path in filter(None, os.environ.get("HOLD_LOCKS", "").split(os.pathsep)):
    handle = open(path, "a", encoding="utf-8")
    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    handles.append(handle)
for path in filter(None, os.environ.get("HOLD_OPEN", "").split(os.pathsep)):
    handles.append(open(path, "a", encoding="utf-8"))
if os.environ.get("HOLD_PID"):
    with open(os.environ["HOLD_PID"], "w", encoding="utf-8") as pid_file:
        pid_file.write(str(os.getpid()) + chr(10))
print("ready", flush=True)
sys.stdin.read()
print("term" if got else "none", flush=True)
"""


class Clock:
    """The tool's wall clock (ms, advancing by step per read) and monotonic clock (s)."""

    def __init__(self) -> None:
        self.now_ms = NOW_MS - 40 * DAY_MS
        self.step_ms = 1000
        self.mono = 0.0
        self.mono_step = 0.0

    def wall_ms(self) -> int:
        self.now_ms += self.step_ms
        return self.now_ms

    def mono_s(self) -> float:
        self.mono += self.mono_step
        return self.mono


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    made = Clock()
    monkeypatch.setattr(history_move, "wall_ms", made.wall_ms)
    monkeypatch.setattr(history_move, "mono_s", made.mono_s)
    return made


@pytest.fixture
def disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, clock: Clock) -> Disk:
    del clock
    made = make_disk(tmp_path)
    programs = made.src.parent / "programs"
    programs.mkdir()
    for name in history_move.NEW_PROGRAMS:
        (programs / name).write_text("# installed by the switch deploy\n", encoding="utf-8")
    # The copy backs off while the host has much dirty data; the subject here is not the host.
    meminfo = made.src.parent / "meminfo"
    meminfo.write_text("Dirty:               0 kB\nWriteback:           0 kB\n", encoding="utf-8")
    monkeypatch.setattr(history_move, "MEMINFO", str(meminfo))
    monkeypatch.setattr(history_move, "SRC", str(made.src))
    monkeypatch.setattr(history_move, "PROGRAM_DIR", str(programs))
    monkeypatch.setattr(history_move, "OLD_PY", sys.executable)
    separate_history_device(monkeypatch, made)
    return made


def put(path: Path, data: bytes, mtime_ns: int = MTIME_NS) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.utime(path, ns=(mtime_ns, mtime_ns))
    return path


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_source(src: Path) -> None:
    """A small /data/archive: every verify method, a covered daily, cm, programs, locks, logs."""
    for rel in (KLINES, KLINES_FEB, DAILY):
        body = f"zip {rel}".encode()
        put(src / rel, body)
        put(src / f"{rel}.ok", f"{sha(body)} 2025-02-01T00:00:00.000Z\n".encode())
    agg = put(src / AGG, b"aggTrades zip body")
    info = agg.stat()
    mark = {
        "owner": OWNER,
        "sha256": sha(b"aggTrades zip body"),
        "stat": [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns],
    }
    put(src / f"{AGG}.public-history.ok.json", json.dumps(mark).encode())
    bybit = b"bybit klines csv gz"
    put(src / BYBIT, bybit)
    okx = b"okx allswap candles zip"
    put(src / OKX, okx)
    ledgers = {
        "manifests/bybit-klines_1m.done.jsonl": {
            "key": BYBIT,
            "bytes": len(bybit),
            "sha256": sha(bybit),
        },
        "manifests/okx-candles.done.jsonl": {
            "key": OKX,
            "bytes": len(okx),
            "md5": hashlib.md5(okx, usedforsecurity=False).hexdigest(),
        },
    }
    for rel, row in ledgers.items():
        put(src / rel, (json.dumps(row) + "\n").encode())
    put(src / DVOL, b"dvol page")
    put(src / PLAN, json.dumps({"rows": [{"key": AGG}]}).encode())
    put(src / CM_FILE, b"coin-margined")
    for name in PROGRAMS:
        put(src / name, b"# old program\n")
    for name in history_move.ROOT_LOCKS:
        put(src / name, b"5697\n")
    put(src / "mirror.log", b"old mirror log\n")


def cli(disk: Disk, *args: str) -> int:
    return history_move.main(["--config", str(disk.config), *args])


def last_rows(disk: Disk) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for line in (disk.root / history_move.MOVE / "verify.jsonl").read_bytes().splitlines():
        row = json.loads(line)
        rows[row["path"]] = row
    return rows


def receipt(disk: Disk, name: str = "receipt.json") -> dict[str, Any]:
    body = json.loads((disk.root / history_move.MOVE / name).read_bytes())
    assert isinstance(body, dict)
    return body


def moved(disk: Disk) -> dict[str, Any]:
    """init, copy, verify and final on the built source; returns the complete move receipt."""
    build_source(disk.src)
    return finish_move(disk)


def finish_move(disk: Disk) -> dict[str, Any]:
    """init, copy, verify and final on the source as it is; returns the complete move receipt."""
    assert cli(disk, "init") == 0
    assert cli(disk, "copy") == 0
    assert cli(disk, "verify") == 0
    assert cli(disk, "final") == 0
    done = receipt(disk)
    assert done["status"] == "complete"
    return done


# ---------------------------------------------------------------- copy and verify


def test_copy_and_verify_use_the_three_methods_and_leave_cm_and_programs_behind(
    disk: Disk,
) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    assert not (disk.root / history_move.MOVE / "receipt.json").exists()
    assert cli(disk, "copy") == 0
    assert cli(disk, "verify") == 0
    rows = last_rows(disk)
    assert rows[KLINES]["method"] == "mark-sha256"
    assert rows[AGG]["method"] == "mark-sha256"
    assert rows[BYBIT]["method"] == "ledger-sha256"
    assert rows[OKX]["method"] == "ledger-md5"
    assert rows[DVOL]["method"] == "sha256-both"
    assert rows[f"{KLINES}.ok"]["method"] == "sha256-both"
    assert {row["status"] for row in rows.values()} == {"ok"}
    for rel in (KLINES, AGG, BYBIT, OKX, DVOL):
        assert (disk.root / rel).read_bytes() == (disk.src / rel).read_bytes()
        assert (disk.root / rel).stat().st_mtime_ns == MTIME_NS
    assert not (disk.root / "data/futures/cm").exists()
    assert not any((disk.root / name).exists() for name in (*PROGRAMS, "mirror.log", ".lock"))
    checked = receipt(disk, "verify-receipt.json")
    assert checked["status"] == "complete"
    assert checked["counts"]["mismatch"] == checked["counts"]["missing"] == 0


def test_copy_resumes_copy_archive_by_size_and_exact_mtime_ns(disk: Disk) -> None:
    """copy_archive.py sets the exact source mtime_ns on its copies: such a copy is skipped; a
    same-second copy with other nanoseconds is taken again (verify compares mtime_ns)."""
    build_source(disk.src)
    assert cli(disk, "init") == 0
    resumed = put(disk.root / OKX, (disk.src / OKX).read_bytes())
    same_second = put(disk.root / DVOL, b"dvol PAGE", MTIME_NS - 400_000_000)
    other_size = put(disk.root / KLINES, b"short", MTIME_NS)
    inode = resumed.stat().st_ino
    assert cli(disk, "copy") == 0
    assert resumed.stat().st_ino == inode  # equal size and mtime_ns: skipped
    assert same_second.read_bytes() == b"dvol page"
    assert other_size.read_bytes() == (disk.src / KLINES).read_bytes()
    (disk.root / OKX).unlink()
    assert cli(disk, "verify") == 1
    assert last_rows(disk)[OKX]["status"] == "missing"
    checked = receipt(disk, "verify-receipt.json")
    assert checked["status"] == "incomplete"
    assert checked["counts"]["missing"] == 1
    assert cli(disk, "copy") == 0
    assert cli(disk, "verify") == 0
    assert receipt(disk, "verify-receipt.json")["status"] == "complete"


def test_copy_takes_again_a_file_whose_latest_verify_row_is_not_ok(disk: Disk) -> None:
    """Equal size and mtime_ns but other bytes (a same-size replaced or damaged copy): verify finds
    the mismatch and the next copy takes the file again instead of skipping it forever."""
    build_source(disk.src)
    assert cli(disk, "init") == 0
    damaged = put(disk.root / BYBIT, b"bybit klines CSV gz", MTIME_NS)
    assert damaged.stat().st_size == (disk.src / BYBIT).stat().st_size
    assert cli(disk, "copy") == 0
    assert damaged.read_bytes() == b"bybit klines CSV gz"  # nothing tells it apart before verify
    assert cli(disk, "verify") == 1
    assert last_rows(disk)[BYBIT]["status"] == "mismatch"
    assert receipt(disk, "verify-receipt.json")["counts"]["mismatch"] == 1
    assert cli(disk, "copy") == 0
    assert damaged.read_bytes() == (disk.src / BYBIT).read_bytes()
    assert cli(disk, "verify") == 0
    assert receipt(disk, "verify-receipt.json")["status"] == "complete"
    inode = damaged.stat().st_ino
    assert cli(disk, "copy") == 0
    assert damaged.stat().st_ino == inode  # its latest row is ok now: skipped again


def test_copy_uses_its_own_temporary_name_and_copies_no_temporary_file(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    temps = ("public-dvol/BTC/1/.copy-tmp-page.json.gz", "public-dvol/BTC/1/.history-move-copy-x")
    for rel in temps:
        put(disk.src / rel, b"a temporary copy")
    targets: list[str] = []
    original = history_move.copy_bytes

    def recording(source: Path, target: Path) -> int:
        targets.append(target.name)
        return original(source, target)

    monkeypatch.setattr(history_move, "copy_bytes", recording)
    assert cli(disk, "copy") == 0
    assert targets
    assert all(name.startswith(".history-move-copy-") for name in targets), targets
    assert not any((disk.root / rel).exists() for rel in temps)


@pytest.mark.parametrize("command", ["copy", "verify", "final"])
def test_copy_verify_and_final_refuse_while_copy_archive_runs(
    command: str, disk: Disk, tmp_path: Path
) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    script = put(tmp_path / "copy_archive.py", HOLDER.encode())
    before = tree(disk.mount)
    with holding([sys.executable, "-I", str(script)], {}) as process:
        assert cli(disk, command) == 1
        assert outcome(process) == "none"
    assert tree(disk.mount) == before


def test_verify_batches_its_fsyncs(
    disk: Disk, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    assert cli(disk, "copy") == 0
    syncs: list[int] = []
    original = history_move.Rows.sync

    def counted(rows: history_move.Rows) -> None:
        syncs.append(rows.unsynced)
        original(rows)

    monkeypatch.setattr(history_move.Rows, "sync", counted)
    monkeypatch.setattr(history_move, "ROW_SYNC", 3)
    assert cli(disk, "verify") == 0
    ledger = disk.root / history_move.MOVE / "verify.jsonl"
    written = len(ledger.read_bytes().splitlines())
    assert written > 3
    assert len(syncs) == written // 3 + 1  # every third row and once at the end, not per row
    ledger.unlink()
    syncs.clear()
    monkeypatch.setattr(history_move, "ROW_SYNC", 10**6)
    clock.mono_step = 31.0  # every read is 31 s after the last: the 30 s rule syncs each row
    assert cli(disk, "verify") == 0
    assert len(syncs) == len(ledger.read_bytes().splitlines()) + 1


def test_verify_after_a_lost_tail_verifies_only_the_lost_rows_again(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    assert cli(disk, "copy") == 0
    assert cli(disk, "verify") == 0
    ledger = disk.root / history_move.MOVE / "verify.jsonl"
    lines = ledger.read_bytes().splitlines(keepends=True)
    lost = {json.loads(line)["path"] for line in lines[-2:]}
    ledger.write_bytes(b"".join(lines[:-2]) + b'{"path": "torn')
    checked: list[str] = []
    original = history_move.verify_one

    def recording(root: Path, rel: str, info: os.stat_result, records: Any) -> dict[str, Any]:
        checked.append(rel)
        return original(root, rel, info, records)

    monkeypatch.setattr(history_move, "verify_one", recording)
    assert cli(disk, "verify") == 0
    assert set(checked) == lost
    data = ledger.read_bytes()
    assert data.endswith(b"\n")
    assert all(isinstance(json.loads(line), dict) for line in data.splitlines())


# ---------------------------------------------------------------- source checks


def source_aside(disk: Disk) -> Path:
    """Move the source folder aside (the caller puts something else at the source path)."""
    aside = disk.src.with_name("archive-aside")
    disk.src.rename(aside)
    return aside


@pytest.mark.parametrize("command", ["init", "copy", "verify", "final"])
def test_a_source_that_is_a_symlink_refuses_and_writes_nothing(command: str, disk: Disk) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    aside = source_aside(disk)
    disk.src.symlink_to(aside)  # the same data, reached through a symlink
    before = tree(disk.mount)
    assert cli(disk, command) == 1
    assert tree(disk.mount) == before


def test_init_writes_no_empty_receipt_through_a_source_symlink_to_the_root(disk: Disk) -> None:
    disk.src.rmdir()
    disk.src.symlink_to(disk.root)  # the empty root read as the source would look empty
    assert cli(disk, "init") == 1
    assert not (disk.root / history_move.MOVE / "receipt.json").exists()


@pytest.mark.parametrize("command", ["init", "copy", "verify", "final"])
def test_a_source_on_the_history_disk_refuses_and_writes_nothing(
    command: str, disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bind mount of history at the source: here the source folder lives inside the mount, which
    reports the history device (separate_history_device), as st_dev does on the router."""
    build_source(disk.src)
    assert cli(disk, "init") == 0
    bound = disk.mount / "bound"
    disk.src.rename(bound)
    monkeypatch.setattr(history_move, "SRC", str(bound))
    before = tree(disk.mount)
    assert cli(disk, command) == 1
    assert tree(disk.mount) == before


def test_a_source_part_that_is_a_symlink_refuses_copy_and_fails_verify_and_final(
    disk: Disk, tmp_path: Path
) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    assert cli(disk, "copy") == 0
    assert cli(disk, "verify") == 0
    elsewhere = tmp_path / "dvol-elsewhere"
    (disk.src / "public-dvol").rename(elsewhere)
    (disk.src / "public-dvol").symlink_to(elsewhere)
    before = tree(disk.mount)
    assert cli(disk, "copy") == 1
    assert tree(disk.mount) == before
    assert cli(disk, "verify") == 1
    checked = receipt(disk, "verify-receipt.json")
    assert checked["status"] == "incomplete"
    assert any(line.startswith("public-dvol: ") for line in checked["mismatch_examples"])
    assert cli(disk, "final") == 1
    assert not (disk.root / history_move.MOVE / "receipt.json").exists()


def test_init_refuses_a_source_whose_only_part_is_a_symlink(disk: Disk, tmp_path: Path) -> None:
    elsewhere = put(tmp_path / "dvol-elsewhere" / "page.json.gz", b"dvol page").parent
    (disk.src / "public-dvol").symlink_to(elsewhere)  # the source would look empty
    assert cli(disk, "init") == 1
    assert not (disk.root / history_move.MOVE / "receipt.json").exists()


def test_a_source_off_the_filesystem_of_data_refuses(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    monkeypatch.setattr(history_move, "SRC_HOME", "/proc")  # a real other filesystem
    before = tree(disk.mount)
    assert cli(disk, "copy") == 1
    assert tree(disk.mount) == before


# ---------------------------------------------------------------- final


def test_final_cleans_temps_and_covered_dailies_and_keeps_other_extras(disk: Disk) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    assert cli(disk, "copy") == 0
    assert cli(disk, "verify") == 0
    for rel in (DAILY, f"{DAILY}.ok"):  # the old mirror's drop_daily after its monthly verified
        (disk.src / rel).unlink()
    (disk.src / DVOL).unlink()  # gone at the source, not a covered daily
    temps = (
        "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2025-03.zip.part",
        "bybit/klines_1m/BTCUSDT/BTCUSDT-2025-03.csv.gz.tmp",
        "okx/candles/ALLSWAP/.copy-tmp-allswap-candlesticks-2025-03-01.zip",
        "manifests/public-history/.history-abc123",
    )
    partial = "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2025-02.zip"
    kept = (
        f"{partial}.public-history.part",
        f"{partial}.public-history.part.json",
        "public-dvol/extra.json.gz",
    )
    for rel in (*temps, *kept):
        put(disk.root / rel, b"destination only")
    assert cli(disk, "final") == 0
    done = receipt(disk)
    assert done["status"] == "complete"
    assert done["destination"]["temp_removed"] == len(temps)
    assert done["destination"]["covered_removed"] == 2
    assert not any((disk.root / rel).exists() for rel in (*temps, DAILY, f"{DAILY}.ok"))
    assert all((disk.root / rel).exists() for rel in (*kept, DVOL, KLINES_FEB))
    assert set(done["destination_kept"]) == {*kept, DVOL}
    assert history_move.history_guard(disk.cfg, need_receipt=True) == ""
    for command in ("copy", "verify", "final"):
        assert cli(disk, command) == 1, command  # the new tools own the root now


def test_final_keeps_a_gone_daily_whose_covering_monthly_was_never_verified(disk: Disk) -> None:
    """Negative control: the daily was verified and its source is gone, and a monthly that would
    cover it is on the destination, but that monthly was never verified: the daily is kept."""
    build_source(disk.src)
    march_daily = "data/futures/um/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2025-03-04.zip"
    put(disk.src / march_daily, b"march daily")
    assert cli(disk, "init") == 0
    assert cli(disk, "copy") == 0
    assert cli(disk, "verify") == 0
    (disk.src / march_daily).unlink()
    put(disk.root / "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2025-03.zip", b"month")
    assert cli(disk, "final") == 0
    done = receipt(disk)
    assert (disk.root / march_daily).exists()
    assert march_daily in done["destination_kept"]
    assert "covered_removed" not in done["destination"]


def test_final_keeps_a_daily_never_verified_even_when_its_monthly_was(disk: Disk) -> None:
    """Negative control: the verified monthly KLINES_FEB covers it, but this daily never had a
    verified source (it is not gone, it was never there): the daily is kept."""
    build_source(disk.src)
    assert cli(disk, "init") == 0
    assert cli(disk, "copy") == 0
    assert cli(disk, "verify") == 0
    stray = "data/futures/um/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2025-02-04.zip"
    put(disk.root / stray, b"destination only daily")
    assert cli(disk, "final") == 0
    done = receipt(disk)
    assert (disk.root / stray).exists()
    assert stray in done["destination_kept"]
    assert "covered_removed" not in done["destination"]


@pytest.mark.parametrize("lock", [*history_move.ROOT_LOCKS, history_move.OLD_HISTORY_LOCK])
def test_final_refuses_while_any_root_lock_is_held(lock: str, disk: Disk) -> None:
    build_source(disk.src)
    put(disk.src / lock, b"")
    assert cli(disk, "init") == 0
    with (disk.src / lock).open("a", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert cli(disk, "final") == 1
    assert not (disk.root / history_move.MOVE / "receipt.json").exists()
    assert not (disk.root / KLINES).exists()  # refused before its copy


@contextlib.contextmanager
def holding(argv: list[str], env: dict[str, str]) -> Iterator[subprocess.Popen[str]]:
    """A real holder process in its own session; killed with its session at the end."""
    with subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env={**os.environ, **env},
        start_new_session=True,
    ) as process:
        try:
            assert process.stdout is not None
            ready, _, _ = select.select([process.stdout], [], [], WAIT_S)
            line = process.stdout.readline() if ready else ""
            assert line == "ready\n", "the holder did not take its locks"
            yield process
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=WAIT_S)


def outcome(process: subprocess.Popen[str]) -> str:
    """Close the holder's stdin and read whether it received SIGTERM ("term" or "none")."""
    out, _err = process.communicate(timeout=WAIT_S)
    return out.strip()


def test_final_refuses_while_an_old_argv_worker_runs(disk: Disk, tmp_path: Path) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    script = put(tmp_path / "worker.py", HOLDER.encode())
    argv = [sys.executable, "-I", str(script), "--archive-root", str(disk.src)]
    with holding(argv, {"HOLD_MODE": "record"}) as process:
        assert cli(disk, "final") == 1
        assert outcome(process) == "none"
    assert not (disk.root / history_move.MOVE / "receipt.json").exists()


# ---------------------------------------------------------------- init


def test_init_writes_a_complete_empty_receipt_only_for_an_empty_source(disk: Disk) -> None:
    put(disk.src / "mirror.py", b"# a program file is not history data\n")
    assert cli(disk, "init") == 0
    done = receipt(disk)
    assert done["status"] == "complete"
    assert done["empty_source"] is True
    assert history_move.history_guard(disk.cfg, need_receipt=True) == ""


def test_init_with_source_data_writes_no_receipt(disk: Disk) -> None:
    build_source(disk.src)
    disk.mount.chmod(0o777)
    assert cli(disk, "init") == 0
    assert (disk.mount.stat().st_mode & 0o777) == 0o755
    assert (disk.root / history_move.MOVE).is_dir()
    assert not (disk.root / history_move.MOVE / "receipt.json").exists()


# ---------------------------------------------------------------- stop-old


def lock_env(
    *paths: Path, opened: tuple[Path, ...] = (), pid: Path | None = None
) -> dict[str, str]:
    env = {
        "HOLD_LOCKS": os.pathsep.join(str(path) for path in paths),
        "HOLD_OPEN": os.pathsep.join(str(path) for path in opened),
    }
    if pid is not None:
        env["HOLD_PID"] = str(pid)
    return env


def old_app(disk: Disk, name: str) -> Path:
    return put(disk.src / name, HOLDER.encode())


def test_stop_old_refuses_a_foreign_holder_and_signals_nothing(disk: Disk, tmp_path: Path) -> None:
    build_source(disk.src)
    script = put(tmp_path / "foreign.py", HOLDER.encode())
    env = lock_env(disk.src / ".loop.lock") | {"HOLD_MODE": "record"}
    with holding([sys.executable, "-I", str(script)], env) as process:
        assert cli(disk, "stop-old") == 1
        assert outcome(process) == "none"


def test_stop_old_ignores_the_stale_pid_line_of_mirror_locks_and_stops_the_loop(disk: Disk) -> None:
    build_source(disk.src)
    app = old_app(disk, "mirror.py")
    env = lock_env(disk.src / ".loop.lock", opened=(disk.src / ".lock",))
    assert (disk.src / ".loop.lock").read_text(encoding="utf-8") == "5697\n"
    with holding([sys.executable, "-I", str(app), "loop"], env) as process:
        assert cli(disk, "stop-old") == 0
        assert process.wait(timeout=WAIT_S) == -signal.SIGTERM
    assert all((disk.src / rel).exists() for rel in (KLINES, AGG, DVOL))  # deletes nothing


def test_stop_old_requires_the_venues_pid_line_to_name_a_holder(disk: Disk) -> None:
    build_source(disk.src)
    app = old_app(disk, "venues.py")
    loop_lock = disk.src / ".venues-loop.lock"
    put(loop_lock, b"1\n")
    env = lock_env(loop_lock) | {"HOLD_MODE": "record"}
    with holding([sys.executable, "-I", str(app), "loop"], env) as process:
        assert cli(disk, "stop-old") == 1
        assert outcome(process) == "none"
    with holding(
        [sys.executable, "-I", str(app), "loop"], lock_env(loop_lock, pid=loop_lock)
    ) as process:
        assert cli(disk, "stop-old") == 0
        assert process.wait(timeout=WAIT_S) == -signal.SIGTERM


def test_stop_old_refuses_while_the_mirror_sync_lock_is_held(disk: Disk) -> None:
    build_source(disk.src)
    app = old_app(disk, "mirror.py")
    env = lock_env(disk.src / ".loop.lock") | {"HOLD_MODE": "record"}
    with holding([sys.executable, "-I", str(app), "loop"], env) as process:
        with (disk.src / ".lock").open("a", encoding="utf-8") as sync:
            fcntl.flock(sync, fcntl.LOCK_EX | fcntl.LOCK_NB)
            assert cli(disk, "stop-old") == 1
        assert outcome(process) == "none"


def test_stop_old_refuses_before_the_switch_deploy(disk: Disk) -> None:
    build_source(disk.src)
    for name in history_move.NEW_PROGRAMS:
        Path(history_move.PROGRAM_DIR, name).unlink()
    assert cli(disk, "stop-old") == 1


# ---------------------------------------------------------------- prune-nvme


def seal(disk: Disk, rel: str, at_ms: int) -> None:
    """The new public-history worker's sealed mark of a moved zip (the PR2 interface)."""
    path = disk.root / rel
    info = path.stat()
    mark = {
        "owner": OWNER,
        "sha256": sha(path.read_bytes()),
        "stat": [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns],
        "verified_after_ctime_ns": info.st_ctime_ns + 1,
        "verified_at_ms": at_ms,
    }
    path.with_name(path.name + ".public-history.ok.json").write_text(
        json.dumps(mark), encoding="utf-8"
    )


def passes(disk: Disk, at_ms: int) -> None:
    for tool in history_move.PASS_TOOLS:
        proof = {"tool": tool, "root": str(disk.root), "finished_ms": at_ms, "held_refused": 0}
        (disk.run / f"{tool}.pass.json").write_text(json.dumps(proof), encoding="utf-8")


def prune(disk: Disk) -> int:
    return cli(disk, "prune-nvme", "--receipt", str(disk.root / history_move.MOVE / "receipt.json"))


def source_files(disk: Disk) -> list[str]:
    return sorted(str(path.relative_to(disk.src)) for path in disk.src.rglob("*") if path.is_file())


def test_prune_refuses_without_a_complete_receipt(disk: Disk) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    assert cli(disk, "copy") == 0
    assert cli(disk, "verify") == 0
    before = source_files(disk)
    assert prune(disk) == 1
    assert source_files(disk) == before


def test_prune_refuses_a_changed_source_file(disk: Disk) -> None:
    done = moved(disk)
    seal(disk, AGG, done["completed_ms"] + 1)
    passes(disk, done["completed_ms"] + 1)
    put(disk.src / DVOL, b"dvol page, re-written", MTIME_NS + 10**9)
    before = source_files(disk)
    assert prune(disk) == 1
    assert source_files(disk) == before


def test_prune_waits_for_the_public_history_reseal_and_two_clean_passes(disk: Disk) -> None:
    done = moved(disk)
    before = source_files(disk)
    assert prune(disk) == 1  # the copied mark seals the NVMe file, not the moved one
    seal(disk, AGG, done["completed_ms"] - 1)
    assert prune(disk) == 1  # a seal from before the receipt does not count
    seal(disk, AGG, done["completed_ms"] + 1)
    assert prune(disk) == 1  # no mirror and venues pass yet
    passes(disk, done["completed_ms"])
    assert prune(disk) == 1  # not after the receipt
    proof = disk.run / "venues.pass.json"
    passes(disk, done["completed_ms"] + 1)
    proof.write_text(
        json.dumps(json.loads(proof.read_bytes()) | {"held_refused": 2}), encoding="utf-8"
    )
    assert prune(disk) == 1  # venues refused held files
    assert source_files(disk) == before
    passes(disk, done["completed_ms"] + 1)
    assert prune(disk) == 0


def test_prune_refuses_with_clean_passes_until_the_moved_zip_is_resealed(disk: Disk) -> None:
    """The re-seal precondition alone: the pass proofs are valid from the start."""
    done = moved(disk)
    passes(disk, done["completed_ms"] + 1)
    before = source_files(disk)
    assert prune(disk) == 1  # only the seal is missing (the copied mark seals the NVMe file)
    seal(disk, AGG, done["completed_ms"] - 1)
    assert prune(disk) == 1  # only the seal is early
    assert source_files(disk) == before
    seal(disk, AGG, done["completed_ms"] + 1)
    assert prune(disk) == 0


AGG_DAILY = "data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2025-01-15.zip"


def test_prune_needs_no_seal_for_a_moved_daily_dropped_after_its_monthly(disk: Disk) -> None:
    build_source(disk.src)
    put(disk.src / AGG_DAILY, b"aggTrades daily zip body")
    put(disk.src / PLAN, json.dumps({"rows": [{"key": AGG}, {"key": AGG_DAILY}]}).encode())
    done = finish_move(disk)
    (disk.root / AGG_DAILY).unlink()  # the public-history daily prune after AGG was verified
    seal(disk, AGG, done["completed_ms"] + 1)
    passes(disk, done["completed_ms"] + 1)
    assert prune(disk) == 0
    assert not (disk.src / AGG_DAILY).exists()
    assert (disk.root / AGG).is_file()


AGG_FEB = "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2025-02.zip"
AGG_FEB_DAILY = "data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2025-02-10.zip"


def test_prune_refuses_a_plan_daily_dropped_after_an_unverified_unsealed_monthly(
    disk: Disk,
) -> None:
    """Negative control (item A): the covering monthly is on the root but was never verified and
    is not re-sealed after the receipt, so it proves nothing about the dropped plan daily."""
    build_source(disk.src)
    put(disk.src / AGG_FEB_DAILY, b"february aggTrades daily zip body")
    put(disk.src / PLAN, json.dumps({"rows": [{"key": AGG}, {"key": AGG_FEB_DAILY}]}).encode())
    done = finish_move(disk)
    put(disk.root / AGG_FEB, b"february monthly fetched on the new root")
    (disk.root / AGG_FEB_DAILY).unlink()  # the daily prune after the unverified monthly
    seal(disk, AGG, done["completed_ms"] + 1)
    passes(disk, done["completed_ms"] + 1)
    before = source_files(disk)
    assert prune(disk) == 1
    seal(disk, AGG_FEB, done["completed_ms"] - 1)
    assert prune(disk) == 1  # a seal from before the receipt does not count
    assert source_files(disk) == before
    seal(disk, AGG_FEB, done["completed_ms"] + 1)
    assert prune(disk) == 0
    assert not (disk.src / AGG_FEB_DAILY).exists()


PARTIALS = (f"{AGG_FEB}.public-history.part", f"{AGG_FEB}.public-history.part.json")


def test_prune_accepts_a_partial_the_new_worker_completed_into_its_resealed_zip(
    disk: Disk,
) -> None:
    """Item G: the verified partial and its state are gone from the root because the new worker
    renamed the finished download into its zip; once that zip is re-sealed after the receipt the
    NVMe partials may go (before, prune refused for ever)."""
    build_source(disk.src)
    for rel in PARTIALS:
        put(disk.src / rel, f"partial download {rel}".encode())
    done = finish_move(disk)
    seal(disk, AGG, done["completed_ms"] + 1)
    passes(disk, done["completed_ms"] + 1)
    for rel in PARTIALS:
        (disk.root / rel).unlink()
    put(disk.root / AGG_FEB, b"the completed february zip")
    before = source_files(disk)
    assert prune(disk) == 1  # the completed zip is not re-sealed yet
    seal(disk, AGG_FEB, done["completed_ms"] - 1)
    assert prune(disk) == 1  # a seal from before the receipt does not count
    assert source_files(disk) == before
    seal(disk, AGG_FEB, done["completed_ms"] + 1)
    assert prune(disk) == 0
    assert not any((disk.src / rel).exists() for rel in PARTIALS)
    assert (disk.root / AGG_FEB).read_bytes() == b"the completed february zip"


MARCH_DAILY = "data/futures/um/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2025-03-04.zip"
MARCH_MONTHLY = "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2025-03.zip"


def test_prune_keeps_a_daily_dropped_after_a_monthly_fetched_on_the_new_root(disk: Disk) -> None:
    """Item A: a daily mirror dropped after a monthly it fetched after the move (never verified,
    never sealed) keeps its NVMe source, listed; a daily dropped after its verified monthly goes."""
    build_source(disk.src)
    put(disk.src / MARCH_DAILY, b"march daily")
    ready = finish_move(disk)
    seal(disk, AGG, ready["completed_ms"] + 1)
    passes(disk, ready["completed_ms"] + 1)
    put(disk.root / MARCH_MONTHLY, b"march monthly fetched by the new mirror")
    (disk.root / MARCH_DAILY).unlink()
    (disk.root / DAILY).unlink()  # dropped after KLINES_FEB, verified and unchanged
    assert prune(disk) == 0
    assert (disk.src / MARCH_DAILY).read_bytes() == b"march daily"
    report = receipt(disk, "prune-receipt.json")
    assert report["counts"]["unproven_kept"] == 1
    assert [line for line in report["kept"] if line.startswith(f"{MARCH_DAILY}: ")]
    assert not (disk.src / DAILY).exists()


@pytest.mark.parametrize("bad_row", [{"size": 1}, {"key": 7}, "a string row"])
def test_prune_refuses_a_plan_row_without_a_string_key(bad_row: object, disk: Disk) -> None:
    ready_to_prune(disk)
    plan = {"rows": [{"key": AGG}, bad_row]}
    put(disk.root / PLAN, json.dumps(plan).encode(), MTIME_NS + 5 * 10**9)  # rewritten on the root
    before = source_files(disk)
    assert prune(disk) == 1
    assert source_files(disk) == before


REFUSED = "manifests/public-history/aggTrades-refused.json"
SHA_REFUSAL = "official SHA256/size mismatch; existing bytes preserved"


def refusals(rows: dict[str, dict[str, Any]], owner: str = OWNER) -> bytes:
    """The body public_market_history's Refusals.save writes (state/aggTrades-refused.json)."""
    return json.dumps({"owner": owner, "rows": rows, "traversal": 3, "open": False}).encode()


def refusal(at_ms: int, reason: str = SHA_REFUSAL) -> dict[str, Any]:
    return {
        "reason": reason,
        "first_seen_ms": at_ms,
        "last_seen_ms": at_ms,
        "count": 1,
        "traversal": 3,
    }


def refuse(disk: Disk, rel: str, at_ms: int, reason: str = SHA_REFUSAL) -> None:
    put(disk.root / REFUSED, refusals({rel: refusal(at_ms, reason)}))


def test_prune_keeps_and_lists_a_moved_plan_zip_public_history_refused(disk: Disk) -> None:
    """A moved plan zip public-history refused after the receipt (a held file that no longer
    matches the published one) is never re-sealed: prune keeps its NVMe source, lists it with the
    reason and goes on (before, it refused for ever)."""
    done = moved(disk)
    passes(disk, done["completed_ms"] + 1)
    refuse(disk, AGG, done["completed_ms"] + 1)
    source = (disk.src / AGG).read_bytes()
    assert prune(disk) == 0
    assert (disk.src / AGG).read_bytes() == source
    report = receipt(disk, "prune-receipt.json")
    assert report["counts"]["refused_kept"] == 1
    assert f"{AGG}: public-history refused it: {SHA_REFUSAL}" in report["kept"]
    assert not (disk.src / KLINES).exists()  # the other verified sources went


def test_prune_keeps_a_refused_plan_zip_whose_destination_copy_is_gone(disk: Disk) -> None:
    """A refused moved zip whose copy is gone from the root (public-history preserved a partial
    instead) keeps its NVMe source: neither the missing copy nor the missing seal refuses."""
    done = moved(disk)
    passes(disk, done["completed_ms"] + 1)
    (disk.root / AGG).unlink()
    reason = "partial rollback/oversize, fully rechecked and preserved"
    refuse(disk, AGG, done["completed_ms"] + 1, reason)
    assert prune(disk) == 0
    assert (disk.src / AGG).read_bytes() == b"aggTrades zip body"
    report = receipt(disk, "prune-receipt.json")
    assert f"{AGG}: public-history refused it: {reason}" in report["kept"]


def test_prune_still_refuses_an_unsealed_plan_zip_public_history_did_not_refuse(
    disk: Disk,
) -> None:
    """Only the refused zip is excused: another moved plan zip neither re-sealed nor refused still
    refuses, until public-history re-seals it."""
    build_source(disk.src)
    put(disk.src / AGG_FEB, b"february aggTrades zip body")
    put(disk.src / PLAN, json.dumps({"rows": [{"key": AGG}, {"key": AGG_FEB}]}).encode())
    done = finish_move(disk)
    passes(disk, done["completed_ms"] + 1)
    refuse(disk, AGG, done["completed_ms"] + 1)
    before = source_files(disk)
    assert prune(disk) == 1
    assert source_files(disk) == before
    seal(disk, AGG_FEB, done["completed_ms"] + 1)
    assert prune(disk) == 0
    assert (disk.src / AGG).is_file()
    assert not (disk.src / AGG_FEB).exists()


def _refused_another_row(disk: Disk, at_ms: int) -> None:
    refuse(disk, AGG_FEB, at_ms)


def _refused_before_the_receipt(disk: Disk, at_ms: int) -> None:
    refuse(disk, AGG, at_ms - 2)


def _refused_by_another_owner(disk: Disk, at_ms: int) -> None:
    put(disk.root / REFUSED, refusals({AGG: refusal(at_ms)}, owner="another-tool"))


def _refused_without_a_reason(disk: Disk, at_ms: int) -> None:
    put(disk.root / REFUSED, refusals({AGG: refusal(at_ms) | {"reason": None}}))


def _refused_through_a_symlink(disk: Disk, at_ms: int) -> None:
    elsewhere = put(disk.src.parent / "refused-elsewhere.json", refusals({AGG: refusal(at_ms)}))
    (disk.root / REFUSED).parent.mkdir(parents=True, exist_ok=True)
    (disk.root / REFUSED).symlink_to(elsewhere)


NO_REFUSAL: dict[str, Callable[[Disk, int], None]] = {
    "another row refused": _refused_another_row,
    "refused before the receipt": _refused_before_the_receipt,
    "a file of another owner": _refused_by_another_owner,
    "a row without a reason": _refused_without_a_reason,
    "a symlinked refusal file": _refused_through_a_symlink,
}


@pytest.mark.parametrize("case", sorted(NO_REFUSAL))
def test_prune_refuses_an_unsealed_plan_zip_without_a_valid_refusal(case: str, disk: Disk) -> None:
    done = moved(disk)
    passes(disk, done["completed_ms"] + 1)
    NO_REFUSAL[case](disk, done["completed_ms"] + 1)
    before = source_files(disk)
    assert prune(disk) == 1
    assert source_files(disk) == before


def test_prune_keeps_a_source_file_that_was_never_verified(disk: Disk) -> None:
    ready_to_prune(disk)
    late = put(disk.src / "public-dvol/BTC/1/late.json.gz", b"written after the move")
    assert prune(disk) == 0
    assert late.read_bytes() == b"written after the move"
    assert "public-dvol" in receipt(disk, "prune-receipt.json")["unmanaged_leftovers"]


def test_prune_refuses_when_the_guard_fails(disk: Disk) -> None:
    done = moved(disk)
    seal(disk, AGG, done["completed_ms"] + 1)
    passes(disk, done["completed_ms"] + 1)
    before = source_files(disk)
    (disk.mount / ".trader-history-disk").write_text("not the disk\n", encoding="utf-8")
    assert prune(disk) == 1
    assert source_files(disk) == before


def ready_to_prune(disk: Disk) -> dict[str, Any]:
    """A complete move whose zip is re-sealed and whose mirror and venues passes are clean."""
    done = moved(disk)
    seal(disk, AGG, done["completed_ms"] + 1)
    passes(disk, done["completed_ms"] + 1)
    return done


ROOT_COPIES = (KLINES, KLINES_FEB, DAILY, AGG, BYBIT, OKX, DVOL, PLAN)


def root_bytes(disk: Disk) -> dict[str, bytes]:
    return {rel: (disk.root / rel).read_bytes() for rel in ROOT_COPIES}


def _copy_symlink_to_source(disk: Disk, rel: str) -> None:
    (disk.root / rel).unlink()
    (disk.root / rel).symlink_to(disk.src / rel)


def _copy_folder(disk: Disk, rel: str) -> None:
    (disk.root / rel).unlink()
    (disk.root / rel).mkdir()


def _copy_truncated(size: int) -> Callable[[Disk, str], None]:
    def truncate(disk: Disk, rel: str) -> None:
        path = disk.root / rel
        mtime_ns = path.stat().st_mtime_ns
        path.write_bytes(path.read_bytes()[:size])
        os.utime(path, ns=(mtime_ns, mtime_ns))  # its verified mtime_ns kept

    return truncate


def _copy_empty_newer(disk: Disk, rel: str) -> None:
    put(disk.root / rel, b"", MTIME_NS + 5 * 10**9)


UNFIT_COPIES: dict[str, Callable[[Disk, str], None]] = {
    "a symlink to its own source": _copy_symlink_to_source,
    "a folder": _copy_folder,
    "an empty file with the verified mtime_ns": _copy_truncated(0),
    "a shorter file with the verified mtime_ns": _copy_truncated(3),
    "an empty newer file": _copy_empty_newer,
}


@pytest.mark.parametrize("case", sorted(UNFIT_COPIES))
def test_prune_refuses_when_a_destination_copy_cannot_stand_in(case: str, disk: Disk) -> None:
    ready_to_prune(disk)
    UNFIT_COPIES[case](disk, DVOL)
    before = source_files(disk)
    assert prune(disk) == 1
    assert source_files(disk) == before


NEWER_NS = MTIME_NS + 5 * 10**9
STATE_JSON = "bybit/state/cursor.json"
BYBIT_LEDGER = "manifests/bybit-klines_1m.done.jsonl"
REWRITTEN_IN_PLACE = {
    "a plan JSON under manifests/": (PLAN, json.dumps({"rows": [{"key": AGG}], "v": 2}).encode()),
    "a grown venues ledger": (BYBIT_LEDGER, b'{"key": "x", "bytes": 1}\n' * 2),
    "a state JSON under state/": (STATE_JSON, b'{"cursor": 2}'),
}


@pytest.mark.parametrize("case", sorted(REWRITTEN_IN_PLACE))
def test_prune_deletes_the_source_of_a_file_the_new_tools_rewrite_in_place(
    case: str, disk: Disk
) -> None:
    """A newer non-empty version of a file the new tools rewrite in place stands in (8-rest)."""
    build_source(disk.src)
    put(disk.src / STATE_JSON, b'{"cursor": 1}')
    done = finish_move(disk)
    seal(disk, AGG, done["completed_ms"] + 1)
    passes(disk, done["completed_ms"] + 1)
    rel, body = REWRITTEN_IN_PLACE[case]
    put(disk.root / rel, body, NEWER_NS)
    assert prune(disk) == 0
    assert not (disk.src / rel).exists()
    assert not (disk.src / f"{AGG}.public-history.ok.json").exists()  # its re-sealed mark
    assert "unproven_kept" not in receipt(disk, "prune-receipt.json")["counts"]


def test_prune_deletes_a_binance_zip_source_whose_newer_copy_was_resealed_after_the_receipt(
    disk: Disk,
) -> None:
    done = ready_to_prune(disk)
    put(disk.root / KLINES, b"zip re-downloaded by the new mirror", NEWER_NS)
    seal(disk, KLINES, done["completed_ms"] + 1)
    assert prune(disk) == 0
    assert not (disk.src / KLINES).exists()


def _newer_unsealed(disk: Disk, rel: str, done: dict[str, Any]) -> None:
    del done
    put(disk.root / rel, b"a newer version written on the new root", NEWER_NS)


def _newer_sealed_early(disk: Disk, rel: str, done: dict[str, Any]) -> None:
    _newer_unsealed(disk, rel, done)
    seal(disk, rel, done["completed_ms"] - 1)


NEWER_UNPROVEN: dict[str, tuple[str, Callable[[Disk, str, dict[str, Any]], None]]] = {
    "a dvol page (.gz)": (DVOL, _newer_unsealed),
    "a venue archive (.csv.gz)": (BYBIT, _newer_unsealed),
    "a venue archive (.zip)": (OKX, _newer_unsealed),
    "a Binance zip without a seal": (KLINES, _newer_unsealed),
    "a Binance zip sealed before the receipt": (KLINES, _newer_sealed_early),
    "a mirror mark (.ok)": (f"{KLINES}.ok", _newer_unsealed),
}


@pytest.mark.parametrize("case", sorted(NEWER_UNPROVEN))
def test_prune_keeps_and_lists_a_source_whose_newer_copy_is_unproven(case: str, disk: Disk) -> None:
    """A newer version of archive data (or any file the new tools do not rewrite in place) was
    never compared with its source: prune neither deletes the NVMe source nor refuses (8-rest)."""
    done = ready_to_prune(disk)
    rel, newer = NEWER_UNPROVEN[case]
    source = (disk.src / rel).read_bytes()
    newer(disk, rel, done)
    assert prune(disk) == 0
    assert (disk.src / rel).read_bytes() == source
    report = receipt(disk, "prune-receipt.json")
    assert report["counts"]["unproven_kept"] == 1
    assert [line for line in report["kept"] if line.startswith(f"{rel}: ")]
    other = KLINES if rel == DVOL else DVOL
    assert not (disk.src / other).exists()  # the proven copies' sources went


def test_prune_refuses_a_source_symlink_and_deletes_nothing(disk: Disk) -> None:
    ready_to_prune(disk)
    aside = source_aside(disk)
    disk.src.symlink_to(aside)
    before_aside, before_mount = tree(aside), tree(disk.mount)
    assert prune(disk) == 1
    assert tree(aside) == before_aside
    assert tree(disk.mount) == before_mount


def test_prune_stops_when_the_source_turns_into_a_symlink_to_the_root(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The source is swapped for a symlink to the history root after the first deletion: no file
    of the root is deleted through it and the prune stops without a report."""
    ready_to_prune(disk)
    copies = root_bytes(disk)
    original = os.unlink

    def swapping(path: Any, *args: Any, **kwargs: Any) -> None:
        original(path, *args, **kwargs)
        if not disk.src.is_symlink() and Path(path).is_relative_to(disk.src):
            disk.src.rename(disk.src.with_name("archive-aside"))
            disk.src.symlink_to(disk.root)

    monkeypatch.setattr(os, "unlink", swapping)
    assert prune(disk) == 1
    assert disk.src.is_symlink()  # the swap happened during the prune
    assert root_bytes(disk) == copies
    assert not (disk.root / history_move.MOVE / "prune-receipt.json").exists()


def test_a_resumed_prune_after_the_source_was_removed_writes_its_report(disk: Disk) -> None:
    ready_to_prune(disk)
    assert prune(disk) == 0
    report = disk.root / history_move.MOVE / "prune-receipt.json"
    report.unlink()  # as if the first run stopped after removing the source, before its report
    shutil.rmtree(disk.src)
    assert prune(disk) == 0
    assert json.loads(report.read_bytes())["source_removed"] is True


def test_prune_deletes_only_verified_files_cm_logs_and_free_locks(
    disk: Disk, tmp_path: Path
) -> None:
    outside = tmp_path.resolve() / "outside"
    keep = put(outside / "keep.txt", b"never touched")
    put(disk.mount / "copy-archive.log", b"bulk copy log\n")
    done = moved(disk)
    (disk.src / "data/futures/cm/link").symlink_to(outside)
    (disk.src / "public-dvol/link.json.gz").symlink_to(keep)
    seal(disk, AGG, done["completed_ms"] + 1)
    passes(disk, done["completed_ms"] + 1)
    with (disk.src / ".venues.lock").open("a", encoding="utf-8") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert prune(disk) == 0
    for rel in (
        KLINES,
        KLINES_FEB,
        DAILY,
        AGG,
        BYBIT,
        OKX,
        DVOL,
        PLAN,
        CM_FILE,
        ".lock",
        ".loop.lock",
    ):
        assert not (disk.src / rel).exists(), rel
    assert not (disk.src / "data/futures/cm").exists()
    assert keep.read_bytes() == b"never touched"
    assert sorted(path.name for path in outside.iterdir()) == ["keep.txt"]
    for name in PROGRAMS:
        assert (disk.src / name).read_bytes() == b"# old program\n", name
    assert (disk.src / ".venues.lock").exists()  # held: kept
    assert (disk.root / "logs/mirror.log").read_bytes() == b"old mirror log\n"
    assert (disk.root / "logs/copy-archive.log").read_bytes() == b"bulk copy log\n"
    assert not (disk.src / "mirror.log").exists()
    assert not (disk.mount / "copy-archive.log").exists()
    for rel in (KLINES, AGG, BYBIT, OKX, DVOL):
        assert (disk.root / rel).is_file(), rel
    report = receipt(disk, "prune-receipt.json")
    assert set(report["unmanaged_leftovers"]) >= {*PROGRAMS, ".venues.lock", "public-dvol"}
    assert report["source_removed"] is False
    assert report["counts"]["locks_deleted"] == len(history_move.ROOT_LOCKS) - 1


# ---------------------------------------------------------------- roll

TRADES_2020 = (
    "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2020-01.zip",
    "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2020-01.zip.CHECKSUM",
    "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2020-01.zip.public-history.ok.json",
    "data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2020-12-31.zip",
    "data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2020-12-31.zip.ok",
    "data/futures/um/daily/aggTrades/ETHUSDT/ETHUSDT-aggTrades-2020-06-01.zip.public-history.part",
    "data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2020-03-unsort.zip",
    "data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2020-03-unsort.zip.CHECKSUM",
    "bybit/trades/BTCUSDT/BTCUSDT2020-03-25.csv.gz",
    "okx/trades/BTC-USDT-SWAP/BTC-USDT-SWAP-trades-2020-12.zip",
    "kraken/trades/PF_XBTUSD/PF_XBTUSD-trades-2020-05.csv.gz",
    "kraken/trades/PF_XBTUSD/PF_XBTUSD-trades-2020-06-02.csv.gz",
)
TRADES_LATER = (
    "data/futures/um/monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2021-01.zip",
    "data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2026-06-14.zip",
    "bybit/trades/BTCUSDT/BTCUSDT2021-01-01.csv.gz",
    "bybit/trades/BTCUSDT/BTCUSDT2026-06-14.csv.gz",
    "okx/trades/BTC-USDT-SWAP/BTC-USDT-SWAP-trades-2021-10.zip",
    "kraken/trades/PF_XBTUSD/PF_XBTUSD-trades-2026-06-14.csv.gz",
)
TRADES_CURRENT = tuple(rel for rel in TRADES_LATER if "2026-" in rel)
# Binance Spark exports name no month: roll keeps and counts them (no year without guessing).
SPARK = "data/futures/um/monthly/aggTrades/BTCUSDT/part-00000-0fae7358-a956-4804-a6d4-1682c07a5127"
TRADES_UNDATED = (f"{SPARK}-c000.zip", f"{SPARK}-c000.zip.CHECKSUM")
NON_TRADE = (
    "data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2020-01.zip",
    "data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2020-01-01.zip",
    "data/futures/um/monthly/aggTrades/BTCUSDT/.history-x2020",
    "bybit/klines_1m/BTCUSDT/BTCUSDT-2020-01.csv.gz",
    "bybit/trades/BTCUSDT/notes-2020.txt",
    "okx/candles/ALLSWAP/allswap-candlesticks-2020-12-01.zip",
    "kraken/klines_1m/PF_XBTUSD/PF_XBTUSD-2020-05.csv.gz",
)
GB = 10**9


class Usage:
    """The history filesystem as roll sees it: total, used and available bytes."""

    def __init__(self) -> None:
        self.total = 5000 * GB
        self.used = 4000 * GB
        self.avail = 100 * GB + 1000  # 100 GB above the 1000-byte test floor

    def __call__(self, mount: str) -> tuple[int, int, int]:
        del mount
        return self.total, self.used, self.avail


@pytest.fixture
def usage(monkeypatch: pytest.MonkeyPatch) -> Usage:
    made = Usage()
    monkeypatch.setattr(history_move, "fs_usage", made)
    return made


@pytest.fixture
def rolled(disk: Disk, clock: Clock, usage: Usage) -> Disk:
    """An initialised history root (complete empty receipt 40 days ago) holding trade files."""
    assert cli(disk, "init") == 0
    for rel in (*TRADES_2020, *TRADES_LATER, *TRADES_UNDATED, *NON_TRADE):
        put(disk.root / rel, f"bytes of {rel}".encode())
    clock.now_ms, clock.step_ms = NOW_MS, 0
    usage.used = 4000 * GB
    return disk


def counter_row(sl: int = 0, sd: int = 0, bl: int = 0, bd: int = 0) -> dict[str, int]:
    return {
        "steady_landed": sl,
        "steady_deleted": sd,
        "backfill_landed": bl,
        "backfill_deleted": bd,
    }


def write_counters(disk: Disk, tool: str, rows: dict[int, dict[str, int]]) -> Path:
    """<root>/manifests/growth/<tool>.json as a data tool writes it: rows by days back from
    today (NOW_MS; 0 is today, which roll leaves out)."""
    folder = disk.root / history_move.GROWTH_DIR
    folder.mkdir(parents=True, exist_ok=True)
    days = {history_move.growth_day(NOW_MS - back * DAY_MS): row for back, row in rows.items()}
    body = {"schema": 1, "tool": tool, "updated_ms": NOW_MS, "days": days}
    path = folder / f"{tool}.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def steady(disk: Disk, days: int, per_day: int, *, tool: str = "venues") -> None:
    """A data tool that landed per_day steady bytes on each of the last `days` complete UTC days
    (and nothing yet today, as its last flush wrote it)."""
    rows = {back: counter_row(sl=per_day) for back in range(1, days + 1)}
    write_counters(disk, tool, rows | {0: counter_row()})


def ledger(disk: Disk) -> list[dict[str, Any]]:
    path = disk.root / history_move.ROLLING / "ledger.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def status(disk: Disk) -> dict[str, Any]:
    body = json.loads((disk.root / history_move.ROLLING / "status.json").read_bytes())
    assert isinstance(body, dict)
    return body


def present(disk: Disk, rels: tuple[str, ...]) -> list[str]:
    return [rel for rel in rels if (disk.root / rel).exists()]


def test_roll_takes_no_action_with_fewer_than_7_covered_days(rolled: Disk) -> None:
    steady(rolled, 6, 50 * GB)
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "measuring"
    assert status(rolled)["covered_days"] == 6
    assert present(rolled, TRADES_2020) == list(TRADES_2020)
    assert ledger(rolled) == []


def test_roll_takes_no_action_while_the_forecast_has_room(rolled: Disk) -> None:
    steady(rolled, 10, 1 * GB)  # 100 GB above the floor at 1 GB a day: 100 days
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "room"
    assert status(rolled)["days_left"] == 100
    assert present(rolled, TRADES_2020) == list(TRADES_2020)


def test_roll_deletes_exactly_the_oldest_complete_trade_year_on_all_venues(rolled: Disk) -> None:
    steady(rolled, 10, 10 * GB)  # 10 days left, below the 60-day forecast
    assert cli(rolled, "roll") == 0
    assert present(rolled, TRADES_2020) == []
    assert present(rolled, TRADES_LATER) == list(TRADES_LATER)
    assert present(rolled, NON_TRADE) == list(NON_TRADE)
    assert present(rolled, TRADES_UNDATED) == list(TRADES_UNDATED)
    start, complete = ledger(rolled)
    listing = "".join(f"{rel}\n" for rel in sorted(TRADES_2020)).encode()
    assert start["event"] == "start"
    assert start["year"] == 2020
    assert start["files"] == len(TRADES_2020)
    assert start["list_sha256"] == hashlib.sha256(listing).hexdigest()
    assert {venue: count for venue, (count, _bytes) in start["per_venue"].items()} == {
        "binance": 8,
        "bybit": 1,
        "okx": 1,
        "kraken": 2,
    }
    assert start["undated_kept"] == len(TRADES_UNDATED)
    assert (rolled.root / history_move.ROLLING / "roll-2020.list").read_bytes() == listing
    assert complete["event"] == "complete"
    assert complete["year"] == 2020
    assert complete["deleted_files"] == len(TRADES_2020)
    floor = json.loads((rolled.root / history_move.ROLLING / "floor-year.json").read_bytes())
    assert floor["earliest_trade_year"] == 2021
    assert status(rolled)["decision"] == "rolled-off"
    assert (start["trigger"], start["covered_days"], start["growth_bytes_per_day"]) == (
        "forecast",
        10,
        10 * GB,
    )


def test_roll_waits_for_prune_after_a_move_with_source_data(
    disk: Disk, clock: Clock, usage: Usage
) -> None:
    """A roll-off before prune-nvme would delete moved files prune still compares: roll waits
    (no action) until prune-receipt.json names the move receipt."""
    del usage  # fs_usage replaced: 100 GB above the floor, no full disk
    done = moved(disk)
    for rel in (*TRADES_2020, *TRADES_LATER):
        put(disk.root / rel, f"bytes of {rel}".encode())
    clock.now_ms, clock.step_ms = NOW_MS, 0
    steady(disk, 10, 10 * GB)  # 10 days left: a roll-off is due
    assert cli(disk, "roll") == 0
    assert status(disk)["decision"] == "waiting-prune"
    assert present(disk, TRADES_2020) == list(TRADES_2020)
    assert ledger(disk) == []
    seal(disk, AGG, done["completed_ms"] + 1)
    passes(disk, done["completed_ms"] + 1)
    assert prune(disk) == 0
    assert cli(disk, "roll") == 0
    assert status(disk)["decision"] == "rolled-off"
    assert present(disk, TRADES_2020) == []


def test_roll_never_deletes_the_current_year(rolled: Disk) -> None:
    for rel in (*TRADES_2020, *TRADES_LATER):
        if rel not in TRADES_CURRENT:
            (rolled.root / rel).unlink()
    steady(rolled, 10, 10 * GB)
    assert cli(rolled, "roll") == 1  # needed but impossible: a real failure
    assert present(rolled, TRADES_CURRENT) == list(TRADES_CURRENT)
    assert [row["event"] for row in ledger(rolled)] == ["error"]
    assert not (rolled.root / history_move.ROLLING / "floor-year.json").exists()


def test_roll_is_blocked_by_a_hold_naming_the_year(rolled: Disk) -> None:
    holds = rolled.root / history_move.HOLDS
    holds.mkdir()
    hold = {"schema": 1, "holder": "lab:job-7", "kind": "lab", "years": [2020], "reason": "lab"}
    (holds / "lab-job-7.json").write_text(json.dumps(hold), encoding="utf-8")
    steady(rolled, 10, 10 * GB)
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "held"
    assert status(rolled)["holders"] == ["lab:job-7"]
    assert present(rolled, TRADES_2020) == list(TRADES_2020)
    assert ledger(rolled) == []
    (holds / "lab-job-7.json").unlink()
    assert cli(rolled, "roll") == 0
    assert present(rolled, TRADES_2020) == []


def test_roll_refuses_a_malformed_hold(rolled: Disk) -> None:
    holds = rolled.root / history_move.HOLDS
    holds.mkdir()
    (holds / "broken.json").write_text("{not json", encoding="utf-8")
    steady(rolled, 10, 10 * GB)
    assert cli(rolled, "roll") == 1
    assert [row["event"] for row in ledger(rolled)] == ["error"]
    assert present(rolled, TRADES_2020) == list(TRADES_2020)


def test_roll_writes_the_ledger_and_floor_year_before_any_unlink(
    rolled: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    steady(rolled, 10, 10 * GB)
    seen: list[tuple[str, bool, bool]] = []
    original = os.unlink
    floor = rolled.root / history_move.ROLLING / "floor-year.json"

    def watched(path: Any, *args: Any, **kwargs: Any) -> None:
        rel = (
            str(Path(path).relative_to(rolled.root))
            if Path(path).is_relative_to(rolled.root)
            else ""
        )
        if rel in TRADES_2020:
            started = [row for row in ledger(rolled) if row.get("event") == "start"]
            seen.append((rel, bool(started), floor.exists()))
        original(path, *args, **kwargs)

    monkeypatch.setattr(os, "unlink", watched)
    assert cli(rolled, "roll") == 0
    assert sorted(rel for rel, _started, _floor in seen) == sorted(TRADES_2020)
    assert all(started and floored for _rel, started, floored in seen)


def test_a_trade_file_that_lands_just_before_the_floor_write_is_rolled_off_too(
    rolled: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PR2 integrated review (fix-verify finding 3): roll listed the year's files before it wrote
    floor-year.json, so a file of that year a trade tool published in between (it had read the
    old floor) was never deleted: an orphan of a rolled year, which the next roll spends its
    one-year step on. The year is listed again after the floor write; the completion row counts
    the late file (listed_files) while the start row keeps its own listing."""
    steady(rolled, 10, 10 * GB)
    late = "bybit/trades/ETHUSDT/ETHUSDT2020-11-30.csv.gz"
    write_floor = history_move.Roller.floor_year

    def landing_first(roller: history_move.Roller, year: int) -> None:
        put(rolled.root / late, b"published before the floor moved")
        write_floor(roller, year)

    monkeypatch.setattr(history_move.Roller, "floor_year", landing_first)
    assert cli(rolled, "roll") == 0
    assert present(rolled, (*TRADES_2020, late)) == []
    assert present(rolled, TRADES_LATER) == list(TRADES_LATER)
    start, complete = ledger(rolled)
    assert start["files"] == len(TRADES_2020)
    assert complete["listed_files"] == complete["deleted_files"] == len(TRADES_2020) + 1


def test_roll_with_a_failing_guard_deletes_nothing(rolled: Disk) -> None:
    steady(rolled, 10, 10 * GB)
    (rolled.mount / ".trader-history-disk").write_text("another disk\n", encoding="utf-8")
    before = tree(rolled.mount)
    assert cli(rolled, "roll") == 0  # waits for the disk; not a roll-off failure
    assert tree(rolled.mount) == before


def test_roll_resumes_an_interrupted_roll_off(
    rolled: Disk, usage: Usage, monkeypatch: pytest.MonkeyPatch
) -> None:
    steady(rolled, 10, 10 * GB)
    original = os.unlink
    calls: list[str] = []

    def failing(path: Any, *args: Any, **kwargs: Any) -> None:
        if "trades" in str(path) or "aggTrades" in str(path):
            calls.append(str(path))
            if len(calls) == 3:
                raise OSError(errno.EIO, "Input/output error")
        original(path, *args, **kwargs)

    monkeypatch.setattr(os, "unlink", failing)
    assert cli(rolled, "roll") == 1
    assert [row["event"] for row in ledger(rolled)] == ["start", "error"]
    assert 0 < len(present(rolled, TRADES_2020)) < len(TRADES_2020)
    monkeypatch.setattr(os, "unlink", original)
    usage.avail = 4000 * GB  # plenty of room now: the unfinished year is still completed
    sampled = usage_rows(rolled)
    assert cli(rolled, "roll") == 0
    assert usage_rows(rolled) == sampled + 1  # the resuming run took its sample too (item D)
    assert [row["event"] for row in ledger(rolled)] == ["start", "error", "complete"]
    assert present(rolled, TRADES_2020) == []
    assert present(rolled, TRADES_LATER) == list(TRADES_LATER)
    assert status(rolled)["decision"] == "finished-unfinished-roll-off"


LAB_HOLD_2020 = {"schema": 1, "holder": "lab:job-9", "kind": "lab", "years": [2020], "reason": "x"}


def usage_rows(disk: Disk) -> int:
    return len((disk.root / history_move.ROLLING / "usage.jsonl").read_bytes().splitlines())


def test_a_resumed_roll_off_reads_the_holds_before_its_first_unlink(
    rolled: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Item D: a hold naming the year of an unfinished roll-off closes it (aborted-held) instead
    of keeping it open for ever; that run samples first and floor-year.json is not written."""
    steady(rolled, 10, 10 * GB)
    original = os.unlink

    def failing(path: Any, *args: Any, **kwargs: Any) -> None:
        if Path(path).is_relative_to(rolled.root) and "rades" in str(path):
            raise OSError(errno.EIO, "Input/output error")
        original(path, *args, **kwargs)

    monkeypatch.setattr(os, "unlink", failing)
    assert cli(rolled, "roll") == 1  # interrupted before its first deletion
    monkeypatch.setattr(os, "unlink", original)
    floor = rolled.root / history_move.ROLLING / "floor-year.json"
    floor_before = floor.read_bytes()  # written right before the failed first unlink
    holds = rolled.root / history_move.HOLDS
    holds.mkdir()
    (holds / "lab-job-9.json").write_text(json.dumps(LAB_HOLD_2020), encoding="utf-8")
    sampled = usage_rows(rolled)
    assert cli(rolled, "roll") == 0
    assert usage_rows(rolled) == sampled + 1
    assert status(rolled)["decision"] == "held"
    assert status(rolled)["aborted"] is status(rolled)["resumed"] is True
    assert present(rolled, TRADES_2020) == list(TRADES_2020)
    assert [row["event"] for row in ledger(rolled)] == ["start", "error", "aborted-held"]
    assert ledger(rolled)[-1]["holders"] == ["lab:job-9"]
    assert history_move.unfinished_year(ledger(rolled)) is None
    assert floor.read_bytes() == floor_before
    (holds / "lab-job-9.json").unlink()
    assert cli(rolled, "roll") == 0  # a fresh roll-off of the same oldest year
    assert status(rolled)["decision"] == "rolled-off"
    assert present(rolled, TRADES_2020) == []
    assert [row["event"] for row in ledger(rolled)][-2:] == ["start", "complete"]


def test_a_roll_off_reads_the_holds_again_right_before_its_first_unlink(
    rolled: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A lab job registers the year after the first holds read and before any deletion: the
    roll-off is closed with an aborted-held row, floor-year.json is not written and nothing stays
    open, so the runs while the hold lasts sample and decide afresh (item D)."""
    steady(rolled, 10, 10 * GB)
    holds = rolled.root / history_move.HOLDS
    holds.mkdir()
    original = history_move.read_holds
    reads: list[int] = []

    def late_hold(root: Path) -> list[dict[str, Any]]:
        found = original(root)
        reads.append(len(found))
        if len(reads) == 1:
            (holds / "lab-job-9.json").write_text(json.dumps(LAB_HOLD_2020), encoding="utf-8")
        return found

    monkeypatch.setattr(history_move, "read_holds", late_hold)
    floor = rolled.root / history_move.ROLLING / "floor-year.json"
    assert cli(rolled, "roll") == 0
    assert reads == [0, 1]
    assert status(rolled)["decision"] == "held"
    assert status(rolled)["aborted"] is True
    assert present(rolled, TRADES_2020) == list(TRADES_2020)
    assert [row["event"] for row in ledger(rolled)] == ["start", "aborted-held"]
    assert not floor.exists()
    sampled = usage_rows(rolled)
    assert cli(rolled, "roll") == 0  # the hold lasts: held again, sampled, nothing resumed
    assert usage_rows(rolled) == sampled + 1
    assert status(rolled)["decision"] == "held"
    assert "aborted" not in status(rolled)
    assert [row["event"] for row in ledger(rolled)] == ["start", "aborted-held"]
    assert not floor.exists()
    (holds / "lab-job-9.json").unlink()
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "rolled-off"
    assert present(rolled, TRADES_2020) == []
    assert [row["event"] for row in ledger(rolled)] == [
        "start",
        "aborted-held",
        "start",
        "complete",
    ]
    assert json.loads(floor.read_bytes())["earliest_trade_year"] == 2021


def test_roll_is_busy_not_failed_while_another_command_holds_the_lock(rolled: Disk) -> None:
    steady(rolled, 10, 10 * GB)
    with (rolled.run / history_move.LOCK_NAME).open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert cli(rolled, "roll") == 0
        assert cli(rolled, "copy") == 1  # the other commands still refuse
    assert present(rolled, TRADES_2020) == list(TRADES_2020)
    assert "BUSY" in (rolled.run / history_move.LOG_NAME).read_text(encoding="utf-8")
    assert cli(rolled, "roll") == 0
    assert present(rolled, TRADES_2020) == []


def test_backfill_bytes_never_count_as_growth(rolled: Disk) -> None:
    """ROLL-GROWTH-COUNTERS: only steady counts enter the forecast. 400 GB of backfill a day
    (a whole-history download) beside 1 GB of steady growth leaves 100 days: room; counted as
    growth it would roll off a year at once (data loss)."""
    rows = {back: counter_row(sl=GB, bl=400 * GB, bd=3 * GB) for back in range(1, 11)}
    write_counters(rolled, "archive", rows)
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "room"
    assert (status(rolled)["growth_bytes_per_day"], status(rolled)["days_left"]) == (GB, 100)
    assert present(rolled, TRADES_2020) == list(TRADES_2020)
    assert ledger(rolled) == []


def test_steady_growth_of_every_tool_adds_up_and_triggers_the_forecast(rolled: Disk) -> None:
    """The steady counts of mirror, venues and archive add up; each alone leaves room."""
    for tool in ("mirror", "venues", "archive"):
        steady(rolled, 10, 1 * GB, tool=tool)  # 1 GB a day each: 100 days alone, 33 together
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "rolled-off"
    start = ledger(rolled)[0]
    assert (start["trigger"], start["growth_bytes_per_day"], start["covered_days"]) == (
        "forecast",
        3 * GB,
        10,
    )
    assert present(rolled, TRADES_2020) == []


def test_deletions_of_steady_files_reduce_the_growth(rolled: Disk) -> None:
    """A daily file deleted after its monthly landed is no growth: 10 GB landed and 9.5 GB
    deleted a day is 0.5 GB of growth, 200 days above the floor; landed alone it would roll."""
    rows = {back: counter_row(sl=10 * GB, sd=9 * GB + GB // 2) for back in range(1, 11)}
    write_counters(rolled, "mirror", rows)
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "room"
    assert status(rolled)["days_left"] == 200
    shrinking = {back: counter_row(sl=GB, sd=2 * GB) for back in range(1, 11)}
    write_counters(rolled, "mirror", shrinking)
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "not-growing"
    assert present(rolled, TRADES_2020) == list(TRADES_2020)


def test_a_full_disk_rolls_off_a_year_whatever_the_coverage(rolled: Disk, usage: Usage) -> None:
    """Below rolling.full_margin_bytes above the floor a year goes even with no counters at all:
    a full disk always frees a year."""
    usage.avail = 1000 + 20 * GB - 1  # one byte below the 20 GB margin above the 1000-byte floor
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "rolled-off"
    start = ledger(rolled)[0]
    assert (start["trigger"], start["covered_days"], start["year"]) == ("full", 0, 2020)
    assert present(rolled, TRADES_2020) == []
    assert present(rolled, TRADES_LATER) == list(TRADES_LATER)
    usage.avail += 1  # exactly at the margin: no full disk, and nothing measured yet
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "measuring"
    assert present(rolled, TRADES_LATER) == list(TRADES_LATER)


def test_the_full_margin_is_the_configs(rolled: Disk, usage: Usage) -> None:
    usage.avail = 1000 + 5 * GB  # 5 GB above the floor
    rolled.cfg["rolling"]["full_margin_bytes"] = GB  # the schema's minimum
    rolled.write_config()
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "measuring"
    rolled.cfg["rolling"]["full_margin_bytes"] = 5 * GB + 1
    rolled.write_config()
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "rolled-off"
    assert status(rolled)["full_margin_bytes"] == 5 * GB + 1


def test_the_old_deadlock_at_the_floor_ends_in_a_roll_off(rolled: Disk, usage: Usage) -> None:
    """The floor is reached and nothing downloads: the backfill waits for space and every pass
    of the tools counts nothing. Before, roll waited for usage samples without a backfill hold
    while the tools waited for space (and a stale hold or stamp kept roll measuring for ever);
    now the full-disk trigger frees the oldest year, a stale hold stamp left by an older version
    is no hold, and the next run decides again from the measured free space."""
    usage.avail = 1000  # at the floor
    for tool in ("mirror", "venues", "archive"):
        write_counters(rolled, tool, {back: counter_row() for back in range(31)})
    holds = rolled.root / history_move.HOLDS
    holds.mkdir()
    stale = {"schema": 1, "holder": "archive", "last_ms": NOW_MS - DAY_MS}
    (holds / "archive-backfill.lastheld").write_text(json.dumps(stale), encoding="utf-8")
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "rolled-off"
    assert (status(rolled)["covered_days"], status(rolled)["growth_bytes_per_day"]) == (30, 0)
    assert ledger(rolled)[0]["trigger"] == "full"
    assert present(rolled, TRADES_2020) == []
    usage.avail = 1000 + 500 * GB  # the year freed its space
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "not-growing"
    assert present(rolled, TRADES_LATER) == list(TRADES_LATER)
    assert [row["event"] for row in ledger(rolled)] == ["start", "complete"]


def test_a_lab_hold_still_blocks_its_year_on_a_full_disk(rolled: Disk, usage: Usage) -> None:
    usage.avail = 1000
    holds = rolled.root / history_move.HOLDS
    holds.mkdir()
    (holds / "lab-job-9.json").write_text(json.dumps(LAB_HOLD_2020), encoding="utf-8")
    assert cli(rolled, "roll") == 0
    assert (status(rolled)["decision"], status(rolled)["trigger"]) == ("held", "full")
    assert status(rolled)["holders"] == ["lab:job-9"]
    assert present(rolled, TRADES_2020) == list(TRADES_2020)
    assert ledger(rolled) == []


@pytest.mark.parametrize(
    "hold",
    [
        {"schema": 1, "holder": "archive", "kind": "backfill", "years": [], "reason": "plan"},
        {"schema": 1, "holder": "venues/bybit", "kind": "backfill", "years": [2020], "reason": "x"},
        {"schema": 1, "holder": "lab:job-1", "kind": "lab", "years": [], "reason": "no year"},
    ],
    ids=["backfill-no-years", "backfill-with-years", "lab-without-a-year"],
)
def test_a_backfill_hold_or_a_hold_without_a_year_is_refused(
    rolled: Disk, hold: dict[str, Any]
) -> None:
    """Holds are for lab and learning jobs only: the kind "backfill" is no longer accepted."""
    holds = rolled.root / history_move.HOLDS
    holds.mkdir()
    (holds / "old.json").write_text(json.dumps(hold), encoding="utf-8")
    steady(rolled, 10, 10 * GB)
    assert history_move.hold_ok(hold) is False
    assert cli(rolled, "roll") == 1
    assert [row["event"] for row in ledger(rolled)] == ["error"]
    assert present(rolled, TRADES_2020) == list(TRADES_2020)


def test_steady_growth_counts_the_complete_days_of_the_window_any_tool_covers() -> None:
    def day(back: int) -> str:
        return history_move.growth_day(NOW_MS + 5 * 3_600_000 - back * DAY_MS)

    now = NOW_MS + 5 * 3_600_000  # 05:00 of 2026-06-15
    counters = {
        "mirror": {day(0): counter_row(sl=999), day(1): counter_row(sl=10), day(3): counter_row()},
        "venues": {
            day(1): counter_row(sl=20, sd=4, bl=7000),
            day(2): counter_row(sl=6, bd=9000),
            day(30): counter_row(sl=30),
            day(31): counter_row(sl=500),  # before the 30-day window
        },
    }
    # today (999) and day 31 are left out; days 1, 2, 3 and 30 are covered: (10 + 16 + 6 + 30) / 4
    assert history_move.steady_growth(counters, now, 30) == (62 / 4, 4)
    assert history_move.steady_growth(counters, now, 2) == (32 / 2, 2)
    assert history_move.steady_growth({}, now, 30) == (0.0, 0)
    assert history_move.steady_growth({"mirror": {day(0): counter_row(sl=5)}}, now, 30) == (0.0, 0)


def test_roll_counters_survive_its_runs_and_a_restart_of_the_tools(rolled: Disk) -> None:
    """roll only reads the counters: every run (a restart of roll included) forecasts from the
    same files the tools keep adding to."""
    path = history_move.GROWTH_DIR
    steady(rolled, 10, 1 * GB)
    before = (rolled.root / path / "venues.json").read_bytes()
    assert cli(rolled, "roll") == 0
    assert cli(rolled, "roll") == 0
    assert (rolled.root / path / "venues.json").read_bytes() == before
    assert status(rolled)["decision"] == "room"


MALFORMED_COUNTERS: dict[str, object] = {
    "torn": b'{"schema": 1, "tool": "venues", "updated_ms": 1, "days": {',
    "another tool": {"schema": 1, "tool": "mirror", "updated_ms": 1, "days": {}},
    "schema 2": {"schema": 2, "tool": "venues", "updated_ms": 1, "days": {}},
    "negative": {
        "schema": 1,
        "tool": "venues",
        "updated_ms": 1,
        "days": {"2026-06-14": counter_row(sl=-1)},
    },
    "text count": {
        "schema": 1,
        "tool": "venues",
        "updated_ms": 1,
        "days": {"2026-06-14": counter_row() | {"steady_landed": "9"}},
    },
    "bad day": {"schema": 1, "tool": "venues", "updated_ms": 1, "days": {"14.06.2026": {}}},
    "too deep": b"[" * 5000 + b"]" * 5000,
    "too big": b" " * (1 << 20) + b"{}",
    "a list": b"[]",
}


@pytest.mark.parametrize("case", sorted(MALFORMED_COUNTERS))
def test_malformed_counters_never_crash_roll_and_are_logged_and_left_out(
    rolled: Disk, case: str
) -> None:
    """A tool's counters that cannot be read are left out, logged and listed in status.json; the
    forecast goes on from the other tools (here mirror's 10 GB a day: a roll-off)."""
    folder = rolled.root / history_move.GROWTH_DIR
    folder.mkdir(parents=True)
    body = MALFORMED_COUNTERS[case]
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    (folder / "venues.json").write_bytes(data)
    steady(rolled, 10, 10 * GB, tool="mirror")
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "rolled-off"
    assert set(status(rolled)["growth_unreadable"]) == {"venues"}
    log = (rolled.run / history_move.LOG_NAME).read_text(encoding="utf-8")
    assert "roll: growth counters of venues left out" in log


def test_counters_that_are_a_symlink_folder_or_fifo_are_left_out_without_blocking(
    rolled: Disk,
) -> None:
    folder = rolled.root / history_move.GROWTH_DIR
    folder.mkdir(parents=True)
    rolled.run.mkdir(exist_ok=True)
    good = rolled.run / "good.json"
    good.write_text(
        json.dumps({"schema": 1, "tool": "venues", "updated_ms": 1, "days": {}}), encoding="utf-8"
    )
    (folder / "venues.json").symlink_to(good)
    (folder / "mirror.json").mkdir()
    os.mkfifo(folder / "archive.json")
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "measuring"
    assert set(status(rolled)["growth_unreadable"]) == {"venues", "mirror", "archive"}


def test_trade_patterns_cover_the_four_venue_layouts_only() -> None:
    for rel in TRADES_2020:
        assert any(pattern.fullmatch(rel) for _venue, _tree, pattern in history_move.TRADE_TREES), (
            rel
        )
    for rel in (*NON_TRADE, *TRADES_UNDATED):
        assert not any(
            pattern.fullmatch(rel) for _venue, _tree, pattern in history_move.TRADE_TREES
        ), rel
    assert all(history_move.BINANCE_UNDATED.fullmatch(rel) for rel in TRADES_UNDATED)


# ---------------------------------------------------------------- the guard before every file


def pull_disk(disk: Disk) -> None:
    """The history disk goes away mid-run: its marker no longer names it (guard item 2 fails)."""
    (disk.mount / ".trader-history-disk").write_text("pulled\n", encoding="utf-8")


def pull_after_first_unlink(monkeypatch: pytest.MonkeyPatch, disk: Disk, under: Path) -> list[str]:
    """After the first unlink of a path below `under`, the disk is pulled; returns those unlinks."""
    original = os.unlink
    done: list[str] = []

    def unlink(path: Any, *args: Any, **kwargs: Any) -> None:
        original(path, *args, **kwargs)
        if Path(path).is_relative_to(under):
            done.append(str(path))
            if len(done) == 1:
                pull_disk(disk)

    monkeypatch.setattr(os, "unlink", unlink)
    return done


def root_files(disk: Disk) -> list[str]:
    return sorted(
        str(path.relative_to(disk.root)) for path in disk.root.rglob("*") if path.is_file()
    )


def test_copy_checks_the_guard_before_every_file(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    original = history_move.copy_bytes
    copied: list[str] = []

    def pulled_after_first(source: Path, target: Path) -> int:
        result = original(source, target)
        copied.append(str(source.relative_to(disk.src)))
        pull_disk(disk)
        return result

    monkeypatch.setattr(history_move, "copy_bytes", pulled_after_first)
    assert cli(disk, "copy") == 1
    assert len(copied) == 1
    assert root_files(disk) == copied  # the file whose guard passed, nothing after it


def test_verify_checks_the_guard_before_every_changed_file(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    assert cli(disk, "copy") == 0
    original = history_move.verify_one

    def pulled_after_first(
        root: Path, rel: str, info: os.stat_result, records: Any
    ) -> dict[str, Any]:
        row = original(root, rel, info, records)
        pull_disk(disk)
        return row

    monkeypatch.setattr(history_move, "verify_one", pulled_after_first)
    assert cli(disk, "verify") == 1
    ledger_rows = (disk.root / history_move.MOVE / "verify.jsonl").read_bytes().splitlines()
    assert len(ledger_rows) == 1
    assert not (disk.root / history_move.MOVE / "verify-receipt.json").exists()


def test_verify_checks_the_guard_before_every_gone_row(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    assert cli(disk, "copy") == 0
    assert cli(disk, "verify") == 0
    ledger_path = disk.root / history_move.MOVE / "verify.jsonl"
    written = ledger_path.read_bytes()
    for rel in (DVOL, OKX):  # verified, then deleted at the source: two gone rows are due
        (disk.src / rel).unlink()
    original = history_move.part_files

    def pulled_at_the_end(
        base: Path, skip: frozenset[str] = history_move.SKIP
    ) -> Iterator[tuple[str, os.stat_result]]:
        yield from original(base, skip)
        pull_disk(disk)  # after the walk, before the first gone row

    monkeypatch.setattr(history_move, "part_files", pulled_at_the_end)
    assert cli(disk, "verify") == 1
    assert ledger_path.read_bytes() == written


def test_final_checks_the_guard_before_every_destination_removal(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_source(disk.src)
    assert cli(disk, "init") == 0
    assert cli(disk, "copy") == 0
    assert cli(disk, "verify") == 0
    first = "bybit/klines_1m/BTCUSDT/BTCUSDT-2025-03.csv.gz.tmp"
    second = "okx/candles/ALLSWAP/.copy-tmp-allswap-candlesticks-2025-03-01.zip"
    for rel in (first, second):
        put(disk.root / rel, b"destination only")
    removed = pull_after_first_unlink(monkeypatch, disk, disk.root)
    assert cli(disk, "final") == 1
    assert removed == [str(disk.root / first)]
    assert (disk.root / second).exists()
    assert not (disk.root / history_move.MOVE / "receipt.json").exists()


def test_prune_checks_the_guard_before_every_nvme_deletion(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    ready_to_prune(disk)
    before = source_files(disk)
    deleted = pull_after_first_unlink(monkeypatch, disk, disk.src)
    assert prune(disk) == 1
    assert len(deleted) == 1
    assert sorted(set(before) - set(source_files(disk))) == [
        str(Path(deleted[0]).relative_to(disk.src))
    ]
    for rel in (CM_FILE, "mirror.log", *history_move.ROOT_LOCKS):
        assert (disk.src / rel).exists(), rel  # the later phases never ran
    assert not (disk.root / history_move.MOVE / "prune-receipt.json").exists()


def test_prune_checks_the_guard_before_every_coin_m_deletion(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    second = "data/futures/cm/monthly/klines/BTCUSD_PERP/1m/BTCUSD_PERP-1m-2025-02.zip"
    put(disk.src / second, b"coin-margined")
    ready_to_prune(disk)
    deleted = pull_after_first_unlink(monkeypatch, disk, disk.src / history_move.CM)
    assert prune(disk) == 1
    assert deleted == [str(disk.src / CM_FILE)]
    assert (disk.src / second).exists()
    assert (disk.src / "mirror.log").exists()


def test_roll_checks_the_guard_before_every_trade_file(
    rolled: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    steady(rolled, 10, 10 * GB)
    deleted = pull_after_first_unlink(monkeypatch, rolled, rolled.root)
    assert cli(rolled, "roll") == 1
    assert len(deleted) == 1
    assert len(present(rolled, TRADES_2020)) == len(TRADES_2020) - 1
    assert [row["event"] for row in ledger(rolled)] == ["start"]


FOREIGN_SHIFT = 5


def foreign_device(monkeypatch: pytest.MonkeyPatch, *folders: Path) -> None:
    """Every path at or below folders reads as another filesystem (a mount below the tree)."""
    inner = history_move.device_of

    def device(path: Path) -> int:
        resolved = Path(os.path.realpath(path))
        foreign = any(resolved == folder or resolved.is_relative_to(folder) for folder in folders)
        return inner(path) + (FOREIGN_SHIFT if foreign else 0)

    monkeypatch.setattr(history_move, "device_of", device)


def test_remove_empty_dirs_reads_each_folder_device_before_entering_and_before_rmdir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Item C: a folder of another filesystem is never entered or removed, and one whose device
    changes after it was entered is not removed either."""
    top = tmp_path.resolve() / "top"
    for rel in ("a/b/c", "a/mnt/inner", "d", "e"):
        (top / rel).mkdir(parents=True)
    foreign_device(monkeypatch, top / "a/mnt")
    shifted = history_move.device_of
    turned = top / "e"
    reads: list[Path] = []

    def turning(path: Path) -> int:
        if Path(path) == turned:
            reads.append(turned)
            return shifted(path) + (FOREIGN_SHIFT if len(reads) > 1 else 0)
        return shifted(path)

    monkeypatch.setattr(history_move, "device_of", turning)
    assert history_move.remove_empty_dirs(top, top.lstat().st_dev) == 3  # c, b and d
    assert (top / "a/mnt/inner").is_dir()
    assert turned.is_dir()
    assert len(reads) == 2  # read when entered and again right before its rmdir
    assert (top / "a").is_dir()  # still holds the other filesystem's folder
    assert not any((top / rel).exists() for rel in ("a/b", "d"))


def test_prune_removes_no_folder_of_another_filesystem_below_the_source(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    ready_to_prune(disk)
    mounts = (disk.src / "data/futures/cm/mnt", disk.src / "public-dvol/mnt")
    for folder in mounts:
        folder.mkdir()
    foreign_device(monkeypatch, *mounts)
    assert prune(disk) == 0
    assert all(folder.is_dir() for folder in mounts)
    assert not (disk.src / CM_FILE).exists()
    assert not (disk.src / "data/futures/um").exists()  # emptied folders of the source went
    assert "public-dvol" in receipt(disk, "prune-receipt.json")["unmanaged_leftovers"]


def test_roll_removes_no_empty_folder_of_another_filesystem(
    rolled: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    steady(rolled, 10, 10 * GB)
    mount = rolled.root / "bybit/trades/mnt"
    mount.mkdir()
    foreign_device(monkeypatch, mount)
    assert cli(rolled, "roll") == 0
    assert status(rolled)["decision"] == "rolled-off"
    assert mount.is_dir()
    assert not (rolled.root / "data/futures/um/daily/aggTrades/ETHUSDT").exists()  # emptied


def test_prune_keeps_an_old_log_and_lock_that_are_not_on_the_source_filesystem(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A log or root lock below the source that reads as another filesystem right before its
    unlink is kept and listed, never deleted; the others still go."""
    ready_to_prune(disk)
    log, lock = disk.src / "mirror.log", disk.src / history_move.ROOT_LOCKS[0]
    assert log.is_file()
    assert lock.is_file()
    foreign_device(monkeypatch, log, lock)
    assert prune(disk) == 0
    assert log.read_bytes()
    assert lock.exists()
    report = receipt(disk, "prune-receipt.json")
    # ready_to_prune holds no root lock, so only the foreign one stays.
    assert report["counts"]["locks_deleted"] == len(history_move.ROOT_LOCKS) - 1


def test_prune_fsyncs_each_log_copy_before_deleting_its_original(
    disk: Disk, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(disk.mount / "copy-archive.log", b"bulk copy log\n")
    ready_to_prune(disk)
    synced: set[str] = set()
    seen: list[tuple[str, bool]] = []
    real_fsync, real_unlink = os.fsync, os.unlink

    def fsync(fd: int) -> None:
        synced.add(str(Path(f"/proc/self/fd/{fd}").readlink()))
        real_fsync(fd)

    def unlink(path: Any, *args: Any, **kwargs: Any) -> None:
        name = Path(path).name
        if name in {"mirror.log", "copy-archive.log"}:
            seen.append((name, str(disk.root / "logs" / name) in synced))
        real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(os, "unlink", unlink)
    assert prune(disk) == 0
    assert sorted(seen) == [("copy-archive.log", True), ("mirror.log", True)]
