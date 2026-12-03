# Existing deploy/router files are standalone IMAGE tools.
# ruff: noqa: INP001
"""Standalone Linux L9 process supervisor kernel; IMAGE integration stays separate.

Only stdlib is imported. The caller supplies image-owned service declarations,
directories, build time, group IDs and the explicit watchdog polling interval.
L10 release discovery and L8 registry delivery are not invented here. No CLI
activates releases, grants trading authority or replaces the retained PID 1.

Key payloads are opaque FIFO bytes matching L6 transport. Only Core authenticates
them. Wiping owned buffers cannot erase interpreter temporaries or kernel memory.
"""

from __future__ import annotations

import base64
import ctypes
import errno
import fcntl
import json
import math
import os
import random
import re
import resource
import select
import selectors
import signal
import socket
import stat
import struct
import sys
import time
from collections import deque
from contextlib import suppress
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, TextIO

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from types import FrameType

    from deploy.router.portal_tls import Owner as PortalTlsOwner

NS: Final = 1_000_000_000
MINUTE: Final = 60
HOUR: Final = 60 * MINUTE
BACKOFF_MAX: Final = 300
RESET_AFTER: Final = 10 * MINUTE
CRASH_LIMIT: Final = 10
CRASH_RETRY: Final = 15 * MINUTE
CONFIG_RETRY: Final = 5 * MINUTE
EXIT_CONFIG: Final = 78
WATCHDOG_AGE: Final = 60
CLOCK_STABLE: Final = 30
CLOCK_TIMEOUT: Final = 10 * MINUTE
# Sampling tolerance is an engineering bound, not a new registry default.
CLOCK_OFFSET_TOLERANCE_NS: Final = NS
APPLICATION_GRACE: Final = 25
SSH_GRACE: Final = 3
STATUS_INTERVAL: Final = 5
LOG_BYTES: Final = 16 * 1024 * 1024
LOG_COPIES: Final = 8
STDOUT_LINES: Final = 20
KEY_LIMIT: Final = 1024
LINE_LIMIT: Final = 8192
CONTROL_LIMIT: Final = 1024
READ_BYTES: Final = 65536
CORE_UID: Final = 1001
PORTAL_UID: Final = 1002
DEPLOY_UID: Final = 1003
# IMAGE allocation: distinct from core/portal/deploy, privileged groups 1004/1005,
# provider 110x, attestd1120 and runner113x. Installation must create/verify it.
LAB_UID: Final = 1006
# Separate IMAGE group allocation, never inferred from a requested process UID.
LAB_GID: Final = 1006
MODEL_INPUT_FD: Final = 8
MODEL_OUTPUT_FD: Final = 9
MODEL_IO_COUNT: Final = 2
MODEL_UID_FIELDS: Final = 4
KEY_FD: Final = 3
HELPER_READY_FD: Final = 4
SBOX_METADATA_FDS: Final = (4, 5, 6)
"""SI9 ordinary sbox start (supplement 1c5aa56b C3): read-only Root metadata slots INIT_INTENT,
pins.json and INIT_BASIS beside the sole key FD3; never a key, never with a readiness pipe."""
PRIVATE_READ_FD: Final = 7
"""SI9 ADV-12 private read (ROOT_SI9_KEY_OWNER_ABI_ACK Q3): one caller-held O_RDONLY regular
file without any write permission bit, kept ALONE on slot 7 of a fixed IMAGE child (the bench
DERIVE); never beside the key FD3, a readiness pipe or the metadata slots 4/5/6."""
HELPER_READY_MARKER: Final = b"brain-helper-ready-v1\n"
_HELPER_ENDPOINT: Final = Path("/run/brain/helper.sock")
_HELPER_CLEANUP_MAX_MS: Final = 300_000
_HELPER_RUN_MODE: Final = 0o711
_HELPER_SOCKET_MODE: Final = 0o660
_CHILD_READY_COUNT: Final = 4
_CHILD_FAILURE: Final = 127
_PR_SET_DUMPABLE: Final = 4
_PR_SET_CHILD_SUBREAPER: Final = 36
_PR_SET_NO_NEW_PRIVS: Final = 38
_PR_GET_NO_NEW_PRIVS: Final = 39
_SAFE_FD: Final = 10
# IMAGE identities are literals, never supplied by a release or a socket peer.
# Brain AMENDMENT6 separates untrusted runner code from the official CLI uid.
BRAINRUN_GID: Final = 1110
ATTESTD_UID: Final = 1120
PROVIDER_UIDS: Final = {
    "claude_cli": 1101,
    "agy_cli": 1102,
    "codex_cli": 1103,
    "grok_cli": 1104,
    "copilot_cli": 1105,
    "kimi_cli": 1106,
    "vibe_cli": 1107,
    "ollama": 1109,
}
# The removed account's 1108/1138 remain unused (brain_catalog.UID_OF).
PROVIDERS: Final = tuple(PROVIDER_UIDS)
_RUNNER_UIDS: Final = {f"runner@{provider}": uid + 30 for provider, uid in PROVIDER_UIDS.items()}
_BRAIN_SSH_ARGV: Final = ("/usr/sbin/sshd", "-D", "-e", "-o", "AllowUsers=deploy")
_BRAIN_HELPER_ARGV: Final = (
    "/usr/local/bin/python3",
    "-I",
    "-B",
    "/usr/local/lib/trader-vps/brain_spawn_helper.py",
    "--serve",
    "--trusted-release",
)
_BRAIN_RUNNER_FLAGS: Final = (
    "--core-frame-timeout-ms",
    "--attest-exchange-timeout-ms",
    "--cancel-timeout-ms",
    "--control-queue-size",
    "--observation-max-age-ms",
)
_BRAIN_SLOT: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_BRAIN_DEFAULT_NPROC: Final = 512
_BRAIN_PRIVILEGED_NPROC: Final = 128
_BRAIN_PREFIX_SERVICES: Final = 3
_BRAIN_ATTEST_ENDPOINT: Final = Path("/run/brain/attestd.sock")
_UIDS: Final = {
    "sshd": 0,
    "core": CORE_UID,
    "sbox": 1010,
    "portal": PORTAL_UID,
    "lab": LAB_UID,
    "brain-helper": 0,
    "attestd": ATTESTD_UID,
    **_RUNNER_UIDS,
}
_ENV: Final = {
    "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    "LANG": "C.UTF-8",
    "TZ": "UTC",
    "PYTHONUTF8": "1",
}
_Name = str
_KEY_TEXT: Final = re.compile(r"tvk1\.[A-Za-z0-9_.-]+")
_CONTROL: Final = re.compile(r"[\x00-\x1f\x7f-\x9f]")


class SupervisorError(ValueError):
    """Closed refusal; foreign text and payloads never become diagnostics."""


class InstallationPendingError(SupervisorError):
    """No current installation admission, while ordinary SSH/cleanup still runs."""


class Clock(Protocol):
    def wall_ns(self) -> int: ...
    def mono_ns(self) -> int: ...


class NativeClock:
    """Explicit IMAGE clock boundary; this standalone file cannot import trader_domain."""

    @staticmethod
    def wall_ns() -> int:
        return time.time_ns()  # noqa: TID251 -- Explicit standalone IMAGE clock boundary.

    @staticmethod
    def mono_ns() -> int:
        return time.monotonic_ns()  # noqa: TID251 -- Explicit standalone IMAGE clock boundary.


class State(StrEnum):
    WAITING = "WAITING"
    RUNNING = "RUNNING"
    BACKOFF = "BACKOFF"
    CONFIGURATION = "CONFIGURATION"
    CRASH_LOOP = "CRASH_LOOP"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"


@dataclass(slots=True)
class RestartPolicy:
    """Crash history excludes configuration exits; exit78 always retries after five minutes."""

    failures: int = 0
    crashes: deque[int] = field(default_factory=deque)

    def exited(self, started: int, now: int, code: int, jitter: float) -> tuple[State, int]:
        if now < started or not math.isfinite(jitter) or not 0 <= jitter <= 1:
            raise SupervisorError("restart timing refused")
        if now - started >= RESET_AFTER * NS:
            self.failures = 0
        while self.crashes and now - self.crashes[0] >= HOUR * NS:
            self.crashes.popleft()
        if code == EXIT_CONFIG:
            return State.CONFIGURATION, now + CONFIG_RETRY * NS
        self.crashes.append(now)
        self.failures += 1
        if len(self.crashes) > CRASH_LIMIT:
            return State.CRASH_LOOP, now + CRASH_RETRY * NS
        base = min(BACKOFF_MAX, 2 ** min(self.failures - 1, CRASH_LIMIT))
        delay = max(1.0, base * (1 + jitter) / 2)
        return State.BACKOFF, now + int(delay * NS)


@dataclass(slots=True)
class ClockGate:
    """A backwards step resets stability; a timeout is visibly flagged."""

    floor_ns: int
    began_ns: int
    stable_since: int | None = None
    offset_ns: int | None = None
    last_wall: int | None = None
    last_mono: int | None = None
    timed_out: bool = False

    def ready(self, wall: int, mono: int) -> bool:
        if mono < self.began_ns or (self.last_mono is not None and mono < self.last_mono):
            raise SupervisorError("monotonic regression refused")
        offset = wall - mono
        regressed = self.last_wall is not None and wall < self.last_wall
        unstable = (
            self.offset_ns is None
            or abs(offset - self.offset_ns) > CLOCK_OFFSET_TOLERANCE_NS
            or regressed
        )
        if unstable or wall < self.floor_ns or self.stable_since is None:
            self.stable_since = mono if wall >= self.floor_ns else None
            self.offset_ns = offset
        self.last_wall, self.last_mono = wall, mono
        stable = (
            self.stable_since is not None
            and wall >= self.floor_ns
            and mono - self.stable_since >= CLOCK_STABLE * NS
        )
        if stable:
            return True
        if mono - self.began_ns >= CLOCK_TIMEOUT * NS:
            self.timed_out = True
            return True
        return False


LAB_JOB_SLOTS: Final = (8, 9, 10, 11)
LAB_JOB_INPUT_COUNT: Final = 2
"""Fixed Lab job, recipe, result and stderr slots; no role chooses these from DATA."""


@dataclass(frozen=True, slots=True)
class LabLimits:
    """Required IMAGE job resources, supplied explicitly and never inferred from job DATA."""

    address_space_bytes: int
    cpu_seconds: int
    open_files: int
    file_size_bytes: int
    processes: int

    def __post_init__(self) -> None:
        if (
            any(
                type(value) is not int or value <= 0
                for value in (
                    self.address_space_bytes,
                    self.cpu_seconds,
                    self.open_files,
                    self.processes,
                )
            )
            or type(self.file_size_bytes) is not int
            or self.file_size_bytes < 0
        ):
            raise SupervisorError("Lab resource limits refused")
        if self.open_files < LAB_JOB_SLOTS[-1] + 1:
            raise SupervisorError("Lab descriptor limit cannot hold the fixed job slots")


@dataclass(frozen=True, slots=True)
class ServiceSpec:
    """Trusted IMAGE declaration, never an inferred manifest or socket command."""

    name: _Name
    argv: tuple[str, ...]
    cwd: Path
    supplementary_groups: tuple[int, ...] = ()
    nproc: int = 512
    listener_fd: int | None = None
    model_io_fds: tuple[int, int] | None = None
    lab_job_fds: tuple[int, int, int, int] | None = None
    lab_limits: LabLimits | None = None
    lab_sandbox: Callable[[], None] | None = None
    event_archive_root: Path | None = None

    def __post_init__(self) -> None:
        if self.name not in _UIDS or not self.argv or not Path(self.argv[0]).is_absolute():
            raise SupervisorError("service declaration refused")
        if not self.cwd.is_absolute() or any(
            type(word) is not str or not word or "\x00" in word for word in self.argv
        ):
            raise SupervisorError("service arguments refused")
        if type(self.nproc) is not int or self.nproc <= 0:
            raise SupervisorError("service limits refused")
        if len(set(self.supplementary_groups)) != len(self.supplementary_groups) or any(
            type(group) is not int or group < 0 for group in self.supplementary_groups
        ):
            raise SupervisorError("service groups refused")
        if self.name == "sbox" and self.supplementary_groups:
            raise SupervisorError("sbox groups refused")
        if self.name == "sshd" and self.supplementary_groups:
            raise SupervisorError("sshd groups refused")
        if self.name == "brain-helper" and self.supplementary_groups:
            raise SupervisorError("helper groups refused")
        if self.name in _RUNNER_UIDS and self.supplementary_groups != (BRAINRUN_GID,):
            raise SupervisorError("runner groups refused")
        if self.name == "attestd" and self.supplementary_groups != (BRAINRUN_GID,):
            raise SupervisorError("attestd groups refused")
        if self.listener_fd is not None and (
            self.name != "attestd" or type(self.listener_fd) is not int or self.listener_fd < KEY_FD
        ):
            raise SupervisorError("service listener refused")
        _model_service_fields(self)
        self._lab_fields()

    def _lab_fields(self) -> None:
        _lab_event_archive_path(self.event_archive_root)
        if self.event_archive_root is not None and (
            self.name != "lab" or self.lab_job_fds is None or self.model_io_fds is not None
        ):
            raise SupervisorError("event archive belongs only to the actual BACKTEST job channel")
        model = self.name == "lab" and self.model_io_fds is not None
        channel = self.lab_job_fds is not None or model
        if channel and not callable(self.lab_sandbox):
            raise SupervisorError("trusted Lab syscall callable required")
        if self.lab_sandbox is not None and (self.name != "lab" or not channel):
            raise SupervisorError("Lab syscall policy requires its actual owned channel")
        if model:
            _lab_model_io(self.model_io_fds)
        if self.lab_limits is not None and (
            self.name != "lab" or self.nproc != self.lab_limits.processes
        ):
            raise SupervisorError("Lab limits require the same Lab process bound")
        if self.lab_job_fds is not None:
            if (
                self.name != "lab"
                or self.model_io_fds is not None
                or self.listener_fd is not None
                or self.lab_limits is None
            ):
                raise SupervisorError("Lab job service descriptors or limits refused")
            _lab_job_io(self.lab_job_fds)

    def environment(self) -> dict[str, str]:
        if self.name in _RUNNER_UIDS:
            home = "/home/brn/" + self.name.partition("@")[2].removesuffix("_cli")
        elif self.name in {"sshd", "brain-helper", "sbox"}:
            home = "/"
        else:
            home = f"/home/{self.name}"
        environment = _ENV | {"HOME": home}
        if self.name == "lab":
            environment |= {
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
                "HF_HUB_DISABLE_TELEMETRY": "1",
            }
        if (
            self.name == "lab"
            and self.lab_job_fds is not None
            and self.event_archive_root is not None
        ):
            environment["TRADER_LAB_EVENT_ARCHIVE_ROOT"] = str(self.event_archive_root)
        return environment

    def command(self) -> tuple[str, ...]:
        if self.name == "sshd":
            return self.argv
        if self.name == "brain-helper":
            return ("/usr/bin/prlimit", "--core=0", f"--nproc={self.nproc}", "--", *self.argv)
        groups = (
            (f"--groups={','.join(str(group) for group in self.supplementary_groups)}",)
            if self.supplementary_groups
            else ("--clear-groups",)
        )
        uid = _UIDS[self.name]
        gid = LAB_GID if self.name == "lab" else uid
        limits = self.lab_limits
        job_limits = (
            ()
            if limits is None
            else (
                f"--as={limits.address_space_bytes}",
                f"--cpu={limits.cpu_seconds}",
                f"--nofile={limits.open_files}",
                f"--fsize={limits.file_size_bytes}",
            )
        )
        return (
            "/usr/bin/setpriv",
            f"--reuid={uid}",
            f"--regid={gid}",
            *groups,
            "--no-new-privs",
            "--bounding-set=-all",
            "--inh-caps=-all",
            "--ambient-caps=-all",
            "--",
            "/usr/bin/prlimit",
            "--core=0",
            f"--nproc={self.nproc}",
            *job_limits,
            "--",
            *self.argv,
        )


def core_service(release: Path, bootstrap: Path, groups: tuple[int, ...]) -> ServiceSpec:
    """Use the actual guarded L8 entry; release selection belongs to the future caller."""
    return ServiceSpec(
        "core",
        (
            str(release / "venv/bin/python"),
            "-I",
            "-B",
            "-m",
            "trader.sys.service",
            "--bootstrap",
            str(bootstrap),
            "--vault-key-fd",
            str(KEY_FD),
        ),
        release,
        groups,
    )


class KeyPayload:
    """Opaque FIFO custody; each Core launch gets a new owned pipe, never repr material."""

    def __init__(self, payload: bytearray) -> None:
        if len(payload) >= KEY_LIMIT:
            payload[:] = bytes(len(payload))
            raise SupervisorError("key payload limit refused")
        self._payload = payload
        self._closed = False

    @classmethod
    def take_fifo(cls, descriptor: int) -> KeyPayload:
        payload = bytearray()
        try:
            if not stat.S_ISFIFO(os.fstat(descriptor).st_mode):
                raise SupervisorError("key input is not a FIFO")  # noqa: TRY301 -- Owned fd cleanup.
            while len(payload) < KEY_LIMIT:
                part = os.read(descriptor, KEY_LIMIT - len(payload))
                if not part:
                    break
                payload.extend(part)
                del part
            return cls(payload)
        except BaseException:
            payload[:] = bytes(len(payload))
            raise
        finally:
            os.close(descriptor)

    def pipe(self, *, uid: int) -> int:
        if self._closed:
            raise SupervisorError("key custody closed")
        reader, writer = os.pipe2(os.O_CLOEXEC)
        try:
            os.fchown(reader, uid, uid)
            os.fchmod(reader, 0o600)
            view = memoryview(self._payload)
            while view:
                count = os.write(writer, view)
                if count <= 0:
                    raise SupervisorError("key pipe write refused")  # noqa: TRY301 -- Owned pipe cleanup.
                view = view[count:]
        except BaseException:
            os.close(reader)
            raise
        finally:
            os.close(writer)
        return reader

    def patterns(self) -> tuple[str, ...]:
        variants: set[str] = set()
        if self._payload:
            variants.update(
                (
                    self._payload.hex(),
                    self._payload.hex().upper(),
                    base64.b64encode(self._payload).decode("ascii"),
                    base64.urlsafe_b64encode(self._payload).decode("ascii"),
                )
            )
        for line in self._payload.splitlines():
            value = line.partition(b"=")[2]
            if value:
                variants.add(value.decode("ascii", errors="replace"))
            pieces = value.split(b".")
            if len(pieces) > 1:
                with suppress(ValueError):
                    raw = base64.urlsafe_b64decode(pieces[1] + b"=" * (-len(pieces[1]) % 4))
                    variants.update(
                        (
                            raw.hex(),
                            raw.hex().upper(),
                            base64.b64encode(raw).decode("ascii"),
                            base64.urlsafe_b64encode(raw).decode("ascii"),
                            raw.decode("utf-8", errors="replace"),
                        )
                    )
        variants.update(value.rstrip("=") for value in tuple(variants))
        return tuple(sorted((value for value in variants if value), key=len, reverse=True))

    def byte_patterns(self) -> tuple[bytes, ...]:
        variants = {value.encode("utf-8") for value in self.patterns()}
        if self._payload:
            variants.add(bytes(self._payload))
        for line in self._payload.splitlines():
            pieces = line.partition(b"=")[2].split(b".")
            if len(pieces) > 1:
                with suppress(ValueError):
                    raw = base64.urlsafe_b64decode(pieces[1] + b"=" * (-len(pieces[1]) % 4))
                    if raw:
                        variants.add(raw)
        return tuple(sorted(variants, key=len, reverse=True))

    def close(self) -> None:
        self._payload[:] = bytes(len(self._payload))
        self._payload.clear()
        self._closed = True

    def __repr__(self) -> str:
        return "<KeyPayload>"


class SafeDirectory:
    """Held no-follow directory; no creation or repair of IMAGE-owned paths."""

    def __init__(self, path: Path, uid: int) -> None:
        self.path, self.uid = path, uid
        if path.resolve(strict=True) != path:
            raise SupervisorError("directory must be canonical")
        self.fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            info = os.fstat(self.fd)
            if info.st_uid != uid or info.st_mode & 0o022:
                raise SupervisorError("directory ownership refused")  # noqa: TRY301 -- Held fd cleanup.
            self.identity = info.st_dev, info.st_ino
            self._sequence = 0
        except BaseException:
            os.close(self.fd)
            raise

    def check(self) -> None:
        info, held = self.path.lstat(), os.fstat(self.fd)
        if (
            (info.st_dev, info.st_ino) != self.identity
            or (held.st_dev, held.st_ino) != self.identity
            or info.st_uid != self.uid
            or info.st_mode & 0o022
            or not stat.S_ISDIR(info.st_mode)
            or self.path.resolve(strict=True) != self.path
        ):
            raise SupervisorError("directory identity refused")

    def target(self, name: str, *, mode: int) -> None:
        if not name or "/" in name or name in {".", ".."}:
            raise SupervisorError("file name refused")
        self.check()
        try:
            info = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
        except FileNotFoundError:
            return
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != self.uid
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != mode
        ):
            raise SupervisorError("file ownership refused")

    def read(self, name: str, limit: int, *, mode: int = 0o600) -> bytes | None:
        self.target(name, mode=mode)
        try:
            descriptor = os.open(
                name,
                os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=self.fd,
            )
        except FileNotFoundError:
            return None
        try:
            info = os.fstat(descriptor)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != self.uid
                or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != mode
            ):
                raise SupervisorError("file ownership refused")
            current = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            self.target(name, mode=mode)
            if (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino):
                raise SupervisorError("file identity refused")
            value = os.read(descriptor, limit + 1)
            if len(value) > limit:
                raise SupervisorError("file limit refused")
            return value
        finally:
            os.close(descriptor)

    def retire_supervisor_pid(self) -> None:
        """Fsync retirement of this validated owned PID leaf, never an arbitrary path."""
        name = "supervisor.pid"
        self.target(name, mode=0o600)
        try:
            descriptor = os.open(
                name,
                os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=self.fd,
            )
        except FileNotFoundError:
            os.fsync(self.fd)
            return
        try:
            opened = os.fstat(descriptor)
            self.target(name, mode=0o600)
            current = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            if (opened.st_dev, opened.st_ino) != (current.st_dev, current.st_ino):
                raise SupervisorError("PID retirement identity changed")
            self.check()
            os.unlink(name, dir_fd=self.fd)
            os.fsync(self.fd)
        finally:
            os.close(descriptor)

    def write(self, name: str, value: bytes, *, mode: int = 0o600) -> None:
        self.target(name, mode=mode)
        self._sequence += 1
        temporary = f".supervisor-{os.getpid()}-{self._sequence}"
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            mode,
            dir_fd=self.fd,
        )
        opened = os.fstat(descriptor)
        identity = opened.st_dev, opened.st_ino
        try:
            os.fchmod(descriptor, mode)
            os.fchown(descriptor, self.uid, -1)
            view = memoryview(value)
            while view:
                written = os.write(descriptor, view)
                if written <= 0:
                    raise SupervisorError("atomic write refused")
                view = view[written:]
            os.fsync(descriptor)
            self.target(name, mode=mode)
            os.replace(temporary, name, src_dir_fd=self.fd, dst_dir_fd=self.fd)
            os.fsync(self.fd)
        finally:
            os.close(descriptor)
            try:
                remaining = os.stat(temporary, dir_fd=self.fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                if (remaining.st_dev, remaining.st_ino) != identity:
                    raise SupervisorError("temporary identity refused")
                os.unlink(temporary, dir_fd=self.fd)

    def close(self) -> None:
        os.close(self.fd)


def _json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise SupervisorError("duplicate metadata key refused")
        result[key] = value
    return result


def _object(value: bytes) -> dict[str, object]:
    try:
        result: object = json.loads(value, object_pairs_hook=_json_object)
    except (ValueError, UnicodeDecodeError):
        raise SupervisorError("metadata format refused") from None
    if not isinstance(result, dict):
        raise SupervisorError("metadata object refused")
    return result


def heartbeat_fresh(directory: SafeDirectory, now: int, started: int) -> bool:
    """Read actual L8 monotonic timestamp only; no health/readiness verdict is claimed."""
    try:
        payload = directory.read("core.alive", LINE_LIMIT)
        if payload is None:
            return False
        stamp = _object(payload).get("ts_mono_ns")
        return type(stamp) is int and started <= stamp <= now and now - stamp <= WATCHDOG_AGE * NS
    except (OSError, SupervisorError):
        return False


def _mark_value(mark: bytes | None) -> int:
    if mark is None:
        return 0
    if not mark.isdigit() or not mark.isascii():
        raise SupervisorError("clock mark refused")
    try:
        return int(mark)
    except ValueError:
        raise SupervisorError("clock mark refused") from None


def _persisted_mark(state: SafeDirectory) -> int | None:
    """Actual L9 floor; None holds product starts when Core-writable state refuses it."""
    try:
        return _mark_value(state.read("clock.mark", LINE_LIMIT))
    except (OSError, SupervisorError):
        # Core can write /data/state: its damage never stops SSH supervision and is
        # never repaired. Root- or self-owned state still refuses the bad mark.
        if state.uid != CORE_UID:
            raise
        return None


def _failure(error: Exception) -> str:
    """Error class (and errno name) of a dropped write; never a path or a payload."""
    name = type(error).__name__
    if isinstance(error, OSError) and error.errno is not None:
        code = errno.errorcode.get(error.errno)
        if code is not None:
            return f"{name} {code}"
    return name


@dataclass(slots=True)
class _Episode:
    """One write-failure episode: named once on stdout, then its recovery once."""

    warning: str
    reported: bool = False
    recovered: bool = False


class LogSink:
    """Eight total files; sanitized complete records and 20 stdout lines/min/service."""

    def __init__(self, directory: SafeDirectory, keys: KeyPayload, stdout: TextIO) -> None:
        self.directory = directory
        self._unpersisted = False
        self.stdout = stdout
        self._initialize(keys)

    def _initialize(self, keys: KeyPayload) -> None:
        self._patterns = tuple(
            sorted(
                {_CONTROL.sub("", value) for value in keys.patterns() if value},
                key=len,
                reverse=True,
            )
        )
        self._raw_patterns = keys.byte_patterns()
        self._window: dict[str, tuple[int, int]] = {}
        self._episodes: dict[tuple[str, str], _Episode] = {}

    @classmethod
    def for_unpersisted_output(
        cls, control: SafeDirectory, keys: KeyPayload, stdout: TextIO
    ) -> LogSink:
        """Root-owned redacted stdout only; no directory or successful disk receipt."""
        if type(control) is not SafeDirectory or control.uid != 0:
            raise SupervisorError("unpersisted output requires native Root control")
        control.check()
        sink = cls(control, keys, stdout)
        sink._unpersisted = True
        return sink

    @property
    def persistence_confirmed(self) -> bool:
        return not self._unpersisted

    def clean(self, text: str) -> str:
        text = _CONTROL.sub("", text)
        for value in self._patterns:
            if value:
                text = text.replace(value, "***")
        return _KEY_TEXT.sub("***", text)

    def mask_chunk(self, row: Runtime, part: bytes) -> bytes:
        """Hold possible secret prefixes before splitting lines, including raw LF bytes."""
        combined = bytes(row.secret_tail) + part
        for pattern in self._raw_patterns:
            combined = combined.replace(pattern, b"***")
        held = 0
        for pattern in self._raw_patterns:
            for length in range(min(len(pattern) - 1, len(combined)), held, -1):
                if combined.endswith(pattern[:length]):
                    held = length
                    break
        row.secret_tail[:] = combined[-held:] if held else b""
        return combined[:-held] if held else combined

    def _rotate(self, name: str) -> None:
        directory = self.directory
        for index in range(LOG_COPIES - 1, 0, -1):
            older = f"{name}.{index - 1}" if index > 1 else name
            newer = f"{name}.{index}"
            directory.target(older, mode=0o600)
            directory.target(newer, mode=0o600)
            if index == LOG_COPIES - 1:
                with suppress(FileNotFoundError):
                    os.unlink(newer, dir_fd=directory.fd)
            with suppress(FileNotFoundError):
                os.rename(older, newer, src_dir_fd=directory.fd, dst_dir_fd=directory.fd)

    def emit(self, name: _Name, text: str, now: int, *, transition: bool = False) -> None:
        cleaned = self.clean(text)
        line = (cleaned[:LINE_LIMIT] + "\n").encode("utf-8", errors="replace")
        try:
            self._append(f"{name}.log", line)
        except (OSError, SupervisorError) as error:
            # A full or failing log volume drops this record; supervision goes on and
            # report() names the episode once on stdout.
            self.failed(name, "log", error, "records dropped")
        else:
            self.succeeded(name, "log")
        warning = bool(re.search(r"\b(?:WARNING|ERROR|CRITICAL|FATAL)\b", cleaned, re.IGNORECASE))
        if not transition and not warning:
            return
        self.notice(name, cleaned[:LINE_LIMIT], now)

    def notice(self, name: _Name, text: str, now: int) -> bool:
        """One stdout line under the per-name rate limit; False when the limit drops it."""
        began, count = self._window.get(name, (now, 0))
        if now - began >= MINUTE * NS:
            began, count = now, 0
        allowed = count < STDOUT_LINES
        if allowed:
            with suppress(OSError):
                self.stdout.write(f"supervisor {name}: {text}\n")
                self.stdout.flush()
            count += 1
        self._window[name] = began, count
        return allowed

    def failed(self, name: _Name, what: str, error: Exception, effect: str) -> None:
        """Open or continue one write-failure episode; report() names it once."""
        episode = self._episodes.get((name, what))
        if episode is None:
            warning = f"WARNING {what} write failed ({_failure(error)}); {effect}"
            self._episodes[name, what] = _Episode(warning)
        else:
            episode.recovered = False

    def succeeded(self, name: _Name, what: str) -> None:
        episode = self._episodes.get((name, what))
        if episode is not None:
            episode.recovered = True

    def report(self, now: int) -> None:
        """Each write-failure episode once on stdout, then its recovery once, rate limited."""
        for key, episode in list(self._episodes.items()):
            name, what = key
            if not episode.reported:
                episode.reported = self.notice(name, episode.warning, now)
                if not episode.reported:
                    continue
            if episode.recovered and self.notice(name, f"{what} write recovered", now):
                del self._episodes[key]

    def _append(self, filename: str, line: bytes) -> None:
        if self._unpersisted:
            raise SupervisorError("persistent log directory unavailable")
        directory = self.directory
        directory.target(filename, mode=0o600)
        try:
            size = os.stat(filename, dir_fd=directory.fd, follow_symlinks=False).st_size
        except FileNotFoundError:
            size = 0
        if size + len(line) > LOG_BYTES:
            self._rotate(filename)
        descriptor = os.open(
            filename,
            os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=directory.fd,
        )
        try:
            start = os.fstat(descriptor).st_size
            view = memoryview(line)
            try:
                while view:
                    written = os.write(descriptor, view)
                    if written <= 0:
                        raise SupervisorError("log write refused")  # noqa: TRY301 -- Truncated below.
                    view = view[written:]
            except BaseException:
                # A failed append never leaves a partial record for the next one to join.
                with suppress(OSError):
                    os.ftruncate(descriptor, start)
                raise
        finally:
            os.close(descriptor)

    def close(self) -> None:
        self._patterns = ()
        self._raw_patterns = ()


@dataclass(slots=True)
class Child:
    pid: int
    log_fd: int
    ready_fd: int | None = None
    pid_fd: int | None = None


@dataclass(frozen=True, slots=True)
class HelperGeneration:
    """Native owned handles, never a Ready claim accepted from a caller."""

    child: Child
    endpoint_fd: int
    endpoint_identity: tuple[int, ...]
    ready_mono_ns: int


@dataclass(frozen=True, slots=True)
class InstallationLease:
    """Independently read protected bytes and their actual per-provider measurements."""

    data: bytes
    providers: tuple[tuple[str, int], ...]

    def __post_init__(self) -> None:
        if type(self.data) is bytes and self.data == b"" and self.providers == ():
            return
        if (
            type(self.data) is not bytes
            or not 0 < len(self.data) <= 64 * 1024
            or type(self.providers) is not tuple
            or not self.providers
            or tuple(sorted(set(self.providers))) != self.providers
            or len({provider for provider, _measured in self.providers}) != len(self.providers)
            or any(
                provider not in PROVIDER_UIDS or type(measured) is not int or measured < 0
                for provider, measured in self.providers
            )
        ):
            raise SupervisorError("installation lease refused")


class InstallationOwner(Protocol):
    observation_max_age_ms: int
    version_timeout_ms: int
    version_frame_timeout_ms: int
    version_cleanup_timeout_ms: int
    helper_cleanup_timeout_ms: int

    def start(
        self, generation: HelperGeneration, retained: InstallationLease | None, now: int
    ) -> Child: ...

    def accept(
        self,
        generation: HelperGeneration,
        retained: InstallationLease | None,
        started: int,
        receipt: bytes,
        now: int,
    ) -> InstallationLease: ...

    def check(self, generation: HelperGeneration, lease: InstallationLease, now: int) -> None: ...


def _model_service_fields(spec: ServiceSpec) -> None:
    if spec.name == "lab" and spec.supplementary_groups:
        raise SupervisorError("lab privileged groups refused")
    if spec.model_io_fds is not None:
        if spec.name not in {"core", "lab"} or spec.listener_fd is not None:
            raise SupervisorError("model channel service refused")
        _model_io(spec.model_io_fds)


def _model_io(descriptors: object) -> None:
    """Actual read/write pipes or sockets; never a key/metadata regular file."""
    if (
        type(descriptors) is not tuple
        or len(descriptors) != MODEL_IO_COUNT
        or any(type(fd) is not int or fd < 0 for fd in descriptors)
        or descriptors[0] == descriptors[1]
    ):
        raise SupervisorError("model descriptors refused")
    for index, fd in enumerate(descriptors):
        info = os.fstat(fd)
        if not (stat.S_ISFIFO(info.st_mode) or stat.S_ISSOCK(info.st_mode)):
            raise SupervisorError("model descriptor type refused")
        access = fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE
        if access == (os.O_WRONLY if index == 0 else os.O_RDONLY):
            raise SupervisorError("model descriptor direction refused")


def _lab_model_io(descriptors: tuple[int, int] | None) -> None:
    """Inference inherits exactly its two directional FIFOs, never a live socket."""
    _model_io(descriptors)
    if descriptors is None:
        raise SupervisorError("actual model FIFO descriptors required")
    for fd, expected in zip(descriptors, (os.O_RDONLY, os.O_WRONLY), strict=True):
        if (
            not stat.S_ISFIFO(os.fstat(fd).st_mode)
            or fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE != expected
        ):
            raise SupervisorError("Lab model requires read-only/write-only FIFO descriptors")


def _lab_event_archive_path(value: object) -> None:
    """Native trusted declaration shape; IMAGE owns actual directory/mount metadata checks."""
    if value is not None and (
        not isinstance(value, Path)
        or not value.is_absolute()
        or ".." in value.parts
        or "\x00" in os.fspath(value)
    ):
        raise SupervisorError("event archive requires an explicit absolute IMAGE path")


def _lab_job_io(descriptors: object) -> None:
    """Job/recipe are actual read-only regular inputs; result/stderr are write-only FIFOs.

    The job owner/worker verify their hash/seal contract. This transport never
    treats another inherited descriptor as an approved database or vault input.
    """
    if (
        type(descriptors) is not tuple
        or len(descriptors) != len(LAB_JOB_SLOTS)
        or any(type(fd) is not int or fd < 0 for fd in descriptors)
        or len(set(descriptors)) != len(LAB_JOB_SLOTS)
    ):
        raise SupervisorError("Lab job descriptors refused")
    for index, descriptor in enumerate(descriptors):
        info = os.fstat(descriptor)
        flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
        if index < LAB_JOB_INPUT_COUNT:
            if (
                not stat.S_ISREG(info.st_mode)
                or flags & os.O_ACCMODE != os.O_RDONLY
                or flags & getattr(os, "O_PATH", 0)
            ):
                raise SupervisorError("Lab job/recipe require actual read-only regular inputs")
        elif not stat.S_ISFIFO(info.st_mode) or flags & os.O_ACCMODE != os.O_WRONLY:
            raise SupervisorError("Lab output/stderr require actual write-only FIFOs")


def _restrict_lab_child(restrict: Callable[[], None] | None) -> None:
    """Actual fork-child NNP precedes the fixed IMAGE filter and original exec."""
    if restrict is None:
        raise SupervisorError("trusted Lab syscall callable absent")
    libc = ctypes.CDLL(None, use_errno=True)
    prctl = libc.prctl
    prctl.restype = ctypes.c_int
    if (
        prctl(
            ctypes.c_int(_PR_SET_NO_NEW_PRIVS),
            ctypes.c_ulong(1),
            ctypes.c_ulong(0),
            ctypes.c_ulong(0),
            ctypes.c_ulong(0),
        )
        != 0
    ):
        raise SupervisorError("LAB_NO_NEW_PRIVS_SET_FAILED")
    if (
        prctl(
            ctypes.c_int(_PR_GET_NO_NEW_PRIVS),
            ctypes.c_ulong(0),
            ctypes.c_ulong(0),
            ctypes.c_ulong(0),
            ctypes.c_ulong(0),
        )
        != 1
    ):
        raise SupervisorError("LAB_NO_NEW_PRIVS_NOT_OBSERVED")
    restrict()


def _child_exec(  # noqa: C901, PLR0912, PLR0913 -- Separate fixed inherited channels preserve the original fork ABI.
    argv: tuple[str, ...],
    cwd: Path,
    env: Mapping[str, str],
    fds: tuple[int, ...],
    metadata: tuple[int, ...] = (),
    private: int = -1,
    model_io: tuple[int, ...] = (),
    *,
    lab_job: tuple[int, ...] = (),
    lab_sandbox: Callable[[], None] | None = None,
) -> None:
    incoming, outgoing, null = fds[:3]
    readiness = fds[3] if len(fds) == _CHILD_READY_COUNT else -1
    kept = (
        frozenset(SBOX_METADATA_FDS)
        if metadata
        else frozenset({HELPER_READY_FD})
        if readiness >= 0
        else frozenset({PRIVATE_READ_FD})
        if private >= 0
        else frozenset()
    )
    if model_io:
        kept |= frozenset({MODEL_INPUT_FD, MODEL_OUTPUT_FD})
    if lab_job:
        kept |= frozenset(LAB_JOB_SLOTS)
    try:
        os.setsid()
        os.umask(0o077)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        os.chdir(cwd)
        os.dup2(null, 0)
        os.dup2(outgoing, 1)
        os.dup2(outgoing, 2)
        if incoming >= 0:
            os.dup2(incoming, KEY_FD, inheritable=True)
        else:
            with suppress(OSError):
                os.close(KEY_FD)
        if readiness >= 0:
            os.dup2(readiness, HELPER_READY_FD, inheritable=True)
        elif metadata:
            for held, slot in zip(metadata, SBOX_METADATA_FDS, strict=True):
                os.dup2(held, slot, inheritable=True)
        else:
            with suppress(OSError):
                os.close(HELPER_READY_FD)
        if private >= 0:
            os.dup2(private, PRIVATE_READ_FD, inheritable=True)
        if model_io:
            os.dup2(model_io[0], MODEL_INPUT_FD, inheritable=True)
            os.dup2(model_io[1], MODEL_OUTPUT_FD, inheritable=True)
        if lab_job:
            for held, slot in zip(lab_job, LAB_JOB_SLOTS, strict=True):
                os.dup2(held, slot, inheritable=True)
            os.dup2(LAB_JOB_SLOTS[-1], 2, inheritable=True)
        for entry in Path("/proc/self/fd").iterdir():
            descriptor = int(entry.name)
            if descriptor > KEY_FD and descriptor not in kept:
                with suppress(OSError):
                    os.close(descriptor)
        if lab_job or (model_io and lab_sandbox is not None):
            _restrict_lab_child(lab_sandbox)
        os.execve(argv[0], argv, env)  # noqa: S606 -- Explicit trusted IMAGE declaration.
    except BaseException as error:  # noqa: BLE001 -- Fork child renders only a public type, never payloads/tracebacks.
        if lab_job or (model_io and lab_sandbox is not None):
            prefix = "LAB_JOB_START_FAILED " if lab_job else "LAB_MODEL_START_FAILED "
            with suppress(OSError):
                os.write(2, (prefix + type(error).__name__ + "\n").encode("ascii"))
        os._exit(_CHILD_FAILURE)


def _owned_pidfd(pid: int) -> int:
    descriptor = os.pidfd_open(pid, 0)
    if os.get_inheritable(descriptor):
        os.close(descriptor)
        raise SupervisorError("helper pidfd inheritance refused")
    return descriptor


_PROCFS_MAGIC: Final = 0x9FA0
_NATIVE_LONG_BYTES: Final = 8
_PROC_START_INDEX: Final = 19
_SOURCE_UID_FIELDS: Final = 4  # Linux /proc status real/effective/saved/fs UID fields.
_SOURCE_UID_DIGITS: Final = len(str(2**32 - 1))
_SOURCE_DIRECTORY_MODE: Final = 0o700
_PROC_PARENT_FIELDS: Final = 2
_PROC_MOUNT_FIELDS: Final = 10


def _proc_group_read(pid: int, name: str) -> bytes:
    """Fixed native procfs read, with held directory/path identity and no links."""
    if (
        sys.platform != "linux"
        or type(pid) is not int
        or pid <= 0
        or name not in {"stat", "children"}
    ):
        raise SupervisorError("helper group proc identity unavailable")
    root = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    owned = [root]
    directory_paths = [Path("/proc")]
    try:
        directory = os.open(
            str(pid), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=root
        )
        owned.append(directory)
        directory_paths.append(Path("/proc") / str(pid))
        if name == "children":
            task = os.open(
                "task",
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=directory,
            )
            owned.append(task)
            directory_paths.append(directory_paths[-1] / "task")
            directory = os.open(
                str(pid), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=task
            )
            owned.append(directory)
            directory_paths.append(directory_paths[-1] / str(pid))
        directory_identities = []
        for descriptor, named_path in zip(owned, directory_paths, strict=True):
            held = os.fstat(descriptor)
            named_directory = named_path.lstat()
            identity_directory = (held.st_dev, held.st_ino, held.st_mode, held.st_uid, held.st_gid)
            if not stat.S_ISDIR(held.st_mode) or identity_directory != (
                named_directory.st_dev,
                named_directory.st_ino,
                named_directory.st_mode,
                named_directory.st_uid,
                named_directory.st_gid,
            ):
                raise SupervisorError("helper group proc directory changed")
            directory_identities.append(identity_directory)
        fd = os.open(
            name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        owned.append(fd)
        library = ctypes.CDLL(None, use_errno=True)
        storage = ctypes.create_string_buffer(256)
        if (
            ctypes.sizeof(ctypes.c_long) != _NATIVE_LONG_BYTES
            or library.fstatfs(fd, ctypes.byref(storage)) != 0
            or ctypes.c_long.from_buffer(storage).value != _PROCFS_MAGIC
        ):
            raise SupervisorError("helper group requires native procfs")
        before = os.fstat(fd)
        identity = (before.st_dev, before.st_ino, before.st_mode, before.st_uid, before.st_gid)
        named = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if identity != (
            named.st_dev,
            named.st_ino,
            named.st_mode,
            named.st_uid,
            named.st_gid,
        ) or not stat.S_ISREG(before.st_mode):
            raise SupervisorError("helper group proc file changed")
        data = os.read(fd, CONTROL_LIMIT + 1)
        after = os.fstat(fd)
        named = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (
            len(data) > CONTROL_LIMIT
            or os.read(fd, 1)
            or identity != (after.st_dev, after.st_ino, after.st_mode, after.st_uid, after.st_gid)
            or identity != (named.st_dev, named.st_ino, named.st_mode, named.st_uid, named.st_gid)
        ):
            raise SupervisorError("helper group proc read changed")
        for descriptor, named_path, identity_directory in zip(
            owned[:-1], directory_paths, directory_identities, strict=True
        ):
            held, named_directory = os.fstat(descriptor), named_path.lstat()
            if identity_directory != (
                held.st_dev,
                held.st_ino,
                held.st_mode,
                held.st_uid,
                held.st_gid,
            ) or identity_directory != (
                named_directory.st_dev,
                named_directory.st_ino,
                named_directory.st_mode,
                named_directory.st_uid,
                named_directory.st_gid,
            ):
                raise SupervisorError("helper group proc directory changed")
        return data
    finally:
        for fd in reversed(owned):
            os.close(fd)


def _proc_decode_record(pid: int, data: bytes) -> tuple[int, int, int, int]:
    if (
        not data.startswith(str(pid).encode("ascii") + b" (")
        or not data.endswith(b"\n")
        or b") " not in data
    ):
        raise SupervisorError("helper group process record refused")
    fields = data.rsplit(b") ", 1)[1].split()
    if len(fields) <= _PROC_START_INDEX or any(
        not fields[index].isdigit() for index in (1, 2, 3, 19)
    ):
        raise SupervisorError("helper group process record incomplete")
    parent, group, session, ticks = (int(fields[index]) for index in (1, 2, 3, 19))
    if parent < 0 or min(group, session, ticks) <= 0:
        raise SupervisorError("helper group process identity refused")
    return parent, group, session, ticks


def _proc_group_record(pid: int) -> tuple[int, int, int, int]:
    return _proc_decode_record(pid, _proc_group_read(pid, "stat"))


_PROC_METADATA_LIMIT: Final = 1024 * 1024
_PROC_PID_MAX: Final = (1 << 31) - 1
_PROC_PID_DIGITS: Final = 10
_PROC_INTEGER_DIGITS: Final = 20
_PROC_WAIT_ALL: Final = 0x40000000  # Linux __WALL, including non-SIGCHLD clone children.
_PROC_RESOLVE: Final = 0x0F  # NO_XDEV | NO_MAGICLINKS | NO_SYMLINKS | BENEATH.
_ProcIdentity = tuple[int, int, int, int, int]


def _proc_identity(info: os.stat_result) -> _ProcIdentity:
    # proc root nlink varies with process population; it is not object identity.
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _proc_native_fs(fd: int) -> None:
    library = ctypes.CDLL(None, use_errno=True)
    storage = ctypes.create_string_buffer(256)
    if (
        ctypes.sizeof(ctypes.c_long) != _NATIVE_LONG_BYTES
        or library.fstatfs(fd, ctypes.byref(storage)) != 0
        or ctypes.c_long.from_buffer(storage).value != _PROCFS_MAGIC
    ):
        raise SupervisorError("helper census requires native procfs")


def _proc_open_beneath(root: int, relative: str, flags: int) -> int:
    """Native fixed-descendant open: even a same-procfs bind mask is refused."""
    if (
        sys.platform != "linux"
        or os.uname().machine not in {"x86_64", "aarch64"}
        or not relative
        or any(part in {"", ".", ".."} for part in relative.split("/"))
    ):
        raise SupervisorError("helper census native open unavailable")
    how = (ctypes.c_uint64 * 3)(flags | os.O_NOFOLLOW | os.O_CLOEXEC, 0, _PROC_RESOLVE)
    library = ctypes.CDLL(None, use_errno=True)
    library.syscall.restype = ctypes.c_long
    result = library.syscall(
        ctypes.c_long(437),
        ctypes.c_int(root),
        ctypes.c_char_p(relative.encode("ascii")),
        ctypes.byref(how),
        ctypes.c_size_t(ctypes.sizeof(how)),
    )
    if result < 0:
        raise OSError(ctypes.get_errno(), "helper census native open refused")
    return int(result)


def _proc_parent(pid: int, data: bytes) -> int:
    """Read PPID before interpreting group/session of an unrelated kernel task."""
    if (
        not data.startswith(str(pid).encode("ascii") + b" (")
        or not data.endswith(b"\n")
        or b") " not in data
    ):
        raise SupervisorError("helper census process record refused")
    fields = data.rsplit(b") ", 1)[1].split()
    if len(fields) < _PROC_PARENT_FIELDS or not fields[1].isdigit():
        raise SupervisorError("helper census process parent unavailable")
    return int(fields[1])


def _proc_namespace(data: bytes, pid: int) -> None:
    """The proc mount must describe our active PID namespace, not an ancestor."""
    required = {b"Pid", b"Tgid", b"NSpid", b"NStgid"}
    values: dict[bytes, bytes] = {}
    for line in data.splitlines():
        key, separator, value = line.partition(b":")
        if key in required:
            if not separator or key in values:
                raise SupervisorError("helper census namespace record ambiguous")
            values[key] = value.strip()
    if values != dict.fromkeys(required, str(pid).encode("ascii")):
        raise SupervisorError("helper census PID namespace differs")


def _proc_mount_id(data: bytes) -> int:
    matches = [
        line.partition(b":")[2].strip() for line in data.splitlines() if line.startswith(b"mnt_id:")
    ]
    if (
        len(matches) != 1
        or not matches[0].isdigit()
        or len(matches[0]) > _PROC_INTEGER_DIGITS
        or int(matches[0]) <= 0
    ):
        raise SupervisorError("helper census proc mount ID unavailable")
    return int(matches[0])


def _proc_mount_path(raw: bytes) -> bytes:
    escapes = {b"040": b" ", b"011": b"\t", b"012": b"\n", b"134": b"\\"}
    pieces = raw.split(b"\\")
    result = pieces[0]
    for piece in pieces[1:]:
        if piece[:3] not in escapes:
            raise SupervisorError("helper census mount path malformed")
        result += escapes[piece[:3]] + piece[3:]
    return result


def _proc_mount_options(options: list[bytes]) -> None:
    safe = {
        b"rw",
        b"ro",
        b"nosuid",
        b"nodev",
        b"noexec",
        b"relatime",
        b"strictatime",
        b"noatime",
        b"nodiratime",
        b"lazytime",
        b"sync",
        b"async",
        b"dirsync",
        b"seclabel",
    }
    seen: set[bytes] = set()
    for option in options:
        key, _, value = option.partition(b"=")
        if key in {b"hidepid", b"gid"}:
            if key in seen:
                raise SupervisorError("helper census mount visibility ambiguous")
            seen.add(key)
            if (key == b"hidepid" and value not in {b"0", b"off"}) or (
                key == b"gid" and not value.isdigit()
            ):
                raise SupervisorError("helper census mount visibility filtered")
        elif option not in safe:
            raise SupervisorError("helper census mount visibility unknown")


def _proc_complete_mount(data: bytes, mount_id: int, device: int) -> None:
    """Pure metadata validation only; the caller supplies held native evidence."""
    selected: list[list[bytes]] = []
    ids: set[int] = set()
    for line in data.splitlines():
        fields = line.split()
        if (
            len(fields) < _PROC_MOUNT_FIELDS
            or not fields[0].isdigit()
            or not fields[1].isdigit()
            or len(fields[0]) > _PROC_INTEGER_DIGITS
            or len(fields[1]) > _PROC_INTEGER_DIGITS
            or int(fields[0]) <= 0
            or int(fields[0]) in ids
            or b"-" not in fields[6:]
        ):
            raise SupervisorError("helper census mount table malformed")
        ids.add(int(fields[0]))
        separator = fields.index(b"-", 6)
        if len(fields) != separator + 4:
            raise SupervisorError("helper census mount table incomplete")
        mountroot = _proc_mount_path(fields[3])
        mountpoint = _proc_mount_path(fields[4])
        if not mountroot.startswith(b"/") or not mountpoint.startswith(b"/"):
            raise SupervisorError("helper census mount path unavailable")
        below = mountpoint.removeprefix(b"/proc/").split(b"/", 1)[0]
        if mountpoint.startswith(b"/proc/") and (
            below.isdigit() or below in {b"self", b"thread-self"}
        ):
            raise SupervisorError("helper census PID metadata mount masked")
        if int(fields[0]) == mount_id or mountpoint == b"/proc":
            selected.append(fields)
    if len(selected) != 1:
        raise SupervisorError("helper census proc mount ambiguous")
    fields = selected[0]
    separator = fields.index(b"-", 6)
    expected_device = f"{os.major(device)}:{os.minor(device)}".encode("ascii")
    if (
        int(fields[0]) != mount_id
        or fields[2] != expected_device
        or _proc_mount_path(fields[3]) != b"/"
        or _proc_mount_path(fields[4]) != b"/proc"
        or fields[separator + 1] != b"proc"
    ):
        raise SupervisorError("helper census full proc mount unavailable")
    _proc_mount_options(fields[5].split(b",") + fields[separator + 3].split(b","))


def _proc_not_owned(pid: int) -> bool:
    """Only ECHILD permits a vanished candidate to disappear from the census."""
    try:
        terminal = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT | _PROC_WAIT_ALL)
    except ChildProcessError as error:
        if error.errno == errno.ECHILD:
            return True
        raise SupervisorError("helper census native ownership unknown") from error
    if terminal is not None and terminal.si_pid != pid:
        raise SupervisorError("helper census native wait identity differs")
    return False


def _proc_fixed_limit(relative: str, pid: int, descriptor: int) -> int:
    """Closed metadata vocabulary, never a generic proc or credential reader."""
    own = {
        f"{pid}/status": READ_BYTES,
        f"{pid}/mountinfo": _PROC_METADATA_LIMIT,
        f"{pid}/fdinfo/{descriptor}": READ_BYTES,
    }
    if relative in own:
        return own[relative]
    parts = relative.split("/")
    if (
        len(parts) == _PROC_PARENT_FIELDS
        and parts[1] == "stat"
        and parts[0].isascii()
        and parts[0].isdigit()
        and len(parts[0]) <= _PROC_PID_DIGITS
        and 0 < int(parts[0]) <= _PROC_PID_MAX
        and str(int(parts[0])) == parts[0]
    ):
        return CONTROL_LIMIT
    raise SupervisorError("helper census metadata path refused")


class _ProcCensus:
    """Own the fixed native proc view for one complete, nonconsuming census."""

    def __init__(self) -> None:
        self.fd = -1
        self.pid = os.getpid()
        if sys.platform != "linux" or self.pid <= 0:
            raise SupervisorError("helper census native platform unavailable")
        try:
            self.fd = os.open("/proc", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
            self.identity = _proc_identity(os.fstat(self.fd))
            self._root()
            self.own = self._self()
            self.mounts = self._read(f"{self.pid}/mountinfo", _PROC_METADATA_LIMIT)[0]
            self.mount_id = _proc_mount_id(
                self._read(f"{self.pid}/fdinfo/{self.fd}", READ_BYTES)[0]
            )
            _proc_complete_mount(self.mounts, self.mount_id, self.identity[0])
            self.check()
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        descriptor, self.fd = self.fd, -1
        if descriptor >= 0:
            os.close(descriptor)

    def _root(self) -> None:
        _proc_native_fs(self.fd)
        if (
            not stat.S_ISDIR(self.identity[2])
            or _proc_identity(os.fstat(self.fd)) != self.identity
            or _proc_identity(Path("/proc").lstat()) != self.identity
        ):
            raise SupervisorError("helper census proc root changed")

    def _read(self, relative: str, limit: int) -> tuple[bytes, _ProcIdentity]:
        if _proc_fixed_limit(relative, self.pid, self.fd) != limit:
            raise SupervisorError("helper census metadata bound refused")
        directory = relative.rsplit("/", 1)[0]
        owned: list[int] = []
        try:
            parent = _proc_open_beneath(self.fd, directory, os.O_RDONLY | os.O_DIRECTORY)
            owned.append(parent)
            descriptor = _proc_open_beneath(self.fd, relative, os.O_RDONLY | os.O_NONBLOCK)
            owned.append(descriptor)
            parent_id, file_id = (
                _proc_identity(os.fstat(parent)),
                _proc_identity(os.fstat(descriptor)),
            )
            if not stat.S_ISDIR(parent_id[2]) or not stat.S_ISREG(file_id[2]):
                raise SupervisorError("helper census metadata type refused")
            _proc_native_fs(parent)
            _proc_native_fs(descriptor)
            data = bytearray()
            while len(data) <= limit:
                chunk = os.read(descriptor, min(READ_BYTES, limit + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
            if len(data) > limit:
                raise SupervisorError("helper census metadata exceeds bound")
            for path, flags, identity, held in (
                (directory, os.O_RDONLY | os.O_DIRECTORY, parent_id, parent),
                (relative, os.O_RDONLY | os.O_NONBLOCK, file_id, descriptor),
            ):
                named = _proc_open_beneath(self.fd, path, flags)
                owned.append(named)
                _proc_native_fs(named)
                if (
                    _proc_identity(os.fstat(named)) != identity
                    or _proc_identity(os.fstat(held)) != identity
                ):
                    raise SupervisorError("helper census metadata identity changed")
            return bytes(data), parent_id
        finally:
            for descriptor in reversed(owned):
                os.close(descriptor)

    def _self(self) -> tuple[int, int, int, int]:
        if os.readlink("self", dir_fd=self.fd) != str(self.pid) or os.getpid() != self.pid:
            raise SupervisorError("helper census native self link differs")
        _proc_namespace(self._read(f"{self.pid}/status", READ_BYTES)[0], self.pid)
        own = _proc_decode_record(self.pid, self._read(f"{self.pid}/stat", CONTROL_LIMIT)[0])
        if own[:3] != (os.getppid(), os.getpgrp(), os.getsid(0)):
            raise SupervisorError("helper census native proc view differs")
        return own

    def check(self) -> None:
        self._root()
        if (
            self._self() != self.own
            or self._read(f"{self.pid}/mountinfo", _PROC_METADATA_LIMIT)[0] != self.mounts
            or _proc_mount_id(self._read(f"{self.pid}/fdinfo/{self.fd}", READ_BYTES)[0])
            != self.mount_id
        ):
            raise SupervisorError("helper census native view changed")
        _proc_complete_mount(self.mounts, self.mount_id, self.identity[0])

    def children(self) -> dict[int, tuple[int, int, int, int]]:
        result: dict[int, tuple[int, int, int, int]] = {}
        seen: set[int] = set()
        with os.scandir(self.fd) as entries:
            for entry in entries:
                name = entry.name
                if not name.isascii() or not name.isdigit():
                    continue
                if len(name) > _PROC_PID_DIGITS:
                    raise SupervisorError("helper census PID directory exceeds native bound")
                pid = int(name)
                if pid <= 0 or pid > _PROC_PID_MAX or str(pid) != name or pid in seen:
                    raise SupervisorError("helper census PID directory ambiguous")
                seen.add(pid)
                try:
                    data, identity = self._read(f"{pid}/stat", CONTROL_LIMIT)
                    if _proc_parent(pid, data) != self.pid:
                        continue
                    record = _proc_decode_record(pid, data)
                    if _proc_not_owned(pid):
                        raise SupervisorError("helper census adoption ownership unavailable")
                    again, after = self._read(f"{pid}/stat", CONTROL_LIMIT)
                    if (
                        after != identity
                        or _proc_decode_record(pid, again) != record
                        or _proc_not_owned(pid)
                    ):
                        raise SupervisorError("helper census owned child changed")
                    result[pid] = record
                except OSError as error:
                    if error.errno in {errno.ENOENT, errno.ESRCH} and _proc_not_owned(pid):
                        continue
                    raise SupervisorError("helper census candidate metadata unavailable") from error
        self.check()
        return result


def _native_children() -> dict[int, tuple[int, int, int, int]]:
    # task/<tid>/children is neither universal nor complete while children exit.
    # Every process directory is considered; native wait ownership includes
    # children created by other threads, without consuming the sole reaper's wait.
    try:
        view = _ProcCensus()
        try:
            return view.children()
        finally:
            view.close()
    except OSError as error:
        raise SupervisorError("helper census native evidence unavailable") from error


def _source_process(
    view: _ProcCensus, pid: int
) -> tuple[tuple[int, int, int, int], tuple[int, ...]]:
    """Closed migration metadata only: native stat/status, never credentials or argv.

    The only callers obtain a PID from SO_PEERCRED or the complete native proc
    directory census. This does not widen the original helper reader vocabulary.
    A nondumpable process's proc-directory owner is NOT its native UID proof.
    """
    if type(pid) is not int or not 0 < pid <= _PROC_PID_MAX:
        raise SupervisorError("source process identity refused")
    first, first_id = view._read(f"{pid}/stat", CONTROL_LIMIT)  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
    descriptor = _proc_open_beneath(view.fd, f"{pid}/status", os.O_RDONLY | os.O_NONBLOCK)
    try:
        _proc_native_fs(descriptor)
        identity = _proc_identity(os.fstat(descriptor))
        data = bytearray()
        while len(data) <= READ_BYTES:
            piece = os.read(descriptor, min(READ_BYTES + 1 - len(data), READ_BYTES))
            if not piece:
                break
            data.extend(piece)
        if len(data) > READ_BYTES or _proc_identity(os.fstat(descriptor)) != identity:
            raise SupervisorError("source process metadata changed")
        _proc_namespace(bytes(data), pid)
        rows = [
            line.partition(b":")[2].split()
            for line in data.splitlines()
            if line.startswith(b"Uid:")
        ]
        if (
            len(rows) != 1
            or len(rows[0]) != _SOURCE_UID_FIELDS
            or any(not word.isdigit() or len(word) > _SOURCE_UID_DIGITS for word in rows[0])
        ):
            raise SupervisorError("source process uid unavailable")
        uids = tuple(int(word) for word in rows[0])
        if any(value >= 2**32 - 1 for value in uids):
            raise SupervisorError("source process uid refused")
        second, second_id = view._read(f"{pid}/stat", CONTROL_LIMIT)  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
        if first_id != second_id or _proc_decode_record(pid, first) != _proc_decode_record(
            pid, second
        ):
            raise SupervisorError("source process birth changed")
        view.check()
        return _proc_decode_record(pid, second), uids
    finally:
        os.close(descriptor)


def _source_core_census() -> set[int]:
    """Refuse unexplained Core work; this set NEVER authorizes a PID/UID kill."""
    view = _ProcCensus()
    try:
        found: set[int] = set()
        with os.scandir(view.fd) as entries:
            for entry in entries:
                name = entry.name
                if not name.isascii() or not name.isdigit():
                    continue
                if len(name) > _PROC_PID_DIGITS or str(int(name)) != name:
                    raise SupervisorError("source census pid refused")
                pid = int(name)
                try:
                    _record, uids = _source_process(view, pid)
                except OSError as error:
                    if error.errno in {errno.ENOENT, errno.ESRCH}:
                        continue
                    raise
                if CORE_UID in uids:
                    found.add(pid)
        view.check()
        return found
    finally:
        view.close()


def _source_root_peer(connection: socket.socket) -> tuple[int, tuple[int, int, int, int], int]:
    """Register the actual Root peer, not a caller's PID or a UID-only assertion."""
    pid, uid, _gid = struct.unpack(
        "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    )
    if pid <= 0 or uid != 0:
        raise SupervisorError("source control native Root required")
    view = _ProcCensus()
    descriptor = -1
    try:
        before, uids = _source_process(view, pid)
        if uids != (0, 0, 0, 0):
            raise SupervisorError("source control Root generation refused")
        descriptor = _owned_pidfd(pid)
        after, uids = _source_process(view, pid)
        if before != after or uids != (0, 0, 0, 0):
            raise SupervisorError("source control Root birth differs")
        answer, descriptor = descriptor, -1
        return pid, after, answer
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        view.close()


def _source_pidfd_terminal(descriptor: int) -> bool:
    poller = select.poll()
    poller.register(descriptor, select.POLLIN)
    observed = poller.poll(0)
    if any(events & (select.POLLERR | select.POLLNVAL) for _fd, events in observed):
        raise SupervisorError("source borrower observation unavailable")
    return any(events & select.POLLIN for _fd, events in observed)


def source_private_mount() -> bool:
    """Observe only the fixed private VPS data mount; no caller path or claim."""
    view = _ProcCensus()
    try:
        data, _identity = view._read(f"{view.pid}/mountinfo", _PROC_METADATA_LIMIT)  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
        selected = [
            line.split()
            for line in data.splitlines()
            if len(line.split()) >= _PROC_MOUNT_FIELDS and line.split()[4] == b"/data"
        ]
        view.check()
        return (
            len(selected) == 1
            and b"rw" in selected[0][5].split(b",")
            and not os.statvfs("/data").f_flag & os.ST_RDONLY
        )
    finally:
        view.close()


def _source_control_piece(connection: socket.socket) -> bytes:
    """Original Root control-size transport; no received descriptor is accepted."""
    data, ancillary, flags, _address = connection.recvmsg(
        CONTROL_LIMIT + 1, socket.CMSG_SPACE(CONTROL_LIMIT), socket.MSG_CMSG_CLOEXEC
    )
    received: set[int] = set()
    for level, kind, payload in ancillary:
        if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
            usable = len(payload) - len(payload) % struct.calcsize("i")
            received.update(value[0] for value in struct.iter_unpack("i", payload[:usable]))
    failed = False
    for descriptor in received:
        try:
            os.close(descriptor)
        except OSError:
            failed = True
    if ancillary or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC) or failed:
        raise SupervisorError("source control ancillary refused")
    return data


@dataclass
class _HelperGroup:
    """One native helper birth/group lease, never a caller PID or UID-wide registry."""

    pid: int | None = None
    pidfd: int | None = None
    start: int | None = None
    bound: bool = False
    terminal: bool = False
    uncertain: bool = False
    members: dict[int, tuple[int, tuple[int, int, int, int]]] = field(default_factory=dict)

    def birth(self, pid: int) -> None:
        if self.pid is not None or signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL:
            raise SupervisorError("helper native waiter unavailable")
        self.pid = pid  # Exact unreaped child from this native fork, even if pidfd setup fails.
        self.pidfd = _owned_pidfd(pid)
        self.start = _proc_group_record(pid)[3]

    def bind(self) -> None:
        if self.pid is None:
            raise SupervisorError("helper birth unavailable")
        record = _proc_group_record(self.pid)
        if record[0] != os.getpid() or (self.start is not None and record[3] != self.start):
            raise SupervisorError("helper native birth changed")
        if record[1:3] != (self.pid, self.pid):
            raise SupervisorError("helper native group not ready")
        self.start, self.bound = record[3], True

    def observe_terminal(self) -> bool:
        if self.pid is None:
            return False
        observed = (
            os.waitid(os.P_PIDFD, self.pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            if self.pidfd is not None
            else os.waitid(os.P_PID, self.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        )
        if observed is None:
            return False
        if observed.si_pid != self.pid:
            raise SupervisorError("helper terminal identity differs")
        record = _proc_group_record(self.pid)
        if self.start is not None and record[3] != self.start:
            raise SupervisorError("helper terminal start differs")
        if record[1:3] == (self.pid, self.pid):
            self.start, self.bound = record[3], True
        elif self.bound:
            raise SupervisorError("helper terminal group differs")
        self.terminal = True
        return True

    def kill(self) -> None:
        if self.pid is None:
            return
        # Before setsid, never signal the observed inherited parent PGID.
        if self.bound:
            _signal_group(self.pid, signal.SIGKILL)
        else:
            with suppress(ProcessLookupError):
                if self.pidfd is not None:
                    signal.pidfd_send_signal(self.pidfd, signal.SIGKILL)
                else:
                    os.kill(self.pid, signal.SIGKILL)

    def capture(self) -> dict[int, tuple[int, int, int, int]]:
        if self.pid is None or not self.terminal:
            raise SupervisorError("helper group anchor is not held")
        children = _native_children()
        if self.pid not in children:
            raise SupervisorError("helper leader anchor disappeared")
        grouped = {
            pid: record
            for pid, record in children.items()
            if pid != self.pid and record[1:3] == (self.pid, self.pid)
        }
        for pid, record in grouped.items():
            if pid in self.members:
                if self.members[pid][1] != record:
                    raise SupervisorError("helper adopted member changed")
            else:
                fd = _owned_pidfd(pid)
                if _proc_group_record(pid) != record:
                    os.close(fd)
                    raise SupervisorError("helper adopted member changed")
                self.members[pid] = fd, record
        if set(self.members) - set(grouped):
            raise SupervisorError("helper member disappeared without native reap")
        return children

    def consumed(self, pid: int) -> None:
        if pid == self.pid:
            self.pid, self.bound = None, False  # Actual reap retires numeric authority immediately.
            if self.members or not self.terminal:
                self.uncertain = True
                raise SupervisorError("helper leader consumed before group cleanup")
        owned = self.members.pop(pid, None)
        if owned is not None:
            os.close(owned[0])

    def close(self) -> None:
        if self.members or not self.terminal:
            raise SupervisorError("helper group cleanup unconfirmed")
        descriptor, self.pidfd = self.pidfd, None
        self.pid, self.bound = None, False  # Retired numeric group must never be signalled again.
        if descriptor is not None:
            os.close(descriptor)


def _require_helper_waiter(group: _HelperGroup | None) -> None:
    if group is not None and signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL:
        raise SupervisorError("helper native waiter unavailable")


def _record_helper_birth(group: _HelperGroup | None, pid: int) -> None:
    if group is not None:
        group.birth(pid)


def _rollback_spawn(pid: int | None, group: _HelperGroup | None) -> None:
    if pid is None or pid <= 0:
        return
    if group is not None:
        if group.pid is None:
            group.pid = pid
        group.kill()
        return  # Leader remains owned/unreaped for central helper-group cleanup.
    with suppress(ProcessLookupError):
        os.kill(pid, signal.SIGKILL)
    os.waitpid(pid, 0)


_WRITE_BITS: Final = stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH


def _private_read(
    private_read: int | None,
    incoming: int | None,
    ready_fd: int | None,
    metadata: tuple[int, ...],
) -> None:
    """Slot 7 (ACK Q3): one held O_RDONLY regular file without write bits, alone, else refuse.

    Checked before any pipe or fork. Never with the key FD3, a readiness pipe or the metadata
    slots 4/5/6; a writable, write-opened, O_PATH, directory or other non-regular descriptor
    is refused. The descriptor stays the caller's; the child gets only its own slot-7 copy.
    """
    if private_read is None:
        return
    if (
        type(private_read) is not int
        or private_read < 0
        or incoming is not None
        or ready_fd is not None
        or metadata
    ):
        raise SupervisorError("private read descriptor refused")
    try:
        info = os.fstat(private_read)
        flags = fcntl.fcntl(private_read, fcntl.F_GETFL)
    except OSError:
        raise SupervisorError("private read descriptor refused") from None
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_mode & _WRITE_BITS
        or flags & os.O_ACCMODE != os.O_RDONLY
        or flags & os.O_PATH
    ):
        raise SupervisorError("private read descriptor refused")


_SPAWN_CLEANUP_DEBT: list[tuple[str, int]] = []


def _spawn_secondary(primary: BaseException, failure: BaseException) -> None:
    primary.add_note("native spawn secondary cleanup failure")
    previous = vars(primary).get("spawn_cleanup_errors", ())
    vars(primary)["spawn_cleanup_errors"] = (*previous, failure)


def _close_spawn_owned(descriptors: list[int], primary: BaseException | None = None) -> None:
    """Attempt every owned FD once; an uncertain handle is never retried by number."""
    raise_cleanup = primary is None
    for descriptor in descriptors:
        try:
            os.close(descriptor)
        except BaseException as failure:  # noqa: BLE001 -- Independent owned FDs still retire during cancellation or I/O failure.
            if primary is None:
                primary = failure
            else:
                _spawn_secondary(primary, failure)
            try:
                os.fstat(descriptor)
            except BaseException as observed:  # noqa: BLE001 -- Only an actual EBADF proves the failed close left no handle.
                if isinstance(observed, OSError) and observed.errno == errno.EBADF:
                    continue
                _spawn_secondary(primary, observed)
            _SPAWN_CLEANUP_DEBT.append(("fd", descriptor))
            vars(primary)["spawn_cleanup_unconfirmed"] = tuple(_SPAWN_CLEANUP_DEBT)
    if raise_cleanup and primary is not None:
        raise primary


def _fork_exec(  # noqa: C901, PLR0912, PLR0913, PLR0915 -- One actual fork/FD owner; handoff follows complete temporary cleanup.
    argv: tuple[str, ...],
    cwd: Path,
    env: Mapping[str, str],
    incoming: int | None,
    *,
    ready_fd: int | None = None,
    track_pidfd: bool = False,
    helper_group: _HelperGroup | None = None,
    metadata: tuple[int, ...] = (),
    private_read: int | None = None,
    model_io_fds: tuple[int, int] | None = None,
    lab_job_fds: tuple[int, int, int, int] | None = None,
    lab_sandbox: Callable[[], None] | None = None,
) -> Child:
    """Mechanics only; Supervisor.start selects the privileged production command."""
    if ready_fd is not None and (type(ready_fd) is not int or ready_fd != HELPER_READY_FD):
        raise SupervisorError("helper readiness descriptor refused")
    if metadata and (
        ready_fd is not None
        or type(metadata) is not tuple
        or len(metadata) != len(SBOX_METADATA_FDS)
    ):
        raise SupervisorError("sbox metadata descriptors refused")
    if _SPAWN_CLEANUP_DEBT:
        raise SupervisorError("native spawn cleanup unconfirmed")
    _private_read(private_read, incoming, ready_fd, metadata)
    if model_io_fds is not None:
        if ready_fd is not None or metadata or private_read is not None:
            raise SupervisorError("model channel mixed with privileged metadata")
        _model_io(model_io_fds)
    if lab_job_fds is None and lab_sandbox is not None:
        if model_io_fds is None or incoming is not None or not callable(lab_sandbox):
            raise SupervisorError("Lab syscall policy requires its owned FIFO channel")
        _lab_model_io(model_io_fds)
    if lab_job_fds is not None:
        if not callable(lab_sandbox):
            raise SupervisorError("trusted Lab syscall callable required")
        if (
            incoming is not None
            or ready_fd is not None
            or metadata
            or private_read is not None
            or model_io_fds is not None
        ):
            raise SupervisorError("Lab job cannot inherit another privileged channel")
        _lab_job_io(lab_job_fds)
        track_pidfd = True
    safe_min = max(_SAFE_FD, LAB_JOB_SLOTS[-1] + 1) if lab_job_fds is not None else _SAFE_FD
    reader, writer = os.pipe2(os.O_CLOEXEC)
    opened = [reader, writer]
    ready_reader: int | None = None
    pid: int | None = None
    try:
        null = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
        opened.append(null)
        inputs = [-1 if incoming is None else incoming, writer, null]
        if ready_fd is not None:
            ready_reader, ready_writer = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
            opened.extend((ready_reader, ready_writer))
            inputs.append(ready_writer)
        safe: list[int] = []
        for descriptor in inputs:
            duplicate = (
                fcntl.fcntl(descriptor, fcntl.F_DUPFD_CLOEXEC, safe_min) if descriptor >= 0 else -1
            )
            safe.append(duplicate)
            if duplicate >= 0:
                opened.append(duplicate)
        held: list[int] = []
        for descriptor in metadata:
            duplicate = fcntl.fcntl(descriptor, fcntl.F_DUPFD_CLOEXEC, safe_min)
            held.append(duplicate)
            opened.append(duplicate)
        private = (
            -1
            if private_read is None
            else fcntl.fcntl(private_read, fcntl.F_DUPFD_CLOEXEC, safe_min)
        )
        opened.extend(() if private < 0 else (private,))
        model_io: list[int] = []
        if model_io_fds is not None:
            for descriptor in model_io_fds:
                duplicate = fcntl.fcntl(descriptor, fcntl.F_DUPFD_CLOEXEC, safe_min)
                model_io.append(duplicate)
                opened.append(duplicate)
        lab_job: list[int] = []
        for descriptor in lab_job_fds or ():
            duplicate = fcntl.fcntl(descriptor, fcntl.F_DUPFD_CLOEXEC, safe_min)
            lab_job.append(duplicate)
            opened.append(duplicate)
        _require_helper_waiter(helper_group)
        pid = os.fork()
        if pid == 0:
            if lab_job:
                _child_exec(
                    argv,
                    cwd,
                    env,
                    tuple(safe),
                    tuple(held),
                    private,
                    lab_job=tuple(lab_job),
                    lab_sandbox=lab_sandbox,
                )
            elif model_io:
                if lab_sandbox is not None:
                    _child_exec(
                        argv,
                        cwd,
                        env,
                        tuple(safe),
                        tuple(held),
                        private,
                        tuple(model_io),
                        lab_sandbox=lab_sandbox,
                    )
                else:
                    _child_exec(argv, cwd, env, tuple(safe), tuple(held), private, tuple(model_io))
            else:
                _child_exec(argv, cwd, env, tuple(safe), tuple(held), private)
            os._exit(_CHILD_FAILURE)
        _record_helper_birth(helper_group, pid)
        os.set_blocking(reader, False)
        pid_fd = None if ready_reader is None and not track_pidfd else _owned_pidfd(pid)
        if pid_fd is not None:
            opened.append(pid_fd)
        child = Child(pid, reader, ready_reader, pid_fd)
        transferred = {reader, ready_reader, pid_fd}
        temporary = [descriptor for descriptor in opened if descriptor not in transferred]
        for descriptor in temporary:
            opened.remove(descriptor)
        _close_spawn_owned(temporary)
        opened.clear()  # No remaining fallible operation precedes caller custody.
        return child  # noqa: TRY300 -- Keep ownership transfer inside the rollback lifetime.
    except BaseException as primary:
        try:
            _rollback_spawn(pid, helper_group)
        except BaseException as failure:  # noqa: BLE001 -- Preserve the initiator and actual unresolved child ownership.
            if pid is not None and pid > 0:
                _SPAWN_CLEANUP_DEBT.append(("child", pid))
            _spawn_secondary(primary, failure)
        _close_spawn_owned(opened, primary)
        if _SPAWN_CLEANUP_DEBT:
            vars(primary)["spawn_cleanup_unconfirmed"] = tuple(_SPAWN_CLEANUP_DEBT)
        raise


def _signal_group(pid: int, number: int) -> None:
    with suppress(ProcessLookupError):
        os.killpg(pid, number)


def _service_child(  # noqa: PLR0913 -- Preserve the original birth ABI plus the fixed Lab syscall policy.
    argv: tuple[str, ...],
    cwd: Path,
    env: Mapping[str, str],
    incoming: int | None,
    model_io_fds: tuple[int, int] | None,
    *,
    track_pidfd: bool,
    lab_job_fds: tuple[int, int, int, int] | None = None,
    lab_sandbox: Callable[[], None] | None = None,
) -> Child:
    """Retain Core/Lab birth handles; preserve unrelated services' old fork ABI."""
    if lab_job_fds is not None:
        if model_io_fds is not None:
            raise SupervisorError("Lab job cannot inherit the model channel")
        return _fork_exec(
            argv,
            cwd,
            env,
            incoming,
            track_pidfd=True,
            lab_job_fds=lab_job_fds,
            lab_sandbox=lab_sandbox,
        )
    if lab_sandbox is not None:
        if model_io_fds is None or incoming is not None:
            raise SupervisorError("Lab syscall policy requires its owned FIFO channel")
        return _fork_exec(
            argv,
            cwd,
            env,
            incoming,
            track_pidfd=True,
            model_io_fds=model_io_fds,
            lab_sandbox=lab_sandbox,
        )
    if track_pidfd:
        if model_io_fds is None:
            return _fork_exec(argv, cwd, env, incoming, track_pidfd=True)
        return _fork_exec(argv, cwd, env, incoming, track_pidfd=True, model_io_fds=model_io_fds)
    if model_io_fds is None:
        return _fork_exec(argv, cwd, env, incoming)
    return _fork_exec(argv, cwd, env, incoming, model_io_fds=model_io_fds)


def harden_root() -> None:
    """Call before taking key fd3 and before starting children or threads."""
    if os.geteuid() != 0:
        raise SupervisorError("supervisor root required")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(_PR_SET_DUMPABLE, 0, 0, 0, 0) or libc.prctl(_PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0):
        raise SupervisorError("supervisor process hardening refused")


def _descendants(parent: int) -> dict[int, tuple[int, int]]:
    records: dict[int, tuple[int, int]] = {}
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():
            continue
        try:
            text = (path / "stat").read_text(encoding="ascii")
            fields = text[text.rindex(")") + 2 :].split()
            records[int(path.name)] = int(fields[1]), int(fields[19])
        except (OSError, ValueError, IndexError):
            continue
    owned: dict[int, tuple[int, int]] = {}
    frontier = {parent}
    while frontier:
        children = {pid for pid, (ppid, _) in records.items() if ppid in frontier} - owned.keys()
        for pid in children:
            owned[pid] = records[pid]
        frontier = children
    return owned


def _signal_descendants(number: int) -> None:
    """Pidfds bind signals to observed descendants, including detached SSH sessions."""
    for pid, identity in _descendants(os.getpid()).items():
        try:
            descriptor = os.pidfd_open(pid)
            try:
                if _descendants(os.getpid()).get(pid) == identity:
                    signal.pidfd_send_signal(descriptor, number)
            finally:
                os.close(descriptor)
        except ProcessLookupError:
            continue


def peer_allowed(connection: socket.socket) -> bool:
    credentials = connection.getsockopt(
        socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")
    )
    _, uid, _ = struct.unpack("3i", credentials)
    return uid in {0, DEPLOY_UID}


def _helper_file_identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_uid,
        info.st_gid,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _helper_endpoint() -> tuple[int, tuple[int, ...]]:
    """Hold the fixed protected pathname inode; a socket alone is never readiness."""
    for path in (Path("/"), Path("/run"), _HELPER_ENDPOINT.parent):
        info = path.lstat()
        if (
            path.resolve(strict=True) != path
            or not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != (0, 0)
            or info.st_mode & 0o022
            or (path == _HELPER_ENDPOINT.parent and stat.S_IMODE(info.st_mode) != _HELPER_RUN_MODE)
        ):
            raise SupervisorError("helper endpoint parent refused")
    before = _HELPER_ENDPOINT.lstat()
    if (
        not stat.S_ISSOCK(before.st_mode)
        or (before.st_uid, before.st_gid) != (0, ATTESTD_UID)
        or stat.S_IMODE(before.st_mode) != _HELPER_SOCKET_MODE
        or before.st_nlink != 1
    ):
        raise SupervisorError("helper endpoint custody refused")
    descriptor = os.open(_HELPER_ENDPOINT, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        stamp = _helper_file_identity(before)
        _helper_match(descriptor, stamp)
    except BaseException:
        os.close(descriptor)
        raise
    else:
        return descriptor, stamp


def _helper_match(descriptor: int, stamp: tuple[int, ...]) -> None:
    if stamp != _helper_file_identity(os.fstat(descriptor)) or stamp != _helper_file_identity(
        _HELPER_ENDPOINT.lstat()
    ):
        raise SupervisorError("helper endpoint changed")


def _helper_live(child: Child) -> None:
    if (
        child.pid_fd is None
        or os.waitid(os.P_PIDFD, child.pid_fd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
    ):
        raise SupervisorError("helper generation is not live")


@dataclass(slots=True)
class _HelperBarrier:
    child: Child
    deadline: int
    pending: bytearray = field(default_factory=bytearray)
    endpoint_fd: int | None = None
    endpoint_identity: tuple[int, ...] | None = None
    ready_mono_ns: int | None = None

    def poll(self, now: int) -> bool:
        _helper_live(self.child)
        if self.endpoint_fd is not None:
            descriptor, stamp = _helper_endpoint()
            try:
                if stamp != self.endpoint_identity or stamp != _helper_file_identity(
                    os.fstat(self.endpoint_fd)
                ):
                    raise SupervisorError("helper endpoint generation changed")
            finally:
                os.close(descriptor)
            return True
        if now >= self.deadline or self.child.ready_fd is None:
            raise SupervisorError("helper readiness not confirmed")
        # At most marker+one byte can be read, without blocking or an unbounded drain.
        try:
            part = os.read(self.child.ready_fd, len(HELPER_READY_MARKER) + 1 - len(self.pending))
        except BlockingIOError:
            return False
        if part:
            self.pending.extend(part)
            if not HELPER_READY_MARKER.startswith(self.pending):
                raise SupervisorError("helper readiness marker refused")
            return False
        if self.pending != HELPER_READY_MARKER:
            raise SupervisorError("helper readiness EOF refused")
        self.endpoint_fd, self.endpoint_identity = _helper_endpoint()
        _helper_live(self.child)
        os.close(self.child.ready_fd)
        self.child.ready_fd = None
        self.ready_mono_ns = now
        return True

    def close(self) -> None:
        _close_child_channels(self.child)
        if self.endpoint_fd is not None:
            os.close(self.endpoint_fd)
            self.endpoint_fd = None
        self.pending.clear()


def _close_child_channels(child: Child) -> None:
    for name in ("ready_fd", "pid_fd"):
        descriptor = getattr(child, name)
        if descriptor is not None:
            os.close(descriptor)
            setattr(child, name, None)


def _brain_ssh_shape(spec: ServiceSpec) -> bool:
    return (
        type(spec) is ServiceSpec
        and spec.name == "sshd"
        and spec.argv == _BRAIN_SSH_ARGV
        and spec.cwd == Path("/")
        and not spec.supplementary_groups
        and spec.listener_fd is None
        and spec.nproc == _BRAIN_DEFAULT_NPROC
    )


def _brain_helper_shape(spec: ServiceSpec) -> Path | None:
    if type(spec) is not ServiceSpec:
        return None
    words = spec.argv
    base_count = len(_BRAIN_HELPER_ARGV) + 1
    if (
        spec.name != "brain-helper"
        or spec.cwd != Path("/")
        or spec.supplementary_groups
        or spec.listener_fd is not None
        or spec.nproc != _BRAIN_PRIVILEGED_NPROC
        or len(words) not in (base_count, base_count + 2)
        or words[:6] != _BRAIN_HELPER_ARGV
        or (len(words) == base_count + 2 and words[-2:] != ("--ready-fd", "4"))
    ):
        return None
    release = Path(words[6])
    if release.parent != Path("/opt/brain-sb") or _BRAIN_SLOT.fullmatch(release.name) is None:
        return None
    return release


def _brain_attestd_shape(spec: ServiceSpec, release: Path) -> bool:
    if (
        type(spec) is not ServiceSpec
        or spec.name != "attestd"
        or spec.cwd != release
        or spec.supplementary_groups != (BRAINRUN_GID,)
        or spec.nproc != _BRAIN_PRIVILEGED_NPROC
        or spec.argv
        != (
            str(release / "venv/bin/python"),
            "-I",
            "-B",
            "-m",
            "trader_safebox.attestd",
            "--trusted-release",
            str(release),
            "--listen-fd",
            "3",
        )
    ):
        return False
    # None is an unbound declaration only. Actual launch separately requires
    # the owned listening socket, live helper generation and protected budget.
    return spec.listener_fd is None or _brain_listener_shape(spec.listener_fd)


def _brain_listener_shape(descriptor: int) -> bool:
    try:
        if not stat.S_ISSOCK(os.fstat(descriptor).st_mode):
            return False
        with socket.socket(fileno=os.dup(descriptor)) as listener:
            if (
                listener.family != socket.AF_UNIX
                or listener.type != socket.SOCK_STREAM
                or listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1
                or listener.getsockname() != str(_BRAIN_ATTEST_ENDPOINT)
            ):
                return False
        info = _BRAIN_ATTEST_ENDPOINT.lstat()
        parent = _BRAIN_ATTEST_ENDPOINT.parent
        directory = parent.lstat()
    except OSError:
        return False
    return (
        stat.S_ISSOCK(info.st_mode)
        and (info.st_uid, info.st_gid) == (0, BRAINRUN_GID)
        and stat.S_IMODE(info.st_mode) == _HELPER_SOCKET_MODE
        and info.st_nlink == 1
        and parent.resolve(strict=True) == parent
        and stat.S_ISDIR(directory.st_mode)
        and (directory.st_uid, directory.st_gid) == (0, 0)
        and stat.S_IMODE(directory.st_mode) == _HELPER_RUN_MODE
    )


def _brain_runner_shape(spec: ServiceSpec) -> bool:
    if (
        type(spec) is not ServiceSpec
        or spec.name not in _RUNNER_UIDS
        or spec.cwd.parent != Path("/data/releases")
        or spec.cwd.name in {".", ".."}
        or spec.supplementary_groups != (BRAINRUN_GID,)
        or spec.listener_fd is not None
        or spec.nproc != _BRAIN_DEFAULT_NPROC
    ):
        return False
    provider = spec.name.partition("@")[2]
    prefix = (
        str(spec.cwd / "venv/bin/python"),
        "-I",
        "-B",
        "-m",
        "trader_harness.supervisor",
        "--provider",
        provider,
    )
    tail = spec.argv[len(prefix) :]
    return (
        spec.argv[: len(prefix)] == prefix
        and len(tail) == 2 * len(_BRAIN_RUNNER_FLAGS)
        and tail[::2] == _BRAIN_RUNNER_FLAGS
        and all(
            value.isascii()
            and value.isdecimal()
            and len(value) <= len(str(2**63 - 1))
            and not value.startswith("0")
            and 1 <= int(value) <= 2**63 - 1
            for value in tail[1::2]
        )
    )


def _brain_role_shape(specs: tuple[ServiceSpec, ...]) -> bool:
    if not specs or not _brain_ssh_shape(specs[0]):
        return False
    if len(specs) == 1:
        return True
    if len(specs) < _BRAIN_PREFIX_SERVICES:
        return False
    release = _brain_helper_shape(specs[1])
    if release is None or not _brain_attestd_shape(specs[2], release):
        return False
    runners = specs[_BRAIN_PREFIX_SERVICES:]
    return (
        len({spec.name for spec in specs}) == len(specs)
        and len({spec.cwd for spec in runners}) <= 1
        and all(_brain_runner_shape(spec) for spec in runners)
    )


@dataclass(slots=True)
class _RuntimeExitIO:
    """Retired I/O ownership only. There is deliberately no PID/PGID authority."""

    log_fd: int
    ready_fd: int | None
    pid_fd: int | None


@dataclass(slots=True)
class Runtime:
    spec: ServiceSpec
    policy: RestartPolicy = field(default_factory=RestartPolicy)
    child: Child | None = None
    state: State = State.WAITING
    started: int = 0
    retry_at: int = 0
    kill_at: int | None = None
    pending: bytearray = field(default_factory=bytearray, repr=False)
    dropping_line: bool = False
    secret_tail: bytearray = field(default_factory=bytearray, repr=False)
    retiring_io: _RuntimeExitIO | None = field(default=None, repr=False)
    cleanup_unconfirmed: bool = False


def _model_object(data: bytes) -> dict[str, object]:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise SupervisorError("duplicate model control field")
            result[key] = value
        return result

    try:
        value: object = json.loads(data, object_pairs_hook=pairs)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise SupervisorError("model control JSON refused") from None
    if not isinstance(value, dict):
        raise SupervisorError("model control object required")
    return value


_BACKTEST_ENTRY: Final = ("-I", "-m", "trader_lab")
_JOB_INPUT_COUNT: Final = 2


@dataclass(frozen=True, slots=True)
class LabJobLaunch:
    """One closed IMAGE job declaration, with original caller deadlines."""

    argv: tuple[str, ...]
    cwd: Path
    limits: LabLimits
    metadata: bytes
    processing_deadline_ns: int
    delivery_deadline_ns: int
    cleanup_deadline_ns: int
    lab_sandbox: Callable[[], None] | None = None
    event_archive_root: Path | None = None

    def __post_init__(self) -> None:
        _lab_event_archive_path(self.event_archive_root)
        if not callable(self.lab_sandbox):
            raise SupervisorError("BACKTEST requires its trusted IMAGE syscall policy")
        if (
            len(self.argv) < len(_BACKTEST_ENTRY) + 1
            or not Path(self.argv[0]).is_absolute()
            or self.argv[1 : len(_BACKTEST_ENTRY) + 1] != _BACKTEST_ENTRY
            or not self.cwd.is_absolute()
        ):
            raise SupervisorError("fixed installed BACKTEST worker required")
        if any(
            type(value) is not int or value <= 0
            for value in (
                self.processing_deadline_ns,
                self.delivery_deadline_ns,
                self.cleanup_deadline_ns,
            )
        ) or not (
            self.processing_deadline_ns <= self.delivery_deadline_ns <= self.cleanup_deadline_ns
        ):
            raise SupervisorError("original job processing/delivery/cleanup deadlines required")
        row = _model_object(self.metadata)
        if (
            row.get("workload") != "BACKTEST_JOB"
            or row.get("input_verification") != "WORKER_PENDING"
        ):
            raise SupervisorError("job input verification remains with the actual worker")


class ModelJobHooks(Protocol):
    """Trusted IMAGE adapter to the one metadata-only job admission supplier."""

    def prepare(
        self,
        worker_request_json: bytes,
        input_fds: tuple[int, int],
        output_fds: tuple[int, int],
        *,
        cleanup_deadline_ns: int,
        clock: Clock,
    ) -> LabJobLaunch: ...


class ModelWorkload(StrEnum):
    FINBERT = "FINBERT"
    CHRONOS_BOLT = "CHRONOS_BOLT"


@dataclass(frozen=True, slots=True)
class ChronosModel:
    """The one additional fixed IMAGE declaration, not a socket-supplied profile."""

    spec: ServiceSpec
    metadata: bytes

    def __post_init__(self) -> None:
        if (
            self.spec.name != "lab"
            or self.spec.model_io_fds is not None
            or self.spec.lab_job_fds is not None
            or self.spec.lab_sandbox is not None
        ):
            raise SupervisorError("Chronos requires its dormant trusted Lab declaration")
        row = _model_object(self.metadata)
        if set(row) != {
            "model_id",
            "model_revision",
            "runtime_sha256",
            "max_request_bytes",
            "max_response_bytes",
            "retained_results",
        }:
            raise SupervisorError("Chronos metadata fields refused")
        for name in ("model_id", "model_revision", "runtime_sha256"):
            if type(row[name]) is not str or not row[name]:
                raise SupervisorError("explicit Chronos identity required")
        for name in ("max_request_bytes", "max_response_bytes", "retained_results"):
            value = row[name]
            if type(value) is not int or value <= 0:
                raise SupervisorError("explicit positive Chronos allocations required")


@dataclass(frozen=True, slots=True)
class ModelPolicy:
    """IMAGE-supplied public model coordinates and explicit control allocations."""

    metadata: bytes | None
    control_max_bytes: int
    frame_timeout_ms: int
    jobs: ModelJobHooks | None = None
    chronos: ChronosModel | None = None
    model_sandbox: Callable[[], None] | None = None

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value <= 0
            for value in (
                self.control_max_bytes,
                self.frame_timeout_ms,
            )
        ):
            raise SupervisorError("explicit positive model control allocations required")
        if (self.metadata is not None or self.chronos is not None) and not callable(
            self.model_sandbox
        ):
            raise SupervisorError("trusted model syscall callable required")
        if self.chronos is not None and len(self.chronos.metadata) > self.control_max_bytes:
            raise SupervisorError("bounded Chronos metadata required")
        if self.metadata is None:
            if self.jobs is None and self.chronos is None:
                raise SupervisorError("an installed model or job policy is required")
            return
        if type(self.metadata) is not bytes or len(self.metadata) > self.control_max_bytes:
            raise SupervisorError("bounded public model metadata required")
        row = _model_object(self.metadata)
        if set(row) != {
            "model",
            "runtime_sha256",
            "max_request_bytes",
            "max_response_bytes",
            "retained_results",
        }:
            raise SupervisorError("model metadata fields refused")
        for name in ("max_request_bytes", "max_response_bytes", "retained_results"):
            value = row[name]
            if type(value) is not int or value <= 0:
                raise SupervisorError("explicit positive model allocations required")


def _model_close_fds(descriptors: list[int]) -> None:
    failures: list[Exception] = []
    while descriptors:
        descriptor = descriptors.pop()
        try:
            os.close(descriptor)
        except OSError as failure:
            _SPAWN_CLEANUP_DEBT.append(("fd", descriptor))
            failures.append(failure)
    if failures:
        raise ExceptionGroup("model descriptor cleanup unconfirmed", failures)


@dataclass(slots=True)
class _ModelSession:
    owner: _ModelChannel
    connection: socket.socket
    core: Child
    generation: int
    frame_deadline: int
    pending: bytearray = field(default_factory=bytearray)
    outgoing: bytes = b""
    descriptors: list[int] = field(default_factory=list)
    incoming_fds: list[int] = field(default_factory=list)
    public_metadata: bytes | None = None
    model_metadata: bytes | None = None
    model_workload: ModelWorkload | None = None
    child: Child | None = None
    deadline: int = 0
    cleanup_deadline: int = 0
    retiring: bool = False
    opening: bool = True
    finishing: bool = False
    rights_delivered: bool = False
    registered: bool = False


class _ModelChannel:
    """One real Core generation borrows one Lab child from the existing Supervisor.

    Data descriptors are transferred once, then closed in Root. Only this small
    control connection remains: it can retire this same child, never choose argv,
    a UID, a PID to signal, or a financial operation. A new connection after
    confirmed cleanup creates a new worker without restarting Core.
    """

    def __init__(self, owner: Supervisor, policy: ModelPolicy) -> None:
        self.owner, self.policy = owner, policy
        self.session: _ModelSession | None = None
        self.serial = 0
        self.path = owner.run_dir.path / "model.sock"
        owner.run_dir.check()
        if self.path.exists() or self.path.is_symlink():
            raise SupervisorError("existing model endpoint refused")
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.identity: tuple[int, int] | None = None
        try:
            self.server.bind(str(self.path))
            info = self.path.lstat()
            self.identity = info.st_dev, info.st_ino
            os.chown(self.path, 0, CORE_UID, follow_symlinks=False)
            self.path.chmod(0o660, follow_symlinks=False)
            self.server.listen(1)
            self.server.setblocking(False)  # noqa: FBT003 -- Native socket API.
            owner.selector.register(self.server, selectors.EVENT_READ, self)
        except BaseException as primary:
            failures: list[BaseException] = []
            try:
                self.server.close()
            except BaseException as failure:  # noqa: BLE001 -- Preserve every independent endpoint rollback failure.
                failures.append(failure)
            if self.identity is not None:
                try:
                    info = self.path.lstat()
                    if (info.st_dev, info.st_ino) != self.identity:
                        raise SupervisorError("model endpoint rollback identity differs")  # noqa: TRY301 -- Remain inside the owned endpoint rollback.
                    self.path.unlink()
                except BaseException as failure:  # noqa: BLE001 -- Preserve every independent endpoint rollback failure.
                    failures.append(failure)
            if failures:
                raise BaseExceptionGroup(
                    "model endpoint rollback unconfirmed", [primary, *failures]
                ) from None
            raise

    @staticmethod
    def _alive(child: Child) -> bool:
        return child.pid_fd is not None and not select.select([child.pid_fd], [], [], 0)[0]

    def _core(self, connection: socket.socket) -> Child:
        pid, uid, _gid = struct.unpack(
            "3i",
            connection.getsockopt(
                socket.SOL_SOCKET,
                socket.SO_PEERCRED,
                struct.calcsize("3i"),
            ),
        )
        row = self.owner.services.get("core")
        child = None if row is None else row.child
        if uid != CORE_UID or child is None or pid != child.pid or not self._alive(child):
            raise SupervisorError("model channel requires the actual serving Core process")
        return child

    def accept(self) -> None:
        connection, _address = self.server.accept()
        try:
            core = self._core(connection)
            if self.session is not None or self.owner.stopping_at is not None:
                raise SupervisorError("model channel already owned or stopping")
            connection.setblocking(False)  # noqa: FBT003 -- Native socket API.
            self.serial += 1
            self.session = _ModelSession(
                self,
                connection,
                core,
                self.serial,
                self.owner.clock.mono_ns() + self.policy.frame_timeout_ms * 1_000_000,
            )
            self.owner.selector.register(connection, selectors.EVENT_READ, self.session)
            self.session.registered = True
        except (OSError, ValueError):
            if self.session is not None and self.session.connection is connection:
                self.session = None
            connection.close()

    @staticmethod
    def _deadline(value: object) -> int:
        if type(value) is not int or not 0 < value <= (1 << 63) - 1:
            raise SupervisorError("original model deadline required")
        return value

    def _model_selection(
        self,
        request: dict[str, object],
        original: ServiceSpec,
    ) -> tuple[ServiceSpec, bytes, ModelWorkload]:
        fields = {"op", "deadline_ns", "cleanup_deadline_ns"}
        if set(request) not in (fields, fields | {"workload"}):
            raise SupervisorError("model open fields refused")
        value = request.get("workload", ModelWorkload.FINBERT.value)
        if type(value) is not str:
            raise SupervisorError("closed model workload required")
        workload = ModelWorkload(value)
        if workload is ModelWorkload.FINBERT and self.policy.metadata is not None:
            return original, self.policy.metadata, workload
        if workload is ModelWorkload.CHRONOS_BOLT and self.policy.chronos is not None:
            return self.policy.chronos.spec, self.policy.chronos.metadata, workload
        raise SupervisorError("requested model profile is unavailable")

    def _open(self, session: _ModelSession, request: dict[str, object], now: int) -> None:
        if session.incoming_fds:
            raise SupervisorError("model open refuses input rights")
        row = self.owner.services["lab"]
        original = row.spec
        selected, metadata, workload = self._model_selection(request, original)
        deadline = self._deadline(request["deadline_ns"])
        cleanup = self._deadline(request["cleanup_deadline_ns"])
        if (
            not now < deadline <= cleanup
            or row.child is not None
            or row.retiring_io is not None
            or row.cleanup_unconfirmed
            or now < row.retry_at
            or _SPAWN_CLEANUP_DEBT
        ):
            raise SupervisorError("model owner is not ready for one new batch")
        session.deadline, session.cleanup_deadline = deadline, cleanup
        session.model_metadata, session.model_workload = metadata, workload
        owned: list[int] = []
        try:
            lab_read, core_write = os.pipe2(os.O_CLOEXEC)
            owned.extend((lab_read, core_write))
            core_read, lab_write = os.pipe2(os.O_CLOEXEC)
            owned.extend((core_read, lab_write))
            session.descriptors.extend((core_read, core_write))
            owned.remove(core_read)
            owned.remove(core_write)
            row.spec = replace(
                selected, model_io_fds=(lab_read, lab_write), lab_sandbox=self.policy.model_sandbox
            )
            self.owner.start(row, now)
        finally:
            session.child = self.owner.services["lab"].child
            row.spec = original
            _model_close_fds(owned)
        if session.child is None:
            raise SupervisorError("model child ownership was not transferred")

    def _open_job(self, session: _ModelSession, request: dict[str, object], now: int) -> None:
        worker_request = request.get("worker_request_json")
        if (
            set(request) != {"op", "workload", "worker_request_json", "cleanup_deadline_ns"}
            or request["workload"] != "BACKTEST_JOB"
            or not isinstance(worker_request, str)
            or len(session.incoming_fds) != _JOB_INPUT_COUNT
            or self.policy.jobs is None
        ):
            raise SupervisorError("closed BACKTEST request and its two input rights required")
        cleanup = self._deadline(request["cleanup_deadline_ns"])
        row = self.owner.services["lab"]
        if (
            not now < cleanup
            or row.child is not None
            or row.retiring_io is not None
            or row.cleanup_unconfirmed
            or now < row.retry_at
            or _SPAWN_CLEANUP_DEBT
        ):
            raise SupervisorError("job owner is not ready for one new batch")
        # Adopt rights before any fallible operation. Both pipes and all received
        # inputs remain owned here until the original Supervisor.start handoff.
        owned, session.incoming_fds = session.incoming_fds, []
        original = row.spec
        session.cleanup_deadline = cleanup
        try:
            output_read, output_write = os.pipe2(os.O_CLOEXEC)
            owned.extend((output_read, output_write))
            stderr_read, stderr_write = os.pipe2(os.O_CLOEXEC)
            owned.extend((stderr_read, stderr_write))
            encoded = worker_request.encode("ascii")
            launch = self.policy.jobs.prepare(
                encoded,
                (owned[0], owned[1]),
                (output_write, stderr_write),
                cleanup_deadline_ns=cleanup,
                clock=self.owner.clock,
            )
            current = self.owner.clock.mono_ns()
            if (
                not current < launch.processing_deadline_ns
                or launch.cleanup_deadline_ns != cleanup
                or len(launch.metadata) > self.policy.control_max_bytes
            ):
                raise SupervisorError("job admission cannot refresh its original deadline")
            session.deadline = launch.delivery_deadline_ns
            session.public_metadata = launch.metadata
            session.descriptors.extend((output_read, stderr_read))
            owned.remove(output_read)
            owned.remove(stderr_read)
            row.spec = replace(
                original,
                argv=launch.argv,
                cwd=launch.cwd,
                nproc=launch.limits.processes,
                model_io_fds=None,
                lab_job_fds=(owned[0], owned[1], output_write, stderr_write),
                lab_limits=launch.limits,
                lab_sandbox=launch.lab_sandbox,
                event_archive_root=launch.event_archive_root,
            )
            self.owner.start(row, current)
        finally:
            session.child = self.owner.services["lab"].child
            row.spec = original
            _model_close_fds(owned)
        if session.child is None:
            raise SupervisorError("job child ownership was not transferred")
        # The child may finish before the next supervisor tick. Transfer its
        # result/error readers now, without claiming an observed Lab UID or
        # application readiness. The worker checks actual identity, limits and
        # both input hashes before execution; failures remain readable too.
        record = _model_object(launch.metadata)
        record.update(
            op="job_started",
            generation=session.generation,
            worker_pid=session.child.pid,
            worker_uid=None,
            requested_uid=LAB_UID,
            control_max_bytes=self.policy.control_max_bytes,
        )
        self._queue(session, record)
        session.opening = False
        self._flush(session)

    @staticmethod
    def _lab_identity(child: Child) -> bool:
        if not _ModelChannel._alive(child):
            return False
        try:
            descriptor = os.open(f"/proc/{child.pid}/status", os.O_RDONLY | os.O_CLOEXEC)
        except OSError:
            return False
        try:
            try:
                status = os.read(descriptor, READ_BYTES)
            except OSError:
                return False
        finally:
            try:
                os.close(descriptor)
            except OSError as failure:
                _SPAWN_CLEANUP_DEBT.append(("fd", descriptor))
                raise SupervisorError("model identity descriptor cleanup unconfirmed") from failure
        for line in status.splitlines():
            if line.startswith(b"Uid:"):
                return line.split()[1:] == [str(LAB_UID).encode()] * MODEL_UID_FIELDS
        return False

    def _queue(self, session: _ModelSession, record: dict[str, object]) -> None:
        payload = json.dumps(
            record, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
        if len(payload) > self.policy.control_max_bytes:
            raise SupervisorError("model control response exceeds its explicit bound")
        session.outgoing = payload + b"\n"
        events = selectors.EVENT_WRITE
        if not session.retiring:
            events |= selectors.EVENT_READ
        if session.registered:
            self.owner.selector.modify(session.connection, events, session)
        else:
            self.owner.selector.register(session.connection, events, session)
            session.registered = True

    def _pause(self, session: _ModelSession) -> None:
        if session.registered:
            self.owner.selector.unregister(session.connection)
            session.registered = False

    def _flush(self, session: _ModelSession) -> None:
        if not session.outgoing:
            return
        try:
            if session.descriptors:
                sent = session.connection.sendmsg(
                    [session.outgoing],
                    [
                        (
                            socket.SOL_SOCKET,
                            socket.SCM_RIGHTS,
                            struct.pack("2i", *session.descriptors),
                        )
                    ],
                )
                if sent > 0:
                    session.rights_delivered = True
                    _model_close_fds(session.descriptors)
            else:
                sent = session.connection.send(session.outgoing)
        except BlockingIOError:
            return
        if sent <= 0:
            raise SupervisorError("model control write did not complete")
        session.outgoing = session.outgoing[sent:]
        if not session.outgoing:
            if session.finishing:
                self._finish(session)
            elif session.retiring:
                self._pause(session)
            else:
                self.owner.selector.modify(session.connection, selectors.EVENT_READ, session)

    def _retire(self, session: _ModelSession, now: int) -> None:
        pending_job_rights = (
            session.public_metadata is not None
            and bool(session.outgoing)
            and not session.rights_delivered
            and self._alive(session.core)
        )
        if not session.retiring and not session.rights_delivered and not pending_job_rights:
            session.outgoing = b""  # No opened header without its actual descriptors.
        session.retiring = True
        session.pending.clear()
        if not session.outgoing:
            self._pause(session)
        if pending_job_rights:
            _model_close_fds(session.incoming_fds)
        else:
            session.descriptors.extend(session.incoming_fds)
            session.incoming_fds.clear()
            _model_close_fds(session.descriptors)
        row = self.owner.services["lab"]
        if row.child is not None and row.child is session.child:
            migration = self.owner._source_migration  # noqa: SLF001 -- Same native owner retains its model retirement latch.
            if self.owner.stopping_at is not None or (migration is not None and migration.latched):
                self.owner._terminate(row, now)  # noqa: SLF001 -- Terminate this same owned child without requesting a forbidden restart.
            else:
                self.owner.request_restart("lab", now)
            if row.kill_at is not None:
                row.kill_at = min(row.kill_at, session.cleanup_deadline or now)
                if now >= row.kill_at:
                    _signal_group(row.child.pid, signal.SIGKILL)

    def _retire_request(
        self,
        session: _ModelSession,
        request: dict[str, object],
        now: int,
    ) -> None:
        if set(request) != {"op", "generation", "worker_pid", "deadline_ns"}:
            raise SupervisorError("model retire fields refused")
        if (
            type(request["generation"]) is not int
            or type(request["worker_pid"]) is not int
            or request["generation"] != session.generation
            or session.child is None
            or request["worker_pid"] != session.child.pid
        ):
            raise SupervisorError("model retire generation differs")
        deadline = self._deadline(request["deadline_ns"])
        if not now < deadline <= session.cleanup_deadline:
            raise SupervisorError("model retirement cannot extend its original deadline")
        session.cleanup_deadline = deadline
        self._retire(session, now)

    def _operation(
        self,
        session: _ModelSession,
        request: dict[str, object],
        now: int,
    ) -> None:
        if session.opening and session.child is None and request.get("op") == "open":
            self._open(session, request, now)
        elif session.opening and session.child is None and request.get("op") == "open_job":
            self._open_job(session, request, now)
        elif not session.opening and request.get("op") == "retire":
            self._retire_request(session, request, now)
        else:
            raise SupervisorError("model control operation refused")

    def _receive(self, session: _ModelSession) -> bytes:
        """Retain every received right, including malformed/truncated frames."""
        data, ancillary, flags, _address = session.connection.recvmsg(
            self.policy.control_max_bytes + 2 - len(session.pending),
            socket.CMSG_SPACE(struct.calcsize("2i")),
            socket.MSG_CMSG_CLOEXEC,
        )
        invalid = bool(flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC))
        for level, kind, payload in ancillary:
            if level != socket.SOL_SOCKET or kind != socket.SCM_RIGHTS:
                invalid = True
                continue
            width = struct.calcsize("i")
            whole = len(payload) // width * width
            if whole:
                session.incoming_fds.extend(struct.unpack(f"{whole // width}i", payload[:whole]))
            if whole != len(payload):
                invalid = True
        if (
            invalid
            or len(session.incoming_fds) > _JOB_INPUT_COUNT
            or (session.incoming_fds and (not session.opening or session.child is not None))
        ):
            raise SupervisorError("model input rights or control frame refused")
        return data

    def event(self, session: _ModelSession) -> None:
        now = self.owner.clock.mono_ns()
        try:
            self._flush(session)
            if self.session is not session:
                return
            if session.retiring:
                return
            if self._core(session.connection) is not session.core:
                raise SupervisorError("model Core generation changed")
            data = self._receive(session)
            if not data:
                self._retire(session, now)
                return
            session.pending.extend(data)
            if b"\n" not in session.pending:
                if len(session.pending) > self.policy.control_max_bytes:
                    raise SupervisorError("model control frame exceeds its explicit bound")
                return
            line, tail = bytes(session.pending).split(b"\n", 1)
            session.pending.clear()
            if tail or len(line) > self.policy.control_max_bytes:
                raise SupervisorError("model control accepts one original operation at a time")
            self._operation(session, _model_object(line), now)
        except BlockingIOError:
            return
        except (OSError, ValueError) as failure:
            self.owner.logs.emit("lab", f"model channel HELD: {type(failure).__name__}", now)
            self._retire(session, now)

    def _finish(self, session: _ModelSession) -> None:
        session.descriptors.extend(session.incoming_fds)
        session.incoming_fds.clear()
        _model_close_fds(session.descriptors)
        self._pause(session)
        session.connection.close()
        if self.session is session:
            self.session = None

    def _terminal(
        self,
        session: _ModelSession,
        row: Runtime,
        now: int,
        *,
        core_alive: bool,
    ) -> None:
        if row.cleanup_unconfirmed or _SPAWN_CLEANUP_DEBT:
            raise SupervisorError("model physical cleanup unconfirmed")
        bound = session.cleanup_deadline or session.frame_deadline
        if not core_alive or now >= bound:
            self._finish(session)
            return
        if session.outgoing and not session.finishing:
            return  # Finish the opened frame before queuing the terminal proof.
        if not session.finishing:
            self._queue(
                session,
                {
                    "op": "retired",
                    "generation": session.generation,
                    "worker_pid": None if session.child is None else session.child.pid,
                    "complete": True,
                },
            )
            session.finishing = True

    def tick(self, now: int) -> None:
        session = self.session
        if session is None:
            return
        row = self.owner.services["lab"]
        core_alive = self._alive(session.core)
        if not core_alive:
            session.finishing = False
            session.outgoing = b""
        migration = self.owner._source_migration  # noqa: SLF001 -- The original owner fences model work when migration latches.
        if (
            self.owner.stopping_at is not None
            or (migration is not None and migration.latched)
            or not core_alive
        ):
            self._retire(session, now)
        if session.opening and session.child is None and now >= session.frame_deadline:
            self._finish(session)
            return
        if session.child is not None:
            if row.child is not session.child or now >= session.deadline:
                self._retire(session, now)
            elif session.opening and not session.retiring and self._lab_identity(session.child):
                self._publish_opened(session)
        if session.retiring and row.child is None and row.retiring_io is None:
            self._terminal(session, row, now, core_alive=core_alive)
            if self.session is not session:
                return
        try:
            self._flush(session)
        except (OSError, ValueError):
            if session.finishing:
                self._finish(session)  # Physical cleanup is proved; a lost peer receives no ACK.
            else:
                self._retire(session, now)

    def _publish_opened(self, session: _ModelSession) -> None:
        if (
            session.model_metadata is None
            or session.model_workload is None
            or session.child is None
        ):
            raise SupervisorError("actual model publication metadata is missing")
        record = _model_object(session.model_metadata)
        if session.model_workload is ModelWorkload.CHRONOS_BOLT:
            record["workload"] = session.model_workload.value
        record.update(
            op="opened",
            generation=session.generation,
            worker_uid=LAB_UID,
            worker_pid=session.child.pid,
            control_max_bytes=self.policy.control_max_bytes,
        )
        self._queue(session, record)
        session.opening = False

    def close(self) -> None:
        self.tick(self.owner.clock.mono_ns())
        if self.session is not None:
            raise SupervisorError("model session cleanup unconfirmed")
        self.owner.selector.unregister(self.server)
        self.server.close()
        info = self.path.lstat()
        if (info.st_dev, info.st_ino) != self.identity:
            raise SupervisorError("model endpoint identity refused")
        self.path.unlink()

    def quiescent(self) -> bool:
        row = self.owner.services["lab"]
        return (
            self.session is None
            and row.child is None
            and row.retiring_io is None
            and not row.cleanup_unconfirmed
            and not _SPAWN_CLEANUP_DEBT
        )


@dataclass(slots=True)
class _InstallationRun:
    child: Child
    generation: HelperGeneration
    retained: InstallationLease | None
    started: int
    deadline: int
    pending: bytearray = field(default_factory=bytearray)
    wait_status: int | None = None
    eof: bool = False
    cancelled_at: int | None = None
    cleanup_deadline: int | None = None
    descendants: dict[int, int] = field(default_factory=dict)


SBOX_SOURCE_CONTROL: Final = Path("/data/root-control/si9-source-preparation")
_SOURCE_VERBS: Final = frozenset({"core-key-borrow", "sbox-source-prepare", "sbox-source-status"})
_SOURCE_OUTPUT: Final = re.compile(
    rb"vault source prepared: generation ([0-9]{1,20}); changed=(True|False)\n\Z"
)


@dataclass(slots=True)
class _SourceRun:
    group: _HelperGroup
    child: Child | None = None
    pending: bytearray = field(default_factory=bytearray)
    eof: bool = False
    status: int | None = None
    closed: bool = False
    close_attempted: bool = False


class _SourceMigration:
    """PID1-owned interim migration; all remote inputs are closed verbs only.

    The immutable Root intent is an irreversible legacy restart hold, not a
    current-source, initialized-slot or future keyless architecture permission.
    """

    def __init__(
        self, owner: Supervisor, directory: SafeDirectory, preparation: ServiceSpec | None
    ) -> None:
        if (
            os.getresuid() != (0, 0, 0)
            or type(directory) is not SafeDirectory
            or directory.path != SBOX_SOURCE_CONTROL
            or directory.uid != 0
        ):
            raise SupervisorError("source migration native Root control required")
        directory.check()
        if not source_private_mount():
            raise SupervisorError("source migration private mount unavailable")
        for path in (Path("/"), Path("/data"), SBOX_SOURCE_CONTROL.parent, SBOX_SOURCE_CONTROL):
            info = path.lstat()
            if (
                path.resolve(strict=True) != path
                or not stat.S_ISDIR(info.st_mode)
                or (info.st_uid, info.st_gid) != (0, 0)
                or info.st_mode & 0o022
                or (
                    path in {SBOX_SOURCE_CONTROL.parent, SBOX_SOURCE_CONTROL}
                    and stat.S_IMODE(info.st_mode) != _SOURCE_DIRECTORY_MODE
                )
            ):
                raise SupervisorError("source migration private ancestry refused")
        core = owner.services.get("core")
        if preparation is not None and (
            core is None
            or type(preparation) is not ServiceSpec
            or preparation.name != "core"
            or preparation.cwd != core.spec.cwd
            or preparation.supplementary_groups != core.spec.supplementary_groups
            or preparation.listener_fd is not None
            or preparation.nproc != core.spec.nproc
            or preparation.argv
            != (
                core.spec.argv[0],
                "-I",
                "-m",
                "trader.admin.vault",
                "--vault-key-fd",
                "3",
                "vault",
                "backup",
                "--prepare-sbox-import",
            )
        ):
            raise SupervisorError("source preparation fixed service refused")
        self.owner, self.directory, self.preparation = owner, directory, preparation
        self.borrowers: dict[int, tuple[int, tuple[int, int, int, int]]] = {}
        self.groups: dict[str, _HelperGroup] = {}
        self.run: _SourceRun | None = None
        self.operation: str | None = None
        self.generation: int | None = None
        self.stage = "UNARMED"
        self.latched = False
        self.admitted = False
        self.borrower_cleanup_unconfirmed = False
        self.group_cleanup_unconfirmed = False
        try:
            raw = directory.read("intent.json", CONTROL_LIMIT, mode=0o400)
        except (OSError, SupervisorError):
            raw = b""  # Unknown absence is a hold, never a fresh legacy admission.
        if raw is not None:
            self.latched, self.stage = True, "UNKNOWN_HELD"
            try:
                value = _object(raw)
                operation = value.get("operation_id")
                if type(operation) is str and re.fullmatch(r"[0-9a-f]{32}", operation):
                    self.operation = operation
            except SupervisorError:
                pass  # Corrupt intent still holds; it cannot authorize recovery or effects.

    def status(self, *, accepted: bool) -> dict[str, object]:
        return {
            "format": "trader.vps.sbox-source.v1",
            "operation_id": self.operation,
            "stage": self.stage,
            "generation": self.generation,
            "accepted": accepted,
        }

    def _fact(self, name: str, fields: Mapping[str, object]) -> None:
        if name not in {"intent", "quiesced", "started", "prepared", "unknown"}:
            raise SupervisorError("source progress vocabulary refused")
        raw = (
            json.dumps(
                dict(fields), sort_keys=True, separators=(",", ":"), allow_nan=False
            ).encode()
            + b"\n"
        )
        if len(raw) > CONTROL_LIMIT:
            raise SupervisorError("source progress bound refused")
        target = name + ".json"
        previous = self.directory.read(target, CONTROL_LIMIT, mode=0o400)
        if previous is not None:
            if previous != raw:
                raise SupervisorError("source progress is immutable")
            return
        self.directory.write(target, raw, mode=0o400)
        if self.directory.read(target, CONTROL_LIMIT, mode=0o400) != raw:
            raise SupervisorError("source progress publication unconfirmed")

    def unknown(self) -> None:
        self.latched, self.stage = True, "UNKNOWN_HELD"
        run = self.run
        if run is not None and run.child is not None and not run.closed:
            # A refusal never abandons our real prep child. Killing is not reaping:
            # the same native group/EOF owner remains held until physical retirement.
            with suppress(OSError, SupervisorError):
                run.group.kill()
        if self.operation is not None and self.admitted:
            with suppress(OSError, SupervisorError):
                self._fact(
                    "unknown",
                    {"format": "trader.vps.sbox-source-unknown.v1", "operation_id": self.operation},
                )

    def register(self, pid: int, birth: tuple[int, int, int, int], descriptor: int) -> None:
        retained = False
        try:
            self.directory.check()
            if self.latched or self.owner.stopping_at is not None:
                raise SupervisorError("source migration blocks new key borrowing")
            if pid in self.borrowers:
                if self.borrowers[pid][1] != birth:
                    raise SupervisorError("source borrower generation differs")
            else:
                self.borrowers[pid] = descriptor, birth
                retained = True
        finally:
            if not retained:
                try:
                    os.close(descriptor)  # One attempt, including refusal; no numeric retry.
                except OSError:
                    self.borrower_cleanup_unconfirmed = True
                    self.unknown()
                    raise

    def retire_borrowers(self) -> None:
        for pid, (descriptor, _birth) in tuple(self.borrowers.items()):
            if _source_pidfd_terminal(descriptor):
                del self.borrowers[pid]
                try:
                    os.close(descriptor)
                except OSError:
                    self.borrower_cleanup_unconfirmed = True
                    self.unknown()  # Never retry an uncertain numeric FD after reuse.

    def begin(self, now: int) -> bool:
        if self.latched:
            return True  # Retained observation only; NEVER re-execute an interrupted attempt.
        if (
            self.preparation is None
            or self.owner.stopping_at is not None
            or not self.owner._pid_receipt_confirmed  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
        ):
            return False
        self.latched = True  # The single Root event owner fences starts and borrows immediately.
        try:
            self.operation = os.urandom(16).hex()
            # The existing IMAGE tuple carries parent PID, not native UID.
            boot, pid, ticks, parent, namespace = image_role_identity(os.getpid())
            view = _ProcCensus()
            try:
                process, uids = _source_process(view, pid)
            finally:
                view.close()
            if uids != (0, 0, 0, 0) or process[0] != parent or process[3] != ticks:
                raise SupervisorError("source intent native owner differs")  # noqa: TRY301 -- Refusal stays inside this owned transaction and its fixed error boundary.
            self._fact(
                "intent",
                {
                    "format": "trader.vps.si9-source-intent.v1",
                    "operation_id": self.operation,
                    "boot_id": boot,
                    "namespace": namespace,
                    "supervisor_pid": pid,
                    "supervisor_start_ticks": ticks,
                    "release": str(self.preparation.cwd),
                },
            )
            self.admitted, self.stage = True, "QUIESCING"
            for name in ("core", "portal"):
                row = self.owner.services.get(name)
                if row is None or row.child is None:
                    continue
                child = row.child  # Exact originally spawned, still-unreaped Runtime child.
                group = _HelperGroup()
                self.groups[name] = group
                group.birth(child.pid)
                group.bind()
                if row.child is not child:
                    raise SupervisorError("source product owner changed")  # noqa: TRY301 -- Refusal stays inside this owned transaction and its fixed error boundary.
        except (OSError, SupervisorError):
            self.unknown()
        if self.admitted:
            self.owner._requested_restarts.difference_update({"core", "portal"})  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
            for name in ("core", "portal"):
                row = self.owner.services.get(name)
                if row is not None:
                    self.owner._terminate(row, now)  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
        return self.admitted

    def held_leaders(self) -> set[int]:
        return {group.pid for group in self.groups.values() if group.pid is not None}

    def consumed(self, pid: int, status: int) -> bool:
        for name, group in tuple(self.groups.items()):
            if pid == group.pid:
                # Actual waitpid truth is retained before fallible FD retirement.
                if name == "preparation":
                    if self.run is None:
                        self.group_cleanup_unconfirmed = True
                        self.unknown()
                    else:
                        self.run.status = status
                try:
                    group.consumed(pid)
                    group.close()
                except (OSError, SupervisorError):
                    self.group_cleanup_unconfirmed = True
                    self.unknown()
                if not group.members:
                    del self.groups[name]  # Never retry a retired numeric descriptor.
                return name == "preparation"  # Existing Runtime cleanup must still execute.
            if pid in group.members:
                try:
                    group.consumed(pid)
                except OSError:
                    self.group_cleanup_unconfirmed = True
                    self.unknown()
                return True
        return False

    def reap(self, now: int) -> None:
        for name, group in tuple(self.groups.items()):
            try:
                if group.pid is None:
                    # The original fork primitive did not publish a child birth.
                    # A recorded failed birth remains owned through its group.pid.
                    if group.members:
                        raise SupervisorError("source child birth unconfirmed")  # noqa: TRY301 -- Refusal stays inside this owned transaction and its fixed error boundary.
                    del self.groups[name]
                    if name == "preparation" and self.run is not None and self.run.child is None:
                        self.run.closed = True
                    continue
                if not group.observe_terminal():
                    continue
                group.kill()
                group.capture()
                for pid in tuple(group.members):
                    observed = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                    if observed is not None:
                        self.owner._consume_child(pid, now)  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
                group.capture()
                if not group.members and group.pid is not None:
                    self.owner._consume_child(group.pid, now)  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
            except (OSError, SupervisorError):
                self.unknown()  # No numeric/UID-wide fallback, adoption or invented reap.

    def drain(self) -> None:
        run = self.run
        if run is None or run.child is None or run.close_attempted:
            return
        try:
            while True:
                try:
                    piece = os.read(run.child.log_fd, READ_BYTES)
                except BlockingIOError:
                    break
                if not piece:
                    run.eof = True
                    break
                if len(run.pending) + len(piece) > CONTROL_LIMIT:
                    raise SupervisorError("source preparation output bound refused")  # noqa: TRY301 -- Refusal stays inside this owned transaction and its fixed error boundary.
                run.pending.extend(piece)
        except (OSError, SupervisorError):
            self.unknown()

    def _start_preparation(self) -> None:
        if self.preparation is None or self.run is not None:
            raise SupervisorError("source preparation owner refused")
        self._fact(
            "started",
            {"format": "trader.vps.sbox-source-started.v1", "operation_id": self.operation},
        )
        group = _HelperGroup()
        self.groups["preparation"] = group
        self.run = _SourceRun(group)
        incoming = self.owner.keys.pipe(uid=CORE_UID)
        try:
            child = _fork_exec(
                self.preparation.command(),
                self.preparation.cwd,
                self.preparation.environment(),
                incoming,
                helper_group=group,
            )
            self.run.child = child
            self.owner.selector.register(child.log_fd, selectors.EVENT_READ, self.run)
            # Birth/pidfd ownership is already retained. The child may not have
            # executed setsid yet; terminal observation binds the held anchor
            # before any descendant census/cleanup. Never invent group readiness.
            self.stage = "PREPARING"
        except BaseException:
            if group.start is not None:
                # The original spawn primitive can fail during rollback/FD close.
                # Without a distinct clean receipt, never infer retirement from
                # an empty numeric PID slot after a real birth.
                self.group_cleanup_unconfirmed = True
            raise
        finally:
            try:
                os.close(incoming)
            except OSError:
                self.group_cleanup_unconfirmed = True
                raise

    def _retire_output(self) -> None:
        run = self.run
        if run is None or run.child is None or run.close_attempted or run.status is None:
            return
        self.drain()
        if not run.eof:
            return
        run.close_attempted = True
        descriptor, run.child.log_fd = run.child.log_fd, -1
        failed = False
        try:
            self.owner.selector.unregister(descriptor)
        except (KeyError, OSError, ValueError):
            failed = True
        for fd in (descriptor, run.child.ready_fd, run.child.pid_fd):
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    failed = True
        run.child.ready_fd = run.child.pid_fd = None
        run.closed = not failed
        if failed:
            self.unknown()

    def tick(self) -> None:
        try:
            self.directory.check()
            self.retire_borrowers()
            if self.stage == "QUIESCING":
                if (
                    self.groups
                    or self.borrowers
                    or self.borrower_cleanup_unconfirmed
                    or (
                        self.owner._model_channel is not None  # noqa: SLF001 -- Same native owner, actual borrowed Lab lifetime.
                        and not self.owner._model_channel.quiescent()  # noqa: SLF001 -- Same native owner, actual borrowed Lab lifetime.
                    )
                    or any(
                        row.child is not None
                        for name, row in self.owner.services.items()
                        if name in {"core", "portal"}
                    )
                ):
                    return
                if (
                    self.owner._installation_run is not None  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
                    or self.owner._helper_group is not None  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
                    or _source_core_census()
                ):
                    raise SupervisorError("source quiescence has unexplained work")  # noqa: TRY301 -- Refusal stays inside this owned transaction and its fixed error boundary.
                self._fact(
                    "quiesced",
                    {
                        "format": "trader.vps.sbox-source-quiesced.v1",
                        "operation_id": self.operation,
                    },
                )
                self._start_preparation()
            self._retire_output()
            run = self.run
            if self.stage != "PREPARING" or run is None or run.status is None or not run.closed:
                return
            if (
                self.groups
                or _source_core_census()
                or not os.WIFEXITED(run.status)
                or os.WEXITSTATUS(run.status) != 0
            ):
                raise SupervisorError("source preparation completion unconfirmed")  # noqa: TRY301 -- Refusal stays inside this owned transaction and its fixed error boundary.
            output = _SOURCE_OUTPUT.fullmatch(bytes(run.pending))
            if output is None or int(output[1]) > 2**64 - 1:
                raise SupervisorError("source preparation result refused")  # noqa: TRY301 -- Refusal stays inside this owned transaction and its fixed error boundary.
            directory = SafeDirectory(Path("/data/vault"), CORE_UID)
            try:
                directory.target("vault.tv1", mode=0o600)
                directory.target("vault.lock", mode=0o600)
                info = os.stat("vault.tv1", dir_fd=directory.fd, follow_symlinks=False)
                lock = os.stat("vault.lock", dir_fd=directory.fd, follow_symlinks=False)
                if (
                    os.fstat(directory.fd).st_gid != CORE_UID
                    or lock.st_gid != CORE_UID
                    or lock.st_size != 0
                    or info.st_gid != CORE_UID
                    or not 0 < info.st_size <= 1024 * 1024
                ):
                    raise SupervisorError("source prepared inode refused")
            finally:
                directory.close()
            generation = int(output[1])
            self._fact(
                "prepared",
                {
                    "format": "trader.vps.sbox-source-prepared.v1",
                    "operation_id": self.operation,
                    "generation": generation,
                    "raw_wait_status": run.status,
                },
            )
            self.generation, self.stage = generation, "PREPARED"
        except (OSError, SupervisorError):
            self.unknown()

    def close(self) -> None:
        self.retire_borrowers()
        self._retire_output()
        if (
            self.borrowers
            or self.borrower_cleanup_unconfirmed
            or self.group_cleanup_unconfirmed
            or self.groups
            or (self.run is not None and not self.run.closed)
        ):
            raise SupervisorError("source migration physical cleanup unconfirmed")

    def can_close(self) -> bool:
        try:
            self.close()
        except (OSError, SupervisorError):
            return False
        return True


class Supervisor:
    """Single-threaded real process owner; IMAGE supplies verified release declarations."""

    def __init__(  # noqa: PLR0913, PLR0915 -- Explicit native graph and lifetime inputs; no passing defaults.
        self,
        services: Sequence[ServiceSpec],
        *,
        clock: Clock,
        keys: KeyPayload,
        run: SafeDirectory,
        logs: LogSink,
        state: SafeDirectory,
        heartbeat: SafeDirectory | None,
        build_utc_ns: int,
        watchdog_poll_s: int | None,
        jitter: Callable[[], float] | None = None,
        helper_cleanup_timeout_ms: int | None = None,
        installation_owner: InstallationOwner | None = None,
        _maintenance: bool = False,
    ) -> None:
        if (
            not services
            or services[0].name != "sshd"
            or len({item.name for item in services}) != len(services)
        ):
            raise SupervisorError("sshd-first unique services required")
        if any(item.name == "core" for item in services) and (
            heartbeat is None or type(watchdog_poll_s) is not int or watchdog_poll_s <= 0
        ):
            raise SupervisorError("explicit watchdog delivery required")
        if type(build_utc_ns) is not int or build_utc_ns < 0:
            raise SupervisorError("release build time refused")
        if helper_cleanup_timeout_ms is not None and (
            type(helper_cleanup_timeout_ms) is not int
            or not 1 <= helper_cleanup_timeout_ms <= _HELPER_CLEANUP_MAX_MS
            or sum(spec.name == "brain-helper" for spec in services) != 1
            or any(spec.name in {"core", "portal"} for spec in services)
            or next(spec for spec in services if spec.name == "brain-helper").argv[-2:]
            != ("--ready-fd", str(HELPER_READY_FD))
        ):
            raise SupervisorError("helper readiness composition refused")
        if installation_owner is not None:
            limits = (
                installation_owner.observation_max_age_ms,
                installation_owner.version_timeout_ms,
                installation_owner.version_frame_timeout_ms,
                installation_owner.version_cleanup_timeout_ms,
                installation_owner.helper_cleanup_timeout_ms,
            )
            if (
                helper_cleanup_timeout_ms is None
                or any(
                    type(value) is not int or not 0 < value <= _HELPER_CLEANUP_MAX_MS
                    for value in limits
                )
                or installation_owner.helper_cleanup_timeout_ms != helper_cleanup_timeout_ms
            ):
                raise SupervisorError("installation policy composition refused")
        if type(_maintenance) is not bool:
            raise SupervisorError("maintenance mode refused")
        if _maintenance:
            self._maintenance_inputs(services, run, state, heartbeat, watchdog_poll_s)
        elif not logs.persistence_confirmed:
            raise SupervisorError("ordinary supervisor requires persistent logs")
        self._maintenance = _maintenance
        self._pid_receipt_confirmed = True
        self._portal_tls: PortalTlsOwner | None = None
        self._model_channel: _ModelChannel | None = None
        self.services = {spec.name: Runtime(spec) for spec in services}
        self.clock, self.keys, self.run_dir = clock, keys, run
        self.logs, self.state_dir, self.heartbeat = logs, state, heartbeat
        self.poll_ns = None if watchdog_poll_s is None else watchdog_poll_s * NS
        self.jitter = random.SystemRandom().random if jitter is None else jitter
        persisted = 0 if _maintenance else _persisted_mark(state)
        # A refused Core-writable mark holds product starts for this supervisor's
        # lifetime and is never rewritten; a failed mark write holds them until a
        # later write succeeds. Neither stops sshd nor touches a running child.
        self._mark_refused, self._mark_unwritten = persisted is None, False
        now = clock.mono_ns()
        self.gate = ClockGate(max(build_utc_ns, persisted or 0), now)
        self.mark = persisted or 0
        if self._mark_refused:
            self._log_mark_held(now)
        self.next_mark, self.next_status, self.next_watchdog = now, now, now
        self.stopping_at: int | None = None
        self.ssh_stop_at: int | None = None
        self.selector = selectors.DefaultSelector()
        self.control: socket.socket | None = None
        self.control_identity: tuple[int, int] | None = None
        self._requested_restarts: set[str] = set()
        self.helper_timeout_ns = (
            None if helper_cleanup_timeout_ms is None else helper_cleanup_timeout_ms * 1_000_000
        )
        self._helper_barrier: _HelperBarrier | None = None
        self._helper_group: _HelperGroup | None = None
        self._helper_cleanup_until: int | None = None
        self._helper_cleanup_held = False
        self._installation_owner = installation_owner
        self._installation_run: _InstallationRun | None = None
        self._installation_lease: InstallationLease | None = None
        # Last fully accepted same-generation code facts for private compare/delete
        # provenance. This never grants admission or suppresses a required retry.
        self._installation_publication: InstallationLease | None = None
        self._installation_generation: HelperGeneration | None = None
        self._installation_retry_at = now
        self._installation_held = False
        self._source_migration: _SourceMigration | None = None
        self._release_enabled = False
        self._release_cli_only = False
        self._release_run: _ReleaseRun | None = None
        self._release_result: dict[str, object] | None = None

    def bind_model_channel(self, policy: ModelPolicy) -> None:
        """Bind the narrow advisory channel to this original supervised Core/Lab graph."""
        if (
            os.geteuid() != 0
            or self._maintenance
            or self._model_channel is not None
            or "core" not in self.services
            or "lab" not in self.services
        ):
            raise SupervisorError("model channel composition refused")
        self._model_channel = _ModelChannel(self, policy)

    def bind_release_channel(self, *, cli_only: bool = False) -> None:
        """IMAGE binds the original VPS channel or a brain CLI-only channel."""
        if (
            os.getresuid() != (0, 0, 0)
            or self.control is not None
            or self._release_enabled
            or (
                not _brain_role_shape(tuple(row.spec for row in self.services.values()))
                if cli_only
                else bool(set(self.services) - {"sshd", "core", "portal", "lab"})
            )
            or any(row.child is not None for row in self.services.values())
        ):
            raise SupervisorError("release binding stage refused")
        self.run_dir.check()
        self._release_enabled = True
        self._release_cli_only = cli_only

    def _release_request(self, fields: dict[str, object], now: int) -> dict[str, object]:
        key = _release_key(fields)
        if (
            not self._release_enabled
            or (self._release_cli_only and key[1] != "cli-install")
            or self.stopping_at is not None
            or (self._source_migration is not None and self._source_migration.latched)
        ):
            raise SupervisorError("release channel unavailable")
        self.run_dir.check()
        current = self._release_run
        if current is not None:
            if current.key != key:
                raise SupervisorError("release slot busy")
            return _release_answer(key, "PENDING", "OWNED_CHILD_PENDING", None)
        prior = self._release_result
        if prior is not None and prior["request_id"] == key[0]:
            if tuple(prior.get(name) for name in _release_identity_names(key[1])) != key:
                raise SupervisorError("release request collision")
            return prior.copy()
        if fields["verb"] == "release.poll":
            raise SupervisorError("release operation unknown")
        run = _ReleaseRun(key, now, _HelperGroup())
        self._release_run = run  # Birth/rollback debt is retained even if fork setup refuses.
        try:
            run.child = _fork_exec(
                (
                    "/usr/local/bin/python3",
                    "-I",
                    "-B",
                    "/usr/local/lib/trader-vps/supervisor_image.py",
                    "--release-job",
                    key[1],
                    key[2],
                    key[3],
                    key[0],
                ),
                Path("/"),
                _ENV | {"HOME": "/"},
                None,
                track_pidfd=True,
                helper_group=run.group,
            )
        except BaseException:
            run.failed = True
            if run.group.pid is None:
                self._release_run = None
            raise
        return _release_answer(key, "PENDING", "OWNED_CHILD_PENDING", None)

    def _release_tick(self, now: int) -> None:  # noqa: C901, PLR0912, PLR0915 -- One native child/group/pipe/reap lifecycle.
        run = self._release_run
        if run is not None and run.reaped:
            self._release_retire(run)
            return
        if run is None:
            return
        if now < run.previous:
            run.failed = True
        run.previous = now
        if self.stopping_at is not None or now - run.started >= _RELEASE_SECONDS * NS:
            run.failed = True
        child = run.child
        if child is not None and not run.eof:
            for _ in range(4):
                try:
                    part = os.read(child.log_fd, READ_BYTES)
                except BlockingIOError:
                    break
                if not part:
                    run.eof = True
                    break
                if len(run.pending) + len(part) > _RELEASE_OUTPUT:
                    run.failed = True
                elif not run.failed:
                    run.pending.extend(part)
        group = run.group
        if group.pid is None:
            raise SupervisorError("release child ownership lost")
        if not group.bound and not group.terminal:
            # The original child may not have entered setsid yet; never signal a foreign group.
            with suppress(SupervisorError):
                group.bind()
        if not run.failed and run.key[1] == "selfcheck" and run.executable_fd < 0:
            _release_exec_probe(run)
        if run.failed:
            group.kill()
        if not group.observe_terminal():
            return
        group.kill()  # Held leader anchors the exact original group until the census/reap ends.
        children = group.capture()
        for pid, (descriptor, _record) in tuple(group.members.items()):
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(descriptor, signal.SIGKILL)
            observed = os.waitid(os.P_PIDFD, descriptor, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            if observed is not None:
                os.waitpid(pid, 0)
                group.consumed(pid)
        remaining = group.capture()
        if group.members or any(
            pid != group.pid and record[1:3] == (group.pid, group.pid)
            for pid, record in remaining.items()
        ):
            return
        del children
        # UID is native /proc metadata of our held, unreaped exact birth, never frame DATA.
        view = _ProcCensus()
        view_primary: BaseException | None = None
        try:
            birth, uids = _source_process(view, group.pid)
        except BaseException as failure:
            view_primary = failure
            raise
        finally:
            descriptor = view.fd
            try:
                view.close()
            except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                run.failed = True
                run.retirement_unknown["terminal proc view"] = descriptor
                run.retirement_errors.append(("terminal proc view", failure))
                if view_primary is None:
                    view_primary = failure
                elif view_primary is not failure:
                    view_primary.add_note("release secondary cleanup failure: terminal proc view")
                vars(view_primary)["release_cleanup_errors"] = tuple(run.retirement_errors)
                run.retirement_primary = view_primary
                raise view_primary from None
        if birth[0] != os.getpid() or birth[3] != group.start:
            run.failed = True
        pid = group.pid
        _, wait_status = os.waitpid(pid, 0)
        # Native reap permanently retires numeric authority BEFORE fallible IO cleanup.
        run.reaped, run.wait_status, run.uids = True, wait_status, uids
        try:
            group.consumed(pid)
        except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
            run.failed = True
            run.retirement_primary = failure
            run.retirement_errors.append(("leader consumed", failure))
        finally:
            group.pid, group.bound = None, False
        self._release_retire(run)

    def _release_retire(self, run: _ReleaseRun) -> None:  # noqa: C901, PLR0912, PLR0915 -- Finite original source and owned resource lifecycle.
        if not run.reaped or self._release_run is not run:
            raise SupervisorError("release retirement stage refused")
        if run.retirement_started:
            # Unknown close debt is never retried against a possibly reused numeric FD.
            if run.retirement_primary is not None:
                raise run.retirement_primary
            raise SupervisorError("release cleanup unconfirmed")
        run.retirement_started = True
        primary = run.retirement_primary

        def failed(phase: str, failure: BaseException) -> None:
            nonlocal primary
            run.failed = True
            run.retirement_errors.append((phase, failure))
            if primary is None:
                primary = failure
            vars(primary).setdefault("release_cleanup_primary_phase", phase)
            if primary is not failure:
                primary.add_note("release secondary cleanup failure: " + phase)
                previous = vars(primary).get("release_cleanup_errors", ())
                if type(previous) is not tuple:
                    previous = ()
                vars(primary)["release_cleanup_errors"] = (*previous, (phase, failure))
            run.retirement_primary = primary

        descriptor = run.group.pidfd
        run.retirement_unknown["group pidfd"] = -1 if descriptor is None else descriptor
        try:
            run.group.close()
        except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
            failed("group pidfd", failure)
        else:
            del run.retirement_unknown["group pidfd"]
        child = run.child
        if child is None:
            run.failed = True
        else:
            if child.log_fd >= 0 and not run.eof:
                try:
                    for _ in range(4):
                        part = os.read(child.log_fd, READ_BYTES)
                        if not part:
                            run.eof = True
                            break
                        if len(run.pending) + len(part) <= _RELEASE_OUTPUT:
                            run.pending.extend(part)
                        else:
                            run.failed = True
                except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                    failed("log drain", failure)
            descriptor, child.log_fd = child.log_fd, -1
            if descriptor >= 0:
                run.retirement_unknown["log fd"] = descriptor
                try:
                    os.close(descriptor)
                except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                    failed("log fd", failure)
                else:
                    del run.retirement_unknown["log fd"]
            for name in ("ready_fd", "pid_fd"):
                descriptor = getattr(child, name)
                setattr(child, name, None)
                if descriptor is not None:
                    run.retirement_unknown[name] = descriptor
                    try:
                        os.close(descriptor)
                    except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                        failed(name, failure)
                    else:
                        del run.retirement_unknown[name]
        descriptor, run.executable_fd = run.executable_fd, -1
        if descriptor >= 0:
            try:
                if _release_file_identity(os.fstat(descriptor)) != run.executable_identity:
                    run.failed = True
            except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                failed("executable identity", failure)
            run.retirement_unknown["executable fd"] = descriptor
            try:
                os.close(descriptor)
            except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                failed("executable fd", failure)
            else:
                del run.retirement_unknown["executable fd"]
        if primary is not None:
            raise primary
        if run.uids is None or run.wait_status is None:
            missing = SupervisorError("release native result unavailable")
            failed("native result", missing)
            raise missing
        try:
            result = _release_finish(run, run.uids, os.waitstatus_to_exitcode(run.wait_status))
        except BaseException as failure:
            failed("result construction", failure)
            raise
        self._release_result = result
        self._release_run = None

    def _abort_release(self) -> None:
        run = self._release_run
        if run is None:
            return
        run.failed = True
        began = self.clock.mono_ns()
        deadline = began + APPLICATION_GRACE * NS
        if self.stopping_at is not None:
            deadline = min(deadline, self.stopping_at + APPLICATION_GRACE * NS)
        while self._release_owned():
            now = self.clock.mono_ns()
            self._release_tick(now)
            if not self._release_owned():
                return
            if now < began or now >= deadline:
                raise SupervisorError("release cleanup unconfirmed")
            select.select([], [], [], min(1, (deadline - now) / NS))

    def _release_owned(self) -> bool:
        return self._release_run is not None

    def bind_sbox_source(self, directory: SafeDirectory, preparation: ServiceSpec | None) -> None:
        """Actual IMAGE binds private custody before any service is started/listened.

        No remote request supplies either resource. The fixed service is checked
        against the already selected Core declaration; construction is not proof
        of quiescence, completion or permission to import.
        """
        if (
            self._source_migration is not None
            or self.control is not None
            or any(row.child is not None for row in self.services.values())
            or set(self.services) - {"sshd", "core", "portal", "lab"}
        ):
            raise SupervisorError("source migration binding stage refused")
        self._source_migration = _SourceMigration(self, directory, preparation)

    @staticmethod
    def _maintenance_inputs(
        services: Sequence[ServiceSpec],
        run: SafeDirectory,
        state: SafeDirectory,
        heartbeat: SafeDirectory | None,
        poll: int | None,
    ) -> None:
        allowed = {
            _BRAIN_SSH_ARGV,
            ("/usr/sbin/sshd", "-D", "-e"),
            ("/usr/sbin/sshd", "-D", "-e", "-o", "StrictModes=no"),
        }
        if (
            len(services) != 1
            or type(services[0]) is not ServiceSpec
            or services[0].name != "sshd"
            or services[0].argv not in allowed
            or services[0].cwd != Path("/")
            or services[0].supplementary_groups
            or services[0].listener_fd is not None
            or type(run) is not SafeDirectory
            or run is not state
            or run.uid != 0
            or heartbeat is not None
            or poll is not None
        ):
            raise SupervisorError("maintenance requires native Root control and SSH only")
        services[0].__post_init__()
        run.check()

    @classmethod
    def for_maintenance(
        cls,
        ssh: ServiceSpec,
        *,
        clock: Clock,
        keys: KeyPayload,
        run: SafeDirectory,
        logs: LogSink,
    ) -> Supervisor:
        """One actual Root-owned maintenance graph; never a product admission API."""
        return cls(
            (ssh,),
            clock=clock,
            keys=keys,
            run=run,
            logs=logs,
            state=run,
            heartbeat=None,
            build_utc_ns=0,
            watchdog_poll_s=None,
            _maintenance=True,
        )

    def bind_portal_tls(self, owner: PortalTlsOwner) -> None:
        """Internal IMAGE composition, no socket/CLI/UID permission change."""
        if self._portal_tls is not None or self._maintenance or "portal" not in self.services:
            raise SupervisorError("Portal TLS owner composition refused")
        self._portal_tls = owner

    def _start_portal(self, runtime: Runtime, now: int) -> None:
        owner = self._portal_tls
        if owner is None or not owner.ready(self.clock.wall_ns()):
            raise SupervisorError("Portal TLS native owner unavailable")
        descriptor = owner.lease()
        primary: BaseException | None = None
        try:
            group = owner.before_portal_birth(descriptor)
            child = _fork_exec(
                runtime.spec.command(),
                runtime.spec.cwd,
                runtime.spec.environment(),
                None,
                helper_group=group,
                track_pidfd=True,
                private_read=descriptor,
            )
            # Actual Runtime ownership precedes every independent cleanup/selector effect.
            runtime.child, runtime.started, runtime.state = child, now, State.RUNNING
            runtime.kill_at = None
            owner.transfer_portal_birth(group)
            self.selector.register(child.log_fd, selectors.EVENT_READ, runtime)
            self.logs.emit("portal", "state RUNNING", now, transition=True)
        except BaseException as failure:
            owner.spawn_failed(failure)
            primary = failure
            raise
        finally:
            try:
                owner.release(descriptor)
            except BaseException as cleanup:
                if primary is not None:
                    raise primary from cleanup
                raise

    def refuse_pid_receipt(self) -> None:
        """A denial only: a failed IMAGE write cannot become a successful liveness receipt."""
        self._pid_receipt_confirmed = False

    def _start_helper(
        self, argv: tuple[str, ...], cwd: Path, env: Mapping[str, str], incoming: int | None
    ) -> Child:
        if self._helper_group is not None:
            raise SupervisorError("old helper group is still owned")
        self._helper_group = _HelperGroup()
        try:
            return _fork_exec(
                argv, cwd, env, incoming, ready_fd=HELPER_READY_FD, helper_group=self._helper_group
            )
        except BaseException:
            if self._helper_group.pid is None:
                self._helper_group = None
            raise

    def _source_start_allowed(self, runtime: Runtime) -> None:
        if runtime.retiring_io is not None or runtime.cleanup_unconfirmed:
            raise SupervisorError("runtime cleanup unconfirmed")
        if (
            runtime.spec.name == "lab"
            and runtime.spec.model_io_fds is None
            and runtime.spec.lab_job_fds is None
        ):
            raise SupervisorError("lab requires its actual borrowed data descriptors")
        if (
            self._source_migration is not None
            and self._source_migration.latched
            and runtime.spec.name != "sshd"
        ):
            raise SupervisorError("source migration holds product start")

    def start(self, runtime: Runtime, now: int) -> None:  # noqa: C901, PLR0912 -- Preserve service branches and the explicit Lab job channel.
        if os.geteuid() != 0:
            raise SupervisorError("service launch root required")
        if not hasattr(self, "services") or not hasattr(self, "helper_timeout_ns"):
            raise SupervisorError("initialized supervisor required")
        self._source_start_allowed(runtime)
        if self._maintenance:
            self._maintenance_inputs(
                tuple(row.spec for row in self.services.values()),
                self.run_dir,
                self.state_dir,
                self.heartbeat,
                self.poll_ns,
            )
            if runtime is not self.services["sshd"]:
                raise SupervisorError("maintenance cannot launch a product runtime")
        barrier_enabled = self.helper_timeout_ns is not None
        self._require_helper_generation(runtime.spec.name, now)
        self._require_installation(runtime.spec.name, now)
        if runtime.spec.name == "portal":
            self._start_portal(runtime, now)
            return
        incoming = self.keys.pipe(uid=CORE_UID) if runtime.spec.name == "core" else None
        if runtime.spec.name == "attestd":
            incoming = runtime.spec.listener_fd
            if incoming is None or not stat.S_ISSOCK(os.fstat(incoming).st_mode):
                raise SupervisorError("attestd inherited listener required")
        try:
            arguments = (
                runtime.spec.command(),
                runtime.spec.cwd,
                runtime.spec.environment(),
                incoming,
            )
            if runtime.spec.name != "brain-helper":
                self._require_helper_generation(runtime.spec.name, now)
                self._require_installation(runtime.spec.name, now)
            if barrier_enabled and runtime.spec.name == "brain-helper":
                child = self._start_helper(*arguments)
            elif runtime.spec.lab_job_fds is not None or (
                runtime.spec.name == "lab" and runtime.spec.model_io_fds is not None
            ):
                child = _service_child(
                    *arguments,
                    runtime.spec.model_io_fds,
                    track_pidfd=True,
                    lab_job_fds=runtime.spec.lab_job_fds,
                    lab_sandbox=runtime.spec.lab_sandbox,
                )
            else:
                child = _service_child(
                    *arguments,
                    runtime.spec.model_io_fds,
                    track_pidfd=runtime.spec.name in {"core", "lab"},
                )
        finally:
            if incoming is not None and runtime.spec.name == "core":
                os.close(incoming)
        runtime.child, runtime.started, runtime.state = child, now, State.RUNNING
        runtime.kill_at = None
        if barrier_enabled and runtime.spec.name == "brain-helper":
            self._helper_barrier = _HelperBarrier(child, self._helper_deadline(now))
        self.selector.register(child.log_fd, selectors.EVENT_READ, runtime)
        self.logs.emit(runtime.spec.name, "state RUNNING", now, transition=True)

    def _helper_consumers(self) -> list[Runtime]:
        return [
            row for name, row in self.services.items() if name == "attestd" or name in _RUNNER_UIDS
        ]

    def _generation(self, now: int) -> HelperGeneration | None:
        barrier = self._helper_barrier
        if barrier is None or not barrier.poll(now):
            return None
        if (
            self.services["brain-helper"].child is not barrier.child
            or barrier.endpoint_fd is None
            or barrier.endpoint_identity is None
            or barrier.ready_mono_ns is None
        ):
            raise SupervisorError("installation helper generation refused")
        return HelperGeneration(
            barrier.child, barrier.endpoint_fd, barrier.endpoint_identity, barrier.ready_mono_ns
        )

    def _installation_retry(self, now: int) -> int:
        owner = self._installation_owner
        if owner is None:
            return now
        return now + min(CONFIG_RETRY * 1000, owner.version_frame_timeout_ms) * 1_000_000

    def _installation_invalidate(self, now: int) -> None:
        self._installation_lease = None
        self._installation_publication = None
        self._installation_generation = None
        self._installation_retry_at = self._installation_retry(now)
        run = self._installation_run
        if run is not None and run.cancelled_at is None:
            self._installation_cancel(run, now)

    def _installation_cancel(self, run: _InstallationRun, now: int) -> None:
        owner = self._installation_owner
        if owner is None:
            raise SupervisorError("installation owner lost")
        run.cancelled_at = now
        run.cleanup_deadline = now + owner.helper_cleanup_timeout_ms * 1_000_000
        if self.stopping_at is not None:
            run.cleanup_deadline = min(
                run.cleanup_deadline, self.stopping_at + APPLICATION_GRACE * NS
            )
        self._installation_lease = None
        self._installation_retry_at = self._installation_retry(now)
        try:
            self._installation_capture(run)
        except OSError:
            self._installation_held = True
        if run.wait_status is None:
            _signal_group(run.child.pid, signal.SIGTERM)
        for descriptor in run.descendants.values():
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(descriptor, signal.SIGTERM)

    @staticmethod
    def _installation_capture(run: _InstallationRun) -> None:
        # A still-owned zombie leader prevents session/group-ID reuse. Trusted
        # coordinator/mediators inherit that session; adopted group members are
        # captured before the sole Kernel reaper consumes the leader.
        if run.wait_status is not None:
            return  # Numeric leader/group IDs can be reused after its actual reap.
        descendants = _descendants(os.getpid())
        direct = _descendants(run.child.pid)
        for pid, identity in descendants.items():
            try:
                text = (Path("/proc") / str(pid) / "stat").read_text(encoding="ascii")
                fields = text[text.rindex(")") + 2 :].split()
                grouped = int(fields[2]) == run.child.pid and int(fields[3]) == run.child.pid
                if pid == run.child.pid or (pid not in direct and not grouped):
                    continue
                if pid in run.descendants:
                    continue
                descriptor = os.pidfd_open(pid)
                if _descendants(os.getpid()).get(pid) != identity:
                    os.close(descriptor)
                    continue
                run.descendants[pid] = descriptor
            except (FileNotFoundError, ProcessLookupError):
                continue

    def _installation_begin(self, generation: HelperGeneration, now: int) -> None:
        owner = self._installation_owner
        if owner is None:
            return
        if (
            self._installation_generation is not None
            and self._installation_generation != generation
        ):
            self._installation_invalidate(now)
        retained = self._installation_publication
        self._installation_check(generation, retained or InstallationLease(b"", ()), now)
        child = owner.start(generation, retained, now)
        # Native ownership check does not reap. No unowned PID can be signalled
        # because a supplied Child record alone is never proof of parenthood.
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        run = _InstallationRun(
            child,
            generation,
            retained,
            now,
            now + owner.observation_max_age_ms * 1_000_000,
        )
        self._installation_run = run
        if (
            child.pid_fd is None
            or child.ready_fd is not None
            or os.get_blocking(child.log_fd)
            or os.get_inheritable(child.log_fd)
            or os.get_inheritable(child.pid_fd)
        ):
            self._installation_cancel(run, now)
            raise SupervisorError("installation native child channels refused")

    def _installation_check(
        self, generation: HelperGeneration, lease: InstallationLease, now: int
    ) -> None:
        owner = self._installation_owner
        if owner is None:
            raise InstallationPendingError("installation owner required")
        try:
            owner.check(generation, lease, now)
        except (OSError, SupervisorError):
            self._invalidate_helper(now)
            raise

    def _installation_finish(self, run: _InstallationRun, now: int) -> None:
        owner = self._installation_owner
        if owner is None:
            raise SupervisorError("installation owner lost")
        try:
            generation = self._generation(now)
            if generation != run.generation:
                self._installation_invalidate(now)
                raise SupervisorError("installation helper generation changed")  # noqa: TRY301 -- Always close the reaped operation's owned channels.
            self._installation_check(
                generation, self._installation_publication or InstallationLease(b"", ()), now
            )
            if run.cancelled_at is not None or run.wait_status != 0:
                self._installation_lease = None
            else:
                candidate = owner.accept(
                    generation, run.retained, run.started, bytes(run.pending), now
                )
                self._installation_check(generation, candidate, now)
                current = self._installation_run
                if (
                    current is None
                    or current is not run
                    or current.cancelled_at is not None
                    or self._generation(now) != generation
                ):
                    self._installation_invalidate(now)
                    raise SupervisorError("installation helper generation changed")  # noqa: TRY301 -- Always close the reaped operation's owned channels.
                self._installation_lease = candidate
                self._installation_publication = candidate if candidate.data else None
                self._installation_generation = generation
        except (OSError, SupervisorError):
            self._installation_lease = None
            generation = self._generation(now)
            if generation is None or generation != run.generation:
                self._installation_invalidate(now)
            if generation is not None:
                self._installation_check(
                    generation, self._installation_publication or InstallationLease(b"", ()), now
                )
        finally:
            os.close(run.child.log_fd)
            _close_child_channels(run.child)
            self._installation_run = None
            self._installation_retry_at = self._installation_retry(now)

    def _installation_drain(self, run: _InstallationRun, now: int) -> None:
        if not run.eof:
            try:
                part = os.read(
                    run.child.log_fd,
                    CONTROL_LIMIT + 1 - len(run.pending)
                    if len(run.pending) <= CONTROL_LIMIT
                    else READ_BYTES,
                )
            except BlockingIOError:
                part = None
            if part == b"":
                run.eof = True
            elif part is not None and len(run.pending) <= CONTROL_LIMIT:
                run.pending.extend(part)
                if len(run.pending) > CONTROL_LIMIT and run.cancelled_at is None:
                    self._installation_cancel(run, now)

    def _installation_poll(self, run: _InstallationRun, now: int) -> None:
        self._installation_capture(run)
        self._installation_drain(run, now)
        if now >= run.deadline and run.cancelled_at is None:
            self._installation_cancel(run, now)
        if run.cancelled_at is not None:
            kill_at = run.cancelled_at + APPLICATION_GRACE * NS
            if run.cleanup_deadline is not None:
                kill_at = min(kill_at, run.cleanup_deadline)
            if now >= kill_at:
                if run.wait_status is None:
                    _signal_group(run.child.pid, signal.SIGKILL)
                for descriptor in run.descendants.values():
                    with suppress(ProcessLookupError):
                        signal.pidfd_send_signal(descriptor, signal.SIGKILL)
            if (
                run.cleanup_deadline is not None
                and now >= run.cleanup_deadline
                and (run.wait_status is None or run.descendants or not run.eof)
            ):
                self._installation_held = True
        if run.wait_status is not None and not run.descendants and run.eof:
            self._installation_finish(run, now)

    def _installation_due(self, now: int) -> bool:
        owner, lease = self._installation_owner, self._installation_lease
        if owner is None or now < self._installation_retry_at:
            return False
        expected = {name.removeprefix("runner@") for name in self.services if name in _RUNNER_UIDS}
        if lease is None or {provider for provider, _time in lease.providers} != expected:
            return True
        lead = max(
            1,
            min(
                owner.observation_max_age_ms // 2,
                owner.version_timeout_ms
                + owner.version_frame_timeout_ms
                + owner.version_cleanup_timeout_ms,
            ),
        )
        return any(
            now >= measured + (owner.observation_max_age_ms - lead) * 1_000_000
            for _provider, measured in lease.providers
        )

    def _installation_tick(self, now: int) -> None:
        run = self._installation_run
        if run is not None:
            try:
                self._installation_poll(run, now)
            except (OSError, SupervisorError):
                self._installation_lease = None
                if self._installation_run is not None and run.cancelled_at is None:
                    self._installation_cancel(run, now)
                self._installation_retry_at = self._installation_retry(now)
        if (
            self.stopping_at is not None
            or self._installation_owner is None
            or self._installation_run is not None
            or self._installation_held
            or self._helper_cleanup_until is not None
            or not self._installation_due(now)
        ):
            return
        try:
            generation = self._generation(now)
            if generation is not None:
                self._installation_begin(generation, now)
            else:
                self._installation_invalidate(now)
        except (OSError, SupervisorError):
            self._installation_lease = None
            self._installation_retry_at = self._installation_retry(now)

    def _require_installation(self, name: str, now: int) -> None:
        if name != "attestd" and name not in _RUNNER_UIDS:
            return
        owner, lease = self._installation_owner, self._installation_lease
        if (
            owner is None
            or lease is None
            or self._installation_held
            or self._installation_run is not None
        ):
            raise InstallationPendingError("fresh installation observation required")
        generation = self._generation(now)
        if generation is None or generation != self._installation_generation:
            raise SupervisorError("installation helper generation changed")
        self._installation_check(generation, lease, now)
        providers = {
            provider
            for provider, measured in lease.providers
            if 0 <= now - measured <= owner.observation_max_age_ms * 1_000_000
        }
        if not providers or (name != "attestd" and name.removeprefix("runner@") not in providers):
            raise InstallationPendingError("fresh installation observation required")

    def _helper_deadline(self, now: int) -> int:
        if self.helper_timeout_ns is None:
            raise SupervisorError("helper cleanup budget unavailable")
        return now + self.helper_timeout_ns

    def _invalidate_helper(self, now: int) -> None:
        self._installation_invalidate(now)
        if self._helper_barrier is not None:
            self._helper_barrier.close()
            self._helper_barrier = None
        if self._helper_cleanup_until is None:
            self._helper_cleanup_until = self._helper_deadline(now)
            self.logs.emit("brain-helper", "helper generation HELD", now, transition=True)
        # Invalidate before any signals. No generation can be admitted while
        # old consumers are stopping, even if a fresh helper could bind early.
        for row in self._helper_consumers():
            if row.child is not None:
                self._requested_restarts.add(row.spec.name)
                self._terminate(row, now)
        helper = self.services["brain-helper"]
        if helper.child is not None:
            self._terminate(helper, now)

    def _helper_tick(self, now: int) -> None:
        if self.helper_timeout_ns is None:
            return
        if self._helper_cleanup_until is not None:
            owned = [self.services["brain-helper"], *self._helper_consumers()]
            if (
                all(row.child is None for row in owned)
                and self._installation_run is None
                and self._helper_group is None
            ):
                self._helper_cleanup_until = None
            elif now >= self._helper_cleanup_until and not self._helper_cleanup_held:
                self._helper_cleanup_held = True
                self.logs.emit(
                    "brain-helper", "helper cleanup unconfirmed HELD", now, transition=True
                )
        barrier = self._helper_barrier
        if barrier is not None:
            helper = self.services["brain-helper"]
            if helper.child is not barrier.child or helper.state is not State.RUNNING:
                self._invalidate_helper(now)
                return
            try:
                if barrier.poll(now) and self._helper_group is not None:
                    self._helper_group.bind()
            except (OSError, SupervisorError):
                self._invalidate_helper(now)

    def _helper_allows(self, name: str, now: int) -> bool:
        if name not in {"brain-helper", "attestd", *_RUNNER_UIDS}:
            return True
        if self.helper_timeout_ns is not None:
            self._helper_tick(now)
        if (
            self.helper_timeout_ns is None
            or self._helper_cleanup_held
            or self._helper_cleanup_until is not None
        ):
            return False
        if name == "brain-helper":
            return (
                self._installation_run is None
                and not self._installation_held
                and self._helper_barrier is None
                and self._helper_group is None
                and all(row.child is None for row in self._helper_consumers())
            )
        barrier = self._helper_barrier
        helper = self.services["brain-helper"]
        group = self._helper_group
        if (
            barrier is None
            or helper.child is not barrier.child
            or helper.state is not State.RUNNING
            or group is None
            or group.terminal
            or group.uncertain
            or group.pid != barrier.child.pid
        ):
            if barrier is not None:
                self._invalidate_helper(now)
            return False
        try:
            return group.bound and barrier.poll(now)
        except (OSError, SupervisorError):
            self._invalidate_helper(now)
            return False

    def _require_helper_generation(self, name: str, now: int) -> None:
        if not self._helper_allows(name, now):
            raise SupervisorError("helper generation not ready")

    def _start_tick(self, row: Runtime, now: int) -> None:
        if row.spec.name == "portal":
            try:
                self.start(row, now)
            except (OSError, ValueError):
                if row.child is None:
                    row.state, row.retry_at = State.WAITING, now + CONFIG_RETRY * NS
                else:
                    self._terminate(row, now)
                self.logs.emit("portal", "native TLS setup HELD", now, transition=True)
            return
        try:
            self.start(row, now)
        except (OSError, SupervisorError) as error:
            if row.spec.name not in {"brain-helper", "attestd", *_RUNNER_UIDS}:
                raise
            if row.spec.name == "brain-helper":
                self._invalidate_helper(now)
            if row.child is None:
                row.state, row.retry_at = (
                    (State.WAITING, self._installation_retry(now))
                    if isinstance(error, InstallationPendingError)
                    else (State.CONFIGURATION, now + CONFIG_RETRY * NS)
                )
            else:
                self._terminate(row, now)
            self.logs.emit(row.spec.name, "native service setup HELD", now, transition=True)

    def listen(self, group: int) -> None:
        """Runtime directory traversal and supctl group creation belong to IMAGE."""
        if (
            os.geteuid() != 0
            or self.run_dir.uid != 0
            or type(group) is not int
            or group < 0
            or self.control is not None
        ):
            raise SupervisorError("control ownership refused")
        self.run_dir.check()
        path = self.run_dir.path / "control.sock"
        if path.exists() or path.is_symlink():
            raise SupervisorError("existing control endpoint refused")
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            server.bind(str(path))
            os.chown(path, 0, group, follow_symlinks=False)
            path.chmod(0o660, follow_symlinks=False)
            info = path.lstat()
            self.control_identity = info.st_dev, info.st_ino
            server.listen(8)
            server.setblocking(False)  # noqa: FBT003 -- Socket API is positional.
            self.selector.register(server, selectors.EVENT_READ, None)
            self.control = server
        except BaseException:
            server.close()
            raise

    def status(self, now: int) -> dict[str, object]:
        return {
            "schema": 1,
            "ts_mono_ns": now,
            "clock_timeout": self.gate.timed_out,
            "maintenance": self._maintenance,
            "log_persistence": "AVAILABLE" if self.logs.persistence_confirmed else "UNCONFIRMED",
            "pid_receipt": "CONFIRMED" if self._pid_receipt_confirmed else "UNCONFIRMED",
            "clock_mark": (
                "UNAVAILABLE"
                if self._maintenance
                else "REFUSED"
                if self._mark_refused
                else "UNWRITTEN"
                if self._mark_unwritten
                else "OK"
            ),
            "stopping": self.stopping_at is not None,
            "services": {
                name: {
                    "state": row.state.value,
                    "pid": None if row.child is None else row.child.pid,
                    "retry_at_mono_ns": row.retry_at,
                }
                for name, row in self.services.items()
            },
        }

    @staticmethod
    def _terminate(row: Runtime, now: int) -> None:
        if row.child is not None and row.kill_at is None:
            _signal_group(row.child.pid, signal.SIGTERM)
            row.state, row.kill_at = State.STOPPING, now + APPLICATION_GRACE * NS

    def request_restart(self, name: str, now: int) -> None:
        if (
            name not in self.services
            or self.stopping_at is not None
            or (
                self._source_migration is not None
                and self._source_migration.latched
                and name != "sshd"
            )
        ):
            raise SupervisorError("restart target refused")
        row = self.services[name]
        if name == "brain-helper" and self.helper_timeout_ns is not None:
            self._invalidate_helper(now)
        if row.child is not None:
            self._requested_restarts.add(name)
            self._terminate(row, now)
        else:
            row.retry_at = now

    def stop(self, now: int) -> None:
        if self.stopping_at is not None:
            return
        self.stopping_at = now
        migration = self._source_migration
        if migration is not None and migration.stage in {"QUIESCING", "PREPARING"}:
            migration.unknown()
            run = migration.run
            if run is not None and run.group.pid is not None:
                run.group.kill()  # Exact native child/group only; never a UID-wide target.
        if self.helper_timeout_ns is not None:
            self._invalidate_helper(now)
        for name in ("portal", "core", "lab"):
            row = self.services.get(name)
            if row is not None and row.child is not None:
                _signal_group(row.child.pid, signal.SIGTERM)
                row.state = State.STOPPING

    def _stop_tick(self, now: int) -> None:
        if self.stopping_at is None:
            return
        applications = [row for name, row in self.services.items() if name != "sshd"]
        if self.ssh_stop_at is None and (
            (
                all(row.child is None for row in applications)
                and self._installation_run is None
                and self._helper_group is None
                and self._release_run is None
            )
            or now - self.stopping_at >= APPLICATION_GRACE * NS
        ):
            self.ssh_stop_at = now
            _signal_descendants(signal.SIGTERM)
        if self.ssh_stop_at is not None and now - self.ssh_stop_at >= SSH_GRACE * NS:
            _signal_descendants(signal.SIGKILL)

    def _consume_child(self, pid: int, now: int) -> None:
        row = next(
            (
                item
                for item in self.services.values()
                if item.child is not None and item.child.pid == pid
            ),
            None,
        )
        operation = self._installation_run
        if operation is not None:
            self._installation_capture(operation)
        if row is not None or (operation is not None and pid == operation.child.pid):
            _signal_group(pid, signal.SIGKILL)
        _, status = os.waitpid(pid, 0)
        migration = self._source_migration
        if migration is not None and migration.consumed(pid, status):
            return
        group = self._helper_group
        if group is not None:
            group.consumed(pid)
        if operation is not None:
            if pid == operation.child.pid:
                operation.wait_status = status
            descriptor = operation.descendants.pop(pid, None)
            if descriptor is not None:
                os.close(descriptor)
        if row is not None:
            self._exited(row, now, os.waitstatus_to_exitcode(status))

    def _reap_known_children(self, now: int, additional: set[int]) -> None:
        group = self._helper_group
        excluded = None if group is None else group.pid
        known = {row.child.pid for row in self.services.values() if row.child is not None}
        known.update(additional)
        migration_leaders = (
            set() if self._source_migration is None else self._source_migration.held_leaders()
        )
        if group is not None:
            known.update(group.members)
        if self._installation_run is not None:
            known.add(self._installation_run.child.pid)
            known.update(self._installation_run.descendants)
        release = self._release_run
        release_pids = set() if release is None else {release.group.pid, *release.group.members}
        portal_pids = set() if self._portal_tls is None else self._portal_tls.held_pids()
        for pid in sorted(known - {excluded} - migration_leaders - release_pids - portal_pids):
            try:
                observed = os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                if observed is not None:
                    self._consume_child(pid, now)
            except ChildProcessError:
                if group is not None and pid in group.members:
                    group.uncertain = True

    def _reap_helper_group(self, now: int) -> None:
        group = self._helper_group
        if group is None:
            return
        if group.pid is None:
            if group.terminal:
                group.close()
                self._helper_group = None
            return
        self._invalidate_helper(now)
        group.kill()
        children: dict[int, tuple[int, int, int, int]] = {}
        try:
            children = group.capture()
            group.uncertain = False
        except (OSError, ValueError, SupervisorError):
            group.uncertain = True
        # A denied census holds only group admission; known ready exits still progress.
        self._reap_known_children(now, set(children))
        if group.uncertain:
            return
        try:
            remaining = group.capture()
        except (OSError, ValueError, SupervisorError):
            group.uncertain = True
            return
        if group.members or any(
            pid != group.pid and record[1:3] == (group.pid, group.pid)
            for pid, record in remaining.items()
        ):
            return
        # Sole remaining group member is the held leader. No numeric group signal after this.
        leader = group.pid
        self._consume_child(leader, now)
        group.close()
        self._helper_group = None

    def _reap(self, now: int) -> None:
        if self._portal_tls is not None:
            try:
                self._portal_tls.reap(now)
            except (OSError, ValueError):
                self._portal_tls.unknown()
        release = self._release_run
        if release is not None and not release.reaped:
            self._release_tick(now)
            current_release = self._release_run
            if current_release is not None and not current_release.reaped:
                migration = self._source_migration
                if migration is not None and migration.groups:
                    migration.reap(now)
                self._reap_known_children(now, set(_native_children()))
                return
        migration = self._source_migration
        if migration is not None and migration.groups:
            migration.reap(now)
            if migration.groups:
                try:
                    children = set(_native_children())
                except (OSError, SupervisorError):
                    migration.unknown()
                    children = set()
                self._reap_known_children(now, children)
                return  # Held native zombie anchors cannot enter the old P_ALL loop.
        self._reap_remaining_children(now)

    def _reap_remaining_children(self, now: int) -> None:  # noqa: PLR0911 -- Keep each real native zombie anchor out of the generic waiter.
        group = self._helper_group
        if group is not None:
            if group.pid is None and group.terminal:
                self._reap_helper_group(now)
                return
            try:
                if group.observe_terminal():
                    self._reap_helper_group(now)
                    return  # Never P_ALL-loop on the held zombie anchor.
            except (OSError, ValueError, SupervisorError):
                group.uncertain = True
                self._invalidate_helper(now)
                self._reap_known_children(now, set())
                return
        if self._portal_tls is not None and self._portal_tls.owns_job():
            try:
                children = set(_native_children())
            except (OSError, SupervisorError):
                self._portal_tls.unknown()
                children = set()
            self._reap_known_children(now, children)
            return
        while True:
            try:
                observed = os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            except ChildProcessError:
                return
            if observed is None:
                return
            group = self._helper_group
            if group is not None and observed.si_pid == group.pid:
                if not group.observe_terminal():
                    raise SupervisorError("helper terminal anchor unavailable")
                self._reap_helper_group(now)
                return
            self._consume_child(observed.si_pid, now)

    def _exited(self, row: Runtime, now: int, code: int) -> None:
        child = row.child
        # Actual waitpid precedes this callback. Retire numeric signalling
        # authority before any drain, selector, log or channel cleanup can fail.
        row.child, row.kill_at = None, None
        if child is not None:
            if row.retiring_io is not None:
                row.cleanup_unconfirmed = True
                raise SupervisorError("runtime cleanup already pending")
            row.retiring_io = _RuntimeExitIO(child.log_fd, child.ready_fd, child.pid_fd)
            child.log_fd, child.ready_fd, child.pid_fd = -1, None, None
        self._retire_runtime_io(row, now)
        if row.spec.name == "brain-helper" and self.helper_timeout_ns is not None:
            self._invalidate_helper(now)
        row.pending.clear()
        row.secret_tail.clear()
        row.dropping_line = False
        if self.stopping_at is not None:
            row.state = State.STOPPED
        elif row.spec.name in self._requested_restarts:
            self._requested_restarts.discard(row.spec.name)
            row.state, row.retry_at = State.WAITING, now
        else:
            row.state, row.retry_at = row.policy.exited(row.started, now, code, self.jitter())
        self.logs.emit(row.spec.name, f"state {row.state.value}", now, transition=True)

    @staticmethod
    def _runtime_io(row: Runtime) -> Child | _RuntimeExitIO | None:
        return row.child if row.child is not None else row.retiring_io

    def _retire_runtime_io(self, row: Runtime, now: int) -> None:
        if row.cleanup_unconfirmed:
            raise SupervisorError("runtime cleanup unconfirmed")
        failures: list[Exception] = []
        try:
            self._drain(row, now)
        except (OSError, SupervisorError, ValueError) as error:
            failures.append(error)
        try:
            self._close_log(row)
        except (OSError, SupervisorError, ValueError) as error:
            failures.append(error)
        retired = row.retiring_io
        if retired is not None:
            for name in ("ready_fd", "pid_fd"):
                descriptor = getattr(retired, name)
                setattr(retired, name, None)  # One attempt even when native close is uncertain.
                if descriptor is not None:
                    try:
                        os.close(descriptor)
                    except OSError as error:
                        failures.append(error)
        if failures:
            row.cleanup_unconfirmed = True
            row.state = State.STOPPED  # Process reap and I/O cleanup are distinct facts.
            if self._source_migration is not None:
                self._source_migration.group_cleanup_unconfirmed = True
                self._source_migration.unknown()
            raise SupervisorError("runtime cleanup unconfirmed") from ExceptionGroup(
                "runtime I/O retirement failures", failures
            )
        row.retiring_io = None

    def _close_log(self, row: Runtime) -> None:
        owned = self._runtime_io(row)
        if owned is None or owned.log_fd < 0:
            return
        descriptor, owned.log_fd = owned.log_fd, -1
        failures: list[Exception] = []
        try:
            with suppress(KeyError):
                self.selector.unregister(descriptor)
        except (OSError, ValueError) as error:
            failures.append(error)
        try:
            os.close(descriptor)
        except OSError as error:
            failures.append(error)
        if failures:
            row.cleanup_unconfirmed = True
            raise SupervisorError("runtime log cleanup unconfirmed") from ExceptionGroup(
                "runtime log retirement failures", failures
            )

    def _feed_log(self, row: Runtime, part: bytes, now: int) -> None:
        part = self.logs.mask_chunk(row, part)
        if row.dropping_line:
            _, found, part = part.partition(b"\n")
            if not found:
                return
            row.dropping_line = False
        row.pending.extend(part)
        while b"\n" in row.pending:
            line, _, remaining = row.pending.partition(b"\n")
            row.pending[:] = remaining
            if len(line) <= LINE_LIMIT:
                self.logs.emit(row.spec.name, line.decode("utf-8", errors="replace"), now)
        if len(row.pending) > LINE_LIMIT:
            # Discard the entire overlong record; splitting secret tokens is unsafe.
            row.pending.clear()
            row.dropping_line = True

    def _drain(self, row: Runtime, now: int) -> None:
        owned = self._runtime_io(row)
        if owned is None or owned.log_fd < 0:
            return
        for _ in range(4):
            try:
                part = os.read(owned.log_fd, READ_BYTES)
            except BlockingIOError:
                break
            if not part:
                break
            self._feed_log(row, part, now)

    def _source_request(self, connection: socket.socket, verb: str, now: int) -> dict[str, object]:
        pid, birth, descriptor = _source_root_peer(connection)
        migration = self._source_migration
        try:
            if migration is None:
                return {
                    "format": "trader.vps.sbox-source.v1",
                    "operation_id": None,
                    "stage": "UNKNOWN_HELD",
                    "generation": None,
                    "accepted": False,
                }
            try:
                migration.directory.check()
            except (OSError, SupervisorError):
                migration.unknown()
                return migration.status(accepted=False)
            try:
                if verb == "core-key-borrow":
                    transferred, descriptor = descriptor, -1
                    migration.register(pid, birth, transferred)
                    accepted = True
                elif verb == "sbox-source-prepare":
                    accepted = migration.begin(now)
                else:
                    accepted = verb == "sbox-source-status"
                return migration.status(accepted=accepted)
            except (OSError, SupervisorError):
                return migration.status(accepted=False)
        finally:
            if descriptor >= 0:
                try:
                    os.close(descriptor)
                except OSError:
                    if migration is not None:
                        migration.borrower_cleanup_unconfirmed = True
                        migration.unknown()
                    raise

    def _control_request(self, now: int) -> None:
        if self.control is None:
            return
        connection, _ = self.control.accept()
        with connection:
            connection.settimeout(1)
            if not peer_allowed(connection):
                return
            try:
                request = _source_control_piece(connection)
                if len(request) > CONTROL_LIMIT or not request.endswith(b"\n"):
                    raise SupervisorError("control frame refused")  # noqa: TRY301 -- Closed peer response.
                fields = _object(request)
                if (
                    fields.keys() == {"verb"}
                    and type(fields["verb"]) is str
                    and fields["verb"] in _SOURCE_VERBS
                ):
                    response = self._source_request(connection, fields["verb"], now)
                elif type(fields.get("verb")) is str and fields["verb"] in _RELEASE_VERBS:
                    response = self._release_request(fields, now)
                elif fields == {"verb": "status"}:
                    response = self.status(now)
                elif fields.keys() == {"verb", "service"} and fields["verb"] == "restart":
                    name = fields["service"]
                    if type(name) is not str:
                        raise SupervisorError("restart target refused")  # noqa: TRY301
                    self.request_restart(name, now)
                    response = {"accepted": True}
                else:
                    raise SupervisorError("control verb refused")  # noqa: TRY301 -- Closed peer response.
                connection.sendall(json.dumps(response, separators=(",", ":")).encode() + b"\n")
            except (OSError, SupervisorError):
                with suppress(OSError):
                    connection.sendall(b'{"accepted":false}\n')

    def _watchdog(self, now: int) -> None:
        if self.poll_ns is None or now < self.next_watchdog:
            return
        self.next_watchdog = now + self.poll_ns
        core = self.services.get("core")
        if (
            core is not None
            and core.child is not None
            and core.state == State.RUNNING
            and now - core.started > WATCHDOG_AGE * NS
            and self.heartbeat is not None
            and not heartbeat_fresh(self.heartbeat, now, core.started)
        ):
            self._terminate(core, now)
            self.logs.emit("core", "WARNING stale heartbeat", now)

    def _model_tick(self, now: int) -> None:
        if self._model_channel is not None:
            self._model_channel.tick(now)

    def tick(self) -> None:
        if self._maintenance:
            self._maintenance_inputs(
                tuple(row.spec for row in self.services.values()),
                self.run_dir,
                self.state_dir,
                self.heartbeat,
                self.poll_ns,
            )
        now, wall = self.clock.mono_ns(), self.clock.wall_ns()
        ready = self.gate.ready(wall, now)
        self._reap(now)
        self._model_tick(now)
        self._helper_tick(now)
        self._installation_tick(now)
        if self._portal_tls is not None:
            if self.stopping_at is not None:
                # A bounded refusal enters the existing independent abort path;
                # FD-only uncertainty must not leave serve polling forever.
                self._portal_tls.close()
            else:
                try:
                    self._portal_tls.tick(now, wall, stopping=False)
                except (OSError, ValueError):
                    self._portal_tls.unknown()
        if self._source_migration is not None:
            self._source_migration.tick()
        if self.stopping_at is None:
            for row in self.services.values():
                if (
                    row.child is None
                    and row.spec.name != "lab"
                    and now >= row.retry_at
                    and (
                        self._source_migration is None
                        or not self._source_migration.latched
                        or row.spec.name == "sshd"
                    )
                    and (
                        row.spec.name == "sshd"
                        or (ready and not (self._mark_refused or self._mark_unwritten))
                    )
                    and self._helper_allows(row.spec.name, now)
                ):
                    if row.spec.name == "portal" and (
                        self._portal_tls is None or not self._portal_tls.ready(wall)
                    ):
                        row.state = State.WAITING
                    else:
                        self._start_tick(row, now)
                if row.child is not None and row.kill_at is not None and now >= row.kill_at:
                    _signal_group(row.child.pid, signal.SIGKILL)
            self._watchdog(now)
        self._stop_tick(now)
        self._persist(now, wall)

    def _persist(self, now: int, wall: int) -> None:
        """A failed write never stops sshd: status goes stale, product starts stay HELD.

        The mark is written first so the same tick's status names its hold; each failed
        status or log write episode is named once on stdout (LogSink.report).
        """
        if now >= self.next_mark and not self._mark_refused and not self._maintenance:
            self.next_mark = now + MINUTE * NS
            self.mark = max(self.mark, wall)
            try:
                self.state_dir.write("clock.mark", str(self.mark).encode("ascii"))
            except (OSError, SupervisorError):
                if not self._mark_unwritten:
                    self._mark_unwritten = True
                    self._log_mark_held(now)
            else:
                self._mark_unwritten = False
        if now >= self.next_status:
            self.next_status = now + STATUS_INTERVAL * NS
            status = json.dumps(self.status(now), separators=(",", ":")).encode()
            try:
                self.run_dir.write("status.json", status)
            except (OSError, SupervisorError) as error:
                self.logs.failed("status", "status", error, "status stale")
            else:
                self.logs.succeeded("status", "status")
        self.logs.report(now)

    def _log_mark_held(self, now: int) -> None:
        for name in self.services:
            if name != "sshd":
                self.logs.emit(name, "clock mark HELD", now, transition=True)

    def _owns_helper_group(self) -> bool:
        return self._helper_group is not None

    def _abort_helper_group(self) -> None:
        if self._helper_group is None:
            return
        began = self.clock.mono_ns()
        budget = min(self.helper_timeout_ns or APPLICATION_GRACE * NS, APPLICATION_GRACE * NS)
        deadline = began + budget
        if self._helper_cleanup_until is not None:
            deadline = min(deadline, self._helper_cleanup_until)
        if self.stopping_at is not None:
            deadline = min(deadline, self.stopping_at + APPLICATION_GRACE * NS)
        if self.ssh_stop_at is not None:
            deadline = min(deadline, self.ssh_stop_at + SSH_GRACE * NS)
        while self._helper_group is not None:
            _signal_descendants(signal.SIGKILL)
            self._helper_group.kill()
            self._reap(self.clock.mono_ns())
            if not self._owns_helper_group():
                return
            remaining = deadline - self.clock.mono_ns()
            if remaining <= 0:
                raise SupervisorError("helper group cleanup unconfirmed")
            select.select([], [], [], min(1, remaining / NS))

    def _abort_source_migration(self) -> None:
        migration = self._source_migration
        if migration is None:
            return
        migration.latched = True  # Local shutdown fence; no implicit durable migration intent.
        if migration.admitted:
            migration.unknown()
        previous = self.clock.mono_ns()
        deadline = previous + APPLICATION_GRACE * NS
        if self.stopping_at is not None:
            deadline = min(deadline, self.stopping_at + APPLICATION_GRACE * NS)
        if self.ssh_stop_at is not None:
            deadline = min(deadline, self.ssh_stop_at + SSH_GRACE * NS)
        while True:
            for group in tuple(migration.groups.values()):
                group.kill()  # Exact retained child/group only, never borrower/UID adoption.
            now = self.clock.mono_ns()
            if now < previous:
                raise SupervisorError("source cleanup clock rollback")
            previous = now
            self._reap(now)  # Keeps source zombie anchors until their full tree is consumed.
            if migration.can_close():
                return
            remaining = deadline - now
            if remaining <= 0:
                raise SupervisorError("source migration cleanup unconfirmed")
            select.select([], [], [], min(1, remaining / NS))

    def _abort_source_before_generic(self) -> None:
        try:
            self._abort_source_migration()
        except (OSError, SupervisorError) as source_failure:
            # Never enter the generic waitpid loop with a still-held source anchor.
            # Independently reduce risk for our actual descendants; this does not
            # assert that any child/borrower was reaped or any cleanup succeeded.
            try:
                _signal_descendants(signal.SIGKILL)
            except (OSError, SupervisorError) as descendant_failure:
                raise ExceptionGroup(
                    "source abort cleanup unconfirmed", [source_failure, descendant_failure]
                ) from None
            raise

    def _abort(self) -> None:  # noqa: C901, PLR0912, PLR0915 -- Independent original owners retain first failure and held anchors.
        primary: BaseException | None = None

        def failed(phase: str, failure: BaseException) -> None:
            nonlocal primary
            if primary is None:
                primary = failure
            vars(primary).setdefault("release_cleanup_primary_phase", phase)
            if primary is not failure:
                primary.add_note("supervisor secondary cleanup failure: " + phase)
                previous = vars(primary).get("release_cleanup_errors", ())
                if type(previous) is not tuple:
                    previous = ()
                vars(primary)["release_cleanup_errors"] = (*previous, (phase, failure))

        if self._portal_tls is not None:
            try:
                self._portal_tls.close()
            except BaseException as failure:  # noqa: BLE001 -- Preserve first failure and independently retire other original owners.
                failed("Portal TLS", failure)
        try:
            self._abort_release()
        except BaseException as failure:  # noqa: BLE001 -- Preserve first cause while independent original owners still retire.
            failed("release", failure)
        try:
            self._installation_invalidate(self.clock.mono_ns())
        except BaseException as failure:  # noqa: BLE001 -- Preserve first cause while independent original owners still retire.
            failed("installation invalidate", failure)
        if self._helper_barrier is not None:
            try:
                self._helper_barrier.close()
            except BaseException as failure:  # noqa: BLE001 -- Preserve the original owner and unconfirmed cleanup debt.
                failed("helper barrier", failure)
            else:
                self._helper_barrier = None
        try:
            self._abort_helper_group()
        except BaseException as failure:  # noqa: BLE001 -- Preserve first cause while independent original owners still retire.
            failed("helper group", failure)
        try:
            self._abort_source_before_generic()
        except BaseException as failure:  # noqa: BLE001 -- Preserve first cause while independent original owners still retire.
            failed("source migration", failure)
        release = self._release_run
        anchored = (
            (release is not None and not release.reaped)
            or self._helper_group is not None
            or (self._source_migration is not None and not self._source_migration.can_close())
            or (self._portal_tls is not None and self._portal_tls.owns_job())
        )
        reaped = False
        try:
            if anchored:
                # Known original children progress without giving held anchors to waitpid(-1).
                _signal_descendants(signal.SIGKILL)
                self._reap_known_children(self.clock.mono_ns(), set(_native_children()))
                raise SupervisorError("owned cleanup anchor retained")  # noqa: TRY301 -- Retain the original cleanup boundary and primary.
            while _descendants(os.getpid()):
                _signal_descendants(signal.SIGKILL)
                try:
                    pid, status = os.waitpid(-1, 0)
                    operation = self._installation_run
                    if operation is not None:
                        if pid == operation.child.pid:
                            operation.wait_status = status
                        descriptor = operation.descendants.pop(pid, None)
                        if descriptor is not None:
                            os.close(descriptor)
                except ChildProcessError:
                    break
            reaped = True
        except BaseException as failure:  # noqa: BLE001 -- Unconfirmed process retirement never clears the original child owner.
            failed("original child reap", failure)
        if reaped:
            for row in self.services.values():
                try:
                    # Retain the original owner state if either IO operation refuses.
                    self._close_log(row)
                    if row.child is not None:
                        _close_child_channels(row.child)
                    row.child = None
                    row.state = State.STOPPED
                except BaseException as failure:  # noqa: BLE001 -- Another original service owner is independent and still gets its attempt.
                    failed("application IO", failure)
            operation = self._installation_run
            if operation is not None:
                try:
                    # Original installation owner/cleanup body and refusal remain unchanged.
                    if operation.wait_status is None or operation.descendants:
                        raise SupervisorError("installation cleanup unconfirmed")  # noqa: TRY301 -- Preserve original installation refusal before clearing ownership.
                    os.close(operation.child.log_fd)
                    _close_child_channels(operation.child)
                    self._installation_run = None
                except BaseException as failure:  # noqa: BLE001 -- Preserve original owner/debt and the first failure.
                    failed("installation IO", failure)
        if primary is not None:
            raise primary

    def _state_owner(self) -> int:
        if self._maintenance:
            return 0
        if (
            self.heartbeat is None
            and self.poll_ns is None
            and _brain_role_shape(tuple(row.spec for row in self.services.values()))
        ):
            return 0
        if any(name in {"brain-helper", "attestd", *_RUNNER_UIDS} for name in self.services) or (
            self.services["sshd"].spec.argv == _BRAIN_SSH_ARGV
        ):
            raise SupervisorError("IMAGE brain role graph refused")
        return CORE_UID

    def _require_directory_custody(self) -> None:
        for directory in (self.run_dir, self.logs.directory, self.state_dir, self.heartbeat):
            if directory is not None:
                if type(directory) is not SafeDirectory:
                    raise SupervisorError("native directory custody required")
                directory.check()

    def _dispatch_event(self, data: object) -> None:
        if data is None:
            self._control_request(self.clock.mono_ns())
        elif self._portal_tls is not None and data is self._portal_tls:
            try:
                self._portal_tls.drain()
            except (OSError, ValueError):
                self._portal_tls.unknown()
        elif isinstance(data, _ModelChannel):
            data.accept()
        elif isinstance(data, _ModelSession):
            data.owner.event(data)
        elif isinstance(data, Runtime):
            self._drain(data, self.clock.mono_ns())
        elif isinstance(data, _SourceRun) and self._source_migration is not None:
            self._source_migration.drain()

    def serve(self) -> None:  # noqa: PLR0912, C901 -- Finite original source and owned resource lifecycle.
        """Run after hardened intake; only return once managed children are reaped."""
        harden_root()
        self._require_directory_custody()
        if (
            self.run_dir.uid != 0
            or self.logs.directory.uid != 0
            or self.state_dir.uid != self._state_owner()
            or (self.heartbeat is not None and self.heartbeat.uid != CORE_UID)
            or self.control is None
        ):
            raise SupervisorError("IMAGE ownership/control integration required")
        previous = {}
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGQUIT):
            previous[number] = signal.signal(number, self._on_signal)
        primary: BaseException | None = None

        def failed(phase: str, failure: BaseException) -> None:
            nonlocal primary
            if primary is None:
                primary = failure
            vars(primary).setdefault("release_cleanup_primary_phase", phase)
            if primary is not failure:
                primary.add_note("supervisor secondary cleanup failure: " + phase)
                previous = vars(primary).get("release_cleanup_errors", ())
                if type(previous) is not tuple:
                    previous = ()
                vars(primary)["release_cleanup_errors"] = (*previous, (phase, failure))

        try:
            while True:
                self.tick()
                if (
                    self.stopping_at is not None
                    and self._helper_group is None
                    and (self._source_migration is None or self._source_migration.can_close())
                    and not _descendants(os.getpid())
                ):
                    self._reap(self.clock.mono_ns())
                    if (
                        self._installation_run is None
                        and not self._owns_helper_group()
                        and not self._release_owned()
                        and (self._portal_tls is None or self._portal_tls.can_close())
                    ):
                        return
                for key, _ in self.selector.select(timeout=1):
                    self._dispatch_event(key.data)
        except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
            primary = failure
        finally:
            try:
                if (
                    any(row.child is not None for row in self.services.values())
                    or self._installation_run is not None
                    or self._helper_group is not None
                    or self._release_run is not None
                    or (self._portal_tls is not None and not self._portal_tls.can_close())
                ):
                    self._abort()
            except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                failed("abort", failure)
            for number, handler in previous.items():
                try:
                    signal.signal(number, handler)
                except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                    failed("signal restore", failure)
            try:
                self._close_finished_resources()
            except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                failed("finished resources", failure)
            if primary is not None:
                raise primary

    def _close_finished_resources(self) -> None:
        release = self._release_run
        if (
            self._helper_group is None
            and (release is None or release.reaped)
            and (self._portal_tls is None or self._portal_tls.can_close())
        ):
            primary: BaseException | None = None
            try:
                self.logs.close()
            except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                primary = failure
            try:
                self.keys.close()
            except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                if primary is None:
                    primary = failure
                elif primary is not failure:
                    primary.add_note("supervisor secondary cleanup failure: key payload")
                    previous_errors = vars(primary).get("release_cleanup_errors", ())
                    if type(previous_errors) is not tuple:
                        previous_errors = ()
                    vars(primary)["release_cleanup_errors"] = (
                        *previous_errors,
                        ("key payload", failure),
                    )
            if primary is not None:
                raise primary

    def _on_signal(self, number: int, frame: object) -> None:
        del number, frame
        self.stop(self.clock.mono_ns())

    def close(self) -> None:
        """Close descriptors only after orderly stop or abort has reaped children."""
        if self._portal_tls is not None:
            self._portal_tls.close()
            if not self._portal_tls.can_close():
                raise SupervisorError("Portal TLS cleanup unconfirmed")
        if self._release_run is not None:
            raise SupervisorError("release cleanup unconfirmed")
        if (
            any(row.child is not None for row in self.services.values())
            or self._installation_run is not None
            or self._helper_group is not None
        ):
            raise SupervisorError("live children still owned")
        if any(
            row.retiring_io is not None or row.cleanup_unconfirmed for row in self.services.values()
        ):
            raise SupervisorError("runtime cleanup unconfirmed")
        if self._model_channel is not None:
            self._model_channel.close()
            self._model_channel = None
        if self._source_migration is not None:
            self._source_migration.close()
        self._installation_invalidate(self.clock.mono_ns())
        if self._helper_barrier is not None:
            self._helper_barrier.close()
            self._helper_barrier = None
        if self.control is not None:
            self.selector.unregister(self.control)
            self.control.close()
            path = self.run_dir.path / "control.sock"
            info = path.lstat()
            if (info.st_dev, info.st_ino) != self.control_identity:
                raise SupervisorError("control endpoint identity refused")
            path.unlink()
        self.selector.close()
        self.logs.close()
        self.keys.close()


class ImageRoleNotLiveError(SupervisorError):
    """Only an actual native terminal process, not an unavailable observation."""


def image_role_identity(pid: int) -> tuple[str, int, int, int, str]:
    """Fixed native Root process/boot observation, never a caller role or key reader."""
    if os.geteuid() != 0 or type(pid) is not int or pid <= 0:
        raise SupervisorError("IMAGE role native identity refused")
    view = _ProcCensus()
    owned = []
    try:
        process = _proc_open_beneath(view.fd, str(pid), os.O_RDONLY | os.O_DIRECTORY)
        owned.append(process)
        _proc_native_fs(process)
        if os.fstat(process).st_uid != 0:
            raise SupervisorError("IMAGE role owner refused")
        # /proc/sys is normally its own read-only procfs mount. Do not weaken the
        # census NO_XDEV primitive; traverse only this fixed native-procfs chain.
        ancestor = view.fd
        for component in ("sys", "kernel", "random"):
            directory = os.open(
                component,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=ancestor,
            )
            owned.append(directory)
            _proc_native_fs(directory)
            if _proc_identity(os.fstat(directory)) != _proc_identity(
                os.stat(component, dir_fd=ancestor, follow_symlinks=False)
            ):
                raise SupervisorError("IMAGE role boot ancestry changed")
            ancestor = directory
        descriptor = os.open(
            "boot_id", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=ancestor
        )
        owned.append(descriptor)
        _proc_native_fs(descriptor)
        before_boot = _proc_identity(os.fstat(descriptor))
        # This fixed public procfs node may expose mapped kernel UID/GID.
        # Those native values must stay identical, but are not Root authority.
        # The separate actual process directory above still requires UID0.
        if (
            not stat.S_ISREG(before_boot[2])
            or stat.S_IMODE(before_boot[2]) & ~0o444
            or not before_boot[2] & 0o444
            or before_boot[3] < 0
            or before_boot[4] < 0
            or os.fstat(descriptor).st_nlink != 1
        ):
            raise SupervisorError("IMAGE role boot file refused")
        boot = os.read(descriptor, 38)
        if (
            before_boot != _proc_identity(os.fstat(descriptor))
            or before_boot
            != _proc_identity(os.stat("boot_id", dir_fd=ancestor, follow_symlinks=False))
            or os.fstat(descriptor).st_nlink != 1
            or os.stat("boot_id", dir_fd=ancestor, follow_symlinks=False).st_nlink != 1
        ):
            raise SupervisorError("IMAGE role boot file changed")
        if re.fullmatch(rb"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\n", boot) is None:
            raise SupervisorError("IMAGE role boot identity refused")
        before = _proc_group_record(pid)
        pidfd = _owned_pidfd(pid)
        owned.append(pidfd)
        if select.select([pidfd], [], [], 0)[0]:
            raise ImageRoleNotLiveError("IMAGE role process is not live")
        if _proc_group_record(pid) != before:
            raise SupervisorError("IMAGE role process identity changed")
        namespace = os.readlink(f"{view.pid}/ns/pid", dir_fd=view.fd)
        if re.fullmatch(r"pid:\[[0-9]+\]", namespace) is None:
            raise SupervisorError("IMAGE role namespace refused")
        view.check()
        return boot[:-1].decode("ascii"), pid, before[3], before[0], namespace
    finally:
        for descriptor in reversed(owned):
            os.close(descriptor)
        view.close()


def sbox_mount_observation() -> bool:
    """Actual guarded procfs observation, never a caller mount flag or STATE proof."""
    if os.geteuid() != 0:
        raise SupervisorError("sbox mount observer root required")
    view = _ProcCensus()
    try:
        records = []
        for line in view.mounts.splitlines():
            fields = line.split()
            if len(fields) >= _PROC_MOUNT_FIELDS and _proc_mount_path(fields[4]) == b"/data/sb":
                records.append(fields)
        view.check()
        return len(records) == 1
    finally:
        view.close()


def _sbox_now(previous: int) -> int:
    current = NativeClock.mono_ns()
    if current < previous:
        raise SupervisorError("sbox native clock rollback")
    return current


def _sbox_group_reap(
    group: _HelperGroup, child: Child | None, deadline: int | None, previous: int
) -> None:
    """Retain the native zombie anchor until every owned adopted group member is reaped."""
    group.kill()
    previous = _sbox_now(previous)
    if deadline is None:
        deadline = previous + APPLICATION_GRACE * NS
    while not group.observe_terminal():
        previous = _sbox_now(previous)
        if previous >= deadline:
            raise SupervisorError("sbox cleanup unconfirmed")
        select.select([] if child is None else [child.log_fd], [], [], 0.05)
        if child is not None:
            with suppress(BlockingIOError):
                os.read(child.log_fd, READ_BYTES)
    while True:
        group.capture()
        if not group.members:
            break
        group.kill()
        for pid in tuple(group.members):
            done, _status = os.waitpid(pid, os.WNOHANG)
            if done:
                group.consumed(done)
        previous = _sbox_now(previous)
        if previous >= deadline:
            raise SupervisorError("sbox cleanup unconfirmed")
        select.select([], [], [], 0.05)
    if group.pid is None:
        raise SupervisorError("sbox leader ownership unavailable")
    done, _status = os.waitpid(group.pid, 0)
    group.consumed(done)
    group.close()


@dataclass
class _SboxStop:
    requested: bool = False

    def is_requested(self) -> bool:
        return self.requested


_SBOX_METADATA_MODE: Final = 0o400


def _sbox_metadata(metadata: tuple[int, ...] | None) -> tuple[int, ...]:
    """Root-held read-only regular files for slots 4/5/6, or none (the no-binding start)."""
    if metadata is None:
        return ()
    if (
        type(metadata) is not tuple
        or len(metadata) != len(SBOX_METADATA_FDS)
        or len(set(metadata)) != len(metadata)
        or any(type(fd) is not int or fd <= KEY_FD for fd in metadata)
    ):
        raise SupervisorError("sbox metadata descriptors refused")
    for descriptor in metadata:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid, info.st_nlink) != (0, 0, 1)
            or stat.S_IMODE(info.st_mode) != _SBOX_METADATA_MODE
            or fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY
        ):
            raise SupervisorError("sbox metadata descriptors refused")
    return metadata


class SboxActivation(Protocol):
    @property
    def command(self) -> tuple[str, ...]: ...
    @property
    def fds(self) -> tuple[int, ...]: ...
    @property
    def metadata(self) -> tuple[int, int, int] | None: ...
    @property
    def restart_requested(self) -> bool: ...
    def prepare(self) -> None: ...
    def request_stop(self) -> None: ...
    def retirement_deadline(self, now: int) -> int: ...
    def tick(self, now: int, pid: int, start: int, pidfd: int | None) -> None: ...
    def close(self, deadline: int) -> None: ...


def run_sbox_bootstrap(  # noqa: C901, PLR0912, PLR0915 -- One original native child/key owner; each setup child fully retires before the next run.
    keys: KeyPayload,
    metadata: tuple[int, ...] | None = None,
    *,
    activation: SboxActivation | None = None,
) -> int:
    """One Root/key owner across technical setup and a fresh normal child start.

    No setup reply confirms a slot. The actual old child/session/pidfd retires
    before fresh TLS preflight, STATE or a new key-pipe/normal child exists.
    """
    if os.geteuid() != 0:
        raise SupervisorError("sbox supervisor root required")
    stopping = _SboxStop()
    previous: dict[int, Callable[[int, FrameType | None], object] | int | None] = {}
    last_clock = NativeClock.mono_ns()
    all_retired = True

    def stop(_signum: int, _frame: object) -> None:
        stopping.requested = True
        if activation is not None:
            activation.request_stop()

    try:
        old_metadata = _sbox_metadata(metadata)
        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            previous[signum] = signal.signal(signum, stop)
        while not stopping.is_requested():
            if activation is not None:
                activation.prepare()
            if stopping.is_requested():
                return EXIT_CONFIG
            command = (
                (
                    "/opt/sbox-bootstrap/venv/bin/python",
                    "-I",
                    "-B",
                    "-m",
                    "trader_safebox.bootstrap",
                )
                if activation is None
                else activation.command
            )
            held = old_metadata if activation is None else _sbox_metadata(activation.metadata)
            spec = ServiceSpec("sbox", command, Path("/"))
            group = _HelperGroup()
            child = None
            until = None
            restarting = False
            retired = False
            try:
                incoming = keys.pipe(uid=1010)
                try:
                    child = _fork_exec(
                        spec.command(),
                        spec.cwd,
                        spec.environment(),
                        incoming,
                        helper_group=group,
                        metadata=held,
                    )
                finally:
                    os.close(incoming)
                while not group.observe_terminal():
                    last_clock = _sbox_now(last_clock)
                    if group.pid is None:
                        raise SupervisorError("sbox child ownership unavailable")
                    record = _proc_group_record(group.pid)
                    if record[1:3] == (group.pid, group.pid):
                        group.bind()
                    if (
                        activation is not None
                        and group.bound
                        and not stopping.is_requested()
                        and until is None
                    ):
                        if group.start is None:
                            raise SupervisorError("sbox activation birth unavailable")
                        activation.tick(last_clock, group.pid, group.start, group.pidfd)
                        restarting = activation.restart_requested
                    if (stopping.is_requested() or restarting) and until is None:
                        if group.bound:
                            _signal_group(group.pid, signal.SIGTERM)
                        elif group.pidfd is not None:
                            signal.pidfd_send_signal(group.pidfd, signal.SIGTERM)
                        # This is the original native sbox child retirement purpose.
                        until = last_clock + APPLICATION_GRACE * NS
                    if until is not None and last_clock >= until:
                        group.kill()
                        raise SupervisorError("sbox cleanup unconfirmed")
                    ready, _, _ = select.select(
                        [child.log_fd, *(() if activation is None else activation.fds)], [], [], 0.1
                    )
                    if child.log_fd in ready:
                        os.read(child.log_fd, READ_BYTES)
            finally:
                primary = sys.exception()
                try:
                    if group.pid is not None:
                        _sbox_group_reap(group, child, until, last_clock)
                    retired = True
                except BaseException:
                    all_retired = False
                    if primary is None:
                        raise
                    primary.add_note("SBOX_CHILD_RETIREMENT_FAILED")
                finally:
                    if child is not None and retired:
                        try:
                            os.close(child.log_fd)
                        except BaseException:
                            if primary is None:
                                raise
                            primary.add_note("SBOX_LOG_RETIREMENT_FAILED")
            if not restarting or stopping.is_requested():
                return 0 if activation is not None and stopping.is_requested() else EXIT_CONFIG
        return 0
    finally:
        primary = sys.exception()
        failure = primary
        try:
            if activation is not None and all_retired:
                activation.close(activation.retirement_deadline(_sbox_now(last_clock)))
        except BaseException as error:  # noqa: BLE001 -- Preserve the first failure while every independent retirement is attempted.
            if failure is None:
                failure = error
            else:
                failure.add_note("SBOX_ACTIVATION_RETIREMENT_FAILED")
        try:
            keys.close()
        except BaseException as error:  # noqa: BLE001 -- Retain the active failure and continue signal restoration after key debt.
            if failure is None:
                failure = error
            else:
                failure.add_note("SBOX_KEY_RETIREMENT_FAILED")
        for number, handler in previous.items():
            try:
                signal.signal(number, handler)
            except BaseException as error:  # noqa: BLE001 -- One failed handler restoration must not prevent the remaining handlers.
                if failure is None:
                    failure = error
                else:
                    failure.add_note("SBOX_SIGNAL_RETIREMENT_FAILED")
        if primary is None and failure is not None:
            raise failure


def take_root_key(descriptor: int = KEY_FD) -> KeyPayload:
    """Future PID 1 integration calls this before any other key handling."""
    harden_root()
    return KeyPayload.take_fifo(descriptor)


# L10 closed native release transport. None of these frames supplies a UID, argv or path.
_RELEASE_VERBS: Final = frozenset(
    {"release.observe", "release.selfcheck", "release.cli-install", "release.poll"}
)
_RELEASE_SECONDS: Final = 120
_RELEASE_OUTPUT: Final = 65536
_RELEASE_CHECK_LINES: Final = 2
_RELEASE_MAX_EXIT: Final = 255
_RELEASE_CLI_REFUSED_EXIT: Final = 78
_RELEASE_ID_FIELDS: Final = 9
_RELEASE_NAME: Final = re.compile(r"(?:stage-[0-9a-f]{32}|[0-9][A-Za-z0-9.!+_]{0,99})")


@dataclass(slots=True)
class _ReleaseRun:
    key: tuple[str, str, str, str]
    started: int
    group: _HelperGroup
    child: Child | None = None
    pending: bytearray = field(default_factory=bytearray)
    eof: bool = False
    failed: bool = False
    previous: int = 0
    executable_fd: int = -1
    executable_identity: tuple[int, ...] | None = None
    reaped: bool = False
    wait_status: int | None = None
    uids: tuple[int, ...] | None = None
    retirement_started: bool = False
    retirement_primary: BaseException | None = None
    retirement_errors: list[tuple[str, BaseException]] = field(default_factory=list)
    retirement_unknown: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.previous = self.started


def _release_identity_names(operation: object) -> tuple[str, str, str, str]:
    return (
        ("request_id", "operation", "provider", "version")
        if operation == "cli-install"
        else ("request_id", "operation", "candidate", "bundle_sha256")
    )


def _release_key(fields: dict[str, object]) -> tuple[str, str, str, str]:
    names = _release_identity_names(fields.get("operation"))
    if set(fields) != {"verb", *names}:
        raise SupervisorError("release frame refused")
    verb, request_id, operation, name, digest = (fields[key] for key in ("verb", *names))
    if (
        type(verb) is not str
        or verb not in _RELEASE_VERBS
        or type(operation) is not str
        or operation not in {"observe", "selfcheck", "cli-install"}
        or (verb != "release.poll" and verb != "release." + operation)
        or type(request_id) is not str
        or re.fullmatch(r"[0-9a-f]{32}", request_id) is None
        or type(name) is not str
        or type(digest) is not str
    ):
        raise SupervisorError("release frame refused")
    if operation == "cli-install":
        if name != "claude_cli" or re.fullmatch(r"[0-9][A-Za-z0-9.!+_]{0,99}", digest) is None:
            raise SupervisorError("release CLI frame refused")
    elif _RELEASE_NAME.fullmatch(name) is None or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise SupervisorError("release frame refused")
    return request_id, operation, name, digest


def _release_answer(
    key: tuple[str, str, str, str], state: str, reason: str, observation: object
) -> dict[str, object]:
    return dict(zip(_release_identity_names(key[1]), key, strict=True)) | {
        "format": "trader.native-release.v1",
        "state": state,
        "reason": reason,
        "observation": observation,
    }


def _release_observed_answer(
    key: tuple[str, str, str, str], observed: dict[str, object]
) -> dict[str, object]:
    """Project only the closed payload already read from the actual UID0 observation child."""
    refused = _release_answer(key, "REFUSED", "NATIVE_OBSERVATION_UNCONFIRMED", None)
    if set(observed) != {
        "bundle_sha256",
        "image",
        "target",
        "python_sha256",
        "live_authorized",
        "schemas",
        "reason",
    }:
        return refused
    if observed["bundle_sha256"] != key[3]:
        return refused
    if observed["schemas"] is None:
        if type(observed["reason"]) is not str or observed["reason"] not in {
            "SCHEMA_EXPORTS_UNAVAILABLE",
            "ROOT_OBSERVATION_UNAVAILABLE",
        }:
            return refused
        return _release_answer(key, "HOLD", observed["reason"], observed)
    schemas = observed["schemas"]
    if (
        type(schemas) is not dict
        or set(schemas) != {"core.db", "market.db"}
        or any(
            type(version) is not int or not 1 <= version <= 2**31 - 1
            for version in schemas.values()
        )
        or type(observed["live_authorized"]) is not bool
        or observed["reason"] != "NATIVE_FACTS_OBSERVED"
    ):
        return refused
    return _release_answer(key, "PASS", "NATIVE_FACTS_OBSERVED", observed)


def _release_cli_answer(
    key: tuple[str, str, str, str], observed: dict[str, object], exit_code: int
) -> dict[str, object]:
    """Only original Root child/reap proof calls this closed CLI metadata projection."""
    refused = _release_answer(key, "REFUSED", "NATIVE_CLI_INSTALL_UNCONFIRMED", None)
    if observed.get("provider") != key[2] or observed.get("version") != key[3]:
        return refused
    if observed.get("status") == "CLI_INSTALL_REFUSED":
        reason = observed.get("reason")
        if (
            exit_code != _RELEASE_CLI_REFUSED_EXIT
            or set(observed) != {"provider", "version", "status", "reason", "cleanup_debt"}
            or type(reason) is not str
            or re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", reason) is None
            or type(observed["cleanup_debt"]) is not bool
        ):
            return refused
        return _release_answer(key, "REFUSED", reason, observed)
    if (
        exit_code != 0
        or set(observed)
        != {
            "status",
            "provider",
            "version",
            "target_root",
            "tar_sha256",
            "installed_tree_format",
            "installed_tree_sha256",
            "installed_tree_measured",
            "activated",
            "executed",
        }
        or type(observed["status"]) is not str
        or observed["status"] not in {"CLI_TREE_INSTALLED", "CLI_TREE_ALREADY_INSTALLED"}
        or observed["target_root"] != "/data/bin/" + key[2] + "/" + key[3]
        or observed["installed_tree_format"] != "brain.cli.tree.v1"
        or observed["installed_tree_measured"] is not True
        or observed["activated"] is not False
        or observed["executed"] is not False
        or any(
            type(digest) is not str or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            for digest in (observed["tar_sha256"], observed["installed_tree_sha256"])
        )
    ):
        return refused
    return _release_answer(key, "PASS", str(observed["status"]), observed)


def _release_finish(run: _ReleaseRun, uids: tuple[int, ...], exit_code: int) -> dict[str, object]:  # noqa: PLR0911 -- Closed mutually exclusive native result variants.
    refused = _release_answer(
        run.key,
        "REFUSED",
        "NATIVE_CLI_INSTALL_UNCONFIRMED"
        if run.key[1] == "cli-install"
        else "NATIVE_OBSERVATION_UNCONFIRMED",
        None,
    )
    if os.getresuid() != (0, 0, 0) or run.failed or not run.eof or exit_code < 0:
        return refused
    lines = bytes(run.pending).splitlines()
    try:
        if run.key[1] == "cli-install":
            if uids != (0, 0, 0, 0) or len(lines) != 1:
                return refused
            return _release_cli_answer(run.key, _object(lines[0]), exit_code)
        if run.key[1] == "observe":
            if uids != (0, 0, 0, 0) or exit_code != 0 or len(lines) != 1:
                return refused
            observed = _object(lines[0])
            return _release_observed_answer(run.key, observed)
        if (
            uids != (CORE_UID,) * 4
            or len(lines) != _RELEASE_CHECK_LINES
            or exit_code > _RELEASE_MAX_EXIT
        ):
            return refused
        if run.executable_identity is None:
            return _release_answer(run.key, "REFUSED", "NATIVE_EXECUTABLE_UNOBSERVED", None)
        prepared, checked = _object(lines[0]), _object(lines[1])
        argv = _release_selfcheck_argv(run.key[2])
        if (
            set(prepared)
            != {"event", "bundle_sha256", "argv_sha256", "executable_sha256", "executable_identity"}
            or prepared["event"] != "root.selfcheck.prepared"
            or prepared["bundle_sha256"] != run.key[3]
            or prepared["executable_identity"] != list(run.executable_identity)
            or prepared["argv_sha256"] != _release_argv_hash(argv)
            or type(prepared["executable_sha256"]) is not str
            or re.fullmatch(r"[0-9a-f]{64}", prepared["executable_sha256"]) is None
            or set(checked) != {"event", "state"}
            or checked["event"] != "selfcheck"
            or checked["state"] not in {"PASS", "REFUSED"}
            or (checked["state"] == "PASS") != (exit_code == 0)
        ):
            return refused
        observation = {
            "observer_uid": os.geteuid(),
            "uid": uids[0],
            "bundle_sha256": run.key[3],
            "argv_sha256": prepared["argv_sha256"],
            "executable_sha256": prepared["executable_sha256"],
            "state": checked["state"],
            "exit_code": exit_code,
        }
        return _release_answer(run.key, checked["state"], "KEYLESS_L8_METADATA_ONLY", observation)
    except (ValueError, TypeError):
        return refused


def _release_selfcheck_argv(name: str) -> tuple[str, ...]:
    if type(name) is not str or _RELEASE_NAME.fullmatch(name) is None:
        raise SupervisorError("release candidate refused")
    return (
        "/data/releases/" + name + "/venv/bin/python",
        "-I",
        "-B",
        "-m",
        "trader.sys.service.selfcheck",
        "--bootstrap",
        "/etc/trader/bootstrap.toml",
    )


def _release_argv_hash(argv: tuple[str, ...]) -> str:
    # Same original trader_release.argv_hash grammar, no shell or caller argv.
    import hashlib  # noqa: PLC0415 -- Stdlib-only fixed tuple digest.

    return hashlib.sha256(json.dumps(argv, separators=(",", ":")).encode("ascii")).hexdigest()


def _release_file_identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _release_exec_probe(run: _ReleaseRun) -> None:  # noqa: PLR0911, PLR0912, C901, PLR0915 -- Closed native transition/unknown/refusal paths never invent a witness.
    """Known owned PID only: bind the physically executed file before the native waiter reaps."""
    if os.getresuid() != (0, 0, 0) or run.group.pid is None or b"\n" not in run.pending:
        return
    try:
        prepared = _object(bytes(run.pending).split(b"\n", 1)[0])
    except (ValueError, SupervisorError):
        run.failed = True
        return
    identity = prepared.get("executable_identity")
    if (
        set(prepared)
        != {"event", "bundle_sha256", "argv_sha256", "executable_sha256", "executable_identity"}
        or prepared["event"] != "root.selfcheck.prepared"
        or prepared["bundle_sha256"] != run.key[3]
        or prepared["argv_sha256"] != _release_argv_hash(_release_selfcheck_argv(run.key[2]))
        or type(identity) is not list
        or len(identity) != _RELEASE_ID_FIELDS
        or any(type(value) is not int or value < 0 for value in identity)
    ):
        run.failed = True
        return
    view = _ProcCensus()
    descriptor = -1
    primary: BaseException | None = None
    try:
        before, uids = _source_process(view, run.group.pid)
        if uids != (CORE_UID,) * 4:
            return  # Trusted Root helper/setpriv has not completed the physical transition yet.
        if before[0] != os.getpid() or before[3] != run.group.start:
            run.failed = True
            return
        # This is the fixed kernel magic link for OUR exact retained child, no caller proc path.
        descriptor = os.open(
            str(run.group.pid) + "/exe",
            os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=view.fd,
        )
        actual = _release_file_identity(os.fstat(descriptor))
        after, uids = _source_process(view, run.group.pid)
        if after != before or uids != (CORE_UID,) * 4:
            run.failed = True
            return
        if actual != tuple(identity):
            return  # Original setpriv/prlimit may still be completing the fixed exec chain.
        view.check()
        run.executable_identity = actual
        run.executable_fd, descriptor = descriptor, -1
    except OSError as failure:
        primary = failure
        return  # A process too fast to observe never becomes a fabricated executable witness.
    except BaseException as failure:
        primary = failure
        raise
    finally:
        cleanup_failed = False
        if descriptor >= 0:
            run.retirement_unknown["probe executable fd"] = descriptor
            try:
                os.close(descriptor)
            except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                cleanup_failed = True
                run.retirement_errors.append(("probe executable fd", failure))
                if primary is None:
                    primary = failure
                elif primary is not failure:
                    primary.add_note("release secondary cleanup failure: probe executable fd")
            else:
                del run.retirement_unknown["probe executable fd"]
        run.retirement_unknown["probe proc view"] = view.fd
        try:
            view.close()
        except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
            cleanup_failed = True
            run.retirement_errors.append(("probe proc view", failure))
            if primary is None:
                primary = failure
            elif primary is not failure:
                primary.add_note("release secondary cleanup failure: probe proc view")
        else:
            del run.retirement_unknown["probe proc view"]
        if cleanup_failed:
            run.failed = True
            if primary is None:
                primary = SupervisorError("release probe cleanup unconfirmed")
            previous_errors = vars(primary).get("release_cleanup_errors", ())
            if type(previous_errors) is not tuple:
                previous_errors = ()
            vars(primary)["release_cleanup_errors"] = previous_errors + tuple(run.retirement_errors)
            run.retirement_primary = primary
            raise primary


if __name__ == "__main__":
    raise SystemExit("L9 IMAGE/release integration is required; no services were launched")
