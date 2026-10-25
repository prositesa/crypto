"""Settings of the Bybit public read adapter: origins, category, deadlines, caps and the IP pool.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7, the line
    "settings.py: origins https://api.bybit.com (primary) and https://api.bytick.com (alternative),
    wss://stream.bybit.com; category "linear". These are the ONLY SCOPE-URL grants, added to
    MV_GRANTS"; section 4.2) and the Bybit V5 guide (DOC v5/guide: both REST hosts are mainnet;
    DOC v5/ws/connect: the public linear stream). LIVE 2026-10-15 (.cache/mv-design/fixtures/bybit):
    both REST origins answered ``/v5/market/time`` keyless with the same shape, and the stream
    origin served ``/v5/public/linear`` for 58 s.
Filled in: multi-venue task MV7, READ SIDE ONLY.

The three production origins are code constants here, and only here: they are the exact SCOPE-URL
rows the plan grants this task (tests/architecture/rules/scope_mv.py ``MV_GRANTS``). Everything else
is a field with a default that a document or an engineering bound gives, and the composition root
(tasks MV12 and MV21) builds the object; no value is read from the environment here. A loopback
test origin (the fakes of task MV11) is accepted like any other origin; the transport refuses a
plaintext origin that is not loopback.

Which REST origin is used is ``rest_origin`` (the primary by default); the alternative exists for
the day the primary is unreachable and is chosen by building settings with it, never by this
adapter on its own (no failover, no retry: the read client sends each request once).
"""

from pathlib import Path
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trader.adapters.base.transport import Deadlines, TransportSettings
from trader.adapters.base.transport.constants import MAX_DEADLINE_MS
from trader.adapters.base.transport.encoding import normalize_origin
from trader.adapters.bybit.budget import (
    IP_BAN_S,
    IP_POOL_REQUESTS,
    IP_POOL_WINDOW_S,
    PRODUCT_SHARE_DEFAULT,
    RequestBudget,
)
from trader.adapters.bybit.endpoints import BybitCategory, ResponseCap
from trader_domain.clock import Clock
from trader_domain.stream_seam import StreamRoute, StreamTarget, normalize_stream_origin

# The production origins (multi-venue plan task MV7; DOC v5/guide and v5/ws/connect).
PRODUCTION_REST_ORIGIN: Final = "https://api.bybit.com"
ALTERNATIVE_REST_ORIGIN: Final = "https://api.bytick.com"
PRODUCTION_STREAM_ORIGIN: Final = "wss://stream.bybit.com"

STREAM_ROUTE: Final = StreamRoute.BYBIT_LINEAR_PUBLIC
"""The public stream of the USDT linear contracts (task MV5 route ``/v5/public/linear``)."""

DEFAULT_CONNECT_MS: Final = 5_000
"""Engineering default for the connect deadline (DNS, TCP and TLS together)."""
DEFAULT_WRITE_MS: Final = 10_000
"""Engineering default: the longest wait while the request is written."""
DEFAULT_READ_MS: Final = 10_000
"""Engineering default: the longest wait for the next piece of a response."""
DEFAULT_TOTAL_MS: Final = 30_000
"""Engineering default: the whole request, whatever the single waits did."""
DEFAULT_MAX_RESPONSE_BYTES: Final = 1024 * 1024
"""Cap of an ordinary answer (engineering bound; LIVE 2026-10-15 the largest ordinary answer, the
35 risk-limit tiers of BTCUSDT, was about 4 KB)."""
DEFAULT_BULK_MAX_RESPONSE_BYTES: Final = 16 * 1024 * 1024
"""Cap of an answer of every symbol: LIVE 2026-10-15 the instruments page was 849,838 bytes for
906 rows and the tickers 678,155 bytes for 912 rows; the listing grows."""
TIME_MAX_RESPONSE_BYTES: Final = 4 * 1024
"""The answer of ``/v5/market/time`` is 134 bytes (LIVE); anything bigger is not that endpoint."""
DEFAULT_MAX_CONCURRENT_REQUESTS: Final = 4
"""Engineering default for ``TransportSettings.max_concurrent_requests``."""


class BybitReadSettings(BaseModel):
    """Everything the Bybit public read adapter needs to know; nothing in it is a secret."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    rest_origin: str = PRODUCTION_REST_ORIGIN
    """The REST origin every request goes to (the primary, or the alternative, or a test fake)."""
    stream_origin: str = PRODUCTION_STREAM_ORIGIN
    """The origin of the public stream; the route is ``STREAM_ROUTE``."""
    category: BybitCategory = BybitCategory.LINEAR
    """The ``category`` of every read (one member today, see ``endpoints``)."""
    connect_ms: int = Field(default=DEFAULT_CONNECT_MS, gt=0, le=MAX_DEADLINE_MS)
    write_ms: int = Field(default=DEFAULT_WRITE_MS, gt=0, le=MAX_DEADLINE_MS)
    read_ms: int = Field(default=DEFAULT_READ_MS, gt=0, le=MAX_DEADLINE_MS)
    total_ms: int = Field(default=DEFAULT_TOTAL_MS, gt=0, le=MAX_DEADLINE_MS)
    max_response_bytes: int = Field(default=DEFAULT_MAX_RESPONSE_BYTES, gt=0)
    bulk_max_response_bytes: int = Field(default=DEFAULT_BULK_MAX_RESPONSE_BYTES, gt=0)
    ip_requests_per_window: int = Field(default=IP_POOL_REQUESTS, gt=0, le=IP_POOL_REQUESTS)
    """The IP pool (DOC: 600 per 5 s); configurable only downwards."""
    ip_window_s: int = Field(default=IP_POOL_WINDOW_S, ge=IP_POOL_WINDOW_S)
    """The window of the pool (DOC: 5 s); configurable only upwards."""
    product_share: float = Field(default=PRODUCT_SHARE_DEFAULT, gt=0, le=1, allow_inf_nan=False)
    """The share of the pool for the lanes other than PROTECT (plan MV7: 0.5)."""
    ip_ban_s: int = Field(default=IP_BAN_S, ge=IP_BAN_S)
    """How long a 403 stops every call (DOC and plan: 600 s; never less)."""

    @field_validator("rest_origin")
    @classmethod
    def _canonical_rest_origin(cls, value: str) -> str:
        return normalize_origin(value)

    @field_validator("stream_origin")
    @classmethod
    def _canonical_stream_origin(cls, value: str) -> str:
        return normalize_stream_origin(value)

    @model_validator(mode="after")
    def _deadlines_are_ordered(self) -> Self:
        if self.total_ms < max(self.connect_ms, self.read_ms):
            raise ValueError("total_ms must not be below connect_ms or read_ms")
        return self

    def deadlines(self) -> Deadlines:
        """The four deadlines of one request."""
        return Deadlines(
            connect_ms=self.connect_ms,
            write_ms=self.write_ms,
            read_ms=self.read_ms,
            total_ms=self.total_ms,
        )

    def response_cap(self, cap: ResponseCap) -> int:
        """The byte cap of an answer of the given kind."""
        if cap is ResponseCap.TIME:
            return min(TIME_MAX_RESPONSE_BYTES, self.max_response_bytes)
        if cap is ResponseCap.BULK:
            return self.bulk_max_response_bytes
        return self.max_response_bytes

    def origins(self) -> frozenset[str]:
        """Every REST origin this adapter names: the ``allowed_origins`` of its transport."""
        return frozenset({self.rest_origin})

    def transport_settings(
        self, *, trust_anchor_file: Path | None = None, allow_plaintext_loopback: bool = False
    ) -> TransportSettings:
        """The ``TransportSettings`` that fit this adapter: its one origin and a cap that lets the
        largest answer through. ``allow_plaintext_loopback`` exists for the loopback fakes only."""
        return TransportSettings(
            allowed_origins=self.origins(),
            max_response_bytes=max(self.max_response_bytes, self.bulk_max_response_bytes),
            max_concurrent_requests=DEFAULT_MAX_CONCURRENT_REQUESTS,
            trust_anchor_file=trust_anchor_file,
            allow_plaintext_loopback=allow_plaintext_loopback,
        )

    def stream_target(self) -> StreamTarget:
        """Where the public linear stream connects: ``stream_origin`` and ``STREAM_ROUTE``."""
        return StreamTarget(origin=self.stream_origin, route=STREAM_ROUTE)

    def request_budget(self, clock: Clock) -> RequestBudget:
        """The IP pool of this process for the Bybit REST origins (one per process: both origins
        and every lane share it, so the composition root builds it once)."""
        return RequestBudget(
            clock,
            requests_per_window=self.ip_requests_per_window,
            window_s=self.ip_window_s,
            product_share=self.product_share,
            ban_s=self.ip_ban_s,
        )


__all__ = [
    "ALTERNATIVE_REST_ORIGIN",
    "DEFAULT_BULK_MAX_RESPONSE_BYTES",
    "DEFAULT_CONNECT_MS",
    "DEFAULT_MAX_RESPONSE_BYTES",
    "DEFAULT_READ_MS",
    "DEFAULT_TOTAL_MS",
    "DEFAULT_WRITE_MS",
    "PRODUCTION_REST_ORIGIN",
    "PRODUCTION_STREAM_ORIGIN",
    "STREAM_ROUTE",
    "TIME_MAX_RESPONSE_BYTES",
    "BybitReadSettings",
]
