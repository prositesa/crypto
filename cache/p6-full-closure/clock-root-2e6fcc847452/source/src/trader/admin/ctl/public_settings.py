"""Public Binance configuration shared by the credentialed and public composition roots.

Owner document: ARCHITECTURE.md AR-R-01, research/binance.md BX-ENV-01/BX-CFG-01..03 and
BX-CFG-14, Phase 3 T16 and Phase 4 R12. Filled in: Phase 4 (AR-P-04), extracted without changing
Phase 2/3 defaults. This module reads registry values only; it imports no Vault or signing code.
Production hosts are defined once here and granted to this exact file by the scope scanner.
"""

from typing import Final, Protocol, cast

from trader.adapters.binance.settings import BinanceReadSettings
from trader.config.errors import IssueKind, single_issue
from trader.config.keys import (
    EXEC_RECV_WINDOW_MS,
    RATE_IP_WEIGHT_FRACTION,
    TIME_OFFSET_ALARM_MS,
    TIME_RESYNC_INTERVAL_S,
)
from trader.config.registry import DefaultKind, Key
from trader_domain.clock import ClockOffsetPolicy

PRODUCTION_FUTURES_ORIGIN: Final = "https://fapi.binance.com"
"""BX-ENV-01: production REST base of USD-M Futures."""
PRODUCTION_SPOT_ORIGIN: Final = "https://api.binance.com"
"""BX-SEC-05: the spot API restrictions host (never enabled by the public factory)."""
PRODUCTION_COIN_M_ORIGIN: Final = "https://dapi.binance.com"
"""BX-ACC-01: production REST base of COIN-M Futures."""


class ConfigValues(Protocol):
    """A source of registry configuration values; Settings is one."""

    def get[T](self, key: Key[T]) -> T:
        """The configured value of this key."""
        ...


class RegistryDefaults:
    """The configuration in force before Phase 5 has stored override rows."""

    def get[T](self, key: Key[T]) -> T:
        """The registry default, or the existing named missing-value error."""
        if key.default.kind is not DefaultKind.VALUE:
            raise single_issue(IssueKind.MISSING_REQUIRED, key.name, "the key has no default value")
        return cast("T", key.default.value)


def read_settings(
    config: ConfigValues,
    *,
    futures_origin: str,
    spot_origin: str | None,
    coin_m_origin: str | None,
    sync_clock_on_connect: bool,
) -> BinanceReadSettings:
    """Read the existing four configured numbers while retaining every model default."""
    return BinanceReadSettings(
        futures_origin=futures_origin,
        spot_origin=spot_origin,
        coin_m_origin=coin_m_origin,
        sync_clock_on_connect=sync_clock_on_connect,
        recv_window_ms=config.get(EXEC_RECV_WINDOW_MS),
        ip_weight_fraction=config.get(RATE_IP_WEIGHT_FRACTION),
        clock_policy=ClockOffsetPolicy(
            offset_alarm_ms=config.get(TIME_OFFSET_ALARM_MS),
            resync_interval_s=config.get(TIME_RESYNC_INTERVAL_S),
        ),
    )


def production_read_settings(config: ConfigValues | None = None) -> BinanceReadSettings:
    """Market settings: futures hosts only, and the hub owns clock measurement."""
    return read_settings(
        RegistryDefaults() if config is None else config,
        futures_origin=PRODUCTION_FUTURES_ORIGIN,
        spot_origin=None,
        coin_m_origin=PRODUCTION_COIN_M_ORIGIN,
        sync_clock_on_connect=False,
    )
