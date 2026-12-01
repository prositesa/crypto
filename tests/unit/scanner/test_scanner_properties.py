"""PROPERTY FILE 2 of Phases 10-11 (plan law L8): the scanner and ranking properties SP-1 to SP-8
(task OP7; OP9 appends SP-9). Properties only; every safety mutation is also killed by a named test
in the other files of this package (law L9).

  * SP-1: the hot set and the shortlist are subsets of the eligible symbols (pins excepted) and
    never hold an excluded or closed-session symbol; the product agrees with the oracle.
  * SP-2: the family maxima hold (pins are crypto here), the crypto reserve is never evicted below
    its minimum by a non-crypto entrant, and no family starves over a simulated day of candidates
    at the per-cycle quota (with the default daily cap of 12, within four days: a 5 % family is
    owed 0.6 picks a day).
  * SP-3: determinism and row-permutation invariance (hot set, candidates, ranking).
  * SP-4: a higher rank, all else equal, never removes a symbol (no capacity pressure, no churn
    limit: the setting in which the claim is exact).
  * SP-5: additions in any 1000 ms are at most ``max_adds_per_s`` and the streams stay at most 900;
    alarms on a full set never thrash (no symbol leaves in the evaluation that added it, and a
    repeated evaluation changes nothing).
  * SP-6: the candidates of a 24 h ManualClock schedule stay within the cycle and the day budget.
  * SP-7: the regime hysteresis, the exit evidence and the flip budget equal the reference machine
    (transitions, published primary and active groups; a locked scope publishes UNKNOWN),
    and their invariants (the generator favours whole episodes so that locks are common).
  * SP-8: INSUFFICIENT_DATA (any missing state) never raises an attention score.
"""

import random
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from tests.unit.scanner.oracles import ranker
from tests.unit.scanner.oracles.regime_reference import Machine
from trader_domain.btc_state import BtcReading, BtcState
from trader_domain.candles import Timeframe
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import PositionDirection
from trader_domain.regime_v1 import (
    SCORED_GROUPS,
    ContextFact,
    MarketLabel,
    RegimeChange,
    RegimeGroup,
    RegimeParams,
    RegimeReason,
    new_regime_state,
    step_regime,
)
from trader_domain.scan_rank import (
    AttentionComponent,
    CandidateConfig,
    CandidateRow,
    CandidateState,
    HotConfig,
    HotInputs,
    HotSetState,
    attention_score,
    brain_candidates,
    rank,
    select_hot,
    shortlist,
)
from trader_domain.scan_vocab import FeatureState, ScanFamily, ShortlistAction, ShortlistReason

SYMBOLS: Final = tuple(f"S{index:02d}USDT" for index in range(16))
PINS_POOL: Final = ("BTCUSDT", "ETHUSDT")
FAMILIES: Final = tuple(ScanFamily)
HOUR: Final = 3_600_000
DAY: Final = 86_400_000
NORMAL_BTC: Final = BtcReading(
    as_of_ms=0, state=BtcState.NORMAL, z_60=None, z_300=None, z_3600=None, sigma_1m=None,
    vol_ratio=None, down_latched=False, up_latched=False, last_down_ms=None, last_up_ms=None,
)  # fmt: skip
CONFIG: Final = HotConfig(
    max_symbols=8, rank_enter=5, rank_leave=9, enter_after_ms=2_000, leave_after_ms=6_000,
    max_adds_per_s=3, crypto_min=3, tradfi_max=2, coinm_max=1, quarterly_max=1,
)  # fmt: skip
ORACLE_CONFIG: Final = ranker.HotConfig(
    max_symbols=8, rank_enter=5, rank_leave=9, enter_after_ms=2_000, leave_after_ms=6_000,
    max_adds_per_s=3, crypto_min=3, tradfi_max=2, coinm_max=1, quarterly_max=1,
)  # fmt: skip


SEEDS: Final = st.integers(min_value=0, max_value=2**32 - 1)
"""Each property builds its small world from a seed (``random.Random``, as the candle and order
book properties do): drawing the world element by element cost more than the code under test."""

HotWorldT = tuple[dict[str, ScanFamily], list[tuple[int, HotInputs]]]


def hot_world(seed: int) -> HotWorldT:
    """A small universe and a sequence of evaluations (times strictly ascending)."""
    rng = random.Random(seed)  # noqa: S311 - a model world, not a secret
    families = {s: rng.choice(FAMILIES) for s in SYMBOLS}
    families.update(dict.fromkeys(PINS_POOL, ScanFamily.CRYPTO))
    steps: list[tuple[int, HotInputs]] = []
    moment = 0
    for _ in range(rng.randint(1, 7)):
        moment += rng.choice((1, 400, 1_000, 2_000, 6_000))
        order = list(SYMBOLS)
        rng.shuffle(order)
        steps.append(
            (
                moment,
                HotInputs(
                    ranking=tuple(order[: rng.randint(0, len(SYMBOLS))]),
                    families=families,
                    eligible=frozenset(rng.sample(SYMBOLS, rng.randint(0, len(SYMBOLS))))
                    | frozenset(PINS_POOL),
                    pins=frozenset(PINS_POOL[: rng.randint(0, 2)]),
                    alarms=frozenset(rng.sample(SYMBOLS, rng.randint(0, 3))),
                    engaged=frozenset(rng.sample(SYMBOLS, rng.randint(0, 2))),
                    tradfi_open=frozenset(rng.sample(SYMBOLS, rng.randint(0, len(SYMBOLS)))),
                ),
            )
        )
    return families, steps


def _oracle(inputs: HotInputs) -> ranker.HotWorld:
    return ranker.HotWorld(
        ranking=list(inputs.ranking),
        family={s: f.value for s, f in inputs.families.items()},
        eligible=inputs.eligible,
        pins=inputs.pins,
        alarms=inputs.alarms,
        engaged=inputs.engaged,
        tradfi_open=inputs.tradfi_open,
    )


@given(SEEDS)
def test_sp1_the_hot_set_holds_eligible_open_symbols_and_agrees_with_the_oracle(seed: int) -> None:
    _, steps = hot_world(seed)
    state, oracle_state = HotSetState(), ranker.HotState()
    scores = {
        s: attention_score({AttentionComponent.EV: Decimal(i) / 20}) for i, s in enumerate(SYMBOLS)
    }
    for moment, inputs in steps:
        selection = select_hot(state, CONFIG, moment, inputs)
        oracle = ranker.select_hot_step(oracle_state, ORACLE_CONFIG, moment, _oracle(inputs))
        assert [
            (c.symbol, c.reason.value)
            for c in selection.changes
            if c.action is ShortlistAction.ADDED
        ] == oracle.added
        state = selection.state
        assert state.members == oracle_state.hot
        protected = inputs.pins | inputs.engaged
        for symbol in state.members - protected:
            assert symbol in inputs.eligible
            if inputs.families[symbol] is ScanFamily.TRADFI:
                assert symbol in inputs.tradfi_open
        assert set(shortlist(scores, inputs.eligible, 5)) <= inputs.eligible


@given(SEEDS)
def test_sp2_family_maxima_and_the_crypto_reserve_hold(seed: int) -> None:
    families, steps = hot_world(seed)
    caps = {ScanFamily.TRADFI: 2, ScanFamily.COINM: 1, ScanFamily.QUARTERLY: 1}
    state = HotSetState()
    for moment, inputs in steps:
        before = set(state.members)
        selection = select_hot(state, CONFIG, moment, inputs)
        state = selection.state
        for family, cap in caps.items():
            assert sum(1 for s in state.members if families[s] is family) <= cap
        members = before
        for change in selection.changes:
            if change.action is ShortlistAction.REMOVED:
                if (
                    change.reason is ShortlistReason.EVICTED
                    and families[change.symbol] is ScanFamily.CRYPTO
                ):
                    crypto = sum(1 for s in members if families[s] is ScanFamily.CRYPTO)
                    entrant = next(
                        c
                        for c in selection.changes[selection.changes.index(change) :]
                        if c.action is ShortlistAction.ADDED
                    )
                    assert (
                        families[entrant.symbol] is ScanFamily.CRYPTO or crypto > CONFIG.crypto_min
                    )
                members = members - {change.symbol}
            elif change.action is ShortlistAction.ADDED:
                members = members | {change.symbol}


def candidate_rows(seed: int) -> list[CandidateRow]:
    """Two or three symbols per family with random scores, sides and (shared) sectors."""
    rng = random.Random(seed)  # noqa: S311 - a model world, not a secret
    return [
        CandidateRow(
            symbol=f"{family.value}{index}USDT",
            side=rng.choice((PositionDirection.LONG, PositionDirection.SHORT)),
            score=Fraction(rng.randint(0, 100)),
            family=family,
            sector=rng.choice(("A", "B", "C", "D")),
            base_asset=f"{family.value}{index}",
        )
        for family in FAMILIES
        for index in range(rng.randint(2, 3))
    ]


@given(SEEDS)
def test_sp2_no_family_starves_over_a_simulated_day(seed: int) -> None:
    rows = candidate_rows(seed)
    state = CandidateState()
    picked = dict.fromkeys(FAMILIES, 0)
    for cycle in range(12):
        picks = brain_candidates(
            state,
            CandidateConfig(per_day=None),
            cycle * 2 * HOUR,
            rows,
            btc=NORMAL_BTC,
            tradfi_open=True,
        )
        state = picks.state
        for row in picks.picked:
            picked[row.family] += 1
    assert all(picked.values())
    capped = CandidateState()
    within = dict.fromkeys(FAMILIES, 0)
    for cycle in range(4 * 4):
        picks = brain_candidates(
            capped, CandidateConfig(), cycle * 6 * HOUR, rows, btc=NORMAL_BTC, tradfi_open=True
        )
        capped = picks.state
        for row in picks.picked:
            within[row.family] += 1
    assert all(within.values())
    assert sum(within.values()) <= 4 * 12


@given(SEEDS)
def test_sp3_the_hot_set_ignores_the_order_of_its_inputs(seed: int) -> None:
    families, steps = hot_world(seed)
    items = list(families.items())
    random.Random(seed + 1).shuffle(items)  # noqa: S311 - a model world, not a secret
    shuffled_families = dict(items)
    first, second = HotSetState(), HotSetState()
    for moment, inputs in steps:
        twin = HotInputs(
            ranking=inputs.ranking,
            families=shuffled_families,
            eligible=frozenset(sorted(inputs.eligible, reverse=True)),
            pins=inputs.pins,
            alarms=frozenset(sorted(inputs.alarms, reverse=True)),
            engaged=inputs.engaged,
            tradfi_open=inputs.tradfi_open,
        )
        one = select_hot(first, CONFIG, moment, inputs)
        two = select_hot(second, CONFIG, moment, twin)
        assert one == two
        first, second = one.state, two.state


@given(SEEDS)
def test_sp3_candidates_and_ranks_ignore_row_order(seed: int) -> None:
    rows = candidate_rows(seed)
    permuted = list(rows)
    random.Random(seed + 1).shuffle(permuted)  # noqa: S311 - a model world, not a secret
    one = brain_candidates(
        CandidateState(), CandidateConfig(per_cycle=5), 0, rows, btc=NORMAL_BTC, tradfi_open=True
    )
    two = brain_candidates(
        CandidateState(),
        CandidateConfig(per_cycle=5),
        0,
        permuted,
        btc=NORMAL_BTC,
        tradfi_open=True,
    )
    assert one.picked == two.picked
    assert sorted(one.skipped) == sorted(two.skipped)
    scores = {
        row.symbol: attention_score({AttentionComponent.EV: Decimal(int(row.score)) / 100})
        for row in rows[:8]
    }
    assert rank(scores) == rank(dict(reversed(list(scores.items()))))


@given(SEEDS, st.sampled_from(SYMBOLS), st.integers(min_value=0, max_value=4))
def test_sp4_a_higher_rank_never_removes_the_symbol(seed: int, target: str, lift: int) -> None:
    _, steps = hot_world(seed)
    roomy = HotConfig(
        max_symbols=40, rank_enter=5, rank_leave=9, enter_after_ms=2_000, leave_after_ms=6_000,
        max_adds_per_s=40, crypto_min=0, tradfi_max=40, coinm_max=40, quarterly_max=40,
    )  # fmt: skip
    plain, raised = HotSetState(), HotSetState()
    for moment, inputs in steps:
        ranking = [s for s in inputs.ranking if s != target]
        position = inputs.ranking.index(target) if target in inputs.ranking else len(ranking)
        lower = list(ranking)
        lower.insert(position, target)
        higher = list(ranking)
        higher.insert(max(0, position - lift), target)
        quiet = replace(inputs, alarms=frozenset())
        plain = select_hot(plain, roomy, moment, replace(quiet, ranking=tuple(lower))).state
        raised = select_hot(raised, roomy, moment, replace(quiet, ranking=tuple(higher))).state
        if target in plain.members:
            assert target in raised.members


@given(SEEDS)
def test_sp5_churn_and_streams_stay_bounded(seed: int) -> None:
    _, steps = hot_world(seed)
    state = HotSetState()
    additions: list[int] = []
    for moment, inputs in steps:
        selection = select_hot(state, CONFIG, moment, inputs)
        state = selection.state
        additions += [moment] * len(selection.symbols(ShortlistAction.ADDED))
        assert sum(1 for t in additions if moment - t < 1_000) <= CONFIG.max_adds_per_s
        assert len(state.members) * CONFIG.streams_per_symbol <= CONFIG.max_streams
        assert len(state.members) <= CONFIG.max_symbols


@given(SEEDS, st.integers(min_value=2, max_value=6))
def test_sp5_alarms_on_a_full_set_never_thrash(seed: int, alarms: int) -> None:
    rng = random.Random(seed)  # noqa: S311 - a model world, not a secret
    members = [s for s in SYMBOLS if rng.random() < 0.9][: CONFIG.max_symbols]
    outsiders = [s for s in SYMBOLS if s not in members]
    if len(members) < CONFIG.max_symbols or len(outsiders) < alarms:
        return
    ringing = rng.sample(outsiders, alarms)
    ranking = tuple(members + [s for s in outsiders if s not in ringing] + ringing[: alarms // 2])
    families = dict.fromkeys(SYMBOLS, ScanFamily.CRYPTO)
    inputs = HotInputs(
        ranking=ranking, families=families, eligible=frozenset(SYMBOLS), pins=frozenset(),
        alarms=frozenset(ringing), engaged=frozenset(), tradfi_open=frozenset(),
    )  # fmt: skip
    roomy = replace(CONFIG, max_adds_per_s=10)
    state = HotSetState(members=frozenset(members))
    oracle_state = ranker.HotState(hot=set(members))
    oracle_config = replace(ORACLE_CONFIG, max_adds_per_s=10)
    previous_added: set[str] = set()
    for moment in range(0, 6_000, 1_000):
        selection = select_hot(state, roomy, moment, inputs)
        oracle = ranker.select_hot_step(oracle_state, oracle_config, moment, _oracle(inputs))
        added = set(selection.symbols(ShortlistAction.ADDED))
        removed = set(selection.symbols(ShortlistAction.REMOVED))
        assert not added & removed
        assert not previous_added & removed
        assert selection.state.members == oracle_state.hot
        assert [(symbol, "ALARM") for symbol in selection.symbols(ShortlistAction.ADDED)] == (
            oracle.added
        )
        if moment:
            assert not added
            assert not removed
        previous_added = added
        state = selection.state


@given(SEEDS, st.integers(min_value=1, max_value=8), st.integers(min_value=0, max_value=30))
def test_sp6_candidates_stay_within_the_cycle_and_day_budget(
    seed: int, per_cycle: int, per_day: int
) -> None:
    rows = candidate_rows(seed)
    rng = random.Random(seed)  # noqa: S311 - a model world, not a secret
    gaps = [rng.randint(1, 14_400_000) for _ in range(rng.randint(1, 20))]
    clock = ManualClock(0)
    config = CandidateConfig(per_cycle=per_cycle, per_day=per_day, dedupe_ms=0)
    state = CandidateState()
    per_day_count: dict[int, int] = {}
    for gap in gaps:
        clock.advance_ns(gap * 1_000_000)
        now = clock.now_utc_ns() // 1_000_000
        if now >= DAY:
            break
        picks = brain_candidates(state, config, now, rows, btc=NORMAL_BTC, tradfi_open=True)
        state = picks.state
        assert len(picks.picked) <= per_cycle
        per_day_count[now // DAY] = per_day_count.get(now // DAY, 0) + len(picks.picked)
        assert per_day_count[now // DAY] <= per_day


VALUES: Final = (
    None,
    Decimal("0.10"),
    Decimal("0.40"),
    Decimal("0.41"),
    Decimal("0.69"),
    Decimal("0.70"),
    Decimal("0.95"),
)
SP7_GROUPS: Final = (RegimeGroup.TREND_UP, RegimeGroup.RANGE, RegimeGroup.THIN)
"""Two market groups (they count as flips and freeze in a lock) and THIN (a conservative group
that never counts and keeps running in a lock: in ``active``, never as the published primary)."""
SP7_TOKENS: Final = (MarketLabel.UPTREND, MarketLabel.RANGE, ContextFact.SPREAD)


def sp7_steps(rng: random.Random) -> list[tuple[int, dict[RegimeGroup, Decimal | None]]]:
    """Random closes mixed with whole episodes (3 closes at 0.95, 4 at 0.10, one hour apart) of
    one group, so that the flip budget is reached in a real share of the examples."""
    steps: list[tuple[int, dict[RegimeGroup, Decimal | None]]] = []
    for _ in range(rng.randint(1, 12)):
        if rng.random() < 0.6:
            group = rng.choice(SP7_GROUPS)
            for value in [Decimal("0.95")] * 3 + [Decimal("0.10")] * 4:
                others = {g: rng.choice(VALUES) for g in SP7_GROUPS if g is not group}
                steps.append((1, {group: value, **others}))
        else:
            gap = rng.choice((1, 1, 1, 2, 5, 40, 24 * 7))
            steps.append((gap, {g: rng.choice(VALUES) for g in SP7_GROUPS}))
    return steps


@given(SEEDS, st.booleans())
def test_sp7_regime_hysteresis_and_flip_budget_equal_the_reference(
    seed: int, with_evidence: bool
) -> None:
    rng = random.Random(seed)  # noqa: S311 - a model world, not a secret
    params = RegimeParams()
    state = new_regime_state("ALTUSDT", params)
    machine = Machine()
    moment = 0
    streak = 0
    for gap, members in sp7_steps(rng):
        moment += gap * HOUR
        evidence = None
        proofs = None
        if with_evidence:
            evidence = {
                group: frozenset(token for token in SP7_TOKENS if rng.random() < 0.7)
                for group in SP7_GROUPS
            }
            proofs = {g.value: frozenset(token.value for token in e) for g, e in evidence.items()}
        step = step_regime(
            state,
            params,
            timeframe=Timeframe.H1,
            close_ms=moment,
            memberships=members,
            evidence=evidence,
        )
        expected = machine.step(
            moment, {g.value: v for g, v in members.items()}, fast=False, proofs=proofs
        )
        assert [(t.at_ms, t.change.value, t.group.value) for t in step.transitions] == expected
        previous = state
        state = step.state
        trend = members.get(RegimeGroup.TREND_UP)
        frozen = previous.locked_until_ms is not None and moment < previous.locked_until_ms
        high = trend is not None and trend >= params.enter_threshold
        streak = streak + 1 if high and not frozen else 0
        for transition in step.transitions:
            if transition.change is RegimeChange.ENTER and transition.group is RegimeGroup.TREND_UP:
                assert streak >= params.enter_bars
            if transition.change is RegimeChange.EXIT:
                since = previous.track(transition.group).since_ms
                assert since is not None
                assert moment - since >= params.min_dwell_ms
        for group in SCORED_GROUPS:
            assert len(state.track(group).exits) <= params.max_flips
        assert state.track(RegimeGroup.THIN).exits == ()
        if state.locked_until_ms is not None:
            assert step.reading.active <= {RegimeGroup.THIN}
            assert step.reading.primary is RegimeGroup.UNKNOWN
            assert step.reading.reason is RegimeReason.REGIME_UNSTABLE
        assert step.reading.primary.value == machine.primary()
        assert {group.value for group in step.reading.active} == machine.running()


@given(
    SEEDS,
    st.sampled_from((FeatureState.INSUFFICIENT_DATA, FeatureState.STALE, FeatureState.MISSING)),
)
def test_sp8_a_missing_component_never_raises_a_score(seed: int, missing: FeatureState) -> None:
    rng = random.Random(seed)  # noqa: S311 - a model world, not a secret
    components = list(AttentionComponent)
    weights = {c: Decimal(rng.randint(0, 5)) for c in components}
    weights[components[0]] += 1
    full = {c: Decimal(rng.randint(0, 100)) / 100 for c in components if rng.random() < 0.8}
    reduced: dict[AttentionComponent, Decimal | FeatureState] = dict(full)
    reduced.update(dict.fromkeys(rng.sample(components, rng.randint(0, 13)), missing))
    assert attention_score(reduced, weights).value <= attention_score(full, weights).value
