"""Native Stage A collection on the market owner's actual repository and clock.

The returned graph is a historical input snapshot, never ENTRY authority. No
provider frame, clock, method, account or coin map is accepted from a caller.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.config import keys
from trader.config.settings import Settings
from trader.risk.market_source import _market_blocked
from trader.risk.paper_config import _ConfigActive
from trader.risk.stage_a import (
    DecisionBars,
    StageACapture,
    _decision_rows,
    _method,
    _series,
    capture_stage_a_from_context,
)
from trader.risk.virtual_account import _OwnedVirtual
from trader_domain.candles import Timeframe, parse_timeframe
from trader_domain.clock import NS_PER_MS, ClockBracketRead, ClockOffsetState, SystemClock
from trader_domain.clock_plan import (
    ClockDependency,
    ClockMismatch,
    CompiledClockPlan,
    check_clock_plan,
    compile_clock_plan,
)
from trader_domain.coin_map import CoinListing, CoinMap, CoinMapPolicy, MatchState, build_coin_map
from trader_domain.contract_family import ContractRecord
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_evaluate import DerivedInputs, derive_inputs
from trader_domain.risk_inputs import CoinMappingFacts, CoinMatch, SeriesCompleteness
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_limits import RiskMethod
from trader_domain.risk_stats import BarClock, CoinSeries
from trader_domain.venues import BINANCE_SEGMENTS, InstrumentKey

if TYPE_CHECKING:
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.marketdata.session import MarketHub
    from trader.risk.memory_store import MemoryRiskRepository, _Root
    from trader_domain.market_source import OwnedSeries, _SourceOperations

from trader_domain.market_source import MarketSeriesSource, _SourceFamily

_GET_SETTING = Settings.get
_READ_BRACKET = SystemClock.read_bracket


class NativeStageAUnavailable(ValueError):  # noqa: N818 - same owned-source Unavailable vocabulary
    """An original native dependency is absent, unsupported or changed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeStageA:
    """Retained source originals and their derived graph; not an admission token."""

    series: tuple[CoinSeries, ...]
    decision_bars: tuple[DecisionBars, ...]
    instrument_references: tuple[tuple[InstrumentKey, InstrumentKey], ...]
    mappings: tuple[CoinMappingFacts, ...]
    bar_clock: BarClock
    timeframe: Timeframe
    method: RiskMethod
    derived: DerivedInputs
    now_utc_ns: int

    def capture_context(
        self,
        context_bytes: bytes,
        *,
        expected_context_hash: str,
        expected_release_sha256: str,
        expected_record_bytes: bytes,
    ) -> StageACapture:
        """Associate this same collection with a later real stored decision."""
        captured = capture_stage_a_from_context(
            context_bytes,
            expected_context_hash=expected_context_hash,
            expected_release_sha256=expected_release_sha256,
            expected_record_bytes=expected_record_bytes,
            series=self.series,
            decision_bars={row.key: row.bars for row in self.decision_bars},
            timeframe=self.timeframe,
            bar_clock=self.bar_clock,
            method=self.method,
            instrument_references=dict(self.instrument_references),
        )
        stored = DecisionContextV2.from_bytes(
            context_bytes, expected_context_hash=expected_context_hash
        ).payload.decision.inputs.restore()
        actual = {row.key: row for row in self.mappings}
        if stored.now_utc_ns != self.now_utc_ns or any(
            stored.coin_mapping(key) != value for key, value in actual.items()
        ):
            raise NativeStageAUnavailable("stored decision differs from native mapping/time")
        return captured


def _native_graph(
    source: "BinanceMarketSource",
) -> tuple["MemoryRiskRepository", "MarketHub", SystemClock, tuple["_SourceOperations", ...]]:
    from trader.admin.ctl.market_source import BinanceMarketSource  # noqa: PLC0415 - fixed native composition cycle

    if type(source) is not BinanceMarketSource or not source._ready:  # noqa: SLF001
        raise NativeStageAUnavailable("Stage A requires the original bound native market owner")
    bundle, controller, hub = source._bundle, source._controller, source._hub_required()  # noqa: SLF001
    bundle._require_ready()  # noqa: SLF001
    clock = bundle._clock  # noqa: SLF001
    if (
        type(clock) is not SystemClock
        or hub._clock is not clock  # noqa: SLF001
        or hub._clock_service is not bundle.service  # noqa: SLF001
        or hub._rest is not bundle.metered_rest  # noqa: SLF001
        or controller is not bundle.repository.market_source()
        or controller._owner is not source  # noqa: SLF001
    ):
        raise NativeStageAUnavailable("Stage A market/repository/clock world differs")
    source._check_links(hub)  # noqa: SLF001
    source._check_risk_client()  # noqa: SLF001
    operations = source._operations  # noqa: SLF001
    if (
        not operations
        or frozenset(operations) != controller._operations  # noqa: SLF001
        or any(op._sink is not source or op._active for op in operations)  # noqa: SLF001
        or source._series_source() is not MarketSeriesSource.NATIVE  # noqa: SLF001
    ):
        raise NativeStageAUnavailable("Stage A native source is absent or in progress")
    return bundle.repository, hub, clock, operations


def _clock_values(plan: CompiledClockPlan, reading: ClockBracketRead) -> tuple[int, BarClock]:
    values = check_clock_plan(plan, reading=reading)
    if isinstance(values, ClockMismatch) or values[0] < 0:
        raise NativeStageAUnavailable("native Stage A clock component changed")
    return values[0], BarClock(values[3], values[4])


def _configuration(root: "_Root", book: RiskBook) -> tuple[RiskMethod, Settings]:
    virtual = root.books[book].virtual
    if type(virtual) is not _OwnedVirtual or type(virtual.config) is not _ConfigActive:
        raise NativeStageAUnavailable("Stage A requires the actual active book configuration")
    active = virtual.config
    settings = active.registration.loader_result
    if type(settings) is not Settings:
        raise NativeStageAUnavailable("native configured values are absent")
    # Do not invoke the ended loader/validator or another configuration constructor.
    selection = active.activation.payload.risk_selection
    if selection.book is not book or active.registration.risk_selection != selection:
        raise NativeStageAUnavailable("native configured method association differs")
    return _method(selection.method), settings


def _required_keys(root: "_Root", intent: TradeIntent) -> tuple[InstrumentKey, ...]:
    current = root.books[intent.book]
    virtual = current.virtual
    if type(virtual) is not _OwnedVirtual:
        raise NativeStageAUnavailable("native account is not initialized")
    account = virtual.receipt.genesis.account
    result = {intent.instrument_key}
    result.update(row.key for row in account.positions)
    result.update(row.key for row in account.working_entries)
    # Retain UNKNOWN/conflicted/filled exposure until the real reconciliation contract
    # releases it. This proves reservation coverage, not a new account-position feed.
    result.update(item.spec.original.key for item in current.ledger.items if item.retained_units)
    if any(key.segment not in BINANCE_SEGMENTS for key in result):
        raise NativeStageAUnavailable("this native source cannot cover another venue")
    return tuple(sorted(result))


def _owned_map(
    root: "_Root", settings: Settings
) -> tuple[CoinMap, dict[InstrumentKey, ContractRecord]]:
    market = root.market
    if market is None or not market.observations.listings:
        raise NativeStageAUnavailable("native listings are missing")
    records: dict[InstrumentKey, ContractRecord] = {}
    times = []
    for segment, owned in market.observations.listings.items():
        if _market_blocked(market, _SourceFamily.LISTING, (segment.value,)):
            raise NativeStageAUnavailable("native listing source is closed")
        times.append(owned.listing.fetched_utc_ns // NS_PER_MS)
        for record in owned.listing.records:
            records[InstrumentKey(record.venue, record.symbol)] = record
    policy = CoinMapPolicy(
        max_price_dev=_GET_SETTING(settings, keys.MAP_MAX_PRICE_DEV),
        confirm_reads=_GET_SETTING(settings, keys.MAP_CONFIRM_READS),
        confirm_gap_s=_GET_SETTING(settings, keys.MAP_CONFIRM_GAP_S),
        alias_rho=_GET_SETTING(settings, keys.MAP_ALIAS_RHO),
    )
    # Current native adapter is Binance only. Its same-venue fields need no
    # invented cross-venue confirmation reads. Empty reads/alias series mean
    # unavailable where the original mapping kernel actually requires them.
    mapped = build_coin_map(
        tuple(CoinListing.of_record(row, special_treatment=False) for row in records.values()),
        reads=(),
        series=(),
        policy=policy,
        as_of_ms=min(times),  # Original HOST_UTC_UNMAPPED listing time, never now.
    )
    return mapped, records


def _observe_series(
    source: "BinanceMarketSource", root: "_Root", key: InstrumentKey, frame: Timeframe
) -> "OwnedSeries":
    market = root.market
    if market is None or _market_blocked(market, _SourceFamily.SERIES, (key.symbol, frame.value)):
        raise NativeStageAUnavailable("native candle series is closed")
    retained = market.observations.series.get((key, frame))
    observed = source._series(key.symbol, frame)  # noqa: SLF001 - new actual coverage observation
    if retained is None or observed is None or observed != retained or observed.key != key:
        raise NativeStageAUnavailable("actual candle observation differs from owned publication")
    return observed


def _collect_native_stage_a(source: "BinanceMarketSource", intent: TradeIntent) -> NativeStageA:
    """Acquire once, calculate outside the lock, then reject any mixed epoch."""
    if type(intent) is not TradeIntent or intent.book not in (RiskBook.PAPER, RiskBook.SIMULATION):
        raise NativeStageAUnavailable("native Stage A currently owns PAPER/SIMULATION books")
    timeframe = parse_timeframe(intent.timeframe)
    if timeframe is None:
        raise NativeStageAUnavailable("Stage A requires the actual intent timeframe")
    repository, hub, clock, operations = _native_graph(source)
    root = repository._capture_root()  # noqa: SLF001
    if intent.book not in root.books:
        raise NativeStageAUnavailable("native book is absent")
    revisions = tuple(op._revision for op in operations)  # noqa: SLF001
    first = _READ_BRACKET(clock)
    plan = compile_clock_plan(
        root.clock.snapshot,
        reference=first,
        dependency=ClockDependency.SELECTED_BRANCH_AND_USABLE_SET,
    )
    if plan.reference_state not in (ClockOffsetState.OK, ClockOffsetState.DEGRADED):
        raise NativeStageAUnavailable("native clock has no usable corrected time")
    first_ns, initial_clock = _clock_values(plan, first)
    method, settings = _configuration(root, intent.book)
    required = _required_keys(root, intent)
    mapped, records = _owned_map(root, settings)
    links: dict[InstrumentKey, InstrumentKey] = {}
    coins: dict[InstrumentKey, str] = {}
    names: dict[str, bool] = {}
    facts = []
    for key in required:
        entry = mapped.entries.get(key)
        if entry is None or entry.match is not MatchState.MATCHED or entry.coin is None:
            raise NativeStageAUnavailable("required book instrument has no original coin mapping")
        reference = mapped.reference_of(entry.coin, tradfi=entry.tradfi)
        if reference is None:
            raise NativeStageAUnavailable("mapped coin has no original reference instrument")
        if entry.coin in names and names[entry.coin] is not entry.tradfi:
            raise NativeStageAUnavailable("crypto and TradFi coin namespaces collide")
        names[entry.coin] = entry.tradfi
        links[key], coins[reference.key] = reference.key, entry.coin
        facts.append(
            CoinMappingFacts(
                venue=key.segment,
                symbol=key.symbol,
                match=CoinMatch(entry.match.value),
                coin=entry.coin,
                multiplier=entry.multiplier,
                reference_symbol=mapped.reference_symbol(entry.coin, tradfi=entry.tradfi),
                as_of_ms=entry.as_of_ms,
            )
        )
    required_frames = {timeframe, Timeframe.H1, Timeframe.D1}
    observations = {
        (key, frame): _observe_series(source, root, key, frame)
        for key in sorted(set(required) | set(coins))
        for frame in sorted(required_frames, key=lambda item: item.milliseconds)
        if frame is timeframe or key in coins
    }
    observed_at = _READ_BRACKET(clock)
    now, bar_clock = _clock_values(plan, observed_at)
    if observed_at.monotonic_before_ns < first.monotonic_after_ns or now < first_ns:
        raise NativeStageAUnavailable("native observation chronology reversed")
    if any(
        initial_clock.last_closed(frame) != bar_clock.last_closed(frame)
        for frame in required_frames
    ):
        raise NativeStageAUnavailable("bar closure boundary changed during native observation")
    series = []
    for key, coin in sorted(coins.items()):
        hourly, daily = observations[key, Timeframe.H1], observations[key, Timeframe.D1]
        coverage = SeriesCompleteness(
            symbol=key.symbol,
            timeframe=Timeframe.H1,
            bar_count=hourly.count,
            first_open_ms=hourly.first_open_ms,
            last_open_ms=hourly.last_open_ms,
            gap_count=len(hourly.gaps),
            incomplete=hourly.incomplete,
            as_of_utc_ns=now,
        )
        record = records[key]
        series.append(
            CoinSeries(
                coin=coin,
                key=key,
                family=record.family,
                underlying=record.underlying,
                bars_1h=hourly.closed,
                bars_1d=daily.closed,
                completeness_1h=coverage,
            )
        )
    owned_series = _series(tuple(series))
    bars = _decision_rows(
        {key: row.closed for (key, frame), row in observations.items() if frame is timeframe},
        timeframe,
    )
    derived = derive_inputs(
        owned_series,
        decision_bars={row.key: row.bars for row in bars},
        timeframe=timeframe,
        clock=bar_clock,
        method=method,
        instrument_references=links,
    )
    final = _READ_BRACKET(clock)
    final_ns, final_clock = _clock_values(plan, final)
    if final.monotonic_before_ns < observed_at.monotonic_after_ns or final_ns < now:
        raise NativeStageAUnavailable("native derivation chronology reversed")
    if any(
        final_clock.last_closed(frame) != bar_clock.last_closed(frame) for frame in required_frames
    ):
        raise NativeStageAUnavailable("bar closure boundary changed during derivation")
    if _native_graph(source) != (repository, hub, clock, operations) or revisions != tuple(
        op._revision
        for op in operations  # noqa: SLF001
    ):
        raise NativeStageAUnavailable("native producers changed during Stage A")
    result = NativeStageA(
        series=owned_series,
        decision_bars=bars,
        instrument_references=tuple(links.items()),
        mappings=tuple(facts),
        bar_clock=bar_clock,
        timeframe=timeframe,
        method=method,
        derived=derived,
        now_utc_ns=now,
    )
    with repository._publication:  # noqa: SLF001 - only actual identity check under lock
        if repository._root is not root:  # noqa: SLF001
            raise NativeStageAUnavailable(
                "source/config/book/clock publication changed during Stage A"
            )
    return result


def collect_native_stage_a(source: "BinanceMarketSource", intent: TradeIntent) -> NativeStageA:
    """Normalize unavailable source failures without manufacturing NO_TRADE data."""
    try:
        return _collect_native_stage_a(source, intent)
    except NativeStageAUnavailable:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise NativeStageAUnavailable(str(exc)) from exc
