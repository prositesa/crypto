"""Own-tempFS causal durability/progress controls; no Root-positive or target use."""

from __future__ import annotations

# ruff: noqa: ANN401, INP001, S101, T201 -- Standalone dynamic CACHE/kernel controls.
import importlib.util
import json
import os
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

if TYPE_CHECKING:
    from collections.abc import Callable

AREA = Path(__file__).resolve().parent


def load(name: str, filename: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, AREA / filename)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def descriptors() -> set[str]:
    return set(os.listdir("/proc/self/fd"))  # noqa: PTH208 -- Numeric kernel FD census.


def refused(core: Any, action: Callable[[], object], code: str) -> None:
    try:
        action()
    except core.RetirementRefusedError as error:
        if str(error) != code:
            raise AssertionError("WRONG_CLOSED_REFUSAL") from error
    else:
        raise AssertionError("EXPECTED_REAL_REFUSAL")


class Trace:
    """Pass-through observation of successful real fsync/rmdir syscalls only."""

    def __init__(self) -> None:
        self.original_fsync, self.original_rmdir = os.fsync, os.rmdir
        self.rows: list[tuple[str, tuple[int, int], tuple[int, int] | None]] = []
        self.stack: ExitStack | None = None

    def fsync(self, fd: int) -> None:
        info = os.fstat(fd)
        self.original_fsync(fd)
        self.rows.append(("FSYNC", (info.st_dev, info.st_ino), None))

    def rmdir(self, path: str, *, dir_fd: int | None = None) -> None:
        info = os.stat(path, dir_fd=dir_fd, follow_symlinks=False)
        assert dir_fd is not None
        parent = os.fstat(dir_fd)
        self.original_rmdir(path, dir_fd=dir_fd)
        self.rows.append(("RMDIR", (info.st_dev, info.st_ino), (parent.st_dev, parent.st_ino)))

    def install(self) -> None:
        with ExitStack() as stack:
            stack.enter_context(patch.object(os, "fsync", self.fsync))
            stack.enter_context(patch.object(os, "rmdir", self.rmdir))
            self.stack = stack.pop_all()

    def restore(self) -> None:
        stack, self.stack = self.stack, None
        assert stack is not None
        stack.close()

    def ordering(self) -> tuple[int, int]:
        missing_own = removed = 0
        for index, (kind, identity, parent) in enumerate(self.rows):
            if kind != "RMDIR":
                continue
            removed += 1
            if not any(row[:2] == ("FSYNC", identity) for row in self.rows[:index]):
                missing_own += 1
            following = next(row for row in self.rows[index + 1 :] if row[0] == "FSYNC")
            assert following[1] == parent
        return missing_own, removed


def tree_run(
    core: Any, resources: Any, base: Path, parent: int, *, current: bool, empty: bool
) -> tuple[int, int]:
    name = ("current" if current else "old") + ("-empty" if empty else "-nested")
    root = base / name
    root.mkdir()
    # Genuine prior dirtiness, deliberately not fsynced before the method under test.
    (root / "prior").write_bytes(b"own public fixture")
    (root / "prior").unlink()
    if not empty:
        (root / "default-ca").mkdir()
        (root / "default-ca" / "initial-empty").mkdir()
        (root / "initial-empty").mkdir()
    initial = core.identity(root.stat())
    completed = []
    if current:
        prefix = resources.DurablePrefix(
            core,
            parent,
            name,
            initial,
            frozenset({os.getuid()}),
            active=lambda: None,
            observation=(lambda path, report: completed.append((path, report)), {}),
        )
    else:
        prefix = core.Prefix(parent, name, initial, frozenset({os.getuid()}), active=lambda: None)
    trace = Trace()
    try:
        prefix.preflight()
        trace.install()
        prefix.retire()
    finally:
        trace.restore()
        prefix.close()
    result = trace.ordering()
    assert not root.exists()
    if current:
        assert result[0] == 0
        expected = [resources.PUBLIC] if empty else [resources.NESTED, resources.PUBLIC]
        assert [row[0] for row in completed] == expected
    else:
        assert result[0] > 0
    return result


class StopAfterNestedError(Exception):
    """Control-local callback stop after an actual confirmed nested-prefix barrier."""


def partial_progress(core: Any, resources: Any, base: Path, parent: int) -> None:
    root = base / "partial"
    root.mkdir()
    (root / "default-ca").mkdir()
    seen = []

    def stop(path: str, report: dict[str, Any]) -> None:
        seen.append((path, report))
        assert path == resources.NESTED
        assert (root / "default-ca").exists() is False
        raise StopAfterNestedError

    prefix = resources.DurablePrefix(
        core,
        parent,
        "partial",
        core.identity(root.stat()),
        frozenset({os.getuid()}),
        active=lambda: None,
        observation=(stop, {}),
    )
    try:
        prefix.preflight()
        try:
            prefix.retire()
        except StopAfterNestedError:
            pass
        else:
            raise AssertionError("STOP_CALLBACK_NOT_CARRIED")
        assert [row[0] for row in seen] == [resources.NESTED]
        assert root.is_dir()
    finally:
        prefix.close()


def mixed_absence_and_ancestor(core: Any, resources: Any, base: Path, parent: int) -> None:
    absent = tuple("absent-" + str(index) for index in range(13))
    trace = Trace()
    try:
        trace.install()
        resources.flush_absent_parent(core, parent, absent, lambda: None, lambda: None)
    finally:
        trace.restore()
    assert trace.rows == [("FSYNC", core.identity(os.fstat(parent))[:2], None)]
    assert all(not (base / name).exists() for name in absent)
    (base / absent[0]).mkdir()
    refused(
        core,
        lambda: resources.flush_absent_parent(core, parent, absent, lambda: None, lambda: None),
        "PRIOR_ABSENT_PREFIX_REAPPEARED",
    )
    (base / "ancestor").mkdir()
    child = os.open("ancestor", core.DIR_FLAGS, dir_fd=parent)
    try:
        (base / "ancestor" / "current").mkdir()
        edges = [(parent, "ancestor", child, core.identity(os.fstat(child))[:5])]
        checked = resources.active_with_parent_edges(core, edges, lambda: None)
        prefix = resources.DurablePrefix(
            core,
            child,
            "current",
            core.identity((base / "ancestor" / "current").stat()),
            frozenset({os.getuid()}),
            active=checked,
        )
        try:
            prefix.preflight()
            (base / "ancestor").rename(base / "held-ancestor")
            (base / "ancestor").mkdir()
            refused(core, prefix.retire, "FIXED_PARENT_NAMED_HELD_CHANGED")
            refused(
                core,
                lambda: resources.flush_absent_parent(
                    core,
                    child,
                    (),
                    lambda: resources.check_parent_edges(core, edges, lambda: None),
                    lambda: None,
                ),
                "FIXED_PARENT_NAMED_HELD_CHANGED",
            )
            assert (base / "held-ancestor" / "current").is_dir()
        finally:
            prefix.close()
    finally:
        os.close(child)


def actual_shapes(core: Any, probe: Any, resources: Any, parent: int) -> None:
    facts = json.loads((AREA / "current_public_facts.json").read_bytes())
    before = descriptors()
    refused(
        core,
        lambda: resources.CurrentResources(
            core,
            probe,
            {"/": parent, "/run": parent, "/data": parent},
            facts,
            guard=lambda: None,
            active=lambda: None,
        ),
        "CURRENT_DATA_INITIAL_CHANGED",
    )
    assert descriptors() == before


def main() -> None:
    assert sys.platform == "linux"
    assert os.geteuid() != 0
    core = load("partial_actual_core", "control_core.py")
    probe = load("partial_actual_probe", "control_probe.py")
    resources = load("partial_actual_resources", "native_current_resources.py")
    before = descriptors()
    results = []
    with tempfile.TemporaryDirectory(prefix="p6-partial-public-own-") as raw:
        base = Path(raw)
        parent = os.open(base, core.DIR_FLAGS)
        try:
            actual_shapes(core, probe, resources, parent)
            for empty in (False, True):
                results.append(tree_run(core, resources, base, parent, current=False, empty=empty))
                results.append(tree_run(core, resources, base, parent, current=True, empty=empty))
            partial_progress(core, resources, base, parent)
            mixed_absence_and_ancestor(core, resources, base, parent)
        finally:
            os.close(parent)
    assert descriptors() == before
    print(
        "PARTIAL_PUBLIC_OK mixedshapes fsyncOrder nestedProgress ancestorRefusal FDclean",
        results,
    )


if __name__ == "__main__":
    main()
