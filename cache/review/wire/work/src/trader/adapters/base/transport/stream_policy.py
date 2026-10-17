"""The pure checks that run BEFORE any stream I/O: allow-list, route, scheme, ceiling, control type.

Owner document: ARCHITECTURE.md AR-D-06 (the seam; a refusal is local, before any I/O),
    research/binance.md BX-ENV (the hosts) and BX-RL-06 (control rate); the Phase 3 design of
    2026-10-10 (decisions D3, D8, D17).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Nothing here opens a socket, reads a clock or
    imports the WebSocket library, so every rule is a plain function that a table test can drive.

A refusal is a ``StreamRefusedError`` with a short ``rule`` code (``REFUSED_*``); the codes shared
with the fake transport and the behavioural suite live in ``trader_domain.stream_seam``. The checks
repeat what the types already promise (a ``StreamTarget`` holds a normalised origin and a
``StreamRoute``) on purpose: a value forged around its constructor must still be stopped here,
because this is the last check before the network.
"""

import re
from typing import Final

from trader.adapters.base.transport.constants import LOOPBACK_HOSTS
from trader.adapters.base.transport.stream_model import StreamSettings, origin_host
from trader_domain.stream_seam import (
    REFUSED_ORIGIN,
    REFUSED_SESSION_CEILING,
    STREAM_SCHEME_WS,
    STREAM_SCHEME_WSS,
    StreamControl,
    StreamRefusedError,
    StreamRoute,
    StreamTarget,
    normalize_stream_origin,
)

REFUSED_TARGET: Final = "target-type"
REFUSED_ROUTE: Final = "route-not-allowed"
REFUSED_PLAINTEXT: Final = "plaintext-not-allowed"
REFUSED_CONTROL_TYPE: Final = "control-type"
REFUSED_TLS_CONTEXT: Final = "tls-context"

MAX_RETRY_AFTER_DIGITS: Final = 9
"""Engineering bound, no document id: a Retry-After of more digits than this is not a number of
seconds anybody means (and Python refuses to convert a very long digit string)."""

_RETRY_AFTER_SECONDS: Final = re.compile(rf"^[0-9]{{1,{MAX_RETRY_AFTER_DIGITS}}}$")


def check_target(target: object, settings: StreamSettings) -> StreamTarget:
    """``target`` if a connection to it is allowed; otherwise a ``StreamRefusedError``.

    The origin must be on the allow-list exactly (case and default port are normalised by
    ``StreamTarget``), the route must be a ``StreamRoute`` member (no path string of anybody's
    choosing can reach the connection), and a plaintext ``ws`` origin needs the loopback switch
    of the settings AND a loopback host.
    """
    if not isinstance(target, StreamTarget):
        raise StreamRefusedError(REFUSED_TARGET, "a StreamTarget is required")
    route: object = target.route
    if not isinstance(route, StreamRoute):
        raise StreamRefusedError(REFUSED_ROUTE, "the route is not a StreamRoute member")
    try:
        canonical = normalize_stream_origin(target.origin)
    except ValueError:
        raise StreamRefusedError(REFUSED_ORIGIN, "the origin is not canonical") from None
    if canonical != target.origin or canonical not in settings.allowed_origins:
        raise StreamRefusedError(REFUSED_ORIGIN, "the origin is not on the allow-list")
    if canonical.startswith(f"{STREAM_SCHEME_WS}://") and not (
        settings.allow_plaintext_loopback and origin_host(canonical) in LOOPBACK_HOSTS
    ):
        raise StreamRefusedError(REFUSED_PLAINTEXT, "plaintext is allowed on test loopback only")
    return target


def is_secure(target: StreamTarget) -> bool:
    """True for a ``wss`` target (it needs a TLS context); False for the plaintext test origin."""
    return target.origin.startswith(f"{STREAM_SCHEME_WSS}://")


def check_session_ceiling(open_sessions: int, settings: StreamSettings) -> None:
    """Refuse a new connection when ``open_sessions`` (open or being opened) fill the ceiling."""
    if open_sessions >= settings.max_sessions:
        raise StreamRefusedError(REFUSED_SESSION_CEILING, "too many sessions")


def require_control(control: object) -> StreamControl:
    """``control`` if it is a ``StreamControl``; a raw text or any other object is refused.

    The session has no method that takes text, but a caller that ignores the type checker could
    still hand one in; it never reaches the wire.
    """
    if not isinstance(control, StreamControl):
        raise StreamRefusedError(REFUSED_CONTROL_TYPE, "a StreamControl is required")
    return control


def parse_retry_after(value: str | None) -> int | None:
    """Whole seconds of a Retry-After header, or None.

    Only the delta-seconds form is read (ASCII digits, at most ``MAX_RETRY_AFTER_DIGITS``). The
    HTTP-date form and anything else give None: the caller then uses its own backoff, and clamps
    the number it gets (the exchange sent 30, 120 and none, LIVE 2026-10-10).
    """
    if value is None:
        return None
    text = value.strip()
    return int(text) if _RETRY_AFTER_SECONDS.fullmatch(text) else None
