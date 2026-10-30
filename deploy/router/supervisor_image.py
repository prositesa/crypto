#!/usr/local/bin/python3 -I
# Standalone IMAGE source; Docker COPY supplies executable mode for ForceCommand.
"""L9 IMAGE composition for the frozen stdlib supervisor, never a release authority.

Without an activated L10 release (``/data/releases/current``) the image runs
supervised SSH with Core/portal HELD. With one, Core is declared from that
release only after its installed receipt (INSTALLED/VERIFIED, manifest digest,
version) is consistent, and the watchdog polls at the release's own registry
heartbeat interval, read exactly as Core reads it. The selector checks
consistency of deploy-written records; it does not authenticate the producer,
activate a release or grant authority. Portal is never declared here: no portal
listener exists. No new manifest/environment knob is invented.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import signal
import socket
import stat
import subprocess
import sys
import tempfile
from contextlib import suppress
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from types import ModuleType

    from deploy.router import supervisor as kernel_types

LIB: Final = Path("/usr/local/lib/trader-vps")
KERNEL: Final = LIB / "supervisor.py"
KERNEL_SHA: Final = "788a29f54ee945d3e8327df116557dd1b169d9e47d2f1885bd999cd52ed6dd04"
RUN: Final = Path("/run/trader-vps")
CORE_RUN: Final = Path("/run/trader-core")
STATE: Final = Path("/data/state")
LOGS: Final = Path("/data/logs")
PORTAL: Final = Path("/data/portal")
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
_BRAIN_HELD: Final = "HELD_SIGNED_SAFEBOX_RELEASE_UNAVAILABLE"
_HELD: Final = "HELD_RELEASE_DECLARATION_UNAVAILABLE"
_HELD_REFUSED: Final = "HELD_RELEASE_DECLARATION_REFUSED"
_WRAPPERS: Final[dict[str, Literal["vault", "ctl"]]] = {
    "--wrapper-vault": "vault",
    "--wrapper-ctl": "ctl",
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
            or not 0 <= wait_status <= 0xFFFF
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


class Kernel(Protocol):
    ServiceSpec: type[kernel_types.ServiceSpec]
    Supervisor: type[kernel_types.Supervisor]
    SafeDirectory: type[kernel_types.SafeDirectory]
    KeyPayload: type[kernel_types.KeyPayload]
    LogSink: type[kernel_types.LogSink]
    NativeClock: type[kernel_types.NativeClock]
    take_root_key: Callable[[int], kernel_types.KeyPayload]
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
    load_verified_release: Callable[[], VerifiedBrainIdentity]


class InstalledPolicy(Protocol):
    def installed_providers(self) -> tuple[str, ...]: ...


class PolicyClass(Protocol):
    def from_paths(self, release: Path) -> InstalledPolicy: ...


class BrainPolicyModule(Protocol):
    RootPolicy: PolicyClass


class TransportSettings(Protocol):
    helper_cleanup_timeout_ms: int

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
    result = subprocess.run(  # noqa: S603 -- Fixed local openssl through declared uid/cap drop.
        spec.command(),
        cwd=directory,
        env=spec.environment(),
        capture_output=True,
        timeout=30,
        check=False,
        umask=0o077,
    )
    if result.returncode:
        raise ImageError("IMAGE TLS command refused")
    return result.stdout


def ensure_tls(k: Kernel) -> str:
    """Generate one local P256 pair atomically; never log a key or command error output."""
    target = PORTAL / "tls"
    root = k.SafeDirectory(PORTAL, PORTAL_UID)
    temporary: Path | None = None
    try:
        if target.is_symlink():
            raise ImageError("IMAGE TLS directory refused")
        if not target.exists():
            temporary = Path(tempfile.mkdtemp(prefix=".tls-new-", dir=PORTAL))
            os.chown(temporary, PORTAL_UID, PORTAL_UID)
            temporary.chmod(0o700)
            _portal_command(
                k,
                (
                    "/usr/bin/openssl",
                    "req",
                    "-x509",
                    "-newkey",
                    "ec",
                    "-pkeyopt",
                    "ec_paramgen_curve:P-256",
                    "-nodes",
                    "-days",
                    "3650",
                    "-subj",
                    "/CN=trader-vps",
                    "-addext",
                    "subjectAltName=IP:172.31.0.2",
                    "-keyout",
                    str(temporary / "key.pem"),
                    "-out",
                    str(temporary / "cert.pem"),
                ),
                temporary,
            )
            _regular(temporary / "key.pem", PORTAL_UID, 0o600, read=False)
            _regular(temporary / "cert.pem", PORTAL_UID, 0o600, read=False)
            root.check()
            Path(temporary).rename(target)
            temporary = None
            os.fsync(root.fd)
        pair = k.SafeDirectory(target, PORTAL_UID)
        try:
            pair.check()
            _regular(target / "key.pem", PORTAL_UID, 0o600, read=False)
            _regular(target / "cert.pem", PORTAL_UID, 0o600, read=False)
        finally:
            pair.close()
        fingerprint = (
            _portal_command(
                k,
                (
                    "/usr/bin/openssl",
                    "x509",
                    "-in",
                    str(target / "cert.pem"),
                    "-noout",
                    "-fingerprint",
                    "-sha256",
                ),
                target,
            )
            .decode("ascii")
            .strip()
        )
        matched = _FINGERPRINT.fullmatch(fingerprint)
        if matched is None:
            raise ImageError("IMAGE TLS fingerprint refused")
        return matched[1].upper()
    finally:
        if temporary is not None:
            for name in ("key.pem", "cert.pem"):
                with suppress(FileNotFoundError):
                    (temporary / name).unlink()
            temporary.rmdir()
        root.close()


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


def brain_declarations(k: Kernel) -> Services:
    brain_mounts()
    safe_box = verified_brain_release()
    program = active_release(k)
    if program is None:
        raise ImageError("IMAGE brain program release unavailable")
    module = cast("BrainPolicyModule", _image_module(BRAIN_POLICY, "_brain_root_policy"))
    providers = module.RootPolicy.from_paths(safe_box.path).installed_providers()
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
        specs: tuple[kernel_types.ServiceSpec, ...] = (
            k.ServiceSpec("sshd", _brain_ssh_argv(), Path("/")),
        )
        build = 0
        helper_cleanup_timeout_ms = None
        if declarations is not None:
            specs, build = declarations.specs, declarations.built_utc_ns
            if (
                specs[0].name != "sshd"
                or specs[0].argv != _brain_ssh_argv()
                or declarations.watchdog_poll_s is not None
                or any(spec.name in {"core", "portal"} for spec in specs)
            ):
                raise ImageError("IMAGE brain services refused")
            if (
                sum(spec.name == "attestd" for spec in specs) != 1
                or sum(spec.name == "brain-helper" for spec in specs) != 1
            ):
                raise ImageError("IMAGE attestd declaration required")
            # Missing/unsafe protected inputs keep the exact SSH-only brain role.
            # No default budget, helper or consumer is admitted by this fallback.
            try:
                specs, listener, listener_identity, helper_cleanup_timeout_ms = _brain_transport(
                    specs
                )
            except (OSError, ImageError, _RUNTIME_POLICY.RuntimePolicyError):
                specs = (k.ServiceSpec("sshd", _brain_ssh_argv(), Path("/")),)
                build = 0
                sys.stdout.write('{"event":"image","state":"' + _BRAIN_HELD + '"}\n')
                sys.stdout.flush()
        else:
            sys.stdout.write('{"event":"image","state":"' + _BRAIN_HELD + '"}\n')
            sys.stdout.flush()
        _, _, ticks = _proc(os.getpid())
        run.write("supervisor.pid", json.dumps({"pid": os.getpid(), "start_ticks": ticks}).encode())
        instance = k.Supervisor(
            specs,
            clock=k.NativeClock(),
            keys=keys,
            run=run,
            logs=k.LogSink(logs, keys, sys.stdout),
            state=state,
            heartbeat=None,
            build_utc_ns=build,
            watchdog_poll_s=None,
            helper_cleanup_timeout_ms=helper_cleanup_timeout_ms,
        )
        instance.listen(SUPCTL_GID)
        instance.serve()
    finally:
        try:
            if instance is not None:
                instance.close()
        finally:
            keys.close()
            if listener is not None:
                listener.close()
                with suppress(FileNotFoundError):
                    held = ATTESTD_SOCKET.lstat()
                    if (held.st_dev, held.st_ino) == listener_identity:
                        ATTESTD_SOCKET.unlink()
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


def release_services(k: Kernel, *, strict_modes_no: bool) -> Services | None:
    """SSH plus Core from the selected release; None (HELD) without an activation."""
    release = active_release(k)
    if release is None:
        return None
    return Services(
        (
            k.ServiceSpec("sshd", _ssh_argv(strict_modes_no=strict_modes_no), Path("/")),
            k.core_service(release.path, BOOTSTRAP, core_groups()),
        ),
        release.built_utc_ns,
        watchdog_poll(k, release),
    )


def run_services(
    k: Kernel,
    declarations: Services | None,
    *,
    strict_modes_no: bool,
    held: str = _HELD,
) -> None:
    require_root()
    if held not in {_HELD, _HELD_REFUSED}:
        raise ImageError("IMAGE held state refused")
    keys = k.take_root_key(FD3)
    handles: list[kernel_types.SafeDirectory] = []
    instance: kernel_types.Supervisor | None = None
    try:
        for path, uid in ((RUN, 0), (LOGS, 0), (STATE, CORE_UID), (CORE_RUN, CORE_UID)):
            handles.append(k.SafeDirectory(path, uid))
        run, logs, state, heartbeat = handles
        argv = _ssh_argv(strict_modes_no=strict_modes_no)
        specs: tuple[kernel_types.ServiceSpec, ...] = (k.ServiceSpec("sshd", argv, Path("/")),)
        build, poll = (0, None)
        if declarations is not None:
            specs, build, poll = (
                declarations.specs,
                declarations.built_utc_ns,
                declarations.watchdog_poll_s,
            )
            if specs[0].name != "sshd" or specs[0].argv != argv:
                raise ImageError("IMAGE SSH declaration refused")
        else:
            sys.stdout.write('{"event":"image","state":"' + held + '"}\n')
            sys.stdout.flush()
        try:
            fingerprint = ensure_tls(k)
        except (OSError, ValueError, subprocess.SubprocessError):
            sys.stdout.write('{"event":"image","state":"TLS_UNAVAILABLE"}\n')
        else:
            sys.stdout.write("trader-vps: TLS SHA256 fingerprint " + fingerprint + "\n")
        _, _, ticks = _proc(os.getpid())
        run.write("supervisor.pid", json.dumps({"pid": os.getpid(), "start_ticks": ticks}).encode())
        instance = k.Supervisor(
            specs,
            clock=k.NativeClock(),
            keys=keys,
            run=run,
            logs=k.LogSink(logs, keys, sys.stdout),
            state=state,
            heartbeat=heartbeat,
            build_utc_ns=build,
            watchdog_poll_s=poll,
        )
        instance.listen(SUPCTL_GID)
        instance.serve()
    finally:
        try:
            if instance is not None:
                instance.close()
        finally:
            keys.close()
            for handle in reversed(handles):
                handle.close()


def _wrapper(kind: Literal["vault", "ctl"], arguments: Sequence[str]) -> int:
    """Root wrapper coupling: only the activated, receipt-consistent release is executed."""
    # Without an activation, never read PID1 credentials or load the kernel.
    k = load_kernel() if release_declared() else None
    release = None if k is None else active_release(k)
    if k is None or release is None:
        sys.stderr.write("verified release declaration unavailable; wrapper held\n")
        return 78
    # Replaces this process; a refusal raises before any key leaves the root.
    execute_wrapper(k, kind, release.path, arguments)
    raise ImageError("IMAGE wrapper exec refused")


def _brain_command(words: tuple[str, ...]) -> None:
    if words == ("--health-brain",):
        liveness(load_kernel(), brain=True)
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


def main(arguments: Sequence[str]) -> int:  # noqa: PLR0911 -- Fixed role/control refusal exits.
    # ForceCommand for deploy is intentionally a real refusal, never an arbitrary shell.
    if Path(sys.argv[0]).name == "trader-release":
        sys.stderr.write("release channel integration required\n")
        return 78
    words = tuple(arguments)
    try:
        require_root()
        if words in {("--serve-brain",), ("--health-brain",)} or (
            words and words[0] == "--brain-control"
        ):
            _brain_command(words)
            return 0
        if words and words[0] in _WRAPPERS:
            return _wrapper(_WRAPPERS[words[0]], words[1:])
        k = load_kernel()
        if words == ("--health",):
            liveness(k)
            return 0
        if words == ("--hup",):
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
            run_services(k, None, strict_modes_no=strict, held=_HELD_REFUSED)
        else:
            run_services(k, declared, strict_modes_no=strict)
    except Exception:  # noqa: BLE001 -- Never echo native errors, argv, child output or keys.
        sys.stderr.write("IMAGE operation refused\n")
        return 78
    else:
        return 0


_RUNTIME_POLICY: Final = _runtime_policy_module()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
