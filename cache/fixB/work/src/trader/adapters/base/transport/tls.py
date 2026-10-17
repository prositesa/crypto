"""The TLS policy, one function for both implementations.

Both implementations receive the SAME ``ssl.SSLContext``, so they cannot differ in what they
trust: certificate verification on (``CERT_REQUIRED``), host name checking on, strict X.509
checks, TLS 1.2 or newer, and no way to turn any of it off.

Trust anchors. ``trust_anchor_file`` replaces the system trust with the CA certificates of one PEM
file (tests, pinning the exchange CA). Without it the context trusts the Windows certificate
stores ROOT and CA (server-authentication certificates only) and NOTHING else: the environment
variables ``SSL_CERT_FILE`` and ``SSL_CERT_DIR``, which OpenSSL would add to the default store, do
not take part, because the context is filled from the Windows stores through the public
``ssl.enum_certificates`` instead of ``load_default_certs``. On another operating system (CI only;
the product is Windows 11) the stdlib default context is used and those variables apply.

``SSLKEYLOGFILE`` is switched off as well: Python would otherwise write the TLS session secrets of
every connection to that file, which is a way to read the traffic, key header included.
"""

import ssl
import sys
from contextlib import suppress
from pathlib import Path
from typing import Final

from trader.adapters.base.transport.faults import RequestRefusedError

_WINDOWS_STORES: Final = ("ROOT", "CA")
_X509_ASN: Final = "x509_asn"


def build_tls_context(trust_anchor_file: Path | None) -> ssl.SSLContext:
    """A verifying client context.

    Raises:
        RequestRefusedError: ``trust_anchor_file`` cannot be read or holds no certificate, or the
            Windows store gave no root at all (nothing could ever verify: fail closed).
    """
    if trust_anchor_file is not None:
        try:
            context = ssl.create_default_context(
                ssl.Purpose.SERVER_AUTH, cafile=str(trust_anchor_file)
            )
        except (OSError, ssl.SSLError):
            raise RequestRefusedError("trust anchor file cannot be loaded") from None
    elif sys.platform == "win32":
        context = _windows_store_context()
    else:
        context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.verify_flags |= ssl.VERIFY_X509_STRICT | ssl.VERIFY_X509_PARTIAL_CHAIN
    # CPython accepts None to switch the key log off; the typeshed stub says str.
    context.keylog_filename = None  # type: ignore[assignment]
    return context


def _windows_store_context() -> ssl.SSLContext:
    """A client context holding the server-authentication roots of the Windows stores only."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    server_auth = ssl.Purpose.SERVER_AUTH.oid
    for store in _WINDOWS_STORES:
        for certificate, encoding, trust in ssl.enum_certificates(store):
            if encoding == _X509_ASN and (
                trust is True or (isinstance(trust, set | frozenset) and server_auth in trust)
            ):
                with suppress(ssl.SSLError):  # one unreadable certificate must not stop the rest
                    context.load_verify_locations(cadata=certificate)
    if not context.get_ca_certs():
        raise RequestRefusedError("the Windows trust store holds no server-authentication root")
    return context
