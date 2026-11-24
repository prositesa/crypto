"""Actual Linux UID1002/FD/SSL boundary on declared synthetic TLS DATA only.

The inherited FD in this test is prepared by the test's Root parent; production
Supervisor transport/default CA integration remains a separate mandatory gate.
"""

from __future__ import annotations

import fcntl
import json
import os
import selectors
import signal
import socket
import ssl
import subprocess
import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
SEALS = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="real Linux native UID/SSL/FDs")
SCRIPT = r"""
import fcntl, json, os, socket, ssl, sys
from trader_dash import server
source, mode = int(sys.argv[1]), sys.argv[2]
os.dup2(source, 7)
if source != 7:
    os.close(source)
assert os.getresuid() == (1002, 1002, 1002)
assert os.getresgid() == (1002, 1002, 1002)
assert os.getgroups() == []
assert os.pread(7, 1, 0) == b"-"
if mode == "healthy":
    try:
        with open(sys.argv[3], "rb"):
            raise AssertionError("persistent Root key became path-readable")
    except PermissionError:
        pass
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain("/proc/self/fd/7")
        raise AssertionError("Root0400 procfd reopen unexpectedly succeeded")
    except PermissionError:
        pass
    context = server._inherited_tls_context()
else:
    try:
        server._inherited_tls_context()
        raise AssertionError("invalid inherited TLS was accepted")
    except (OSError, ValueError):
        pass
try:
    os.fstat(7)
    raise AssertionError("inherited7 leaked after TLS boundary")
except OSError:
    pass
if mode != "healthy":
    print("HELD", flush=True)
    raise SystemExit(0)
listener = socket.socket()
listener.settimeout(float(sys.argv[4]))
listener.bind(("127.0.0.1", 0))
listener.listen(1)
print(json.dumps({"port": listener.getsockname()[1], "uid": os.getuid()}), flush=True)
try:
    raw, _ = listener.accept()
    with raw, context.wrap_socket(raw, server_side=True) as channel:
        channel.settimeout(float(sys.argv[4]))
        assert channel.recv(2) == b"ok"
        channel.sendall(b"yes")
finally:
    listener.close()
"""


@contextmanager
def bundle(material: bytes, *, sealed: bool = True, readonly: bool = True) -> Iterator[int]:
    assert os.geteuid() == 0
    writer = os.memfd_create("synthetic-Root-portal-leaf", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    reader: int | None = None
    try:
        view = memoryview(material)
        try:
            while view:
                count = os.write(writer, view)
                assert count > 0
                view = view[count:]
        finally:
            view.release()
        os.fchmod(writer, 0o400)
        if sealed:
            fcntl.fcntl(writer, fcntl.F_ADD_SEALS, SEALS)
        if readonly:
            reader = os.open(f"/proc/self/fd/{writer}", os.O_RDONLY | os.O_CLOEXEC)
        yield writer if reader is None else reader
    finally:
        try:
            if reader is not None:
                os.close(reader)
        finally:
            os.close(writer)


def command(descriptor: int, mode: str, key_path: Path) -> list[str]:
    return [
        "/usr/bin/setpriv",
        "--reuid=1002",
        "--regid=1002",
        "--clear-groups",
        "--no-new-privs",
        "--bounding-set=-all",
        "--inh-caps=-all",
        "--",
        sys.executable,
        "-I",
        "-B",
        "-c",
        SCRIPT,
        str(descriptor),
        mode,
        str(key_path),
        str(WAIT_S),
    ]


def test_real_1002_inherited_read_proc_reopen_refusal_and_anonymous_tls_positive(
    tmp_path: Path,
) -> None:
    tls = make_server_certificate(tmp_path, "portal", make_ca(tmp_path, "portal"), loopback_names())
    key = tmp_path / "Root-only-leaf.key"
    key.write_bytes(tls.key_file.read_bytes())
    key.chmod(0o600)
    before = key.stat()
    material = tls.cert_file.read_bytes() + key.read_bytes()
    with bundle(material) as descriptor:
        process = subprocess.Popen(
            command(descriptor, "healthy", key),
            pass_fds=(descriptor,),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
            cwd="/",
        )
        try:
            assert process.stdout is not None
            with selectors.DefaultSelector() as selection:
                selection.register(process.stdout, selectors.EVENT_READ)
                assert selection.select(WAIT_S)
                facts = json.loads(process.stdout.readline())
            assert facts["uid"] == 1002
            client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            client.load_verify_locations(cafile=tls.ca_file)
            with (
                socket.create_connection(("127.0.0.1", facts["port"]), timeout=WAIT_S) as raw,
                client.wrap_socket(raw, server_hostname="127.0.0.1") as channel,
            ):
                channel.sendall(b"ok")
                assert channel.recv(3) == b"yes"
            process.communicate(timeout=WAIT_S)
            assert process.returncode == 0
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
            process.communicate(timeout=WAIT_S)
    after = key.stat()
    assert (before.st_ino, before.st_uid, before.st_mode, before.st_size) == (
        after.st_ino,
        after.st_uid,
        after.st_mode,
        after.st_size,
    )


@pytest.mark.parametrize("mode", ["unsealed", "write-open", "truncated"])
def test_inherited_native_fd_refusals_retire_actual_input_without_disk_copy(
    tmp_path: Path, mode: str
) -> None:
    tls = make_server_certificate(tmp_path, "portal", make_ca(tmp_path, "portal"), loopback_names())
    material = tls.cert_file.read_bytes() + tls.key_file.read_bytes()
    if mode == "truncated":
        material = material[:10]
    with bundle(material, sealed=mode != "unsealed", readonly=mode != "write-open") as descriptor:
        result = subprocess.run(
            command(descriptor, "held", tmp_path / "absent"),
            pass_fds=(descriptor,),
            capture_output=True,
            timeout=WAIT_S,
            start_new_session=True,
            cwd="/",
            check=False,
        )
    assert result.returncode == 0
    assert result.stdout == b"HELD\n"
