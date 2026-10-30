"""P5 E9 BinanceUserStream: the private user-data stream, consumed through the SafeBox relay.

Owner document: .cache/p5-design/PLAN.md E9 (keepalive, expiry, 24 h, rotation overlap with
    dedupe; STREAM_DUP/REORDER; the buffer ordering; never DELETE), 7.2 L-F (a stream gap: venue
    STALE, FULL run; the private stream is opened and BUFFERED before the REST reads, there is no
    sequence number, BX-STR-04), L-G (expiry: a new key, reconnect, FULL), L-H (account and
    config events wake a QUICK), AMENDMENT 5 section 2 ("User streams": sbox opens,
    authenticates and keeps the Binance user stream; core reads its inbound frames through
    stream.attach; core never holds a listenKey) and section 5 E9 (DELETE stays refused).
    Field shapes: the retained P2 UM/CM ORDER_TRADE_UPDATE and UM ALGO_UPDATE examples that
    trader_domain.user_events cites (BX-STR-06, BX-LIF-09, BX-ALG-09).

What sbox does (SI5 websock.py, listenkey.py): it creates the key, opens the stream, renews the
key every keepalive period, never deletes it, withholds the venue's expiry frame (it carries the
key) and ends the session, then opens a new one; the relay tells core of every such break as a
GAP. What core does here:

* attach: the only frame core ever sends is ``stream.attach {"venue": "BINANCE"}``; the same
  frame again every ``ping_s`` keeps sbox's idle close away (a PONG answers it);
* silence: nothing at all from sbox (no frame, ping, pong or gap) for ``silence_s``
  (stream.user.silence_s, 200 s; sbox pings a quiet subscription every 30 s) ends the
  connection; liveness is judged on every message, never on data frames alone;
* gap: a GAP, a lost connection or silence emits ``StreamState(connected=False)``, starts a new
  epoch and BUFFERS every later event until the consumer has run its FULL reconciliation and
  calls ``release(epoch)``; the buffer then drains in arrival order before live events. A frame
  that cannot be decoded or attributed is treated as a gap (fail closed: never guessed);
* dedupe: a frame whose exact text was delivered within the last ``DEDUPE_WINDOW`` frames (the
  overlap of two sessions) is dropped; frames are never reordered or filtered by time;
* attribution: sbox relays the USD-M and the COIN-M streams on one venue subscription, so each
  frame is attributed to a segment by the listing's symbols (and, for a balance-only account
  update, by margin assets that belong to one segment only); a frame of the other segment is
  that segment's stream's, and one that matches neither or both is a gap.
"""

import asyncio
import hashlib
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pydantic import ValidationError

from trader.adapters.base.sbox_verbs import (
    FrameLink,
    LinkFailureError,
    LinkOpener,
    StreamItem,
    StreamItemKind,
    VerbRefusedError,
    attach_body,
    decode_stream_item,
)
from trader.adapters.binance.parsing import JsonError, decode_json
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import (
    AlgoStatus,
    MarginType,
    OrderStatus,
    OrderType,
    PositionSide,
    Side,
    TimeInForce,
    WorkingType,
)
from trader_domain.user_events import (
    AccountBalanceUpdate,
    AccountEvent,
    AccountPositionUpdate,
    AlgoEvent,
    ConfigEvent,
    EventStamp,
    MarginCallEvent,
    OrderEvent,
    StreamState,
    StreamStateCause,
    SymbolConfigUpdate,
    TradeLiteHint,
    UserEvent,
)
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment

__all__ = (
    "DEDUPE_WINDOW",
    "Attribution",
    "BinanceUserStream",
    "Decoded",
    "DecodedKind",
    "decode_user_frame",
)

DEDUPE_WINDOW: Final = 4_096
BUFFER_CAP: Final = 10_000
"""Events held while a FULL run is pending; beyond it the buffer is dropped as a new gap."""
RECONNECT_S: Final = (1.0, 2.0, 5.0, 10.0, 30.0)
OPEN_TIMEOUT_S: Final = 10.0
SILENCE_S_MAX: Final = 3_599
_NS_PER_S: Final = 1_000_000_000


class DecodedKind(StrEnum):
    EVENT = "EVENT"
    OTHER_SEGMENT = "OTHER_SEGMENT"
    IGNORED = "IGNORED"
    UNATTRIBUTED = "UNATTRIBUTED"
    MALFORMED = "MALFORMED"


@dataclass(frozen=True, slots=True)
class Decoded:
    kind: DecodedKind
    event: UserEvent | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class Attribution:
    """Which segment a symbol or a margin asset belongs to, from the listing (both segments)."""

    symbols: Mapping[str, ContractVenue]
    assets: Mapping[str, ContractVenue]

    def __post_init__(self) -> None:
        for table in (self.symbols, self.assets):
            if any(
                type(name) is not str or type(segment) is not ContractVenue
                for name, segment in table.items()
            ):
                raise TypeError("attribution maps text to a native listing segment")
            for segment in table.values():
                require_binance_segment(segment)
        object.__setattr__(self, "symbols", MappingProxyType(dict(self.symbols)))
        object.__setattr__(self, "assets", MappingProxyType(dict(self.assets)))

    @classmethod
    def from_listing(cls, margin_assets: Mapping[InstrumentKey, str]) -> "Attribution":
        """Symbols from the listed keys; an asset only when every listing of it is one segment."""
        symbols: dict[str, ContractVenue] = {}
        seen: dict[str, set[ContractVenue]] = {}
        for key, asset in margin_assets.items():
            symbols[key.symbol] = key.segment
            seen.setdefault(asset, set()).add(key.segment)
        assets = {asset: next(iter(found)) for asset, found in seen.items() if len(found) == 1}
        return cls(symbols, assets)


# ---------------------------------------------------------------------------------------------
# The decoder (pure)
# ---------------------------------------------------------------------------------------------


class _MalformedError(ValueError):
    pass


def _obj(value: object, where: str) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise _MalformedError(where)
    return value


def _get(obj: Mapping[str, object], key: str) -> object:
    if key not in obj:
        raise _MalformedError(key)
    return obj[key]


def _dec(obj: Mapping[str, object], key: str) -> Decimal | None:
    value = obj.get(key)
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, str | int | Decimal):
        raise _MalformedError(key)
    try:
        number = Decimal(value)
    except ArithmeticError:
        raise _MalformedError(key) from None
    if not number.is_finite():
        raise _MalformedError(key)
    return number


def _nonneg(obj: Mapping[str, object], key: str) -> Decimal | None:
    number = _dec(obj, key)
    if number is not None and number < 0:
        raise _MalformedError(key)
    return number


def _text(obj: Mapping[str, object], key: str) -> str | None:
    value = obj.get(key)
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise _MalformedError(key)
    if isinstance(value, int):
        return str(value)
    if not isinstance(value, str) or "\x00" in value:
        raise _MalformedError(key)
    return value


def _req_text(obj: Mapping[str, object], key: str) -> str:
    value = _text(obj, key)
    if value is None:
        raise _MalformedError(key)
    return value


def _id(obj: Mapping[str, object], key: str) -> str | None:
    """A venue id; 0 or empty means none (a trade id of a non-trade update, an untriggered algo)."""
    value = obj.get(key)
    if value in (None, "", 0, "0"):
        return None
    return _req_text(obj, key)


def _flag(obj: Mapping[str, object], key: str) -> bool | None:
    value = obj.get(key)
    if value is None:
        return None
    if not isinstance(value, bool):
        raise _MalformedError(key)
    return value


def _time(obj: Mapping[str, object], key: str) -> int | None:
    value = obj.get(key)
    if value is None or value == 0:
        return None
    if type(value) is not int or value < 0:
        raise _MalformedError(key)
    return value


def _enum[E: StrEnum](kind: type[E], obj: Mapping[str, object], key: str) -> E:
    value = _get(obj, key)
    if not isinstance(value, str) or not value:
        raise _MalformedError(key)
    try:
        return kind(value)
    except ValueError:
        return kind("UNKNOWN")


def _opt_enum[E: StrEnum](kind: type[E], obj: Mapping[str, object], key: str) -> E | None:
    if obj.get(key) in (None, ""):
        return None
    return _enum(kind, obj, key)


def _margin_type(obj: Mapping[str, object], key: str) -> MarginType:
    value = _get(obj, key)
    if not isinstance(value, str):
        raise _MalformedError(key)
    folded = value.upper()
    if folded == "CROSS":
        return MarginType.CROSSED
    try:
        return MarginType(folded)
    except ValueError:
        return MarginType.UNKNOWN


class _Decoder:
    def __init__(
        self,
        scope: VenueScope,
        attribution: Attribution,
        received_mono_ns: int,
        received_utc_ns: int,
    ) -> None:
        self.scope = scope
        self.attribution = attribution
        self.mono = received_mono_ns
        self.utc = received_utc_ns

    def stamp(self, frame: Mapping[str, object]) -> EventStamp:
        return EventStamp(
            scope=self.scope,
            received_mono_ns=self.mono,
            received_utc_ns=self.utc,
            event_time_ms=_time(frame, "E"),
            transaction_time_ms=_time(frame, "T"),
        )

    def segment_of_symbols(self, symbols: list[str]) -> ContractVenue | None:
        found = {self.attribution.symbols.get(symbol) for symbol in symbols}
        if len(found) != 1 or None in found:
            return None
        return found.pop()

    def segment_of_assets(self, assets: list[str]) -> ContractVenue | None:
        found = {self.attribution.assets.get(asset) for asset in assets}
        if len(found) != 1 or None in found:
            return None
        return found.pop()

    def key(self, symbol: str) -> InstrumentKey:
        return InstrumentKey(self.scope.segment, symbol)

    def order(self, frame: Mapping[str, object]) -> OrderEvent:
        o = _obj(_get(frame, "o"), "o")
        return OrderEvent(
            kind="ORDER_TRADE_UPDATE",
            stamp=self.stamp(frame),
            key=self.key(_req_text(o, "s")),
            order_id=_req_text(o, "i"),
            client_id=_text(o, "c"),
            execution_type=_req_text(o, "x"),
            status=_enum(OrderStatus, o, "X"),
            exchange_status=_req_text(o, "X"),
            original_quantity=_nonneg(o, "q"),
            last_quantity=_nonneg(o, "l"),
            cumulative_quantity=_nonneg(o, "z"),
            last_price=_nonneg(o, "L"),
            order_price=_nonneg(o, "p"),
            average_price=_nonneg(o, "ap"),
            trade_id=_id(o, "t"),
            modification_id=_id(o, "M"),
            order_trade_time_ms=_time(o, "T"),
            side=_enum(Side, o, "S"),
            order_type=_enum(OrderType, o, "o"),
            tif=_opt_enum(TimeInForce, o, "f"),
            position_side=_enum(PositionSide, o, "ps"),
            reduce_only=_flag(o, "R"),
            close_position=_flag(o, "cp"),
            maker=_flag(o, "m"),
            working_type=_opt_enum(WorkingType, o, "wt"),
            stop_price=_nonneg(o, "sp"),
            activation_price=_nonneg(o, "AP"),
            callback_rate=_nonneg(o, "cr"),
            price_protect=_flag(o, "pP"),
            commission=_dec(o, "n"),
            commission_asset=_text(o, "N"),
            margin_asset=_text(o, "ma"),
            realized_pnl=_dec(o, "rp"),
            stp_raw=_text(o, "V"),
            price_match_raw=_text(o, "pm"),
            good_till_date_ms=_time(o, "gtd"),
            expiry_reason_raw=_text(o, "er"),
        )

    def algo(self, frame: Mapping[str, object]) -> AlgoEvent:
        o = _obj(_get(frame, "o"), "o")
        return AlgoEvent(
            kind="ALGO_UPDATE",
            stamp=self.stamp(frame),
            key=self.key(_req_text(o, "s")),
            algo_id=_req_text(o, "aid"),
            client_algo_id=_text(o, "caid"),
            status=_enum(AlgoStatus, o, "X"),
            exchange_status=_req_text(o, "X"),
            rejection_reason_raw=_text(o, "rm"),
            algo_type_raw=_text(o, "at"),
            order_type=_enum(OrderType, o, "o"),
            side=_enum(Side, o, "S"),
            position_side=_enum(PositionSide, o, "ps"),
            tif=_opt_enum(TimeInForce, o, "f"),
            quantity=_nonneg(o, "q"),
            child_order_id=_id(o, "ai"),
            actual_average_price=_nonneg(o, "ap"),
            actual_quantity=_nonneg(o, "aq"),
            actual_order_type_raw=_text(o, "act"),
            trigger_price=_nonneg(o, "tp"),
            order_price=_nonneg(o, "p"),
            working_type=_opt_enum(WorkingType, o, "wt"),
            reduce_only=_flag(o, "R"),
            close_position=_flag(o, "cp"),
            price_protect=_flag(o, "pP"),
            activated=_flag(o, "ia"),
            trigger_time_ms=_time(o, "tt"),
            good_till_date_ms=_time(o, "gtd"),
            stp_raw=_text(o, "V"),
            price_match_raw=_text(o, "pm"),
        )

    def account(self, frame: Mapping[str, object]) -> AccountEvent:
        a = _obj(_get(frame, "a"), "a")
        balances = a.get("B")
        positions = a.get("P")
        balance_rows = None
        if balances is not None:
            if not isinstance(balances, list):
                raise _MalformedError("B")
            balance_rows = tuple(
                AccountBalanceUpdate(
                    asset=_req_text(row, "a"),
                    wallet_balance=_dec(row, "wb"),
                    cross_wallet_balance=_dec(row, "cw"),
                    balance_change=_dec(row, "bc"),
                )
                for row in (_obj(item, "B[]") for item in balances)
            )
        position_rows = None
        if positions is not None:
            if not isinstance(positions, list):
                raise _MalformedError("P")
            position_rows = tuple(
                AccountPositionUpdate(
                    key=self.key(_req_text(row, "s")),
                    position_side=_enum(PositionSide, row, "ps"),
                    signed_quantity=_dec(row, "pa"),
                    entry_price=_nonneg(row, "ep"),
                    break_even_price=_nonneg(row, "bep"),
                    cumulative_realized=_dec(row, "cr"),
                    unrealized_pnl=_dec(row, "up"),
                    margin_type=_margin_type(row, "mt"),
                    isolated_wallet=_dec(row, "iw"),
                )
                for row in (_obj(item, "P[]") for item in positions)
            )
        return AccountEvent(
            kind="ACCOUNT_UPDATE",
            stamp=self.stamp(frame),
            reason_raw=_text(a, "m"),
            balances=balance_rows,
            positions=position_rows,
            funding_symbol=None,
        )

    def config(self, frame: Mapping[str, object]) -> ConfigEvent:
        change = frame.get("ac")
        multi = frame.get("ai")
        symbol_change = None
        if change is not None:
            row = _obj(change, "ac")
            leverage = row.get("l")
            if leverage is not None and (type(leverage) is not int or leverage < 1):
                raise _MalformedError("l")
            symbol_change = SymbolConfigUpdate(key=self.key(_req_text(row, "s")), leverage=leverage)
        multi_assets = None if multi is None else _flag(_obj(multi, "ai"), "j")
        return ConfigEvent(
            kind="ACCOUNT_CONFIG_UPDATE",
            stamp=self.stamp(frame),
            symbol_change=symbol_change,
            multi_assets_margin=multi_assets,
        )

    def trade_lite(self, frame: Mapping[str, object]) -> TradeLiteHint:
        return TradeLiteHint(
            kind="TRADE_LITE",
            stamp=self.stamp(frame),
            key=self.key(_req_text(frame, "s")),
            order_id=_req_text(frame, "i"),
            client_id=_text(frame, "c"),
            trade_id=_id(frame, "t"),
            side=_enum(Side, frame, "S"),
            original_quantity=_nonneg(frame, "q"),
            order_price=_nonneg(frame, "p"),
            last_quantity=_nonneg(frame, "l"),
            last_price=_nonneg(frame, "L"),
            maker=_flag(frame, "m"),
        )


def _symbols_of(kind: str, frame: Mapping[str, object]) -> list[str] | None:  # noqa: PLR0911
    """The symbols a frame names, or None when it names none (attribute by asset or not at all)."""
    if kind in {"ORDER_TRADE_UPDATE", "ALGO_UPDATE"}:
        return [_req_text(_obj(_get(frame, "o"), "o"), "s")]
    if kind == "TRADE_LITE":
        return [_req_text(frame, "s")]
    if kind == "ACCOUNT_UPDATE":
        rows = _obj(_get(frame, "a"), "a").get("P")
        if isinstance(rows, list) and rows:
            return [_req_text(_obj(row, "P[]"), "s") for row in rows]
        return None
    if kind == "ACCOUNT_CONFIG_UPDATE" and frame.get("ac") is not None:
        return [_req_text(_obj(frame["ac"], "ac"), "s")]
    if kind == "MARGIN_CALL":
        rows = frame.get("p")
        if isinstance(rows, list) and rows:
            return [_req_text(_obj(row, "p[]"), "s") for row in rows]
    return None


_DECODERS: Final[Mapping[str, Callable[[_Decoder, Mapping[str, object]], UserEvent]]] = (
    MappingProxyType(
        {
            "ORDER_TRADE_UPDATE": _Decoder.order,
            "ALGO_UPDATE": _Decoder.algo,
            "ACCOUNT_UPDATE": _Decoder.account,
            "ACCOUNT_CONFIG_UPDATE": _Decoder.config,
            "TRADE_LITE": _Decoder.trade_lite,
        }
    )
)


def _segment(decoder: _Decoder, kind: str, frame: Mapping[str, object]) -> ContractVenue | None:
    symbols = _symbols_of(kind, frame)
    if symbols is not None:
        return decoder.segment_of_symbols(symbols)
    if kind == "ACCOUNT_UPDATE":
        balances = _obj(_get(frame, "a"), "a").get("B")
        if isinstance(balances, list) and balances:
            return decoder.segment_of_assets([_req_text(_obj(row, "B[]"), "a") for row in balances])
        return None
    if kind == "ACCOUNT_CONFIG_UPDATE" and frame.get("ai") is not None:
        return ContractVenue.USD_M  # multi-assets mode exists on USD-M only (DOC)
    return None


def decode_user_frame(  # noqa: PLR0911 - one answer per decoded kind
    text: str,
    *,
    scope: VenueScope,
    attribution: Attribution,
    received_mono_ns: int,
    received_utc_ns: int,
) -> Decoded:
    """One relayed user-data frame as at most one UserEvent of ``scope``'s segment. Pure."""
    try:
        frame = _obj(decode_json(text.encode("utf-8")), "frame")
        kind = frame.get("e")
        if not isinstance(kind, str):
            return Decoded(DecodedKind.MALFORMED, reason="e")
        decoder = _Decoder(scope, attribution, received_mono_ns, received_utc_ns)
        if kind == "MARGIN_CALL":
            # A scoped wake-up without financial fields; unattributable, it wakes both segments.
            segment = _segment(decoder, kind, frame)
            if segment is not None and segment is not scope.segment:
                return Decoded(DecodedKind.OTHER_SEGMENT)
            return Decoded(
                DecodedKind.EVENT,
                MarginCallEvent(kind="MARGIN_CALL", stamp=decoder.stamp(frame)),
            )
        build = _DECODERS.get(kind)
        if build is None:
            return Decoded(DecodedKind.IGNORED, reason="kind")
        segment = _segment(decoder, kind, frame)
        if segment is None:
            return Decoded(DecodedKind.UNATTRIBUTED, reason=kind)
        if segment is not scope.segment:
            return Decoded(DecodedKind.OTHER_SEGMENT)
        return Decoded(DecodedKind.EVENT, build(decoder, frame))
    except (JsonError, UnicodeError):
        return Decoded(DecodedKind.MALFORMED, reason="json")
    except _MalformedError as error:
        return Decoded(DecodedKind.MALFORMED, reason=str(error)[:32])
    except (ValidationError, ValueError, TypeError):
        return Decoded(DecodedKind.MALFORMED, reason="model")


# ---------------------------------------------------------------------------------------------
# The stream
# ---------------------------------------------------------------------------------------------


async def _attach(link: FrameLink) -> None:
    """Subscribe to the Binance relay; the first answer must be ATTACHED."""
    await link.send(attach_body(VenueId.BINANCE))
    first = decode_stream_item(await link.receive(), VenueId.BINANCE)
    if first.kind is not StreamItemKind.ATTACHED:
        raise VerbRefusedError("SBOX_STREAM_NOT_ATTACHED")


class _Ended(Exception):  # noqa: N818 - a control-flow signal, not a failure report
    def __init__(self, cause: StreamStateCause) -> None:
        super().__init__(cause.value)
        self.cause = cause


_WAKE: Final = object()
"""Queued by ``release`` so a waiting serve loop drains the buffer at once."""
type _Queued = StreamItem | _Ended | object


@dataclass(frozen=True, slots=True)
class StreamCounters:
    frames: int
    duplicates: int
    other_segment: int
    ignored: int
    refused: int
    gaps: int


class BinanceUserStream:
    """VenueEvents of one Binance segment over sbox's stream.attach relay (core holds no key)."""

    def __init__(  # noqa: PLR0913 - every seam explicit
        self,
        scope: VenueScope,
        *,
        opener: LinkOpener,
        clock: Clock,
        attribution: Attribution,
        silence_s: float = 200,
        ping_s: float = 60,
        reconnect_s: tuple[float, ...] = RECONNECT_S,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if type(scope) is not VenueScope:
            raise TypeError("BinanceUserStream needs a native VenueScope")
        require_binance_segment(scope.segment)
        if not 0 < silence_s <= SILENCE_S_MAX or not 0 < ping_s < silence_s:
            raise ValueError("silence_s in (0, 3599] and 0 < ping_s < silence_s")
        if not reconnect_s or any(pause < 0 for pause in reconnect_s):
            raise ValueError("reconnect pauses are nonnegative")
        self._scope = scope
        self._opener = opener
        self._clock = clock
        self._attribution = attribution
        self._silence_s = float(silence_s)
        self._ping_s = float(ping_s)
        self._pauses = tuple(float(pause) for pause in reconnect_s)
        self._sleep = sleep
        self._epoch = 0
        self._held = True
        self._buffer: deque[UserEvent] = deque()
        self._seen: deque[bytes] = deque()
        self._seen_set: set[bytes] = set()
        self._closed = False
        self._queue: asyncio.Queue[_Queued] | None = None
        self._last_in = 0.0
        self._counts = dict.fromkeys(
            ("frames", "duplicates", "other_segment", "ignored", "refused", "gaps"), 0
        )

    @property
    def scope(self) -> VenueScope:
        return self._scope

    @property
    def epoch(self) -> int:
        """The current gap epoch; events after its start wait for ``release(epoch)``."""
        return self._epoch

    @property
    def counters(self) -> StreamCounters:
        return StreamCounters(**self._counts)

    def release(self, epoch: int) -> bool:
        """The consumer's FULL run for ``epoch`` completed: buffered events may flow (in order).

        A release of an older epoch does nothing (a newer gap needs its own FULL run)."""
        if type(epoch) is not int or epoch != self._epoch:
            return False
        self._held = False
        if self._queue is not None:
            self._queue.put_nowait(_WAKE)
        return True

    def close(self) -> None:
        self._closed = True

    @property
    def closed(self) -> bool:
        return self._closed

    def _state(self, *, connected: bool, cause: StreamStateCause) -> StreamState:
        return StreamState(
            kind="STREAM_STATE",
            stamp=EventStamp(
                scope=self._scope,
                received_mono_ns=self._clock.monotonic_ns(),
                received_utc_ns=self._clock.now_utc_ns(),
                event_time_ms=None,
                transaction_time_ms=None,
            ),
            connected=connected,
            cause=cause,
            fault_reason=None,
            close_info=None,
        )

    def _new_epoch(self) -> None:
        """Buffering starts: every later event waits for ``release`` of this new epoch."""
        self._epoch += 1
        self._held = True
        self._buffer.clear()

    def _duplicate(self, text: str) -> bool:
        digest = hashlib.sha256(text.encode("utf-8", "surrogatepass")).digest()
        if digest in self._seen_set:
            return True
        self._seen.append(digest)
        self._seen_set.add(digest)
        if len(self._seen) > DEDUPE_WINDOW:
            self._seen_set.discard(self._seen.popleft())
        return False

    def _drain(self) -> list[UserEvent]:
        if self._held or not self._buffer:
            return []
        items = list(self._buffer)
        self._buffer.clear()
        return items

    async def events(self) -> AsyncIterator[UserEvent]:
        """Every event of this segment, and a StreamState at each open and each break.

        Protocol for the consumer (L-F, L-G): ``connected=False`` makes the venue STALE;
        ``connected=True`` (OPENED) means buffering has started, so the FULL run may begin; after
        it completes, ``release(stream.epoch)`` read at that OPENED lets the buffered events flow,
        in arrival order, before live ones. Receiving, pinging and the silence clock run in their
        own tasks, so they continue while the consumer is busy with its FULL run. Never ends until
        ``close``; a lost connection is reopened after the next reconnect pause."""
        attempt = 0
        while not self._closed:
            link: FrameLink | None = None
            queue: asyncio.Queue[_Queued] = asyncio.Queue()
            tasks: list[asyncio.Task[None]] = []
            cause = StreamStateCause.DISCONNECTED
            try:
                async with asyncio.timeout(OPEN_TIMEOUT_S):
                    link = await self._opener.open(
                        deadline_ns=self._clock.monotonic_ns() + int(OPEN_TIMEOUT_S * _NS_PER_S)
                    )
                    await _attach(link)
                attempt = 0
                self._new_epoch()
                self._queue = queue
                self._last_in = asyncio.get_running_loop().time()
                tasks = [
                    asyncio.create_task(self._read(link, queue)),
                    asyncio.create_task(self._keep(link, queue)),
                ]
                yield self._state(connected=True, cause=StreamStateCause.OPENED)
                async for event in self._serve(queue):
                    yield event
            except _Ended as ended:
                cause = ended.cause
            except (LinkFailureError, VerbRefusedError, OSError, EOFError, TimeoutError):
                cause = StreamStateCause.DISCONNECTED
            finally:
                self._queue = None
                for task in tasks:
                    task.cancel()
                if link is not None:
                    await link.close()
            if self.closed:
                return
            self._counts["gaps"] += 1
            self._held = True
            yield self._state(connected=False, cause=cause)
            await self._sleep(self._pauses[min(attempt, len(self._pauses) - 1)])
            attempt += 1

    async def _read(self, link: FrameLink, queue: asyncio.Queue[_Queued]) -> None:
        """One task owns the receive side, so no timeout ever cuts a frame in half. Every item
        is liveness; a backlog over ``BUFFER_CAP`` becomes one gap (as the relay's own queue)."""
        loop = asyncio.get_running_loop()
        try:
            while True:
                got = decode_stream_item(await link.receive(), VenueId.BINANCE)
                self._last_in = loop.time()
                if queue.qsize() >= BUFFER_CAP:
                    while not queue.empty():
                        queue.get_nowait()
                    got = StreamItem(StreamItemKind.GAP)
                queue.put_nowait(got)
        except asyncio.CancelledError:
            raise
        except BaseException:  # noqa: BLE001 - the serving loop ends the connection
            queue.put_nowait(_Ended(StreamStateCause.DISCONNECTED))

    async def _keep(self, link: FrameLink, queue: asyncio.Queue[_Queued]) -> None:
        """Ping core's own subscription every ``ping_s``; nothing at all for ``silence_s``
        (no frame, ping, pong or gap) ends the connection."""
        loop = asyncio.get_running_loop()
        next_ping = loop.time() + self._ping_s
        try:
            while True:
                now = loop.time()
                if now - self._last_in >= self._silence_s:
                    queue.put_nowait(_Ended(StreamStateCause.SILENCE))
                    return
                if now >= next_ping:
                    await link.send(attach_body(VenueId.BINANCE))
                    next_ping = now + self._ping_s
                await asyncio.sleep(max(0.0, min(next_ping, self._last_in + self._silence_s) - now))
        except asyncio.CancelledError:
            raise
        except BaseException:  # noqa: BLE001 - the serving loop ends the connection
            queue.put_nowait(_Ended(StreamStateCause.DISCONNECTED))

    def _inline_gap(self) -> tuple[StreamState, StreamState]:
        """A relay GAP (sbox's session ended, the key expired or rotated) or a frame that cannot
        be used: the subscription stays, the venue goes STALE and a new epoch buffers."""
        self._counts["gaps"] += 1
        lost = self._state(connected=False, cause=StreamStateCause.DISCONNECTED)
        self._new_epoch()
        return lost, self._state(connected=True, cause=StreamStateCause.OPENED)

    async def _serve(self, queue: asyncio.Queue[_Queued]) -> AsyncIterator[UserEvent]:
        while not self._closed:
            for event in self._drain():
                yield event
            got = await queue.get()
            if isinstance(got, _Ended):
                raise got
            if not isinstance(got, StreamItem):
                continue  # _WAKE: drain the released buffer at the top
            for event in self._on_item(got):
                yield event

    def _on_item(self, item: StreamItem) -> tuple[UserEvent, ...]:
        """What one relay item delivers now (buffered events are delivered by ``_drain``)."""
        if item.kind is StreamItemKind.GAP:
            return self._inline_gap()
        if item.kind is not StreamItemKind.FRAME or item.text is None:
            return ()  # PING, PONG: liveness only
        usable, event = self._frame(item.text)
        if not usable or (event is not None and self._held and len(self._buffer) >= BUFFER_CAP):
            return self._inline_gap()
        if event is None:
            return ()
        if self._held:
            self._buffer.append(event)
            return ()
        return (event,)

    def _frame(self, text: str) -> tuple[bool, UserEvent | None]:
        """(usable, event): an unusable frame is a gap, never a guess."""
        self._counts["frames"] += 1
        if self._duplicate(text):
            self._counts["duplicates"] += 1
            return True, None
        decoded = decode_user_frame(
            text,
            scope=self._scope,
            attribution=self._attribution,
            received_mono_ns=self._clock.monotonic_ns(),
            received_utc_ns=self._clock.now_utc_ns(),
        )
        if decoded.kind is DecodedKind.EVENT:
            return True, decoded.event
        if decoded.kind is DecodedKind.OTHER_SEGMENT:
            self._counts["other_segment"] += 1
            return True, None
        if decoded.kind is DecodedKind.IGNORED:
            self._counts["ignored"] += 1
            return True, None
        self._counts["refused"] += 1
        return False, None
