"""Ordinary input regressions for the approved 2026-11-26 learning amendments."""

from decimal import Decimal

from tests.unit.learn import test_learn_admission as admission
from tests.unit.learn import test_learn_gate as gate
from trader_domain.learn_admission import AdmissionRefusal
from trader_domain.learn_gate import GateRefusal, PairedEpisode, PaperRefusal

D = Decimal
DAY_NS = 86_400_000_000_000


def test_disagreeing_window_signs_wait_without_an_exception() -> None:
    result = gate.verdict(gate.study(), long_mean=D("-0.5"))
    assert result.refusals == (GateRefusal.ROBUSTNESS_FAILED,)


def test_any_estimate_use_doubles_the_s1_sample_floor() -> None:
    result = gate.verdict(gate.study(), uses_estimate_features=True)
    assert result.min_obs == 200
    assert result.refusals == (GateRefusal.N_EFF_BELOW_FLOOR,)


def test_estimate_use_also_doubles_the_s2_sample_floors() -> None:
    policy = gate.policy(s1_min_obs=60)
    prior = gate.verdict(gate.study(), gate=policy, uses_estimate_features=True)
    assert prior.passed
    result = gate.paper_verdict(gate.paper(), gate=policy, s1=prior)
    assert result.refusals == (
        PaperRefusal.TRADES_BELOW_FLOOR,
        PaperRefusal.N_EFF_BELOW_FLOOR,
    )


def test_three_off_rollback_demote_events_share_one_retirement_counter() -> None:
    history = (
        admission.setback("OFF", "chg-1", admission.NOW - 90 * DAY_NS),
        admission.setback("ROLLBACK", "chg-2", admission.NOW - 60 * DAY_NS),
        admission.setback("DEMOTE", "chg-3", admission.NOW - 30 * DAY_NS),
    )
    offset = admission.NOW - 10 * DAY_NS
    fresh = gate.verdict(
        [
            PairedEpisode(**(row.model_dump() | {"at_ns": row.at_ns + offset}))
            for row in gate.study()
        ]
    )
    assert fresh.passed
    result = admission.admit(setbacks=history, s1=fresh)
    assert (result.retire_lineage, result.setbacks_in_window) == (True, 3)
    assert result.refusals == (AdmissionRefusal.LINEAGE_RETIRED,)
