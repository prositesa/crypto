"""The books over the whole hub core (Phase 3, task T12): supervisor, ingest, store, books, REST.

``make_book_rig`` takes the supervisor rig of task T11 (fake stream transport, real catalog and
decoder, virtual time) and wires the order books into it as the composition root will: the
synchroniser is the link listener, the depth sink and the book top sink; ``BookGenerationHook`` is
the make-before-break hook; a ``SnapshotScheduler`` serves the snapshot requests from a scripted
REST port; a book that is withdrawn together with most others asks the supervisor to restart the
link.
Frames are built from the shapes of the captured ones; the prices of the book are SYNTHETIC but the
top of it is the captured BTCUSDT ``bookTicker`` top, so the ``bookTicker`` frames of ``hubkit``
agree with it.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Final

from tests.unit.marketdata.bookkit import FakeDepthRest
from tests.unit.marketdata.hubkit import Rig, dumps, make_rig
from tests.unit.marketdata.support import run_async
from trader.marketdata.book_sync import BookSynchroniser, book_targets
from trader.marketdata.snapshots import BookGenerationHook, SnapshotScheduler
from trader.marketdata.supervisor import ConnectionSupervisor
from trader_domain.clock import NS_PER_S
from trader_domain.order_book import DepthSnapshot, Level

BTC: Final = "BTCUSDT"
TOP_BID: Final = (Decimal("82784.30"), Decimal("6.401"))
TOP_ASK: Final = (Decimal("82784.40"), Decimal("5.654"))
"""The captured BTCUSDT ``bookTicker`` top (``hubkit.book_ticker_text``)."""


def bid_levels(count: int = 6) -> tuple[Level, ...]:
    """Bids from the captured top downwards, one cent apart."""
    return (
        TOP_BID,
        *((TOP_BID[0] - Decimal("0.01") * step, Decimal(2)) for step in range(1, count)),
    )


def ask_levels(count: int = 6) -> tuple[Level, ...]:
    """Asks from the captured top upwards, one cent apart."""
    return (
        TOP_ASK,
        *((TOP_ASK[0] + Decimal("0.01") * step, Decimal(2)) for step in range(1, count)),
    )


def book_snapshot(last_update_id: int) -> DepthSnapshot:
    """A snapshot of the synthetic book (six levels a side, the whole of it)."""
    return DepthSnapshot(
        last_update_id=last_update_id,
        event_ms=1_000,
        tx_ms=1_000,
        bids=bid_levels(),
        asks=ask_levels(),
        requested_limit=1000,
    )


def depth_frame(  # noqa: PLR0913 - mirrors the fields of a depth frame
    symbol: str,
    first: int,
    last: int,
    prev: int,
    *,
    bids: Sequence[Level] = (),
    asks: Sequence[Level] = (),
    event_ms: int = 1_791_619_800_000,
    venue_tag: int = 1,
) -> str:
    """A diff depth frame as the exchange sends it (combined form, prices as strings)."""
    return dumps(
        {
            "stream": f"{symbol.lower()}@depth@100ms",
            "data": {
                "e": "depthUpdate",
                "E": event_ms,
                "T": event_ms,
                "s": symbol,
                "ps": symbol,
                "U": first,
                "u": last,
                "pu": prev,
                "b": [[str(price), str(quantity)] for price, quantity in bids],
                "a": [[str(price), str(quantity)] for price, quantity in asks],
                "st": venue_tag,
            },
        }
    )


@dataclass
class BookRig:
    """The rig of task T11 with the order books wired in."""

    rig: Rig
    sync: BookSynchroniser
    rest: FakeDepthRest
    scheduler: SnapshotScheduler
    hook: BookGenerationHook
    watched: tuple[str, ...]

    @property
    def supervisor(self) -> ConnectionSupervisor:
        return self.rig.supervisor


def make_book_rig(
    watched: Sequence[str] = (BTC,),
    *,
    round_trip_s: float = 0.2,
    settings_overrides: dict[str, object] | None = None,
    **kwargs: object,
) -> BookRig:
    """A rig whose watched symbols keep local books (``book.min_levels`` is 3 unless overridden)."""
    overrides = {"book_min_levels": 3, **(settings_overrides or {})}
    rig = make_rig(settings_overrides=overrides, **kwargs)  # type: ignore[arg-type]
    sync = BookSynchroniser(rig.clock, rig.store, rig.settings, rig.policy)
    hook = BookGenerationHook(
        sync, rig.clock, rig.waiter, rig.settings.book_align_deadline_s * NS_PER_S
    )
    parts = replace(
        rig.parts,
        listener=sync,
        generations=hook,
        depth_sink=sync.on_depth,
        book_top_sink=sync.on_book_top,
    )
    rig.parts = parts
    rig.supervisor = ConnectionSupervisor(parts, rig.config)

    def restart(link: str, generation: int, symbols: tuple[str, ...]) -> None:
        rig.supervisor.restart_link(link, generation, f"{len(symbols)} books broke together")

    sync.set_fault_sink(restart)
    rest = FakeDepthRest(rig.clock, rig.waiter, round_trip_ns=round(round_trip_s * NS_PER_S))
    scheduler = SnapshotScheduler(rest, rig.clock, rig.waiter)
    return BookRig(rig, sync, rest, scheduler, hook, tuple(watched))


def run_books(
    books: BookRig, scenario: Callable[[], Awaitable[None]], *, check_clean: bool = True
) -> None:
    """Watch the symbols, start the supervisor and the snapshot loop, run the scenario, stop."""
    rig = books.rig

    async def main() -> None:
        rig.carry(list(books.watched))
        books.sync.set_targets(
            book_targets(rig.tracker, list(rig.tracker.watched), rig.catalog, rig.settings)
        )
        async with rig.supervisor:
            loop = asyncio.create_task(books.scheduler.run(books.sync))
            try:
                await scenario()
            finally:
                loop.cancel()
                await asyncio.gather(loop, return_exceptions=True)
        if check_clean:
            assert rig.supervisor.live_tasks == 0
            assert rig.transport.live_sessions == ()
            others = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
            assert others == []

    run_async(main())
