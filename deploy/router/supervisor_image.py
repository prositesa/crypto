#!/usr/local/bin/python3 -I
# Standalone IMAGE source; Docker COPY supplies executable mode for ForceCommand.
"""L9 IMAGE composition for the frozen stdlib supervisor, never a release authority.

The default is real SSH supervision with Core/portal HELD. L10 has not supplied
a service declaration/verified release or watchdog registry delivery. No new
manifest/environment knob is invented. Root-only APIs below accept that future
trusted caller's explicit declarations; CLI wrappers refuse until it exists.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from deploy.router import supervisor as kernel_types

LIB: Final = Path("/usr/local/lib/trader-vps")
KERNEL: Final = LIB / "supervisor.py"
KERNEL_SHA: Final = "fdf77801b3884f7811c84b06c3bcc2ca27df72918c3c69e508eaa905c2bc9ef4"
RUN: Final = Path("/run/trader-vps")
CORE_RUN: Final = Path("/run/trader-core")
STATE: Final = Path("/data/state")
LOGS: Final = Path("/data/logs")
PORTAL: Final = Path("/data/portal")
RELEASES: Final = Path("/data/releases")
MAX_ENV: Final = 1024 * 1024
MAX_META: Final = 65536
KEY_TEXT_BOUND: Final = 55
HEALTH_AGE_NS: Final = 30 * 1_000_000_000
CORE_UID: Final = 1001
PORTAL_UID: Final = 1002
DEPLOY_UID: Final = 1003
CORESOCK_GID: Final = 1004
SUPCTL_GID: Final = 1005
FD3: Final = 3
_HELD: Final = "HELD_RELEASE_DECLARATION_UNAVAILABLE"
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


class Kernel(Protocol):
    ServiceSpec: type[kernel_types.ServiceSpec]
    Supervisor: type[kernel_types.Supervisor]
    SafeDirectory: type[kernel_types.SafeDirectory]
    KeyPayload: type[kernel_types.KeyPayload]
    LogSink: type[kernel_types.LogSink]
    NativeClock: type[kernel_types.NativeClock]
    take_root_key: Callable[[int], kernel_types.KeyPayload]
    harden_root: Callable[[], None]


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
    except (ValueError, UnicodeDecodeError):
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


def liveness(k: Kernel) -> tuple[int, int]:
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
class Services:
    """Future trusted caller API data, not a file schema or activation proof."""

    specs: tuple[kernel_types.ServiceSpec, ...]
    built_utc_ns: int
    watchdog_poll_s: int | None


def run_services(k: Kernel, declarations: Services | None, *, strict_modes_no: bool) -> None:
    require_root()
    keys = k.take_root_key(FD3)
    handles: list[kernel_types.SafeDirectory] = []
    instance: kernel_types.Supervisor | None = None
    try:
        for path, uid in ((RUN, 0), (LOGS, 0), (STATE, CORE_UID), (CORE_RUN, CORE_UID)):
            handles.append(k.SafeDirectory(path, uid))
        run, logs, state, heartbeat = handles
        argv = ("/usr/sbin/sshd", "-D", "-e") + (
            ("-o", "StrictModes=no") if strict_modes_no else ()
        )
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
            sys.stdout.write('{"event":"image","state":"HELD_RELEASE_DECLARATION_UNAVAILABLE"}\n')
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


def main(arguments: Sequence[str]) -> int:
    # ForceCommand for deploy is intentionally a real refusal, never an arbitrary shell.
    if Path(sys.argv[0]).name == "trader-release":
        sys.stderr.write("release channel integration required\n")
        return 78
    words = tuple(arguments)
    try:
        require_root()
        if words in {("--wrapper-vault",), ("--wrapper-ctl",)} or (
            words and words[0] in {"--wrapper-vault", "--wrapper-ctl"}
        ):
            # No verified release producer exists. Do not read PID1 credentials or exec it.
            sys.stderr.write("verified release declaration unavailable; wrapper held\n")
            return 78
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
        run_services(k, None, strict_modes_no=words[-1] == "--strict-modes-no")
    except Exception:  # noqa: BLE001 -- Never echo native errors, argv, child output or keys.
        sys.stderr.write("IMAGE operation refused\n")
        return 78
    else:
        return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
