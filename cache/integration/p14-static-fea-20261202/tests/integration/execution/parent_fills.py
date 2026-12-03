"""Actual E6 matching in the surviving parent, with the exact emitted stream bytes."""

import json
import os

from tests.contract.venue.wire_facts import text
from tests.integration.execution.parent_loopback import ParentVenue
from trader_domain.clock import NS_PER_MS, ManualClock


class FilledParentVenue(ParentVenue):
    def fill_entry(self, client_id: str) -> str:
        """Fill the already placed real fake order; never construct a FILLED response."""
        with self._lock:
            orders = [order for order in self.venue.orders.values() if order.client_id == client_id]
            assert len(orders) == 1
            order = orders[0]
            assert order.status == "NEW"
            assert isinstance(self.venue.clock, ManualClock)
            self.venue.clock.advance_ns(NS_PER_MS)
            before = len(self.venue.fills)
            self.venue.fill(
                order.identity,
                text(order.quantity, 8),
                text(order.price, 8),
                commission="0.00",
                commission_asset="USDT",
            )
            assert len(self.venue.fills) == before + 1
            assert order.status == "FILLED"
            assert order.executed == order.quantity
            assert self.venue.positions[(order.segment, order.symbol)] == order.quantity
            frame = self.venue.events[order.segment][-1]
            assert frame["e"] == "ORDER_TRADE_UPDATE"
            wire = json.dumps(frame, sort_keys=True, separators=(",", ":")) + "\n"
            path = self.log_path.with_name("parent-fill-events.jsonl")
            with path.open("a", encoding="utf-8", newline="\n") as retained:
                retained.write(wire)
                retained.flush()
                os.fsync(retained.fileno())
            return wire
