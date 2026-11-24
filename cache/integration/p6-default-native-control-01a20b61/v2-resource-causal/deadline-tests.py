"""Ordinary Linux deadline causality using actual connected AF_UNIX channels.

The clock is declared DATA at the fixture's clock-factory seam. No NativeClock,
UID, capability, process, BoundState or target profile is substituted. The TLS
readiness dependency below performs real IPC but supplies declared result DATA;
these controls grant no TLS/native/default acceptance. STATIC-ONLY preparation.
"""

from __future__ import annotations

import json
import socket
import threading
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import portal_tls as tls

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import default_ca_native_controls as control

if TYPE_CHECKING:
    from collections.abc import Buffer, Callable, Iterator
    from pathlib import Path

_REAL_SOCKET = socket.socket
_FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
_FUNCTIONAL_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_SECOND_NS = 1_000_000_000
_PORTAL_PID = 37  # Declared status DATA only: never signalled or treated as a real process.
_SSHD_PID = 41
_STATUS_REQUEST = b'{"verb":"status"}\n'


@dataclass
class DeadlineClockData:
    now: int = 0

    def mono_ns(self) -> int:
        return self.now

    def wall_ns(self) -> int:
        return 0


@dataclass
class DeadlinePeerFacts:
    requests: list[bytes] = field(default_factory=list)
    connect_timeouts: list[float | None] = field(default_factory=list)


@contextmanager
def _deadline_peer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    clock: DeadlineClockData,
    replies: tuple[bytes, ...],
    *,
    after_connect: tuple[int, int] | None = None,
    after_first_reply: int | None = None,
) -> Iterator[DeadlinePeerFacts]:
    """Advance DATA time only AFTER the actual native connect/recv completed."""
    path = tmp_path / "deadline.sock"
    listener = _REAL_SOCKET(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.settimeout(_FUNCTIONAL_S)
    listener.bind(str(path))
    listener.listen(len(replies))
    facts = DeadlinePeerFacts()
    failures: list[BaseException] = []

    class ObservedSocket(_REAL_SOCKET):
        ordinal = 0

        def connect(self, address: str | tuple[object, ...] | Buffer) -> None:
            super().connect(address)
            facts.connect_timeouts.append(self.gettimeout())
            self.ordinal = len(facts.connect_timeouts)
            if after_connect is not None and self.ordinal == after_connect[0]:
                clock.now = after_connect[1]

        def recv(self, bufsize: int, flags: int = 0) -> bytes:
            raw = super().recv(bufsize, flags)
            if raw and self.ordinal == 1 and after_first_reply is not None:
                clock.now = after_first_reply
            return raw

    def serve() -> None:
        try:
            for reply in replies:
                channel, _ = listener.accept()
                with channel:
                    channel.settimeout(_FUNCTIONAL_S)
                    received = bytearray()
                    while not received.endswith(b"\n"):
                        part = channel.recv(4096)
                        if not part:
                            break
                        received.extend(part)
                    facts.requests.append(bytes(received))
                    if received:
                        # Expiry may close the client before the reply. The
                        # actual request bytes remain the external oracle.
                        with suppress(BrokenPipeError):
                            channel.sendall(reply)
        except BaseException as failure:  # noqa: BLE001 -- Return actual thread failure to pytest.
            failures.append(failure)

    monkeypatch.setattr(control, "CONTROL", path)
    monkeypatch.setattr(control, "_clock", lambda: clock)
    monkeypatch.setattr(socket, "socket", ObservedSocket)
    worker = threading.Thread(target=serve, name="deadline-real-unix-peer")
    worker.start()
    try:
        yield facts
    finally:
        listener.close()
        worker.join(2 * _FUNCTIONAL_S)
        assert not worker.is_alive()
        assert not failures


def _status_data(state: str) -> bytes:
    value = {
        "services": {
            "portal": {"state": state, "pid": _PORTAL_PID},
            "sshd": {"state": "RUNNING", "pid": _SSHD_PID},
        }
    }
    return json.dumps(value, separators=(",", ":")).encode("ascii") + b"\n"


def test_deadline_real_unix_status_healthy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clock = DeadlineClockData()
    with _deadline_peer(tmp_path, monkeypatch, clock, (b'{"ok":true}\n',)) as facts:
        assert control._control({"verb": "status"}) == {"ok": True}
    assert facts.requests == [_STATUS_REQUEST]
    assert facts.connect_timeouts == [_FUNCTIONAL_S]


def test_deadline_expiring_after_actual_connect_sends_no_request_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = DeadlineClockData()
    with (
        _deadline_peer(
            tmp_path,
            monkeypatch,
            clock,
            (b"{}\n",),
            after_connect=(1, _FUNCTIONAL_NS),
        ) as facts,
        pytest.raises((tls.PortalTlsError, control.NativeControlRefusedError)),
    ):
        control._control({"verb": "status"})
    assert facts.requests == [b""]


def test_deadline_actual_reply_after_expiry_is_not_accepted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = DeadlineClockData()
    with (
        _deadline_peer(
            tmp_path,
            monkeypatch,
            clock,
            (b'{"ok":true}\n',),
            after_first_reply=_FUNCTIONAL_NS,
        ) as facts,
        pytest.raises((tls.PortalTlsError, control.NativeControlRefusedError)),
    ):
        control._control({"verb": "status"})
    assert facts.requests == [_STATUS_REQUEST]


@pytest.mark.parametrize("expires_on_second_connect", [False, True])
def test_deadline_running_retries_keep_original_outer_horizon(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    expires_on_second_connect: bool,
) -> None:
    clock = DeadlineClockData()
    outer = 2 * _FUNCTIONAL_NS
    with _deadline_peer(
        tmp_path,
        monkeypatch,
        clock,
        (_status_data("WAITING"), _status_data("RUNNING")),
        after_first_reply=outer - _SECOND_NS,
        after_connect=(2, outer + 1) if expires_on_second_connect else None,
    ) as facts:
        if expires_on_second_connect:
            with pytest.raises((tls.PortalTlsError, control.NativeControlRefusedError)):
                control._running()
        else:
            assert control._running() == _PORTAL_PID
    assert len(facts.connect_timeouts) == 2
    second = facts.connect_timeouts[1]
    assert second is not None
    assert 0 < second <= 1.0  # Only one second remained in the original two-window horizon.
    assert facts.requests == [
        _STATUS_REQUEST,
        b"" if expires_on_second_connect else _STATUS_REQUEST,
    ]


@pytest.mark.parametrize("expires_on_second_connect", [False, True])
def test_deadline_handshake_retry_dependency_keeps_original_outer_horizon(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    expires_on_second_connect: bool,
) -> None:
    clock = DeadlineClockData()

    def actual_ipc_result_data(ca: str, portal: int, *, budget: tls.Budget | None = None) -> str:
        # Deliberately a result-dependency seam, not a fake TLS/UID/native peer.
        # Each attempt still performs the actual connected AF_UNIX transaction.
        assert ca == "declared-ca-DATA"
        assert portal == _PORTAL_PID
        request = cast("Callable[..., dict[str, object]]", control._control)
        if budget is None:
            reply = request({"verb": "status"})
        else:
            reply = request({"verb": "status"}, budget=budget)
        if reply["again"]:
            raise ConnectionRefusedError("declared readiness result DATA")
        return "declared-leaf-DATA"

    monkeypatch.setattr(control, "_handshake", actual_ipc_result_data)
    with _deadline_peer(
        tmp_path,
        monkeypatch,
        clock,
        (b'{"again":true}\n', b'{"again":false}\n'),
        after_first_reply=_FUNCTIONAL_NS - _SECOND_NS,
        after_connect=(2, _FUNCTIONAL_NS + 1) if expires_on_second_connect else None,
    ) as facts:
        if expires_on_second_connect:
            with pytest.raises((tls.PortalTlsError, control.NativeControlRefusedError)):
                control._ready_handshake("declared-ca-DATA", _PORTAL_PID)
        else:
            assert control._ready_handshake("declared-ca-DATA", _PORTAL_PID) == "declared-leaf-DATA"
    assert len(facts.connect_timeouts) == 2
    second = facts.connect_timeouts[1]
    assert second is not None
    assert 0 < second <= 1.0
    assert facts.requests == [
        _STATUS_REQUEST,
        b"" if expires_on_second_connect else _STATUS_REQUEST,
    ]
