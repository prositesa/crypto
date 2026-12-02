"""The replay driver (Phase 3, task T18): a recording played into the whole hub on virtual time.

``Replay`` builds the hub exactly as the composition root does (real catalog, real decoder, the real
supervisor, books, reconciler, publisher), over the fake stream transport and ``ReplayRest``, and
plays a recording into it: the clock moves to the recorded arrival times, in steps of ``bucket_ms``,
and the frames due are pushed to the open connection that has subscribed to their stream (a frame
for a stream nobody subscribed to is dropped, as the exchange would never have sent it; a connection
that is down gets nothing). Once a second of replay time the verdict of every symbol and of the feed
is copied into a ``Trace``, so that a test can ask what the hub said, second by second.

A fault is a change of the delivered timeline (frames dropped, repeated, reordered, rewritten), of
the connections (a socket cut), or of the REST side (an outage); ``faults.py`` has them. The
exchange (``Truth``) is never faulted: it still has what the hub lost.

The replay clock: the hub starts ``PRE_ROLL_MS`` before the first recorded moment (it needs a few
seconds to read the listings and subscribe), then time runs to the end of the recording.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from tests.integration.marketdata.recording import (
    DSTREAM_MARKET,
    DSTREAM_PUBLIC,
    FSTREAM_MARKET,
    FSTREAM_PUBLIC,
    Frame,
    Recording,
)
from tests.integration.marketdata.replay_rest import ReplayRest
from tests.unit.marketdata.hubkit import (
    ALL_KEYS,
    ORIGINS,
    FixedJitter,
    LoggingTransport,
    RecordingSink,
    VirtualWaiter,
    target_of,
)
from tests.unit.marketdata.hubkit import (
    DSTREAM_MARKET as KEY_DSTREAM_MARKET,
)
from tests.unit.marketdata.hubkit import (
    DSTREAM_PUBLIC as KEY_DSTREAM_PUBLIC,
)
from tests.unit.marketdata.hubkit import (
    FSTREAM_MARKET as KEY_FSTREAM_MARKET,
)
from tests.unit.marketdata.hubkit import (
    FSTREAM_PUBLIC as KEY_FSTREAM_PUBLIC,
)
from tests.unit.marketdata.hubrig import HubRig, QuickDriver
from tests.unit.marketdata.owned_clock_support import owned_test_clock
from tests.unit.marketdata.support import (
    NOW,
    RecordingMarketSourceWriter,
    make_policy,
    make_settings,
    run_async,
)
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.marketdata.session import HubConfig, HubDiagnostics, HubParts, MarketHub
from trader.marketdata.subscriptions import ConnectionKey
from trader_domain.clock import (
    NS_PER_MS,
    ClockOffsetPolicy,
    ManualClock,
)
from trader_domain.market_quality import GlobalVerdict, SymbolVerdict
from trader_domain.order_book import BookState, BookView

PRE_ROLL_MS: Final = 4_000
"""The hub starts this long before the first recorded moment."""
BUCKET_MS: Final = 100
"""Frames are pushed in steps of this many milliseconds of replay time (a frame arrives at the end
of its step, so its lag is at most this much more than the captured one)."""
STARTUP_MS: Final = 12_000
"""Until here the driver gives every task many turns per step (the hub is coming up)."""
STARTUP_ROUNDS: Final = 20
STEADY_ROUNDS: Final = 3
SAMPLE_PERIOD_MS: Final = 1_000
BOOK_LEVELS: Final = 100

KEYS: Final[Mapping[str, ConnectionKey]] = {
    FSTREAM_PUBLIC: KEY_FSTREAM_PUBLIC,
    FSTREAM_MARKET: KEY_FSTREAM_MARKET,
    DSTREAM_PUBLIC: KEY_DSTREAM_PUBLIC,
    DSTREAM_MARKET: KEY_DSTREAM_MARKET,
}


@dataclass(slots=True)
class Trace:
    """What the hub said, second by second: the verdict of every symbol and of the feed."""

    seconds: list[int] = field(default_factory=list)
    symbols: dict[int, Mapping[str, SymbolVerdict]] = field(default_factory=dict)
    feed: dict[int, GlobalVerdict] = field(default_factory=dict)
    books: list[tuple[int, Mapping[str, BookState]]] = field(default_factory=list)
    """The state of every local book at every step of the replay (every ``bucket_ms``)."""

    def record(self, r_ms: int, verdicts: Mapping[str, SymbolVerdict], feed: GlobalVerdict) -> None:
        """Keep the verdicts of one sample."""
        self.seconds.append(r_ms)
        self.symbols[r_ms] = verdicts
        self.feed[r_ms] = feed

    def book_states(
        self, symbol: str, since_ms: int = 0, until_ms: int | None = None
    ) -> list[tuple[int, BookState]]:
        """The state of one local book at every step in a span (replay milliseconds)."""
        return [
            (when, states[symbol])
            for when, states in self.books
            if when >= since_ms and (until_ms is None or when <= until_ms) and symbol in states
        ]

    def of(
        self, symbol: str, since_ms: int = 0, until_ms: int | None = None
    ) -> list[tuple[int, SymbolVerdict]]:
        """The verdicts of one symbol in a span (replay milliseconds), oldest first."""
        return [
            (second, self.symbols[second][symbol])
            for second in self.seconds
            if second >= since_ms and (until_ms is None or second <= until_ms)
        ]


@dataclass(slots=True)
class Action:
    """Something done to the world at a replay time (a socket cut, a REST outage)."""

    r_ms: int
    label: str
    run: Callable[["Replay"], None]


@dataclass(slots=True)
class ReplayResult:
    """What a finished replay leaves for the tests."""

    trace: Trace
    diagnostics: HubDiagnostics
    delivered: int
    dropped_no_peer: int
    dropped_unsubscribed: int
    max_delay_ms: int
    checkpoints: dict[str, HubDiagnostics]
    ghost_samples: tuple[str, ...]
    books: Mapping[str, BookView]
    """The local book of every watched symbol at the end (best ``BOOK_LEVELS`` levels a side)."""
    rig: HubRig
    rest: ReplayRest
    """The REST port of the hub (``rig.rest``, typed): the exchange answers and what was served."""


class Replay:
    """A recording played into the hub (see the module docstring)."""

    def __init__(
        self,
        recording: Recording,
        *,
        frames: Sequence[Frame] | None = None,
        policy_overrides: Mapping[str, Any] | None = None,
        settings_overrides: Mapping[str, Any] | None = None,
        watch: Sequence[str] | None = None,
        until_ms: int | None = None,
        bucket_ms: int = BUCKET_MS,
    ) -> None:
        """Build the hub over ``recording``.

        ``frames`` is the timeline that is DELIVERED (the recording's own unless a fault changed
        it); ``watch`` the symbols that keep a book (the recording's own by default).
        """
        self.recording = recording
        self.bucket_ms = bucket_ms
        self.until_ms = recording.window_ms if until_ms is None else until_ms
        self.frames: list[Frame] = list(recording.frames if frames is None else frames)
        self.frames.sort(key=lambda frame: frame.t_ms)
        self.actions: list[Action] = []
        self.trace = Trace()
        self.delivered = 0
        self.dropped_no_peer = 0
        self.dropped_unsubscribed = 0
        self.max_delay_ms = 0
        """The most a frame waited for the end of its step (always less than ``bucket_ms``)."""
        self.checkpoints: dict[str, HubDiagnostics] = {}
        self.rig = self._build(policy_overrides or {}, settings_overrides or {}, watch)

    # -- construction -------------------------------------------------------------------------

    def _build(
        self,
        policy_overrides: Mapping[str, Any],
        settings_overrides: Mapping[str, Any],
        watch: Sequence[str] | None,
    ) -> HubRig:
        recording = self.recording
        clock = ManualClock((recording.origin_utc_ms - PRE_ROLL_MS) * NS_PER_MS, NOW)
        waiter = VirtualWaiter(clock)
        symbols = recording.watch if watch is None else tuple(watch)
        settings = make_settings(**{"book_watch_symbols": symbols, **settings_overrides})
        policy = make_policy(**policy_overrides)
        events: list[str] = []
        transport = LoggingTransport(clock, events)
        for key in ALL_KEYS:
            transport.endpoint(target_of(key))
        rest = ReplayRest(clock, waiter, recording)
        owned_clock = owned_test_clock(rest, clock, ClockOffsetPolicy())
        sink = RecordingSink()
        parts = HubParts(
            transport=transport,
            catalog=BinanceStreamCatalog(),
            decoder=BinanceStreamDecoder(),
            rest=owned_clock.metered,
            clock_service=owned_clock.service,
            clock=clock,
            waiter=waiter,
            jitter=FixedJitter(1.0),
            rate_sink=sink,
            candles=None,
            source_writer=RecordingMarketSourceWriter(),
        )
        config = HubConfig(settings=settings, policy=policy, origins=ORIGINS, history=None)
        return HubRig(
            clock=clock,
            waiter=waiter,
            driver=QuickDriver(clock, waiter, rounds=STARTUP_ROUNDS),
            transport=transport,
            events=events,
            rest=rest,
            owned_clock=owned_clock,
            hub=MarketHub(parts, config),
            settings=settings,
            policy=policy,
            sink=sink,
            parts=parts,
            config=config,
        )

    @property
    def rest(self) -> ReplayRest:
        """The REST port of the hub (a ``ReplayRest``)."""
        rest = self.rig.rest
        assert isinstance(rest, ReplayRest)
        return rest

    def at(self, r_ms: int, label: str, run: Callable[["Replay"], None]) -> None:
        """Do ``run`` at the first step that ends at or after ``r_ms``."""
        self.actions.append(Action(r_ms, label, run))
        self.actions.sort(key=lambda action: action.r_ms)

    def checkpoint(self, r_ms: int, name: str) -> None:
        """Keep a copy of the diagnostics of the hub as of ``r_ms``."""
        self.at(r_ms, f"checkpoint {name}", lambda replay: replay._keep(name))

    def _keep(self, name: str) -> None:
        self.checkpoints[name] = self.rig.hub.diagnostics()

    # -- time ---------------------------------------------------------------------------------

    @property
    def now_ms(self) -> int:
        """The replay time now (milliseconds after the origin of the recording)."""
        return self.rig.clock.now_utc_ns() // NS_PER_MS - self.recording.origin_utc_ms

    # -- delivery -----------------------------------------------------------------------------

    def deliver(self, frame: Frame) -> bool:
        """Push a frame to the open connections subscribed to its stream; True if one got it."""
        self.max_delay_ms = max(self.max_delay_ms, self.now_ms - frame.t_ms)
        peers = self.rig.peers(KEYS[frame.link])
        if not peers:
            self.dropped_no_peer += 1
            return False
        sent = False
        for peer in peers:
            if frame.stream in peer.subscriptions:
                peer.push_text(frame.text)
                sent = True
        if sent:
            self.delivered += 1
        else:
            self.dropped_unsubscribed += 1
        return sent

    def watch_books(self, r_ms: int) -> None:
        """Note the state of every watched book (the verdicts are published once a second, a book
        can break and be rebuilt between two of them)."""
        view = self.rig.hub.view
        states: dict[str, BookState] = {}
        for symbol in self.rig.hub.watched:
            snapshot = view.symbol(symbol)
            if snapshot is not None:
                states[symbol] = snapshot.book_state
        self.trace.books.append((r_ms, states))

    def sample(self, r_ms: int) -> None:
        """Copy the verdicts of every symbol and of the feed into the trace."""
        view = self.rig.hub.view
        verdicts = {symbol: view.verdict(symbol) for symbol in view.symbols(None)}
        self.trace.record(r_ms, verdicts, view.global_verdict())

    # -- the run ------------------------------------------------------------------------------

    async def play(self) -> ReplayResult:
        """Start the hub, play the timeline, stop the hub; return what was seen."""
        rig = self.rig
        hub: MarketHub = rig.hub
        driver = rig.driver
        assert isinstance(driver, QuickDriver)
        frames, actions = self.frames, self.actions
        index = action_index = 0
        await hub.start()
        try:
            while self.now_ms < self.until_ms:
                r_ms = self.now_ms
                target = min(self.until_ms, (r_ms // self.bucket_ms + 1) * self.bucket_ms)
                await driver.advance((target - r_ms) * NS_PER_MS)
                r_ms = self.now_ms
                if r_ms >= STARTUP_MS:
                    driver.rounds = STEADY_ROUNDS
                while index < len(frames) and frames[index].t_ms <= r_ms:
                    self.deliver(frames[index])
                    index += 1
                while action_index < len(actions) and actions[action_index].r_ms <= r_ms:
                    actions[action_index].run(self)
                    action_index += 1
                    r_ms = self.now_ms
                if r_ms >= 0:
                    self.watch_books(r_ms)
                if r_ms >= 0 and r_ms % SAMPLE_PERIOD_MS == 0:
                    await driver.settle()
                    self.sample(r_ms)
            await driver.settle()
            books = {
                symbol: found
                for symbol in hub.watched
                if (found := hub.view.book(symbol, BOOK_LEVELS)) is not None
            }
            result = ReplayResult(
                trace=self.trace,
                diagnostics=hub.diagnostics(),
                delivered=self.delivered,
                dropped_no_peer=self.dropped_no_peer,
                dropped_unsubscribed=self.dropped_unsubscribed,
                max_delay_ms=self.max_delay_ms,
                checkpoints=self.checkpoints,
                ghost_samples=hub.health().counters.ghost_samples,
                books=books,
                rig=rig,
                rest=self.rest,
            )
        finally:
            await hub.stop()
        assert hub.live_tasks == 0
        assert rig.transport.live_sessions == ()
        return result

    def run(self) -> ReplayResult:
        """``play`` on a fresh event loop."""
        return run_async(self.play())


def run_replay(recording: Recording, **options: Any) -> ReplayResult:
    """Play ``recording`` (no fault) and return the result."""
    return Replay(recording, **options).run()
