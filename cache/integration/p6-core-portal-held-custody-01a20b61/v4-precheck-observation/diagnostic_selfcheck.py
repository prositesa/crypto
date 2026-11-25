"""Two changed numeric-evidence controls; no native profile or product execution."""

from __future__ import annotations

# ruff: noqa: INP001, PT009, PT027, T201 -- Standalone unittest of the two changed diagnostic paths.
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
import sys
import unittest
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

A = Path(__file__).resolve().parent


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "precheck_base_controls", A / "projection_selfcheck.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Original projection control unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


base = load()


def faulted_projection() -> None:
    facts = copy.deepcopy(base.FACTS)
    # Explicit DATA boundary fault in captured62da; no OS UID or native profile is mocked.
    facts["actor_group_session_processes_at_read"][0]["start_ticks"] = base.coordinator.OWNER_BIRTH
    base.coordinator.process_projection(
        facts["actor_group_session_processes_at_read"],
        facts["observer_ancestry_before"],
        facts["observer_ancestry_after"],
        facts["unobserved_processes_at_read"],
    )


class FailingEvidenceStream(io.TextIOBase):
    def __init__(self, failure: OSError) -> None:
        super().__init__()
        self.failure = failure

    def write(self, _text: str) -> int:
        raise self.failure


class DiagnosticControls(unittest.TestCase):
    def test_bounded_numeric_offender_precedes_original_refusal(self) -> None:
        output = io.StringIO()
        with (
            contextlib.redirect_stdout(output),
            self.assertRaisesRegex(ValueError, "ROOT_PROCESS_SINCE_CASE_UNRESOLVED"),
        ):
            faulted_projection()
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["phase"], "UNRESOLVED_ROOT_LIFETIME_AT_READ")
        self.assertTrue(rows[0]["observation_only"] is True)
        self.assertEqual(
            set(rows[0]["process"]),
            {"pid", "ppid", "pgid", "session", "start_ticks", "uid", "gid", "pidfd_terminal"},
        )
        actual = base.FACTS["root_processes_outside_observer_ancestry_at_read"][0]
        self.assertEqual(rows[0]["process"]["pid"], actual["pid"])
        self.assertEqual(rows[0]["process"]["start_ticks"], base.coordinator.OWNER_BIRTH)
        self.assertEqual(rows[0]["process"]["uid"], actual["credentials"]["Uid"])
        self.assertEqual(rows[0]["process"]["gid"], actual["credentials"]["Gid"])
        self.assertTrue(rows[0]["process"]["pidfd_terminal"] is False)

    def test_evidence_write_failure_retains_original_refusal(self) -> None:
        failure = OSError("OWN_CONTROL_EVIDENCE_WRITE_FAILURE")
        with (
            contextlib.redirect_stdout(FailingEvidenceStream(failure)),
            self.assertRaisesRegex(ValueError, "ROOT_PROCESS_SINCE_CASE_UNRESOLVED") as result,
        ):
            faulted_projection()
        cause = result.exception.__cause__
        self.assertIsInstance(cause, BaseExceptionGroup)
        if isinstance(cause, BaseExceptionGroup):
            self.assertEqual(cause.exceptions, (failure,))


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "actual_uid": os.getuid(),
                "scope": "Changed numeric evidence and primary/secondary custody only",
                "facts_sha256": hashlib.sha256(
                    (A / "actual-root-facts.json").read_bytes()
                ).hexdigest(),
                "native_profile_or_product_or_effect": False,
            }
        ),
        flush=True,
    )
    unittest.main(verbosity=2)
