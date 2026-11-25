"""Root Portal leaf jobs for the original Supervisor; never a CA issuer/controller.

The existing native1010 Unix channel supplies authority independently of the
public CA returned by it. This module creates only a local Root0600 P256 leaf
key/CSR, validates public responses and retains coherent private pair generations.
Only the original Supervisor starts/stops/reaps jobs and the Portal runtime.
Unmeasured operation/retirement budgets remain None and hold before new effects.
"""

from __future__ import annotations

# ruff: noqa: INP001, PLC0415, SLF001, PTH208
# Fixed IMAGE namespace; lazy crypto at use; original Kernel private lifecycle;
# directory enumerations consume held native FDs rather than reopened paths.
import datetime
import fcntl
import hashlib
import json
import os
import re
import secrets
import select
import selectors
import signal
import socket
import stat
import struct
import sys
from dataclasses import dataclass, field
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
_DIRECTORY_MODE: Final = 0o700
_PRIVATE_MODE: Final = 0o600
_WORKER_ARGUMENTS: Final = 2
_DEADLINE_DIGITS: Final = 20
RENEW_BEFORE_NS: Final = 30 * 24 * 3600 * NS
RECHECK_NS: Final = 60 * NS  # Scheduling cadence; never an operation/retirement deadline.
# Fail-closed engineering margins informed by native observations, not measured
# maxima, SLOs or renewal-calendar intervals; explicit None still holds.
OPERATION_TIMEOUT_NS: Final[int | None] = 5_000_000_000
RETIREMENT_TIMEOUT_NS: Final[int | None] = 1_000_000_000
_GENERATION: Final = re.compile(r"[0-9a-f]{32}", re.ASCII)
_CURRENT_FORMAT: Final = "trader.portal-tls-generation.v1"
_VERB: Final = "tls.portal_leaf"
_SEALS: Final = fcntl.F_SEAL_SEAL | fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK


# Public measurement endpoints, never worker wire fields or production budgets.
# Transfer entry is an after-fork upper endpoint, not the actual birth instant.
OBSERVATION_EVENTS: Final = (
    "worker_launch_entered",
    "worker_fork_returned_upper",
    "worker_retirement_requested",
    "worker_reap_drain_fd_complete",
    "durable_pair_readback_confirmed",
    "sealed_bundle_entered",
    "sealed_bundle_lease_registered",
    "portal_birth_transfer_entered_upper",
    "portal_birth_transfer_fd_complete",
    "owner_close_complete",
)


class PortalTlsError(ValueError):
    """Fixed public refusal, never a private key, CSR or backend details."""


class Clock(Protocol):
    def mono_ns(self) -> int: ...
    def wall_ns(self) -> int: ...


class NativeKernel(Protocol):
    SafeDirectory: type[kernel_types.SafeDirectory]
    _HelperGroup: type[kernel_types._HelperGroup]
    SupervisorError: type[kernel_types.SupervisorError]
    _SPAWN_CLEANUP_DEBT: list[tuple[str, int]]

    def _fork_exec(
        self,
        argv: tuple[str, ...],
        cwd: Path,
        env: Mapping[str, str],
        incoming: int | None,
        *,
        helper_group: kernel_types._HelperGroup | None = None,
        track_pidfd: bool = False,
        private_read: int | None = None,
    ) -> kernel_types.Child: ...


@dataclass
class Budget:
    clock: Clock
    deadline_ns: int
    cancelled: Callable[[], bool]
    previous: int = -1

    def remaining(self) -> float:
        now = self.clock.mono_ns()
        if (
            type(now) is not int
            or now < 0
            or now < self.previous
            or type(self.deadline_ns) is not int
            or now >= self.deadline_ns
            or self.cancelled()
        ):
            raise PortalTlsError("PORTAL_TLS_DEADLINE")
        self.previous = now
        return (self.deadline_ns - now) / NS


def _canonical(value: Mapping[str, object]) -> bytes:
    return json.dumps(
        dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in items:
        if name in result:
            raise PortalTlsError("PORTAL_TLS_CODEC")
        result[name] = value
    return result


def _number(_value: str) -> object:
    raise PortalTlsError("PORTAL_TLS_CODEC")


def _object(raw: bytes) -> dict[str, object]:
    try:
        value: object = json.loads(
            raw.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_number,
            parse_constant=_number,
        )
        if not isinstance(value, dict) or _canonical(value) != raw:
            raise PortalTlsError("PORTAL_TLS_CODEC")
    except (ValueError, UnicodeError, RecursionError):
        raise PortalTlsError("PORTAL_TLS_CODEC") from None
    return value


def _peer(channel: socket.socket) -> None:
    raw = channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    _pid, uid, _gid = struct.unpack("3i", raw)
    # PA1 authenticates the actual reserved UID. Cross-namespace PID may be0.
    if uid != SBOX_UID:
        raise PortalTlsError("PORTAL_TLS_NATIVE_PEER")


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
        if (
            rights
            or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC)
            or cleanup is not None
            or not part
        ):
            raise PortalTlsError("PORTAL_TLS_FRAME") from cleanup
        result.extend(part)
    return bytes(result)


def round_trip(
    channel: socket.socket, payload: Mapping[str, object], budget: Budget
) -> Mapping[str, object]:
    """Framing only: caller authenticates the actual peer first, never a reply label."""
    raw = _canonical({"payload": dict(payload), "v": 1, "verb": _VERB})
    if len(raw) > FRAME_LIMIT:
        raise PortalTlsError("PORTAL_TLS_FRAME")
    channel.settimeout(budget.remaining())
    channel.sendall(struct.pack("!I", len(raw)) + raw)
    size = struct.unpack("!I", _receive(channel, 4, budget))[0]
    if not 0 < size <= FRAME_LIMIT:
        raise PortalTlsError("PORTAL_TLS_FRAME")
    value = _object(_receive(channel, size, budget))
    if (
        set(value) != {"payload", "v", "verb"}
        or type(value["v"]) is not int
        or value["v"] != 1
        or value["verb"] != _VERB
        or not isinstance(value["payload"], dict)
    ):
        raise PortalTlsError("PORTAL_TLS_REPLY")
    return value["payload"]


def request(payload: Mapping[str, object], budget: Budget) -> Mapping[str, object]:
    """The original fixed AF_UNIX/immutable PA1/SO_PEERCRED channel, no circular TLS trust."""
    from trader_safebox.gate.peerauth import PEER_AUTH

    if PEER_AUTH != "uid":
        raise PortalTlsError("PORTAL_TLS_NATIVE_PROFILE_UNAVAILABLE")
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


def renewal_due(info: PairInfo | None, wall_ns: int) -> bool:
    """Original30-day renewal threshold; this is not a duration borrowed as a job budget."""
    return info is None or info.not_after_ns - wall_ns <= RENEW_BEFORE_NS


def validate_reply(
    value: Mapping[str, object], csr_pem: str, *, ca_pem: str, now_ns: int
) -> PairInfo:
    """Public external response only; never mint a CA or a certificate in Root."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    from trader_safebox.gate.portal import PORTAL_CN, PORTAL_IP, VALIDITY, _csr_key
    from trader_safebox.vault.tls_ca import _parse_certificate, validate_public_ca

    try:
        if (
            set(value) != {"leaf_pem", "sha256", "ca_pem", "ca_sha256"}
            or any(type(value[name]) is not str for name in value)
            or value["ca_pem"] != ca_pem
        ):
            raise PortalTlsError("PORTAL_TLS_PUBLIC_REPLY")  # noqa: TRY301 -- Fixed external reply refusal.
        ca_info = validate_public_ca(ca_pem, now_ns)
        ca = _parse_certificate(ca_pem)
        leaf = _parse_certificate(str(value["leaf_pem"]))
        public = _csr_key(csr_pem)
        shape = serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        key = leaf.public_key()
        now = datetime.datetime.fromtimestamp(now_ns // NS, tz=datetime.UTC)
        if (
            not isinstance(key, ec.EllipticCurvePublicKey)
            or key.public_bytes(*shape) != public.public_bytes(*shape)
            or leaf.subject != x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, PORTAL_CN)])
            or leaf.issuer != ca.subject
            or not isinstance(leaf.signature_hash_algorithm, hashes.SHA256)
            or leaf.not_valid_after_utc - leaf.not_valid_before_utc != VALIDITY
            or not leaf.not_valid_before_utc
            <= now
            < leaf.not_valid_after_utc
            <= ca.not_valid_after_utc
        ):
            raise PortalTlsError("PORTAL_TLS_PUBLIC_REPLY")  # noqa: TRY301 -- Fixed external profile refusal.
        expected = (
            (x509.SubjectAlternativeName([x509.IPAddress(PORTAL_IP)]), False),
            (x509.BasicConstraints(ca=False, path_length=None), True),
            (
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=False,
                    crl_sign=False,
                    encipher_only=False,
                    decipher_only=False,
                ),
                True,
            ),
            (x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False),
            (
                x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(
                    ca.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value
                ),
                False,
            ),
        )
        if tuple((row.value, row.critical) for row in leaf.extensions) != expected:
            raise PortalTlsError("PORTAL_TLS_PUBLIC_REPLY")  # noqa: TRY301 -- Fixed external extension refusal.
        leaf.verify_directly_issued_by(ca)
        digest = hashlib.sha256(leaf.public_bytes(serialization.Encoding.DER)).hexdigest()
        if value["sha256"] != digest or value["ca_sha256"] != ca_info.ca_sha256:
            raise PortalTlsError("PORTAL_TLS_PUBLIC_REPLY")  # noqa: TRY301 -- Compute external digest instead of trusting labels.
    except Exception:  # noqa: BLE001 -- Never expose private/backend context across the public boundary.
        raise PortalTlsError("PORTAL_TLS_PUBLIC_REPLY") from None
    return PairInfo(digest, ca_info.ca_sha256, int(leaf.not_valid_after_utc.timestamp()) * NS)


def pointer(raw: bytes | None) -> str | None:
    if raw is None:
        return None
    value = _object(raw)
    if (
        set(value) != {"format", "generation"}
        or value["format"] != _CURRENT_FORMAT
        or type(value["generation"]) is not str
        or _GENERATION.fullmatch(value["generation"]) is None
    ):
        raise PortalTlsError("PORTAL_TLS_GENERATION")
    return value["generation"]


def pointer_bytes(generation: str) -> bytes:
    if _GENERATION.fullmatch(generation) is None:
        raise PortalTlsError("PORTAL_TLS_GENERATION")
    return _canonical({"format": _CURRENT_FORMAT, "generation": generation})


def _generations(raw: bytes | None) -> list[str]:
    if raw is None:
        return []
    value = _object(raw)
    rows = value.get("generations")
    if (
        set(value) != {"format", "generations"}
        or value["format"] != "trader.portal-tls-generations.v1"
        or not isinstance(rows, list)
        or any(type(item) is not str or _GENERATION.fullmatch(item) is None for item in rows)
        or len(set(rows)) != len(rows)
    ):
        raise PortalTlsError("PORTAL_TLS_GENERATIONS")
    return rows


def _directory(kernel: NativeKernel, path: Path) -> kernel_types.SafeDirectory:
    directory = kernel.SafeDirectory(path, 0)
    try:
        info = os.fstat(directory.fd)
        if info.st_gid != 0 or stat.S_IMODE(info.st_mode) != _DIRECTORY_MODE:
            raise PortalTlsError("PORTAL_TLS_DIRECTORY")  # noqa: TRY301 -- Retire the already opened actual directory on refusal.
    except BaseException:
        _close_actions((directory.close,))
        raise
    return directory


def _base(kernel: NativeKernel, *, create: bool) -> kernel_types.SafeDirectory:
    if os.getresuid() != (0, 0, 0):
        raise PortalTlsError("PORTAL_TLS_ROOT_REQUIRED")
    for path in (Path("/"), Path("/data"), ROOT.parent):
        info = path.lstat()
        if (
            path.resolve(strict=True) != path
            or not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != (0, 0)
            or info.st_mode & 0o022
        ):
            raise PortalTlsError("PORTAL_TLS_ANCESTRY")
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
            _close_actions((parent.close,))
    return _directory(kernel, ROOT)


def _write_new(
    directory: kernel_types.SafeDirectory, name: str, value: bytes, *, mode: int, budget: Budget
) -> None:
    budget.remaining()
    existing = directory.read(name, FRAME_LIMIT, mode=mode)
    if existing is not None and existing != value:
        raise PortalTlsError("PORTAL_TLS_EXISTING_DIFFERENT")
    if existing is None:
        _publish(directory, name, value, mode=mode, budget=budget)
    else:
        os.fsync(directory.fd)


def _publish(  # noqa: C901, PLR0912, PLR0915 -- One atomic commit and independent native cleanup paths.
    directory: kernel_types.SafeDirectory,
    name: str,
    value: bytes,
    *,
    mode: int,
    budget: Budget,
) -> None:
    """Original held-directory replace/fsync order with a fresh commit budget."""
    directory.target(name, mode=mode)
    temporary = ".portal-tls-" + secrets.token_hex(16)
    budget.remaining()
    descriptor = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        mode,
        dir_fd=directory.fd,
    )
    opened: os.stat_result | None = None
    try:
        opened = os.fstat(descriptor)
        os.fchmod(descriptor, mode)
        view = memoryview(value)
        try:
            while view:
                budget.remaining()
                written = os.write(descriptor, view)
                if written <= 0:
                    raise PortalTlsError("PORTAL_TLS_WRITE")
                view = view[written:]
        finally:
            view.release()
        os.fsync(descriptor)
        directory.target(name, mode=mode)
        budget.remaining()
        os.replace(temporary, name, src_dir_fd=directory.fd, dst_dir_fd=directory.fd)
        os.fsync(directory.fd)
    finally:
        primary = sys.exception()
        failure: BaseException | None = None
        try:
            os.close(descriptor)
        except OSError as error:
            failure = error
        try:
            remaining = os.stat(temporary, dir_fd=directory.fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        except OSError as error:
            if failure is None:
                failure = error
            else:
                failure.add_note("portal TLS temporary observation unconfirmed")
        else:
            if opened is None or (remaining.st_dev, remaining.st_ino) != (
                opened.st_dev,
                opened.st_ino,
            ):
                if failure is None:
                    failure = PortalTlsError("PORTAL_TLS_TEMPORARY_CHANGED")
            else:
                try:
                    os.unlink(temporary, dir_fd=directory.fd)
                except OSError as error:
                    if failure is None:
                        failure = error
        if failure is not None:
            if primary is not None:
                raise primary from failure
            raise failure


def _close_actions(actions: Sequence[Callable[[], None]]) -> None:
    primary = sys.exception()
    failures: list[BaseException] = []
    for action in actions:
        try:
            action()
        except BaseException as failure:  # noqa: BLE001 -- Attempt all actual owned resources, retaining primary.
            failures.append(failure)
    if failures:
        debt = BaseExceptionGroup("portal TLS resource cleanup", failures)
        if primary is not None:
            raise primary from debt
        raise PortalTlsError("PORTAL_TLS_CLEANUP") from debt


def key_and_csr(directory: kernel_types.SafeDirectory, budget: Budget) -> tuple[bytes, str]:
    """The original Root P256/retained-CSR algorithm with fresh effect checks."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key: object = None
    raw = directory.read("key.pem", KEY_LIMIT, mode=0o600)
    csr_raw = directory.read("csr.pem", CSR_LIMIT, mode=0o400)
    try:
        if raw is None:
            if os.listdir(directory.fd):
                raise PortalTlsError("PORTAL_TLS_KEY_MISSING")
            budget.remaining()
            key = ec.generate_private_key(ec.SECP256R1())
            raw = key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
            _write_new(directory, "key.pem", raw, mode=0o600, budget=budget)
        else:
            key = serialization.load_pem_private_key(raw, password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(
            key.curve, ec.SECP256R1
        ):
            raise PortalTlsError("PORTAL_TLS_KEY")
        if csr_raw is None:
            if set(os.listdir(directory.fd)) != {"key.pem"}:
                raise PortalTlsError("PORTAL_TLS_CSR_MISSING")
            budget.remaining()
            csr = (
                x509.CertificateSigningRequestBuilder()
                .subject_name(x509.Name([]))
                .sign(key, hashes.SHA256())
            )
            csr_raw = csr.public_bytes(serialization.Encoding.PEM)
            _write_new(directory, "csr.pem", csr_raw, mode=0o400, budget=budget)
        csr = x509.load_pem_x509_csr(csr_raw)
        shape = serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        if (
            not csr.is_signature_valid
            or csr.public_bytes(serialization.Encoding.PEM) != csr_raw
            or csr.public_key().public_bytes(*shape) != key.public_key().public_bytes(*shape)
        ):
            raise PortalTlsError("PORTAL_TLS_CSR")
    finally:
        key = None
    return raw, csr_raw.decode("ascii")


def _public_ca(value: Mapping[str, object], clock: Clock) -> str:
    from trader_safebox.vault.tls_ca import validate_public_ca

    if set(value) != {"ca_pem", "ca_sha256"} or any(type(value[name]) is not str for name in value):
        raise PortalTlsError("PORTAL_TLS_CA_UNAVAILABLE")
    pem = str(value["ca_pem"])
    info = validate_public_ca(pem, clock.wall_ns())
    if info.ca_sha256 != value["ca_sha256"]:
        raise PortalTlsError("PORTAL_TLS_CA_UNAVAILABLE")
    return pem


def _pair(directory: kernel_types.SafeDirectory, clock: Clock) -> tuple[bytes, PairInfo]:
    key = directory.read("key.pem", KEY_LIMIT, mode=0o600)
    csr = directory.read("csr.pem", CSR_LIMIT, mode=0o400)
    leaf = directory.read("cert.pem", FRAME_LIMIT, mode=0o400)
    ca = directory.read("ca.pem", FRAME_LIMIT, mode=0o400)
    if key is None or csr is None or leaf is None or ca is None:
        raise PortalTlsError("PORTAL_TLS_PAIR_INCOMPLETE")
    # Key/CSR matching was proved before issuance; prove it again on this read.
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization

    from trader_safebox.vault.tls_ca import validate_public_ca

    private = None
    try:
        private = serialization.load_pem_private_key(key, password=None)
        shape = serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        if private.public_key().public_bytes(*shape) != x509.load_pem_x509_csr(
            csr
        ).public_key().public_bytes(*shape):
            raise PortalTlsError("PORTAL_TLS_PAIR_KEY")
        certificate = x509.load_pem_x509_certificate(leaf)
        ca_pem = ca.decode("ascii")
        ca_info = validate_public_ca(ca_pem, clock.wall_ns())
        value = {
            "leaf_pem": leaf.decode("ascii"),
            "ca_pem": ca_pem,
            "ca_sha256": ca_info.ca_sha256,
            "sha256": hashlib.sha256(
                certificate.public_bytes(serialization.Encoding.DER)
            ).hexdigest(),
        }
        info = validate_reply(value, csr.decode("ascii"), ca_pem=ca_pem, now_ns=clock.wall_ns())
    finally:
        private = None
    directory.check()
    return leaf + ca + key, info


def _pending_generation(base: kernel_types.SafeDirectory, budget: Budget) -> str:
    pending = pointer(base.read("pending.json", META_LIMIT))
    current = pointer(base.read("current.json", META_LIMIT))
    previous = pointer(base.read("previous.json", META_LIMIT))
    known = {"renewal.lock", "current.json", "previous.json", "generations.json", "pending.json"}
    known.update(_generations(base.read("generations.json", FRAME_LIMIT)))
    known.update(value for value in (current, previous, pending) if value is not None)
    entries = set(os.listdir(base.fd))
    if entries - known:
        raise PortalTlsError("PORTAL_TLS_CANDIDATE_UNCONFIRMED")
    if pending is None:
        generation = secrets.token_hex(16)
        if generation in entries or generation in known:
            raise PortalTlsError("PORTAL_TLS_CANDIDATE_UNCONFIRMED")
        budget.remaining()
        # Durable intent precedes the directory birth, so either interruption
        # resumes the same owned candidate without adopting an unlisted one.
        _publish(base, "pending.json", pointer_bytes(generation), mode=_PRIVATE_MODE, budget=budget)
    else:
        generation = pending
    budget.remaining()
    try:
        os.mkdir(generation, 0o700, dir_fd=base.fd)
    except FileExistsError:
        pass  # The worker still validates the actual directory before key/CSR effects.
    else:
        os.fsync(base.fd)
    budget.remaining()
    return generation


def worker(kernel: NativeKernel, budget: Budget) -> PairInfo:  # noqa: PLR0915 -- One held flock/publication transaction, no second controller.
    """One bounded job; no second event loop, CA creation, Approval or STATE."""
    if os.getresuid() != (0, 0, 0):
        raise PortalTlsError("PORTAL_TLS_ROOT_REQUIRED")
    # Authenticate/read/validate actual existing CA BEFORE private key/CSR effects.
    ca_pem = _public_ca(request({"operation": "public_ca"}, budget), budget.clock)
    budget.remaining()
    base = _base(kernel, create=True)
    lock = -1
    directory: kernel_types.SafeDirectory | None = None
    try:
        lock = os.open(
            "renewal.lock",
            os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=base.fd,
        )
        lock_info = os.fstat(lock)
        if (
            not stat.S_ISREG(lock_info.st_mode)
            or lock_info.st_uid != 0
            or lock_info.st_nlink != 1
            or stat.S_IMODE(lock_info.st_mode) != _PRIVATE_MODE
        ):
            raise PortalTlsError("PORTAL_TLS_LOCK")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        generation = _pending_generation(base, budget)
        directory = _directory(kernel, ROOT / generation)
        _key, csr = key_and_csr(directory, budget)
        del _key
        leaf = directory.read("cert.pem", FRAME_LIMIT, mode=0o400)
        if leaf is None:
            value = request({"csr_pem": csr}, budget)
            info = validate_reply(value, csr, ca_pem=ca_pem, now_ns=budget.clock.wall_ns())
            _write_new(directory, "ca.pem", ca_pem.encode("ascii"), mode=0o400, budget=budget)
            _write_new(
                directory,
                "cert.pem",
                str(value["leaf_pem"]).encode("ascii"),
                mode=0o400,
                budget=budget,
            )
        _bundle, info = _pair(directory, budget.clock)
        del _bundle
        generations = _generations(base.read("generations.json", FRAME_LIMIT))
        if generation not in generations:
            generations.append(generation)
            budget.remaining()
            _publish(
                base,
                "generations.json",
                _canonical(
                    {
                        "format": "trader.portal-tls-generations.v1",
                        "generations": generations,
                    }
                ),
                mode=_PRIVATE_MODE,
                budget=budget,
            )
        budget.remaining()
        current = pointer(base.read("current.json", META_LIMIT))
        if current is not None and current != generation:
            _publish(
                base, "previous.json", pointer_bytes(current), mode=_PRIVATE_MODE, budget=budget
            )
        budget.remaining()
        _publish(base, "current.json", pointer_bytes(generation), mode=_PRIVATE_MODE, budget=budget)
        # If current==pending after uncertainty, ordinary start holds until this job resumes.
        budget.remaining()
        base.target("pending.json", mode=0o600)
        os.unlink("pending.json", dir_fd=base.fd)
        os.fsync(base.fd)
        base.check()
        directory.check()
    finally:
        actions: list[Callable[[], None]] = []
        if directory is not None:
            actions.append(directory.close)
        if lock >= 0:
            actions.append(lambda: os.close(lock))
        actions.append(base.close)
        _close_actions(actions)
    return info


def current_generation(kernel: NativeKernel, clock: Clock) -> tuple[str, PairInfo] | None:
    """Read an existing coherent pair; missing/partial metadata never initializes."""
    try:
        base = _base(kernel, create=False)
    except FileNotFoundError:
        return None
    directory: kernel_types.SafeDirectory | None = None
    try:
        current = pointer(base.read("current.json", META_LIMIT))
        pending = pointer(base.read("pending.json", META_LIMIT))
        if current is not None and current == pending:
            current = pointer(base.read("previous.json", META_LIMIT))
        if current is None:
            return None
        directory = _directory(kernel, ROOT / current)
        bundle, info = _pair(directory, clock)
        del bundle
        base.check()
        return current, info
    finally:
        primary = sys.exception()
        failure: BaseException | None = None
        for close in (() if directory is None else (directory.close,)) + (base.close,):
            try:
                close()
            except BaseException as error:  # noqa: BLE001 -- Attempt every independent directory even on cancellation.
                if failure is None:
                    failure = error
        if failure is not None:
            if primary is not None:
                raise primary from failure
            raise failure


def sealed_bundle(kernel: NativeKernel, clock: Clock, generation: str, budget: Budget) -> int:  # noqa: PLR0912, PLR0915 -- The actual writer/reader/directory FDs retire independently.
    """Root0400 readonly immutable leaf-key/public-chain FD; no CA private input."""
    budget.remaining()
    directory = _directory(kernel, ROOT / generation)
    writer = reader = -1
    material = bytearray()
    try:
        raw, _info = _pair(directory, clock)
        material.extend(raw)
        del raw
        budget.remaining()
        writer = os.memfd_create("portal-leaf-tls", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        view = memoryview(material)
        try:
            while view:
                count = os.write(writer, view)
                if count <= 0:
                    raise PortalTlsError("PORTAL_TLS_BUNDLE_WRITE")
                view = view[count:]
        finally:
            view.release()
        os.fchmod(writer, 0o400)
        fcntl.fcntl(writer, fcntl.F_ADD_SEALS, _SEALS)
        reader = os.open(f"/proc/self/fd/{writer}", os.O_RDONLY | os.O_CLOEXEC)
        budget.remaining()
        directory.check()
        result, reader = reader, -1
    finally:
        material[:] = bytes(len(material))
        primary = sys.exception()
        failure: BaseException | None = None
        actions: list[Callable[[], None]] = []
        if reader >= 0:
            actions.append(lambda: os.close(reader))
        if writer >= 0:
            actions.append(lambda: os.close(writer))
        actions.append(directory.close)
        for close in actions:
            try:
                close()
            except BaseException as error:  # noqa: BLE001 -- Preserve primary and retire every actual owned FD.
                if failure is None:
                    failure = error
        if failure is not None:
            if reader == -1 and "result" in locals():
                try:
                    os.close(result)
                except OSError:
                    failure.add_note("portal TLS returned reader retirement unconfirmed")
            if primary is not None:
                raise primary from failure
            raise failure
    return result


@dataclass
class _Job:
    group: kernel_types._HelperGroup
    deadline_ns: int
    child: kernel_types.Child | None = None
    retirement_ns: int | None = None
    wait_status: int | None = None
    registered: bool = False
    output: bytearray = field(default_factory=bytearray)
    failed: bool = False
    cleanup_failed: bool = False


class Owner:
    """Internal lease bound only to the original Root Supervisor, never a new loop.

    All async work is one actual registered Root child/session. Missing qualified
    budgets holds before job/bundle/Portal births. Real process/FD uncertainty
    retains this owner and prevents another job or launch.
    """

    def __init__(
        self,
        kernel: NativeKernel,
        supervisor: kernel_types.Supervisor,
        *,
        operation_timeout_ns: int | None = OPERATION_TIMEOUT_NS,
        retirement_timeout_ns: int | None = RETIREMENT_TIMEOUT_NS,
        observe: Callable[[str, int], None] | None = None,
    ) -> None:
        if any(
            value is not None and (type(value) is not int or value <= 0)
            for value in (operation_timeout_ns, retirement_timeout_ns)
        ):
            raise PortalTlsError("PORTAL_TLS_POLICY")
        self.kernel, self.supervisor, self.clock = kernel, supervisor, supervisor.clock
        self.operation_ns, self.retirement_ns = operation_timeout_ns, retirement_timeout_ns
        self.job: _Job | None = None
        self.generation: str | None = None
        self.info: PairInfo | None = None
        self.next_attempt = 0
        self.fd_debt: dict[int, str] = {}
        self.launch_deadlines: dict[int, int] = {}
        self.births: list[kernel_types._HelperGroup] = []
        self.birth_retirements: dict[int, int] = {}
        self.spawn_uncertain = False
        self.closed = False
        self.held = "PORTAL_TLS_UNQUALIFIED_BUDGET"
        self.observe = observe
        self.observation_failed = False

    def _observe(self, event: str) -> None:
        """An optional passive read; its failure cannot change lifecycle custody.

        Raw native-clock endpoints include measurement overhead. Missing or failed
        observations cannot supply a production deadline or an exact child birth.
        """
        if self.observe is None:
            return
        try:
            now = self.clock.mono_ns()
            if type(now) is not int or now < 0:
                self.observation_failed = True
                return
            self.observe(event, now)
        except BaseException:  # noqa: BLE001 -- Passive telemetry cannot replace a real operation/error.
            self.observation_failed = True

    def qualified(self) -> bool:
        return self.operation_ns is not None and self.retirement_ns is not None

    def owns_job(self) -> bool:
        return self.job is not None or bool(self.births)

    def can_close(self) -> bool:
        return not self.owns_job() and not self.fd_debt and not self._spawn_unconfirmed()

    def _spawn_unconfirmed(self) -> bool:
        if self.qualified() and self.kernel._SPAWN_CLEANUP_DEBT:
            self.spawn_uncertain = True
        return self.spawn_uncertain

    def spawn_failed(self, failure: BaseException) -> None:
        """Retain actual Kernel uncertainty, never retry or signal its numeric debt."""
        now = self.clock.mono_ns()
        for group in tuple(self.births):
            if (
                group.pid is None
                and group.pidfd is None
                and not group.members
                and not group.uncertain
            ):
                # The actual Kernel refused before birth; there is no native
                # child/FD in this registered group to retire or signal.
                self.births.remove(group)
                self.birth_retirements.pop(id(group), None)
            elif self.retirement_ns is not None:
                self.birth_retirements.setdefault(id(group), now + self.retirement_ns)
        if vars(failure).get("spawn_cleanup_unconfirmed") or self._spawn_unconfirmed():
            self.spawn_uncertain = True
            self.unknown()

    def held_pids(self) -> set[int]:
        groups = [*self.births, *([] if self.job is None else [self.job.group])]
        return {pid for group in groups for pid in (group.pid, *group.members) if pid is not None}

    def unknown(self) -> None:
        self.held = "PORTAL_TLS_RETIREMENT_UNCONFIRMED"
        if self.job is not None:
            self.job.failed = True

    def ready(self, wall_ns: int) -> bool:
        return (
            not self.closed
            and self.qualified()
            and not self._spawn_unconfirmed()
            and not self.fd_debt
            and not self.births
            and (self.job is None or not (self.job.failed or self.job.cleanup_failed))
            and self.generation is not None
            and self.info is not None
            and wall_ns < self.info.not_after_ns
        )

    def _refresh(self) -> None:
        current = current_generation(self.kernel, self.clock)
        if current is None:
            return
        generation, info = current
        previous = self.generation
        if previous is not None and previous != generation:
            runtime = self.supervisor.services.get("portal")
            if runtime is not None and runtime.child is not None:
                # The original Runtime owner signals/reaps exactly its own child.
                self.supervisor._terminate(runtime, self.clock.mono_ns())
        # A failed native signal must retain the old generation so the next read
        # retries the original Runtime's reload rather than declaring it complete.
        self.generation, self.info, self.held = generation, info, ""
        self._observe("durable_pair_readback_confirmed")
        self.supervisor.logs.emit("portal", "TLS SHA256 " + info.sha256, self.clock.mono_ns())

    def tick(self, now: int, wall: int, *, stopping: bool) -> None:  # noqa: C901, PLR0911, PLR0912 -- One existing owner progresses or holds before a new birth.
        if self.closed or not self.qualified():
            return
        # Start this owner read/budget before refresh, never renew after it.
        now = self.clock.mono_ns()
        if self.job is not None:
            if self.job.retirement_ns is not None and now >= self.job.retirement_ns:
                self.unknown()
                return
            self.drain()
            now = self.clock.mono_ns()
            if self.job.failed or stopping or now >= self.job.deadline_ns:
                self.job.failed = True
                if self.job.retirement_ns is None:
                    if self.retirement_ns is None:
                        self.unknown()
                        return
                    self.job.retirement_ns = now + self.retirement_ns
                    self._observe("worker_retirement_requested")
                if self.clock.mono_ns() >= self.job.retirement_ns:
                    self.unknown()
                    return
                self.job.group.kill()
            return
        if self.fd_debt or self._spawn_unconfirmed():
            return
        if self.births or stopping or now < self.next_attempt:
            return
        try:
            self._refresh()
        except (OSError, ValueError):
            self.held = "PORTAL_TLS_UNAVAILABLE"
        wall = self.clock.wall_ns()
        due = renewal_due(self.info, wall)
        self.next_attempt = now + RECHECK_NS
        if not due:
            return
        if self.operation_ns is None:
            raise PortalTlsError("PORTAL_TLS_POLICY")
        group = self.kernel._HelperGroup()
        operation = _Job(group, now + self.operation_ns)
        self.job = operation  # Register the actual owner before the first fork.
        try:
            self._observe("worker_launch_entered")
            # Observation is passive but may take time: original admission stays
            # fresh after it, immediately before the first actual fork.
            Budget(
                self.clock,
                operation.deadline_ns,
                lambda: self.closed or self.supervisor.stopping_at is not None,
            ).remaining()
            child = self.kernel._fork_exec(
                (
                    str(PYTHON),
                    "-I",
                    "-B",
                    str(LIB / "portal_tls.py"),
                    "--worker",
                    str(operation.deadline_ns),
                ),
                Path("/"),
                {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/"},
                None,
                helper_group=group,
                track_pidfd=True,
            )
            operation.child = child
            self._observe("worker_fork_returned_upper")
            self.supervisor.selector.register(child.log_fd, selectors.EVENT_READ, self)
            operation.registered = True
        except BaseException as failure:
            self.spawn_failed(failure)
            operation.failed = True
            if group.pid is None:
                # No native child was born; the kernel retains any actual FD debt.
                self.job = None
            elif self.retirement_ns is not None:
                operation.retirement_ns = self.clock.mono_ns() + self.retirement_ns
            self.held = "PORTAL_TLS_START_UNAVAILABLE"
            raise

    def drain(self) -> None:
        operation = self.job
        if operation is None or operation.child is None or operation.child.log_fd < 0:
            return
        while True:
            try:
                part = os.read(operation.child.log_fd, FRAME_LIMIT + 1 - len(operation.output))
            except BlockingIOError:
                return
            if not part:
                return
            operation.output.extend(part)
            if len(operation.output) > FRAME_LIMIT:
                self.unknown()  # The clocked retirement stage owns every native signal.
                return

    def _retire_group(self, group: kernel_types._HelperGroup) -> int | None:
        if group.pid is None or not group.observe_terminal():
            return None
        group.capture()
        if group.members:
            group.kill()
            for pid in tuple(group.members):
                done, _status = os.waitpid(pid, os.WNOHANG)
                if done:
                    group.consumed(done)
            if group.members:
                return None
        leader = group.pid
        done, status = os.waitpid(leader, os.WNOHANG)
        if done != leader:
            return None
        group.consumed(done)
        group.close()
        return status

    def reap(self, now: int) -> None:  # noqa: C901, PLR0911, PLR0912, PLR0915 -- One registered native group/log/selector/FD retirement state machine.
        """Original Supervisor calls before generic waitpid; no held anchor is stolen."""
        now = self.clock.mono_ns()
        for group in tuple(self.births):
            if self.retirement_ns is None:
                self.unknown()
                continue
            deadline = self.birth_retirements.setdefault(id(group), now + self.retirement_ns)
            if self.clock.mono_ns() >= deadline:
                self.unknown()
                continue
            try:
                group.kill()
                if self.clock.mono_ns() >= deadline:
                    self.unknown()
                    continue
                if self._retire_group(group) is not None:
                    self.births.remove(group)
                    self.birth_retirements.pop(id(group), None)
            except (OSError, ValueError):
                group.uncertain = True
                self.unknown()
        operation = self.job
        if operation is None or operation.cleanup_failed:
            return
        if operation.retirement_ns is not None and self.clock.mono_ns() >= operation.retirement_ns:
            self.unknown()
            return
        self.drain()
        now = self.clock.mono_ns()
        if now >= operation.deadline_ns:
            operation.failed = True
        if operation.failed and operation.retirement_ns is None:
            if self.retirement_ns is None:
                self.unknown()
                return
            operation.retirement_ns = now + self.retirement_ns
            self._observe("worker_retirement_requested")
        if operation.retirement_ns is not None and self.clock.mono_ns() >= operation.retirement_ns:
            self.unknown()
            return
        if operation.failed:
            operation.group.kill()
        if operation.retirement_ns is not None and self.clock.mono_ns() >= operation.retirement_ns:
            self.unknown()
            return
        try:
            status = self._retire_group(operation.group)
        except (OSError, ValueError):
            self.unknown()
            return
        if status is None:
            if operation.retirement_ns is not None and now >= operation.retirement_ns:
                self.unknown()
            return
        operation.wait_status = status
        self.drain()
        failure: BaseException | None = None
        child = operation.child
        if child is not None:
            if operation.registered:
                try:
                    self.supervisor.selector.unregister(child.log_fd)
                except BaseException as error:  # noqa: BLE001 -- Selector refusal cannot skip independent actual FDs.
                    failure = error
                else:
                    operation.registered = False
            for name in ("log_fd", "ready_fd", "pid_fd"):
                descriptor = getattr(child, name)
                if descriptor is None or descriptor < 0:
                    continue
                setattr(child, name, -1 if name == "log_fd" else None)
                try:
                    os.close(descriptor)
                except OSError as error:
                    self.fd_debt[descriptor] = "close attempted; native retirement unconfirmed"
                    if failure is None:
                        failure = error
        if failure is not None:
            operation.cleanup_failed = True
            self.unknown()
            return
        self._observe("worker_reap_drain_fd_complete")
        success = not operation.failed and os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0
        self.job = None
        if success:
            try:
                value = _object(bytes(operation.output).strip())
                if set(value) != {"sha256", "not_after_ns"}:
                    raise PortalTlsError("PORTAL_TLS_WORKER_REPLY")
                self._refresh()  # Read/validate actual Root files from the original child job.
            except (OSError, ValueError):
                self.held = "PORTAL_TLS_UNAVAILABLE"
        else:
            self.held = "PORTAL_TLS_UNAVAILABLE"

    def lease(self) -> int:
        if (
            not self.ready(self.clock.wall_ns())
            or self.generation is None
            or self.operation_ns is None
        ):
            raise PortalTlsError("PORTAL_TLS_NOT_READY")
        deadline = self.clock.mono_ns() + self.operation_ns
        self._observe("sealed_bundle_entered")
        descriptor = sealed_bundle(
            self.kernel,
            self.clock,
            self.generation,
            Budget(
                self.clock, deadline, lambda: self.closed or self.supervisor.stopping_at is not None
            ),
        )
        self.fd_debt[descriptor] = "owned per-launch native readonly FD"
        self.launch_deadlines[descriptor] = deadline
        self._observe("sealed_bundle_lease_registered")
        return descriptor

    def release(self, descriptor: int) -> None:
        if self.fd_debt.get(descriptor) != "owned per-launch native readonly FD":
            raise PortalTlsError("PORTAL_TLS_FD_CUSTODY")
        self.launch_deadlines.pop(descriptor, None)
        self.fd_debt[descriptor] = "close attempted; native retirement unconfirmed"
        os.close(descriptor)
        del self.fd_debt[descriptor]

    def before_portal_birth(self, descriptor: int) -> kernel_types._HelperGroup:
        if self.births or (
            self.fd_debt and any("unconfirmed" in value for value in self.fd_debt.values())
        ):
            raise PortalTlsError("PORTAL_TLS_BIRTH_UNCONFIRMED")
        deadline = self.launch_deadlines.get(descriptor)
        if (
            deadline is None
            or self.fd_debt.get(descriptor) != "owned per-launch native readonly FD"
        ):
            raise PortalTlsError("PORTAL_TLS_FD_CUSTODY")
        budget = Budget(
            self.clock, deadline, lambda: self.closed or self.supervisor.stopping_at is not None
        )
        budget.remaining()
        group = self.kernel._HelperGroup()
        self.births.append(group)
        try:
            budget.remaining()
        except BaseException:
            # No fork has been called; this registered group has no native birth.
            self.births.remove(group)
            raise
        return group

    def transfer_portal_birth(self, group: kernel_types._HelperGroup) -> None:
        """The original Runtime now owns the actual unreaped child; transfer before FD close."""
        if group not in self.births or group.pid is None:
            raise PortalTlsError("PORTAL_TLS_BIRTH_CUSTODY")
        self._observe("portal_birth_transfer_entered_upper")
        descriptor, group.pidfd = group.pidfd, None
        group.pid, group.bound = None, False  # Numeric authority moved to the actual Runtime.
        self.births.remove(group)
        self.birth_retirements.pop(id(group), None)
        if descriptor is not None:
            self.fd_debt[descriptor] = "close attempted; native retirement unconfirmed"
            os.close(descriptor)
            del self.fd_debt[descriptor]
        self._observe("portal_birth_transfer_fd_complete")

    def close(self) -> None:
        self.closed = True
        if self.job is None and not self.births:
            if self.fd_debt or self._spawn_unconfirmed():
                raise PortalTlsError("PORTAL_TLS_FD_RETIREMENT_UNCONFIRMED")
            self._observe("owner_close_complete")
            return
        if self.retirement_ns is None:
            raise PortalTlsError("PORTAL_TLS_RETIREMENT_UNQUALIFIED")
        deadline = self.clock.mono_ns() + self.retirement_ns
        if self.job is not None:
            self.job.failed = True
            if self.job.retirement_ns is None:
                self.job.retirement_ns = deadline
                self._observe("worker_retirement_requested")
            deadline = min(deadline, self.job.retirement_ns)
        for group in self.births:
            deadline = min(deadline, self.birth_retirements.setdefault(id(group), deadline))
        while self.owns_job():
            now = self.clock.mono_ns()
            if now >= deadline:
                self.unknown()
                raise PortalTlsError("PORTAL_TLS_RETIREMENT_UNCONFIRMED")
            self.reap(now)
            if not self.owns_job():
                break
            if now >= deadline:
                raise PortalTlsError("PORTAL_TLS_RETIREMENT_UNCONFIRMED")
            select.select([], [], [], min(0.05, (deadline - now) / NS))
        if self.fd_debt or self._spawn_unconfirmed():
            raise PortalTlsError("PORTAL_TLS_FD_RETIREMENT_UNCONFIRMED")
        self._observe("owner_close_complete")


def _main(arguments: Sequence[str]) -> int:
    """Internal fixed worker ABI; no key, path, credential or trust-store option."""
    if (
        len(arguments) != _WORKER_ARGUMENTS
        or arguments[0] != "--worker"
        or not arguments[1].isascii()
        or not arguments[1].isdigit()
        or len(arguments[1]) > _DEADLINE_DIGITS
        or os.getresuid() != (0, 0, 0)
    ):
        return 78
    # Fixed immutable IMAGE module import; no cwd, environment or caller module path.
    import importlib.util

    specification = importlib.util.spec_from_file_location(
        "_portal_tls_image", LIB / "supervisor_image.py"
    )
    if specification is None or specification.loader is None:
        return 78
    image = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = image
    specification.loader.exec_module(image)
    kernel = image.load_kernel()
    stopped = False

    def stop(_number: int, _frame: object) -> None:
        nonlocal stopped
        stopped = True

    previous = {number: signal.signal(number, stop) for number in (signal.SIGTERM, signal.SIGINT)}
    try:
        result = worker(kernel, Budget(kernel.NativeClock(), int(arguments[1]), lambda: stopped))
        sys.stdout.buffer.write(
            _canonical({"sha256": result.sha256, "not_after_ns": result.not_after_ns}) + b"\n"
        )
        sys.stdout.buffer.flush()
    except BaseException:  # noqa: BLE001 -- Internal worker must never print a private/backend traceback.
        return 78
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
