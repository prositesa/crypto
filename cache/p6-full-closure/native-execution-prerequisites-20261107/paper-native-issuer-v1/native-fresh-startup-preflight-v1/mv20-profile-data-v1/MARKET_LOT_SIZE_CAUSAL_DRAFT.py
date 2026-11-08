"""Proposed original MARKET_LOT_SIZE causal control; UNIMPORTED/UNRUN.

Uses actual parsed native listing + Core profile loan and original VenueCore.accept.
The capital values are declared fixture DATA only. No real financial/native Risk
or startup authority is claimed. Keep same LIMIT121 positive and MARKET121 must
refuse against original MARKETmax120, without clamping valid LIMITmax1000.
"""
from decimal import Decimal
from pathlib import Path

import pytest

from tests.unit.ctl.market_source_support import native_world
from tests.unit.service.test_paper_profiles import _KEY, _core, _deadline, _public_market
from trader.sys.service.paper_profiles import load_native_paper_profile_inputs, native_usdm_paper_profile
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exchange_models import Side, TimeInForce
from trader_domain.risk_intent import OrderKind
from trader_domain.venue_core import VenueCore
from trader_domain.venue_models import OrderRequest, RespType, StpMode


def test_actual_market_limit_filters_remain_distinct_for_native_paper_profile(tmp_path: Path) -> None:
    world = native_world()
    _public_market(world)
    with _core(tmp_path, world.clock) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(world.clock))
        profile = native_usdm_paper_profile(
            loan, world.source, _KEY, rtt_max_age_ns=1_000_000_000, deadline_ns=_deadline(world.clock)
        )
        actual = world.source.reader.capture_risk_listing(_KEY.segment)
        assert actual is not None
        spec = actual.listing.spec(_KEY.symbol)
        assert spec is not None
        assert spec.max_qty == Decimal(1000)
        assert spec.market_max_qty == Decimal(120)
        quantity = Decimal(121)
        assert spec.market_max_qty < quantity <= spec.max_qty
        engine = VenueCore(
            profile, world.clock, wallet=Decimal(10000), isolated_collateral=Decimal(1000), leverage=1
        )

        def request(serial: int, *, market: bool) -> OrderRequest:
            dispatch = DispatchKey("ti_" + "0" * 25 + str(serial), DispatchPurpose.PRIMARY, 0, 0)
            return OrderRequest(
                scope=profile.capabilities.scope, key=_KEY, dispatch_key=dispatch, envelope=None,
                client_id=client_id(dispatch, ClientIdRole.ENT, BookLetter.PAPER, _KEY.segment, 0),
                side=Side.BUY, stp=StpMode.NONE, resp_type=RespType.RESULT,
                order_type=OrderKind.MARKET if market else OrderKind.LIMIT,
                quantity=quantity, price=None if market else Decimal(100000),
                tif=None if market else TimeInForce.GTC, good_till_date_ms=None, reduce_only=False,
            )

        limit = engine.accept(request(1, market=False))
        assert limit.request.quantity == quantity
        assert len(engine.orders) == 1
        before = dict(engine.orders)
        try:
            accepted = engine.accept(request(2, market=True))
        except ValueError as error:
            assert str(error) == "quantity violates the explicit native filters"
            assert engine.orders == before
        else:
            assert accepted.request.quantity == quantity
            pytest.fail(
                "Original VenueCore admitted actual MARKET121 with captured MARKETmax120 "
                "and LOTmax1000; distinct native filters were lost before request validation"
            )
