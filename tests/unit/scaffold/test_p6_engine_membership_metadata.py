"""Read-only facts at the actual engine membership refusal."""

from __future__ import annotations

import io
import os
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Never

from scripts import linux_p6_capabilities as capabilities

if TYPE_CHECKING:
    import pytest


def test_membership_observation_reports_current_process_facts() -> None:
    membership = Path("/proc/self/cgroup").read_bytes()
    observed = capabilities._membership_observation(membership)
    assert observed["membership"] == {"status": "OK", "ascii": membership.decode("ascii")}
    filesystem = observed["filesystem"]
    info = Path("/sys/fs/cgroup").stat()
    assert filesystem["status"] == "OK"
    assert filesystem["device"] == info.st_dev
    assert filesystem["inode"] == info.st_ino
    assert filesystem["readonly"] == bool(os.statvfs("/sys/fs/cgroup").f_flag & os.ST_RDONLY)
    assert isinstance(filesystem["magic"], int)
    mountinfo = observed["mountinfo"]
    assert mountinfo["status"] in {"OK", "OVERSIZE"}
    if mountinfo["status"] == "OK":
        actual = Path("/proc/self/mountinfo").read_text(encoding="ascii").splitlines()
        assert all(line in actual for line in mountinfo["lines"])


def test_refusal_includes_facts_without_attempting_a_cgroup_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_open = Path.open

    def open_fixture(path: Path, *args: Any, **kwargs: Any) -> Any:
        if str(path) == "/proc/self/cgroup":
            return io.BytesIO(b"0::/synthetic-non-root\n")
        return original_open(path, *args, **kwargs)

    def unexpected_write(*_args: Any, **_kwargs: Any) -> Never:
        raise AssertionError("refused membership must not create a cgroup")

    monkeypatch.setattr(Path, "open", open_fixture)
    monkeypatch.setattr(capabilities, "_mkdir_engine_cgroup", unexpected_write)
    control = SimpleNamespace(_role_active=lambda _timer: None, _role_write=unexpected_write)
    result = capabilities.run_engine(control, 1, None, -1, -1)
    assert result["cleanup"] == "COMPLETE"
    assert result["cgroup_create"] == {"status": "REFUSED_MEMBERSHIP"}
    assert result["membership_observation"]["membership"] == {
        "status": "OK",
        "ascii": "0::/synthetic-non-root\n",
    }
    assert result["membership_observation"]["filesystem"]["status"] == "OK"


def test_membership_observation_does_not_present_truncated_or_non_ascii_data() -> None:
    assert capabilities._membership_observation(b"x" * (capabilities._LIMIT + 1))["membership"] == {
        "status": "OVERSIZE"
    }
    assert capabilities._membership_observation(b"\xff")["membership"] == {"status": "NON_ASCII"}
