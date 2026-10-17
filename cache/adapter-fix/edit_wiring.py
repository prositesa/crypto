import pathlib

p = pathlib.Path("src/trader/admin/ctl/real_wiring.py")
s = p.read_text(encoding="utf-8")

old = '''The origins are the production hosts of research/binance.md (BX-ENV-01 and BX-SEC-05). The
configuration keys that should hold them (``exchange.rest_base``) are not registered yet, and the
command line deliberately has no option for an origin: the key id travels to the host, so the host
is not something a typed argument or a pasted line may choose. Tests build ``BinanceWiring`` with
settings that point at a loopback server.
'''
new = '''The origins are the production hosts of research/binance.md (BX-ENV-01 and BX-SEC-05). The
configuration keys that should hold them (``exchange.rest_base``) are not registered yet, and the
command line deliberately has no option for an origin: the key id travels to the host, so the host
is not something a typed argument or a pasted line may choose. Tests build ``BinanceWiring`` with
settings that point at a loopback server.

Everything else the read adapter needs from the configuration is read from it here (review finding
F9, GL 4.1): ``exec.recv_window_ms``, ``rate.ip_weight_fraction`` and the ``time.*`` thresholds of
the clock estimator. ``read_settings`` takes any source of configuration values (``Settings`` of
the loader fits); until ``core.db`` rows exist (Phase 5) ``production_settings`` reads the registry
defaults through ``RegistryDefaults``, so the same code path serves both and a stored value will
reach the signed request without another change here.
'''
assert old in s
s = s.replace(old, new)

old = '''from typing import Final

from trader.adapters.base.interface import ExchangeAdapter
'''
new = '''from typing import Final, Protocol, cast

from trader.adapters.base.interface import ExchangeAdapter
'''
assert old in s
s = s.replace(old, new)

old = '''from trader.admin.vault.vault import Vault
from trader.store import Store
from trader.store.grade import SqliteGradeRecord
from trader_domain.clock import Clock
'''
new = '''from trader.admin.vault.vault import Vault
from trader.config.errors import IssueKind, single_issue
from trader.config.keys import (
    EXEC_RECV_WINDOW_MS,
    RATE_IP_WEIGHT_FRACTION,
    TIME_OFFSET_ALARM_MS,
    TIME_RESYNC_INTERVAL_S,
)
from trader.config.registry import DefaultKind, Key
from trader.store import Store
from trader.store.grade import SqliteGradeRecord
from trader_domain.clock import Clock, ClockOffsetPolicy
'''
assert old in s
s = s.replace(old, new)

old = s[s.index("def production_settings() -> BinanceReadSettings:"):s.index("class BinanceWiring:")]
new = '''class ConfigValues(Protocol):
    """A source of configuration values; ``trader.config.Settings`` is one."""

    def get[T](self, key: Key[T]) -> T:
        """The validated value of ``key``."""
        ...


class RegistryDefaults:
    """Every key at its registry default: the configuration of a program with no stored rows.

    Mutable configuration lives in ``core.db`` rows (DP-05) and the loader that reads them is
    Phase 5; until then no row can exist, so the default IS the value in force. The class is the
    seam that Phase 5 replaces by the loaded ``Settings``.
    """

    def get[T](self, key: Key[T]) -> T:
        """The default of ``key``.

        Raises:
            ConfigError: the key has no default value.
        """
        if key.default.kind is not DefaultKind.VALUE:
            raise single_issue(IssueKind.MISSING_REQUIRED, key.name, "the key has no default value")
        return cast("T", key.default.value)


def read_settings(
    config: ConfigValues,
    *,
    futures_origin: str,
    spot_origin: str | None,
    sync_clock_on_connect: bool,
) -> BinanceReadSettings:
    """``BinanceReadSettings`` from the configuration and the hosts the caller names.

    The numbers are read from ``config``: ``exec.recv_window_ms`` (BX-CFG-02),
    ``rate.ip_weight_fraction`` (BX-CFG-14), ``time.offset_alarm_ms`` and
    ``time.resync_interval_s`` (BX-CFG-03). The other estimator thresholds are not configuration
    keys yet (no document names them) and stay the defaults of ``ClockOffsetPolicy``.

    Raises:
        ConfigError: a key has no value.
    """
    return BinanceReadSettings(
        futures_origin=futures_origin,
        spot_origin=spot_origin,
        sync_clock_on_connect=sync_clock_on_connect,
        recv_window_ms=config.get(EXEC_RECV_WINDOW_MS),
        ip_weight_fraction=config.get(RATE_IP_WEIGHT_FRACTION),
        clock_policy=ClockOffsetPolicy(
            offset_alarm_ms=config.get(TIME_OFFSET_ALARM_MS),
            resync_interval_s=config.get(TIME_RESYNC_INTERVAL_S),
        ),
    )


def production_settings(config: ConfigValues | None = None) -> BinanceReadSettings:
    """The settings of the real exchange, with the numbers from ``config`` (default: the registry).

    ``sync_clock_on_connect`` is off because the preflight measures the clock offset itself, once:
    leaving it on would make every command measure it twice.
    """
    return read_settings(
        RegistryDefaults() if config is None else config,
        futures_origin=PRODUCTION_FUTURES_ORIGIN,
        spot_origin=PRODUCTION_SPOT_ORIGIN,
        sync_clock_on_connect=False,
    )


'''
s = s.replace(old, new)
p.write_text(s, encoding="utf-8", newline="\n")
