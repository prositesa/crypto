"""Real ordinary Linux I/O/FD controls for the new native-case driver only.

No UID/capability/Bound/issuer mock; these tests carry no native/default credit.
"""

from __future__ import annotations

import errno
import json
import os
import select
import signal
import socket
import sys
import threading
from contextlib import contextmanager, suppress
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from deploy.router import portal_tls as tls
from deploy.router import supervisor as kernel
from scripts import linux_default_ca_control as grammar

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import default_ca_native_controls as control
from tests.unit.service.default_ca_native_issuer import CalendarSetupClock

if TYPE_CHECKING:
    from collections.abc import Buffer, Callable, Iterator

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _calendar_receipt_data() -> tuple[dict[str, object], dict[str, object]]:
    """Public decoder DATA only; no native actor, certificate or runtime credit."""
    before = 2_000_000_000_000_000_000
    day = 24 * 3_600 * 1_000_000_000
    leaf, ca = "b" * 64, "c" * 64
    row: dict[str, object] = {
        "old_generation": "1" * 32,
        "new_generation": "2" * 32,
        "old_leaf_sha256": "a" * 64,
        "new_leaf_sha256": leaf,
        "old_not_after_ns": before + 30 * day - 300_000_000_000,
        "new_not_after_ns": before + 365 * day - 300_000_000_000,
        "old_portal_pid": 41,
        "new_portal_pid": 41,
        "old_portal_start_ticks": 71,
        "new_portal_start_ticks": 72,
        "old_portal_exited": True,
        "native_before_utc_ns": before,
        "native_after_utc_ns": before + 2_000_000_000,
        "issuer_stop": {"issuer_pid": 31, "signal": 19, "observed_mono_ns": 11},
        "issuer_continue": {"issuer_pid": 31, "signal": 18, "observed_mono_ns": 12},
        "ca_sha256": ca,
        "setup_retired": True,
        "setup_ca_generation": 7,
        "initial_ca_generation": 7,
        "terminal_ca_generation": 7,
        "reopened_ca_generation": 7,
        "setup_native_utc_ns": before - 1_000_000_000,
        "setup_clock": "declared-preaged-data",
        "runtime_clock": "native",
        "issuer_reopened_same_ca": True,
        "urgent": {
            "native_utc_ns": before,
            "not_after_ns": before + 21 * day - 1_000_000_000,
            "due_rows": 1,
            "urgent_queued": 1,
            "mail_identity_missing": True,
            "smtp_deliveries": 0,
        },
    }
    owner: dict[str, object] = {
        "generation": row["new_generation"],
        "leaf_sha256": leaf,
        "not_after_ns": row["new_not_after_ns"],
        "calendar_before": {
            "generation": row["old_generation"],
            "sha256": row["old_leaf_sha256"],
            "ca_sha256": ca,
            "not_after_ns": row["old_not_after_ns"],
        },
    }
    return row, owner


def test_calendar_public_receipt_decoder_keeps_source_clock_and_pid_birth() -> None:
    row, owner = _calendar_receipt_data()
    assert grammar._valid_calendar(json.loads(json.dumps(row)), owner, owner["leaf_sha256"])
    # A reused numeric PID is a new original process only with a different birth.
    row["new_portal_start_ticks"] = row["old_portal_start_ticks"]
    assert not grammar._valid_calendar(row, owner, owner["leaf_sha256"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("setup_retired", False),
        ("issuer_reopened_same_ca", False),
        ("runtime_clock", "shifted"),
        ("setup_clock", "native"),
        ("old_not_after_ns", 2_000_000_000_000_000_000 + 31 * 24 * 3_600 * 1_000_000_000),
        ("new_not_after_ns", 2_000_000_000_000_000_000),
        ("old_portal_exited", False),
        ("terminal_ca_generation", 8),
    ],
)
def test_calendar_external_receipt_refuses_missing_boundaries(field: str, value: object) -> None:
    row, owner = _calendar_receipt_data()
    row[field] = value
    assert not grammar._valid_calendar(row, owner, owner["leaf_sha256"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("due_rows", 2),
        ("urgent_queued", 0),
        ("mail_identity_missing", False),
        ("smtp_deliveries", 1),
    ],
)
def test_calendar_urgent_receipt_never_infers_delivery(field: str, value: object) -> None:
    original, owner = _calendar_receipt_data()
    row = deepcopy(original)
    cast("dict[str, object]", row["urgent"])[field] = value
    assert not grammar._valid_calendar(row, owner, owner["leaf_sha256"])


def test_calendar_declared_setup_shift_does_not_change_monotonic_or_runtime_clock() -> None:
    class ClockData:
        def now_utc_ns(self) -> int:
            return 2_000_000_000_000_000_000

        def monotonic_ns(self) -> int:
            return 17

    original = ClockData()
    setup = CalendarSetupClock(original, 335)
    assert setup.now_utc_ns() == original.now_utc_ns() - 335 * 24 * 3_600 * 1_000_000_000
    assert setup.monotonic_ns() == original.monotonic_ns() == 17
    assert original.now_utc_ns() == 2_000_000_000_000_000_000


@contextmanager
def _server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reply: bytes) -> Iterator[list[bytes]]:
    path = tmp_path / "control.sock"
    received: list[bytes] = []
    failures: list[BaseException] = []
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.settimeout(WAIT)
    listener.bind(str(path))
    listener.listen(1)
    monkeypatch.setattr(control, "CONTROL", path)

    def serve() -> None:
        try:
            channel, _ = listener.accept()
            with channel:
                channel.settimeout(WAIT)
                request = bytearray()
                while not request.endswith(b"\n"):
                    raw = channel.recv(4096)
                    if not raw:
                        raise EOFError("actual request EOF")  # noqa: TRY301 -- Actual bounded socket peer fixture.
                    request.extend(raw)
                received.append(bytes(request))
                try:
                    channel.sendall(reply)
                except BrokenPipeError:
                    # The genuine oversized-reply refusal closes the client.
                    if len(reply) <= control.CONTROL_LIMIT:
                        raise
        except BaseException as error:  # noqa: BLE001 -- Preserve actual worker failures for the main test.
            failures.append(error)

    worker = threading.Thread(target=serve)
    worker.start()
    try:
        yield received
    finally:
        listener.close()
        worker.join(2 * WAIT)
        assert not worker.is_alive()
        assert not failures


def test_original_control_status_real_socket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _server(
        tmp_path, monkeypatch, b'{"services":{"portal":{"state":"WAITING","pid":null}}}\n'
    ) as received:
        assert control._control({"verb": "status"}) == {
            "services": {"portal": {"state": "WAITING", "pid": None}}
        }
    assert received == [b'{"verb":"status"}\n']


def test_original_control_reply_eof_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (
        _server(tmp_path, monkeypatch, b'{"services":'),
        pytest.raises(control.NativeControlRefusedError, match="SUPERVISOR_REPLY_EOF"),
    ):
        control._control({"verb": "status"})


def test_original_control_reply_byte_cap_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (
        _server(tmp_path, monkeypatch, b"x" * (control.CONTROL_LIMIT + 1)),
        pytest.raises(control.NativeControlRefusedError, match="SUPERVISOR_REPLY_LIMIT"),
    ):
        control._control({"verb": "status"})


def test_original_control_extra_frame_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (
        _server(tmp_path, monkeypatch, b"{}\n{}\n"),
        pytest.raises(ValueError, match="Extra data"),
    ):
        control._control({"verb": "status"})


def _closed(descriptor: int) -> None:
    with pytest.raises(OSError, match="Bad file descriptor") as rejected:
        os.fstat(descriptor)
    assert rejected.value.errno == errno.EBADF


def test_native_driver_independent_real_fd_cleanup_keeps_primary() -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    primary = ValueError("original initiating failure")
    attempted: list[str] = []

    def first() -> None:
        attempted.append("reader")
        os.close(reader)
        raise OSError(errno.EIO, "declared close failure after actual retirement")

    def second() -> None:
        attempted.append("writer")
        os.close(writer)

    with pytest.raises(ValueError, match="original initiating failure") as rejected:
        control.close_all((first, second), primary)
    assert rejected.value is primary
    assert isinstance(primary.__cause__, BaseExceptionGroup)
    assert attempted == ["reader", "writer"]
    _closed(reader)
    _closed(writer)


def test_native_driver_real_fd_cleanup_healthy() -> None:
    reader, writer = os.pipe2(os.O_CLOEXEC)
    control.close_all((lambda: os.close(reader), lambda: os.close(writer)), None)
    _closed(reader)
    _closed(writer)


# Additional ordinary Linux controls; no Root/1010/1002 identity is simulated.


def _ordinary_launch_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[kernel.KeyPayload, list[int]]:
    """Original pipe/fork mechanics with physically ordinary own-UID test DATA.

    Only this unit producer gives the pipe its actual uid1000 custody. No getuid,
    setpriv, native role admission, Source17 or protected case is replaced.
    """
    script = tmp_path / "ordinary-child.py"
    script.write_text(
        "import os\nassert os.getuid() == " + str(os.getuid()) + "\nos.close(3)\n", encoding="ascii"
    )
    monkeypatch.setattr(control, "PYTHON", Path(sys.executable))
    monkeypatch.setattr(control, "ENTRY", script)
    keys = kernel.KeyPayload(bytearray(b"declared ordinary pipe DATA\n"))
    original = keys.pipe
    retained: list[int] = []

    def own_pipe(*, uid: int) -> int:
        assert uid == 0  # Production's fixed selector stays unchanged.
        descriptor = original(uid=os.getuid())
        assert os.fstat(descriptor).st_uid == os.getuid()
        retained.append(descriptor)
        return descriptor

    monkeypatch.setattr(keys, "pipe", own_pipe)
    return keys, retained


def test_launch_key_pipe_close_failure_retains_actual_kernel_debt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    keys, retained = _ordinary_launch_data(tmp_path, monkeypatch)
    before_debt = tuple(kernel._SPAWN_CLEANUP_DEBT)
    real_close = os.close
    parent = os.getpid()
    primary = OSError(errno.EIO, "declared retained input close failure")
    attempts: list[int] = []
    identity: dict[int, tuple[int, int]] = {}

    def refuse_input(descriptor: int) -> None:
        if os.getpid() == parent and retained and descriptor == retained[0]:
            attempts.append(descriptor)
            info = os.fstat(descriptor)
            identity[descriptor] = info.st_dev, info.st_ino
            raise primary  # Deliberately before the real syscall: actual FD remains owned/live.
        real_close(descriptor)

    monkeypatch.setattr(os, "close", refuse_input)
    try:
        with pytest.raises(OSError, match="declared retained input close failure") as observed:
            control._launch("owner", keys)
        assert observed.value is primary
        assert attempts == retained
        descriptor = retained[0]
        assert os.fstat(descriptor).st_uid == os.getuid()
        assert ("fd", descriptor) in kernel._SPAWN_CLEANUP_DEBT[len(before_debt) :]
        assert vars(primary).get("spawn_cleanup_unconfirmed")
    finally:
        monkeypatch.setattr(os, "close", real_close)
        # This declared injection never invoked close on this real held pipe.
        # Verify custody again before retiring only our known descriptor/debt.
        for descriptor in retained:
            info = os.fstat(descriptor)
            assert info.st_uid == os.getuid()
            assert (info.st_dev, info.st_ino) == identity[descriptor]
            real_close(descriptor)
        own = {("fd", descriptor) for descriptor in retained}
        kernel._SPAWN_CLEANUP_DEBT[:] = [
            row for row in kernel._SPAWN_CLEANUP_DEBT if row not in own
        ]
        assert tuple(kernel._SPAWN_CLEANUP_DEBT) == before_debt
        keys.close()


def test_launch_key_pipe_real_close_healthy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    keys, retained = _ordinary_launch_data(tmp_path, monkeypatch)
    before = tuple(kernel._SPAWN_CLEANUP_DEBT)
    child = control._launch("owner", keys)
    try:
        assert len(retained) == 1
        _closed(retained[0])
        descriptor = child.child.pid_fd
        assert descriptor is not None
        assert select.select([descriptor], [], [], WAIT)[0] == [descriptor]
    finally:
        control.close_all((child.close, keys.close), sys.exception())
    assert tuple(kernel._SPAWN_CLEANUP_DEBT) == before


def test_reported_child_finishes_real_cleanup_before_wait_only_join(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = tmp_path / "reported"
    release = tmp_path / "release"
    cleaned = tmp_path / "cleaned"
    script = tmp_path / "reporting-child.py"
    # Real ordinary owned child and a real post-report cleanup barrier. It uses
    # its actual UID/session; there is no pretend native success or fake Child.
    script.write_text(
        "import os,pathlib,select,time\n"
        "pathlib.Path("
        + repr(str(report))
        + ").write_bytes(b'reported')\n"
        + "limit=time.monotonic()+"
        + repr(WAIT)
        + "\n"
        + "while not pathlib.Path("
        + repr(str(release))
        + ").exists():\n"
        + " if time.monotonic()>=limit: raise SystemExit(79)\n"
        + " select.select([],[],[],0.01)\n"
        + "pathlib.Path("
        + repr(str(cleaned))
        + ").write_bytes(b'actual cleanup finished')\n",
        encoding="ascii",
    )
    native = kernel._fork_exec(
        (sys.executable, "-I", "-B", str(script)), Path("/"), control.ENV, None, track_pidfd=True
    )
    child = control.OwnedChild(native)
    children = [child]
    monkeypatch.setattr(control, "CANCEL_REPORT", report)
    result: list[BaseException] = []
    done = threading.Event()

    def finish() -> None:
        try:
            control._finish_reported_child(child, children)
        except BaseException as failure:  # noqa: BLE001 -- Forward the actual worker primary to the main test.
            result.append(failure)
        finally:
            done.set()

    worker = threading.Thread(target=finish)
    worker.start()
    try:
        deadline = kernel.NativeClock.mono_ns() + control.WAIT_NS
        while not report.exists():
            control._sleep_tick(deadline)
        assert not done.wait(0.05)  # This short wait is the deterministic race SUBJECT.
        assert not cleaned.exists()
        release.write_bytes(b"release actual cleanup")
        assert done.wait(WAIT)
        assert not result
        assert cleaned.read_bytes() == b"actual cleanup finished"
        assert not children
    finally:
        release.touch(exist_ok=True)
        worker.join(WAIT)
        assert not worker.is_alive()
        # The helper owns retirement once started. On its initiating failure the
        # original real pidfd/log FD cleanup path must have run; never retry a
        # retired ambiguous FD number or signal a foreign/recycled numeric PID.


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

        def join_peer() -> None:
            worker.join(2 * _FUNCTIONAL_S)
            assert not worker.is_alive()
            assert not failures

        # A connected client may expire before accept runs. Keep the actual
        # listener owned/open until that peer consumes the real bytes/EOF.
        control.close_all((join_peer, listener.close), sys.exception())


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


def test_actual_owner_budget_report_roundtrip_and_closed_policy_rejection() -> None:
    """Metadata only: actual Owner defaults/producer through the host wire grammar."""

    class MetadataSupervisor:
        clock = kernel.NativeClock()

    owner = tls.Owner(
        cast("tls.NativeKernel", kernel), cast("kernel.Supervisor", MetadataSupervisor())
    )
    assert not owner.owns_job()
    policy = control._production_budgets(owner)
    assert policy["operation_timeout_ns"] == owner.operation_ns == tls.OPERATION_TIMEOUT_NS
    assert policy["retirement_timeout_ns"] == owner.retirement_ns == tls.RETIREMENT_TIMEOUT_NS
    decoded = json.loads(json.dumps(policy))
    assert grammar._valid_budgets(decoded)
    for malformed in (
        None,
        {**decoded, "operation_timeout_ns": None},
        {**decoded, "retirement_timeout_ns": True},
        {**decoded, "operation_timeout_ns": control.WAIT_NS},
        {**decoded, "unapproved": 1},
    ):
        assert not grammar._valid_budgets(malformed)
    explicit_none = tls.Owner(
        cast("tls.NativeKernel", kernel),
        cast("kernel.Supervisor", MetadataSupervisor()),
        operation_timeout_ns=None,
        retirement_timeout_ns=None,
    )
    assert not grammar._valid_budgets(control._production_budgets(explicit_none))
    assert not owner.owns_job()
    assert not explicit_none.owns_job()


@pytest.mark.parametrize("boundary", ["open", "after_stat"])
def test_public_report_real_atomic_replace_discards_closed_old_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    report, staging = tmp_path / "report", tmp_path / "staging"
    control._write_new(report, b'{"terminal":true}', 0o644)
    control._write_new(staging, b'{"terminal":false}', 0o644)
    original_open, original_stat = os.open, os.fstat
    opened: list[int] = []
    published: list[int] = []

    def publish(descriptor: int) -> None:
        staging.replace(report)
        published.append(original_stat(descriptor).st_nlink)
        assert published == [0]

    def open_report(path: Path, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        descriptor = original_open(path, flags, mode, dir_fd=dir_fd)
        if path == report:
            opened.append(descriptor)
            if boundary == "open" and not published:
                publish(descriptor)
        return descriptor

    def stat_report(descriptor: int) -> os.stat_result:
        info = original_stat(descriptor)
        if descriptor in opened and boundary == "after_stat" and not published:
            assert info.st_nlink == 1
            publish(descriptor)
        return info

    monkeypatch.setattr(os, "open", open_report)
    monkeypatch.setattr(os, "fstat", stat_report)
    with pytest.raises(control.NativeControlRefusedError, match=r"^PUBLIC_REPORT_REPLACED$"):
        control._read_public(report, os.getuid(), 0o644)
    assert len(opened) == 1
    _closed(opened[0])
    assert control._read_public(report, os.getuid(), 0o644) == {"terminal": False}
    _closed(opened[-1])


@pytest.mark.parametrize(
    "invalid", ["old_mode", "new_mode", "new_links", "new_size", "new_symlink", "uid"]
)
def test_public_report_replacement_never_retries_invalid_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, invalid: str
) -> None:
    report, staging = tmp_path / "report", tmp_path / "staging"
    control._write_new(report, b'{"terminal":true}', 0o644)
    control._write_new(
        staging,
        b"x" * (control.REPORT_LIMIT + 1) if invalid == "new_size" else b'{"terminal":false}',
        0o644,
    )
    if invalid == "old_mode":
        report.chmod(0o600)
    if invalid == "new_mode":
        staging.chmod(0o600)
    if invalid == "new_links":
        os.link(staging, tmp_path / "other-alias")
    if invalid == "new_symlink":
        staging.unlink()
        staging.symlink_to(tmp_path / "never-open-this-target")
    original_open, original_stat = os.open, os.fstat
    opened: list[int] = []

    def open_report(path: Path, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        descriptor = original_open(path, flags, mode, dir_fd=dir_fd)
        if path == report:
            opened.append(descriptor)
            staging.replace(report)
            assert original_stat(descriptor).st_nlink == 0
        return descriptor

    monkeypatch.setattr(os, "open", open_report)
    expected_uid = os.getuid() + 1 if invalid == "uid" else os.getuid()
    with pytest.raises(control.NativeControlRefusedError, match=r"^PUBLIC_REPORT_CUSTODY$"):
        control._read_public(report, expected_uid, 0o644)
    assert len(opened) == 1
    _closed(opened[0])


def test_public_report_replacement_close_failure_is_not_a_retry_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report, staging = tmp_path / "report", tmp_path / "staging"
    control._write_new(report, b'{"terminal":true}', 0o644)
    control._write_new(staging, b'{"terminal":false}', 0o644)
    original_open, original_close = os.open, os.close
    opened: list[int] = []
    failed_close = OSError("declared actual FD close-result uncertainty")

    def open_report(path: Path, flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        descriptor = original_open(path, flags, mode, dir_fd=dir_fd)
        if path == report:
            opened.append(descriptor)
            staging.replace(report)
        return descriptor

    def close_report(descriptor: int) -> None:
        original_close(descriptor)
        if descriptor in opened:
            raise failed_close

    monkeypatch.setattr(os, "open", open_report)
    monkeypatch.setattr(os, "close", close_report)
    with pytest.raises(
        control.NativeControlRefusedError, match=r"^DEFAULT_CA_NATIVE_RETIREMENT_UNCONFIRMED$"
    ) as caught:
        control._read_public(report, os.getuid(), 0o644)
    assert isinstance(caught.value.__cause__, ExceptionGroup)
    assert caught.value.__cause__.exceptions == (failed_close,)
    assert len(opened) == 1
    _closed(opened[0])


def test_linux_wait_status_matches_real_owned_child_and_c_int_contract() -> None:
    from tests.support.owned_subprocess import run_owned  # noqa: PLC0415 -- Only this own-session regression needs the Linux child owner.

    # The bounded owned session contains every genuine fork, signal and wait.
    command = r"""import json,os,signal

def child():
    pid=os.fork()
    if pid == 0:
        while True:
            signal.pause()
    return pid

pid=child()
os.kill(pid,signal.SIGSTOP)
_,stopped=os.waitpid(pid,os.WUNTRACED)
os.kill(pid,signal.SIGCONT)
_,continued=os.waitpid(pid,os.WCONTINUED)
os.kill(pid,signal.SIGKILL)
_,killed=os.waitpid(pid,0)
pid=child()
os.kill(pid,signal.SIGTERM)
_,terminated=os.waitpid(pid,0)
pid=os.fork()
if pid == 0:
    os._exit(7)
_,exited=os.waitpid(pid,0)
print(json.dumps([stopped,continued,killed,terminated,exited]))
"""
    result = run_owned([sys.executable, "-I", "-c", command], timeout_s=WAIT)
    assert result.returncode == 0, result.stderr
    statuses = json.loads(result.stdout)
    assert len(statuses) == 5
    assert all(type(value) is int for value in statuses)
    stopped, continued, killed, terminated, exited = statuses
    assert os.WIFSTOPPED(stopped)
    assert os.WSTOPSIG(stopped) == signal.SIGSTOP
    assert os.WIFCONTINUED(continued)
    assert os.WIFSIGNALED(killed)
    assert os.WTERMSIG(killed) == signal.SIGKILL
    assert os.WIFSIGNALED(terminated)
    assert os.WTERMSIG(terminated) == signal.SIGTERM
    assert os.WIFEXITED(exited)
    assert os.WEXITSTATUS(exited) == 7
    assert (
        int(signal.SIGKILL),
        int(signal.SIGSTOP),
        int(signal.SIGCONT),
    ) == (grammar._LINUX_SIGKILL, grammar._LINUX_SIGSTOP, grammar._LINUX_SIGCONT)
    matrix = [*statuses, -(1 << 31), (1 << 31) - 1]
    matrix += [high | low for high in (0, 0x80, 0x10000, -(1 << 31)) for low in range(128)]
    for status in matrix:
        expected = os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGKILL
        assert grammar._linux_reaped_sigkill(status) is expected
    for outside in (-(1 << 31) - 1, 1 << 31, -(1 << 100), 1 << 100):
        with pytest.raises(OverflowError, match="Python int too large to convert to C int"):
            os.WIFSIGNALED(outside)
        with pytest.raises(OverflowError, match="Python int too large to convert to C int"):
            grammar._linux_reaped_sigkill(outside)
