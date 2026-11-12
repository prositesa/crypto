"""BT11 (part), L0: ReplayMarketFacts, the as-of view of a replay, and its look-ahead controls.

Every control runs the view on concrete synthetic events, fed through a real ReplayLoop under the
view's own ReplayClock (or, for a refused input, handed straight to ``ingest`` under that clock),
and compares the actual served bars, stamps, latest facts and refusal labels with oracles built
directly from the same fixture bars through candles.aggregate_candles, or with literals. Each
control runs on the real module and on an unmutated in-memory copy (GREEN), then on mutants of
replay_facts' own source text (compiled in memory, never written to disk), and must turn RED for
every mutant registered against it. Nothing here writes a file or reads one other than the
module's own source; every event is synthetic DATA built through the original validators.
"""

import ast
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from decimal import Decimal
from functools import cache
from pathlib import Path
from types import CodeType, ModuleType
from typing import Any

import pytest

from tests.unit.lab import FAMILY, KEY, make_candle, make_filters
from trader_domain import replay_facts
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe, aggregate_candles
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import InstrumentSpec
from trader_domain.filter_history import FilterLookup
from trader_domain.manage_vocab import FundingModel
from trader_domain.regime_v1 import hour_indicators
from trader_domain.replay_events import (
    AggTradePrint,
    AvailabilityPolicy,
    BarClosed,
    CandleData,
    FilterSnapshot,
    FundingSettled,
    FuturesStat,
    FuturesStatKind,
    ReplayEvent,
    UniverseChange,
    event_order_key,
    ordered_events,
)
from trader_domain.replay_facts import (
    MAX_BAR_CAPACITY,
    FactsOrderError,
    FactsWindowError,
    LookAheadError,
    ReplayFactsError,
)
from trader_domain.replay_merge import ReplayClock, ReplayError, ReplayLoop
from trader_domain.venues import InstrumentKey

type Label = tuple[str, str]
type Served = tuple[tuple[Candle, int], ...]
type Request = tuple[object, object, object, object]
type Entry = tuple[ReplayEvent, int, tuple[Served | Label, ...], tuple[object, ...]]

SOURCE = Path(replay_facts.__file__).read_text(encoding="utf-8")
CAUGHT = (ValueError, TypeError, AttributeError)
FOREIGN_KEY = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
EPOCH = "epoch-1"
TRADE = CandleKind.TRADE
MARK = CandleKind.MARK
M1, M5, M15, H1 = Timeframe.M1, Timeframe.M5, Timeframe.M15, Timeframe.H1
KINDS = (CandleKind.TRADE, CandleKind.MARK, CandleKind.INDEX)
SEQ_PER_MINUTE = 10
SEE_NS = 250_000_000
POLICY = AvailabilityPolicy(see_ns=SEE_NS)
ZERO_SEE = AvailabilityPolicy(see_ns=0)
MINUTE_MS = 60_000
START_MS = 1_700_006_400_000
"""2023-11-15 00:00 UTC, a day boundary, so the buckets of every timeframe start on it."""
START_NS = START_MS * NS_PER_MS
STATISTICS_LAG_NS = 900 * NS_PER_S
FUNDING_INTERVAL_NS = 8 * 3_600 * NS_PER_S
TRADE_LAG_NS = 3
TICK_PAD = Decimal("0.05")
BAR_CAPACITY = 1_000
GAP_MINUTE = 77
"""Missing from the bucket and session fixtures: its hour (and its 15m bucket) is incomplete."""

ACCEPTED: Label = ("ACCEPTED", "")
AHEAD: Label = ("LookAheadError", "an event is taken only once the clock reaches its available_ns")
UNTIL_AHEAD: Label = ("LookAheadError", "bars are served only up to the replay clock")
REVERSAL: Label = ("FactsOrderError", "events are taken in strictly increasing event_order_key")
RING_ORDER: Label = (
    "FactsOrderError",
    "a closed bar must be newer than the newest bar held for its key and kind",
)
TOO_WIDE: Label = ("FactsWindowError", "the request needs more 1m bars than the ring holds")
EVICTED: Label = ("FactsWindowError", "the answer reaches bars that the ring no longer holds")
NOT_REPLAY_CLOCK: Label = ("ReplayClockError", "replay facts are read under a ReplayClock only")
BAD_CAPACITY: Label = ("ReplayFactsError", "bar_capacity is an int from 1 to 43200")
NOT_EVENT: Label = ("ReplayFactsError", "replay facts take ReplayEvent values only")
NOT_1M: Label = (
    "ReplayFactsError",
    "only closed 1m bars are held; coarser bars are aggregated",
)
BAD_KEY: Label = ("ReplayFactsError", "facts are kept per InstrumentKey")
BAD_KIND: Label = ("ReplayFactsError", "bars are kept per CandleKind")
BAD_FRAME: Label = ("ReplayFactsError", "bars are served per Timeframe")
BAD_STATISTIC: Label = ("ReplayFactsError", "statistics are kept per FuturesStatKind")
BAD_COUNT: Label = ("ReplayFactsError", "count is a positive int")
BAD_UNTIL: Label = ("ReplayFactsError", "until_ns is a nonnegative int of nanoseconds")

# The bucket fixture: hour A (minutes 0-59) complete, hour B (60-119) without minute 77, hour C
# (120-179) complete and hour D (180-209) forming: only A and C are 1h bars.
BUCKET_MINUTES = tuple(minute for minute in range(210) if minute != GAP_MINUTE)
# The consumer fixture: 170 closed hours and half of a forming one, enough for every 1h indicator
# of regime_v1 (169 contiguous bars), held whole by the ring.
REGIME_HOURS = 170
REGIME_MINUTES = REGIME_HOURS * 60 + 30
REGIME_CAPACITY = (REGIME_HOURS + 1) * 60
SESSION_REQUESTS: tuple[Request, ...] = (
    (KEY, TRADE, M1, 3),
    (KEY, TRADE, M5, 2),
    (KEY, TRADE, M15, 2),
    (KEY, TRADE, H1, 2),
    (KEY, MARK, M5, 2),
    (FOREIGN_KEY, TRADE, M1, 2),
)


# --------------------------------------------------------------------------- fixtures


def _at(minute: int, offset_ms: int = 0) -> int:
    """Nanoseconds of the fixture start plus ``minute`` minutes and ``offset_ms`` ms."""
    return (START_MS + minute * MINUTE_MS + offset_ms) * NS_PER_MS


def _close_ms(minute: int) -> int:
    return START_MS + (minute + 1) * MINUTE_MS - 1


def _price(minute: int) -> Decimal:
    """A deterministic walk: varied minute closes and a slow hourly drift, always above zero."""
    return Decimal(10_000 + (minute * 37) % 101 + minute // 60) / 100


def _candle(minute: int, kind: CandleKind) -> Candle:
    first, last = _price(minute - 1), _price(minute)
    volume = Decimal(1 + minute % 5)
    return Candle(
        symbol=KEY.symbol,
        timeframe=M1,
        kind=kind,
        source=CandleSource.REST,
        open_time_ms=START_MS + minute * MINUTE_MS,
        close_time_ms=_close_ms(minute),
        open=first,
        high=max(first, last) + TICK_PAD,
        low=min(first, last) - TICK_PAD,
        close=last,
        volume=volume,
        quote_volume=volume * last,
        trades=1 + minute % 4,
        taker_buy_volume=Decimal(1),
        taker_buy_quote_volume=last,
        closed=True,
    )


def _bar(
    minute: int,
    *,
    kind: CandleKind = TRADE,
    key: InstrumentKey = KEY,
    policy: AvailabilityPolicy = POLICY,
    late_ns: int = 0,
) -> BarClosed:
    candle = _candle(minute, kind)
    return BarClosed(
        exchange_ns=candle.close_time_ms * NS_PER_MS,
        available_ns=policy.candle(candle.close_time_ms) + late_ns,
        key=key,
        family=FAMILY,
        epoch_id=EPOCH,
        source_ref="bars:fixture",
        seq=SEQ_PER_MINUTE * minute + KINDS.index(kind),
        candle=CandleData.from_candle(candle),
    )


def _bars(
    minutes: Iterable[int],
    *,
    kind: CandleKind = TRADE,
    key: InstrumentKey = KEY,
    policy: AvailabilityPolicy = POLICY,
) -> tuple[BarClosed, ...]:
    return tuple(_bar(minute, kind=kind, key=key, policy=policy) for minute in minutes)


def _five_minute_bar() -> BarClosed:
    candle = replace(
        make_candle(),
        timeframe=M5,
        open_time_ms=START_MS,
        close_time_ms=START_MS + 5 * MINUTE_MS - 1,
    )
    return BarClosed(
        exchange_ns=candle.close_time_ms * NS_PER_MS,
        available_ns=POLICY.candle(candle.close_time_ms),
        key=KEY,
        family=FAMILY,
        epoch_id=EPOCH,
        source_ref="bars:fixture",
        seq=0,
        candle=CandleData.from_candle(candle),
    )


def _common(
    exchange_ns: int, available_ns: int, seq: int, key: InstrumentKey = KEY
) -> dict[str, Any]:
    return {
        "exchange_ns": exchange_ns,
        "available_ns": available_ns,
        "key": key,
        "family": FAMILY,
        "epoch_id": EPOCH,
        "source_ref": "facts:fixture",
        "seq": seq,
    }


def _statistic(
    timestamp_ns: int, seq: int, statistic: FuturesStatKind = FuturesStatKind.OI
) -> FuturesStat:
    amount = Decimal(seq + 1)
    observed: dict[str, Any] = (
        {"open_interest_qty": amount}
        if statistic is FuturesStatKind.OI
        else {"taker_buy_qty": amount, "taker_sell_qty": amount + 1}
    )
    return FuturesStat(
        **_common(timestamp_ns, POLICY.statistics(timestamp_ns), seq),
        statistic=statistic,
        **observed,
    )


def _funding(settled_ns: int, seq: int, rate: str = "0.0001") -> FundingSettled:
    return FundingSettled(
        **_common(settled_ns, POLICY.funding(settled_ns), seq),
        rate=Decimal(rate),
        interval_ns=FUNDING_INTERVAL_NS,
        funding_model=FundingModel.DISCRETE,
    )


def _listing(listed_ns: int, seq: int, *, listed: bool, key: InstrumentKey = KEY) -> UniverseChange:
    return UniverseChange(**_common(listed_ns, POLICY.universe(listed_ns), seq, key), listed=listed)


def _snapshot(snapshot_ns: int, seq: int, tick: str) -> FilterSnapshot:
    values = make_filters().model_dump(mode="python")
    values["tick_size"] = Decimal(tick)
    return FilterSnapshot(
        **_common(snapshot_ns, POLICY.filters(snapshot_ns), seq),
        filters=InstrumentSpec.model_validate(values),
    )


def _trade(at_ns: int, seq: int) -> AggTradePrint:
    return AggTradePrint(
        **_common(at_ns - TRADE_LAG_NS, at_ns, seq),
        trade_id=f"trade-{seq}",
        price=Decimal("100.01"),
        quantity=Decimal("0.1"),
        buyer_maker=True,
    )


def _pairs(bars: Iterable[BarClosed]) -> Served:
    """Each fixture bar as the Candle the view holds, with its availability time."""
    return tuple((bar.candle.as_candle(), bar.available_ns) for bar in bars)


def _direct(pairs: Served, timeframe: Timeframe, count: int, until_ns: int) -> Served:
    """The oracle: the newest ``count`` closed bars aggregated directly from the 1m bars
    available at ``until_ns``; a coarser bar carries the time of its last 1m member."""
    available = [pair for pair in pairs if pair[1] <= until_ns]
    if timeframe is M1:
        return tuple(available[-count:])
    stamps = {candle.close_time_ms: time_ns for candle, time_ns in available}
    candles = aggregate_candles((candle for candle, _ in available), timeframe).candles
    return tuple((candle, stamps[candle.close_time_ms]) for candle in candles[-count:])


@cache
def _session() -> tuple[tuple[ReplayEvent, ...], ...]:
    """Five ordered streams: TRADE bars with a gap, MARK bars, another venue's bars, the 5m
    statistics and the zero-lag sources (listing, funding, filters) with aggregate trades."""
    trade = _bars(minute for minute in range(130) if minute != GAP_MINUTE)
    mark = _bars(range(40), kind=MARK)
    foreign = _bars(range(20), key=FOREIGN_KEY)
    statistics = ordered_events(
        (
            *(_statistic(_at(minute), minute) for minute in range(0, 130, 10)),
            *(
                _statistic(_at(minute + 2), 100 + minute, FuturesStatKind.TAKER)
                for minute in range(0, 130, 10)
            ),
        )
    )
    others = ordered_events(
        (
            _listing(_at(0), 0, listed=True),
            _listing(_at(0), 1, listed=True, key=FOREIGN_KEY),
            _listing(_at(30), 2, listed=False, key=FOREIGN_KEY),
            _funding(_at(60), 0),
            _funding(_at(120), 1, rate="-0.0002"),
            _snapshot(_at(10), 0, "0.01"),
            _snapshot(_at(90), 1, "0.1"),
            *(_trade(_at(minute, 500), minute) for minute in range(0, 130, 10)),
        )
    )
    return trade, mark, foreign, statistics, others


def _session_cuts() -> tuple[int, ...]:
    """Event instants: a statistic, a mid-hour bar, the first funding (between the close of
    minute 59 and its availability), a later statistic and the second funding."""
    return (_at(15), POLICY.candle(_close_ms(47)), _at(60), _at(115), _at(120))


@cache
def _regime_bars() -> tuple[BarClosed, ...]:
    return _bars(range(REGIME_MINUTES))


@cache
def _regime_pairs() -> Served:
    return _pairs(_regime_bars())


@cache
def _direct_regime(until_ns: int) -> Served:
    return _direct(_regime_pairs(), H1, REGIME_HOURS, until_ns)


# --------------------------------------------------------------------------- helpers


def _label(error: BaseException) -> Label:
    return (type(error).__name__, str(error))


def _did(call: Callable[[], object]) -> Label:
    """ACCEPTED, or the label of the error the call actually raised."""
    try:
        call()
    except CAUGHT as error:
        return _label(error)
    return ACCEPTED


def _taken(facts: Any, event: object) -> Label:
    """ACCEPTED, or the label of the refusal of ``ingest``."""
    try:
        facts.ingest(event)
    except CAUGHT as error:
        return _label(error)
    return ACCEPTED


def _project(served: Iterable[Any]) -> Served:
    return tuple((stamped.candle, stamped.available_ns) for stamped in served)


def _served(facts: Any, request: Request, until_ns: object) -> Served | Label:
    """The stamped bars a request actually got, or the label of its refusal."""
    key, kind, timeframe, count = request
    try:
        served = facts.stamped_candles(key, kind, timeframe, count, until_ns)
    except CAUGHT as error:
        return _label(error)
    return _project(served)


def _built(module: ModuleType, clock: object, capacity: object) -> Label:
    try:
        module.ReplayMarketFacts(clock, bar_capacity=capacity)
    except CAUGHT as error:
        return _label(error)
    return ACCEPTED


def _facts(module: ModuleType, clock: ReplayClock, capacity: int = BAR_CAPACITY) -> Any:
    return module.ReplayMarketFacts(clock, bar_capacity=capacity)


def _fed(
    module: ModuleType,
    streams: Sequence[Iterable[ReplayEvent]],
    *,
    capacity: int = BAR_CAPACITY,
) -> tuple[Any, ReplayClock]:
    """A view fed with every event a ReplayLoop over ``streams`` hands out, and their clock."""
    clock = ReplayClock(START_NS)
    facts = _facts(module, clock, capacity)
    for event in ReplayLoop(streams, clock):
        facts.ingest(event)
    return facts, clock


def _bar_answers(facts: Any, until_ns: int) -> tuple[Served | Label, ...]:
    return tuple(_served(facts, request, until_ns) for request in SESSION_REQUESTS)


def _now_answers(facts: Any) -> tuple[object, ...]:
    return (
        facts.funding(KEY),
        facts.filters(KEY),
        facts.listing(KEY),
        facts.listing(FOREIGN_KEY),
        facts.statistic(KEY, FuturesStatKind.OI),
        facts.statistic(KEY, FuturesStatKind.TAKER),
        facts.funding(FOREIGN_KEY),
    )


def _recorded(
    module: ModuleType, streams: Sequence[Iterable[ReplayEvent]]
) -> tuple[list[Entry], Any, ReplayClock]:
    """Every handed-out event with the clock and the answers served right after it."""
    clock = ReplayClock(START_NS)
    facts = _facts(module, clock)
    record: list[Entry] = []
    for event in ReplayLoop(streams, clock):
        facts.ingest(event)
        now = clock.now_utc_ns()
        record.append((event, now, _bar_answers(facts, now), _now_answers(facts)))
    return record, facts, clock


def _slot(event: ReplayEvent) -> tuple[str, InstrumentKey, str]:
    statistic = event.statistic.value if isinstance(event, FuturesStat) else ""
    return event.kind, event.key, statistic


# --------------------------------------------------------------------------- mutants


def _swap(old: str, new: str) -> Callable[[str], str]:
    def apply(source: str) -> str:
        if source.count(old) != 1:
            raise LookupError(f"mutation anchor {old!r} occurs {source.count(old)}x")
        return source.replace(old, new)

    return apply


NEVER = "if False:"
AHEAD_GATE = "if event.available_ns > self._clock.now_utc_ns():"
MUTANTS: dict[str, Callable[[str], str]] = {
    "identity": lambda source: source,
    # M12-01: a forming aggregate, its members taken before they are available
    "forming-aggregate-served": _swap(
        "_buckets(ring.newest_first(until_ns), timeframe)",
        "_buckets(ring.newest_first(1 << 62), timeframe)",
    ),
    # M12-01: an incomplete bucket chosen as a bar
    "incomplete-bucket-chosen": _swap("if len(members) == expected:", "if members:"),
    # M12-02: availability judged by exchange_ns, at the door and in the ring
    "statistic-gated-by-exchange-ns": _swap(
        AHEAD_GATE, "if event.exchange_ns > self._clock.now_utc_ns():"
    ),
    "bar-held-at-exchange-ns": _swap(
        "ring.take(event.available_ns, bar)", "ring.take(event.exchange_ns, bar)"
    ),
    "event-ahead-accepted": _swap(AHEAD_GATE, NEVER),
    "until-after-now-allowed": _swap("if until_ns > self._clock.now_utc_ns():", NEVER),
    "capacity-ignored": _swap("if len(self._entries) > self._limit:", NEVER),
    "window-over-capacity-admitted": _swap(
        "if count * timeframe.one_minute_bars > self._capacity:", NEVER
    ),
    "eviction-unchecked": _swap("if self._evicted:", NEVER),
    "time-reversal-admitted": _swap(
        "if self._last_key is not None and key <= self._last_key:", NEVER
    ),
    "order-key-not-advanced": _swap("        self._last_key = key\n", ""),
    "ring-order-unchecked": _swap(
        "if self._entries and bar.open_time_ms <= self._entries[-1][1].open_time_ms:", NEVER
    ),
    # LA-9: an aggregate stamped at its opening 1m bar instead of its confirming close
    "stamp-from-opening-member": _swap(
        "        members.append(member)\n",
        "        members.append(member)\n        stamp = available_ns\n",
    ),
    "statistic-kinds-merged": _swap(
        "self._statistics[event.key, event.statistic] = event",
        "self._statistics[event.key, FuturesStatKind.OI] = event",
    ),
    "clock-type-unchecked": _swap("if type(clock) is not ReplayClock:", NEVER),
    "capacity-bound-unchecked": _swap(
        "if type(bar_capacity) is not int or not 1 <= bar_capacity <= MAX_BAR_CAPACITY:", NEVER
    ),
    "non-event-admitted": _swap("if type(event) not in _EVENT_TYPES:", NEVER),
    "non-1m-bar-held": _swap("if bar.timeframe is not Timeframe.M1:", NEVER),
}
KILLS: dict[str, tuple[str, ...]] = {
    "ingest-gate": ("event-ahead-accepted", "statistic-gated-by-exchange-ns"),
    "bar-serving": ("bar-held-at-exchange-ns",),
    "until": ("until-after-now-allowed",),
    "reversal": ("time-reversal-admitted", "order-key-not-advanced", "ring-order-unchecked"),
    "buckets": (
        "forming-aggregate-served",
        "incomplete-bucket-chosen",
        "stamp-from-opening-member",
    ),
    "capacity": ("capacity-ignored", "window-over-capacity-admitted", "eviction-unchecked"),
    "prefix": ("forming-aggregate-served", "bar-held-at-exchange-ns"),
    "now-facts": ("statistic-kinds-merged",),
    "consumer": ("forming-aggregate-served",),
    "inputs": (
        "clock-type-unchecked",
        "capacity-bound-unchecked",
        "non-event-admitted",
        "non-1m-bar-held",
    ),
}


@cache
def _mutant_code(name: str) -> CodeType:
    return compile(MUTANTS[name](SOURCE), replay_facts.__file__, "exec")


def mutant(name: str) -> ModuleType:
    """A fresh module from the view's source with one mutation, compiled in memory."""
    module_name = "replay_facts_mutant_" + "".join(c if c.isalnum() else "_" for c in name)
    module = ModuleType(module_name)
    sys.modules[module_name] = module
    try:
        exec(_mutant_code(name), module.__dict__)  # noqa: S102
    finally:
        del sys.modules[module_name]
    return module


def killed(control: Callable[[ModuleType], None], names: tuple[str, ...]) -> None:
    """The real module and its unmutated copy keep the control GREEN; each mutant turns it RED."""
    control(replay_facts)
    control(mutant("identity"))
    for name in names:
        with pytest.raises(AssertionError):
            control(mutant(name))


# --------------------------------------------------------------------------- controls


def control_ingest_gate(module: ModuleType) -> None:
    """LA-3 at the door: each source is taken at its own available_ns, never at exchange_ns."""
    stat = _statistic(_at(5), 0)
    assert stat.available_ns - stat.exchange_ns == STATISTICS_LAG_NS
    clock = ReplayClock(START_NS)
    facts = _facts(module, clock)
    for moment in (stat.exchange_ns, stat.exchange_ns + NS_PER_S, stat.available_ns - 1):
        clock.advance_to(moment)
        assert _taken(facts, stat) == AHEAD
        assert facts.statistic(KEY, FuturesStatKind.OI) is None
    clock.advance_to(stat.available_ns)
    assert _taken(facts, stat) == ACCEPTED
    assert facts.statistic(KEY, FuturesStatKind.OI) is stat

    for policy in (POLICY, ZERO_SEE):
        bar = _bar(3, policy=policy)
        assert bar.exchange_ns == _close_ms(3) * NS_PER_MS
        bar_clock = ReplayClock(START_NS)
        bar_facts = _facts(module, bar_clock)
        for moment in (bar.exchange_ns, bar.exchange_ns + NS_PER_MS - 1, bar.available_ns - 1):
            bar_clock.advance_to(moment)
            assert _taken(bar_facts, bar) == AHEAD
            assert bar_facts.held(KEY, TRADE) == 0
        bar_clock.advance_to(bar.available_ns)
        assert _taken(bar_facts, bar) == ACCEPTED
        assert bar_facts.held(KEY, TRADE) == 1

    zero_lag = (
        _funding(_at(60), 0),
        _listing(_at(61), 0, listed=True),
        _snapshot(_at(62), 0, "0.01"),
    )
    other_clock = ReplayClock(START_NS)
    other_facts = _facts(module, other_clock)
    for event in zero_lag:
        assert event.available_ns == event.exchange_ns
        other_clock.advance_to(event.available_ns - 1)
        assert _taken(other_facts, event) == AHEAD
        other_clock.advance_to(event.available_ns)
        assert _taken(other_facts, event) == ACCEPTED
    assert other_facts.funding(KEY) is zero_lag[0]
    assert other_facts.listing(KEY) is zero_lag[1]
    assert other_facts.filters(KEY).snapshot == zero_lag[2]


def control_bar_serving(module: ModuleType) -> None:
    """LA-3 when served: a 1m bar is served from its available_ns, never at its close ms."""
    for policy in (POLICY, ZERO_SEE):
        bars = _bars(range(5), policy=policy)
        pairs = _pairs(bars)
        facts, clock = _fed(module, (bars,))
        request: Request = (KEY, TRADE, M1, 5)
        for index, bar in enumerate(bars):
            for until_ns in (bar.exchange_ns, bar.available_ns - 1):
                assert _served(facts, request, until_ns) == pairs[:index]
            assert _served(facts, request, bar.available_ns) == pairs[: index + 1]
        now = clock.now_utc_ns()
        assert facts.closed_candles(KEY, TRADE, M1, 5, now) == tuple(c for c, _ in pairs)


def control_until(module: ModuleType) -> None:
    """A request after the clock is look-ahead for every timeframe, held key or not."""
    bars = _bars(range(3))
    facts, clock = _fed(module, (bars,))
    now = clock.now_utc_ns()
    for timeframe in (M1, H1):
        for key in (KEY, FOREIGN_KEY):
            assert _served(facts, (key, TRADE, timeframe, 1), now + 1) == UNTIL_AHEAD
    assert _served(facts, (KEY, TRADE, M1, 3), now) == _pairs(bars)
    assert _served(facts, (FOREIGN_KEY, TRADE, M1, 3), now) == ()


def control_time_reversal(module: ModuleType) -> None:
    """LA-5: an event at or before the last one taken, or an older bar of a series, is refused
    and changes nothing."""
    early, late, later = _funding(_at(60), 0), _funding(_at(120), 1), _funding(_at(180), 2)
    clock = ReplayClock(START_NS)
    clock.advance_to(later.available_ns)
    facts = _facts(module, clock)
    assert _taken(facts, late) == ACCEPTED
    assert _taken(facts, early) == REVERSAL
    assert _taken(facts, late) == REVERSAL
    assert facts.funding(KEY) is late
    assert _taken(facts, later) == ACCEPTED
    assert facts.funding(KEY) is later

    newer = _bar(6)
    late_twin = _bar(6, late_ns=NS_PER_MS)
    late_older = _bar(5, late_ns=10 * MINUTE_MS * NS_PER_MS)
    assert event_order_key(newer) < event_order_key(late_twin) < event_order_key(late_older)
    bar_clock = ReplayClock(START_NS)
    bar_clock.advance_to(late_older.available_ns)
    bar_facts = _facts(module, bar_clock)
    assert _taken(bar_facts, newer) == ACCEPTED
    assert _taken(bar_facts, late_twin) == RING_ORDER
    assert _taken(bar_facts, late_older) == RING_ORDER
    assert bar_facts.held(KEY, TRADE) == 1
    assert _served(bar_facts, (KEY, TRADE, M1, 3), bar_clock.now_utc_ns()) == _pairs((newer,))


def control_buckets(module: ModuleType) -> None:
    """M12-01 and LA-9: only complete buckets whose last 1m bar is available are served, each
    stamped at that confirming close; a gap bucket and a forming bucket never are."""
    bars = _bars(BUCKET_MINUTES)
    pairs = _pairs(bars)
    facts, clock = _fed(module, (bars,))
    now = clock.now_utc_ns()
    confirming = bars[BUCKET_MINUTES.index(179)]
    hours = _direct(pairs, H1, 4, now)
    assert _served(facts, (KEY, TRADE, H1, 4), now) == hours
    assert [candle.open_time_ms for candle, _ in hours] == [START_MS, START_MS + 120 * MINUTE_MS]
    assert [stamp for _, stamp in hours] == [bars[59].available_ns, confirming.available_ns]
    assert [stamp for _, stamp in hours] == [POLICY.candle(c.close_time_ms) for c, _ in hours]
    assert _served(facts, (KEY, TRADE, H1, 1), now) == hours[1:]
    before = confirming.available_ns - 1
    assert _direct(pairs, H1, 2, before) == hours[:1]
    assert _served(facts, (KEY, TRADE, H1, 2), before) == hours[:1]
    assert _served(facts, (KEY, TRADE, H1, 2), confirming.available_ns) == hours
    quarters = _direct(pairs, M15, 8, now)
    assert _served(facts, (KEY, TRADE, M15, 8), now) == quarters
    assert [candle.open_time_ms for candle, _ in quarters] == [
        START_MS + minute * MINUTE_MS for minute in (90, 105, 120, 135, 150, 165, 180, 195)
    ]


def control_capacity(module: ModuleType) -> None:
    """The ring holds bar_capacity bars; a window wider than that, or one reaching dropped
    bars, is refused instead of answered short; a never-dropped short history is answered."""
    bars = _bars(range(25))
    pairs = _pairs(bars)
    facts, clock = _fed(module, (bars,), capacity=10)
    now = clock.now_utc_ns()
    assert facts.bar_capacity == 10
    assert facts.held(KEY, TRADE) == 10
    assert _served(facts, (KEY, TRADE, M1, 10), now) == pairs[15:]
    assert _served(facts, (KEY, TRADE, M5, 2), now) == _direct(pairs, M5, 2, now)
    assert _served(facts, (KEY, TRADE, M1, 11), now) == TOO_WIDE
    assert _served(facts, (KEY, TRADE, M5, 3), now) == TOO_WIDE
    past = bars[20].available_ns
    assert _served(facts, (KEY, TRADE, M1, 6), past) == pairs[15:21]
    assert _served(facts, (KEY, TRADE, M1, 7), past) == EVICTED
    assert _served(facts, (KEY, TRADE, M5, 2), bars[19].available_ns) == EVICTED
    short, _ = _fed(module, (bars[:5],), capacity=10)
    assert short.held(KEY, TRADE) == 5
    assert _served(short, (KEY, TRADE, M1, 10), bars[4].available_ns) == pairs[:5]


def control_prefix(module: ModuleType) -> None:
    """LA-1: what is served at t is what a replay that stopped at t serves; nothing after t."""
    session = _session()
    full, facts, _ = _recorded(module, session)
    assert len(full) == sum(len(stream) for stream in session)
    for cut in _session_cuts():
        prefix = tuple(
            tuple(event for event in stream if event.available_ns <= cut) for stream in session
        )
        early, early_facts, early_clock = _recorded(module, prefix)
        assert early_clock.now_utc_ns() == cut
        assert early == full[: len(early)]
        assert all(entry[1] > cut for entry in full[len(early) :])
        assert _bar_answers(facts, cut) == _bar_answers(early_facts, cut)


def control_now_facts(module: ModuleType) -> None:
    """Funding, filters, listing and statistics are served at now: the latest one taken."""
    session = _session()
    clock = ReplayClock(START_NS)
    facts = _facts(module, clock)
    latest: dict[tuple[str, InstrumentKey, str], ReplayEvent] = {}
    for event in ReplayLoop(session, clock):
        facts.ingest(event)
        latest[_slot(event)] = event
        assert facts.funding(KEY) == latest.get(("FUNDING_SETTLED", KEY, ""))
        assert facts.funding(FOREIGN_KEY) is None
        assert facts.listing(KEY) == latest.get(("UNIVERSE_CHANGE", KEY, ""))
        assert facts.listing(FOREIGN_KEY) == latest.get(("UNIVERSE_CHANGE", FOREIGN_KEY, ""))
        for statistic in FuturesStatKind:
            expected_stat = latest.get(("FUTURES_STAT", KEY, statistic.value))
            assert facts.statistic(KEY, statistic) == expected_stat
        snapshot = latest.get(("FILTER_SNAPSHOT", KEY, ""))
        expected = (
            FilterLookup(
                at_ns=clock.now_utc_ns(),
                snapshot=snapshot,
                labels=(),
                source_ref=snapshot.source_ref,
                point_in_time=True,
            )
            if isinstance(snapshot, FilterSnapshot)
            else None
        )
        assert facts.filters(KEY) == expected
    assert facts.funding(KEY).rate == Decimal("-0.0002")
    assert facts.listing(FOREIGN_KEY).listed is False
    assert facts.filters(KEY).snapshot.filters.tick_size == Decimal("0.1")
    assert facts.statistic(KEY, FuturesStatKind.OI).open_interest_qty == Decimal(121)
    assert facts.statistic(KEY, FuturesStatKind.BASIS) is None


def control_consumer(module: ModuleType) -> None:
    """regime_v1.hour_indicators on the served 1h bars equals it on the 1h bars aggregated
    directly from the same available 1m bars, before and at the confirming close of an hour."""
    bars = _regime_bars()
    facts, clock = _fed(module, (bars,), capacity=REGIME_CAPACITY)
    confirming = bars[REGIME_HOURS * 60 - 1]
    request: Request = (KEY, TRADE, H1, REGIME_HOURS)
    for until_ns, closed in (
        (clock.now_utc_ns(), REGIME_HOURS),
        (confirming.available_ns, REGIME_HOURS),
        (confirming.available_ns - 1, REGIME_HOURS - 1),
    ):
        direct = _direct_regime(until_ns)
        assert len(direct) == closed
        assert _served(facts, request, until_ns) == direct
        as_of_ms = until_ns // NS_PER_MS
        served_bars = facts.closed_candles(KEY, TRADE, H1, REGIME_HOURS, until_ns)
        from_served = hour_indicators(served_bars, as_of_ms)
        assert from_served == hour_indicators([candle for candle, _ in direct], as_of_ms)
        assert (from_served is not None) == (closed == REGIME_HOURS)


def control_inputs(module: ModuleType) -> None:
    """A stand-in clock, a bad capacity, a non-event, a coarser bar and malformed requests
    are refused with typed errors; a loop on another clock is look-ahead for this view."""
    stepping = type("SteppingClock", (ReplayClock,), {})(0)
    for stand_in in (ManualClock(0), object(), stepping):
        assert _built(module, stand_in, 10) == NOT_REPLAY_CLOCK
    clock = ReplayClock(START_NS)
    bad_bool = True
    for capacity in (0, -1, bad_bool, 1.5, "10", MAX_BAR_CAPACITY + 1):
        assert _built(module, clock, capacity) == BAD_CAPACITY, capacity
    for capacity in (1, MAX_BAR_CAPACITY):
        assert _built(module, clock, capacity) == ACCEPTED
    facts = _facts(module, clock)
    five = _five_minute_bar()
    clock.advance_to(five.available_ns)
    assert _taken(facts, "not an event") == NOT_EVENT
    assert _taken(facts, five) == NOT_1M
    assert facts.held(KEY, TRADE) == 0
    now = clock.now_utc_ns()
    good: Request = (KEY, TRADE, M1, 1)
    refused: tuple[tuple[Request, object, Label], ...] = (
        (("BTCUSDT", TRADE, M1, 1), now, BAD_KEY),
        ((KEY, "TRADE", M1, 1), now, BAD_KIND),
        ((KEY, TRADE, "1m", 1), now, BAD_FRAME),
        ((KEY, TRADE, M1, 0), now, BAD_COUNT),
        ((KEY, TRADE, M1, bad_bool), now, BAD_COUNT),
        (good, -1, BAD_UNTIL),
        (good, bad_bool, BAD_UNTIL),
    )
    for request, until_ns, label in refused:
        assert _served(facts, request, until_ns) == label, request
    assert _served(facts, good, now) == ()
    assert _did(lambda: facts.statistic(KEY, "OI")) == BAD_STATISTIC
    assert _did(lambda: facts.funding("BTCUSDT")) == BAD_KEY
    assert _did(lambda: facts.held(KEY, "TRADE")) == BAD_KIND
    other_clock = ReplayClock(START_NS)
    first = next(ReplayLoop((_bars(range(2)),), other_clock))
    assert other_clock.now_utc_ns() == first.available_ns > START_NS
    assert _taken(_facts(module, ReplayClock(START_NS)), first) == AHEAD


EXPECTED_IMPORTS = frozenset(
    {
        "collections",
        "collections.abc",
        "dataclasses",
        "typing",
        "trader_domain.candles",
        "trader_domain.filter_history",
        "trader_domain.replay_events",
        "trader_domain.replay_merge",
        "trader_domain.venues",
    }
)
FORBIDDEN_CALLS = frozenset(
    {
        "open", "hash", "id", "print", "input", "float", "round", "eval", "exec", "__import__",
        "set", "frozenset",
    }
)  # fmt: skip


def control_purity(source: str) -> None:
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            assert node.level == 0
            imported.add(node.module)
    assert imported == EXPECTED_IMPORTS
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not calls & FORBIDDEN_CALLS, sorted(calls & FORBIDDEN_CALLS)
    assert not any(isinstance(node, ast.Set | ast.SetComp) for node in ast.walk(tree))


PURITY_MUTANTS = (
    _swap("from collections import deque\n", "from collections import deque\nimport random\n"),
    _swap("from collections import deque\n", "from collections import deque\nimport time\n"),
    _swap(
        "from trader_domain.filter_history import FilterLookup\n",
        "from trader_domain.filter_history import FilterLookup\n"
        "from trader_domain.clock import SystemClock\n",
    ),
    _swap(
        "ring = self._rings.get(slot)\n",
        "ring = self._rings.get(slot) if hash(slot) else None\n",
    ),
    _swap(
        "for available_ns, bar in reversed(self._entries):",
        "for available_ns, bar in set(self._entries):",
    ),
)


# --------------------------------------------------------------------------- tests


def test_an_event_is_taken_only_once_the_clock_reaches_its_available_ns() -> None:
    """LA-3 per source; kills M12-02 at the door and an event ahead of the clock accepted."""
    killed(control_ingest_gate, KILLS["ingest-gate"])


def test_a_1m_bar_is_served_from_its_available_ns_never_at_its_close_ms() -> None:
    """LA-3 when served; kills M12-02 in the ring (a bar held at its exchange_ns)."""
    killed(control_bar_serving, KILLS["bar-serving"])


def test_a_request_after_the_clock_is_look_ahead() -> None:
    """Kills until > now allowed."""
    killed(control_until, KILLS["until"])


def test_time_reversal_is_refused_and_changes_nothing() -> None:
    """LA-5."""
    killed(control_time_reversal, KILLS["reversal"])


def test_only_complete_available_buckets_are_served_at_their_confirming_close() -> None:
    """M12-01 (a forming or incomplete aggregate served) and LA-9 (event-time stamping)."""
    killed(control_buckets, KILLS["buckets"])


def test_the_ring_capacity_is_explicit_and_a_dropped_window_is_refused() -> None:
    """Kills capacity ignored."""
    killed(control_capacity, KILLS["capacity"])


def test_served_answers_are_prefix_invariant() -> None:
    """LA-1 over a ReplayLoop of five streams, at five cut instants."""
    killed(control_prefix, KILLS["prefix"])


def test_funding_filters_listing_and_statistics_are_served_at_now() -> None:
    killed(control_now_facts, KILLS["now-facts"])


def test_regime_hour_indicators_on_served_bars_equal_the_direct_computation() -> None:
    """The consumer control: regime_v1 reads the served 1h bars like the direct ones."""
    killed(control_consumer, KILLS["consumer"])


def test_malformed_inputs_stand_in_clocks_and_foreign_loops_are_refused() -> None:
    killed(control_inputs, KILLS["inputs"])


def test_every_refusal_is_one_typed_replay_error() -> None:
    assert issubclass(ReplayFactsError, ReplayError)
    assert issubclass(ReplayError, ValueError)
    for error in (LookAheadError, FactsOrderError, FactsWindowError):
        assert issubclass(error, ReplayFactsError)


def test_session_fixture_has_the_gap_lags_and_cut_instants_the_controls_rely_on() -> None:
    session = _session()
    trade, mark, foreign, statistics, others = session
    events = ordered_events(event for stream in session for event in stream)
    assert len(events) == sum(len(stream) for stream in session)
    instants = {event.available_ns for event in events}
    assert all(cut in instants for cut in _session_cuts())
    minutes = [
        (bar.candle.open_time_ms - START_MS) // MINUTE_MS
        for bar in trade
        if isinstance(bar, BarClosed)
    ]
    assert len(minutes) == len(trade) == 129
    assert GAP_MINUTE not in minutes
    assert len(mark) == 40
    assert len(foreign) == 20
    assert all(bar.available_ns - bar.exchange_ns == NS_PER_MS + SEE_NS for bar in trade)
    assert all(stat.available_ns - stat.exchange_ns == STATISTICS_LAG_NS for stat in statistics)
    # The first funding settles after minute 59 closes and before that bar is available.
    funding = next(event for event in others if isinstance(event, FundingSettled))
    assert trade[59].exchange_ns < funding.available_ns == _at(60) < trade[59].available_ns


def test_module_stays_pure_l0() -> None:
    control_purity(SOURCE)
    for transform in PURITY_MUTANTS:
        with pytest.raises(AssertionError):
            control_purity(transform(SOURCE))


def test_every_registered_mutant_changes_and_compiles_the_source() -> None:
    for name, transform in MUTANTS.items():
        assert (transform(SOURCE) == SOURCE) == (name == "identity"), name
        assert _mutant_code(name).co_filename == replay_facts.__file__, name


def test_every_mutant_is_registered_against_a_control() -> None:
    registered = [name for names in KILLS.values() for name in names]
    assert set(registered) == set(MUTANTS) - {"identity"}
