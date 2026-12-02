"""The venue governor must borrow the actual public market budget and limits."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.unit.binance_market.rest_support import decoded
from tests.unit.binance_read.scripted import ScriptedTransport, response
from tests.unit.service.test_native_operating_composition import _actual_case
from trader.adapters.binance.endpoints import HostKind
from trader.config.keys import RATE_IP_WEIGHT_FRACTION, RATE_ORDER_FRACTION
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader_domain.contract_family import ContractVenue
from trader_domain.rate_budget import Lane
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path


def test_original_governor_adopts_a_lower_limit_without_losing_its_ticket(tmp_path: Path) -> None:
    with _actual_case(tmp_path) as case:
        transport = case.bundle._transport
        assert isinstance(transport, ScriptedTransport)
        path = "/fapi/v1/exchangeInfo"
        body = decoded("exchange_info_fapi.json")
        transport.on(path, response(body))
        asyncio.run(case.bundle.market.fetch_listing(ContractVenue.USD_M))
        original = case.bundle.market.rate_limit_observation(ContractVenue.USD_M)
        assert original is not None
        weight_fraction = case.settings.get(RATE_IP_WEIGHT_FRACTION)
        order_fraction = case.settings.get(RATE_ORDER_FRACTION)
        policy = VenueRatePolicy(
            weight_limit_per_minute=original.weight_limit_per_minute,
            weight_fraction=weight_fraction,
            order_limit_per_minute=original.order_limit_per_minute,
            order_fraction=order_fraction,
        )
        shared = case.bundle._budgets[HostKind.FUTURES]
        governor = RateGovernor(
            {VenueId.BINANCE: policy}, case.clock, lambda *_args, **_kwargs: shared
        )
        ticket = governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=True)
        for row in body["rateLimits"]:
            if row["rateLimitType"] in {"ORDERS", "REQUEST_WEIGHT"} and row["interval"] == "MINUTE":
                row["limit"] = max(1, row["limit"] // 2)
        transport.on(path, response(body))
        asyncio.run(case.bundle.market.fetch_listing(ContractVenue.USD_M))
        current = case.bundle.market.rate_limit_observation(ContractVenue.USD_M)
        assert current is not None
        governor.record_throttle(VenueId.BINANCE, 418, 1)
        before = governor.snapshot(VenueId.BINANCE)
        newer = VenueRatePolicy(
            weight_limit_per_minute=current.weight_limit_per_minute,
            weight_fraction=weight_fraction / 2,
            order_limit_per_minute=current.order_limit_per_minute,
            order_fraction=order_fraction / 2,
        )
        governor.adopt_policy(VenueId.BINANCE, newer)
        snapshot = governor.snapshot(VenueId.BINANCE)
        assert snapshot.orders_cap_per_minute == int(
            current.order_limit_per_minute * newer.order_fraction
        )
        assert snapshot.weight.limit_per_minute == current.weight_limit_per_minute
        assert snapshot.weight.cap_non_protect == int(
            current.weight_limit_per_minute * newer.weight_fraction
        )
        assert snapshot.weight.banned_until_mono_ns == before.weight.banned_until_mono_ns
        assert snapshot.weight.own_in_window == before.weight.own_in_window
        assert snapshot.orders_used_estimate == 1
        assert snapshot.open_tickets == 1
        governor.refund(ticket)
        assert governor.snapshot(VenueId.BINANCE).open_tickets == 0
