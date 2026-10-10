"""Settings of the Binance read adapter: hosts, deadlines, the weight fraction, response caps.

Owner document: research/binance.md BX-CFG-01 (hosts are configuration, never hard-coded),
BX-CFG-02 (``exec.recv_window_ms``), BX-CFG-03 (the ``time.*`` keys), BX-CFG-14 (rate fractions),
BX-CFG-17; EXECUTION.md section 12 and 13 (keys ``exec.http.write_timeout_ms``,
``rate.ip_weight_fraction``).
Filled in: Phase 2 (AR-P-02).

The composition root builds this object from the configuration (``exchange.rest_base`` and the
keys named above); no value is read from the environment here and no host name is written in the
code. Defaults exist only where a document gives the number (each is named with its source) or
where it is an engineering bound that says so.

Single definition (GL 4.1, review finding F9): the three numbers that are configuration keys
(``exec.recv_window_ms``, ``rate.ip_weight_fraction`` and the ``time.*`` thresholds of
``ClockOffsetPolicy``) have their default in the registry (``trader.config.keys``, the clock module
for ``time.*``). The field defaults below READ those definitions; they are not second copies, and
the composition root (``trader.admin.ctl.real_wiring``) passes the configured values explicitly.
"""

from pathlib import Path
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trader.adapters.base.transport import Deadlines, TransportSettings
from trader.adapters.base.transport.encoding import normalize_origin
from trader.adapters.binance.budget import DEFAULT_IP_WEIGHT_LIMIT_PER_MINUTE
from trader.config.keys import (
    RATE_IP_WEIGHT_FRACTION_DEFAULT,
    RECV_WINDOW_DEFAULT_MS,
    RECV_WINDOW_MAX_MS,
)
from trader_domain.clock import ClockOffsetPolicy

DEFAULT_CONNECT_MS: Final = 5_000
"""Engineering default for the connect deadline (DNS, TCP and TLS together)."""
DEFAULT_WRITE_MS: Final = 10_000
"""``exec.http.write_timeout_ms`` (EXECUTION.md section 13)."""
DEFAULT_READ_MS: Final = 10_000
"""Engineering default: the longest wait for the next piece of a response."""
DEFAULT_TOTAL_MS: Final = 30_000
"""Engineering default: the whole request, whatever the single waits did."""
DEFAULT_MAX_RESPONSE_BYTES: Final = 4 * 1024 * 1024
"""Cap of an ordinary read answer (engineering bound; the largest ordinary answer is a few hundred
KiB for a large account). It can only LOWER the cap of ``TransportSettings.max_response_bytes``."""
DEFAULT_EXCHANGE_INFO_MAX_BYTES: Final = 16 * 1024 * 1024
"""Cap of the ``exchangeInfo`` answer: it was 1,147,714 bytes for 924 symbols on 2026-10-09
(docs/evidence/phase-2/public-probes.md), and it grows with the listing; ``TransportSettings``
must allow at least this much or the transport refuses the answer first."""
TIME_MAX_RESPONSE_BYTES: Final = 4 * 1024
"""The answer of ``/fapi/v1/time`` is 28 bytes; anything bigger is not that endpoint."""
DEFAULT_MAX_CONCURRENT_REQUESTS: Final = 4
"""Engineering default for ``TransportSettings.max_concurrent_requests``: the adapter issues its
reads one after the other; a few spare slots cover a status page reading in parallel."""


class BinanceReadSettings(BaseModel):
    """Everything the read adapter needs to know that is not a secret."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    futures_origin: str
    """``exchange.rest_base`` (BX-CFG-01), for example the production REST base, no path."""
    spot_origin: str | None = None
    """The host of ``GET /sapi/v1/account/apiRestrictions`` (BX-SEC-05); None disables the read."""
    coin_m_origin: str | None = None
    """The host of the two COIN-M reads of ``BX-DC-13.coinm_flat`` (``/dapi/``, BX-ACC-01); None
    disables them: the read then fails locally, before anything is signed or sent. Its requests are
    charged to the same weight pool as ``futures_origin`` (one pool for USD-M and COIN-M, fact 9
    of binance.md), so there is no weight limit of its own."""
    connect_ms: int = Field(default=DEFAULT_CONNECT_MS, gt=0)
    write_ms: int = Field(default=DEFAULT_WRITE_MS, gt=0)
    read_ms: int = Field(default=DEFAULT_READ_MS, gt=0)
    total_ms: int = Field(default=DEFAULT_TOTAL_MS, gt=0)
    recv_window_ms: int = Field(default=RECV_WINDOW_DEFAULT_MS, gt=0, le=RECV_WINDOW_MAX_MS)
    """``exec.recv_window_ms`` (BX-CFG-02; BX-TIME-01: Binance recommends 5000 or less)."""
    ip_weight_fraction: float = Field(
        default=RATE_IP_WEIGHT_FRACTION_DEFAULT, gt=0, le=1, allow_inf_nan=False
    )
    """``rate.ip_weight_fraction`` (BX-CFG-14): the share of the pool the non-PROTECT lanes use."""
    ip_weight_limit_per_minute: int = Field(default=DEFAULT_IP_WEIGHT_LIMIT_PER_MINUTE, gt=0)
    spot_weight_limit_per_minute: int | None = Field(default=None, gt=0)
    """None: the spot pool is not known (RV), so no cap is enforced there; bans still apply. The
    COIN-M host has no such field: it spends from the pool of ``ip_weight_limit_per_minute``."""
    max_response_bytes: int = Field(default=DEFAULT_MAX_RESPONSE_BYTES, gt=0)
    exchange_info_max_bytes: int = Field(default=DEFAULT_EXCHANGE_INFO_MAX_BYTES, gt=0)
    sync_clock_on_connect: bool = True
    clock_policy: ClockOffsetPolicy = Field(default_factory=ClockOffsetPolicy)
    """The ``time.*`` thresholds (BX-CFG-03); the defaults are those of ``ClockOffsetPolicy``."""

    @field_validator("futures_origin", "spot_origin", "coin_m_origin")
    @classmethod
    def _canonical_origin(cls, value: str | None) -> str | None:
        return None if value is None else normalize_origin(value)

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

    def origins(self) -> frozenset[str]:
        """Every origin this adapter names; they are the ``allowed_origins`` of the transport."""
        found = {self.futures_origin}
        for optional in (self.spot_origin, self.coin_m_origin):
            if optional is not None:
                found.add(optional)
        return frozenset(found)

    def transport_settings(
        self, *, trust_anchor_file: Path | None = None, allow_plaintext_loopback: bool = False
    ) -> TransportSettings:
        """The ``TransportSettings`` that fit this adapter: its origins and a cap that lets the
        largest answer (``exchangeInfo``) through.

        ``allow_plaintext_loopback`` exists for the loopback fake servers of the tests only.
        """
        return TransportSettings(
            allowed_origins=self.origins(),
            max_response_bytes=max(self.max_response_bytes, self.exchange_info_max_bytes),
            max_concurrent_requests=DEFAULT_MAX_CONCURRENT_REQUESTS,
            trust_anchor_file=trust_anchor_file,
            allow_plaintext_loopback=allow_plaintext_loopback,
        )
