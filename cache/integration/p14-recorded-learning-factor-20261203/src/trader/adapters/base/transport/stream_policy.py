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
because this is the last check before the network. That includes a SUBCLASS: only the exact classes
``StreamTarget`` and ``StreamControl`` pass (in the review of 2026-10-10 a subclass that overrode
``url`` was connected to a private stream path with a key in its query string), and what the checks
return is a fresh object built from the checked fields, so the caller never reads a property that
somebody replaced.

Kraken plan task KR4: ``keepalive_interval_s`` says whether a connection sends WebSocket protocol
Ping frames of its own (only a route whose dialect pings at the protocol level: Kraken) and how
often. It is decided here, from the checked target and the settings, before the connection is
opened, so the WebSocket module only passes the number on.
"""

import re
from typing import Final

from trader.adapters.base.transport.constants import LOOPBACK_HOSTS
from trader.adapters.base.transport.stream_model import StreamSettings, origin_host
from trader_domain.stream_seam import (
    PING_RULES,
    REFUSED_ORIGIN,
    REFUSED_SESSION_CEILING,
    STREAM_SCHEME_WS,
    STREAM_SCHEME_WSS,
    PingTrigger,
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
REFUSED_CONTROL_VALUE: Final = "control-value"
REFUSED_TLS_CONTEXT: Final = "tls-context"

MAX_RETRY_AFTER_DIGITS: Final = 9
"""Engineering bound, no document id: a Retry-After of more digits than this is not a number of
seconds anybody means (and Python refuses to convert a very long digit string)."""

_RETRY_AFTER_SECONDS: Final = re.compile(rf"^[0-9]{{1,{MAX_RETRY_AFTER_DIGITS}}}$")


def check_target(target: object, settings: StreamSettings) -> StreamTarget:
    """A fresh ``StreamTarget`` equal to ``target`` if a connection is allowed, else a refusal.

    The origin must be on the allow-list exactly (case and default port are normalised by
    ``StreamTarget``), the route must be a ``StreamRoute`` member (no path string of anybody's
    choosing can reach the connection), and a plaintext ``ws`` origin needs the loopback switch
    of the settings AND a loopback host.
    """
    if type(target) is not StreamTarget:  # not isinstance: a subclass can replace ``url``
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
    return StreamTarget(canonical, route)


def is_secure(target: StreamTarget) -> bool:
    """True for a ``wss`` target (it needs a TLS context); False for the plaintext test origin."""
    return target.origin.startswith(f"{STREAM_SCHEME_WSS}://")


def keepalive_interval_s(target: StreamTarget, settings: StreamSettings) -> float | None:
    """Seconds between the WebSocket protocol Ping frames of a connection to ``target``, or None.

    Only a route whose dialect has the PROTOCOL ping rule (Kraken) gets a number: the settings'
    ``protocol_ping_s``. The library then sends an empty Ping frame at that interval and never
    closes the connection over a late Pong (the transport passes no pong deadline): a silent
    connection is found by the caller's silence rule, which reads the heartbeat feed. Every other
    dialect answers None, so its connections send no Ping frame of their own (Binance pings
    itself; Bybit and OKX ping with a control message of the seam).
    """
    if PING_RULES[target.route.dialect].trigger is not PingTrigger.PROTOCOL:
        return None
    return float(settings.protocol_ping_s)


def check_session_ceiling(open_sessions: int, settings: StreamSettings) -> None:
    """Refuse a new connection when ``open_sessions`` (open or being opened) fill the ceiling."""
    if open_sessions >= settings.max_sessions:
        raise StreamRefusedError(REFUSED_SESSION_CEILING, "too many sessions")


def require_control(control: object) -> StreamControl:
    """A fresh, re-validated ``StreamControl`` equal to ``control``; anything else is refused.

    The session has no method that takes text, but a caller that ignores the type checker could
    still hand one in; it never reaches the wire. Only the exact class passes (a subclass could
    replace a field), and the fields are validated again by building a new object, so a message
    forged around its constructor (51 names, a quote in a name) is refused here too. The rebuilt
    message keeps its dialect (multi-venue plan MV5): a Bybit or OKX control is never re-encoded
    as a Binance one.
    """
    if type(control) is not StreamControl:
        raise StreamRefusedError(REFUSED_CONTROL_TYPE, "a StreamControl is required")
    try:
        return StreamControl(control.method, control.params, control.request_id, control.dialect)
    except (TypeError, ValueError):
        raise StreamRefusedError(
            REFUSED_CONTROL_VALUE, "the control message is not valid"
        ) from None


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
