"""LE10 gate-scale seeded worlds CC1, CC2, MT1 and IND1 (PLAN LE10 Tests, gate scale).

Entirely synthetic: every stream comes from ``support/worlds.py`` (``random.Random(seed)`` with
fixed integer seeds, test side only) and enters the existing S1 path as exact Decimal text:
``paired_x`` with the PLAN section 7 values (``learn.gate.fdr_alpha`` 0.10, ``lambda_cap`` 0.75,
``clip_R`` 3), one ``EbEProcess`` per study at the e-LOND level ``alpha_j`` that
``ELondBudget.next_level`` gives, and ``ELondBudget.advance`` for a family of cells. A control
proves that this kernel loop is the very process ``evaluate_study`` builds. Every rate below is
counted from the actual run, and every case has a named mutant that turns its assertion RED.

Sizes (``support/sizes.py``, read only): the repetitions and the null horizon are the active
profile's (gate 400 x 100, thorough 4,000 x 500). Measured host cost of one EB update is about
200 us on the Windows laptop. The two cases whose cost is intrinsic run at full repetitions
(CC1: 400 streams watched for 100 observations; CC2: 400 studies at +0.20R stopped at discovery
or at the declared n of 150). MT1 adds no new null streams: its cells are the CC1 streams'
first ``_CELL_LOOKS`` observations, in which the lambda cap binds at every e-LOND level (asserted
per update), so one stream is the same process at every position j. MT1 draws a quarter of the
repetitions as families; IND1's trade-level mutant uses the first quarter of the same worlds.
Measured gate profile on the Windows host (2026-11-12): about 112,000 EB updates (CC1 40,000,
CC2 53,953) plus 20,000 e-LOND advances, 30 s of calls. That is above the about 50,000 updates
per leg of sizes.py on its own; the budget decision stays open, nothing here is shrunk to hide it.

The plan's paired SIM medians (110 observations at sd(d) 0.5R) are not this kernel's; the CC2
figure is therefore computed analytically for this kernel, not copied from the plan table.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, localcontext
from functools import cache
from itertools import islice
from math import exp, log, sqrt
from statistics import NormalDist
from typing import Final

from tests.unit.learn.support.sizes import active_world_sizes
from tests.unit.learn.support.worlds import clustered, gaussian, uniform
from trader_domain.brain_pack import RegimeBucket
from trader_domain.learn_gate import DAY_NS, GatePolicy, PairedEpisode, evaluate_study, paired_x
from trader_domain.learn_seq import EbEProcess, ELondBudget
from trader_domain.learn_stats import LEARN_CTX, Z90, bounds, quantize

D = Decimal
_SIZES: Final = active_world_sizes()
_REPS: Final = _SIZES.repetitions
_HORIZON: Final = _SIZES.eb_null_horizon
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
_DECLARED_N: Final = 150
_SIEGMUND_RHO: Final = 0.5826
"""Siegmund's discrete-overshoot constant (-zeta(1/2)/sqrt(2 pi)) of a Gaussian random walk."""
# MT1: 200 null cells per family through one ELondBudget.
_CELLS: Final = 200
_CELL_LOOKS: Final = 12
_FAMILIES: Final = _REPS // 4
# IND1: rho 0.6 within a cluster; one episode is one cluster (PLAN C10).
_IND1_RHO: Final = D("0.6")
_IND1_SD: Final = D("1.9")
_IND1_EPISODES: Final = 10
_IND1_TRADES: Final = 10
_IND1_MUTANT_REPS: Final = _REPS // 4
_NORMAL: Final = NormalDist()


def _rate(count: int, total: int) -> Decimal:
    return D(count) / D(total)


def _two_point(seed: int, *, trial: str) -> Iterator[Decimal]:
    """The 0R null of maximal variance: d = +clip_R or -clip_R with equal probability."""
    for u in uniform(seed, trial=trial, purpose="two-point-sign"):
        yield _CLIP_R if u < 0.5 else -_CLIP_R


def _paired(
    seed: int, *, trial: str, d_stream: Iterator[Decimal]
) -> Iterator[tuple[Decimal, Decimal]]:
    """(R_variant, R_champion) with the champion's own R drawn and R_variant = R_champion + d."""
    champions = gaussian(seed, trial=f"{trial}-champion", sd=_CHAMPION_SD)
    for champion, d in zip(champions, d_stream, strict=False):
        with localcontext(LEARN_CTX):
            yield champion + d, champion


def _x(pair: tuple[Decimal, Decimal]) -> Decimal:
    return paired_x(pair[0], pair[1], clip_r=_CLIP_R)


def _null_pairs(repetition: int) -> Iterator[tuple[Decimal, Decimal]]:
    trial = f"cc1-{repetition}"
    return _paired(1401, trial=trial, d_stream=_two_point(1401, trial=trial))


def _process(alpha: Decimal = _ALPHA_1) -> EbEProcess:
    return EbEProcess(alpha=alpha, lambda_cap=_LAMBDA_CAP)


@dataclass(frozen=True, slots=True)
class _NullRun:
    eb_rate: Decimal
    lcb_rate: Decimal
    cells: tuple[Decimal, ...]
    """Each stream's largest log-e over its first _CELL_LOOKS observations (MT1 cells)."""
    capped: bool
    """The lambda cap bound at every update of every cell window."""
    updates: int


@cache
def _cc1() -> _NullRun:
    eb_crosses = lcb_crosses = updates = 0
    cells: list[Decimal] = []
    capped = True
    for repetition in range(_REPS):
        state = _process()
        best = state.log_e
        total = total2 = D(0)
        eb_seen = lcb_seen = False
        for count, pair in enumerate(islice(_null_pairs(repetition), _HORIZON), 1):
            state = state.update(_x(pair))
            updates += 1
            eb_seen = eb_seen or state.crossed()
            if count <= _CELL_LOOKS:
                capped = capped and state.last_lambda == _LAMBDA_CAP
                best = max(best, state.log_e)
                if count == _CELL_LOOKS:
                    cells.append(best)
            # LM05: the fixed-n one-sided LCB90 of mean d, re-checked after every observation.
            with localcontext(LEARN_CTX):
                d = pair[0] - pair[1]
                total += d
                total2 += d * d
                if count >= 2:
                    n = D(count)
                    mean = total / n
                    variance = max(D(0), (total2 - total * total / n) / (n - 1))
                    lower = bounds(mean, (variance / n).sqrt(), z=Z90).lower
                    lcb_seen = lcb_seen or lower > 0
        eb_crosses += int(eb_seen)
        lcb_crosses += int(lcb_seen)
    return _NullRun(
        _rate(eb_crosses, _REPS), _rate(lcb_crosses, _REPS), tuple(cells), capped, updates
    )


def test_cc1_every_observation_monitoring_keeps_false_promotion_within_limit() -> None:
    run = _cc1()
    assert D("0.05") == _ALPHA_1
    assert run.updates == _REPS * _HORIZON
    assert run.eb_rate <= _CC1_LIMIT


def test_cc1_mutant_lm05_naive_repeated_fixed_n_test_breaks_the_limit() -> None:
    # Same streams, the e-process swapped for the fixed-n LCB re-checked after every look.
    run = _cc1()
    assert run.lcb_rate > _CC1_NAIVE_FLOOR
    assert run.lcb_rate > _CC1_LIMIT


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
    for repetition in range(_REPS):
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
        unsplit += int(unsplit_seen)
    return _PowerRun(found / _REPS, unsplit / _REPS, capped, updates)


def test_cc2_power_at_plus_020r_within_declared_n_matches_the_computed_figure() -> None:
    run = _cc2()
    assert run.capped  # the computed figure's premise: lambda at its cap on every update
    assert _policy().s1_min_obs <= _DECLARED_N
    assert abs(run.power - _computed_power(level=_ALPHA_1)) <= _CC2_TOLERANCE


def test_cc2_mutant_lm08_unsplit_alpha_leaves_the_computed_figure() -> None:
    run = _cc2()
    assert abs(run.unsplit_power - _computed_power(level=_ALPHA_1)) > _CC2_TOLERANCE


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
        neighbour_centres=(D("0.1"), D("0.1")),
        long_mean=D("0.1"),
        recent_mean=D("0.1"),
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


def _family(family: int, pool: int) -> tuple[int, ...]:
    """A seeded draw of _CELLS distinct pool cells in registration order (Fisher-Yates)."""
    order = list(range(pool))
    draws = uniform(1403, trial=f"mt1-family-{family}", purpose="registration-order")
    for index in range(pool - 1, 0, -1):
        swap = min(index, int(next(draws) * (index + 1)))
        order[index], order[swap] = order[swap], order[index]
    return tuple(order[:_CELLS])


def _family_rate_split(cells: tuple[Decimal, ...]) -> Decimal:
    false_families = 0
    for family in range(_FAMILIES):
        budget = ELondBudget(alpha=_FDR_ALPHA)
        for cell in _family(family, len(cells)):
            budget, passed = budget.advance(log_e_value=cells[cell])
            if passed:  # every cell is null: any up-step is a false one
                false_families += 1
                break
        else:
            assert budget.tests == _CELLS
    return _rate(false_families, _FAMILIES)


@cache
def _unsplit_cells() -> tuple[bool, ...]:
    """LM08 mutant: each cell's own process at the unsplit FDR alpha, watched every look."""
    crossed: list[bool] = []
    for repetition in range(_REPS):
        state = _process(_FDR_ALPHA)
        seen = False
        for pair in islice(_null_pairs(repetition), _CELL_LOOKS):
            state = state.update(_x(pair))
            seen = seen or state.crossed()
        crossed.append(seen)
    return tuple(crossed)


def test_mt1_two_hundred_null_cells_through_one_budget_keep_family_wise_rate() -> None:
    run = _cc1()
    assert run.capped  # one stream is the same process at every e-LOND level alpha_j <= alpha_1
    assert len(run.cells) == _REPS >= _CELLS
    assert _family_rate_split(run.cells) <= _MT1_LIMIT


def test_mt1_cell_reuse_premise_holds_at_the_smallest_level_and_fails_without_the_cap() -> None:
    def path(alpha: Decimal, repetition: int) -> tuple[Decimal, ...]:
        state = _process(alpha)
        log_e: list[Decimal] = []
        for pair in islice(_null_pairs(repetition), _CELL_LOOKS):
            state = state.update(_x(pair))
            log_e.append(state.log_e)
        return tuple(log_e)

    smallest = ELondBudget(alpha=_FDR_ALPHA, tests=_CELLS - 1).next_level
    cells = _cc1().cells
    for index in range(3):
        at_alpha_1 = path(_ALPHA_1, index)
        assert max((D(0), *at_alpha_1)) == cells[index]
        assert path(smallest, index) == at_alpha_1
        # Mutant: at a level where the cap stops binding the stream is another process.
        assert path(D("0.9"), index) != at_alpha_1


def test_mt1_mutant_lm08_alpha_not_split_breaks_the_family_wise_limit() -> None:
    crossed = _unsplit_cells()
    false_families = sum(
        int(any(crossed[cell] for cell in _family(family, len(crossed))))
        for family in range(_FAMILIES)
    )
    assert _rate(false_families, _FAMILIES) > _MT1_LIMIT


def _cluster_pairs(repetition: int) -> list[list[tuple[Decimal, Decimal]]]:
    values, labels = clustered(
        1404_000 + repetition,
        groups=_IND1_EPISODES,
        per_group=_IND1_TRADES,
        correlation=_IND1_RHO,
    )
    trades = _paired(
        1404, trial=f"ind1-{repetition}", d_stream=(value * _IND1_SD for value in values)
    )
    episodes: dict[str, list[tuple[Decimal, Decimal]]] = {}
    for label, pair in zip(labels, trades, strict=True):
        episodes.setdefault(label, []).append(pair)
    return [episodes[label] for label in sorted(episodes)]


def _episode_pair(trades: list[tuple[Decimal, Decimal]]) -> tuple[Decimal, Decimal]:
    """One episode, one observation: the mean R of each side over the cluster's trades."""
    with localcontext(LEARN_CTX):
        count = D(len(trades))
        return (
            sum((variant for variant, _ in trades), D(0)) / count,
            sum((champion for _, champion in trades), D(0)) / count,
        )


def _ind1_rate(*, repetitions: int, by_trade: bool) -> Decimal:
    promoted = 0
    for repetition in range(repetitions):
        episodes = _cluster_pairs(repetition)
        observations = (
            [pair for trades in episodes for pair in trades]
            if by_trade
            else [_episode_pair(trades) for trades in episodes]
        )
        state = _process()
        for pair in observations:
            state = state.update(_x(pair))
            if state.crossed():
                promoted += 1
                break
    return _rate(promoted, repetitions)


def test_ind1_clustered_null_at_rho_06_counted_by_episode_stays_within_limit() -> None:
    assert len(_cluster_pairs(0)) == _IND1_EPISODES
    assert _ind1_rate(repetitions=_REPS, by_trade=False) <= _IND1_LIMIT


def test_ind1_mutant_lm07_trades_counted_instead_of_episodes_breaks_the_limit() -> None:
    assert _ind1_rate(repetitions=_IND1_MUTANT_REPS, by_trade=True) > _IND1_LIMIT
