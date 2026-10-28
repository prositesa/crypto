"""Public native snapshot/restart and original market lineage, without new authority."""
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.paper import order, profile, rig
from tests.unit.sim import NOW, frame
from trader_domain.clock import ManualClock
from trader_domain.venue_core import VenueCore
from trader_domain.venue_models import OrderStatus


def test_public_snapshot_is_detached_complete_and_restores_consumed_budget()->None:
    p=profile();clock=ManualClock(NOW)
    core=VenueCore(p,clock,wallet=Decimal(100000),isolated_collateral=Decimal(10000),leverage=10)
    core.observe(frame(asks=(("101","1"),)))
    first=core.accept(order(p))
    assert first.executed_quantity==1
    original=core.export_state()
    restored=VenueCore.restore_state(original,clock,initial_wallet=Decimal(100000),initial_collateral=Decimal(10000),initial_leverage=10)
    assert restored.export_state()==original
    assert restored.profile is not core.profile
    assert restored.orders[first.order_id].request is not core.orders[first.order_id].request
    with pytest.raises(ValueError,match="budget"):
        replace(original,budget=())
    clock.advance_ns(1)
    restored.observe_mark(frame(sequence=2,now=clock.now_utc_ns(),mark="100.1",asks=(("101","1"),)))
    second=restored.accept(order(p,serial=2))
    assert second.executed_quantity==0
    assert second.status is OrderStatus.EXPIRED
    assert core.export_state()==original
    clock.advance_ns(1)
    restored.observe(frame(sequence=3,now=clock.now_utc_ns(),asks=(("101","1"),)))
    assert restored.accept(order(p,serial=3)).executed_quantity==1


def test_market_refuses_changed_bytes_under_same_book_identity(tmp_path:Path)->None:
    with rig(tmp_path/"paper") as r:
        clock=r.market.capture_clock()
        core=VenueCore(r.settings.profiles[0],clock,wallet=Decimal(100000),isolated_collateral=Decimal(10000),leverage=10)
        from trader.adapters.paper.state import capture_engine
        initial=capture_engine(core,book_update_id=None,mark_event_ms=None,captured_utc_ns=clock.now_utc_ns())
        first=r.market.observation(core.profile,initial,clock,max_age_ns=10**12)
        core.observe(first.frame)
        prior=capture_engine(core,book_update_id=first.book_update_id,mark_event_ms=first.mark_event_ms,captured_utc_ns=clock.now_utc_ns())
        r.inputs.asks=((Decimal(102),Decimal(1)),)
        with pytest.raises(ValueError,match="same book identity changed"):
            r.market.observation(core.profile,prior,clock,max_age_ns=10**12)
