# ruff: noqa: INP001 -- Existing standalone IMAGE build namespace.
"""FN18 native enosys profile build DATA; no IMAGE activation or profile widening.

The original image-build owner supplies two absolute deadlines and cancellation.
This process-only builder owns each native utility, its pipes and validation file
until physical retirement. Unknown retirement retains that owner and blocks birth.
The returned bytes need the original IMAGE publisher and same-architecture tests.

enosys creates raw BPF; setpriv asks the kernel to validate/load it. This module
has no BPF assembler/interpreter or fallback. It never installs a syscall filter
in its own process. svc/ai share the original deny policy; no extra AI restriction
or a claim that every namespace/compat-ABI path is blocked is introduced.
"""

from __future__ import annotations

import hashlib
import json
import os
import selectors
import struct
import subprocess
import tempfile
from dataclasses import dataclass
from typing import IO, TYPE_CHECKING, Final, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

# Linux UAPI BPF_MAXINSNS and the native sock_filter ABI; no instruction decoding.
MAX_BPF_INSTRUCTIONS: Final = 4096
INSTRUCTION_BYTES: Final = struct.calcsize("=HBBI")
OUTPUT_LIMIT: Final = MAX_BPF_INSTRUCTIONS * INSTRUCTION_BYTES
_READ_BYTES: Final = 4096
_TABLE_FIELDS: Final = 2
_NS: Final = 1_000_000_000
_ARCHITECTURES: Final = frozenset({"aarch64", "x86_64"})
_ENV: Final = {"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C"}

# P17 PLAN1321 / approved FN18-b: every reported closed alternative is blocked.
# A required group without a native name fails; arbitrary unknown names never
# disappear from a requested policy. The manifest records unavailable variants.
SYSCALL_GROUPS: Final = (
    ("namespace_unshare", ("unshare",)),
    ("namespace_setns", ("setns",)),
    ("mount", ("mount",)),
    ("unmount", ("umount2", "umount")),
    ("pivot_root", ("pivot_root",)),
    ("mount_open_tree", ("open_tree",)),
    ("mount_move", ("move_mount",)),
    ("mount_fsopen", ("fsopen",)),
    ("mount_fsconfig", ("fsconfig",)),
    ("mount_fsmount", ("fsmount",)),
    ("mount_fspick", ("fspick",)),
    ("mount_attributes", ("mount_setattr",)),
    ("bpf", ("bpf",)),
    ("performance_events", ("perf_event_open",)),
    ("userfaultfd", ("userfaultfd",)),
    ("io_uring_setup", ("io_uring_setup",)),
    ("io_uring_enter", ("io_uring_enter",)),
    ("io_uring_register", ("io_uring_register",)),
    ("key_add", ("add_key",)),
    ("key_request", ("request_key",)),
    ("key_control", ("keyctl",)),
    ("ptrace", ("ptrace",)),
    ("process_memory_read", ("process_vm_readv",)),
    ("process_memory_write", ("process_vm_writev",)),
    ("kexec", ("kexec_load",)),
    ("kexec_file", ("kexec_file_load",)),
    ("module_init", ("init_module",)),
    ("module_finit", ("finit_module",)),
    ("module_delete", ("delete_module",)),
    ("open_by_handle", ("open_by_handle_at",)),
    ("swap_on", ("swapon",)),
    ("swap_off", ("swapoff",)),
    ("reboot", ("reboot",)),
    ("accounting", ("acct",)),
    ("quota_control", ("quotactl",)),
    ("quota_control_fd", ("quotactl_fd",)),
    ("kernel_log", ("syslog",)),
    ("chroot", ("chroot",)),
    ("wall_clock", ("settimeofday", "stime")),
    ("clock_set", ("clock_settime", "clock_settime64")),
    ("clock_adjust", ("adjtimex",)),
    ("clock_adjust_by_id", ("clock_adjtime", "clock_adjtime64")),
)


class BuildError(ValueError):
    """A fixed refusal with at most a known policy-family label."""

    def __init__(self, code: str, family: str = "") -> None:
        self.code, self.family = code, family
        super().__init__("SECCOMP_" + code + (":" + family if family else ""))


class Clock(Protocol):
    def mono_ns(self) -> int: ...


@dataclass
class _Budget:
    clock: Clock
    operation: int
    retirement: int
    cancelled: Callable[[], bool]
    previous: int

    def remaining(self, *, retirement: bool = False) -> float:
        now = self.clock.mono_ns()
        if type(now) is not int or now < self.previous:
            raise BuildError("BUDGET")
        self.previous = now
        deadline = self.retirement if retirement else self.operation
        if now >= deadline:
            raise BuildError("RETIREMENT_PENDING" if retirement else "BUDGET")
        if not retirement and self.cancelled():
            raise BuildError("CANCELLED")
        return (deadline - now) / _NS


@dataclass(frozen=True, slots=True)
class NativeProfiles:
    """Public native build artifacts, not installed/qualified IMAGE readiness."""

    architecture: str
    syscalls: tuple[tuple[str, int], ...]
    absent_alternatives: tuple[str, ...]
    files: tuple[tuple[str, bytes], ...]

    def manifest_bytes(self) -> bytes:
        record = {
            "format": "trader.seccomp-profiles.v1",
            "architecture": self.architecture,
            "syscalls": [list(row) for row in self.syscalls],
            "absent_alternatives": list(self.absent_alternatives),
            "files": {
                name: {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
                for name, raw in self.files
            },
            "scope": "native ABI; clone namespace flags and compat ABI remain native proof",
        }
        return (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


class _Command:
    """One actual Popen and all its owned resources, retained if retirement is unknown."""

    def __init__(self, extra: IO[bytes] | None = None) -> None:
        self.process: subprocess.Popen[bytes] | None = None
        self.selector: selectors.BaseSelector | None = None
        self.pidfd: int | None = None
        self.pidfd_close_unknown = False
        self.extra = extra

    def start(self, argv: Sequence[str], budget: _Budget) -> None:
        budget.remaining()
        inherited = () if self.extra is None else (self.extra.fileno(),)
        try:
            self.process = subprocess.Popen(  # noqa: S603 -- Only the two caller-selected native build utilities; no shell.
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=_ENV,
                close_fds=True,
                pass_fds=inherited,
                start_new_session=True,
            )
        except FileNotFoundError:
            raise BuildError("TOOL_UNAVAILABLE") from None
        except OSError:
            raise BuildError("CHILD_IO") from None

    def collect(self, budget: _Budget) -> bytes:
        process = self.process
        if process is None or process.stdout is None or process.stderr is None:
            raise BuildError("CHILD_IO")
        self.selector = selectors.DefaultSelector()
        self.pidfd = os.pidfd_open(process.pid, 0)
        streams = {"out": bytearray(), "err": bytearray()}
        for label, pipe in (("out", process.stdout), ("err", process.stderr)):
            os.set_blocking(pipe.fileno(), False)
            self.selector.register(pipe, selectors.EVENT_READ, label)
        self.selector.register(self.pidfd, selectors.EVENT_READ, "exit")
        open_streams = set(streams)
        while open_streams or process.poll() is None:
            events = self.selector.select(budget.remaining())
            for key, _event in events:
                if key.data == "exit":
                    self.selector.unregister(key.fileobj)
                    process.poll()
                    continue
                label = str(key.data)
                data = os.read(key.fd, min(_READ_BYTES, OUTPUT_LIMIT + 1 - len(streams[label])))
                if not data:
                    self.selector.unregister(key.fileobj)
                    open_streams.remove(label)
                    continue
                streams[label].extend(data)
                if len(streams[label]) > OUTPUT_LIMIT:
                    raise BuildError("OUTPUT_LIMIT")
        budget.remaining()
        if process.returncode != 0 or streams["err"]:
            raise BuildError("TOOL_FAILED")
        return bytes(streams["out"])

    def _finish_child(self, budget: _Budget) -> None:
        process = self.process
        if process is not None and process.poll() is None:
            budget.remaining(retirement=True)
            try:
                process.kill()
                process.wait(timeout=budget.remaining(retirement=True))
            except (subprocess.TimeoutExpired, OSError):
                raise BuildError("RETIREMENT_PENDING") from None

    def _close_selector(self) -> None:
        if self.selector is not None:
            self.selector.close()
            self.selector = None

    def _close_pidfd(self) -> None:
        if self.pidfd_close_unknown:
            raise BuildError("RETIREMENT_PENDING")
        if self.pidfd is not None:
            try:
                os.close(self.pidfd)
            except OSError:
                # An uncertain numeric FD may already have retired and been
                # reused. Preserve this debt; never retry its numeric close.
                self.pidfd_close_unknown = True
                raise
            else:
                self.pidfd = None

    def _close_pipes(self) -> None:
        process = self.process
        pipes = () if process is None else (process.stdout, process.stderr)
        failed = False
        for pipe in (*pipes, self.extra):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    failed = True
        if failed:
            raise BuildError("RETIREMENT_PENDING")
        self.extra = None

    def retire(self, budget: _Budget) -> None:
        self._finish_child(budget)
        # No pipe/file closes while the original process may still use them.
        # Every independent close is attempted; debt retains its actual owner.
        failure: BaseException | None = None
        for action in (self._close_selector, self._close_pidfd, self._close_pipes):
            try:
                action()
            except (OSError, BuildError):
                if failure is None:
                    failure = BuildError("RETIREMENT_PENDING")
        if failure is not None:
            raise failure
        self.process = None


def _native_table(raw: bytes) -> dict[str, int]:
    try:
        lines = raw.decode("ascii").splitlines()
        if not lines:
            raise BuildError("NATIVE_TABLE")
        result: dict[str, int] = {}
        for line in lines:
            fields = line.split()
            if len(fields) != _TABLE_FIELDS or not fields[0].isdigit():
                raise BuildError("NATIVE_TABLE")
            number, name = fields
            if (
                not name
                or name[0] not in "_abcdefghijklmnopqrstuvwxyz"
                or any(char not in "_abcdefghijklmnopqrstuvwxyz0123456789" for char in name)
            ):
                raise BuildError("NATIVE_TABLE")
            if name in result:
                raise BuildError("NATIVE_TABLE")
            result[name] = int(number)
    except (UnicodeError, ValueError):
        raise BuildError("NATIVE_TABLE") from None
    return result


def _selection(table: dict[str, int]) -> tuple[tuple[tuple[str, int], ...], tuple[str, ...]]:
    selected: dict[str, int] = {}
    absent: list[str] = []
    for family, alternatives in SYSCALL_GROUPS:
        present = tuple(name for name in alternatives if name in table)
        if not present:
            raise BuildError("SYSCALL_UNAVAILABLE", family)
        selected.update((name, table[name]) for name in present)
        absent.extend(name for name in alternatives if name not in table)
    return tuple(sorted(selected.items())), tuple(sorted(absent))


class NativeProfileBuilder:
    """A single original build-job owner; no production wait or deadline defaults.

    The build owner keeps this instance until retire succeeds. A failed retire
    retains the actual Popen/pipes/temporary file and prevents another birth.
    retire never accepts a new cleanup deadline.
    """

    def __init__(
        self,
        enosys: Path,
        setpriv: Path,
        clock: Clock,
        cancelled: Callable[[], bool],
    ) -> None:
        self._enosys, self._setpriv = enosys, setpriv
        self._clock, self._cancelled = clock, cancelled
        self._command: _Command | None = None
        self._budget: _Budget | None = None
        self._temporary: IO[bytes] | None = None
        self._closed = False

    def retire(self) -> None:
        if self._command is not None:
            if self._budget is None:
                raise BuildError("RETIREMENT_PENDING")
            self._command.retire(self._budget)
            self._command = None
        if self._temporary is not None:
            self._temporary.close()
            self._temporary = None

    def close(self) -> None:
        self._closed = True
        self.retire()

    def _run(self, argv: Sequence[str], *, extra: IO[bytes] | None = None) -> bytes:
        if self._command is not None or self._budget is None:
            raise BuildError("RETIREMENT_PENDING")
        command = _Command(extra)
        self._command = command  # Retain the owner before any child/resource birth.
        if extra is not None:
            self._temporary = None  # This command now owns the prepared validation file.
        try:
            command.start(argv, self._budget)
            result = command.collect(self._budget)
        except BaseException as primary:
            try:
                self.retire()
            except BaseException as cleanup:
                raise primary from cleanup
            raise
        else:
            self.retire()
            return result

    def _validation_file(self, raw: bytes) -> IO[bytes]:
        temporary = tempfile.TemporaryFile(mode="w+b")  # noqa: SIM115 -- The command owner must retain it across unknown physical retirement.
        self._temporary = temporary
        if temporary.write(raw) != len(raw):
            raise BuildError("CHILD_IO")
        temporary.flush()
        temporary.seek(0)
        return temporary

    def build(
        self,
        *,
        operation_deadline_ns: int | None,
        retirement_deadline_ns: int | None,
    ) -> NativeProfiles:
        if self._closed:
            raise BuildError("CLOSED")
        # An old pending command keeps its old cleanup deadline, never these inputs.
        self.retire()
        now = self._clock.mono_ns()
        if (
            type(now) is not int
            or now < 0
            or type(operation_deadline_ns) is not int
            or type(retirement_deadline_ns) is not int
            or not now < operation_deadline_ns < retirement_deadline_ns
        ):
            raise BuildError("BUDGET")
        self._budget = _Budget(
            self._clock, operation_deadline_ns, retirement_deadline_ns, self._cancelled, now
        )
        self._budget.remaining()
        for tool in (self._enosys, self._setpriv):
            if not tool.is_absolute() or not tool.is_file() or not os.access(tool, os.X_OK):
                raise BuildError("TOOL_UNAVAILABLE")
        self._budget.remaining()
        architecture = os.uname().machine
        if architecture not in _ARCHITECTURES:
            raise BuildError("ARCHITECTURE")
        table = _native_table(self._run((str(self._enosys), "--list")))
        selected, absent = _selection(table)
        argv = [str(self._enosys)]
        for name, _number in selected:
            argv.extend(("--syscall", name + ":ENOSYS"))
        argv.append("--dump")
        raw = self._run(argv)
        if not raw or len(raw) > OUTPUT_LIMIT or len(raw) % INSTRUCTION_BYTES:
            raise BuildError("BYTECODE")
        self._budget.remaining()
        try:
            temporary = self._validation_file(raw)
            self._budget.remaining()
            self._run(
                (
                    str(self._setpriv),
                    "--no-new-privs",
                    "--seccomp-filter",
                    f"/proc/self/fd/{temporary.fileno()}",
                    "/bin/true",
                ),
                extra=temporary,
            )
        except BaseException as primary:
            try:
                self.retire()
            except BaseException as cleanup:
                raise primary from cleanup
            raise
        self._budget.remaining()
        return NativeProfiles(
            architecture,
            selected,
            absent,
            tuple((f"{profile}-{architecture}.bpf", raw) for profile in ("svc", "ai")),
        )
