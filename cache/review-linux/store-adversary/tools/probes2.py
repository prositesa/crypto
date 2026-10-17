"""Second round of Store adversary probes (review of Linux port L2/L3). Root, CAP_SYS_ADMIN,
network none, throwaway runner container. Usage: python -B probes2.py BASE NAME..."""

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
    core_database_settings,
    market_database_settings,
)
from trader.store import store as store_module  # noqa: E402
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
        return ("REFUSED", f"{exc.refusal.value}: {exc.message[:300]}")
    except Exception as exc:  # noqa: BLE001
        return ("ERROR", f"{type(exc).__name__}: {exc}"[:300])


def py(code: str, *args: str) -> tuple[int, str]:
    done = subprocess.run([sys.executable, "-B", "-c", code, *args], capture_output=True,
                          text=True, env=ENV, check=False, timeout=120)
    return done.returncode, (done.stdout + done.stderr).strip()[-400:]


# P1b: the refusal reason, and the same plant on a fixed SQLite release (grade PASS).
def p1b() -> None:
    for label, version in (("affected-3.46.1", None), ("fixed-3.51.3", "3.51.3")):
        d = BASE / f"p1b-{label}"
        d.mkdir()
        if version is not None:
            store_module.measured_sqlite_version = lambda v=version: v  # type: ignore[assignment]
        store = Store(CLOCK)
        market = store.open_writer(market_database_settings(d))
        market.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        for i in range(50):
            market.execute("INSERT INTO t (v) VALUES (?)", (f"precious-{i}",))
        market.checkpoint(CheckpointMode.TRUNCATE)
        os.link(d / "market.db", d / "core.db.writer-lock")
        core = attempt(lambda: store.open_writer(core_database_settings(d)) and "opened")
        head = (d / "market.db").read_bytes()[:80]
        market_read = attempt(lambda: market.query("SELECT count(*) FROM t"))
        attempt(store.close)
        report("P1b-hardlinked-sidecar", release=label, core_open_writer=core,
               market_db_head_after=head, market_query_after=market_read,
               market_size_after_close=(d / "market.db").stat().st_size)
    store_module.measured_sqlite_version = lambda: sqlite3.sqlite_version  # type: ignore[assignment]


# P2b: same-fs file bind mount; the maintenance tool in its own process opens SQLite on its name.
TOOL = (
    "import sqlite3, sys\n"
    "c = sqlite3.connect(sys.argv[1], autocommit=True)\n"
    "print(c.execute('PRAGMA journal_mode').fetchone()[0], flush=True)\n"
    "try:\n    c.execute(\"INSERT INTO t (v) VALUES ('from-tool')\")\n"
    "except Exception as e:\n    print('INSERT-ERROR', type(e).__name__, e, flush=True)\n"
    "print(c.execute('SELECT group_concat(v) FROM t').fetchone()[0], flush=True)\n"
    "sys.stdin.readline()\n"
)


def p2b() -> None:
    d = BASE / "p2b"
    (d / "state").mkdir(parents=True)
    (d / "tool").mkdir()
    store = Store(CLOCK)
    writer = store.open_writer(core_database_settings(d / "state", wal_autocheckpoint_pages=1_000_000))
    writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    writer.execute("INSERT INTO t (v) VALUES ('first')")
    alias = d / "tool" / "core.db"
    alias.write_bytes(b"")
    mount = sh("mount", "--bind", str(d / "state" / "core.db"), str(alias))
    lock = WriterLock(alias, CLOCK)
    acquired = attempt(lambda: lock.acquire() and "acquired")
    tool = subprocess.Popen([sys.executable, "-B", "-c", TOOL, str(alias)], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=ENV)
    assert tool.stdout is not None
    tool_mode = tool.stdout.readline().strip()
    tool_view = tool.stdout.readline().strip()
    if tool_view.startswith("INSERT-ERROR"):
        tool_view += " | " + tool.stdout.readline().strip()
    writer.execute("INSERT INTO t (v) VALUES ('from-core')")
    core_view = writer.query("SELECT group_concat(v) FROM t")
    wal_files = sorted(str(p.relative_to(d)) for p in d.rglob("*-wal"))
    shm_files = sorted(str(p.relative_to(d)) for p in d.rglob("*-shm"))
    tool.communicate("\n", timeout=60)
    report("P2b-two-writers-two-wals", mount=mount, tool_writer_lock=acquired,
           both_held=(writer.lock_still_held(), lock.verify_still_held()),
           tool_journal_mode=tool_mode, tool_sees=tool_view, core_sees=core_view,
           wal_files=wal_files, shm_files=shm_files)
    lock.release()
    attempt(store.close)
    sh("umount", str(alias))


# P6b: the exact SQLite path boundary.
def p6b() -> None:
    results = {}
    for total in (503, 504, 505):
        root = BASE / f"p6b-{total}"
        remaining = total - len(str(root)) - len("/core.db")  # bytes for "/seg" segments
        parts = []
        while remaining > 0:
            size = min(200, remaining - 1)
            if 0 < remaining - (size + 1) < 2:
                size -= 2
            parts.append("d" * size)
            remaining -= size + 1
        directory = root.joinpath(*parts)
        path = directory / "core.db"
        assert len(str(path)) == total, len(str(path))
        directory.mkdir(parents=True)
        store = Store(CLOCK)
        opened = attempt(lambda path=path: store.open_writer(
            DatabaseSettings(path=path, synchronous=SynchronousMode.FULL)) and "opened")
        attempt(store.close)
        results[str(total)] = {"open_writer": opened[0], "detail": opened[1] if opened[0] != "OK" else "",
                               "left_behind": sorted(p.name for p in directory.iterdir())}
    report("P6b-sqlite-path-boundary", **results)


# P7b: after a careless open/close of the database file, a new connection in another process does
# not see the writer's commits (the WAL it would read was deleted under the writer).
COUNT = (
    "import sqlite3, sys\n"
    "c = sqlite3.connect(sys.argv[1]); print(c.execute('SELECT count(*) FROM t').fetchone()[0]); c.close()\n"
)


def p7b() -> None:
    d = BASE / "p7b"
    d.mkdir()
    store = Store(CLOCK)
    writer = store.open_writer(core_database_settings(d, wal_autocheckpoint_pages=1_000_000))
    writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    for i in range(10):
        writer.execute("INSERT INTO t (v) VALUES (?)", (f"a-{i}",))
    database = d / "core.db"
    control = py(COUNT, str(database))
    os.close(os.open(database, os.O_RDONLY | os.O_CLOEXEC))
    first_other = py(COUNT, str(database))
    wal_after = (d / "core.db-wal").exists()
    for i in range(10):
        writer.execute("INSERT INTO t (v) VALUES (?)", (f"b-{i}",))
    writer_count = writer.query("SELECT count(*) FROM t")[0][0]
    second_other = py(COUNT, str(database))
    handles = [i.status.value for i in store.verify_handles()]
    attempt(store.close)
    report("P7b-split-view", reader_before_open_close=control, reader_after_open_close=first_other,
           wal_exists_after_that_reader_closed=wal_after, writer_count=writer_count,
           new_reader_after_20_commits=second_other, verify_handles=handles)


# P9b: a holder that forks without exec: the child keeps the lock after the holder died.
FORKER = (
    "import os, signal, sys; from pathlib import Path; from trader.store import WriterLock;"
    "from trader_domain.clock import ManualClock\n"
    "lock = WriterLock(Path(sys.argv[1]), ManualClock(1)); lock.acquire()\n"
    "pid = os.fork()\n"
    "if pid == 0:\n    n = os.open('/dev/null', os.O_RDWR); os.dup2(n, 1); os.dup2(n, 2); signal.pause(); os._exit(0)\n"
    "print(pid, flush=True); os._exit(0)\n"
)


def p9b() -> None:
    d = BASE / "p9b"
    d.mkdir()
    done = subprocess.run([sys.executable, "-B", "-c", FORKER, str(d / "core.db")],
                          capture_output=True, text=True, env=ENV, check=False, timeout=60)
    child = int(done.stdout.strip())
    while_child_lives = attempt(lambda: WriterLock(d / "core.db", CLOCK).acquire() and "acquired")
    os.kill(child, signal.SIGKILL)
    os.waitpid(child, 0) if False else None
    # the child is not ours (reparented to init): wait through a pidfd
    try:
        fd = os.pidfd_open(child)
        import select
        select.select([fd], [], [], 10)
        os.close(fd)
    except ProcessLookupError:
        pass
    lock = WriterLock(d / "core.db", CLOCK)
    after_child_killed = attempt(lambda: lock.acquire() and "acquired")
    lock.release()
    report("P9b-fork-without-exec", holder_exit=done.returncode,
           acquire_while_forked_child_lives=while_child_lives,
           acquire_after_child_killed=after_child_killed)


PROBES = {"p1b": p1b, "p2b": p2b, "p6b": p6b, "p7b": p7b, "p9b": p9b}

if __name__ == "__main__":
    BASE.mkdir(parents=True, exist_ok=True)
    os.chmod(BASE, 0o755)
    for name in sys.argv[2:]:
        try:
            PROBES[name]()
        except Exception as exc:  # noqa: BLE001
            import traceback

            print("PROBE", name, "CRASHED", type(exc).__name__, exc, flush=True)
            traceback.print_exc()
