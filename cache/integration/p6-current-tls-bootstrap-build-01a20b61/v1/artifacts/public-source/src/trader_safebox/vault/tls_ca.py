"""Explicit SI9 TLS CA initialization in the authenticated SafeBox vault.

The admitted Root owner verifies the existing SI9 binding and three held metadata
FDs before calling this module. Root creates/retains the server private key; only
its public P-256 CSR arrives here. This module never exports a CA private holder,
creates a server key, publishes files, grants admission or runs on ordinary start.

The CA subject and path length are fixed engineering literals. Trust constraints,
20 calendar years, and the fixed sbweb 365-day profile come from SI design 4.8.
Atomic storage precedes Root's no-overwrite publication. A same-state retry uses
identical stored public certificates; a different request or partial vault rows
refuse. Rotation and renewal are separate operations, never implicit repair here.
"""

from __future__ import annotations

import datetime
import hashlib
import ipaddress
import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, NoReturn, cast

from trader_safebox.vault.secret import Secret
from trader_safebox.vault.state_binding import read_binding

if TYPE_CHECKING:
    from cryptography import x509
    from cryptography.hazmat.primitives.asymmetric import ec

    from trader_safebox.gate.portal import Leaf
    from trader_safebox.vault.clock import Clock
    from trader_safebox.vault.filevault import FileVault

CA_PRIVATE_ENTRY: Final = "si9_tls_ca_private_v1"
CA_CERTIFICATE_ENTRY: Final = "si9_tls_ca_certificate_v1"
PUBLIC_RECORD_ENTRY: Final = "si9_tls_public_v1"
ENTRIES: Final = (CA_PRIVATE_ENTRY, CA_CERTIFICATE_ENTRY, PUBLIC_RECORD_ENTRY)
CA_COMMON_NAME: Final = "trader-sbox private CA"
SBWEB_COMMON_NAME: Final = "trader-sbweb"
PERMITTED_NETWORKS: Final = (
    ipaddress.IPv4Network("172.31.0.0/16"),
    ipaddress.IPv4Network("10.77.0.0/24"),
)
SBWEB_IP: Final = ipaddress.IPv4Address("172.31.2.2")
CA_YEARS: Final = 20
LEAF_VALIDITY: Final = datetime.timedelta(days=365)
BACKDATE: Final = datetime.timedelta(minutes=5)
CSR_MAX_BYTES: Final = 4096
RECORD_MAX_BYTES: Final = 16384
CERTIFICATE_MAX_BYTES: Final = 65536
PRIVATE_MAX_BYTES: Final = 4096
_NS_PER_S: Final = 1_000_000_000
_MAX_UTC_NS: Final = 2**64 - 1
_FEBRUARY: Final = 2
_LEAP_DAY: Final = 29
_FEBRUARY_END: Final = 28
_SHA256: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)
_STATE_ID: Final = re.compile(r"[0-9a-f]{32}", re.ASCII)
_RECORD_FORMAT: Final = "trader.sbox-tls-public.v1"
_RECORD_FIELDS: Final = frozenset(
    {"format", "state_id", "intent_sha256", "csr_sha256", "created_utc_ns", "leaf_pem"}
)
_REFUSED: Final = "TLS_CA_REFUSED"
_NO_EXPORT: Final = "TLS CA owner cannot be copied or pickled"


class TlsCaError(ValueError):
    """A fixed refusal, never a secret, backend error, CSR or initialization receipt."""


@dataclass(frozen=True, slots=True)
class TlsInitRequest:
    """Public correlated DATA; the actual admitted Root/binding owner supplies authority."""

    state_id: str
    intent_sha256: str
    csr_pem: str

    def __post_init__(self) -> None:
        if (
            type(self.state_id) is not str
            or _STATE_ID.fullmatch(self.state_id) is None
            or self.state_id == "0" * 32
            or type(self.intent_sha256) is not str
            or _SHA256.fullmatch(self.intent_sha256) is None
            or type(self.csr_pem) is not str
            or not self.csr_pem.isascii()
            or not 0 < len(self.csr_pem) <= CSR_MAX_BYTES
        ):
            raise TlsCaError(_REFUSED)


@dataclass(frozen=True, slots=True)
class TlsCertificates:
    """Public output only; never a private key, signer, READY word or slot approval."""

    ca_pem: str
    certificate_pem: str
    ca_sha256: str
    certificate_sha256: str
    csr_sha256: str
    not_after_ns: int
    vault_generation: int
    created: bool


@dataclass(frozen=True, slots=True)
class CaCertificateInfo:
    """Validated public policy facts, never transport or trust authority."""

    ca_sha256: str
    not_after_ns: int


@dataclass(frozen=True, slots=True)
class CertificateInfo:
    """Verified public response facts for Root's no-overwrite publication boundary."""

    ca_sha256: str
    certificate_sha256: str
    csr_sha256: str
    not_after_ns: int


def _now(clock: Clock) -> tuple[int, datetime.datetime]:
    value = clock.now_utc_ns()
    if type(value) is not int or not 0 <= value <= _MAX_UTC_NS:
        raise TlsCaError(_REFUSED)
    try:
        result = datetime.datetime.fromtimestamp(value // _NS_PER_S, tz=datetime.UTC)
    except (OverflowError, OSError, ValueError):
        raise TlsCaError(_REFUSED) from None
    return value, result


def _twenty_years(value: datetime.datetime) -> datetime.datetime:
    try:
        return value.replace(year=value.year + CA_YEARS)
    except ValueError:
        # The only valid-date exception within the admitted range is February 29.
        if value.month != _FEBRUARY or value.day != _LEAP_DAY:
            raise TlsCaError(_REFUSED) from None
        return value.replace(year=value.year + CA_YEARS, day=_FEBRUARY_END)


def _public_der(key: ec.EllipticCurvePublicKey) -> bytes:
    from cryptography.hazmat.primitives.serialization import (  # noqa: PLC0415 -- Crypto loads only for this explicit operation.
        Encoding,
        PublicFormat,
    )

    return key.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)


def _csr(csr_pem: str) -> tuple[ec.EllipticCurvePublicKey, str]:
    from cryptography import x509  # noqa: PLC0415 -- Explicit operation boundary.
    from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415 -- Explicit operation boundary.
    from cryptography.hazmat.primitives.serialization import Encoding  # noqa: PLC0415 -- Explicit operation boundary.

    try:
        csr = x509.load_pem_x509_csr(csr_pem.encode("ascii"))
        key = csr.public_key()
        if (
            not csr.is_signature_valid
            or csr.public_bytes(Encoding.PEM).decode("ascii") != csr_pem
            or not isinstance(key, ec.EllipticCurvePublicKey)
            or not isinstance(key.curve, ec.SECP256R1)
        ):
            raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Foreign crypto failures share a fixed refusal.
        digest = hashlib.sha256(csr.public_bytes(Encoding.DER)).hexdigest()
    except Exception:  # noqa: BLE001 -- Never render a CSR or backend error.
        raise TlsCaError(_REFUSED) from None
    return key, digest


def _usage(*, ca: bool) -> x509.KeyUsage:
    from cryptography import x509  # noqa: PLC0415 -- Explicit operation boundary.

    return x509.KeyUsage(
        digital_signature=not ca,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        key_cert_sign=ca,
        crl_sign=ca,
        encipher_only=False,
        decipher_only=False,
    )


def _ca_profile(public: ec.EllipticCurvePublicKey) -> tuple[tuple[x509.ExtensionType, bool], ...]:
    from cryptography import x509  # noqa: PLC0415 -- Explicit operation boundary.

    return (
        (x509.BasicConstraints(ca=True, path_length=0), True),
        (_usage(ca=True), True),
        (
            x509.NameConstraints(
                permitted_subtrees=[x509.IPAddress(net) for net in PERMITTED_NETWORKS],
                excluded_subtrees=None,
            ),
            True,
        ),
        (x509.SubjectKeyIdentifier.from_public_key(public), False),
    )


def _leaf_profile(issuer: ec.EllipticCurvePublicKey) -> tuple[tuple[x509.ExtensionType, bool], ...]:
    from cryptography import x509  # noqa: PLC0415 -- Explicit operation boundary.
    from cryptography.x509.oid import ExtendedKeyUsageOID  # noqa: PLC0415 -- Explicit operation boundary.

    return (
        (x509.SubjectAlternativeName([x509.IPAddress(SBWEB_IP)]), False),
        (x509.BasicConstraints(ca=False, path_length=None), True),
        (_usage(ca=False), True),
        (x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False),
        (x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer), False),
    )


def _subject(common_name: str) -> x509.Name:
    from cryptography import x509  # noqa: PLC0415 -- Explicit operation boundary.
    from cryptography.x509.oid import NameOID  # noqa: PLC0415 -- Explicit operation boundary.

    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])


def _certificate(
    key: ec.EllipticCurvePrivateKey,
    public: ec.EllipticCurvePublicKey,
    *,
    now: datetime.datetime,
    ca: bool,
) -> x509.Certificate:
    from cryptography import x509  # noqa: PLC0415 -- Explicit operation boundary.
    from cryptography.hazmat.primitives import hashes  # noqa: PLC0415 -- Explicit operation boundary.

    before = now - BACKDATE
    after = _twenty_years(before) if ca else before + LEAF_VALIDITY
    builder = (
        x509.CertificateBuilder()
        .subject_name(_subject(CA_COMMON_NAME if ca else SBWEB_COMMON_NAME))
        .issuer_name(_subject(CA_COMMON_NAME))
        .public_key(public)
        .serial_number(x509.random_serial_number())
        .not_valid_before(before)
        .not_valid_after(after)
    )
    for extension, critical in _ca_profile(public) if ca else _leaf_profile(key.public_key()):
        builder = builder.add_extension(extension, critical=critical)
    return builder.sign(key, hashes.SHA256())


def _canonical(value: dict[str, str | int]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _new_material(
    request: TlsInitRequest,
    public: ec.EllipticCurvePublicKey,
    csr_sha256: str,
    now_ns: int,
    now: datetime.datetime,
) -> tuple[Secret, Secret, Secret]:
    from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415 -- Explicit operation boundary.
    from cryptography.hazmat.primitives.serialization import (  # noqa: PLC0415 -- Explicit operation boundary.
        Encoding,
        NoEncryption,
        PrivateFormat,
    )

    key = None
    private = certificate = record = None
    complete = False
    try:
        key = ec.generate_private_key(ec.SECP256R1())
        ca = _certificate(key, key.public_key(), now=now, ca=True)
        leaf = _certificate(key, public, now=now, ca=False)
        private = Secret(key.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption()))
        certificate = Secret(ca.public_bytes(Encoding.PEM))
        record = Secret(
            _canonical(
                {
                    "format": _RECORD_FORMAT,
                    "state_id": request.state_id,
                    "intent_sha256": request.intent_sha256,
                    "csr_sha256": csr_sha256,
                    "created_utc_ns": now_ns,
                    "leaf_pem": leaf.public_bytes(Encoding.PEM).decode("ascii"),
                }
            )
        )
        complete = True
    except Exception:  # noqa: BLE001 -- Never retain a private backend error or render key material.
        raise TlsCaError(_REFUSED) from None
    finally:
        key = None
        if not complete:
            for secret in (private, certificate, record):
                if secret is not None:
                    secret.wipe()
    return private, certificate, record


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for name, item in pairs:
        if name in value:
            raise TlsCaError(_REFUSED)
        value[name] = item
    return value


def _not_number(_text: str) -> NoReturn:
    raise TlsCaError(_REFUSED)


@dataclass(frozen=True, slots=True)
class _PublicRecord:
    state_id: str
    intent_sha256: str
    csr_sha256: str
    created_utc_ns: int
    leaf_pem: str


def _public_record(raw: bytes) -> _PublicRecord:
    try:
        value: object = json.loads(
            raw.decode("ascii"),
            object_pairs_hook=_pairs,
            parse_float=_not_number,
            parse_constant=_not_number,
        )
        if (
            not isinstance(value, dict)
            or set(value) != _RECORD_FIELDS
            or value["format"] != _RECORD_FORMAT
            or type(value["state_id"]) is not str
            or _STATE_ID.fullmatch(value["state_id"]) is None
            or value["state_id"] == "0" * 32
            or type(value["intent_sha256"]) is not str
            or _SHA256.fullmatch(value["intent_sha256"]) is None
            or type(value["csr_sha256"]) is not str
            or _SHA256.fullmatch(value["csr_sha256"]) is None
            or type(value["created_utc_ns"]) is not int
            or not 0 <= value["created_utc_ns"] <= _MAX_UTC_NS
            or type(value["leaf_pem"]) is not str
            or not value["leaf_pem"].isascii()
            or not 0 < len(value["leaf_pem"]) <= CERTIFICATE_MAX_BYTES
            or _canonical(cast("dict[str, str | int]", value)) != raw
        ):
            raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Closed authenticated DATA schema.
    except Exception:  # noqa: BLE001 -- Never expose stored DATA or backend text.
        raise TlsCaError(_REFUSED) from None
    return _PublicRecord(
        value["state_id"],
        value["intent_sha256"],
        value["csr_sha256"],
        value["created_utc_ns"],
        value["leaf_pem"],
    )


def _record(raw: bytes, request: TlsInitRequest, csr_sha256: str) -> tuple[int, str]:
    value = _public_record(raw)
    if (
        value.state_id != request.state_id
        or value.intent_sha256 != request.intent_sha256
        or value.csr_sha256 != csr_sha256
    ):
        raise TlsCaError(_REFUSED)
    return value.created_utc_ns, value.leaf_pem


def _pem(secret: Secret, limit: int) -> str:
    if not 0 < secret.byte_length <= limit:
        raise TlsCaError(_REFUSED)
    with secret.view() as value:
        return bytes(value).decode("ascii")


def _profile(
    certificate: x509.Certificate, extensions: tuple[tuple[x509.ExtensionType, bool], ...]
) -> None:
    actual = tuple((extension.value, extension.critical) for extension in certificate.extensions)
    if actual != extensions:
        raise TlsCaError(_REFUSED)


def _verify_public(
    ca: x509.Certificate,
    leaf: x509.Certificate,
    public: ec.EllipticCurvePublicKey,
    created_ns: int,
    now: datetime.datetime,
) -> None:
    """The one fixed CA/leaf policy, shared by vault readback and Root's public reply."""
    from cryptography.hazmat.primitives import hashes  # noqa: PLC0415 -- Explicit operation boundary.
    from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415 -- Explicit operation boundary.

    try:
        ca_public, leaf_public = ca.public_key(), leaf.public_key()
        created = datetime.datetime.fromtimestamp(created_ns // _NS_PER_S, tz=datetime.UTC)
        before = created - BACKDATE
        if (
            type(created_ns) is not int
            or not 0 <= created_ns <= _MAX_UTC_NS
            or not isinstance(ca_public, ec.EllipticCurvePublicKey)
            or not isinstance(ca_public.curve, ec.SECP256R1)
            or not isinstance(leaf_public, ec.EllipticCurvePublicKey)
            or not isinstance(leaf_public.curve, ec.SECP256R1)
            or _public_der(leaf_public) != _public_der(public)
            or ca.subject != _subject(CA_COMMON_NAME)
            or ca.issuer != ca.subject
            or leaf.subject != _subject(SBWEB_COMMON_NAME)
            or leaf.issuer != ca.subject
            or ca.not_valid_before_utc != before
            or ca.not_valid_after_utc != _twenty_years(before)
            or leaf.not_valid_before_utc != before
            or leaf.not_valid_after_utc != before + LEAF_VALIDITY
            or not before <= now < leaf.not_valid_after_utc <= ca.not_valid_after_utc
            or not isinstance(ca.signature_hash_algorithm, hashes.SHA256)
            or not isinstance(leaf.signature_hash_algorithm, hashes.SHA256)
        ):
            raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Every invalid public profile has one fixed refusal.
        _profile(ca, _ca_profile(ca_public))
        _profile(leaf, _leaf_profile(ca_public))
        ca_public.verify(ca.signature, ca.tbs_certificate_bytes, ec.ECDSA(hashes.SHA256()))
        ca_public.verify(leaf.signature, leaf.tbs_certificate_bytes, ec.ECDSA(hashes.SHA256()))
    except Exception:  # noqa: BLE001 -- Never render certificates, a CSR or backend details.
        raise TlsCaError(_REFUSED) from None


def _verify(
    ca: x509.Certificate,
    leaf: x509.Certificate,
    private: Secret,
    public: ec.EllipticCurvePublicKey,
    created_ns: int,
    now: datetime.datetime,
) -> None:
    from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415 -- Explicit operation boundary.
    from cryptography.hazmat.primitives.serialization import load_der_private_key  # noqa: PLC0415 -- Explicit operation boundary.

    _verify_public(ca, leaf, public, created_ns, now)
    key = None
    try:
        if not 0 < private.byte_length <= PRIVATE_MAX_BYTES:
            raise TlsCaError(_REFUSED)  # noqa: TRY301 -- The Secret always retires through its owning context.
        with private.view() as value:
            key = load_der_private_key(value, password=None)
        ca_public = ca.public_key()
        if (
            not isinstance(key, ec.EllipticCurvePrivateKey)
            or not isinstance(key.curve, ec.SECP256R1)
            or not isinstance(ca_public, ec.EllipticCurvePublicKey)
            or _public_der(key.public_key()) != _public_der(ca_public)
        ):
            raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Private references clear before the fixed refusal escapes.
    except Exception:  # noqa: BLE001 -- Never leak private SDK objects or backend details.
        raise TlsCaError(_REFUSED) from None
    finally:
        key = None


def _parse_certificate(pem: str) -> x509.Certificate:
    from cryptography import x509  # noqa: PLC0415 -- Explicit operation boundary.
    from cryptography.hazmat.primitives.serialization import Encoding  # noqa: PLC0415 -- Explicit operation boundary.

    try:
        if type(pem) is not str or not pem.isascii() or not 0 < len(pem) <= CERTIFICATE_MAX_BYTES:
            raise TlsCaError(_REFUSED)  # noqa: TRY301 -- One bounded external PEM boundary.
        certificate = x509.load_pem_x509_certificate(pem.encode("ascii"))
        if certificate.public_bytes(Encoding.PEM).decode("ascii") != pem:
            raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Refuse trailing objects or noncanonical material.
    except Exception:  # noqa: BLE001 -- No foreign certificate or backend text escapes.
        raise TlsCaError(_REFUSED) from None
    return certificate


def _certificate_info(
    ca: x509.Certificate, leaf: x509.Certificate, csr_sha256: str
) -> CertificateInfo:
    from cryptography.hazmat.primitives.serialization import Encoding  # noqa: PLC0415 -- Explicit operation boundary.

    return CertificateInfo(
        hashlib.sha256(ca.public_bytes(Encoding.DER)).hexdigest(),
        hashlib.sha256(leaf.public_bytes(Encoding.DER)).hexdigest(),
        csr_sha256,
        int(leaf.not_valid_after_utc.timestamp()) * _NS_PER_S,
    )


def validate_public_certificates(
    ca_pem: str, certificate_pem: str, csr_pem: str, clock: Clock
) -> CertificateInfo:
    """Validate Root's public TLS reply before any permanent certificate publication.

    This operation uses no secret, private SDK key, vault or admission object.
    Creation time is derived from the leaf's fixed backdated validity profile;
    both certificates must obey that same creation time and the original policy.
    Returned hashes are computed from the actual DER, never copied from a reply.
    """
    try:
        if (
            type(csr_pem) is not str
            or not csr_pem.isascii()
            or not 0 < len(csr_pem) <= CSR_MAX_BYTES
        ):
            raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Bound public input before parsing.
        public, csr_sha256 = _csr(csr_pem)
        ca, leaf = _parse_certificate(ca_pem), _parse_certificate(certificate_pem)
        _now_ns, now = _now(clock)
        created = leaf.not_valid_before_utc + BACKDATE
        created_ns = int(created.timestamp()) * _NS_PER_S
        _verify_public(ca, leaf, public, created_ns, now)
        return _certificate_info(ca, leaf, csr_sha256)
    except Exception:  # noqa: BLE001 -- This external reply boundary exposes only a fixed refusal.
        raise TlsCaError(_REFUSED) from None


def validate_public_ca(ca_pem: str, now_ns: int) -> CaCertificateInfo:
    """Validate public CA policy; transport authentication is independent native IO.

    This does not install or grant trust. Root uses it only after the original
    image-pinned native1010 channel authenticated, before leaf-key/CSR effects.
    """
    from cryptography.hazmat.primitives import hashes  # noqa: PLC0415 -- Public operation boundary.
    from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415 -- Public operation boundary.
    from cryptography.hazmat.primitives.serialization import Encoding  # noqa: PLC0415 -- Public operation boundary.

    try:
        ca = _parse_certificate(ca_pem)
        public = ca.public_key()
        if type(now_ns) is not int or not 0 <= now_ns <= _MAX_UTC_NS:
            raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Bound actual clock DATA before conversion.
        now = datetime.datetime.fromtimestamp(now_ns // _NS_PER_S, tz=datetime.UTC)
        if (
            not isinstance(public, ec.EllipticCurvePublicKey)
            or not isinstance(public.curve, ec.SECP256R1)
            or ca.subject != _subject(CA_COMMON_NAME)
            or ca.issuer != ca.subject
            or not isinstance(ca.signature_hash_algorithm, hashes.SHA256)
            or ca.not_valid_after_utc != _twenty_years(ca.not_valid_before_utc)
            or not ca.not_valid_before_utc <= now < ca.not_valid_after_utc
        ):
            raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Same fixed existing SI9 public CA policy.
        _profile(ca, _ca_profile(public))
        public.verify(ca.signature, ca.tbs_certificate_bytes, ec.ECDSA(hashes.SHA256()))
        digest = hashlib.sha256(ca.public_bytes(Encoding.DER)).hexdigest()
    except Exception:  # noqa: BLE001 -- No foreign public input/backend details escape.
        raise TlsCaError(_REFUSED) from None
    return CaCertificateInfo(digest, int(ca.not_valid_after_utc.timestamp()) * _NS_PER_S)


class TlsCa:
    """Opaque vault-owned CA; explicit initialization returns only public certificates."""

    __slots__ = ("_clock", "_vault")

    def __init__(self, vault: FileVault, clock: Clock) -> None:
        self._vault, self._clock = vault, clock

    def __repr__(self) -> str:
        return "***"

    def __str__(self) -> str:
        return "***"

    def __format__(self, format_spec: str) -> str:
        del format_spec
        return "***"

    def __copy__(self) -> NoReturn:
        raise TypeError(_NO_EXPORT)

    def __deepcopy__(self, memo: dict[int, object]) -> NoReturn:
        del memo
        raise TypeError(_NO_EXPORT)

    def __reduce__(self) -> NoReturn:
        raise TypeError(_NO_EXPORT)

    def __reduce_ex__(self, protocol: object) -> NoReturn:
        del protocol
        raise TypeError(_NO_EXPORT)

    def _read(
        self,
        request: TlsInitRequest,
        public: ec.EllipticCurvePublicKey,
        csr_sha256: str,
        *,
        generation: int,
        created: bool,
        now: datetime.datetime,
    ) -> TlsCertificates:
        try:
            with self._vault.fetch(CA_CERTIFICATE_ENTRY) as certificate:
                ca_pem = _pem(certificate, CERTIFICATE_MAX_BYTES)
            with self._vault.fetch(PUBLIC_RECORD_ENTRY) as record:
                if not 0 < record.byte_length <= RECORD_MAX_BYTES:
                    raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Every fetched Secret still retires.
                with record.view() as value:
                    created_ns, leaf_pem = _record(bytes(value), request, csr_sha256)
            ca, leaf = _parse_certificate(ca_pem), _parse_certificate(leaf_pem)
            with self._vault.fetch(CA_PRIVATE_ENTRY) as private:
                _verify(ca, leaf, private, public, created_ns, now)
            if self._vault.generation() != generation:
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Do not join records from different authenticated generations.
        except Exception:  # noqa: BLE001 -- No private/CSR/record or backend details reach Root.
            raise TlsCaError(_REFUSED) from None
        info = _certificate_info(ca, leaf, csr_sha256)
        return TlsCertificates(
            ca_pem,
            leaf_pem,
            info.ca_sha256,
            info.certificate_sha256,
            info.csr_sha256,
            info.not_after_ns,
            generation,
            created,
        )

    def issue_portal_leaf(self, csr_pem: str, now_ns: int) -> Leaf:
        """Use the already initialized CA inside its vault owner; return only a leaf.

        The native bound bootstrap composes this method into the original root-only
        PortalLeaf handler. No initializer, CA export, private holder, publication,
        approval, state write or clock/deadline authority is introduced here.
        """
        from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415 -- Explicit operation only.
        from cryptography.hazmat.primitives.serialization import load_der_private_key  # noqa: PLC0415 -- Explicit operation only.

        from trader_safebox.gate.portal import (  # noqa: PLC0415 -- Preserve the original CSR/profile builder.
            PortalCa,
            PortalCaUnavailableError,
            _csr_key,
            build_leaf,
        )

        # Reject a foreign public CSR before opening any private material.
        _csr_key(csr_pem)
        key = None
        signer = None
        try:
            if type(now_ns) is not int or not 0 <= now_ns <= _MAX_UTC_NS:
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Original handler supplies its captured clock DATA.
            now = datetime.datetime.fromtimestamp(now_ns // _NS_PER_S, tz=datetime.UTC)
            generation = self._vault.generation()
            binding = read_binding(self._vault)
            if binding is None or not all(self._vault.exists(name) for name in ENTRIES):
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Never create missing CA material at ordinary start.
            with self._vault.fetch(PUBLIC_RECORD_ENTRY) as held_record:
                if not 0 < held_record.byte_length <= RECORD_MAX_BYTES:
                    raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Keep the Secret context through refusal.
                with held_record.view() as value:
                    record = _public_record(bytes(value))
            if record.state_id != binding.state_id:
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Reuse only this authenticated bound state.
            with self._vault.fetch(CA_CERTIFICATE_ENTRY) as certificate:
                ca = _parse_certificate(_pem(certificate, CERTIFICATE_MAX_BYTES))
            old_leaf = _parse_certificate(record.leaf_pem)
            old_public = old_leaf.public_key()
            if not isinstance(old_public, ec.EllipticCurvePublicKey):
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- The stored SI9 profile remains fixed.
            created = datetime.datetime.fromtimestamp(
                record.created_utc_ns // _NS_PER_S, tz=datetime.UTC
            )
            with self._vault.fetch(CA_PRIVATE_ENTRY) as private:
                # Check the original complete profile at its actual issuance time.
                # sbweb leaf expiry is not a new authority to recreate the CA.
                _verify(ca, old_leaf, private, old_public, record.created_utc_ns, created)
                if (
                    not ca.not_valid_before_utc <= now < ca.not_valid_after_utc
                    or now - BACKDATE + LEAF_VALIDITY > ca.not_valid_after_utc
                    or self._vault.generation() != generation
                ):
                    raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Read one authenticated CA generation.
                with private.view() as value:
                    key = load_der_private_key(value, password=None)
                if not isinstance(key, ec.EllipticCurvePrivateKey):
                    raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Never export a backend private holder.
                signer = PortalCa(key, ca)
                leaf = build_leaf(csr_pem, signer, now_ns)
                if self._vault.generation() != generation:
                    raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Recheck after signing, before returning public output.
        except Exception:  # noqa: BLE001 -- No private/backend context crosses this operation.
            raise PortalCaUnavailableError("TLS_CA_UNAVAILABLE") from None
        else:
            return leaf
        finally:
            signer = None
            key = None

    def public_certificate(self) -> dict[str, str]:
        """Read the existing complete authenticated CA, without issuance or writes.

        The same original root-only PortalLeaf verb exposes this public response.
        A caller never supplies the CA, a private signer, initialization or trust.
        """
        from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415 -- Public read boundary.

        from trader_safebox.gate.portal import PortalCaUnavailableError  # noqa: PLC0415 -- Fixed secret-free handler refusal.

        try:
            now_ns, _now_value = _now(self._clock)
            generation = self._vault.generation()
            binding = read_binding(self._vault)
            if binding is None or not all(self._vault.exists(name) for name in ENTRIES):
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Missing never initializes.
            with self._vault.fetch(PUBLIC_RECORD_ENTRY) as held:
                if not 0 < held.byte_length <= RECORD_MAX_BYTES:
                    raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Every private handle still retires.
                with held.view() as value:
                    record = _public_record(bytes(value))
            if record.state_id != binding.state_id:
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Existing native bound state only.
            with self._vault.fetch(CA_CERTIFICATE_ENTRY) as certificate:
                pem = _pem(certificate, CERTIFICATE_MAX_BYTES)
            info = validate_public_ca(pem, now_ns)
            ca, leaf = _parse_certificate(pem), _parse_certificate(record.leaf_pem)
            public = leaf.public_key()
            if not isinstance(public, ec.EllipticCurvePublicKey):
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- Preserve the stored original initialization profile.
            created = datetime.datetime.fromtimestamp(
                record.created_utc_ns // _NS_PER_S, tz=datetime.UTC
            )
            with self._vault.fetch(CA_PRIVATE_ENTRY) as private:
                _verify(ca, leaf, private, public, record.created_utc_ns, created)
            if self._vault.generation() != generation:
                raise TlsCaError(_REFUSED)  # noqa: TRY301 -- One authenticated complete generation.
        except Exception:  # noqa: BLE001 -- No private holder/bytes/backend context escape.
            raise PortalCaUnavailableError("TLS_CA_UNAVAILABLE") from None
        return {"ca_pem": pem, "ca_sha256": info.ca_sha256}

    def initialize(self, request: TlsInitRequest) -> TlsCertificates:
        """Missing-all creates once; complete-identical resumes; every partial/difference refuses.

        The Root owner calls only after actual admission and verify_bound_state. Checking
        the authenticated binding again prevents creating records for a different state.
        The intent hash is correlated by that owner, never accepted as admission here.
        """
        request = TlsInitRequest(request.state_id, request.intent_sha256, request.csr_pem)
        public, csr_sha256 = _csr(request.csr_pem)
        now_ns, now = _now(self._clock)
        generation = self._vault.generation()
        binding = read_binding(self._vault)
        if binding is None or binding.state_id != request.state_id:
            raise TlsCaError(_REFUSED)
        present = tuple(self._vault.exists(name) for name in ENTRIES)
        if self._vault.generation() != generation or (any(present) and not all(present)):
            raise TlsCaError(_REFUSED)
        if all(present):
            return self._read(
                request, public, csr_sha256, generation=generation, created=False, now=now
            )
        private, certificate, record = _new_material(request, public, csr_sha256, now_ns, now)
        try:
            # This is the only publication. No compensating deletion after uncertainty.
            receipt = self._vault.batch(
                generation,
                stores=(
                    (CA_PRIVATE_ENTRY, private),
                    (CA_CERTIFICATE_ENTRY, certificate),
                    (PUBLIC_RECORD_ENTRY, record),
                ),
                deletes=(),
            )
        finally:
            private.wipe()
            certificate.wipe()
            record.wipe()
        return self._read(
            request, public, csr_sha256, generation=receipt.generation, created=True, now=now
        )
