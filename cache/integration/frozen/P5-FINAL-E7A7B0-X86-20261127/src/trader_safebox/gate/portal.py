"""tls.portal_leaf {csr_pem}: the portal's TLS leaf, built by sbox itself (task SI5, PC2-08).

Owner document: .cache/si-design/PLAN.md 4.4, the tls.portal_leaf row: root (the trader-vps
    supervisor) only; sbox checks the CSR's signature (proof of possession) and accepts only an
    EC P-256 key; it IGNORES every subject and extension of the CSR and builds the certificate
    itself: CN=trader-portal, SAN exactly IP:172.31.0.2 (plus the Q25 name only if Q25 is yes),
    basicConstraints CA:FALSE critical, keyUsage digitalSignature critical, EKU serverAuth,
    notBefore now - 5 min, 365 days, signed by the name-constrained CA. It returns the leaf PEM and
    its sha256 fingerprint; at most 1 issuance per 24 h; each issuance is a ledger row (the
    receipt e-mail with the fingerprint and notAfter); an URGENT e-mail when no request has come
    by notAfter - 21 days (``due``).

The CA is a seam (``PortalCa``): its key and certificate come from the safe box's trust store
(the name-constrained CA of 4.8). Q25 is unanswered, so no name is added.
"""

import datetime
import hashlib
import ipaddress
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.clock import Clock

if TYPE_CHECKING:
    from cryptography import x509
    from cryptography.hazmat.primitives.asymmetric import ec

PORTAL_CN: Final = "trader-portal"
PORTAL_IP: Final = ipaddress.IPv4Address("172.31.0.2")
VALIDITY: Final = datetime.timedelta(days=365)
BACKDATE: Final = datetime.timedelta(minutes=5)
ISSUE_EVERY_NS: Final = 24 * 3_600 * 1_000_000_000
WARN_BEFORE_NS: Final = 21 * 24 * 3_600 * 1_000_000_000
CSR_MAX_BYTES: Final = 4_096
_PEM_HEAD: Final = "-----BEGIN CERTIFICATE REQUEST-----"
_NS_PER_S: Final = 1_000_000_000


class PortalLeafError(ValueError):
    """A fixed refusal of a CSR or of the issuance rate; it never echoes the CSR."""


@dataclass(frozen=True, slots=True)
class PortalCa:
    """The name-constrained CA (4.8 trust store): its signing key and certificate."""

    key: "ec.EllipticCurvePrivateKey"
    certificate: "x509.Certificate"


@dataclass(frozen=True, slots=True)
class Leaf:
    pem: str
    sha256: str
    not_after_ns: int


def _csr_key(csr_pem: str) -> "ec.EllipticCurvePublicKey":
    from cryptography import x509  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)
    from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)

    if (
        type(csr_pem) is not str
        or not csr_pem.isascii()
        or len(csr_pem) > CSR_MAX_BYTES
        or not csr_pem.lstrip().startswith(_PEM_HEAD)
    ):
        raise PortalLeafError("CSR refused")
    try:
        csr = x509.load_pem_x509_csr(csr_pem.encode("ascii"))
        valid = csr.is_signature_valid
        key = csr.public_key()
    except (ValueError, TypeError):
        raise PortalLeafError("CSR refused") from None
    if not valid:
        raise PortalLeafError("CSR refused")
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        raise PortalLeafError("only an EC P-256 key is accepted")
    return key


def build_leaf(csr_pem: str, ca: PortalCa, now_ns: int) -> Leaf:
    """The leaf sbox builds: nothing of the CSR is used but its proven public key."""
    from cryptography import x509  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)
    from cryptography.hazmat.primitives import hashes, serialization  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)

    key = _csr_key(csr_pem)
    now = datetime.datetime.fromtimestamp(now_ns / _NS_PER_S, tz=datetime.UTC)
    not_before = now - BACKDATE
    not_after = not_before + VALIDITY
    certificate = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, PORTAL_CN)]))
        .issuer_name(ca.certificate.subject)
        .public_key(key)
        .serial_number(int.from_bytes(secrets.token_bytes(16), "big") >> 1)
        .not_valid_before(not_before)
        .not_valid_after(not_after)
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(PORTAL_IP)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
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
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(ca.key, hashes.SHA256())
    )
    der = certificate.public_bytes(serialization.Encoding.DER)
    pem = certificate.public_bytes(serialization.Encoding.PEM).decode("ascii")
    not_after_ns = int(not_after.timestamp()) * _NS_PER_S
    return Leaf(pem, hashlib.sha256(der).hexdigest(), not_after_ns)


class PortalLeaf:
    """The tls.portal_leaf handler (root only by the matrix) and the notAfter watch."""

    def __init__(self, ca: PortalCa, ledger: Ledger, clock: Clock) -> None:
        self._ca = ca
        self._ledger = ledger
        self._clock = clock

    def _last_issue(self) -> tuple[int, int] | None:
        rows = self._ledger.rows(LedgerKind.PORTAL_LEAF)
        if not rows:
            return None
        at_ns, fields = rows[-1]
        not_after = fields.get("not_after_ns")
        return at_ns, not_after if type(not_after) is int else 0

    def __call__(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        del lease
        csr = payload.get("csr_pem")
        if set(payload) != {"csr_pem"} or type(csr) is not str:
            return None
        now = self._clock.now_utc_ns()
        last = self._last_issue()
        if last is not None and now - last[0] < ISSUE_EVERY_NS:
            return {"refused": "RATE"}
        try:
            leaf = build_leaf(csr, self._ca, now)
        except PortalLeafError:
            return {"refused": "CSR"}
        self._ledger.record(
            LedgerKind.PORTAL_LEAF, {"sha256": leaf.sha256, "not_after_ns": leaf.not_after_ns}
        )
        return {"leaf_pem": leaf.pem, "sha256": leaf.sha256}

    def due(self) -> bool:
        """Record PORTAL_LEAF_DUE (URGENT) once when no request came by notAfter - 21 days."""
        last = self._last_issue()
        if last is None:
            return False
        _at, not_after = last
        if self._clock.now_utc_ns() < not_after - WARN_BEFORE_NS:
            return False
        for _when, fields in self._ledger.rows(LedgerKind.PORTAL_LEAF_DUE):
            if fields.get("not_after_ns") == not_after:
                return True
        self._ledger.record(LedgerKind.PORTAL_LEAF_DUE, {"not_after_ns": not_after})
        return True
