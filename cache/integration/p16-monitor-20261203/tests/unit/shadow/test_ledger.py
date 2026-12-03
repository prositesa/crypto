"""Original Store data, complete/unknown exclusion and the existing LE9 thinning projection."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.shadow import DEADLINE, Sink, clock, run_scenario, study
from trader.shadow.ledger import ShadowLedger, ShadowResult
from trader_domain.paper_results import PaperResultQuality
from trader_domain.shadow_thinning import ShadowInstance, ShadowObservation
from trader_domain.venue_core import VenueCore


def result(*, when: int, net_r: str) -> ShadowResult:
    original = study()
    source_clock = clock()
    core = VenueCore(
        original.champion.profile,
        source_clock,
        wallet=Decimal(100000),
        isolated_collateral=Decimal(10000),
        leverage=10,
    )
    observation = ShadowObservation(
        "lineage", ShadowInstance.SH_1, "cluster", "BTCUSDT", when, Decimal(net_r)
    )
    return ShadowResult(
        "study",
        f"run:{when}",
        "cost-v1",
        Decimal(0),
        PaperResultQuality.COMPLETE,
        "original-result",
        core.export_state(),
        observation,
    )


def test_existing_thinning_keeps_earliest_original_exchange_trigger_and_all_raw_results() -> None:
    earlier = result(when=1, net_r="1.25")
    later = result(when=2, net_r="-1")
    unknown = replace(later, quality=PaperResultQuality.UNKNOWN, observation=None)
    projected = ShadowLedger.project((later, unknown, earlier))
    assert projected.kept == (earlier.observation,)
    assert len(projected.raw) == 2
    assert projected.thinned_out == 1
    assert ShadowLedger.project((earlier, later, unknown)) == projected


def test_unknown_or_incomplete_cannot_carry_a_fabricated_eligible_observation() -> None:
    original = result(when=1, net_r="1")
    with pytest.raises(ValueError, match="only a complete actual shadow result"):
        replace(original, quality=PaperResultQuality.INCOMPLETE)


def test_original_store_failure_keeps_next_batch_identity_and_errors_visible() -> None:
    async def scenario() -> None:
        sink = Sink()
        ledger = ShadowLedger("source-session", sink)
        first = ledger.batch(results=(result(when=1, net_r="1"),))
        sink.fail = True
        with pytest.raises(OSError, match="original Store append failed"):
            await ledger.append(first, deadline_ns=DEADLINE)
        assert ledger.batch().batch_id == "source-session:0"
        sink.fail = False
        await ledger.append(first, deadline_ns=DEADLINE)
        assert ledger.batch().batch_id == "source-session:1"
        with pytest.raises(ValueError, match="not the original next Store append"):
            await ledger.append(first, deadline_ns=DEADLINE)

    run_scenario(scenario())
