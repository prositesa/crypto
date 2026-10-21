"""Dedicated v6 diagnostic tests; never credited as the unchanged v5 install suite."""

import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from types import FunctionType

SOURCE = Path(__file__).with_name("install_verified_dsh.py")
spec = importlib.util.spec_from_file_location("v6_startup_under_test", SOURCE)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
m = module


def unit_probe():
    """An explicit protocol fixture; this is no evidence that a vendor was run."""
    return {
        "check": "version",
        "cap_seconds": 15,
        "effective_timeout_seconds": 15,
        "samples": [],
        "resources_before": {"available": False, "error": "CountersUnavailable"},
        "status": "passed",
        "exit": 0,
        "stdout_bytes": 0,
        "stderr_bytes": 0,
        "stdout_sha256": hashlib.sha256(b"").hexdigest(),
        "stderr_sha256": hashlib.sha256(b"").hexdigest(),
        "elapsed_seconds": 0,
        "resources_after": {"available": False, "error": "CountersUnavailable"},
    }


class BoundaryTests(unittest.TestCase):
    def test_original_v5_source_and_suite_remain_frozen(self):
        base = SOURCE.parent.parent / "candidates-v5-diagnostic"
        self.assertEqual(
            hashlib.sha256((base / "install_verified_dsh.py").read_bytes()).hexdigest(),
            m.V5_SOURCE_SHA,
        )
        self.assertEqual(
            hashlib.sha256(
                (base / "test_install_verified_dsh.py").read_bytes()
            ).hexdigest(),
            "09f92109ce824ed8d0c844a016d35ad4d9d5c2aea89f12a252e0e567794c1e40",
        )

    def test_unchanged_legacy_mechanisms_ast_are_reused_without_install_acceptance(
        self,
    ):
        old = ast.parse(
            (
                SOURCE.parent.parent
                / "candidates-v5-diagnostic/install_verified_dsh.py"
            ).read_bytes()
        )
        new = ast.parse(SOURCE.read_bytes())
        old_defs = {n.name: n for n in old.body if isinstance(n, ast.FunctionDef)}
        new_defs = {n.name: n for n in new.body if isinstance(n, ast.FunctionDef)}
        for name in (
            "hard_deadline",
            "download",
            "copy_staged",
            "extract",
            "child_run",
            "process_identity",
            "job_lock",
            "worker_job_lock",
            "source_identity",
            "owned_job",
            "publish_json",
            "install",
            "check_installed",
        ):
            self.assertEqual(
                ast.dump(old_defs[name], include_attributes=False),
                ast.dump(new_defs[name], include_attributes=False),
                name,
            )

    def test_cli_cannot_install_or_check_an_installed_tree(self):
        for option in ("--install", "--install-staged", "--check-installed"):
            with (
                self.subTest(option=option),
                patch.object(sys, "argv", ["diagnostic", option]),
                patch.object(m, "install") as install,
                patch.object(m, "check_installed") as check,
            ):
                output = io.StringIO()
                with patch.object(sys, "stdout", output):
                    self.assertEqual(m.main(), 1)
                self.assertEqual(json.loads(output.getvalue())["status"], "failed")
                install.assert_not_called()
                check.assert_not_called()


@unittest.skipUnless(
    os.name == "posix", "owned fd/process/timer protocol is POSIX-only"
)
class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "explicit diagnostic home"
        self.setup = self.home / "ai-setup"
        self.setup.mkdir(parents=True)
        shutil.copyfile(SOURCE, self.setup / m.WORKER_NAME)
        for folder, source, fixture in (
            (m.OLD_JOB_NAME, m.OLD_WORKER_NAME, "v1"),
            (
                "dsh-install-job-v5-diagnostic",
                "install_verified_dsh_v5_diagnostic.py",
                "v5",
            ),
        ):
            original = (
                SOURCE.parent.parent
                / ("candidates-v4f" if fixture == "v1" else "candidates-v5-diagnostic")
                / "install_verified_dsh.py"
            )
            shutil.copyfile(original, self.setup / source)
            (self.setup / source).chmod(0o644)
            directory = self.setup / folder
            directory.mkdir(mode=0o700)
            rows = json.loads(SOURCE.with_name("previous-records.json").read_text())[
                fixture
            ]
            for name, row in rows.items():
                raw = (
                    json.dumps(row["value"], sort_keys=True, allow_nan=False) + "\n"
                ).encode()
                self.assertEqual(len(raw), row["size"])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row["sha256"])
                path = directory / name
                path.write_bytes(raw)
                path.chmod(0o600)
            lock = directory / "lock"
            lock.write_bytes(b"")
            lock.chmod(0o600)
        self.job = self.setup / m.JOB_NAME
        self.launches = []

    def identity(self, pid):
        return {
            "pid": pid,
            "uid": os.getuid(),
            "pgid": pid,
            "sid": pid,
            "start_ticks": 1,
            "boot_id": "explicit-unit-identity",
        }

    def launch(self, argv, **kwargs):
        self.launches.append((argv, kwargs))
        return os.getpid()

    def start(self):
        return m.start_staged_job(
            self.home, launcher=self.launch, identity_reader=self.identity
        )

    @staticmethod
    def diagnostic_stub(_home, *, spec, deadline):
        # Unit protocol stub, never an installed result or vendor acceptance proof.
        deadline.phase("vendor-version")  # Unit schema fixture; no vendor is executed.
        deadline.probes.append(unit_probe())
        return {
            "status": "version-passed",
            "purpose": m.PURPOSE_DIAGNOSTIC,
            "installed": False,
            "binary_sha256": spec.files[m.BINARY][1],
            "wheel_sha256": spec.sha256,
            "account_files_read": False,
            "model_calls": 0,
        }

    def run_worker(self, **kwargs):
        return m.run_staged_job(
            self.home,
            identity_reader=self.identity,
            diagnose_action=self.diagnostic_stub,
            **kwargs,
        )

    def old_bytes(self):
        return {
            p.relative_to(self.setup).as_posix(): p.read_bytes()
            for folder in (m.OLD_JOB_NAME, "dsh-install-job-v5-diagnostic")
            for p in (self.setup / folder).iterdir()
        }

    def test_exact_both_predecessors_and_sources_are_preserved(self):
        before = self.old_bytes()
        result = m.recovery_preconditions(self.home)
        self.assertTrue(result["old_locks_free"])
        self.assertEqual(len(result["previous_job_ids"]), 2)
        self.assertEqual(before, self.old_bytes())
        self.assertFalse(self.job.exists())

    def test_each_six_record_pin_mismatch_refuses_before_allocation(self):
        for folder in (m.OLD_JOB_NAME, "dsh-install-job-v5-diagnostic"):
            for name in ("job.json", "worker.json", "result.json"):
                path = self.setup / folder / name
                before = path.read_bytes()
                path.write_bytes(bytes([before[0] ^ 1]) + before[1:])
                with (
                    self.subTest(folder=folder, name=name),
                    self.assertRaises(m.InstallError),
                ):
                    self.start()
                self.assertFalse(self.job.exists())
                self.assertEqual(self.launches, [])
                path.write_bytes(before)

    def test_each_old_source_pin_mismatch_refuses(self):
        for name in (m.OLD_WORKER_NAME, "install_verified_dsh_v5_diagnostic.py"):
            path = self.setup / name
            before = path.read_bytes()
            path.write_bytes(b"foreign public source")
            with self.assertRaises(m.InstallError):
                self.start()
            self.assertFalse(self.job.exists())
            path.write_bytes(before)

    def test_old_symlink_mode_uid_pending_and_nonempty_lock_refuse(self):
        old = self.setup / "dsh-install-job-v5-diagnostic"
        extra = old / "result.json.pending"
        extra.write_bytes(b"preserve")
        with self.assertRaises(m.InstallError):
            self.start()
        self.assertEqual(extra.read_bytes(), b"preserve")
        extra.unlink()
        old.chmod(0o755)
        with self.assertRaises(m.InstallError):
            self.start()
        old.chmod(0o700)
        with (
            patch.object(m.os, "getuid", return_value=os.getuid() + 1),
            self.assertRaises(m.InstallError),
        ):
            self.start()
        lock = old / "lock"
        lock.write_bytes(b"foreign")
        with self.assertRaises(m.InstallError):
            self.start()
        lock.write_bytes(b"")
        record = old / "result.json"
        record.unlink()
        record.symlink_to(old / "unread-target")
        with self.assertRaises(OSError):
            self.start()
        self.assertTrue(record.is_symlink())
        self.assertFalse(self.job.exists())

    def test_either_old_lock_busy_is_unknown_without_allocation(self):
        for folder in (m.OLD_JOB_NAME, "dsh-install-job-v5-diagnostic"):
            with m.job_lock(self.setup / folder / "lock"):
                self.assertEqual(self.start()["status"], "JOB_UNKNOWN")
            self.assertFalse(self.job.exists())
            self.assertEqual(self.launches, [])

    def test_existing_prefix_or_launcher_preserved_and_refused(self):
        for path in (
            self.home / ".local/opt" / m.PREFIX_NAME,
            self.home / ".local/bin/dsh",
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"foreign-publication")
            with self.assertRaises(m.InstallError):
                self.start()
            self.assertEqual(path.read_bytes(), b"foreign-publication")
            self.assertFalse(self.job.exists())
            path.unlink()

    def test_diagnostic_protocol_success_is_never_installation_and_never_relaunches(
        self,
    ):
        old = self.old_bytes()
        self.assertEqual(self.start()["status"], "JOB_STARTED")
        result = self.run_worker()
        self.assertEqual(result["status"], "JOB_SUCCEEDED")
        self.assertEqual(result["purpose"], m.PURPOSE_DIAGNOSTIC)
        self.assertIs(result["installed"], False)
        self.assertIsNone(result["install"])
        self.assertEqual(result["verification"]["status"], "diagnostic-verified")
        self.assertFalse((self.home / ".local").exists())
        self.assertEqual(self.start(), result)
        self.assertEqual(len(self.launches), 1)
        self.assertEqual(self.old_bytes(), old)

    def test_worker_rechecks_v5_after_launch_and_saves_terminal_failure(self):
        self.start()
        path = self.setup / "dsh-install-job-v5-diagnostic/result.json"
        path.write_bytes(b"changed after launch")
        result = self.run_worker()
        self.assertEqual(result["status"], "JOB_FAILED")
        self.assertEqual(result["phase"], "recovery-preconditions")
        self.assertIsNone(result["diagnostic"])
        self.assertEqual(self.start(), result)
        self.assertEqual(len(self.launches), 1)

    def test_concurrent_starters_launch_once_without_claiming_installed(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            rows = list(pool.map(lambda _: self.start(), range(5)))
        self.assertEqual(sum(r["status"] == "JOB_STARTED" for r in rows), 1)
        self.assertEqual(len(self.launches), 1)
        self.assertTrue(all(r.get("installed", False) is False for r in rows))

    def test_legacy_install_success_cannot_validate_as_diagnostic(self):
        self.start()
        _directory, owner = m.owned_job(self.home)
        result = {
            "owner": m.JOB_OWNER,
            "job_id": owner["job_id"],
            "source_sha256": owner["source_sha256"],
            "wheel_sha256": m.WHEEL_SHA,
            "status": "JOB_SUCCEEDED",
            "install": {"status": "installed"},
            "verification": {"status": "verified"},
        }
        self.assertFalse(m.terminal_valid(result, owner))

    def test_metadata_only_verify_rejects_extra_text_invalid_counts_and_missing_fields(
        self,
    ):
        for mutate in (
            lambda p: p.update(raw_path="PRIVATE-TEXT"),
            lambda p: p.update(stdout_bytes=16385),
            lambda p: p.update(effective_timeout_seconds=16),
            lambda p: p.update(elapsed_seconds=float("nan")),
            lambda p: p.update(stdout_bytes=2**10000),
            lambda p: p.update(exit=False),
            lambda p: p.pop("samples"),
            lambda p: p.update(
                samples=[
                    {
                        "available": False,
                        "reason": ["RAW-TEXT"],
                        "slot": 0,
                        "elapsed_seconds": 0,
                    }
                ]
            ),
        ):
            data = self.diagnostic_stub(
                self.home,
                spec=m.Spec(m.URL, m.WHEEL_SIZE, m.WHEEL_SHA, m.FILES),
                deadline=m.Deadline(),
            )
            probe = unit_probe()
            mutate(probe)
            data["probe_diagnostics"] = [probe]
            with self.subTest(mutation=mutate), self.assertRaises(m.InstallError):
                m.verify_diagnostic(self.home, diagnostic=data, deadline=m.Deadline())
        self.assertFalse((self.home / ".local").exists())

    def test_verification_deadline_expiry_is_not_converted_to_unavailable(self):
        with patch.object(
            m, "recovery_preconditions", side_effect=m.DeadlineExpired("synthetic")
        ):
            with self.assertRaises(m.DeadlineExpired):
                m.verify_diagnostic(self.home, diagnostic={}, deadline=m.Deadline())

    def saved_failure(self):
        self.assertEqual(self.start()["status"], "JOB_STARTED")

        def fail(_home, *, spec, deadline):
            deadline.phase("vendor-version")
            raise m.InstallError("REJECTED-EXCEPTION-TEXT")

        result = m.run_staged_job(
            self.home, identity_reader=self.identity, diagnose_action=fail
        )
        self.assertEqual(result["status"], "JOB_FAILED")
        self.assertEqual(m.staged_job_status(self.home), result)
        return result

    def status_with_record(self, value):
        raw = (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()
        (self.job / "result.json").write_bytes(raw)
        return m.staged_job_status(self.home)

    def test_all_four_closed_partial_failure_probe_states_read_back(self):
        original = self.saved_failure()
        for state in ("started", "failed", "returned", "passed"):
            probe = unit_probe()
            if state in ("started", "failed"):
                for key in (
                    "exit",
                    "stdout_bytes",
                    "stderr_bytes",
                    "stdout_sha256",
                    "stderr_sha256",
                ):
                    probe.pop(key)
            if state == "started":
                probe.pop("elapsed_seconds")
                probe.pop("resources_after")
            elif state == "failed":
                probe.update(
                    error="TimeoutExpired",
                    child={
                        "stage": "drain",
                        "elapsed_seconds": 15,
                        "timeout_seconds": 15,
                        "stdout_bytes": 0,
                        "stderr_bytes": 0,
                        "stdout_sha256": hashlib.sha256(b"").hexdigest(),
                        "stderr_sha256": hashlib.sha256(b"").hexdigest(),
                        "primary_error": "TimeoutExpired",
                        "cleanup_error": None,
                        "returncode": -9,
                        "reaped": True,
                    },
                )
            elif state == "returned":
                probe["exit"] = 17
            probe["status"] = state
            record = dict(original, probe_diagnostics=[probe])
            with self.subTest(state=state):
                self.assertEqual(self.status_with_record(record), record)
                self.assertLessEqual(
                    len((self.job / "result.json").read_bytes()), 32768
                )

    def test_failed_status_rejects_extra_text_bad_top_fields_and_large_records(self):
        original = self.saved_failure()
        for mutate in (
            lambda r: r.update(raw_text="REJECTED-RAW-TEXT"),
            lambda r: r.update(error="REJECTED-ERROR-TEXT"),
            lambda r: r.update(operation="REJECTED-OPERATION-TEXT"),
            lambda r: r.update(phase="REJECTED-PATH-TEXT"),
            lambda r: r.update(
                phases=[
                    {
                        "phase": "vendor-version",
                        "elapsed_seconds": 0,
                        "raw": "REJECTED-TEXT",
                    }
                ]
            ),
            lambda r: r.update(install_budget_seconds=901),
            lambda r: r.update(verification_budget_seconds=True),
            lambda r: r.update(install={"status": "installed"}),
            lambda r: r.update(diagnostic={"raw": "REJECTED-TEXT"}),
            lambda r: r.update(
                verification={
                    "status": "diagnostic-verified",
                    "purpose": m.PURPOSE_DIAGNOSTIC,
                    "installed": False,
                    "raw": "REJECTED-TEXT",
                }
            ),
        ):
            record = json.loads(json.dumps(original))
            mutate(record)
            with self.subTest(mutation=mutate):
                self.assertEqual(
                    self.status_with_record(record)["status"], "JOB_UNKNOWN"
                )
                self.assertEqual(self.start()["status"], "JOB_UNKNOWN")
                self.assertEqual(len(self.launches), 1)
        (self.job / "result.json").write_bytes(b"X" * 32769)
        self.assertEqual(m.staged_job_status(self.home)["status"], "JOB_UNKNOWN")
        self.assertEqual(len(self.launches), 1)

    def test_failed_probe_rejects_unknown_fields_bad_counts_and_malformed_child(self):
        original = self.saved_failure()
        probe = unit_probe()
        for key in (
            "exit",
            "stdout_bytes",
            "stderr_bytes",
            "stdout_sha256",
            "stderr_sha256",
        ):
            probe.pop(key)
        probe.update(
            status="failed",
            error="TimeoutExpired",
            child={
                "stage": "cleanup",
                "stdout_bytes": 16385,
                "stderr_bytes": 0,
                "primary_error": "TimeoutExpired",
                "cleanup_error": "TimeoutExpired",
                "reaped": False,
            },
        )
        self.assertTrue(m.diagnostic_failure_metadata_valid([probe]))
        for mutate in (
            lambda p: p.update(raw_path="REJECTED-TEXT"),
            lambda p: p.update(error="REJECTED-TEXT"),
            lambda p: p.update(effective_timeout_seconds=16),
            lambda p: p.update(elapsed_seconds=float("inf")),
            lambda p: p["child"].update(raw_args="REJECTED-TEXT"),
            lambda p: p["child"].update(stdout_bytes=16386),
            lambda p: p["child"].update(returncode=False),
            lambda p: p["child"].update(primary_error="REJECTED-TEXT"),
            lambda p: p["child"].update(timeout_seconds=2**10000),
            lambda p: p.pop("resources_before"),
        ):
            current = json.loads(json.dumps(probe))
            mutate(current)
            record = dict(original, probe_diagnostics=[current])
            with self.subTest(mutation=mutate):
                # JSON cannot encode nonfinite fields under the producer contract.
                if current.get("elapsed_seconds") == float("inf"):
                    raw = json.dumps(record).encode()
                    (self.job / "result.json").write_bytes(raw)
                    result = m.staged_job_status(self.home)
                else:
                    result = self.status_with_record(record)
                self.assertEqual(result["status"], "JOB_UNKNOWN")

    def test_failed_samples_use_shared_count_byte_and_closed_reason_checks(self):
        original = self.saved_failure()
        for samples in (
            [
                {
                    "available": False,
                    "reason": "unavailable",
                    "slot": 0,
                    "elapsed_seconds": 0,
                }
            ]
            * 6,
            [
                {
                    "available": False,
                    "reason": "REJECTED-TEXT",
                    "slot": 0,
                    "elapsed_seconds": 0,
                }
            ],
            [
                {
                    "available": False,
                    "reason": "unavailable",
                    "slot": 0,
                    "elapsed_seconds": 0,
                    "raw_comm": "REJECTED-TEXT",
                }
            ],
            [
                {
                    "available": False,
                    "reason": ["REJECTED-TEXT"],
                    "slot": 0,
                    "elapsed_seconds": 0,
                }
            ],
            [
                {
                    "available": False,
                    "reason": "unavailable",
                    "slot": 0,
                    "elapsed_seconds": 0,
                }
            ]
            * 2,
            [
                {
                    "available": False,
                    "reason": "metadata-limit",
                    "truncated": True,
                    "raw": "X" * 16384,
                }
            ],
        ):
            probe = unit_probe()
            probe["status"] = "returned"
            probe["samples"] = samples
            with self.subTest(samples=samples):
                self.assertEqual(
                    self.status_with_record(dict(original, probe_diagnostics=[probe]))[
                        "status"
                    ],
                    "JOB_UNKNOWN",
                )

    def test_start_failure_error_is_closed_and_readback_rejects_extra_text(self):
        class RejectedArbitraryTypeName(OSError):
            pass

        def fail(*_args, **_kwargs):
            raise RejectedArbitraryTypeName("REJECTED-EXCEPTION-TEXT")

        result = m.start_staged_job(
            self.home, launcher=fail, identity_reader=self.identity
        )
        self.assertEqual(result["status"], "JOB_START_FAILED")
        self.assertEqual(result["error"], "OtherError")
        self.assertEqual(m.staged_job_status(self.home), result)
        self.assertEqual(
            self.status_with_record(dict(result, raw="REJECTED-TEXT"))["status"],
            "JOB_UNKNOWN",
        )

    def test_invalid_diagnostic_result_is_replaced_with_closed_failure_without_raw_data(
        self,
    ):
        self.start()

        def donate(_home, *, spec, deadline):
            result = self.diagnostic_stub(_home, spec=spec, deadline=deadline)
            result["raw_text"] = "REJECTED-DONATED-TEXT"
            return result

        result = m.run_staged_job(
            self.home, identity_reader=self.identity, diagnose_action=donate
        )
        self.assertEqual(result["status"], "JOB_FAILED")
        self.assertEqual(result["error"], "InvalidReceipt")
        self.assertIsNone(result["diagnostic"])
        self.assertEqual(m.staged_job_status(self.home), result)
        self.assertNotIn("REJECTED", (self.job / "result.json").read_text())

    def test_status_cli_never_echoes_failed_record_extra_text(self):
        original = self.saved_failure()
        self.status_with_record(dict(original, raw="REJECTED-CLI-TEXT"))
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["diagnostic", "--staged-install-status"]),
            patch.object(m.Path, "home", return_value=self.home),
            patch.object(sys, "stdout", output),
        ):
            self.assertEqual(m.main(), 0)
        self.assertEqual(json.loads(output.getvalue())["status"], "JOB_UNKNOWN")
        self.assertNotIn("REJECTED", output.getvalue())


@unittest.skipUnless(os.name == "posix", "POSIX alarm sampling")
class TimerTests(unittest.TestCase):
    def test_handler_installation_delay_cannot_start_work_after_child_or_outer_end(
        self,
    ):
        for delay, expected in ((0.03, m.SampleSliceExpired), (3, m.DeadlineExpired)):
            with self.subTest(delay=delay), m.hard_deadline(2):
                handler = signal.getsignal(signal.SIGALRM)
                clock = [100.0]
                original_signal = signal.signal

                def delayed(sig, value):
                    result = original_signal(sig, value)
                    if value is not handler:
                        clock[0] += delay
                    return result

                with (
                    patch.object(m.time, "monotonic", side_effect=lambda: clock[0]),
                    patch.object(m.signal, "signal", side_effect=delayed),
                ):
                    with self.assertRaises(expected):
                        with m.sampling_slice(100.01):
                            self.fail("must not start sampling past an absolute end")
                self.assertIs(signal.getsignal(signal.SIGALRM), handler)

    def test_cloned_foreign_globals_handler_is_not_introspected_as_owned(self):
        with m.hard_deadline(2):
            handler = signal.getsignal(signal.SIGALRM)
            clone = FunctionType(handler.__code__, dict(handler.__globals__))
            signal.signal(signal.SIGALRM, clone)
            try:
                with m.sampling_slice(time.monotonic() + 1) as state:
                    self.assertEqual(state, "unsupported-timer")
                self.assertIs(signal.getsignal(signal.SIGALRM), clone)
            finally:
                signal.signal(signal.SIGALRM, handler)

    def test_nonmain_thread_does_not_mutate_the_outer_timer_or_handler(self):
        with m.hard_deadline(2):
            handler = signal.getsignal(signal.SIGALRM)

            def sample():
                with m.sampling_slice(time.monotonic() + 1) as state:
                    return state

            with ThreadPoolExecutor(max_workers=1) as pool:
                self.assertEqual(
                    pool.submit(sample).result(timeout=1), "unsupported-thread"
                )
            self.assertIs(signal.getsignal(signal.SIGALRM), handler)
            self.assertGreater(signal.getitimer(signal.ITIMER_REAL)[0], 1)

    def test_sampling_slice_expiry_restores_handler_and_reduced_outer_time(self):
        with m.hard_deadline(2):
            handler = signal.getsignal(signal.SIGALRM)
            before = signal.getitimer(signal.ITIMER_REAL)[0]
            with self.assertRaises(m.SampleSliceExpired):
                with m.sampling_slice(time.monotonic() + 1) as state:
                    self.assertEqual(state, "ready")
                    time.sleep(0.1)
            self.assertIs(signal.getsignal(signal.SIGALRM), handler)
            self.assertLess(signal.getitimer(signal.ITIMER_REAL)[0], before)
            self.assertGreater(signal.getitimer(signal.ITIMER_REAL)[0], 1)

    def test_outer_expiry_is_deadlineexpired_never_sampletimeout(self):
        with self.assertRaises(m.DeadlineExpired):
            with m.hard_deadline(0.01):
                with m.sampling_slice(time.monotonic() + 1):
                    time.sleep(0.1)

    def test_prior_expired_outer_is_propagated_without_renewal(self):
        with m.hard_deadline(1):
            with (
                patch.object(m.signal, "getitimer", return_value=(0, 0)),
                self.assertRaises(m.DeadlineExpired),
            ):
                with m.sampling_slice(time.monotonic() + 1):
                    self.fail("must not sample")

    def test_foreign_and_periodic_handlers_are_unsupported_and_not_modified(self):
        original = signal.getsignal(signal.SIGALRM)
        try:
            foreign = lambda *_args: None
            signal.signal(signal.SIGALRM, foreign)
            signal.setitimer(signal.ITIMER_REAL, 1)
            with m.sampling_slice(time.monotonic() + 1) as state:
                self.assertEqual(state, "unsupported-timer")
            self.assertIs(signal.getsignal(signal.SIGALRM), foreign)
            self.assertGreater(signal.getitimer(signal.ITIMER_REAL)[0], 0.5)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, original)
        with m.hard_deadline(1):
            handler = signal.getsignal(signal.SIGALRM)
            signal.setitimer(signal.ITIMER_REAL, 0.5, 0.5)
            with m.sampling_slice(time.monotonic() + 1) as state:
                self.assertEqual(state, "unsupported-timer")
            self.assertIs(signal.getsignal(signal.SIGALRM), handler)
            self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[1], 0.5)

    def test_child_end_is_not_reset_and_slice_is_at_most_remaining_time(self):
        with m.hard_deadline(1):
            started = time.monotonic()
            with self.assertRaises(m.SampleSliceExpired):
                with m.sampling_slice(started + 0.005):
                    time.sleep(0.1)
            self.assertLess(time.monotonic() - started, 0.1)


@unittest.skipUnless(
    os.name == "posix", "real owned process and bounded procfs metadata"
)
class ObservationTests(unittest.TestCase):
    def child(self, code="import time; time.sleep(10)"):
        p = subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", code],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )

        def close():
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGKILL)
            p.wait(timeout=2)
            p.stdout.close()
            p.stderr.close()

        self.addCleanup(close)
        return p

    def test_real_owned_metadata_has_only_bounded_fields_and_thread_scope(self):
        p = self.child()
        sampler = m.StartupSampler(p, time.monotonic() + 1, 1, [])
        with m.hard_deadline(2):
            row = sampler.snapshot()
        self.assertTrue(row["available"])
        self.assertLessEqual(len(row["threads"]), 4)
        self.assertLessEqual(row["directory_entries_examined"], 5)
        self.assertEqual(row["counter_scope"], "observed-thread-only")
        self.assertEqual(row["pid"], p.pid)
        self.assertEqual(len(row["boot_id"]), 36)
        self.assertNotIn("comm", json.dumps(row))
        self.assertTrue(
            row["clock_ticks_per_second"] is None or row["clock_ticks_per_second"] > 0
        )
        probe = unit_probe()
        probe["samples"] = [dict(row, slot=0, elapsed_seconds=0)]
        self.assertTrue(m.diagnostic_metadata_valid([probe]))

    def test_many_real_threads_keep_four_rows_and_five_directory_entries(self):
        p = self.child(
            "import os,threading,time; ts=[threading.Thread(target=time.sleep,args=(10,),daemon=True) for _ in range(6)]; [t.start() for t in ts]; os.write(1,b'R'); time.sleep(10)"
        )
        with m.hard_deadline(3):
            self.assertEqual(p.stdout.read(1), b"R")
            row = m.StartupSampler(p, time.monotonic() + 1, 1, []).snapshot()
        self.assertGreaterEqual(row["reported_threads"], 7)
        self.assertEqual(len(row["threads"]), 4)
        self.assertEqual(row["directory_entries_examined"], 5)
        self.assertTrue(row["directory_partial"])
        self.assertTrue(row["threads_partial"])

    def test_each_anchor_field_mismatch_refuses_without_metadata_donation(self):
        p = self.child()
        sampler = m.StartupSampler(p, time.monotonic() + 1, 1, [])
        with m.hard_deadline(3):
            sampler.snapshot()
            original = sampler.anchor
            for index in range(len(original)):
                changed = list(original)
                changed[index] = "foreign-boot" if index == 5 else changed[index] + 1
                sampler.anchor = tuple(changed)
                with self.subTest(field=index), self.assertRaises(ValueError):
                    sampler.snapshot()
            with (
                patch.object(m.os, "getuid", return_value=os.getuid() + 1),
                self.assertRaises(PermissionError),
            ):
                sampler.snapshot()

    def test_fixed_metadata_reads_reject_overflow_and_foreign_file_kinds(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "stat").write_bytes(b"X" * 8193)
            (path / "wchan").write_bytes(b"X" * 65)
            (path / "syscall").write_bytes(b"1" * 24 + b" RAW-MUST-NOT-BE-READ")
            (path / "directory").mkdir()
            (path / "link").symlink_to(path / "stat")
            with m._proc_dir(str(path)) as fd:
                for name, cap, token in (
                    ("stat", 8192, False),
                    ("wchan", 64, False),
                    ("syscall", 24, True),
                    ("directory", 64, False),
                ):
                    with self.subTest(name=name), self.assertRaises(ValueError):
                        m._proc_bytes(fd, name, cap, token=token)
                with self.assertRaises(OSError):
                    m._proc_bytes(fd, "link", 64)

    def test_five_slots_and_sample_byte_cap_are_independent(self):
        p = self.child()
        rows = []
        sampler = m.StartupSampler(p, 15, 15, rows)
        with (
            patch.object(
                m, "sampling_slice", return_value=contextlib.nullcontext("ready")
            ),
            patch.object(
                sampler,
                "snapshot",
                side_effect=lambda: {"available": False, "reason": "unavailable"},
            ),
        ):
            for instant in (0, 1, 3, 7, 12, 13):
                with patch.object(m.time, "monotonic", return_value=instant):
                    sampler.maybe()
        self.assertEqual(len(rows), 5)
        self.assertEqual([r["slot"] for r in rows], list(m.SAMPLE_SLOTS))
        rows = []
        sampler = m.StartupSampler(p, 15, 15, rows)
        with (
            patch.object(
                m, "sampling_slice", return_value=contextlib.nullcontext("ready")
            ),
            patch.object(
                sampler,
                "snapshot",
                return_value={
                    "available": False,
                    "unsafe_donation": "X" * m.SAMPLE_BYTES,
                },
            ),
            patch.object(m.time, "monotonic", return_value=0),
        ):
            sampler.maybe()
        self.assertEqual(
            rows, [{"available": False, "reason": "metadata-limit", "truncated": True}]
        )
        self.assertLessEqual(len(json.dumps(rows).encode()), m.SAMPLE_BYTES)
        self.assertEqual(sampler.slot, len(m.SAMPLE_SLOTS))

    def test_metadata_verify_rejects_thread_overflow_unknown_text_and_malformed_identity(
        self,
    ):
        p = self.child()
        with m.hard_deadline(3):
            row = m.StartupSampler(p, time.monotonic() + 1, 1, []).snapshot()
        row.update(slot=0, elapsed_seconds=0)
        for mutate in (
            lambda r: r.update(threads=r["threads"] * 5),
            lambda r: r.update(directory_entries_examined=6),
            lambda r: r.update(boot_id="RAW-PRIVATE-TEXT"),
            lambda r: r["threads"][0].update(wchan="RAW-PRIVATE-TEXT"),
            lambda r: r["threads"][0].update(syscall="202 RAW-PRIVATE-ARGS"),
            lambda r: r["threads"][0].update(comm="RAW-PRIVATE-TEXT"),
            lambda r: r["threads"][0].update(user_ticks=float("inf")),
        ):
            copy = json.loads(json.dumps(row))
            mutate(copy)
            probe = unit_probe()
            probe["samples"] = [copy]
            with self.subTest(mutation=mutate):
                self.assertFalse(m.diagnostic_metadata_valid([probe]))

    def test_syscall_reader_never_reads_argument_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "syscall").write_bytes(b"202 ARGS-MUST-NOT-BE-READ")
            fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
            try:
                reads = []
                original = os.read

                def tracked(handle, size):
                    value = original(handle, size)
                    reads.append(value)
                    return value

                with patch.object(m.os, "read", tracked):
                    value = m._proc_bytes(fd, "syscall", 24, token=True)
                self.assertEqual(value, b"202")
                self.assertEqual(b"".join(reads), b"202 ")
            finally:
                os.close(fd)

    def test_unknown_wchan_and_error_text_never_enter_metadata(self):
        p = self.child()
        base = {"tid": p.pid, "start_ticks": 1, "pgid": p.pid, "sid": p.pid}
        with m._proc_dir("/proc/" + str(p.pid)) as proc:
            with m._proc_dir("task", proc) as task:

                def data(_fd, name, *_args, **_kwargs):
                    if name == "wchan":
                        return b"RAW-TEXT-MUST-NOT-SURVIVE"
                    raise PermissionError("RAW-TEXT-MUST-NOT-SURVIVE")

                with (
                    patch.object(
                        m, "_thread_stat", side_effect=[dict(base), dict(base)]
                    ),
                    patch.object(m, "_proc_bytes", data),
                ):
                    row = m._thread_observation(task, p.pid)
        self.assertEqual(row["wchan"], "OTHER")
        self.assertEqual(row["syscall"], "UNAVAILABLE")
        self.assertNotIn("RAW-TEXT", json.dumps(row))

    def test_thread_starttick_change_refuses_donated_metadata(self):
        p = self.child()
        base = {"start_ticks": 1, "pgid": p.pid, "sid": p.pid}
        with m._proc_dir("/proc/" + str(p.pid)) as proc:
            with m._proc_dir("task", proc) as task:
                with (
                    patch.object(
                        m,
                        "_thread_stat",
                        side_effect=[dict(base), dict(base, start_ticks=2)],
                    ),
                    patch.object(m, "_proc_bytes", return_value=b"0"),
                    self.assertRaises(ValueError),
                ):
                    m._thread_observation(task, p.pid)

    def test_catchup_slots_do_not_burst_or_sample_after_exit(self):
        p = self.child()
        rows = []
        sampler = m.StartupSampler(p, 15, 15, rows)
        with (
            patch.object(m.time, "monotonic", return_value=10),
            patch.object(
                m, "sampling_slice", return_value=contextlib.nullcontext("ready")
            ),
            patch.object(sampler, "snapshot", return_value={"available": False}),
        ):
            sampler.maybe()
            sampler.maybe()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["slot"], 7)
        with (
            patch.object(m.time, "monotonic", return_value=16),
            patch.object(sampler, "snapshot") as read,
        ):
            sampler.maybe()
            read.assert_not_called()
        with (
            patch.object(m.time, "monotonic", return_value=12),
            patch.object(p, "poll", return_value=0),
            patch.object(sampler, "snapshot") as read,
        ):
            sampler.maybe()
            read.assert_not_called()

    def test_stalled_metadata_drops_sample_and_preserves_child_timeout_cleanup(self):
        observations = []
        with tempfile.TemporaryDirectory() as tmp, m.hard_deadline(2):
            started = time.monotonic()
            with patch.object(
                m.StartupSampler, "snapshot", side_effect=lambda: time.sleep(0.5)
            ):
                with self.assertRaises(subprocess.TimeoutExpired) as caught:
                    m.diagnostic_child_run(
                        [
                            sys.executable,
                            "-I",
                            "-S",
                            "-c",
                            "import time; time.sleep(10)",
                        ],
                        cwd=Path(tmp),
                        env={"PATH": "/usr/bin:/bin"},
                        timeout=0.08,
                        observations=observations,
                    )
            self.assertLess(time.monotonic() - started, 1)
        self.assertEqual(observations[0]["reason"], "slice-expired")
        self.assertTrue(caught.exception._dsh_child_diagnostic["reaped"])

    def test_primary_deadline_is_not_replaced_by_cleanup_timeout(self):
        p = self.child()
        original_wait = p.wait
        try:
            with tempfile.TemporaryDirectory() as tmp, m.hard_deadline(2):
                with (
                    patch.object(m.subprocess, "Popen", return_value=p),
                    patch.object(
                        m.StartupSampler,
                        "snapshot",
                        side_effect=m.DeadlineExpired("synthetic"),
                    ),
                    patch.object(
                        p, "wait", side_effect=subprocess.TimeoutExpired("cleanup", 2)
                    ),
                ):
                    with self.assertRaises(m.DeadlineExpired) as caught:
                        m.diagnostic_child_run(
                            ["synthetic"],
                            cwd=Path(tmp),
                            env={},
                            timeout=1,
                            observations=[],
                        )
            self.assertEqual(caught.exception._dsh_child_diagnostic["stage"], "cleanup")
            self.assertEqual(
                caught.exception._dsh_child_diagnostic["cleanup_error"],
                "TimeoutExpired",
            )
        finally:
            original_wait(timeout=2)

    def test_real_live_output_overflow_still_refuses_and_reaps(self):
        with tempfile.TemporaryDirectory() as tmp, m.hard_deadline(3):
            with self.assertRaises(m.InstallError) as caught:
                m.diagnostic_child_run(
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        "-c",
                        "import os,time; os.write(1,b'x'*20000); time.sleep(10)",
                    ],
                    cwd=Path(tmp),
                    env={"PATH": "/usr/bin:/bin"},
                    timeout=1,
                    observations=[],
                )
        self.assertTrue(caught.exception._dsh_child_diagnostic["reaped"])
        self.assertLessEqual(
            caught.exception._dsh_child_diagnostic["stdout_bytes"], 16385
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
