"""Replay of the scoring chain on captured 1h klines with deterministic stub forecasters (task B3).

Three weeks of BTCUSDT, ETHUSDT and XAUUSDT 1h bars (``data/README.md``). Every two hours the
replay freezes the targets of each symbol from the bars closed by then (``frozen_targets_of``),
asks five stub forecasters that read ONLY those frozen numbers, labels each forecast at 1h and 4h,
and scores, weights and calibrates them, as task B8 will do every day:

* CLIMATOLOGY (``claude_cli``): the frozen class frequencies, in whole percents;
* MOMENTUM (``codex_cli``): climatology with 5 points moved towards the side of z24 (beyond
  +-0.5);
* CONTRARIAN (``agy_cli``): the same 5 points moved the other way;
* RANGE ABSTAINER (``grok_cli``): ABSTAIN in a RANGE regime, else momentum;
* LOCAL (``ollama``): always 33/34/33.

The labels of the replay use the hourly bars: the answer is "received" exactly at the cycle, so
the first 1m bar at or after the receipt opens with the hourly bar and the bar ending at
``P_ref time + h`` closes with it; ``direction_label`` itself (1m bars only) is tested in
tests/unit/brain. The goldens were computed by this code on 2026-10-16 and checked for sense:
climatology has about zero skill, and because the Brier score is convex the momentum and
contrarian skills (one lean and its mirror) add up to at most twice the climatology stub's; a
re-scoring in another order gives the same bytes.
"""

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Final

import pytest

from trader_domain.brain_calibration import (
    CalibrationRow,
    CalibrationSource,
    calibrate_cell,
    calibration_snapshot,
)
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_pack import OutcomeClass, RegimeBucket, SymbolStats
from trader_domain.brain_scoring import (
    CellScore,
    Probs,
    ScoreCell,
    ScoredForecast,
    ScoreKind,
    cell_score,
    probs_of_counts,
    probs_of_percents,
    skill_estimates,
)
from trader_domain.brain_targets import (
    HOUR_MS,
    TARGET_HISTORY_HOURS,
    FrozenTargets,
    LabelStatus,
    frozen_targets_of,
    log_return,
    outcome_class,
)
from trader_domain.brain_weights import BrainSkill, PoolRow, w_clim_next, weight_snapshot
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe

DATA: Final = Path(__file__).resolve().parent / "data"
SYMBOLS: Final = ("BTCUSDT", "ETHUSDT", "XAUUSDT")
HORIZONS_S: Final = (3_600, 14_400)
CADENCE_S: Final = 7_200
FIRST_CYCLE_BAR: Final = 200
EMBARGO_MS: Final = 120_000
Z_LEAN: Final = Decimal("0.5")
TILT: Final = 5

# --- goldens (computed by this replay on 2026-10-16; see the module docstring) -------------

D = Decimal
GOLDEN_OUTCOMES: Final = {
    3_600: {OutcomeClass.UP: 88, OutcomeClass.FLAT: 253, OutcomeClass.DOWN: 103},
    14_400: {OutcomeClass.UP: 96, OutcomeClass.FLAT: 232, OutcomeClass.DOWN: 116},
}
GOLDEN_SCORES: Final[dict[tuple[ProviderId, int], tuple[Decimal | None, Decimal, Decimal, int]]] = {
    # provider, horizon: mean Brier, all-time skill, all-time n_eff, ABSTAIN rows
    (ProviderId.AGY_CLI, 3_600): (D("0.589023874"), D("0.001388748"), D(444), 0),
    (ProviderId.AGY_CLI, 14_400): (D("0.641580180"), D("-0.000564086"), D("323.222660871"), 0),
    (ProviderId.CLAUDE_CLI, 3_600): (D("0.590017117"), D("0.000395505"), D(444), 0),
    (ProviderId.CLAUDE_CLI, 14_400): (D("0.640936036"), D("0.000080058"), D("432.971703575"), 0),
    (ProviderId.CODEX_CLI, 3_600): (D("0.595942793"), D("-0.005530171"), D(444), 0),
    (ProviderId.CODEX_CLI, 14_400): (D("0.645224324"), D("-0.004208231"), D("328.485673145"), 0),
    (ProviderId.GROK_CLI, 3_600): (D("0.592228997"), D("-0.001816375"), D(444), 335),
    (ProviderId.GROK_CLI, 14_400): (D("0.644201492"), D("-0.003185398"), D("335.252461583"), 335),
    (ProviderId.OLLAMA, 3_600): (D("0.662003604"), D("-0.071590982"), D(444), 0),
    (ProviderId.OLLAMA, 14_400): (D("0.662949550"), D("-0.021933456"), D("323.722847600"), 0),
}
GOLDEN_WEIGHTS: Final[dict[ProviderId, Decimal]] = {
    # Momentum (UCB90 < 0) and the local stub are excluded; no other has a positive LCB90 yet,
    # so the three share equally (the extra 1E-9 goes to the first provider by name).
    ProviderId.AGY_CLI: D("0.333333334"),
    ProviderId.CLAUDE_CLI: D("0.333333333"),
    ProviderId.CODEX_CLI: D(0),
    ProviderId.GROK_CLI: D("0.333333333"),
    ProviderId.OLLAMA: D(0),
}
GOLDEN_POOL: Final = (D(444), D("0.15"))
"""The pool's n_eff reached 300, so w_clim moved one 0.1 step from 0.25 towards the best share."""
GOLDEN_CALIBRATION: Final = (CalibrationSource.IDENTITY, D(1))
"""Momentum's power map did not gain 0.002 nats out of sample: the identity is kept."""
GOLDEN_DIGEST: Final = "775be49105c0327689f8a43d9d907190954e90105c32baff4f560776ad93ab1a"
"""SHA-256 of the canonical bytes of the ten cell scores, the weights and the calibration."""


def load(symbol: str) -> list[Candle]:
    """The closed 1h bars of the capture (the last, forming, row is dropped)."""
    document = json.loads((DATA / f"klines_{symbol.lower()}_1h.json").read_text(encoding="utf-8"))
    bars = [
        Candle(
            symbol=symbol,
            timeframe=Timeframe.H1,
            kind=CandleKind.TRADE,
            source=CandleSource.REST,
            open_time_ms=row[0],
            close_time_ms=row[0] + HOUR_MS - 1,
            open=Decimal(row[1]),
            high=Decimal(row[2]),
            low=Decimal(row[3]),
            close=Decimal(row[4]),
            volume=Decimal(row[5]),
            quote_volume=Decimal(0),
            trades=0,
            taker_buy_volume=Decimal(0),
            taker_buy_quote_volume=Decimal(0),
            closed=True,
        )
        for row in document["rows"]
    ]
    return bars[:-1]


# --- the stubs: they read the frozen pack numbers and nothing else -------------------------------

Rule = Callable[[SymbolStats, RegimeBucket, int], Probs | None]


def clim_percents(stats: SymbolStats, horizon_s: int) -> tuple[int, int, int]:
    """The frozen climatology in whole percents (flat takes the rounding)."""
    counts = stats.clim_1h if horizon_s == HOURS_1 else stats.clim_4h
    total = counts.up + counts.flat + counts.down
    up = round(Fraction(100 * counts.up, total))
    down = round(Fraction(100 * counts.down, total))
    return up, 100 - up - down, down


def lean(stats: SymbolStats, horizon_s: int, direction: int) -> Probs:
    """Climatology with ``TILT`` points moved from one side to the other (none when either side
    is below ``TILT``): a lean, symmetric by construction."""
    up, flat, down = clim_percents(stats, horizon_s)
    if min(up, down) < TILT:
        direction = 0
    return probs_of_percents(up + TILT * direction, flat, down - TILT * direction)


def trend(stats: SymbolStats) -> int:
    if stats.z24 >= Z_LEAN:
        return 1
    if stats.z24 <= -Z_LEAN:
        return -1
    return 0


def climatology(stats: SymbolStats, _regime: RegimeBucket, horizon_s: int) -> Probs:
    return lean(stats, horizon_s, 0)


def momentum(stats: SymbolStats, _regime: RegimeBucket, horizon_s: int) -> Probs:
    return lean(stats, horizon_s, trend(stats))


def contrarian(stats: SymbolStats, _regime: RegimeBucket, horizon_s: int) -> Probs:
    return lean(stats, horizon_s, -trend(stats))


def range_abstainer(stats: SymbolStats, regime: RegimeBucket, horizon_s: int) -> Probs | None:
    if regime in {RegimeBucket.RANGE_HIGH, RegimeBucket.RANGE_NORMAL}:
        return None
    return momentum(stats, regime, horizon_s)


def local(_stats: SymbolStats, _regime: RegimeBucket, _horizon_s: int) -> Probs:
    return probs_of_percents(33, 34, 33)


HOURS_1: Final = HORIZONS_S[0]
STUBS: Final[tuple[tuple[ProviderId, Rule], ...]] = (
    (ProviderId.CLAUDE_CLI, climatology),
    (ProviderId.CODEX_CLI, momentum),
    (ProviderId.AGY_CLI, contrarian),
    (ProviderId.GROK_CLI, range_abstainer),
    (ProviderId.OLLAMA, local),
)


def score_cell(provider: ProviderId, horizon_s: int) -> ScoreCell:
    return ScoreCell(
        provider=provider,
        model_id="stub-1",
        cli_major=1,
        role=Role.FORECASTER,
        horizon_s=horizon_s,
    )


# --- the replay -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Replay:
    """Everything the replay produced."""

    cycles: dict[str, int]
    outcomes: dict[int, dict[OutcomeClass, int]]
    observations: dict[tuple[ProviderId, int], list[ScoredForecast]]
    frozen: dict[tuple[str, int], FrozenTargets]
    as_of_ms: int


def run_replay(symbols: Iterable[str]) -> Replay:
    cycles: dict[str, int] = {}
    outcomes: dict[int, dict[OutcomeClass, int]] = {
        h: dict.fromkeys(OutcomeClass, 0) for h in HORIZONS_S
    }
    observations: dict[tuple[ProviderId, int], list[ScoredForecast]] = {
        (provider, h): [] for provider, _ in STUBS for h in HORIZONS_S
    }
    frozen_by_cycle: dict[tuple[str, int], FrozenTargets] = {}
    for symbol in symbols:
        bars = load(symbol)
        count = 0
        for index in range(FIRST_CYCLE_BAR, len(bars) - 4 + 1, CADENCE_S // 3_600):
            as_of = bars[index].open_time_ms
            window = bars[max(0, index - TARGET_HISTORY_HOURS - 1) : index + 6]
            frozen = frozen_targets_of(window, as_of)
            assert frozen is not None
            frozen_by_cycle[(symbol, as_of)] = frozen
            count += 1
            for horizon_s in HORIZONS_S:
                steps = horizon_s // 3_600
                stats = frozen.stats
                theta = stats.theta_1h if steps == 1 else stats.theta_4h
                clim = probs_of_counts(stats.clim_1h if steps == 1 else stats.clim_4h)
                r = log_return(bars[index + steps - 1].close, bars[index].open)
                outcome = outcome_class(r, theta)
                outcomes[horizon_s][outcome] += 1
                for provider, rule in STUBS:
                    probs = rule(stats, frozen.regime, horizon_s)
                    observations[(provider, horizon_s)].append(
                        ScoredForecast(
                            cycle_ms=as_of,
                            symbol=symbol,
                            kind=ScoreKind.ABSTAIN if probs is None else ScoreKind.FORECAST,
                            label=LabelStatus.RESOLVED,
                            resolved_ms=as_of + horizon_s * 1_000 + EMBARGO_MS,
                            probs=probs,
                            clim=clim,
                            outcome=outcome,
                        )
                    )
        cycles[symbol] = count
    last = max(item.resolved_ms for rows in observations.values() for item in rows)
    return Replay(cycles, outcomes, observations, frozen_by_cycle, last)


@cache
def replay() -> Replay:
    return run_replay(SYMBOLS)


@cache
def scores() -> dict[tuple[ProviderId, int], CellScore]:
    result = replay()
    return {
        (provider, h): cell_score(
            score_cell(provider, h), rows, as_of_ms=result.as_of_ms, cadence_s=CADENCE_S
        )
        for (provider, h), rows in result.observations.items()
    }


def pool_rows(weights: dict[ProviderId, Decimal], horizon_s: int) -> list[PoolRow]:
    """The brains' part of the pool per (cycle, symbol): weights re-normalised over the
    FORECAST rows only (ABSTAIN is absent from the pool, C20)."""
    by_key: dict[tuple[int, str], list[tuple[ProviderId, ScoredForecast]]] = {}
    for (provider, h), rows in replay().observations.items():
        if h == horizon_s:
            for row in rows:
                by_key.setdefault((row.cycle_ms, row.symbol), []).append((provider, row))
    pooled: list[PoolRow] = []
    for (cycle, symbol), members in sorted(by_key.items()):
        answered = [(Fraction(weights[p]), row) for p, row in members if row.probs is not None]
        total = sum((weight for weight, _ in answered), Fraction(0))
        first = members[0][1]
        if total == 0 or first.outcome is None:
            continue
        brains = tuple(
            sum((weight * row.effective_probs[k] for weight, row in answered), Fraction(0)) / total
            for k in range(3)
        )
        pooled.append(
            PoolRow(
                cycle_ms=cycle,
                symbol=symbol,
                resolved_ms=first.resolved_ms,
                brains=(brains[0], brains[1], brains[2]),
                clim=first.clim,
                outcome=first.outcome,
            )
        )
    return pooled


# --- the tests ----------------------------------------------------------------------------------


def test_the_replay_covers_every_symbol_and_horizon() -> None:
    result = replay()
    assert result.cycles == {"BTCUSDT": 148, "ETHUSDT": 148, "XAUUSDT": 148}
    for rows in result.observations.values():
        assert len(rows) == 444
    assert result.outcomes == GOLDEN_OUTCOMES


def test_targets_were_frozen_from_closed_bars_only() -> None:
    """P-LA1 end to end: bars after as_of (handed to every call) change no frozen target."""
    result = replay()
    for symbol in SYMBOLS:
        bars = load(symbol)
        for index in range(FIRST_CYCLE_BAR, len(bars) - 4 + 1, 20):
            as_of = bars[index].open_time_ms
            assert frozen_targets_of(bars[:index], as_of) == result.frozen[(symbol, as_of)]


@pytest.mark.parametrize(("provider", "horizon_s"), [(p, h) for p, _ in STUBS for h in HORIZONS_S])
def test_scores_match_the_goldens(provider: ProviderId, horizon_s: int) -> None:
    score = scores()[(provider, horizon_s)]
    golden = GOLDEN_SCORES[(provider, horizon_s)]
    assert (
        score.mean_brier,
        score.skill_all.mean,
        score.skill_all.n_eff,
        score.n_abstain,
    ) == golden


def test_climatology_has_about_zero_skill_and_mirrored_leans_cannot_both_win() -> None:
    for h in HORIZONS_S:
        clim = scores()[(ProviderId.CLAUDE_CLI, h)].skill_all.mean
        assert abs(clim) < Decimal("0.001")
        momentum_skill = scores()[(ProviderId.CODEX_CLI, h)].skill_all.mean
        contrarian_skill = scores()[(ProviderId.AGY_CLI, h)].skill_all.mean
        assert momentum_skill != contrarian_skill
        assert momentum_skill + contrarian_skill <= 2 * clim + Decimal("3E-9")


def test_the_weights_calibration_and_climatology_share_match_the_goldens() -> None:
    result = replay()
    skills = [
        BrainSkill(
            cell=score_cell(provider, HOURS_1),
            all_time=scores()[(provider, HOURS_1)].skill_all,
            recent=scores()[(provider, HOURS_1)].skill_recent,
        )
        for provider, _ in STUBS
    ]
    weights = weight_snapshot(
        skills, previous=None, w_clim=Decimal("0.25"), as_of_ms=result.as_of_ms
    )
    assert sum(member.weight for member in weights.members) == 1
    assert weights.weight_of(ProviderId.OLLAMA) <= Decimal("0.15")
    shares = {member.provider: member.weight for member in weights.members}
    assert shares == GOLDEN_WEIGHTS
    rows = pool_rows(shares, HOURS_1)
    pool_observations = [
        ScoredForecast(
            cycle_ms=row.cycle_ms, symbol=row.symbol, kind=ScoreKind.FORECAST,
            label=LabelStatus.RESOLVED, resolved_ms=row.resolved_ms, probs=row.brains,
            clim=row.clim, outcome=row.outcome,
        )
        for row in rows
    ]  # fmt: skip
    pool_skill = skill_estimates(
        pool_observations, horizon_s=HOURS_1, cadence_s=CADENCE_S, as_of_ms=result.as_of_ms
    )[0]
    share = w_clim_next(
        Decimal("0.25"), pool_n_eff=pool_skill.n_eff, rows=rows, as_of_ms=result.as_of_ms
    )
    assert (pool_skill.n_eff, share) == GOLDEN_POOL
    momentum_rows = [
        CalibrationRow(
            cycle_ms=row.cycle_ms, symbol=row.symbol, resolved_ms=row.resolved_ms,
            probs=row.effective_probs, outcome=row.outcome,
        )
        for row in result.observations[(ProviderId.CODEX_CLI, HOURS_1)]
        if row.outcome is not None
    ]  # fmt: skip
    calibration = calibrate_cell(
        score_cell(ProviderId.CODEX_CLI, HOURS_1),
        momentum_rows,
        n_eff=scores()[(ProviderId.CODEX_CLI, HOURS_1)].skill_all.n_eff,
        as_of_ms=result.as_of_ms,
    )
    assert (calibration.source, calibration.a) == GOLDEN_CALIBRATION
    snapshot = calibration_snapshot([calibration], result.as_of_ms)
    digest = hashlib.sha256(
        b"".join(
            score.canonical()
            for _, score in sorted(scores().items(), key=lambda kv: (kv[0][0].value, kv[0][1]))
        )
        + weights.canonical()
        + snapshot.canonical()
    ).hexdigest()
    assert digest == GOLDEN_DIGEST


def test_rescoring_in_another_order_gives_the_same_bytes() -> None:
    result = replay()
    for key, rows in result.observations.items():
        reordered = rows[1::2][::-1] + rows[::2]
        rescored = cell_score(
            score_cell(*key), reordered, as_of_ms=result.as_of_ms, cadence_s=CADENCE_S
        )
        assert rescored.canonical() == scores()[key].canonical()
