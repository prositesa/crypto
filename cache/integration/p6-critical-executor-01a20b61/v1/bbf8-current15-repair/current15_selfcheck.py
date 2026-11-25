"""Genuine own-UID FS controls; no target, native profile or Root-positive result."""

from __future__ import annotations

# ruff: noqa: INP001, S101, ANN401, T201 -- Standalone CACHE dynamic-module/kernel controls.
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

AREA = Path(__file__).resolve().parent


def load(name: str, filename: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, AREA / filename)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def unchanged_fds() -> set[str]:
    return set(os.listdir("/proc/self/fd"))  # noqa: PTH208 -- Enumerate the kernel's numeric FD entries.


def expect_refusal(core: Any, call: Any, code: str) -> None:
    try:
        call()
    except core.RetirementRefusedError as error:
        if str(error) != code:
            raise AssertionError("UNEXPECTED_REFUSAL_CODE") from error
    else:
        raise AssertionError("EXPECTED_REAL_REFUSAL")


def roles(core: Any, resources: Any, base: Path, parent: int) -> None:
    outside = base / "outside"
    outside.write_bytes(b"own public sentinel")
    outside_before = core.identity(outside.stat())
    (base / "role").mkdir()
    role = os.open("role", core.DIR_FLAGS, dir_fd=parent)
    try:
        os.symlink(str(outside), "link", dir_fd=role)
        initial = core.identity(os.fstat(role))
    finally:
        os.close(role)
    prefix = resources.RolePrefix(
        core, parent, "role", initial, frozenset({os.getuid()}), active=lambda: None
    )
    try:
        plan = prefix.preflight()
        assert plan["entries"] == 1
        report = prefix.retire()
        assert report["removed"] is True
        assert not (base / "role").exists()
        assert core.identity(outside.stat()) == outside_before
        assert outside.read_bytes() == b"own public sentinel"
    finally:
        prefix.close()
    (base / "replaced").mkdir()
    initial = core.identity((base / "replaced").stat())
    prefix = resources.RolePrefix(
        core, parent, "replaced", initial, frozenset({os.getuid()}), active=lambda: None
    )
    try:
        (base / "replaced").rename(base / "held-old")
        (base / "replaced").mkdir()
        expect_refusal(core, prefix.preflight, "PREFIX_ROOT_CHANGED")
    finally:
        prefix.close()


def physical_edges(core: Any, resources: Any, base: Path, parent: int) -> None:
    (base / "ancestor").mkdir()
    child = os.open("ancestor", core.DIR_FLAGS, dir_fd=parent)
    try:
        edges = [(parent, "ancestor", child, core.identity(os.fstat(child))[:5])]
        resources.check_parent_edges(core, edges, lambda: None)
        (base / "ancestor").rename(base / "ancestor-old")
        (base / "ancestor").mkdir()
        expect_refusal(
            core,
            lambda: resources.check_parent_edges(core, edges, lambda: None),
            "FIXED_PARENT_NAMED_HELD_CHANGED",
        )
        os.mkdir("default-ca", dir_fd=child)
        expected = core.identity(os.stat("default-ca", dir_fd=child, follow_symlinks=False))
        resources.check_nested_birth(core, child, expected)
        os.rename("default-ca", "nested-old", src_dir_fd=child, dst_dir_fd=child)
        os.mkdir("default-ca", dir_fd=child)
        expect_refusal(
            core,
            lambda: resources.check_nested_birth(core, child, expected),
            "CURRENT_NESTED_PREFIX_CHANGED",
        )
    finally:
        os.close(child)


def current_shapes(core: Any, probe: Any, resources: Any, parent: int) -> None:
    # Actual current15 producer records pass every shape/UID/mode/birth contract.
    # The real own-UID FD is intentionally a different physical DATA: it MUST refuse.
    facts = json.loads((AREA / "current_public_facts.json").read_bytes())
    held = {"/": parent, "/run": parent, "/data": parent}
    before = unchanged_fds()
    expect_refusal(
        core,
        lambda: resources.CurrentResources(
            core, probe, held, facts, guard=lambda: None, active=lambda: None
        ),
        "CURRENT_DATA_INITIAL_CHANGED",
    )
    assert unchanged_fds() == before


def main() -> None:
    assert sys.platform == "linux"
    assert os.geteuid() != 0
    core = load("current15_actual_core", "control_core.py")
    probe = load("current15_actual_probe", "control_probe.py")
    resources = load("current15_actual_resources", "native_current_resources.py")
    before = unchanged_fds()
    with tempfile.TemporaryDirectory(prefix="p6-current15-own-") as raw:
        base = Path(raw)
        parent = os.open(base, core.DIR_FLAGS)
        try:
            current_shapes(core, probe, resources, parent)
            roles(core, resources, base, parent)
            physical_edges(core, resources, base, parent)
        finally:
            os.close(parent)
    assert unchanged_fds() == before
    print(
        "CURRENT15_OWN_FS_OK shapes/refusal symlink/no-follow replacement/nested/ancestor FDclean"
    )


if __name__ == "__main__":
    main()
