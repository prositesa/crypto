"""MarketData: streams, candles, order-book integrity, market.db writer.

Owner document: MARKET_INTELLIGENCE.md.
Filled in: Phase 3 (AR-P-03).
Step 1b adds nothing here unless the phase above names Phase 1.

The hub of public market data (read side only). It imports ``trader_domain`` and nothing else of the
project (contract AR-D-08-MD): the Binance codecs, the REST client and the WebSocket transport are
handed in by the composition root behind the Protocols of ``trader_domain.market_ports`` and
``trader_domain.stream_seam``. Task T10 added the passive, synchronous core: ``settings``
(``MarketSettings``, no defaults), ``state`` (the state store and the market view), ``universe``
(listing changes, the watch set, reference symbols), ``feeds`` (bounded queues with loss policies),
``health`` (the counters and the picture of the whole hub) and ``loopmon`` (the event lag and the
event loop lag monitors). Task T11 added the connection supervisor: ``subscriptions`` (the plan of
each connection and the ledger of its control messages), ``link`` (the pure policy: states, backoff,
host budget, watchdog decisions, resume guard), ``ingest`` (frame to decoder to store),
``rotation`` (make-before-break) and ``supervisor`` (the asyncio shell with an idempotent ``start``
and ``stop``). Task T12 added the local order books: ``book_sync`` (the synchronous
``BookSynchroniser``: builds, keeps and withdraws the books of the watch set, per connection
generation), ``resync`` (the hourly allowance, the backoff and the common cause rule), ``topcheck``
(the late-binding cross-check of a book top with the ``bookTicker`` stream) and ``snapshots`` (the
asyncio shell: the paced snapshot scheduler and the make-before-break hook of the books). Task T13
assembled the hub: ``session`` (``MarketHub``, the public API Phase 4 and the commands use, and
``MarketSession``, which owns one task group with an idempotent start and stop), ``publisher`` (the
verdict pass, once per second), ``reconcile`` (the REST proofs of the streams and what a late stream
costs), ``clock_sync`` (the offset to the exchange clock), ``refresh`` (the listing, the trading
schedule and the mark price fallback), ``restmeter`` (the round trip of the small REST reads) and
``events`` (bounded, filtered subscriptions to what the hub sees). Task T14 added the candle
keeping: ``candle_series`` (packed series of closed bars and the memory of their holes),
``candle_store`` (the ``CandleStore``: stream klines, aggregation upward, continuity, back-fill,
the comparison with REST, the candle facts of the verdict publisher), ``history`` (the
``HistoryBootstrap``: the pages of a history plan inside the weight budget) and
``candle_keeper`` (the asyncio shell that runs the small reads and the bootstrap of the watch
set).
"""
