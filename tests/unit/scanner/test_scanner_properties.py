"""PROPERTY FILE 2 of Phases 10-11 (plan law L8): the scanner and ranking properties SP-1 to SP-8
(task OP7; OP9 appends SP-9). Properties only; every safety mutation is also killed by a named test
in the other files of this package (law L9).

  * SP-1: the hot set and the shortlist are subsets of the eligible symbols (pins excepted) and
    never hold an excluded or closed-session symbol; the product agrees with the oracle.
  * SP-2: the family maxima hold (pins are crypto here), the crypto reserve is never evicted below
    its minimum by a non-crypto entrant, and no family starves over a simulated day of candidates.
  * SP-3: determinism and row-permutation invariance (hot set, candidates, ranking).
  * SP-4: a higher rank, all else equal, never removes a symbol (no capacity pressure, no churn
    limit: the setting in which the claim is exact).
  * SP-5: additions in any 1000 ms are at most ``max_adds_per_s`` and the streams stay at most 900.
  * SP-6: the candidates of a 24 h ManualClock schedule stay within the cycle and the day budget.
  * SP-7: the regime hysteresis and flip budget equal the reference machine, and their invariants.
  * SP-8: INSUFFICIENT_DATA (any missing state) never raises an attention score.
"""

from collections.abc import Sequence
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
    RegimeChange,
    RegimeGroup,
    RegimeParams,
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


@st.composite
def hot_worlds(draw: st.DrawFn) -> tuple[dict[str, ScanFamily], list[tuple[int, HotInputs]]]:
    """A small universe and a sequence of evaluations (times strictly ascending)."""
    families = {s: draw(st.sampled_from(FAMILIES)) for s in SYMBOLS}
    families.update(dict.fromkeys(PINS_POOL, ScanFamily.CRYPTO))
    steps: list[tuple[int, HotInputs]] = []
    moment = 0
    for _ in range(draw(st.integers(min_value=1, max_value=7))):
        moment += draw(st.sampled_from((1, 400, 1_000, 2_000, 6_000)))
        order = draw(st.permutations(SYMBOLS))
        eligible = frozenset(draw(st.lists(st.sampled_from(SYMBOLS), max_size=16, unique=True)))
        steps.append(
            (
                moment,
                HotInputs(
                    ranking=tuple(order[: draw(st.integers(min_value=0, max_value=16))]),
                    families=families,
                    eligible=eligible | frozenset(PINS_POOL),
                    pins=frozenset(PINS_POOL[: draw(st.integers(min_value=0, max_value=2))]),
                    alarms=frozenset(draw(st.lists(st.sampled_from(SYMBOLS), max_size=3))),
                    engaged=frozenset(draw(st.lists(st.sampled_from(SYMBOLS), max_size=2))),
                    tradfi_open=frozenset(draw(st.lists(st.sampled_from(SYMBOLS), max_size=16))),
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


@given(hot_worlds())
def test_sp1_the_hot_set_holds_eligible_open_symbols_and_agrees_with_the_oracle(
    world: tuple[dict[str, ScanFamily], list[tuple[int, HotInputs]]],
) -> None:
    _, steps = world
    state, oracle_state = HotSetState(), ranker.HotState()
    for moment, inputs in steps:
        selection = select_hot(state, CONFIG, moment, inputs)
        oracle = ranker.select_hot_step(oracle_state, ORACLE_CONFIG, moment, _oracle(inputs))
        assert [(c.symbol, c.reason.value) for c in selection.changes if c.action is ShortlistAction.ADDED] == oracle.added
        state = selection.state
        assert state.members == oracle_state.hot
        protected = inputs.pins | inputs.engaged
        for symbol in state.members - protected:
            assert symbol in inputs.eligible
            if inputs.families[symbol] is ScanFamily.TRADFI:
                assert symbol in inputs.tradfi_open
        scores = {s: attention_score({AttentionComponent.EV: Decimal(i) / 20}) for i, s in enumerate(SYMBOLS)}
        assert set(shortlist(scores, inputs.eligible, 5)) <= inputs.eligible


@given(hot_worlds())
def test_sp2_family_maxima_and_the_crypto_reserve_hold(
    world: tuple[dict[str, ScanFamily], list[tuple[int, HotInputs]]],
) -> None:
    families, steps = world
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
                if change.reason is ShortlistReason.EVICTED and families[change.symbol] is ScanFamily.CRYPTO:
                    crypto = sum(1 for s in members if families[s] is ScanFamily.CRYPTO)
                    entrant = next(c for c in selection.changes[selection.changes.index(change) :] if c.action is ShortlistAction.ADDED)
                    assert families[entrant.symbol] is ScanFamily.CRYPTO or crypto > CONFIG.crypto_min
                members = members - {change.symbol}
            elif change.action is ShortlistAction.ADDED:
                members = members | {change.symbol}


@st.composite
def candidate_rows(draw: st.DrawFn) -> list[CandidateRow]:
    """Two to four symbols per family with random scores, sides and sectors."""
    rows: list[CandidateRow] = []
    for family in FAMILIES:
        for index in range(draw(st.integers(min_value=2, max_value=4))):
            rows.append(
                CandidateRow(
                    symbol=f"{family.value}{index}USDT",
                    side=draw(st.sampled_from((PositionDirection.LONG, PositionDirection.SHORT))),
                    score=Fraction(draw(st.integers(min_value=0, max_value=100))),
                    family=family,
                    sector=draw(st.sampled_from(("A", "B", "C", "D"))),
                    base_asset=f"{family.value}{index}",
                )
            )
    return rows


@given(candidate_rows())
def test_sp2_no_family_starves_over_a_simulated_day(rows: list[CandidateRow]) -> None:
    state = CandidateState()
    picked = dict.fromkeys(FAMILIES, 0)
    for cycle in range(24):
        picks = brain_candidates(state, CandidateConfig(), cycle * HOUR, rows, btc=NORMAL_BTC, tradfi_open=True)
        state = picks.state
        for row in picks.picked:
            picked[row.family] += 1
    assert all(picked.values())


@given(hot_worlds(), st.permutations(range(len(SYMBOLS) + len(PINS_POOL))))
def test_sp3_the_hot_set_ignores_the_order_of_its_inputs(
    world: tuple[dict[str, ScanFamily], list[tuple[int, HotInputs]]], order: Sequence[int]
) -> None:
    families, steps = world
    items = list(families.items())
    shuffled_families = dict(items[i] for i in order)
    first, second = HotSetState(), HotSetState()
    for moment, inputs in steps:
        twin = HotInputs(
            ranking=inputs.ranking,
            families=shuffled_families,
            eligible=frozenset(sorted(inputs.eligible, reverse=True)),
            pins=inputs.pins,
            alarms=frozenset(reversed(sorted(inputs.alarms))),
            engaged=inputs.engaged,
            tradfi_open=inputs.tradfi_open,
        )
        one = select_hot(first, CONFIG, moment, inputs)
        two = select_hot(second, CONFIG, moment, twin)
        assert one == two
        first, second = one.state, two.state


@given(candidate_rows(), st.permutations(range(16)))
def test_sp3_candidates_and_ranks_ignore_row_order(rows: list[CandidateRow], order: Sequence[int]) -> None:
    permuted = [rows[i] for i in order if i < len(rows)] + rows[16:]
    assert len(permuted) == len(rows)
    one = brain_candidates(CandidateState(), CandidateConfig(per_cycle=5), 0, rows, btc=NORMAL_BTC, tradfi_open=True)
    two = brain_candidates(CandidateState(), CandidateConfig(per_cycle=5), 0, permuted, btc=NORMAL_BTC, tradfi_open=True)
    assert one.picked == two.picked
    assert sorted(one.skipped) == sorted(two.skipped)
    scores = {row.symbol: attention_score({AttentionComponent.EV: Decimal(int(row.score)) / 100}) for row in rows}
    assert rank(scores) == rank(dict(reversed(list(scores.items()))))


@given(hot_worlds(), st.sampled_from(SYMBOLS), st.integers(min_value=0, max_value=4))
def test_sp4_a_higher_rank_never_removes_the_symbol(
    world: tuple[dict[str, ScanFamily], list[tuple[int, HotInputs]]], target: str, lift: int
) -> None:
    _, steps = world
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
        plain = select_hot(plain, roomy, moment, HotInputs(**{**_fields(inputs), "ranking": tuple(lower)})).state
        raised = select_hot(raised, roomy, moment, HotInputs(**{**_fields(inputs), "ranking": tuple(higher)})).state
        if target in plain.members:
            assert target in raised.members


def _fields(inputs: HotInputs) -> dict[str, object]:
    return {
        "ranking": inputs.ranking,
        "families": inputs.families,
        "eligible": inputs.eligible,
        "pins": inputs.pins,
        "alarms": frozenset(),
        "engaged": inputs.engaged,
        "tradfi_open": inputs.tradfi_open,
    }


@given(hot_worlds())
def test_sp5_churn_and_streams_stay_bounded(
    world: tuple[dict[str, ScanFamily], list[tuple[int, HotInputs]]],
) -> None:
    _, steps = world
    state = HotSetState()
    additions: list[int] = []
    for moment, inputs in steps:
        selection = select_hot(state, CONFIG, moment, inputs)
        state = selection.state
        additions += [moment] * len(selection.symbols(ShortlistAction.ADDED))
        assert sum(1 for t in additions if moment - t < 1_000) <= CONFIG.max_adds_per_s
        assert len(state.members) * CONFIG.streams_per_symbol <= CONFIG.max_streams
        assert len(state.members) <= CONFIG.max_symbols


@given(
    candidate_rows(),
    st.lists(st.integers(min_value=1, max_value=7_200_000), min_size=1, max_size=40),
    st.integers(min_value=1, max_value=8),
    st.integers(min_value=0, max_value=30),
)
def test_sp6_candidates_stay_within_the_cycle_and_day_budget(
    rows: list[CandidateRow], gaps: list[int], per_cycle: int, per_day: int
) -> None:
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


VALUES: Final = (None, Decimal("0.10"), Decimal("0.40"), Decimal("0.41"), Decimal("0.69"), Decimal("0.70"), Decimal("0.95"))


@given(
    st.lists(
        st.tuples(st.integers(min_value=1, max_value=40), st.sampled_from(VALUES), st.sampled_from(VALUES)),
        min_size=1,
        max_size=60,
    )
)
def test_sp7_regime_hysteresis_and_flip_budget_equal_the_reference(
    steps: list[tuple[int, Decimal | None, Decimal | None]],
) -> None:
    params = RegimeParams()
    state = new_regime_state("ALTUSDT", params)
    machine = Machine()
    moment = 0
    streak = 0
    for gap, trend, rang in steps:
        moment += gap * HOUR
        members = {RegimeGroup.TREND_UP: trend, RegimeGroup.RANGE: rang}
        step = step_regime(state, params, timeframe=Timeframe.H1, close_ms=moment, memberships=members)
        expected = machine.step(moment, False, {g.value: v for g, v in members.items()})
        assert [(t.at_ms, t.change.value, t.group.value) for t in step.transitions] == expected
        previous = state
        state = step.state
        streak = streak + 1 if trend is not None and trend >= Decimal("0.70") else 0
        for transition in step.transitions:
            if transition.change is RegimeChange.ENTER and transition.group is RegimeGroup.TREND_UP:
                assert streak >= params.enter_bars
            if transition.change is RegimeChange.EXIT:
                since = previous.track(transition.group).since_ms
                assert since is not None
                assert moment - since >= params.min_dwell_ms
        for group in SCORED_GROUPS:
            assert len(state.track(group).exits) <= params.max_flips
        assert state.primary.value == machine.primary()


@given(
    st.dictionaries(st.sampled_from(tuple(AttentionComponent)), st.integers(min_value=0, max_value=100)),
    st.lists(st.sampled_from(tuple(AttentionComponent)), unique=True),
    st.sampled_from((FeatureState.INSUFFICIENT_DATA, FeatureState.STALE, FeatureState.MISSING)),
    st.lists(st.integers(min_value=0, max_value=5), min_size=13, max_size=13),
)
def test_sp8_a_missing_component_never_raises_a_score(
    values: dict[AttentionComponent, int],
    hidden: list[AttentionComponent],
    missing: FeatureState,
    raw_weights: list[int],
) -> None:
    weights = {c: Decimal(w + (1 if i == 0 else 0)) for i, (c, w) in enumerate(zip(AttentionComponent, raw_weights, strict=True))}
    full = {c: Decimal(v) / 100 for c, v in values.items()}
    reduced: dict[AttentionComponent, Decimal | FeatureState] = dict(full)
    reduced.update(dict.fromkeys(hidden, missing))
    assert attention_score(reduced, weights).value <= attention_score(full, weights).value
