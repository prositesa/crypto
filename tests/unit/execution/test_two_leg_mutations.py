"""MV23 mutations M23-1..M23-3 (.cache/mv-design/PLAN.md task MV23), each killed in the suite.

Every mutation rewrites the REAL source of one coordinator method in memory with exact anchors
(two_leg_support.install_mutant, the tests/hardening/h1/support.py pattern: a missing or ambiguous
anchor is MutantNotAppliedError, never an AssertionError) and puts it in place with monkeypatch;
nothing on disk changes. Each test first runs its killing scenario on the real product (it
passes), then on the mutant, where one of the scenario's own assertions must fail in the call
phase (two_leg_support.assert_bites).

    M23-1 the unwind waits for a brain: the shortfall unwind asks the pair's TWO_LEG authority
          first -> the brains go away after the first leg (test_two_leg, unwind without a brain)
    M23-2 the coupled close missing: an observed external reduction no longer closes the pair
          -> ADL on one leg (test_two_leg, coupled close after ADL)
    M23-3 the second leg sized by the order rather than the fill -> a partial first leg
          (test_two_leg, second leg sized by the fill)
"""

import pytest

from tests.unit.execution import test_two_leg as scenarios
from tests.unit.execution.two_leg_support import assert_bites, install_mutant
from trader.execution import two_leg


def test_m23_1_the_unwind_waits_for_a_brain(monkeypatch: pytest.MonkeyPatch) -> None:
    scenario = scenarios.scenario_unwind_without_a_brain
    scenario()
    send = "await self._reduce(pair, index, quantity, WriteKind.UNWIND)"
    install_mutant(
        monkeypatch,
        two_leg,
        "TwoLegCoordinator._unwind",
        [
            (
                send,
                f"self._authority.valid(pair.plan.trade_ref, self._clock.now_utc_ns()) and {send}",
            )
        ],
    )
    assert_bites(scenario)


def test_m23_2_the_coupled_close_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    scenario = scenarios.scenario_coupled_close_after_adl
    scenario()
    install_mutant(
        monkeypatch,
        two_leg,
        "TwoLegCoordinator._watch",
        [("if self._broken(pair, views):", "if False:")],
    )
    assert_bites(scenario)


def test_m23_3_the_second_leg_sized_by_the_order(monkeypatch: pytest.MonkeyPatch) -> None:
    scenario = scenarios.scenario_second_leg_sized_by_the_fill
    scenario()
    install_mutant(
        monkeypatch,
        two_leg,
        "TwoLegCoordinator._second_leg",
        [
            (
                "await self._enter(pair, follow_index, lead.entered)",
                "await self._enter(pair, follow_index, follow.plan.quantity)",
            )
        ],
    )
    assert_bites(scenario)
