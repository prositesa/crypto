"""Mechanical consumer controls, never an actual producer/Root witness.

The mechanical child->self envelopes below are unit DATA assembled from real
own-UID process facts. They do not claim a complete producer operation ancestry.
The format/state literals are read from actual eb3a SOURCE2. This diagnostic tests
consumer mechanics only; future TOOL_SOURCE acceptance and binding stay separate.
"""

from __future__ import annotations

# ruff: noqa: INP001, PT009, PT027, T201 -- Standalone stdlib unittest and explicit scope metadata.
import contextlib
import copy
import importlib.util
import json
import os
import select
import subprocess
import sys
import time
import unittest
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import ModuleType

A = Path(__file__).resolve().parent
FUNCTIONAL_WAIT_SECONDS = 30  # Original FUNCTIONAL_JOURNAL_WAIT_MS / 1000.
FUNCTIONAL_WAIT_NS = FUNCTIONAL_WAIT_SECONDS * 1_000_000_000
NONFINAL_FORMAT = "linux-gate.target-process-witness.v1"
NONFINAL_STATE = "OBSERVED_COMPLETE_ANCESTRY_RECHECKED"
CONTRACT = {"format": NONFINAL_FORMAT, "state": NONFINAL_STATE}
CHILD_SOURCE = """import os,select
os.write(1,b'READY\\n')
if not select.select([0],[],[],30)[0]:
 raise SystemExit(3)
os.read(0,1)
"""


def load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Explicit consumer control dependency unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


probe = load(A / "native_readonly_probe.py", "witness_unit_real_probe")
subject = load(A / "native_disposition.py", "witness_unit_consumer")


def numeric_row(process: dict[str, Any]) -> dict[str, Any]:
    row = {key: process[key] for key in ("pid", "ppid", "pgid", "session", "start_ticks")}
    row["uid"] = list(process["credentials"]["Uid"])
    row["gid"] = list(process["credentials"]["Gid"])
    return row


def actual_context() -> tuple[str, dict[str, Any]]:
    descriptor = os.open(
        "/proc/sys/kernel/random/boot_id", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        boot = os.read(descriptor, 129).decode("ascii").strip()
    finally:
        probe.close_all((descriptor,), sys.exception())
    namespaces = {}
    for name in ("mnt", "pid", "user"):
        metadata = Path("/proc/self/ns", name).stat()
        namespaces[name] = {"dev": metadata.st_dev, "ino": metadata.st_ino}
    return boot, namespaces


def witness_fixture(rows: list[dict[str, Any]]) -> tuple[dict[str, Any], str, dict[str, Any]]:
    boot, namespaces = actual_context()
    return (
        {
            "format": NONFINAL_FORMAT,
            "state": NONFINAL_STATE,
            "boot_id": boot,
            "self_pid": rows[0]["pid"],
            "read_mono_ns": time.clock_gettime_ns(time.CLOCK_MONOTONIC),
            "namespaces": namespaces,
            "ancestry": rows,
        },
        boot,
        namespaces,
    )


def reap_child(process: subprocess.Popen[bytes], errors: list[BaseException]) -> None:
    try:
        process.wait(timeout=FUNCTIONAL_WAIT_SECONDS)
    except BaseException as error:  # noqa: BLE001 -- Bound and retire the exact owned child after an interrupted join.
        errors.append(error)
        try:
            process.kill()
        except BaseException as error:  # noqa: BLE001 -- Still attempt bounded reaping after a kill debt.
            errors.append(error)
        try:
            process.wait(timeout=FUNCTIONAL_WAIT_SECONDS)
        except BaseException as error:  # noqa: BLE001 -- Record uncertainty and independently close owned FDs.
            errors.append(error)


def retire_child(
    process: subprocess.Popen[bytes] | None,
    descriptors: tuple[int, ...],
    primary: BaseException | None,
) -> None:
    errors: list[BaseException] = []
    if process is not None:
        if process.stdin is not None:
            try:
                process.stdin.close()
            except BaseException as error:  # noqa: BLE001 -- Preserve failure while retiring every independent resource.
                errors.append(error)
        reap_child(process, errors)
        if process.returncode != 0:
            errors.append(RuntimeError("OWN_CHILD_EXIT_NOT_ZERO", process.returncode))
        if process.stdout is not None:
            try:
                process.stdout.close()
            except BaseException as error:  # noqa: BLE001 -- Remaining FD retirement is independent.
                errors.append(error)
    try:
        probe.close_all(descriptors, None)
    except BaseException as error:  # noqa: BLE001 -- Retain the primary and actual close debt together.
        errors.append(error)
    if primary is not None:
        if errors:
            prior = primary.__cause__
            raise primary from BaseExceptionGroup(
                "witness unit resource retirement", ([prior] if prior else []) + errors
            )
        raise primary
    if errors:
        raise BaseExceptionGroup("witness unit resource retirement", errors)


@contextlib.contextmanager
def live_child() -> Iterator[
    tuple[subprocess.Popen[bytes], int, int, dict[str, Any], dict[str, Any]]
]:
    process: subprocess.Popen[bytes] | None = None
    pidfd = timer = -1
    primary: BaseException | None = None
    try:
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_NONBLOCK | os.TFD_CLOEXEC)
        os.timerfd_settime_ns(timer, initial=FUNCTIONAL_WAIT_NS, interval=0)
        process = subprocess.Popen(  # noqa: S603 -- Exact own interpreter and literal bounded child source.
            [sys.executable, "-I", "-B", "-c", CHILD_SOURCE],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
            start_new_session=True,
        )
        output = process.stdout
        if output is None or not select.select([output], [], [], FUNCTIONAL_WAIT_SECONDS)[0]:
            raise RuntimeError("Owned child readiness unconfirmed")  # noqa: TRY301 -- Independent retirement still runs.
        if os.read(output.fileno(), 6) != b"READY\n":
            raise RuntimeError("Owned child readiness malformed")  # noqa: TRY301 -- Preserve actual failed readiness.
        pidfd = os.pidfd_open(process.pid)
        child = probe.proc_record(process.pid)
        observer = probe.proc_record(os.getpid())
        yield process, pidfd, timer, child, observer
    except BaseException as error:  # noqa: BLE001 -- Preserve assertion/OS errors across independent retirement.
        primary = error
    finally:
        retire_child(process, (pidfd, timer), primary)


class WitnessConsumerControls(unittest.TestCase):
    def test_real_selected_chain_live_terminal_and_absent(self) -> None:
        with live_child() as (process, pidfd, timer, child, observer):
            self.assertEqual(child["state"], "OBSERVED")
            self.assertEqual(observer["state"], "OBSERVED")
            self.assertEqual(child["credentials"]["Uid"], [os.getuid()] * 4)
            self.assertEqual(child["ppid"], observer["pid"])
            rows = [numeric_row(child), numeric_row(observer)]
            witness, boot, namespaces = witness_fixture(rows)
            self.assertEqual(
                subject.verifier_rows_for_context(witness, CONTRACT, boot, namespaces), rows
            )
            self.assertTrue(subject.verifier_row_matches(child, rows))
            self.assertFalse(select.select([pidfd], [], [], 0)[0])
            before = subject.verifier_chain_snapshot(probe, rows, lambda: probe.active(timer))
            after = subject.verifier_chain_snapshot(probe, rows, lambda: probe.active(timer))
            self.assertEqual(before, after)
            self.assertEqual(subject.present_verifier_rows(before), rows)
            if process.stdin is None:
                raise RuntimeError("Owned release pipe unavailable")
            process.stdin.close()
            self.assertTrue(select.select([pidfd], [], [], FUNCTIONAL_WAIT_SECONDS)[0])
            # Real terminal pidfd with unreaped proc entry must never count as live.
            with self.assertRaisesRegex(ValueError, "WITNESS_CHAIN_CHANGED_OR_UNOBSERVED"):
                subject.verifier_chain_snapshot(probe, rows, lambda: probe.active(timer))
            self.assertEqual(process.wait(timeout=FUNCTIONAL_WAIT_SECONDS), 0)
            retired = subject.verifier_chain_snapshot(probe, rows, lambda: probe.active(timer))
            self.assertEqual(retired[0], {"pid": process.pid, "state": "ABSENT_AT_READ"})
            self.assertEqual(subject.present_verifier_rows(retired), [rows[1]])

    def test_real_uid_numeric_data_mismatches_and_nonroot_priority(self) -> None:
        with live_child() as (_, _, timer, child, observer):
            self.assertEqual(child["credentials"]["Uid"], [os.getuid()] * 4)
            wanted = numeric_row(child)
            for field in ("start_ticks", "uid", "gid", "ppid"):
                with self.subTest(field=field):
                    wrong = copy.deepcopy(wanted)
                    if field in {"uid", "gid"}:
                        wrong[field][0] += (
                            1  # Expected DATA only; the real kernel credential stays unchanged.
                        )
                    else:
                        wrong[field] += 1
                    self.assertFalse(subject.verifier_row_matches(child, [wrong]))
                    with self.assertRaisesRegex(ValueError, "WITNESS_CHAIN_CHANGED_OR_UNOBSERVED"):
                        subject.verifier_chain_snapshot(probe, [wrong], lambda: probe.active(timer))
            unknown = copy.deepcopy(child)
            unknown["state"] = "UNOBSERVED_CHANGED"  # Explicit DATA contract fault, not an OS mock.
            terminal = copy.deepcopy(child)
            terminal["pidfd_terminal"] = True
            self.assertFalse(subject.verifier_row_matches(unknown, [wanted]))
            self.assertFalse(subject.verifier_row_matches(terminal, [wanted]))
            self.assertTrue(subject.verifier_row_matches(child, [wanted]))
            ancestry = {"state": "OBSERVED_AT_READ", "processes": [observer]}
            with self.assertRaisesRegex(ValueError, "NONROOT_CASE_ACTOR_PRESENT"):
                subject.process_projection([child], ancestry, copy.deepcopy(ancestry), [], [wanted])

    def test_actual_context_data_contract_and_admission_age(self) -> None:
        actual = probe.proc_record(os.getpid())
        self.assertEqual(actual["state"], "OBSERVED")
        rows = [numeric_row(actual)]
        witness, boot, namespaces = witness_fixture(rows)
        self.assertEqual(subject.admitted_verifier_rows(witness, CONTRACT, boot, namespaces), rows)
        for key in ("format", "state", "boot_id", "namespaces"):
            with self.subTest(context=key):
                wrong = copy.deepcopy(witness)
                if key == "namespaces":
                    wrong[key]["mnt"]["ino"] += 1
                else:
                    wrong[key] += "-DATA-FAULT"
                with self.assertRaises(ValueError):
                    subject.verifier_rows_for_context(wrong, CONTRACT, boot, namespaces)
        for contract in (
            None,
            {},
            {"format": None, "state": NONFINAL_STATE},
            {"format": NONFINAL_FORMAT, "state": None},
        ):
            with self.subTest(unbound=contract), self.assertRaisesRegex(ValueError, "UNBOUND"):
                subject.verifier_rows_for_context(witness, contract, boot, namespaces)
        with self.assertRaisesRegex(ValueError, "SAME_CALL_WITNESS_MISSING"):
            subject.verifier_rows_for_context(None, CONTRACT, boot, namespaces)
        for direction in (-1, 1):
            with self.subTest(admission=direction):
                wrong_time = copy.deepcopy(witness)
                wrong_time["read_mono_ns"] = time.clock_gettime_ns(
                    time.CLOCK_MONOTONIC
                ) + direction * (subject.RESOURCE_NS + FUNCTIONAL_WAIT_NS)
                with self.assertRaises(ValueError):
                    subject.admitted_verifier_rows(wrong_time, CONTRACT, boot, namespaces)
                # Later context rechecks are deliberately not another admission age gate.
                self.assertEqual(
                    subject.verifier_rows_for_context(wrong_time, CONTRACT, boot, namespaces), rows
                )


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "actual_uid": os.getuid(),
                "scope": "Three own-UID consumer controls, never producer/Root ownership",
                "WIRE_SCHEMA_MECHANICS_ONLY_NO_TOOL_SOURCE_ACCEPTANCE": True,
                "format": NONFINAL_FORMAT,
                "state": NONFINAL_STATE,
            }
        ),
        flush=True,
    )
    unittest.main(verbosity=2)
