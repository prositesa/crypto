"""Existing SafeBox ledger startup DATA; no vault binding or signing readiness claim."""

import json
import sqlite3
import subprocess
import sys
import threading
from contextlib import closing
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import FakeClock
from trader_safebox import ledger as native
from trader_safebox.ledger import GENESIS, Ledger, LedgerError, LedgerKind

CHILD = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from trader_safebox import sbx
from trader_safebox.ledger import Ledger
state, mode = Path(sys.argv[2]), sys.argv[3]
called = {"selftest": False, "runtime": False}
actual = sbx.selftest.run
class BeforeIo(Exception): pass
def selftest(*args, **kwargs):
    called["selftest"] = True
    return actual(*args, **kwargs)
def stop_after_real_ledger(*args, **kwargs):
    with closing_ledger(*args, **kwargs): pass
    called["runtime"] = True
    raise BeforeIo
from contextlib import closing
def closing_ledger(*args, **kwargs): return closing(Ledger(*args, **kwargs))
sbx.selftest.run = selftest
sbx.Ledger = stop_after_real_ledger
sbx.production_layout = lambda: sbx.Layout(state, state/"run", "unused", "unused")
try: code = sbx.main([mode])
except BeforeIo: code = 99
print(json.dumps({"exit": code, **called}))
"""


def invoke(state: Path, mode: str = "serve") -> tuple[dict[str, object], str]:
    source = Path(__file__).resolve().parents[2] / "src"
    done = subprocess.run(  # guard-ok: ledger/selftest only; no child process
        [sys.executable, "-I", "-B", "-c", CHILD, str(source), str(state), mode],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=True,
    )
    return json.loads(done.stdout.splitlines()[-1]), done.stderr


@pytest.mark.parametrize("state_kind", ["missing", "empty", "corrupt"])
def test_actual_main_refuses_before_real_selftest_or_runtime_mutation(
    tmp_path: Path, state_kind: str
) -> None:
    path = tmp_path / "sbox.db"
    if state_kind == "empty":
        path.touch()
    elif state_kind == "corrupt":
        with closing(Ledger(path, clock=FakeClock())) as ledger:
            ledger.record(LedgerKind.SECURITY_EVENT, {"fixture": True})
        with closing(sqlite3.connect(path, isolation_level=None)) as raw:
            raw.execute("UPDATE ledger SET sha=?", ("f" * 64,))
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}
    reply, error = invoke(tmp_path)
    assert reply == {"exit": 78, "selftest": False, "runtime": False}
    assert error == "SBOX_STARTUP_UNRESTORED\n"
    after = {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}
    # SQLite mode=ro can maintain operational WAL/SHM files; never claim otherwise.
    operational = {"sbox.db-wal", "sbox.db-shm"}
    assert set(after) - set(before) <= operational
    assert all(
        after[name] == content for name, content in before.items() if name not in operational
    )
    if state_kind != "corrupt":
        assert after == before  # metadata refusal never opens SQLite
    assert not (tmp_path / "journal").exists()


def test_explicit_selftest_still_runs_and_valid_existing_main_reaches_locked_runtime(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sbox.db"
    with closing(Ledger(path, clock=FakeClock())) as ledger:
        ledger.verify()  # Original empty-ledger diagnostic behavior is unchanged.
        first = ledger.record(LedgerKind.SECURITY_EVENT, {"fixture": True})
        assert first == 1
    diagnostic, _ = invoke(tmp_path, "selftest")
    assert diagnostic == {"exit": 0, "selftest": True, "runtime": False}
    reply, error = invoke(tmp_path)
    assert reply == {"exit": 99, "selftest": True, "runtime": True}
    assert error == ""


def test_observation_uses_actual_first_hash_and_committed_wal_without_writes(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sbox.db"
    with closing(Ledger(path, clock=FakeClock())) as ledger:
        ledger.record(LedgerKind.SECURITY_EVENT, {"one": True})
        first = ledger.head()[1]
        ledger.record(LedgerKind.SECURITY_EVENT, {"two": True})
        head = ledger.head()
        before = path.read_bytes()
        observed = native.observe_existing_ledger(path)
        assert observed.genesis_sha256 == first != GENESIS
        assert (observed.last_sequence, observed.head_sha256) == head
        assert path.read_bytes() == before
        ledger.verify()
        assert ledger.head() == head


@pytest.mark.parametrize("fault", ["seq", "kind", "fields", "prev", "sha"])
def test_shared_original_verifier_and_observer_both_refuse_actual_tamper(
    tmp_path: Path, fault: str
) -> None:
    path = tmp_path / "sbox.db"
    with closing(Ledger(path, clock=FakeClock())) as ledger:
        ledger.record(LedgerKind.SECURITY_EVENT, {"one": True})
        with closing(sqlite3.connect(path, isolation_level=None)) as raw:
            value: str | int = 2 if fault == "seq" else "tampered"
            raw.execute(f"UPDATE ledger SET {fault}=?", (value,))  # noqa: S608 - literal test columns
        with pytest.raises(LedgerError, match="ledger chain broken"):
            ledger.verify()
        with pytest.raises(LedgerError, match="existing ledger unavailable"):
            native.observe_existing_ledger(path)


@pytest.mark.parametrize("kind", ["absent", "zero", "empty-ledger", "symlink"])
def test_missing_empty_or_symlink_never_becomes_an_initialized_ledger(
    tmp_path: Path, kind: str
) -> None:
    path = tmp_path / "sbox.db"
    if kind == "zero":
        path.touch()
    elif kind in {"empty-ledger", "symlink"}:
        target = path if kind == "empty-ledger" else tmp_path / "other.db"
        with closing(Ledger(target, clock=FakeClock())):
            pass
        if kind == "symlink":
            path.symlink_to(target)
    with pytest.raises(LedgerError, match="existing ledger unavailable"):
        native.observe_existing_ledger(path)
    assert (not path.exists()) is (kind == "absent")


def test_observer_snapshot_stays_coherent_during_actual_writer_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "sbox.db"
    entered, release = threading.Event(), threading.Event()
    observed: list[native.ExistingLedger] = []
    errors: list[Exception] = []
    actual_sha = native._sha

    def gated(seq: int, at: int, kind: str, fields: str, prev: str) -> str:
        result = actual_sha(seq, at, kind, fields, prev)
        if threading.current_thread() is worker and not entered.is_set():
            entered.set()
            assert release.wait(5)
        return result

    def read() -> None:
        try:
            observed.append(native.observe_existing_ledger(path))
        except Exception as error:  # noqa: BLE001 - report actual worker failure, never success
            errors.append(error)

    with closing(Ledger(path, clock=FakeClock())) as ledger:
        ledger.record(LedgerKind.SECURITY_EVENT, {"one": True})
        monkeypatch.setattr(native, "_sha", gated)
        worker = threading.Thread(target=read)
        worker.start()
        try:
            assert entered.wait(5)
            ledger.record(LedgerKind.SECURITY_EVENT, {"two": True})
        finally:
            release.set()
            worker.join(5)
        assert not worker.is_alive()
        assert errors == []
        assert observed[0].last_sequence == 1
        assert native.observe_existing_ledger(path).last_sequence == 2
