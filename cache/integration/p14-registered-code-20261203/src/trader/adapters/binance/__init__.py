"""BinanceAdapter for USD-M Futures; live writes stay disabled until AR-D-04.

Owner document: EXECUTION.md and research/binance.md.
Filled in: Phase 2 (AR-P-02, read side); write side with Phase 5 (AR-P-05).
Step 1b adds nothing here unless the phase above names Phase 1.

Phase 2 contents, READ SIDE ONLY (every request is a GET; ``endpoints.READ_ENDPOINTS`` is the
complete list of paths):

* ``adapter``: ``BinanceAdapter`` (the ``ExchangeAdapter`` of ``trader.adapters.base``) and
  ``ReadCredentials``;
* ``settings``: ``BinanceReadSettings`` (hosts, deadlines, budget fraction, size caps);
* ``endpoints``: the table of read endpoints with weight, lane and evidence tag;
* ``budget``: the weight budget of the RateGovernor lanes (EXECUTION 12);
* ``client``: the request pipeline (sign, admit, send, classify);
* ``parse_*``, ``parsing``, ``models``: the response parsers and the small result types.

Phase 3 (AR-P-03) adds PUBLIC market data, READ SIDE ONLY, beside it: ``stream_names`` and
``parse_stream`` (stream names and frame decoders), and the REST market reads of both hosts,
``market_endpoints`` (``MARKET_ENDPOINTS``, the complete list of their paths and weights),
``parse_market_rest`` and ``market_client`` (``BinanceMarketClient``, the ``MarketRest`` port of
``trader_domain.market_ports``). The market client spends from the SAME weight budgets as
``BinanceAdapter`` (``adapter.default_budgets``).
"""

from trader.adapters.binance.adapter import BinanceAdapter, ReadCredentials
from trader.adapters.binance.settings import BinanceReadSettings

__all__ = ["BinanceAdapter", "BinanceReadSettings", "ReadCredentials"]
