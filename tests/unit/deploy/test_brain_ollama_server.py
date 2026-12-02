# ruff: noqa: INP001
"""Synthetic metadata/framing and actual local FD cleanup, never vendor readiness evidence."""

import errno
import inspect
import os
import socket
from dataclasses import dataclass

import pytest
from deploy.router import brain_ollama_server as server
from deploy.router import supervisor as kernel

VERSION = "0.40.3"
BODY = b'{"version":"0.40.3"}\n'
DEADLINE = 1_000_000_000


@dataclass(slots=True)
class _Clock:
    now: int = 0

    def mono_ns(self) -> int:
        return self.now


def test_version_is_observed_from_closed_bytes_not_manufactured_from_expected_pin() -> None:
    assert server.parse_server_version(BODY, VERSION) == VERSION
    with pytest.raises(server.ServerHeldError, match="SERVER_VERSION_MISMATCH"):
        server.parse_server_version(b'{"version":"other"}', VERSION)


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"{}",
        b"null",
        b"[]",
        b'{"version":1}',
        b'{"version":"0.40.3","ready":true}',
        b'{"version":"0.40.3","version":"0.40.3"}',
        b'{"version":"0.40.3"}\xff',
    ],
)
def test_version_rejects_unlisted_duplicate_or_malformed_fields(body: bytes) -> None:
    with pytest.raises(server.ServerHeldError, match="SERVER_VERSION_ENVELOPE"):
        server.parse_server_version(body, VERSION)


def test_descriptor_api_has_no_caller_path_pin_uid_or_ready_input() -> None:
    assert tuple(inspect.signature(server.InstalledOllamaDescriptor.open).parameters) == ("policy",)
    parameters = inspect.signature(server.OwnedOllamaServer).parameters
    assert set(parameters) == {
        "child",
        "installed",
        "limits",
        "clock",
        "observation_max_age_ms",
        "version_timeout_ms",
        "cleanup_timeout_ms",
    }
    for name in ("observation_max_age_ms", "version_timeout_ms", "cleanup_timeout_ms"):
        assert parameters[name].default is inspect.Parameter.empty
    assert "cli_version" not in server.ServerObservation.__dataclass_fields__
    assert {"observed_server_version", "expected_installed_version"} <= (
        server.ServerObservation.__dataclass_fields__.keys()
    )


def _stat(pid: int, parent: int, start: int) -> bytes:
    fields = [b"S", str(parent).encode("ascii"), *([b"0"] * 17), str(start).encode("ascii")]
    return str(pid).encode("ascii") + b" (name with ) parentheses) " + b" ".join(fields)


def test_native_stat_parser_binds_exact_child_parent_and_birth_without_argv() -> None:
    assert server._birth(_stat(123, 45, 67), 123, 45) == 67
    for pid, parent in ((124, 45), (123, 46)):
        with pytest.raises(server.ServerHeldError, match="SERVER_CHILD_IDENTITY"):
            server._birth(_stat(123, 45, 67), pid, parent)


@pytest.mark.parametrize("value", [b"0::/a/b\n", b"0::/\n"])
def test_cgroup_parser_keeps_kernel_membership_without_private_or_exclusive_claim(
    value: bytes,
) -> None:
    assert server._cgroup_path(value) == (("a", "b") if b"/a/b" in value else ())


@pytest.mark.parametrize("value", [b"1:cpu:/a\n", b"0::/a\n1:cpu:/a\n", b"0::/../a\n", b"0:://a\n"])
def test_cgroup_parser_refuses_nonunified_or_escaping_paths(value: bytes) -> None:
    with pytest.raises(server.ServerHeldError, match="SERVER_CGROUP_"):
        server._cgroup_path(value)


def _response(body: bytes = BODY, headers: bytes = b"") -> bytes:
    return (
        b"HTTP/1.1 200 OK\r\nContent-Type: application/json; charset=utf-8\r\n"
        b"Content-Length: " + str(len(body)).encode("ascii") + b"\r\n" + headers + b"\r\n" + body
    )


def test_version_reader_uses_real_socket_bytes_and_original_absolute_deadline() -> None:
    reader, writer = socket.socketpair()
    try:
        writer.sendall(_response())
        body = server._receive_version(reader, _Clock(), DEADLINE)
        assert server.parse_server_version(body, VERSION) == VERSION
    finally:
        reader.close()
        writer.close()


@pytest.mark.parametrize(
    "wire",
    [
        _response(headers=b"Content-Length: 21\r\n"),
        _response(headers=b"Transfer-Encoding: chunked\r\n"),
        _response(headers=b"Connection: close\r\n"),
        _response().replace(b"200 OK", b"302 Found"),
        _response()[:-1],
        _response() + b"extra",
    ],
)
def test_version_reader_refuses_ambiguous_redirect_truncated_or_extra_http(wire: bytes) -> None:
    reader, writer = socket.socketpair()
    try:
        writer.sendall(wire)
        writer.shutdown(socket.SHUT_WR)
        with pytest.raises(server.ServerHeldError, match="SERVER_HTTP_"):
            server._receive_version(reader, _Clock(), DEADLINE)
    finally:
        reader.close()
        writer.close()


def test_expired_original_deadline_does_not_wait_for_or_request_more_bytes() -> None:
    reader, writer = socket.socketpair()
    try:
        with pytest.raises(server.ServerHeldError, match="SERVER_VERSION_DEADLINE"):
            server._receive_version(reader, _Clock(DEADLINE), DEADLINE)
    finally:
        reader.close()
        writer.close()


def test_cleanup_attempts_every_owned_fd_and_retains_original_error_and_unclosed_handle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, second = os.pipe()
    close = os.close
    original, cause = OSError("unit close"), ValueError("unit cause")
    attempted: list[int] = []

    def closing(descriptor: int) -> None:
        attempted.append(descriptor)
        if descriptor == first:
            raise original from cause
        close(descriptor)

    owned = [first, second]
    monkeypatch.setattr(os, "close", closing)
    try:
        with pytest.raises(BaseExceptionGroup) as caught:
            server._close_fds(owned)
        assert caught.value.exceptions == (original,)
        assert original.args == ("unit close",)
        assert original.__cause__ is cause
        assert attempted == [first, second]
        assert owned == [first]
        assert vars(caught.value)["retained_descriptors"] == (first,)
        os.fstat(first)
        with pytest.raises(OSError, match=r".*") as closed:
            os.fstat(second)
        assert closed.value.errno == errno.EBADF
    finally:
        close(first)


def test_constructor_rollback_keeps_cancellation_and_cleanup_group_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, second = os.pipe()
    close = os.close
    original = KeyboardInterrupt("unit construction cancellation")
    cleanup = OSError("unit rollback close")
    cause = ValueError("unit rollback cause")

    def closing(descriptor: int) -> None:
        if descriptor == first:
            raise cleanup from cause
        close(descriptor)

    monkeypatch.setattr(os, "close", closing)
    owned = [first, second]
    try:
        with pytest.raises(BaseExceptionGroup) as caught:
            server._rollback(original, owned)
        assert caught.value.exceptions[0] is original
        assert original.args == ("unit construction cancellation",)
        secondary = caught.value.exceptions[1]
        assert isinstance(secondary, BaseExceptionGroup)
        assert secondary.exceptions == (cleanup,)
        assert cleanup.__cause__ is cause
        assert owned == [first]
    finally:
        close(first)


def test_absolute_observation_deadline_can_only_tighten_the_original_probe_budget() -> None:
    started, window_ms = 123, 10
    original = started + window_ms * server._NS_PER_MS
    earlier = started + server._NS_PER_MS
    assert server._observation_deadline(started, window_ms, earlier) == earlier
    assert (
        server._observation_deadline(started, window_ms, original + server._NS_PER_MS) == original
    )
    assert server._observation_deadline(started, window_ms, None) == original


@pytest.mark.parametrize("supplied", [True, -1, server._MAX_INT64 + 1, "123", 1.5])
def test_absolute_observation_deadline_refuses_noninteger_or_out_of_domain_input(
    supplied: object,
) -> None:
    with pytest.raises(server.ServerHeldError, match="SERVER_CLOCK_INVALID"):
        server._observation_deadline(0, 1, supplied)


def test_expired_observe_rejects_before_descriptor_process_or_socket_io(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class DeadlineOnlyOwner(server.OwnedOllamaServer):
        """Negative deadline seam only; no native constructor or positive ownership claim."""

        def __init__(self) -> None:
            self.clock = kernel.NativeClock()
            self.version_timeout_ms = 1
            self._closed = False
            self._cleanup_error = None
            self._probe = None
            self._observation_current = False

    def socket_forbidden(_family: int, _kind: int) -> socket.socket:
        raise AssertionError("expired observation must not create a socket")

    owner = DeadlineOnlyOwner()
    expired = owner.clock.mono_ns()
    monkeypatch.setattr(socket, "socket", socket_forbidden)
    with pytest.raises(server.ServerHeldError, match="SERVER_VERSION_DEADLINE"):
        owner.observe(deadline_ns=expired)
    assert "installed" not in vars(owner)
    assert "child" not in vars(owner)
    assert not owner._observation_current


def test_metadata_reader_honors_the_same_expired_deadline_before_opening_a_path() -> None:
    clock = kernel.NativeClock()
    expired = clock.mono_ns()
    with pytest.raises(server.ServerHeldError, match="SERVER_VERSION_DEADLINE"):
        server._read(server._PROC / "a-path-that-is-never-opened", clock=clock, deadline_ns=expired)
