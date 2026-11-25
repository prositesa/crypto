"""Actual assembled APIs on ordinary x86/nonRoot; only genuine profile refusal."""

from __future__ import annotations

# ruff: noqa: INP001, S101 -- One Linux workflow-composition pytest oracle, never Root acceptance.
import errno
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

HERE = Path(__file__).resolve().parent
MODULES = {
    "probe": "native_readonly_probe.py",
    "core": "native_prefix_retirement.py",
    "namespace": "namespace_mechanics.py",
    "coordinator": "native_disposition.py",
    "geometry": "native_namespace_geometry.py",
    "resources": "native_current_resources.py",
}


def _load(name: str, filename: str) -> ModuleType:
    full_name = "current_composition_" + name
    spec = importlib.util.spec_from_file_location(full_name, HERE / filename)
    if spec is None or spec.loader is None:
        raise RuntimeError("Actual workflow module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = module
    spec.loader.exec_module(module)
    return module


def _fd_metadata() -> dict[int, tuple[int, int, int]]:
    observed = {}
    for name in os.listdir("/proc/self/fd"):  # noqa: PTH208 -- Own numeric FD metadata only.
        descriptor = int(name)
        try:
            row = os.fstat(descriptor)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
        else:
            observed[descriptor] = row.st_dev, row.st_ino, row.st_mode
    return observed


def test_actual_current_assembly_reaches_real_non_native_profile_refusal() -> None:
    assert sys.platform == "linux"
    assert os.uname().machine == "x86_64"
    assert os.geteuid() != 0
    modules = {name: _load(name, filename) for name, filename in MODULES.items()}
    before_fix = _load("before_fix", "native_run_current_before_api_fix.py")
    corrected = _load("corrected", "native_run_current.py")
    expected = json.loads(
        (HERE / "current_public_facts_for_control.json").read_text(encoding="utf-8")
    )
    namespace_sha = hashlib.sha256((HERE / MODULES["namespace"]).read_bytes()).hexdigest()
    before = _fd_metadata()
    # This is the actual historical API failure, not a mocked missing attribute.
    with pytest.raises(AttributeError, match="RemovalProgress"):
        before_fix.run(modules, expected, None, {}, namespace_sha)
    assert _fd_metadata() == before
    # All original guards execute as written. The first real architecture guard
    # refuses before timerfd creation or native path opening in owner.open().
    with pytest.raises(ValueError, match=r"^NATIVE_P6_ONLY$"):
        corrected.run(modules, expected, None, {}, namespace_sha)
    assert _fd_metadata() == before
