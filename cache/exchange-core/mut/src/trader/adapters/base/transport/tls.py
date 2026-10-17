"""The TLS policy, one function for both implementations.

Both implementations receive the SAME ``ssl.SSLContext``, so they cannot differ in what they
trust: certificate verification on (``CERT_REQUIRED``), host name checking on, TLS 1.2 or newer,
and no way to turn any of it off. ``trust_anchor_file`` replaces the system trust store with the
CA certificates in one PEM file (tests, pinning); without it the context trusts the Windows
certificate store through ``ssl.create_default_context``.

Residual, stated: OpenSSL lets the environment variables ``SSL_CERT_FILE`` and ``SSL_CERT_DIR``
add trust anchors to the default store. They are set by the same Windows user that holds the
exchange key (isolation level L1, README RD-Q-17/18/19 resolution); pinning the exchange CA with
``trust_anchor_file`` closes this where it matters.
"""

import ssl
from pathlib import Path

from trader.adapters.base.transport.faults import RequestRefusedError


def build_tls_context(trust_anchor_file: Path | None) -> ssl.SSLContext:
    """A verifying client context.

    Raises:
        RequestRefusedError: ``trust_anchor_file`` cannot be read or holds no certificate.
    """
    if trust_anchor_file is None:
        context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    else:
        try:
            context = ssl.create_default_context(
                ssl.Purpose.SERVER_AUTH, cafile=str(trust_anchor_file)
            )
        except (OSError, ssl.SSLError):
            raise RequestRefusedError("trust anchor file cannot be loaded") from None
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context
