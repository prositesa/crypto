from decimal import Decimal as D

from trader_safebox.guard.accounting import PoolBalance
from trader_safebox.guard.money import Side
from trader_safebox.guard.rules import Pending
from trader_safebox.guard.view import (
    DAY_NS,
    EquityRead,
    OrderRecord,
    VenueRuntime,
)
from trader_safebox.wire import Venue

S = 1_000_000_000
t = 100 * DAY_NS
v = VenueRuntime(venue=Venue.BINANCE)


def equity(w):
    return EquityRead(
        pools=(PoolBalance(pool_id="BINANCE.USDT", wallet_usd=D(w), margin_balance_usd=D(w)),),
        flex=None,
        other_assets=frozenset(),
    )


v.positions_read((), t)
v.equity_read(equity(200), t)
print("day start", v.day_start_usd, "held", v.flows.held_usd)
# a 100 deposit lands late in the day, unclassified (held back) across 00:00
v.flows.unclassified("tx-1", D(100))
v.equity_read(equity(300), t + DAY_NS)  # first fresh read of the new day
eq = v.equity_basis() - v.flows.held_usd
print("new day: day start", v.day_start_usd, "E_v", eq, "apparent daily loss", v.day_start_usd - eq)
v.flow(v.flows.classified("tx-1", D(100), was_held=True))
eq = v.equity_basis() - v.flows.held_usd
print("classified: day start", v.day_start_usd, "E_v", eq, "apparent daily loss", v.day_start_usd - eq)

# partial fill of a resting LIMIT entry: the pending W of the remainder disappears
w = VenueRuntime(venue=Venue.BINANCE)
entry = Pending(
    symbol="BTCUSDT", side=Side.LONG, pool_id="BINANCE.USDT", w_usd=D(10), f_next_usd=D(0),
    notional_usd=D(1000), leverage=5, arming=False, declared_stop=D(99), inverse=False,
)
w.entry_signed("ent-1", entry)
w.orders["ent-1"] = OrderRecord(
    symbol="BTCUSDT", state="NEW", risk_increasing_entry=True, reduce_only=False
)
w.filled("ent-1", "BTCUSDT", grew=True, at_ns=t)  # x=TRADE, X=PARTIALLY_FILLED (10% filled)
w.order_state(
    "ent-1",
    OrderRecord(
        symbol="BTCUSDT", state="PARTIALLY_FILLED", risk_increasing_entry=True, reduce_only=False
    ),
)
print("after a 10% partial fill: pending entries", len(w.pending), "order", w.orders["ent-1"].state)
