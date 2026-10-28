"""Explicit deterministic wire decisions and real per-host measured RTT windows."""

from decimal import Decimal

import pytest

from trader.adapters.paper.wire import HashFaultSource, PaperWire
from trader_domain.market_quality import RestRttWindow


def test_hash_fault_source_is_seed_counter_deterministic_without_entropy() -> None:
    source = HashFaultSource()
    first = [source.choose(seed=1, counter=i, rate=Decimal("0.002")) for i in range(100)]
    assert first == [
        HashFaultSource().choose(seed=1, counter=i, rate=Decimal("0.002")) for i in range(100)
    ]
    assert source.choose(seed=1, counter=0, rate=Decimal(0)) == "NONE"
    assert source.choose(seed=1, counter=0, rate=Decimal(1)) != "NONE"


def test_rtt_is_actual_per_host_median_and_missing_stale_never_become_zero() -> None:
    samples = RestRttWindow()
    wire = PaperWire(samples, HashFaultSource())
    with pytest.raises(ValueError, match="missing or stale"):
        wire.plan(host="fapi", mono_ns=100, max_age_ns=50, seed=1, counter=0, rate=Decimal(0))
    assert samples.add("fapi", 100, 23.0)
    assert samples.add("dapi", 100, 47.0)
    assert (
        wire.plan(
            host="fapi", mono_ns=100, max_age_ns=50, seed=1, counter=0, rate=Decimal(0)
        ).rtt_ns
        == 23_000_000
    )
    assert (
        wire.plan(
            host="dapi", mono_ns=100, max_age_ns=50, seed=1, counter=0, rate=Decimal(0)
        ).event_delay_ns
        == 23_500_000
    )
    with pytest.raises(ValueError, match="missing or stale"):
        wire.plan(host="fapi", mono_ns=151, max_age_ns=50, seed=1, counter=0, rate=Decimal(0))
