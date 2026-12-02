"""Ordinary input regressions for the approved 2026-11-26 learning amendments."""

from decimal import Decimal

from tests.unit.learn import test_learn_admission as admission
from tests.unit.learn import test_learn_gate as gate
from trader_domain.learn_admission import AdmissionRefusal
from trader_domain.learn_gate import GateRefusal, PaperRefusal

D = Decimal


def test_a_change_point_never_excuses_disagreeing_window_signs() -> None:
    result = gate.verdict(
        gate.study(), long_mean=D("-0.5"), change_point=gate.change("6")
    )
    assert result.refusals == (GateRefusal.ROBUSTNESS_FAILED,)


def test_any_estimate_use_doubles_the_s1_sample_floor() -> None:
    result = gate.verdict(gate.study(), estimate_share=D("0.1"))
    assert result.min_obs == 200
    assert result.refusals == (GateRefusal.N_EFF_BELOW_FLOOR,)


def test_estimate_use_also_doubles_the_s2_sample_floors() -> None:
    policy = gate.policy(s1_min_obs=60)
    prior = gate.verdict(gate.study(), gate=policy, estimate_share=D(1))
    assert prior.passed
    result = gate.paper_verdict(gate.paper(), gate=policy, s1=prior)
    assert result.refusals == (
        PaperRefusal.TRADES_BELOW_FLOOR,
        PaperRefusal.N_EFF_BELOW_FLOOR,
    )


def test_three_off_rollback_demote_events_share_one_retirement_counter() -> None:
    history = (
        admission.setback("OFF", "chg-1", admission.NOW - 90 * gate.DAY_NS),
        admission.setback("ROLLBACK", "chg-2", admission.NOW - 60 * gate.DAY_NS),
        admission.setback("DEMOTE", "chg-3", admission.NOW - 30 * gate.DAY_NS),
    )
    result = admission.admit(setbacks=history)
    assert (result.retire_lineage, result.setbacks_in_window) == (True, 3)
    assert result.refusals == (AdmissionRefusal.LINEAGE_RETIRED,)
