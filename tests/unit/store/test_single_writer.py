"""single_writer_test (ARCHITECTURE.md AR-P-01 exit key, AR-D-07 SW-1..SW-5 and "Enforcement").

Enforcement named in AR-D-07: "a CI test over every connection opener and the import graph; a
start-time check of core's own handles; a test that a read-write open from dash fails." The three
parts are here:

* static:  ``test_only_the_store_opens_databases`` and
  ``test_satellite_packages_import_no_database_module`` (with planted violations, so the scan
  is shown to be able to fail);
* runtime: second writer refused in the same process, from another process and from a
  maintenance tool; ``verify_handles`` reports VIOLATED when a handle is tampered with;
* dash:    a read-only handle opened the way dash will open it cannot write or checkpoint.
"""

import ast
import sqlite3
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.opener_scan import (
    find_database_imports,
    find_openers,
    is_read_only_opener_file,
)
from tests.unit.store.support import (
    STEP_1B_NS,
    Child,
    sha256_of,
    start_child,
)
from trader.store import (
    DatabaseSettings,
    InvariantStatus,
    SqliteGrade,
    SqliteGradeBlockerError,
    Store,
    WriterLock,
    WriterLockHeldError,
    lock_path_for,
)
from trader.store import store as store_module
from trader.store.errors import StatementRefusedError, StoreError
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import ManualClock, SystemClock

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SRC = PROJECT_ROOT / "src"
STORE_PACKAGE = SRC / "trader" / "store"
# Documented read-only opener (ARCHITECTURE.md AR-R-01: "read-only dash queries").
READ_ONLY_OPENER_PACKAGES = (SRC / "trader_dash",)
# SW-4: these packages never open a database.
NO_DATABASE_PACKAGES = ("trader_shim", "trader_harness", "trader_lab")
# The safe box's OWN databases, never core's: SW-1 names core.db and market.db, which only
# store/ opens. sbox is its own process in the trader-sbox container and imports no trader code
# (tests/architecture/rules/scope_sb.py), so the Store is not its opener. Owner document
# .cache/si-design/PLAN.md: 4.3 "ledger.py ... the sbox.db hash chain"; 4.4 web.sock "sbox
# looks up sha256(cookie) in sbox.db.device itself"; 4.18 "sbox.db (/data/sb/state/sbox.db on
# trader-sbox's private data mount (SF-P), sbox 0700, hash chain)" with its "journal index" and
# "sbox journal"; task SI5 Perf "the sbox.db WAL commit included"; 4.18 table s_star "written
# with synchronous=FULL in the backstop thread, off the gate.write path" (QR2-09, task SI6); 4.18
# "device (sha256 of each device cookie), pair_request, phrase, approval" with 4.8 "Pairing" (task
# SI8: sbox keeps the pending pairing requests beside sbox.db.device). Each file is pinned with its
# exact number of openers, so a new opener anywhere in trader_safebox, or one more in these files,
# is a violation.
SAFE_BOX_OWN_DATABASE_OPENERS = {
    # Own ledger writer; the SI9 R3 existing-only BOUND-init writer (_connect_existing, 6d3794a860:
    # mode=rw, no create); the read-only existing-state observer.
    SRC / "trader_safebox" / "ledger.py": 3,
    SRC / "trader_safebox" / "gate" / "journal.py": 1,  # the sbox journal's placement index
    SRC / "trader_safebox" / "gate" / "web.py": 1,  # sbox.db.device (web.sock's device check)
    SRC / "trader_safebox" / "gate" / "attest.py": 1,  # SI6A existing owned sbox.db DATA receipts
    SRC / "trader_safebox" / "gate" / "bench.py": 2,  # SI5 Perf: its sbox.db commit and 1 s tick
    SRC / "trader_safebox" / "guard" / "backstops.py": 1,  # SI6: sbox.db s_star (QR2-09, 4.18)
    SRC / "trader_safebox" / "approve" / "pairing.py": 1,  # SI8: sbox.db pair_request (4.8, 4.18)
}
CORE_DATABASE_NAMES = ("core.db", "market.db")


def python_files(root: Path) -> list[Path]:
    """Every ``.py`` file below ``root``."""
    return sorted(root.rglob("*.py"))


# -- static enforcement (SW-1, SW-3, SW-4) ----------------------------------------------


def test_only_the_store_opens_databases() -> None:
    """SW-1 / SW-3: no database opener outside ``trader/store`` (dash: only if read-only)."""
    violations: list[str] = []
    for path in python_files(SRC):
        if STORE_PACKAGE in path.parents:
            continue
        source = path.read_text(encoding="utf-8")
        openers = find_openers(source)
        if not openers:
            continue
        in_read_only_package = any(package in path.parents for package in READ_ONLY_OPENER_PACKAGES)
        if in_read_only_package and is_read_only_opener_file(source):
            continue
        if is_safe_box_own_database_file(path, source, len(openers)):
            continue
        violations.extend(
            f"{path.relative_to(PROJECT_ROOT)}:{item.line} {item.what}" for item in openers
        )
    assert violations == []


def is_safe_box_own_database_file(path: Path, source: str, openers: int) -> bool:
    """A pinned safe-box file with exactly its pinned count, naming no core database and not
    importing the Store."""
    return (
        SAFE_BOX_OWN_DATABASE_OPENERS.get(path) == openers
        and not any(name in source for name in CORE_DATABASE_NAMES)
        and not any(item.what.startswith("trader.store") for item in find_database_imports(source))
        and (
            path != SRC / "trader_safebox" / "gate" / "attest.py"
            or attest_store_has_owned_open(source)
        )
    )


def test_the_safe_box_opens_exactly_its_pinned_own_databases() -> None:
    """Every pinned safe-box file exists and holds exactly its pinned openers (a stale or widened
    pin fails), and the allowance is refused to a core file, another count, a core database name
    or a Store import."""
    for path, count in SAFE_BOX_OWN_DATABASE_OPENERS.items():
        assert SRC / "trader_safebox" in path.parents
        source = path.read_text(encoding="utf-8")
        assert len(find_openers(source)) == count, path
        assert is_safe_box_own_database_file(path, source, count), path
    ledger = SRC / "trader_safebox" / "ledger.py"
    opener = "sqlite3.connect('sbox.db')\n"
    planted = "import sqlite3\n" + opener * 3
    assert len(find_openers(planted)) == 3
    assert is_safe_box_own_database_file(ledger, planted, 3)
    assert not is_safe_box_own_database_file(ledger, planted, 4)
    assert not is_safe_box_own_database_file(ledger, planted, 2)
    extra = planted + opener
    assert len(find_openers(extra)) == 4
    assert not is_safe_box_own_database_file(ledger, extra, len(find_openers(extra)))
    fewer = "import sqlite3\n" + opener * 2
    assert len(find_openers(fewer)) == 2
    assert not is_safe_box_own_database_file(ledger, fewer, len(find_openers(fewer)))
    assert not is_safe_box_own_database_file(SRC / "trader" / "ledger.py", planted, 3)
    assert not is_safe_box_own_database_file(ledger, planted.replace("sbox.db", "core.db"), 3)
    assert not is_safe_box_own_database_file(ledger, planted.replace("sbox.db", "market.db"), 3)
    assert not is_safe_box_own_database_file(ledger, planted + "import trader.store\n", 3)


def ledger_observer_is_read_only(source: str) -> bool:
    """Pin the native observer connection and its ordered read-only transaction controls."""
    tree = ast.parse(source)
    observers = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "observe_existing_ledger"
    ]
    if len(observers) != 1:
        return False
    observer = observers[0]
    connection = ast.parse(
        'closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, isolation_level=None))',
        mode="eval",
    ).body
    wrappers = [
        node
        for node in ast.walk(observer)
        if isinstance(node, ast.Call) and ast.dump(node) == ast.dump(connection)
    ]
    controls = [
        ast.unparse(node.args[0])
        for node in sorted(
            (item for item in ast.walk(observer) if isinstance(item, ast.Call)),
            key=lambda item: item.lineno,
        )
        if isinstance(node.func, ast.Attribute)
        and ast.unparse(node.func) == "db.execute"
        and node.args
    ]
    return len(wrappers) == 1 and controls == [
        "'PRAGMA query_only=ON'",
        "'PRAGMA query_only'",
        "'PRAGMA journal_mode'",
        "'BEGIN'",
        "'ROLLBACK'",
    ]


def test_the_existing_ledger_observer_pins_native_read_only_controls() -> None:
    source = (SRC / "trader_safebox" / "ledger.py").read_text(encoding="utf-8")
    assert ledger_observer_is_read_only(source)


@pytest.mark.parametrize(
    ("original", "changed"),
    [
        ("?mode=ro", "?mode=rw"),
        ("uri=True", "uri=False"),
        ("isolation_level=None", 'isolation_level="DEFERRED"'),
        ("PRAGMA query_only=ON", "PRAGMA query_only=OFF"),
        ('db.execute("BEGIN")', 'db.execute("BEGIN IMMEDIATE")'),
        ('db.execute("ROLLBACK")', 'db.execute("COMMIT")'),
        ("with closing(", "with unowned("),
    ],
    ids=[
        "writable-uri",
        "uri-disabled",
        "implicit-transaction",
        "query-writes",
        "write-transaction",
        "commit",
        "unowned-handle",
    ],
)
def test_the_existing_ledger_observer_refuses_control_mutants(original: str, changed: str) -> None:
    source = (SRC / "trader_safebox" / "ledger.py").read_text(encoding="utf-8")
    assert original in source
    assert not ledger_observer_is_read_only(source.replace(original, changed))


def test_the_store_has_exactly_the_documented_openers() -> None:
    """Inside the Store, ``sqlite3.connect`` is called in connection.py (writer, reader) and in
    runtime_facts.py (in-memory VP-07 probe) and nowhere else."""
    where: dict[str, int] = {}
    for path in python_files(STORE_PACKAGE):
        count = len(find_openers(path.read_text(encoding="utf-8")))
        if count:
            where[path.name] = count
    assert where == {"connection.py": 2, "runtime_facts.py": 1}


def test_satellite_packages_import_no_database_module() -> None:
    """SW-4: ``shim``, ``harness`` and ``lab`` never open a database, so they import none."""
    violations: list[str] = []
    for package in NO_DATABASE_PACKAGES:
        for path in python_files(SRC / package):
            source = path.read_text(encoding="utf-8")
            violations.extend(
                f"{path.relative_to(PROJECT_ROOT)}:{item.line} imports {item.what}"
                for item in find_database_imports(source)
            )
    assert violations == []


@pytest.mark.parametrize(
    "source",
    [
        "import sqlite3\nsqlite3.connect('x.db')\n",
        "import sqlite3 as lite\nlite.connect('x.db')\n",
        "from sqlite3 import connect\nconnect('x.db')\n",
        "from sqlite3 import connect as open_db\nopen_db('x.db')\n",
        "import sqlite3\nsqlite3.Connection('x.db')\n",
        "import sqlalchemy\nsqlalchemy.create_engine('sqlite:///x.db')\n",
        "from sqlalchemy import create_engine\ncreate_engine('sqlite:///x.db')\n",
        "from sqlalchemy.ext.asyncio import create_async_engine\ncreate_async_engine('x')\n",
        "import apsw\napsw.Connection('x.db')\n",
    ],
)
def test_the_scan_finds_planted_openers(source: str) -> None:
    assert len(find_openers(source)) == 1


@pytest.mark.parametrize(
    "source",
    [
        "import sqlite3\nx = sqlite3.sqlite_version\n",
        "import os\nos.path.join('a', 'b')\n",
        "class connect:\n    pass\nconnect()\n",
    ],
)
def test_the_scan_ignores_harmless_code(source: str) -> None:
    assert find_openers(source) == []


@pytest.mark.parametrize(
    "source",
    [
        "import sqlite3\n",
        "import sqlalchemy.orm\n",
        "from sqlalchemy import select\n",
        "from alembic import op\n",
        "import trader.store\n",
        "from trader.store import Store\n",
        "from trader import store\n",
    ],
)
def test_the_import_scan_finds_planted_imports(source: str) -> None:
    assert len(find_database_imports(source)) >= 1


def test_the_import_scan_ignores_harmless_imports() -> None:
    assert (
        find_database_imports("import json\nfrom pathlib import Path\nimport trader_domain\n") == []
    )


def test_a_read_only_opener_file_must_spell_out_the_rules() -> None:
    assert is_read_only_opener_file("uri = 'file:x?mode=ro'\nconn.execute('PRAGMA query_only=ON')")
    assert not is_read_only_opener_file("conn = sqlite3.connect('x.db')")
    assert not is_read_only_opener_file("uri = 'file:x?mode=ro'")


# -- runtime enforcement (SW-1, SW-5) ---------------------------------------------------


def test_second_writer_is_refused_in_the_same_process(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    with Store(clock) as first, Store(clock) as second:
        first.open_writer(core_settings)
        with pytest.raises(WriterLockHeldError) as refused:
            second.open_writer(core_settings)
        assert refused.value.holder is not None
        assert refused.value.holder.acquired_ts_utc_ns == STEP_1B_NS
    # Once the first writer is gone the second can have the file.
    with Store(clock) as third:
        third.open_writer(core_settings)


def test_second_writer_is_refused_in_another_process(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    data_dir: Path,
    children: list[Child],
) -> None:
    """The refusal comes from the OS lock, not from shared Python state."""
    with Store(clock) as store:
        store.open_writer(core_settings)
        child = start_child("try-open", data_dir)
        children.append(child)
        assert child.read_line() == "REFUSED WRITER_LOCK_HELD"
        child.release()
        assert child.process.returncode == 0


def test_this_process_is_refused_while_another_process_writes(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    data_dir: Path,
    children: list[Child],
) -> None:
    child = start_child("hold", data_dir)
    children.append(child)
    real_pid = child.read_ready()
    with Store(clock) as store, pytest.raises(WriterLockHeldError) as refused:
        store.open_writer(core_settings)
    assert refused.value.holder is not None
    assert refused.value.holder.pid == real_pid
    child.release()  # the child closes its Store cleanly and exits
    assert child.process.returncode == 0
    with Store(clock) as store:  # now the file is free, and it was released cleanly
        writer = store.open_writer(core_settings)
        assert writer.previous_exit_unclean is False
        assert writer.query("SELECT count(*) FROM kv") == [(3,)]


def test_a_maintenance_tool_cannot_write_while_core_runs(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    """SW-5: ``ctl restore`` and migrations by hand need the same lock as ``core``."""
    with Store(clock) as core:
        core.open_writer(core_settings)
        tool_lock = WriterLock(core_settings.path, clock)
        with pytest.raises(WriterLockHeldError):
            tool_lock.acquire()
        assert not tool_lock.held
    with WriterLock(core_settings.path, clock) as tool_lock:  # core stopped: the tool may
        assert tool_lock.held


def test_writers_of_different_files_do_not_exclude_each_other(
    clock: ManualClock, core_settings: DatabaseSettings, market_settings: DatabaseSettings
) -> None:
    """SW-1 is one writer per file: ``core.db`` and ``market.db`` have one each."""
    with Store(clock) as store:
        core = store.open_writer(core_settings)
        market = store.open_writer(market_settings)
        assert core.lock_still_held()
        assert market.lock_still_held()
        assert lock_path_for(core_settings.path) != lock_path_for(market_settings.path)


# -- start-time check of core's own handles ---------------------------------------------


def test_verify_handles_is_green_on_a_sound_store_and_graded(
    clock: ManualClock, core_settings: DatabaseSettings, market_settings: DatabaseSettings
) -> None:
    with Store(clock) as store:
        store.open_writer(core_settings)
        store.open_writer(market_settings)
        store.open_reader(core_settings)
        report = store.verify_handles()
        assert [row.invariant_id for row in report] == ["SW-1", "SW-2", "SW-3", "SW-4", "SW-5"]
        assert {row.status for row in report} <= {
            InvariantStatus.VERIFIED,
            InvariantStatus.BUILD_VERIFIED,
        }
        assert store.grade().grade in {SqliteGrade.PASS, SqliteGrade.WARN}


def test_verify_handles_reports_a_lost_writer_lock(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    with Store(clock) as store:
        store.open_writer(core_settings)
        with monkeypatch.context() as patch:
            patch.setattr(WriterLock, "verify_still_held", lambda _self: False)
            report = {row.invariant_id: row for row in store.verify_handles()}
        assert report["SW-1"].status is InvariantStatus.VIOLATED
        assert report["SW-5"].status is InvariantStatus.VIOLATED
        assert "no longer held" in report["SW-5"].evidence
        assert all(row.status is not InvariantStatus.VIOLATED for row in store.verify_handles())


def test_verify_handles_reports_a_reader_that_could_checkpoint(
    clock: ManualClock, core_settings: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    with Store(clock) as store:
        store.open_writer(core_settings)
        reader = store.open_reader(core_settings)
        with monkeypatch.context() as patch:
            patch.setattr(type(reader), "checkpoint_is_refused", lambda _self: False)
            sw2 = store.verify_handles()[1]
        assert sw2.status is InvariantStatus.VIOLATED
        assert "wal_checkpoint is not refused" in sw2.evidence


def test_an_affected_release_with_a_violated_invariant_is_refused_at_open(
    clock: ManualClock,
    core_settings: DatabaseSettings,
    market_settings: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The BLOCKER row of the AR-D-07 table, end to end: the offending handle is not kept."""
    monkeypatch.setattr(store_module, "measured_sqlite_version", lambda: "3.50.4")
    with Store(clock) as store:
        store.open_writer(core_settings)
        with monkeypatch.context() as patch:
            patch.setattr(WriterLock, "verify_still_held", lambda _self: False)
            with pytest.raises(SqliteGradeBlockerError) as refused:
                store.open_writer(market_settings)
        assert refused.value.record.grade is SqliteGrade.BLOCKER
        assert not lock_path_for(market_settings.path).read_bytes()  # lock released again
        assert store.open_writer(market_settings).lock_still_held()  # and obtainable afterwards


# -- "a read-write open from dash fails" (AR-D-07 Enforcement) --------------------------


def test_a_read_only_open_the_way_dash_does_it_cannot_write_or_checkpoint(
    clock: ManualClock, core_settings: DatabaseSettings
) -> None:
    """dash imports no ``trader`` code (AR-R-01); it opens ``mode=ro`` itself.

    This is that open, with plain ``sqlite3`` and no Store code: every write fails and the files
    do not change. The AR-VP-01 measurements are in test_ar_vp01.py.
    """
    with Store(clock) as store:
        writer = store.open_writer(core_settings)
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        writer.execute("INSERT INTO t (v) VALUES ('a')")
        main = core_settings.path
        wal = main.with_name("core.db-wal")
        before = (sha256_of(main), sha256_of(wal))
        uri = main.resolve().as_uri() + "?mode=ro"
        dash = sqlite3.connect(uri, uri=True, autocommit=True)
        try:
            dash.execute("PRAGMA query_only=ON").close()
            assert dash.execute("SELECT count(*) FROM t").fetchone() == (1,)
            with pytest.raises(sqlite3.OperationalError):
                dash.execute("INSERT INTO t (v) VALUES ('b')")
            with pytest.raises(sqlite3.OperationalError):
                dash.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            dash.close()
        assert (sha256_of(main), sha256_of(wal)) == before
        assert writer.query("SELECT count(*) FROM t") == [(1,)]


def attest_store_has_owned_open(source: str) -> bool:
    """Pin the real SI6A open's native fences, not a general SQLite allowance.

    3020210d26 moved the unchanged fenced open from ``__init__`` into ``_open``; both
    constructors (``__init__`` and the ``from_bound`` classmethod) must reach it.
    """
    tree = ast.parse(source)
    stores = [
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "AttestStore"
    ]
    if len(stores) != 1:
        return False
    methods = {
        name: [
            node
            for node in stores[0].body
            if isinstance(node, ast.FunctionDef) and node.name == name
        ]
        for name in ("__init__", "from_bound", "_open")
    }
    if any(len(found) != 1 for found in methods.values()):
        return False
    if not all(
        any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "_open"
            for node in ast.walk(methods[name][0])
        )
        for name in ("__init__", "from_bound")
    ):
        return False
    guards = [node for node in methods["_open"][0].body if isinstance(node, ast.Try)]
    constants = [
        (node.target.id, ast.literal_eval(node.value))
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and node.value is not None
        and isinstance(node.target, ast.Name)
        and node.target.id in {"_STATE_MODE", "_SQLITE_HEADER"}
    ]
    if constants != [("_STATE_MODE", 0o700), ("_SQLITE_HEADER", b"SQLite format 3\x00")]:
        return False
    expected = ast.parse(PINNED_ATTEST_NATIVE_OPEN).body[0]
    return bool(guards) and ast.dump(guards[0]) == ast.dump(expected)


# This closed existing constructor fragment pins native path/FD/header/owner/mode/
# single-link and before/after inode checks, rw/no-create URI and original cleanup.
# It is explicit policy DATA, never generated from the candidate at test runtime.
PINNED_ATTEST_NATIVE_OPEN = """\
try:
    parent, before = path.parent.lstat(), path.lstat()
    if (
        not path.is_absolute()
        or path.name != "sbox.db"
        or not stat.S_ISDIR(parent.st_mode)
        or parent.st_uid != os.geteuid()
        or stat.S_IMODE(parent.st_mode) != _STATE_MODE
        or not stat.S_ISREG(before.st_mode)
        or before.st_uid != os.geteuid()
        or before.st_nlink != 1
        or before.st_mode & 0o022
    ):
        raise AttestError("STORE_FAILED")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        opened = os.fstat(descriptor)
        if (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino) or os.read(
            descriptor, len(_SQLITE_HEADER)
        ) != _SQLITE_HEADER:
            raise AttestError("STORE_FAILED")
    finally:
        os.close(descriptor)
    opened_db = sqlite3.connect(
        path.as_uri() + "?mode=rw",
        uri=True,
        timeout=0,
        check_same_thread=False,
        isolation_level=None,
    )
    after = path.lstat()
    if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
        raise AttestError("STORE_FAILED")
except (OSError, sqlite3.Error, ValueError):
    if opened_db is not None:
        opened_db.close()
    raise AttestError("STORE_FAILED") from None
"""


def test_the_attest_store_pin_requires_actual_existing_owned_native_open() -> None:
    path = SRC / "trader_safebox" / "gate" / "attest.py"
    source = path.read_text(encoding="utf-8")
    assert len(find_openers(source)) == 1
    assert attest_store_has_owned_open(source)
    assert is_safe_box_own_database_file(path, source, 1)
    extra = source + "\nsqlite3.connect('sbox.db')\n"
    assert len(find_openers(extra)) == 2
    assert not is_safe_box_own_database_file(path, extra, 2)
    assert not is_safe_box_own_database_file(SRC / "trader_safebox" / "attest.py", source, 1)
    assert not is_safe_box_own_database_file(path, source + "\n# core.db\n", 1)
    assert not is_safe_box_own_database_file(path, source + "\n# market.db\n", 1)
    assert not is_safe_box_own_database_file(path, source + "\nimport trader.store\n", 1)
    # Both constructors must reach the one fenced open (3020210d26 moved it into _open).
    for caller in ("        self._open(", "        result._open("):
        assert source.count(caller) == 1
        bypassed = source.replace(caller, caller.replace("._open(", "._skip("))
        assert not attest_store_has_owned_open(bypassed)
        assert not is_safe_box_own_database_file(path, bypassed, 1)


@pytest.mark.parametrize(
    ("original", "changed"),
    [
        ("not path.is_absolute()", "False"),
        ('path.name != "sbox.db"', 'path.name != "other.db"'),
        ("parent.st_uid != os.geteuid()", "False"),
        ("stat.S_IMODE(parent.st_mode) != _STATE_MODE", "False"),
        ("before.st_uid != os.geteuid()", "False"),
        ("before.st_nlink != 1", "False"),
        ("before.st_mode & 0o022", "False"),
        ("os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC", "os.O_RDONLY | os.O_CLOEXEC"),
        ("os.fstat(descriptor)", "path.stat()"),
        ("!= _SQLITE_HEADER", "== _SQLITE_HEADER"),
        ("os.close(descriptor)", "pass"),
        ("?mode=rw", "?mode=rwc"),
        ("uri=True", "uri=False"),
        ("timeout=0", "timeout=5"),
        ("(after.st_dev, after.st_ino)", "(before.st_dev, before.st_ino)"),
        ("opened_db.close()", "pass"),
        ("_STATE_MODE: Final = 0o700", "_STATE_MODE: Final = 0o755"),
        ('_SQLITE_HEADER: Final = b"SQLite format 3\\x00"', '_SQLITE_HEADER: Final = b"WRONG"'),
    ],
    ids=[
        "absolute-path",
        "fixed-db-name",
        "parent-owner",
        "parent-mode",
        "db-owner",
        "single-link",
        "db-write-mode",
        "nofollow",
        "fd-metadata",
        "sqlite-header",
        "fd-close",
        "no-create-uri",
        "uri-enabled",
        "bounded-existing-connect",
        "post-identity",
        "failed-open-close",
        "parent-mode-constant",
        "header-constant",
    ],
)
def test_the_attest_store_pin_refuses_native_custody_mutants(original: str, changed: str) -> None:
    path = SRC / "trader_safebox" / "gate" / "attest.py"
    source = path.read_text(encoding="utf-8")
    assert original in source
    modified = source.replace(original, changed)
    assert len(find_openers(modified)) == 1
    assert not attest_store_has_owned_open(modified)
    assert not is_safe_box_own_database_file(path, modified, 1)


@pytest.mark.parametrize(
    "operation", ["query", "execute", "executemany", "savepoint", "transaction"]
)
def test_writer_read_budget_reauthorizes_cached_sql_and_retains_owner(
    core_settings: DatabaseSettings,
    operation: str,
) -> None:
    clock = SystemClock()
    settings = core_settings.model_copy(update={"busy_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS})
    with Store(clock) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE bounded_rows(value INTEGER NOT NULL)")
        sql = "INSERT INTO bounded_rows VALUES (?) RETURNING value"
        assert writer.query(sql, (1,)) == [(1,)]  # Prime the actual writable statement cache.
        before = writer._health_snapshot()
        with writer.read_budget(lambda: None):
            assert writer.query("SELECT value FROM bounded_rows") == [(1,)]
            if operation == "transaction":
                with (
                    pytest.raises(StoreError, match="READ_BUDGET_TRANSACTION_REFUSED"),
                    writer.transaction(),
                ):
                    pytest.fail("new transaction inside read budget")
            elif operation == "savepoint":
                with pytest.raises(StatementRefusedError):
                    writer.execute("SAVEPOINT donated")
            elif operation == "executemany":
                with pytest.raises(StatementRefusedError):
                    writer.executemany("INSERT INTO bounded_rows VALUES (?)", [(2,)])
            else:
                with pytest.raises(StatementRefusedError):
                    getattr(writer, operation)(sql, (2,))
        assert writer.audit_observer_owned
        assert writer._health_snapshot() == before
        assert writer.query("SELECT value FROM bounded_rows") == [(1,)]
        assert writer.query(sql, (3,)) == [(3,)]  # Original authorization restored.


def test_writer_read_budget_interrupts_production_size_sql_on_real_clock(
    core_settings: DatabaseSettings,
) -> None:
    clock = SystemClock()
    settings = core_settings.model_copy(update={"busy_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS})
    with Store(clock) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE bounded_rows(value INTEGER NOT NULL)")
        with writer.transaction():
            writer.execute(
                "WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n "
                "WHERE x<100000) INSERT INTO bounded_rows SELECT x FROM n"
            )
        assert writer.query("SELECT count(*) FROM bounded_rows") == [(100000,)]
        before = writer._health_snapshot()
        original = TimeoutError("physical writer SQL deadline")
        started = clock.monotonic_ns()
        deadline = started + 20_000_000
        calls = 0

        def check() -> None:
            nonlocal calls
            calls += 1
            if clock.monotonic_ns() >= deadline:
                raise original

        with pytest.raises(TimeoutError) as refused, writer.read_budget(check):
            writer.query(
                "SELECT sum(a.value*b.value) FROM bounded_rows a CROSS JOIN bounded_rows b"
            )
        assert refused.value is original
        assert calls > 2  # SQL progress actually consumed the physical budget.
        assert clock.monotonic_ns() - started < 1_000_000_000
        assert writer.audit_observer_owned
        assert writer._health_snapshot() == before  # SQLITE_INTERRUPT is not fabricated corruption.
        # Decode the same real production-size result with the same physical
        # budget contract, checking between complete native JSON records.
        rows = writer.query("SELECT value FROM bounded_rows ORDER BY value")
        decoder_started = clock.monotonic_ns()
        decoder_deadline = decoder_started + 20_000_000
        decoded = 0

        def decoder_check() -> None:
            if clock.monotonic_ns() >= decoder_deadline:
                raise original

        with pytest.raises(TimeoutError) as decoder_refused, writer.read_budget(decoder_check):  # noqa: PT012 -- Actual original decoder/checkpoint loop is the subject.
            for row in rows:
                writer.check_read_budget()
                assert loads_strict(('{"value":' + str(row[0]) + "}").encode("ascii")) == {
                    "value": row[0]
                }
                decoded += 1
        assert decoder_refused.value is original
        assert 0 < decoded < len(rows)
        assert clock.monotonic_ns() - decoder_started < 1_000_000_000
        writer.execute("INSERT INTO bounded_rows VALUES (100001)")
        assert writer.query("SELECT count(*) FROM bounded_rows") == [(100001,)]


def test_writer_read_budget_checks_decoder_and_restores_before_outer_rollback(
    core_settings: DatabaseSettings,
) -> None:
    clock = SystemClock()
    settings = core_settings.model_copy(update={"busy_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS})
    with Store(clock) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE bounded_rows(value INTEGER NOT NULL)")
        original = TimeoutError("physical decoder deadline")
        expired = False

        def check() -> None:
            if expired:
                raise original

        with pytest.raises(TimeoutError) as refused, writer.transaction():  # noqa: PT012 -- Actual outer write must roll back after the nested physical budget expires.
            writer.execute("INSERT INTO bounded_rows VALUES (1)")
            with writer.read_budget(check):
                assert writer.query("SELECT value FROM bounded_rows") == [(1,)]
                expired = True
                writer.check_read_budget()  # Real decoder iteration checkpoint.
        assert refused.value is original
        assert not writer.transaction_active
        assert writer.audit_observer_owned
        assert writer.query("SELECT value FROM bounded_rows") == []
        writer.execute("INSERT INTO bounded_rows VALUES (2)")


def test_writer_read_budget_refuses_leaked_scope_before_full_commit(
    core_settings: DatabaseSettings,
) -> None:
    clock = SystemClock()
    settings = core_settings.model_copy(update={"busy_timeout_ms": FUNCTIONAL_JOURNAL_WAIT_MS})
    with Store(clock) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE bounded_rows(value INTEGER NOT NULL)")
        budget = writer.read_budget(lambda: None)
        try:
            with pytest.raises(StoreError, match="READ_BUDGET_NOT_RETIRED"), writer.transaction():  # noqa: PT012 -- Deliberately retain budget past original transaction exit.
                writer.execute("INSERT INTO bounded_rows VALUES (1)")
                budget.__enter__()
                assert writer.query("SELECT value FROM bounded_rows") == [(1,)]
        finally:
            budget.__exit__(None, None, None)
        assert not writer.transaction_active
        assert writer.audit_observer_owned
        assert writer.query("SELECT value FROM bounded_rows") == []
