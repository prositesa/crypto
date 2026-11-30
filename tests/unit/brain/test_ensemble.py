"""The pool, the candidate gate, role routing and the discussion (brain plan task B4).

Oracles are exact fractions computed here from the plan's formula, never from the module. The
mutations of task B4 each have a test that kills them: M34 (two accounts vote twice), M38 (ABSTAIN
counted), M39 (re-normalised over every configured provider), M40 (the FINAL or RISK quorum
removed), M41 (a tie broken by order), M42 (the risk veto ignored), M43 (a local model in FINAL or
BULL), M44 (float shares or unsorted answers), M45 (an answer reused from an older pack).
"""

from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

import pytest

from tests.unit.brain.discussion_builders import (
    ACCOUNT_2,
    CLIM,
    NO_COUNTERS,
    OLD_PACK_REF,
    PACK,
    PACK_REF,
    SUBJECT,
    SYMBOL,
    W_CLIM,
    P,
    advice,
    forecast,
    forecast_model,
    full_quorum,
    probs,
    role_answer,
    ruling,
    voter,
    weights,
)
from tests.unit.brain.pack_builders import AS_OF_MS
from trader_domain.brain_calibration import power_map
from trader_domain.brain_catalog import Role, VendorPlan
from trader_domain.brain_ensemble import (
    DEFAULT_CHAINS,
    DEFAULT_ROUTING,
    Candidate,
    DebateCounters,
    DecisionSource,
    DiscussionPhase,
    DiscussionState,
    Diversity,
    EnsemblePolicy,
    NoDecision,
    NoDecisionReason,
    OutcomeKind,
    PoolForecast,
    PoolSubject,
    RoleAnswer,
    RoleRouting,
    SeatState,
    Skip,
    SkipReason,
    candidate_gate,
    decide_quorum,
    discussion_outcome,
    grid_shares,
    no_decision_outcome,
    pool,
    pool_edge,
    risk_veto,
    weights_of,
)
from trader_domain.brain_outputs import (
    DecisionAction,
    ForecastStatus,
    ObjectionLevel,
    PlanSide,
    Stance,
    structured_view,
)
from trader_domain.brain_pack import PackSession
from trader_domain.brain_scoring import Probs
from trader_domain.brain_wire import BrainReason
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.market_quality import VerdictStatus

HALF: Final = Fraction(1, 2)
PASS = VerdictStatus.PASS
OPEN = PackSession.CONTINUOUS


def mix(share: Fraction, first: Probs, second: Probs) -> Probs:
    """``share * first + (1 - share) * second`` (the oracle's own arithmetic)."""
    up, flat, down = (share * a + (1 - share) * b for a, b in zip(first, second, strict=True))
    return (up, flat, down)


def weighted(parts: list[tuple[Fraction, Probs]]) -> Probs:
    up, flat, down = (sum((w * p[index] for w, p in parts), Fraction(0)) for index in range(3))
    return (up, flat, down)


def view_bytes(result: Any) -> bytes:
    return canonical_bytes(result.view())


# --- the pool -----------------------------------------------------------------------------------


def test_the_pool_is_exact_and_renormalised_over_the_ok_answers_only() -> None:
    first, second = probs(6, 2, 2), probs(1, 3, 6)
    weights_ = {
        P.CLAUDE_CLI: Decimal("0.5"),
        P.AGY_CLI: Decimal("0.3"),
        P.CODEX_CLI: Decimal("0.2"),
    }
    answers = [
        forecast(P.CLAUDE_CLI, first),
        forecast(P.AGY_CLI, second),
        forecast(P.CODEX_CLI, None),
    ]
    result = pool(answers, weights_, CLIM, W_CLIM, subject=SUBJECT)
    brains = weighted([(Fraction(5, 8), first), (Fraction(3, 8), second)])
    assert result.probs == mix(Fraction(1, 4), CLIM, brains)
    assert [(m.provider, m.weight) for m in result.members] == [
        (P.AGY_CLI, Fraction(3, 8)),
        (P.CLAUDE_CLI, Fraction(5, 8)),
    ]
    assert result.unweighted == 0
    assert result.clim_share == Fraction(1, 4)
    assert result.ok_voters == 2
    assert result.diversity is Diversity.NORMAL
    assert all(isinstance(value, Fraction) for value in result.probs)


def test_the_only_ok_brain_carries_the_whole_brain_share() -> None:
    # M39: re-normalised over the OK answers, not over every configured provider.
    weights_ = {P.CLAUDE_CLI: Decimal("0.5"), P.AGY_CLI: Decimal("0.5")}
    answer = probs(6, 2, 2)
    result = pool(
        [forecast(P.CLAUDE_CLI, answer), forecast(P.AGY_CLI, None)], weights_, CLIM, W_CLIM,
        subject=SUBJECT,
    )  # fmt: skip
    assert result.members[0].weight == 1
    assert result.probs == mix(Fraction(1, 4), CLIM, answer)
    assert result.diversity is Diversity.LOW


def test_an_abstain_changes_no_byte_of_the_pool() -> None:
    # M38: an ABSTAIN is absent, never a FLAT or a climatology vote.
    weights_ = {P.CLAUDE_CLI: Decimal("0.4"), P.AGY_CLI: Decimal("0.6")}
    with_abstain = [forecast(P.CLAUDE_CLI, probs(5, 3, 2)), forecast(P.AGY_CLI, None)]
    without = [forecast(P.CLAUDE_CLI, probs(5, 3, 2))]
    assert view_bytes(pool(with_abstain, weights_, CLIM, W_CLIM, subject=SUBJECT)) == view_bytes(
        pool(without, weights_, CLIM, W_CLIM, subject=SUBJECT)
    )


def test_two_accounts_of_one_provider_are_one_voter() -> None:
    # M34: the provider's one weight carries the mean of its accounts' forecasts.
    first, second, other = probs(6, 2, 2), probs(2, 2, 6), probs(3, 4, 3)
    weights_ = {P.CLAUDE_CLI: Decimal("0.5"), P.AGY_CLI: Decimal("0.5")}
    answers = [
        forecast(P.CLAUDE_CLI, first),
        forecast(P.CLAUDE_CLI, second, account=ACCOUNT_2),
        forecast(P.AGY_CLI, other),
    ]
    result = pool(answers, weights_, CLIM, W_CLIM, subject=SUBJECT)
    claude_mean = weighted([(HALF, first), (HALF, second)])
    assert result.probs == mix(Fraction(1, 4), CLIM, weighted([(HALF, claude_mean), (HALF, other)]))
    assert result.ok_voters == 2
    claude = next(member for member in result.members if member.provider is P.CLAUDE_CLI)
    assert claude.accounts == tuple(sorted((answers[0].voter.account_id, ACCOUNT_2)))
    assert claude.weight == HALF
    lonely = pool(answers[:2], weights_, CLIM, W_CLIM, subject=SUBJECT)
    assert lonely.ok_voters == 1
    assert lonely.diversity is Diversity.LOW


def test_an_answer_on_another_pack_is_never_pooled() -> None:
    # M45: an answer reused from an older pack is not part of this cycle's pool.
    weights_ = {P.CLAUDE_CLI: Decimal("0.5"), P.AGY_CLI: Decimal("0.5")}
    fresh = forecast(P.CLAUDE_CLI, probs(6, 2, 2))
    stale = forecast(P.AGY_CLI, probs(1, 1, 8), pack_ref=OLD_PACK_REF)
    assert view_bytes(pool([fresh, stale], weights_, CLIM, W_CLIM, subject=SUBJECT)) == view_bytes(
        pool([fresh], weights_, CLIM, W_CLIM, subject=SUBJECT)
    )


def test_without_weight_or_without_answers_the_pool_is_climatology() -> None:
    zero = {P.CLAUDE_CLI: Decimal(0)}
    weightless = pool([forecast(P.CLAUDE_CLI, probs(9, 1, 0))], zero, CLIM, W_CLIM, subject=SUBJECT)
    assert weightless.probs == CLIM
    assert weightless.unweighted == 1
    assert weightless.clim_share == 1
    empty = pool([forecast(P.CLAUDE_CLI, None)], zero, CLIM, W_CLIM, subject=SUBJECT)
    assert empty.probs == CLIM
    assert empty.ok_voters == 0
    assert not empty.quorum_met
    unknown = pool([forecast(P.GROK_CLI, probs(9, 1, 0))], {}, CLIM, W_CLIM, subject=SUBJECT)
    assert unknown.probs == CLIM  # a provider without a weight carries none


def test_the_local_model_is_capped_after_the_renormalisation() -> None:
    local, claude = probs(8, 1, 1), probs(2, 3, 5)
    alone = pool(
        [forecast(P.OLLAMA, local)], {P.OLLAMA: Decimal("0.15")}, CLIM, W_CLIM, subject=SUBJECT
    )
    cap = Fraction(15, 100)
    assert alone.members[0].weight == cap
    assert alone.unweighted == 1 - cap
    assert alone.probs == mix(Fraction(1, 4), CLIM, weighted([(cap, local), (1 - cap, CLIM)]))
    both = pool(
        [forecast(P.OLLAMA, local), forecast(P.CLAUDE_CLI, claude)],
        {P.OLLAMA: Decimal("0.15"), P.CLAUDE_CLI: Decimal("0.15")},
        CLIM,
        W_CLIM,
        subject=SUBJECT,
    )
    assert {m.provider: m.weight for m in both.members} == {P.OLLAMA: cap, P.CLAUDE_CLI: 1 - cap}
    assert both.unweighted == 0


def test_each_forecast_goes_through_its_calibration_map() -> None:
    answer = probs(7, 2, 1)
    a = Decimal("0.5")
    result = pool(
        [forecast(P.CLAUDE_CLI, answer, a=a)], {P.CLAUDE_CLI: Decimal(1)}, CLIM, Decimal(0),
        subject=SUBJECT,
    )  # fmt: skip
    assert result.probs == power_map(answer, a)
    assert result.probs != answer


def test_the_quorum_of_the_pool_is_min_ok_providers() -> None:
    answers = [forecast(P.CLAUDE_CLI, probs(6, 2, 2))]
    weights_ = {P.CLAUDE_CLI: Decimal(1)}
    assert pool(answers, weights_, CLIM, W_CLIM, subject=SUBJECT).quorum_met
    strict = EnsemblePolicy(min_ok=2)
    assert not pool(answers, weights_, CLIM, W_CLIM, subject=SUBJECT, policy=strict).quorum_met


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ("symbol", ValueError),
        ("weight", ValueError),
        ("w_clim", ValueError),
        ("clim", ValueError),
        ("type", TypeError),
    ],
)
def test_the_pool_refuses_inputs_that_do_not_belong_together(
    change: str, error: type[Exception]
) -> None:
    answers: list[Any] = [forecast(P.CLAUDE_CLI, probs(6, 2, 2))]
    weights_ = {P.CLAUDE_CLI: Decimal("0.5")}
    clim, w_clim, subject = CLIM, W_CLIM, SUBJECT
    if change == "symbol":
        subject = PoolSubject(PACK_REF, "ETHUSDT", 3_600)
    elif change == "weight":
        weights_ = {P.CLAUDE_CLI: Decimal("1.5")}
    elif change == "w_clim":
        w_clim = Decimal("0.6")
    elif change == "clim":
        clim = (Fraction(1, 2), Fraction(1, 2), Fraction(1, 2))
    else:
        answers = ["claude says up"]
    with pytest.raises(error):
        pool(answers, weights_, clim, w_clim, subject=subject)


def test_a_pool_forecast_is_consistent_by_construction() -> None:
    with pytest.raises(ValueError, match="FORECAST"):
        PoolForecast(voter(P.CLAUDE_CLI), SYMBOL, 3_600, PACK_REF, ForecastStatus.ABSTAIN, CLIM)
    with pytest.raises(ValueError, match="FORECAST"):
        PoolForecast(voter(P.CLAUDE_CLI), SYMBOL, 3_600, PACK_REF, ForecastStatus.FORECAST, None)
    with pytest.raises(ValueError, match="calibration_a"):
        voter(P.CLAUDE_CLI, a=Decimal("1.555"))
    with pytest.raises(ValueError, match="horizon_s"):
        PoolSubject(PACK_REF, SYMBOL, 60)


def test_a_parsed_forecast_gives_the_triplet_of_the_horizon() -> None:
    answer = forecast_model()
    one = PoolForecast.from_answer(answer, voter=voter(P.CLAUDE_CLI), subject=SUBJECT)
    assert one.ok
    assert one.probs == probs(40, 35, 25)
    four = PoolForecast.from_answer(
        answer, voter=voter(P.CLAUDE_CLI), subject=PoolSubject(PACK_REF, SYMBOL, 14_400)
    )
    assert four.probs == probs(45, 25, 30)
    failed = PoolForecast.from_answer(None, voter=voter(P.CLAUDE_CLI), subject=SUBJECT)
    assert failed.status is ForecastStatus.ABSTAIN
    assert failed.probs is None
    with pytest.raises(ValueError, match="3600"):
        PoolForecast.from_answer(
            answer, voter=voter(P.CLAUDE_CLI), subject=PoolSubject(PACK_REF, SYMBOL, 900)
        )


def test_a_brains_own_abstain_row_is_an_abstain_of_the_pool() -> None:
    raw = forecast_model().model_dump(mode="json")
    raw["forecasts"][0].update(
        status="ABSTAIN",
        abstain_reason="INSUFFICIENT_DATA",
        plan={**raw["forecasts"][0]["plan"], "side": "NONE", "order_kind": "NONE",
              "entry": "", "stop": "", "take_profit": ""},
    )  # fmt: skip
    answer = forecast_model(raw)
    entry = PoolForecast.from_answer(answer, voter=voter(P.CLAUDE_CLI), subject=SUBJECT)
    assert entry.status is ForecastStatus.ABSTAIN
    assert entry.probs is None


def test_weights_of_reads_the_snapshot() -> None:
    snapshot = weights()
    read = weights_of(snapshot)
    assert set(read) == {P.CLAUDE_CLI, P.AGY_CLI}
    assert sum(read.values(), Decimal(0)) == 1


def test_the_view_is_on_the_grid_and_sums_to_one() -> None:
    result = pool(
        [forecast(P.CLAUDE_CLI, probs(1, 1, 1)), forecast(P.AGY_CLI, probs(1, 2, 4))],
        {P.CLAUDE_CLI: Decimal("0.3"), P.AGY_CLI: Decimal("0.4")},
        CLIM,
        W_CLIM,
        subject=SUBJECT,
    )
    view: dict[str, Any] = result.view()
    assert sum(view["probs"], Decimal(0)) == 1
    shares = [member["weight"] for member in view["members"]]
    assert sum([*shares, view["unweighted"]], Decimal(0)) == 1
    assert len(result.sha256()) == 64


def test_grid_ties_go_to_the_key_never_to_the_order() -> None:
    third = Fraction(1, 3)
    assert grid_shares([third, third, third], ["b", "a", "c"]) == grid_shares(
        [third, third, third], ["b", "a", "c"]
    )
    shares = grid_shares([third, third, third], ["b", "a", "c"])
    assert shares[1] == Decimal("0.333333334")
    assert sum(shares, Decimal(0)) == 1
    with pytest.raises(ValueError, match="sum to 1"):
        grid_shares([third, third], ["a", "b"])


# --- the candidate gate -------------------------------------------------------------------------


def pooled(
    answer: Probs, *, clim: Probs = CLIM, providers: tuple[Any, ...] = (P.CLAUDE_CLI,)
) -> Any:
    weights_ = dict.fromkeys(providers, Decimal("0.5"))
    entries = [forecast(provider, answer) for provider in providers]
    return pool(entries, weights_, clim, W_CLIM, subject=SUBJECT)


def test_a_tilt_beyond_climatology_makes_a_candidate_with_its_side() -> None:
    up = pooled(probs(6, 2, 2))
    verdict = candidate_gate(up, PASS, OPEN, NO_COUNTERS)
    assert isinstance(verdict, Candidate)
    assert verdict.side is PlanSide.LONG
    assert verdict.edge == pool_edge(up) == Fraction(3, 4) * Fraction(4, 10)
    assert verdict.pool_sha256 == up.sha256()
    down = candidate_gate(pooled(probs(1, 2, 7)), PASS, OPEN, NO_COUNTERS)
    assert isinstance(down, Candidate)
    assert down.side is PlanSide.SHORT


def test_climatology_alone_never_makes_a_candidate() -> None:
    tilted = (Fraction(6, 10), Fraction(2, 10), Fraction(2, 10))
    echo = pooled(tilted, clim=tilted)
    assert echo.probs[0] - echo.probs[2] == Fraction(4, 10)
    assert candidate_gate(echo, PASS, OPEN, NO_COUNTERS) == Skip(SkipReason.NO_EDGE)


def test_an_edge_below_the_minimum_or_exactly_zero_is_no_candidate() -> None:
    flat = pooled(CLIM)
    assert pool_edge(flat) == 0
    assert candidate_gate(flat, PASS, OPEN, NO_COUNTERS) == Skip(SkipReason.NO_EDGE)
    small = pooled(probs(35, 40, 25))  # tilt 0.1 * 0.75 = 0.075
    assert candidate_gate(small, PASS, OPEN, NO_COUNTERS) == Skip(SkipReason.NO_EDGE)
    loose = EnsemblePolicy(min_edge=Decimal("0.05"))
    assert isinstance(candidate_gate(small, PASS, OPEN, NO_COUNTERS, policy=loose), Candidate)


def test_an_edge_of_exactly_the_minimum_is_a_candidate() -> None:
    """Review BR-MUT-03 (PL7): the bound is included. The plan's default min_edge is 0.15, and
    0.4 - 0.2 tilted by 0.75 (climatology 0.3 / 0.3 at weight 0.25) is exactly 0.15."""
    exact = pooled(probs(4, 4, 2))
    assert pool_edge(exact) == Fraction(3, 20)
    verdict = candidate_gate(exact, PASS, OPEN, NO_COUNTERS)
    assert isinstance(verdict, Candidate)
    assert verdict.side is PlanSide.LONG
    mirrored = candidate_gate(pooled(probs(2, 4, 4)), PASS, OPEN, NO_COUNTERS)
    assert isinstance(mirrored, Candidate)
    assert mirrored.side is PlanSide.SHORT


@pytest.mark.parametrize(
    ("dq", "session", "expected"),
    [
        (VerdictStatus.FAIL, OPEN, SkipReason.DATA_QUALITY),
        (VerdictStatus.UNKNOWN, OPEN, SkipReason.DATA_QUALITY),
        (VerdictStatus.FAIL, PackSession.NO_TRADING, SkipReason.DATA_QUALITY),
        (PASS, PackSession.NO_TRADING, SkipReason.SESSION_CLOSED),
        (PASS, PackSession.UNKNOWN, SkipReason.SESSION_CLOSED),
        (VerdictStatus.WARN, PackSession.REGULAR, None),
    ],
)
def test_data_quality_and_session_close_the_gate(
    dq: VerdictStatus, session: PackSession, expected: SkipReason | None
) -> None:
    verdict = candidate_gate(pooled(probs(6, 2, 2)), dq, session, NO_COUNTERS)
    if expected is None:
        assert isinstance(verdict, Candidate)
    else:
        assert verdict == Skip(expected)


def test_without_its_quorum_a_pool_is_never_a_candidate() -> None:
    lonely = pool(
        [forecast(P.CLAUDE_CLI, probs(9, 1, 0))], {P.CLAUDE_CLI: Decimal(1)}, CLIM, W_CLIM,
        subject=SUBJECT, policy=EnsemblePolicy(min_ok=2),
    )  # fmt: skip
    assert candidate_gate(lonely, PASS, OPEN, NO_COUNTERS) == Skip(SkipReason.NO_QUORUM)


def test_the_same_side_is_deduplicated_unless_it_flips() -> None:
    up = pooled(probs(6, 2, 2))
    recent = DebateCounters(
        now_ms=AS_OF_MS,
        started_today=3,
        last_side=PlanSide.LONG,
        last_start_ms=AS_OF_MS - 3_599_999,
    )
    assert candidate_gate(up, PASS, OPEN, recent) == Skip(SkipReason.DEDUPED)
    older = DebateCounters(
        now_ms=AS_OF_MS,
        started_today=3,
        last_side=PlanSide.LONG,
        last_start_ms=AS_OF_MS - 3_600_000,
    )
    assert isinstance(candidate_gate(up, PASS, OPEN, older), Candidate)
    flipped = DebateCounters(
        now_ms=AS_OF_MS, started_today=3, last_side=PlanSide.SHORT, last_start_ms=AS_OF_MS - 1
    )
    assert isinstance(candidate_gate(up, PASS, OPEN, flipped), Candidate)


def test_the_daily_cap_of_discussions_holds() -> None:
    up = pooled(probs(6, 2, 2))
    full = DebateCounters(now_ms=AS_OF_MS, started_today=12)
    assert candidate_gate(up, PASS, OPEN, full) == Skip(SkipReason.DEBATE_CAP)
    almost = DebateCounters(now_ms=AS_OF_MS, started_today=11)
    assert isinstance(candidate_gate(up, PASS, OPEN, almost), Candidate)
    none = EnsemblePolicy(debate_max_per_day=0)
    assert candidate_gate(up, PASS, OPEN, NO_COUNTERS, policy=none) == Skip(SkipReason.DEBATE_CAP)


def test_debate_counters_refuse_half_a_last_discussion() -> None:
    with pytest.raises(ValueError, match="together"):
        DebateCounters(now_ms=1, started_today=0, last_side=PlanSide.LONG)
    with pytest.raises(ValueError, match="LONG or SHORT"):
        DebateCounters(now_ms=1, started_today=0, last_side=PlanSide.NONE, last_start_ms=0)
    with pytest.raises(ValueError, match="last_start_ms"):
        DebateCounters(now_ms=1, started_today=0, last_side=PlanSide.LONG, last_start_ms=2)


@pytest.mark.parametrize(
    "field",
    [
        "min_ok",
        "min_edge",
        "local_weight_cap",
        "debate_max_per_day",
        "debate_dedupe_s",
        "debate_rounds",
        "forecast_deadline_s",
        "advisor_timeout_s",
        "final_timeout_s",
    ],
)
def test_the_policy_refuses_a_value_out_of_its_range(field: str) -> None:
    bad: dict[str, Any] = {
        "min_ok": 10,
        "min_edge": Decimal("0.04"),
        "local_weight_cap": Decimal("0.31"),
        "debate_max_per_day": 49,
        "debate_dedupe_s": 86_401,
        "debate_rounds": 3,
        "forecast_deadline_s": 119,
        "advisor_timeout_s": 29,
        "final_timeout_s": 301,
    }
    with pytest.raises(ValueError, match=field):
        EnsemblePolicy(**{field: bad[field]})


# --- role routing -------------------------------------------------------------------------------

EVERYONE = {
    provider: SeatState(ready=True, plan=None)
    for provider in (P.CLAUDE_CLI, P.AGY_CLI, P.CODEX_CLI, P.GROK_CLI, P.OLLAMA)
}


def ready(*providers: Any, plan: VendorPlan | None = None) -> dict[Any, SeatState]:
    return {provider: SeatState(ready=True, plan=plan) for provider in providers}


def test_the_default_chains_are_the_plans() -> None:
    assert DEFAULT_CHAINS == {
        Role.BULL: (P.AGY_CLI, P.GROK_CLI, P.CODEX_CLI, P.CLAUDE_CLI),
        Role.BEAR: (P.CLAUDE_CLI, P.CODEX_CLI, P.GROK_CLI, P.AGY_CLI),
        Role.RISK: (P.AGY_CLI, P.CODEX_CLI, P.GROK_CLI, P.CLAUDE_CLI),
        Role.FINAL: (P.CLAUDE_CLI, P.CODEX_CLI, P.AGY_CLI, P.GROK_CLI),
    }


def test_every_ready_brain_forecasts_and_each_role_has_a_seat_and_two_hops() -> None:
    chain = DEFAULT_ROUTING.chain
    assert chain(Role.FORECASTER, EVERYONE) == (
        P.AGY_CLI, P.CLAUDE_CLI, P.CODEX_CLI, P.GROK_CLI, P.OLLAMA,
    )  # fmt: skip
    assert chain(Role.BULL, EVERYONE) == (P.AGY_CLI, P.GROK_CLI, P.CODEX_CLI)
    assert chain(Role.BEAR, EVERYONE) == (P.CLAUDE_CLI, P.CODEX_CLI, P.GROK_CLI)
    assert chain(Role.FINAL, EVERYONE) == (P.CLAUDE_CLI, P.CODEX_CLI, P.AGY_CLI)
    # RISK never shares the FINAL seat's family (claude) while 2 or more may hold RISK.
    assert chain(Role.RISK, EVERYONE) == (P.AGY_CLI, P.CODEX_CLI, P.GROK_CLI)
    assert chain(Role.PORTFOLIO, EVERYONE) == ()
    assert chain(Role.SCREENER, EVERYONE) == ()


def test_a_brain_that_is_down_is_skipped_and_the_next_takes_its_role() -> None:
    states = {**EVERYONE, P.AGY_CLI: SeatState(ready=False), P.CLAUDE_CLI: SeatState(ready=False)}
    chain = DEFAULT_ROUTING.chain
    assert chain(Role.BULL, states) == (P.GROK_CLI, P.CODEX_CLI)
    assert chain(Role.FINAL, states) == (P.CODEX_CLI, P.GROK_CLI)
    assert chain(Role.RISK, states) == (P.GROK_CLI,)
    assert P.AGY_CLI not in chain(Role.FORECASTER, states)
    assert chain(Role.FINAL, {}) == ()


def test_risk_shares_the_final_family_only_when_it_is_the_only_brain() -> None:
    assert DEFAULT_ROUTING.chain(Role.RISK, ready(P.CLAUDE_CLI, P.AGY_CLI)) == (P.AGY_CLI,)
    assert DEFAULT_ROUTING.chain(Role.RISK, ready(P.CLAUDE_CLI)) == (P.CLAUDE_CLI,)
    assert DEFAULT_ROUTING.chain(Role.RISK, ready(P.CLAUDE_CLI, P.OLLAMA)) == (P.CLAUDE_CLI,)


def test_bear_comes_from_another_family_than_bull_when_possible() -> None:
    routing = RoleRouting(
        chains={Role.BULL: (P.CLAUDE_CLI, P.AGY_CLI), Role.BEAR: (P.CLAUDE_CLI, P.AGY_CLI)}
    )
    assert routing.chain(Role.BULL, ready(P.CLAUDE_CLI, P.AGY_CLI)) == (P.CLAUDE_CLI, P.AGY_CLI)
    assert routing.chain(Role.BEAR, ready(P.CLAUDE_CLI, P.AGY_CLI)) == (P.AGY_CLI, P.CLAUDE_CLI)
    assert routing.chain(Role.BEAR, ready(P.CLAUDE_CLI)) == (P.CLAUDE_CLI,)


@pytest.mark.parametrize("role", [Role.FINAL, Role.BULL, Role.BEAR, Role.RISK, Role.PORTFOLIO])
def test_the_local_model_is_refused_outside_its_roles(role: Role) -> None:
    # M43: never FINAL, BULL, BEAR or RISK, neither by configuration nor at routing time.
    with pytest.raises(ValueError, match="local model"):
        RoleRouting(chains={role: (P.OLLAMA, P.CLAUDE_CLI)})
    assert not DEFAULT_ROUTING.eligible(P.OLLAMA, role, EVERYONE)
    assert P.OLLAMA not in DEFAULT_ROUTING.chain(role, EVERYONE)


def test_the_local_model_holds_screener_and_forecaster() -> None:
    routing = RoleRouting(chains={**DEFAULT_CHAINS, Role.SCREENER: (P.OLLAMA,)})
    assert routing.chain(Role.SCREENER, EVERYONE) == (P.OLLAMA,)
    assert P.OLLAMA in routing.chain(Role.FORECASTER, EVERYONE)


def test_copilot_free_or_unknown_is_never_final() -> None:
    routing = RoleRouting(chains={Role.FINAL: (P.COPILOT_CLI, P.CLAUDE_CLI)})
    free = {**ready(P.CLAUDE_CLI), **ready(P.COPILOT_CLI, plan=VendorPlan.COPILOT_FREE)}
    assert routing.chain(Role.FINAL, free) == (P.CLAUDE_CLI,)
    unknown = {**ready(P.CLAUDE_CLI), **ready(P.COPILOT_CLI)}
    assert routing.chain(Role.FINAL, unknown) == (P.CLAUDE_CLI,)
    pro = {**ready(P.CLAUDE_CLI), **ready(P.COPILOT_CLI, plan=VendorPlan.COPILOT_PRO)}
    assert routing.chain(Role.FINAL, pro) == (P.COPILOT_CLI, P.CLAUDE_CLI)
    with pytest.raises(ValueError, match="not a plan"):
        routing.chain(Role.FINAL, ready(P.COPILOT_CLI, plan=VendorPlan.CLAUDE_MAX))


def test_routing_refuses_a_bad_configuration() -> None:
    with pytest.raises(ValueError, match="API-key"):
        RoleRouting(chains={Role.BULL: (P.ANTHROPIC_API,)})
    with pytest.raises(ValueError, match="distinct"):
        RoleRouting(chains={Role.BULL: (P.AGY_CLI, P.AGY_CLI)})
    with pytest.raises(ValueError, match="FORECASTER"):
        RoleRouting(chains={Role.FORECASTER: (P.AGY_CLI,)})
    api_ready = {**EVERYONE, P.ANTHROPIC_API: SeatState(ready=True)}
    assert P.ANTHROPIC_API not in DEFAULT_ROUTING.chain(Role.FORECASTER, api_ready)


def test_the_forecasters_may_be_limited() -> None:
    routing = RoleRouting(forecasters=frozenset({P.CLAUDE_CLI, P.OLLAMA}))
    assert routing.chain(Role.FORECASTER, EVERYONE) == (P.CLAUDE_CLI, P.OLLAMA)
    assert set(routing.seats(EVERYONE)) == set(Role)


# --- the discussion state machine -----------------------------------------------------------------

T0 = AS_OF_MS
EPISODE_END = T0 + 1_200_000


def test_the_discussion_walks_its_phases_with_their_deadlines() -> None:
    state = DiscussionState.start(T0)
    assert state.phase is DiscussionPhase.FORECASTS
    assert state.round_deadline_ms == T0 + 300_000
    state = state.pooled(T0 + 300_000)
    assert (state.phase, state.round_deadline_ms) == (DiscussionPhase.POOLED, None)
    state = state.candidate(T0 + 300_000, episode_deadline_ms=EPISODE_END)
    state = state.open_round(T0 + 301_000)
    assert (state.phase, state.round_deadline_ms) == (DiscussionPhase.ADVISORS_R1, T0 + 451_000)
    state = state.open_round(T0 + 452_000)
    assert (state.phase, state.round_deadline_ms) == (DiscussionPhase.CRITIQUE_R2, T0 + 602_000)
    state = state.open_round(T0 + 603_000)
    assert (state.phase, state.round_deadline_ms) == (DiscussionPhase.FINAL, T0 + 813_000)
    state = state.checked(T0 + 900_000)
    assert state.phase is DiscussionPhase.CHECKED
    assert state.done


def test_one_debate_round_goes_from_the_advisors_to_the_moderator() -> None:
    state = DiscussionState.start(T0, policy=EnsemblePolicy(debate_rounds=1)).pooled(T0)
    state = state.candidate(T0, episode_deadline_ms=EPISODE_END).open_round(T0).open_round(T0 + 1)
    assert state.phase is DiscussionPhase.FINAL


def test_a_round_never_outlives_the_episode() -> None:
    state = DiscussionState.start(T0).pooled(T0).candidate(T0, episode_deadline_ms=T0 + 100_000)
    state = state.open_round(T0)
    assert state.round_deadline_ms == T0 + 100_000
    assert state.accepts(T0 + 100_000)
    assert not state.accepts(T0 + 100_001)


def test_past_the_episode_deadline_every_step_ends_late() -> None:
    state = DiscussionState.start(T0).pooled(T0).candidate(T0, episode_deadline_ms=EPISODE_END)
    late = state.open_round(EPISODE_END + 1)
    assert late.phase is DiscussionPhase.NO_DECISION
    assert late.reason is NoDecisionReason.LATE
    assert state.expire(EPISODE_END).phase is DiscussionPhase.CANDIDATE
    assert state.expire(EPISODE_END + 1).reason is NoDecisionReason.LATE


def test_a_skip_ends_the_work_on_the_symbol() -> None:
    state = DiscussionState.start(T0).pooled(T0).skipped(SkipReason.NO_EDGE, T0)
    assert (state.phase, state.skip, state.done) == (
        DiscussionPhase.SKIPPED,
        SkipReason.NO_EDGE,
        True,
    )
    with pytest.raises(ValueError, match="final"):
        state.no_decision(NoDecisionReason.AI_UNAVAILABLE)


@pytest.mark.parametrize(
    "step",
    [
        lambda s: s.candidate(T0, episode_deadline_ms=EPISODE_END),
        lambda s: s.checked(T0),
        lambda s: s.skipped(SkipReason.NO_EDGE, T0),
        lambda s: s.open_round(T0),
    ],
)
def test_a_transition_the_plan_does_not_have_is_refused(step: Any) -> None:
    with pytest.raises(ValueError, match=r"transition|round"):
        step(DiscussionState.start(T0))


_PH = DiscussionPhase
_ENDED: Final = frozenset({_PH.CHECKED, _PH.SKIPPED, _PH.NO_DECISION})
# The machine of brain plan task B4, typed in (never read from the module): FORECASTS -> POOLED ->
# CANDIDATE (or SKIPPED) -> ADVISORS_R1 -> CRITIQUE_R2 (two rounds) -> FINAL -> CHECKED, and any
# phase that is not final -> NO_DECISION. Each public step and the phase it leads to.
PLAN_MACHINE: Final[dict[DiscussionPhase, dict[str, DiscussionPhase]]] = {
    _PH.FORECASTS: {"pooled": _PH.POOLED},
    _PH.POOLED: {"candidate": _PH.CANDIDATE, "skipped": _PH.SKIPPED},
    _PH.CANDIDATE: {"open_round": _PH.ADVISORS_R1},
    _PH.ADVISORS_R1: {"open_round": _PH.CRITIQUE_R2},
    _PH.CRITIQUE_R2: {"open_round": _PH.FINAL},
    _PH.FINAL: {"checked": _PH.CHECKED},
    _PH.CHECKED: {},
    _PH.SKIPPED: {},
    _PH.NO_DECISION: {},
}
STEPS: Final[dict[str, Any]] = {
    "pooled": lambda s: s.pooled(T0),
    "candidate": lambda s: s.candidate(T0, episode_deadline_ms=EPISODE_END),
    "skipped": lambda s: s.skipped(SkipReason.NO_EDGE, T0),
    "open_round": lambda s: s.open_round(T0),
    "checked": lambda s: s.checked(T0),
    "no_decision": lambda s: s.no_decision(NoDecisionReason.AI_UNAVAILABLE),
}


def state_in(phase: DiscussionPhase) -> DiscussionState:
    """A state of two debate rounds in ``phase``, with the fields that phase carries (from
    CANDIDATE on, the episode deadline; a NO_DECISION here ended an open episode)."""
    rounds = {_PH.FORECASTS, _PH.ADVISORS_R1, _PH.CRITIQUE_R2, _PH.FINAL}
    before_episode = {_PH.FORECASTS, _PH.POOLED, _PH.SKIPPED}
    return DiscussionState(
        phase,
        2,
        round_deadline_ms=T0 + 150_000 if phase in rounds else None,
        episode_deadline_ms=None if phase in before_episode else EPISODE_END,
        skip=SkipReason.NO_EDGE if phase is _PH.SKIPPED else None,
        reason=NoDecisionReason.AI_UNAVAILABLE if phase is _PH.NO_DECISION else None,
    )


@pytest.mark.parametrize("phase", list(DiscussionPhase))
@pytest.mark.parametrize("step", list(STEPS))
def test_every_step_from_every_phase_follows_the_plans_machine(
    phase: DiscussionPhase, step: str
) -> None:
    """Review BR-MUT-02 (E1, E12-E15): no phase but FINAL reaches CHECKED, and a CANDIDATE is
    never SKIPPED; every other step the plan does not have is refused as well."""
    state = state_in(phase)
    expected = PLAN_MACHINE[phase].get(step)
    if step == "no_decision" and phase not in _ENDED:
        expected = _PH.NO_DECISION
    if expected is None:
        with pytest.raises(ValueError, match=r"transition|round follows|is final"):
            STEPS[step](state)
    else:
        moved = STEPS[step](state)
        assert moved.phase is expected
        assert moved.done is (expected in _ENDED)


@pytest.mark.parametrize("phase", sorted(_ENDED))
def test_expire_leaves_a_finished_discussion_alone(phase: DiscussionPhase) -> None:
    """Review BR-MUT-02 (E16): past the episode deadline a finished state stays as it is."""
    finished = state_in(phase)
    assert finished.expire(EPISODE_END + 1) == finished


def test_a_final_state_names_its_reason_and_only_it_does() -> None:
    """Review BR-MUT-02 (E17, E18)."""
    with pytest.raises(ValueError, match="SKIPPED state"):
        DiscussionState(_PH.SKIPPED, 2)
    with pytest.raises(ValueError, match="NO_DECISION state"):
        DiscussionState(_PH.NO_DECISION, 2)
    with pytest.raises(ValueError, match="SKIPPED state"):
        DiscussionState(_PH.POOLED, 2, skip=SkipReason.NO_EDGE)
    with pytest.raises(ValueError, match="NO_DECISION state"):
        DiscussionState(_PH.POOLED, 2, reason=NoDecisionReason.LATE)


def test_any_open_phase_may_end_without_a_decision() -> None:
    state = DiscussionState.start(T0)
    ended = state.no_decision(NoDecisionReason.AI_UNAVAILABLE)
    assert (ended.phase, ended.reason, ended.round_deadline_ms) == (
        DiscussionPhase.NO_DECISION, NoDecisionReason.AI_UNAVAILABLE, None,
    )  # fmt: skip
    with pytest.raises(ValueError, match="episode_deadline_ms"):
        state.pooled(T0).candidate(T0, episode_deadline_ms=T0)
    with pytest.raises(ValueError, match="round deadline"):
        DiscussionState(DiscussionPhase.FINAL, 2)


# --- the quorum, the veto and the outcome ---------------------------------------------------------


def outcome(answers: list[RoleAnswer]) -> Any:
    return discussion_outcome(answers, pack_ref=PACK_REF, symbol=SYMBOL)


def test_a_full_quorum_takes_the_moderators_action() -> None:
    result = outcome(full_quorum("ENTER_LONG"))
    assert (result.kind, result.action, result.source) == (
        OutcomeKind.DECIDED, DecisionAction.ENTER_LONG, DecisionSource.FINAL,
    )  # fmt: skip
    assert result.direction is DecisionAction.ENTER_LONG
    assert result.final.provider is P.CLAUDE_CLI
    assert [vote.role for vote in result.votes] == [Role.BULL, Role.BEAR, Role.RISK]
    no_trade = outcome(full_quorum("NO_TRADE"))
    assert (no_trade.kind, no_trade.action, no_trade.source, no_trade.direction) == (
        OutcomeKind.DECIDED, DecisionAction.NO_TRADE, DecisionSource.FINAL, None,
    )  # fmt: skip


@pytest.mark.parametrize("missing", [Role.FINAL, Role.RISK])
def test_without_final_or_risk_there_is_no_decision(missing: Role) -> None:
    # M40: FINAL and RISK are both required.
    answers = [answer for answer in full_quorum() if answer.role is not missing]
    answers.append(role_answer(missing, P.GROK_CLI, None, reason=BrainReason.QUOTA_EXHAUSTED))
    result = outcome(answers)
    assert result.kind is OutcomeKind.NO_DECISION
    assert result.reason is NoDecisionReason.AI_UNAVAILABLE
    assert (result.action, result.source, result.direction, result.votes) == (None, None, None, ())
    assert decide_quorum(answers, pack_ref=PACK_REF, symbol=SYMBOL) == NoDecision(
        NoDecisionReason.AI_UNAVAILABLE
    )


def test_one_side_advisor_is_enough_and_none_is_too_few() -> None:
    answers = full_quorum()
    without_bull = [answer for answer in answers if answer.role is not Role.BULL]
    assert outcome(without_bull).kind is OutcomeKind.DECIDED
    without_sides = [answer for answer in without_bull if answer.role is not Role.BEAR]
    assert outcome(without_sides).reason is NoDecisionReason.AI_UNAVAILABLE


def test_a_portfolio_answer_never_fills_the_bull_or_bear_seat() -> None:
    """Review BR-MUT-03 (Q5): C22 asks for FINAL + RISK + one of BULL/BEAR; PORTFOLIO is not one."""
    answers = [answer for answer in full_quorum() if answer.role not in {Role.BULL, Role.BEAR}]
    answers.append(role_answer(Role.PORTFOLIO, P.GROK_CLI, advice("PORTFOLIO")))
    result = outcome(answers)
    assert result.kind is OutcomeKind.NO_DECISION
    assert result.reason is NoDecisionReason.AI_UNAVAILABLE


def test_an_advisors_abstain_is_absent_never_a_hold() -> None:
    # M38: a BULL whose stance is ABSTAIN fills no seat and is never recorded as a vote.
    answers = [
        role_answer(Role.BULL, P.AGY_CLI, advice("BULL", "ABSTAIN")),
        role_answer(Role.RISK, P.CODEX_CLI, advice("RISK", "HOLD")),
        role_answer(Role.FINAL, P.CLAUDE_CLI, ruling()),
    ]
    assert outcome(answers).reason is NoDecisionReason.AI_UNAVAILABLE
    answers.append(role_answer(Role.BEAR, P.CLAUDE_CLI, advice("BEAR", "SHORT")))
    decided = outcome(answers)
    assert decided.kind is OutcomeKind.DECIDED
    assert [vote.role for vote in decided.votes] == [Role.BEAR, Role.RISK]


def test_an_answer_reused_from_an_older_pack_is_never_counted() -> None:
    # M45, on the discussion side.
    answers = [answer for answer in full_quorum() if answer.role is not Role.FINAL]
    answers.append(role_answer(Role.FINAL, P.CLAUDE_CLI, ruling(), pack_ref=OLD_PACK_REF))
    assert outcome(answers).kind is OutcomeKind.NO_DECISION


def test_an_answer_echoing_another_pack_is_never_counted() -> None:
    """Review BR-MUT-03 (Q2): the request names this pack, but the answer echoes another one."""
    stale = advice("RISK", "HOLD").model_copy(update={"pack_hash": OLD_PACK_REF})
    answers = [answer for answer in full_quorum() if answer.role is not Role.RISK]
    answers.append(role_answer(Role.RISK, P.CODEX_CLI, stale))
    assert answers[-1].pack_ref == PACK_REF
    result = outcome(answers)
    assert result.kind is OutcomeKind.NO_DECISION
    assert result.reason is NoDecisionReason.AI_UNAVAILABLE


def test_the_local_model_never_counts_in_a_discussion_role() -> None:
    # M43, on the discussion side.
    answers = [answer for answer in full_quorum() if answer.role is not Role.FINAL]
    answers.append(role_answer(Role.FINAL, P.OLLAMA, ruling()))
    assert outcome(answers).kind is OutcomeKind.NO_DECISION


def test_two_answers_of_one_call_are_refused_never_ordered() -> None:
    first = role_answer(Role.RISK, P.CODEX_CLI, advice("RISK", "HOLD", "BLOCKING"))
    second = role_answer(Role.RISK, P.CODEX_CLI, advice("RISK", "HOLD", "NONE"))
    answers = [*full_quorum(), first, second]
    with pytest.raises(ValueError, match="one answer per call"):
        outcome(answers)
    other_account = role_answer(
        Role.RISK, P.CODEX_CLI, advice("RISK", "HOLD", "NONE"), account=ACCOUNT_2
    )
    assert outcome([*full_quorum(), other_account]).kind is OutcomeKind.DECIDED


def test_two_moderators_are_refused_never_ordered() -> None:
    # M41: no tie between two FINAL answers is broken by their order.
    answers = [*full_quorum("ENTER_LONG"), role_answer(Role.FINAL, P.CODEX_CLI, ruling("NO_TRADE"))]
    with pytest.raises(ValueError, match="two FINAL"):
        outcome(answers)
    with pytest.raises(ValueError, match="two FINAL"):
        outcome(list(reversed(answers)))


def test_a_blocking_risk_vetoes_whatever_the_majority_says() -> None:
    # M42.
    answers = [*full_quorum("ENTER_LONG", "BLOCKING")]
    answers.append(role_answer(Role.BEAR, P.GROK_CLI, advice("BEAR", "LONG")))
    result = outcome(answers)
    assert (result.kind, result.action, result.source, result.direction) == (
        OutcomeKind.DECIDED, DecisionAction.NO_TRADE, DecisionSource.SYSTEM, None,
    )  # fmt: skip
    assert result.veto.vetoed
    assert result.veto.blocking == (answers[2].request_id,)


def test_a_second_risk_of_another_family_may_relieve_one_block() -> None:
    blocked = full_quorum("ENTER_LONG", "BLOCKING")
    for level in ("NONE", "MINOR"):
        relief = role_answer(Role.RISK, P.AGY_CLI, advice("RISK", "HOLD", level))
        result = outcome([*blocked, relief])
        assert (result.action, result.source) == (DecisionAction.ENTER_LONG, DecisionSource.FINAL)
        assert result.veto.relieved_by == relief.request_id
    material = role_answer(Role.RISK, P.AGY_CLI, advice("RISK", "HOLD", "MATERIAL"))
    assert outcome([*blocked, material]).source is DecisionSource.SYSTEM
    same_family = role_answer(
        Role.RISK, P.CODEX_CLI, advice("RISK", "HOLD", "NONE"), account=ACCOUNT_2
    )
    same = decide_quorum([*blocked, same_family], pack_ref=PACK_REF, symbol=SYMBOL)
    assert not isinstance(same, NoDecision)
    assert risk_veto(same).vetoed


def test_two_blocking_risks_are_never_relieved() -> None:
    blocked = full_quorum("ENTER_LONG", "BLOCKING")
    second = role_answer(Role.RISK, P.AGY_CLI, advice("RISK", "HOLD", "BLOCKING"))
    third = role_answer(Role.RISK, P.GROK_CLI, advice("RISK", "HOLD", "NONE"))
    result = outcome([*blocked, second, third])
    assert result.source is DecisionSource.SYSTEM
    assert len(result.veto.blocking) == 2


def test_the_veto_ignores_the_order_of_the_risk_answers() -> None:
    # M44: the blocking answers and the relieving one are chosen by provider, never by order.
    blocked = full_quorum("ENTER_LONG", "BLOCKING")
    second = role_answer(Role.RISK, P.AGY_CLI, advice("RISK", "HOLD", "BLOCKING"))
    assert outcome([*blocked, second]).sha256() == outcome([second, *reversed(blocked)]).sha256()
    reliefs = [
        role_answer(Role.RISK, P.GROK_CLI, advice("RISK", "HOLD", "MINOR")),
        role_answer(Role.RISK, P.AGY_CLI, advice("RISK", "HOLD", "NONE")),
    ]
    first = outcome([*blocked, *reliefs])
    assert first.sha256() == outcome([*reversed(reliefs), *blocked]).sha256()
    assert first.veto.relieved_by == reliefs[1].request_id


def test_routing_keeps_its_own_copy_of_the_chains() -> None:
    chains = {Role.FINAL: (P.CLAUDE_CLI,)}
    routing = RoleRouting(chains=chains)
    chains[Role.FINAL] = (P.CODEX_CLI,)
    assert routing.chain(Role.FINAL, EVERYONE) == (P.CLAUDE_CLI,)


def test_the_outcome_ignores_the_order_of_the_answers() -> None:
    answers = full_quorum("ENTER_SHORT")
    assert outcome(answers).sha256() == outcome(list(reversed(answers))).sha256()


def test_answers_about_another_symbol_are_not_counted() -> None:
    answers = full_quorum()
    assert discussion_outcome(answers, pack_ref=PACK_REF, symbol="ETHUSDT").kind is (
        OutcomeKind.NO_DECISION
    )


def test_a_role_answer_fits_its_role() -> None:
    with pytest.raises(TypeError, match="a FINAL answer is a supported brain decision"):
        role_answer(Role.FINAL, P.CLAUDE_CLI, advice("BULL"))
    with pytest.raises(ValueError, match="another role"):
        role_answer(Role.RISK, P.CODEX_CLI, advice("BULL"))
    with pytest.raises(ValueError, match="exactly one"):
        role_answer(Role.BULL, P.AGY_CLI, advice("BULL"), reason=BrainReason.TIMEOUT)
    with pytest.raises(ValueError, match="does not answer"):
        RoleAnswer(Role.SCREENER, P.OLLAMA, voter(P.OLLAMA).account_id,
                   full_quorum()[0].request_id, PACK_REF, None, BrainReason.TIMEOUT)  # fmt: skip


def test_a_no_decision_outcome_has_no_action() -> None:
    result = no_decision_outcome(NoDecisionReason.STALE_MOVED, pack_ref=PACK_REF, symbol=SYMBOL)
    assert (result.kind, result.action, result.source, result.reason) == (
        OutcomeKind.NO_DECISION, None, None, NoDecisionReason.STALE_MOVED,
    )  # fmt: skip
    assert PACK.pack_ref == PACK_REF


@pytest.mark.parametrize("objection", ["MATERIAL", "BLOCKING"])
@pytest.mark.parametrize("risk_objection", ["NONE", "BLOCKING"])
def test_portfolio_dissent_is_retained_in_audit_and_hash_without_risk_veto_authority(
    objection: str, risk_objection: str
) -> None:
    original = full_quorum("ENTER_LONG", risk_objection)
    baseline = outcome(original)
    portfolio = role_answer(Role.PORTFOLIO, P.GROK_CLI, advice("PORTFOLIO", "HOLD", objection))
    assert portfolio.answer is not None
    answers = [*original, portfolio]
    result = outcome(answers)
    assert [vote.role for vote in result.votes] == [Role.BULL, Role.BEAR, Role.RISK, Role.PORTFOLIO]
    retained = result.votes[-1]
    assert (retained.provider, retained.account_id, retained.request_id) == (
        portfolio.provider,
        portfolio.account_id,
        portfolio.request_id,
    )
    assert retained.stance is Stance.HOLD
    assert retained.objection_level is ObjectionLevel(objection)
    assert retained.structured_sha256 == canonical_sha256(structured_view(portfolio.answer))
    assert result.view()["votes"][-1] == retained.view()
    assert result.sha256() != baseline.sha256()
    assert (result.kind, result.action, result.source, result.final, result.veto) == (
        baseline.kind,
        baseline.action,
        baseline.source,
        baseline.final,
        baseline.veto,
    )
    for permuted in (list(reversed(answers)), answers[2:] + answers[:2], [portfolio, *original]):
        assert view_bytes(outcome(permuted)) == view_bytes(result)
        assert outcome(permuted).sha256() == result.sha256()


@pytest.mark.parametrize(
    "irrelevant",
    ["request-pack", "echoed-pack", "symbol", "timeout", "refused", "abstain", "local"],
)
def test_noncounting_portfolio_answers_change_no_legacy_outcome_byte(irrelevant: str) -> None:
    original = full_quorum("ENTER_SHORT")
    given = advice("PORTFOLIO", "HOLD", "BLOCKING")
    if irrelevant == "request-pack":
        portfolio = role_answer(Role.PORTFOLIO, P.GROK_CLI, given, pack_ref=OLD_PACK_REF)
    elif irrelevant == "echoed-pack":
        portfolio = role_answer(
            Role.PORTFOLIO, P.GROK_CLI, given.model_copy(update={"pack_hash": OLD_PACK_REF})
        )
    elif irrelevant == "symbol":
        portfolio = role_answer(
            Role.PORTFOLIO, P.GROK_CLI, given.model_copy(update={"symbol": "ETHUSDT"})
        )
    elif irrelevant == "timeout":
        portfolio = role_answer(Role.PORTFOLIO, P.GROK_CLI, None, reason=BrainReason.TIMEOUT)
    elif irrelevant == "refused":
        portfolio = role_answer(
            Role.PORTFOLIO, P.GROK_CLI, None, reason=BrainReason.UNGROUNDED_OUTPUT
        )
    elif irrelevant == "abstain":
        portfolio = role_answer(Role.PORTFOLIO, P.GROK_CLI, advice("PORTFOLIO", "ABSTAIN"))
    else:
        portfolio = role_answer(Role.PORTFOLIO, P.OLLAMA, given)
    baseline = outcome(original)
    result = outcome([portfolio, *reversed(original)])
    assert view_bytes(result) == view_bytes(baseline)
    assert result.sha256() == baseline.sha256()
    assert [vote.role for vote in result.votes] == [Role.BULL, Role.BEAR, Role.RISK]


@pytest.mark.parametrize("risk_objection", ["NONE", "BLOCKING"])
def test_retained_portfolio_dissent_still_cannot_supply_a_missing_side_seat(
    risk_objection: str,
) -> None:
    answers = [
        answer
        for answer in full_quorum(risk_objection=risk_objection)
        if answer.role not in {Role.BULL, Role.BEAR}
    ]
    answers.append(role_answer(Role.PORTFOLIO, P.GROK_CLI, advice("PORTFOLIO", "HOLD", "BLOCKING")))
    result = outcome(answers)
    assert result.kind is OutcomeKind.NO_DECISION
    assert result.reason is NoDecisionReason.AI_UNAVAILABLE
    assert (result.action, result.source, result.final, result.votes, result.veto) == (
        None,
        None,
        None,
        (),
        None,
    )
