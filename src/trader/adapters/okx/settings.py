"""OKX public origins, deadlines and answer caps (MV8, READ SIDE ONLY).

The two literals are the ONLY MV8 SCOPE-URL grants. Saved DOC changelog recommends
openapi since 2026-05-20; public/business WS run on443, never the retiring8443.
Loopback origins support recorded/fake tests. No environment or credential is read.
"""

from typing import Final, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trader.adapters.base.transport import Deadlines, TransportSettings
from trader.adapters.base.transport.constants import MAX_DEADLINE_MS
from trader.adapters.base.transport.encoding import normalize_origin
from trader.adapters.okx.budget import RequestBudget
from trader.adapters.okx.endpoints import OkxInstrumentType, ResponseCap
from trader_domain.clock import Clock
from trader_domain.stream_seam import StreamRoute, StreamTarget, normalize_stream_origin

PRODUCTION_REST_ORIGIN: Final = "https://openapi.okx.com"
PRODUCTION_STREAM_ORIGIN: Final = "wss://ws.okx.com:443"
TIME_MAX_RESPONSE_BYTES: Final = 4096
DEFAULT_RESPONSE_BYTES: Final = 1024 * 1024
DEFAULT_BULK_BYTES: Final = 16 * 1024 * 1024
DEFAULT_CONNECT_MS: Final = 5000
DEFAULT_IO_MS: Final = 10_000
DEFAULT_TOTAL_MS: Final = 30_000
DEFAULT_CONCURRENCY: Final = 4


class OkxReadSettings(BaseModel):
    """Immutable public settings; the native transport still enforces origin/TLS rules."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    rest_origin: str = PRODUCTION_REST_ORIGIN
    stream_origin: str = PRODUCTION_STREAM_ORIGIN
    inst_type: OkxInstrumentType = OkxInstrumentType.SWAP
    connect_ms: int = Field(default=DEFAULT_CONNECT_MS, gt=0, le=MAX_DEADLINE_MS)
    write_ms: int = Field(default=DEFAULT_IO_MS, gt=0, le=MAX_DEADLINE_MS)
    read_ms: int = Field(default=DEFAULT_IO_MS, gt=0, le=MAX_DEADLINE_MS)
    total_ms: int = Field(default=DEFAULT_TOTAL_MS, gt=0, le=MAX_DEADLINE_MS)
    max_response_bytes: int = Field(default=DEFAULT_RESPONSE_BYTES, gt=0)
    bulk_max_response_bytes: int = Field(default=DEFAULT_BULK_BYTES, gt=0)

    @field_validator("rest_origin")
    @classmethod
    def _rest(cls, value: str) -> str:
        return normalize_origin(value)

    @field_validator("stream_origin")
    @classmethod
    def _stream(cls, value: str) -> str:
        value = normalize_stream_origin(value)
        if ":8443" in value:
            raise ValueError("the retired WS port is not an MV8 route")
        return value

    @model_validator(mode="after")
    def _ordered_deadlines(self) -> Self:
        if self.total_ms < max(self.connect_ms, self.read_ms, self.write_ms):
            raise ValueError("total deadline covers each request phase")
        return self

    def deadlines(self) -> Deadlines:
        """The native seam's four deadlines."""
        return Deadlines(connect_ms=self.connect_ms, write_ms=self.write_ms,
                         read_ms=self.read_ms, total_ms=self.total_ms)

    def response_cap(self, cap: ResponseCap) -> int:
        """A time answer never inherits a large bulk cap."""
        if cap is ResponseCap.TIME:
            return min(TIME_MAX_RESPONSE_BYTES, self.max_response_bytes)
        return self.bulk_max_response_bytes if cap is ResponseCap.BULK else self.max_response_bytes

    def transport_settings(self, *, allow_plaintext_loopback: bool = False) -> TransportSettings:
        """Allow only this REST origin; construction performs no I/O."""
        return TransportSettings(allowed_origins=frozenset({self.rest_origin}),
                                 max_response_bytes=max(self.max_response_bytes,
                                                        self.bulk_max_response_bytes),
                                 max_concurrent_requests=DEFAULT_CONCURRENCY,
                                 allow_plaintext_loopback=allow_plaintext_loopback)

    def stream_target(self, *, business: bool = False) -> StreamTarget:
        """Candles use business; every other MV8 channel uses public."""
        route = StreamRoute.OKX_BUSINESS if business else StreamRoute.OKX_PUBLIC
        return StreamTarget(origin=self.stream_origin, route=route)

    def request_budget(self, clock: Clock) -> RequestBudget:
        """Build once at composition, then share across all OKX read clients."""
        return RequestBudget(clock)
