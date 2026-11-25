"""Own-FD Linux effects and literal projection faults; never a native disposition."""

from __future__ import annotations

import argparse

# ruff: noqa: INP001, PT009, PT027 -- Stdlib unittest controls over own files and explicit unit DATA.
import copy
import importlib.util
import json
import os
import select
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

FUNCTIONAL_WAIT_SECONDS = 30
PARENT_SWAP_BOUNDARY = 6  # Exact reviewed ea3 whole-preflight then held-parent boundary.


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Fixed local workflow module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class NamespaceControls(unittest.TestCase):
    mechanics: ModuleType

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="p7-disposition-own-")
        self.root = Path(self.temporary.name)
        self.base = self.root / "owned-staging"
        self.base.mkdir()
        (self.base / "uncertainty.json").write_bytes(b"owned control sentinel, not native success")
        self.fd = os.open(self.base, self.mechanics.DIRECTORY)

    def tearDown(self) -> None:
        os.close(self.fd)
        self.temporary.cleanup()

    def plan(self, active: Callable[[], None] = lambda: None) -> dict[str, tuple[int, ...]]:
        return cast(
            "dict[str, tuple[int, ...]]",
            self.mechanics.capture(self.fd, uid=os.geteuid(), gid=os.getegid(), active=active),
        )

    def remove(
        self, plan: dict[str, tuple[int, ...]], active: Callable[[], None] = lambda: None
    ) -> int:
        return cast(
            "int",
            self.mechanics.remove_entries(
                self.fd, plan, uid=os.geteuid(), gid=os.getegid(), active=active
            ),
        )

    def test_actual_own_tree_removed_but_marker_retained(self) -> None:
        (self.base / "child").mkdir()
        (self.base / "child/leaf").write_bytes(b"own bytes, never read by removal")
        self.assertEqual(self.remove(self.plan()), 2)
        self.assertEqual(
            os.listdir(self.fd),  # noqa: PTH208 -- Actual held own directory FD.
            ["uncertainty.json"],
        )

    def test_real_replaced_leaf_refuses_before_any_delete(self) -> None:
        leaf = self.base / "leaf"
        leaf.write_bytes(b"original")
        plan = self.plan()
        leaf.rename(self.root / "held-original")
        leaf.write_bytes(b"replacement")
        with self.assertRaises(self.mechanics.NamespaceRefusedError):
            self.remove(plan)
        self.assertEqual(leaf.read_bytes(), b"replacement")
        self.assertEqual((self.root / "held-original").read_bytes(), b"original")
        self.assertTrue((self.base / "uncertainty.json").exists())

    def test_real_parent_swap_at_effect_boundary_preserves_both_trees(self) -> None:
        parent = self.base / "folder"
        parent.mkdir()
        (parent / "leaf").write_bytes(b"original")
        plan = self.plan()
        calls = 0

        def active() -> None:
            nonlocal calls
            calls += 1
            if calls == PARENT_SWAP_BOUNDARY:
                parent.rename(self.root / "held-parent")
                parent.mkdir()
                (parent / "leaf").write_bytes(b"replacement")

        with self.assertRaises(self.mechanics.NamespaceRefusedError):
            self.remove(plan, active)
        self.assertEqual((parent / "leaf").read_bytes(), b"replacement")
        self.assertEqual((self.root / "held-parent/leaf").read_bytes(), b"original")
        self.assertTrue((self.base / "uncertainty.json").exists())

    def test_actual_expired_timer_refuses_before_any_delete(self) -> None:
        leaf = self.base / "keep"
        leaf.write_bytes(b"own")
        plan = self.plan()
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        try:
            os.timerfd_settime_ns(timer, initial=1, interval=0)
            self.assertTrue(select.select([timer], [], [], FUNCTIONAL_WAIT_SECONDS)[0])

            def active() -> None:
                if select.select([timer], [], [], 0)[0]:
                    raise TimeoutError("actual owned timer expired")

            with self.assertRaises(TimeoutError):
                self.remove(plan, active)
            self.assertEqual(leaf.read_bytes(), b"own")
            self.assertTrue((self.base / "uncertainty.json").exists())
        finally:
            os.close(timer)


def unit_sample(pid: int, birth: int, *, parent: int = 1) -> dict[str, Any]:
    """Literal UNIT DATA; never an OS Root sample, observed process or authority."""
    return {
        "state": "OBSERVED",
        "pid": pid,
        "start_ticks": birth,
        "ppid": parent,
        "pgid": pid,
        "session": pid,
        "pidfd_terminal": False,
        "credentials": {"Uid": [0, 0, 0, 0], "Gid": [0, 0, 0, 0], "Groups": []},
    }


class RootProjectionControls(unittest.TestCase):
    coordinator: ModuleType

    def setUp(self) -> None:
        owner = self.coordinator.OWNER_PID
        birth = self.coordinator.OWNER_BIRTH
        init = unit_sample(1, 1, parent=0)
        observer = unit_sample(owner + 200, birth + 10)
        self.ancestry: dict[str, Any] = {
            "state": "OBSERVED_CHAIN_TO_PID1_RECHECKED",
            "nodes": [observer, init],
            "observer_pid_argument": observer["pid"],
            "scope": "RECHECKED_NONATOMIC_PUBLIC_ANCESTRY_NOT_OWNERSHIP",
            "unknown_means": "HOLD_NOT_ABSENCE_OR_DISPOSITION",
        }
        self.observer = observer

    def project(self, samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return cast(
            "list[dict[str, Any]]",
            self.coordinator.process_projection(samples, self.ancestry, self.ancestry, []),
        )

    def test_literal_pre_case_root_means_only_pre_case_not_infrastructure(self) -> None:
        pre_case = unit_sample(100, self.coordinator.OWNER_BIRTH - 1)
        result = self.project([pre_case, self.observer])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["classification"], "PRE_CASE_ROOT_PROCESS_NOT_INFRASTRUCTURE")
        self.assertEqual(result[0]["process"], pre_case)
        self.assertNotIn("infrastructure", result[0])

    def test_literal_unknown_new_root_refuses_with_closed_numeric_facts(self) -> None:
        unknown = unit_sample(self.coordinator.OWNER_PID + 100, self.coordinator.OWNER_BIRTH + 1)
        with self.assertRaises(self.coordinator.DispositionRefusedError) as caught:
            self.project([unknown, self.observer])
        facts = caught.exception.facts
        fields = {"pid", "start_ticks", "ppid", "pgid", "session", "uid", "reason", "state"}
        self.assertEqual(set(facts), fields)
        for name in ("pid", "start_ticks", "ppid", "pgid", "session"):
            self.assertEqual(facts[name], unknown[name])
        self.assertEqual(facts["uid"], [0, 0, 0, 0])
        self.assertIsInstance(facts["reason"], str)
        self.assertTrue(facts["reason"])
        self.assertIsInstance(facts["state"], str)
        self.assertTrue(facts["state"])

    def test_literal_same_pid_changed_birth_is_not_observer_exemption(self) -> None:
        changed = copy.deepcopy(self.observer)
        changed["start_ticks"] += 1
        with self.assertRaises(self.coordinator.DispositionRefusedError):
            self.project([changed])

    def test_literal_unstable_or_unknown_ancestry_remains_hold(self) -> None:
        after = copy.deepcopy(self.ancestry)
        after["nodes"][0]["start_ticks"] += 1
        with self.assertRaises(self.coordinator.DispositionRefusedError):
            self.coordinator.process_projection([self.observer], self.ancestry, after, [])
        with self.assertRaises(self.coordinator.DispositionRefusedError):
            self.coordinator.process_projection(
                [self.observer],
                self.ancestry,
                self.ancestry,
                [{"state": "UNOBSERVED_CHANGED", "pid": self.coordinator.OWNER_PID + 1}],
            )

    def test_literal_original_case_group_or_actor_is_never_exempt(self) -> None:
        for field in ("pgid", "session"):
            with self.subTest(field=field):
                sample = unit_sample(101, self.coordinator.OWNER_BIRTH - 1)
                sample[field] = self.coordinator.OWNER_PID
                with self.assertRaises(self.coordinator.DispositionRefusedError):
                    self.project([sample])
        sample = unit_sample(101, self.coordinator.OWNER_BIRTH - 1)
        sample["credentials"]["Uid"] = [1120, 1120, 1120, 1120]
        with self.assertRaises(self.coordinator.DispositionRefusedError):
            self.project([sample])


class PreviousUnknownControls(unittest.TestCase):
    coordinator: ModuleType

    def absent(self) -> list[dict[str, Any]]:
        return [
            {"pid": pid, "state": "ABSENT_AT_READ"}
            for pid, _birth in self.coordinator.PREVIOUS_UNKNOWN_ROOTS
        ]

    def test_literal_all_fixed_unknown_pids_explicitly_absent(self) -> None:
        rows = self.absent()
        result = self.coordinator.previous_unknown_projection(rows)
        self.assertEqual([row["pid"] for row in result], [6394, 6396, 6404])
        self.assertEqual([row["previous_birth"] for row in result], [32675876, 32675885, 33203044])
        self.assertTrue(all(row["state"] == "ABSENT_AT_READ" for row in result))

    def test_literal_either_fixed_unknown_present_refuses_numeric_facts(self) -> None:
        for index, (pid, birth) in enumerate(self.coordinator.PREVIOUS_UNKNOWN_ROOTS):
            with self.subTest(pid=pid):
                rows = self.absent()
                rows[index] = unit_sample(pid, birth)
                with self.assertRaises(self.coordinator.DispositionRefusedError) as caught:
                    self.coordinator.previous_unknown_projection(rows)
                self.assertEqual(caught.exception.facts["pid"], pid)
                self.assertEqual(caught.exception.facts["start_ticks"], birth)
                self.assertEqual(caught.exception.facts["uid"], [0, 0, 0, 0])
                self.assertEqual(
                    caught.exception.facts["reason"], "PREVIOUS_UNKNOWN_ROOT_NOT_ABSENT"
                )

    def test_literal_either_fixed_unknown_unobserved_remains_hold(self) -> None:
        for index, (pid, _birth) in enumerate(self.coordinator.PREVIOUS_UNKNOWN_ROOTS):
            with self.subTest(pid=pid):
                rows = self.absent()
                rows[index] = {"pid": pid, "state": "UNOBSERVED_CHANGED"}
                with self.assertRaises(self.coordinator.DispositionRefusedError) as caught:
                    self.coordinator.previous_unknown_projection(rows)
                self.assertEqual(caught.exception.facts["pid"], pid)
                self.assertEqual(caught.exception.facts["start_ticks"], "UNKNOWN")
                self.assertEqual(
                    caught.exception.facts["reason"], "PREVIOUS_UNKNOWN_ROOT_NOT_ABSENT"
                )


def main() -> int:
    if sys.platform != "linux":
        raise RuntimeError("Linux workflow controls only")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unknown-root-only", action="store_true")
    args = parser.parse_args()
    area = Path(__file__).resolve().parent
    NamespaceControls.mechanics = load(
        area / "namespace_mechanics.py", "p7_owned_namespace_control"
    )
    RootProjectionControls.coordinator = load(
        area / "native_disposition.py", "p7_literal_projection_control"
    )
    PreviousUnknownControls.coordinator = RootProjectionControls.coordinator
    sys.stdout.write(
        json.dumps(
            {
                "scope": "OWN_TEMP_FD_EFFECTS_AND_LITERAL_ROOT_PROJECTION_NOT_NATIVE_DISPOSITION",
                "actual_uid": os.getuid(),
                "literal_Root_rows_are_not_OS_capture": True,
                "incident_target_or_capture_or_native_open_called": False,
            }
        )
        + "\n"
    )
    sys.stdout.flush()
    classes = (
        (PreviousUnknownControls,)
        if args.unknown_root_only
        else (NamespaceControls, RootProjectionControls, PreviousUnknownControls)
    )
    suite = unittest.TestSuite(
        unittest.defaultTestLoader.loadTestsFromTestCase(cls) for cls in classes
    )
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
