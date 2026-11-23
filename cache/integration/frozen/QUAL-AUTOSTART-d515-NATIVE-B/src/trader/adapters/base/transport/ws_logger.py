"""The logger handed to the WebSocket library: a named logger that cannot be turned up by accident.

Owner document: ARCHITECTURE.md AR-D-06 (the seam) and AR-T-05 (the library); the Phase 3 review of
    2026-10-10 (finding F4 of the transport review).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The library logs at DEBUG every frame it sends and receives, every request and response header and
the request line itself (``GET /public/stream HTTP/1.1``, ``User-Agent``, the text of each control
message). Its default logger is ``websockets.client``, which follows the root logger: any later
``logging.basicConfig(level=DEBUG)`` or a ``--verbose`` option would switch that on for the whole
program. A private stream (Phase 5) puts a key into the request line, so the leak would be a secret
in a log file. The transport therefore passes this logger to the library: it has a level of its
own (WARNING), and a logger with an explicit level ignores the level of the root logger, so the
frames and headers are never produced, whatever the program configures elsewhere.
"""

import logging
from typing import Final

LIBRARY_LOGGER_NAME: Final = "trader.adapters.base.transport.ws_library"
"""The name of the logger that the library receives."""

LIBRARY_LOG_LEVEL: Final = logging.WARNING
"""Engineering bound, no document id: the library logs nothing but warnings and errors, which
carry no frame, header or URL, through this logger."""


def library_logger() -> logging.Logger:
    """The pinned logger (the same object every time; the level is set again on every call)."""
    logger = logging.getLogger(LIBRARY_LOGGER_NAME)
    logger.setLevel(LIBRARY_LOG_LEVEL)
    return logger
