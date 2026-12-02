"""The venue governor must borrow the actual public market budget and limits."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.unit.binance_market.rest_support import decoded, raw_body
from tests.unit.binance_read.scripted import ScriptedTransport, response
from tests.unit.service.test_native_operating_composition import _actual_case
from trader.adapters.binance.endpoints import HostKind
from trader.config.keys import RATE_IP_WEIGHT_FRACTION, RATE_ORDER_FRACTION
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.sys.service import runtime_inputs
from trader_domain.contract_family import ContractVenue
from trader_domain.rate_budget import Lane
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path


def test_actual_exchange_info_builds_venue_policy_over_the_shared_budget(tmp_path: Path) -> None:
    with _actual_case(tmp_path) as case:
        transport = case.bundle._transport
        assert isinstance(transport, ScriptedTransport)
        transport.on("/fapi/v1/exchangeInfo", response(raw_body("exchange_info_fapi.json")))
        asyncio.run(case.bundle.market.fetch_listing(ContractVenue.USD_M))
        observed = case.bundle.market.rate_limit_observation(ContractVenue.USD_M)
        assert observed is not None
        factory = getattr(runtime_inputs, "native_binance_venue_rate", None)
        assert callable(factory), "the original venue rate policy is not composed"
        result = factory(settings=case.settings, bundle=case.bundle)
        assert result is not None
        policy, budget_factory = result
        assert policy.weight_limit_per_minute == observed.weight_limit_per_minute
        assert policy.order_limit_per_minute == observed.order_limit_per_minute
        assert policy.weight_fraction == case.settings.get(RATE_IP_WEIGHT_FRACTION)
        assert policy.order_fraction == case.settings.get(RATE_ORDER_FRACTION)
        shared = budget_factory(
            case.clock,
            limit_per_minute=policy.weight_limit_per_minute,
            non_protect_fraction=policy.weight_fraction,
        )
        assert shared is case.bundle._budgets[HostKind.FUTURES]
        assert case.bundle._budgets[HostKind.COIN_M] is shared
        assert shared.snapshot().limit_per_minute == observed.weight_limit_per_minute
        assert len(transport.requests) == 1


def test_missing_exchange_info_never_creates_a_default_order_limit(tmp_path: Path) -> None:
    with _actual_case(tmp_path) as case:
        factory = getattr(runtime_inputs, "native_binance_venue_rate", None)
        assert callable(factory), "the original venue rate policy is not composed"
        assert factory(settings=case.settings, bundle=case.bundle) is None


def test_governor_tracks_a_lower_newly_observed_order_limit(tmp_path: Path) -> None:
    with _actual_case(tmp_path) as case:
        transport = case.bundle._transport
        assert isinstance(transport, ScriptedTransport)
        path = "/fapi/v1/exchangeInfo"
        body = decoded("exchange_info_fapi.json")
        transport.on(path, response(body))
        asyncio.run(case.bundle.market.fetch_listing(ContractVenue.USD_M))
        original = case.bundle.market.rate_limit_observation(ContractVenue.USD_M)
        assert original is not None
        fraction = case.settings.get(RATE_ORDER_FRACTION)
        policy = VenueRatePolicy(
            weight_limit_per_minute=original.weight_limit_per_minute,
            weight_fraction=case.settings.get(RATE_IP_WEIGHT_FRACTION),
            order_limit_per_minute=original.order_limit_per_minute,
            order_fraction=fraction,
        )
        shared = case.bundle._budgets[HostKind.FUTURES]
        governor = RateGovernor(
            {VenueId.BINANCE: policy}, case.clock, lambda *_args, **_kwargs: shared
        )
        assert governor.snapshot(VenueId.BINANCE).orders_cap_per_minute == int(
            original.order_limit_per_minute * fraction
        )
        for row in body["rateLimits"]:
            if row["rateLimitType"] == "ORDERS" and row["interval"] == "MINUTE":
                row["limit"] = max(1, row["limit"] // 2)
        transport.on(path, response(body))
        asyncio.run(case.bundle.market.fetch_listing(ContractVenue.USD_M))
        current = case.bundle.market.rate_limit_observation(ContractVenue.USD_M)
        assert current is not None
        assert current.order_limit_per_minute < original.order_limit_per_minute
        assert governor.snapshot(VenueId.BINANCE).orders_cap_per_minute <= int(
            current.order_limit_per_minute * fraction
        )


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
