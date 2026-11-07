"""MV21 mutations M21-1, M21-2 and M21-3: each guard, broken in memory, is caught by its check.

Owner document: .cache/mv-design/PLAN.md task MV21 (Mutations: "M21-1 serial start; M21-2 a shared
governor across venues; M21-3 an UNKNOWN venue's exposure dropped"). Every mutation recompiles
ONE real product function or method from its source text with one textual change
(tests/hardening/h2/mutants.py: a missing or ambiguous anchor is MutantNotAppliedError, never a
pass) and installs it for that test only; nothing on disk changes. Each check first passes on
the real product, then must FAIL with an AssertionError in the call phase on the mutant.

    M21-1 ``VenueStart.run`` awaits each venue's lane before it starts the next (a serial start)
          [check_stuck_venue_does_not_hold_the_others: the stuck venue holds the others]
    M21-2 ``registry._governors`` builds ONE governor for every venue and shares it
          [check_governors_are_per_venue: distinct governors, each bound to its own venue]
    M21-3 ``VenueAccountPort.account`` answers None for an UNKNOWN venue (its exposure dropped)
          [check_unknown_venue_keeps_its_exposure: the BTC of the UNKNOWN venue still counts]
"""

import pytest

from tests.hardening.h2.mutants import MutantNotAppliedError, assert_bites, install, mutant
from tests.unit.sys.venues.test_registry import (
    check_governors_are_per_venue,
    check_unknown_venue_keeps_its_exposure,
)
from tests.unit.sys.venues.test_start import check_stuck_venue_does_not_hold_the_others
from trader.sys.venues import registry
from trader.sys.venues.registry import VenueAccountPort
from trader.sys.venues.start import VenueStart

SERIAL_ANCHOR = "self._lanes[venue] = lane"
SHARED_ANCHOR = """    return {
        spec.venue: RateGovernor({spec.venue: spec.rate_policy}, clock, spec.budget_factory)
        for spec in specs
    }
"""
SHARED_GOVERNOR = """    shared = RateGovernor(
        {spec.venue: spec.rate_policy for spec in specs}, clock, specs[0].budget_factory
    )
    return dict.fromkeys((spec.venue for spec in specs), shared)
"""
"""ONE governor over every venue's policy, the same object in every bundle."""
KEPT_ANCHOR = "return self._reader.last_reconciled(book)"


def test_a_missing_anchor_never_passes_for_a_bite() -> None:
    with pytest.raises(MutantNotAppliedError):
        mutant(VenueStart, "run", "no such text in run", "x")
    with pytest.raises(MutantNotAppliedError):
        mutant(registry, "_governors", "no such text in _governors", "x")


def test_m21_1_a_serial_start_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    check_stuck_venue_does_not_hold_the_others()
    install(
        monkeypatch,
        VenueStart,
        "run",
        SERIAL_ANCHOR,
        f"{SERIAL_ANCHOR}; await asyncio.wait({{lane}})",
    )
    assert_bites(check_stuck_venue_does_not_hold_the_others)


def test_m21_2_a_governor_shared_across_venues_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    check_governors_are_per_venue()
    install(monkeypatch, registry, "_governors", SHARED_ANCHOR, SHARED_GOVERNOR)
    assert_bites(check_governors_are_per_venue)


def test_m21_3_an_unknown_venues_exposure_dropped_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check_unknown_venue_keeps_its_exposure()
    install(monkeypatch, VenueAccountPort, "account", KEPT_ANCHOR, "return None")
    assert_bites(check_unknown_venue_keeps_its_exposure)
