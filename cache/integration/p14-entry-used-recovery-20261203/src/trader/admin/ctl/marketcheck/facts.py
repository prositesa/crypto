"""What one market check run observed: the facts the checks judge (plain immutable values).

"What did the hub show in these seconds, and what did the check read for itself?" ``MarketFacts`` is
the whole answer, taken at the END of the observation window from the hub's public side only (its
view, its health and its diagnostics, never a private attribute) plus the few public REST reads the
check makes itself (the all-symbol ``bookTicker`` of both hosts and the exchange time, for the
cross-check of the listing). Nothing here reads a clock, a file or the network, and nothing holds a
secret: there is none in public market data.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01 to MI-Q09: what is judged), section 3
    (the sources and the route of each stream); research/binance.md BX-DC-06 (a failed read is
    UNKNOWN, never "nothing there"); the Phase 3 design of 2026-10-10 (decisions D7, D17, D18, D23
    and task T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

An absent REST answer is a ``RestRead`` with a failure sentence, never ``None`` alone: a checker
that finds no value and no sentence has a bug and reports UNKNOWN. The route probes are built from
``ProbeCell``: one cell per (host, route, kind of stream) of a link, with the frames of that kind
seen on the link. A cell is DENSE when the stream flows several times a second whatever the market
does (the all-symbol streams and the canary of the link; LIVE 2026-10-10), SPARSE when it carries
per-symbol streams that a quiet market can silence for a long time. Silence of a dense cell is a
fault, silence of a sparse cell proves nothing (decision D10, D18).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader.marketdata.health import HubHealth
from trader.marketdata.link import HealthFlag, LinkFailureKind
from trader.marketdata.session import HubDiagnostics
from trader_domain.clock import OffsetEstimate
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import BookTopBatch, Listing
from trader_domain.market_quality import GlobalVerdict, InputVerdict, LinkPhase, SymbolVerdict
from trader_domain.venues import require_binance_segment

FSTREAM: Final = "fstream"
DSTREAM: Final = "dstream"
PUBLIC: Final = "public"
MARKET: Final = "market"
"""The words of a link name (``fstream/public``): the host and the route, lower case."""

LINK_SEPARATOR: Final = "/"
ALL_LINKS: Final = (
    f"{FSTREAM}{LINK_SEPARATOR}{PUBLIC}",
    f"{FSTREAM}{LINK_SEPARATOR}{MARKET}",
    f"{DSTREAM}{LINK_SEPARATOR}{PUBLIC}",
    f"{DSTREAM}{LINK_SEPARATOR}{MARKET}",
)
"""The four links a hub can have, in the order of the report."""
ALWAYS_ON_LINKS: Final = ALL_LINKS[:2]
"""The two links every hub has (the universe streams ride them); the other two exist only while a
COIN-M symbol is watched and ``stream.coinm_host`` is ``dstream`` (decision D7)."""


class CellKind(StrEnum):
    """The kinds of stream the route probes tell apart (values are the words of the check ids)."""

    BOOK_TOP = "book_top"
    DEPTH = "depth"
    MARK = "mark"
    KLINE = "kline"
    SESSION = "session"


@dataclass(frozen=True, slots=True, kw_only=True)
class CellSpec:
    """One cell of the route table: a kind of stream on one route of one host.

    ``dense`` cells flow several times a second whatever the market does. ``carries_canary`` marks
    the kind of the link's canary (it proves the link alive). ``per_symbol`` cells exist only when a
    watched symbol rides the host (their frames come from the watch set, not from the universe).
    """

    host: str
    route: str
    kind: CellKind
    dense: bool
    carries_canary: bool
    per_symbol: bool


EXPECTED_CELLS: Final = (
    CellSpec(
        host=FSTREAM,
        route=PUBLIC,
        kind=CellKind.BOOK_TOP,
        dense=True,
        carries_canary=True,
        per_symbol=False,
    ),
    CellSpec(
        host=FSTREAM,
        route=PUBLIC,
        kind=CellKind.DEPTH,
        dense=False,
        carries_canary=False,
        per_symbol=True,
    ),
    CellSpec(
        host=FSTREAM,
        route=MARKET,
        kind=CellKind.MARK,
        dense=True,
        carries_canary=True,
        per_symbol=False,
    ),
    CellSpec(
        host=FSTREAM,
        route=MARKET,
        kind=CellKind.SESSION,
        dense=True,
        carries_canary=False,
        per_symbol=False,
    ),
    CellSpec(
        host=FSTREAM,
        route=MARKET,
        kind=CellKind.KLINE,
        dense=False,
        carries_canary=False,
        per_symbol=True,
    ),
    CellSpec(
        host=DSTREAM,
        route=PUBLIC,
        kind=CellKind.DEPTH,
        dense=True,
        carries_canary=True,
        per_symbol=False,
    ),
    CellSpec(
        host=DSTREAM,
        route=PUBLIC,
        kind=CellKind.BOOK_TOP,
        dense=False,
        carries_canary=False,
        per_symbol=True,
    ),
    CellSpec(
        host=DSTREAM,
        route=MARKET,
        kind=CellKind.MARK,
        dense=True,
        carries_canary=True,
        per_symbol=False,
    ),
    CellSpec(
        host=DSTREAM,
        route=MARKET,
        kind=CellKind.KLINE,
        dense=False,
        carries_canary=False,
        per_symbol=True,
    ),
)
"""The route table of the probes (LIVE 2026-10-10, plan section 1.2). PUBLIC carries ``bookTicker``,
``!bookTicker`` and the diff depth; MARKET carries the mark price (single and array), ``kline`` and
``tradingSession``. ``fstream`` ENFORCES the table (a stream on the wrong route is acknowledged and
silent); ``dstream`` tolerates either route but is probed by the same table. The canary of each link
is the dense stream: ``!bookTicker``, ``!markPrice@arr@1s``, the depth of the COIN-M reference
symbol and its mark price."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ProbeCell:
    """The frames of one kind seen on one link: the first-frame probe of a (host, route, kind).

    ``frames`` counts every frame of the kind since the hub started (all generations of the link),
    ``window_frames`` those of the observation window. An acknowledgement or a
    ``LIST_SUBSCRIPTIONS`` echo is NOT a frame of any kind here: the exchange acknowledges any
    string (decision D17)."""

    host: str
    route: str
    kind: CellKind
    dense: bool
    carries_canary: bool
    frames: int
    window_frames: int

    def __post_init__(self) -> None:
        """Refuse counts no link could have."""
        if self.frames < 0 or self.window_frames < 0 or self.window_frames > self.frames:
            raise ValueError("a cell has 0 <= window_frames <= frames")

    @property
    def check_suffix(self) -> str:
        """``fstream.public.book_top``: the part of the check id after ``MD.route.``."""
        return f"{self.host}.{self.route}.{self.kind.value}"


@dataclass(frozen=True, slots=True, kw_only=True)
class ConnectionFacts:
    """One WebSocket link at the end of the window, with its probes.

    ``link`` is the name the hub gives (``fstream/public``). ``frames`` and ``bytes_received`` count
    since the hub started, ``window_frames`` and ``window_bytes`` the observation window.
    ``sequence_gaps`` counts holes in the gap-free frame numbering of the seam (a hole means a frame
    was lost between the seam and the hub). ``failure`` is the kind of the last unplanned end of a
    connection of this link, if any. ``verdict`` is the hub's own CONNECTION verdict (None when it
    published none).
    """

    link: str
    host: str
    route: str
    phase: LinkPhase
    streams: int
    canary: str
    frames: int
    window_frames: int
    bytes_received: int
    window_bytes: int
    control_replies: int
    canary_frames: int
    sequence_gaps: int
    reconnects_1h: int
    last_frame_age_ms: int | None
    last_canary_age_ms: int | None
    compression: bool
    failure: LinkFailureKind | None
    failure_detail: str
    flags: tuple[HealthFlag, ...]
    verdict: InputVerdict | None
    cells: tuple[ProbeCell, ...]

    def __post_init__(self) -> None:
        """Refuse a link whose name does not say its host and route."""
        if self.link != f"{self.host}{LINK_SEPARATOR}{self.route}":
            raise ValueError("a link is named host/route")


@dataclass(frozen=True, slots=True, kw_only=True)
class RestRead[T]:
    """A public REST answer the check read for itself, or the sentence that says why it is missing.

    Exactly one of ``value`` and ``failure`` is set. ``attempted`` is False when the read was not
    sent at all (the exchange had limited this IP address, 429 or 418: nothing more is asked).
    ``retry_after_ns`` and ``asked_wait_s`` are those of the failure (``MarketRestError``): the wait
    the budget applied, and the wait the exchange's own ``Retry-After`` asked for, so that the
    notice of a 429 or a 418 can name the real wait (SAFE-03, hardening finding H6-F2).
    """

    value: T | None = None
    failure: str = ""
    attempted: bool = True
    retry_after_ns: int | None = None
    asked_wait_s: int | None = None

    def __post_init__(self) -> None:
        """Refuse a read that has both an answer and a failure, or neither, or a negative wait."""
        if (self.value is None) == (not self.failure):
            raise ValueError("a read has a value or a failure sentence, not both and not neither")
        for wait in (self.retry_after_ns, self.asked_wait_s):
            if wait is not None and (self.value is not None or wait < 0):
                raise ValueError("a wait belongs to a failed read and is never negative")


@dataclass(frozen=True, slots=True, kw_only=True)
class WatchFacts:
    """The watch set of the run: what was asked for, what the hub took, what it refused.

    ``requested`` is the list the user gave (empty: the default reference set was used);
    ``refused`` are requested symbols the hub did not take, by reason (``unknown``: in neither
    listing although both were read; ``not_trading``; ``over_limit``). ``unread`` are requested
    symbols the hub did not know while a listing was NOT read: whether they are listed is not known
    (M§73: a fact that was not read is never stated; hardening finding H7-F1), so they are not
    refusals. ``missing_roles`` and ``ambiguous_roles`` are reference roles the listings did not
    fill (only meaningful for the default set).
    """

    requested: tuple[str, ...]
    watched: tuple[str, ...]
    unknown: tuple[str, ...] = ()
    not_trading: tuple[str, ...] = ()
    over_limit: tuple[str, ...] = ()
    unread: tuple[str, ...] = ()
    missing_roles: tuple[str, ...] = ()
    ambiguous_roles: tuple[str, ...] = ()

    @property
    def refused(self) -> tuple[str, ...]:
        """Every requested symbol the hub refused."""
        return (*self.unknown, *self.not_trading, *self.over_limit)


@dataclass(frozen=True, slots=True, kw_only=True)
class MarketFacts:
    """Everything one market check run observed, at the end of the observation window.

    * ``observed_s`` is the length of the window (monotonic seconds), ``created_utc_ns`` the host
      moment at its end, ``exchange_ms`` the exchange time read by ``GET /fapi/v1/time`` (None when
      that read failed), ``first_message_deadline_ms`` is ``data.first_msg_deadline_ms``.
    * ``ready`` and ``ready_missing`` are the hub's readiness at the end of the start-up wait.
    * ``clock`` is the hub's clock estimate (None: the hub gave none).
    * ``usdm_listing`` and ``coinm_listing`` are the hub's listings (None: never read);
      ``usdm_book`` and ``coinm_book`` are the all-symbol ``bookTicker`` rows the check read.
    * ``verdicts`` are the data quality verdicts of every symbol the hub knows (EXCLUDED ones
      included), ``global_verdict`` the verdict of the feed as a whole.
    * ``health`` and ``diagnostics`` are the hub's own pictures of its pipes and counters.
    """

    observed_s: float
    created_utc_ns: int
    exchange_ms: int | None
    first_message_deadline_ms: int
    ready: bool
    ready_missing: tuple[str, ...]
    watch: WatchFacts
    clock: OffsetEstimate | None
    usdm_listing: Listing | None
    coinm_listing: Listing | None
    usdm_book: RestRead[BookTopBatch]
    coinm_book: RestRead[BookTopBatch]
    connections: tuple[ConnectionFacts, ...]
    verdicts: tuple[SymbolVerdict, ...]
    global_verdict: GlobalVerdict
    health: HubHealth
    diagnostics: HubDiagnostics

    def __post_init__(self) -> None:
        """Refuse facts that contradict themselves."""
        if not math.isfinite(self.observed_s) or self.observed_s < 0:
            raise ValueError("observed_s is a finite number of seconds, zero or more")
        if self.created_utc_ns <= 0:
            raise ValueError("created_utc_ns is a positive host moment")
        names = [item.link for item in self.connections]
        if len(set(names)) != len(names):
            raise ValueError("a link is given twice")

    def listing_of(self, venue: ContractVenue) -> Listing | None:
        """The listing of one host, or None.

        Raises:
            ValueError: ``venue`` is not a Binance segment (``venues.require_binance_segment``).
        """
        require_binance_segment(venue)
        return self.usdm_listing if venue is ContractVenue.USD_M else self.coinm_listing

    def book_of(self, venue: ContractVenue) -> RestRead[BookTopBatch]:
        """The all-symbol book tickers the check read for one host.

        Raises:
            ValueError: ``venue`` is not a Binance segment (``venues.require_binance_segment``).
        """
        require_binance_segment(venue)
        return self.usdm_book if venue is ContractVenue.USD_M else self.coinm_book

    @property
    def scored(self) -> tuple[SymbolVerdict, ...]:
        """The verdicts of the symbols that are scored (not EXCLUDED)."""
        return tuple(item for item in self.verdicts if not item.excluded)

    def connection(self, link: str) -> ConnectionFacts | None:
        """The facts of one link by its name, or None."""
        for item in self.connections:
            if item.link == link:
                return item
        return None


def link_order_key(name: str) -> tuple[int, str]:
    """Sort key of a link name: the four known links in report order, any other name after them."""
    position = ALL_LINKS.index(name) if name in ALL_LINKS else len(ALL_LINKS)
    return (position, name)


def link_names(connections: Sequence[ConnectionFacts]) -> tuple[str, ...]:
    """The links the checks cover: the two always-on ones, then any other link that exists."""
    extra = sorted(
        (item.link for item in connections if item.link not in ALWAYS_ON_LINKS),
        key=link_order_key,
    )
    return (*ALWAYS_ON_LINKS, *extra)
