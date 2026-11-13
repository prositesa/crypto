"""MV21 mutations M21-1, M21-2, M21-3, M21-B and M21-K1: each guard, broken in memory, is caught.

Owner document: .cache/mv-design/PLAN.md task MV21 (Mutations: "M21-1 serial start; M21-2 a shared
governor across venues; M21-3 an UNKNOWN venue's exposure dropped"; and two of the independent
review of 0d453ce3d: M21-B for line 1642 "a stuck venue never delays another venue's protection"
with the venue hung at its time endpoint, M21-K1 for K1, .cache/p5-design/PLAN.md line 818).
Every mutation recompiles
ONE real product function or method from its source text with one textual change
(tests/hardening/h2/mutants.py: a missing or ambiguous anchor is MutantNotAppliedError, never a
pass) and installs it for that test only; nothing on disk changes. Each check first passes on
the real product, then must FAIL with an AssertionError in the call phase on the mutant.

    M21-1 ``VenueStart.run`` awaits each venue's lane before it starts the next (a serial start)
          [check_stuck_venue_does_not_hold_the_others: the stuck venue holds the others]
    M21-2 ``registry._governors`` builds ONE governor for every venue and shares it
          [check_governors_are_per_venue: distinct governors, each bound to its own venue; the
          bundle's own refusal of a governor serving another venue is that check's failure]
    M21-3 ``VenueAccountPort.account`` answers None for an UNKNOWN venue (its exposure dropped)
          [check_unknown_venue_keeps_its_exposure: the BTC of the UNKNOWN venue still counts]
    M21-B ``VenueStart.run`` runs every venue's clock round as one barrier before the lanes
          [check_hung_venue_does_not_delay_the_others: the hung time endpoint holds the others]
    M21-K1 ``VenueStart._signable`` lets a venue without a USABLE round go on to its stream login
          [check_venue_without_a_usable_round_sends_nothing: its stream is never opened]

The durable seed of MV-0 (trader.store.repos.account_seed; .cache/mv-impl/MV21/SEED-DESIGN.md)
adds four, each against the real Store:

    M21-3S-P ``AccountSeedStore.persist`` drops the reconciled account it is handed
          [check_store_seed_counts_unknown_exposure: no seed after the restart]
    M21-3S-L ``AccountSeedStore.load`` drops the stored seed it read
          [check_store_seed_counts_unknown_exposure: the UNKNOWN venue counts nothing]
    M21-3 (the port mutant above) against the store-backed restart
          [check_store_seed_counts_unknown_exposure]
    M21-BL ``AccountSeedStore.persist`` writes in place on the Store's writer (``owner.call``)
          [check_persist_never_blocks_the_loop: persist and core's loop wait for the writer]
"""

from functools import partial
from pathlib import Path

import pytest

from tests.hardening.h2.mutants import MutantNotAppliedError, assert_bites, install, mutant
from tests.unit.store.test_account_seed import check_persist_never_blocks_the_loop
from tests.unit.sys.venues.test_registry import (
    check_governors_are_per_venue,
    check_unknown_venue_keeps_its_exposure,
)
from tests.unit.sys.venues.test_seed_kill import check_store_seed_counts_unknown_exposure
from tests.unit.sys.venues.test_start import (
    check_hung_venue_does_not_delay_the_others,
    check_stuck_venue_does_not_hold_the_others,
    check_venue_without_a_usable_round_sends_nothing,
)
from trader.store.repos.account_seed import AccountSeedStore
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
BARRIER_ANCHOR = "keyless_only = await self._global_steps()"
BARRIER = (
    f"{BARRIER_ANCHOR}; await asyncio.gather(*(self._bounded(StartStep.S0, b.venue, "
    "b.clock.round()) for b in registry.bundles()))"
)
"""Every venue's S0 round as one global barrier before any lane starts (the pre-review design)."""
K1_ANCHOR = "return False"
KEEP_ANCHOR = "self._pending[key] = account"
"""``AccountSeedStore.persist`` puts the account in the pending seeds."""
LOAD_ANCHOR = "found.setdefault(venue, {})[book] = account"
"""``AccountSeedStore.load`` returns the seed it read."""
HAND_OFF_ANCHOR = "self._task = loop.create_task(self._drain(), name=DRAIN_TASK)"
IN_PLACE = "self._owner.call(lambda writer: write_seed(writer, self._owner.clock, book, account))"
"""The seed written in place, on the Store's writer, before persist returns."""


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


def test_m21_b_a_global_barrier_on_the_venues_rounds_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check_hung_venue_does_not_delay_the_others()
    install(monkeypatch, VenueStart, "run", BARRIER_ANCHOR, BARRIER)
    assert_bites(check_hung_venue_does_not_delay_the_others)


def test_m21_k1_a_stream_login_without_a_usable_round_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check_venue_without_a_usable_round_sends_nothing()
    install(monkeypatch, VenueStart, "_signable", K1_ANCHOR, "return True")
    assert_bites(check_venue_without_a_usable_round_sends_nothing)


def test_m21_3s_p_a_persist_that_drops_the_account_is_caught(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    check = partial(check_store_seed_counts_unknown_exposure, tmp_path)
    check()
    install(monkeypatch, AccountSeedStore, "persist", KEEP_ANCHOR, "return")
    assert_bites(check)


def test_m21_3s_l_a_load_that_drops_the_seed_is_caught(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    check = partial(check_store_seed_counts_unknown_exposure, tmp_path)
    check()
    install(monkeypatch, AccountSeedStore, "load", LOAD_ANCHOR, "continue")
    assert_bites(check)


def test_m21_3_the_dropped_exposure_is_caught_over_the_store(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    check = partial(check_store_seed_counts_unknown_exposure, tmp_path)
    check()
    install(monkeypatch, VenueAccountPort, "account", KEPT_ANCHOR, "return None")
    assert_bites(check)


def test_m21_bl_a_persist_that_blocks_the_loop_is_caught(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    check = partial(check_persist_never_blocks_the_loop, tmp_path)
    check()
    install(monkeypatch, AccountSeedStore, "persist", HAND_OFF_ANCHOR, IN_PLACE)
    assert_bites(check)
