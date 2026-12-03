"""Rebuild missing UTC midnight equity from checked, original venue observations."""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from fractions import Fraction

from trader_safebox.guard.closed_results import AllocationHoldError, AllocatorState, ClosedFill
from trader_safebox.guard.money import down, exact_decimal


def _entry_before(fill: ClosedFill, after: Fraction, entry: Fraction | None) -> Fraction | None:
    before = after - fill.signed_qty
    if not before:
        return None
    if fill.entry_before is not None:
        return fill.entry_before
    if before * fill.signed_qty > 0:
        if entry is None:
            return None
        return (entry * abs(after) - fill.price * abs(fill.signed_qty)) / abs(before)
    if fill.gross_realized_pnl is not None:
        closed = min(abs(before), abs(fill.signed_qty))
        sign = 1 if before > 0 else -1
        return fill.price - sign * fill.gross_realized_pnl / closed
    return entry if before * after > 0 else None


def adjusted_day_start(opening: Decimal, external: Fraction) -> Decimal:
    if opening < 0:
        raise AllocationHoldError("NATIVE_MIDNIGHT_NONNEGATIVE_EQUITY_REQUIRED")
    return exact_decimal(max(Fraction(0), Fraction(opening) + external))


def midnight_equity(
    state: AllocatorState,
    fills: Sequence[ClosedFill],
    *,
    wallet: Fraction,
    external: Fraction,
    marks: Mapping[str, Decimal],
    reset_symbols: set[str],
) -> Decimal:
    """Undo actual quantities and carry. Apply historical losses inside each settlement pool."""
    quantities = {p.instrument: p.signed_qty for p in state.positions}
    entries = {p.instrument: p.entry_price for p in state.positions}
    times: dict[str, int] = {}
    ambiguous = set(reset_symbols)
    for fill in sorted(fills, key=lambda value: value.utc_ns, reverse=True):
        instrument = fill.instrument
        after = quantities.get(instrument, Fraction(0))
        before = after - fill.signed_qty
        if fill.position_before is not None and fill.position_before != before:
            raise AllocationHoldError("NATIVE_MIDNIGHT_POSITION_JOIN_REQUIRED")
        if times.get(instrument.symbol) == fill.utc_ns:
            ambiguous.add(instrument.symbol)
        times[instrument.symbol] = fill.utc_ns
        entry = _entry_before(fill, after, entries.get(instrument))
        quantities[instrument] = before
        if entry is None:
            entries.pop(instrument, None)
        else:
            entries[instrument] = entry
    pnl: dict[str, Fraction] = {}
    for instrument, quantity in quantities.items():
        if not quantity:
            continue
        mark, basis = marks.get(instrument.symbol), entries.get(instrument)
        if instrument.symbol in ambiguous or mark is None or basis is None or basis <= 0:
            raise AllocationHoldError("NATIVE_MIDNIGHT_MARK_AND_BASIS_REQUIRED")
        asset = instrument.settle_asset
        pnl[asset] = pnl.get(asset, Fraction(0)) + quantity * (Fraction(mark) - basis)
    loss = sum((min(Fraction(0), unrealized) for unrealized in pnl.values()), Fraction(0))
    return adjusted_day_start(down(wallet + loss), external)
