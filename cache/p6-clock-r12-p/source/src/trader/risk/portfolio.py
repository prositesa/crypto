"""The book of the risk engine and its metrics (Phase 4; ARCHITECTURE AR-P-04, task R11-C9).

Portfolio builds the book and exposes metrics() (P4:1139), the read the dashboard (M62) and
Champion/Challenger (M37) use later (hand-off H5-12): the collector's view of every instrument
of one book with the statistics of an entry (``RiskCollector.collect_book``), then the L0 rows
(``book_exposures``), the sizing equity of the scope (``equity_for_sizing``) and the metrics of
that scope (``book_metrics``). The COIN-M COLLATERAL rows stay in the metrics as R7 measures
them (P4 AMENDMENT 9); which cap they are held against is the engine's concern, not this view.
Nothing here writes, reserves, sends or reads a host clock; a view that cannot be collected
honestly is refused, never filled in.
"""

from trader.risk.inputs import CollectorUnavailable, RiskCollector
from trader.risk.memory_store import NativeRiskRepository, is_native_repository
from trader_domain.risk_book import (
    BookMetrics,
    RiskScope,
    book_exposures,
    book_metrics,
    equity_for_sizing,
)
from trader_domain.risk_intent import RiskBook


class Portfolio:
    """The read-only book of one repository, through the collector that reads it."""

    def __init__(self, repository: NativeRiskRepository, collector: RiskCollector) -> None:
        if not is_native_repository(repository) or type(collector) is not RiskCollector:
            raise TypeError("a portfolio reads one exact repository through its exact collector")
        if collector._repository is not repository:  # noqa: SLF001 - same-package identity check
            raise ValueError("the collector reads another repository")
        self._repository = repository
        self._collector = collector

    async def metrics(self, book: RiskBook, scope: RiskScope) -> BookMetrics:
        """The metrics of ``book`` over ``scope`` (P4 AMENDMENT 5: one venue, or AGGREGATE).

        One collection at the book's current stamp: positions, working entries, reservations
        and the static book of a virtual account, with every row's facts and the book's own
        statistics; the equity is ``E_size`` of the scope.

        Raises:
            TypeError: a book or a scope that is not the exact type.
            CollectorUnavailable: the book is not configured, it moved during the collection
                (its stamp is read again after every read), a port answered another instrument
                or venue, or the book's statistics are unavailable (``collect_book``).
            BookError: CALC_FAILURE for a row whose facts are missing or stale, or a VENUE
                scope without its fresh account; STATS_UNAVAILABLE for a coin of no stress move
                or cluster (``book_exposures``, ``equity_for_sizing``, ``book_metrics``).
        """
        if type(book) is not RiskBook or type(scope) is not RiskScope:
            raise TypeError("metrics needs an exact RiskBook and RiskScope")
        snapshot = self._repository.read(book)
        if snapshot is None:
            raise CollectorUnavailable("the book is not configured")
        inputs, terms = await self._collector.collect_book(book, snapshot.stamp)
        exposures = book_exposures(inputs, terms)
        equity = equity_for_sizing(inputs, scope, terms)
        return book_metrics(scope=scope, equity=equity, exposures=exposures)
