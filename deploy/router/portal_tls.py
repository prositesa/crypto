"""Root Portal leaf jobs for the original Supervisor; never a CA issuer/controller.

The existing native1010 Unix channel supplies authority independently of the
public CA returned by it. This module creates only a local Root0600 P256 leaf
key/CSR, validates public responses and retains coherent private pair generations.
Only the original Supervisor starts/stops/reaps jobs and the Portal runtime.
Unmeasured operation/retirement budgets remain None and hold before new effects.
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Fixed IMAGE helper shares the original deployment namespace.
import fcntl
import hashlib
import json
import os
import re
import secrets
import signal
import socket
import stat
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from deploy.router import supervisor as kernel_types

NS: Final = 1_000_000_000
ROOT: Final = Path("/data/root-control/portal-tls")
LIB: Final = Path("/usr/local/lib/trader-vps")
PYTHON: Final = Path("/opt/sbox-bootstrap/venv/bin/python")
GATE_SOCKET: Final = "/run/trader-sbox/sbox.sock"
SBOX_UID: Final = 1010
FRAME_LIMIT: Final = 65_536
KEY_LIMIT: Final = 4096
CSR_LIMIT: Final = 4096
META_LIMIT: Final = 1024
RENEW_BEFORE_NS: Final = 30 * 24 * 3600 * NS
RECHECK_NS: Final = 60 * NS  # Scheduling cadence; never an operation/retirement deadline.
OPERATION_TIMEOUT_NS: Final[int | None] = None
RETIREMENT_TIMEOUT_NS: Final[int | None] = None
_GENERATION: Final = re.compile(r"[0-9a-f]{32}", re.ASCII)
_CURRENT_FORMAT: Final = "trader.portal-tls-generation.v1"
_VERB: Final = "tls.portal_leaf"
_SEALS: Final = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK


class PortalTlsHeld(ValueError):
    """Fixed public refusal, never a private key, CSR or backend details."""


class Clock(Protocol):
    def mono_ns(self) -> int: ...
    def wall_ns(self) -> int: ...


class NativeKernel(Protocol):
    SafeDirectory: type[kernel_types.SafeDirectory]
    _HelperGroup: type[kernel_types._HelperGroup]
    SupervisorError: type[kernel_types.SupervisorError]

    def _fork_exec(
        self, argv: tuple[str, ...], cwd: Path, env: Mapping[str, str], incoming: int | None,
        *, helper_group: kernel_types._HelperGroup | None = None,
        track_pidfd: bool = False, private_read: int | None = None,
    ) -> kernel_types.Child: ...


@dataclass
class Budget:
    clock: Clock
    deadline_ns: int
    cancelled: Callable[[], bool]
    previous: int = -1

    def remaining(self) -> float:
        now = self.clock.mono_ns()
        if (type(now) is not int or now < 0 or now < self.previous
                or type(self.deadline_ns) is not int or now >= self.deadline_ns
                or self.cancelled()):
            raise PortalTlsHeld("PORTAL_TLS_DEADLINE")
        self.previous = now
        return (self.deadline_ns - now) / NS


def _canonical(value: Mapping[str, object]) -> bytes:
    return json.dumps(dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            raise PortalTlsHeld("PORTAL_TLS_CODEC")
        result[name] = value
    return result


def _number(_value: str) -> object:
    raise PortalTlsHeld("PORTAL_TLS_CODEC")


def _object(raw: bytes) -> dict[str, object]:
    try:
        value: object = json.loads(raw.decode("ascii"), object_pairs_hook=_pairs,
                                  parse_float=_number, parse_constant=_number)
        if not isinstance(value, dict) or _canonical(value) != raw:
            raise PortalTlsHeld("PORTAL_TLS_CODEC")  # noqa: TRY301 -- Bound untrusted JSON once.
    except (ValueError, UnicodeError, RecursionError):
        raise PortalTlsHeld("PORTAL_TLS_CODEC") from None
    return value


def _peer(channel: socket.socket) -> None:
    raw = channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    _pid, uid, _gid = struct.unpack("3i", raw)
    # PA1 authenticates the actual reserved UID. Cross-namespace PID may be0.
    if uid != SBOX_UID:
        raise PortalTlsHeld("PORTAL_TLS_NATIVE_PEER")


def _receive(channel: socket.socket, count: int, budget: Budget) -> bytes:
    result = bytearray()
    while len(result) < count:
        channel.settimeout(budget.remaining())
        part, rights, flags, _address = channel.recvmsg(
            count - len(result), socket.CMSG_SPACE(FRAME_LIMIT), socket.MSG_CMSG_CLOEXEC
        )
        received: set[int] = set()
        for level, kind, payload in rights:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                usable = len(payload) - len(payload) % struct.calcsize("i")
                received.update(row[0] for row in struct.iter_unpack("i", payload[:usable]))
        cleanup: OSError | None = None
        for descriptor in received:
            try:
                os.close(descriptor)
            except OSError as error:
                if cleanup is None:
                    cleanup = error
        if rights or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC) or cleanup is not None or not part:
            raise PortalTlsHeld("PORTAL_TLS_FRAME") from cleanup
        result.extend(part)
    return bytes(result)


def round_trip(channel: socket.socket, payload: Mapping[str, object], budget: Budget) -> Mapping[str, object]:
    """Framing only: caller authenticates the actual peer first, never a reply label."""
    raw = _canonical({"payload": dict(payload), "v": 1, "verb": _VERB})
    if len(raw) > FRAME_LIMIT:
        raise PortalTlsHeld("PORTAL_TLS_FRAME")
    channel.settimeout(budget.remaining())
    channel.sendall(struct.pack("!I", len(raw)) + raw)
    size = struct.unpack("!I", _receive(channel, 4, budget))[0]
    if not 0 < size <= FRAME_LIMIT:
        raise PortalTlsHeld("PORTAL_TLS_FRAME")
    value = _object(_receive(channel, size, budget))
    if (set(value) != {"payload", "v", "verb"} or type(value["v"]) is not int
            or value["v"] != 1 or value["verb"] != _VERB or not isinstance(value["payload"], dict)):
        raise PortalTlsHeld("PORTAL_TLS_REPLY")
    return value["payload"]


def request(payload: Mapping[str, object], budget: Budget) -> Mapping[str, object]:
    """The original fixed AF_UNIX/immutable PA1/SO_PEERCRED channel, no circular TLS trust."""
    from trader_safebox.gate.peerauth import PEER_AUTH  # noqa: PLC0415 -- Read the immutable IMAGE policy at actual use.

    if PEER_AUTH != "uid":
        raise PortalTlsHeld("PORTAL_TLS_NATIVE_PROFILE_UNAVAILABLE")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
        channel.settimeout(budget.remaining())
        channel.connect(GATE_SOCKET)
        _peer(channel)
        # The same absolute budget/cancel is freshly checked in round_trip before send.
        return round_trip(channel, payload, budget)


@dataclass(frozen=True)
class PairInfo:
    sha256: str
    ca_sha256: str
    not_after_ns: int


def validate_reply(value: Mapping[str, object], csr_pem: str, *, ca_pem: str, now_ns: int) -> PairInfo:
    """Public external response only; never mint a CA or a certificate in Root."""
    from cryptography import x509  # noqa: PLC0415 -- Root public validation, never Portal imports.
    from cryptography.hazmat.primitives import hashes, serialization  # noqa: PLC0415
    from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID  # noqa: PLC0415

    from trader_safebox.gate.portal import PORTAL_CN, PORTAL_IP, VALIDITY, _csr_key  # noqa: PLC0415 -- Original policy/CSR proof.
    from trader_safebox.vault.tls_ca import _parse_certificate, validate_public_ca  # noqa: PLC0415 -- Original fixed CA policy.

    try:
        if (set(value) != {"leaf_pem", "sha256", "ca_pem", "ca_sha256"}
                or any(type(value[name]) is not str for name in value)
                or value["ca_pem"] != ca_pem):
            raise PortalTlsHeld("PORTAL_TLS_PUBLIC_REPLY")  # noqa: TRY301 -- Closed reply before crypto.
        ca_info = validate_public_ca(ca_pem, now_ns)
        ca = _parse_certificate(ca_pem)
        leaf = _parse_certificate(str(value["leaf_pem"]))
        public = _csr_key(csr_pem)
        shape = serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        key = leaf.public_key()
        now = __import__("datetime").datetime.fromtimestamp(now_ns // NS, tz=__import__("datetime").UTC)
        if (not isinstance(key, ec.EllipticCurvePublicKey)
                or key.public_bytes(*shape) != public.public_bytes(*shape)
                or leaf.subject != x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, PORTAL_CN)])
                or leaf.issuer != ca.subject or not isinstance(leaf.signature_hash_algorithm, hashes.SHA256)
                or leaf.not_valid_after_utc - leaf.not_valid_before_utc != VALIDITY
                or not leaf.not_valid_before_utc <= now < leaf.not_valid_after_utc <= ca.not_valid_after_utc):
            raise PortalTlsHeld("PORTAL_TLS_PUBLIC_REPLY")  # noqa: TRY301 -- Preserve the exact original Portal profile.
        expected = (
            (x509.SubjectAlternativeName([x509.IPAddress(PORTAL_IP)]), False),
            (x509.BasicConstraints(ca=False, path_length=None), True),
            (x509.KeyUsage(True, False, False, False, False, False, False, False, False), True),
            (x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False),
        )
        if tuple((row.value, row.critical) for row in leaf.extensions) != expected:
            raise PortalTlsHeld("PORTAL_TLS_PUBLIC_REPLY")  # noqa: TRY301 -- Foreign SAN/EKU/extensions never authorize publication.
        leaf.verify_directly_issued_by(ca)
        digest = hashlib.sha256(leaf.public_bytes(serialization.Encoding.DER)).hexdigest()
        if value["sha256"] != digest or value["ca_sha256"] != ca_info.ca_sha256:
            raise PortalTlsHeld("PORTAL_TLS_PUBLIC_REPLY")  # noqa: TRY301 -- Compute from actual DER, never remote labels.
    except Exception:  # noqa: BLE001 -- Never render public/private/backend material.
        raise PortalTlsHeld("PORTAL_TLS_PUBLIC_REPLY") from None
    return PairInfo(digest, ca_info.ca_sha256, int(leaf.not_valid_after_utc.timestamp()) * NS)


def pointer(raw: bytes | None) -> str | None:
    if raw is None:
        return None
    value = _object(raw)
    if (set(value) != {"format", "generation"} or value["format"] != _CURRENT_FORMAT
            or type(value["generation"]) is not str or _GENERATION.fullmatch(value["generation"]) is None):
        raise PortalTlsHeld("PORTAL_TLS_GENERATION")
    return value["generation"]


def pointer_bytes(generation: str) -> bytes:
    if _GENERATION.fullmatch(generation) is None:
        raise PortalTlsHeld("PORTAL_TLS_GENERATION")
    return _canonical({"format": _CURRENT_FORMAT, "generation": generation})


def _directory(kernel: NativeKernel, path: Path) -> kernel_types.SafeDirectory:
    directory = kernel.SafeDirectory(path, 0)
    try:
        info = os.fstat(directory.fd)
        if info.st_gid != 0 or stat.S_IMODE(info.st_mode) != 0o700:
            raise PortalTlsHeld("PORTAL_TLS_DIRECTORY")  # noqa: TRY301 -- Retire this exact held directory on refusal.
    except BaseException:
        directory.close()
        raise
    return directory


def _base(kernel: NativeKernel, *, create: bool) -> kernel_types.SafeDirectory:
    if os.getresuid() != (0, 0, 0):
        raise PortalTlsHeld("PORTAL_TLS_ROOT_REQUIRED")
    for path in (Path("/"), Path("/data"), ROOT.parent):
        info = path.lstat()
        if (path.resolve(strict=True) != path or not stat.S_ISDIR(info.st_mode)
                or (info.st_uid, info.st_gid) != (0, 0) or info.st_mode & 0o022):
            raise PortalTlsHeld("PORTAL_TLS_ANCESTRY")
    if create:
        parent = kernel.SafeDirectory(ROOT.parent, 0)
        try:
            try:
                os.mkdir(ROOT.name, 0o700, dir_fd=parent.fd)
            except FileExistsError:
                pass
            else:
                os.fsync(parent.fd)
            parent.check()
        finally:
            parent.close()
    return _directory(kernel, ROOT)


def _write_new(directory: kernel_types.SafeDirectory, name: str, value: bytes, *, mode: int, budget: Budget) -> None:
    budget.remaining()
    existing = directory.read(name, FRAME_LIMIT, mode=mode)
    if existing is not None and existing != value:
        raise PortalTlsHeld("PORTAL_TLS_EXISTING_DIFFERENT")
    if existing is None:
        directory.write(name, value, mode=mode)
    else:
        os.fsync(directory.fd)


def key_and_csr(directory: kernel_types.SafeDirectory, budget: Budget) -> tuple[bytes, str]:
    """The original Root P256/retained-CSR algorithm with fresh effect checks."""
    from cryptography import x509  # noqa: PLC0415 -- Root leaf-key operation only.
    from cryptography.hazmat.primitives import hashes, serialization  # noqa: PLC0415
    from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415

    key = None
    raw = directory.read("key.pem", KEY_LIMIT, mode=0o600)
    csr_raw = directory.read("csr.pem", CSR_LIMIT, mode=0o400)
    try:
        if raw is None:
            if os.listdir(directory.fd):  # noqa: PTH208 -- Actual owned candidate resources, never a Code/origin census.
                raise PortalTlsHeld("PORTAL_TLS_KEY_MISSING")
            budget.remaining()
            key = ec.generate_private_key(ec.SECP256R1())
            raw = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption())
            _write_new(directory, "key.pem", raw, mode=0o600, budget=budget)
        else:
            key = serialization.load_pem_private_key(raw, password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
            raise PortalTlsHeld("PORTAL_TLS_KEY")  # noqa: TRY301 -- Keep private references within Root.
        if csr_raw is None:
            if set(os.listdir(directory.fd)) != {"key.pem"}:  # noqa: PTH208 -- Never regenerate a previously correlated request.
                raise PortalTlsHeld("PORTAL_TLS_CSR_MISSING")
            budget.remaining()
            csr = x509.CertificateSigningRequestBuilder().subject_name(x509.Name([])).sign(key, hashes.SHA256())
            csr_raw = csr.public_bytes(serialization.Encoding.PEM)
            _write_new(directory, "csr.pem", csr_raw, mode=0o400, budget=budget)
        csr = x509.load_pem_x509_csr(csr_raw)
        shape = serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        if (not csr.is_signature_valid or csr.public_bytes(serialization.Encoding.PEM) != csr_raw
                or csr.public_key().public_bytes(*shape) != key.public_key().public_bytes(*shape)):
            raise PortalTlsHeld("PORTAL_TLS_CSR")  # noqa: TRY301 -- Public proof must match the actual held private key.
    finally:
        key = None
    return raw, csr_raw.decode("ascii")


def _public_ca(value: Mapping[str, object], clock: Clock) -> str:
    from trader_safebox.vault.tls_ca import validate_public_ca  # noqa: PLC0415 -- Shared fixed public policy, no private vault use.

    if set(value) != {"ca_pem", "ca_sha256"} or any(type(value[name]) is not str for name in value):
        raise PortalTlsHeld("PORTAL_TLS_CA_UNAVAILABLE")
    pem = str(value["ca_pem"])
    info = validate_public_ca(pem, clock.wall_ns())
    if info.ca_sha256 != value["ca_sha256"]:
        raise PortalTlsHeld("PORTAL_TLS_CA_UNAVAILABLE")
    return pem


def _pair(directory: kernel_types.SafeDirectory, clock: Clock) -> tuple[bytes, PairInfo]:
    key = directory.read("key.pem", KEY_LIMIT, mode=0o600)
    csr = directory.read("csr.pem", CSR_LIMIT, mode=0o400)
    leaf = directory.read("cert.pem", FRAME_LIMIT, mode=0o400)
    ca = directory.read("ca.pem", FRAME_LIMIT, mode=0o400)
    if key is None or csr is None or leaf is None or ca is None:
        raise PortalTlsHeld("PORTAL_TLS_PAIR_INCOMPLETE")
    # Key/CSR matching was proved before issuance; prove it again on this read.
    from cryptography import x509  # noqa: PLC0415 -- Root local pair read, never Portal crypto.
    from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
    from trader_safebox.vault.tls_ca import validate_public_ca  # noqa: PLC0415

    private = None
    try:
        private = serialization.load_pem_private_key(key, password=None)
        shape = serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        if private.public_key().public_bytes(*shape) != x509.load_pem_x509_csr(csr).public_key().public_bytes(*shape):
            raise PortalTlsHeld("PORTAL_TLS_PAIR_KEY")  # noqa: TRY301 -- Actual Root files, not a remote correlation label.
        certificate = x509.load_pem_x509_certificate(leaf)
        ca_pem = ca.decode("ascii")
        ca_info = validate_public_ca(ca_pem, clock.wall_ns())
        value = {"leaf_pem": leaf.decode("ascii"), "ca_pem": ca_pem,
                 "ca_sha256": ca_info.ca_sha256,
                 "sha256": hashlib.sha256(certificate.public_bytes(serialization.Encoding.DER)).hexdigest()}
        info = validate_reply(value, csr.decode("ascii"), ca_pem=ca_pem, now_ns=clock.wall_ns())
    finally:
        private = None
    directory.check()
    return leaf + ca + key, info


def worker(kernel: NativeKernel, budget: Budget) -> PairInfo:
    """One bounded job; no second event loop, CA creation, Approval or STATE."""
    if os.getresuid() != (0, 0, 0):
        raise PortalTlsHeld("PORTAL_TLS_ROOT_REQUIRED")
    # Authenticate/read/validate actual existing CA BEFORE private key/CSR effects.
    ca_pem = _public_ca(request({"operation": "public_ca"}, budget), budget.clock)
    budget.remaining()
    base = _base(kernel, create=True)
    lock = -1
    directory: kernel_types.SafeDirectory | None = None
    try:
        lock = os.open("renewal.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=base.fd)
        lock_info = os.fstat(lock)
        if (not stat.S_ISREG(lock_info.st_mode) or lock_info.st_uid != 0
                or lock_info.st_nlink != 1 or stat.S_IMODE(lock_info.st_mode) != 0o600):
            raise PortalTlsHeld("PORTAL_TLS_LOCK")  # noqa: TRY301 -- The actual Root lock FD remains independently owned.
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        pending = pointer(base.read("pending.json", META_LIMIT))
        if pending is None:
            generation = secrets.token_hex(16)
            budget.remaining()
            os.mkdir(generation, 0o700, dir_fd=base.fd)
            os.fsync(base.fd)
            budget.remaining()
            base.write("pending.json", pointer_bytes(generation))
        else:
            generation = pending
        directory = _directory(kernel, ROOT / generation)
        _key, csr = key_and_csr(directory, budget)
        del _key
        leaf = directory.read("cert.pem", FRAME_LIMIT, mode=0o400)
        if leaf is None:
            value = request({"csr_pem": csr}, budget)
            info = validate_reply(value, csr, ca_pem=ca_pem, now_ns=budget.clock.wall_ns())
            _write_new(directory, "ca.pem", ca_pem.encode("ascii"), mode=0o400, budget=budget)
            _write_new(directory, "cert.pem", str(value["leaf_pem"]).encode("ascii"), mode=0o400, budget=budget)
        _bundle, info = _pair(directory, budget.clock)
        del _bundle
        budget.remaining()
        base.write("current.json", pointer_bytes(generation))
        # If current==pending after uncertainty, ordinary start holds until this job resumes.
        budget.remaining()
        base.target("pending.json", mode=0o600)
        os.unlink("pending.json", dir_fd=base.fd)
        os.fsync(base.fd)
        base.check()
        directory.check()
    finally:
        primary = sys.exception()
        errors: list[BaseException] = []
        for close in (() if directory is None else (directory.close,)) + (() if lock < 0 else (lambda: os.close(lock),)) + (base.close,):
            try:
                close()
            except BaseException as error:  # noqa: BLE001 -- Every real independent resource gets one retirement attempt.
                errors.append(error)
        if errors:
            if primary is not None:
                for error in errors:
                    primary.add_note("portal TLS secondary cleanup: " + type(error).__name__)
            else:
                raise PortalTlsHeld("PORTAL_TLS_CLEANUP") from BaseExceptionGroup("portal TLS cleanup", errors)
    return info
