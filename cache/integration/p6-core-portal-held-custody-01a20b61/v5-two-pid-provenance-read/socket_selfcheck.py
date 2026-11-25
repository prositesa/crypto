"""One real own-UID child/socket/O_PATH metadata control; never native authority."""

from __future__ import annotations

# ruff: noqa: INP001, PT009, T201 -- Standalone stdlib unittest and explicit public scope record.
import importlib.util
import json
import os
import select
import stat
import subprocess
import sys
import time
import unittest
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

A = Path(__file__).resolve().parent
CONTROL_PORT = 22022
FUNCTIONAL_WAIT_SECONDS = 30  # Original FUNCTIONAL_JOURNAL_WAIT_MS / 1000.
FUNCTIONAL_WAIT_NS = FUNCTIONAL_WAIT_SECONDS * 1_000_000_000

CHILD_SOURCE = """import os,select,socket
listener=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
try:
 listener.bind(('127.0.0.1',22022))
 listener.listen(1)
 os.write(1,('READY '+str(os.fstat(listener.fileno()).st_ino)+'\\n').encode('ascii'))
 if not select.select([0],[],[],30)[0]:
  raise SystemExit(3)
 os.read(0,1)
finally:
 listener.close()
"""


def load_probe() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "own_socket_control_probe", A / "native_readonly_probe.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Fixed metadata probe unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def reap_owned_child(process: subprocess.Popen[bytes], errors: list[BaseException]) -> None:
    """Bound the existing child retirement and retain every observed OS debt."""
    try:
        process.wait(timeout=FUNCTIONAL_WAIT_SECONDS)
    except BaseException as error:  # noqa: BLE001 -- Retire the owned child even if the functional join is interrupted.
        errors.append(error)
        try:
            process.kill()  # Exact still-owned Popen child only; never target/native processes.
        except BaseException as error:  # noqa: BLE001 -- Keep every retirement debt and still attempt the bounded reap.
            errors.append(error)
        try:
            process.wait(timeout=FUNCTIONAL_WAIT_SECONDS)
        except BaseException as error:  # noqa: BLE001 -- FD retirement must still run if this child remains uncertain.
            errors.append(error)


def retire_child_and_fds(
    process: subprocess.Popen[bytes] | None, timer: int, primary: BaseException | None
) -> None:
    """Release/reap only this control's child and independently close every owned FD."""
    errors: list[BaseException] = []
    if process is not None:
        if process.stdin is not None:
            try:
                process.stdin.close()
            except BaseException as error:  # noqa: BLE001 -- Independently retire remaining owned resources.
                errors.append(error)
        reap_owned_child(process, errors)
        if process.returncode != 0:
            errors.append(RuntimeError("OWN_CHILD_EXIT_NOT_ZERO", process.returncode))
        if process.stdout is not None:
            try:
                process.stdout.close()
            except BaseException as error:  # noqa: BLE001 -- Independently retire remaining owned resources.
                errors.append(error)
    if timer >= 0:
        try:
            os.close(timer)
        except BaseException as error:  # noqa: BLE001 -- Preserve timer retirement debt.
            errors.append(error)
    if primary is not None:
        if errors:
            prior = primary.__cause__
            raise primary from BaseExceptionGroup(
                "own socket control retirement", ([prior] if prior else []) + errors
            )
        raise primary
    if errors:
        raise BaseExceptionGroup("own socket control retirement", errors)


class OwnSocketMetadataControl(unittest.TestCase):
    def test_real_child_socket_and_executable_metadata(self) -> None:
        probe = load_probe()
        process: subprocess.Popen[bytes] | None = None
        timer = -1
        primary: BaseException | None = None
        try:
            timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_NONBLOCK | os.TFD_CLOEXEC)
            os.timerfd_settime_ns(timer, initial=FUNCTIONAL_WAIT_NS, interval=0)
            process = subprocess.Popen(  # noqa: S603 -- Exact own interpreter and literal child source.
                [sys.executable, "-I", "-B", "-c", CHILD_SOURCE],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                bufsize=0,
                start_new_session=True,
            )
            output = process.stdout
            if output is None:
                raise RuntimeError("Owned readiness pipe unavailable")  # noqa: TRY301 -- Preserve first failure for independent retirement.
            self.assertTrue(select.select([output], [], [], FUNCTIONAL_WAIT_SECONDS)[0])
            packet = os.read(output.fileno(), 128)
            self.assertTrue(packet.startswith(b"READY ") and packet.endswith(b"\n"))
            self.assertEqual(len(packet.split()), 2)
            listener_inode = int(packet.split()[1])
            self.assertGreater(listener_inode, 0)
            before = probe.proc_record(process.pid)
            self.assertEqual(before["state"], "OBSERVED")
            self.assertEqual(before["credentials"]["Uid"], [os.getuid()] * 4)
            report = probe.provenance_metadata(
                process.pid, before["start_ticks"], alive=lambda: probe.active(timer)
            )
            self.assertEqual(report["state"], "OBSERVED_PROVENANCE_METADATA")
            self.assertEqual(report["process"]["pid"], process.pid)
            self.assertEqual(report["process"]["start_ticks"], before["start_ticks"])
            self.assertEqual(report["process"]["uid"], [os.getuid()] * 4)
            executable = Path(sys.executable).stat()
            self.assertEqual(report["executable"]["dev"], executable.st_dev)
            self.assertEqual(report["executable"]["ino"], executable.st_ino)
            self.assertEqual(report["executable"]["type"], stat.S_IFREG)
            network = report["network"]
            self.assertIn(network["state"], {"OBSERVED", "PARTIALLY_OBSERVED"})
            self.assertEqual(network["tables"]["tcp"], "READ_BOUNDED_ADDRESSES_DISCARDED")
            self.assertTrue(network["fd_snapshot_stable"] is True)
            listeners = [
                row
                for row in network["socket_associations"]
                if row["protocol"] == "tcp"
                and row["local_port"] == CONTROL_PORT
                and row["state"] == "0A"
                and row["inode"] == listener_inode
            ]
            self.assertEqual(len(listeners), 1)
        except BaseException as error:  # noqa: BLE001 -- Preserve original assertion/OS failure across independent retirement.
            primary = error
        finally:
            retire_child_and_fds(process, timer, primary)


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "actual_uid": os.getuid(),
                "scope": "One own-UID child socket/O_PATH/executable metadata primitive",
                "external_connection_or_native_profile_or_product_or_payload_read": False,
            }
        ),
        flush=True,
    )
    unittest.main(verbosity=2)
