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

The CSR check (``_proven_csr``), the server-leaf profile (``leaf_extensions``) and the builder
(``sign_leaf``) are the safe box's one implementation: vault/tls_ca builds and checks the sbweb
leaf (its own common name and address) with them too.
"""

import datetime
import hashlib
import ipaddress
import secrets
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.clock import Clock

if TYPE_CHECKING:
    from cryptography import x509
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509 import ExtensionType

    from trader_safebox.mail.queue import Outbox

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


class PortalCaUnavailableError(PortalLeafError):
    """The existing in-vault CA cannot issue; never initialize or repair it here."""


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


def _proven_csr(
    csr_pem: str,
) -> tuple["x509.CertificateSigningRequest", "ec.EllipticCurvePublicKey"]:
    """A bounded PEM CSR with a valid signature (proof of possession) over an EC P-256 key."""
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
    return csr, key


def _csr_key(csr_pem: str) -> "ec.EllipticCurvePublicKey":
    """The CSR's proven EC P-256 public key (``_proven_csr``)."""
    return _proven_csr(csr_pem)[1]


def leaf_extensions(
    address: ipaddress.IPv4Address, issuer: "ec.EllipticCurvePublicKey"
) -> tuple[tuple["ExtensionType", bool], ...]:
    """The one server-leaf profile, (extension, critical) in its fixed order.

    SAN exactly IP:``address``, basicConstraints CA:FALSE critical, keyUsage digitalSignature
    critical, EKU serverAuth and the issuer's authority key identifier.
    """
    from cryptography import x509  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)
    from cryptography.x509.oid import ExtendedKeyUsageOID  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)

    return (
        (x509.SubjectAlternativeName([x509.IPAddress(address)]), False),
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
        (x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer), False),
    )


def sign_leaf(
    key: "ec.EllipticCurvePublicKey",
    ca: PortalCa,
    now_ns: int,
    *,
    common_name: str = PORTAL_CN,
    address: ipaddress.IPv4Address = PORTAL_IP,
) -> Leaf:
    """The server leaf of an already proven public key: CN, SAN IP and ``leaf_extensions``.

    notBefore is now (whole seconds) - 5 min, 365 days, a positive 127-bit random serial (the
    portal and sbweb leaves alike), signed by ``ca``.
    """
    from cryptography import x509  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)
    from cryptography.hazmat.primitives import hashes, serialization  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)
    from cryptography.x509.oid import NameOID  # noqa: PLC0415 - crypto loads only at an operation boundary (frozen boundary test)

    now = datetime.datetime.fromtimestamp(now_ns // _NS_PER_S, tz=datetime.UTC)
    not_before = now - BACKDATE
    not_after = not_before + VALIDITY
    builder = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)]))
        .issuer_name(ca.certificate.subject)
        .public_key(key)
        .serial_number(int.from_bytes(secrets.token_bytes(16), "big") >> 1)
        .not_valid_before(not_before)
        .not_valid_after(not_after)
    )
    for extension, critical in leaf_extensions(address, ca.key.public_key()):
        builder = builder.add_extension(extension, critical=critical)
    certificate = builder.sign(ca.key, hashes.SHA256())
    der = certificate.public_bytes(serialization.Encoding.DER)
    pem = certificate.public_bytes(serialization.Encoding.PEM).decode("ascii")
    not_after_ns = int(not_after.timestamp()) * _NS_PER_S
    return Leaf(pem, hashlib.sha256(der).hexdigest(), not_after_ns)


def build_leaf(csr_pem: str, ca: PortalCa, now_ns: int) -> Leaf:
    """The portal leaf sbox builds: nothing of the CSR is used but its proven public key."""
    return sign_leaf(_csr_key(csr_pem), ca, now_ns)


class PortalLeaf:
    """The tls.portal_leaf handler (root only by the matrix) and the notAfter watch."""

    def __init__(
        self,
        ca: PortalCa | None,
        ledger: Ledger,
        clock: Clock,
        *,
        issuer: Callable[[str, int], Leaf] | None = None,
        outbox: "Outbox | None" = None,
        public_ca: Callable[[], Mapping[str, str]] | None = None,
    ) -> None:
        if (ca is None) == (issuer is None):
            raise ValueError("exactly one portal issuer is required")
        if ca is not None:
            self._issue: Callable[[str, int], Leaf] = lambda csr, now: build_leaf(csr, ca, now)
        elif issuer is not None:
            self._issue = issuer
        self._ledger = ledger
        self._outbox = outbox
        self._public_ca = public_ca
        self._clock = clock
        self._issuance = threading.Lock()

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
        with self._issuance:
            if payload == {"operation": "public_ca"}:
                if self._public_ca is None:
                    return {"refused": "CA"}
                try:
                    return self._public_ca()
                except PortalCaUnavailableError:
                    return {"refused": "CA"}
            return self._issue_once(payload)

    def _issue_once(self, payload: Mapping[str, object]) -> Mapping[str, object] | None:
        csr = payload.get("csr_pem")
        if (
            set(payload) != {"csr_pem"}
            or type(csr) is not str
            or not csr.isascii()
            or not 0 < len(csr) <= CSR_MAX_BYTES
        ):
            return None
        csr_sha256 = hashlib.sha256(csr.encode("ascii")).hexdigest()
        now = self._clock.now_utc_ns()
        rows = self._ledger.rows(LedgerKind.PORTAL_LEAF)
        if rows and now - rows[-1][0] < ISSUE_EVERY_NS:
            return self._recover(rows[-1][1], csr_sha256) or {"refused": "RATE"}
        try:
            ca = {} if self._public_ca is None else self._public_ca()
            leaf = self._issue(csr, now)
        except PortalCaUnavailableError:
            return {"refused": "CA"}
        except PortalLeafError:
            return {"refused": "CSR"}
        with self._ledger.atomic() as tx:
            tx.record(
                LedgerKind.PORTAL_LEAF,
                {
                    "sha256": leaf.sha256,
                    "not_after_ns": leaf.not_after_ns,
                    "csr_sha256": csr_sha256,
                    "leaf_pem": leaf.pem,
                    **ca,
                },
            )
            if self._outbox is not None:
                self._outbox.queue(
                    tx,
                    "RECEIPT_PORTAL_LEAF",
                    {
                        "sha256": leaf.sha256,
                        "not_after_ns": leaf.not_after_ns,
                    },
                )
        return {"leaf_pem": leaf.pem, "sha256": leaf.sha256, **ca}

    def _recover(
        self, previous: Mapping[str, object], csr_sha256: str
    ) -> Mapping[str, object] | None:
        if (
            previous.get("csr_sha256") != csr_sha256
            or type(previous.get("leaf_pem")) is not str
            or type(previous.get("sha256")) is not str
        ):
            return None
        reply = {"leaf_pem": previous["leaf_pem"], "sha256": previous["sha256"]}
        if self._public_ca is not None:
            if not (type(previous.get("ca_pem")) is str and type(previous.get("ca_sha256")) is str):
                return None
            reply.update(ca_pem=previous["ca_pem"], ca_sha256=previous["ca_sha256"])
        return reply

    def due(self) -> bool:
        """Record PORTAL_LEAF_DUE (URGENT) once when no request came by notAfter - 21 days."""
        with self._issuance:
            return self._due()

    def _due(self) -> bool:
        last = self._last_issue()
        if last is None:
            return False
        _at, not_after = last
        if self._clock.now_utc_ns() < not_after - WARN_BEFORE_NS:
            return False
        for _when, fields in self._ledger.rows(LedgerKind.PORTAL_LEAF_DUE):
            if fields.get("not_after_ns") == not_after:
                return True
        with self._ledger.atomic() as tx:
            tx.record(LedgerKind.PORTAL_LEAF_DUE, {"not_after_ns": not_after})
            if self._outbox is not None:
                self._outbox.queue(tx, "PORTAL_LEAF_DUE", {"not_after_ns": not_after})
        return True
