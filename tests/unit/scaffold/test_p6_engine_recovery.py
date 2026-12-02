"""Original RouterLock recovery stays busy until the original namespace is gone."""

import json
import os
from pathlib import Path

import pytest
from scripts import linux_gate as gate


@pytest.mark.parametrize("case", ["present", "absent"])
def test_recovery_lock_record_retains_busy_until_original_scope_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """The actual flock and lock record survive a prior recovery-owner crash."""
    run = gate._P6_RETAINED_ENGINE_RUN
    protected = tmp_path / "owned-original"
    protected.mkdir()
    record = {"run": run, "pid": 2**22, "recovery": "p6-engine-vfs-original.v1"}
    lock_path = tmp_path / gate.ROUTER_LOCK_NAME
    lock_path.write_text(json.dumps(record), encoding="ascii")
    original_bytes = lock_path.read_bytes()

    class Scope:
        def __init__(self, selected: str) -> None:
            assert selected == run
            self.directory = (
                os.open(protected, os.O_RDONLY | os.O_DIRECTORY) if case == "present" else None
            )

        def verify(self) -> None:
            if self.directory is not None:
                os.fstat(self.directory)

        def close(self) -> None:
            if self.directory is not None:
                os.close(self.directory)
                self.directory = None

    monkeypatch.setattr(gate, "_RootRoleScope", Scope)
    if case == "present":
        try:
            unexpected = gate.RouterLock.acquire(tmp_path, "another-run")
        except gate.RouterBusyError:
            pass
        else:
            try:
                pytest.fail("retained recovery scope admitted a competing job")
            finally:
                unexpected.release()
        assert lock_path.read_bytes() == original_bytes
    else:
        lock = gate.RouterLock.acquire(tmp_path, "another-run")
        lock.release()
        assert lock_path.read_bytes() == b""
