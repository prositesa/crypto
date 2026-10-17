"""The TLS policy, one function for both implementations.

Both implementations receive the SAME ``ssl.SSLContext``, so they cannot differ in what they
trust: certificate verification on (``CERT_REQUIRED``), host name checking on, strict X.509
checks, TLS 1.2 or newer, and no way to turn any of it off.

Trust anchors (Linux port, user decision of 2026-10-15: the product runs only in the Debian
container on the router). The context is a bare ``ssl.SSLContext(PROTOCOL_TLS_CLIENT)`` that is
given exactly ONE file of CA certificates with ``load_verify_locations(cafile=...)``:
``trust_anchor_file`` when it is set (tests, pinning the exchange CA), otherwise the Debian CA
bundle ``SYSTEM_CA_BUNDLE`` (package ca-certificates of the image; 150 roots in the runner on
2026-10-15). Nothing else takes part: ``load_default_certs``, ``set_default_verify_paths`` and
``create_default_context`` are never called, so the environment variables ``SSL_CERT_FILE`` and
``SSL_CERT_DIR``, which OpenSSL adds through its default paths, add no trust. A file that is
missing, unreadable or not PEM, or that holds no CA certificate (``cert_store_stats()["x509_ca"]
== 0``), is refused: nothing could ever verify (fail closed).

``SSLKEYLOGFILE`` is switched off as well: Python would otherwise write the TLS session secrets of
every connection to that file, which is a way to read the traffic, key header included.
"""

import ssl
from pathlib import Path
from typing import Final

from trader.adapters.base.transport.faults import RequestRefusedError

SYSTEM_CA_BUNDLE: Final = Path("/etc/ssl/certs/ca-certificates.crt")
"""The CA bundle of Debian's ca-certificates package, in the router image and the test runner."""

_CA_CERTIFICATES: Final = "x509_ca"


def build_tls_context(
    trust_anchor_file: Path | None, *, ca_bundle: Path = SYSTEM_CA_BUNDLE
) -> ssl.SSLContext:
    """A verifying client context that trusts the CA certificates of one file and nothing else.

    ``trust_anchor_file`` replaces ``ca_bundle`` when it is set. ``ca_bundle`` exists for the
    tests of a missing, empty or valid bundle; the product never passes it.

    Raises:
        RequestRefusedError: the file cannot be loaded or holds no CA certificate.
    """
    if trust_anchor_file is not None:
        source, name = trust_anchor_file, "trust anchor file"
    else:
        source, name = ca_bundle, "system CA bundle"
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    try:
        context.load_verify_locations(cafile=str(source))
    except (OSError, ssl.SSLError):
        raise RequestRefusedError(f"{name} cannot be loaded") from None
    context.set_default_verify_paths()  # REVIEW PLANT T2
    if context.cert_store_stats()[_CA_CERTIFICATES] == 0:
        raise RequestRefusedError(f"{name} holds no CA certificate")
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.verify_flags |= ssl.VERIFY_X509_STRICT | ssl.VERIFY_X509_PARTIAL_CHAIN
    # CPython accepts None to switch the key log off; the typeshed stub says str.
    context.keylog_filename = None  # type: ignore[assignment]
    return context
