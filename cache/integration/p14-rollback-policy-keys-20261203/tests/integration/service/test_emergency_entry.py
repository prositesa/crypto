"""P5 E16 container checks of emergency mode (Linux, the real L3 flock; RC-FT23/24/29).

``--emergency STOP|CLOSE_ALL --bootstrap PATH`` through the service's own entry: it takes core's
single-instance WriterLock on the core.db sidecar WITHOUT creating, opening, reading or writing
core.db (absent or present), refuses with a pointer to core.sock while core holds the lock, reads
only the emergency configuration, sends nothing while the software live lock is closed (no trade
face exists before Phase 19) and always ends HALTED. Every run here is in a pytest temporary
directory; no product data, no key and no network are touched.
"""

import ast
import io
import json
import os
from pathlib import Path

import pytest

from tests.unit.execution.test_emergency_config import snapshot
from tests.unit.service.test_app import settings_at
from trader.execution.emergency_config import EmergencyConfigStore
from trader.store import core_database_settings
from trader.store.errors import WriterLockHeldError
from trader.store.writer_lock import WriterLock, lock_path_for
from trader.sys.control.emergency_mode import CORE_RUNNING_HINT, EmergencyModeError
from trader.sys.service import app, emergency_entry
from trader.sys.service.emergency_entry import (
    EC_DIRECTORY,
    EXIT_CONFIG,
    EXIT_TEMPORARY,
    WriterInstanceLock,
    parse_emergency_arguments,
)
from trader_domain.clock import ManualClock

NOW = 1_800_000_000_000_000_000


class Immediate:
    """The injected pause of a waiting acquire: returns at once (a held lock stays held)."""

    def __init__(self) -> None:
        self.waits = 0

    def wait_ns(self, duration_ns: int) -> None:
        assert duration_ns > 0
        self.waits += 1


def _setup(tmp_path: Path, *, with_ec: bool) -> tuple[Path, Path]:
    settings = settings_at(tmp_path)
    data = settings.bootstrap.data_path()
    if with_ec:
        directory = data / EC_DIRECTORY
        directory.mkdir(mode=0o700)
        store = EmergencyConfigStore(directory, ManualClock(NOW), owner_uid=os.geteuid())
        try:
            store.save(snapshot())
        finally:
            store.close()
    return tmp_path / "bootstrap.toml", core_database_settings(data).path


def _run(bootstrap: Path, command: str = "CLOSE_ALL") -> tuple[int, list[dict[str, object]]]:
    stream = io.StringIO()
    code = emergency_entry.main(
        ("--emergency", command, "--bootstrap", str(bootstrap)),
        app.JsonLog(stream),
        clock=ManualClock(NOW),
        waiter=Immediate(),
    )
    return code, [json.loads(line) for line in stream.getvalue().splitlines()]


def _final(lines: list[dict[str, object]]) -> dict[str, object]:
    finals = [line for line in lines if line.get("event") == "emergency_exit"]
    assert len(finals) == 1
    reports = [line for line in lines if line.get("event") == "emergency" and "result" in line]
    assert [row["result"] for row in reports] == [finals[0]["result"]]  # the mode's own report
    return finals[0]


def _sqlite_files(core_db: Path) -> list[str]:
    return sorted(p.name for p in core_db.parent.iterdir() if p.name.startswith(core_db.name))


@pytest.mark.parametrize("command", ["STOP", "CLOSE_ALL"])
def test_core_db_absent_emergency_mode_takes_the_flock_and_never_creates_core_db(
    tmp_path: Path, command: str
) -> None:
    bootstrap, core_db = _setup(tmp_path, with_ec=True)
    assert not core_db.exists()
    code, lines = _run(bootstrap, command)
    final = _final(lines)
    assert final["result"] == "LIVE_LOCKED"  # no trade face before Phase 19: nothing is sent
    assert final["code"] == "NTC.LIVE_NOT_AUTHORIZED"
    assert final["exit_state"] == "HALTED"
    assert code == EXIT_TEMPORARY
    assert not core_db.exists()  # neither created nor opened
    assert _sqlite_files(core_db) == [core_db.name + ".writer-lock"]
    notes = [line for line in lines if line.get("event") == "emergency_note"]
    assert [note["action"] for note in notes] == ["control.emergency_mode"]
    assert notes[0]["command"] == command
    assert notes[0]["at_utc_ns"] == NOW


def test_core_db_present_is_never_opened_read_or_written(tmp_path: Path) -> None:
    bootstrap, core_db = _setup(tmp_path, with_ec=True)
    core_db.write_bytes(b"SQLite format 3\x00" + b"\x01" * 4080)
    Path(core_db).chmod(0o600)
    before = core_db.stat()
    content = core_db.read_bytes()
    os.utime(core_db, ns=(before.st_atime_ns - 10**9, before.st_mtime_ns))
    marked = core_db.stat()
    code, lines = _run(bootstrap)
    after = core_db.stat()
    assert _final(lines)["result"] == "LIVE_LOCKED"
    assert code == EXIT_TEMPORARY
    assert core_db.read_bytes() == content
    assert (after.st_mtime_ns, after.st_size, after.st_ino) == (
        marked.st_mtime_ns,
        marked.st_size,
        marked.st_ino,
    )
    assert _sqlite_files(core_db) == [core_db.name, core_db.name + ".writer-lock"]


def test_while_core_holds_the_flock_emergency_mode_refuses_and_points_to_core_sock(
    tmp_path: Path,
) -> None:
    bootstrap, core_db = _setup(tmp_path, with_ec=True)
    core = WriterLock(core_db, ManualClock(NOW))
    core.acquire()
    try:
        code, lines = _run(bootstrap)
    finally:
        core.release()
    final = _final(lines)
    assert final["result"] == "REFUSED_CORE_RUNNING"
    assert final["hint"] == CORE_RUNNING_HINT
    assert "core.sock" in str(final["hint"])
    assert final["exit_state"] == "HALTED"
    assert code == EXIT_TEMPORARY
    assert not [line for line in lines if line.get("event") == "emergency_note"]


def test_a_lock_that_is_not_provably_held_is_lock_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bootstrap, core_db = _setup(tmp_path, with_ec=True)
    monkeypatch.setattr(WriterLock, "verify_still_held", lambda _self: False)
    code, lines = _run(bootstrap)
    final = _final(lines)
    assert final["result"] == "LOCK_UNAVAILABLE"
    assert final["exit_state"] == "HALTED"
    assert code == EXIT_TEMPORARY
    assert not [line for line in lines if line.get("event") == "emergency_note"]
    assert not core_db.exists()


def test_while_emergency_mode_holds_the_flock_core_cannot_start(tmp_path: Path) -> None:
    _bootstrap, core_db = _setup(tmp_path, with_ec=False)
    emergency = WriterInstanceLock(core_db, ManualClock(NOW), Immediate())
    assert emergency.try_acquire() is True
    try:
        assert not core_db.exists()
        assert lock_path_for(core_db).exists()
        with pytest.raises(WriterLockHeldError):
            WriterLock(core_db, ManualClock(NOW)).acquire()
    finally:
        emergency.release()
    assert emergency.held is False
    core = WriterLock(core_db, ManualClock(NOW))
    core.acquire()
    core.release()


def test_both_ec_slots_unreadable_sends_nothing_reports_and_halts(tmp_path: Path) -> None:
    """RC-FT29 v6: no EC, no state-changing request; a notification; exit."""
    bootstrap, core_db = _setup(tmp_path, with_ec=False)
    code, lines = _run(bootstrap)
    final = _final(lines)
    assert final["result"] == "CONFIG_UNREADABLE"
    assert final["exit_state"] == "HALTED"
    assert code == EXIT_CONFIG
    assert not core_db.exists()
    assert any(line.get("code") == "CONFIG_UNREADABLE" for line in lines)


def test_the_service_entry_routes_the_emergency_form(tmp_path: Path) -> None:
    bootstrap, core_db = _setup(tmp_path, with_ec=False)
    code = app.main(("--emergency", "STOP", "--bootstrap", str(bootstrap)))
    assert code == EXIT_CONFIG  # routed to emergency mode: no EC here, and never the service
    assert not core_db.exists()


@pytest.mark.parametrize(
    "words",
    [
        ("--emergency", "STOP"),
        ("--emergency", "stop", "--bootstrap", "/x"),
        ("--emergency", "STOP", "--emergency", "STOP"),
        ("--emergency", "STOP", "--bootstrap", "/x", "--vault-key-fd", "3"),
        ("--bootstrap", "/x", "--emergency", "HALT"),
    ],
)
def test_malformed_emergency_arguments_are_refused_without_echo(words: tuple[str, ...]) -> None:
    with pytest.raises(EmergencyModeError):
        parse_emergency_arguments(words)
    stream = io.StringIO()
    assert emergency_entry.main(words, app.JsonLog(stream)) == EXIT_CONFIG
    assert "/x" not in stream.getvalue()
    assert "HALTED" in stream.getvalue()


def test_either_argument_order_is_accepted() -> None:
    first = parse_emergency_arguments(("--bootstrap", "/b.toml", "--emergency", "CLOSE_ALL"))
    second = parse_emergency_arguments(("--emergency", "CLOSE_ALL", "--bootstrap", "/b.toml"))
    assert first == second
    assert first.bootstrap == Path("/b.toml")


def test_the_emergency_composition_imports_no_key_holder_and_no_trade_face() -> None:
    """RC-FT24.e3: emergency mode and ctl hold no key; before Phase 19 no write path exists."""
    tree = ast.parse(Path(emergency_entry.__file__).read_text(encoding="utf-8"))
    imported = {
        node.module or ""
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    } | {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
         for alias in node.names}  # fmt: skip
    for module in imported:
        for forbidden in ("trader_safebox", "vault", "trade_face", "signing", "binance"):
            assert forbidden not in module, module
    assert emergency_entry.no_trade_face(snapshot()) is None
