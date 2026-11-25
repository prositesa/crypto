"""B8 actual typed evidence-pack producer over the existing L0 MarketFacts port.

No provider, store or market-owner import. Native fact validators are re-entered
before arithmetic, only CLOSED TRADE candles at/before the exchange cut survive,
and B3 owns statistics. Missing facts become explicit skips/INSUFFICIENT_DATA.
The injected producer is an ownership seam, not authenticated market authority.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Context, localcontext
from itertools import pairwise
from typing import TYPE_CHECKING

from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_pack import (
    MAX_BARS_PER_SERIES,
    MAX_PACK_SYMBOLS,
    PACK_TIMEFRAMES,
    STAT_QUANTUM,
    BarSeries,
    BookSection,
    EvidencePack,
    FundingSection,
    MarkSection,
    PackSession,
    QualitySection,
    SeriesStatus,
    SymbolFacts,
)
from trader_domain.brain_targets import TARGET_HISTORY_HOURS, frozen_targets_of
from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.contract_family import ContractFamily, ContractRecord
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, to_decimal
from trader_domain.market_models import (
    BookTop,
    MarkPriceTick,
    SessionState,
    SessionType,
    SymbolSnapshot,
)
from trader_domain.market_quality import DataState, SymbolVerdict, VerdictStatus

if TYPE_CHECKING:
    from trader_domain.brain_pack import MarketFacts

_SYMBOL_MIN_CHARS = 2
_SYMBOL_MAX_CHARS = 32

_ARITHMETIC = Context(prec=4 * DECIMAL_MAX_DIGITS)


class PackRefusedError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class PackPolicy:
    bars: tuple[int, ...]

    def __post_init__(self) -> None:
        if (
            type(self.bars) is not tuple
            or len(self.bars) != len(PACK_TIMEFRAMES)
            or any(type(n) is not int or not 0 <= n <= MAX_BARS_PER_SERIES for n in self.bars)
        ):
            raise PackRefusedError("PACK_POLICY_REFUSED")


@dataclass(frozen=True, slots=True)
class PackSkip:
    symbol: str
    code: str


@dataclass(frozen=True, slots=True, repr=False)
class PackBuild:
    pack: EvidencePack | None
    skipped: tuple[PackSkip, ...]


def _snapshot(value: SymbolSnapshot | None) -> SymbolSnapshot:
    if type(value) is not SymbolSnapshot or type(value.record) is not ContractRecord:
        raise PackRefusedError("SNAPSHOT_UNAVAILABLE")
    if type(value.top) is not BookTop or type(value.mark) is not MarkPriceTick:
        raise PackRefusedError("BOOK_OR_MARK_UNAVAILABLE")
    if value.session is not None and type(value.session) is not SessionState:
        raise PackRefusedError("SESSION_UNAVAILABLE")
    record = ContractRecord.model_validate(
        {name: getattr(value.record, name) for name in ContractRecord.model_fields}, strict=True
    )
    return replace(
        value,
        record=record,
        top=replace(value.top),
        mark=replace(value.mark),
        session=None if value.session is None else replace(value.session),
    )


def _session(snapshot: SymbolSnapshot, as_of: int) -> PackSession:
    if snapshot.record.family is not ContractFamily.TRADIFI_PERPETUAL:
        return PackSession.CONTINUOUS
    session = snapshot.session
    if (
        session is None
        or session.group is not snapshot.record.session_group
        or not session.contains(as_of)
        or session.session_type in {SessionType.UNKNOWN, SessionType.NO_TRADING}
    ):
        raise PackRefusedError("SESSION_NOT_OPEN")
    return PackSession(session.session_type.value)


def _candles(
    facts: MarketFacts, symbol: str, timeframe: Timeframe, count: int, as_of: int
) -> tuple[Candle, ...]:
    supplied = facts.closed_candles(symbol, timeframe, count, as_of)
    if type(supplied) is not tuple or len(supplied) > count:
        raise PackRefusedError("CANDLE_SOURCE_REFUSED")
    kept: list[Candle] = []
    for value in supplied:
        if type(value) is not Candle:
            raise PackRefusedError("NATIVE_CANDLE_REQUIRED")
        bar = replace(value)
        if (
            bar.symbol != symbol
            or bar.timeframe is not timeframe
            or bar.kind is not CandleKind.TRADE
        ):
            raise PackRefusedError("CANDLE_BINDING_REFUSED")
        # A producer cannot sneak a forming/future bar into a closed series.
        if not bar.closed or bar.open_time_ms + timeframe.milliseconds > as_of:
            continue
        if kept and bar.open_time_ms <= kept[-1].open_time_ms:
            raise PackRefusedError("CANDLE_ORDER_REFUSED")
        kept.append(bar)
    return tuple(kept)


def _series(
    facts: MarketFacts, symbol: str, timeframe: Timeframe, count: int, as_of: int
) -> BarSeries:
    if count == 0:
        return BarSeries(
            timeframe=timeframe, status=SeriesStatus.NOT_REQUESTED, first_open_ms=None, rows=()
        )
    bars = _candles(facts, symbol, timeframe, count, as_of)
    if not bars or any(
        b.open_time_ms - a.open_time_ms != timeframe.milliseconds for a, b in pairwise(bars)
    ):
        return BarSeries(
            timeframe=timeframe, status=SeriesStatus.INSUFFICIENT_DATA, first_open_ms=None, rows=()
        )
    return BarSeries(
        timeframe=timeframe,
        status=SeriesStatus.OK,
        first_open_ms=bars[0].open_time_ms,
        rows=tuple((b.open, b.high, b.low, b.close, b.volume) for b in bars),
    )


class PackBuilder:
    def __init__(self, facts: MarketFacts, policy: PackPolicy) -> None:
        if type(policy) is not PackPolicy:
            raise PackRefusedError("PACK_POLICY_REFUSED")
        self._facts = facts
        self._policy = replace(policy)

    def _symbol(self, symbol: str, as_of: int) -> SymbolFacts:
        snapshot = _snapshot(self._facts.snapshot(symbol))
        verdict = self._facts.verdict(symbol)
        if (
            type(verdict) is not SymbolVerdict
            or verdict.symbol != symbol
            or verdict.family is not snapshot.record.family
            or verdict.gate_open is not True
            or verdict.excluded is not False
            or verdict.provisional is not False
            or type(verdict.state) is not DataState
            or verdict.status not in {VerdictStatus.PASS, VerdictStatus.WARN}
        ):
            raise PackRefusedError("MARKET_GATE_REFUSED")
        if (
            snapshot.record.symbol != symbol
            or snapshot.mark is None
            or snapshot.top is None
            or not snapshot.record.is_trading
            or not snapshot.record.family.is_known
        ):
            raise PackRefusedError("SYMBOL_REFUSED")
        top, mark, record = snapshot.top, snapshot.mark, snapshot.record
        bid, ask = to_decimal(top.bid), to_decimal(top.ask)
        price, index = to_decimal(mark.mark), to_decimal(mark.index)
        if (
            not top.is_two_sided
            or top.is_crossed
            or price <= 0
            or index <= 0
            or record.tick_size <= 0
            or mark.event_ms > as_of
            or top.tx_ms > as_of
            or top.event_ms > as_of
        ):
            raise PackRefusedError("PRICE_REFUSED")
        if mark.funding_rate is None:
            raise PackRefusedError("FUNDING_UNAVAILABLE")
        with localcontext(_ARITHMETIC):
            spread = ((ask - bid) / ((ask + bid) / 2) * 10000).quantize(STAT_QUANTUM)
            low = high = None
            if (
                record.percent_price_down is not None
                and record.percent_price_up is not None
                and (record.percent_price_down != 0 or record.percent_price_up != 0)
            ):
                low = price * record.percent_price_down
                high = price * record.percent_price_up
        targets = frozen_targets_of(
            _candles(self._facts, symbol, Timeframe.H1, TARGET_HISTORY_HOURS + 1, as_of), as_of
        )
        return SymbolFacts(
            symbol=symbol,
            family=record.family,
            venue=record.venue,
            session=_session(snapshot, as_of),
            book=BookSection(
                bid=bid, ask=ask, bid_qty=top.bid_qty, ask_qty=top.ask_qty, spread_bps=spread
            ),
            mark=MarkSection(
                mark=price, index=index, band_low=low, band_high=high, tick_size=record.tick_size
            ),
            funding=FundingSection(rate=mark.funding_rate, next_funding_ms=mark.next_funding_ms),
            quality=QualitySection(
                verdict=verdict.status, reasons=tuple(sorted(set(verdict.reasons)))
            ),
            bars=tuple(
                _series(self._facts, symbol, tf, count, as_of)
                for tf, count in zip(PACK_TIMEFRAMES, self._policy.bars, strict=True)
            ),
            stats=None if targets is None else targets.stats,
            regime=None if targets is None else targets.regime,
        )

    def build(self, as_of_exch_ms: int, symbols: tuple[str, ...]) -> PackBuild:
        if (
            type(as_of_exch_ms) is not int
            or not 0 <= as_of_exch_ms <= MAX_INT64
            or type(symbols) is not tuple
            or not 1 <= len(symbols) <= MAX_PACK_SYMBOLS
            or any(
                type(s) is not str
                or not _SYMBOL_MIN_CHARS <= len(s) <= _SYMBOL_MAX_CHARS
                or not s.isascii()
                or not s.isalnum()
                or s != s.upper()
                for s in symbols
            )
            or len(set(symbols)) != len(symbols)
        ):
            raise PackRefusedError("PACK_SCOPE_REFUSED")
        kept = []
        skipped = []
        for symbol in sorted(symbols):
            try:
                kept.append(self._symbol(symbol, as_of_exch_ms))
            except PackRefusedError as error:
                skipped.append(PackSkip(symbol, str(error)))
            except (ValueError, TypeError, ArithmeticError):
                skipped.append(PackSkip(symbol, "NATIVE_FACTS_REFUSED"))
        return PackBuild(
            None if not kept else EvidencePack.seal(as_of_exch_ms=as_of_exch_ms, symbols=kept),
            tuple(skipped),
        )
