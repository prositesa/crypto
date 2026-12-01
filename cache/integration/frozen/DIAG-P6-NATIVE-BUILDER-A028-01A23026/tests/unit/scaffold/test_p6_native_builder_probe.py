"""The fixed builder observation uses only owned local UNIX test sockets."""

from __future__ import annotations

import json
import os
import socket
import threading
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest
from scripts import linux_gate as gate
from scripts import linux_p6_capabilities as probe

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@contextmanager
def daemon(path: Path, response: bytes) -> Iterator[list[bytes]]:
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen(1)
    requests: list[bytes] = []
    errors: list[BaseException] = []

    def serve() -> None:
        try:
            client, _ = server.accept()
            with client:
                requests.append(client.recv(4096))
                client.sendall(response)
        except (BrokenPipeError, ConnectionResetError) as error:
            if len(response) <= probe._LIMIT:
                errors.append(error)
        except BaseException as error:  # noqa: BLE001 -- Report the owned fixture's actual failure.
            errors.append(error)

    thread = threading.Thread(target=serve, name="builder-version-test")
    thread.start()
    try:
        yield requests
    finally:
        server.close()
        thread.join(_WAIT)
        assert not thread.is_alive()
        assert not errors


def response(body: bytes, *, status: bytes = b"200 OK") -> bytes:
    return (
        b"HTTP/1.0 "
        + status
        + b"\r\nContent-Length: "
        + str(len(body)).encode()
        + b"\r\n\r\n"
        + body
    )


def test_real_unix_daemon_returns_only_closed_version_fields(tmp_path: Path) -> None:
    data = {
        "Version": "28.1.2",
        "ApiVersion": "1.48",
        "Os": "linux",
        "Arch": "arm64",
        "Ignored": "must-not-escape",
    }
    timer, writer = os.pipe()
    try:
        with daemon(tmp_path / "docker.sock", response(json.dumps(data).encode())) as requests:
            observed = probe._builder_version(timer, str(tmp_path / "docker.sock"))
        assert requests == [
            b"GET /version HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n\r\n"
        ]
        assert observed == {
            "status": "OK",
            "version": "28.1.2",
            "api": "1.48",
            "os": "linux",
            "arch": "arm64",
        }
    finally:
        os.close(timer)
        os.close(writer)


@pytest.mark.parametrize(
    ("raw", "status"),
    [
        (response(b"{}", status=b"404 Not Found"), "UNSUPPORTED"),
        (response(b"{not-json}"), "MALFORMED"),
        (response(b"x" * (probe._LIMIT + 1)), "MALFORMED"),
        (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n", "UNSUPPORTED"),
    ],
)
def test_untrusted_local_response_is_bounded_and_not_echoed(
    tmp_path: Path, raw: bytes, status: str
) -> None:
    timer, writer = os.pipe()
    try:
        with daemon(tmp_path / "docker.sock", raw):
            result = probe._builder_version(timer, str(tmp_path / "docker.sock"))
        assert result == {"status": status}
    finally:
        os.close(timer)
        os.close(writer)


def test_expired_original_timer_interrupts_local_connection(tmp_path: Path) -> None:
    path = tmp_path / "docker.sock"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen(1)
    timer, writer = os.pipe()
    os.write(writer, b"x")
    try:
        with pytest.raises(TimeoutError, match="capability deadline expired"):
            probe._builder_version(timer, str(path))
    finally:
        server.close()
        os.close(timer)
        os.close(writer)


def test_fixed_paths_report_actual_absence_and_executable_without_running_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    executable = tmp_path / "docker"
    executable.write_text("this file must never be executed", encoding="ascii")
    executable.chmod(0o755)
    monkeypatch.setattr(probe, "_BUILDER_PATH", str(tmp_path))
    monkeypatch.setattr(
        probe,
        "_BUILDER_SOCKETS",
        {name: str(tmp_path / (name + ".sock")) for name in ("docker", "podman", "buildkit")},
    )
    timer, writer = os.pipe()
    try:
        facts = probe._builder_facts(timer)
    finally:
        os.close(timer)
        os.close(writer)
    assert facts["executables"]["docker"] == {"status": "FOUND", "path": str(executable)}
    assert facts["executables"]["buildctl"] == {"status": "NOT_FOUND_OR_INACCESSIBLE"}
    assert all(value == {"status": "ABSENT"} for value in facts["sockets"].values())
    assert all(value == {"status": "NOT_ATTEMPTED"} for value in facts["daemons"].values())


def test_judge_requires_closed_facts_without_promoting_absence() -> None:
    facts = {
        "executables": {
            name: {"status": "NOT_FOUND_OR_INACCESSIBLE"}
            for name in ("docker", "buildctl", "buildah", "podman")
        },
        "sockets": {name: {"status": "ABSENT"} for name in ("docker", "podman", "buildkit")},
        "daemons": {name: {"status": "NOT_ATTEMPTED"} for name in ("docker", "podman")},
    }
    assert gate._p6_builder_facts_valid(facts)
    facts["daemons"]["docker"] = {
        "status": "OK",
        "version": "28.1.2",
        "api": "1.48",
        "os": "linux",
        "arch": "arm64",
    }
    assert not gate._p6_builder_facts_valid(
        facts
    )  # No daemon reply can exist for an absent socket.


def test_judge_preserves_linux_errno_without_using_host_errno_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Python on the Windows host maps 111 differently; the native Linux fact remains ECONNREFUSED.
    monkeypatch.setitem(gate.errno.errorcode, 111, "EIDRM")
    assert gate._p6_remote_errno_valid({"status": "REFUSED", "errno": 111, "name": "ECONNREFUSED"})
    assert not gate._p6_remote_errno_valid({"status": "REFUSED", "errno": 111, "name": "bad name"})
    assert not gate._p6_remote_errno_valid({"status": "REFUSED", "errno": True, "name": "EPERM"})
