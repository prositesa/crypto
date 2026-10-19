"""Killer tests of the mutation review of brain Stage A (review scratch; NOT part of the tree).

Each test is named after the surviving mutant it kills. They pass on the unmutated copy and fail
on their mutant; they are the proposed fixes of the review findings.
"""

import dataclasses
import json
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.brain.discussion_builders import (
    CLIM,
    NO_COUNTERS,
    OLD_PACK_REF,
    PACK,
    PACK_REF,
    SUBJECT,
    SYMBOL,
    W_CLIM,
    P,
    _short_decision,
    advice,
    forecast,
    full_quorum,
    probs,
    role_answer,
)
from tests.unit.brain.pack_builders import (
    AS_OF_MS,
    CYCLE,
    DECISION,
    advisor_answer,
    call_request,
    changed,
    decision_answer,
    text,
)
from tests.unit.brain.score_builders import (
    DOWN,
    FLAT,
    T0,
    UP,
    alternating_closes,
    brain,
    candle,
    cell,
    hours,
    observation,
)
from tests.unit.brain.test_calibration import AS_OF as CALIBRATION_AS_OF
from tests.unit.brain.test_calibration import OVERCONFIDENT
from tests.unit.brain.test_calibration import rows as calibration_rows
from tests.unit.brain.test_targets import b_ready, walk
from tests.unit.brain.test_targets import plan as target_plan
from trader_domain import brain_calibration as cal
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import (
    Candidate,
    DiscussionPhase,
    DiscussionState,
    NoDecisionReason,
    OutcomeKind,
    SkipReason,
    candidate_gate,
    discussion_outcome,
    pool,
    pool_edge,
)
from trader_domain.brain_ids import (
    decision_id_of,
    episode_id_of,
    label_id_of,
    pack_ref_of,
    prediction_id_of,
    request_id_of,
)
from trader_domain.brain_outputs import Abstain, AdvisorV1, EntryKind, SchemaMode, parse_output
from trader_domain.brain_pack import (
    INSUFFICIENT_DATA,
    Calibration,
    CalibrationBucket,
    PackSession,
)
from trader_domain.brain_scoring import (
    ScoreCell,
    ScoreKind,
    SkillPrior,
    cell_score,
    confidence_review,
)
from trader_domain.brain_targets import (
    HOUR_MS,
    MIN_TARGET_BARS,
    BarrierOutcome,
    LabelStatus,
    barrier_label,
    frozen_targets_of,
)
from trader_domain.brain_weights import WeightSnapshot, weight_snapshot
from trader_domain.brain_wire import BrainReason, ProviderStatusReport
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import (
    MAX_NESTING,
    CanonicalJsonError,
    canonical_bytes,
    loads_strict,
)
from trader_domain.market_quality import VerdictStatus

HALF_QUARTERS = (Fraction(1, 2), Fraction(1, 4), Fraction(1, 4))

# --- ids and canonical bytes ----------------------------------------------------------------------


def _nested_objects(levels: int) -> object:
    value: object = 0
    for _ in range(levels):
        value = {"a": value}
    return value


def test_k_c5_object_nesting_is_bounded_when_writing() -> None:
    deepest = canonical_bytes(_nested_objects(MAX_NESTING))
    assert loads_strict(deepest) == _nested_objects(MAX_NESTING)
    with pytest.raises(CanonicalJsonError):
        canonical_bytes(_nested_objects(MAX_NESTING + 1))


def test_k_i1_an_id_input_with_a_trailing_newline_is_refused() -> None:
    episode = episode_id_of(CYCLE, SYMBOL)
    prediction = prediction_id_of(CYCLE, SYMBOL, ProviderId.CLAUDE_CLI, "m", Role.FORECASTER)
    digest = "a" * 64
    cases: list[Any] = [
        lambda: episode_id_of(CYCLE + "\n", SYMBOL),
        lambda: decision_id_of(episode + "\n"),
        lambda: label_id_of(prediction + "\n", 3_600, 1),
        lambda: request_id_of(CYCLE + "\n", Role.FORECASTER, ProviderId.CLAUDE_CLI, 0),
        lambda: prediction_id_of(CYCLE, SYMBOL, ProviderId.CLAUDE_CLI, "m\n", Role.FORECASTER),
        lambda: pack_ref_of(digest + "\n"),
    ]
    for make in cases:
        with pytest.raises(ValueError, match="well-formed"):
            make()


def test_k_i8_a_request_is_scoped_by_a_cycle_or_an_episode_only() -> None:
    prediction = prediction_id_of(CYCLE, SYMBOL, ProviderId.CLAUDE_CLI, "m", Role.FORECASTER)
    with pytest.raises(ValueError, match="scope_id"):
        request_id_of(prediction, Role.FORECASTER, ProviderId.CLAUDE_CLI, 0)


# --- scoring --------------------------------------------------------------------------------------


def test_k_s9_a_failure_whose_label_resolved_is_never_scored() -> None:
    """C20: a technical failure counts against availability only, whatever its label."""
    rows = [observation(T0 + index * HOUR_MS, UP) for index in range(3)]
    failed = observation(T0 + 3 * HOUR_MS, FLAT, None, kind=ScoreKind.FAILED)
    as_of = T0 + 9 * HOUR_MS
    plain = cell_score(cell(), rows, as_of_ms=as_of, cadence_s=3_600)
    with_failure = cell_score(cell(), [*rows, failed], as_of_ms=as_of, cadence_s=3_600)
    assert with_failure.n_failed == 1
    assert with_failure.skill_all == plain.skill_all
    assert with_failure.mean_brier == plain.mean_brier


def test_k_s13_the_self_review_shows_calibration_from_exactly_n_eff_30() -> None:
    row = dataclasses.replace(observation(T0, UP, HALF_QUARTERS), confidence_pct=72)
    review = confidence_review([row], as_of_ms=T0 + 9 * HOUR_MS, n_eff=Decimal(30))
    assert review != INSUFFICIENT_DATA


def _calibration_rows(count: int = 6) -> list[cal.CalibrationRow]:
    return [
        cal.CalibrationRow(
            cycle_ms=T0 + index * HOUR_MS,
            symbol=SYMBOL,
            resolved_ms=T0 + (index + 1) * HOUR_MS,
            probs=HALF_QUARTERS,
            outcome=(UP, FLAT)[index % 2],
        )
        for index in range(count)
    ]


def test_k_ca1_a_gain_of_exactly_0002_nats_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Brain plan B3: accepted on a walk-forward gain >= 0.002 nats (the bound included)."""

    def exactly(rows: object, *, min_rows: int) -> cal.WalkForward:
        return cal.WalkForward(eval_rows=6, gain_nats=cal.MIN_GAIN_NATS)

    monkeypatch.setattr(cal, "walk_forward", exactly)
    result = cal.calibrate_cell(
        cell(), _calibration_rows(), n_eff=Decimal(400), as_of_ms=T0 + 9 * HOUR_MS
    )
    assert result.source is cal.CalibrationSource.FITTED


def test_k_ca2_a_cell_at_exactly_n_eff_150_is_fitted() -> None:
    """Brain plan B3: the map is fitted once n_eff >= 150 (the bound included)."""
    result = cal.calibrate_cell(
        cell(), calibration_rows(OVERCONFIDENT), n_eff=Decimal(150), as_of_ms=CALIBRATION_AS_OF
    )
    assert result.gain_nats is not None
    assert result.source is cal.CalibrationSource.FITTED


def test_k_ca3_a_tie_of_mean_losses_goes_to_the_a_nearest_one() -> None:
    """Every a gives the same loss on uniform forecasts: the tie goes to a = 1, not to 0.20."""
    third = (Fraction(1, 3), Fraction(1, 3), Fraction(1, 3))
    uniform = [dataclasses.replace(row, probs=third) for row in _calibration_rows()]
    assert cal.fit_power(uniform) == cal.IDENTITY_A


def test_k_ca6_the_fit_floors_the_outcome_probability_at_001() -> None:
    """Brain plan B3: the fit's log loss floors probabilities at 0.01. A brain that gives DOWN 1%
    and sees DOWN once in ten is sharpened (a = 1.5) when floored; without the floor the one
    miss dominates and the fit softens it to 0.76."""
    probs = (Fraction(9, 10), Fraction(9, 100), Fraction(1, 100))
    rows = [
        dataclasses.replace(row, probs=probs, outcome=UP if index % 10 < 9 else DOWN)
        for index, row in enumerate(_calibration_rows(10))
    ]
    assert cal.fit_power(rows) == Decimal("1.5")


def test_k_wg2_weights_move_from_exactly_n_eff_150() -> None:
    """Brain plan B3: lambda = 0 only when n_eff < 150; at 150 the skill already counts."""
    members = [brain(P.CLAUDE_CLI, "0.05", "150"), brain(P.AGY_CLI, "0.0", "150")]
    snapshot = weight_snapshot(members, previous=None, w_clim=Decimal("0.25"), as_of_ms=T0)
    assert snapshot.weight_of(P.CLAUDE_CLI) > snapshot.weight_of(P.AGY_CLI)


def test_k_wg6_an_excluded_brain_changes_no_other_target() -> None:
    """Brain plan B3: t_i = (1 - lambda)/K + ..., normalised over the K brains NOT excluded."""
    strong = brain(P.CLAUDE_CLI, "0.05", "600")
    weak = brain(P.AGY_CLI, "0.01", "600")
    harmful = brain(P.CODEX_CLI, "-0.05", "600")
    both = weight_snapshot([strong, weak], previous=None, w_clim=Decimal("0.25"), as_of_ms=T0)
    three = weight_snapshot(
        [strong, weak, harmful], previous=None, w_clim=Decimal("0.25"), as_of_ms=T0
    )
    assert [m.excluded for m in three.members if m.provider is P.CODEX_CLI] == [True]
    assert three.weight_of(P.CLAUDE_CLI) == both.weight_of(P.CLAUDE_CLI)
    assert three.weight_of(P.AGY_CLI) == both.weight_of(P.AGY_CLI)


def test_k_wg7_an_excluded_brain_never_receives_the_local_excess() -> None:
    """The local model alone is capped at 0.15; its excess goes to climatology, never to a brain
    that is excluded (ucb < 0 at n_eff >= 150)."""
    local = brain(P.OLLAMA, "0.0", "40")
    harmful = brain(P.CODEX_CLI, "-0.05", "600")
    snapshot = weight_snapshot([local, harmful], previous=None, w_clim=Decimal("0.25"), as_of_ms=T0)
    assert [m.excluded for m in snapshot.members if m.provider is P.CODEX_CLI] == [True]
    assert snapshot.weight_of(P.CODEX_CLI) == 0
    assert snapshot.weight_of(P.OLLAMA) == Decimal("0.15")


def test_k_wg8_a_member_leaving_rescales_yesterdays_weights() -> None:
    """Yesterday's weights are rescaled to the targets' sum before the step cap: when one of two
    equal brains leaves, the other carries the whole share at once (no step is needed)."""
    two = [brain(P.CLAUDE_CLI, "0.0", "40"), brain(P.AGY_CLI, "0.0", "40")]
    first = weight_snapshot(two, previous=None, w_clim=Decimal("0.25"), as_of_ms=T0)
    alone = weight_snapshot(
        two[:1], previous=first, w_clim=Decimal("0.25"), as_of_ms=T0 + 24 * HOUR_MS
    )
    assert alone.weight_of(P.CLAUDE_CLI) == 1


def test_k_wg12_a_successor_cell_takes_its_predecessors_mean() -> None:
    """C32: the predecessor's prior enters with 30% of its n AND its mean (90 x 0.05 over
    90 + 300 = 0.011538462), so a new model of a skilled brain does not start at zero skill."""
    prior = SkillPrior(n_eff=Decimal(90), mean=Decimal("0.05"), sd=Decimal("0.1"))
    successor = brain(P.CLAUDE_CLI, "0", "0", prior=prior)
    snapshot = weight_snapshot(
        [successor, brain(P.AGY_CLI, "0", "0")], previous=None, w_clim=Decimal("0.25"), as_of_ms=T0
    )
    claude = next(member for member in snapshot.members if member.provider is P.CLAUDE_CLI)
    assert claude.skill == Decimal("0.011538462")


# --- schema validation ----------------------------------------------------------------------------


def _decision_verdict(answer: dict[str, Any]) -> object:
    request = call_request(PACK, DECISION)
    return parse_output(text(answer), DECISION, request, PACK)


def test_k_o4_equal_long_take_profits_are_refused() -> None:
    answer = changed(decision_answer(PACK), "take_profits.1.price", "68000")
    verdict = _decision_verdict(answer)
    assert isinstance(verdict, Abstain)
    assert verdict.reason is BrainReason.INVALID_OUTPUT


def test_k_o37_equal_short_take_profits_are_refused() -> None:
    answer = changed(_short_decision(), "take_profits.1.price", "66000")
    verdict = _decision_verdict(answer)
    assert isinstance(verdict, Abstain)
    assert verdict.reason is BrainReason.INVALID_OUTPUT


def test_k_o38_a_short_take_profit_inside_the_entry_zone_is_refused() -> None:
    """ENTER_SHORT zone 67000..67200 (price 67100): TP1 67050 lies inside the zone."""
    answer = changed(_short_decision(), "take_profits.0.price", "67050")
    verdict = _decision_verdict(answer)
    assert isinstance(verdict, Abstain)
    assert verdict.reason is BrainReason.INVALID_OUTPUT


def test_k_w19_a_cli_that_is_not_installed_is_never_signed_in() -> None:
    with pytest.raises(ValidationError, match="not installed"):
        ProviderStatusReport(
            provider_id=ProviderId.CLAUDE_CLI,
            account_id=None,
            installed=False,
            cli_version=None,
            tree_sha256=None,
            version_ok=None,
            signed_in=True,
            auth_method=None,
            reason=None,
            observed_utc_ns=1,
        )


def test_k_p12_calibration_buckets_may_not_overlap() -> None:
    with pytest.raises(ValidationError, match="overlap"):
        Calibration(
            n_eff=30,
            buckets=(
                CalibrationBucket(low_pct=70, high_pct=80, stated_pct=75, realised_pct=60, n=3),
                CalibrationBucket(low_pct=79, high_pct=89, stated_pct=85, realised_pct=60, n=3),
            ),
        )


def test_k_wg16_weight_snapshot_members_are_sorted_by_provider() -> None:
    members = [brain(P.CLAUDE_CLI, "0.0", "40"), brain(P.AGY_CLI, "0.0", "40")]
    snapshot = weight_snapshot(members, previous=None, w_clim=Decimal("0.25"), as_of_ms=T0)
    shuffled = {**snapshot.model_dump(), "members": tuple(reversed(snapshot.members))}
    with pytest.raises(ValidationError, match="sorted"):
        WeightSnapshot.model_validate(shuffled)


def test_k_ca11_without_a_walk_forward_day_the_prior_map_stays() -> None:
    """Above n_eff 150 but no day had a training set (every label 20 days late): the
    predecessor's map is kept (the docstring of calibrate_cell), not dropped for the identity."""
    late = calibration_rows(OVERCONFIDENT, lag_ms=20 * 24 * HOUR_MS)
    prior = cal.CalibrationPrior(a=Decimal("0.5"), n_eff=Decimal(30))
    result = cal.calibrate_cell(
        cell(), late, n_eff=Decimal(400), as_of_ms=CALIBRATION_AS_OF, prior=prior
    )
    assert result.gain_nats is None
    assert (result.source, result.a) == (cal.CalibrationSource.PRIOR, Decimal("0.5"))


def test_k_s20_a_cell_of_another_target_version_is_no_successor() -> None:
    old = cell(model_id="model-a")
    new = ScoreCell(
        provider=old.provider, model_id="model-b", cli_major=old.cli_major, role=old.role,
        target_version=2, horizon_s=old.horizon_s,
    )  # fmt: skip
    assert not new.successor_of(old)
    assert cell(model_id="model-b").successor_of(old)


def test_k_o20_a_fence_marker_inside_a_fenced_answer_is_ambiguous() -> None:
    """Pins today's behaviour: inside a ```json fence, a second ``` (here in the thesis) is
    AMBIGUOUS. If that is not wanted, drop the check in _unfenced and pin the opposite."""
    answer = changed(decision_answer(PACK), "thesis", "see ``` here")
    raw = "```json\n" + text(answer) + "\n```"
    verdict = parse_output(
        raw, DECISION, call_request(PACK, DECISION), PACK, mode=SchemaMode.EXTRACT
    )
    assert isinstance(verdict, Abstain)
    assert verdict.reason is BrainReason.AMBIGUOUS_OUTPUT


def test_k_o25_a_price_with_a_leading_zero_is_refused() -> None:
    verdict = _decision_verdict(changed(decision_answer(PACK), "stop.price", "066000"))
    assert isinstance(verdict, Abstain)
    assert verdict.reason is BrainReason.INVALID_OUTPUT


def test_k_o32_any_negative_stated_risk_reward_is_refused() -> None:
    verdict = _decision_verdict(changed(decision_answer(PACK), "stated_risk_reward", "-0.5"))
    assert isinstance(verdict, Abstain)
    assert verdict.reason is BrainReason.INVALID_OUTPUT


def test_k_wg15_a_weight_snapshot_never_sums_above_one() -> None:
    members = [brain(P.CLAUDE_CLI, "0.0", "40"), brain(P.AGY_CLI, "0.0", "40")]
    snapshot = weight_snapshot(members, previous=None, w_clim=Decimal("0.25"), as_of_ms=T0)
    raw = snapshot.model_dump()
    raw["members"][1]["weight"] = Decimal("0.6")
    with pytest.raises(ValidationError, match="at most 1"):
        WeightSnapshot.model_validate(raw)


def test_k_t7_atr14_counts_the_gap_terms_of_the_true_range() -> None:
    """The last hour opens at 110 after a close of 101 (high 111, low 109): its true range is
    10, not 2; the 13 hours before have a true range of 1: ATR14 = 23 / 14."""
    bars = hours(alternating_closes(MIN_TARGET_BARS), end_ms=T0)
    gapped = candle(bars[-1].open_time_ms, ("110", "111", "109", "110"), timeframe=Timeframe.H1)
    targets = frozen_targets_of([*bars[:-1], gapped], T0)
    assert targets is not None
    assert targets.stats.atr14_1h == Decimal("1.642857143")


def test_k_t13_a_market_reference_exactly_at_the_stop_is_not_filled() -> None:
    barrier = target_plan()  # LONG at MARKET, stop 99, take-profit 102
    label = barrier_label(barrier, walk([("99", "99.5", "98.9", "99.2")]), b_ready(barrier))
    assert label.outcome is BarrierOutcome.NOT_FILLED


def test_k_t15_a_limit_label_waits_for_its_fill_window_and_its_hold() -> None:
    barrier = target_plan(kind=EntryKind.LIMIT, prices=("99.5", "99", "101"), fill_window_s=300)
    rows = [
        ("100", "100.4", "99.8", "100.1"),
        ("100.1", "100.2", "99.4", "99.6"),
        ("99.6", "101.2", "99.6", "101"),
    ]
    early = barrier_label(barrier, walk(rows), b_ready(barrier) - 1)
    assert early.ready_ms == b_ready(barrier)
    assert early.status is LabelStatus.PENDING


def test_k_q2_an_answer_echoing_another_pack_is_never_counted() -> None:
    stale = changed(changed(advisor_answer(PACK, "RISK"), "stance", "HOLD"), "pack_hash", OLD_PACK_REF)
    risk = AdvisorV1.model_validate_json(json.dumps(stale))
    answers = [answer for answer in full_quorum() if answer.role is not Role.RISK]
    answers.append(role_answer(Role.RISK, P.CODEX_CLI, risk))
    result = discussion_outcome(answers, pack_ref=PACK_REF, symbol=SYMBOL)
    assert result.kind is OutcomeKind.NO_DECISION


def test_k_pl7_an_edge_of_exactly_min_edge_is_a_candidate() -> None:
    result = pool(
        [forecast(P.CLAUDE_CLI, probs(4, 4, 2))], {P.CLAUDE_CLI: Decimal("0.5")}, CLIM, W_CLIM,
        subject=SUBJECT,
    )  # fmt: skip
    assert pool_edge(result) == Fraction(3, 20)
    verdict = candidate_gate(result, VerdictStatus.PASS, PackSession.CONTINUOUS, NO_COUNTERS)
    assert isinstance(verdict, Candidate)


# --- the discussion state machine and the quorum --------------------------------------------------


def test_k_e1_a_discussion_is_checked_only_after_its_final_round() -> None:
    state = DiscussionState.start(AS_OF_MS).pooled(AS_OF_MS)
    state = state.candidate(AS_OF_MS, episode_deadline_ms=AS_OF_MS + 1_200_000)
    for _ in range(2):
        state = state.open_round(AS_OF_MS)
        with pytest.raises(ValueError, match="transition"):
            state.checked(AS_OF_MS)


def _candidate() -> DiscussionState:
    state = DiscussionState.start(AS_OF_MS).pooled(AS_OF_MS)
    return state.candidate(AS_OF_MS, episode_deadline_ms=AS_OF_MS + 1_200_000)


def test_k_e12_to_e14_checked_follows_the_final_round_only() -> None:
    """The plan's machine: ... -> FINAL -> CHECKED. No earlier phase may jump to CHECKED."""
    pooled = DiscussionState.start(AS_OF_MS).pooled(AS_OF_MS)
    candidate = _candidate()
    critique = candidate.open_round(AS_OF_MS).open_round(AS_OF_MS)
    assert critique.phase.value == "CRITIQUE_R2"
    for state in (pooled, candidate, critique):
        with pytest.raises(ValueError, match="transition"):
            state.checked(AS_OF_MS)


def test_k_e15_a_candidate_is_never_skipped() -> None:
    """A CANDIDATE ends CHECKED or NO_DECISION(reason), never SKIPPED (the gate already passed)."""
    with pytest.raises(ValueError, match="transition"):
        _candidate().skipped(SkipReason.NO_EDGE, AS_OF_MS)


def test_k_e16_expire_leaves_a_finished_discussion_alone() -> None:
    final = _candidate().open_round(AS_OF_MS).open_round(AS_OF_MS).open_round(AS_OF_MS)
    checked = final.checked(AS_OF_MS)
    assert checked.expire(AS_OF_MS + 1_200_001) == checked


def test_k_e17_e18_a_final_state_names_its_reason() -> None:
    with pytest.raises(ValueError, match="skip reason"):
        DiscussionState(DiscussionPhase.SKIPPED, 2)
    with pytest.raises(ValueError, match="reason"):
        DiscussionState(DiscussionPhase.NO_DECISION, 2)


def test_k_q5_a_portfolio_answer_never_fills_the_bull_or_bear_seat() -> None:
    answers = [answer for answer in full_quorum() if answer.role not in {Role.BULL, Role.BEAR}]
    answers.append(role_answer(Role.PORTFOLIO, P.GROK_CLI, advice("PORTFOLIO")))
    result = discussion_outcome(answers, pack_ref=PACK_REF, symbol=SYMBOL)
    assert result.kind is OutcomeKind.NO_DECISION
    assert result.reason is NoDecisionReason.AI_UNAVAILABLE


_ = Decimal  # kept for the killers added below
