"""Actual hardened Core entry subprocess, private fixtures, no vault or network."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.service.test_app import settings_at
from tests.unit.store.support import timeout_s
from trader.config.settings import Settings
from trader.store import DatabaseSettings
from trader.store.migrate import SchemaFact
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service import app, safety_boot


def invoke(bootstrap: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    code = (
        "import sys; sys.path.insert(0," + repr(str(PROJECT_ROOT / "src")) + "); "
        "from trader.sys.service.__main__ import main; "
        "raise SystemExit(main("
        + repr(["--provision-safety", "--bootstrap", str(bootstrap), *extra])
        + "))"
    )
    return subprocess.run(  # guard-ok: provision only; no child process
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout_s(),
        check=False,
    )


def test_hardened_explicit_first_provision_and_repeated_refusal_preserve_state(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path)
    bootstrap = tmp_path / "bootstrap.toml"
    first = invoke(bootstrap)
    assert first.returncode == 0, first.stdout + first.stderr
    directory = settings.bootstrap.data_path() / "emergency"
    socket_path = settings.bootstrap.ipc_socket_path()
    assert socket_path is not None
    before = {p.name: p.read_bytes() for p in directory.iterdir()}
    assert {"control-notes.ejc", ".control-notes.head", ".journal.lock"} <= set(before)
    assert not socket_path.exists()
    again = invoke(bootstrap)
    assert again.returncode == 75
    assert any(
        json.loads(line).get("state") == "SAFETY_PROVISION_REFUSED"
        for line in again.stdout.splitlines()
    )
    assert {p.name: p.read_bytes() for p in directory.iterdir()} == before
    assert not socket_path.exists()


@pytest.mark.parametrize(
    "extra", [["--vault-key-fd", "3"], ["--provision-safety"], ["--emergency", "STOP"]]
)
def test_explicit_provision_rejects_mixed_modes_without_creating_safety_state(
    tmp_path: Path, extra: list[str]
) -> None:
    settings = settings_at(tmp_path)
    socket_path = settings.bootstrap.ipc_socket_path()
    assert socket_path is not None
    outcome = invoke(tmp_path / "bootstrap.toml", *extra)
    assert outcome.returncode == 78
    assert not (settings.bootstrap.data_path() / "emergency").exists()
    assert not socket_path.exists()


def _provision_state_pins(directory: Path) -> dict[str, tuple[int, int, int, int, str]]:
    if not directory.exists():
        return {}
    pins = {}
    for path in directory.iterdir():
        stat = path.stat()
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        pins[path.name] = (stat.st_dev, stat.st_ino, stat.st_mode, stat.st_size, digest)
    return pins


def _assert_closed_provision_state(
    phase: str,
    directory: Path,
    before: dict[str, tuple[int, int, int, int, str]],
    owners: list[ExecutionStoreRuntime],
    closed: list[ExecutionStoreRuntime],
) -> None:
    assert len(owners) == 1
    assert closed == owners
    with pytest.raises(WriterClosedError):
        _ = owners[0].core_writer
    assert _provision_state_pins(directory) == before
    if phase == "close":
        assert {"control-notes.ejc", ".control-notes.head", ".journal.lock"} <= set(before)
    else:
        assert before == {}
        assert not directory.exists()


@pytest.mark.parametrize("phase", ["open", "provision", "close"])
def test_actual_provision_entry_normalizes_real_sqlite_lifetime_failure_and_closes_owner(
    phase: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Direct public entry seam: real Store/SQLite/provision, no daemon/peer/credential approval.
    settings = settings_at(tmp_path)
    directory = settings.bootstrap.data_path() / "emergency"
    ipc = settings.bootstrap.ipc_socket_path()
    assert ipc is not None
    real_open = ExecutionStoreRuntime.open_writer
    real_close = ExecutionStoreRuntime.close
    real_provision = safety_boot.provision
    owners: list[ExecutionStoreRuntime] = []
    closed: list[ExecutionStoreRuntime] = []
    phases: list[str] = []
    before: dict[str, tuple[int, int, int, int, str]] = {}

    def fail_sql(store: ExecutionStoreRuntime) -> None:
        nonlocal before
        before = _provision_state_pins(directory)
        store.core_writer.call(lambda writer: writer.query("SELECT FROM provision_boundary_DATA"))
        raise AssertionError("native SQLite syntax failure did not occur")

    def open_writer(
        store: ExecutionStoreRuntime,
        database: DatabaseSettings,
        *,
        wait_for_dead_holder: bool,
    ) -> SchemaFact:
        owners.append(store)
        fact = real_open(store, database, wait_for_dead_holder=wait_for_dead_holder)
        if phase == "open":
            phases.append("open")
            fail_sql(store)
        return fact

    def provision(value: Settings, store: ExecutionStoreRuntime, root: Path) -> None:
        assert root == directory
        assert store in owners
        if phase == "provision":
            phases.append("provision")
            fail_sql(store)
        real_provision(value, store, root)

    def close(store: ExecutionStoreRuntime) -> None:
        try:
            if phase == "close":
                phases.append("close")
                fail_sql(store)
        finally:
            real_close(store)
            closed.append(store)

    monkeypatch.setattr(ExecutionStoreRuntime, "open_writer", open_writer)
    monkeypatch.setattr(ExecutionStoreRuntime, "close", close)
    monkeypatch.setattr(safety_boot, "provision", provision)
    assert (
        app._provision_entry(
            ["--provision-safety", "--bootstrap", str(tmp_path / "bootstrap.toml")]
        )
        == 75
    )
    assert phases == [phase]
    _assert_closed_provision_state(phase, directory, before, owners, closed)
    assert not ipc.exists()
    output = capsys.readouterr()
    assert "provision_boundary_DATA" not in output.out
    assert "provision_boundary_DATA" not in output.err
    assert any(
        json.loads(line).get("state") == "SAFETY_PROVISION_REFUSED"
        for line in output.out.splitlines()
    )
