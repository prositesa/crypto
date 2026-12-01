"""Ranking (task OP7 "Ranking"): the attention score (SP-8 as a named rule), ties, the shortlist,
the scan components, select_hot and brain_candidates as named sequences ported from the lane P0-5
oracle's self-test, and their agreement with the Fraction oracle (oracles/ranker.py)."""

from collections.abc import Iterable, Mapping
from decimal import Decimal
from fractions import Fraction
from typing import Final, cast

import pytest

from tests.unit.scanner.oracles import ranker
from trader_domain.btc_state import BtcReading, BtcState
from trader_domain.exchange_models import PositionDirection
from trader_domain.scan_features import (
    KlineFeatures,
    MarkFeatures,
    OpenInterestChange,
    TickerFeatures,
)
from trader_domain.scan_rank import (
    DEFAULT_ATTENTION_WEIGHTS,
    DEFAULT_FAMILY_WEIGHTS,
    AttentionComponent,
    AttentionScore,
    CandidateConfig,
    CandidatePicks,
    CandidateRow,
    CandidateSkip,
    CandidateState,
    HotConfig,
    HotInputs,
    HotSelection,
    HotSetState,
    attention_score,
    brain_candidates,
    rank,
    scan_components,
    select_hot,
    shortlist,
)
from trader_domain.scan_vocab import FeatureState, ScanFamily, ShortlistAction, ValueLabel

C = AttentionComponent
ADDED: Final = ShortlistAction.ADDED
REMOVED: Final = ShortlistAction.REMOVED
SKIPPED: Final = ShortlistAction.SKIPPED
PINS: Final = frozenset({"BTCUSDT", "ETHUSDT"})
SYMS: Final = tuple(f"C{i:03d}USDT" for i in range(100))
CRYPTO: Final = ScanFamily.CRYPTO
LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT


def score(value: str, **missing: FeatureState) -> AttentionScore:
    """A score with every component ``value`` except the named missing ones."""
    components: dict[AttentionComponent, Decimal | FeatureState] = dict.fromkeys(C, Decimal(value))
    for name, state in missing.items():
        components[AttentionComponent[name]] = state
    return attention_score(components)


# --- attention_score --------------------------------------------------------------------------


def test_equal_components_with_equal_weights_score_their_value() -> None:
    full = score("0.5")
    assert full.value == Fraction(1, 2)
    assert full.missing == ()
    assert full.label is ValueLabel.UNCALIBRATED
    assert full.display == Decimal("0.500000000")
    assert set(DEFAULT_ATTENTION_WEIGHTS) == set(C)


def test_a_missing_component_adds_zero_and_is_flagged() -> None:
    """SP-8 as a named rule, and the mutation "a missing component imputed as 1"."""
    part = score("0.5", OI=FeatureState.INSUFFICIENT_DATA)
    assert part.missing == ((C.OI, FeatureState.INSUFFICIENT_DATA),)
    assert part.value == Fraction(6, 13)
    worst = attention_score({**dict.fromkeys(C, Decimal("0.5")), C.OI: Decimal(0)})
    assert part.value == worst.value
    best = attention_score({**dict.fromkeys(C, Decimal("0.5")), C.OI: Decimal(1)})
    assert part.value < best.value
    absent = attention_score({c: Decimal("0.5") for c in C if c is not C.OI})
    assert absent.value == part.value
    assert absent.missing == ((C.OI, FeatureState.MISSING),)


def test_bad_components_and_weights_are_refused() -> None:
    with pytest.raises(TypeError, match="AttentionComponent"):
        attention_score({"bench": Decimal(1)})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        attention_score({C.EV: Decimal("1.01")})
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        attention_score({C.EV: 0.5})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="OK is not"):
        attention_score({C.EV: FeatureState.OK})
    with pytest.raises(ValueError, match="every component"):
        attention_score({}, {C.EV: Decimal(1)})
    with pytest.raises(ValueError, match="positive total"):
        attention_score({}, dict.fromkeys(C, Decimal(0)))


def test_the_score_agrees_with_the_oracle() -> None:
    weights = {c: Decimal(i + 1) for i, c in enumerate(C)}
    values = {c: Decimal(i) / 20 for i, c in enumerate(C) if i % 4}
    got = attention_score(values, weights)
    expected = ranker.attention_score(
        {c.value: str(values[c]) if c in values else None for c in C},
        {c.value: str(weights[c]) for c in C},
    )
    assert got.value == expected.value
    assert tuple(c.value for c, _ in got.missing) == expected.missing


# --- rank and shortlist -------------------------------------------------------------------------


def test_ties_are_broken_by_symbol_whatever_the_insertion_order() -> None:
    """M10-21: dict-order ties."""
    scores = {"BBBUSDT": score("0.5"), "AAAUSDT": score("0.5"), "CCCUSDT": score("0.9")}
    assert rank(scores) == ("CCCUSDT", "AAAUSDT", "BBBUSDT")
    assert rank(dict(reversed(list(scores.items())))) == rank(scores)
    assert list(rank(scores)) == ranker.rank({s: v.value for s, v in scores.items()})


def test_the_shortlist_holds_eligible_symbols_only() -> None:
    """M10-22: an excluded symbol is never shortlisted, however high its score."""
    scores = {"EXCLUSDT": score("1"), "AAAUSDT": score("0.5"), "BBBUSDT": score("0.4")}
    assert shortlist(scores, frozenset({"AAAUSDT", "BBBUSDT"}), 5) == ("AAAUSDT", "BBBUSDT")
    assert shortlist(scores, frozenset({"AAAUSDT", "BBBUSDT"}), 1) == ("AAAUSDT",)
    with pytest.raises(ValueError, match="top_n"):
        shortlist(scores, frozenset(), -1)


# --- scan components ------------------------------------------------------------------------------


def _features(z_60: float | None, vr_60: float | None) -> KlineFeatures:
    return KlineFeatures(
        symbol="ALTUSDT", as_of_ms=0, bar_open_ms=0,
        close=Decimal(1), r_1s=0.0, r_5s=0.0, r_60s=0.0,
        r_5m=0.0, r_15m=0.0, vr_5s=1.0, vr_60=vr_60, ti_60=0.0, sigma_1m=0.001, z_5s=0.0,
        z_60=z_60, state=FeatureState.OK,
    )  # fmt: skip


def test_scan_components_are_ramps_and_the_rest_missing() -> None:
    components = scan_components(
        _features(-3.0, 3.0),
        fresh=True,
        ticker=TickerFeatures(
            as_of_ms=0, quote_volume_24h=Decimal("31622776.601683793"), trades_per_s=None
        ),
        mark=MarkFeatures(
            as_of_ms=0,
            basis_bps=0.0,
            funding_rate=-0.0005,
            funding_rate_change_1h=None,
            funding_in_ms=0,
        ),
        open_interest=OpenInterestChange(as_of_ms=0, age_ms=0, change_5m=None, change_1h=0.1),
    )
    assert components[C.VOLATILITY] == Decimal("0.500000000")
    assert components[C.VOLUME] == Decimal("0.500000000")
    assert components[C.LIQUIDITY] == Decimal("0.500000000")
    assert components[C.FUNDING] == Decimal("0.500000000")
    assert components[C.OI] == Decimal("1.000000000")
    assert components[C.EV] is FeatureState.MISSING
    blind = scan_components(_features(None, None), fresh=True)
    assert blind[C.VOLATILITY] is FeatureState.INSUFFICIENT_DATA
    assert blind[C.LIQUIDITY] is FeatureState.MISSING


def test_a_stale_row_gives_stale_components_never_fresh_values() -> None:
    """M10-25: a stale row is never ranked as fresh."""
    stale = scan_components(_features(9.0, 9.0), fresh=False)
    assert stale[C.VOLATILITY] is FeatureState.STALE
    assert stale[C.VOLUME] is FeatureState.STALE
    fresh = attention_score(scan_components(_features(9.0, 9.0), fresh=True))
    assert attention_score(stale).value < fresh.value


# --- select_hot: named sequences (the oracle's self-test, then more) ----------------------------


def world(
    ranking: Iterable[str],
    families: Mapping[str, ScanFamily],
    eligible: Iterable[str],
    *,
    pins: frozenset[str] = PINS,
    alarms: Iterable[str] = (),
    engaged: Iterable[str] = (),
    tradfi_open: Iterable[str] = (),
) -> HotInputs:
    """One evaluation's inputs."""
    return HotInputs(
        ranking=tuple(ranking),
        families=families,
        eligible=frozenset(eligible),
        pins=pins,
        alarms=frozenset(alarms),
        engaged=frozenset(engaged),
        tradfi_open=frozenset(tradfi_open),
    )


FAMILY: Final = dict.fromkeys((*SYMS, "BTCUSDT", "ETHUSDT"), CRYPTO)
ELIGIBLE: Final = frozenset(FAMILY)


def test_pins_enter_first_and_nobody_before_three_seconds_in_the_top_30() -> None:
    state = HotSetState()
    first = select_hot(state, HotConfig(), 0, world(SYMS, FAMILY, ELIGIBLE))
    assert first.symbols(ADDED) == ("BTCUSDT", "ETHUSDT")
    second = select_hot(first.state, HotConfig(), 2_999, world(SYMS, FAMILY, ELIGIBLE))
    assert second.symbols(ADDED) == ()
    third = select_hot(second.state, HotConfig(), 3_000, world(SYMS, FAMILY, ELIGIBLE))
    assert third.symbols(ADDED) == SYMS[:4]
    assert third.symbols(SKIPPED)[0] == SYMS[4]
    assert next(c.reason.value for c in third.changes if c.action is SKIPPED) == "CHURN"


def _fill(
    state: HotSetState, start: int, steps: int, inputs: HotInputs, config: HotConfig | None = None
) -> tuple[HotSetState, int]:
    moment = start
    for _ in range(steps):
        moment += 1_000
        state = select_hot(state, config or HotConfig(), moment, inputs).state
    return state, moment


def test_the_top_30_fills_at_the_churn_rate_and_an_alarm_enters_at_once() -> None:
    state = select_hot(HotSetState(), HotConfig(), 0, world(SYMS, FAMILY, ELIGIBLE)).state
    state = select_hot(state, HotConfig(), 3_000, world(SYMS, FAMILY, ELIGIBLE)).state
    state, moment = _fill(state, 3_000, 10, world(SYMS, FAMILY, ELIGIBLE))
    assert state.members == PINS | set(SYMS[:30])
    alarm = select_hot(
        state, HotConfig(), moment + 1, world(SYMS, FAMILY, ELIGIBLE, alarms=[SYMS[90]])
    )
    assert alarm.symbols(ADDED) == (SYMS[90],)
    assert [c.reason.value for c in alarm.changes if c.action is ADDED] == ["ALARM"]


def test_a_member_leaves_after_exactly_120_s_outside_the_top_60() -> None:
    state = select_hot(HotSetState(), HotConfig(), 0, world(SYMS, FAMILY, ELIGIBLE)).state
    state = select_hot(state, HotConfig(), 3_000, world(SYMS, FAMILY, ELIGIBLE)).state
    state, moment = _fill(state, 3_000, 10, world(SYMS, FAMILY, ELIGIBLE))
    moved = SYMS[30:] + SYMS[:30]
    base = moment + 1
    state = select_hot(state, HotConfig(), base, world(moved, FAMILY, ELIGIBLE)).state
    early = select_hot(
        state, HotConfig(), base + 119_999, world(moved, FAMILY, ELIGIBLE, engaged=[SYMS[0]])
    )
    assert not set(early.symbols(REMOVED)) & set(SYMS[:30])
    late = select_hot(
        early.state, HotConfig(), base + 120_000, world(moved, FAMILY, ELIGIBLE, engaged=[SYMS[0]])
    )
    assert SYMS[0] in late.state.members
    assert late.state.members >= PINS
    assert not set(SYMS[1:30]) & late.state.members
    assert {c.reason.value for c in late.changes if c.action is REMOVED} == {"OUT_OF_TOP"}


FAMILY2: Final = {
    "BTCUSDT": CRYPTO, "ETHUSDT": CRYPTO, "A": CRYPTO, "B": CRYPTO, "T1": ScanFamily.TRADFI,
    "T2": ScanFamily.TRADFI, "T3": ScanFamily.TRADFI,
}  # fmt: skip
ORDER2: Final = ("A", "B", "T1", "T2", "T3")


def test_eviction_family_maxima_sessions_and_the_crypto_reserve() -> None:
    """M10-20: the family quota (TradFi at most 1 here)."""
    config = HotConfig(max_symbols=4, max_adds_per_s=100, crypto_min=2, tradfi_max=1)
    open_ = ("T1", "T2", "T3")
    state = select_hot(
        HotSetState(), config, 0, world(ORDER2, FAMILY2, FAMILY2, tradfi_open=open_)
    ).state
    state = select_hot(
        state, config, 3_000, world(ORDER2, FAMILY2, FAMILY2, tradfi_open=open_)
    ).state
    assert state.members == PINS | {"A", "B"}
    evict = select_hot(
        state, config, 3_001, world(ORDER2, FAMILY2, FAMILY2, alarms=["T1"], tradfi_open=open_)
    )
    assert evict.symbols(ADDED) == ("T1",)
    assert evict.symbols(REMOVED) == ("B",)
    capped = select_hot(
        evict.state,
        config,
        3_002,
        world(ORDER2, FAMILY2, FAMILY2, alarms=["T2"], tradfi_open=open_),
    )
    assert ("T2", "FAMILY_MAX") in [
        (c.symbol, c.reason.value) for c in capped.changes if c.action is SKIPPED
    ]
    closed = select_hot(
        HotSetState(members=frozenset({"BTCUSDT", "ETHUSDT", "A", "T1"})),
        config,
        10,
        world(ORDER2, FAMILY2, FAMILY2),
    )
    assert [(c.symbol, c.reason.value) for c in closed.changes if c.action is REMOVED] == [
        ("T1", "SESSION_CLOSED")
    ]
    reserve = HotConfig(max_symbols=4, max_adds_per_s=100, crypto_min=4)
    kept = select_hot(
        HotSetState(members=frozenset({"BTCUSDT", "ETHUSDT", "A", "B"})),
        reserve,
        0,
        world(("A", "B", "T3"), FAMILY2, FAMILY2, alarms=["T3"], tradfi_open=["T3"]),
    )
    assert [(c.symbol, c.reason.value) for c in kept.changes if c.action is SKIPPED] == [
        ("T3", "FULL")
    ]
    assert kept.state.members == {"BTCUSDT", "ETHUSDT", "A", "B"}


def test_an_ineligible_pin_stays_and_an_ineligible_member_leaves() -> None:
    config = HotConfig(max_symbols=4, max_adds_per_s=100, crypto_min=2, tradfi_max=1)
    out = select_hot(
        HotSetState(members=frozenset({"BTCUSDT", "ETHUSDT", "A"})),
        config,
        0,
        world(ORDER2, FAMILY2, set(FAMILY2) - {"BTCUSDT", "A"}),
    )
    assert "BTCUSDT" in out.state.members
    assert [(c.symbol, c.reason.value) for c in out.changes if c.action is REMOVED] == [
        ("A", "INELIGIBLE")
    ]


def test_a_member_whose_family_disappears_leaves_as_ineligible() -> None:
    """A non-pinned member whose family mapping is gone (a delisting in progress) leaves at once."""
    config = HotConfig(max_symbols=4, max_adds_per_s=100, crypto_min=2, tradfi_max=1)
    families = {symbol: family for symbol, family in FAMILY2.items() if symbol != "A"}
    out = select_hot(
        HotSetState(members=frozenset({"BTCUSDT", "ETHUSDT", "A"})),
        config,
        0,
        world(ORDER2, families, FAMILY2),
    )
    assert [(c.symbol, c.reason.value) for c in out.changes if c.action is REMOVED] == [
        ("A", "INELIGIBLE")
    ]


def test_two_alarms_on_a_full_set_never_evict_each_other() -> None:
    """Review round 2 (the reviewer's case): 40 members and two alarms ranked below all of them.
    Each alarm evicts the worst plain member once; an alarming member is never a victim, so the
    two never swap (they used to, every second)."""
    members = [f"C{i:02d}USDT" for i in range(1, 41)]
    ranking = (*members, *(f"X{i:03d}USDT" for i in range(41, 90)), "BUSDT", "AUSDT")
    families = dict.fromkeys(ranking, CRYPTO)
    inputs = HotInputs(
        ranking=ranking, families=families, eligible=frozenset(ranking), pins=frozenset(),
        alarms=frozenset({"AUSDT", "BUSDT"}), engaged=frozenset(), tradfi_open=frozenset(),
    )  # fmt: skip
    state = HotSetState(members=frozenset(members))
    first = select_hot(state, HotConfig(), 0, inputs)
    assert [(c.action.value, c.symbol, c.reason.value) for c in first.changes] == [
        ("REMOVED", "C40USDT", "EVICTED"),
        ("ADDED", "BUSDT", "ALARM"),
        ("REMOVED", "C39USDT", "EVICTED"),
        ("ADDED", "AUSDT", "ALARM"),
    ]
    state = first.state
    for moment in range(1_000, 5_000, 1_000):
        again = select_hot(state, HotConfig(), moment, inputs)
        assert again.changes == ()
        state = again.state
    assert {"AUSDT", "BUSDT"} <= state.members
    oracle_state = ranker.HotState(hot=set(members))
    oracle = ranker.select_hot_step(oracle_state, ranker.HotConfig(), 0, _oracle_world(inputs))
    assert oracle.removed == [("C40USDT", "EVICTED"), ("C39USDT", "EVICTED")]
    full = select_hot(
        HotSetState(members=frozenset(members)), HotConfig(), 0,
        HotInputs(
            ranking=ranking, families=families, eligible=frozenset(ranking), pins=frozenset(),
            alarms=frozenset(members) | {"AUSDT"}, engaged=frozenset(), tradfi_open=frozenset(),
        ),
    )  # fmt: skip
    assert [(c.symbol, c.reason.value) for c in full.changes] == [("AUSDT", "FULL")]


def test_a_symbol_without_a_family_never_enters_as_a_non_pin() -> None:
    out = select_hot(
        HotSetState(),
        HotConfig(),
        0,
        world(["NEWUSDT"], {}, {"NEWUSDT"}, pins=frozenset(), alarms=["NEWUSDT"]),
    )
    assert [(c.symbol, c.reason.value) for c in out.changes] == [("NEWUSDT", "INELIGIBLE")]


def test_the_configuration_keeps_the_stream_limit() -> None:
    """M10-27: at most 900 streams on one connection (40 x 4 = 160 by default)."""
    assert HotConfig().max_symbols * HotConfig().streams_per_symbol <= 900
    HotConfig(max_symbols=225, streams_per_symbol=4)
    with pytest.raises(ValueError, match="max_streams"):
        HotConfig(max_symbols=226, streams_per_symbol=4)
    with pytest.raises(ValueError, match="rank_enter"):
        HotConfig(rank_enter=61)
    with pytest.raises(ValueError, match="crypto_min"):
        HotConfig(crypto_min=41)


def test_pins_beyond_capacity_are_kept_and_nobody_else_enters() -> None:
    config = HotConfig(max_symbols=3, max_adds_per_s=100, crypto_min=0)
    pins = frozenset({"BTCUSDT", "ETHUSDT", "C000USDT", "C001USDT"})
    out = select_hot(
        HotSetState(), config, 0, world(SYMS, FAMILY, ELIGIBLE, pins=pins, alarms=[SYMS[50]])
    )
    assert out.state.members == pins
    assert [(c.symbol, c.reason.value) for c in out.changes if c.action is SKIPPED] == [
        (SYMS[50], "FULL")
    ]


def test_a_higher_score_never_removes_the_symbol() -> None:
    """SP-4 as a named sequence (the oracle's case)."""
    plain, raised = HotSetState(), HotSetState()
    base = list(SYMS[:50])
    up = [SYMS[35]] + [s for s in base if s != SYMS[35]]
    for moment in (0, 3_000, 4_000, 5_000, 6_000, 7_000, 8_000, 9_000, 10_000):
        plain = select_hot(plain, HotConfig(), moment, world(base, FAMILY, ELIGIBLE)).state
        raised = select_hot(raised, HotConfig(), moment, world(up, FAMILY, ELIGIBLE)).state
    assert SYMS[35] in raised.members
    assert SYMS[35] not in plain.members


def test_time_must_not_go_backwards() -> None:
    state = select_hot(HotSetState(), HotConfig(), 10, world(SYMS, FAMILY, ELIGIBLE)).state
    with pytest.raises(ValueError, match="time order"):
        select_hot(state, HotConfig(), 9, world(SYMS, FAMILY, ELIGIBLE))


def _oracle_world(inputs: HotInputs) -> ranker.HotWorld:
    return ranker.HotWorld(
        ranking=list(inputs.ranking),
        family={s: f.value for s, f in inputs.families.items()},
        eligible=inputs.eligible,
        pins=inputs.pins,
        alarms=inputs.alarms,
        engaged=inputs.engaged,
        tradfi_open=inputs.tradfi_open,
    )


def agree(selection: HotSelection, oracle: ranker.StepResult) -> None:
    """The product's changes equal the oracle's (additions in order, removals, skips)."""
    assert [
        (c.symbol, c.reason.value) for c in selection.changes if c.action is ADDED
    ] == oracle.added
    assert sorted(
        (c.symbol, c.reason.value) for c in selection.changes if c.action is REMOVED
    ) == sorted(oracle.removed)
    assert {
        c.symbol: c.reason.value for c in selection.changes if c.action is SKIPPED
    } == oracle.skipped


def test_a_day_of_hot_set_steps_agrees_with_the_oracle() -> None:
    families = {
        **FAMILY,
        "T1USDT": ScanFamily.TRADFI,
        "T2USDT": ScanFamily.TRADFI,
    }
    pool = [*SYMS, "T1USDT", "T2USDT"]
    config = HotConfig(max_symbols=12, crypto_min=4, tradfi_max=1, max_adds_per_s=2)
    state, oracle_state = HotSetState(), ranker.HotState()
    oracle_config = ranker.HotConfig(max_symbols=12, crypto_min=4, tradfi_max=1, max_adds_per_s=2)
    for step in range(400):
        moment = step * 2_000
        shift = (step * 7) % len(pool)
        ranking = pool[shift:] + pool[:shift]
        inputs = world(
            ranking[:70], families, frozenset(pool) - {pool[step % 50]},
            alarms=[pool[(step * 13) % len(pool)]] if step % 9 == 0 else [],
            engaged=[pool[3]] if step % 50 < 25 else [],
            tradfi_open=["T1USDT", "T2USDT"] if (step // 40) % 2 == 0 else [],
        )  # fmt: skip
        selection = select_hot(state, config, moment, inputs)
        agree(
            selection,
            ranker.select_hot_step(oracle_state, oracle_config, moment, _oracle_world(inputs)),
        )
        state = selection.state
        assert state.members == oracle_state.hot


# --- brain_candidates --------------------------------------------------------------------------


def btc(state: BtcState = BtcState.NORMAL) -> BtcReading:
    """A BTC reading with the latch of its state."""
    return BtcReading(
        as_of_ms=0, state=state, z_60=None, z_300=None, z_3600=None, sigma_1m=None,
        vol_ratio=None, down_latched=state is BtcState.SHOCK_DOWN,
        up_latched=state is BtcState.SHOCK_UP, last_down_ms=None, last_up_ms=None,
    )  # fmt: skip


def rows() -> list[CandidateRow]:
    """The oracle's self-test rows."""
    out = [
        CandidateRow(
            symbol=f"C{i}USDT",
            side=LONG,
            score=Fraction(100 - i),
            family=CRYPTO,
            sector=f"S{i % 3}",
            base_asset=f"C{i}",
        )
        for i in range(10)
    ]
    out += [
        CandidateRow(
            symbol=f"T{i}USDT",
            side=LONG,
            score=Fraction(50),
            family=ScanFamily.TRADFI,
            sector="TradFi",
            base_asset=f"T{i}",
        )
        for i in range(5)
    ]
    return out


def oracle_rows(items: Iterable[CandidateRow]) -> list[ranker.Row]:
    """The rows for the oracle."""
    return [
        ranker.Row(r.symbol, r.side.value, r.score, r.family.value, r.sector, r.base_asset)
        for r in items
    ]


def cycle(
    state: CandidateState,
    moment: int,
    items: Iterable[CandidateRow],
    config: CandidateConfig | None = None,
    **kwargs: object,
) -> CandidatePicks:
    """One product cycle with the oracle's defaults."""
    return brain_candidates(
        state,
        config or CandidateConfig(),
        moment,
        list(items),
        btc=kwargs.get("btc", btc()),  # type: ignore[arg-type]
        tradfi_open=bool(kwargs.get("tradfi_open", True)),
        empty_margin_families=kwargs.get("empty", frozenset()),  # type: ignore[arg-type]
    )


def test_a_simulated_day_fills_every_cycle_and_no_family_starves() -> None:
    """SP-2 as a named sequence: 96 cycles x 3 picks; the oracle's counts."""
    state, oracle_state = CandidateState(), ranker.CandState()
    counts = dict.fromkeys(ScanFamily, 0)
    for index in range(96):
        picks = cycle(state, index * 900_000, rows(), CandidateConfig(per_day=None))
        expected, _ = ranker.brain_candidates(
            oracle_state, index * 900_000, oracle_rows(rows()), ranker.CandParams()
        )
        assert [(r.symbol, r.side.value) for r in picks.picked] == [
            (r.symbol, r.side) for r in expected
        ]
        state = picks.state
        for row in picks.picked:
            counts[row.family] += 1
    assert sum(counts.values()) == 288
    assert all(counts.values())
    # Retained60:25 shares normalize to12:5 while both families are active.
    assert abs(Fraction(counts[CRYPTO], 288) - Fraction(12, 17)) <= Fraction(5, 100)


def test_retained_family_weights_renormalize_without_new_policy_values() -> None:
    assert dict(DEFAULT_FAMILY_WEIGHTS) == {
        CRYPTO: Fraction(60, 100),
        ScanFamily.TRADFI: Fraction(25, 100),
    }
    crypto_only = cycle(
        CandidateState(),
        0,
        [r for r in rows() if r.family is CRYPTO],
        CandidateConfig(per_day=None),
    )
    tradfi_only = cycle(
        CandidateState(),
        0,
        [r for r in rows() if r.family is ScanFamily.TRADFI],
        CandidateConfig(per_day=None),
    )
    assert len(crypto_only.picked) == 3
    assert {r.family for r in crypto_only.picked} == {CRYPTO}
    # The existing sector cap limits this one-sector fixture to2, despite3 available slots.
    assert len(tradfi_only.picked) == 2
    assert {r.family for r in tradfi_only.picked} == {ScanFamily.TRADFI}


@pytest.mark.parametrize("removed", ["COINM", "QUARTERLY"])
def test_cancelled_families_cannot_enter_hot_or_candidate_quota(removed: str) -> None:
    with pytest.raises(ValueError, match=r"ScanFamily"):
        ScanFamily(removed)
    with pytest.raises(TypeError, match=r"ScanFamily"):
        CandidateRow(
            symbol="REMOVED",
            side=LONG,
            score=Fraction(1),
            family=cast("ScanFamily", removed),
            sector="S",
            base_asset="X",
        )
    with pytest.raises(TypeError, match=r"supported ScanFamily"):
        world(("REMOVED",), {"REMOVED": cast("ScanFamily", removed)}, ("REMOVED",))
    with pytest.raises(ValueError, match=r"unsupported scan family"):
        ranker.Row("REMOVED", "LONG", Fraction(1), removed, "S", "X")
    with pytest.raises(ValueError, match=r"unsupported scan family"):
        ranker.HotWorld(["REMOVED"], {"REMOVED": removed}, frozenset({"REMOVED"}), frozenset())


def test_dedupe_side_flip_sector_cap_and_the_per_cycle_quota() -> None:
    """M10-26: never above the quota; dedupe 3600 s unless the side flips; 2 per sector."""
    first = cycle(CandidateState(), 0, rows(), CandidateConfig(per_cycle=8, per_day=None))
    assert len(first.picked) == 8
    again = cycle(first.state, 1_000, rows(), CandidateConfig(per_cycle=8, per_day=None))
    assert not {r.symbol for r in again.picked} & {r.symbol for r in first.picked}
    flip_row = next(r for r in rows() if r.symbol == first.picked[0].symbol)
    flip = cycle(
        again.state,
        2_000,
        [
            CandidateRow(
                symbol=flip_row.symbol,
                side=SHORT,
                score=flip_row.score,
                family=flip_row.family,
                sector=flip_row.sector,
                base_asset=flip_row.base_asset,
            )
        ],
        CandidateConfig(per_cycle=1, per_day=None),
    )
    assert [r.symbol for r in flip.picked] == [flip_row.symbol]
    crypto = cycle(
        CandidateState(), 0, [r for r in rows() if r.family is CRYPTO], CandidateConfig(per_cycle=8)
    )
    assert len(crypto.picked) == 6
    assert max(sum(1 for r in crypto.picked if r.sector == s) for s in ("S0", "S1", "S2")) == 2
    assert {reason for _, _, reason in crypto.skipped} == {CandidateSkip.SECTOR_CAP}
    capped = cycle(CandidateState(), 0, rows())
    assert len(capped.picked) == 3
    assert CandidateSkip.QUOTA in {reason for _, _, reason in capped.skipped}


def test_the_btc_state_vetoes_against_the_side_and_unknown_vetoes_both() -> None:
    extra = [
        *rows(),
        CandidateRow(
            symbol="BTCUSDT",
            side=LONG,
            score=Fraction(1),
            family=CRYPTO,
            sector="PoW",
            base_asset="BTC",
        ),
    ]
    shock = cycle(
        CandidateState(), 0, extra, CandidateConfig(per_cycle=8), btc=btc(BtcState.SHOCK_DOWN)
    )
    assert all(r.side is SHORT or r.base_asset == "BTC" for r in shock.picked)
    assert any(r.symbol == "BTCUSDT" for r in shock.picked)
    unknown = cycle(
        CandidateState(), 0, extra, CandidateConfig(per_cycle=8), btc=btc(BtcState.UNKNOWN)
    )
    assert {r.base_asset for r in unknown.picked} == {"BTC"}


def test_closed_sessions_and_empty_margin_assets_consume_no_quota() -> None:
    closed = cycle(CandidateState(), 0, rows(), CandidateConfig(per_cycle=8), tradfi_open=False)
    assert all(r.family is not ScanFamily.TRADFI for r in closed.picked)
    empty = cycle(
        CandidateState(),
        0,
        rows(),
        CandidateConfig(per_cycle=8),
        empty=frozenset({ScanFamily.TRADFI}),
    )
    assert all(r.family is not ScanFamily.TRADFI for r in empty.picked)
    assert ("T0USDT", LONG, CandidateSkip.MARGIN_ASSET_EMPTY) in empty.skipped


def test_the_daily_cap_bounds_a_whole_day() -> None:
    """SP-6 as a named sequence: per_day 12 (the default, K16 debate.max_per_day) over 96
    cycles; None opts out explicitly."""
    assert CandidateConfig().per_day == 12
    state = CandidateState()
    total = 0
    for index in range(96):
        picks = cycle(state, index * 900_000, rows())
        total += len(picks.picked)
        state = picks.state
    assert total == 12
    tomorrow = cycle(state, 96 * 900_000, rows())
    assert len(tomorrow.picked) == 3
    uncapped = cycle(state, 95 * 900_000 + 1, rows(), CandidateConfig(per_day=None))
    assert len(uncapped.picked) == 3


def test_one_row_per_symbol_the_best_admissible() -> None:
    """A symbol's LONG and SHORT rows never both go in one pack: the best admissible one does."""

    def row(side: PositionDirection, score: int) -> CandidateRow:
        return CandidateRow(
            symbol="XUSDT", side=side, score=Fraction(score), family=CRYPTO, sector="S",
            base_asset="X",
        )  # fmt: skip

    both = [row(LONG, 10), row(SHORT, 9)]
    picks = cycle(CandidateState(), 0, both, CandidateConfig(per_cycle=4))
    assert [(r.symbol, r.side) for r in picks.picked] == [("XUSDT", LONG)]
    vetoed = cycle(
        CandidateState(), 0, both, CandidateConfig(per_cycle=4), btc=btc(BtcState.SHOCK_DOWN)
    )
    assert [(r.symbol, r.side) for r in vetoed.picked] == [("XUSDT", SHORT)]
    assert ("XUSDT", LONG, CandidateSkip.BTC_VETO) in vetoed.skipped


def test_candidates_are_permutation_invariant_and_checked() -> None:
    """SP-3 as a named case."""
    forward = cycle(CandidateState(), 0, rows())
    backward = cycle(CandidateState(), 0, list(reversed(rows())))
    assert forward.picked == backward.picked
    with pytest.raises(ValueError, match="LONG or SHORT"):
        CandidateRow(
            symbol="X",
            side=PositionDirection.FLAT,
            score=Fraction(1),
            family=CRYPTO,
            sector="S",
            base_asset="X",
        )
    with pytest.raises(ValueError, match="score"):
        CandidateRow(
            symbol="X", side=LONG, score=Fraction(-1), family=CRYPTO, sector="S", base_asset="X"
        )
    with pytest.raises(ValueError, match="per_cycle"):
        CandidateConfig(per_cycle=9)
    with pytest.raises(ValueError, match="family_weights"):
        CandidateConfig(family_weights={CRYPTO: Fraction(1)})
    with pytest.raises(ValueError, match="time order"):
        cycle(cycle(CandidateState(), 10, rows()).state, 9, rows())
