"""Own-UID real public-record JSON roundtrips; no native/P7 profile or effect."""

from __future__ import annotations

# ruff: noqa: INP001, PT009 -- Stdlib causal workflow controls over real own-UID record FDs.
import copy
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

if TYPE_CHECKING:
    from collections.abc import Callable

REFUSED_EXIT = 3


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Fixed public-record control source unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class RecordFixture:
    """Only UID is explicitly adapted; original read_record/FD/hash checks run."""

    def __init__(self, root: Path, module: ModuleType, probe: ModuleType) -> None:
        self.root, self.module, self.probe = root, module, probe
        root.mkdir()
        self.fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        marker = {"format": "linux-gate.role-uncertainty.v1", "run": module.RUN}
        bootstrap = {
            "format": "linux-gate.role-bootstrap-owner.v1",
            "run": module.RUN,
            "dev": module.DEV,
            "ino": module.INO,
            "pid": module.OWNER_PID,
            "pgid": module.OWNER_PID,
            "session": module.OWNER_PID,
            "start_ticks": module.OWNER_BIRTH,
            "boot_id": "00000000-0000-0000-0000-000000000000",
            "namespaces": {
                "format": "linux-gate.native-namespace-view.v1",
                "mandatory": {key: {"dev": 0, "ino": 0} for key in ("mnt", "pid", "user")},
                "time_interface": {"state": "LSTAT_ABSENT"},
            },
        }
        lock = {
            "run": module.RUN,
            "pid": module.OWNER_PID,
            "pgid": module.OWNER_PID,
            "leader_start": module.OWNER_BIRTH,
        }
        self.rows = {}
        for name, body, mode, key in (
            ("uncertainty.json", marker, 0o444, "uncertainty"),
            ("bootstrap-owner.json", bootstrap, 0o444, "bootstrap"),
            (".runner.lock", lock, 0o600, "lock"),
        ):
            path = root / name
            path.write_bytes(probe.canonical(body))
            path.chmod(mode)
            self.rows[key] = probe.read_record(
                self.fd, name, frozenset(body), uid=os.getuid(), mode=mode
            )
        expected = {
            "run": module.RUN,
            "dev": module.DEV,
            "ino": module.INO,
            "source_head": module.HEAD,
            "target": "test2",
            "public_records": {key: self.rows[key] for key in ("uncertainty", "bootstrap")},
            "runner_lock_read_only_no_flock": self.rows["lock"],
        }
        facts = root / "unit-expected-facts.json"
        facts.write_bytes(probe.canonical(expected))
        self.expected = json.loads(facts.read_bytes())

    def read_record(
        self, directory: int, name: str, fields: frozenset[str], *, uid: int
    ) -> dict[str, Any]:
        if uid != 0:
            raise RuntimeError("Unexpected unit adapter call")
        return self.probe.read_record(directory, name, fields, uid=os.getuid())  # type: ignore[no-any-return]

    def runner_lock(self) -> dict[str, Any]:
        return self.probe.read_record(  # type: ignore[no-any-return]
            self.fd,
            ".runner.lock",
            frozenset(self.rows["lock"]["public"]),
            uid=os.getuid(),
            mode=0o600,
        )

    def stat_leaf(self, path: str) -> dict[str, str]:
        try:
            os.stat(Path(path).name, dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return {"state": "ABSENT"}
        return {"state": "PRESENT"}

    def owner(self) -> Any:  # noqa: ANN401 -- Exact dynamically loaded before/after coordinator classes.
        adapter = SimpleNamespace(
            read_record=self.read_record, runner_lock=self.runner_lock, stat_leaf=self.stat_leaf
        )
        owner = self.module.FixedDisposition(adapter, None, copy.deepcopy(self.expected))
        owner.base = self.fd
        owner.lock_identity = self.rows["lock"]["stat"]
        owner.kernel_guard = lambda: None
        owner.association = lambda: None
        owner.fast = lambda: None
        return owner

    def tamper_metadata(self) -> None:
        path = self.root / "uncertainty.json"
        old = path.stat()
        os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns + 1))

    def close(self) -> None:
        os.close(self.fd)


def reason(call: Callable[[], object], module: ModuleType) -> str:
    try:
        value = call()
    except module.DispositionRefusedError as error:
        return str(error.facts["reason"])
    return value if type(value) is str else "PASS"


class JSONStatControls(unittest.TestCase):
    before: ModuleType
    after: ModuleType
    probe: ModuleType

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="p7-jsonstat-own-")
        self.root = Path(self.temporary.name)
        self.fixtures: list[RecordFixture] = []

    def tearDown(self) -> None:
        for fixture in self.fixtures:
            fixture.close()
        self.temporary.cleanup()

    def fixture(self, module: ModuleType, name: str) -> RecordFixture:
        fixture = RecordFixture(self.root / name, module, self.probe)
        self.fixtures.append(fixture)
        return fixture

    def test_actual_record_json_roundtrip_before_false_refuses_after_both_pass(self) -> None:
        outcomes = {}
        for label, module in (("before", self.before), ("after", self.after)):
            fixture = self.fixture(module, label)
            self.assertIsInstance(fixture.rows["uncertainty"]["stat"], tuple)
            self.assertIsInstance(fixture.expected["public_records"]["uncertainty"]["stat"], list)
            owner = fixture.owner()
            outcomes[label] = {
                "guard": reason(owner.guard, module),
                "retain_marker": reason(owner.retain_marker, module),
            }
        self.assertEqual(
            outcomes["before"],
            {"guard": "PUBLIC_RECORD_CHANGED", "retain_marker": "RETAINED_MARKER_CHANGED"},
        )
        self.assertEqual(outcomes["after"], {"guard": "PASS", "retain_marker": "PRESENT_VERIFIED"})
        sys.stdout.write(json.dumps({"control": "REAL_RECORD_JSON_ROUNDTRIP", **outcomes}) + "\n")

    def test_actual_metadata_tamper_and_expected_hash_tamper_both_refuse(self) -> None:
        fixture = self.fixture(self.after, "metadata")
        original_sha = fixture.rows["uncertainty"]["sha256"]
        fixture.tamper_metadata()
        fresh = fixture.read_record(
            fixture.fd, "uncertainty.json", frozenset({"format", "run"}), uid=0
        )
        self.assertEqual(fresh["sha256"], original_sha)
        self.assertNotEqual(fresh["stat"], fixture.rows["uncertainty"]["stat"])
        owner = fixture.owner()
        self.assertEqual(reason(owner.guard, self.after), "PUBLIC_RECORD_CHANGED")
        self.assertEqual(reason(owner.retain_marker, self.after), "RETAINED_MARKER_CHANGED")
        hash_fixture = self.fixture(self.after, "hash")
        owner = hash_fixture.owner()
        owner.expected["public_records"]["uncertainty"]["sha256"] = "0" * 64
        self.assertEqual(reason(owner.guard, self.after), "PUBLIC_RECORD_CHANGED")
        self.assertEqual(reason(owner.retain_marker, self.after), "RETAINED_MARKER_CHANGED")
        sys.stdout.write(
            json.dumps(
                {
                    "control": "REAL_METADATA_AND_EXPECTED_HASH_TAMPER",
                    "full_stat_and_hash_checks_refuse": True,
                }
            )
            + "\n"
        )

    def test_actual_retention_failure_emits_closed_secondary_keeps_primary(self) -> None:
        fixture = self.fixture(self.after, "secondary")
        owner = fixture.owner()
        fixture.tamper_metadata()
        primary = self.after.DispositionRefusedError("UNIT_INITIATING_REFUSAL")
        prior = ValueError("UNIT_PRIOR_CAUSE")
        primary.__cause__ = prior
        retired: list[BaseException | None] = []

        def refuse() -> None:
            raise primary

        owner.execute = refuse
        owner.close = retired.append
        output = io.StringIO()
        with (
            patch.object(self.after, "FixedDisposition", return_value=owner),
            redirect_stdout(output),
        ):
            code = self.after.run(None, None, {})
        row = json.loads(output.getvalue())
        self.assertEqual(code, REFUSED_EXIT)
        self.assertEqual(retired, [primary])
        self.assertEqual(row["facts"]["reason"], "UNIT_INITIATING_REFUSAL")
        self.assertEqual(row["uncertainty"], "RETENTION_UNCONFIRMED")
        self.assertEqual(
            row["retention_error"],
            {
                "error_type": "DispositionRefusedError",
                "reason": "RETAINED_MARKER_CHANGED",
                "errno": None,
            },
        )
        self.assertIsInstance(primary.__cause__, BaseExceptionGroup)
        self.assertIs(primary.__cause__.exceptions[0], prior)
        self.assertEqual(primary.__cause__.exceptions[1].facts["reason"], "RETAINED_MARKER_CHANGED")
        self.assertNotIn("UNIT_PRIOR_CAUSE", output.getvalue())
        sys.stdout.write(
            json.dumps(
                {
                    "control": "REAL_RETENTION_CLOSED_SECONDARY",
                    "exit": code,
                    "primary_preserved": True,
                    "prior_cause_preserved": True,
                    "retention_error": row["retention_error"],
                }
            )
            + "\n"
        )


def main() -> int:
    if sys.platform != "linux":
        raise RuntimeError("Linux real own-UID record controls only")
    area = Path(__file__).resolve().parent
    JSONStatControls.before = load(area / "jsonstat_before/native_disposition.py", "p7_stat_before")
    JSONStatControls.after = load(area / "native_disposition.py", "p7_stat_after")
    JSONStatControls.probe = load(area / "native_readonly_probe.py", "p7_stat_real_reader")
    support = load(area / "disposition_selfcheck.py", "p7_stat_updated_unknown_controls")
    support.PreviousUnknownControls.coordinator = JSONStatControls.after
    sys.stdout.write(
        json.dumps(
            {
                "scope": "OWN_UID_REAL_READ_RECORD_JSON_ROUNDTRIP_AND_TAMPER",
                "actual_uid": os.getuid(),
                "actual_gid": os.getgid(),
                "bootstrap_values_are_UNIT_SCHEMA_DATA_not_OS_authority": True,
                "native_open_process_kernel_or_incident_effect": False,
            }
        )
        + "\n"
    )
    suite = unittest.TestSuite(
        (
            unittest.defaultTestLoader.loadTestsFromTestCase(JSONStatControls),
            unittest.defaultTestLoader.loadTestsFromTestCase(support.PreviousUnknownControls),
        )
    )
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
