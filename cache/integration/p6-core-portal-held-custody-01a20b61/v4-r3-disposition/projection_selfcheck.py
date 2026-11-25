"""Changed numeric lifetime projection and real own-UID fork ordering only."""

from __future__ import annotations

# ruff: noqa: INP001, S101, PT009, PT027, T201 -- Standalone unittest mechanics, no native profile or product execution.
import contextlib
import copy
import importlib.util
import json
import os
import select
import signal
import sys
import unittest
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from types import ModuleType

A = Path(__file__).resolve().parent
FUNCTIONAL_WAIT_SECONDS = 30  # Original FUNCTIONAL_JOURNAL_WAIT_MS / 1000.


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


coordinator = load(A / "native_disposition.py", "projection_control_coordinator")
probe = load(A / "native_readonly_probe.py", "projection_control_original_proc_primitives")
FACTS = json.loads((A / "actual-root-facts.json").read_bytes())


class ProjectionControls(unittest.TestCase):
    def project(self, facts: dict[str, object]) -> list[dict[str, object]]:
        result = coordinator.process_projection(
            facts["actor_group_session_processes_at_read"],
            facts["observer_ancestry_before"],
            facts["observer_ancestry_after"],
            facts["unobserved_processes_at_read"],
        )
        return cast("list[dict[str, object]]", result)

    def test_actual_captured_pre_case_root_is_only_pre_case(self) -> None:
        result = self.project(FACTS)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["classification"], "PRE_CASE_ROOT_PROCESS")
        self.assertEqual(
            result[0]["process"], FACTS["root_processes_outside_observer_ancestry_at_read"][0]
        )

    def test_equal_or_later_birth_fault_refuses(self) -> None:
        for boundary in (coordinator.OWNER_BIRTH, coordinator.OWNER_BIRTH + 1):
            with self.subTest(boundary=boundary):
                facts = copy.deepcopy(FACTS)
                # DATA fault in the captured numeric record; no fake native UID/profile.
                facts["actor_group_session_processes_at_read"][0]["start_ticks"] = boundary
                with self.assertRaisesRegex(ValueError, "ROOT_PROCESS_SINCE_CASE_UNRESOLVED"):
                    self.project(facts)

    def test_old_case_group_or_session_fault_still_refuses(self) -> None:
        for name in ("pgid", "session"):
            with self.subTest(name=name):
                facts = copy.deepcopy(FACTS)
                facts["actor_group_session_processes_at_read"][0][name] = coordinator.OWNER_PID
                with self.assertRaisesRegex(ValueError, "CASE_GROUP_OR_SESSION_PRESENT"):
                    self.project(facts)

    def test_ancestor_birth_mismatch_does_not_exempt_new_root(self) -> None:
        facts = copy.deepcopy(FACTS)
        self_record = facts["actor_group_session_processes_at_read"][-1]
        self_record["start_ticks"] += 1  # DATA fault: same PID is insufficient.
        with self.assertRaisesRegex(ValueError, "ROOT_PROCESS_SINCE_CASE_UNRESOLVED"):
            self.project(facts)

    def test_unstable_ancestry_refuses(self) -> None:
        facts = copy.deepcopy(FACTS)
        facts["observer_ancestry_after"]["processes"][0]["start_ticks"] += 1
        with self.assertRaisesRegex(ValueError, "OBSERVER_ANCESTRY_UNSTABLE"):
            self.project(facts)

    def test_unknown_read_refuses(self) -> None:
        facts = copy.deepcopy(FACTS)
        facts["unobserved_processes_at_read"].append({"state": "UNOBSERVED_CHANGED"})
        with self.assertRaisesRegex(ValueError, "PROCESS_READ_UNOBSERVED"):
            self.project(facts)

    def test_real_own_uid_new_session_child_birth_not_before_parent(self) -> None:
        ready_r, ready_w = os.pipe2(os.O_CLOEXEC)
        release_r, release_w = os.pipe2(os.O_CLOEXEC)
        child = -1
        pidfd = -1
        reaped = False
        parent = probe.proc_record(os.getpid())
        try:
            self.assertEqual(parent["state"], "OBSERVED")
            child = os.fork()
            if child == 0:
                try:
                    os.close(ready_r)
                    os.close(release_w)
                    os.setsid()
                    os.write(ready_w, b"READY\n")
                    if select.select([release_r], [], [], FUNCTIONAL_WAIT_SECONDS)[0]:
                        os.read(release_r, 1)
                        os._exit(0)
                    os._exit(3)
                except BaseException:  # noqa: BLE001 -- Fork child must exit without entering the parent unittest lifecycle.
                    os._exit(4)
            pidfd = os.pidfd_open(child)
            os.close(ready_w)
            ready_w = -1
            os.close(release_r)
            release_r = -1
            self.assertTrue(select.select([ready_r], [], [], FUNCTIONAL_WAIT_SECONDS)[0])
            self.assertEqual(os.read(ready_r, 6), b"READY\n")
            record = probe.proc_record(child)
            self.assertEqual(record["state"], "OBSERVED")
            self.assertEqual(record["credentials"]["Uid"], [os.getuid()] * 4)
            self.assertEqual((record["pgid"], record["session"]), (child, child))
            self.assertGreaterEqual(record["start_ticks"], parent["start_ticks"])
            os.close(release_w)
            release_w = -1
            self.assertTrue(select.select([pidfd], [], [], FUNCTIONAL_WAIT_SECONDS)[0])
            self.assertEqual(os.waitpid(child, 0), (child, 0))
            reaped = True
        finally:
            if child > 0 and not reaped:
                # Only this test's exact owned child; never native/Root processes.
                with contextlib.suppress(ProcessLookupError):
                    os.kill(child, signal.SIGKILL)
                os.waitpid(child, 0)
            for descriptor in (ready_r, ready_w, release_r, release_w, pidfd):
                if descriptor >= 0:
                    os.close(descriptor)


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "actual_uid": os.getuid(),
                "scope": "projection DATA faults plus real own-UID fork; no native profile",
            }
        ),
        flush=True,
    )
    unittest.main(verbosity=2)
