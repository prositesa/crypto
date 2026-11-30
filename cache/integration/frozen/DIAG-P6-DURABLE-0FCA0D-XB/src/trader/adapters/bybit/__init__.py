"""The Bybit adapter: V5 USDT linear perpetuals (listing segment BYBIT_LINEAR, venue BYBIT).

Owner document: the multi-venue plan of 2026-10-16, .cache/mv-design/PLAN.md (sections 4.2 and
4.6, tasks MV7, MV9, MV13, MV17, MV19 and MV22) and its evidence .cache/mv-design/bybit-v5.
Filled in: the multi-venue build. The task MV0 created this package; the public read side (MV7)
is here now; the signing and key reads (MV9) and the announcements reader (MV13) come next. Its
write side (MV17) exists only behind the venue licence of its verifier row.
Step 1b adds nothing here unless the phase above names Phase 1.

Bounds that hold for every line of code here: tests/architecture/rules/scope_mv.py lists this
package (``MV_PACKAGES``) and grants it, by exact rows, only what a task of the plan names, so
every other network import, host, order name or private path in it is a scope finding; the import
contracts AR-D-06-SEAM-MV and AR-D-06-WS-MV keep HTTP and WebSocket libraries out of it, and
AR-MV-INDEP keeps the venue adapters independent of one another.

Task MV7, READ SIDE ONLY (every request is an unsigned GET of public data; ``endpoints`` is the
complete list of paths; no module signs, holds a key or names a write path or a private topic):

* ``settings``: ``BybitReadSettings`` (the three production origins, the category, deadlines,
  response caps, the IP pool) and ``STREAM_ROUTE``;
* ``endpoints``: the read table (GET, path, parameters, rate class) and ``BybitCategory``;
* ``budget``: ``RequestBudget``, the IP pool of 600 requests per 5 s with the product share and the
  600 s stop after an HTTP 403 (VENUE_DOWN);
* ``outcomes``: the retCode table mapped to the L0 ``OutcomeClass``;
* ``parsing``, ``parse_instruments`` (contract records, risk specs, admission, the cursor walk) and
  ``parse_market`` (tickers, book, klines, funding, open interest, risk-limit tiers, trades);
* ``client`` (``BybitReadClient``, the request pipeline) and ``market_client``
  (``BybitMarketClient``, the public REST port);
* ``stream_catalog`` (topic names, the route, the control plan) and ``stream_codec`` (frames to
  decoded events, the ``tickers`` merge; book frames go to ``ws_book.BybitBookSync`` of task MV6).
"""

from trader.adapters.bybit.market_client import BybitMarketClient
from trader.adapters.bybit.settings import BybitReadSettings

__all__ = ["BybitMarketClient", "BybitReadSettings"]
