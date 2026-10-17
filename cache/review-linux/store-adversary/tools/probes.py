"""Store adversary probes (review of Linux port L2/L3). Runs as root in a throwaway runner container
with CAP_SYS_ADMIN (bind mounts, tmpfs), network none. Usage: python -B probes.py BASE NAME..."""

import json
import os
import signal
import sqlite3
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/src/src")

from trader.store import (  # noqa: E402
    CheckpointMode,
    DatabaseSettings,
    Store,
    StoreError,
    SynchronousMode,
    WriterLock,
    WriterLockHeldError,
    core_database_settings,
    market_database_settings,
    resolve_database_file,
)
from trader.store.volume import SystemMounts, mount_of, parse_mount_table, require_local_disk  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402

BASE = Path(sys.argv[1])
CLOCK = ManualClock(1_791_504_000 * 10**9)
ENV = {"PATH": os.environ["PATH"], "PYTHONPATH": "/src/src", "HOME": "/tmp"}


def report(name: str, **values: object) -> None:
    print("PROBE", name, json.dumps(values, default=str, sort_keys=True), flush=True)


def sh(*cmd: str) -> tuple[int, str]:
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return done.returncode, (done.stdout + done.stderr).strip()


def attempt(func):  # noqa: ANN001, ANN201
    try:
        return ("OK", func())
    except StoreError as exc:
        return ("REFUSED", f"{exc.refusal.value}: {exc.message[:160]}")
    except Exception as exc:  # noqa: BLE001
        return ("ERROR", f"{type(exc).__name__}: {exc}"[:200])


def posix_locks_on(path: Path) -> list[str]:
    inode = path.stat().st_ino
    found = []
    for line in Path("/proc/locks").read_text().splitlines():
        fields = line.split()
        if "->" in fields:
            continue
        dev_ino = [f for f in fields if f.count(":") == 2]
        if dev_ino and int(dev_ino[0].rsplit(":", 1)[1]) == inode:
            found.append(" ".join(fields[1:5]))
    return found


# --- P1: a sidecar that is a hard link of another file ---------------------------------------------
def p1_hardlinked_sidecar() -> None:
    d = BASE / "p1"
    d.mkdir()
    store = Store(CLOCK)
    market = store.open_writer(market_database_settings(d))
    market.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    for i in range(50):
        market.execute("INSERT INTO t (v) VALUES (?)", (f"precious-{i}",))
    market.checkpoint(CheckpointMode.TRUNCATE)
    before = (d / "market.db").stat().st_size
    head_before = (d / "market.db").read_bytes()[:16]
    os.link(d / "market.db", d / "core.db.writer-lock")  # planted before core starts
    core = attempt(lambda: store.open_writer(core_database_settings(d)))
    after = (d / "market.db").stat().st_size
    head_after = (d / "market.db").read_bytes()[:60]
    sw1 = store.verify_handles()[0]
    report(
        "P1-hardlinked-sidecar",
        core_open=core[0],
        market_size_before=before,
        market_head_before=head_before,
        market_size_after=after,
        market_head_after=head_after,
        sw1=sw1.status.value,
        sw1_evidence=sw1.evidence[:200],
    )
    attempt(store.close)
    (d / "core.db.writer-lock").unlink()
    check = attempt(
        lambda: sqlite3.connect(d / "market.db").execute("PRAGMA integrity_check").fetchall()
    )
    count = attempt(
        lambda: sqlite3.connect(d / "market.db").execute("SELECT count(*) FROM t").fetchall()
    )
    report("P1-hardlinked-sidecar-after-close", integrity=check, rows=count,
           size=(d / "market.db").stat().st_size)


# --- P2: a file bind mount on the same file system ------------------------------------------------
def p2_same_fs_file_bind_mount() -> None:
    d = BASE / "p2"
    (d / "state").mkdir(parents=True)
    (d / "tool").mkdir()
    store = Store(CLOCK)
    writer = store.open_writer(core_database_settings(d / "state"))
    writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    alias = d / "tool" / "core.db"
    alias.write_bytes(b"")
    code, out = sh("mount", "--bind", str(d / "state" / "core.db"), str(alias))
    real = resolve_database_file(d / "state" / "core.db", create=False)
    resolved = attempt(lambda: resolve_database_file(alias, create=False).key)
    lock = WriterLock(alias, CLOCK)
    acquired = attempt(lambda: lock.acquire().previous_exit_unclean)
    sidecars = sorted(str(p) for p in d.rglob("*.writer-lock"))
    problems = attempt(lambda: resolve_database_file(alias, create=False).problems())
    via_store = attempt(
        lambda: Store(CLOCK).open_writer(
            DatabaseSettings(path=alias, synchronous=SynchronousMode.FULL)
        )
    )
    report(
        "P2-same-fs-file-bind-mount",
        mount=(code, out),
        real_key=real.key,
        alias_resolved=resolved,
        writer_lock_on_alias=acquired,
        both_locks_held=(writer.lock_still_held(), lock.verify_still_held()),
        sidecars=sidecars,
        alias_problems=problems,
        store_route=via_store,
    )
    if lock.held:
        # The maintenance tool now opens SQLite on its name: its own -wal and -shm.
        conn = sqlite3.connect(alias, autocommit=True)
        conn.execute("PRAGMA journal_mode=WAL").fetchall()
        conn.execute("INSERT INTO t (v) VALUES ('from-tool')")
        writer.execute("INSERT INTO t (v) VALUES ('from-core')")
        wal_files = sorted(str(p) for p in d.rglob("*-wal"))
        report("P2-two-wals", wal_files=wal_files)
        conn.close()
        lock.release()
    attempt(store.close)
    sh("umount", str(alias))


# --- P3: a mount hidden under a later mount on an ancestor ------------------------------------------
def p3_shadowed_mount() -> None:
    top = BASE.parent / "p3top"  # outside BASE: the tmpfs goes on top of it
    (top / "state").mkdir(parents=True)
    ext = BASE / "p3ext"
    ext.mkdir()
    r1 = sh("mount", "--bind", str(ext), str(top / "state"))
    r2 = sh("mount", "-t", "tmpfs", "-o", "size=8m", "tmpfs", str(top))
    (top / "state").mkdir()
    entries = parse_mount_table(SystemMounts().read_mount_table())
    chosen = mount_of(str(top / "state" / "core.db"), entries)
    dev = os.stat(top / "state").st_dev
    actual = [e for e in entries if e.device == f"{os.major(dev)}:{os.minor(dev)}"]
    assessment = attempt(lambda: require_local_disk(top / "state" / "core.db").model_dump())
    store = Store(CLOCK)
    opened = attempt(lambda: store.open_writer(core_database_settings(top / "state")) and "opened")
    file_dev = os.stat(top / "state" / "core.db").st_dev if (top / "state" / "core.db").exists() else None
    report(
        "P3-shadowed-mount",
        mounts=(r1, r2),
        chosen=chosen.model_dump() if chosen else None,
        directory_device=f"{os.major(dev)}:{os.minor(dev)}",
        mount_with_that_device=[e.model_dump() for e in actual],
        require_local_disk=assessment,
        store_open_writer=opened,
        db_file_device=(os.major(file_dev), os.minor(file_dev)) if file_dev else None,
        volume_assessments=[a.model_dump() for a in store.volume_assessments],
    )
    attempt(store.close)
    sh("umount", str(top))
    sh("umount", str(top / "state"))


# --- P4: a -wal (and a sidecar) name that is a mount point of a tmpfs file --------------------------
def p4_wal_on_tmpfs() -> None:
    d = BASE / "p4"
    d.mkdir()
    shm = Path("/dev/shm/p4-core.db-wal")
    shm.write_bytes(b"")
    (d / "core.db-wal").write_bytes(b"")
    r = sh("mount", "--bind", str(shm), str(d / "core.db-wal"))
    assessment = attempt(lambda: require_local_disk(d / "core.db").model_dump())
    store = Store(CLOCK)
    writer = store.open_writer(core_database_settings(d, wal_autocheckpoint_pages=1_000_000))
    writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    for i in range(20):
        writer.execute("INSERT INTO t (v) VALUES (?)", (f"committed-{i}",))
    report(
        "P4-wal-on-tmpfs",
        mount=r,
        require_local_disk=assessment,
        handles=[i.status.value for i in store.verify_handles()],
        tmpfs_wal_bytes=shm.stat().st_size,
        main_file_bytes=(d / "core.db").stat().st_size,
        grade=store.grade().grade.value,
    )
    attempt(store.close)
    sh("umount", str(d / "core.db-wal"))


# --- P5: an existing sidecar keeps a mode that lets another account take the lock ------------------
CORE_TRY = (
    "import sys; from pathlib import Path; from trader.store import WriterLock, StoreError;"
    "from trader_domain.clock import ManualClock\n"
    "lock = WriterLock(Path(sys.argv[1]), ManualClock(1))\n"
    "try:\n    lock.acquire(); print('ACQUIRED', oct(Path(sys.argv[1] + '.writer-lock').stat().st_mode & 0o777)); lock.release()\n"
    "except StoreError as e:\n    print('REFUSED', e.refusal.value)\n"
)
SQUAT = (
    "import fcntl, os, sys\n"
    "try:\n    fd = os.open(sys.argv[1], os.O_RDONLY)\nexcept OSError as e:\n    print('CANNOT-OPEN', e.errno, flush=True); sys.exit(0)\n"
    "fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); print('SQUATTING', flush=True); sys.stdin.readline()\n"
)


def as_user(uid: int, code: str, *args: str, stdin: int | None = None) -> subprocess.Popen[str]:
    return subprocess.Popen(
        ["setpriv", f"--reuid={uid}", f"--regid={uid}", "--clear-groups", sys.executable, "-B",
         "-c", code, *args],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        env=ENV,
    )


def p5_sidecar_mode() -> None:
    results = {}
    for case, preexisting in (("fresh", False), ("preexisting-0644", True)):
        d = BASE / f"p5-{case}"
        d.mkdir()
        os.chown(d, 1001, 1001)
        os.chmod(d, 0o755)
        database = d / "core.db"
        sidecar = d / "core.db.writer-lock"
        if preexisting:
            sidecar.write_bytes(b"")
            os.chown(sidecar, 1001, 1001)
            os.chmod(sidecar, 0o644)
        first = as_user(1001, CORE_TRY, str(database))
        out_first = first.communicate(timeout=60)[0].strip()
        squat = as_user(1002, SQUAT, str(sidecar))
        assert squat.stdout is not None
        squat_line = squat.stdout.readline().strip()
        second = as_user(1001, CORE_TRY, str(database))
        out_second = second.communicate(timeout=60)[0].strip()
        squat.communicate("\n", timeout=60)
        results[case] = {
            "core_first_start": out_first,
            "other_account_1002": squat_line,
            "core_start_while_1002_runs": out_second,
            "sidecar_mode_now": oct(sidecar.stat().st_mode & 0o777),
        }
    report("P5-sidecar-mode", **results)


# --- P6: the SQLite path limit is below PATH_MAX ----------------------------------------------------
def p6_path_limit() -> None:
    results = {}
    for total in (480, 500, 505, 506, 507, 508, 509, 512, 600, 2000, 4083):
        root = BASE / f"p6-{total}"
        fixed = len(str(root)) + len("/core.db")
        remaining = total - fixed
        parts = []
        while remaining > 0:
            size = min(200, remaining - 1)
            if size <= 0:
                break
            parts.append("d" * size)
            remaining -= size + 1
        directory = root.joinpath(*parts) if parts else root
        path = directory / "core.db"
        if len(str(path)) != total:
            results[total] = f"could not build ({len(str(path))})"
            continue
        directory.mkdir(parents=True)
        settings = attempt(lambda: DatabaseSettings(path=path, synchronous=SynchronousMode.FULL))
        if settings[0] != "OK":
            results[total] = {"settings": settings}
            continue
        store = Store(CLOCK)
        opened = attempt(lambda: store.open_writer(settings[1]) and "opened")
        attempt(store.close)
        results[total] = {
            "settings": "accepted",
            "open_writer": opened,
            "left_behind": sorted(p.name for p in directory.iterdir()),
        }
    report("P6-path-limit", **{str(k): v for k, v in results.items()})


# --- P7: opening and closing the database file drops SQLite's own locks ----------------------------
OTHER_CONNECTION = (
    "import sqlite3, sys\n"
    "c = sqlite3.connect(sys.argv[1]); print(c.execute('SELECT count(*) FROM t').fetchone()[0]); c.close()\n"
)


def p7_close_drops_sqlite_locks() -> None:
    d = BASE / "p7"
    d.mkdir()
    store = Store(CLOCK)
    writer = store.open_writer(core_database_settings(d, wal_autocheckpoint_pages=1_000_000))
    writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    for i in range(10):
        writer.execute("INSERT INTO t (v) VALUES (?)", (f"a-{i}",))
    database = d / "core.db"
    locks_before = posix_locks_on(database)
    held_before = writer.lock_still_held()
    os.close(os.open(database, os.O_RDONLY | os.O_CLOEXEC))  # what a careless probe would do
    locks_after = posix_locks_on(database)
    other = subprocess.run([sys.executable, "-B", "-c", OTHER_CONNECTION, str(database)],
                           capture_output=True, text=True, env=ENV, check=False)
    wal_after_other = (d / "core.db-wal").exists()
    for i in range(10):
        writer.execute("INSERT INTO t (v) VALUES (?)", (f"b-{i}",))
    seen_by_writer = writer.query("SELECT count(*) FROM t")
    sw = [i.status.value for i in store.verify_handles()]
    attempt(store.close)
    final = attempt(lambda: sqlite3.connect(database).execute("SELECT count(*) FROM t").fetchall())
    report(
        "P7-close-drops-sqlite-locks",
        posix_locks_before=locks_before,
        posix_locks_after_one_open_close=locks_after,
        writer_lock_still_held=held_before,
        other_connection=(other.returncode, other.stdout.strip(), other.stderr.strip()[-200:]),
        wal_exists_after_other_closed=wal_after_other,
        writer_sees=seen_by_writer,
        verify_handles=sw,
        rows_after_reopen=final,
        rows_committed=20,
    )


# --- P8: positive control, a directory bind mount reaches the same lock -----------------------------
TRY_OPEN = (
    "import sys; from pathlib import Path; from trader.store import Store, StoreError, core_database_settings;"
    "from trader_domain.clock import ManualClock\n"
    "try:\n    Store(ManualClock(1)).open_writer(core_database_settings(Path(sys.argv[1]))); print('OPENED')\n"
    "except StoreError as e:\n    print('REFUSED', e.refusal.value)\n"
)


def p8_directory_bind_mount() -> None:
    d = BASE / "p8"
    (d / "state").mkdir(parents=True)
    (d / "view").mkdir()
    r = sh("mount", "--bind", str(d / "state"), str(d / "view"))
    store = Store(CLOCK)
    store.open_writer(core_database_settings(d / "state"))
    other = subprocess.run([sys.executable, "-B", "-c", TRY_OPEN, str(d / "view")],
                           capture_output=True, text=True, env=ENV, check=False)
    report("P8-directory-bind-mount", mount=r, other_process=other.stdout.strip() or other.stderr[-300:])
    attempt(store.close)
    sh("umount", str(d / "view"))


# --- P9: a holder that forks without exec ------------------------------------------------------------
FORKER = (
    "import os, sys; from pathlib import Path; from trader.store import WriterLock;"
    "from trader_domain.clock import ManualClock\n"
    "lock = WriterLock(Path(sys.argv[1]), ManualClock(1)); lock.acquire()\n"
    "r, w = os.pipe()\n"
    "pid = os.fork()\n"
    "if pid == 0:\n    os.close(w); os.read(r, 1); os._exit(0)\n"
    "print(pid, flush=True); os._exit(0)\n"
)


def p9_fork_without_exec() -> None:
    d = BASE / "p9"
    d.mkdir()
    done = subprocess.run([sys.executable, "-B", "-c", FORKER, str(d / "core.db")],
                          capture_output=True, text=True, env=ENV, check=False, timeout=60)
    child = int(done.stdout.strip())
    held = attempt(lambda: WriterLock(d / "core.db", CLOCK).acquire() and "acquired")
    os.kill(child, signal.SIGKILL)
    report("P9-fork-without-exec", holder_exited=done.returncode, forked_child=child,
           acquire_after_holder_died=held)


# --- P10: magic links and virtual block devices ----------------------------------------------------
class OneMount:
    def __init__(self, line: bytes) -> None:
        self.line = line

    def read_mount_table(self) -> bytes:
        return self.line

    def resolve_device_link(self, link: str) -> str | None:
        return SystemMounts().resolve_device_link(link)


def p10_virtual_devices() -> None:
    real = SystemMounts()
    links = {n: real.resolve_device_link(f"/sys/dev/block/{n}") for n in ("1:0", "7:0", "8:48")}
    graded = {}
    for device, source in (("1:0", "/dev/ram0"), ("7:0", "/dev/loop0")):
        line = f"30 1 {device} / /mnt/disk rw,relatime - ext4 {source} rw\n".encode()
        graded[source] = attempt(
            lambda line=line: require_local_disk(Path("/mnt/disk/core.db"), OneMount(line)).model_dump()
        )
    d = BASE / "p10"
    d.mkdir()
    (d / "core.db").write_bytes(b"")
    magic = attempt(lambda: resolve_database_file(Path(f"/proc/self/root{d}/core.db"), create=False))
    report("P10-virtual-devices", sysfs_links=links, graded=graded, proc_self_root_alias=magic)


PROBES = {
    "p1": p1_hardlinked_sidecar,
    "p2": p2_same_fs_file_bind_mount,
    "p3": p3_shadowed_mount,
    "p4": p4_wal_on_tmpfs,
    "p5": p5_sidecar_mode,
    "p6": p6_path_limit,
    "p7": p7_close_drops_sqlite_locks,
    "p8": p8_directory_bind_mount,
    "p9": p9_fork_without_exec,
    "p10": p10_virtual_devices,
}

if __name__ == "__main__":
    BASE.mkdir(parents=True, exist_ok=True)
    os.chmod(BASE, 0o755)
    print("sqlite", sqlite3.sqlite_version, "uid", os.getuid(), flush=True)
    for name in sys.argv[2:]:
        try:
            PROBES[name]()
        except Exception as exc:  # noqa: BLE001
            import traceback

            print("PROBE", name, "CRASHED", type(exc).__name__, exc, flush=True)
            traceback.print_exc()
