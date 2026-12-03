"""MV21 staged-registry mutations M21-S1..M21-S10: each guard of the staged path, broken in memory,
is caught.

Owner documents: the request of Root/UID (HANDOFF row "E17 actual staged registry producer API",
2026-11-07, with Root's condition of 09:24) and the design
.cache/claude-85437152/e17-producers-20261107/SIGNATURES-MV21-STAGED.md (section 8). Same
mechanism as test_mv21_mutations.py (tests/hardening/h2/mutants.py: ONE real product function
recompiled from its source text with one textual change, installed for one test; a missing or
ambiguous anchor is MutantNotAppliedError, never a pass). Each check first passes on the real
product, then must FAIL with an AssertionError on the mutant.

    M21-S1 ``finalize`` re-creates the account ports at its commit
           [check_account_port_identity_survives_finalize]
    M21-S2 ``finalize`` drops the FAILED venues from the connected parts
           [check_failed_venues_keep_their_seed_exposure]
    M21-S3 ``finalize`` does not add the FAILED venues to ``unknown``
           [check_failed_venues_keep_their_seed_exposure]
    M21-S4 a raising finisher aborts the whole finalize (its error propagates)
           [check_failed_venues_keep_their_seed_exposure,
           check_a_failed_venue_does_not_stop_the_others]
    M21-S5 ``bundles`` loses its phase check (lanes and Guard reachable before finalize)
           [check_lanes_and_guard_are_refused_before_finalize]
    M21-S6 ``finalize`` loses its FINALIZED check (a second finalize runs)
           [check_finalize_runs_once]
    M21-S7 the shared-part check of ``finalize`` removed
           [check_a_guard_shared_by_two_venues_fails_both,
           check_a_lane_returned_for_two_venues_fails_the_ready_holder]
    M21-S8 ``VenueStart.run`` skips the FAILED venues' records and HALTED rows
           [check_a_failed_venue_does_not_stop_the_others]
    M21-S9 ``finalize`` reads the caller's mapping while still STAGED (the order of 1b1b90771):
           a finalize from inside that read runs in full and the outer one runs again
           [check_finalize_is_one_time_while_it_reads_its_finishers]
    M21-S10 the shared-part check counts the guards only (the lanes of 1b1b90771 unchecked)
           [check_a_lane_returned_for_two_venues_fails_the_ready_holder]
    M21-3  (the existing port mutant) the UNKNOWN port answers None: a FAILED venue's seed dropped
           [check_failed_venues_keep_their_seed_exposure]
    M21-2  (the existing shared-governor mutant) against the staged path
           [check_account_port_identity_survives_finalize: no venue can be READY]

The anchors of test_mv21_mutations.py stay byte-identical in the product.
"""

from collections.abc import Callable
from typing import TYPE_CHECKING

import pytest

from tests.hardening.h2.mutants import MutantNotAppliedError, assert_bites, install, mutant
from tests.unit.sys.venues.test_mv21_mutations import (
    BARRIER_ANCHOR,
    K1_ANCHOR,
    KEPT_ANCHOR,
    SERIAL_ANCHOR,
    SHARED_ANCHOR,
    SHARED_GOVERNOR,
)
from tests.unit.sys.venues.test_staged import (
    check_a_failed_venue_does_not_stop_the_others,
    check_a_guard_shared_by_two_venues_fails_both,
    check_a_lane_returned_for_two_venues_fails_the_ready_holder,
    check_account_port_identity_survives_finalize,
    check_failed_venues_keep_their_seed_exposure,
    check_finalize_is_one_time_while_it_reads_its_finishers,
    check_finalize_runs_once,
    check_lanes_and_guard_are_refused_before_finalize,
)
from trader.sys.venues import registry
from trader.sys.venues.registry import VenueAccountPort, VenueRegistry
from trader.sys.venues.start import VenueStart

if TYPE_CHECKING:
    from types import ModuleType

COMMIT_ANCHOR = "self._phase = RegistryPhase.FINALIZED"
"""The last line of ``finalize``'s commit."""
PORTS_AGAIN = (
    "self._ports = {v: VenueAccountPort(p.accounts, self.is_unknown) "
    "for v, p in self._parts.items()}; self._accounts = RegistryAccounts(self._ports); "
    f"{COMMIT_ANCHOR}"
)
"""New account ports (over the same readers) at the commit: the engine's captured ones orphaned."""
FAILED_ANCHOR = "self._failed = failed"
DROP_FAILED = (
    f"{FAILED_ANCHOR}; self._parts = {{v: p for v, p in self._parts.items() if v not in failed}}"
)
UNKNOWN_ANCHOR = "self._unknown.update(failed)"
RAISED_ANCHOR = "except Exception as error:"
"""``_finish``'s one handler of a finisher's error."""
PHASE_ANCHOR = "self._require_finalized()"
ONCE_ANCHOR = 'raise RuntimeError("VENUE_REGISTRY_ALREADY_FINALIZED")'
SHARED_GUARD_ANCHOR = "self._refuse_shared_parts(held, finished, bundles, failed)"
RECORDS_ANCHOR = "self._record_failures()"
READ_ANCHOR = "chosen = self._chosen(finishers)"
READ_WHILE_STAGED = (
    f"self._phase = RegistryPhase.STAGED; {READ_ANCHOR}; self._phase = RegistryPhase.FINALIZING"
)
"""The caller's mapping read while STAGED, then FINALIZING: the order of 1b1b90771."""
HELD_ANCHOR = "held[venue] = (result.guard, *(lanes or {}).values())"
GUARDS_ONLY = "held[venue] = (result.guard,)"
"""Only the guards in the identity pool: the shared-part check of 1b1b90771."""


def test_the_staged_anchors_apply_and_the_existing_ones_are_unchanged() -> None:
    """Every anchor here applies exactly once; the anchors of test_mv21_mutations.py still apply
    to the product they were written against (a moved or duplicated anchor is a failure here,
    never a silent pass)."""
    rows: tuple[tuple[type | ModuleType, str, str], ...] = (
        (VenueRegistry, "finalize", COMMIT_ANCHOR),
        (VenueRegistry, "finalize", FAILED_ANCHOR),
        (VenueRegistry, "finalize", UNKNOWN_ANCHOR),
        (VenueRegistry, "finalize", ONCE_ANCHOR),
        (VenueRegistry, "finalize", SHARED_GUARD_ANCHOR),
        (VenueRegistry, "finalize", READ_ANCHOR),
        (VenueRegistry, "finalize", HELD_ANCHOR),
        (VenueRegistry, "_finish", RAISED_ANCHOR),
        (VenueRegistry, "bundles", PHASE_ANCHOR),
        (VenueStart, "run", RECORDS_ANCHOR),
        (VenueStart, "run", SERIAL_ANCHOR),
        (VenueStart, "run", BARRIER_ANCHOR),
        (VenueStart, "_signable", K1_ANCHOR),
        (VenueAccountPort, "account", KEPT_ANCHOR),
        (registry, "_governors", SHARED_ANCHOR),
    )
    for owner, name, anchor in rows:
        mutant(owner, name, anchor, anchor)
    with pytest.raises(MutantNotAppliedError):
        mutant(VenueRegistry, "finalize", "no such text in finalize", "x")


def _caught(
    monkeypatch: pytest.MonkeyPatch,
    owner: type,
    name: str,
    anchor: str,
    change: str,
    *checks: Callable[[], None],
) -> None:
    for check in checks:
        check()
    install(monkeypatch, owner, name, anchor, change)
    for check in checks:
        assert_bites(check)


def test_m21_s1_ports_re_created_at_finalize_are_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    _caught(
        monkeypatch,
        VenueRegistry,
        "finalize",
        COMMIT_ANCHOR,
        PORTS_AGAIN,
        check_account_port_identity_survives_finalize,
    )


def test_m21_s2_a_failed_venue_dropped_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    _caught(
        monkeypatch,
        VenueRegistry,
        "finalize",
        FAILED_ANCHOR,
        DROP_FAILED,
        check_failed_venues_keep_their_seed_exposure,
    )


def test_m21_s3_a_failed_venue_not_unknown_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    _caught(
        monkeypatch,
        VenueRegistry,
        "finalize",
        UNKNOWN_ANCHOR,
        "pass",
        check_failed_venues_keep_their_seed_exposure,
    )


def test_m21_s4_a_raising_finisher_aborting_finalize_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _caught(
        monkeypatch,
        VenueRegistry,
        "_finish",
        RAISED_ANCHOR,
        "except ArithmeticError as error:",
        check_failed_venues_keep_their_seed_exposure,
        check_a_failed_venue_does_not_stop_the_others,
    )


def test_m21_s5_bundles_before_finalize_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    _caught(
        monkeypatch,
        VenueRegistry,
        "bundles",
        PHASE_ANCHOR,
        "pass",
        check_lanes_and_guard_are_refused_before_finalize,
    )


def test_m21_s6_a_second_finalize_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    _caught(
        monkeypatch,
        VenueRegistry,
        "finalize",
        ONCE_ANCHOR,
        "pass",
        check_finalize_runs_once,
    )


def test_m21_s7_a_shared_guard_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    _caught(
        monkeypatch,
        VenueRegistry,
        "finalize",
        SHARED_GUARD_ANCHOR,
        "pass",
        check_a_guard_shared_by_two_venues_fails_both,
        check_a_lane_returned_for_two_venues_fails_the_ready_holder,
    )


def test_m21_s9_the_finishers_read_while_staged_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _caught(
        monkeypatch,
        VenueRegistry,
        "finalize",
        READ_ANCHOR,
        READ_WHILE_STAGED,
        check_finalize_is_one_time_while_it_reads_its_finishers,
    )


def test_m21_s10_a_lane_outside_the_shared_part_check_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _caught(
        monkeypatch,
        VenueRegistry,
        "finalize",
        HELD_ANCHOR,
        GUARDS_ONLY,
        check_a_lane_returned_for_two_venues_fails_the_ready_holder,
    )


def test_m21_s8_failed_venues_unrecorded_at_start_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _caught(
        monkeypatch,
        VenueStart,
        "run",
        RECORDS_ANCHOR,
        "pass",
        check_a_failed_venue_does_not_stop_the_others,
    )


def test_m21_3_a_failed_venues_seed_dropped_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    _caught(
        monkeypatch,
        VenueAccountPort,
        "account",
        KEPT_ANCHOR,
        "return None",
        check_failed_venues_keep_their_seed_exposure,
    )


def test_m21_2_a_shared_governor_is_caught_on_the_staged_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check_account_port_identity_survives_finalize()
    install(monkeypatch, registry, "_governors", SHARED_ANCHOR, SHARED_GOVERNOR)
    assert_bites(check_account_port_identity_survives_finalize)
