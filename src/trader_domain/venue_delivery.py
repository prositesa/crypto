"""Original H6 settlement-price source selection, without financial execution.

P12 PLAN4.4/BT10: a known delivery uses the mean of the final30 closed
one-minute INDEX closes, labelled APPROX. A declared delisted last-trade
fallback uses the last traded bar, labelled DELISTED_CLOSE. Neither an epoch's
end nor UniverseChange(listed=False) establishes that termination by itself:
the caller supplies its original termination source and availability.

A delivery date may be published before settlement. Both economic settlement
and every consumed source must be available at the supplied current UTC time.
Selection does not exclude an earlier trade, create a Book/order/fill, round an
exact price to a native execution price, or post/backdate a wallet change.
"""

from collections.abc import Callable
from fractions import Fraction
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter

from trader_domain.candles import CandleKind, Timeframe, bucket_open_ms
from trader_domain.clock import NS_PER_MS
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.lab_vocab import LabLabel, LabModel, Nanoseconds, Ref
from trader_domain.learn_records import ExactRatio
from trader_domain.replay_events import BarClosed
from trader_domain.risk_records import Sha256Hex

INDEX_WINDOW_MINUTES = 30
"""The original H6 settlement window, not a new configurable trading method."""
_TIME = TypeAdapter(Nanoseconds)


class DeliverySource(LabModel):
    """A producer-declared termination source, not proof derived from epoch metadata."""

    epoch: InstrumentEpoch
    basis: Literal["DELIVERY_DATE", "LAST_TRADED_BAR"]
    settlement_ns: Nanoseconds
    available_ns: Nanoseconds
    source_ref: Ref
    source_sha256: Sha256Hex
    model_version: Ref


class DeliveryPriceSelection(LabModel):
    """Exact conditional model price and all original consumed observations."""

    source: DeliverySource | None
    status: Literal["SELECTED", "NOT_DUE", "UNKNOWN"]
    price: ExactRatio | None
    price_available_ns: Nanoseconds | None
    observations: Annotated[tuple[BarClosed, ...], Field(max_length=INDEX_WINDOW_MINUTES)]
    labels: tuple[LabLabel, ...]
    close_reason: Literal["DELIVERY", "DELISTED_CLOSE"] | None
    missing: tuple[Ref, ...]


def _unavailable(
    source: DeliverySource | None,
    reason: str,
    *,
    status: Literal["NOT_DUE", "UNKNOWN"] = "UNKNOWN",
) -> DeliveryPriceSelection:
    return DeliveryPriceSelection(
        source=source,
        status=status,
        price=None,
        price_available_ns=None,
        observations=(),
        labels=(),
        close_reason=None,
        missing=(reason,),
    )


def _scope(sample: BarClosed, source: DeliverySource, kind: CandleKind) -> bool:
    return (
        sample.key == source.epoch.key
        and sample.epoch_id == source.epoch.epoch_id
        and sample.family == source.epoch.family
        and sample.candle.kind is kind
    )


def _index_observations(
    source: DeliverySource,
    bars: tuple[BarClosed, ...],
    now_ns: int,
    checkpoint: Callable[[], None],
) -> tuple[BarClosed, ...] | str:
    minute_ms = Timeframe.M1.milliseconds
    last_open = bucket_open_ms(source.settlement_ns // NS_PER_MS, Timeframe.M1) - minute_ms
    first_open = last_open - (INDEX_WINDOW_MINUTES - 1) * minute_ms
    if first_open < 0:
        return "INDEX_30M_WINDOW_MISSING"
    expected = tuple(first_open + offset * minute_ms for offset in range(INDEX_WINDOW_MINUTES))
    by_open: dict[int, BarClosed] = {}
    for sample in bars:
        checkpoint()
        if sample.available_ns > now_ns or sample.candle.open_time_ms not in expected:
            continue
        if (
            not _scope(sample, source, CandleKind.INDEX)
            or sample.candle.timeframe is not Timeframe.M1
        ):
            return "INDEX_30M_SCOPE_MISMATCH"
        if sample.candle.close <= 0:
            return "INDEX_30M_PRICE_UNAVAILABLE"
        opening = sample.candle.open_time_ms
        previous = by_open.get(opening)
        if previous is not None and previous != sample:
            return "INDEX_30M_MINUTE_AMBIGUOUS"
        by_open[opening] = sample
    if len(by_open) != INDEX_WINDOW_MINUTES:
        return "INDEX_30M_WINDOW_MISSING"
    return tuple(by_open[opening] for opening in expected)


def _last_trade_observations(
    source: DeliverySource,
    bars: tuple[BarClosed, ...],
    now_ns: int,
    checkpoint: Callable[[], None],
) -> tuple[BarClosed, ...] | str:
    end_ns = source.epoch.listed_to_ns
    if end_ns is None or source.settlement_ns != end_ns:
        return "LAST_TRADED_EPOCH_END_UNBOUND"
    selected: BarClosed | None = None
    for sample in bars:
        checkpoint()
        close_end_ns = (sample.candle.close_time_ms + 1) * NS_PER_MS
        if sample.available_ns > now_ns or close_end_ns != end_ns:
            continue
        if not _scope(sample, source, CandleKind.TRADE):
            return "LAST_TRADED_SCOPE_MISMATCH"
        if sample.candle.volume <= 0:
            return "LAST_TRADED_BAR_DEAD"
        if sample.candle.close <= 0:
            return "LAST_TRADED_PRICE_UNAVAILABLE"
        if selected is not None and selected != sample:
            return "LAST_TRADED_BAR_AMBIGUOUS"
        selected = sample
    return "LAST_TRADED_BAR_MISSING" if selected is None else (selected,)


def select_delivery_price(
    source: DeliverySource | None,
    *,
    now_ns: int,
    index_bars: tuple[BarClosed, ...],
    trade_bars: tuple[BarClosed, ...],
    max_source_bars: int,
    checkpoint: Callable[[], None],
) -> DeliveryPriceSelection:
    """Select original bounded evidence; UNKNOWN never supplies a price or an order.

    Index input is an already reconciled series. Identical duplicate events do
    not double-count a minute; conflicting observations remain unresolved,
    rather than introducing a second candle-merger or guessed tolerance.
    """
    checkpoint()
    now = _TIME.validate_python(now_ns)
    if type(max_source_bars) is not int or max_source_bars <= 0:
        raise ValueError("delivery source uses an independent positive bar allocation")
    if len(index_bars) + len(trade_bars) > max_source_bars:
        raise ValueError("delivery source exceeds the admitted bar allocation")
    if source is None:
        return _unavailable(None, "TERMINATION_SOURCE_MISSING")
    if source.available_ns > now:
        return _unavailable(source, "TERMINATION_NOT_AVAILABLE")
    if source.settlement_ns > now:
        return _unavailable(source, "SETTLEMENT_NOT_DUE", status="NOT_DUE")
    if source.settlement_ns < source.epoch.listed_from_ns:
        return _unavailable(source, "SETTLEMENT_BEFORE_EPOCH")
    rows = (
        _index_observations(source, index_bars, now, checkpoint)
        if source.basis == "DELIVERY_DATE"
        else _last_trade_observations(source, trade_bars, now, checkpoint)
    )
    if isinstance(rows, str):
        return _unavailable(source, rows)
    exact = sum((Fraction(row.candle.close) for row in rows), Fraction()) / len(rows)
    checkpoint()
    return DeliveryPriceSelection(
        source=source,
        status="SELECTED",
        price=ExactRatio.of(exact),
        price_available_ns=max(source.available_ns, *(row.available_ns for row in rows)),
        observations=rows,
        labels=(LabLabel.APPROX,),
        close_reason="DELIVERY" if source.basis == "DELIVERY_DATE" else "DELISTED_CLOSE",
        missing=(),
    )
