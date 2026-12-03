"""Keyless CLI composition: the ``market``, ``risk`` and ``exchange`` routes.

Owner: ARCHITECTURE AR-R-01, Linux plan L6, Phase4 R12, P6R-08 (SI9 single key custody).
Core holds no exchange key, vault or signing path; the keys live only in the SafeBox. Every route
here is public: no key descriptor is accepted, no key is read and nothing is signed. The ``market``
route imports neither the ``exchange`` dispatcher nor its composition.
There is no Windows or missing-backend success fallback.
"""

import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING

from trader.admin.ctl import market, risk
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_wiring import MarketContext, MarketWiring
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from trader.admin.ctl.exchange import ExchangeContext
    from trader.admin.ctl.wiring import ExchangeWiring


def production_market_wiring() -> MarketWiring:
    """Read registry defaults only; open/send nothing during composition."""
    return BinanceMarketWiring.production()


def _main_market(arguments: Sequence[str]) -> int:
    """Use the existing neutral market dispatcher, without importing the exchange route."""
    context = MarketContext.create(SystemClock(), sys.stdout, sys.stderr)
    try:
        wiring = production_market_wiring()
    except Exception as error:  # noqa: BLE001 -- Existing public configuration boundary.
        context.err.line(f"error: bad configuration ({type(error).__name__}); nothing was sent")
        return EXIT_NOT_RUN
    return market.run_market(context, wiring, arguments[1:])


def production_exchange_wiring(context: "ExchangeContext") -> "ExchangeWiring":
    """The real settings and the keyless Binance adapter factory."""
    from trader.admin.ctl.real_wiring import BinanceWiring, production_settings  # noqa: PLC0415

    return BinanceWiring(clock=context.clock, settings=production_settings())


def _main_exchange(arguments: Sequence[str]) -> int:
    """The keyless ``exchange`` dispatcher behind a lazy import seam (and the usage)."""
    from trader.admin.ctl import app, exchange  # noqa: PLC0415

    context = exchange.ExchangeContext.create(SystemClock(), sys.stdout, sys.stderr)
    return app.run(context, production_exchange_wiring(context), arguments)


def main(argv: Sequence[str] | None = None) -> int:
    """Return the existing CLI exit code, never echoing an unvalidated word."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments[:1] == [market.GROUP]:
        return _main_market(arguments)
    if arguments[:1] == [risk.GROUP]:
        return risk.main(arguments)
    return _main_exchange(arguments)
