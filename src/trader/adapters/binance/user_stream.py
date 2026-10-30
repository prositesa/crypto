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

What sbox does (SI5 websock.py, listenkey.py): it creates the key, opens the stream (USD-M on
``/private/ws/<listenKey>``, COIN-M on ``/ws/<listenKey>``, PLAN E9 DOC; pinned in SI5's
test_listenkey), renews the key every keepalive period, never deletes it, withholds the venue's
expiry frame (it carries the key) and ends the session, then opens a new one; the relay tells
core of every such break as a GAP. What core does here:

* connection: core holds ONE stream connection for every venue (``sbox_verbs.StreamHub``,
  PC2-21); this stream is one consumer of its Binance subscription. The hub sends the only
  frames core ever sends on it (``stream.attach {"venue": ...}``, again every ``ping_s`` as the
  ping of each subscription) and judges silence on every message (stream.user.silence_s);
* gap: a GAP, a lost connection or silence emits ``StreamState(connected=False)``, starts a new
  epoch and BUFFERS every later event until the consumer has run its FULL reconciliation and
  calls ``release(epoch)``; the buffer then drains in arrival order before any later event,
  including one that arrived while ``release`` ran. A frame that cannot be decoded or
  attributed is treated as a gap (fail closed: never guessed);
* dedupe: a frame whose exact text was delivered within the last ``DEDUPE_WINDOW`` frames (the
  overlap of two sessions) is dropped; frames are never reordered or filtered by time;
* attribution: sbox relays the USD-M and the COIN-M streams on one venue subscription and does
  not say which session a frame came from, so each frame is attributed to a segment by the
  listing's symbols; a frame of the other segment is that segment's stream's, and one that
  matches neither or both is a gap. A balance-only ACCOUNT_UPDATE names no symbol, and its
  asset does not tell the segment either (a USD-M wallet can hold BNB or BTC as well as the
  COIN-M one), so it is a gap on BOTH streams: each goes STALE and runs FULL (which reads the
  wallet, the income and the transfers), never a guess at one segment's wallet balance.
"""

from collections import deque
from collections.abc import AsyncIterator, Callable, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from hashlib import sha256
from types import MappingProxyType
from typing import Final

from pydantic import ValidationError

from trader.adapters.base.sbox_verbs import (
    HubSignal,
    HubSubscription,
    LinkEnd,
    StreamHub,
    StreamItem,
    StreamItemKind,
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
BALANCE_ONLY: Final = "ACCOUNT_UPDATE:balance_only"
"""The UNATTRIBUTED reason of a balance-only ACCOUNT_UPDATE (a gap on both segments)."""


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
    """Which segment a symbol belongs to, from the listing of both segments.

    No asset is attributed: a wallet asset does not tell the segment (a USD-M wallet holds BNB
    or BTC as collateral or after a transfer as well as the COIN-M one), so a frame that names
    no symbol is never placed on one segment by its asset."""

    symbols: Mapping[str, ContractVenue]

    def __post_init__(self) -> None:
        if any(
            type(name) is not str or type(segment) is not ContractVenue
            for name, segment in self.symbols.items()
        ):
            raise TypeError("attribution maps text to a native listing segment")
        for segment in self.symbols.values():
            require_binance_segment(segment)
        object.__setattr__(self, "symbols", MappingProxyType(dict(self.symbols)))

    @classmethod
    def from_listing(cls, keys: Iterable[InstrumentKey]) -> "Attribution":
        """The listed keys of both segments; a symbol listed on both is attributed to neither."""
        seen: dict[str, set[ContractVenue]] = {}
        for key in keys:
            seen.setdefault(key.symbol, set()).add(key.segment)
        return cls({symbol: found.pop() for symbol, found in seen.items() if len(found) == 1})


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
    """The segment a frame belongs to, or None (a gap). A balance-only ACCOUNT_UPDATE is None
    on purpose: its asset does not tell which segment's wallet moved."""
    symbols = _symbols_of(kind, frame)
    if symbols is not None:
        return decoder.segment_of_symbols(symbols)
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
            if kind == "ACCOUNT_UPDATE" and _symbols_of(kind, frame) is None:
                return Decoded(DecodedKind.UNATTRIBUTED, reason=BALANCE_ONLY)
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


@dataclass(frozen=True, slots=True)
class StreamCounters:
    frames: int
    duplicates: int
    other_segment: int
    ignored: int
    refused: int
    gaps: int


_CAUSES: Final = MappingProxyType(
    {LinkEnd.DISCONNECTED: StreamStateCause.DISCONNECTED, LinkEnd.SILENCE: StreamStateCause.SILENCE}
)


class BinanceUserStream:
    """VenueEvents of one Binance segment, a consumer of the service's one ``StreamHub``
    connection (sbox's stream.attach relay; core holds no key)."""

    def __init__(
        self,
        scope: VenueScope,
        *,
        hub: StreamHub,
        clock: Clock,
        attribution: Attribution,
    ) -> None:
        if type(scope) is not VenueScope:
            raise TypeError("BinanceUserStream needs a native VenueScope")
        require_binance_segment(scope.segment)
        if not isinstance(hub, StreamHub):
            raise TypeError("BinanceUserStream consumes the service's StreamHub")
        self._scope = scope
        self._hub = hub
        self._clock = clock
        self._attribution = attribution
        self._epoch = 0
        self._held = True
        self._buffer: deque[UserEvent] = deque()
        self._seen: deque[bytes] = deque()
        self._seen_set: set[bytes] = set()
        self._closed = False
        self._subscription: HubSubscription | None = None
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
        if self._subscription is not None:
            self._subscription.wake()
        return True

    def close(self) -> None:
        self._closed = True
        if self._subscription is not None:
            self._subscription.wake()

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
        digest = sha256(text.encode("utf-8", "surrogatepass")).digest()
        if digest in self._seen_set:
            return True
        self._seen.append(digest)
        self._seen_set.add(digest)
        if len(self._seen) > DEDUPE_WINDOW:
            self._seen_set.discard(self._seen.popleft())
        return False

    def _drain(self) -> list[UserEvent]:
        """The released buffer, in arrival order (nothing while held)."""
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
        in arrival order, before any later one. The hub receives, pings and judges silence in its
        own tasks, so they continue while the consumer is busy with its FULL run. Never ends until
        ``close``; a lost connection is reopened by the hub after its next reconnect pause."""
        subscription = self._hub.subscribe(VenueId.BINANCE)
        self._subscription = subscription
        self._hub.start()
        try:
            while not self._closed:
                for event in self._drain():
                    yield event
                got = await subscription.get()
                if got is None:
                    continue  # a release or a close: drain at the top, or end
                for event in self._on_item(got):
                    yield event
        finally:
            self._subscription = None
            subscription.close()

    def _on_signal(self, signal: HubSignal) -> tuple[UserEvent, ...]:
        """The connection opened (a new epoch buffers) or was lost (the venue goes STALE)."""
        released = self._drain()
        if signal.opened:
            self._new_epoch()
            return (*released, self._state(connected=True, cause=StreamStateCause.OPENED))
        self._counts["gaps"] += 1
        self._held = True
        cause = _CAUSES.get(signal.end or LinkEnd.DISCONNECTED, StreamStateCause.DISCONNECTED)
        return (*released, self._state(connected=False, cause=cause))

    def _on_item(self, item: StreamItem | HubSignal) -> tuple[UserEvent, ...]:
        """What one hub item delivers now. A released buffer always goes first: an item taken
        from the queue before the wake that ``release`` queued must not overtake it."""
        if isinstance(item, HubSignal):
            return self._on_signal(item)
        if item.kind is StreamItemKind.GAP:
            return self._inline_gap()
        if item.kind is not StreamItemKind.FRAME or item.text is None:
            return ()  # the hub keeps PING, PONG and ATTACHED for itself
        usable, event = self._frame(item.text)
        if not usable or (event is not None and self._held and len(self._buffer) >= BUFFER_CAP):
            return self._inline_gap()
        if event is not None and self._held:
            self._buffer.append(event)
        if event is None or self._held:
            return ()
        return (*self._drain(), event)

    def _inline_gap(self) -> tuple[UserEvent, ...]:
        """A relay GAP (sbox's session ended, the key expired or rotated) or a frame that cannot
        be used: the subscription stays, the venue goes STALE and a new epoch buffers. Events
        released before the gap are delivered first."""
        released = self._drain()
        self._counts["gaps"] += 1
        lost = self._state(connected=False, cause=StreamStateCause.DISCONNECTED)
        self._new_epoch()
        return (*released, lost, self._state(connected=True, cause=StreamStateCause.OPENED))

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
