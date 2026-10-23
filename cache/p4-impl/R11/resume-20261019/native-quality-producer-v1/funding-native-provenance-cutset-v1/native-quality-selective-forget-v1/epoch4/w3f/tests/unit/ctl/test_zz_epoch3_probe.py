"""PRIVATE epoch-3 probe (scratch only): minimal NameError import fix, original listing path."""

import asyncio

import pytest

from tests.unit.ctl import test_stage_a_wiring as prior
from trader_domain.market_models import Listing
from trader_domain.quality_publication import NativeQualityUnavailableError


def test_probe_epoch3_utc_dependent_listing_removal_raises_out_of_forget() -> None:
    world = prior._world(history=True)
    listing = world.hub._tracker.listing(prior.USD)
    assert listing is not None
    reduced = Listing(
        venue=listing.venue,
        records=tuple(r for r in listing.records if r.symbol != prior.BTC.symbol),
        fetched_utc_ns=listing.fetched_utc_ns,
        skipped_symbols=listing.skipped_symbols,
    )
    update = world.hub._tracker.update(reduced, world.runtime.clock_bundle._clock.monotonic_ns())
    applied = world.hub._store.set_listing(reduced)
    assert applied.removed == (prior.BTC.symbol,)
    with pytest.raises(NativeQualityUnavailableError, match="UTC-dependent"):
        asyncio.run(world.hub._on_listing(update, applied))
