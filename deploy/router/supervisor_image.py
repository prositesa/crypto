#!/usr/local/bin/python3 -I
# Standalone IMAGE source; Docker COPY supplies executable mode for ForceCommand.
"""L9 IMAGE composition for the frozen stdlib supervisor, never a release authority.

Without an activated L10 release (``/data/releases/current``) the image runs
supervised SSH with Core/portal HELD. With one, Core is declared from that
release only after its installed receipt (INSTALLED/VERIFIED, manifest digest,
version) is consistent, and the watchdog polls at the release's own registry
heartbeat interval, read exactly as Core reads it. The selector checks
consistency of deploy-written records; it does not authenticate the producer,
activate a release or grant authority. Portal uses the same selected release and its
original bootstrap; the image
prepares only existing private TLS/device/PairUnix custody before its native role starts.
"""

from __future__ import annotations

import errno
import fcntl
import grp
import hashlib
import importlib.util
import json
import os
import pwd
import re
import secrets
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
from contextlib import AbstractContextManager, contextmanager, suppress
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence
    from types import ModuleType

    from deploy.router import lab_job as lab_job_types
    from deploy.router import lab_sandbox as lab_sandbox_types
    from deploy.router import portal_tls as portal_tls_types
    from deploy.router import supervisor as kernel_types
    from deploy.router import trader_release as native_release_types

LIB: Final = Path("/usr/local/lib/trader-vps")
KERNEL: Final = LIB / "supervisor.py"
KERNEL_SHA: Final = "6a300628a76c2338b68876ed60cead49fc3581b363da7b5a270163fe7d76349c"
_SAFEBOX_PAIR_DISPLAY: Final = re.compile(
    r"[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{3}-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{3}\Z"
)
_SAFEBOX_PAIR_DECISION_WORDS: Final = 3
RUN: Final = Path("/run/trader-vps")
CORE_RUN: Final = Path("/run/trader-core")
TOOL_RUN: Final = Path("/run/trader-tool")
STATE: Final = Path("/data/state")
LOGS: Final = Path("/data/logs")
PORTAL: Final = Path("/data/portal")
PORTAL_RUN: Final = Path("/run/trader-portal")
_PORTAL_RUN_MODE: Final = 0o750
_PORTAL_DEVICE_FILES: Final = ("devices.json", "devices.lock")
_PORTAL_DEVICE_INIT: Final = (
    "from trader_dash.devices import create_portal_devices\n"
    "from trader_domain.clock import SystemClock\n"
    "with create_portal_devices(SystemClock()):\n"
    "    pass\n"
)
RELEASES: Final = Path("/data/releases")
# L10 activation's atomic symlink flip (linux-design PLAN L10); never created here.
CURRENT: Final = "current"
BOOTSTRAP: Final = Path("/etc/trader/bootstrap.toml")
RECEIPT: Final = "receipt.json"
MANIFEST: Final = "manifest.json"
# trader_release.Directory.write default; the receiver's records are deploy:coresock 0640.
RELEASE_FILE_MODE: Final = 0o640
# release_manifest.release_version and flat_name (MAX_NAME 100), plus FORMAT and epochs.
_RELEASE_VERSION: Final = re.compile(r"[0-9][A-Za-z0-9.!+_]{0,99}")
_SAFEBOX_SLOT: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_RELEASE_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
MANIFEST_FORMAT: Final = 1
MIN_EPOCH: Final = 315532800
MAX_EPOCH: Final = 4102444800
NS: Final = 1_000_000_000
PROBE_SECONDS: Final = 60
# Core's own L8 read (app.main): load_settings(bootstrap, ()) then the registry key.
_HEARTBEAT_PROBE: Final = (
    "import sys\n"
    "from pathlib import Path\n"
    "from trader.config.keys import RUNTIME_HEARTBEAT_INTERVAL_S as key\n"
    "from trader.config.settings import load_settings\n"
    "sys.stdout.write(str(load_settings(Path(sys.argv[1]), ()).get(key)) + '\\n')\n"
)
_PROBE_OUTPUT: Final = re.compile(rb"[1-9][0-9]{0,5}\n")
MAX_ENV: Final = 1024 * 1024
MAX_META: Final = 65536
MOUNTINFO_MIN_FIELDS: Final = 10
KEY_TEXT_BOUND: Final = 55
HEALTH_AGE_NS: Final = 30 * 1_000_000_000
CORE_UID: Final = 1001
PORTAL_UID: Final = 1002
DEPLOY_UID: Final = 1003
CORESOCK_GID: Final = 1004
SUPCTL_GID: Final = 1005
FD3: Final = 3
BRAINRUN_GID: Final = 1110
BRAIN_STATE: Final = Path("/data/brain/state")
BRAIN_LOGS: Final = Path("/data/brain/logs")
BRAIN_ROLE: Final = Path("/run/brain/role")
SBOX_HEALTH: Final = Path("/usr/local/bin/trader-sbox-health")
CORE_BRAIN_LINK: Final = Path("/run/trader-brain")
CORE_BRAIN_LINK_MODE: Final = 0o710
SBREL: Final = Path("/run/trader-sbrel")
ATTEST_LINK: Final = Path("/run/trader-attest")
SPAWN_HELPER: Final = LIB / "brain_spawn_helper.py"
ATTESTD_SOCKET: Final = Path("/run/brain/attestd.sock")
ATTESTD_BACKLOG: Final = 16
ATTESTD_SOCKET_MODE: Final = 0o660
BRAIN_RUN_MODE: Final = 0o711
_HELPER_CLEANUP_MAX_MS: Final = 300_000
BRAIN_INSTALL: Final = Path("/opt/brain-sb")
BRAIN_EXPORT_LOADER: Final = LIB / "brain_release.py"
BRAIN_POLICY: Final = LIB / "brain_root_policy.py"
BRAIN_RUNTIME_POLICY: Final = LIB / "brain_runtime_policy.py"
BRAIN_STARTUP: Final = LIB / "brain_startup.py"
BRAIN_COORDINATOR: Final = LIB / "brain_startup_coordinator.py"
_BRAIN_POLICY_DATA: Final = Path("/run/brain/runtime-policy.json")
_OPERATION_HEADER: Final = struct.Struct("!QQQI")
_VERSION_RAW_STATUS_MAX: Final = 0xFFFF
_BRAIN_HELD: Final = "HELD_SIGNED_SAFEBOX_RELEASE_UNAVAILABLE"
_HELD: Final = "HELD_RELEASE_DECLARATION_UNAVAILABLE"
_HELD_REFUSED: Final = "HELD_RELEASE_DECLARATION_REFUSED"
_WRAPPERS: Final[dict[str, Literal["vault", "ctl", "safebox"]]] = {
    "--wrapper-vault": "vault",
    "--wrapper-ctl": "ctl",
    "--wrapper-safebox": "safebox",
}
_FINGERPRINT: Final = re.compile(
    r"sha256 Fingerprint=([0-9A-F]{2}(?::[0-9A-F]{2}){31})", re.IGNORECASE
)
_ENV: Final = {
    "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    "LANG": "C.UTF-8",
    "TZ": "UTC",
    "PYTHONUTF8": "1",
    "HOME": "/",
}


class ImageError(ValueError):
    """A closed diagnostic that never contains input, key or subprocess output."""


class VersionOperationalError(RuntimeError):
    """Stable IMAGE type for completed local VERSION failures across held module loads."""

    def __init__(self, code: str, wait_status: int, cleanup: str = "COMPLETE") -> None:
        if (
            type(code) is not str
            or code not in {"CLI_EXIT_NONZERO", "CLI_VERSION_UNOBSERVED", "CLI_VERSION_MISMATCH"}
            or type(wait_status) is not int
            or not 0 <= wait_status <= _VERSION_RAW_STATUS_MAX
            or not os.WIFEXITED(wait_status)
            or (code == "CLI_EXIT_NONZERO") != (os.WEXITSTATUS(wait_status) != 0)
            or cleanup != "COMPLETE"
        ):
            raise ImageError("IMAGE VERSION result refused")
        super().__init__(code)
        self.code, self.wait_status, self.cleanup = code, wait_status, cleanup


class VersionFailure(Protocol):
    code: str
    wait_status: int
    cleanup: str


class OperationSpawn(Protocol):
    def __call__(
        self,
        argv: tuple[str, ...],
        cwd: Path,
        env: dict[str, str],
        incoming: int | None,
        *,
        track_pidfd: bool = False,
    ) -> kernel_types.Child: ...


class Kernel(Protocol):
    ServiceSpec: type[kernel_types.ServiceSpec]
    ModelPolicy: type[kernel_types.ModelPolicy]
    ChronosModel: type[kernel_types.ChronosModel]
    LabLimits: type[kernel_types.LabLimits]
    LabJobLaunch: type[kernel_types.LabJobLaunch]
    LAB_UID: int
    LAB_GID: int
    MODEL_INPUT_FD: int
    MODEL_OUTPUT_FD: int
    Supervisor: type[kernel_types.Supervisor]
    SafeDirectory: type[kernel_types.SafeDirectory]
    KeyPayload: type[kernel_types.KeyPayload]
    LogSink: type[kernel_types.LogSink]
    NativeClock: type[kernel_types.NativeClock]
    InstallationLease: type[kernel_types.InstallationLease]
    SupervisorError: type[kernel_types.SupervisorError]
    _fork_exec: OperationSpawn
    _helper_file_identity: Callable[[os.stat_result], tuple[int, ...]]
    take_root_key: Callable[[int], kernel_types.KeyPayload]
    image_role_identity: Callable[[int], tuple[str, int, int, int, str]]
    ImageRoleNotLiveError: type[kernel_types.SupervisorError]
    sbox_mount_observation: Callable[[], bool]
    source_private_mount: Callable[[], bool]
    _source_root_peer: Callable[[socket.socket], tuple[int, tuple[int, int, int, int], int]]
    _source_control_piece: Callable[[socket.socket], bytes]
    _ProcCensus: type[kernel_types._ProcCensus]
    _source_process: Callable[
        [kernel_types._ProcCensus, int], tuple[tuple[int, int, int, int], tuple[int, ...]]
    ]
    _owned_pidfd: Callable[[int], int]
    _release_selfcheck_argv: Callable[[str], tuple[str, ...]]
    _release_file_identity: Callable[[os.stat_result], tuple[int, ...]]
    run_sbox_bootstrap: Callable[..., int]
    harden_root: Callable[[], None]
    core_service: Callable[[Path, Path, tuple[int, ...]], kernel_types.ServiceSpec]
    WATCHDOG_AGE: int
    PROVIDER_UIDS: Mapping[str, int]


class VerifiedBrainIdentity(Protocol):
    path: Path
    sv: str
    sequence: int
    bundle_sha256: str
    table_sha256: str


class BrainExportModule(Protocol):
    ReleaseError: type[ValueError]
    load_verified_release: Callable[[], VerifiedBrainIdentity]


class InstalledPolicy(Protocol):
    def installed_providers(self) -> tuple[str, ...]: ...


class PolicyClass(Protocol):
    def from_paths(self, release: Path) -> InstalledPolicy: ...


class BrainPolicyModule(Protocol):
    RootPolicy: PolicyClass


class AccountOperationRegistration(Protocol):
    provider: str
    version: str
    timeout_ms: int
    purposes: tuple[str, ...]
    logout: Mapping[str, object]
    verifier: Mapping[str, object]
    logout_sha256: str
    verifier_sha256: str


class AccountOperationPolicy(Protocol):
    def account_operation_profile(self, provider: str) -> AccountOperationRegistration | None: ...

    def account_operation_approved_tree_pin(self, provider: str) -> str: ...


class AccountOperationPolicyClass(Protocol):
    def from_paths(self, release: Path) -> AccountOperationPolicy: ...


class AccountOperationPolicyModule(Protocol):
    RootPolicy: AccountOperationPolicyClass
    helper: AccountOperationPolicyErrors


class AccountOperationPolicyErrors(Protocol):
    HelperError: type[Exception]


class TransportSettings(Protocol):
    helper_cleanup_timeout_ms: int
    observation_max_age_ms: int
    version_timeout_ms: int
    version_frame_timeout_ms: int
    version_cleanup_timeout_ms: int

    def runner_arguments(self) -> tuple[str, ...]: ...

    def version_arguments(self) -> dict[str, int]: ...


class RuntimePolicyModule(Protocol):
    RuntimePolicyError: type[ValueError]
    defaults: Callable[[], TransportSettings]
    load: Callable[[], TransportSettings]
    publish: Callable[[], Path]


class BrainStartupModule(Protocol):
    VersionOperationalError: type[RuntimeError]

    def observe(
        self,
        trusted_release: Path,
        provider: str,
        model: str,
        *,
        timeout_ms: int,
        frame_timeout_ms: int,
        cleanup_timeout_ms: int,
    ) -> Path: ...

    def observe_version(
        self,
        trusted_release: Path,
        provider: str,
        *,
        timeout_ms: int,
        frame_timeout_ms: int,
        cleanup_timeout_ms: int,
    ) -> Path: ...


def require_root() -> None:
    if os.geteuid() != 0:
        raise ImageError("IMAGE root required")


def _regular(path: Path, uid: int, mode: int | None = None, *, read: bool = True) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(descriptor)
        current = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != uid
            or info.st_nlink != 1
            or info.st_mode & 0o022
            or (mode is not None and stat.S_IMODE(info.st_mode) != mode)
            or (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino)
        ):
            raise ImageError("IMAGE file refused")
        if not read:
            return b""
        data = os.read(descriptor, MAX_ENV + 1)
        if len(data) > MAX_ENV:
            raise ImageError("IMAGE file limit refused")
        return data
    finally:
        os.close(descriptor)


def load_kernel() -> Kernel:
    require_root()
    for directory in (Path("/usr"), Path("/usr/local"), Path("/usr/local/lib"), LIB):
        info = directory.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or directory.resolve(strict=True) != directory
        ):
            raise ImageError("IMAGE library ownership refused")
    data = _regular(KERNEL, 0, 0o644)
    if hashlib.sha256(data).hexdigest() != KERNEL_SHA:
        raise ImageError("IMAGE kernel identity refused")
    name = "_trader_frozen_supervisor"
    spec = importlib.util.spec_from_file_location(name, KERNEL)
    if spec is None or spec.loader is None:
        raise ImageError("IMAGE kernel loader refused")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    # Execute the bytes just pinned, not a later pathname read or a writable pyc.
    exec(compile(data, str(KERNEL), "exec"), module.__dict__)  # noqa: S102 -- Root-owned pinned IMAGE.
    return cast("Kernel", module)


def _object(data: bytes) -> dict[str, object]:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for name, value in items:
            if name in result:
                raise ImageError("IMAGE duplicate metadata refused")
            result[name] = value
        return result

    try:
        value: object = json.loads(data, object_pairs_hook=pairs)
    except (ValueError, UnicodeDecodeError, RecursionError):
        # Deep nesting under MAX_META is a malformed record, never an image crash.
        raise ImageError("IMAGE metadata refused") from None
    if type(value) is not dict:
        raise ImageError("IMAGE metadata object required")
    return value


def _proc(pid: int) -> tuple[str, int, int]:
    if type(pid) is not int or pid <= 1:
        raise ImageError("IMAGE process identity refused")
    # Read the kernel leader view; emulation can synthesize the self /stat entry.
    text = Path(f"/proc/{pid}/task/{pid}/stat").read_text(encoding="utf-8")
    values = text[text.rindex(")") + 2 :].split()
    return values[0], int(values[1]), int(values[19])


def liveness(k: Kernel, *, brain: bool = False) -> tuple[int, int]:
    """Root-private metadata plus actual live processes; no account/network/READY claim."""
    require_root()
    run = k.SafeDirectory(RUN, 0)
    try:
        identity_bytes = run.read("supervisor.pid", MAX_META)
        status_bytes = run.read("status.json", MAX_META)
        if identity_bytes is None or status_bytes is None:
            raise ImageError("IMAGE liveness metadata absent")
        identity, status = _object(identity_bytes), _object(status_bytes)
        if status.get("pid_receipt") == "UNCONFIRMED":
            raise ImageError("IMAGE supervisor PID receipt unconfirmed")
        pid, ticks = identity.get("pid"), identity.get("start_ticks")
        stamp = status.get("ts_mono_ns")
        if type(pid) is not int or type(ticks) is not int or type(stamp) is not int:
            raise ImageError("IMAGE liveness native fields refused")
        process_state, _, actual_ticks = _proc(pid)
        if actual_ticks != ticks or process_state in {"Z", "X", "T"}:
            raise ImageError("IMAGE supervisor not alive")
        age = k.NativeClock.mono_ns() - stamp
        if not 0 <= age <= HEALTH_AGE_NS or status.get("stopping") is not False:
            raise ImageError("IMAGE status stale")
        services = status.get("services")
        if type(services) is not dict or type(services.get("sshd")) is not dict:
            raise ImageError("IMAGE SSH state absent")
        if brain and any(name in services for name in ("core", "portal")):
            raise ImageError("IMAGE brain service scope refused")
        ssh = services["sshd"]
        ssh_pid = ssh.get("pid")
        if ssh.get("state") != "RUNNING" or type(ssh_pid) is not int:
            raise ImageError("IMAGE SSH not running")
        ssh_state, parent, _ = _proc(ssh_pid)
        if parent != pid or ssh_state in {"Z", "X", "T"}:
            raise ImageError("IMAGE SSH process refused")
        os.kill(pid, 0)
        os.kill(ssh_pid, 0)
        return pid, ssh_pid
    finally:
        run.close()


def payload_from_initial_environment(block: bytearray) -> bytearray:
    """Pure bounded L6 transport projection; does not authenticate or log a key.

    Caller owns/wipes the original block. Oversize/newline/multiple occurrences
    are a fixed malformed envelope, so native L6 can report malformed calmly.
    """
    values: dict[bytes, bytes] = {}
    malformed = len(block) > MAX_ENV
    for entry in block.split(b"\x00"):
        raw_name, _, raw_value = entry.partition(b"=")
        name, value = bytes(raw_name), bytes(raw_value)
        if name not in {b"TRADER_VAULT_KEY", b"TRADER_VAULT_KEY_NEXT"}:
            continue
        if name in values or len(value) > KEY_TEXT_BOUND or b"\n" in value or b"\r" in value:
            malformed = True
        values[name] = value
    if malformed:
        return bytearray(b"current=invalid-key\nnext=\n")
    return bytearray(
        b"current="
        + values.get(b"TRADER_VAULT_KEY", b"")
        + b"\nnext="
        + values.get(b"TRADER_VAULT_KEY_NEXT", b"")
        + b"\n"
    )


def read_pid1_payload() -> bytearray:
    """Future ROOT wrapper API only; never called by default held wrapper CLI."""
    require_root()
    block = bytearray()
    descriptor = os.open("/proc/1/environ", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if os.fstat(descriptor).st_uid != 0:
            raise ImageError("IMAGE PID1 environment ownership refused")
        while len(block) <= MAX_ENV:
            part = os.read(descriptor, MAX_ENV + 1 - len(block))
            if not part:
                break
            block.extend(part)
        return payload_from_initial_environment(block)
    finally:
        block[:] = bytes(len(block))
        block.clear()
        os.close(descriptor)


def wrapper_command(
    k: Kernel, kind: Literal["vault", "ctl"], release: Path, arguments: Sequence[str]
) -> kernel_types.ServiceSpec:
    """Explicit trusted L10 caller supplies the already selected release, not a new manifest."""
    if kind not in {"vault", "ctl"} or any(word.startswith("--vault-key-fd") for word in arguments):
        raise ImageError("IMAGE wrapper arguments refused")
    needs_key = kind == "vault" or tuple(arguments[:1]) not in {("market",), ("risk",)}
    fd_option = ("--vault-key-fd", "3") if needs_key else ()
    return k.ServiceSpec(
        "core",
        (
            str(release / "venv/bin/python"),
            "-I",
            "-m",
            f"trader.admin.{kind}",
            *fd_option,
            *arguments,
        ),
        release,
        (CORESOCK_GID,),
    )


def execute_wrapper(
    k: Kernel, kind: Literal["vault", "ctl"], release: Path, arguments: Sequence[str]
) -> None:
    """Future verified-release ROOT caller: proc1 -> fresh FIFO -> uid1001/env-i equivalent."""
    require_root()
    k.harden_root()
    if release.resolve(strict=True) != release or not release.is_relative_to(RELEASES):
        raise ImageError("IMAGE wrapper release refused")
    for path in (RELEASES, release, release / "venv", release / "venv/bin"):
        info = path.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid not in {0, DEPLOY_UID}
            or info.st_mode & 0o022
        ):
            raise ImageError("IMAGE wrapper release ownership refused")
    spec = wrapper_command(k, kind, release, arguments)
    keys = None
    try:
        if "--vault-key-fd" in spec.argv:
            if "--prepare-sbox-import" in arguments:
                raise ImageError("IMAGE source preparation requires Root transition")
            _source_control(k, "core-key-borrow")  # Register actual PID/birth BEFORE PID1 key read.
            keys = k.KeyPayload(read_pid1_payload())
            descriptor = keys.pipe(uid=CORE_UID)
            try:
                os.dup2(descriptor, FD3, inheritable=True)
                os.set_inheritable(FD3, True)  # noqa: FBT003 -- Native owned FIFO transfer flag.
            finally:
                if descriptor != FD3:
                    os.close(descriptor)
        else:
            # Existing native ctl market/risk routes explicitly reject even a key FD.
            with suppress(OSError):
                os.close(FD3)
        os.chdir(release)
        # All nonstandard inherited descriptors are closed; fixed env never carries keys.
        for entry in Path("/proc/self/fd").iterdir():
            fd = int(entry.name)
            if fd > FD3:
                with suppress(OSError):
                    os.close(fd)
        command = spec.command()
        os.execve(command[0], command, spec.environment())  # noqa: S606 -- Trusted fixed wrapper.
    finally:
        if keys is not None:
            keys.close()
        with suppress(OSError):
            os.close(FD3)


def _portal_command(k: Kernel, argv: tuple[str, ...], directory: Path) -> bytes:
    spec = k.ServiceSpec("portal", argv, directory)
    result = subprocess.run(  # noqa: S603 -- Fixed local portal bootstrap/OpenSSL through declared uid/cap drop.
        spec.command(),
        cwd=directory,
        env=spec.environment(),
        capture_output=True,
        timeout=30,
        start_new_session=True,
        check=False,
        umask=0o077,
    )
    if result.returncode:
        raise ImageError("IMAGE TLS command refused")
    return result.stdout


def ensure_tls(k: Kernel) -> str:
    """The old synchronous self-signed bootstrap is retired; native owner is required."""
    del k
    raise ImageError("IMAGE Portal TLS requires its native Root owner")


@dataclass(frozen=True, slots=True)
class ActiveRelease:
    """The activated, receipt-consistent release; a selection, not an authority."""

    path: Path
    built_utc_ns: int


def release_declared() -> bool:
    """Cheap no-follow presence check; absence means HELD before any key or kernel load."""
    try:
        (RELEASES / CURRENT).lstat()
    except FileNotFoundError:
        return False
    return True


def _held_group(descriptor: int) -> None:
    if os.fstat(descriptor).st_gid != CORESOCK_GID:
        raise ImageError("IMAGE release group refused")


def _release_tree(release: Path) -> None:
    for path in (release / "venv", release / "venv/bin"):
        info = path.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid not in {0, DEPLOY_UID}
            or info.st_mode & 0o022
        ):
            raise ImageError("IMAGE release tree refused")
    python = (release / "venv/bin/python").lstat()
    if (
        not stat.S_ISREG(python.st_mode)
        or python.st_uid != DEPLOY_UID
        or python.st_mode & 0o022
        or not python.st_mode & stat.S_IXUSR
    ):
        raise ImageError("IMAGE release interpreter refused")


def _release_record(directory: kernel_types.SafeDirectory, name: str) -> bytes:
    data = directory.read(name, MAX_META, mode=RELEASE_FILE_MODE)
    if data is None:
        raise ImageError("IMAGE release record absent")
    return data


def active_release(k: Kernel) -> ActiveRelease | None:
    """Select ``current`` only when it names an INSTALLED/VERIFIED receiver record.

    The deploy receiver wrote these records; this checks their consistency (receipt
    fields, manifest digest, version, ownership) and never repairs, activates or
    authenticates them. Absence of ``current`` is HELD (None); anything else wrong
    is a closed refusal.
    """
    require_root()
    if not release_declared():
        return None
    releases = k.SafeDirectory(RELEASES, DEPLOY_UID)
    try:
        _held_group(releases.fd)
        link = os.stat(CURRENT, dir_fd=releases.fd, follow_symlinks=False)
        if not stat.S_ISLNK(link.st_mode) or link.st_uid != DEPLOY_UID:
            raise ImageError("IMAGE current release refused")
        version = os.readlink(CURRENT, dir_fd=releases.fd)
        if _RELEASE_VERSION.fullmatch(version) is None:
            raise ImageError("IMAGE current release refused")
        releases.check()
    finally:
        releases.close()
    path = RELEASES / version
    directory = k.SafeDirectory(path, DEPLOY_UID)
    try:
        _held_group(directory.fd)
        receipt = _object(_release_record(directory, RECEIPT))
        manifest_bytes = _release_record(directory, MANIFEST)
        if (
            set(receipt) != {"v", "state", "version", "bundle_sha256", "manifest_sha256", "reason"}
            or type(receipt["v"]) is not int
            or receipt["v"] != 1
            or receipt["state"] != "INSTALLED"
            or receipt["reason"] != "VERIFIED"
            or receipt["version"] != version
            or type(receipt["bundle_sha256"]) is not str
            or _RELEASE_DIGEST.fullmatch(receipt["bundle_sha256"]) is None
            or receipt["manifest_sha256"] != hashlib.sha256(manifest_bytes).hexdigest()
        ):
            raise ImageError("IMAGE release receipt refused")
        manifest = _object(manifest_bytes)
        epoch = manifest.get("source_date_epoch")
        if (
            type(manifest.get("format")) is not int
            or manifest["format"] != MANIFEST_FORMAT
            or manifest.get("version") != version
            or type(epoch) is not int
            or not MIN_EPOCH <= epoch <= MAX_EPOCH
        ):
            raise ImageError("IMAGE release manifest refused")
        _release_tree(path)
        directory.check()
        return ActiveRelease(path, epoch * NS)
    finally:
        directory.close()


def watchdog_poll(k: Kernel, release: ActiveRelease) -> int:
    """Deliver the release's own registry heartbeat interval as the watchdog poll.

    L8 registered ``runtime.heartbeat.interval_s`` and moved no watchdog key; the stale
    age stays the kernel's plan literal (60 s). The value is read by the selected
    release under the Core identity exactly as Core's entry reads it, never assumed.
    An interval that leaves fewer than two heartbeats per watchdog window would make
    the watchdog kill a healthy Core, so it is refused (engineering bound, not a default).
    The probe carries Core's own supplementary group: the receiver's release directories
    are deploy:coresock 0750, so a Core identity with cleared groups could not enter them.
    """
    spec = k.ServiceSpec(
        "core",
        (
            str(release.path / "venv/bin/python"),
            "-I",
            "-B",
            "-c",
            _HEARTBEAT_PROBE,
            str(BOOTSTRAP),
        ),
        release.path,
        core_groups(),
    )
    result = subprocess.run(  # noqa: S603 -- Fixed probe through declared uid/cap drop.
        spec.command(),
        cwd=release.path,
        env=spec.environment(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=PROBE_SECONDS,
        check=False,
    )
    if result.returncode or _PROBE_OUTPUT.fullmatch(result.stdout) is None:
        raise ImageError("IMAGE watchdog registry refused")
    interval = int(result.stdout)
    if interval * 2 > k.WATCHDOG_AGE:
        raise ImageError("IMAGE watchdog interval refused")
    return interval


@dataclass(frozen=True, slots=True)
class Services:
    """Trusted caller API data, not a file schema or activation proof."""

    specs: tuple[kernel_types.ServiceSpec, ...]
    built_utc_ns: int
    watchdog_poll_s: int | None
    model_policy: kernel_types.ModelPolicy | None = None


MODEL_PROFILE: Final = LIB / "model-worker.json"
CHRONOS_PROFILE: Final = LIB / "chronos-worker.json"
LAB_JOB_PROFILE: Final = LIB / "lab-worker.json"
LAB_JOB_MODULE: Final = LIB / "lab_job.py"
LAB_SANDBOX_MODULE: Final = LIB / "lab_sandbox.py"
_MODEL_PROFILE_FIELDS: Final = frozenset(
    {
        "python",
        "model_directory",
        "manifest",
        "threads",
        "nproc",
        "max_manifest_bytes",
        "max_request_bytes",
        "max_response_bytes",
        "retained_results",
        "control_max_bytes",
        "frame_timeout_ms",
    }
)
_MODEL_ALLOCATIONS: Final = frozenset(
    {
        "threads",
        "nproc",
        "max_manifest_bytes",
        "max_request_bytes",
        "max_response_bytes",
        "retained_results",
        "control_max_bytes",
        "frame_timeout_ms",
    }
)
_MODEL_PRIVATE_ROOTS: Final = (
    Path("/data/vault"),
    Path("/data/guard"),
    Path("/opt/sbox-bootstrap"),
    Path("/data/brain"),
    Path("/run/brain"),
)


def _model_path(value: object, *, interpreter: bool = False) -> Path:
    if type(value) is not str:
        raise ImageError("IMAGE model path must be explicit text")
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts or (path.is_symlink() and not interpreter):
        raise ImageError("IMAGE model path refused")
    if any(
        path == private or private in path.parents or path in private.parents
        for private in _MODEL_PRIVATE_ROOTS
    ):
        raise ImageError("IMAGE model profile cannot expose private financial roots")
    return path


def _event_archive_root(value: object) -> Path | None:
    """Optional trusted directory metadata only; never a guessed or raw archive alias."""
    if value is None:
        return None
    try:
        root = _model_path(value)
        info = root.lstat()
        valid = (
            stat.S_ISDIR(info.st_mode)
            and root.resolve(strict=True) == root
            and read_only_mount(root, Path("/proc/self/mountinfo").read_text(encoding="utf-8"))
        )
    except (OSError, ValueError) as failure:
        _lab_unavailable("LAB_EVENT_ARCHIVE_UNAVAILABLE", failure)
        return None
    if not valid:
        _lab_unavailable("LAB_EVENT_ARCHIVE_UNAVAILABLE", ImageError("archive metadata refused"))
        return None
    return root


_JOB_RESOURCE_FIELDS: Final = (
    "uid",
    "gid",
    "address_space_bytes",
    "cpu_seconds",
    "open_files",
    "file_size_bytes",
    "processes",
)
_JOB_BOUND_FIELDS: Final = (
    "max_job_bytes",
    "max_recipe_bytes",
    "max_output_bytes",
    "max_events",
    "max_cases",
    "bar_capacity",
)
_JOB_CHANNEL_FIELDS: Final = ("max_control_bytes", "max_stderr_bytes", "frame_timeout_ms")


class LabSandboxModule(Protocol):
    LabSandboxPolicy: type[lab_sandbox_types.LabSandboxPolicy]

    def apply_lab_sandbox(self, policy: lab_sandbox_types.LabSandboxPolicy) -> None: ...


class LabJobModule(Protocol):
    JobResources: type[lab_job_types.JobResources]
    JobBounds: type[lab_job_types.JobBounds]
    LabJobPolicy: type[lab_job_types.LabJobPolicy]

    def admit_backtest_job(
        self,
        worker_request_json: bytes,
        input_fds: tuple[int, int],
        *,
        cleanup_deadline_ns: int,
        policy: lab_job_types.LabJobPolicy,
        clock: kernel_types.Clock,
        checkpoint: Callable[[], None],
    ) -> lab_job_types.BacktestJob: ...

    def build_job_launch(
        self,
        job: lab_job_types.BacktestJob,
        *,
        policy: lab_job_types.LabJobPolicy,
        output_fds: tuple[int, int],
    ) -> lab_job_types.JobLaunch: ...


@dataclass(frozen=True, slots=True)
class _ImageJobHooks:
    kernel: Kernel
    module: LabJobModule
    policy: lab_job_types.LabJobPolicy
    lab_sandbox: Callable[[], None]
    event_archive_root: Path | None = None

    def prepare(
        self,
        worker_request_json: bytes,
        input_fds: tuple[int, int],
        output_fds: tuple[int, int],
        *,
        cleanup_deadline_ns: int,
        clock: kernel_types.Clock,
    ) -> kernel_types.LabJobLaunch:
        def checkpoint() -> None:
            if clock.mono_ns() >= cleanup_deadline_ns:
                raise TimeoutError("original job cleanup deadline expired")

        job = self.module.admit_backtest_job(
            worker_request_json,
            input_fds,
            cleanup_deadline_ns=cleanup_deadline_ns,
            policy=self.policy,
            clock=clock,
            checkpoint=checkpoint,
        )
        launch = self.module.build_job_launch(job, policy=self.policy, output_fds=output_fds)
        resource = launch.resources
        if (resource.uid, resource.gid) != (self.kernel.LAB_UID, self.kernel.LAB_GID):
            raise ImageError("job identity differs from the installed Lab role")
        limits = self.kernel.LabLimits(
            resource.address_space_bytes,
            resource.cpu_seconds,
            resource.open_files,
            resource.file_size_bytes,
            resource.processes,
        )
        archive_root = self.event_archive_root
        if archive_root is not None:
            # Keep deadline failures outside the optional metadata refusal path.
            checkpoint()
            archive_root = _event_archive_root(str(archive_root))
            checkpoint()
        return self.kernel.LabJobLaunch(
            launch.argv,
            launch.cwd,
            limits,
            launch.public_metadata,
            launch.deadlines.deadline_ns,
            launch.deadlines.delivery_deadline_ns,
            launch.deadlines.cleanup_deadline_ns,
            lab_sandbox=self.lab_sandbox,
            event_archive_root=archive_root,
        )


def _job_allocations(value: object, names: tuple[str, ...]) -> dict[str, int]:
    if not isinstance(value, dict) or set(value) != set(names):
        raise ImageError("closed explicit Lab allocations required")
    result: dict[str, int] = {}
    for name in names:
        amount = value[name]
        if type(amount) is not int or amount < 0:
            raise ImageError("Lab allocations must be strict non-negative integers")
        result[name] = amount
    return result


def _lab_role(k: Kernel) -> None:
    """Observe the installed role; a source UID/GID declaration is insufficient."""
    try:
        account, group = pwd.getpwnam("lab"), grp.getgrnam("lab")
    except KeyError:
        raise ImageError("installed Lab account/group is absent") from None
    if (account.pw_uid, account.pw_gid, group.gr_gid) != (k.LAB_UID, k.LAB_GID, k.LAB_GID):
        raise ImageError("installed Lab account/group differs from IMAGE policy")


def _lab_job_service(
    k: Kernel,
    release: ActiveRelease,
) -> tuple[kernel_types.ServiceSpec, kernel_types.ModelPolicy] | None:
    try:
        LAB_JOB_PROFILE.lstat()
    except FileNotFoundError:
        return None
    row = _object(_regular(LAB_JOB_PROFILE, 0))
    fields = {
        "python",
        "resources",
        "bounds",
        "max_control_bytes",
        "max_stderr_bytes",
        "frame_timeout_ms",
    }
    if set(row) not in (fields, fields | {"event_archive_root"}):
        raise ImageError("closed installed Lab job profile required")
    controls = _job_allocations(
        {name: row[name] for name in _JOB_CHANNEL_FIELDS}, _JOB_CHANNEL_FIELDS
    )
    if any(amount <= 0 for amount in controls.values()):
        raise ImageError("positive explicit Lab channel allocations required")
    resource_values = _job_allocations(row["resources"], _JOB_RESOURCE_FIELDS)
    if (resource_values["uid"], resource_values["gid"]) != (k.LAB_UID, k.LAB_GID):
        raise ImageError("Lab profile cannot select another process identity")
    bound_values = row["bounds"]
    if not isinstance(bound_values, dict) or set(bound_values) != {
        *_JOB_BOUND_FIELDS,
        "max_financial_boundaries",
    }:
        raise ImageError("explicit independent Lab bounds required")
    financial = bound_values["max_financial_boundaries"]
    if financial is not None and (type(financial) is not int or financial <= 0):
        raise ImageError("independent financial-boundary allocation required")
    numeric = _job_allocations(
        {name: bound_values[name] for name in _JOB_BOUND_FIELDS}, _JOB_BOUND_FIELDS
    )
    python = _model_path(row["python"], interpreter=True)
    _regular(_model_path(str(python.resolve(strict=True))), 0, read=False)
    if not os.access(python, os.X_OK):
        raise ImageError("installed Lab interpreter is not executable")
    module = cast("LabJobModule", _image_module(LAB_JOB_MODULE, "_lab_job"))
    resources = module.JobResources(**resource_values)
    # Validate the actual fixed descriptor namespace before enabling the role.
    k.LabLimits(
        resources.address_space_bytes,
        resources.cpu_seconds,
        resources.open_files,
        resources.file_size_bytes,
        resources.processes,
    )
    bounds = module.JobBounds(**numeric, max_financial_boundaries=financial)
    policy = module.LabJobPolicy(
        python,
        release.path,
        resources,
        bounds,
        controls["max_control_bytes"],
        controls["max_stderr_bytes"],
    )
    sandbox = cast("LabSandboxModule", _image_module(LAB_SANDBOX_MODULE, "_lab_sandbox"))
    restrict = partial(sandbox.apply_lab_sandbox, sandbox.LabSandboxPolicy(workload="BACKTEST_JOB"))
    archive_root = _event_archive_root(row.get("event_archive_root"))
    hooks = _ImageJobHooks(k, module, policy, restrict, archive_root)
    return (
        k.ServiceSpec(
            "lab", (str(python), "-I", "-m", "trader_lab"), release.path, nproc=resources.processes
        ),
        k.ModelPolicy(None, policy.max_control_bytes, controls["frame_timeout_ms"], hooks),
    )


def _lab_unavailable(event: str, failure: BaseException) -> None:
    sys.stdout.write(
        json.dumps({"event": "image", "state": event, "error_type": type(failure).__name__}) + "\n"
    )


def _base_lab_service(
    model: tuple[kernel_types.ServiceSpec, kernel_types.ModelPolicy] | None,
    job: tuple[kernel_types.ServiceSpec, kernel_types.ModelPolicy] | None,
) -> tuple[kernel_types.ServiceSpec, kernel_types.ModelPolicy] | None:
    """Preserve the existing Fin/BACKTEST control-allocation precedence."""
    if model is None:
        return job
    if job is None:
        return model
    spec, model_policy = model
    job_policy = job[1]
    if (model_policy.control_max_bytes, model_policy.frame_timeout_ms) != (
        job_policy.control_max_bytes,
        job_policy.frame_timeout_ms,
    ):
        _lab_unavailable("LAB_JOB_UNAVAILABLE", ImageError("one Lab endpoint allocation required"))
        return model
    return spec, replace(model_policy, jobs=job_policy.jobs)


def lab_service(
    k: Kernel,
    release: ActiveRelease,
) -> tuple[kernel_types.ServiceSpec, kernel_types.ModelPolicy] | None:
    """Compose closed optional workloads on the same original one-child Lab owner."""
    model = job = chronos = None
    try:
        model = model_service(k, release)
    except (OSError, ValueError) as failure:
        _lab_unavailable("MODEL_UNAVAILABLE", failure)
    try:
        job = _lab_job_service(k, release)
    except (OSError, ValueError) as failure:
        _lab_unavailable("LAB_JOB_UNAVAILABLE", failure)
    try:
        chronos = _chronos_service(k, release)
    except (OSError, ValueError) as failure:
        _lab_unavailable("CHRONOS_UNAVAILABLE", failure)
    base = _base_lab_service(model, job)
    if base is None and chronos is None:
        return None
    _lab_role(k)
    if chronos is None:
        return base
    if base is None:
        return chronos
    base_spec, base_policy = base
    chronos_spec, chronos_policy = chronos
    if (base_policy.control_max_bytes, base_policy.frame_timeout_ms) != (
        chronos_policy.control_max_bytes,
        chronos_policy.frame_timeout_ms,
    ):
        # An optional Chronos declaration cannot disable valid Fin/BACKTEST.
        _lab_unavailable("CHRONOS_UNAVAILABLE", ImageError("one Lab endpoint allocation required"))
        return base
    if model is None:
        return chronos_spec, replace(chronos_policy, jobs=base_policy.jobs)
    return base_spec, replace(base_policy, chronos=chronos_policy.chronos)


@dataclass(frozen=True, slots=True)
class _ModelDeclaration:
    spec: kernel_types.ServiceSpec
    metadata: bytes
    control_max_bytes: int
    frame_timeout_ms: int
    sandbox: Callable[[], None]


def _model_metadata(
    value: dict[str, object],
    allocations: dict[str, int],
    workload: Literal["FINBERT", "CHRONOS_BOLT"],
) -> bytes:
    if workload == "FINBERT":
        if set(value) != {"model", "files", "runtime_wheels"}:
            raise ImageError("IMAGE model manifest differs from its existing native record")
        identity = {"model": value["model"]}
    else:
        if set(value) != {
            "model_id",
            "revision",
            "weights_sha256",
            "weights_bytes",
            "config_sha256",
            "config_bytes",
            "runtime_wheels",
        }:
            raise ImageError("IMAGE Chronos manifest differs from its existing native record")
        _chronos_manifest_fields(value)
        identity = {"model_id": value["model_id"], "model_revision": value["revision"]}
    # The JSON-native manifest shapes above are the existing canonical SHA inputs.
    # This is a configured identity, never an asset/runtime/READY qualification.
    runtime = hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
    ).hexdigest()
    return json.dumps(
        identity
        | {
            "runtime_sha256": runtime,
            "max_request_bytes": allocations["max_request_bytes"],
            "max_response_bytes": allocations["max_response_bytes"],
            "retained_results": allocations["retained_results"],
        },
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


def _chronos_manifest_fields(value: dict[str, object]) -> None:
    # Validate the original seven-field JSON shape without importing a model or
    # duplicating the worker's artifact/package admission and model semantics.
    for name in ("model_id", "revision", "weights_sha256", "config_sha256"):
        item = value[name]
        if type(item) is not str or not item:
            raise ImageError("IMAGE Chronos identity must be native text")
    for name in ("weights_sha256", "config_sha256"):
        if _RELEASE_DIGEST.fullmatch(cast("str", value[name])) is None:
            raise ImageError("IMAGE Chronos payload identity must be a SHA256")
    for name in ("weights_bytes", "config_bytes"):
        item = value[name]
        if type(item) is not int or item <= 0:
            raise ImageError("IMAGE Chronos sizes must be positive native integers")
    wheels = value["runtime_wheels"]
    if type(wheels) is not list:
        raise ImageError("IMAGE Chronos wheel rows must be an array")
    for row in wheels:
        if (
            type(row) is not list
            or len(row) != _MANIFEST_WHEEL_FIELDS
            or any(type(item) is not str or not item for item in row)
        ):
            raise ImageError("IMAGE Chronos wheels must preserve three native text fields")


_MANIFEST_WHEEL_FIELDS: Final = 3


def _model_declaration(
    k: Kernel,
    release: ActiveRelease,
    workload: Literal["FINBERT", "CHRONOS_BOLT"],
) -> _ModelDeclaration | None:
    """One fixed-profile reader/argv builder; no path or module comes from a request."""
    if workload not in {"FINBERT", "CHRONOS_BOLT"}:
        raise ImageError("closed IMAGE model workload required")
    path = MODEL_PROFILE if workload == "FINBERT" else CHRONOS_PROFILE
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    profile = _object(_regular(path, 0))
    if set(profile) != _MODEL_PROFILE_FIELDS:
        raise ImageError("IMAGE model profile fields refused")
    allocations: dict[str, int] = {}
    for name in _MODEL_ALLOCATIONS:
        value = profile[name]
        if type(value) is not int or value <= 0:
            raise ImageError("IMAGE model allocations must be explicit positive integers")
        allocations[name] = value
    directory = _model_path(profile["model_directory"])
    manifest = _model_path(profile["manifest"])
    python = _model_path(profile["python"], interpreter=True)
    if directory not in manifest.parents:
        raise ImageError("IMAGE model manifest must belong to its read-only asset mount")
    if not read_only_mount(directory, Path("/proc/self/mountinfo").read_text(encoding="utf-8")):
        raise ImageError("IMAGE model asset mount is not actually read-only")
    _regular(_model_path(str(python.resolve(strict=True))), 0, read=False)
    if not os.access(python, os.X_OK):
        raise ImageError("IMAGE model interpreter is not executable")
    raw = _regular(manifest, 0)
    if len(raw) > allocations["max_manifest_bytes"]:
        raise ImageError("IMAGE model manifest exceeds its explicit bound")
    public = _model_metadata(_object(raw), allocations, workload)
    variant = () if workload == "FINBERT" else ("--workload", "CHRONOS_BOLT")
    argv = (
        str(python),
        "-I",
        "-B",
        "-m",
        "trader_lab.model_worker",
        *variant,
        "--model-directory",
        str(directory),
        "--manifest",
        str(manifest),
        "--uid",
        str(k.LAB_UID),
        "--input-fd",
        str(k.MODEL_INPUT_FD),
        "--output-fd",
        str(k.MODEL_OUTPUT_FD),
        "--threads",
        str(allocations["threads"]),
        "--max-manifest-bytes",
        str(allocations["max_manifest_bytes"]),
        "--max-request-bytes",
        str(allocations["max_request_bytes"]),
        "--max-response-bytes",
        str(allocations["max_response_bytes"]),
    )
    sandbox = cast("LabSandboxModule", _image_module(LAB_SANDBOX_MODULE, "_lab_sandbox"))
    restrict = partial(
        sandbox.apply_lab_sandbox, sandbox.LabSandboxPolicy(workload="MODEL_INFERENCE")
    )
    return _ModelDeclaration(
        k.ServiceSpec("lab", argv, release.path, nproc=allocations["nproc"]),
        public,
        allocations["control_max_bytes"],
        allocations["frame_timeout_ms"],
        restrict,
    )


def model_service(
    k: Kernel,
    release: ActiveRelease,
) -> tuple[kernel_types.ServiceSpec, kernel_types.ModelPolicy] | None:
    """The existing optional Fin profile and command; actual worker READY stays separate."""
    declaration = _model_declaration(k, release, "FINBERT")
    if declaration is None:
        return None
    return declaration.spec, k.ModelPolicy(
        declaration.metadata,
        declaration.control_max_bytes,
        declaration.frame_timeout_ms,
        model_sandbox=declaration.sandbox,
    )


def _chronos_service(
    k: Kernel,
    release: ActiveRelease,
) -> tuple[kernel_types.ServiceSpec, kernel_types.ModelPolicy] | None:
    """An optional fixed numeric driver; absence/refusal never substitutes FinBERT."""
    declaration = _model_declaration(k, release, "CHRONOS_BOLT")
    if declaration is None:
        return None
    return declaration.spec, k.ModelPolicy(
        None,
        declaration.control_max_bytes,
        declaration.frame_timeout_ms,
        chronos=k.ChronosModel(declaration.spec, declaration.metadata),
        model_sandbox=declaration.sandbox,
    )


@dataclass(frozen=True, slots=True)
class BrainRelease:
    """Identity returned by the IMAGE signed-export installer, never an approval.

    Constructing this record does not verify an export. Only IMAGE's actual
    SF1/Ed25519/MANIFEST/anti-downgrade installer may supply it to composition.
    A normal program release or a root.trust.json file is not that installer.
    """

    path: Path
    sv: str
    sequence: int
    bundle_sha256: str
    table_sha256: str

    def __post_init__(self) -> None:
        if (
            not self.path.is_absolute()
            or ".." in self.path.parts
            or self.path.name != self.sv
            or _SAFEBOX_SLOT.fullmatch(self.sv) is None
            or type(self.sequence) is not int
            or not 1 <= self.sequence <= 2**63 - 1
            or _RELEASE_DIGEST.fullmatch(self.bundle_sha256) is None
            or _RELEASE_DIGEST.fullmatch(self.table_sha256) is None
        ):
            raise ImageError("IMAGE brain release identity refused")


def brain_environment(environment: Mapping[str, str]) -> None:
    """Check names only; no forbidden value becomes a diagnostic or child input."""
    for name in environment:
        if (
            name.startswith(
                ("TRADER_VAULT_KEY", "ANTHROPIC_", "OPENAI_", "CLAUDE_CODE_USE_", "XDG_")
            )
            or name.endswith(("_API_KEY", "_AUTH_TOKEN", "_OAUTH_TOKEN"))
            or name
            in {
                "AUTHORIZED_KEY",
                "GOOGLE_APPLICATION_CREDENTIALS",
                "GH_TOKEN",
                "GITHUB_TOKEN",
                "COPILOT_GITHUB_TOKEN",
                "DBUS_SESSION_BUS_ADDRESS",
                "HTTP_PROXY",
                "HTTPS_PROXY",
                "ALL_PROXY",
                "http_proxy",
                "https_proxy",
                "all_proxy",
                "NODE_OPTIONS",
                "LD_PRELOAD",
                "LD_LIBRARY_PATH",
                "PYTHONPATH",
                "SSH_AUTH_SOCK",
                "DISPLAY",
            }
        ):
            raise ImageError("IMAGE brain environment refused")


def read_only_mount(path: Path, mountinfo: str) -> bool:
    """Require the named mount itself, not a read-only ancestor or image path.

    Linux mountinfo field6 contains per-mount flags. Accepting superblock ro
    alone would miss a writable bind mount. Fixed paths contain no escapes.
    """
    matches = []
    for line in mountinfo.splitlines():
        fields = line.split()
        if len(fields) >= MOUNTINFO_MIN_FIELDS and fields[4] == str(path) and "-" in fields[6:]:
            matches.append("ro" in fields[5].split(","))
    return matches == [True]


def brain_mounts() -> None:
    info = Path("/proc/self/mountinfo").read_text(encoding="utf-8")
    if not all(read_only_mount(path, info) for path in (SBREL, ATTEST_LINK)):
        raise ImageError("IMAGE brain read-only mounts refused")
    for path in (SBREL, ATTEST_LINK, Path("/run/trader-brain")):
        if path.resolve(strict=True) != path or not stat.S_ISDIR(path.lstat().st_mode):
            raise ImageError("IMAGE brain link refused")


def _image_module(path: Path, name: str) -> ModuleType:
    """Execute only held bytes from a fixed root-owned IMAGE module.

    This is an IMAGE code loader, not export authentication. The named verifier
    must perform the actual signed-export checks before returning any identity.
    """
    require_root()
    if path.parent != LIB or path.resolve(strict=True) != path:
        raise ImageError("IMAGE module path refused")
    for directory in (*reversed(LIB.parents), LIB):
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ImageError("IMAGE module ancestry refused")
    data = _regular(path, 0, 0o644)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImageError("IMAGE module loader refused")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    exec(compile(data, str(path), "exec"), module.__dict__)  # noqa: S102 -- Held root IMAGE bytes.
    return module


def verified_brain_release() -> BrainRelease:
    """Only the actual IMAGE signed-export verifier may return this identity."""
    verifier = cast("BrainExportModule", _image_module(BRAIN_EXPORT_LOADER, "_brain_release"))
    identity = verifier.load_verified_release()
    return BrainRelease(
        identity.path,
        identity.sv,
        identity.sequence,
        identity.bundle_sha256,
        identity.table_sha256,
    )


def _runtime_policy_module() -> RuntimePolicyModule:
    if __package__ == "deploy.router":
        # Namespace use is for development/tests; standalone IMAGE loads held bytes below.
        from deploy.router import brain_runtime_policy  # noqa: PLC0415 -- Standalone IMAGE seam.

        return cast("RuntimePolicyModule", brain_runtime_policy)
    return cast("RuntimePolicyModule", _image_module(BRAIN_RUNTIME_POLICY, "_brain_runtime_policy"))


def observe_brain_startup(release: BrainRelease, provider: str, model: str) -> Path:
    """Trusted root caller supplies real selected identity/model; no automatic probe."""
    require_root()
    settings = _RUNTIME_POLICY.load()
    startup = cast("BrainStartupModule", _image_module(BRAIN_STARTUP, "_brain_startup"))
    return startup.observe(release.path, provider, model, **settings.version_arguments())


def observe_brain_version(release: BrainRelease, provider: str) -> Path:
    """Actual local VERSION via the protected IMAGE owner, with no model selection."""
    require_root()
    settings = _RUNTIME_POLICY.load()
    startup = cast("BrainStartupModule", _image_module(BRAIN_STARTUP, "_brain_startup"))
    try:
        return startup.observe_version(release.path, provider, **settings.version_arguments())
    except startup.VersionOperationalError as raised:
        error = cast("VersionFailure", raised)
        # The freshly held module has a distinct Python class identity. Copy only
        # its closed completed-result fields; every other failure remains global.
        raise VersionOperationalError(error.code, error.wait_status, error.cleanup) from None


class InstallationCoordinator(Protocol):
    InstallationHeldError: type[RuntimeError]

    def _boot_id(self) -> str: ...
    def _time_namespace(self) -> str: ...
    def verify_installed_projection_absence(self) -> None: ...

    def _publication_parent(self) -> AbstractContextManager[int]: ...

    def read_installed_projection(
        self,
        trusted_release: BrainRelease,
        *,
        generation_mono_ns: int,
        started_mono_ns: int,
        retained: bytes | None = None,
        expected_sha256: str | None = None,
    ) -> tuple[bytes, tuple[tuple[str, int], ...]]: ...


@dataclass(frozen=True)
class _InstallationAnchor:
    path: Path
    mode: int
    stamp: tuple[int, ...]
    parents: tuple[tuple[Path, tuple[int, ...]], ...]
    digest: str


def _installation_stamp(info: os.stat_result) -> tuple[int, ...]:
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


def _installation_parent_stamp(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _installation_directory(descriptor: int, path: Path) -> tuple[int, ...]:
    info = os.fstat(descriptor)
    stamp = _installation_parent_stamp(info)
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != 0
        or info.st_mode & 0o022
        or stamp != _installation_parent_stamp(path.lstat())
    ):
        raise ImageError("IMAGE installation anchor parent refused")
    return stamp


def _installation_file(info: os.stat_result, mode: int) -> tuple[int, ...]:
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != 0
        or info.st_nlink != 1
        or stat.S_IMODE(info.st_mode) != mode
        or not 0 < info.st_size <= MAX_ENV
    ):
        raise ImageError("IMAGE installation anchor refused")
    return _installation_stamp(info)


def _installation_file_bytes(descriptor: int, path: Path, stamp: tuple[int, ...]) -> bytes:
    if _installation_stamp(os.fstat(descriptor)) != stamp:
        raise ImageError("IMAGE installation anchor changed")
    data = bytearray()
    while len(data) <= MAX_ENV:
        part = os.read(descriptor, min(8192, MAX_ENV + 1 - len(data)))
        if not part:
            break
        data.extend(part)
    if (
        len(data) != stamp[6]
        or _installation_stamp(os.fstat(descriptor)) != stamp
        or _installation_stamp(path.lstat()) != stamp
    ):
        raise ImageError("IMAGE installation anchor changed")
    return bytes(data)


def _installation_anchor(path: Path, mode: int) -> _InstallationAnchor:
    """Retain actual immutable Root source identities, never a caller trust field."""
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ImageError("IMAGE installation anchor path refused")
    descriptors: list[int] = []
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        descriptors.append(os.open("/", flags))
        paths = [Path("/")]
        for component in path.parent.parts[1:]:
            descriptors.append(os.open(component, flags, dir_fd=descriptors[-1]))
            paths.append(paths[-1] / component)
        parents = tuple(
            (parent, _installation_directory(descriptor, parent))
            for descriptor, parent in zip(descriptors, paths, strict=True)
        )
        before = os.stat(path.name, dir_fd=descriptors[-1], follow_symlinks=False)
        stamp = _installation_file(before, mode)
        descriptor = os.open(
            path.name,
            os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=descriptors[-1],
        )
        try:
            data = _installation_file_bytes(descriptor, path, stamp)
        finally:
            os.close(descriptor)
        current_parents = tuple(
            (parent, _installation_directory(descriptor, parent))
            for descriptor, parent in zip(descriptors, paths, strict=True)
        )
        _installation_require(
            condition=current_parents == parents, code="IMAGE installation anchor parent changed"
        )
        return _InstallationAnchor(path, mode, stamp, parents, hashlib.sha256(data).hexdigest())
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


def _installation_require(*, condition: bool, code: str) -> None:
    if not condition:
        raise ImageError(code)


def _installation_context(
    ready: int,
    now: int,
    age_ms: int,
    data: bytes,
) -> bytes:
    deadline = now + age_ms * 1_000_000
    if (
        type(now) is not int
        or not ready <= now < 2**63
        or deadline >= 2**63
        or type(data) is not bytes
        or len(data) > MAX_META
    ):
        raise ImageError("IMAGE installation operation context refused")
    return _OPERATION_HEADER.pack(ready, now, deadline, len(data)) + data


def _installation_write(descriptor: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        count = os.write(descriptor, view)
        if count <= 0:
            raise ImageError("IMAGE installation context write refused")
        view = view[count:]


def _installation_receipt(ready: int, started: int, receipt: bytes, now: int) -> str | None:
    if (
        type(started) is not int
        or type(now) is not int
        or not ready <= started <= now
        or type(receipt) is not bytes
    ):
        raise ImageError("IMAGE installation receipt clock refused")
    if receipt == b"brain-installed-empty-v1\n":
        return None
    found = re.fullmatch(rb"brain-installed-v1 ([0-9a-f]{64})\n", receipt)
    if found is None:
        raise ImageError("IMAGE installation receipt refused")
    return found[1].decode("ascii")


def _installation_current(release: BrainRelease) -> tuple[int, ...]:
    """The actual verifier admitted this slot; poll only its native current selector."""
    parent = release.path.parent
    if parent != BRAIN_INSTALL or parent.resolve(strict=True) != parent:
        raise ImageError("IMAGE installation current root refused")
    directory = parent.lstat()
    if (
        not stat.S_ISDIR(directory.st_mode)
        or directory.st_uid != 0
        or directory.st_gid != 0
        or directory.st_mode & 0o022
    ):
        raise ImageError("IMAGE installation current root refused")
    path = parent / "current"
    before = path.lstat()
    if (
        not stat.S_ISLNK(before.st_mode)
        or before.st_uid != 0
        or before.st_gid != 0
        or before.st_nlink != 1
        or path.readlink() != Path(release.sv)
        or _installation_stamp(path.lstat()) != _installation_stamp(before)
    ):
        raise ImageError("IMAGE installation current refused")
    return (*_installation_parent_stamp(directory), *_installation_stamp(before))


class BrainInstallationOwner:
    """Concrete IMAGE admission/operation port bound once to an actually verified release.

    The Kernel owns every returned process, pidfd, wait status and read end. This
    owner never waits or reaps, and a file/path/process-success alone grants no lease.
    """

    def __init__(self, k: Kernel, specs: tuple[kernel_types.ServiceSpec, ...]) -> None:
        require_root()
        self._kernel = k
        # Invoke the actual fixed protected verifier, once outside the poll path.
        verifier = cast(
            "BrainExportModule", _image_module(BRAIN_EXPORT_LOADER, "_brain_owner_release")
        )
        try:
            identity = verifier.load_verified_release()
        except verifier.ReleaseError:
            raise ImageError("IMAGE installation signed release unavailable") from None
        self._release = BrainRelease(
            identity.path,
            identity.sv,
            identity.sequence,
            identity.bundle_sha256,
            identity.table_sha256,
        )
        helpers = [row for row in specs if row.name == "brain-helper"]
        if (
            len(helpers) != 1
            or type(helpers[0]) is not k.ServiceSpec
            or helpers[0].argv
            != (
                "/usr/local/bin/python3",
                "-I",
                "-B",
                str(SPAWN_HELPER),
                "--serve",
                "--trusted-release",
                str(self._release.path),
                "--ready-fd",
                "4",
            )
        ):
            raise ImageError("IMAGE installation helper release differs")
        settings = _RUNTIME_POLICY.load()
        self.observation_max_age_ms = settings.observation_max_age_ms
        self.version_timeout_ms = settings.version_timeout_ms
        self.version_frame_timeout_ms = settings.version_frame_timeout_ms
        self.version_cleanup_timeout_ms = settings.version_cleanup_timeout_ms
        self.helper_cleanup_timeout_ms = settings.helper_cleanup_timeout_ms
        self._coordinator = cast(
            "InstallationCoordinator", _image_module(BRAIN_COORDINATOR, "_brain_owner_coordinator")
        )
        paths = (
            (KERNEL, 0o644),
            (LIB / "supervisor_image.py", 0o644),
            (SPAWN_HELPER, 0o644),
            (BRAIN_POLICY, 0o644),
            (BRAIN_EXPORT_LOADER, 0o644),
            (BRAIN_STARTUP, 0o644),
            (BRAIN_RUNTIME_POLICY, 0o644),
            (BRAIN_COORDINATOR, 0o644),
            (LIB / "brain_clock_probe.py", 0o555),
            (LIB / "brain_account_homes.py", 0o555),
            (LIB / "brain_account_operations.py", 0o644),
            (_BRAIN_POLICY_DATA, 0o444),
            (self._release.path / "root.trust.json", 0o444),
            (self._release.path / "trader_safebox/attestd/data/deciders.toml", 0o444),
        )
        self._anchors = tuple(_installation_anchor(path, mode) for path, mode in paths)
        active = Path(__file__).absolute()
        if active != LIB / "supervisor_image.py":
            if active != Path("/usr/local/sbin/trader-release"):
                raise ImageError("IMAGE installation active source refused")
            entry = _installation_anchor(active, 0o755)
            image = next(
                anchor for anchor in self._anchors if anchor.path == LIB / "supervisor_image.py"
            )
            if entry.digest != image.digest:
                raise ImageError("IMAGE installation entry source differs")
            self._anchors = (*self._anchors, entry)
        self._current = _installation_current(self._release)
        try:
            self._boot = self._coordinator._boot_id()  # noqa: SLF001 -- Reuse actual guarded native IMAGE clock.
            self._domain = self._coordinator._time_namespace()  # noqa: SLF001 -- Same native clock/domain producer.
        except self._coordinator.InstallationHeldError:
            raise ImageError("IMAGE installation native clock unavailable") from None

    def _common(self, generation: kernel_types.HelperGeneration) -> None:
        require_root()
        if (
            generation.child.pid_fd is None
            or select.select([generation.child.pid_fd], [], [], 0)[0]
            or generation.ready_mono_ns <= 0
            or self._kernel._helper_file_identity(os.fstat(generation.endpoint_fd))  # noqa: SLF001 -- Same held native helper endpoint identity.
            != generation.endpoint_identity
            or self._kernel._helper_file_identity(ATTESTD_SOCKET.with_name("helper.sock").lstat())  # noqa: SLF001 -- Recheck current fixed helper socket, not a caller path.
            != generation.endpoint_identity
            or _installation_current(self._release) != self._current
            or self._coordinator._boot_id() != self._boot  # noqa: SLF001 -- Guarded native clock.
            or self._coordinator._time_namespace() != self._domain  # noqa: SLF001 -- Guarded native clock.
        ):
            raise ImageError("IMAGE installation common identity changed")
        for prior in self._anchors:
            if _installation_anchor(prior.path, prior.mode) != prior:
                raise ImageError("IMAGE installation immutable source changed")

    def check(
        self,
        generation: kernel_types.HelperGeneration,
        lease: kernel_types.InstallationLease,
        now: int,
    ) -> None:
        del lease
        try:
            _installation_require(
                condition=type(now) is int and now >= generation.ready_mono_ns,
                code="IMAGE installation clock refused",
            )
            self._common(generation)
        except (OSError, ImageError, self._coordinator.InstallationHeldError) as error:
            raise self._kernel.SupervisorError(
                "IMAGE installation common custody refused"
            ) from error

    def start(
        self,
        generation: kernel_types.HelperGeneration,
        retained: kernel_types.InstallationLease | None,
        now: int,
    ) -> kernel_types.Child:
        try:
            self._common(generation)
            data = b"" if retained is None else retained.data
            context = _installation_context(
                generation.ready_mono_ns, now, self.observation_max_age_ms, data
            )
            descriptor = os.memfd_create(
                "brain-installation-context", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING
            )
            try:
                os.fchmod(descriptor, 0o600)
                _installation_write(descriptor, context)
                os.lseek(descriptor, 0, os.SEEK_SET)
                fcntl.fcntl(
                    descriptor,
                    fcntl.F_ADD_SEALS,
                    fcntl.F_SEAL_WRITE
                    | fcntl.F_SEAL_GROW
                    | fcntl.F_SEAL_SHRINK
                    | fcntl.F_SEAL_SEAL,
                )
                return self._kernel._fork_exec(  # noqa: SLF001 -- Fixed trusted Root operation, Kernel owns returned child/reaping.
                    (
                        "/usr/local/bin/python3",
                        "-I",
                        "-B",
                        str(BRAIN_COORDINATOR),
                        "--coordinate-installed",
                    ),
                    Path("/"),
                    dict(_ENV),
                    descriptor,
                    track_pidfd=True,
                )
            finally:
                os.close(descriptor)
        except (OSError, ImageError, self._coordinator.InstallationHeldError) as error:
            raise self._kernel.SupervisorError("IMAGE installation operation refused") from error

    def accept(
        self,
        generation: kernel_types.HelperGeneration,
        retained: kernel_types.InstallationLease | None,
        started: int,
        receipt: bytes,
        now: int,
    ) -> kernel_types.InstallationLease:
        published_policy: bytes | None = None
        try:
            self._common(generation)
            expected = _installation_receipt(generation.ready_mono_ns, started, receipt, now)
            if expected is None:
                self._coordinator.verify_installed_projection_absence()
                self._withdraw_account_operation_policy(generation)
                self._common(generation)
                return self._kernel.InstallationLease(b"", ())
            data, providers = self._coordinator.read_installed_projection(
                self._release,
                generation_mono_ns=generation.ready_mono_ns,
                started_mono_ns=started,
                retained=None if retained is None or not retained.data else retained.data,
                expected_sha256=expected,
            )
            self._common(generation)
            published_policy = self._publish_account_operation_policy(
                generation, data, started, now
            )
            self._common(generation)
            return self._kernel.InstallationLease(data, providers)
        except (OSError, ImageError, self._coordinator.InstallationHeldError) as error:
            if published_policy is not None:
                try:
                    self._retire_account_operation_attempt(published_policy)
                except (OSError, ImageError, self._coordinator.InstallationHeldError):
                    raise self._kernel.SupervisorError(
                        "IMAGE account operation final retirement unconfirmed"
                    ) from None
            raise self._kernel.SupervisorError("IMAGE installation projection refused") from error

    def _account_operation_policy_body(self, data: bytes) -> dict[str, object]:
        """Approved registration plus independently measured installation, never VERSION output."""
        module = cast(
            "AccountOperationPolicyModule", _image_module(BRAIN_POLICY, "_brain_operation_policy")
        )
        try:
            policy = module.RootPolicy.from_paths(self._release.path)
            return self._account_operation_policy_body_inner(data, policy)
        except (module.helper.HelperError, ValueError):
            raise ImageError("IMAGE account operation approved policy refused") from None

    def _account_operation_policy_body_inner(
        self, data: bytes, policy: AccountOperationPolicy
    ) -> dict[str, object]:
        document = json.loads(data)
        release = _account_operation_release(document, self._release)
        rows: list[dict[str, object]] = []
        seen: set[str] = set()
        for observation in document["observations"]:
            if type(observation) is not dict:
                raise ImageError("IMAGE account operation observation refused")
            provider = observation.get("provider_id")
            if (
                type(provider) is not str
                or provider not in self._kernel.PROVIDER_UIDS
                or provider in seen
                or observation.get("cli_uid") != self._kernel.PROVIDER_UIDS[provider]
                or observation.get("runner_uid") != self._kernel.PROVIDER_UIDS[provider] + 30
            ):
                raise ImageError("IMAGE account operation provider refused")
            seen.add(provider)
            profile = policy.account_operation_profile(provider)
            # Known unsupported operation registration holds this capability only.
            # It does not invent approval or invalidate the original VERSION receipt.
            if profile is None:
                continue
            pin = policy.account_operation_approved_tree_pin(provider)
            if (
                type(pin) is not str
                or re.fullmatch(r"[0-9a-f]{64}", pin) is None
                or observation.get("tree_pin_sha256") != pin
                or observation.get("tree_sha256") != pin
            ):
                raise ImageError("IMAGE account operation native tree refused")
            if observation.get("cli_version") != profile.version:
                continue
            if (
                profile.provider != provider
                or type(profile.timeout_ms) is not int
                or not 1 <= profile.timeout_ms <= _ACCOUNT_OPERATION_MAX_MS
                or type(profile.purposes) is not tuple
                or len(set(profile.purposes)) != len(profile.purposes)
                or set(profile.purposes) - {"LOGOUT", "REMOVE"}
            ):
                raise ImageError("IMAGE account operation registration refused")
            if not profile.purposes:
                continue
            for registration, expected in (
                (profile.logout, profile.logout_sha256),
                (profile.verifier, profile.verifier_sha256),
            ):
                actual = hashlib.sha256(_account_operation_json(dict(registration))).hexdigest()
                if type(expected) is not str or actual != expected:
                    raise ImageError("IMAGE account operation registration identity refused")
            rows.append(
                {
                    "provider_id": provider,
                    "runner_uid": self._kernel.PROVIDER_UIDS[provider] + 30,
                    "cli_uid": self._kernel.PROVIDER_UIDS[provider],
                    "cli_version": profile.version,
                    "tree_pin_sha256": pin,
                    "tree_sha256": pin,
                    "purposes": list(profile.purposes),
                    "account_operation_timeout_ms": profile.timeout_ms,
                    "logout_registration_sha256": profile.logout_sha256,
                    "verifier_registration_sha256": profile.verifier_sha256,
                }
            )
        return {
            "format": "brain.account-operation.policy-body.v1",
            "release": release,
            "providers": sorted(rows, key=lambda row: cast("str", row["provider_id"])),
        }

    def _publish_account_operation_policy(
        self, generation: kernel_types.HelperGeneration, data: bytes, started: int, now: int
    ) -> bytes:
        """Root publishes separate protected DATA after the actual installed observation check."""
        require_root()
        self._common(generation)
        body = self._account_operation_policy_body(data)
        document = json.loads(data)
        boot, domain = _account_operation_clock(self._coordinator)
        if (
            type(now) is not int
            or not 0 < now < 2**63
            or document["boot_id"] != boot
            or document["time_namespace"] != domain
        ):
            raise ImageError("IMAGE account operation clock refused")
        envelope = {
            "format": "brain.account-operation.policy.v1",
            "boot_id": boot,
            "time_namespace": domain,
            "published_mono_ns": now,
            "installation_projection_sha256": hashlib.sha256(data).hexdigest(),
            "policy": body,
            "policy_sha256": hashlib.sha256(_account_operation_json(body)).hexdigest(),
        }
        encoded = _account_operation_json(envelope) + b"\n"
        if len(encoded) > MAX_ENV:
            raise ImageError("IMAGE account operation policy size refused")
        self._common(generation)
        # The coordinator just authenticated the fixed Root-RW installed projection
        # mount and its protected ancestry. Re-read that exact publication before
        # and after committing the companion; caller data cannot select a path.
        try:
            with self._coordinator._publication_parent() as directory:  # noqa: SLF001 -- Same verified IMAGE owner's sanctioned writer lock.
                self._recheck_account_operation_projection(generation, data, started)
                _publish_account_operation_bytes(directory, encoded)
                self._recheck_account_operation_projection(generation, data, started)
                _account_operation_clock_equal(self._coordinator, (boot, domain))
                self._common(generation)
        except (OSError, ImageError, self._coordinator.InstallationHeldError):
            # The exact attempted bytes are retired; a different newer companion
            # is preserved. Failure to establish that remains explicitly HELD.
            try:
                with self._coordinator._publication_parent() as directory:  # noqa: SLF001 -- Actual shared writer/retirement serialization, never a caller lock.
                    _withdraw_account_operation_bytes(directory, encoded)
            except (OSError, ImageError, self._coordinator.InstallationHeldError):
                raise ImageError("IMAGE account operation retirement unconfirmed") from None
            raise
        return encoded

    def _retire_account_operation_attempt(self, data: bytes) -> None:
        require_root()
        with self._coordinator._publication_parent() as directory:  # noqa: SLF001 -- Retire only the exact successful attempt under its genuine writer lock.
            _withdraw_account_operation_bytes(directory, data)

    def _recheck_account_operation_projection(
        self, generation: kernel_types.HelperGeneration, data: bytes, started: int
    ) -> None:
        verified, _providers = self._coordinator.read_installed_projection(
            self._release,
            generation_mono_ns=generation.ready_mono_ns,
            started_mono_ns=started,
            retained=data,
            expected_sha256=hashlib.sha256(data).hexdigest(),
        )
        if verified != data:
            raise ImageError("IMAGE account operation installation changed")

    def _withdraw_account_operation_policy(self, generation: kernel_types.HelperGeneration) -> None:
        require_root()
        self._common(generation)
        with self._coordinator._publication_parent() as directory:  # noqa: SLF001 -- Absence and retirement share the sanctioned writer lock.
            if _account_operation_current(directory, "providers.json") is not None:
                raise ImageError("IMAGE account operation installation appeared")
            _withdraw_account_operation_bytes(directory, None)
            if _account_operation_current(directory, "providers.json") is not None:
                raise ImageError("IMAGE account operation installation appeared")
            self._common(generation)


_ACCOUNT_OPERATION_MAX_MS: Final = 300000
_ACCOUNT_OPERATION_DIRECTORY_MODE: Final = 0o755


def _account_operation_release(value: object, approved: BrainRelease) -> dict[str, object]:
    if type(value) is not dict or type(value.get("release")) is not dict:
        raise ImageError("IMAGE account operation installation refused")
    release = value["release"]
    if (
        set(release) != {"sv", "seq", "bundle_sha256", "table_sha256", "receipt_sha256"}
        or release["sv"] != approved.sv
        or type(release["seq"]) is not int
        or release["seq"] != approved.sequence
        or release["bundle_sha256"] != approved.bundle_sha256
        or release["table_sha256"] != approved.table_sha256
        or type(release["receipt_sha256"]) is not str
        or re.fullmatch(r"[0-9a-f]{64}", release["receipt_sha256"]) is None
        or type(value.get("observations")) is not list
    ):
        raise ImageError("IMAGE account operation release refused")
    return cast("dict[str, object]", release)


def _account_operation_clock(coordinator: InstallationCoordinator) -> tuple[str, str]:
    # Actual held IMAGE owner, not a caller-provided clock callback/token.
    return (
        coordinator._boot_id(),  # noqa: SLF001 -- Fixed verified IMAGE native measurement owner.
        coordinator._time_namespace(),  # noqa: SLF001 -- Fixed verified IMAGE native measurement owner.
    )


def _account_operation_json(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")


def _account_operation_clock_equal(
    coordinator: InstallationCoordinator, expected: tuple[str, str]
) -> None:
    if _account_operation_clock(coordinator) != expected:
        raise ImageError("IMAGE account operation publication clock changed")


def _account_operation_current(parent: int, name: str) -> tuple[int, ...] | None:
    try:
        return _installation_file(os.stat(name, dir_fd=parent, follow_symlinks=False), 0o444)
    except FileNotFoundError:
        return None


@contextmanager
def _account_operation_temporary(parent: int, data: bytes) -> Iterator[tuple[str, tuple[int, ...]]]:
    name = ".account-operation-policy-" + secrets.token_hex(16)
    descriptor = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o600,
        dir_fd=parent,
    )
    try:
        _installation_write(descriptor, data)
        os.fchmod(descriptor, 0o444)
        os.fsync(descriptor)
        yield name, _installation_file(os.fstat(descriptor), 0o444)
    finally:
        try:
            current: os.stat_result | None
            try:
                current = os.stat(name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                current = None
            if current is not None:
                if _installation_stamp(current) != _installation_stamp(os.fstat(descriptor)):
                    raise ImageError("IMAGE account operation temporary changed")
                os.unlink(name, dir_fd=parent)
        finally:
            os.close(descriptor)


def _publish_account_operation_bytes(parent: int, data: bytes) -> None:
    """Fixed leaf, using only the actual coordinator-owned locked parent FD."""
    require_root()
    if type(data) is not bytes or not 0 < len(data) <= MAX_ENV:
        raise ImageError("IMAGE account operation policy size refused")
    path = Path("/run/trader-brain-installed/account-operation-policy.json")
    held = _installation_directory(parent, path.parent)
    if stat.S_IMODE(os.fstat(parent).st_mode) != _ACCOUNT_OPERATION_DIRECTORY_MODE:
        raise ImageError("IMAGE account operation parent refused")
    old = _account_operation_current(parent, path.name)
    with _account_operation_temporary(parent, data) as (temporary, fresh):
        if _installation_directory(parent, path.parent) != held:
            raise ImageError("IMAGE account operation parent changed")
        if _account_operation_current(parent, path.name) != old:
            raise ImageError("IMAGE account operation target changed")
        os.replace(temporary, path.name, src_dir_fd=parent, dst_dir_fd=parent)
        os.fsync(parent)
        descriptor = os.open(
            path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
        )
        try:
            committed = _installation_file(os.fstat(descriptor), 0o444)
            if (
                # Only ctime can change through rename. Every other native field
                # plus the complete committed bytes must match our fsynced file.
                committed[:-1] != fresh[:-1]
                or _installation_file_bytes(descriptor, path, committed) != data
            ):
                raise ImageError("IMAGE account operation committed bytes changed")
        finally:
            os.close(descriptor)
        if _installation_directory(parent, path.parent) != held:
            raise ImageError("IMAGE account operation committed parent changed")


def _account_operation_unlinked(descriptor: int, before: tuple[int, ...], expected: bytes) -> None:
    unlinked = _installation_stamp(os.fstat(descriptor))
    if before[:5] != unlinked[:5] or unlinked[5] != 0 or before[6:8] != unlinked[6:8]:
        raise ImageError("IMAGE account operation unlinked inode changed")
    os.lseek(descriptor, 0, os.SEEK_SET)
    data = bytearray()
    while len(data) <= MAX_ENV:
        part = os.read(descriptor, min(8192, MAX_ENV + 1 - len(data)))
        if not part:
            break
        data.extend(part)
    if bytes(data) != expected or _installation_stamp(os.fstat(descriptor)) != unlinked:
        raise ImageError("IMAGE account operation unlinked bytes changed")


def _withdraw_account_operation_bytes(parent: int, expected: bytes | None) -> bool:
    """Retire this exact companion, preserving any different newer Root publication.

    The caller must hold the same actual coordinator parent flock through this
    entire operation. A false return means different bytes were preserved; it
    never claims retirement, approval or success for the failed installation.
    """
    require_root()
    path = Path("/run/trader-brain-installed/account-operation-policy.json")
    held = _installation_directory(parent, path.parent)
    before = _account_operation_current(parent, path.name)
    if before is None:
        os.fsync(parent)
        if _account_operation_current(parent, path.name) is not None:
            raise ImageError("IMAGE account operation retirement target appeared")
        return True
    descriptor = os.open(
        path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
    )
    try:
        data = _installation_file_bytes(descriptor, path, before)
        if expected is not None and data != expected:
            return False
        if (
            _installation_directory(parent, path.parent) != held
            or _installation_stamp(os.fstat(descriptor)) != before
            or _account_operation_current(parent, path.name) != before
        ):
            raise ImageError("IMAGE account operation retirement changed")
        os.unlink(path.name, dir_fd=parent)
        _account_operation_unlinked(descriptor, before, data)
        os.fsync(parent)
        if (
            _installation_directory(parent, path.parent) != held
            or _account_operation_current(parent, path.name) is not None
        ):
            raise ImageError("IMAGE account operation retirement unconfirmed")
        return True
    finally:
        os.close(descriptor)


def _runner_program_ready(k: Kernel, release: ActiveRelease, provider: str) -> None:
    """Probe actual installed imports after the runner's exact native identity drop.

    This neither grants a group nor authenticates a release: active_release already
    checked receiver records. No credential, CLI, socket or account operation runs.
    """
    spec = k.ServiceSpec(
        "runner@" + provider,
        (
            str(release.path / "venv/bin/python"),
            "-I",
            "-B",
            "-c",
            "import trader_harness.supervisor.startup; print('RUNNER_CODE_READY')",
        ),
        release.path,
        (BRAINRUN_GID,),
    )
    try:
        result = subprocess.run(  # noqa: S603 - Fixed import after native runner uid/cap drop.
            spec.command(),
            cwd=release.path,
            env=spec.environment(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=PROBE_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise ImageError("IMAGE runner program unavailable") from None
    if result.returncode or result.stdout != b"RUNNER_CODE_READY\n":
        raise ImageError("IMAGE runner program unavailable")


def brain_declarations(k: Kernel) -> Services:
    brain_mounts()
    safe_box = verified_brain_release()
    program = active_release(k)
    if program is None:
        raise ImageError("IMAGE brain program release unavailable")
    module = cast("BrainPolicyModule", _image_module(BRAIN_POLICY, "_brain_root_policy"))
    providers = module.RootPolicy.from_paths(safe_box.path).installed_providers()
    for provider in providers:
        _runner_program_ready(k, program, provider)
    return brain_services(k, program, safe_box, providers)


def brain_services(
    k: Kernel,
    release: ActiveRelease,
    safe_box: BrainRelease,
    providers: tuple[str, ...],
) -> Services:
    """Frozen B10 service table after signed export and CLI-tree qualification.

    ``providers`` comes from the IMAGE root policy's installed_providers(), never
    a portal/env value. No ai uid executes bot code; the root helper alone starts
    pinned official CLIs. Resource/output limits remain in its verified table.
    """
    if (
        type(providers) is not tuple
        or len(set(providers)) != len(providers)
        or any(provider not in k.PROVIDER_UIDS for provider in providers)
        or safe_box.path.parent != BRAIN_INSTALL
    ):
        raise ImageError("IMAGE brain provider declarations refused")
    trusted_python = safe_box.path / "venv/bin/python"
    specs = [
        k.ServiceSpec("sshd", _brain_ssh_argv(), Path("/")),
        k.ServiceSpec(
            "brain-helper",
            (
                "/usr/local/bin/python3",
                "-I",
                "-B",
                str(SPAWN_HELPER),
                "--serve",
                "--trusted-release",
                str(safe_box.path),
                "--ready-fd",
                "4",
            ),
            Path("/"),
            nproc=128,
        ),
        k.ServiceSpec(
            "attestd",
            (
                str(trusted_python),
                "-I",
                "-B",
                "-m",
                "trader_safebox.attestd",
                "--trusted-release",
                str(safe_box.path),
                "--listen-fd",
                str(FD3),
            ),
            safe_box.path,
            (BRAINRUN_GID,),
            nproc=128,
        ),
    ]
    specs.extend(
        k.ServiceSpec(
            "runner@" + provider,
            (
                str(release.path / "venv/bin/python"),
                "-I",
                "-B",
                "-m",
                "trader_harness.supervisor",
                "--provider",
                provider,
                *_RUNTIME_POLICY.defaults().runner_arguments(),
            ),
            release.path,
            (BRAINRUN_GID,),
        )
        for provider in providers
    )
    return Services(tuple(specs), release.built_utc_ns, None)


def _brain_ssh_argv() -> tuple[str, ...]:
    return ("/usr/sbin/sshd", "-D", "-e", "-o", "AllowUsers=deploy")


def brain_listener() -> socket.socket:
    """Root prebinds; neither a runner nor attestd can replace the socket entry."""
    require_root()
    parent = ATTESTD_SOCKET.parent
    info = parent.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or parent.resolve(strict=True) != parent
        or info.st_uid != 0
        or stat.S_IMODE(info.st_mode) != BRAIN_RUN_MODE
    ):
        raise ImageError("IMAGE attestd socket parent refused")
    try:
        prior = ATTESTD_SOCKET.lstat()
    except FileNotFoundError:
        pass
    else:
        if (
            not stat.S_ISSOCK(prior.st_mode)
            or prior.st_uid != 0
            or prior.st_gid != BRAINRUN_GID
            or stat.S_IMODE(prior.st_mode) != ATTESTD_SOCKET_MODE
        ):
            raise ImageError("IMAGE attestd socket replacement refused")
        ATTESTD_SOCKET.unlink()
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
    try:
        listener.bind(str(ATTESTD_SOCKET))
        os.chown(ATTESTD_SOCKET, 0, BRAINRUN_GID, follow_symlinks=False)
        ATTESTD_SOCKET.chmod(ATTESTD_SOCKET_MODE, follow_symlinks=False)
        listener.listen(ATTESTD_BACKLOG)
    except BaseException:
        listener.close()
        raise
    return listener


def _brain_transport(
    specs: tuple[kernel_types.ServiceSpec, ...],
) -> tuple[tuple[kernel_types.ServiceSpec, ...], socket.socket, tuple[int, int], int]:
    helper = next(spec for spec in specs if spec.name == "brain-helper")
    if helper.argv[-2:] != ("--ready-fd", "4"):
        raise ImageError("IMAGE private helper channel required")
    _RUNTIME_POLICY.publish()
    budget = getattr(_RUNTIME_POLICY.load(), "helper_cleanup_timeout_ms", None)
    if type(budget) is not int or not 1 <= budget <= _HELPER_CLEANUP_MAX_MS:
        raise ImageError("IMAGE protected helper budget unavailable")
    listener = brain_listener()
    try:
        held = ATTESTD_SOCKET.lstat()
        identity = held.st_dev, held.st_ino
        specs = tuple(
            replace(spec, listener_fd=listener.fileno()) if spec.name == "attestd" else spec
            for spec in specs
        )
    except BaseException:
        listener.close()
        raise
    else:
        return specs, listener, identity, budget


@dataclass(frozen=True)
class _BrainConfiguration:
    specs: tuple[kernel_types.ServiceSpec, ...]
    build: int = 0
    listener: socket.socket | None = None
    listener_identity: tuple[int, int] | None = None
    helper_cleanup_timeout_ms: int | None = None
    installation_owner: BrainInstallationOwner | None = None


def _brain_listener_close(listener: socket.socket, identity: tuple[int, int] | None) -> None:
    try:
        with suppress(FileNotFoundError):
            held = ATTESTD_SOCKET.lstat()
            if (held.st_dev, held.st_ino) == identity:
                ATTESTD_SOCKET.unlink()
    finally:
        listener.close()


def _brain_configuration(k: Kernel, declarations: Services | None) -> _BrainConfiguration:
    ssh = (k.ServiceSpec("sshd", _brain_ssh_argv(), Path("/")),)
    if declarations is not None:
        specs = declarations.specs
        if (
            specs[0].name != "sshd"
            or specs[0].argv != _brain_ssh_argv()
            or declarations.watchdog_poll_s is not None
            or any(spec.name in {"core", "portal"} for spec in specs)
            or sum(spec.name == "attestd" for spec in specs) != 1
            or sum(spec.name == "brain-helper" for spec in specs) != 1
        ):
            raise ImageError("IMAGE brain services refused")
        listener: socket.socket | None = None
        identity: tuple[int, int] | None = None
        try:
            specs, listener, identity, cleanup = _brain_transport(specs)
            owner = BrainInstallationOwner(k, specs)
        except (OSError, ImageError, _RUNTIME_POLICY.RuntimePolicyError):
            if listener is not None:
                _brain_listener_close(listener, identity)
        except (
            BaseException
        ):  # Cleanup owned listener/path, then expose the implementation failure.
            if listener is not None:
                _brain_listener_close(listener, identity)
            raise
        else:
            return _BrainConfiguration(
                specs, declarations.built_utc_ns, listener, identity, cleanup, owner
            )
    sys.stdout.write('{"event":"image","state":"' + _BRAIN_HELD + '"}\n')
    sys.stdout.flush()
    return _BrainConfiguration(ssh)


def run_brain_services(k: Kernel, declarations: Services | None) -> None:
    """The brain role never takes FD3, opens PID1 environment or initializes TLS."""
    require_root()
    keys = k.KeyPayload(bytearray())
    handles: list[kernel_types.SafeDirectory] = []
    instance: kernel_types.Supervisor | None = None
    listener: socket.socket | None = None
    listener_identity: tuple[int, int] | None = None
    try:
        handles.extend(k.SafeDirectory(path, 0) for path in (RUN, BRAIN_LOGS, BRAIN_STATE))
        run, logs, state = handles
        configuration = _brain_configuration(k, declarations)
        listener, listener_identity = configuration.listener, configuration.listener_identity
        _, _, ticks = _proc(os.getpid())
        run.write("supervisor.pid", json.dumps({"pid": os.getpid(), "start_ticks": ticks}).encode())
        instance = k.Supervisor(
            configuration.specs,
            clock=k.NativeClock(),
            keys=keys,
            run=run,
            logs=k.LogSink(logs, keys, sys.stdout),
            state=state,
            heartbeat=None,
            build_utc_ns=configuration.build,
            watchdog_poll_s=None,
            helper_cleanup_timeout_ms=configuration.helper_cleanup_timeout_ms,
            installation_owner=configuration.installation_owner,
        )
        instance.bind_release_channel(cli_only=True)
        instance.listen(SUPCTL_GID)
        instance.serve()
    finally:
        try:
            if instance is not None:
                instance.close()
        finally:
            keys.close()
            if listener is not None:
                _brain_listener_close(listener, listener_identity)
            for handle in reversed(handles):
                handle.close()


def _ssh_argv(*, strict_modes_no: bool) -> tuple[str, ...]:
    return ("/usr/sbin/sshd", "-D", "-e") + (("-o", "StrictModes=no") if strict_modes_no else ())


def core_groups() -> tuple[int, ...]:
    """Core needs the measured shared-link group to chgrp its brain socket."""
    try:
        info = CORE_BRAIN_LINK.lstat()
    except FileNotFoundError:
        return (CORESOCK_GID,)
    if (
        not stat.S_ISDIR(info.st_mode)
        or CORE_BRAIN_LINK.resolve(strict=True) != CORE_BRAIN_LINK
        or info.st_uid != CORE_UID
        or info.st_gid != BRAINRUN_GID
        or stat.S_IMODE(info.st_mode) != CORE_BRAIN_LINK_MODE
    ):
        raise ImageError("IMAGE Core brain link refused")
    return (CORESOCK_GID, BRAINRUN_GID)


def _portal_runtime_directory(k: Kernel) -> None:
    """Create only the fixed absent PairUnix directory; existing foreign custody refuses."""
    parent = k.SafeDirectory(PORTAL_RUN.parent, 0)
    descriptor = -1
    primary: BaseException | None = None
    try:
        try:
            os.stat(PORTAL_RUN.name, dir_fd=parent.fd, follow_symlinks=False)
        except FileNotFoundError:
            parent.check()
            os.mkdir(PORTAL_RUN.name, mode=_PORTAL_RUN_MODE, dir_fd=parent.fd)
            descriptor = os.open(
                PORTAL_RUN.name,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=parent.fd,
            )
            os.fchown(descriptor, PORTAL_UID, CORESOCK_GID)
            os.fchmod(descriptor, _PORTAL_RUN_MODE)
            os.fsync(descriptor)
            os.fsync(parent.fd)
        if descriptor < 0:
            descriptor = os.open(
                PORTAL_RUN.name,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=parent.fd,
            )
        info = os.fstat(descriptor)
        parent.check()
        current = os.stat(PORTAL_RUN.name, dir_fd=parent.fd, follow_symlinks=False)
        if (
            not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode))
            != (PORTAL_UID, CORESOCK_GID, _PORTAL_RUN_MODE)
            or (current.st_dev, current.st_ino, current.st_uid, current.st_gid, current.st_mode)
            != (info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode)
        ):
            raise ImageError("IMAGE portal run custody refused")  # noqa: TRY301 -- Preserve the first failure through native descriptor retirement.
    except BaseException as failure:
        primary = failure
        raise
    finally:
        errors: list[tuple[str, BaseException]] = []
        closing, descriptor = descriptor, -1
        if closing >= 0:
            try:
                os.close(closing)
            except BaseException as failure:  # noqa: BLE001 -- Retire all owned descriptors while preserving cancellation/first failure.
                errors.append(("runtime directory", failure))
        try:
            parent.close()
        except BaseException as failure:  # noqa: BLE001 -- Retire all owned descriptors while preserving cancellation/first failure.
            errors.append(("runtime parent", failure))
        if errors:
            if primary is None:
                primary = errors[0][1]
            for label, cleanup_failure in errors:
                if primary is not cleanup_failure:
                    primary.add_note("IMAGE portal cleanup unconfirmed: " + label)
            vars(primary)["portal_cleanup_errors"] = tuple(errors)
            raise primary


def _portal_device_presence(root: kernel_types.SafeDirectory) -> list[bool]:
    present = []
    for name in _PORTAL_DEVICE_FILES:
        try:
            leaf = os.stat(name, dir_fd=root.fd, follow_symlinks=False)
        except FileNotFoundError:
            present.append(False)
        else:
            if not stat.S_ISREG(leaf.st_mode) or (
                leaf.st_uid,
                leaf.st_gid,
                leaf.st_nlink,
                stat.S_IMODE(leaf.st_mode),
            ) != (PORTAL_UID, PORTAL_UID, 1, 0o600):
                raise ImageError("IMAGE portal state custody refused")
            present.append(True)
    return present


def _portal_device_inputs(k: Kernel, spec: kernel_types.ServiceSpec) -> None:
    """Only a new empty private state is initialized; existing state belongs to the portal."""
    release = active_release(k)
    if release is None or spec.cwd != release.path:
        raise ImageError("IMAGE portal release changed")
    root = k.SafeDirectory(PORTAL, PORTAL_UID)
    primary: BaseException | None = None
    try:
        info = os.fstat(root.fd)
        if (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) != (
            PORTAL_UID,
            PORTAL_UID,
            0o700,
        ):
            raise ImageError("IMAGE portal state custody refused")  # noqa: TRY301 -- Keep the first failure through actual native retirement.
        present = _portal_device_presence(root)
        if any(present) and not all(present):
            raise ImageError("IMAGE portal partial state refused")  # noqa: TRY301 -- Never reset partial durable state; retire the owned descriptor.
        if not any(present):
            root.check()
            _portal_command(
                k,
                (str(release.path / "venv/bin/python"), "-I", "-B", "-c", _PORTAL_DEVICE_INIT),
                release.path,
            )
            root.check()
            if not all(_portal_device_presence(root)):
                raise ImageError("IMAGE portal initialization unconfirmed")  # noqa: TRY301 -- Keep the first failure through actual native retirement.
    except BaseException as failure:
        primary = failure
        raise
    finally:
        try:
            root.close()
        except BaseException as failure:  # noqa: BLE001 -- Native cleanup cannot replace cancellation/first failure.
            if primary is None:
                primary = failure
            elif primary is not failure:
                primary.add_note("IMAGE portal state cleanup unconfirmed")
            vars(primary)["portal_cleanup_errors"] = (("state directory", failure),)
            raise primary  # noqa: B904 -- Preserve exact original exception/cause; secondary close debt is attached.


def release_services(k: Kernel, *, strict_modes_no: bool) -> Services | None:
    """SSH, Core and portal from one selected release; None (HELD) without activation."""
    release = active_release(k)
    if release is None:
        return None
    specs: tuple[kernel_types.ServiceSpec, ...] = (
        k.ServiceSpec("sshd", _ssh_argv(strict_modes_no=strict_modes_no), Path("/")),
        k.core_service(release.path, BOOTSTRAP, core_groups()),
        k.ServiceSpec(
            "portal",
            (
                str(release.path / "venv/bin/python"),
                "-I",
                "-B",
                "-m",
                "trader_dash",
                "--bootstrap",
                str(BOOTSTRAP),
            ),
            release.path,
            (CORESOCK_GID,),
        ),
    )
    policy = None
    try:
        model = lab_service(k, release)
    except (OSError, ValueError) as failure:
        sys.stdout.write(
            json.dumps(
                {
                    "event": "image",
                    "state": "MODEL_UNAVAILABLE",
                    "error_type": type(failure).__name__,
                }
            )
            + "\n"
        )
    else:
        if model is not None:
            specification, policy = model
            specs = (*specs, specification)
    return Services(specs, release.built_utc_ns, watchdog_poll(k, release), policy)


def _prepare_tool_parent() -> None:
    """Root prepares only the new fixed parent; never changes Core DAC or groups."""
    require_root()
    parent = os.open("/run", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(parent)
        if info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022:
            raise ImageError("TOOL runtime parent refused")
        created = False
        try:
            os.mkdir(TOOL_RUN.name, 0o711, dir_fd=parent)
            created = True
        except FileExistsError:
            pass
        child = os.open(
            TOOL_RUN.name,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=parent,
        )
        try:
            if created:
                os.fchown(child, CORE_UID, CORE_UID)
                os.fchmod(child, 0o711)
                os.fsync(child)
                os.fsync(parent)
            checked = os.fstat(child)
            if (checked.st_uid, checked.st_gid, stat.S_IMODE(checked.st_mode)) != (
                CORE_UID,
                CORE_UID,
                0o711,
            ):
                raise ImageError("TOOL runtime parent custody refused")
        finally:
            os.close(child)
    finally:
        os.close(parent)


def _vps_directory_inputs(
    k: Kernel,
    handles: list[kernel_types.SafeDirectory],
    keys: kernel_types.KeyPayload,
) -> tuple[
    kernel_types.SafeDirectory,
    kernel_types.LogSink,
    kernel_types.SafeDirectory | None,
    kernel_types.SafeDirectory | None,
    bool,
]:
    """Root control is mandatory; product/log data may select only maintenance."""
    run = k.SafeDirectory(RUN, 0)
    handles.append(run)
    maintenance = False
    try:
        logs = k.SafeDirectory(LOGS, 0)
    except (OSError, ValueError):
        sink = k.LogSink.for_unpersisted_output(run, keys, sys.stdout)
        maintenance = True
    else:
        handles.append(logs)
        sink = k.LogSink(logs, keys, sys.stdout)
    state = heartbeat = None
    try:
        state = k.SafeDirectory(STATE, CORE_UID)
        handles.append(state)
        _prepare_tool_parent()
        heartbeat = k.SafeDirectory(CORE_RUN, CORE_UID)
        handles.append(heartbeat)
        for leaf in (STATE / "core", STATE / "core-logs"):
            checked = k.SafeDirectory(leaf, CORE_UID)
            checked.close()
    except (OSError, ValueError):
        maintenance = True
    return run, sink, state, heartbeat, maintenance


def _vps_supervisor(
    k: Kernel,
    specs: tuple[kernel_types.ServiceSpec, ...],
    keys: kernel_types.KeyPayload,
    *,
    directories: tuple[
        kernel_types.SafeDirectory,
        kernel_types.LogSink,
        kernel_types.SafeDirectory | None,
        kernel_types.SafeDirectory | None,
    ],
    build: int,
    poll: int | None,
    maintenance: bool,
) -> kernel_types.Supervisor:
    run, sink, state, heartbeat = directories
    if maintenance:
        sink.emit("sshd", "WARNING product data HELD; SSH maintenance only", 0, transition=True)
        return k.Supervisor.for_maintenance(
            k.ServiceSpec("sshd", specs[0].argv, Path("/")),
            clock=k.NativeClock(),
            keys=keys,
            run=run,
            logs=sink,
        )
    if state is None or heartbeat is None:
        raise ImageError("IMAGE product directory custody unavailable")
    return k.Supervisor(
        specs,
        clock=k.NativeClock(),
        keys=keys,
        run=run,
        logs=sink,
        state=state,
        heartbeat=heartbeat,
        build_utc_ns=build,
        watchdog_poll_s=poll,
    )


_SOURCE_CONTROL_DIRECTORY: Final = Path("/data/root-control/si9-source-preparation")
_SOURCE_CONTROL_LIMIT: Final = 1024
_SOURCE_DIRECTORY_MODE: Final = 0o700
_SOURCE_CONTROL_FORMAT: Final = "trader.vps.sbox-source.v1"
_SOURCE_STAGES: Final = frozenset({"UNARMED", "QUIESCING", "PREPARING", "PREPARED", "UNKNOWN_HELD"})


def _source_directory(k: Kernel) -> kernel_types.SafeDirectory:
    """Provision only fixed private Root metadata; never chmod/adopt foreign entries."""
    if not k.source_private_mount():
        raise ImageError("IMAGE private source mount unavailable")
    for path in (Path("/"), Path("/data")):
        info = path.lstat()
        if (
            path.resolve(strict=True) != path
            or not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != (0, 0)
            or info.st_mode & 0o022
        ):
            raise ImageError("IMAGE private source ancestry refused")
    for path in (_SOURCE_CONTROL_DIRECTORY.parent, _SOURCE_CONTROL_DIRECTORY):
        parent = k.SafeDirectory(path.parent, 0)
        try:
            try:
                os.mkdir(path.name, 0o700, dir_fd=parent.fd)
            except FileExistsError:
                pass
            else:
                os.fsync(parent.fd)
            info = os.stat(path.name, dir_fd=parent.fd, follow_symlinks=False)
            if (
                not stat.S_ISDIR(info.st_mode)
                or (info.st_uid, info.st_gid) != (0, 0)
                or stat.S_IMODE(info.st_mode) != _SOURCE_DIRECTORY_MODE
                or path.resolve(strict=True) != path
            ):
                raise ImageError("IMAGE private source directory refused")
            parent.check()
        finally:
            parent.close()
    return k.SafeDirectory(_SOURCE_CONTROL_DIRECTORY, 0)


def _source_reply(raw: bytes) -> dict[str, object]:
    value = _object(raw)
    if (
        set(value) != {"format", "operation_id", "stage", "generation", "accepted"}
        or value["format"] != _SOURCE_CONTROL_FORMAT
        or type(value["accepted"]) is not bool
        or value["accepted"] is not True
        or type(value["stage"]) is not str
        or value["stage"] not in _SOURCE_STAGES
        or (
            value["operation_id"] is not None
            and (
                type(value["operation_id"]) is not str
                or re.fullmatch(r"[0-9a-f]{32}", value["operation_id"]) is None
            )
        )
        or (
            value["generation"] is not None
            and (type(value["generation"]) is not int or not 0 <= value["generation"] <= 2**64 - 1)
        )
    ):
        raise ImageError("IMAGE source response refused")
    return value


def _source_peer_matches(
    k: Kernel, role: Mapping[str, object], pid: int, birth: tuple[int, int, int, int]
) -> None:
    own_boot, _pid, _ticks, _uid, own_namespace = k.image_role_identity(os.getpid())
    # The fixed native peer reader verifies NSpid/NStgid in OUR
    # proc namespace; a foreign /proc/<pid>/ns readlink is no substitute.
    if (
        pid != role["pid"]
        or birth[3] != role["start_ticks"]
        or own_boot != role["boot_id"]
        or own_namespace != role["namespace"]
    ):
        raise ImageError("IMAGE source native Root birth differs")


def _source_answer(
    k: Kernel, connection: socket.socket, remaining: Callable[[], float]
) -> bytearray:
    answer = bytearray()
    while len(answer) <= _SOURCE_CONTROL_LIMIT:
        connection.settimeout(remaining())
        part = k._source_control_piece(connection)  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
        if not part:
            break
        answer.extend(part)
    remaining()
    if len(answer) > _SOURCE_CONTROL_LIMIT or not answer.endswith(b"\n"):
        raise ImageError("IMAGE source response frame refused")
    return answer


def _source_control(k: Kernel, verb: str) -> dict[str, object]:
    """The current Root wrapper speaks three closed metadata-only local requests."""
    if verb not in {"core-key-borrow", "sbox-source-prepare", "sbox-source-status"}:
        raise ImageError("IMAGE source control verb refused")
    with _role_transaction() as directory:
        role, _raw, _identity = _role_read(directory)
        if role["stage"] != "LIVE" or role["role"] != "vps" or not _role_owner_live(k, role):
            raise ImageError("IMAGE source control role unavailable")
    root = k.SafeDirectory(RUN, 0)
    try:
        record = root.read("supervisor.pid", 1024)
        if record is None:
            raise ImageError("IMAGE source supervisor unavailable")
        owner = _object(record)
        if set(owner) != {"pid", "start_ticks"} or owner != {
            "pid": role["pid"],
            "start_ticks": role["start_ticks"],
        }:
            raise ImageError("IMAGE source supervisor differs")
        endpoint = RUN / "control.sock"
        before = endpoint.lstat()
        if not stat.S_ISSOCK(before.st_mode) or before.st_uid != 0:
            raise ImageError("IMAGE source endpoint refused")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            clock = k.NativeClock()
            previous = clock.mono_ns()
            deadline = previous + NS  # Original ONE Root control frame, not effect time.

            def remaining() -> float:
                nonlocal previous
                now = clock.mono_ns()
                if type(now) is not int or now < previous or now >= deadline:
                    raise ImageError("IMAGE source control deadline refused")
                previous = now
                return (deadline - now) / NS

            connection.settimeout(remaining())
            connection.connect(str(endpoint))
            pid, birth, peer_fd = k._source_root_peer(connection)  # noqa: SLF001 -- Same native owner retains and observes its private lifecycle.
            try:
                _source_peer_matches(k, role, pid, birth)
                root.check()
                if endpoint.lstat() != before:
                    raise ImageError("IMAGE source endpoint changed")
                connection.settimeout(remaining())
                connection.sendall(
                    json.dumps({"verb": verb}, separators=(",", ":")).encode() + b"\n"
                )
                connection.shutdown(socket.SHUT_WR)
                answer = _source_answer(k, connection, remaining)
            finally:
                os.close(peer_fd)
        root.check()
        return _source_reply(bytes(answer))
    finally:
        root.close()


def _source_inputs(
    k: Kernel, handles: list[kernel_types.SafeDirectory]
) -> tuple[kernel_types.SafeDirectory | None, bool]:
    held = False
    source_directory = None
    try:
        source_directory = _source_directory(k)
        handles.append(source_directory)
        # Any old intent holds this INTERIM legacy image, including unreadable/torn data.
        if source_directory.read("intent.json", 1024, mode=0o400) is not None:
            held = True
    except (OSError, ValueError):
        held = True
    return source_directory, held


def _bind_source(
    k: Kernel,
    instance: kernel_types.Supervisor,
    source_directory: kernel_types.SafeDirectory | None,
    specs: tuple[kernel_types.ServiceSpec, ...],
    *,
    maintenance: bool,
) -> None:
    if source_directory is not None:
        core_declaration = next((item for item in specs if item.name == "core"), None)
        prepare = (
            None
            if maintenance or core_declaration is None
            else wrapper_command(
                k,
                "vault",
                core_declaration.cwd,
                ("vault", "backup", "--prepare-sbox-import"),
            )
        )
        instance.bind_sbox_source(source_directory, prepare)


# Expected-peer transport DATA only. Neither this record nor its hash approves a slot.
_CHANNEL_DIRECTORY: Final = Path("/run/trader-sbox-channel")
_REGISTRY_SUBSETS: Final = Path("/opt/sbox-bootstrap/core-builder-subsets.json")
_REGISTRY_SOURCES: Final = tuple(
    "src/trader/adapters/" + venue + "/trade_endpoints.py" for venue in ("binance", "bybit", "okx")
)
_REGISTRY_FIELDS: Final = (
    "endpoint_id",
    "segment",
    "operation",
    "method",
    "path",
    "algo_params_verified",
)
# Executed only by the fixed, independently censused installed SafeBox Python.
# No Core import, network, key, vault, slot or caller-selected input is involved.
_REGISTRY_PROBE: Final = r"""
import hashlib
import json
import sys
from pathlib import Path
from trader_safebox.venues import table
from trader_safebox.venues.common import DATA_DIRECTORY, Kind
from trader_safebox.wire import Venue

def main():
    source = json.loads(Path('/opt/sbox-bootstrap/core-builder-subsets.json').read_bytes())
    registries = []
    for registry in source['registries']:
        venue = Venue(registry['venue'])
        path = DATA_DIRECTORY / (venue.value.lower() + '.json')
        before = path.read_bytes()
        actual = table(venue)  # Whole original parser, including DENY and schema checks.
        rows = []
        aliases = {}
        for row in registry['rows']:
            identity = (row['segment'], row['method'], row['path'], row['algo_params_verified'])
            previous = aliases.setdefault(row['endpoint_id'], identity)
            if previous != identity:
                raise ValueError('conflicting endpoint')
            native = actual.rows.get(row['endpoint_id'])
            if native is None:
                raise ValueError('missing endpoint')
            if (native.kind is not Kind.WRITE or native.method != row['method']
                    or native.path != row['path'] or row['segment'] not in native.segments):
                raise ValueError('endpoint mismatch')
            if native.enabled and native.licensed and not native.guard_only:
                rows.append(row)
        if path.read_bytes() != before:
            raise ValueError('table changed')
        registries.append({'venue': venue.value,
                           'source_sha256': hashlib.sha256(before).hexdigest(), 'rows': rows})
    raw = (json.dumps({'format': 'trader.sbox-registry-metadata.v1',
                       'registries': registries}, sort_keys=True,
                      separators=(',', ':'), ensure_ascii=True) + '\n').encode('ascii')
    if len(raw) > 65536:
        raise ValueError('metadata limit')
    sys.stdout.buffer.write(raw)

try:
    main()
except Exception:
    sys.exit(1)
"""


def _registry_rows(raw: bytes, *, build: bool) -> dict[str, object]:  # noqa: C901, PLR0912 -- One closed schema/native lifetime; no partial acceptance.
    """Closed DATA schema, not an allowlist, installation or activation proof."""
    if len(raw) > MAX_META:
        raise ImageError("IMAGE registry metadata limit refused")
    body = _object(raw)
    expected = {"format", "registries", "sources"} if build else {"format", "registries"}
    if set(body) != expected or body["format"] != (
        "trader.core-builder-subsets.v1" if build else "trader.sbox-registry-metadata.v1"
    ):
        raise ImageError("IMAGE registry schema refused")
    if build:
        pins = body["sources"]
        if (
            type(pins) is not dict
            or set(pins) != set(_REGISTRY_SOURCES)
            or any(
                type(value) is not str or _RELEASE_DIGEST.fullmatch(value) is None
                for value in pins.values()
            )
        ):
            raise ImageError("IMAGE registry source pins refused")
    registries = body["registries"]
    if type(registries) is not list or len(registries) != len(_REGISTRY_SOURCES):
        raise ImageError("IMAGE registry venue set refused")
    for registry, venue in zip(registries, ("BINANCE", "BYBIT", "OKX"), strict=True):
        fields = {"venue", "rows"} if build else {"venue", "rows", "source_sha256"}
        if type(registry) is not dict or set(registry) != fields or registry["venue"] != venue:
            raise ImageError("IMAGE registry venue refused")
        if not build and (
            type(registry["source_sha256"]) is not str
            or _RELEASE_DIGEST.fullmatch(registry["source_sha256"]) is None
        ):
            raise ImageError("IMAGE registry table hash refused")
        rows = registry["rows"]
        if type(rows) is not list or (build and not rows):
            raise ImageError("IMAGE registry rows refused")
        seen: list[dict[str, object]] = []
        aliases: dict[str, tuple[object, ...]] = {}
        for row in rows:
            if (
                type(row) is not dict
                or set(row) != set(_REGISTRY_FIELDS)
                or any(type(row[name]) is not str for name in _REGISTRY_FIELDS[:-1])
                or row["segment"] not in {"USD_M", "COIN_M", "BYBIT_LINEAR", "OKX_SWAP"}
                or row["operation"]
                not in {
                    "ORDER_NEW",
                    "ORDER_CANCEL",
                    "ORDER_AMEND",
                    "ALGO_NEW",
                    "ALGO_CANCEL",
                    "LEVERAGE",
                    "MARGIN_TYPE",
                }
                or (
                    row["algo_params_verified"] is not None
                    and type(row["algo_params_verified"]) is not bool
                )
                or row in seen
            ):
                raise ImageError("IMAGE registry row refused")
            identity = tuple(
                row[name] for name in ("segment", "method", "path", "algo_params_verified")
            )
            if aliases.setdefault(row["endpoint_id"], identity) != identity:
                raise ImageError("IMAGE registry alias conflict refused")
            seen.append(row)
    if raw != (
        json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii"):
        raise ImageError("IMAGE registry canonical bytes refused")
    return body


def _installed_registry(k: Kernel) -> bytes:  # noqa: C901, PLR0912, PLR0915 -- One closed schema/native lifetime; no partial acceptance.
    """One native sbox-identity parser observation; no FD3, key or mutable input."""
    _channel_native(k)
    _sbox_program()
    original = _regular(_REGISTRY_SUBSETS, 0, 0o444)
    expected = _registry_rows(original, build=True)
    spec = k.ServiceSpec(
        "sbox",
        ("/opt/sbox-bootstrap/venv/bin/python", "-I", "-B", "-c", _REGISTRY_PROBE),
        Path("/"),
    )
    clock = k.NativeClock.mono_ns()
    deadline = clock + PROBE_SECONDS * NS
    child = k._fork_exec(spec.command(), spec.cwd, spec.environment(), None, track_pidfd=True)  # noqa: SLF001 -- Same actual native kernel/publication owner.
    reaped = False
    raw = bytearray()
    eof = False
    result: bytes | None = None
    try:
        if child.pid_fd is None:
            raise ImageError("IMAGE registry process handle unavailable")
        status = None
        while not (reaped and eof):
            now = k.NativeClock.mono_ns()
            if now < clock or now >= deadline:
                raise ImageError("IMAGE registry observation expired")
            clock = now
            if not reaped:
                found, observed = os.waitpid(child.pid, os.WNOHANG)
                if found == child.pid:
                    reaped, status = True, observed
            watched = child.pid_fd if eof else child.log_fd
            readable = select.select([watched], [], [], min((deadline - now) / NS, 0.1))[0]
            if not eof and readable:
                data = os.read(child.log_fd, MAX_META + 1 - len(raw))
                eof = not data
                raw.extend(data)
                if len(raw) > MAX_META:
                    raise ImageError("IMAGE registry output refused")
        if status != 0:
            raise ImageError("IMAGE registry parser refused")
        result = bytes(raw)
        actual = _registry_rows(result, build=False)
        for installed, builder in zip(
            cast("list[dict[str, object]]", actual["registries"]),
            cast("list[dict[str, object]]", expected["registries"]),
            strict=True,
        ):
            # Filtering may omit disabled/unlicensed/guard-only rows, never invent or reorder them.
            remaining = iter(cast("list[dict[str, object]]", builder["rows"]))
            for row in cast("list[dict[str, object]]", installed["rows"]):
                if not any(candidate == row for candidate in remaining):
                    raise ImageError("IMAGE registry projection refused")
            table = Path(
                "/opt/sbox-bootstrap/venv/lib/python3.14/site-packages/trader_safebox/data/allowlist"
            ) / (cast("str", installed["venue"]).lower() + ".json")
            if hashlib.sha256(_regular(table, 0, 0o444)).hexdigest() != installed["source_sha256"]:
                raise ImageError("IMAGE registry installed table changed")
        _sbox_program()
        if _regular(_REGISTRY_SUBSETS, 0, 0o444) != original:
            raise ImageError("IMAGE registry vocabulary changed")
        now = k.NativeClock.mono_ns()
        if now < clock or now >= deadline:
            raise ImageError("IMAGE registry observation expired")
        _channel_native(k)
    finally:
        failure = sys.exception()
        errors: list[BaseException] = []
        if not reaped:
            try:
                if child.pid_fd is None:
                    raise ImageError("IMAGE registry retirement handle unavailable")  # noqa: TRY301 -- Preserve original failure after independent owned cleanup.
                with suppress(ProcessLookupError):
                    signal.pidfd_send_signal(child.pid_fd, signal.SIGKILL)
                found, _ = os.waitpid(child.pid, 0)
                if found != child.pid:
                    raise ImageError("IMAGE registry retirement unconfirmed")  # noqa: TRY301 -- Preserve original failure after independent owned cleanup.
            except BaseException as error:  # noqa: BLE001 -- Retire every independent owned resource on cancellation too.
                errors.append(error)
        for fd in (child.log_fd, child.pid_fd):
            if fd is not None:
                try:
                    os.close(fd)
                except OSError as error:
                    errors.append(error)
        if errors:
            raise ImageError(
                "IMAGE registry process retirement unconfirmed"
            ) from BaseExceptionGroup(
                "registry observation and retirement failures",
                ([] if failure is None else [failure]) + errors,
            )
    if result is None:
        raise ImageError("IMAGE registry observation unavailable")
    return result


def _channel_bytes(
    *, write_status: bool, extended: bool = False, session_liveness: bool = False
) -> bytes:
    if extended and not write_status:
        raise ValueError("extended policy requires write.status")
    if session_liveness and not extended:
        raise ValueError("session liveness requires extended policy")
    return (
        json.dumps(
            {
                "format": (
                    "trader.sbox-channel.policy.v4"
                    if session_liveness
                    else "trader.sbox-channel.policy.v3"
                    if extended
                    else "trader.sbox-channel.policy.v2"
                    if write_status
                    else "trader.sbox-channel.policy.v1"
                ),
                "peer_mode": "uid",
                "peer_uid": 1010,
                "socket_path": "/run/trader-sbox/sbox.sock",
                "frame_deadline_ms": 1000,
                "max_frame_bytes": 65536,
                "core_connections": 6,
                "purposes": (
                    [
                        "gate.read",
                        "stream.attach",
                        "write.status",
                        "charter.get",
                        "guard.facts",
                        "guard.leverage_bound",
                        "ceilings.get",
                    ]
                    + (["stream.session"] if session_liveness else [])
                    if extended
                    else ["gate.read", "stream.attach", "write.status"]
                    if write_status
                    else ["gate.read", "stream.attach"]
                ),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        + b"\n"
    )


_CHANNEL_BYTES: Final = _channel_bytes(write_status=True, extended=True, session_liveness=True)
_EXTENDED_CHANNEL_BYTES: Final = _channel_bytes(write_status=True, extended=True)
_STATUS_CHANNEL_BYTES: Final = _channel_bytes(write_status=True)
_LEGACY_CHANNEL_BYTES: Final = _channel_bytes(write_status=False)


def _channel_directory_identity(info: os.stat_result) -> tuple[int, ...]:
    # Child directory creation changes nlink; regular policy/lock/temp files
    # keep their separate mandatory single-link identity and validation.
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _channel_native(k: Kernel) -> tuple[tuple[str, int, int, int, str], bytes]:
    """Use the actual own IMAGE Role; no body field can supply this provenance."""
    require_root()
    if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
        raise ImageError("IMAGE channel native Root refused")
    own = k.image_role_identity(os.getpid())
    with _role_transaction() as directory:
        record, raw, _identity = _role_read(directory)
        if (
            record["stage"] != "LIVE"
            or record["role"] != "vps"
            or (
                record["boot_id"],
                record["pid"],
                record["start_ticks"],
                record["parent_pid"],
                record["namespace"],
            )
            != own
            or own[1] != os.getpid()
            or not _role_owner_live(k, record)
        ):
            raise ImageError("IMAGE channel own Role refused")
    return own, raw


class _ImageRegistryMetadata:
    """Fixed sibling publication borrowed only from the actual held Root lock."""

    def __init__(self, owner: _ImageChannelPolicy) -> None:
        if type(owner) is not _ImageChannelPolicy:
            raise ImageError("IMAGE registry owner required")
        self.owner = owner
        owner._check()  # noqa: SLF001 -- Same actual native kernel/publication owner.
        self.raw = _installed_registry(owner.kernel)
        self.publication: tuple[int, ...] | None = None
        self.held: int | None = None
        self.closed = False
        self.cleanup_failed = False

    def _read(self) -> tuple[bytes, tuple[int, ...]] | None:
        self.owner._check()  # noqa: SLF001 -- Same actual native kernel/publication owner.
        try:
            before = os.stat("registry.json", dir_fd=self.owner.directory, follow_symlinks=False)
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(before.st_mode) or (
            before.st_uid,
            before.st_gid,
            before.st_nlink,
            stat.S_IMODE(before.st_mode),
        ) != (0, CORE_UID, 1, 0o440):
            raise ImageError("IMAGE registry custody refused")
        fd = os.open(
            "registry.json",
            os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=self.owner.directory,
        )
        try:
            opened = os.fstat(fd)
            identity = _role_stat(opened)
            raw = os.read(fd, MAX_META + 1)
            if (
                identity != _role_stat(before)
                or not stat.S_ISREG(opened.st_mode)
                or raw != self.raw
                or len(raw) > MAX_META
                or identity != _role_stat(os.fstat(fd))
                or identity
                != _role_stat(
                    os.stat("registry.json", dir_fd=self.owner.directory, follow_symlinks=False)
                )
            ):
                raise ImageError("IMAGE registry bytes or identity refused")
            self.owner._check()  # noqa: SLF001 -- Same actual native kernel/publication owner.
            return raw, identity
        finally:
            os.close(fd)

    def publish(self) -> None:  # noqa: PLR0912, PLR0915 -- One complete atomic/lifetime witness with independent cleanup.
        if self.closed:
            raise ImageError("IMAGE registry owner retired")
        self.owner._check()  # noqa: SLF001 -- Same actual native kernel/publication owner.
        previous = self._read()
        temporary = ".registry-" + secrets.token_hex(16)
        fd = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o440,
            dir_fd=self.owner.directory,
        )
        try:
            os.fchown(fd, 0, CORE_UID)
            os.fchmod(fd, 0o440)
            identity = _role_stat(os.fstat(fd))
            view = memoryview(self.raw)
            while view:
                count = os.write(fd, view)
                if count <= 0:
                    raise ImageError("IMAGE registry write refused")  # noqa: TRY301 -- Preserve original failure after independent owned cleanup.
                view = view[count:]
            os.fsync(fd)
            self.owner._check()  # noqa: SLF001 -- Same actual native kernel/publication owner.
            if self._read() != previous:
                raise ImageError("IMAGE registry previous publication changed")  # noqa: TRY301 -- Preserve original failure after independent owned cleanup.
            # Keep the inode allocated through withdrawal. A replacement cannot
            # recycle this inode and masquerade as our old publication.
            self.held = os.dup(fd)
            self.publication = identity  # Even an interrupted replace has an owned candidate.
            os.replace(
                temporary,
                "registry.json",
                src_dir_fd=self.owner.directory,
                dst_dir_fd=self.owner.directory,
            )
            os.fsync(self.owner.directory)
            if self._read() != (self.raw, identity):
                raise ImageError("IMAGE registry publication unconfirmed")  # noqa: TRY301 -- Preserve original failure after independent owned cleanup.
        except BaseException as original:
            try:
                self.close()
            except BaseException as cleanup:  # noqa: BLE001 -- Retire every independent owned resource on cancellation too.
                raise ImageError(
                    "IMAGE registry publication retirement unconfirmed"
                ) from BaseExceptionGroup(
                    "registry publication and retirement failures", [original, cleanup]
                )
            raise
        finally:
            final = None
            try:
                final = _role_stat(os.fstat(fd))
            finally:
                try:
                    os.close(fd)
                finally:
                    try:
                        remaining = os.stat(
                            temporary, dir_fd=self.owner.directory, follow_symlinks=False
                        )
                    except FileNotFoundError:
                        pass
                    else:
                        if (
                            final is None
                            or _role_stat(remaining) != final
                            or not stat.S_ISREG(remaining.st_mode)
                            or remaining.st_uid != 0
                            or remaining.st_nlink != 1
                        ):
                            raise ImageError("IMAGE registry temporary identity changed")
                        os.unlink(temporary, dir_fd=self.owner.directory)
                        os.fsync(self.owner.directory)

    def close(self) -> None:  # noqa: C901, PLR0912 -- One complete atomic/lifetime witness with independent cleanup.
        if self.closed:
            if self.cleanup_failed:
                raise ImageError("IMAGE registry retirement remains unconfirmed")
            return
        errors: list[BaseException] = []
        try:
            if self.publication is not None:
                if self.held is None or _role_stat(os.fstat(self.held)) != self.publication:
                    raise ImageError("IMAGE registry held inode refused")  # noqa: TRY301 -- Preserve refusal while independently retiring the held inode.
                observed = self._read()
                if observed is not None and observed != (self.raw, self.publication):
                    raise ImageError("IMAGE registry foreign publication preserved")  # noqa: TRY301 -- Preserve refusal while independently retiring the held inode.
                if observed is not None:
                    os.unlink("registry.json", dir_fd=self.owner.directory)
                os.fsync(self.owner.directory)
                try:
                    os.stat("registry.json", dir_fd=self.owner.directory, follow_symlinks=False)
                except FileNotFoundError:
                    self.publication = None
                else:
                    raise ImageError("IMAGE registry retirement unconfirmed")
        except BaseException as error:  # noqa: BLE001 -- Withdrawal failure must not skip the independent owned FD.
            errors.append(error)
        finally:
            self.closed = True
            held, self.held = self.held, None
            if held is not None:
                try:
                    os.close(held)
                except OSError as error:
                    errors.append(error)
        if errors:
            self.cleanup_failed = True
            raise ImageError("IMAGE registry retirement unconfirmed") from BaseExceptionGroup(
                "registry publication retirement failures", errors
            )


class _ImageChannelPolicy:
    """One nonblocking Root publication transaction held for the supervisor lifetime.

    All process facts come from the native IMAGE kernel. The closed file body
    describes only transport. A stale file is never a health/slot/consent proof.
    """

    def __init__(self, k: Kernel) -> None:  # noqa: PLR0915 -- Fixed native directory/lock acquisition with one owned cleanup boundary.
        self.kernel = k
        self.native, self.role = _channel_native(k)
        self.fds: list[int] = []
        self.directories: list[tuple[int, str, int | None, tuple[int, ...]]] = []
        self.directory = -1
        self.lock = -1
        self.lock_identity: tuple[int, ...] | None = None
        self.publication: tuple[int, ...] | None = None
        self.closed = False
        self.cleanup_failed = False
        self.registry: _ImageRegistryMetadata | None = None
        try:
            root = self._directory("/")
            run = self._directory("run", root)
            created = False
            try:
                os.mkdir("trader-sbox-channel", 0o750, dir_fd=run)
                created = True  # The actual successful mkdir, never caller input.
            except FileExistsError:
                pass
            fd = os.open(
                "trader-sbox-channel",
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=run,
            )
            self.fds.append(fd)
            before = os.fstat(fd)
            named = os.stat("trader-sbox-channel", dir_fd=run, follow_symlinks=False)
            if not stat.S_ISDIR(before.st_mode) or _channel_directory_identity(
                before
            ) != _channel_directory_identity(named):
                raise ImageError("IMAGE channel directory identity refused")  # noqa: TRY301 -- Refusal must retire this same owned descriptor set.
            if created:
                if before.st_uid != 0 or before.st_gid != 0 or before.st_mode & 0o027:
                    raise ImageError("IMAGE channel new directory refused")  # noqa: TRY301 -- Refusal must retire this same owned descriptor set.
                os.fchown(fd, 0, CORE_UID)
                os.fchmod(fd, 0o750)
                os.fsync(fd)
                os.fsync(run)
            info = os.fstat(fd)
            if (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) != (0, CORE_UID, 0o750):
                raise ImageError("IMAGE channel protected directory refused")  # noqa: TRY301 -- Refusal must retire this same owned descriptor set.
            self.directories.append(
                (fd, "trader-sbox-channel", run, _channel_directory_identity(info))
            )
            self.directory = fd
            try:
                existing_lock = os.stat("policy.lock", dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                if not stat.S_ISREG(existing_lock.st_mode) or (
                    existing_lock.st_uid,
                    existing_lock.st_gid,
                    existing_lock.st_nlink,
                    stat.S_IMODE(existing_lock.st_mode),
                ) != (0, 0, 1, 0o600):
                    raise ImageError("IMAGE channel preexisting lock refused")
            self.lock = os.open(
                "policy.lock",
                os.O_RDWR | os.O_CREAT | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,
                dir_fd=fd,
            )
            self.fds.append(self.lock)
            lock = os.fstat(self.lock)
            self.lock_identity = _role_stat(lock)
            if (
                not stat.S_ISREG(lock.st_mode)
                or (lock.st_uid, lock.st_gid, lock.st_nlink, stat.S_IMODE(lock.st_mode))
                != (0, 0, 1, 0o600)
                or _role_stat(os.stat("policy.lock", dir_fd=fd, follow_symlinks=False))
                != self.lock_identity
            ):
                raise ImageError("IMAGE channel lock refused")  # noqa: TRY301 -- Refusal must retire this same owned descriptor set.
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._check()
        except BaseException as original:
            try:
                self.close()
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve both native failure and retirement uncertainty.
                raise ImageError(
                    "IMAGE channel setup retirement unconfirmed"
                ) from BaseExceptionGroup(
                    "channel setup and retirement failures", [original, cleanup]
                )
            raise

    def _directory(self, name: str, parent: int | None = None) -> int:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        fd = os.open(name, flags) if parent is None else os.open(name, flags, dir_fd=parent)
        self.fds.append(fd)
        info = os.fstat(fd)
        named = (
            Path(name).lstat()
            if parent is None
            else os.stat(name, dir_fd=parent, follow_symlinks=False)
        )
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or _channel_directory_identity(info) != _channel_directory_identity(named)
        ):
            raise ImageError("IMAGE channel ancestor refused")
        self.directories.append((fd, name, parent, _channel_directory_identity(info)))
        return fd

    def _check(self) -> None:
        if self.closed or _channel_native(self.kernel) != (self.native, self.role):
            raise ImageError("IMAGE channel native lifetime changed")
        for fd, name, parent, expected in self.directories:
            named = (
                Path(name).lstat()
                if parent is None
                else os.stat(name, dir_fd=parent, follow_symlinks=False)
            )
            if (
                _channel_directory_identity(os.fstat(fd)) != expected
                or _channel_directory_identity(named) != expected
            ):
                raise ImageError("IMAGE channel directory changed")
        if self.lock_identity is not None and (
            _role_stat(os.fstat(self.lock)) != self.lock_identity
            or _role_stat(os.stat("policy.lock", dir_fd=self.directory, follow_symlinks=False))
            != self.lock_identity
        ):
            raise ImageError("IMAGE channel lock changed")

    def _read(self) -> tuple[bytes, tuple[int, ...]] | None:
        try:
            named_before = os.stat("policy.json", dir_fd=self.directory, follow_symlinks=False)
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(named_before.st_mode) or (
            named_before.st_uid,
            named_before.st_gid,
            named_before.st_nlink,
            stat.S_IMODE(named_before.st_mode),
        ) != (0, CORE_UID, 1, 0o440):
            raise ImageError("IMAGE channel named policy custody refused")
        try:
            fd = os.open(
                "policy.json",
                os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=self.directory,
            )
        except FileNotFoundError:
            return None
        try:
            before = os.fstat(fd)
            identity = _role_stat(before)
            if not stat.S_ISREG(before.st_mode) or (
                before.st_uid,
                before.st_gid,
                before.st_nlink,
                stat.S_IMODE(before.st_mode),
            ) != (0, CORE_UID, 1, 0o440):
                raise ImageError("IMAGE channel policy custody refused")
            raw = os.read(fd, MAX_META + 1)
            if (
                len(raw) > MAX_META
                or raw
                not in (
                    _CHANNEL_BYTES,
                    _EXTENDED_CHANNEL_BYTES,
                    _STATUS_CHANNEL_BYTES,
                    _LEGACY_CHANNEL_BYTES,
                )
                or identity != _role_stat(os.fstat(fd))
                or identity
                != _role_stat(os.stat("policy.json", dir_fd=self.directory, follow_symlinks=False))
            ):
                raise ImageError("IMAGE channel policy bytes or identity refused")
            return raw, identity
        finally:
            os.close(fd)

    def publish(self) -> None:  # noqa: PLR0915 -- One atomic publication and independent owned temporary-file retirement.
        self._check()
        previous = self._read()
        name = ".policy-" + secrets.token_hex(16)
        fd = os.open(
            name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o440,
            dir_fd=self.directory,
        )
        identity: tuple[int, ...] | None = None
        try:
            identity = _role_stat(os.fstat(fd))
            os.fchown(fd, 0, CORE_UID)
            os.fchmod(fd, 0o440)
            identity = _role_stat(os.fstat(fd))
            data = memoryview(_CHANNEL_BYTES)
            while data:
                count = os.write(fd, data)
                if count <= 0:
                    raise ImageError("IMAGE channel write refused")  # noqa: TRY301 -- Refusal must retire this same owned descriptor set.
                data = data[count:]
            os.fsync(fd)
            self._check()
            if self._read() != previous:
                raise ImageError("IMAGE channel previous publication changed")  # noqa: TRY301 -- Refusal must retire this same owned descriptor set.
            os.replace(name, "policy.json", src_dir_fd=self.directory, dst_dir_fd=self.directory)
            self.publication = identity
            os.fsync(self.directory)
            if self._read() != (_CHANNEL_BYTES, identity):
                raise ImageError("IMAGE channel publication unconfirmed")  # noqa: TRY301 -- Refusal must retire this same owned descriptor set.
            self._check()
        except BaseException as original:
            try:
                self._withdraw()
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve both native failure and retirement uncertainty.
                raise ImageError(
                    "IMAGE channel publication retirement unconfirmed"
                ) from BaseExceptionGroup(
                    "channel publication and retirement failures", [original, cleanup]
                )
            raise
        finally:
            final_identity = None
            try:
                final_identity = _role_stat(os.fstat(fd))
            finally:
                try:
                    os.close(fd)
                finally:
                    try:
                        remaining = os.stat(name, dir_fd=self.directory, follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    else:
                        if (
                            final_identity is None
                            or _role_stat(remaining) != final_identity
                            or not stat.S_ISREG(remaining.st_mode)
                            or remaining.st_uid != 0
                            or remaining.st_nlink != 1
                        ):
                            raise ImageError("IMAGE channel temporary identity changed")
                        os.unlink(name, dir_fd=self.directory)
                        os.fsync(self.directory)

    def _withdraw(self) -> None:
        if self.publication is None:
            return
        self._check()
        observed = self._read()
        if observed is not None and observed != (_CHANNEL_BYTES, self.publication):
            raise ImageError("IMAGE channel foreign publication preserved")
        if observed is not None:
            os.unlink("policy.json", dir_fd=self.directory)
        os.fsync(self.directory)
        try:
            os.stat("policy.json", dir_fd=self.directory, follow_symlinks=False)
        except FileNotFoundError:
            self.publication = None
        else:
            raise ImageError("IMAGE channel retirement unconfirmed")

    def publish_registry(self) -> None:
        self._check()
        if self.registry is not None:
            raise ImageError("IMAGE registry already observed")
        self.registry = _ImageRegistryMetadata(self)
        self.registry.publish()

    def close(self) -> None:
        if self.closed:
            if self.cleanup_failed:
                raise ImageError("IMAGE channel retirement remains unconfirmed")
            return
        errors: list[BaseException] = []
        if self.registry is not None:
            try:
                self.registry.close()
            except BaseException as error:  # noqa: BLE001 -- Retire every independent owned resource on cancellation too.
                errors.append(error)
        try:
            self._withdraw()
        except BaseException as error:  # noqa: BLE001 -- Retire every independent owned FD before propagating.
            errors.append(error)
        self.closed = True
        # Each actual descriptor is attempted once, even after another failure.
        while self.fds:
            fd = self.fds.pop()
            try:
                os.close(fd)
            except OSError as error:
                errors.append(error)
        if errors:
            self.cleanup_failed = True
            raise ImageError("IMAGE channel retirement unconfirmed") from BaseExceptionGroup(
                "channel retirement failures", errors
            )


class PortalTlsModule(Protocol):
    Owner: type[portal_tls_types.Owner]


def run_services(  # noqa: C901, PLR0912, PLR0915 -- One native constructor, SSH fallback and independent lifetime retirement.
    k: Kernel,
    declarations: Services | None,
    *,
    strict_modes_no: bool,
    held: str = _HELD,
    release_channel: bool = False,
) -> None:
    require_root()
    if type(release_channel) is not bool:
        raise ImageError("IMAGE release composition refused")
    if held not in {_HELD, _HELD_REFUSED}:
        raise ImageError("IMAGE held state refused")
    keys = k.take_root_key(FD3)
    handles: list[kernel_types.SafeDirectory] = []
    instance: kernel_types.Supervisor | None = None
    channel: _ImageChannelPolicy | None = None
    channel_failure: BaseException | None = None
    try:
        run, sink, state, heartbeat, maintenance = _vps_directory_inputs(k, handles, keys)
        source_directory, source_held = _source_inputs(k, handles)
        maintenance = maintenance or source_held
        argv = _ssh_argv(strict_modes_no=strict_modes_no)
        specs: tuple[kernel_types.ServiceSpec, ...] = (k.ServiceSpec("sshd", argv, Path("/")),)
        build, poll = (0, None)
        if declarations is not None and not maintenance:
            specs, build, poll = (
                declarations.specs,
                declarations.built_utc_ns,
                declarations.watchdog_poll_s,
            )
            if specs[0].name != "sshd" or specs[0].argv != argv:
                raise ImageError("IMAGE SSH declaration refused")
        elif not maintenance:
            sys.stdout.write('{"event":"image","state":"' + held + '"}\n')
            sys.stdout.flush()
        portal = next((spec for spec in specs if spec.name == "portal"), None)
        if portal is not None:
            try:
                _portal_runtime_directory(k)
                _portal_device_inputs(k, portal)
            except (OSError, ValueError, subprocess.SubprocessError) as failure:
                if getattr(failure, "portal_cleanup_errors", ()):
                    raise
                specs = tuple(spec for spec in specs if spec.name != "portal")
                sys.stdout.write('{"event":"image","state":"PORTAL_UNAVAILABLE"}\n')
        _, _, ticks = _proc(os.getpid())
        # A failed retirement means the Root control store itself is unavailable.
        run.retire_supervisor_pid()
        pid_confirmed = True
        try:
            run.write(
                "supervisor.pid", json.dumps({"pid": os.getpid(), "start_ticks": ticks}).encode()
            )
        except (OSError, ValueError):
            # Atomic replacement may already be visible when its directory fsync fails.
            # Revoke that exact owned receipt too; an unconfirmed retirement is fatal.
            run.retire_supervisor_pid()
            pid_confirmed = False
            maintenance = True
        if (
            pid_confirmed
            and not maintenance
            and declarations is not None
            and any(spec.name == "core" for spec in specs)
        ):
            try:
                channel = _ImageChannelPolicy(k)
                channel.publish()
                channel.publish_registry()
            except (OSError, ImageError, k.SupervisorError) as error:
                channel_failure = error
                maintenance = True
                if channel is not None:
                    try:
                        channel.close()
                    except BaseException as cleanup:  # noqa: BLE001 -- Retire every independent owned resource on cancellation too.
                        channel_failure = BaseExceptionGroup(
                            "channel refusal and retirement failures", [error, cleanup]
                        )
                    else:
                        channel = None
                # Keep the actual cause for retirement; emit type only, never input/path/message.
                sys.stdout.write(
                    json.dumps(
                        {
                            "event": "image",
                            "state": "CHANNEL_POLICY_HELD",
                            "error_type": type(error).__name__,
                        }
                    )
                    + "\n"
                )
                sys.stdout.flush()
        instance = _vps_supervisor(
            k,
            specs,
            keys,
            directories=(run, sink, state, heartbeat),
            build=build,
            poll=poll,
            maintenance=maintenance,
        )
        if not pid_confirmed:
            instance.refuse_pid_receipt()
        if not maintenance and any(spec.name == "portal" for spec in specs):
            try:
                module = cast(
                    "PortalTlsModule", _image_module(LIB / "portal_tls.py", "_trader_portal_tls")
                )
                owner = module.Owner(cast("portal_tls_types.NativeKernel", k), instance)
                instance.bind_portal_tls(owner)
            except (OSError, ValueError):
                # Portal alone remains HELD; the original SSH/Core graph continues.
                sys.stdout.write('{"event":"image","state":"TLS_UNAVAILABLE"}\n')
        _bind_source(k, instance, source_directory, specs, maintenance=maintenance)
        if (
            not maintenance
            and declarations is not None
            and declarations.model_policy is not None
            and any(spec.name == "lab" for spec in specs)
        ):
            try:
                instance.bind_model_channel(declarations.model_policy)
            except (OSError, ValueError) as failure:
                # No Lab child has started. Refused/foreign endpoints stay untouched.
                instance.services.pop("lab")
                sys.stdout.write(
                    json.dumps(
                        {
                            "event": "image",
                            "state": "MODEL_CHANNEL_UNAVAILABLE",
                            "error_type": type(failure).__name__,
                        }
                    )
                    + "\n"
                )
        if release_channel:
            instance.bind_release_channel()
        instance.listen(SUPCTL_GID)
        instance.serve()
    finally:
        try:
            try:
                if instance is not None:
                    instance.close()
            finally:
                keys.close()
                for handle in reversed(handles):
                    handle.close()
        finally:
            if channel is not None:
                original = sys.exception()
                try:
                    channel.close()
                except BaseException as cleanup:
                    failures = [cleanup]
                    if original is not None:
                        failures.insert(0, original)
                    if channel_failure is not None and channel_failure is not original:
                        failures.insert(0, channel_failure)
                    if len(failures) > 1:
                        raise BaseExceptionGroup(
                            "supervisor and channel retirement failures", failures
                        ) from None
                    raise


class SboxImportModule(Protocol):
    def run(
        self,
        arguments: Sequence[str],
        *,
        clock: kernel_types.NativeClock,
        live_role: Callable[[], Mapping[str, object]],
    ) -> int: ...


class SboxInitModule(Protocol):
    def publish_init_pins(self) -> None: ...

    def run_init(
        self,
        arguments: Sequence[str],
        *,
        clock: kernel_types.NativeClock,
        live_role: Callable[[], Mapping[str, object]],
        basis: bytes,
    ) -> int: ...

    def open_init_metadata(self) -> tuple[int, int, int] | None: ...


def _sbox_live_role(kernel: Kernel) -> Callable[[], Mapping[str, object]]:
    """The current native LIVE sbox role record, rechecked on every call."""

    def live_role() -> Mapping[str, object]:
        with _role_transaction() as directory:
            record, _raw, _identity = _role_read(directory)
            if (
                record["stage"] != "LIVE"
                or record["role"] != "sbox"
                or not _role_owner_live(kernel, record)
            ):
                raise ImageError("IMAGE sbox import role unavailable")
            return dict(record)

    return live_role


def _import_legacy(arguments: Sequence[str]) -> int:
    """The explicit import command uses only the current native SBOX Root owner."""
    kernel = load_kernel()
    live_role = _sbox_live_role(kernel)
    live_role()
    module = cast("SboxImportModule", _image_module(LIB / "safebox_state.py", "_trader_sbox_state"))
    try:
        return module.run(arguments, clock=kernel.NativeClock(), live_role=live_role)
    except (OSError, ValueError, RuntimeError):
        raise ImageError("IMAGE sbox import unconfirmed") from None


def _sbox_init_pins(kernel: Kernel, state: SboxInitModule) -> None:
    """Explicit init step 0: Root publishes PA-1's immutable empty pin table."""
    try:
        state.publish_init_pins()
    except (OSError, ValueError, RuntimeError, kernel.SupervisorError):
        raise ImageError("IMAGE sbox init held") from None


def _sbox_init(arguments: Sequence[str]) -> int:
    """The native Root ``trader-safebox init`` client (supplement 1c5aa56b C4).

    The LIVE sbox role first, then the original IMAGE source authentication; its exact
    authenticated source.json bytes are the IMAGE basis for this explicit init ONLY (never a
    confirmed slot, READY or signing permission). safebox_state holds the native custody:
    INIT_BASIS/INIT_INTENT/pins.json, the root.sock exchange and Root's own finalization.
    """
    if tuple(arguments) != ("init",):
        raise ImageError("IMAGE safebox command refused")
    kernel = load_kernel()
    live_role = _sbox_live_role(kernel)
    live_role()
    basis = _sbox_program()
    module = cast("SboxInitModule", _image_module(LIB / "safebox_state.py", "_trader_sbox_state"))
    _sbox_init_pins(kernel, module)  # Step 0: no INIT_BASIS/INIT_INTENT without genuine pins.
    try:
        return module.run_init(
            arguments, clock=kernel.NativeClock(), live_role=live_role, basis=basis
        )
    except (OSError, ValueError, RuntimeError):
        raise ImageError("IMAGE sbox init unconfirmed") from None


class SboxPairModule(Protocol):
    def run_pair(
        self,
        arguments: Sequence[str],
        *,
        clock: kernel_types.NativeClock,
        live_role: Callable[[], Mapping[str, object]],
        basis: bytes,
    ) -> int: ...


def _sbox_pair(arguments: Sequence[str]) -> int:
    words = tuple(arguments)
    if any(type(word) is not str for word in words) or not (
        words == ("pair", "list")
        or (
            len(words) == _SAFEBOX_PAIR_DECISION_WORDS
            and words[0] == "pair"
            and words[1] in {"approve", "reject"}
            and _SAFEBOX_PAIR_DISPLAY.fullmatch(words[2]) is not None
        )
    ):
        raise ImageError("IMAGE pair arguments refused")
    kernel = load_kernel()
    live_role = _sbox_live_role(kernel)
    live_role()
    basis = _sbox_program()
    module = cast("SboxPairModule", _image_module(LIB / "safebox_state.py", "_trader_sbox_state"))
    try:
        return module.run_pair(words, clock=kernel.NativeClock(), live_role=live_role, basis=basis)
    except (OSError, ValueError, RuntimeError):
        raise ImageError("IMAGE pair result unconfirmed") from None


def _wrapper(kind: Literal["vault", "ctl", "safebox"], arguments: Sequence[str]) -> int:
    """Run the fixed Root SBOX import/init or the activated receipt-consistent VPS wrapper."""
    if kind == "safebox":
        if tuple(arguments) == ("tls-init",):
            kernel = load_kernel()
            _sbox_live_role(kernel)()
            _sbox_program()
            # Exec the existing wrapper process: no second key-bearing owner,
            # credential read, subprocess or caller-provided budget/path.
            command = (
                "/opt/sbox-bootstrap/venv/bin/python",
                "-I",
                "-B",
                str(LIB / "sbox_tls_control.py"),
            )
            os.execve(command[0], command, _ENV)  # noqa: S606 -- Fixed authenticated IMAGE interpreter/helper.
        if tuple(arguments) == ("approval-key-init",):
            kernel = load_kernel()
            live = _sbox_live_role(kernel)
            role = live()
            owner = _image_module(LIB / "sbox_release.py", "_trader_sbox_release")
            result = owner.approval_key_init(kernel, role)
            sys.stdout.write(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
            return 0
        if arguments and arguments[0] == "pair":
            return _sbox_pair(arguments)
        return _sbox_init(arguments)
    if kind == "vault" and arguments and arguments[0] == "import-legacy":
        if tuple(arguments) != ("import-legacy", "/mnt/oldvault"):
            raise ImageError("IMAGE sbox import command refused")
        return _import_legacy(arguments)
    if kind == "vault" and arguments and arguments[0] == "prepare-sbox-import":
        if tuple(arguments) not in {("prepare-sbox-import",), ("prepare-sbox-import", "status")}:
            raise ImageError("IMAGE source transition arguments refused")
        kernel = load_kernel()
        result = _source_control(
            kernel,
            "sbox-source-status"
            if tuple(arguments) == ("prepare-sbox-import", "status")
            else "sbox-source-prepare",
        )
        sys.stdout.write(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
        return 0 if result["stage"] == "PREPARED" else 78
    # Without an activation, never read PID1 credentials or load the kernel.
    k = load_kernel() if release_declared() else None
    if k is not None:
        _require_live_role(k, "vps")
    release = None if k is None else active_release(k)
    if k is None or release is None:
        sys.stderr.write("verified release declaration unavailable; wrapper held\n")
        return 78
    # Replaces this process; a refusal raises before any key leaves the root.
    execute_wrapper(k, kind, release.path, arguments)
    raise ImageError("IMAGE wrapper exec refused")


def _brain_command(words: tuple[str, ...]) -> None:
    if words == ("--health-brain",):
        kernel = load_kernel()
        _require_live_role(kernel, "brain")
        liveness(kernel, brain=True)
        return
    if words != ("--serve-brain",):
        # Trust-repin requires the actual signed export owner, never a file
        # path, command string, changed key or silently replaced pin.
        raise ImageError("IMAGE brain trust repin unavailable")
    brain_environment(os.environ)
    k = load_kernel()
    try:
        declarations = brain_declarations(k)
    except Exception:  # noqa: BLE001 -- Any unqualified release keeps brain offline, SSH available.
        run_brain_services(k, None)
    else:
        run_brain_services(k, declarations)


class _RolePublicationUnconfirmedError(ImageError):
    """Keep the actual writer lock until this failed closed CLI process exits."""


_ROLE_LIMIT: Final = 1024  # Existing L9 fixed control-frame bound, not a new timeout.
_ROLE_WORDS: Final = 2
_ROLE_DIRECTORY: Final = Path("/run/trader-image-control")
_ROLE_FIELDS: Final = frozenset(
    {
        "format",
        "role",
        "stage",
        "boot_id",
        "namespace",
        "pid",
        "start_ticks",
        "parent_pid",
        "parent_start_ticks",
        "generation",
    }
)


def _role_stat(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink


@contextmanager
def _role_transaction(*, create: bool = False) -> Iterator[int]:
    require_root()
    parent = _ROLE_DIRECTORY.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or parent.st_mode & 0o022:
        raise ImageError("IMAGE role control parent refused")
    if create:
        with suppress(FileExistsError):
            _ROLE_DIRECTORY.mkdir(mode=0o700)
    fd = os.open(_ROLE_DIRECTORY, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    lock = None
    quarantined = False
    try:
        identity = _role_stat(os.fstat(fd))
        if identity != _role_stat(_ROLE_DIRECTORY.lstat()) or (
            identity[3],
            identity[4],
            stat.S_IMODE(identity[2]),
        ) != (0, 0, 0o700):
            raise ImageError("IMAGE role control identity refused")
        flags = os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC | (os.O_CREAT if create else 0)
        lock = os.open("role.lock", flags, 0o600, dir_fd=fd)
        info = os.fstat(lock)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid, info.st_nlink, stat.S_IMODE(info.st_mode))
            != (0, 0, 1, 0o600)
            or _role_stat(info)
            != _role_stat(os.stat("role.lock", dir_fd=fd, follow_symlinks=False))
        ):
            raise ImageError("IMAGE role lock refused")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if identity != _role_stat(os.fstat(fd)) or identity != _role_stat(_ROLE_DIRECTORY.lstat()):
            raise ImageError("IMAGE role control replaced")
        yield fd
        if identity != _role_stat(os.fstat(fd)) or identity != _role_stat(_ROLE_DIRECTORY.lstat()):
            raise ImageError("IMAGE role control replaced")
    except _RolePublicationUnconfirmedError:
        quarantined = True  # No reader may accept a possibly visible unconfirmed LIVE record.
        raise
    finally:
        if lock is not None and not quarantined:
            os.close(lock)
        os.close(fd)


def _role_read(directory: int) -> tuple[dict[str, object], bytes, tuple[int, ...]]:
    fd = os.open("role.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        info = os.fstat(fd)
        identity = _role_stat(info)
        if not stat.S_ISREG(info.st_mode) or (
            info.st_uid,
            info.st_gid,
            info.st_nlink,
            stat.S_IMODE(info.st_mode),
        ) != (0, 0, 1, 0o600):
            raise ImageError("IMAGE role record refused")
        raw = os.read(fd, _ROLE_LIMIT + 1)
        if (
            len(raw) > _ROLE_LIMIT
            or identity != _role_stat(os.fstat(fd))
            or identity != _role_stat(os.stat("role.json", dir_fd=directory, follow_symlinks=False))
        ):
            raise ImageError("IMAGE role record changed")
        return _role_record(raw), raw, identity
    finally:
        os.close(fd)


def _role_record(raw: bytes) -> dict[str, object]:
    record = _object(raw)
    if (
        set(record) != _ROLE_FIELDS
        or record["format"] != "trader.image-role.v1"
        or type(record["role"]) is not str
        or record["role"] not in {"vps", "brain", "sbox"}
        or type(record["stage"]) is not str
        or record["stage"] not in {"PENDING", "LIVE"}
    ):
        raise ImageError("IMAGE role schema refused")
    for name in ("pid", "start_ticks", "parent_pid", "parent_start_ticks"):
        if type(record[name]) is not int or cast("int", record[name]) <= 0:
            raise ImageError("IMAGE role native generation refused")
    if (
        type(record["boot_id"]) is not str
        or re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", record["boot_id"]) is None
        or type(record["namespace"]) is not str
        or re.fullmatch(r"pid:\[[0-9]+\]", record["namespace"]) is None
        or type(record["generation"]) is not str
        or re.fullmatch(r"[0-9a-f]{32}", record["generation"]) is None
    ):
        raise ImageError("IMAGE role generation refused")
    encoded = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    if raw != encoded:
        raise ImageError("IMAGE role encoding refused")
    return record


def _role_write(directory: int, record: dict[str, object]) -> tuple[bytes, tuple[int, ...]]:
    raw = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
    _role_record(raw)
    name = ".role-" + secrets.token_hex(16)
    fd = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o600,
        dir_fd=directory,
    )
    published = False
    identity = _role_stat(os.fstat(fd))
    try:
        view = memoryview(raw)
        while view:
            count = os.write(fd, view)
            if count <= 0:
                raise ImageError("IMAGE role write refused")  # noqa: TRY301 -- Preserve original error while retiring visible publication.
            view = view[count:]
        os.fsync(fd)
        os.replace(name, "role.json", src_dir_fd=directory, dst_dir_fd=directory)
        published = True
        os.fsync(directory)
    except BaseException:
        if published:
            _role_abort(directory, raw, identity)
        raise
    finally:
        os.close(fd)
        with suppress(FileNotFoundError):
            os.unlink(name, dir_fd=directory)
    return raw, identity


def _role_abort(directory: int, expected: bytes, identity: tuple[int, ...]) -> None:
    try:
        _record, raw, observed = _role_read(directory)
        if raw == expected and observed == identity:
            os.unlink("role.json", dir_fd=directory)
            os.fsync(directory)
    except (OSError, ImageError) as error:
        raise _RolePublicationUnconfirmedError("IMAGE role retirement unconfirmed") from error


def _role_owner_live(k: Kernel, record: dict[str, object]) -> bool:
    current = k.image_role_identity(os.getpid())
    if record["boot_id"] != current[0] or record["namespace"] != current[4]:
        return False
    try:
        owner = k.image_role_identity(cast("int", record["pid"]))
    except (FileNotFoundError, ProcessLookupError, k.ImageRoleNotLiveError):
        return False
    if (owner[0], owner[1], owner[2], owner[3], owner[4]) != (
        record["boot_id"],
        record["pid"],
        record["start_ticks"],
        record["parent_pid"],
        record["namespace"],
    ):
        return False
    parent = k.image_role_identity(cast("int", record["parent_pid"]))
    return (parent[0], parent[1], parent[2], parent[4]) == (
        record["boot_id"],
        record["parent_pid"],
        record["parent_start_ticks"],
        record["namespace"],
    )


def _prepare_role(role: str) -> None:
    if type(role) is not str or role not in {"vps", "brain", "sbox"}:
        raise ImageError("IMAGE role refused")
    k = load_kernel()
    if role == "sbox":
        with suppress(OSError, k.SupervisorError):
            k.sbox_mount_observation()  # Still maintenance-only; no private data is created.
    own = k.image_role_identity(os.getpid())
    parent = k.image_role_identity(os.getppid())
    with _role_transaction(create=True) as directory:
        try:
            previous, _raw, _identity = _role_read(directory)
        except FileNotFoundError:
            previous = None
        if previous is not None and _role_owner_live(k, previous):
            raise ImageError("IMAGE role already owned")
        _role_write(
            directory,
            {
                "format": "trader.image-role.v1",
                "role": role,
                "stage": "PENDING",
                "boot_id": own[0],
                "namespace": own[4],
                "pid": own[1],
                "start_ticks": own[2],
                "parent_pid": parent[1],
                "parent_start_ticks": parent[2],
                "generation": secrets.token_hex(16),
            },
        )


@dataclass(frozen=True)
class _RoleLease:
    raw: bytes
    identity: tuple[int, ...]

    def close(self) -> None:
        with _role_transaction() as directory:
            _role_abort(directory, self.raw, self.identity)


def _role_live(role: str) -> _RoleLease:
    k = load_kernel()
    own = k.image_role_identity(os.getpid())
    parent = k.image_role_identity(os.getppid())
    with _role_transaction() as directory:
        record, _raw, _identity = _role_read(directory)
        if (
            record["stage"] != "PENDING"
            or record["role"] != role
            or record["boot_id"] != own[0]
            or record["namespace"] != own[4]
            or (record["parent_pid"], record["parent_start_ticks"]) != (parent[1], parent[2])
        ):
            raise ImageError("IMAGE role preparation differs")
        record.update(stage="LIVE", pid=own[1], start_ticks=own[2])
        raw, identity = _role_write(directory, record)
        try:
            observed, reread, read_identity = _role_read(directory)
            if reread != raw or read_identity != identity or not _role_owner_live(k, observed):
                raise ImageError("IMAGE role publication unconfirmed")  # noqa: TRY301 -- Same transaction must revoke this exact unconfirmed record.
        except BaseException:
            _role_abort(directory, raw, identity)
            raise
        return _RoleLease(raw, identity)


def _require_live_role(k: Kernel, role: str) -> None:
    with _role_transaction() as directory:
        record, _raw, _identity = _role_read(directory)
        if record["stage"] != "LIVE" or record["role"] != role or not _role_owner_live(k, record):
            raise ImageError("IMAGE role unavailable")


def _sbox_health() -> None:
    """Replace this process with the actual trader-sbox-health status reader.

    Called only after the original _require_live_role(k, "sbox") role transaction; the
    reader keeps its literal 30 s freshness contract and never claims READY by itself.
    """
    _regular(SBOX_HEALTH, 0, 0o755, read=False)
    os.execve(SBOX_HEALTH, (str(SBOX_HEALTH),), _ENV)  # noqa: S606 -- Fixed root-owned IMAGE reader.


def _health(k: Kernel, words: tuple[str, ...]) -> int:
    """The vps liveness or SafeBox health under its original live role check."""
    if words == ("--health-sbox",):
        _require_live_role(k, "sbox")
        _sbox_health()
        raise ImageError("IMAGE sbox health exec refused")
    _require_live_role(k, "vps")
    liveness(k)
    return 0


def _sbox_program() -> bytes:  # noqa: C901, PLR0912 -- Whole installed bootstrap source census and native Root ancestry checks.
    """Authenticate the installed bootstrap; return the exact authenticated source.json bytes."""
    root = Path("/opt/sbox-bootstrap")
    for directory in (Path("/opt"), root, root / "venv", root / "venv/bin"):
        info = directory.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or directory.resolve(strict=True) != directory
        ):
            raise ImageError("IMAGE sbox bootstrap ancestry refused")
    _regular(root / "venv/bin/python", 0, 0o555, read=False)
    source = _regular(root / "source.json", 0, 0o444)
    census = _object(source)
    if (
        set(census) != {"format", "files", "source_files", "source_bytes"}
        or census["format"] != "trader.sbox-bootstrap-source.v1"
        or type(census["files"]) is not dict
    ):
        raise ImageError("IMAGE sbox bootstrap census refused")
    files = cast("dict[str, object]", census["files"])
    package = root / "venv/lib/python3.14/site-packages"
    if (
        type(census["source_files"]) is not int
        or census["source_files"] != len(files)
        or type(census["source_bytes"]) is not int
    ):
        raise ImageError("IMAGE sbox bootstrap census refused")
    for directory in (
        root / "venv/lib",
        root / "venv/lib/python3.14",
        package,
        package / "trader_safebox",
    ):
        info = directory.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or directory.resolve(strict=True) != directory
        ):
            raise ImageError("IMAGE sbox bootstrap package ancestry refused")
    total = 0
    expected = set()
    for name, raw in files.items():
        if (
            not name.startswith("trader_safebox/")
            or any(part in {"", ".", ".."} for part in name.split("/"))
            or "\\" in name
            or type(raw) is not dict
        ):
            raise ImageError("IMAGE sbox bootstrap member refused")
        row = cast("dict[str, object]", raw)
        if (
            set(row) != {"sha256", "size"}
            or type(row["sha256"]) is not str
            or type(row["size"]) is not int
        ):
            raise ImageError("IMAGE sbox bootstrap member refused")
        data = _regular(package / name, 0, 0o444)
        if len(data) != row["size"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise ImageError("IMAGE sbox bootstrap bytes refused")
        total += len(data)
        expected.add(name)
    actual: set[str] = set()
    for walk_root, dirs, names in os.walk(package / "trader_safebox", followlinks=False):
        for name in dirs:
            info = (Path(walk_root) / name).lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
                raise ImageError("IMAGE sbox bootstrap directory refused")
        actual.update((Path(walk_root) / name).relative_to(package).as_posix() for name in names)
    if (
        actual != expected
        or total != census["source_bytes"]
        or "trader_safebox/bootstrap.py" not in expected
    ):
        raise ImageError("IMAGE sbox bootstrap census differs")
    return source


def _sbox_metadata(k: Kernel, *, mounted: bool) -> tuple[int, int, int] | None:
    """Root-open the finalized init records for slots 4/5/6, or None (no-binding start).

    Opened by Root BEFORE the child drops to 1010; any refusal keeps the existing UNRESTORED
    maintenance start (no metadata), never a normal start or READY.
    """
    if not mounted:
        return None
    try:
        module = cast(
            "SboxInitModule", _image_module(LIB / "safebox_state.py", "_trader_sbox_state")
        )
        return module.open_init_metadata()
    except (OSError, ValueError, RuntimeError, k.SupervisorError):
        sys.stderr.write("SBOX_INIT_METADATA_REFUSED\n")
        return None


def _serve_sbox() -> int:
    k = load_kernel()
    try:
        mounted = k.sbox_mount_observation()  # Before any key consumption, child or mutable path.
    except (OSError, k.SupervisorError):
        mounted = False
    if not mounted:
        sys.stderr.write("SBOX_UNRESTORED_MOUNT\n")
    _sbox_program()
    run = Path("/run/sbox-local")
    if not run.exists():
        run.mkdir(mode=0o700)
        os.chown(run, 1010, 1010)
    info = run.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode))
        not in {(1010, 1010, 0o700), (1010, 1012, 0o750)}
        or run.resolve(strict=True) != run
    ):
        raise ImageError("IMAGE sbox runtime refused")
    keys = k.take_root_key(3)
    try:
        # The same Root/key owner stays in root-only technical setup until
        # explicit InitOwner/TLS actions and real preflight permit a fresh start.
        release_owner = _image_module(LIB / "sbox_release.py", "_trader_sbox_release")
        activation = release_owner.prepare(k)
        return k.run_sbox_bootstrap(keys, activation=activation)
    finally:
        keys.close()


def main(arguments: Sequence[str]) -> int:  # noqa: C901, PLR0911, PLR0912 -- Fixed native role/control refusal exits and owner retirement.
    # ForceCommand for deploy is intentionally a real refusal, never an arbitrary shell.
    if Path(sys.argv[0]).name == "trader-release":
        sys.stderr.write("release channel integration required\n")
        return 78
    words = tuple(arguments)
    role_lease = None
    try:
        try:
            require_root()
            if len(words) == _ROLE_WORDS and words[0] == "--prepare-role":
                _prepare_role(words[1])
                return 0
            if words in {
                ("--serve-sbox",),
                ("--serve-brain",),
                ("--serve",),
                ("--serve", "--strict-modes-no"),
            }:
                role = (
                    "sbox"
                    if words == ("--serve-sbox",)
                    else "brain"
                    if words == ("--serve-brain",)
                    else "vps"
                )
                if role == "sbox":
                    kernel = load_kernel()
                    with suppress(OSError, kernel.SupervisorError):
                        kernel.sbox_mount_observation()  # No positive effect; maintenance only.
                role_lease = _role_live(role)
            if words == ("--serve-sbox",):
                return _serve_sbox()
            if words in {("--serve-brain",), ("--health-brain",)} or (
                words and words[0] == "--brain-control"
            ):
                _brain_command(words)
                return 0
            if words and words[0] in _WRAPPERS:
                return _wrapper(_WRAPPERS[words[0]], words[1:])
            k = load_kernel()
            if words and words[0] == "--release-job":
                return _release_job(k, words[1:])
            if words in {("--health",), ("--health-sbox",)}:
                return _health(k, words)
            if words == ("--hup",):
                _require_live_role(k, "vps")
                _, ssh_pid = liveness(k)
                os.kill(ssh_pid, signal.SIGHUP)
                return 0
            if words not in {("--serve",), ("--serve", "--strict-modes-no")}:
                raise ImageError("IMAGE arguments refused")  # noqa: TRY301 -- Closed CLI boundary.
            strict = words[-1] == "--strict-modes-no"
            try:
                declared = release_services(k, strict_modes_no=strict)
            except Exception:  # noqa: BLE001 -- Any release refusal; no key is taken yet.
                # A refused release never stops SSH; Core stays HELD with a distinct state.
                run_services(
                    k, None, strict_modes_no=strict, held=_HELD_REFUSED, release_channel=True
                )
            else:
                run_services(k, declared, strict_modes_no=strict, release_channel=True)
        except Exception:  # noqa: BLE001 -- Never echo native errors, argv, child output or keys.
            sys.stderr.write("IMAGE operation refused\n")
            return 78
        else:
            return 0
        finally:
            if role_lease is not None:
                try:
                    role_lease.close()
                except (OSError, ImageError):
                    raise ImageError("IMAGE role retirement unconfirmed") from None

    except ImageError:
        sys.stderr.write("IMAGE role retirement unconfirmed\n")
        return 78


_RELEASE_PAIR: Final = 2
_RELEASE_JOB_WORDS: Final = 4
_RELEASE_CONTEXT: Final = Path("/opt/trader/context-manifest.json")
_RELEASE_PYTHON: Final = Path("/usr/local/bin/python3")
_RELEASE_NATIVE_LIMIT: Final = 128 * 1024 * 1024
_RELEASE_WIRE_LIMIT: Final = 256 * 1024
_RELEASE_EXCHANGE_NS: Final = 5 * NS
_RELEASE_CONTEXT_KEYS: Final = frozenset(
    {"format", "image", "target", "source", "lock_sha256", "files"}
)


def _release_bytes(path: Path, maximum: int, *, mode: int | None = None) -> bytes:
    for directory in (*reversed(path.parent.parents), path.parent):
        info = directory.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or directory.resolve(strict=True) != directory
        ):
            raise ImageError("IMAGE release file ancestry refused")
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    primary: BaseException | None = None
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != 0
            or before.st_nlink != 1
            or before.st_mode & 0o022
            or before.st_size > maximum
            or (mode is not None and stat.S_IMODE(before.st_mode) != mode)
            or path.lstat() != before
        ):
            raise ImageError("IMAGE release file refused")  # noqa: TRY301 -- Preserve the primary through independent owned cleanup.
        data = bytearray()
        while len(data) <= maximum:
            piece = os.read(descriptor, min(65536, maximum + 1 - len(data)))
            if not piece:
                break
            data.extend(piece)
        if len(data) > maximum or os.fstat(descriptor) != before or path.lstat() != before:
            raise ImageError("IMAGE release file changed")  # noqa: TRY301 -- Preserve the primary through independent owned cleanup.
        return bytes(data)
    except BaseException as failure:
        primary = failure
        raise
    finally:
        try:
            os.close(descriptor)
        except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
            if primary is None:
                primary = failure
            elif primary is not failure:
                primary.add_note("IMAGE secondary cleanup failure: release file")
            vars(primary)["release_cleanup_errors"] = (("release file", descriptor, failure),)
            raise primary from None


def _release_image_identity(extra_files: tuple[str, ...] = ()) -> dict[str, object]:
    require_root()
    document = _object(_release_bytes(_RELEASE_CONTEXT, MAX_ENV, mode=0o444))
    if (
        set(document) != _RELEASE_CONTEXT_KEYS
        or document["format"] != "trader.image-context.v1"
        or document["image"] != {"version": "0.2.1"}
        or document["target"] != {"python": "cp314", "platform": "manylinux_2_41_aarch64"}
        or sys.platform != "linux"
        or sys.implementation.cache_tag != "cpython-314"
        or os.uname().machine != "aarch64"
        or os.confstr("CS_GNU_LIBC_VERSION") != "glibc 2.41"
    ):
        raise ImageError("IMAGE native release target refused")
    pins = document["files"]
    if type(pins) is not dict:
        raise ImageError("IMAGE release source pins refused")
    namespace = Path("/usr/local/lib/python3.14/site-packages/deploy/router")
    for name in (
        "supervisor.py",
        "supervisor_image.py",
        "trader_release.py",
        "release_manifest.py",
        *extra_files,
    ):
        record = pins.get(name)
        if type(record) is not dict or set(record) != {"sha256", "size"}:
            raise ImageError("IMAGE release source pin absent")
        mode = 0o555 if name == "brain_account_homes.py" else 0o644
        content = _release_bytes(LIB / name, MAX_ENV, mode=mode)
        if record != {"sha256": hashlib.sha256(content).hexdigest(), "size": len(content)}:
            raise ImageError("IMAGE release source pin differs")
        if (
            name in {"trader_release.py", "release_manifest.py"}
            and _release_bytes(namespace / name, MAX_ENV, mode=0o644) != content
        ):
            raise ImageError("IMAGE isolated release module differs")
    resolved = _RELEASE_PYTHON.resolve(strict=True)
    if resolved.parent != _RELEASE_PYTHON.parent:
        raise ImageError("IMAGE release interpreter path refused")
    interpreter = _release_bytes(resolved, _RELEASE_NATIVE_LIMIT)
    return {
        "image": "0.2.1",
        "target": document["target"],
        "python_sha256": hashlib.sha256(interpreter).hexdigest(),
    }


def _release_live_reply(payload: bytes, request_id: str) -> tuple[bool | None, int | None]:
    value = _object(payload)
    if (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        != payload
    ):
        raise ImageError("IMAGE LIVE noncanonical response refused")
    if type(value.get("v")) is not int or value["v"] != 1 or value.get("request_id") != request_id:
        raise ImageError("IMAGE LIVE correlation refused")
    if value.get("verb") == "refused":
        if (
            set(value) != {"v", "request_id", "verb", "code"}
            or type(value["code"]) is not str
            or value["code"]
            not in {
                "BAD_REQUEST",
                "PEER_REFUSED",
                "UNAVAILABLE",
                "LIMIT",
                "EDIT_ON_SAFE_BOX_PAGE",
                "CONDITION_HOLDS",
                "AUDIT_FAILED",
                "REFUSED",
            }
        ):
            raise ImageError("IMAGE LIVE refusal refused")
        return None, None
    if (
        set(value) != {"v", "request_id", "verb", "as_of_utc_ns", "rows"}
        or value["verb"] != "live.status"
    ):
        raise ImageError("IMAGE LIVE schema refused")
    stamp = value["as_of_utc_ns"]
    rows = value["rows"]
    if type(stamp) is not int or not 0 <= stamp < 2**63 or type(rows) is not list or len(rows) != 1:
        raise ImageError("IMAGE LIVE metadata refused")
    row = rows[0]
    names = ("live_authorized", "stop_live_this_process", "emergency_this_process")
    if type(row) is not list or len(row) != len(names):
        raise ImageError("IMAGE LIVE authority unavailable")
    flags: list[bool] = []
    for pair, name in zip(row, names, strict=True):
        if (
            type(pair) is not list
            or len(pair) != _RELEASE_PAIR
            or pair[0] != name
            or type(pair[1]) is not bool
        ):
            raise ImageError("IMAGE LIVE flags refused")
        flags.append(pair[1])
    return flags[0], stamp


@dataclass(slots=True)
class _ReleaseCoreBudget:
    previous: int
    deadline: int

    def remaining(self, k: Kernel) -> float:
        now = k.NativeClock.mono_ns()
        if type(now) is not int or now < self.previous or now >= self.deadline:
            raise ImageError("IMAGE LIVE deadline refused")
        self.previous = now
        return (self.deadline - now) / NS


def _release_core_budget(k: Kernel) -> _ReleaseCoreBudget:
    require_root()
    started = k.NativeClock.mono_ns()
    if type(started) is not int or started < 0:
        raise ImageError("IMAGE Core clock unavailable")
    return _ReleaseCoreBudget(started, started + _RELEASE_EXCHANGE_NS)


@dataclass(frozen=True, slots=True)
class _ReleaseSchemaFact:
    database_name: str
    version: int
    migration_name: str
    checksum: str
    schema_sha256: str
    observed_utc_ns: int


@dataclass(frozen=True, slots=True)
class _ReleaseCoreRead:
    live: bool | None
    schemas: tuple[_ReleaseSchemaFact, ...] | None
    identity: tuple[int, tuple[int, int, int, int], os.stat_result]


def _release_schemas_reply(
    payload: bytes, request_id: str
) -> tuple[tuple[_ReleaseSchemaFact, ...] | None, int | None]:
    """Decode the retained Root-only release.schemas full SchemaFact row ABI."""
    value = _object(payload)
    if type(value.get("v")) is not int or value["v"] != 1 or value.get("request_id") != request_id:
        raise ImageError("IMAGE SCHEMA correlation refused")
    if value.get("verb") == "refused":
        if (
            set(value) != {"v", "request_id", "verb", "code"}
            or type(value["code"]) is not str
            or value["code"]
            not in {
                "BAD_REQUEST",
                "PEER_REFUSED",
                "UNAVAILABLE",
                "LIMIT",
                "EDIT_ON_SAFE_BOX_PAGE",
                "CONDITION_HOLDS",
                "AUDIT_FAILED",
                "REFUSED",
            }
        ):
            raise ImageError("IMAGE SCHEMA refusal refused")
        return None, None
    if (
        set(value) != {"v", "request_id", "verb", "as_of_utc_ns", "rows"}
        or value["verb"] != "release.schemas"
    ):
        raise ImageError("IMAGE SCHEMA reply refused")
    stamp, rows = value["as_of_utc_ns"], value["rows"]
    databases = ("core.db", "market.db")
    if (
        type(stamp) is not int
        or not 0 <= stamp < 2**63
        or type(rows) is not list
        or len(rows) != len(databases)
    ):
        raise ImageError("IMAGE SCHEMA metadata refused")
    names = (
        "database_name",
        "version",
        "migration_name",
        "checksum",
        "schema_sha256",
        "observed_utc_ns",
    )
    result: list[_ReleaseSchemaFact] = []
    for row, database_name in zip(rows, databases, strict=True):
        if type(row) is not list or len(row) != len(names):
            raise ImageError("IMAGE SCHEMA fields refused")
        values: list[object] = []
        for pair, name in zip(row, names, strict=True):
            if type(pair) is not list or len(pair) != _RELEASE_PAIR or pair[0] != name:
                raise ImageError("IMAGE SCHEMA field order refused")
            values.append(pair[1])
        database, version, migration_name, checksum, schema_sha256, observed = values
        if (
            database != database_name
            or type(version) is not int
            or not 1 <= version <= 2**31 - 1
            or type(migration_name) is not str
            or not migration_name.startswith(f"{version:04d}_")
            or re.fullmatch(r"[0-9]{4}_[a-z][a-z0-9_]*\.sql", migration_name) is None
            or type(checksum) is not str
            or _RELEASE_DIGEST.fullmatch(checksum) is None
            or type(schema_sha256) is not str
            or _RELEASE_DIGEST.fullmatch(schema_sha256) is None
            or type(observed) is not int
            or not 0 <= observed <= stamp
        ):
            raise ImageError("IMAGE SCHEMA values refused")
        result.append(
            _ReleaseSchemaFact(
                database_name, version, migration_name, checksum, schema_sha256, observed
            )
        )
    return tuple(result), stamp


def _release_core_read(  # noqa: C901, PLR0912, PLR0915 -- One native Core peer/frame/EOF/cleanup lifetime.
    k: Kernel, verb: Literal["live.status", "release.schemas"], budget: _ReleaseCoreBudget
) -> _ReleaseCoreRead:
    """One fixed original Core read; no Store, config, vault or authority is opened."""
    require_root()
    parent: kernel_types.SafeDirectory | None = None
    connection: socket.socket | None = None
    view: kernel_types._ProcCensus | None = None
    pidfd = -1
    primary: BaseException | None = None
    result: _ReleaseCoreRead | None = None
    started_wall = k.NativeClock.wall_ns()

    def remaining() -> float:
        return budget.remaining(k)

    def read(size: int) -> bytes:
        if connection is None:
            raise ImageError("IMAGE LIVE connection unavailable")
        data = bytearray()
        while len(data) < size:
            connection.settimeout(remaining())
            piece = connection.recv(size - len(data))
            if not piece:
                raise ImageError("IMAGE LIVE incomplete response")
            data.extend(piece)
        return bytes(data)

    try:
        parent = k.SafeDirectory(CORE_RUN, CORE_UID)
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        endpoint = CORE_RUN / "core.sock"
        before = endpoint.lstat()
        if not stat.S_ISSOCK(before.st_mode) or before.st_uid != CORE_UID:
            raise ImageError("IMAGE LIVE endpoint refused")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
        connection.settimeout(remaining())
        connection.connect(str(endpoint))
        pid, uid, _gid = struct.unpack(
            "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        if pid <= 0 or uid != CORE_UID:
            raise ImageError("IMAGE LIVE native peer refused")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
        pidfd = k._owned_pidfd(pid)  # noqa: SLF001 -- Fixed original native peer/owned handle.
        view = k._ProcCensus()  # noqa: SLF001 -- Original fixed proc metadata reader.
        birth, uids = k._source_process(view, pid)  # noqa: SLF001
        if uids != (CORE_UID,) * 4:
            raise ImageError("IMAGE LIVE native generation refused")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
        parent.check()
        if endpoint.lstat() != before:
            raise ImageError("IMAGE LIVE endpoint changed")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
        request_id = "release-" + secrets.token_hex(16)
        body = json.dumps(
            {"v": 1, "request_id": request_id, "verb": verb},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
        connection.settimeout(remaining())
        connection.sendall(len(body).to_bytes(4, "big") + body)
        size = int.from_bytes(read(4), "big")
        if not 0 < size <= _RELEASE_WIRE_LIMIT:
            raise ImageError("IMAGE LIVE frame limit refused")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
        payload = read(size)
        connection.settimeout(remaining())
        if connection.recv(1):
            raise ImageError("IMAGE LIVE trailing response refused")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
        after, uids = k._source_process(view, pid)  # noqa: SLF001
        if after != birth or uids != (CORE_UID,) * 4 or select.select([pidfd], [], [], 0)[0]:
            raise ImageError("IMAGE LIVE peer lifetime changed")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
        parent.check()
        if endpoint.lstat() != before:
            raise ImageError("IMAGE LIVE endpoint changed")  # noqa: TRY301 -- Retain this first failure through independent native cleanup.
        live: bool | None = None
        schemas: tuple[_ReleaseSchemaFact, ...] | None = None
        if verb == "live.status":
            live, stamp = _release_live_reply(payload, request_id)
        else:
            schemas, stamp = _release_schemas_reply(payload, request_id)
        if stamp is not None and not started_wall <= stamp <= k.NativeClock.wall_ns():
            raise ImageError("IMAGE LIVE stale response refused")  # noqa: TRY301 -- Preserve native validation primary through independent owned cleanup.
        if schemas is not None and (
            stamp is None
            or any(not started_wall <= fact.observed_utc_ns <= stamp for fact in schemas)
        ):
            raise ImageError("IMAGE SCHEMA stale observation refused")  # noqa: TRY301 -- Preserve native validation primary through independent owned cleanup.
        result = _ReleaseCoreRead(live, schemas, (pid, birth, before))

    except BaseException as failure:  # noqa: BLE001 -- Preserve first failure through independent cleanup.
        primary = failure
    finally:
        cleanup_errors: list[tuple[str, BaseException]] = []
        for label, resource in (
            ("LIVE socket", connection),
            ("LIVE parent", parent),
            ("LIVE proc view", view),
        ):
            if resource is None:
                continue
            try:
                resource.close()
            except BaseException as failure:  # noqa: BLE001 -- Preserve first failure through independent cleanup.
                cleanup_errors.append((label, failure))
                if primary is None:
                    primary = failure
                elif primary is not failure:
                    primary.add_note("IMAGE secondary cleanup failure: " + label)
        if pidfd >= 0:
            try:
                os.close(pidfd)
            except BaseException as failure:  # noqa: BLE001 -- Preserve first failure through independent cleanup.
                cleanup_errors.append(("LIVE pidfd", failure))
                if primary is None:
                    primary = failure
                elif primary is not failure:
                    primary.add_note("IMAGE secondary cleanup failure: LIVE pidfd")
        if primary is not None and cleanup_errors:
            vars(primary)["release_cleanup_errors"] = tuple(cleanup_errors)
    if primary is not None:
        raise primary
    remaining()  # Cleanup is inside the original ONE deadline; no fresh budget on success.
    if result is None:
        raise ImageError("IMAGE Core observation unavailable")
    return result


def _release_live(k: Kernel) -> bool | None:
    """Read the current original authority; preserve the existing public helper API."""
    return _release_core_read(k, "live.status", _release_core_budget(k)).live


def _release_metadata(k: Kernel) -> tuple[bool | None, tuple[tuple[str, int], ...] | None]:
    """One deadline and one actual Core lifetime for both metadata reads and cleanup."""
    budget = _release_core_budget(k)
    schema = _release_core_read(k, "release.schemas", budget)
    if schema.schemas is None:
        return None, None
    authority = _release_core_read(k, "live.status", budget)
    if authority.identity != schema.identity:
        raise ImageError("IMAGE Core metadata lifetime changed")
    budget.remaining(k)
    return authority.live, tuple((fact.database_name, fact.version) for fact in schema.schemas)


class _ReleaseCliInstaller(Protocol):
    CliInstallError: type[ValueError]
    REFUSALS: frozenset[str]

    def install_from_intake(self, provider: str, version: str) -> dict[str, object]: ...


def _release_cli_job(provider: str, version: str) -> int:
    """Original owned Root child invokes only the actual IMAGE-approved intake installer."""
    require_root()
    _release_image_identity(
        (
            "brain_cli_install.py",
            "brain_root_policy.py",
            "brain_spawn_helper.py",
            "brain_account_homes.py",
        )
    )
    installer = cast(
        "_ReleaseCliInstaller",
        _image_module(LIB / "brain_cli_install.py", "_release_cli_installer"),
    )
    try:
        answer = installer.install_from_intake(provider, version)
    except installer.CliInstallError as failure:
        reason = str(failure)
        if reason not in installer.REFUSALS:
            raise ImageError("IMAGE CLI refusal unavailable") from None
        answer = {
            "provider": provider,
            "version": version,
            "status": "CLI_INSTALL_REFUSED",
            "reason": reason,
            "cleanup_debt": bool(
                getattr(failure, "residue", ()) or getattr(failure, "__notes__", ())
            ),
        }
        exit_code = 78
    else:
        exit_code = 0
    sys.stdout.write(json.dumps(answer, separators=(",", ":"), sort_keys=True) + "\n")
    sys.stdout.flush()
    return exit_code


def _release_job(k: Kernel, words: tuple[str, ...]) -> int:  # noqa: C901, PLR0912, PLR0915 -- One original Root-to-Core same-birth exec boundary.
    """One fixed IMAGE child, then exec Core in that SAME owned birth/group for selfcheck."""
    require_root()
    if len(words) != _RELEASE_JOB_WORDS:
        raise ImageError("IMAGE release arguments refused")
    operation, name, digest, request_id = words
    if operation == "cli-install":
        if (
            name != "claude_cli"
            or re.fullmatch(r"[0-9][A-Za-z0-9.!+_]{0,99}", digest) is None
            or re.fullmatch(r"[0-9a-f]{32}", request_id) is None
        ):
            raise ImageError("IMAGE CLI arguments refused")
        return _release_cli_job(name, digest)
    if (
        operation not in {"observe", "selfcheck"}
        or _RELEASE_DIGEST.fullmatch(digest) is None
        or re.fullmatch(r"[0-9a-f]{32}", request_id) is None
        or re.fullmatch(r"(?:stage-[0-9a-f]{32}|[0-9][A-Za-z0-9.!+_]{0,99})", name) is None
    ):
        raise ImageError("IMAGE release arguments refused")
    identity = _release_image_identity()
    # Imports only the actual root-owned namespace copies just matched to IMAGE context bytes.
    from deploy.router import release_manifest as manifest_format  # noqa: PLC0415
    from deploy.router import trader_release as native_release  # noqa: PLC0415

    root = native_release.Directory(RELEASES, DEPLOY_UID, CORESOCK_GID)
    candidate = None
    primary: BaseException | None = None
    try:
        candidate = root.child(name)
        bundle = candidate.read("bundle.tar", manifest_format.MAX_BUNDLE)
        if manifest_format.digest(bundle) != digest:
            raise ImageError("IMAGE release bundle binding refused")  # noqa: TRY301 -- Preserve the primary through independent owned cleanup.
        manifest_format.validate_bundle(bundle)
        files, _ = manifest_format._tar_files(bundle)  # noqa: SLF001 -- Original accepted parser.
        if candidate.read("manifest.json", manifest_format.MAX_MANIFEST) != files["manifest.json"]:
            raise ImageError("IMAGE release manifest binding refused")  # noqa: TRY301 -- Preserve the primary through independent owned cleanup.
        if operation == "observe":
            try:
                live, schemas = _release_metadata(k)
            except (OSError, ValueError):
                live, schemas = None, None
            complete = schemas is not None and type(live) is bool
            answer = {
                "bundle_sha256": digest,
                **identity,
                "live_authorized": live,
                "schemas": dict(schemas) if complete and schemas is not None else None,
                "reason": "NATIVE_FACTS_OBSERVED"
                if complete
                else (
                    "SCHEMA_EXPORTS_UNAVAILABLE"
                    if schemas is None
                    else "ROOT_OBSERVATION_UNAVAILABLE"
                ),
            }
            sys.stdout.write(json.dumps(answer, separators=(",", ":"), sort_keys=True) + "\n")
            sys.stdout.flush()
            return 0
        try:
            live = _release_live(k)
        except (OSError, ValueError):
            live = None
        if live is not False:
            raise ImageError("IMAGE release LIVE posture unavailable")  # noqa: TRY301 -- Preserve the primary through independent owned cleanup.
        executable, executable_identity = _release_candidate_executable(k, candidate)
        if executable != identity["python_sha256"]:
            raise ImageError("IMAGE release interpreter differs")  # noqa: TRY301 -- Preserve the primary through independent owned cleanup.
        argv = k._release_selfcheck_argv(name)  # noqa: SLF001 -- Fixed original L8 argv only.
        prepared = {
            "event": "root.selfcheck.prepared",
            "bundle_sha256": digest,
            "argv_sha256": native_release.argv_hash(argv),
            "executable_sha256": executable,
            "executable_identity": executable_identity,
        }
        candidate.check()
        root.check()
    except BaseException as failure:
        primary = failure
        raise
    finally:
        errors: list[tuple[str, int, BaseException]] = []
        for label, directory in (("candidate directory", candidate), ("releases directory", root)):
            if directory is None:
                continue
            descriptor = directory.fd
            try:
                directory.close()
            except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                # Its original close may have retired the FD before raising: never retry it.
                directory.fd = -1
                errors.append((label, descriptor, failure))
                if primary is None:
                    primary = failure
                elif primary is not failure:
                    primary.add_note("IMAGE secondary cleanup failure: " + label)
        if errors:
            if primary is None:
                primary = ImageError("IMAGE cleanup unconfirmed")
            vars(primary)["release_cleanup_errors"] = tuple(errors)
            raise primary
    spec = k.ServiceSpec("core", argv, RELEASES / name, core_groups())
    # Original _child_exec closed fd3 before IMAGE exec; do not accept or deliver a new one.
    try:
        fcntl.fcntl(FD3, fcntl.F_GETFD)
    except OSError as failure:
        if failure.errno != errno.EBADF:
            raise
    else:
        raise ImageError("IMAGE release key descriptor refused")
    sys.stdout.write(json.dumps(prepared, separators=(",", ":"), sort_keys=True) + "\n")
    sys.stdout.flush()
    os.execve(spec.command()[0], spec.command(), spec.environment())  # noqa: S606 -- Same owned PID/group; fixed Core1001 command.
    raise ImageError("IMAGE release exec returned")


def _release_candidate_executable(  # noqa: PLR0915, C901, PLR0912 -- Finite original source and owned resource lifecycle.
    k: Kernel, candidate: native_release_types.Directory
) -> tuple[str, tuple[int, ...]]:
    opened: list[native_release_types.Directory] = []
    current = candidate
    descriptor = -1
    primary: BaseException | None = None
    try:
        for name in ("venv", "bin"):
            info = os.stat(name, dir_fd=current.fd, follow_symlinks=False)
            current = current.child(name, group=info.st_gid)
            opened.append(current)
        descriptor = os.open(
            "python", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=current.fd
        )
        before = os.fstat(descriptor)
        expected = k._release_file_identity(before)  # noqa: SLF001 -- Shared exact original native file identity grammar.
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != DEPLOY_UID
            or before.st_nlink != 1
            or before.st_mode & 0o022
            or not before.st_mode & stat.S_IXUSR
            or before.st_size > _RELEASE_NATIVE_LIMIT
        ):
            raise ImageError("IMAGE candidate interpreter refused")  # noqa: TRY301 -- Preserve the primary through independent owned cleanup.
        content = bytearray()
        while len(content) <= _RELEASE_NATIVE_LIMIT:
            piece = os.read(descriptor, min(65536, _RELEASE_NATIVE_LIMIT + 1 - len(content)))
            if not piece:
                break
            content.extend(piece)
        current.check()
        candidate.check()
        if (
            len(content) > _RELEASE_NATIVE_LIMIT
            or k._release_file_identity(os.fstat(descriptor)) != expected  # noqa: SLF001
            or k._release_file_identity(os.stat("python", dir_fd=current.fd, follow_symlinks=False))  # noqa: SLF001 -- Original fixed native file identity, no donor.
            != expected
        ):
            raise ImageError("IMAGE candidate interpreter changed")  # noqa: TRY301 -- Preserve the primary through independent owned cleanup.
        return hashlib.sha256(content).hexdigest(), expected
    except BaseException as failure:
        primary = failure
        raise
    finally:
        errors: list[tuple[str, int, BaseException]] = []
        if descriptor >= 0:
            owned, descriptor = descriptor, -1
            try:
                os.close(owned)
            except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                errors.append(("candidate executable", owned, failure))
                if primary is None:
                    primary = failure
                elif primary is not failure:
                    primary.add_note("IMAGE secondary cleanup failure: candidate executable")
        for directory in reversed(opened):
            owned = directory.fd
            try:
                directory.close()
            except BaseException as failure:  # noqa: BLE001 -- Preserve the primary through independent owned cleanup.
                directory.fd = -1
                errors.append(("interpreter directory", owned, failure))
                if primary is None:
                    primary = failure
                elif primary is not failure:
                    primary.add_note("IMAGE secondary cleanup failure: interpreter directory")
        if errors:
            if primary is None:
                primary = ImageError("IMAGE cleanup unconfirmed")
            vars(primary)["release_cleanup_errors"] = tuple(errors)
            raise primary


_RUNTIME_POLICY: Final = _runtime_policy_module()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
