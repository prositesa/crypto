"""Linux strict TLS over owned sockets, using the real isolated FileVault issuer.

All generated keys belong to this test dataset. No native role or installed
profile is represented by this ordinary process.
"""

from __future__ import annotations

# ruff: noqa: INP001 -- Existing deployment test namespace.
import hashlib
import os
import select
import socket
import ssl
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from deploy.router import portal_tls
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.safebox.test_tls_initialization import Store, image, make_store, request

from trader_safebox.vault.clock import SystemClock
from trader_safebox.vault.tls_ca import CA_PRIVATE_ENTRY, TlsCa, TlsCaError, validate_public_ca

if TYPE_CHECKING:
    from pathlib import Path

    from trader_safebox.gate.portal import Leaf

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="real Linux vault/socket IO")
NS_PER_SECOND = 1_000_000_000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
HOST = "172.31.0.2"


@dataclass(frozen=True)
class Material:
    clock: SystemClock
    store: Store
    key: ec.EllipticCurvePrivateKey
    csr: str
    ca_pem: str
    leaf: Leaf
    sbweb_pem: str


@pytest.fixture
def material(tmp_path: Path) -> Material:
    clock = SystemClock()
    store = make_store(tmp_path / "vault", clock)
    key = ec.generate_private_key(ec.SECP256R1())
    csr = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "ignored.example")]))
        .sign(key, hashes.SHA256())
        .public_bytes(serialization.Encoding.PEM)
        .decode("ascii")
    )
    owner = TlsCa(store.vault, clock)
    initialized = owner.initialize(request(csr))
    before, generation = image(store), store.vault.generation()
    leaf = owner.issue_portal_leaf(csr, clock.now_utc_ns())
    assert image(store) == before
    assert store.vault.generation() == generation
    return Material(clock, store, key, csr, initialized.ca_pem, leaf, initialized.certificate_pem)


def _reply(material: Material, pem: str) -> dict[str, str]:
    ca = x509.load_pem_x509_certificate(material.ca_pem.encode("ascii"))
    leaf = x509.load_pem_x509_certificate(pem.encode("ascii"))
    return {
        "leaf_pem": pem,
        "sha256": hashlib.sha256(leaf.public_bytes(serialization.Encoding.DER)).hexdigest(),
        "ca_pem": material.ca_pem,
        "ca_sha256": hashlib.sha256(ca.public_bytes(serialization.Encoding.DER)).hexdigest(),
    }


def _key_file(path: Path, key: ec.EllipticCurvePrivateKey) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )


def _handshake(tmp_path: Path, material: Material, pem: str) -> None:
    certificate, private = tmp_path / "leaf.pem", tmp_path / "key.pem"
    certificate.write_text(pem, encoding="ascii")
    _key_file(private, material.key)
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(certificate, private)
    client_context = ssl.create_default_context(cadata=material.ca_pem)
    assert client_context.verify_flags & ssl.VERIFY_X509_STRICT
    caller, peer = socket.socketpair()
    with caller, peer:
        caller.settimeout(0.0)
        peer.settimeout(0.0)
        with (
            client_context.wrap_socket(
                caller, server_hostname=HOST, do_handshake_on_connect=False
            ) as client,
            server_context.wrap_socket(
                peer, server_side=True, do_handshake_on_connect=False
            ) as server,
        ):
            unfinished = {client, server}
            deadline = material.clock.monotonic_ns() + WAIT_NS
            while unfinished:
                readers, writers = [], []
                for connection in tuple(unfinished):
                    try:
                        connection.do_handshake()
                    except ssl.SSLWantReadError:
                        readers.append(connection)
                    except ssl.SSLWantWriteError:
                        writers.append(connection)
                    else:
                        unfinished.remove(connection)
                if unfinished:
                    remaining = deadline - material.clock.monotonic_ns()
                    if remaining <= 0 or not any(
                        select.select(readers, writers, (), remaining / NS_PER_SECOND)
                    ):
                        raise TimeoutError("owned TLS handshake functional wait")
            assert client.getpeercert(binary_form=True) == x509.load_pem_x509_certificate(
                pem.encode("ascii")
            ).public_bytes(serialization.Encoding.DER)


def test_production_ca_portal_reply_and_default_strict_ssl(
    tmp_path: Path, material: Material
) -> None:
    reply = _reply(material, material.leaf.pem)
    assert (
        portal_tls.validate_reply(
            reply, material.csr, ca_pem=material.ca_pem, now_ns=material.clock.now_utc_ns()
        ).sha256
        == material.leaf.sha256
    )
    _handshake(tmp_path, material, material.leaf.pem)
    ca = x509.load_pem_x509_certificate(material.ca_pem.encode("ascii"))
    ski = ca.extensions.get_extension_for_class(x509.SubjectKeyIdentifier)
    assert not ski.critical
    assert ski.value == x509.SubjectKeyIdentifier.from_public_key(ca.public_key())
    for pem in (material.sbweb_pem, material.leaf.pem):
        leaf = x509.load_pem_x509_certificate(pem.encode("ascii"))
        aki = leaf.extensions.get_extension_for_class(x509.AuthorityKeyIdentifier)
        assert not aki.critical
        assert aki.value == x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(
            ski.value
        )


def _foreign_aki(material: Material, *, missing: bool) -> str:
    leaf = x509.load_pem_x509_certificate(material.leaf.pem.encode("ascii"))
    builder = (
        x509.CertificateBuilder()
        .subject_name(leaf.subject)
        .issuer_name(leaf.issuer)
        .public_key(material.key.public_key())
        .serial_number(leaf.serial_number)
        .not_valid_before(leaf.not_valid_before_utc)
        .not_valid_after(leaf.not_valid_after_utc)
    )
    for extension in leaf.extensions:
        if not isinstance(extension.value, x509.AuthorityKeyIdentifier):
            builder = builder.add_extension(extension.value, critical=extension.critical)
    if not missing:
        other = ec.generate_private_key(ec.SECP256R1())
        builder = builder.add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(other.public_key()), critical=False
        )
    # This private key is from this test's own synthetic FileVault, never native DATA.
    with material.store.vault.fetch(CA_PRIVATE_ENTRY) as secret, secret.view() as value:
        signing_key = serialization.load_der_private_key(value, password=None)
    assert isinstance(signing_key, ec.EllipticCurvePrivateKey)
    return (
        builder.sign(signing_key, hashes.SHA256())
        .public_bytes(serialization.Encoding.PEM)
        .decode("ascii")
    )


@pytest.mark.parametrize("missing", [True, False])
def test_foreign_missing_or_incorrect_aki_refuses_strict_ssl_and_reply(
    tmp_path: Path, material: Material, *, missing: bool
) -> None:
    pem = _foreign_aki(material, missing=missing)
    leaf = x509.load_pem_x509_certificate(pem.encode("ascii"))
    ca = x509.load_pem_x509_certificate(material.ca_pem.encode("ascii"))
    leaf.verify_directly_issued_by(ca)
    with pytest.raises(portal_tls.PortalTlsError, match="PORTAL_TLS_PUBLIC_REPLY"):
        portal_tls.validate_reply(
            _reply(material, pem),
            material.csr,
            ca_pem=material.ca_pem,
            now_ns=material.clock.now_utc_ns(),
        )
    with pytest.raises(ssl.SSLCertVerificationError):
        _handshake(tmp_path, material, pem)


def test_foreign_ca_missing_ski_refuses_without_vault_repair(material: Material) -> None:
    ca = x509.load_pem_x509_certificate(material.ca_pem.encode("ascii"))
    builder = (
        x509.CertificateBuilder()
        .subject_name(ca.subject)
        .issuer_name(ca.issuer)
        .public_key(ca.public_key())
        .serial_number(ca.serial_number)
        .not_valid_before(ca.not_valid_before_utc)
        .not_valid_after(ca.not_valid_after_utc)
    )
    for extension in ca.extensions:
        if not isinstance(extension.value, x509.SubjectKeyIdentifier):
            builder = builder.add_extension(extension.value, critical=extension.critical)
    with material.store.vault.fetch(CA_PRIVATE_ENTRY) as secret, secret.view() as value:
        key = serialization.load_der_private_key(value, password=None)
    assert isinstance(key, ec.EllipticCurvePrivateKey)
    pem = (
        builder.sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM).decode("ascii")
    )
    before, generation = image(material.store), material.store.vault.generation()
    with pytest.raises(TlsCaError, match="TLS_CA_REFUSED"):
        validate_public_ca(pem, material.clock.now_utc_ns())
    assert image(material.store) == before
    assert material.store.vault.generation() == generation
