"""Independent owned-fill accounting; no I/O, Core result or submission authority.

The caller joins the gate journal, proves complete owned inventory and commits
the source identity, returned checkpoint and daily deltas in one Ledger FULL.
The persistent source-ID table handles earlier replay; this bounded checkpoint
remembers only the last event and currently open positions.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from hashlib import sha256
from typing import Final

from trader_safebox.guard.money import GuardInputError, whole
from trader_safebox.wire import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT, Family, Venue

_NS_PER_MS: Final = 1_000_000
_NS_PER_SECOND: Final = 1_000_000_000
_SECONDS_PER_DAY: Final = 86_400
_SOURCE_KEY_PARTS: Final = 3
_RATIO_PARTS: Final = 2
_UTC_DATE: Final = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(?:Z|\+00:00)")


class AllocationHoldError(GuardInputError):
    """The actual inventory or economic source is insufficient or inconsistent."""


AllocationHold = AllocationHoldError


def _label(value: object) -> str:
    if type(value) is not str or not value or "\x00" in value:
        raise AllocationHold("ECONOMIC_ID_REQUIRED")
    return value


def _fraction(value: object, *, positive: bool = False) -> Fraction:
    if type(value) is not Fraction or (positive and value <= 0):
        raise AllocationHold("EXACT_ECONOMIC_FRACTION_REQUIRED")
    return value


def _source_key(value: object) -> tuple[str, str, str]:
    if type(value) is not tuple or len(value) != _SOURCE_KEY_PARTS:
        raise AllocationHold("ECONOMIC_CHECKPOINT_CURSOR_REQUIRED")
    return _label(value[0]), _label(value[1]), _label(value[2])


@dataclass(frozen=True, slots=True, kw_only=True)
class Instrument:
    venue: Venue
    segment: str
    symbol: str
    settle_asset: str
    quantity_multiplier: Fraction
    family: Family

    def __post_init__(self) -> None:
        if type(self.venue) is not Venue:
            raise AllocationHold("ECONOMIC_VENUE_REQUIRED")
        _label(self.segment)
        _label(self.symbol)
        if self.settle_asset not in {"USDT", "USDC"} and not (
            self.venue is Venue.KRAKEN and self.settle_asset == "USD"
        ):
            raise AllocationHold("PERPETUAL_SETTLEMENT_ASSET_UNKNOWN")
        _fraction(self.quantity_multiplier, positive=True)
        if self.family is not Family.CRYPTO_PERPETUAL:
            raise AllocationHold("CRYPTO_PERPETUAL_METADATA_REQUIRED")

    @property
    def key(self) -> tuple[str, str, str]:
        return self.segment, self.symbol, self.settle_asset


@dataclass(frozen=True, slots=True, kw_only=True)
class ClosedFill:
    instrument: Instrument
    stream: str
    source_id: str
    utc_ns: int
    signed_qty: Fraction
    price: Fraction
    fee: Fraction
    usd_price: Fraction
    arming: bool
    gross_realized_pnl: Fraction | None = None
    direct_closed_net: Fraction | None = None
    closed_qty: Fraction | None = None
    position_before: Fraction | None = None
    entry_before: Fraction | None = None
    entry_after: Fraction | None = None
    record_ns: int | None = None

    def __post_init__(self) -> None:
        _event_inputs(self.instrument, self.stream, self.source_id, self.utc_ns, self.usd_price)
        if not _fraction(self.signed_qty):
            raise AllocationHold("NONZERO_FILL_QUANTITY_REQUIRED")
        _fraction(self.price, positive=True)
        _fraction(self.fee)
        if type(self.arming) is not bool:
            raise AllocationHold("ORIGINAL_ARMING_LINEAGE_REQUIRED")
        if self.gross_realized_pnl is not None:
            _fraction(self.gross_realized_pnl)
        if self.direct_closed_net is not None:
            _fraction(self.direct_closed_net)
            if self.gross_realized_pnl is not None or self.closed_qty is None:
                raise AllocationHold("EXACT_CLOSED_NET_ATTRIBUTION_REQUIRED")
        if self.closed_qty is not None and _fraction(self.closed_qty) < 0:
            raise AllocationHold("NONNEGATIVE_CLOSED_QUANTITY_REQUIRED")
        if self.position_before is not None:
            _fraction(self.position_before)
        for entry in (self.entry_before, self.entry_after):
            if entry is not None:
                _fraction(entry, positive=True)
        if self.record_ns is not None:
            whole(self.record_ns, "native record UTC")

    @property
    def source_key(self) -> tuple[str, str, str]:
        return self.instrument.venue.value, self.stream, self.source_id

    @property
    def digest(self) -> str:
        return event_digest(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class Funding:
    instrument: Instrument
    stream: str
    source_id: str
    utc_ns: int
    amount: Fraction
    usd_price: Fraction
    position_before: Fraction | None = None
    entry_before: Fraction | None = None
    record_ns: int | None = None

    def __post_init__(self) -> None:
        _event_inputs(self.instrument, self.stream, self.source_id, self.utc_ns, self.usd_price)
        _fraction(self.amount)
        if self.position_before is not None:
            _fraction(self.position_before)
        if self.entry_before is not None:
            _fraction(self.entry_before, positive=True)
        if self.record_ns is not None:
            whole(self.record_ns, "native record UTC")

    @property
    def source_key(self) -> tuple[str, str, str]:
        return self.instrument.venue.value, self.stream, self.source_id

    @property
    def digest(self) -> str:
        return event_digest(self)


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionSettlement:
    """A proven USDC session cash posting and its actual new position basis."""

    instrument: Instrument
    stream: str
    source_id: str
    utc_ns: int
    position_qty: Fraction
    entry_price: Fraction
    cash_flow: Fraction
    funding: Fraction
    fee: Fraction
    usd_price: Fraction

    def __post_init__(self) -> None:
        _event_inputs(self.instrument, self.stream, self.source_id, self.utc_ns, self.usd_price)
        if self.instrument.venue is not Venue.BYBIT or self.instrument.settle_asset != "USDC":
            raise AllocationHold("BYBIT_USDC_SESSION_REQUIRED")
        if not _fraction(self.position_qty):
            raise AllocationHold("OPEN_SESSION_POSITION_REQUIRED")
        _fraction(self.entry_price, positive=True)
        for value in (self.cash_flow, self.funding, self.fee):
            _fraction(value)

    @property
    def source_key(self) -> tuple[str, str, str]:
        return self.instrument.venue.value, self.stream, self.source_id

    @property
    def digest(self) -> str:
        return event_digest(self)


def _event_inputs(
    instrument: Instrument, stream: str, source_id: str, utc: int, usd: Fraction
) -> None:
    if type(instrument) is not Instrument:
        raise AllocationHold("EXACT_INSTRUMENT_METADATA_REQUIRED")
    _label(stream)
    _label(source_id)
    whole(utc, "original event UTC")
    _fraction(usd, positive=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class PositionCarry:
    instrument: Instrument
    signed_qty: Fraction
    entry_price: Fraction
    open_cost: Fraction
    arming: bool

    def __post_init__(self) -> None:
        if type(self.instrument) is not Instrument or not _fraction(self.signed_qty):
            raise AllocationHold("OWNED_OPEN_POSITION_REQUIRED")
        _fraction(self.entry_price, positive=True)
        _fraction(self.open_cost)
        if type(self.arming) is not bool:
            raise AllocationHold("ORIGINAL_ARMING_LINEAGE_REQUIRED")


@dataclass(frozen=True, slots=True, kw_only=True)
class AllocatorState:
    venue: Venue
    revision: int = 0
    inventory_complete: bool = False
    positions: tuple[PositionCarry, ...] = ()
    last_source_key: tuple[str, str, str] | None = None
    last_digest: str | None = None
    last_utc_ns: int | None = None

    def __post_init__(self) -> None:
        if type(self.venue) is not Venue or type(self.inventory_complete) is not bool:
            raise AllocationHold("ECONOMIC_CHECKPOINT_SCOPE_REQUIRED")
        whole(self.revision, "economic revision")
        if type(self.positions) is not tuple or any(
            type(row) is not PositionCarry or row.instrument.venue is not self.venue
            for row in self.positions
        ):
            raise AllocationHold("ECONOMIC_CHECKPOINT_POSITIONS_REQUIRED")
        if len({row.instrument.key for row in self.positions}) != len(self.positions):
            raise AllocationHold("ECONOMIC_CHECKPOINT_POSITION_REPEATED")
        if self.revision == 0:
            if any(
                value is not None
                for value in (self.last_source_key, self.last_digest, self.last_utc_ns)
            ):
                raise AllocationHold("ECONOMIC_GENESIS_CURSOR_CHANGED")
        elif (
            _source_key(self.last_source_key)[0] != self.venue.value
            or type(self.last_digest) is not str
            or re.fullmatch(r"[0-9a-f]{64}", self.last_digest) is None
            or self.last_utc_ns is None
        ):
            raise AllocationHold("ECONOMIC_CHECKPOINT_CURSOR_REQUIRED")
        if self.last_utc_ns is not None:
            whole(self.last_utc_ns, "economic cursor UTC")


@dataclass(frozen=True, slots=True, kw_only=True)
class CloseResult:
    row_id: str
    closed_ns: int
    net_usd: Fraction
    fast_cash_usd: Fraction | None
    arming: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class FastCost:
    row_id: str
    at_ns: int
    net_usd: Fraction


@dataclass(frozen=True, slots=True, kw_only=True)
class Allocation:
    state: AllocatorState
    closes: tuple[CloseResult, ...] = ()
    fast_costs: tuple[FastCost, ...] = ()


def _position(state: AllocatorState, instrument: Instrument) -> PositionCarry | None:
    row = next((row for row in state.positions if row.instrument.key == instrument.key), None)
    if row is not None and row.instrument != instrument:
        raise AllocationHold("OPEN_POSITION_METADATA_CHANGED")
    return row


def _admit(state: AllocatorState, event: ClosedFill | Funding | SessionSettlement) -> bool:
    if type(state) is not AllocatorState or state.venue is not event.instrument.venue:
        raise AllocationHold("ECONOMIC_EVENT_SCOPE_CHANGED")
    if not state.inventory_complete:
        raise AllocationHold("OWNED_ECONOMIC_INVENTORY_UNKNOWN")
    if state.last_source_key == event.source_key:
        if state.last_digest != event.digest:
            raise AllocationHold("ECONOMIC_SOURCE_ID_CONFLICT")
        return False
    if state.last_utc_ns is not None and _record_time(event) < state.last_utc_ns:
        raise AllocationHold("ECONOMIC_EVENT_ORDER_UNKNOWN")
    return True


def _record_time(event: ClosedFill | Funding | SessionSettlement) -> int:
    if isinstance(event, (ClosedFill, Funding)) and event.record_ns is not None:
        return event.record_ns
    return event.utc_ns


def _next(
    state: AllocatorState,
    event: ClosedFill | Funding | SessionSettlement,
    position: PositionCarry | None,
) -> AllocatorState:
    rows = [row for row in state.positions if row.instrument.key != event.instrument.key]
    if position is not None:
        rows.append(position)
    return replace(
        state,
        revision=state.revision + 1,
        positions=tuple(sorted(rows, key=lambda row: row.instrument.key)),
        last_source_key=event.source_key,
        last_digest=event.digest,
        last_utc_ns=_record_time(event),
    )


def _close(
    fill: ClosedFill, prior: PositionCarry, quantity: Fraction
) -> tuple[CloseResult, Fraction]:
    own_cost = prior.open_cost * quantity / abs(prior.signed_qty)
    close_fee = fill.fee * quantity / abs(fill.signed_qty)
    gross = fill.gross_realized_pnl
    if gross is None:
        gross = (fill.price - prior.entry_price) * quantity * (1 if prior.signed_qty > 0 else -1)
    net = fill.direct_closed_net
    if net is None:
        net = gross + own_cost + close_fee
    fast = (net - own_cost) * fill.usd_price if prior.arming else None
    identity = ":".join(fill.source_key)
    return CloseResult(
        row_id=identity + ":CLOSE",
        closed_ns=fill.utc_ns,
        net_usd=net * fill.usd_price,
        fast_cash_usd=fast,
        arming=prior.arming,
    ), prior.open_cost - own_cost


def apply_fill(state: AllocatorState, fill: ClosedFill) -> Allocation:
    """Apply one journal-owned native fill; a partial exit realizes only its own share."""
    if type(fill) is not ClosedFill:
        raise AllocationHold("NATIVE_CLOSED_FILL_REQUIRED")
    if not _admit(state, fill):
        return Allocation(state=state)
    prior = _position(state, fill.instrument)
    old_qty = Fraction(0) if prior is None else prior.signed_qty
    if fill.position_before is not None and fill.position_before != old_qty:
        raise AllocationHold("OWNED_POSITION_PREFIX_MISMATCH")
    if fill.entry_before is not None and (prior is None or fill.entry_before != prior.entry_price):
        raise AllocationHold("OWNED_ENTRY_BASIS_PREFIX_MISMATCH")
    reducing = bool(old_qty and (old_qty > 0) != (fill.signed_qty > 0))
    closed = min(abs(old_qty), abs(fill.signed_qty)) if reducing else Fraction(0)
    if fill.closed_qty is not None and fill.closed_qty != closed:
        raise AllocationHold("OWNED_CLOSED_QUANTITY_MISMATCH")
    if not closed and (
        fill.direct_closed_net is not None or fill.gross_realized_pnl not in {None, Fraction(0)}
    ):
        raise AllocationHold("OPEN_FILL_CANNOT_REALIZE_PNL")
    if prior is not None and not reducing and prior.arming != fill.arming:
        raise AllocationHold("MIXED_ARMING_POSITION_LINEAGE_UNKNOWN")
    closes: tuple[CloseResult, ...] = ()
    carry = Fraction(0) if prior is None else prior.open_cost
    if closed and prior is not None:
        result, carry = _close(fill, prior, closed)
        closes = (result,)
    opened = abs(fill.signed_qty) - closed
    opening_fee = fill.fee * opened / abs(fill.signed_qty)
    new_qty = old_qty + fill.signed_qty
    position = _after_fill(fill, prior, new_qty, carry + opening_fee, reducing=reducing)
    fast_costs: tuple[FastCost, ...] = ()
    if opened and fill.arming:
        fast_costs = (
            FastCost(
                row_id=":".join(fill.source_key) + ":OPEN_FEE",
                at_ns=fill.utc_ns,
                net_usd=opening_fee * fill.usd_price,
            ),
        )
    return Allocation(state=_next(state, fill, position), closes=closes, fast_costs=fast_costs)


def _after_fill(
    fill: ClosedFill,
    prior: PositionCarry | None,
    quantity: Fraction,
    carry: Fraction,
    *,
    reducing: bool,
) -> PositionCarry | None:
    if not quantity:
        return None
    if prior is None or (quantity > 0) != (prior.signed_qty > 0):
        entry, arming = fill.price, fill.arming
    elif reducing:
        entry, arming = prior.entry_price, prior.arming
    else:
        entry = (
            prior.entry_price * abs(prior.signed_qty) + fill.price * abs(fill.signed_qty)
        ) / abs(quantity)
        arming = prior.arming
    if fill.entry_after is not None:
        entry = fill.entry_after
    return PositionCarry(
        instrument=fill.instrument,
        signed_qty=quantity,
        entry_price=entry,
        open_cost=carry,
        arming=arming,
    )


def apply_funding(state: AllocatorState, funding: Funding) -> Allocation:
    """Carry native funding for daily realization; FAST books its cash effect now."""
    if type(funding) is not Funding:
        raise AllocationHold("NATIVE_FUNDING_REQUIRED")
    if not _admit(state, funding):
        return Allocation(state=state)
    prior = _position(state, funding.instrument)
    if funding.position_before is not None and funding.position_before != (
        Fraction(0) if prior is None else prior.signed_qty
    ):
        raise AllocationHold("OWNED_POSITION_PREFIX_MISMATCH")
    if funding.entry_before is not None and (
        prior is None or funding.entry_before != prior.entry_price
    ):
        raise AllocationHold("OWNED_ENTRY_BASIS_PREFIX_MISMATCH")
    if prior is None and funding.amount:
        raise AllocationHold("FUNDING_WITHOUT_OWNED_POSITION")
    position = None if prior is None else replace(prior, open_cost=prior.open_cost + funding.amount)
    costs: tuple[FastCost, ...] = ()
    if prior is not None and prior.arming:
        costs = (
            FastCost(
                row_id=":".join(funding.source_key) + ":FUNDING",
                at_ns=funding.utc_ns,
                net_usd=funding.amount * funding.usd_price,
            ),
        )
    return Allocation(state=_next(state, funding, position), fast_costs=costs)


def apply_settlement(state: AllocatorState, settlement: SessionSettlement) -> Allocation:
    """Defer open session PnL for daily closes and retain the proven reset entry."""
    if type(settlement) is not SessionSettlement:
        raise AllocationHold("NATIVE_SESSION_SETTLEMENT_REQUIRED")
    if not _admit(state, settlement):
        return Allocation(state=state)
    prior = _position(state, settlement.instrument)
    if prior is None or prior.signed_qty != settlement.position_qty:
        raise AllocationHold("SESSION_POSITION_PREFIX_MISMATCH")
    cash = settlement.cash_flow + settlement.funding + settlement.fee
    position = replace(prior, entry_price=settlement.entry_price, open_cost=prior.open_cost + cash)
    costs: tuple[FastCost, ...] = ()
    if prior.arming:
        costs = (
            FastCost(
                row_id=":".join(settlement.source_key) + ":SESSION",
                at_ns=settlement.utc_ns,
                net_usd=cash * settlement.usd_price,
            ),
        )
    return Allocation(state=_next(state, settlement, position), fast_costs=costs)


def _ratio(value: Fraction) -> list[int]:
    return [value.numerator, value.denominator]


def _instrument_data(value: Instrument) -> dict[str, object]:
    return {
        "venue": value.venue.value,
        "segment": value.segment,
        "symbol": value.symbol,
        "settle_asset": value.settle_asset,
        "quantity_multiplier": _ratio(value.quantity_multiplier),
        "family": value.family.value,
    }


def event_digest(event: ClosedFill | Funding | SessionSettlement) -> str:
    """Canonical economic identity; caller persists it with the original source ID."""
    body: dict[str, object] = {
        "instrument": _instrument_data(event.instrument),
        "stream": event.stream,
        "source_id": event.source_id,
        "utc_ns": event.utc_ns,
        "usd_price": _ratio(event.usd_price),
    }
    if type(event) is Funding:
        body.update(kind="FUNDING", amount=_ratio(event.amount))
    elif type(event) is SessionSettlement:
        body.update(
            kind="SESSION",
            position_qty=_ratio(event.position_qty),
            entry_price=_ratio(event.entry_price),
            cash_flow=_ratio(event.cash_flow),
            funding=_ratio(event.funding),
            fee=_ratio(event.fee),
        )
    elif isinstance(event, ClosedFill):
        body.update(
            kind="FILL",
            signed_qty=_ratio(event.signed_qty),
            price=_ratio(event.price),
            fee=_ratio(event.fee),
            arming=event.arming,
            gross_realized_pnl=None
            if event.gross_realized_pnl is None
            else _ratio(event.gross_realized_pnl),
            direct_closed_net=None
            if event.direct_closed_net is None
            else _ratio(event.direct_closed_net),
            closed_qty=None if event.closed_qty is None else _ratio(event.closed_qty),
            position_before=None
            if event.position_before is None
            else _ratio(event.position_before),
        )
    else:
        raise AllocationHold("NATIVE_ECONOMIC_EVENT_REQUIRED")
    if isinstance(event, (ClosedFill, Funding)):
        # Preserve old event fingerprints when none of the newly served facts exists.
        for name in ("entry_before", "record_ns"):
            fact = getattr(event, name)
            if fact is not None:
                body[name] = _ratio(fact) if isinstance(fact, Fraction) else fact
        if isinstance(event, ClosedFill) and event.entry_after is not None:
            body["entry_after"] = _ratio(event.entry_after)
        if isinstance(event, Funding) and event.position_before is not None:
            body["position_before"] = _ratio(event.position_before)
    return sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()


def encode_state(state: AllocatorState) -> dict[str, object]:
    return {
        "version": 1,
        "venue": state.venue.value,
        "revision": state.revision,
        "inventory_complete": state.inventory_complete,
        "last_source_key": None if state.last_source_key is None else list(state.last_source_key),
        "last_digest": state.last_digest,
        "last_utc_ns": state.last_utc_ns,
        "positions": [
            {
                "instrument": _instrument_data(row.instrument),
                "signed_qty": _ratio(row.signed_qty),
                "entry_price": _ratio(row.entry_price),
                "open_cost": _ratio(row.open_cost),
                "arming": row.arming,
            }
            for row in state.positions
        ],
    }


def _object(value: object, keys: set[str]) -> Mapping[str, object]:
    if not isinstance(value, Mapping) or set(value) != keys:
        raise AllocationHold("ECONOMIC_CHECKPOINT_FIELDS_CHANGED")
    return value


def _read_ratio(value: object) -> Fraction:
    if (
        type(value) is not list
        or len(value) != _RATIO_PARTS
        or any(type(item) is not int for item in value)
        or value[1] <= 0
    ):
        raise AllocationHold("ECONOMIC_CHECKPOINT_RATIO_CHANGED")
    result = Fraction(value[0], value[1])
    if _ratio(result) != value:
        raise AllocationHold("ECONOMIC_CHECKPOINT_RATIO_NOT_CANONICAL")
    return result


def _read_instrument(value: object) -> Instrument:
    row = _object(
        value, {"venue", "segment", "symbol", "settle_asset", "quantity_multiplier", "family"}
    )
    return Instrument(
        venue=Venue(_label(row["venue"])),
        segment=_label(row["segment"]),
        symbol=_label(row["symbol"]),
        settle_asset=_label(row["settle_asset"]),
        quantity_multiplier=_read_ratio(row["quantity_multiplier"]),
        family=Family(_label(row["family"])),
    )


def decode_state(value: object) -> AllocatorState:
    row = _object(
        value,
        {
            "version",
            "venue",
            "revision",
            "inventory_complete",
            "last_source_key",
            "last_digest",
            "last_utc_ns",
            "positions",
        },
    )
    if type(row["version"]) is not int or row["version"] != 1 or type(row["positions"]) is not list:
        raise AllocationHold("ECONOMIC_CHECKPOINT_VERSION_CHANGED")
    positions = []
    for item in row["positions"]:
        position = _object(item, {"instrument", "signed_qty", "entry_price", "open_cost", "arming"})
        arming = position["arming"]
        if type(arming) is not bool:
            raise AllocationHold("ORIGINAL_ARMING_LINEAGE_REQUIRED")
        positions.append(
            PositionCarry(
                instrument=_read_instrument(position["instrument"]),
                signed_qty=_read_ratio(position["signed_qty"]),
                entry_price=_read_ratio(position["entry_price"]),
                open_cost=_read_ratio(position["open_cost"]),
                arming=arming,
            )
        )
    source = row["last_source_key"]
    if source is not None and (
        type(source) is not list
        or len(source) != _SOURCE_KEY_PARTS
        or any(type(item) is not str for item in source)
    ):
        raise AllocationHold("ECONOMIC_CHECKPOINT_CURSOR_REQUIRED")
    complete, revision, digest, utc = (
        row["inventory_complete"],
        row["revision"],
        row["last_digest"],
        row["last_utc_ns"],
    )
    if (
        type(complete) is not bool
        or type(revision) is not int
        or (digest is not None and type(digest) is not str)
        or (utc is not None and type(utc) is not int)
    ):
        raise AllocationHold("ECONOMIC_CHECKPOINT_TYPES_CHANGED")
    state = AllocatorState(
        venue=Venue(_label(row["venue"])),
        revision=revision,
        inventory_complete=complete,
        positions=tuple(positions),
        last_source_key=None if source is None else tuple(source),
        last_digest=digest,
        last_utc_ns=utc,
    )
    if encode_state(state) != value:
        raise AllocationHold("ECONOMIC_CHECKPOINT_NOT_CANONICAL")
    return state


def _number(row: Mapping[str, object], key: str) -> Fraction:
    value = row.get(key)
    if not isinstance(value, (str, int, Decimal)) or isinstance(value, bool):
        raise AllocationHold(f"NATIVE_ECONOMIC_FIELD_REQUIRED:{key}")
    try:
        amount = Decimal(value)
    except (ValueError, InvalidOperation) as error:
        raise AllocationHold(f"NATIVE_ECONOMIC_FIELD_REQUIRED:{key}") from error
    if (
        not amount.is_finite()
        or len(amount.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or (amount and abs(amount.adjusted()) > DECIMAL_MAX_EXPONENT)
    ):
        raise AllocationHold(f"NATIVE_ECONOMIC_BOUND_CHANGED:{key}")
    return Fraction(amount)


def _text(row: Mapping[str, object], key: str) -> str:
    value = row.get(key)
    if type(value) is int and value >= 0:
        return str(value)
    return _label(value)


def _timestamp(value: object) -> int:
    if type(value) is int and value >= 0:
        return value * _NS_PER_MS
    if type(value) is str and value.isascii() and value.isdigit():
        return int(value) * _NS_PER_MS
    match = _UTC_DATE.fullmatch(value) if type(value) is str else None
    if match is None:
        raise AllocationHold("ORIGINAL_ECONOMIC_EVENT_TIME_REQUIRED")
    moment = datetime.fromisoformat(match[1]).replace(tzinfo=UTC)
    delta = moment - datetime(1970, 1, 1, tzinfo=UTC)
    return (delta.days * _SECONDS_PER_DAY + delta.seconds) * _NS_PER_SECOND + int(
        (match[2] or "").ljust(9, "0")
    )


@dataclass(frozen=True, slots=True)
class _FillFields:
    source_id: str
    quantity: str
    price: str
    fee: str
    timestamp: str
    symbol: str
    asset: str
    gross: str | None
    stream: str
    fee_sign: int


_FILL_FIELDS: Final = {
    Venue.BINANCE: _FillFields(
        "id",
        "qty",
        "price",
        "commission",
        "time",
        "symbol",
        "commissionAsset",
        "realizedPnl",
        "BINANCE_USER_TRADES",
        -1,
    ),
    Venue.BYBIT: _FillFields(
        "execId",
        "execQty",
        "execPrice",
        "execFee",
        "execTime",
        "symbol",
        "feeCurrency",
        None,
        "BYBIT_EXECUTIONS",
        -1,
    ),
    Venue.OKX: _FillFields(
        "tradeId",
        "fillSz",
        "fillPx",
        "fee",
        "fillTime",
        "instId",
        "feeCcy",
        "fillPnl",
        "OKX_FILLS",
        1,
    ),
}


def _matching_row(
    venue: Venue,
    instrument: Instrument,
    row: Mapping[str, object],
    symbol: str,
    asset: str,
) -> None:
    if venue is not instrument.venue or _text(row, symbol).upper() != instrument.symbol.upper():
        raise AllocationHold("NATIVE_ECONOMIC_INSTRUMENT_MISMATCH")
    if _text(row, asset).upper() != instrument.settle_asset:
        raise AllocationHold("NATIVE_ECONOMIC_CURRENCY_MISMATCH")


def normalize_fill(
    venue: Venue,
    row: Mapping[str, object],
    *,
    instrument: Instrument,
    usd_price: Fraction,
    arming: bool,
    client_id: str | None = None,
) -> ClosedFill:
    """Normalize an already journal-joined REST fill; no ownership is inferred here.

    Binance userTrades, Bybit execution/list and OKX fills retain native fields.
    Binance and OKX trade IDs are scoped to their native symbol, not the venue.
    Bybit REST has no execPnl; its owned fill basis supplies the gross calculation.
    A cumulative closedPnl record cannot stand in for an execution's UTC result.
    """
    if venue not in _FILL_FIELDS:
        raise AllocationHold("KRAKEN_EXECUTION_AND_LOG_JOIN_REQUIRED")
    fields = _FILL_FIELDS[venue]
    _matching_row(venue, instrument, row, fields.symbol, fields.asset)
    side = _text(row, "side").upper()
    if side not in {"BUY", "SELL"}:
        raise AllocationHold("NATIVE_FILL_SIDE_UNKNOWN")
    if row.get("posSide", "net") != "net" or row.get("positionSide", "BOTH") != "BOTH":
        raise AllocationHold("NATIVE_ONE_WAY_POSITION_REQUIRED")
    if venue is Venue.BYBIT and row.get("execType") != "Trade":
        raise AllocationHold("NATIVE_BYBIT_EXECUTION_KIND_UNKNOWN")
    if venue is Venue.BYBIT and row.get("extraFees") not in (None, "", []):
        raise AllocationHold("NATIVE_ADDITIONAL_FEE_ALLOCATION_REQUIRED")
    native_client = row.get("orderLinkId") if venue is Venue.BYBIT else row.get("clOrdId")
    if client_id is not None and native_client not in (None, "", client_id):
        raise AllocationHold("NATIVE_FILL_CLIENT_JOIN_MISMATCH")
    quantity = _number(row, fields.quantity) * instrument.quantity_multiplier
    if quantity <= 0:
        raise AllocationHold("POSITIVE_NATIVE_FILL_REQUIRED")
    closed_qty = None
    if venue is Venue.BYBIT and row.get("closedSize") not in (None, ""):
        closed_qty = _number(row, "closedSize") * instrument.quantity_multiplier
    return ClosedFill(
        instrument=instrument,
        stream=(
            fields.stream + ":" + _text(row, fields.symbol).upper()
            if venue in {Venue.BINANCE, Venue.OKX}
            else fields.stream
        ),
        source_id=_text(row, fields.source_id),
        utc_ns=_timestamp(row.get(fields.timestamp)),
        signed_qty=quantity if side == "BUY" else -quantity,
        price=_number(row, fields.price),
        fee=_number(row, fields.fee) * fields.fee_sign,
        usd_price=usd_price,
        arming=arming,
        gross_realized_pnl=None if fields.gross is None else _number(row, fields.gross),
        closed_qty=closed_qty,
    )


def normalize_kraken_fill(
    balance_row: Mapping[str, object],
    position_row: Mapping[str, object],
    *,
    instrument: Instrument,
    usd_price: Fraction,
    arming: bool,
    client_id: str,
) -> ClosedFill:
    """Native account-log cash plus position, joined to an exact owned execution.

    https://docs-legacy.kraken.com/api/docs/futures-api/websocket/account_log/
    Balance change includes costs; realized_pnl itself is the gross exit result.
    Funding realized by this reduction belongs to this exit, not another funding event.
    """
    _label(client_id)  # the shell must have proved this exact client in the gate journal
    if instrument.venue is not Venue.KRAKEN:
        raise AllocationHold("KRAKEN_LOG_SCOPE_REQUIRED")
    execution = _text(balance_row, "execution")
    if execution != _text(position_row, "execution"):
        raise AllocationHold("KRAKEN_ECONOMIC_EXECUTION_JOIN_MISMATCH")
    _matching_row(Venue.KRAKEN, instrument, position_row, "asset", "collateral")
    if _text(balance_row, "asset").upper() != instrument.settle_asset:
        raise AllocationHold("NATIVE_ECONOMIC_CURRENCY_MISMATCH")
    utc = _timestamp(balance_row.get("date"))
    if utc != _timestamp(position_row.get("date")):
        raise AllocationHold("KRAKEN_ECONOMIC_EVENT_TIME_JOIN_MISMATCH")
    before = _number(position_row, "old_balance") * instrument.quantity_multiplier
    after = _number(position_row, "new_balance") * instrument.quantity_multiplier
    fee = -_number(balance_row, "fee")
    if balance_row.get("liquidation_fee") is not None:
        fee -= _number(balance_row, "liquidation_fee")
    if balance_row.get("conversion_spread_percentage") is not None and _number(
        balance_row, "conversion_spread_percentage"
    ):
        raise AllocationHold("KRAKEN_CONVERSION_CASH_JOIN_REQUIRED")
    gross = _number(balance_row, "realized_pnl") + _number(balance_row, "realized_funding")
    _cash_change(balance_row, "old_balance", "new_balance", gross + fee)
    return ClosedFill(
        instrument=instrument,
        stream="KRAKEN_ACCOUNT_LOG_TRADE",
        source_id=_text(balance_row, "id"),
        utc_ns=utc,
        signed_qty=after - before,
        price=_number(position_row, "trade_price"),
        fee=fee,
        usd_price=usd_price,
        arming=arming,
        gross_realized_pnl=gross,
        position_before=before,
    )


def normalize_funding(
    venue: Venue,
    row: Mapping[str, object],
    *,
    instrument: Instrument,
    usd_price: Fraction,
) -> Funding:
    """Normalize actual posted funding, excluding transfers and open USDC settlement PnL.

    Binance tranId is unique per user/incomeType; this stream admits only FUNDING_FEE.
    Bybit transaction-log id and OKX billId are native account-wide unique identifiers.
    """
    if venue is Venue.BINANCE:
        _matching_row(venue, instrument, row, "symbol", "asset")
        if row.get("incomeType") != "FUNDING_FEE":
            raise AllocationHold("NATIVE_FUNDING_KIND_UNKNOWN")
        identity, utc, amount, stream = "tranId", "time", "income", "BINANCE_FUNDING"
    elif venue is Venue.BYBIT:
        _matching_row(venue, instrument, row, "symbol", "currency")
        if row.get("type") != "SETTLEMENT" or row.get("category") != "linear":
            raise AllocationHold("NATIVE_FUNDING_KIND_UNKNOWN")
        if _number(row, "cashFlow") or _number(row, "fee"):
            raise AllocationHold("BYBIT_SESSION_SETTLEMENT_BASIS_REQUIRED")
        _bybit_change(row)
        identity, utc, amount, stream = "id", "transactionTime", "funding", "BYBIT_FUNDING"
    elif venue is Venue.OKX:
        _matching_row(venue, instrument, row, "instId", "ccy")
        if str(row.get("subType")) not in {"173", "174"}:
            raise AllocationHold("NATIVE_FUNDING_KIND_UNKNOWN")
        identity, utc, amount, stream = "billId", "ts", "pnl", "OKX_FUNDING"
    elif venue is Venue.KRAKEN:
        raise AllocationHold("KRAKEN_FUNDING_POSITION_JOIN_REQUIRED")
    else:
        raise AllocationHold("NATIVE_FUNDING_VENUE_UNKNOWN")
    return Funding(
        instrument=instrument,
        stream=stream,
        source_id=_text(row, identity),
        utc_ns=_timestamp(row.get(utc)),
        amount=_number(row, amount),
        usd_price=usd_price,
    )


def normalize_bybit_settlement(
    row: Mapping[str, object],
    *,
    instrument: Instrument,
    usd_price: Fraction,
    position_qty: Fraction,
    entry_price: Fraction,
    basis_utc_ns: int,
) -> SessionSettlement:
    """Join actual SETTLEMENT cash with its independently observed reset position basis.

    https://bybit-exchange.github.io/docs/v5/account/transaction-log
    cashFlow excludes funding and fees; native funding is positive for receipts.
    No last mark, requested order price or fabricated flat position supplies the basis.
    """
    _matching_row(Venue.BYBIT, instrument, row, "symbol", "currency")
    utc = _timestamp(row.get("transactionTime"))
    if row.get("type") != "SETTLEMENT" or row.get("category") != "linear":
        raise AllocationHold("NATIVE_SESSION_SETTLEMENT_KIND_UNKNOWN")
    if type(basis_utc_ns) is not int or basis_utc_ns != utc:
        raise AllocationHold("SESSION_RESET_BASIS_JOIN_REQUIRED")
    if _number(row, "size") * instrument.quantity_multiplier != position_qty:
        raise AllocationHold("SESSION_POSITION_PREFIX_MISMATCH")
    _bybit_change(row)
    return SessionSettlement(
        instrument=instrument,
        stream="BYBIT_FUNDING",
        source_id=_text(row, "id"),
        utc_ns=utc,
        position_qty=position_qty,
        entry_price=entry_price,
        cash_flow=_number(row, "cashFlow"),
        funding=_number(row, "funding"),
        fee=-_number(row, "fee"),
        usd_price=usd_price,
    )


def normalize_kraken_funding(
    balance_row: Mapping[str, object],
    position_row: Mapping[str, object],
    *,
    instrument: Instrument,
    usd_price: Fraction,
) -> Funding:
    """Require original per-position booking linkage; wallet totals are insufficient."""
    _matching_row(Venue.KRAKEN, instrument, position_row, "asset", "collateral")
    if _text(balance_row, "asset").upper() != instrument.settle_asset:
        raise AllocationHold("NATIVE_ECONOMIC_CURRENCY_MISMATCH")
    utc = _timestamp(balance_row.get("date"))
    if (
        balance_row.get("info") != "funding rate change"
        or _text(balance_row, "booking_uid") != _text(position_row, "booking_uid")
        or utc != _timestamp(position_row.get("date"))
    ):
        raise AllocationHold("KRAKEN_FUNDING_POSITION_JOIN_REQUIRED")
    amount = _number(balance_row, "realized_funding")
    _cash_change(balance_row, "old_balance", "new_balance", amount)
    return Funding(
        instrument=instrument,
        stream="KRAKEN_FUNDING",
        source_id=_text(balance_row, "id"),
        utc_ns=utc,
        amount=amount,
        usd_price=usd_price,
    )


def _cash_change(row: Mapping[str, object], old: str, new: str, expected: Fraction) -> None:
    if _number(row, new) - _number(row, old) != expected:
        raise AllocationHold("NATIVE_CASH_COMPONENTS_MISMATCH")


def _bybit_change(row: Mapping[str, object]) -> None:
    expected = _number(row, "cashFlow") + _number(row, "funding") - _number(row, "fee")
    if _number(row, "change") != expected:
        raise AllocationHold("NATIVE_CASH_COMPONENTS_MISMATCH")


def _kraken_entry(row: Mapping[str, object], position: Fraction, field: str) -> Fraction | None:
    if not position:
        return None  # a flat native position has no entry basis to preserve
    entry = _number(row, field)
    if entry <= 0:
        raise AllocationHold("KRAKEN_POSITION_ENTRY_BASIS_REQUIRED")
    return entry


def _kraken_position_fee(row: Mapping[str, object], instrument: Instrument) -> Fraction:
    fee = _number(row, "fee")
    currency = row.get("feeCurrency")
    if currency != instrument.settle_asset and not (currency == "" and fee == 0):
        raise AllocationHold("NATIVE_ECONOMIC_CURRENCY_MISMATCH")
    return -fee


def _kraken_position_funding(
    row: Mapping[str, object],
    source_id: str,
    instrument: Instrument,
    usd_price: Fraction,
    record_ns: int,
) -> Funding:
    before = _number(row, "oldPosition") * instrument.quantity_multiplier
    return Funding(
        instrument=instrument,
        stream="KRAKEN_POSITION_FUNDING",
        source_id=source_id,
        utc_ns=_timestamp(row.get("fundingRealizationTime")),
        amount=_number(row, "realizedFunding"),
        usd_price=usd_price,
        position_before=before,
        entry_before=_kraken_entry(row, before, "oldAverageEntryPrice"),
        record_ns=record_ns,
    )


def _kraken_position_fill(
    row: Mapping[str, object],
    source_id: str,
    instrument: Instrument,
    usd_price: Fraction,
    record_ns: int,
    *,
    arming: bool,
) -> ClosedFill:
    before = _number(row, "oldPosition") * instrument.quantity_multiplier
    after = _number(row, "newPosition") * instrument.quantity_multiplier
    delta = after - before
    settlement = row.get("updateReason") == "settlement"
    if settlement:
        if not before or after:
            raise AllocationHold("KRAKEN_PERPETUAL_SETTLEMENT_CLOSE_REQUIRED")
        price, utc = _number(row, "settlementPrice"), _timestamp(row.get("timestamp"))
    else:
        _text(row, "executionUid")  # caller joins this exact execution to its gate-owned order
        size = _number(row, "executionSize") * instrument.quantity_multiplier
        if size <= 0 or size != abs(delta):
            raise AllocationHold("KRAKEN_POSITION_EXECUTION_SIZE_MISMATCH")
        price, utc = _number(row, "executionPrice"), _timestamp(row.get("fillTime"))
    return ClosedFill(
        instrument=instrument,
        stream="KRAKEN_POSITION_SETTLEMENT" if settlement else "KRAKEN_POSITION_TRADE",
        source_id=source_id,
        utc_ns=utc,
        signed_qty=delta,
        price=price,
        fee=_kraken_position_fee(row, instrument),
        usd_price=usd_price,
        arming=arming,
        gross_realized_pnl=_number(row, "realizedPnL"),
        position_before=before,
        entry_before=_kraken_entry(row, before, "oldAverageEntryPrice"),
        entry_after=_kraken_entry(row, after, "newAverageEntryPrice"),
        record_ns=record_ns,
    )


def normalize_kraken_position_event(
    row: Mapping[str, object],
    *,
    source_id: str,
    instrument: Instrument,
    usd_price: Fraction,
    arming: bool,
    client_id: str | None = None,
) -> tuple[Funding | ClosedFill, ...]:
    """Read actual elements[].event.PositionUpdate; source_id is elements[].uid.

    https://docs.kraken.com/api-reference/account-history/get-position-update-events
    https://support.kraken.com/articles/4844359082772-linear-multi-collateral-derivatives-contract-specifications
    Accumulated funding settles for the entire pre-change position when its size changes.
    The caller proves executionUid -> its execution -> the exact gate journal row.
    Funding posted by a position change is carried before allocating the exit;
    the caller commits every returned component and its cash deltas in ONE FULL.
    Event cash UTC and native record ordering remain distinct original facts.
    """
    _label(source_id)
    if instrument.venue is not Venue.KRAKEN or instrument.settle_asset != "USD":
        raise AllocationHold("KRAKEN_NATIVE_USD_POSITION_REQUIRED")
    if _text(row, "tradeable").upper() != instrument.symbol.upper():
        raise AllocationHold("NATIVE_ECONOMIC_INSTRUMENT_MISMATCH")
    record_ns = _timestamp(row.get("timestamp"))
    reason = _text(row, "updateReason")
    if reason == "fundingRealisation":
        before = _number(row, "oldPosition") * instrument.quantity_multiplier
        after = _number(row, "newPosition") * instrument.quantity_multiplier
        if before != after or _number(row, "realizedPnL") or _kraken_position_fee(row, instrument):
            raise AllocationHold("KRAKEN_FUNDING_POSITION_COMPONENTS_MISMATCH")
        if _kraken_entry(row, before, "oldAverageEntryPrice") != _kraken_entry(
            row, after, "newAverageEntryPrice"
        ):
            raise AllocationHold("KRAKEN_FUNDING_ENTRY_BASIS_CHANGED")
        return (_kraken_position_funding(row, source_id, instrument, usd_price, record_ns),)
    if reason not in {"trade", "settlement"}:
        raise AllocationHold("KRAKEN_POSITION_UPDATE_REASON_UNKNOWN")
    if reason == "trade":
        _label(client_id)  # no source-ID prefix substitutes for the parent's journal proof
    result: tuple[Funding | ClosedFill, ...] = ()
    if _number(row, "realizedFunding"):
        result = (_kraken_position_funding(row, source_id, instrument, usd_price, record_ns),)
    return (
        *result,
        _kraken_position_fill(row, source_id, instrument, usd_price, record_ns, arming=arming),
    )
