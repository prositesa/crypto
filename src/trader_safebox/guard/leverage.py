"""L_g(v, symbol), the leverage in force as the guard knows it (SI6).

Owner document: .cache/si-design/PLAN.md section 4.5 ("L_g(v, symbol)", QR-09: the value from the
    NEWEST of (a) the acknowledged response to a leverage write sbox signed (a "no need to change"
    answer counts only together with a read), (b) sbox's own signed read (Binance symbolConfig,
    V32: never positionRisk v3; Bybit position/list; OKX leverage-info or positions; the Kraken
    leverage preferences), at least every 600 s for authorized symbols, (c) its own private stream
    (Binance ACCOUNT_CONFIG_UPDATE ac.l; the Bybit and OKX position pushes); a read or push newer
    than sbox's last write that shows another value wins and is a FOREIGN change; with no value
    L_g is UNKNOWN), G9g (a FOREIGN change on a symbol with a position or pending entry triggers
    an immediate position read), G15 and QR2-03 (every leverage write is SETTING and flat-only;
    the flat decision is rules._g15_flat on the view this book feeds) and task SI6.
Filled in: task SI6 of the SAFE BOX plan.

A FOREIGN change is never categorical: the rules answer LEVERAGE_CHANGED (race) until core cites
the new value. Pure: time is an input.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_safebox.codes import GuardCode
from trader_safebox.guard.rules import LeverageInForce, LeverageSource
from trader_safebox.wire import Venue

READ_EVERY_NS: Final = 600 * 1_000_000_000
"""L_g's own read: at least every 600 s for authorized symbols."""


class Origin(StrEnum):
    """Where one observation of L_g came from."""

    WRITE = "WRITE"
    READ = "READ"
    PUSH = "PUSH"


@dataclass(frozen=True, slots=True, kw_only=True)
class LeverageEvent:
    """What a FOREIGN change asks of sbox: the GUARD code it publishes and the position read."""

    venue: Venue
    symbol: str
    value: int
    code: GuardCode
    read_positions: bool


@dataclass(slots=True)
class _Slot:
    value: int | None = None
    source: LeverageSource = LeverageSource.SBOX_READ
    at_ns: int = -1
    written: int | None = None
    written_at_ns: int = -1
    no_change: int | None = None
    read_at_ns: int | None = None


class LeverageBook:
    """L_g of every (venue, symbol); UNKNOWN until sbox's own read, write or push lands."""

    def __init__(self) -> None:
        self._slots: dict[tuple[Venue, str], _Slot] = {}

    def _slot(self, venue: Venue, symbol: str) -> _Slot:
        return self._slots.setdefault((venue, symbol), _Slot())

    def in_force(self, venue: Venue, symbol: str) -> LeverageInForce:
        slot = self._slots.get((venue, symbol))
        if slot is None:
            return LeverageInForce(value=None, source=LeverageSource.SBOX_READ)
        return LeverageInForce(value=slot.value, source=slot.source)

    def write_acked(
        self, venue: Venue, symbol: str, value: int, at_ns: int, *, no_change: bool = False
    ) -> None:
        """(a) the acknowledged answer to sbox's own leverage write. A "no need to change" answer
        is held until a read confirms the value."""
        slot = self._slot(venue, symbol)
        if no_change:
            slot.no_change = value
            return
        if at_ns < slot.at_ns:
            return
        slot.value, slot.source, slot.at_ns = value, LeverageSource.SBOX_WRITE, at_ns
        slot.written, slot.written_at_ns, slot.no_change = value, at_ns, None

    def read(self, venue: Venue, symbol: str, value: int, at_ns: int) -> LeverageEvent | None:
        """(b) sbox's own signed read."""
        slot = self._slot(venue, symbol)
        slot.read_at_ns = at_ns
        if slot.no_change is not None and slot.no_change == value:
            slot.written, slot.written_at_ns, slot.no_change = value, at_ns, None
            if at_ns >= slot.at_ns:
                slot.value, slot.source, slot.at_ns = value, LeverageSource.SBOX_WRITE, at_ns
            return None
        return self._observe(venue, symbol, slot, value, at_ns, Origin.READ)

    def push(self, venue: Venue, symbol: str, value: int, at_ns: int) -> LeverageEvent | None:
        """(c) the private stream (ACCOUNT_CONFIG_UPDATE ac.l; Bybit and OKX position pushes)."""
        return self._observe(venue, symbol, self._slot(venue, symbol), value, at_ns, Origin.PUSH)

    @staticmethod
    def _observe(  # noqa: PLR0913 - the observation and where it lands
        venue: Venue, symbol: str, slot: _Slot, value: int, at_ns: int, origin: Origin
    ) -> LeverageEvent | None:
        if at_ns < slot.at_ns:
            return None  # older than what the book holds: the newest wins
        foreign = (
            slot.written is not None and at_ns > slot.written_at_ns and value != slot.written
        ) or (slot.written is None and slot.value is not None and value != slot.value)
        if slot.source is LeverageSource.FOREIGN and value == slot.value:
            foreign = True  # a foreign value stays foreign until sbox writes its own
        changed = foreign and (slot.source is not LeverageSource.FOREIGN or value != slot.value)
        slot.at_ns = at_ns
        slot.value = value
        if foreign:
            slot.source = LeverageSource.FOREIGN
        elif slot.written is None or value != slot.written:
            slot.source = LeverageSource.SBOX_READ
        if not changed:
            return None
        del origin
        return LeverageEvent(
            venue=venue,
            symbol=symbol,
            value=value,
            code=GuardCode.LEVERAGE_CHANGED,
            read_positions=True,
        )

    def read_due(self, venue: Venue, symbol: str, now_ns: int) -> bool:
        """True when the 600 s read of an authorized symbol is due (or was never made)."""
        slot = self._slots.get((venue, symbol))
        if slot is None or slot.read_at_ns is None:
            return True
        return now_ns - slot.read_at_ns >= READ_EVERY_NS

    def snapshot(self, venue: Venue) -> dict[str, int]:
        """The known L_g of every symbol of ``venue`` (GuardFacts leverage_in_force)."""
        return {
            symbol: slot.value
            for (v, symbol), slot in sorted(self._slots.items())
            if v is venue and slot.value is not None
        }
