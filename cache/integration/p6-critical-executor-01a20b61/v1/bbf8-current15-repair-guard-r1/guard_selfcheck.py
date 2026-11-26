"""Only own temporary FD trees: actual delegated fixed-parent race regression."""

from __future__ import annotations

# ruff: noqa: ANN401, INP001, S101, T201 -- Standalone local dynamic-module FD control.
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

AREA = Path(__file__).resolve().parent
REPLACE_ON_CALLBACK = 2


def load(name: str, filename: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, AREA / filename)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def fds() -> set[str]:
    return set(os.listdir("/proc/self/fd"))  # noqa: PTH208 -- Own numeric FDs only; no targets read.


def close_test_fds(core: Any, prefix: Any, descriptors: list[int]) -> None:
    primary = sys.exception()
    try:
        if prefix is not None:
            prefix.close(primary)
    except BaseException as error:
        primary = error
        raise
    finally:
        core.close_owned(descriptors, primary)


def verify_effect(
    core: Any,
    prefix: Any,
    root: Path,
    expected_payload: tuple[int, ...],
    *,
    guarded: bool,
) -> dict[str, object]:
    refusal = None
    try:
        prefix.retire()
    except core.RetirementRefusedError as error:
        refusal = str(error)
    held_payload = root / "held-old/subject/sentinel"
    if guarded:
        assert refusal == "FIXED_PARENT_NAMED_HELD_CHANGED"
        assert core.identity(held_payload.stat()) == expected_payload
        assert held_payload.read_bytes() == b"own temporary public sentinel"
        return {"refused_before_mutation": True, "owned_payload_preserved": True}
    assert refusal is None
    assert not held_payload.exists()
    oracle_failure = None
    try:
        assert held_payload.exists(), "UNGUARDED_DELEGATION_MUTATED_OWN_TREE"
    except AssertionError as error:
        oracle_failure = str(error)
    assert oracle_failure == "UNGUARDED_DELEGATION_MUTATED_OWN_TREE"
    return {"original_oracle_failed": True, "only_owned_payload_removed": True}


def exercise(core: Any, resources: Any, *, role: bool, guarded: bool) -> dict[str, object]:
    before = fds()
    result: dict[str, object] = {"role_prefix": role, "guarded": guarded}
    with tempfile.TemporaryDirectory(prefix="p6-parent-effect-own-") as raw:
        root = Path(raw)
        (root / "ancestor").mkdir()
        (root / "ancestor/subject").mkdir()
        payload = root / "ancestor/subject/sentinel"
        payload.write_bytes(b"own temporary public sentinel")
        expected_payload = core.identity(payload.stat())
        root_fd = os.open(root, core.DIR_FLAGS)
        ancestor_fd = os.open("ancestor", core.DIR_FLAGS, dir_fd=root_fd)
        prefix = None
        armed = False
        calls = 0
        replaced = False

        def base_active() -> None:
            nonlocal calls, replaced
            if armed:
                calls += 1
                if calls == REPLACE_ON_CALLBACK:
                    os.rename("ancestor", "held-old", src_dir_fd=root_fd, dst_dir_fd=root_fd)
                    os.mkdir("ancestor", mode=0o700, dir_fd=root_fd)
                    replaced = True

        try:
            edges = [(root_fd, "ancestor", ancestor_fd, core.identity(os.fstat(ancestor_fd))[:5])]
            active = (
                resources.active_with_parent_edges(core, edges, base_active)
                if guarded
                else base_active
            )
            expected = core.identity(os.stat("subject", dir_fd=ancestor_fd, follow_symlinks=False))
            allowed = frozenset({os.getuid()})
            prefix = (
                resources.RolePrefix(core, ancestor_fd, "subject", expected, allowed, active=active)
                if role
                else core.Prefix(ancestor_fd, "subject", expected, allowed, active=active)
            )
            prefix.preflight()
            # This actual outer named-edge check passes. The owned replacement occurs later,
            # from the unchanged base callback invoked by the real delegated Prefix.retire.
            resources.check_parent_edges(core, edges, base_active)
            armed = True
            effect = verify_effect(core, prefix, root, expected_payload, guarded=guarded)
            assert replaced
            result.update(effect)
        finally:
            close_test_fds(core, prefix, [ancestor_fd, root_fd])
    assert fds() == before
    result["all_owned_temp_files_and_FDs_retired"] = True
    return result


def main() -> None:
    assert sys.platform == "linux"
    assert os.geteuid() != 0
    core = load("local_guard_core", "control_core.py")
    fixed = load("local_guard_fixed", "native_current_resources.py")
    legacy = load("local_guard_legacy", "legacy_resources.py")
    results = []
    for role in (False, True):
        results.append(exercise(core, legacy, role=role, guarded=False))
        results.append(exercise(core, fixed, role=role, guarded=True))
    print(
        json.dumps(
            {"scope": "OWN_TEMP_FD_ONLY_NO_NATIVE_PROFILE_OR_REAL_RESOURCES", "results": results}
        )
    )


if __name__ == "__main__":
    main()
