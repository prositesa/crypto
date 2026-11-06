"""Actual hardened Core entry subprocess, private fixtures, no vault or network."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.service.test_app import settings_at
from tests.unit.store.support import timeout_s


def invoke(bootstrap: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    code = (
        "import sys; sys.path.insert(0," + repr(str(PROJECT_ROOT / "src")) + "); "
        "from trader.sys.service.__main__ import main; "
        "raise SystemExit(main("
        + repr(["--provision-safety", "--bootstrap", str(bootstrap), *extra])
        + "))"
    )
    return subprocess.run(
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
