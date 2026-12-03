"""P5 H4 tripwire mutations: each one weakens Recon or its repairs in memory, and an H4
property check of this package must then fail.

Owner document: .cache/p5-design/PLAN.md task H4 ("At least 6 new mutations") and AMENDMENT 5
section 5 E3 (mutations "gps treated as D14" and "gps exempted without sbox SENT"). Written
by a non-author of Recon.

Every mutant is an executed copy of the REAL source text of ``trader.recon.recon`` or
``trader.recon.repairs`` with one anchored replacement (``MutantNotAppliedError`` when the anchor
is missing or ambiguous, never an AssertionError, so a stale anchor cannot pass for a kill).
Nothing on disk changes. Each test runs the H4 scenario on the real module first (it must
pass), then on the mutant, where the same scenario's property checks must raise.

Mutations (ids for the H5 table; each killed by the scenario named):
    H4-M01 recon._capture: a failed read is captured as a complete empty read (flat)
           -> failed_full(positions)                      [fail closed]
    H4-M02 recon._combined: a failed per-instrument read is skipped, the rest kept
           -> failed_quick                                 [fail closed]
    H4-M03 recon._sent_bindings: sbox UNKNOWN taken as SENT
           -> unadopted_gps(UNKNOWN)                       [AMENDMENT 5, sbox view]
    H4-M04 recon._sent_bindings: a guard id exempted without sbox SENT ("gps exempted without
           sbox SENT")                -> unadopted_gps(NEVER_SENT)
    H4-M05 recon._GUARD_ROLES without gps ("gps treated as D14")
           -> adopted_gps                                  [GUARD_BACKSTOP adoption]
    H4-M06 recon._settle: an inconsistent FULL run keeps the stable count
           -> failed_full(working_algos)                  [fail closed / M5-46]
    H4-M07 recon._run_pass: the N13 sweep repeats on every pass of one D14 episode
           -> unadopted_gps(NEVER_SENT)                    [idempotent]
    H4-M08 recon._algo_lookups: no by-id resolve of a stop that left the open store (S6)
           -> catalogue stop_hit_in_gap                   [convergence within 3 passes]
    H4-M09 recon._segment: history cursors move past a failed userTrades read
           -> outage_over_a_stop                           [fail closed / convergence]
    H4-M10 recon._hand_void: the LiveAuthorization void handed on at every read
           -> catalogue funds_access_permission           [idempotent]
    H4-M11 repairs._protective: a PROTECT proposal closes the position instead
           -> catalogue durability_lost_stop_row          [never flatten on drift]
    H4-M12 repairs.cancel_by_client_id: a cancel's dispatch key differs per call
           -> catalogue durability_orphan_entry           [idempotent]
"""

import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.hardening.h4 import drift
from tests.hardening.h4 import test_failed_reads as failed
from tests.hardening.h4 import test_guard_backstop as guard
from tests.hardening.h4.catalogue import BY_NAME, check_properties, observe
from tests.hardening.h4.drift import Make, h4_rig

RECON: Final = "src/trader/recon/recon.py"
REPAIRS: Final = "src/trader/recon/repairs.py"
RIG: Final = Path(drift.__file__).resolve()
"""The rig's own sanity asserts (a pass ran, one stop rests, a close was trustworthy) live
here; a mutant that only trips one of them has not broken an H4 property."""

Scenario = Callable[[Make], None]


class MutantNotAppliedError(LookupError):
    """A mutation anchor is missing or ambiguous: never an AssertionError, so a broken mutant
    cannot pass for a property failure."""


def _replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise MutantNotAppliedError(old)
    return source.replace(old, new)


def mutant(monkeypatch: pytest.MonkeyPatch, label: str, old: str, new: str) -> ModuleType:
    """An executed copy of the real module text with one replacement; the file is untouched."""
    path = PROJECT_ROOT / label
    source = _replace_once(path.read_text(encoding="utf-8"), old, new)
    name = "h4_mutant_" + path.stem
    module = ModuleType(name)
    module.__file__ = str(path)
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source, str(path), "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def _raised_at(error: BaseException) -> tuple[Path, int]:
    trace = error.__traceback__
    assert trace is not None
    while trace.tb_next is not None:
        trace = trace.tb_next
    return Path(trace.tb_frame.f_code.co_filename).resolve(), trace.tb_lineno


def assert_bites(scenario: Scenario, make: Make) -> None:
    """The scenario passes on the real Recon, and an H4 property fails on the mutant: the
    failing assert is a property or scenario check, never one of the rig's sanity asserts."""
    scenario(h4_rig)
    try:
        scenario(make)
    except AssertionError as error:
        where, line = _raised_at(error)
        if where == RIG:
            pytest.fail(f"the mutant only tripped the rig at drift.py:{line}, not an H4 property")
        return
    pytest.fail("the H4 property held on the mutant: this tripwire does not bite")


def _catalogue(name: str) -> Scenario:
    def scenario(make: Make) -> None:
        check_properties(observe(BY_NAME[name], make))

    return scenario


def _recon(monkeypatch: pytest.MonkeyPatch, old: str, new: str) -> Make:
    return partial(h4_rig, recon_module=mutant(monkeypatch, RECON, old, new))


def _repairs(monkeypatch: pytest.MonkeyPatch, old: str, new: str) -> Make:
    return partial(h4_rig, repairs_module=mutant(monkeypatch, REPAIRS, old, new))


_SENT_ASK: Final = "                if await self._sent_status.sent(binding) is True:\n"


def test_m01_a_failed_read_captured_as_flat_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    make = _recon(
        monkeypatch,
        "        result = _dedupe(result)\n        outcome = result.outcome\n",
        "        if not result.outcome.data_trustworthy:\n"
        "            result = VenueResult(_accepted(), ())\n"
        "        result = _dedupe(result)\n        outcome = result.outcome\n",
    )
    assert_bites(lambda m: failed.failed_full("positions", "RETRYABLE_503", make=m), make)


def test_m02_a_skipped_per_instrument_failure_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    # d480a92ff6 carries the gate-read clock receipts on the failed result; the guard is unchanged.
    make = _recon(
        monkeypatch,
        "                return VenueResult(result.outcome, None, clock_receipts=receipts)\n"
        "            rows.extend(result.snapshot)\n",
        "                continue\n            rows.extend(result.snapshot)\n",
    )
    assert_bites(failed.failed_quick, make)


def test_m03_sbox_unknown_taken_as_sent_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    make = _recon(
        monkeypatch,
        _SENT_ASK,
        "                if await self._sent_status.sent(binding) is not False:\n",
    )
    assert_bites(lambda m: guard.unadopted_gps(answer=None, make=m), make)


def test_m04_gps_exempted_without_sbox_sent_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    make = _recon(monkeypatch, _SENT_ASK, "                if binding.role in _GUARD_ROLES:\n")
    assert_bites(lambda m: guard.unadopted_gps(answer=False, make=m), make)


def test_m05_gps_treated_as_d14_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    make = _recon(
        monkeypatch,
        "_GUARD_ROLES: Final = frozenset({ClientIdRole.GPS, ClientIdRole.GFL, ClientIdRole.GFD})",
        "_GUARD_ROLES: Final = frozenset({ClientIdRole.GFL, ClientIdRole.GFD})",
    )
    assert_bites(guard.adopted_gps, make)


def test_m06_a_stable_count_kept_across_a_failed_read_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make = _recon(
        monkeypatch,
        "                self._consecutive_consistent += 1\n"
        "            else:\n"
        "                self._consecutive_consistent = 0\n",
        "                self._consecutive_consistent += 1\n",
    )
    assert_bites(lambda m: failed.failed_full("working_algos", "INDETERMINATE_5XX", make=m), make)


def test_m07_a_repeated_n13_sweep_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    make = _recon(monkeypatch, "        self._n13_done.update(completed)\n", "        pass\n")
    assert_bites(lambda m: guard.unadopted_gps(answer=False, make=m), make)


def test_m08_a_stop_never_resolved_by_id_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    make = _recon(
        monkeypatch,
        "        if working is None:\n            return\n",
        "        if True:\n            return\n",
    )
    assert_bites(_catalogue("stop_hit_in_gap"), make)


def test_m09_a_cursor_moved_past_a_failed_read_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    # The Recon H4-D1/H4-D2 fix gates the history cursors on their own complete reads
    # (userTrades, allOrders, allAlgoOrders, forceOrders) inside the FULL branch, apart from the
    # income cursor; the mutant drops that gate, so the cursors move past the failed userTrades.
    make = _recon(
        monkeypatch,
        "            if all(row is not None and row.complete for row in window):\n",
        "            if True:\n",
    )
    assert_bites(failed.outage_over_a_stop, make)


def test_m10_a_void_handed_on_every_read_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    make = _recon(
        monkeypatch,
        "            self._live_void.void(venue_id=self._venue, report_id=report_id, "
        "reason=reason)\n        self._void_handed = True\n",
        "            self._live_void.void(venue_id=self._venue, report_id=report_id, "
        "reason=reason)\n",
    )
    assert_bites(_catalogue("funds_access_permission"), make)


def test_m11_a_protect_that_flattens_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    make = _repairs(
        monkeypatch,
        "        if action.kind is RepairKind.PROTECT:\n",
        "        if action.kind is not RepairKind.PROTECT:\n",
    )
    assert_bites(_catalogue("durability_lost_stop_row"), make)


def test_m12_a_cancel_key_that_changes_per_call_is_caught(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make = _repairs(
        monkeypatch,
        "                dispatch_key=DispatchKey(intent, purpose, attempt, _slice(cid)),\n",
        "                dispatch_key=DispatchKey(intent, purpose, attempt, "
        "_slice(cid) + len(self.log)),\n",
    )
    assert_bites(_catalogue("durability_orphan_entry"), make)


def test_a_missing_anchor_is_never_a_kill(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(MutantNotAppliedError):
        mutant(monkeypatch, RECON, "this text is not in recon.py", "")
    with pytest.raises(MutantNotAppliedError):
        mutant(monkeypatch, REPAIRS, "        ", "")  # ambiguous: many occurrences
