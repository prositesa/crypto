"""Explicit one-time Root sbweb TLS setup; normal startup never calls this module.

The Root initialization command supplies its existing held metadata and bounded
root.sock exchange. Server private material is created and retained only here;
the 1010 owner receives a public CSR and returns public certificates. Root's web
child loads key.pem through a held FD before dropping to1012 (safebox_web ABI).
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Fixed IMAGE helper, composed only by the explicit Root initialization command.
import json
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping

TLS_ROOT: Final = Path("/data/sb/trust/sbweb-tls")
_LIMIT: Final = 65_536
_KEY_LIMIT: Final = 4096
_CSR_LIMIT: Final = 4096
_DIRECTORY_MODE: Final = 0o700
_PENDING_LINKS: Final = 2
_NAMES: Final = frozenset(
    {
        "setup.json",
        "setup.json.pending",
        "key.pem",
        "key.pem.pending",
        "csr.pem",
        "csr.pem.pending",
        "cert.pem",
        "cert.pem.pending",
        "ca.pem",
        "ca.pem.pending",
    }
)
_SETUP_FORMAT: Final = "trader.sbweb-tls-files.v1"
_REQUEST_FORMAT: Final = "trader.sbweb-tls-init-request.v1"
_RESULT_FORMAT: Final = "trader.sbweb-tls-init-result.v1"


class TlsSetupRefused(ValueError):  # noqa: N818 -- Fixed explicit Root setup caller ABI.
    """Fixed, secret-free explicit setup refusal; never a readiness claim."""


class Exchange(Protocol):
    def initialize(
        self,
        payload: Mapping[str, object],
        descriptors: tuple[int, ...],
        *,
        deadline_ns: int,
    ) -> Mapping[str, object]: ...


@dataclass(frozen=True, slots=True)
class TlsSetupResult:
    state_id: str
    intent_sha256: str
    ca_sha256: str
    certificate_sha256: str
    not_after_ns: int
    vault_generation: int


def _identity(info: os.stat_result) -> tuple[int, ...]:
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


def _directory_identity(info: os.stat_result) -> tuple[int, ...]:
    # Our own child publications change directory times; ownership and object do not.
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid)


def _deadline(deadline_ns: int) -> None:
    from trader_safebox.vault.clock import SystemClock  # noqa: PLC0415 -- The explicit setup runs only in the selected isolated SafeBox interpreter.

    if type(deadline_ns) is not int or SystemClock().monotonic_ns() >= deadline_ns:
        raise TlsSetupRefused("TLS_SETUP_DEADLINE")


class _Directory:
    """Held no-follow ancestry and final directory, no pathname-based secret opens."""

    def __init__(self, path: Path, *, owner: tuple[int, int]) -> None:
        self.fds: list[int] = []
        self.entries: list[tuple[int, str, int, tuple[int, ...]]] = []
        self.owner = owner
        try:
            parent = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            self.fds.append(parent)
            for index, part in enumerate(path.parts[1:]):
                last = index == len(path.parts) - 2
                if last:
                    try:
                        os.mkdir(part, 0o700, dir_fd=parent)
                        os.fsync(parent)
                    except FileExistsError:
                        pass
                descriptor = os.open(
                    part,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=parent,
                )
                self.fds.append(descriptor)
                info = os.fstat(descriptor)
                if (
                    not stat.S_ISDIR(info.st_mode)
                    or info.st_uid not in {0, owner[0]}
                    or info.st_mode & 0o022
                    or (
                        last
                        and (
                            (info.st_uid, info.st_gid) != owner
                            or stat.S_IMODE(info.st_mode) != _DIRECTORY_MODE
                        )
                    )
                ):
                    raise TlsSetupRefused("TLS_SETUP_DIRECTORY")  # noqa: TRY301 -- Independently close every already-held ancestor FD.
                self.entries.append((parent, part, descriptor, _directory_identity(info)))
                parent = descriptor
            self.fd = parent
            self.anchor = _directory_identity(os.fstat(parent))
            self.check()
        except BaseException:
            self.close()
            raise

    @classmethod
    def from_fd(cls, descriptor: int, *, owner: tuple[int, int]) -> _Directory:
        """Private held-directory transaction seam; Linux tests use owned DATA FDs.

        Production never selects this seam: initialize opens the complete fixed
        ancestry. It exercises the same actual no-follow file publication code,
        not a replacement OS or a claim about native Root path authorization.
        """
        info = os.fstat(descriptor)
        if (
            not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != owner
            or stat.S_IMODE(info.st_mode) != _DIRECTORY_MODE
        ):
            raise TlsSetupRefused("TLS_SETUP_DIRECTORY")
        result = cls.__new__(cls)
        result.owner = owner
        result.fd = os.dup(descriptor)
        result.fds = [result.fd]
        result.entries = []
        result.anchor = _directory_identity(info)
        try:
            result.check()
        except BaseException:
            result.close()
            raise
        return result

    def check(self) -> None:
        if _directory_identity(os.fstat(self.fd)) != self.anchor:
            raise TlsSetupRefused("TLS_SETUP_DIRECTORY_CHANGED")
        for parent, name, descriptor, before in self.entries:
            if (
                _directory_identity(os.fstat(descriptor)) != before
                or _directory_identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
                != before
            ):
                raise TlsSetupRefused("TLS_SETUP_DIRECTORY_CHANGED")
        if set(os.listdir(self.fd)) - _NAMES:  # noqa: PTH208 -- An actual held directory FD, never a pathname reopen.
            raise TlsSetupRefused("TLS_SETUP_FOREIGN_ENTRY")

    def close(self) -> None:
        primary = sys.exception()
        errors: list[OSError] = []
        for descriptor in reversed(self.fds):
            try:
                os.close(descriptor)
            except OSError as error:
                errors.append(error)
        self.fds.clear()
        if errors:
            debt = BaseExceptionGroup("TLS_SETUP_FD_RETIREMENT", errors)
            if primary is not None:
                raise primary from debt
            raise TlsSetupRefused("TLS_SETUP_FD_RETIREMENT") from debt

    def read(self, name: str, *, mode: int, links: tuple[int, ...] = (1,)) -> bytes | None:
        self.check()
        try:
            descriptor = os.open(
                name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=self.fd
            )
        except FileNotFoundError:
            return None
        try:
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_nlink not in links
                or (before.st_uid, before.st_gid) != self.owner
                or stat.S_IMODE(before.st_mode) != mode
                or not 0 < before.st_size <= _LIMIT
            ):
                raise TlsSetupRefused("TLS_SETUP_FILE")
            raw = os.pread(descriptor, _LIMIT + 1, 0)
            if (
                len(raw) != before.st_size
                or _identity(os.fstat(descriptor)) != _identity(before)
                or _identity(os.stat(name, dir_fd=self.fd, follow_symlinks=False))
                != _identity(before)
            ):
                raise TlsSetupRefused("TLS_SETUP_FILE_CHANGED")
            return raw
        finally:
            os.close(descriptor)

    def publish(self, name: str, raw: bytes, *, mode: int) -> None:
        """Publish without overwrite; resume only a byte-identical fixed pending inode.

        A crash after link but before pending-name removal is recognized by the
        actual common inode and exact two-link count. Unknown/partial writes stay
        refused and retained; no deletion/rotation repairs an uncertain key.
        """
        pending = name + ".pending"
        current = self.read(name, mode=mode, links=(1, 2))
        staged = self.read(pending, mode=mode, links=(1, 2))
        if (current is not None and current != raw) or (staged is not None and staged != raw):
            raise TlsSetupRefused("TLS_SETUP_EXISTS_DIFFERENT")
        if current is None and staged is None:
            descriptor = os.open(
                pending,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                mode,
                dir_fd=self.fd,
            )
            try:
                os.fchmod(descriptor, mode)
                offset = 0
                while offset < len(raw):
                    count = os.write(descriptor, raw[offset:])
                    if count <= 0:
                        raise TlsSetupRefused("TLS_SETUP_WRITE")
                    offset += count
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            os.fsync(self.fd)
            staged = self.read(pending, mode=mode)
            if staged != raw:
                raise TlsSetupRefused("TLS_SETUP_WRITE")
        if current is None:
            os.link(pending, name, src_dir_fd=self.fd, dst_dir_fd=self.fd, follow_symlinks=False)
            os.fsync(self.fd)
        if staged is not None:
            one = os.stat(pending, dir_fd=self.fd, follow_symlinks=False)
            two = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            if _identity(one) != _identity(two) or one.st_nlink != _PENDING_LINKS:
                raise TlsSetupRefused("TLS_SETUP_PENDING_CHANGED")
            os.unlink(pending, dir_fd=self.fd)
            os.fsync(self.fd)
        if self.read(name, mode=mode) != raw:
            raise TlsSetupRefused("TLS_SETUP_READBACK")
        # Also complete directory durability on a same-state retry after the
        # prior process disappeared between its final unlink and directory fsync.
        os.fsync(self.fd)


def _key_and_csr(directory: _Directory) -> tuple[bytes, str]:
    from cryptography import x509  # noqa: PLC0415 -- Explicit Root setup operation only; no crypto/key work at import.
    from cryptography.hazmat.primitives import hashes, serialization  # noqa: PLC0415
    from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415

    raw = directory.read("key.pem", mode=0o600, links=(1, 2))
    pending = directory.read("key.pem.pending", mode=0o600, links=(1, 2))
    key: object = None
    try:
        if raw is None and pending is None:
            if set(os.listdir(directory.fd)) - {  # noqa: PTH208 -- Actual held directory census before creating a private key.
                "setup.json",
                "setup.json.pending",
            }:
                raise TlsSetupRefused("TLS_SETUP_KEY_MISSING")
            key = ec.generate_private_key(ec.SECP256R1())
            raw = key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        else:
            raw = raw if raw is not None else pending
            if raw is None or len(raw) > _KEY_LIMIT:
                raise TlsSetupRefused("TLS_SETUP_KEY")
            key = serialization.load_pem_private_key(raw, password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(
            key.curve, ec.SECP256R1
        ):
            raise TlsSetupRefused("TLS_SETUP_KEY")
        if (
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
            != raw
        ):
            raise TlsSetupRefused("TLS_SETUP_KEY")
        directory.publish("key.pem", raw, mode=0o600)
        csr_raw = directory.read("csr.pem", mode=0o400, links=(1, 2))
        csr_pending = directory.read("csr.pem.pending", mode=0o400, links=(1, 2))
        if csr_raw is None and csr_pending is None:
            if set(os.listdir(directory.fd)) & {  # noqa: PTH208 -- Losing a previously published CSR cannot silently create a new transaction.
                "ca.pem",
                "ca.pem.pending",
                "cert.pem",
                "cert.pem.pending",
            }:
                raise TlsSetupRefused("TLS_SETUP_CSR_MISSING")
            # Empty subject: authority is the CA's fixed IP SAN profile, not CSR names.
            csr = (
                x509.CertificateSigningRequestBuilder()
                .subject_name(x509.Name([]))
                .sign(key, hashes.SHA256())
            )
            csr_raw = csr.public_bytes(serialization.Encoding.PEM)
        else:
            csr_raw = csr_raw if csr_raw is not None else csr_pending
            if csr_raw is None or len(csr_raw) > _CSR_LIMIT:
                raise TlsSetupRefused("TLS_SETUP_CSR")
            csr = x509.load_pem_x509_csr(csr_raw)
        shape = (serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        if (
            csr.public_bytes(serialization.Encoding.PEM) != csr_raw
            or not csr.is_signature_valid
            or csr.public_key().public_bytes(*shape) != key.public_key().public_bytes(*shape)
        ):
            raise TlsSetupRefused("TLS_SETUP_CSR")
        # ECDSA signatures vary: retain this public CSR before the vault commit so
        # a lost reply resumes the same authenticated request, never a new leaf.
        directory.publish("csr.pem", csr_raw, mode=0o400)
        return raw, csr_raw.decode("ascii")
    finally:
        key = None


def _answer(
    value: Mapping[str, object], *, state_id: str, intent_sha256: str, csr: str
) -> tuple[bytes, bytes, TlsSetupResult]:
    from trader_safebox.vault.clock import SystemClock  # noqa: PLC0415 -- Explicit selected-interpreter operation only.
    from trader_safebox.vault.tls_ca import (  # noqa: PLC0415 -- Public fixed-profile validation; no private CA capability is exported.
        TlsCaError,
        validate_public_certificates,
    )

    fields = {
        "format",
        "result",
        "state_id",
        "intent_sha256",
        "csr_sha256",
        "ca_pem",
        "certificate_pem",
        "ca_sha256",
        "certificate_sha256",
        "not_after_ns",
        "vault_generation",
    }
    if (
        set(value) != fields
        or value["format"] != _RESULT_FORMAT
        or value["result"] != "PROVISIONED"
        or value["state_id"] != state_id
        or value["intent_sha256"] != intent_sha256
        or type(value["ca_pem"]) is not str
        or type(value["certificate_pem"]) is not str
        or type(value["ca_sha256"]) is not str
        or type(value["certificate_sha256"]) is not str
        or type(value["not_after_ns"]) is not int
        or type(value["vault_generation"]) is not int
        or value["vault_generation"] < 0
    ):
        raise TlsSetupRefused("TLS_SETUP_REPLY")
    try:
        info = validate_public_certificates(
            value["ca_pem"], value["certificate_pem"], csr, SystemClock()
        )
    except TlsCaError:
        raise TlsSetupRefused("TLS_SETUP_REPLY") from None
    if (
        info.ca_sha256 != value["ca_sha256"]
        or info.certificate_sha256 != value["certificate_sha256"]
        or info.csr_sha256 != value["csr_sha256"]
        or info.not_after_ns != value["not_after_ns"]
    ):
        raise TlsSetupRefused("TLS_SETUP_REPLY")
    result = TlsSetupResult(
        state_id,
        intent_sha256,
        info.ca_sha256,
        info.certificate_sha256,
        info.not_after_ns,
        value["vault_generation"],
    )
    return value["ca_pem"].encode("ascii"), value["certificate_pem"].encode("ascii"), result


def _initialize_held(
    directory: _Directory,
    exchange: Exchange,
    descriptors: tuple[int, ...],
    *,
    state_id: str,
    intent_sha256: str,
    deadline_ns: int,
) -> TlsSetupResult:
    """Filesystem transaction; tests use a temporary declared DATA directory only."""
    _deadline(deadline_ns)
    key_pem = None
    try:
        binding = (
            json.dumps(
                {"format": _SETUP_FORMAT, "state_id": state_id, "intent_sha256": intent_sha256},
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            ).encode("ascii")
            + b"\n"
        )
        # No existing key/cert is adopted without this identical Root intent.
        present = set(os.listdir(directory.fd))  # noqa: PTH208 -- Retained directory FD custody.
        if present and "setup.json" not in present and "setup.json.pending" not in present:
            raise TlsSetupRefused("TLS_SETUP_UNBOUND_FILES")
        directory.publish("setup.json", binding, mode=0o400)
        _deadline(deadline_ns)
        key_pem, csr = _key_and_csr(directory)
        _deadline(deadline_ns)
        answer = exchange.initialize(
            {
                "format": _REQUEST_FORMAT,
                "operation": "tls.initialize",
                "state_id": state_id,
                "intent_sha256": intent_sha256,
                "csr_pem": csr,
            },
            descriptors,
            deadline_ns=deadline_ns,
        )
        _deadline(deadline_ns)
        ca_pem, cert_pem, result = _answer(
            answer,
            state_id=state_id,
            intent_sha256=intent_sha256,
            csr=csr,
        )
        if directory.read("key.pem", mode=0o600) != key_pem:
            raise TlsSetupRefused("TLS_SETUP_KEY_CHANGED")
        directory.publish("ca.pem", ca_pem, mode=0o400)
        directory.publish("cert.pem", cert_pem, mode=0o400)
        directory.check()
        _deadline(deadline_ns)
        return result
    finally:
        key_pem = None


def _initialize_at(
    directory_path: Path,
    exchange: Exchange,
    descriptors: tuple[int, ...],
    *,
    state_id: str,
    intent_sha256: str,
    owner: tuple[int, int],
    deadline_ns: int,
) -> TlsSetupResult:
    """Production's full held-path opening, followed by the common transaction."""
    _deadline(deadline_ns)
    directory = _Directory(directory_path, owner=owner)
    try:
        return _initialize_held(
            directory,
            exchange,
            descriptors,
            state_id=state_id,
            intent_sha256=intent_sha256,
            deadline_ns=deadline_ns,
        )
    finally:
        directory.close()


def initialize(
    exchange: Exchange, descriptors: tuple[int, ...], *, deadline_ns: int
) -> TlsSetupResult:
    """Only the explicit original native Root command calls this, before normal prepare.

    It does not write STATE, initialize the database, start a listener, rotate
    certificates, or mark any phase/slot healthy. Successful setup is followed
    by the unchanged safebox_web.validate_setup at normal startup.
    """
    from trader_safebox.vault.init_owner import held_metadata  # noqa: PLC0415 -- The selected verified SafeBox interpreter supplies the original held-record codec.

    if sys.platform != "linux" or os.getresuid() != (0,) * 3 or os.getresgid() != (0,) * 3:
        raise TlsSetupRefused("TLS_SETUP_NATIVE_ROOT")
    held = held_metadata(descriptors)
    try:
        result = _initialize_at(
            TLS_ROOT,
            exchange,
            descriptors,
            state_id=held.intent.state_id,
            intent_sha256=held.intent_sha256,
            owner=(0, 0),
            deadline_ns=deadline_ns,
        )
        if held_metadata(descriptors) != held:
            raise TlsSetupRefused("TLS_SETUP_METADATA_CHANGED")  # noqa: TRY301 -- All external native exceptions share one data-free refusal boundary.
    except TlsSetupRefused:
        raise
    except (OSError, ValueError, TypeError):
        raise TlsSetupRefused("TLS_SETUP_REFUSED") from None
    else:
        return result
