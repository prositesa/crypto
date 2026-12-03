"""Choose the implementation of the seam: ``httpx2`` (default) or stdlib ``http.client``.

The choice is made by the composition root (configuration), never by the adapter. The ``httpx2``
module is imported only when it is asked for, so the fallback works in an environment without it
(AR-T-05 fallback, AR-D-06).

Phase 3 (AR-P-03) adds ``create_stream_transport``: the WebSocket twin, with one implementation.
The module that imports ``websockets`` is loaded on the first call, like ``httpx2``, so importing
this package never loads the WebSocket library and the composition root is the only place that
names the implementation.
"""

from enum import StrEnum

from trader.adapters.base.transport.model import TransportSettings
from trader.adapters.base.transport.protocol import HttpTransport
from trader.adapters.base.transport.scrub import Scrubber
from trader.adapters.base.transport.stdlib_transport import StdlibHttpTransport
from trader.adapters.base.transport.stream_model import StreamSettings
from trader_domain.clock import Clock
from trader_domain.stream_seam import StreamTransport


class TransportKind(StrEnum):
    """The two implementations of AR-D-06."""

    HTTPX2 = "httpx2"
    STDLIB = "stdlib"


def create_transport(
    kind: TransportKind,
    settings: TransportSettings,
    clock: Clock,
    scrubber: Scrubber | None = None,
) -> HttpTransport:
    """Build the transport of ``kind``. Call it from inside the event loop that will use it."""
    if kind is TransportKind.STDLIB:
        return StdlibHttpTransport(settings, clock, scrubber)
    # Imported here on purpose: the fallback must work when httpx2 cannot be imported.
    from trader.adapters.base.transport.httpx2_transport import Httpx2Transport  # noqa: PLC0415

    return Httpx2Transport(settings, clock, scrubber)


def create_stream_transport(
    settings: StreamSettings,
    clock: Clock,
    scrubber: Scrubber | None = None,
) -> StreamTransport:
    """Build the WebSocket stream transport. Call it from inside the event loop that will use it.

    ``settings`` carries the allow-list (empty refuses every connection), ``clock`` stamps the
    frames, and ``scrubber`` (default: the pattern scrubber) cleans every fault text.
    """
    # Imported here on purpose: this is the one place that names the module importing websockets.
    from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport  # noqa: PLC0415

    return WebSocketStreamTransport(settings, clock, scrubber)
