"""Throw-away TLS material for the contract suite: a test CA and server certificates.

Generated with ``cryptography`` into a temporary directory for each test session; nothing here is
a credential, and no private key leaves the temporary directory. Validity dates are fixed (the
clock rule forbids reading the host clock outside the clock module): 2020-01-01 to 2100-01-01.
"""

import hashlib
import ipaddress
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

NOT_BEFORE = datetime(2020, 1, 1, tzinfo=UTC)
NOT_AFTER = datetime(2100, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class TlsMaterial:
    """A CA certificate file and a server certificate and key signed by it."""

    ca_file: Path
    cert_file: Path
    key_file: Path

    def server_context(self) -> ssl.SSLContext:
        """A server-side context presenting the certificate."""
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(self.cert_file), str(self.key_file))
        return context


def _name(common_name: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])


def make_ca(
    directory: Path, label: str
) -> tuple[ec.EllipticCurvePrivateKey, x509.Certificate, Path]:
    """A self-signed CA; returns its key, certificate and PEM file."""
    key = ec.generate_private_key(ec.SECP256R1())
    certificate = (
        x509.CertificateBuilder()
        .subject_name(_name(f"test-ca-{label}"))
        .issuer_name(_name(f"test-ca-{label}"))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(NOT_BEFORE)
        .not_valid_after(NOT_AFTER)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    path = directory / f"ca-{label}.pem"
    path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    return key, certificate, path


def make_server_certificate(
    directory: Path,
    label: str,
    ca: tuple[ec.EllipticCurvePrivateKey, x509.Certificate, Path],
    names: list[x509.GeneralName],
) -> TlsMaterial:
    """A server certificate for ``names`` signed by the CA ``ca`` (from ``make_ca``)."""
    ca_key, ca_certificate, ca_file = ca
    key = ec.generate_private_key(ec.SECP256R1())
    certificate = (
        x509.CertificateBuilder()
        .subject_name(_name(f"test-server-{label}"))
        .issuer_name(ca_certificate.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(NOT_BEFORE)
        .not_valid_after(NOT_AFTER)
        .add_extension(x509.SubjectAlternativeName(names), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False
        )
        .sign(ca_key, hashes.SHA256())
    )
    cert_file = directory / f"server-{label}.pem"
    cert_file.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_file = directory / f"server-{label}.key"
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return TlsMaterial(ca_file, cert_file, key_file)


DER_SEQUENCE = 0x30
DER_LONG_LENGTH = 0x80
SUBJECT_HASH_BYTES = 4


def subject_hash_name(certificate: x509.Certificate) -> str:
    """The file name under which OpenSSL looks a CA up in a directory (``SSL_CERT_DIR``).

    OpenSSL's subject hash is the first four bytes, read little-endian, of SHA-1 over the canonical
    encoding of the subject name. For the names made here (one lower-case UTF8String common name
    without spaces) that encoding is the DER of the name without its outer SEQUENCE header; the
    result matched ``openssl x509 -subject_hash`` in the Linux runner on 2026-10-15, and the tests
    that use it prove with a default-paths context that OpenSSL finds the file.
    """
    der = certificate.subject.public_bytes()
    if der[0] != DER_SEQUENCE:
        raise ValueError("a name is a DER SEQUENCE")
    header = 2 if der[1] < DER_LONG_LENGTH else 2 + (der[1] & 0x7F)
    digest = hashlib.sha1(der[header:], usedforsecurity=False).digest()
    return f"{int.from_bytes(digest[:SUBJECT_HASH_BYTES], 'little'):08x}.0"


def hashed_ca_directory(directory: Path, ca_file: Path) -> Path:
    """A new directory that holds the CA certificate of ``ca_file`` (from ``make_ca``) under its
    subject-hash name, the layout OpenSSL reads for ``SSL_CERT_DIR``."""
    pem = ca_file.read_bytes()
    directory.mkdir(parents=True)
    (directory / subject_hash_name(x509.load_pem_x509_certificate(pem))).write_bytes(pem)
    return directory


def loopback_names() -> list[x509.GeneralName]:
    """SANs that match ``https://127.0.0.1`` and ``https://localhost``."""
    return [x509.IPAddress(ipaddress.ip_address("127.0.0.1")), x509.DNSName("localhost")]


def other_host_names() -> list[x509.GeneralName]:
    """SANs that do NOT match 127.0.0.1 (host name mismatch)."""
    return [x509.DNSName("exchange.invalid")]
