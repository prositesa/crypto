"""Original Core load and parsed public source controls for native queue-v2 composition.

The manual source clock is the existing DATA fixture. These controls make no
native performance, funding/H6, paired account or financial acceptance claim.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.config.support import row
from tests.unit.ctl.market_source_support import USD, native_world
from tests.unit.ctl.test_risk_instrument_source import _read, _serve
from tests.unit.service.test_paper_profiles import _KEY, _core, _deadline, _public_market
from trader.config.keys import PAPER_FEE_MAKER_RATE, PAPER_QUEUE_AHEAD_FACTOR
from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.sys.service.native_paper_v2 import native_usdm_paper_profile_v2
from trader.sys.service.paper_profiles import (
    load_native_paper_profile_inputs,
    native_usdm_paper_profile,
)
from trader_domain.clock import NS_PER_S
from trader_domain.paper_queue import QueuePolicy
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_core import VenueCore

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.paper_queue import QueueProfile


@pytest.mark.parametrize("profile", ["BASE", "STRESS"])
def test_actual_original_inputs_select_queue_v2_and_preserve_native_profile(
    tmp_path: Path, profile: QueueProfile
) -> None:
    world = native_world()
    _public_market(world)
    configured = (
        row(PAPER_FEE_MAKER_RATE, '"0.0003"'),
        row(PAPER_QUEUE_AHEAD_FACTOR, '"1.0"'),
    )
    with _core(tmp_path, world.clock, configured) as (settings, store):
        horizon = _deadline(world.clock)
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=horizon)
        original = native_usdm_paper_profile(
            loan, world.source, _KEY, rtt_max_age_ns=NS_PER_S, deadline_ns=horizon
        )
        old_wire = original.model_dump_json()
        policy = QueuePolicy(profile, Decimal(1), original.quantity_step)
        selected = native_usdm_paper_profile_v2(
            loan,
            world.source,
            _KEY,
            queue_policy=policy,
            rtt_max_age_ns=NS_PER_S,
            deadline_ns=horizon,
        )
        assert selected.profile_id == f"NATIVE-PAPER-USD-M-V2:BTCUSDT:{profile}"
        assert selected.maker_queue == policy
        assert selected.external_match is None
        assert selected.capabilities.scope.book is RiskBook.PAPER
        assert selected.latency_ns == original.latency_ns == 1_000_000
        assert selected.maker_fee == original.maker_fee == Decimal("0.0003")
        expected = dict(original)
        expected.update(profile_id=selected.profile_id, maker_queue=policy)
        assert dict(selected) == expected
        assert original.maker_queue is None
        assert original.model_dump_json() == old_wire
        seed = loan.seed_config(deadline_ns=horizon)
        core = VenueCore(
            selected,
            world.clock,
            wallet=seed.starting_equity_usd,
            isolated_collateral=Decimal(1000),
            leverage=1,
        )
        assert core.model_version == 2
        assert core.quantity == 0
        assert core.wallet == seed.starting_equity_usd


def test_queue_factor_must_match_the_original_loaded_configuration(tmp_path: Path) -> None:
    world = native_world()
    _public_market(world)
    with _core(tmp_path, world.clock) as (settings, store):
        horizon = _deadline(world.clock)
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=horizon)
        original = native_usdm_paper_profile(
            loan, world.source, _KEY, rtt_max_age_ns=NS_PER_S, deadline_ns=horizon
        )
        policy = QueuePolicy("BASE", Decimal("1.5"), original.quantity_step)
        with pytest.raises(PaperConfigurationUnavailable, match="QUEUE_FACTOR_MISMATCH"):
            native_usdm_paper_profile_v2(
                loan,
                world.source,
                _KEY,
                queue_policy=policy,
                rtt_max_age_ns=NS_PER_S,
                deadline_ns=horizon,
            )


def test_v2_keeps_the_original_native_quantity_step_validation(tmp_path: Path) -> None:
    world = native_world()
    _public_market(world)
    with _core(tmp_path, world.clock) as (settings, store):
        horizon = _deadline(world.clock)
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=horizon)
        original = native_usdm_paper_profile(
            loan, world.source, _KEY, rtt_max_age_ns=NS_PER_S, deadline_ns=horizon
        )
        policy = QueuePolicy("BASE", Decimal(1), 2 * original.quantity_step)
        with pytest.raises(ValidationError, match="original instrument quantity step"):
            native_usdm_paper_profile_v2(
                loan,
                world.source,
                _KEY,
                queue_policy=policy,
                rtt_max_age_ns=NS_PER_S,
                deadline_ns=horizon,
            )


def test_v2_does_not_replace_missing_measured_rtt_with_queue_metadata(tmp_path: Path) -> None:
    world = native_world()
    _serve(world)
    _read(world)
    listing = world.source.reader.capture_risk_listing(USD)
    assert listing is not None
    spec = listing.listing.spec(_KEY.symbol)
    assert spec is not None
    with _core(tmp_path, world.clock) as (settings, store):
        horizon = _deadline(world.clock)
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=horizon)
        with pytest.raises(ValueError, match="measured REST RTT is missing or stale"):
            native_usdm_paper_profile_v2(
                loan,
                world.source,
                _KEY,
                queue_policy=QueuePolicy("BASE", Decimal(1), spec.step),
                rtt_max_age_ns=NS_PER_S,
                deadline_ns=horizon,
            )


def test_v2_queue_configuration_read_keeps_original_loan_lifetime(tmp_path: Path) -> None:
    world = native_world()
    with _core(tmp_path, world.clock) as (settings, store):
        horizon = _deadline(world.clock)
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=horizon)
        assert loan.queue_ahead_factor(deadline_ns=horizon) == Decimal(1)
        loan.close()
        with pytest.raises(PaperConfigurationUnavailable, match="LIFETIME_CHANGED"):
            loan.queue_ahead_factor(deadline_ns=horizon)
