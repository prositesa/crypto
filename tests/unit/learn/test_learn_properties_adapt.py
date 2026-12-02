"""LE10 gate-scale seeded worlds CC1, CC2, MT1 and IND1 (PLAN LE10 Tests, gate scale).

Entirely synthetic: every stream comes from ``support/worlds.py`` (``random.Random(seed)`` with
fixed integer seeds, test side only) and enters the existing S1 path as exact Decimal text:
``paired_x`` with the PLAN section 7 values (``learn.gate.fdr_alpha`` 0.10, ``lambda_cap`` 0.75,
``clip_R`` 3), one ``EbEProcess`` per study at the e-LOND level ``alpha_j`` that
``ELondBudget.next_level`` gives, and ``ELondBudget.advance`` for a family of cells. A control
proves that this kernel loop is the very process ``evaluate_study`` builds. Every rate below is
counted from the actual run, and every case has a named mutant that turns its assertion RED.

Cost. ``support/sizes.py`` (read only) and PLAN section 14 hold the gate to about 50,000 kernel
updates per leg and send larger Monte Carlo runs to the thorough exit. Two measures keep it:

* Exact pruning. Every watched stream stops at its first crossing, or as soon as its log-e
  cannot reach the threshold in the looks left. The bound is sound for this kernel: an update
  adds at most lambda/2 (x <= 1, null mean 1/2, penalty >= 0), and every later lambda is at most
  min(cap, sqrt(2 ln(2/alpha) / ((1/4 + RSS_t) ln(k+1)))) because the residual sum RSS never
  decreases. A control checks the bound on full real paths, and its halved mutant fails there.
* Profile sizes. CC1 runs the profile's full repetitions (400 at the gate) at the gate EB null
  horizon of 100 looks. CC2, MT1 and IND1 run a gate share (80 studies, 3 families of 200 cells,
  40 worlds) and ten times that at the thorough exit (``_SCALE``). CC2's tolerance is
  max(0.05, z99.5 x binomial SE of the computed figure): the PLAN's +/-0.05 holds at the thorough
  800 studies, the gate 80 accept the SE-justified wider band. MT1's gate families answer the
  multiplicity question only coarsely; its 30 thorough families carry the full-size check.

Measured on the Windows host (2026-11-12, gate profile, 300-420 us per EB update with its
stream): 56,670 EB updates for the whole file, CC1 21,832 (of 40,000 unpruned), pruning control
800, CC2 10,916, kernel control 600, MT1 15,507 (split 4,735, level not decayed 9,217, LM08
1,503, window 52), IND1 7,015 (by episode 1,161, rho 0 control 3,005, LM07 2,849). The earlier
version spent 112,000 updates plus 20,000 e-LOND advances. The file is about 13 percent above
the 50,000 figure; LE1's own null control in ``test_worlds.py`` adds 40,000 more, so the lane
total per leg still needs the owner's budget decision.
Measured gate rates: CC1 e-process 3/400 (streams 165, 322, 352), naive LCB 205/400; CC2 power
0.55 against the computed 0.578 (tolerance 0.142), unsplit 0.9125; MT1 split 0/3, level not
decayed 1/3, LM08 3/3; IND1 by episode 0/40, rho 0 control 1/40, LM07 7/40.

The plan's paired SIM medians (110 observations at sd(d) 0.5R) are not this kernel's; the CC2
figure is therefore computed analytically for this kernel, not copied from the plan table.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from decimal import Decimal, localcontext
from functools import cache
from itertools import islice
from math import exp, log, sqrt
from statistics import NormalDist
from typing import Final

from tests.unit.learn.support.sizes import GATE_SIZES, active_world_sizes
from tests.unit.learn.support.worlds import clustered, gaussian, uniform
from trader_domain.brain_pack import RegimeBucket
from trader_domain.learn_adapt import ParamSpec
from trader_domain.learn_gate import (
    DAY_NS,
    GatePolicy,
    GridPoint,
    LoosenEvidence,
    PairedEpisode,
    evaluate_study,
    paired_x,
)
from trader_domain.learn_seq import EbEProcess, ELondBudget
from trader_domain.learn_stats import LEARN_CTX, Z90, bounds, quantize
from trader_domain.learn_vocab import Direction

D = Decimal
_SIZES: Final = active_world_sizes()
_REPS: Final = _SIZES.repetitions
_SCALE: Final = _REPS // GATE_SIZES.repetitions
"""1 at the gate, 10 at the thorough exit."""
_HORIZON: Final = GATE_SIZES.eb_null_horizon
"""CC1 watches 100 looks in both profiles; the thorough 500 window is LE1's own control."""
# PLAN section 7 learn.gate.* values (H class, LE10).
_FDR_ALPHA: Final = D("0.10")
_LAMBDA_CAP: Final = D("0.75")
_CLIP_R: Final = D(3)
_ALPHA_1: Final = ELondBudget(alpha=_FDR_ALPHA).next_level
_CHAMPION_SD: Final = D("1.3")
# PLAN LE10 Tests (gate scale) limits.
_CC1_LIMIT: Final = D("0.08")
_CC1_NAIVE_FLOOR: Final = D("0.20")
_CC2_TOLERANCE: Final = 0.05
_MT1_LIMIT: Final = D("0.10")
_IND1_LIMIT: Final = D("0.07")
# CC2: paired step +0.20R at sd(d) 0.5R (PLAN 5.5 table, lower end of 0.5-0.8R); the declared
# n lies inside the plan's "about 110-200" observations.
_CC2_MEAN: Final = D("0.20")
_CC2_SD: Final = D("0.5")
_CC2_STUDIES: Final = 80 * _SCALE
_DECLARED_N: Final = 150
_SIEGMUND_RHO: Final = 0.5826
"""Siegmund's discrete-overshoot constant (-zeta(1/2)/sqrt(2 pi)) of a Gaussian random walk."""
_Z995: Final = NormalDist().inv_cdf(0.995)
# MT1: 200 independent null cells per family through one ELondBudget; each cell is watched for
# _CELL_LOOKS looks, enough for the last position's threshold to be reachable (asserted).
_CELLS: Final = 200
_CELL_LOOKS: Final = 40
_FAMILIES: Final = 3 * _SCALE
# IND1: rho 0.6 within a cluster of 10 trades; one episode is one cluster (PLAN C10).
_IND1_RHO: Final = D("0.6")
_IND1_SD: Final = D("1.9")
_IND1_EPISODES: Final = 40
_IND1_TRADES: Final = 10
_IND1_TRADE_HORIZON: Final = 100
_IND1_WORLDS: Final = 40 * _SCALE
_PRUNE_MARGIN: Final = 1e-6
_NORMAL: Final = NormalDist()


def _rate(count: int, total: int) -> Decimal:
    return D(count) / D(total)


def _two_point(seed: int, *, trial: str) -> Iterator[Decimal]:
    """The 0R null of maximal variance: d = +clip_R or -clip_R with equal probability."""
    for u in uniform(seed, trial=trial, purpose="two-point-sign"):
        yield _CLIP_R if u < 0.5 else -_CLIP_R


def _paired(
    seed: int, *, trial: str, d_stream: Iterable[Decimal]
) -> Iterator[tuple[Decimal, Decimal]]:
    """(R_variant, R_champion) with the champion's own R drawn and R_variant = R_champion + d."""
    champions = gaussian(seed, trial=f"{trial}-champion", sd=_CHAMPION_SD)
    for champion, d in zip(champions, d_stream, strict=False):
        with localcontext(LEARN_CTX):
            yield champion + d, champion


def _x(pair: tuple[Decimal, Decimal]) -> Decimal:
    return paired_x(pair[0], pair[1], clip_r=_CLIP_R)


def _null_pairs(seed: int, trial: str) -> Iterator[tuple[Decimal, Decimal]]:
    return _paired(seed, trial=trial, d_stream=_two_point(seed, trial=trial))


def _process(alpha: Decimal = _ALPHA_1) -> EbEProcess:
    return EbEProcess(alpha=alpha, lambda_cap=_LAMBDA_CAP)


def _ln(value: Decimal) -> Decimal:
    with localcontext(LEARN_CTX):
        return value.ln()


def _log_threshold(level: Decimal) -> Decimal:
    with localcontext(LEARN_CTX):
        return (1 / level).ln()


def _gain_bound(state: EbEProcess, *, horizon: int, halved: bool = False) -> float:
    """Largest log-e growth still possible over the looks left (module docstring)."""
    rest = 0.25 + float(state.residual_square_sum)
    two_ln = 2 * log(2 / float(state.alpha))
    cap = float(state.lambda_cap)
    total = sum(
        min(cap, sqrt(two_ln / (rest * log(k + 1))))
        for k in range(state.observations + 1, horizon + 1)
    )
    return total / (4 if halved else 2)


@dataclass(frozen=True, slots=True)
class _Watch:
    best: Decimal
    """The largest log-e seen; under pruning, the largest before the stream was abandoned."""
    reached: bool
    looks: int


def _watch(
    xs: Iterable[Decimal], *, level: Decimal, horizon: int, log_threshold: Decimal
) -> _Watch:
    """Every-look monitoring of one study at ``level``, stopped once the answer is certain."""
    state = _process(level)
    best = state.log_e
    target = quantize(log_threshold)
    for x in islice(xs, horizon):
        state = state.update(x)
        best = max(best, state.log_e)
        if quantize(best) >= target:
            return _Watch(best, reached=True, looks=state.observations)
        gain = _gain_bound(state, horizon=horizon)
        if float(state.log_e) + gain + _PRUNE_MARGIN < float(log_threshold):
            break
    return _Watch(best, reached=False, looks=state.observations)


@dataclass(frozen=True, slots=True)
class _NullRun:
    eb_rate: Decimal
    lcb_rate: Decimal
    crossing: tuple[int, ...]
    """Repetitions whose e-process crossed alpha_1."""
    updates: int


def _cc1_trial(repetition: int) -> str:
    return f"cc1-{repetition}"


@cache
def _cc1() -> _NullRun:
    lcb_crosses = updates = 0
    crossing: list[int] = []
    for repetition in range(_REPS):
        pairs = list(islice(_null_pairs(1401, _cc1_trial(repetition)), _HORIZON))
        watch = _watch(
            map(_x, pairs), level=_ALPHA_1, horizon=_HORIZON, log_threshold=_log_threshold(_ALPHA_1)
        )
        updates += watch.looks
        if watch.reached:
            crossing.append(repetition)
        # LM05: the fixed-n one-sided LCB90 of mean d, re-checked after every observation
        # until its first (false) promotion.
        total = total2 = D(0)
        for count, pair in enumerate(pairs, 1):
            with localcontext(LEARN_CTX):
                d = pair[0] - pair[1]
                total += d
                total2 += d * d
                if count >= 2:
                    n = D(count)
                    mean = total / n
                    variance = max(D(0), (total2 - total * total / n) / (n - 1))
                    if bounds(mean, (variance / n).sqrt(), z=Z90).lower > 0:
                        lcb_crosses += 1
                        break
    return _NullRun(
        _rate(len(crossing), _REPS), _rate(lcb_crosses, _REPS), tuple(crossing), updates
    )


def test_cc1_every_observation_monitoring_keeps_false_promotion_within_limit() -> None:
    run = _cc1()
    assert D("0.05") == _ALPHA_1
    assert run.updates <= _REPS * _HORIZON
    assert run.eb_rate <= _CC1_LIMIT


def test_cc1_mutant_lm05_naive_repeated_fixed_n_test_breaks_the_limit() -> None:
    # Same streams, the e-process swapped for the fixed-n LCB re-checked after every look.
    run = _cc1()
    assert run.lcb_rate > _CC1_NAIVE_FLOOR
    assert run.lcb_rate > _CC1_LIMIT


def _full_path(repetition: int) -> list[EbEProcess]:
    state = _process()
    path = [state]
    for pair in islice(_null_pairs(1401, _cc1_trial(repetition)), _HORIZON):
        state = state.update(_x(pair))
        path.append(state)
    return path


def _bound_violations(path: list[EbEProcess], *, halved: bool) -> int:
    violations = 0
    for index, state in enumerate(path):
        later = max((after.log_e for after in path[index + 1 :]), default=state.log_e)
        gain = _gain_bound(state, horizon=_HORIZON, halved=halved)
        violations += int(float(later - state.log_e) > gain)
    return violations


def test_pruning_bound_holds_on_full_real_paths_and_keeps_every_outcome() -> None:
    run = _cc1()
    sample = sorted({*run.crossing, *range(5)})
    assert run.crossing  # the sample holds actual crossings, not only quiet streams
    halved_violations = 0
    for repetition in sample:
        path = _full_path(repetition)
        assert _bound_violations(path, halved=False) == 0
        halved_violations += _bound_violations(path, halved=True)
        crossed = any(state.crossed() for state in path[1:])
        assert crossed == (repetition in run.crossing)
    # Mutant: a bound half as wide is broken by the same real paths.
    assert halved_violations > 0


def _computed_power(*, level: Decimal) -> float:
    """First-passage probability by the declared n of the lambda-capped log-e random walk.

    With lambda at its cap c, each step adds c u - 4 psi(c) (u - m)^2 with u = d/(2 clip_R) ~
    N(m, s^2) (the clip is never reached at +0.20R +/- 0.5R). Brownian first passage over
    ln(1/level), shifted by Siegmund's overshoot rho x sd, gives the probability."""
    cap = float(_LAMBDA_CAP)
    psi = (-log(1 - cap) - cap) / 4
    m = float(_CC2_MEAN) / (2 * float(_CLIP_R))
    s = float(_CC2_SD) / (2 * float(_CLIP_R))
    drift = cap * m - 4 * psi * s * s
    variance = cap * cap * s * s + 32 * psi * psi * s**4
    boundary = log(1 / float(level)) + _SIEGMUND_RHO * sqrt(variance)
    spread = sqrt(variance * _DECLARED_N)
    direct = _NORMAL.cdf((drift * _DECLARED_N - boundary) / spread)
    reflected = _NORMAL.cdf((-drift * _DECLARED_N - boundary) / spread)
    return direct + exp(2 * drift * boundary / variance + log(reflected))


def _cc2_tolerance(computed: float) -> float:
    """PLAN's +/-0.05, widened only to the z99.5 binomial SE of the studies actually run."""
    return max(_CC2_TOLERANCE, _Z995 * sqrt(computed * (1 - computed) / _CC2_STUDIES))


@dataclass(frozen=True, slots=True)
class _PowerRun:
    power: float
    unsplit_power: float
    capped: bool
    updates: int


def _alternative_pairs(repetition: int) -> Iterator[tuple[Decimal, Decimal]]:
    trial = f"cc2-{repetition}"
    d_stream = gaussian(1402, trial=trial, mean=_CC2_MEAN, sd=_CC2_SD)
    return _paired(1402, trial=trial, d_stream=d_stream)


@cache
def _cc2() -> _PowerRun:
    found = unsplit = updates = 0
    capped = True
    unsplit_target = quantize(_log_threshold(_FDR_ALPHA))
    for repetition in range(_CC2_STUDIES):
        state = _process()
        unsplit_seen = False
        for pair in islice(_alternative_pairs(repetition), _DECLARED_N):
            state = state.update(_x(pair))
            updates += 1
            capped = capped and state.last_lambda == _LAMBDA_CAP
            # LM08 mutant level: the study tested at the unsplit FDR alpha, same capped path.
            unsplit_seen = unsplit_seen or state.crossed(alpha=_FDR_ALPHA)
            if state.crossed():
                found += 1
                break
            # Pruned against the lower (unsplit) threshold, so both counts stay exact.
            gain = _gain_bound(state, horizon=_DECLARED_N)
            if float(state.log_e) + gain + _PRUNE_MARGIN < float(unsplit_target):
                break
        unsplit += int(unsplit_seen)
    return _PowerRun(found / _CC2_STUDIES, unsplit / _CC2_STUDIES, capped, updates)


def test_cc2_power_at_plus_020r_within_declared_n_matches_the_computed_figure() -> None:
    run = _cc2()
    computed = _computed_power(level=_ALPHA_1)
    assert run.capped  # the computed figure's premise: lambda at its cap on every update
    assert _policy().s1_min_obs <= _DECLARED_N
    assert abs(run.power - computed) <= _cc2_tolerance(computed)


def test_cc2_mutant_lm08_unsplit_alpha_leaves_the_computed_figure() -> None:
    run = _cc2()
    computed = _computed_power(level=_ALPHA_1)
    assert abs(run.unsplit_power - computed) > _cc2_tolerance(computed)


def _policy() -> GatePolicy:
    return GatePolicy(
        policy_hash="cd" * 32,
        fdr_alpha=_FDR_ALPHA,
        lambda_cap=_LAMBDA_CAP,
        clip_r=_CLIP_R,
        s1_min_obs=100,
        s1_min_symbols=5,
        s1_min_regimes=2,
        s1_min_per_regime=20,
        s1_min_days=3,
        step_rel_max=D("0.20"),
        grid_steps=1,
        concentration_symbol=D("0.20"),
        concentration_day=D("0.25"),
        trim=D("0.05"),
        max_excluded_share=D("0.30"),
        stress_multiple=D(2),
        s2_min_trades=50,
        s2_min_n_eff=40,
        s2_min_days=2,
        s2_cs_alpha=D("0.05"),
        s2_cs_lower_floor=D("-0.05"),
        s2_slippage_multiple=D("1.5"),
        s2_frequency_band=D("0.5"),
    )


_SYMBOLS: Final = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT")
_BUCKETS: Final = (RegimeBucket.UP_NORMAL, RegimeBucket.RANGE_NORMAL)
_EPISODE_SPACING_NS: Final = DAY_NS // 30
"""150 episodes span five UTC days and keep the stream order as the canonical order."""


def _episodes(pairs: list[tuple[Decimal, Decimal]]) -> list[PairedEpisode]:
    return [
        PairedEpisode(
            episode_ref=f"ep-{index:04d}",
            at_ns=index * _EPISODE_SPACING_NS,
            symbol=_SYMBOLS[index % len(_SYMBOLS)],
            regime_bucket=_BUCKETS[index % 2],
            cluster_id=f"cl-{index:04d}",
            r_variant=variant,
            r_champion=champion,
            exclusion=None,
        )
        for index, (variant, champion) in enumerate(pairs)
    ]


def _verdict_log_e(pairs: list[tuple[Decimal, Decimal]]) -> Decimal:
    verdict = evaluate_study(
        _episodes(pairs),
        policy=_policy(),
        budget=ELondBudget(alpha=_FDR_ALPHA),
        overlap_lags=0,
        evidence=LoosenEvidence(
            grid_point=GridPoint(
                spec=ParamSpec(
                    name="entry.z_min",
                    lo=D(0),
                    hi=D(1),
                    grid_step=D("0.1"),
                    default=D(0),
                    direction_when_raised=Direction.TIGHTEN,
                    frequency_proxy=False,
                ),
                value=D("0.5"),
            ),
            neighbour_centres=(D("0.1"), D("0.1")),
            long_mean=D("0.1"),
            recent_mean=D("0.1"),
            change_point=None,
            estimate_share=D(0),
        ),
        prereg_hash="ce" * 32,
        variant_ref="rv_" + "1" * 26,
    )
    assert verdict.alpha_j == _ALPHA_1
    return verdict.log_e


def _kernel_log_e(pairs: list[tuple[Decimal, Decimal]]) -> Decimal:
    state = _process()
    for pair in pairs:
        state = state.update(_x(pair))
    return quantize(state.log_e)


def test_the_kernel_loop_is_the_process_evaluate_study_builds() -> None:
    # One declared-n CC2 study through the real S1 verdict; canonical order = stream order here.
    pairs = list(islice(_alternative_pairs(0), _DECLARED_N))
    assert _verdict_log_e(pairs) == _kernel_log_e(pairs)
    # Mutant: the kernel fed out of the canonical (at_ns, ref) order is a different process.
    assert _verdict_log_e(pairs) != _kernel_log_e(pairs[::-1])


def _cell(family: int, cell: int) -> Iterator[Decimal]:
    """One independent null cell: its own seeded two-point stream, never shared."""
    return map(_x, _null_pairs(1403, f"mt1-{family}-{cell}"))


_MT1_SPLIT: Final = "split"
_MT1_NOT_DECAYED: Final = "level-not-decayed"
_MT1_UNSPLIT: Final = "lm08-unsplit"


@cache
def _mt1(rule: str) -> tuple[Decimal, int]:
    """Family-wise false up-step rate over _FAMILIES families, and the EB updates spent.

    split: the real e-LOND path, cell j at alpha_j and judged by ``advance``. Since round 6 the
    S1 verdict decides ``discovered`` by the same test (learn_gate.elond_log_threshold:
    quantize(log E) >= quantize(ln next_threshold), test_learn_gate checks j = 1..5), so this
    judgement is also the one evaluate_study reports, not only the budget's. Mutants: the level
    not decayed (tests never counted, so every cell meets alpha_1 and threshold 1/alpha_1), and
    LM08, every cell at the unsplit FDR alpha."""
    false_families = updates = 0
    for family in range(_FAMILIES):
        budget = ELondBudget(alpha=_FDR_ALPHA)
        for cell in range(_CELLS):
            checked = budget if rule == _MT1_SPLIT else ELondBudget(alpha=_FDR_ALPHA)
            assert checked.next_threshold is not None
            level, threshold = checked.next_level, _ln(checked.next_threshold)
            if rule == _MT1_UNSPLIT:
                level, threshold = _FDR_ALPHA, _log_threshold(_FDR_ALPHA)
            watch = _watch(
                _cell(family, cell), level=level, horizon=_CELL_LOOKS, log_threshold=threshold
            )
            updates += watch.looks
            passed = watch.reached
            if rule != _MT1_UNSPLIT:
                advanced, passed = checked.advance(log_e_value=watch.best)
                assert passed == watch.reached
                budget = advanced if rule == _MT1_SPLIT else budget
            if passed:  # every cell is null: any up-step is a false one
                false_families += 1
                break
        else:
            assert rule != _MT1_SPLIT or budget.tests == _CELLS
    return _rate(false_families, _FAMILIES), updates


def test_mt1_window_lets_the_last_position_reach_its_threshold() -> None:
    last = ELondBudget(alpha=_FDR_ALPHA, tests=_CELLS - 1)
    assert last.next_threshold is not None
    threshold = _ln(last.next_threshold)

    def all_ones(looks: int) -> Decimal:
        state = _process(last.next_level)
        for _ in range(looks):
            state = state.update(D(1))
        return state.log_e

    assert all_ones(_CELL_LOOKS) >= threshold
    # Mutant: the reviewed 12-look window leaves every position from 3 on unreachable.
    assert all_ones(12) < threshold


def test_mt1_two_hundred_null_cells_through_one_budget_keep_family_wise_rate() -> None:
    rate, updates = _mt1(_MT1_SPLIT)
    assert 0 < updates <= _FAMILIES * _CELLS * _CELL_LOOKS
    assert rate <= _MT1_LIMIT


def test_mt1_mutant_level_not_decayed_breaks_the_family_wise_limit() -> None:
    assert _mt1(_MT1_NOT_DECAYED)[0] > _MT1_LIMIT


def test_mt1_mutant_lm08_alpha_not_split_breaks_the_family_wise_limit() -> None:
    assert _mt1(_MT1_UNSPLIT)[0] > _MT1_LIMIT


def _cluster_pairs(
    world: int, *, correlation: Decimal, episodes: int
) -> list[list[tuple[Decimal, Decimal]]]:
    values, labels = clustered(
        1404_000 + world, groups=episodes, per_group=_IND1_TRADES, correlation=correlation
    )
    trades = _paired(1404, trial=f"ind1-{world}", d_stream=(value * _IND1_SD for value in values))
    grouped: dict[str, list[tuple[Decimal, Decimal]]] = {}
    for label, pair in zip(labels, trades, strict=True):
        grouped.setdefault(label, []).append(pair)
    return [grouped[label] for label in sorted(grouped)]


def _episode_pair(trades: list[tuple[Decimal, Decimal]]) -> tuple[Decimal, Decimal]:
    """One episode, one observation: the mean R of each side over the cluster's trades."""
    with localcontext(LEARN_CTX):
        count = D(len(trades))
        return (
            sum((variant for variant, _ in trades), D(0)) / count,
            sum((champion for _, champion in trades), D(0)) / count,
        )


def _ind1_rate(*, correlation: Decimal, by_trade: bool) -> Decimal:
    """by_trade watches the first _IND1_TRADE_HORIZON trades; otherwise every episode."""
    promoted = 0
    groups = _IND1_TRADE_HORIZON // _IND1_TRADES if by_trade else _IND1_EPISODES
    for world in range(_IND1_WORLDS):
        episodes = _cluster_pairs(world, correlation=correlation, episodes=groups)
        observations = (
            [pair for trades in episodes for pair in trades]
            if by_trade
            else [_episode_pair(trades) for trades in episodes]
        )
        watch = _watch(
            map(_x, observations),
            level=_ALPHA_1,
            horizon=len(observations),
            log_threshold=_log_threshold(_ALPHA_1),
        )
        promoted += int(watch.reached)
    return _rate(promoted, _IND1_WORLDS)


def test_ind1_clustered_null_at_rho_06_counted_by_episode_stays_within_limit() -> None:
    assert len(_cluster_pairs(0, correlation=_IND1_RHO, episodes=_IND1_EPISODES)) == 40
    assert _ind1_rate(correlation=_IND1_RHO, by_trade=False) <= _IND1_LIMIT


def test_ind1_independent_trades_at_the_trade_horizon_stay_within_limit() -> None:
    # Control: the mutant's own horizon and world with rho 0; the trade count alone is no breach.
    assert _ind1_rate(correlation=D(0), by_trade=True) <= _IND1_LIMIT


def test_ind1_mutant_lm07_trades_counted_instead_of_episodes_breaks_the_limit() -> None:
    assert _ind1_rate(correlation=_IND1_RHO, by_trade=True) > _IND1_LIMIT
