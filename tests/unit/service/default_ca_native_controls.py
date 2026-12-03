"""CACHE native DEFAULT-CA mechanism control, never installed-image acceptance.

Only the existing protected core-trade-portal Root case may call run_controls.
The original180s outer timer, role owner and prefix retirement remain authoritative.
All native launches use the original Kernel and literal roles/paths. No bootstrap
configuration, private CA payload, provider endpoint or user credential is read.
"""

from __future__ import annotations

import hashlib
import json
import os
import select
import signal
import socket
import ssl
import stat
import sys
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from deploy.router import portal_tls as tls
from deploy.router import supervisor as kernel
from deploy.router import supervisor_image as image

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.default_ca_native_inputs import declared_public_records
from trader_safebox.vault.init_owner import HELD_PATHS

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
NS = 1_000_000_000
PUBLIC = Path("/run/trader-trade-portal-control")
OWNER_HOME = PUBLIC / "default-ca"
OWNER_REPORT = OWNER_HOME / "owner-public.json"
CANCEL_REPORT = OWNER_HOME / "cancel-public.json"
LEAF_REPORT = Path("/run/trader-portal/native-default-leaf-public.json")
ISSUER_REPORT = Path("/run/trader-sbox/native-default-public.json")
CALENDAR_SETUP = Path("/run/trader-sbox/native-default-calendar-setup.json")
CALENDAR_CSR = Path("/run/trader-sbox/native-default-calendar.csr.pem")
CALENDAR_SEED = OWNER_HOME / "calendar-seed"
DAY_NS = 24 * 3_600 * NS
LIB = Path("/usr/local/lib/trader-vps")
ENTRY = LIB / "native_default_ca.py"
PYTHON = Path("/opt/sbox-bootstrap/venv/bin/python")
CORE = Path("/run/trader-core/core.sock")
HOST = "127.0.0.1"
PORT = 8443
SERVER_NAME = "172.31.0.2"  # Original issued Portal SAN; loopback is declared test transport.
CONTROL = OWNER_HOME / "run/control.sock"
REPORT_LIMIT = 4096
CONTROL_LIMIT = 65536
LOG_LIMIT = 128 * 1024
SBOX_UID = 1010
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
ENV = {"PATH": "/usr/sbin:/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "HOME": "/"}
# Fixed declared synthetic32-byte key; never a real environment/config read.
KEY_DATA = b"current=tvk1.VFRUVFRUVFRUVFRUVFRUVFRUVFRUVFRUVFRUVFRUVFQ.6CdQBA\nnext=\n"


class NativeControlRefusedError(ValueError):
    """No native/default credit follows a refused mechanism or uncertain cleanup."""


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise NativeControlRefusedError(reason)


def close_all(actions: tuple[Callable[[], None], ...], primary: BaseException | None) -> None:
    errors: list[BaseException] = []
    for action in actions:
        try:
            action()
        except BaseException as error:  # noqa: BLE001 -- Every independent owned resource retires once.
            errors.append(error)
    if errors:
        debt = BaseExceptionGroup("default CA native cleanup", errors)
        if primary is not None:
            primary.add_note("DEFAULT_CA_NATIVE_RETIREMENT_UNCONFIRMED")
            raise primary from debt
        raise NativeControlRefusedError("DEFAULT_CA_NATIVE_RETIREMENT_UNCONFIRMED") from debt


def _profile_root() -> dict[str, int]:
    """Measure actual P6 target facts; do not infer DAC from a different target."""
    require(sys.platform == "linux" and os.uname().machine == "aarch64", "NATIVE_P6_TEST_REQUIRED")
    require(os.getresuid() == (0,) * 3 and os.getresgid() == (0,) * 3, "ACTUAL_ROOT_REQUIRED")
    rows = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines()
        if ":" in line
    )
    caps = {name: int(rows[name].strip(), 16) for name in ("CapEff", "CapPrm", "CapBnd")}
    # Original ordinary Supervisor state is uid1001, owner-writable only. Do not
    # relabel it Root-owned, use maintenance mode, or add a capability to pass.
    require(bool(caps["CapEff"] & (1 << 1)), "ORIGINAL_ROOT_DAC_STATE_PROFILE_REQUIRED")
    return caps


def _native_leaf_profile() -> None:
    require(
        os.getresuid() == (1002,) * 3 and os.getresgid() == (1002,) * 3, "ACTUAL_PORTAL_REQUIRED"
    )
    require(os.getgroups() == [1004], "ORIGINAL_PORTAL_GROUP_REQUIRED")
    rows = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines()
        if ":" in line
    )
    require(rows["NoNewPrivs"].strip() == "1", "PORTAL_NNP_REQUIRED")
    require(
        all(
            int(rows[name].strip(), 16) == 0
            for name in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
        ),
        "PORTAL_ZERO_CAPS_REQUIRED",
    )


def _write_new(path: Path, value: bytes, mode: int) -> None:
    descriptor = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, mode
    )
    try:
        os.fchmod(descriptor, mode)
        view = memoryview(value)
        try:
            while view:
                count = os.write(descriptor, view)
                require(count > 0, "PUBLIC_WRITE_FAILED")
                view = view[count:]
        finally:
            view.release()
        os.fsync(descriptor)
    finally:
        close_all((lambda: os.close(descriptor),), sys.exception())


class _PublicReportReplacedError(NativeControlRefusedError):
    """An old public snapshot was superseded; its FD is already closed."""


def _read_public(path: Path, expected_uid: int, mode: int) -> dict[str, object]:
    def custody(info: os.stat_result, links: int) -> bool:
        return (
            stat.S_ISREG(info.st_mode)
            and (info.st_uid, info.st_gid) == (expected_uid,) * 2
            and stat.S_IMODE(info.st_mode) == mode
            and info.st_nlink == links
            and info.st_size <= REPORT_LIMIT
        )

    def replaced(info: os.stat_result) -> bool:
        if not custody(info, 0):
            return False
        named = path.stat(follow_symlinks=False)
        return custody(named, 1) and (info.st_dev, info.st_ino) != (named.st_dev, named.st_ino)

    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    result: dict[str, object] | None = None
    try:
        before = os.fstat(descriptor)
        if not replaced(before):
            require(custody(before, 1), "PUBLIC_REPORT_CUSTODY")
            raw = os.pread(descriptor, REPORT_LIMIT + 1, 0)
            after = os.fstat(descriptor)
            unchanged_content = (
                before.st_dev,
                before.st_ino,
                before.st_size,
                before.st_mtime_ns,
            ) == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            if not (unchanged_content and replaced(after)):
                require(
                    (
                        before.st_dev,
                        before.st_ino,
                        before.st_size,
                        before.st_mtime_ns,
                        before.st_ctime_ns,
                    )
                    == (
                        after.st_dev,
                        after.st_ino,
                        after.st_size,
                        after.st_mtime_ns,
                        after.st_ctime_ns,
                    )
                    and len(raw) == before.st_size,
                    "PUBLIC_REPORT_CHANGED",
                )
                value = json.loads(raw)
                require(type(value) is dict, "PUBLIC_REPORT_TYPE")
                result = cast("dict[str, object]", value)
    finally:
        close_all((lambda: os.close(descriptor),), sys.exception())
    # Never retry a publication until FD retirement has succeeded. A close error
    # propagates above rather than disappearing under the retryable event.
    if result is None:
        raise _PublicReportReplacedError("PUBLIC_REPORT_REPLACED")
    return result


def _clock() -> tls.Clock:
    """Native by default; ordinary causal controls may supply declared clock DATA."""
    return kernel.NativeClock()


def _budget(*, duration_ns: int = WAIT_NS) -> tls.Budget:
    clock = _clock()
    return tls.Budget(clock, clock.mono_ns() + duration_ns, lambda: False)


def _sleep_tick(deadline: int) -> None:
    remaining = (deadline - _clock().mono_ns()) / NS
    require(remaining > 0, "FUNCTIONAL_CONTROL_EXPIRED")
    select.select([], [], [], min(0.01, remaining))


def _public_ca(budget: tls.Budget) -> tuple[str, str]:
    reply = tls.request({"operation": "public_ca"}, budget)
    return tls._public_ca(reply, budget.clock), str(reply["ca_sha256"])


def _ready_public_ca() -> tuple[str, str]:
    budget = _budget()  # One unchanged functional horizon across startup retries.
    while True:
        try:
            return _public_ca(budget)
        except (FileNotFoundError, ConnectionRefusedError):
            _sleep_tick(budget.deadline_ns)


def _control(
    request: Mapping[str, object], *, budget: tls.Budget | None = None
) -> dict[str, object]:
    budget = _budget() if budget is None else budget
    channel = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        channel.settimeout(budget.remaining())
        channel.connect(str(CONTROL))
        channel.settimeout(budget.remaining())
        channel.sendall(json.dumps(request, separators=(",", ":")).encode("ascii") + b"\n")
        chunks = bytearray()
        while not chunks.endswith(b"\n"):
            channel.settimeout(budget.remaining())
            piece = channel.recv(min(4096, CONTROL_LIMIT + 1 - len(chunks)))
            require(bool(piece), "SUPERVISOR_REPLY_EOF")
            chunks.extend(piece)
            require(len(chunks) <= CONTROL_LIMIT, "SUPERVISOR_REPLY_LIMIT")
        budget.remaining()
        reply = json.loads(chunks)
        require(type(reply) is dict, "SUPERVISOR_REPLY_TYPE")
        budget.remaining()
        return cast("dict[str, object]", reply)

    finally:
        close_all((channel.close,), sys.exception())


def _running(previous: int | None = None) -> int:
    # Two functional windows include the original real30-second ClockGate; do
    # not fake readiness or alter its native clock/stability requirement.
    budget = _budget(duration_ns=2 * WAIT_NS)
    while True:
        try:
            services = _control({"verb": "status"}, budget=budget)["services"]
            if type(services) is not dict:
                raise NativeControlRefusedError("SUPERVISOR_SERVICES_TYPE")
            portal = services["portal"]
            if type(portal) is not dict:
                raise NativeControlRefusedError("SUPERVISOR_PORTAL_TYPE")
            pid = portal["pid"]
            if portal["state"] == "RUNNING" and type(pid) is int and pid != previous:
                sshd = services.get("sshd")
                require(
                    type(sshd) is dict
                    and sshd.get("state") == "RUNNING"
                    and type(sshd.get("pid")) is int
                    and sshd["pid"] > 0,
                    "ACTUAL_ORIGINAL_SSHD_REQUIRED",
                )
                budget.remaining()
                return pid
        except (FileNotFoundError, ConnectionRefusedError):
            pass
        _sleep_tick(budget.deadline_ns)


def _handshake(ca: str, portal: int, *, budget: tls.Budget | None = None) -> str:
    budget = _budget() if budget is None else budget
    budget.remaining()
    context = ssl.create_default_context(cadata=ca)
    plain = socket.create_connection((HOST, PORT), timeout=budget.remaining())
    channel = None
    try:
        plain.settimeout(budget.remaining())
        channel = context.wrap_socket(plain, server_hostname=SERVER_NAME)
        channel.settimeout(budget.remaining())
        certificate = channel.getpeercert(binary_form=True)
        if not isinstance(certificate, bytes) or not certificate:
            raise NativeControlRefusedError("ACTUAL_LEAF_REQUIRED")
        channel.settimeout(budget.remaining())
        channel.sendall(
            b"GET /healthz HTTP/1.1\r\nHost: 127.0.0.1:8443\r\nConnection: close\r\n\r\n"
        )
        channel.settimeout(budget.remaining())
        require(channel.recv(4096).startswith(b"HTTP/1.1 "), "ACTUAL_HTTPS_REQUIRED")
        budget.remaining()
    finally:
        close_all(
            (*(item.close for item in (channel,) if item is not None), plain.close), sys.exception()
        )
    # The actual1002 process records its own post-loader FD census before the
    # listener. Do not require Root to gain ptrace authority over a dropped UID.
    leaf = _read_public(LEAF_REPORT, 1002, 0o444)
    require(
        leaf == {"pid": portal, "uid": 1002, "original_fd7_consumed": True},
        "ACTUAL_PORTAL_FD7_WITNESS_REQUIRED",
    )
    budget.remaining()
    return hashlib.sha256(certificate).hexdigest()


def _ready_handshake(ca: str, portal: int) -> str:
    budget = _budget()
    while True:
        try:
            result = _handshake(ca, portal, budget=budget)
        except ConnectionRefusedError:
            # RUNNING is the original fork witness; listener readiness is a
            # separate actual observed boundary. Invalid certificates refuse.
            _sleep_tick(budget.deadline_ns)
        else:
            budget.remaining()
            return result


def portal_init_role() -> int:
    """One fresh native1002 initialization before the first original TLS watch."""
    from trader_dash.devices import create_portal_devices  # noqa: PLC0415 -- Only the actual1002 initializer opens fresh device custody.
    from trader_domain.clock import SystemClock  # noqa: PLC0415 -- Original native device-clock producer.

    _native_leaf_profile()
    with create_portal_devices(SystemClock()):
        pass
    return 0


def portal_role() -> int:
    """Actual1002 leaf-only inherited loader, explicit public fixture settings."""
    from trader_dash.app import create_app  # noqa: PLC0415 -- Only actual1002 imports product application.
    from trader_dash.server import ServerSettings, _inherited_tls_context, build_server  # noqa: PLC0415 -- Only actual1002 imports product application.

    _native_leaf_profile()
    settings = ServerSettings(HOST, PORT, CORE)
    context = _inherited_tls_context()  # Consumes actual Root0400 sealed FD7.
    for entry in Path("/proc/self/fd").iterdir():
        try:
            target = str(entry.readlink())
        except FileNotFoundError:
            continue
        require("memfd:portal-leaf-tls" not in target, "INHERITED_TLS_FD_RETAINED")
    temporary = LEAF_REPORT.with_name(f".native-default-leaf-{os.getpid()}")
    _write_new(
        temporary,
        json.dumps(
            {"pid": os.getpid(), "uid": os.getuid(), "original_fd7_consumed": True},
            separators=(",", ":"),
        ).encode("ascii"),
        0o444,
    )
    temporary.replace(LEAF_REPORT)
    application = create_app(settings.core_path, settings.request_policy())
    build_server(settings, application, tls_context=context).run()
    return 0


def _proc_bytes(path: Path, limit: int) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    raw = bytearray()
    try:
        while len(raw) <= limit:
            piece = os.read(descriptor, min(65536, limit + 1 - len(raw)))
            if not piece:
                return bytes(raw)
            raw.extend(piece)
        raise NativeControlRefusedError("NATIVE_PROC_VIEW_LIMIT")
    finally:
        close_all((partial(os.close, descriptor),), sys.exception())


def _connected_worker(operation: tls._Job) -> dict[str, int]:
    """Actual unreaped owned child/socket facts, captured at the native read."""
    child = operation.child
    if child is None or child.pid_fd is None:
        raise NativeControlRefusedError("ACTUAL_ROOT_WORKER_REQUIRED")
    while True:
        now = kernel.NativeClock.mono_ns()
        require(now < operation.deadline_ns, "ORIGINAL_JOB_HORIZON_MUST_REMAIN")
        require(not select.select([child.pid_fd], [], [], 0)[0], "ROOT_WORKER_EXITED_BEFORE_SOCKET")
        before = kernel._proc_group_record(child.pid)
        inodes: dict[int, int] = {}
        for entry in Path(f"/proc/{child.pid}/fd").iterdir():
            try:
                target = str(entry.readlink())
            except FileNotFoundError:
                continue
            if target.startswith("socket:[") and target.endswith("]"):
                inodes[int(target[8:-1])] = int(entry.name)
        rows = _proc_bytes(Path("/proc/net/unix"), 1024 * 1024).splitlines()[1:]
        matched = [
            int(row.split()[6])
            for row in rows
            if len(row.split()) >= 7
            and row.split()[4:6] == [b"0001", b"03"]
            and int(row.split()[6]) in inodes
        ]
        if len(matched) == 1:
            status = _proc_bytes(Path(f"/proc/{child.pid}/status"), 65536)
            ids = dict(line.split(b":", 1) for line in status.splitlines() if b":" in line)
            require(
                ids[b"Uid"].split() == [b"0"] * 4 and ids[b"Gid"].split() == [b"0"] * 4,
                "ACTUAL_ROOT_WORKER_UID_REQUIRED",
            )
            require(
                before == kernel._proc_group_record(child.pid)
                and before[:3] == (os.getpid(), child.pid, child.pid),
                "ROOT_WORKER_BIRTH_CHANGED",
            )
            require(
                not select.select([child.pid_fd], [], [], 0)[0], "ROOT_WORKER_EXITED_AT_SOCKET_READ"
            )
            observed = kernel.NativeClock.mono_ns()
            require(observed < operation.deadline_ns, "ORIGINAL_JOB_HORIZON_MUST_REMAIN")
            return {
                "worker_pid": child.pid,
                "worker_start_ticks": before[3],
                "socket_inode": matched[0],
                "socket_fd": inodes[matched[0]],
                "observed_mono_ns": observed,
                "original_deadline_ns": operation.deadline_ns,
            }
        _sleep_tick(operation.deadline_ns)


def _production_budgets(owner: tls.Owner) -> dict[str, int | None]:
    """Actual configured policy, independent of measurement/acceptance claims."""
    return {
        "operation_timeout_ns": owner.operation_ns,
        "retirement_timeout_ns": owner.retirement_ns,
    }


def _save_cancel_report(
    cancelling: tls._Job,
    socket_facts: dict[str, int] | None,
    owner: tls.Owner,
) -> None:
    status = cancelling.wait_status
    require(
        status is not None and os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGKILL,
        "ACTUAL_CANCELLED_WORKER_MUST_REAP_SIGKILL",
    )
    require(not tls.ROOT.exists(), "CANCEL_BEFORE_KEY_EFFECTS_REQUIRED")
    report: dict[str, object] = {
        "actual_worker_socket": socket_facts,
        "worker_reaped_sigkill": True,
        "wait_status": status,
        "owner_cleanup_complete": True,
        "root_tls_absent": True,
        "terminal_mono_ns": kernel.NativeClock.mono_ns(),
        "production_budgets": _production_budgets(owner),
    }
    _write_new(CANCEL_REPORT, json.dumps(report, separators=(",", ":")).encode("ascii"), 0o400)


def _service_specs() -> tuple[kernel.ServiceSpec, kernel.ServiceSpec]:
    sshd = kernel.ServiceSpec(
        "sshd",
        (
            "/usr/sbin/sshd",
            "-D",
            "-e",
            "-f",
            "/dev/null",
            "-p",
            "22022",
            "-o",
            f"HostKey={OWNER_HOME / 'ssh-host-key'}",
            "-o",
            f"PidFile={OWNER_HOME / 'ssh.pid'}",
            "-o",
            "PasswordAuthentication=no",
            "-o",
            "PubkeyAuthentication=no",
            "-o",
            "KbdInteractiveAuthentication=no",
            "-o",
            "PermitRootLogin=no",
            "-o",
            "ListenAddress=127.0.0.1",
        ),
        Path("/"),
    )
    portal = kernel.ServiceSpec(
        "portal", (str(PYTHON), "-I", "-B", str(ENTRY), "--portal"), Path("/"), (1004,)
    )
    return sshd, portal


def owner_role(*, cancel_inflight: bool = False, calendar: bool = False) -> int:  # noqa: PLR0915 -- One original Supervisor and independent resource retirement.
    """The original Supervisor selector/tick/reap/stop is the only Root watch."""
    caps = _profile_root()
    keys = kernel.KeyPayload.take_fifo(3)
    handles: list[kernel.SafeDirectory] = []
    sink = None
    supervisor = None
    owner = None
    clock = kernel.NativeClock()
    started = clock.mono_ns()

    try:
        run = kernel.SafeDirectory(OWNER_HOME / "run", 0)
        handles.append(run)
        logs = kernel.SafeDirectory(OWNER_HOME / "logs", 0)
        handles.append(logs)
        state = kernel.SafeDirectory(OWNER_HOME / "state", 1001)
        handles.append(state)
        sink = kernel.LogSink(logs, keys, sys.stdout)
        supervisor = kernel.Supervisor(
            _service_specs(),
            clock=clock,
            keys=keys,
            run=run,
            logs=sink,
            state=state,
            heartbeat=None,
            build_utc_ns=0,
            watchdog_poll_s=None,
        )
        before = tls.current_generation(kernel, clock) if calendar else None
        require(
            (before is not None and tls.renewal_due(before[1], clock.wall_ns()))
            if calendar
            else not tls.ROOT.exists(),
            "CALENDAR_RETAINED_DUE_PAIR_REQUIRED" if calendar else "FRESH_ROOT_TLS_REQUIRED",
        )
        unqualified = tls.Owner(
            kernel, supervisor, operation_timeout_ns=None, retirement_timeout_ns=None
        )
        unqualified.tick(clock.mono_ns(), clock.wall_ns(), stopping=False)
        require(
            not unqualified.qualified()
            and not unqualified.owns_job()
            and (
                tls.current_generation(kernel, clock) == before
                if calendar
                else not tls.ROOT.exists()
            ),
            "EXPLICIT_NONE_MUST_HOLD_BEFORE_EFFECTS",
        )
        unqualified.close()
        owner = tls.Owner(kernel, supervisor)
        supervisor.bind_portal_tls(owner)
        supervisor.listen(1005)
        cancelling, socket_facts = None, None
        if cancel_inflight:
            owner.tick(clock.mono_ns(), clock.wall_ns(), stopping=False)
            cancelling = owner.job  # Exact real registered operation, never a stand-in.
            if cancelling is None:
                raise NativeControlRefusedError("ACTUAL_INFLIGHT_JOB_REQUIRED")
            socket_facts = _connected_worker(cancelling)
            require(not tls.ROOT.exists(), "BLOCKED_PUBLIC_CA_MUST_PRECEDE_KEY_EFFECTS")
            supervisor.stop(clock.mono_ns())
        supervisor.serve()
        require(
            owner.can_close()
            and not owner.owns_job()
            and not owner.fd_debt
            and not owner.launch_deadlines,
            "ORIGINAL_OWNER_CLEANUP_UNCONFIRMED",
        )
        if cancelling is not None:
            _save_cancel_report(cancelling, socket_facts, owner)
            return 0
        current = tls.current_generation(kernel, clock)
        if current is None:
            raise NativeControlRefusedError("DURABLE_PAIR_REQUIRED")
        _, info = current
        report: dict[str, object] = {
            "scope": "verified-bound-native-mechanism-only",
            "explicit_none_held": True,
            "original_supervisor_watch": True,
            "owner_cleanup_complete": True,
            "generation": current[0],
            "leaf_sha256": info.sha256,
            "not_after_ns": info.not_after_ns,
            "started_mono_ns": started,
            "terminal_mono_ns": clock.mono_ns(),
            "caps": caps,
            "calendar_not_elapsed": not calendar,
            "production_budgets": _production_budgets(owner),
            "installed_image_accepted": False,
        }
        if calendar:
            if before is None:
                raise NativeControlRefusedError("CALENDAR_OLD_PAIR_REQUIRED")
            report["calendar_before"] = {
                "generation": before[0],
                "sha256": before[1].sha256,
                "ca_sha256": before[1].ca_sha256,
                "not_after_ns": before[1].not_after_ns,
            }
        _write_new(OWNER_REPORT, json.dumps(report, separators=(",", ":")).encode("ascii"), 0o400)
        return 0
    finally:
        actions = tuple(item.close for item in (supervisor, sink) if item is not None)
        close_all(
            (*actions, *(handle.close for handle in reversed(handles)), keys.close), sys.exception()
        )


@dataclass
class OwnedChild:
    child: kernel.Child
    bytes_drained: int = 0
    eof: bool = False

    def drain(self) -> None:
        try:
            raw = os.read(self.child.log_fd, 4096)
        except BlockingIOError:
            return
        self.eof = not raw
        self.bytes_drained += len(raw)
        require(self.bytes_drained <= LOG_LIMIT, "NATIVE_CHILD_LOG_LIMIT")
        # Never emit arbitrary issuer/helper backend output or private material.

    def _wait_terminal(self, *, terminate: bool) -> None:
        descriptor = self.child.pid_fd
        if descriptor is None:
            raise NativeControlRefusedError("ACTUAL_CHILD_PIDFD_REQUIRED")
        terminal = os.waitid(os.P_PIDFD, descriptor, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        require(
            terminal is None or terminal.si_pid == self.child.pid, "ACTUAL_OWNED_CHILD_REQUIRED"
        )
        if terminal is None and terminate:
            signal.pidfd_send_signal(descriptor, signal.SIGTERM)
        deadline = kernel.NativeClock.mono_ns() + 2 * WAIT_NS
        while not select.select([descriptor], [], [], 0)[0]:
            remaining = (deadline - kernel.NativeClock.mono_ns()) / NS
            require(remaining > 0, "NATIVE_CHILD_RETIREMENT_UNCONFIRMED")
            ready, _, _ = select.select(
                [descriptor, *(() if self.eof else (self.child.log_fd,))],
                [],
                [],
                min(remaining, 0.01),
            )
            if self.child.log_fd in ready:
                self.drain()
        result = os.waitid(os.P_PIDFD, descriptor, os.WEXITED)
        require(
            result is not None
            and result.si_pid == self.child.pid
            and result.si_code == os.CLD_EXITED
            and result.si_status == 0,
            "NATIVE_CHILD_TERMINAL_REFUSED",
        )

    def _retire(self, *, terminate: bool) -> None:
        # The outer original RoleChildren still owns a nonterminal/uncertain
        # child and every descendant. Never consume a PID or claim cleanup here
        # if the original graceful watch failed; outer retirement keeps debt.
        primary = sys.exception()
        try:
            self._wait_terminal(terminate=terminate)
        finally:
            actions: tuple[Callable[[], None], ...] = (partial(os.close, self.child.log_fd),)
            if self.child.pid_fd is not None:
                actions += (partial(os.close, self.child.pid_fd),)
            close_all(actions, sys.exception() or primary)

    def close(self) -> None:
        """Intentional stop of a still-running owned issuer/Root watch."""
        self._retire(terminate=True)

    def join(self) -> None:
        """Bounded wait-only completion after the child published its report."""
        self._retire(terminate=False)


def _issuer_event(issuer_pid: int, number: int, observed_mono_ns: int) -> dict[str, int]:
    """Canonical public Python row, including before its eventual JSON encoding."""
    return {"issuer_pid": issuer_pid, "signal": int(number), "observed_mono_ns": observed_mono_ns}


def _issuer_transition(issuer: OwnedChild, number: int) -> dict[str, int]:
    descriptor = issuer.child.pid_fd
    if descriptor is None:
        raise NativeControlRefusedError("ACTUAL_ISSUER_PIDFD_REQUIRED")
    require(number in {signal.SIGSTOP, signal.SIGCONT}, "CLOSED_ISSUER_TRANSITION_REQUIRED")
    terminal = os.waitid(os.P_PIDFD, descriptor, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    require(terminal is None, "ACTUAL_LIVE_ISSUER_CHILD_REQUIRED")
    fdinfo = _proc_bytes(Path(f"/proc/self/fdinfo/{descriptor}"), 65536)
    fields = dict(line.split(b":", 1) for line in fdinfo.splitlines() if b":" in line)
    require(
        fields.get(b"Pid", b"").strip() == str(issuer.child.pid).encode("ascii"),
        "ACTUAL_ISSUER_PIDFD_BINDING_REQUIRED",
    )
    status = _proc_bytes(Path(f"/proc/{issuer.child.pid}/status"), 65536)
    fields = dict(line.split(b":", 1) for line in status.splitlines() if b":" in line)
    require(
        fields.get(b"Uid", b"").split() == [str(SBOX_UID).encode("ascii")] * 4,
        "ACTUAL_ISSUER_UID_REQUIRED",
    )
    signal.pidfd_send_signal(descriptor, number)
    deadline = kernel.NativeClock.mono_ns() + WAIT_NS
    flags = os.WSTOPPED if number == signal.SIGSTOP else os.WCONTINUED
    code = os.CLD_STOPPED if number == signal.SIGSTOP else os.CLD_CONTINUED
    while True:
        require(not select.select([descriptor], [], [], 0)[0], "ISSUER_EXITED_AT_TRANSITION")
        event = os.waitid(os.P_PIDFD, descriptor, flags | os.WNOHANG | os.WNOWAIT)
        if event is not None:
            require(
                event.si_pid == issuer.child.pid
                and event.si_code == code
                and event.si_status == number,
                "ACTUAL_ISSUER_TRANSITION_REFUSED",
            )
            return _issuer_event(issuer.child.pid, number, kernel.NativeClock.mono_ns())
        _sleep_tick(deadline)


def _launch(mode: str, keys: kernel.KeyPayload, metadata: tuple[int, ...] = ()) -> OwnedChild:
    issuer_mode = mode in {"issuer", "issuer-calendar-setup"}
    require(
        mode in {"issuer", "issuer-calendar-setup", "owner", "owner-cancel", "owner-calendar"},
        "CLOSED_NATIVE_MODE_REQUIRED",
    )
    incoming = keys.pipe(uid=SBOX_UID if issuer_mode else 0)
    owned = None
    try:
        command: tuple[str, ...] = (str(PYTHON), "-I", "-B", str(ENTRY), "--" + mode)
        if issuer_mode:
            command = kernel.ServiceSpec("sbox", command, Path("/")).command()
        owned = OwnedChild(
            kernel._fork_exec(
                command, Path("/"), ENV, incoming, track_pidfd=True, metadata=metadata
            )
        )
        closing, incoming = incoming, -1
        kernel._close_spawn_owned([closing])  # Preserve actual live-FD uncertainty before handoff.
        return owned  # noqa: TRY300 -- Transfer only after temporary close succeeds.
    except BaseException:
        if owned is not None:
            close_all((owned.close,), sys.exception())
        raise
    finally:
        if incoming >= 0:
            close_all((partial(os.close, incoming),), sys.exception())


def _initialize_portal_devices() -> None:
    """Use the original portal drop/child owner, with no incoming key or TLS FD."""
    command = kernel.ServiceSpec(
        "portal", (str(PYTHON), "-I", "-B", str(ENTRY), "--portal-init"), Path("/"), (1004,)
    ).command()
    initializer = OwnedChild(kernel._fork_exec(command, Path("/"), ENV, None, track_pidfd=True))
    # Original PIDFD wait/retirement; outer RoleChildren retains uncertainty.
    initializer.join()


def prepare_fixed_data() -> None:
    """Fresh case-owned descendants only; outer original prefixes already held."""
    from cryptography.hazmat.primitives import serialization  # noqa: PLC0415 -- Only admitted Root fixture initializes test SSH key.
    from cryptography.hazmat.primitives.asymmetric import ed25519  # noqa: PLC0415 -- Only admitted Root fixture initializes test SSH key.

    require(not any(OWNER_HOME.iterdir()), "FRESH_HELD_OWNER_HOME_REQUIRED")
    for name, uid in (("run", 0), ("logs", 0), ("state", 1001)):
        path = OWNER_HOME / name
        path.mkdir(mode=0o700)
        descriptor = os.open(path, DIRECTORY)
        try:
            os.fchown(descriptor, uid, uid)
            os.fchmod(descriptor, 0o700)
        finally:
            close_all((partial(os.close, descriptor),), sys.exception())
    # Only declared ephemeral SSH fixture material; no real host key/config read.
    ssh_key = ed25519.Ed25519PrivateKey.generate()
    _write_new(
        OWNER_HOME / "ssh-host-key",
        ssh_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.OpenSSH,
            serialization.NoEncryption(),
        ),
        0o600,
    )
    del ssh_key
    sbweb = Path("/data/root-control/native-default-sbweb")
    sbweb.mkdir(mode=0o700)
    directory = kernel.SafeDirectory(sbweb, 0)
    try:
        private, csr = tls.key_and_csr(directory, _budget())
        del private  # Root owns original0600 key; only its publicCSR goes to1010.
        _write_new(
            Path("/run/trader-sbox/native-default-sbweb.csr.pem"), csr.encode("ascii"), 0o444
        )
    finally:
        close_all((directory.close,), sys.exception())
    # Declared calendar setup: original Root P256/CSR, outside ROOT so the
    # existing cancellation witness still proves absence before its first effect.
    CALENDAR_SEED.mkdir(mode=0o700)
    directory = kernel.SafeDirectory(CALENDAR_SEED, 0)
    try:
        private, csr = tls.key_and_csr(directory, _budget())
        del private
        _write_new(CALENDAR_CSR, csr.encode("ascii"), 0o444)
    finally:
        close_all((directory.close,), sys.exception())


def _publish_calendar_seed(setup: Mapping[str, object], ca: str) -> tuple[str, tls.PairInfo]:
    """Move only this original owned seed's two files; publish by the original Root APIs."""
    budget = _budget()
    seed = kernel.SafeDirectory(CALENDAR_SEED, 0)
    base = directory = None
    try:
        csr = seed.read("csr.pem", tls.CSR_LIMIT, mode=0o400)
        value = setup["leaf"]
        require(csr is not None and type(value) is dict, "ACTUAL_CALENDAR_ROOT_CSR_REQUIRED")
        info = tls.validate_reply(
            cast("dict[str, object]", value),
            cast("bytes", csr).decode("ascii"),
            ca_pem=ca,
            now_ns=budget.clock.wall_ns(),
        )
        require(tls.renewal_due(info, budget.clock.wall_ns()), "ORIGINAL_30DAY_THRESHOLD_REQUIRED")
        base = tls._base(kernel, create=True)
        generation = tls._pending_generation(base, budget)
        directory = tls._directory(kernel, tls.ROOT / generation)
        require(not os.listdir(directory.fd), "FRESH_CALENDAR_GENERATION_REQUIRED")  # noqa: PTH208 -- Metadata of the original held fresh generation FD, not path traversal.
        for name in ("key.pem", "csr.pem"):
            budget.remaining()
            seed.check()
            directory.check()
            os.rename(name, name, src_dir_fd=seed.fd, dst_dir_fd=directory.fd)
        os.fsync(seed.fd)
        os.fsync(directory.fd)
        tls._write_new(
            directory,
            "cert.pem",
            str(cast("dict[str, object]", value)["leaf_pem"]).encode("ascii"),
            mode=0o400,
            budget=budget,
        )
        tls._write_new(directory, "ca.pem", ca.encode("ascii"), mode=0o400, budget=budget)
        bundle, actual = tls._pair(directory, budget.clock)
        del bundle
        require(actual == info, "CALENDAR_PAIR_RECHECK_REQUIRED")
        tls._publish(
            base,
            "generations.json",
            tls._canonical(
                {"format": "trader.portal-tls-generations.v1", "generations": [generation]}
            ),
            mode=0o600,
            budget=budget,
        )
        tls._publish(base, "current.json", tls.pointer_bytes(generation), mode=0o600, budget=budget)
        os.unlink("pending.json", dir_fd=base.fd)
        os.fsync(base.fd)
        return generation, info
    finally:
        close_all(
            tuple(item.close for item in (directory, base, seed) if item is not None),
            sys.exception(),
        )


def _calendar_reloaded(
    ca: str, old_pid: int, old_birth: int, old_leaf: str
) -> tuple[int, int, str]:
    budget = _budget(duration_ns=2 * WAIT_NS)
    while True:
        services = _control({"verb": "status"}, budget=budget)["services"]
        require(type(services) is dict, "SUPERVISOR_SERVICES_TYPE")
        portal = cast("dict[str, object]", services)["portal"]
        require(type(portal) is dict, "SUPERVISOR_PORTAL_TYPE")
        pid = cast("dict[str, object]", portal)["pid"]
        if cast("dict[str, object]", portal)["state"] == "RUNNING" and type(pid) is int:
            try:
                birth = kernel._proc_group_record(pid)[3]
                if (pid, birth) != (old_pid, old_birth):
                    leaf = _handshake(ca, pid, budget=budget)
                    if leaf != old_leaf:
                        return pid, birth, leaf
            except (FileNotFoundError, ProcessLookupError, ConnectionRefusedError):
                pass
        _sleep_tick(budget.deadline_ns)


def _calendar_watch(
    issuer: OwnedChild,
    keys: kernel.KeyPayload,
    children: list[OwnedChild],
    ca: str,
    before: tuple[str, tls.PairInfo],
) -> tuple[OwnedChild, int, str, dict[str, object]]:
    """Original owner cadence/budgets; pausing only the same owned issuer exposes old HTTPS."""
    paused = False
    old_pidfd = -1
    try:
        paused = True
        stopped = _issuer_transition(issuer, signal.SIGSTOP)
        root = _launch("owner-calendar", keys)
        children.append(root)
        old_pid = _running()
        old_pidfd = os.pidfd_open(old_pid)
        old_birth = kernel._proc_group_record(old_pid)[3]
        old_leaf = _ready_handshake(ca, old_pid)
        require(old_leaf == before[1].sha256, "ACTUAL_AGED_HTTPS_LEAF_REQUIRED")
        old_wall = kernel.NativeClock.wall_ns()
        continued = _issuer_transition(issuer, signal.SIGCONT)
        paused = False
        new_pid, new_birth, new_leaf = _calendar_reloaded(ca, old_pid, old_birth, old_leaf)
        require(
            new_leaf != old_leaf and bool(select.select([old_pidfd], [], [], 0)[0]),
            "ORIGINAL_PORTAL_RELOAD_REQUIRED",
        )
        current = tls.current_generation(kernel, _clock())
        require(current is not None, "NATIVE_RENEWED_PAIR_REQUIRED")
        generation, info = cast("tuple[str, tls.PairInfo]", current)
        now = kernel.NativeClock.wall_ns()
        require(
            generation != before[0]
            and info.ca_sha256 == before[1].ca_sha256
            and info.sha256 == new_leaf,
            "SAME_CA_NATIVE_RENEWAL_REQUIRED",
        )
        return (
            root,
            new_pid,
            new_leaf,
            {
                "old_generation": before[0],
                "new_generation": generation,
                "old_leaf_sha256": old_leaf,
                "new_leaf_sha256": new_leaf,
                "old_not_after_ns": before[1].not_after_ns,
                "new_not_after_ns": info.not_after_ns,
                "old_portal_pid": old_pid,
                "new_portal_pid": new_pid,
                "old_portal_start_ticks": old_birth,
                "new_portal_start_ticks": new_birth,
                "old_portal_exited": True,
                "native_before_utc_ns": old_wall,
                "native_after_utc_ns": now,
                "issuer_stop": stopped,
                "issuer_continue": continued,
                "ca_sha256": info.ca_sha256,
            },
        )
    finally:
        actions: list[Callable[[], None]] = []
        if paused:

            def resume() -> None:
                _issuer_transition(issuer, signal.SIGCONT)

            actions.append(resume)
        if old_pidfd >= 0:
            actions.append(partial(os.close, old_pidfd))
        close_all(tuple(actions), sys.exception())


def _finish_reported_child(child: OwnedChild, children: list[OwnedChild]) -> None:
    """A report precedes final cleanup; join its actual natural completion."""
    deadline = kernel.NativeClock.mono_ns() + WAIT_NS
    while not CANCEL_REPORT.exists():
        child.drain()
        _sleep_tick(deadline)
    children.remove(child)
    child.join()


def _cancel_owned_worker(
    issuer: OwnedChild, keys: kernel.KeyPayload, children: list[OwnedChild]
) -> dict[str, object]:
    issuer_pidfd = issuer.child.pid_fd
    if issuer_pidfd is None:
        raise NativeControlRefusedError("ACTUAL_ISSUER_PIDFD_REQUIRED")
    paused = False
    continued: dict[str, int] | None = None
    try:
        paused = True  # Once signal is attempted, uncertain stop also requires actual resume.
        stopped = _issuer_transition(issuer, signal.SIGSTOP)
        cancelled_root = _launch("owner-cancel", keys)
        children.append(cancelled_root)
        _finish_reported_child(cancelled_root, children)
        cancelled = _read_public(CANCEL_REPORT, 0, 0o400)
    finally:
        if paused:
            primary = sys.exception()
            try:
                continued = _issuer_transition(issuer, signal.SIGCONT)
            except BaseException as error:
                if primary is not None:
                    primary.add_note("ACTUAL_ISSUER_RESUME_UNCONFIRMED")
                    raise primary from error
                raise

    if continued is None:
        raise NativeControlRefusedError("ACTUAL_ISSUER_RESUME_REQUIRED")
    return {"control": cancelled, "issuer_stop": stopped, "issuer_continue": continued}


def run_controls(custody: Any) -> dict[str, object]:  # noqa: PLR0915 -- Protected original Root role module, no public runner API.
    """Requires fresh original-owned fixed layout; staging is a separate proposal."""
    custody._role_active(3)  # Same unchanged original180s lifetime.
    caps = _profile_root()  # Before keys, Vault, CSR, workers or filesystem effects.
    basis = (
        image._sbox_program()
    )  # Original installed-source producer/census, never invented basis.
    records = declared_public_records(basis)
    require(not any(Path(name).exists() for name in records), "FRESH_ORIGINAL_METADATA_REQUIRED")
    require(
        not tls.ROOT.exists() and not OWNER_REPORT.exists(), "FRESH_OWNED_DEFAULT_LAYOUT_REQUIRED"
    )
    prepare_fixed_data()
    # Root prefix creation, exact staged Source17 and genuine installed venv/source
    # must already be owned by the original case before this finite helper runs.
    for name, raw in records.items():
        _write_new(Path(name), raw, 0o400)
    metadata: list[int] = []
    children: list[OwnedChild] = []
    keys = kernel.KeyPayload(bytearray(KEY_DATA))
    try:
        for name in HELD_PATHS:
            metadata.append(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC))  # noqa: PERF401 -- Retain each FD before a later open can refuse.
        # The custom finite Supervisor bypasses IMAGE.run_services and its
        # _portal_device_inputs. Initialize through the same native factory once;
        # TLS restarts and the later Graph open this retained custody unchanged.
        _initialize_portal_devices()
        setup_child = _launch("issuer-calendar-setup", keys, tuple(metadata))
        children.append(setup_child)
        setup_child.join()
        children.remove(setup_child)
        setup = _read_public(CALENDAR_SETUP, SBOX_UID, 0o644)
        issuer = _launch("issuer", keys, tuple(metadata))
        children.append(issuer)
        deadline = kernel.NativeClock.mono_ns() + WAIT_NS
        while not ISSUER_REPORT.exists():
            issuer.drain()
            _sleep_tick(deadline)
        initial = _read_public(ISSUER_REPORT, SBOX_UID, 0o644)
        require(
            initial.get("fresh_fixture_setup") is False
            and initial.get("uid") == SBOX_UID
            and initial.get("ca_sha256") == setup.get("ca_sha256"),
            "REAL_REOPENED_CALENDAR_ISSUER_REQUIRED",
        )
        ca, ca_hash = _ready_public_ca()
        cancelled = _cancel_owned_worker(issuer, keys, children)
        before = _publish_calendar_seed(setup, ca)
        root, first_pid, first_leaf, calendar = _calendar_watch(issuer, keys, children, ca, before)
        accepted = _control({"verb": "restart", "service": "portal"})
        require(accepted == {"accepted": True}, "ORIGINAL_RESTART_REFUSED")
        second_pid = _running(first_pid)
        require(
            _ready_handshake(ca, second_pid) == first_leaf,
            "PORTAL_RESTART_MUST_REUSE_RETAINED_PAIR",
        )
        children.remove(root)
        root.close()
        owner_report = _read_public(OWNER_REPORT, 0, 0o400)
        require(
            owner_report.get("owner_cleanup_complete") is True
            and owner_report.get("leaf_sha256") == first_leaf,
            "ORIGINAL_ROOT_WATCH_RETIREMENT_REQUIRED",
        )
        children.remove(issuer)
        issuer.close()
        terminal = _read_public(ISSUER_REPORT, SBOX_UID, 0o644)
        require(
            terminal.get("terminal") is True
            and terminal.get("portal_issuances") == 2
            and terminal.get("ca_sha256") == ca_hash,
            "AUTHENTICATED_SINGLE_ISSUANCE_REQUIRED",
        )
        require(
            terminal.get("ca_generation") == initial.get("ca_generation") == setup["ca_generation"],
            "CALENDAR_MUST_NOT_REGENERATE_CA",
        )
        issuer = _launch("issuer", keys, tuple(metadata))
        children.append(issuer)
        deadline = kernel.NativeClock.mono_ns() + WAIT_NS
        while True:
            issuer.drain()
            try:
                reopened = _read_public(ISSUER_REPORT, SBOX_UID, 0o644)
            except _PublicReportReplacedError:
                _sleep_tick(deadline)
                continue
            if reopened.get("terminal") is False and reopened.get("fresh_fixture_setup") is False:
                break
            _sleep_tick(deadline)
        require(
            _ready_public_ca()[1] == ca_hash and reopened.get("portal_issuances") == 2,
            "RESTART_MUST_AUTHENTICATE_SAME_CA",
        )
        require(
            reopened.get("ca_generation") == setup["ca_generation"],
            "REOPENED_CA_GENERATION_CHANGED",
        )
        children.remove(issuer)
        issuer.close()
        custody._role_active(3)
        return {
            "scope": "verified-bound-native-mechanism-only",
            "caps": caps,
            "actual_issuer_uid": 1010,
            "actual_portal_uid": 1002,
            "retained_ca_restart": True,
            "portal_original_watch_restart": True,
            "actual_https_leaf_sha256": first_leaf,
            "owner": owner_report,
            "production_budgets": owner_report["production_budgets"],
            "installed_image_accepted": False,
            "native_renewal_calendar_accepted": False,
            "native_inflight_cancel_accepted": False,
            "inflight_cancel": cancelled,
            "calendar": {
                **calendar,
                "setup_retired": True,
                "setup_ca_generation": setup["ca_generation"],
                "initial_ca_generation": initial["ca_generation"],
                "terminal_ca_generation": terminal["ca_generation"],
                "reopened_ca_generation": reopened["ca_generation"],
                "setup_native_utc_ns": setup["native_utc_ns"],
                "setup_clock": "declared-preaged-data",
                "runtime_clock": "native",
                "urgent": terminal["urgent_calendar"],
                "issuer_reopened_same_ca": reopened["ca_sha256"] == ca_hash,
            },
        }
    finally:
        close_all(
            (
                *(child.close for child in reversed(children)),
                *(partial(os.close, fd) for fd in metadata),
                keys.close,
            ),
            sys.exception(),
        )
