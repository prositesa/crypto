"""The real world of the ``exchange`` commands: the transport and the keyless ``BinanceAdapter``.

Owner document: ARCHITECTURE.md AR-D-06 and AR-R-01 (the composition root builds the adapter and
    hands it in), SECURITY.md section 12 (outbound text is scrubbed), research/binance.md BX-ENV-01
    and BX-SEC-05 (the hosts), BX-CFG-01 (hosts are configuration).
Filled in: Phase 2 (AR-P-02). Phase 6 (P6R-08, SI9 single key custody) removed the keyed read
    adapter and the key-record reads: Core holds no key, vault or signing path; exchange keys live
    only in the SafeBox.

``BinanceWiring`` implements ``ExchangeWiring``: ``public_adapter`` builds ``BinanceAdapter``
WITHOUT credentials and without the spot and COIN-M origins, over a transport that allows only the
configured futures origin, so a ping cannot sign anything.

The origins are imported from the neutral ``public_settings`` module: the production hosts of
research/binance.md (BX-ENV-01 and BX-SEC-05). The configuration keys that should hold them
(``exchange.rest_base``) are not registered yet, and the command line deliberately has no option
for an origin. Tests build ``BinanceWiring`` with settings that point at a loopback server.

Everything else the adapter needs from the configuration is read from it here (review finding F9,
GL 4.1): ``exec.recv_window_ms``, ``rate.ip_weight_fraction`` and the ``time.*`` thresholds of the
clock estimator. ``read_settings`` takes any source of configuration values (``Settings`` of the
loader fits); ``production_settings`` reads the registry defaults through ``RegistryDefaults``.

The transport is created inside the event loop that uses it (``create_transport`` requires that),
so ``public_adapter`` is called from inside the running loop.
"""

from trader.adapters.base.interface import ExchangeAdapter
from trader.adapters.base.transport import (
    HttpTransport,
    PatternScrubber,
    TransportKind,
    create_transport,
)
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import BinanceClockBundle, effective_binance_clock_settings
from trader.admin.ctl.public_settings import (
    PRODUCTION_COIN_M_ORIGIN,
    PRODUCTION_FUTURES_ORIGIN,
    PRODUCTION_SPOT_ORIGIN,
    ConfigValues,
    RegistryDefaults,
    read_settings,
)
from trader_domain.clock import Clock


def production_settings(config: ConfigValues | None = None) -> BinanceReadSettings:
    """The settings of the real exchange, with the numbers from ``config`` (default: the registry).

    ``sync_clock_on_connect`` is off because the preflight measures the clock offset itself, once:
    leaving it on would make every command measure it twice.
    """
    return read_settings(
        RegistryDefaults() if config is None else config,
        futures_origin=PRODUCTION_FUTURES_ORIGIN,
        spot_origin=PRODUCTION_SPOT_ORIGIN,
        coin_m_origin=PRODUCTION_COIN_M_ORIGIN,
        sync_clock_on_connect=False,
    )


class BinanceWiring:
    """The ``ExchangeWiring`` of the real program. See the module docstring."""

    def __init__(
        self,
        *,
        clock: Clock,
        settings: BinanceReadSettings,
        transport_kind: TransportKind = TransportKind.HTTPX2,
        allow_plaintext_loopback: bool = False,
    ) -> None:
        """Keep the parts. Nothing is read, opened or sent here.

        ``allow_plaintext_loopback`` lets the transport talk plain HTTP to a loopback address; it
        exists for the tests that run a fake server and is never set by ``entry``.
        """
        self._clock = clock
        self._settings = settings
        self._transport_kind = transport_kind
        self._allow_plaintext_loopback = allow_plaintext_loopback

    def _transport(self, settings: BinanceReadSettings) -> HttpTransport:
        return create_transport(
            self._transport_kind,
            settings.transport_settings(allow_plaintext_loopback=self._allow_plaintext_loopback),
            self._clock,
            PatternScrubber(),
        )

    def public_adapter(self, *, clock_samples: int | None = None) -> ExchangeAdapter:
        """A keyless adapter on the futures origin only. Not yet connected."""
        original = effective_binance_clock_settings(
            self._settings, clock_policy=self._settings.clock_policy
        )
        policy = original.clock_policy
        if clock_samples is not None:
            policy = policy.model_copy(update={"sample_count": clock_samples})
        settings = original.model_copy(
            update={"spot_origin": None, "coin_m_origin": None, "clock_policy": policy}
        )
        bundle = BinanceClockBundle(
            settings=settings,
            transport=self._transport(settings),
            clock=self._clock,
            budgets=default_budgets(settings, self._clock),
            states=(),
            ledgers=(),
        )
        return bundle.new_adapter(credentials=None)


# Compatibility reexports of the former composition-root public helpers.
__all__ = [
    "PRODUCTION_COIN_M_ORIGIN",
    "PRODUCTION_FUTURES_ORIGIN",
    "PRODUCTION_SPOT_ORIGIN",
    "BinanceWiring",
    "ConfigValues",
    "RegistryDefaults",
    "production_settings",
    "read_settings",
]
