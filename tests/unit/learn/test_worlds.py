"""LE1 required seeded-world controls; entirely synthetic, no measured performance claim.

Sizing (PLAN LE1 Tests and section 14): the gate runs 400 repetitions of the THROTTLE-level
Siegmund check and of the EB null; the thorough exit (``HYPOTHESIS_PROFILE=thorough``, the
repository's AR-P-04 exit profile) runs 4,000 and adds the two ARL0 2,000 OFF detectors, whose
gate-scale run alone measured about 50 s per leg on the laptop. Their h values stay pinned at
every level by the deterministic golden table in test_seq.py.
"""

import os
from decimal import Decimal, localcontext
from itertools import islice

import pytest

from tests.conftest import HYPOTHESIS_PROFILE_ENV
from tests.unit.learn.support.worlds import clustered, gaussian, null_x
from trader_domain.learn_seq import CusumState, EbEProcess
from trader_domain.learn_stats import LEARN_CTX, design_effect, n_eff

D = Decimal
_THOROUGH = os.environ.get(HYPOTHESIS_PROFILE_ENV) == "thorough"
_REPS = 4000 if _THOROUGH else 400
_HORIZON = 100
_OFF_DETECTORS = ((D("-0.05"), "slow"), (D("-0.5"), "fast")) if _THOROUGH else ()


def test_synthetic_world_is_repeatable_and_explicitly_bounded_in_x() -> None:
    assert tuple(islice(gaussian(7, trial="repeat"), 8)) == tuple(
        islice(gaussian(7, trial="repeat"), 8)
    )
    assert all(0 <= value <= 1 for value in islice(null_x(7, trial="bound"), 500))


def test_clustered_world_effective_count_matches_analytic_design_effect() -> None:
    values, clusters = clustered(7, groups=400, per_group=6, correlation=D("0.6"))
    effect = design_effect(values, clusters)
    assert effect is not None
    effective = n_eff((D(1),) * len(values), deff=effect, hac=D(1))
    assert effective is not None
    expected = D(len(values)) / (1 + D(5) * D("0.6"))
    assert abs(effective - expected) / expected <= D("0.1")


def test_eb_null_false_cross_and_naive_every_look_negative_control() -> None:
    eb_crosses = naive_crosses = 0
    for repetition in range(_REPS):
        state = EbEProcess(alpha=D("0.05"))
        total = total2 = D(0)
        eb_seen = naive_seen = False
        for index, x in enumerate(islice(null_x(179, trial=f"null-{repetition}"), _HORIZON), 1):
            state = state.update(x)
            eb_seen = eb_seen or state.crossed()
            r = 6 * x - 3
            total += r
            total2 += r * r
            if index >= 2:
                with localcontext(LEARN_CTX):
                    n = D(index)
                    mean = total / n
                    variance = max(D(0), (total2 - total * total / n) / (n - 1))
                    naive_seen = naive_seen or mean - D("1.2816") * (variance / n).sqrt() > 0
        eb_crosses += int(eb_seen)
        naive_crosses += int(naive_seen)
    limit = D("0.06") if _REPS == 4000 else D("0.08")
    assert D(eb_crosses) / D(_REPS) <= limit
    assert D(naive_crosses) / D(_REPS) > D("0.20")


def _mean_run_length(prototype: CusumState, *, trial: str, horizon: int) -> Decimal:
    total = 0
    censored = 0
    for repetition in range(_REPS):
        state = prototype
        stream = gaussian(827, trial=f"{trial}-{repetition}", mean=D("0.1"), sd=D("1.3"))
        for count, value in enumerate(islice(stream, horizon), 1):
            state = state.update(value)
            if state.alarm:
                total += count
                break
        else:
            censored += 1
            total += horizon
    assert censored == 0
    return D(total) / D(_REPS)


_TOLERANCE = D("0.07") if _THOROUGH else D("0.20")


def test_siegmund_arl_gaussian_world_with_required_repetitions() -> None:
    prototype = CusumState.register(
        mu_ref=D("0.1"), mu_bad=D("-0.05"), sigma_ref=D("1.3"), arl0=D(600)
    )
    mean = _mean_run_length(prototype, trial="arl", horizon=12_000)
    assert abs(mean - 600) / 600 <= _TOLERANCE


def test_gate_and_thorough_sizes_are_the_planned_ones() -> None:
    assert (_REPS, len(_OFF_DETECTORS)) == ((4000, 2) if _THOROUGH else (400, 0))
    assert _TOLERANCE == (D("0.07") if _THOROUGH else D("0.20"))


if _THOROUGH:  # Defined only at the thorough exit: a gate skip would be an unapproved skip.

    @pytest.mark.parametrize(("bad_mean", "tag"), _OFF_DETECTORS)
    def test_off_detectors_have_required_gaussian_arl(bad_mean: Decimal, tag: str) -> None:
        prototype = CusumState.register(
            mu_ref=D("0.1"), mu_bad=bad_mean, sigma_ref=D("1.3"), arl0=D(2000)
        )
        mean = _mean_run_length(prototype, trial=f"arl-off-{tag}", horizon=40_000)
        assert abs(mean - 2000) / 2000 <= _TOLERANCE
