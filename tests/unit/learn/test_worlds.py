"""LE1 required seeded-world controls; entirely synthetic, no measured performance claim.

Sizing (PLAN LE1 Tests and sections 14 and 18, ``support/sizes.py``): the gate runs 400
repetitions of the THROTTLE-level Siegmund check and of the EB null, each null stream watched after
every one of 100 observations; the thorough exit (the loaded Hypothesis profile ``thorough``, by
``HYPOTHESIS_PROFILE`` or ``--hypothesis-profile``) runs 4,000, watches each stream for 500
observations (the window of the plan's COMPUTED negative-control figure, 0.39 within 500 trades)
and adds the two ARL0 2,000 OFF detectors. Their h values stay pinned at every level by the golden
table in test_seq.py.
"""

import os
import subprocess
import sys
from decimal import Decimal, localcontext
from itertools import islice
from pathlib import Path

import pytest

from tests.conftest import HYPOTHESIS_PROFILE_ENV, PROJECT_ROOT
from tests.unit.learn.support.sizes import (
    GATE_SIZES,
    THOROUGH_SIZES,
    WorldSizes,
    active_world_sizes,
    world_sizes,
)
from tests.unit.learn.support.worlds import clustered, gaussian, null_x
from trader_domain.learn_seq import CusumState, EbEProcess
from trader_domain.learn_stats import LEARN_CTX, design_effect, n_eff

D = Decimal
_SIZES = active_world_sizes()
_REPS = _SIZES.repetitions
_HORIZON = _SIZES.eb_null_horizon
_SIZE_ID = f"reps{_SIZES.repetitions}-looks{_SIZES.eb_null_horizon}-off{len(_SIZES.off_detectors)}"
_COLLECT_TIMEOUT_S = 300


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
    assert D(eb_crosses) / D(_REPS) <= _SIZES.eb_null_limit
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


def test_siegmund_arl_gaussian_world_with_required_repetitions() -> None:
    prototype = CusumState.register(
        mu_ref=D("0.1"), mu_bad=D("-0.05"), sigma_ref=D("1.3"), arl0=D(600)
    )
    mean = _mean_run_length(prototype, trial="arl", horizon=12_000)
    assert abs(mean - 600) / 600 <= _SIZES.siegmund_tolerance


@pytest.mark.parametrize("profile", ["dev", "ci", "gate", "thorough", None], ids=str)
def test_gate_and_thorough_sizes_are_the_planned_ones(profile: str | None) -> None:
    planned = (
        WorldSizes(4000, D("0.07"), D("0.06"), 500, ((D("-0.05"), "slow"), (D("-0.5"), "fast")))
        if profile == "thorough"
        else WorldSizes(400, D("0.20"), D("0.08"), 100, ())
    )
    assert world_sizes(profile) == planned
    assert planned in (GATE_SIZES, THOROUGH_SIZES)


@pytest.mark.parametrize("sizes", [_SIZES], ids=[_SIZE_ID])
def test_the_active_sizes_follow_the_loaded_profile(sizes: WorldSizes) -> None:
    # The id names the sizes in force, so a collection shows which run this is.
    assert sizes == active_world_sizes()


def test_the_exit_option_alone_selects_the_thorough_sizes_and_both_off_detectors() -> None:
    # The AR-P-04 exit invocation passes --hypothesis-profile=thorough and sets no variable.
    environment = {
        name: value for name, value in os.environ.items() if name != HYPOTHESIS_PROFILE_ENV
    }
    environment["PYTHONUTF8"] = "1"
    done = subprocess.run(
        [
            sys.executable, "-m", "pytest", str(Path(__file__)), "-p", "no:cacheprovider", "-q",
            "--collect-only", "--hypothesis-profile=thorough",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        cwd=PROJECT_ROOT,
        env=environment,
        timeout=_COLLECT_TIMEOUT_S,
    )  # fmt: skip
    assert done.returncode == 0, f"{done.stdout[-3000:]}\n{done.stderr[-2000:]}"
    collected = {line.split("::", 1)[1] for line in done.stdout.splitlines() if "::" in line}
    assert {
        "test_the_active_sizes_follow_the_loaded_profile[reps4000-looks500-off2]",
        "test_off_detectors_have_required_gaussian_arl[bad_mean0-slow]",
        "test_off_detectors_have_required_gaussian_arl[bad_mean1-fast]",
    } <= collected


if _SIZES.off_detectors:  # Defined only at the thorough exit: a gate skip would be unapproved.

    @pytest.mark.parametrize(("bad_mean", "tag"), _SIZES.off_detectors)
    def test_off_detectors_have_required_gaussian_arl(bad_mean: Decimal, tag: str) -> None:
        prototype = CusumState.register(
            mu_ref=D("0.1"), mu_bad=bad_mean, sigma_ref=D("1.3"), arl0=D(2000)
        )
        mean = _mean_run_length(prototype, trial=f"arl-off-{tag}", horizon=40_000)
        assert abs(mean - 2000) / 2000 <= _SIZES.siegmund_tolerance
