"""The closed MV8 public channel catalogue over the native MV5 OKX dialect.

Candles use business; all other channels use public. Liquidations name instType
SWAP, other channels one instrument. No free path, private topic or raw send exists.
The shared transport owns its native480/hour and64KiB control limits unchanged.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Self

from trader.adapters.okx.endpoints import KLINE_INTERVALS, TIMEFRAME_OF_INTERVAL
from trader.adapters.okx.parse_instruments import check_symbol
from trader_domain.candles import Timeframe
from trader_domain.stream_seam import (
    MAX_PARAMS_PER_FRAME,
    ControlDialect,
    ControlMethod,
    OkxChannelArg,
    StreamControl,
    StreamRoute,
)

PUBLIC_CHANNELS: Final = frozenset(
    {
        "tickers",
        "bbo-tbt",
        "books5",
        "books",
        "trades",
        "mark-price",
        "funding-rate",
        "liquidation-orders",
    }
)


@dataclass(frozen=True, slots=True)
class OkxTopic:
    """A canonical channel argument tied to exactly one public route."""

    channel: str
    symbol: str | None = None

    def __post_init__(self) -> None:
        """Refuse unsupported selectors and unknown channels before any control exists."""
        if self.channel == "liquidation-orders":
            if self.symbol is not None:
                raise ValueError("liquidations subscribe to SWAP, not an instrument selector")
        elif (
            self.channel in PUBLIC_CHANNELS
            or (
                self.channel.startswith("candle")
                and self.channel.removeprefix("candle") in TIMEFRAME_OF_INTERVAL
            )
        ):
            check_symbol(self.symbol)
        else:
            raise ValueError("unknown public OKX channel")

    @property
    def arg(self) -> OkxChannelArg:
        """The unchanged native selector encoding, not a colon string on the wire."""
        if self.channel == "liquidation-orders":
            return OkxChannelArg(self.channel, inst_type="SWAP")
        return OkxChannelArg(self.channel, inst_id=self.symbol)

    @property
    def name(self) -> str:
        """The native canonical stream name."""
        return self.arg.name

    @property
    def route(self) -> StreamRoute:
        """Business only for candles; no implicit cross-route subscription."""
        return (
            StreamRoute.OKX_BUSINESS
            if self.channel.startswith("candle")
            else StreamRoute.OKX_PUBLIC
        )

    @property
    def timeframe(self) -> Timeframe | None:
        """A known candle interval, else None."""
        return (
            TIMEFRAME_OF_INTERVAL.get(self.channel.removeprefix("candle"))
            if self.channel.startswith("candle")
            else None
        )

    @classmethod
    def parse(cls, name: str) -> Self:
        """Require the catalogue's exact native selector spelling."""
        arg = OkxChannelArg.parse(name)
        topic = cls(arg.channel, arg.inst_id)
        if topic.name != name:
            raise ValueError("not the one selector spelling of this public channel")
        return topic


def candle_topic(symbol: str, timeframe: Timeframe) -> OkxTopic:
    """Use the UTC daily channel and the business route."""
    if type(timeframe) is not Timeframe:
        raise ValueError("unknown timeframe")
    return OkxTopic(f"candle{KLINE_INTERVALS[timeframe]}", symbol)


def plan_controls(
    names: Sequence[str],
    *,
    route: StreamRoute,
    first_request_id: int,
    method: ControlMethod = ControlMethod.SUBSCRIBE,
) -> tuple[StreamControl, ...]:
    """Bounded native OKX controls; caller spaces them under the native control budget."""
    topics = tuple(OkxTopic.parse(name) for name in names)
    if not topics or len({topic.name for topic in topics}) != len(topics):
        raise ValueError("a plan names at least one channel, each once")
    if any(topic.route is not route for topic in topics):
        raise ValueError("a control plan belongs to one public route")
    if method not in {ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE}:
        raise ValueError("a plan subscribes or unsubscribes")
    return tuple(
        StreamControl(
            method,
            tuple(topic.name for topic in topics[start : start + MAX_PARAMS_PER_FRAME]),
            first_request_id + index,
            ControlDialect.OKX,
        )
        for index, start in enumerate(range(0, len(topics), MAX_PARAMS_PER_FRAME))
    )
