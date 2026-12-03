"""Settings of the WebSocket stream transport: what it is allowed to connect to and how.

Owner document: ARCHITECTURE.md AR-D-06 (the seam), AR-T-05 (the WebSocket library) and AR-L-01;
    research/binance.md BX-RL-06 (10 incoming messages per second, 1024 streams per connection)
    and BX-ENV (hosts); the Phase 3 design of 2026-10-10 (decisions D3, D5, D6, D8, D17).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. The settings name PUBLIC stream origins only; there
    is no field for a path, a query, a header, a sub-protocol or a proxy, so none of them can be
    configured. Kraken plan task KR4 (.cache/kr-design/PLAN.md) adds the interval of the WebSocket
    protocol Ping frames of a dialect that pings at the protocol level (Kraken).

``StreamSettings`` is the stream twin of ``TransportSettings``: a frozen, strict model that holds
the allow-list of origins, the plaintext-loopback switch for tests, the trust anchor, the user
agent and the limits of the transport. It reads nothing from the environment, a file or the
Credential Manager; the composition root fills it (the origins are the production stream hosts of
BX-ENV, fixed in code there, or the registry key ``stream.coinm_host`` picks one of them).

Every number below is an engineering bound of this package and says so; no document gives these
figures, and the connection limits that the exchange states are in ``trader_domain.stream_seam``.
"""

import re
from pathlib import Path
from typing import Final, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trader.adapters.base.transport.constants import (
    DEFAULT_USER_AGENT,
    LOOPBACK_HOSTS,
    MAX_HEADER_VALUE_CHARS,
    MS_PER_S,
)
from trader_domain.stream_seam import (
    CONTROL_FRAMES_PER_SECOND,
    KRAKEN_PING_INTERVAL_MS,
    MAX_KRAKEN_PING_INTERVAL_MS,
    MIN_PING_INTERVAL_MS,
    STREAM_SCHEME_WS,
    normalize_stream_origin,
)

_STRICT: Final = ConfigDict(frozen=True, extra="forbid", strict=True, arbitrary_types_allowed=True)
_HEADER_VALUE: Final = re.compile(r"^[\x20-\x7e\t]*$")

DEFAULT_MAX_FRAME_BYTES: Final = 1024 * 1024
"""Engineering bound, no document id: the largest message the transport accepts, after
decompression (LIVE 2026-10-10: the largest frame seen was 125,333 bytes, an array of
``!markPrice@arr@1s``, so the cap is 8 times the largest frame). A larger message ends the session
with FRAME_TOO_LARGE. The cap counts payload bytes, not frames: a fragmented message is held as a
list of fragments until it is complete, and 1-byte continuation frames cost about 175 bytes of
client memory per payload byte (tracemalloc, review of 2026-10-10), that is about 65 times the cap
per session at the worst, and at most ``MAX_SESSIONS_CEILING`` sessions exist."""

MAX_FRAME_BYTES_CEILING: Final = 8 * 1024 * 1024
"""Engineering bound, no document id: the configuration cannot raise ``max_frame_bytes`` above
this, so a mistake cannot switch the size cap off."""

MAX_SESSIONS_CEILING: Final = 8
"""Engineering bound, no document id: connections one transport holds at once. The market data
hub needs four (two hosts, two routes each); a larger number is a leak, not a plan."""

DEFAULT_PROTOCOL_PING_S: Final = KRAKEN_PING_INTERVAL_MS // MS_PER_S
"""Kraken plan KR4: the default of the class C key ``venue.kraken.ws_ping_s`` (30 s)."""
MIN_PROTOCOL_PING_S: Final = MIN_PING_INTERVAL_MS // MS_PER_S
MAX_PROTOCOL_PING_S: Final = MAX_KRAKEN_PING_INTERVAL_MS // MS_PER_S
"""The bounds of ``protocol_ping_s``: 1 s (more often is a flood) to 50 s, strictly below the 60 s
after which Kraken closes a connection that sent no ping (``KRAKEN_SERVER_PING_LIMIT_MS`` less the
margin ``KRAKEN_PING_MARGIN_MS``; mutation K4-2)."""


def origin_host(origin: str) -> str:
    """The host of a canonical stream origin; an IPv6 literal keeps its brackets."""
    host = urlsplit(origin).hostname or ""
    return f"[{host}]" if ":" in host else host


class StreamSettings(BaseModel):
    """What a stream transport is allowed to do. Every field is configuration.

    ``allowed_origins`` is the only set of origins a connection may name (the Futures stream hosts
    of BX-ENV); the default is EMPTY, which refuses every connection. Spelling variants of one
    origin are one origin and listing both is an error. ``allow_plaintext_loopback`` lets
    ``ws://127.0.0.1``, ``ws://localhost`` and ``ws://[::1]`` origins exist (the loopback test
    server); any other plaintext origin is always refused. ``trust_anchor_file`` replaces the
    system trust store with the CA certificates of that PEM file (tests, pinning); None means the
    system store (``tls.build_tls_context``). ``compression`` offers permessage-deflate (decision
    D5: ON by default; the wire carries 28.6 KB/s instead of 163 KB/s for ``!markPrice@arr@1s``,
    LIVE 2026-10-10); ``max_frame_bytes`` bounds the INFLATED size, so a compressed bomb is
    refused at the cap. ``max_sessions`` is the ceiling of connections that are open or being
    opened. ``control_rate_per_second`` is the limiter of control messages per session (engineering
    bound 4, below the 10 of BX-RL-06). ``protocol_ping_s`` (KR4) is the interval, in whole
    seconds, of the empty WebSocket Ping frames that the library sends on a connection whose
    route's dialect pings at the protocol level (``PingTrigger.PROTOCOL``: Kraken); the
    composition root fills it from ``venue.kraken.ws_ping_s``. Every other connection sends no
    Ping frame of its own.
    """

    model_config = _STRICT

    allowed_origins: frozenset[str] = Field(default_factory=frozenset)
    allow_plaintext_loopback: bool = False
    trust_anchor_file: Path | None = None
    user_agent: str = Field(
        default=DEFAULT_USER_AGENT, min_length=1, max_length=MAX_HEADER_VALUE_CHARS
    )
    compression: bool = True
    max_frame_bytes: int = Field(default=DEFAULT_MAX_FRAME_BYTES, gt=0, le=MAX_FRAME_BYTES_CEILING)
    max_sessions: int = Field(default=MAX_SESSIONS_CEILING, gt=0, le=MAX_SESSIONS_CEILING)
    control_rate_per_second: int = Field(
        default=CONTROL_FRAMES_PER_SECOND, ge=1, le=CONTROL_FRAMES_PER_SECOND
    )
    protocol_ping_s: int = Field(
        default=DEFAULT_PROTOCOL_PING_S, ge=MIN_PROTOCOL_PING_S, le=MAX_PROTOCOL_PING_S
    )

    @field_validator("allowed_origins")
    @classmethod
    def _origins(cls, value: frozenset[str]) -> frozenset[str]:
        normalised = [normalize_stream_origin(item) for item in sorted(value)]
        if len(set(normalised)) != len(normalised):
            raise ValueError("an origin is listed twice (two spellings of one origin)")
        return frozenset(normalised)

    @field_validator("user_agent")
    @classmethod
    def _user_agent(cls, value: str) -> str:
        if not _HEADER_VALUE.fullmatch(value):
            raise ValueError("user agent holds a control or non-ASCII character")
        return value

    @model_validator(mode="after")
    def _plaintext_only_on_loopback(self) -> Self:
        for origin in self.allowed_origins:
            if origin.startswith(f"{STREAM_SCHEME_WS}://") and not (
                self.allow_plaintext_loopback and origin_host(origin) in LOOPBACK_HOSTS
            ):
                raise ValueError("a plaintext origin is allowed only on loopback in tests")
        return self
