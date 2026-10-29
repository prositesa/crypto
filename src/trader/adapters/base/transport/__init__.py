"""HttpTransport seam: typed protocol, two implementations, faults, scrubber and read signing.

Owner document: ARCHITECTURE.md AR-D-06 (the seam), AR-T-05 and AR-RV-06 (httpx2 and the stdlib
    fallback), EXECUTION.md EX-41 (phase to outcome), SECURITY.md sections 4, 11 and 12 (secrets,
    supply chain, redaction), research/binance.md BX-SEC-01/02, BX-TIME-01 and BX-RL-02.
Filled in: Phase 2 (AR-P-02), READ SIDE ONLY. No method but GET exists in this package; the
    package holds no endpoint, no order and no user-stream code, and reads no secret from the
    environment, a file or the Credential Manager (the Vault hands a key object in).
    Phase 3 (AR-P-03) adds the WebSocket stream transport, PUBLIC streams only (see below).

Public API (import from here; implementation modules are internal except ``httpx2_transport``,
which the factory loads on demand):

* the seam: ``HttpTransport``, ``HttpRequest``, ``HttpResponse``, ``Deadlines``,
  ``TransportSettings``, ``HttpMethod``, ``create_transport``, ``TransportKind``,
  ``StdlibHttpTransport``; and, for a caller that needs one kept connection (the clock probes),
  ``SessionTransport`` and ``HttpSession`` (see ``protocol.py``);
* faults: ``TransportFault`` (with ``FaultPhase``, ``FaultClass``, ``FaultReason``),
  ``RequestRefusedError``, ``TransportClosedError``;
* secrets and redaction: ``Secret``, ``Scrubber``, ``PatternScrubber``;
* signing: ``RequestSigner``, ``SigningKey``, ``Ed25519SigningKey``, ``Base64SigningKey`` (adapts
  the Vault signer), ``RawSigner``, ``ExchangeTimeSource``, ``SigningRefusedError``,
  ``API_KEY_HEADER``;
* rate limits: ``extract_rate_limit_headers`` (``rate_limit_headers_from_pairs`` and
  ``retry_after_from_pairs`` for plain header pairs), ``RateLimitHeaders``, ``RateLimitReading``,
  ``RateLimitKind``;
* streams (Phase 3): ``StreamSettings`` and ``create_stream_transport``, which returns the
  ``StreamTransport`` Protocol of ``trader_domain.stream_seam``. The implementation module,
  ``ws_transport``, is the only one that imports ``websockets``; it is loaded by the factory and
  is not exported here, so the Binance codec and the market data hub cannot import it by accident
  (import contract AR-D-06-WS). ``stream_policy`` holds the pure checks that run before any I/O.
"""

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Final, cast

from trader.adapters.base.transport.factory import (
    TransportKind,
    create_stream_transport,
    create_transport,
)
from trader.adapters.base.transport.faults import (
    FaultClass,
    FaultPhase,
    FaultReason,
    RequestRefusedError,
    TransportClosedError,
    TransportFault,
)
from trader.adapters.base.transport.model import (
    Deadlines,
    HttpMethod,
    HttpRequest,
    HttpResponse,
    TransportSettings,
)
from trader.adapters.base.transport.protocol import HttpSession, HttpTransport, SessionTransport
from trader.adapters.base.transport.ratelimit import (
    RateLimitHeaders,
    RateLimitKind,
    RateLimitReading,
    extract_rate_limit_headers,
    rate_limit_headers_from_pairs,
    retry_after_from_pairs,
)
from trader.adapters.base.transport.scrub import PatternScrubber, Scrubber
from trader.adapters.base.transport.secret import Secret
from trader.adapters.base.transport.stdlib_transport import StdlibHttpTransport
from trader.adapters.base.transport.stream_model import StreamSettings

if TYPE_CHECKING:
    from trader.adapters.base.transport.signing import (
        API_KEY_HEADER,
        Base64SigningKey,
        Ed25519SigningKey,
        ExchangeTimeSource,
        RawSigner,
        RequestSigner,
        SigningKey,
        SigningRefusedError,
    )

_SIGNING_EXPORTS: Final = frozenset(
    {
        "API_KEY_HEADER",
        "Base64SigningKey",
        "Ed25519SigningKey",
        "ExchangeTimeSource",
        "RawSigner",
        "RequestSigner",
        "SigningKey",
        "SigningRefusedError",
    }
)


def _make_signing_resolvers() -> tuple[
    Callable[[str], object],
    Callable[[], "type[RequestSigner]"],
    Callable[[], "type[SigningRefusedError]"],
]:
    """Hold the native capsule in a closure; package attribute swaps cannot replace its types."""
    cached: Mapping[str, object] | None = None

    def export(name: str) -> object:
        nonlocal cached
        if cached is None:
            from trader.adapters.base.transport.signing import (  # noqa: PLC0415
                _native_signing_exports,
            )

            cached = _native_signing_exports()
        return cached[name]

    def signer_type() -> "type[RequestSigner]":
        return cast("type[RequestSigner]", export("RequestSigner"))

    def refused_type() -> "type[SigningRefusedError]":
        return cast("type[SigningRefusedError]", export("SigningRefusedError"))

    return export, signer_type, refused_type


_signing_export, _native_request_signer_type, _native_signing_refused_type = (
    _make_signing_resolvers()
)


def __getattr__(name: str) -> object:
    """Preserve the signing API while public transports load no credential implementation."""
    if name not in _SIGNING_EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = _signing_export(name)
    globals()[name] = value
    return value


__all__ = [
    "API_KEY_HEADER",
    "Base64SigningKey",
    "Deadlines",
    "Ed25519SigningKey",
    "ExchangeTimeSource",
    "FaultClass",
    "FaultPhase",
    "FaultReason",
    "HttpMethod",
    "HttpRequest",
    "HttpResponse",
    "HttpSession",
    "HttpTransport",
    "PatternScrubber",
    "RateLimitHeaders",
    "RateLimitKind",
    "RateLimitReading",
    "RawSigner",
    "RequestRefusedError",
    "RequestSigner",
    "Scrubber",
    "Secret",
    "SessionTransport",
    "SigningKey",
    "SigningRefusedError",
    "StdlibHttpTransport",
    "StreamSettings",
    "TransportClosedError",
    "TransportFault",
    "TransportKind",
    "TransportSettings",
    "create_stream_transport",
    "create_transport",
    "extract_rate_limit_headers",
    "rate_limit_headers_from_pairs",
    "retry_after_from_pairs",
]
