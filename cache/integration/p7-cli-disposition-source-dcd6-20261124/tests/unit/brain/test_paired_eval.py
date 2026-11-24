"""Paired prompt-variant comparison (task DQ-PAIRED-EVAL): two registered role cards, same cases.

Synthetic cases with known answers. The criteria pin everything but the role card and are bound
(hashed) before the holdout is read: criteria that are not the registered ones, or an evaluation
earlier than their binding, are refused before a single label row is touched. A case is one
episode with one run of each card, equal in every pairing key; an unpaired case, a mismatched pack
(or any other key), a dropped failed run and a record outside the pinned controls or the
evaluation window are refused, not dropped. Every outcome (FORECAST, ABSTAIN, ENTER, NO_TRADE,
ADVICE, MALFORMED, UNGROUNDED, LATE, UNAVAILABLE) is counted apart and cross-tabulated; a
provider that gave no answer is never a NO_TRADE. Retrospective replay and forward shadow
evidence are labelled apart; a forward run asked once its outcome could be known (the end of its
horizon window) is refused. Each side is scored by brain_scoring (cell_score; ABSTAIN as the
climatology its records carry, a failed run as a FAILED row) over its runs on the RESOLVED cases,
and the cases both sides answered are paired (brier3 at 1E-9, log_loss3, diebold_mariano); the
report carries its criteria and what it cannot vouch for (its flags), is diagnostics only, and its
hash ignores the order of the inputs and covers every field. A refusal names its input and the
position in it. A case removed whole with its journal entries, and a registration the caller only
attests, are documented and flagged boundaries, not detections.
"""

import ast
import hashlib
import inspect
from collections.abc import Iterator, Sequence
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from typing import Any, Final, overload

import pytest
from pydantic import ValidationError

import trader_domain
from tests.unit.brain.score_builders import DOWN, FLAT, T0, UP
from trader_domain.brain_catalog import ProviderFamily, ProviderId, Role
from trader_domain.brain_ids import (
    MAX_INT64,
    cycle_id_of,
    decision_id_of,
    episode_id_of,
    label_id_of,
    prediction_id_of,
    request_id_of,
)
from trader_domain.brain_outputs import Triplet
from trader_domain.brain_pack import (
    INSUFFICIENT_DATA,
    MAX_REVIEW_COUNT,
    ClassCounts,
    OutcomeClass,
)
from trader_domain.brain_paired_eval import (
    ANSWERS_OF,
    CRITERIA_SCHEMA_ID,
    PAIRED_EVAL_SCHEMA_ID,
    PROBABILITY_ROLES,
    EvidenceSource,
    ForecastComparison,
    GroundingOutcome,
    HoldoutLabel,
    LabelCounts,
    PairedCriteria,
    PairedEvalError,
    PairedInput,
    PairedLoss,
    PairedRecord,
    PairedRefusal,
    PairedReport,
    PairOutcome,
    ReportFlag,
    RunAttempt,
    RunOutcome,
    SideReport,
    TimeWindow,
    ValidatorOutcome,
    Variant,
    evaluate_paired,
    report_flags,
)
from trader_domain.brain_scoring import (
    DEFAULT_HALF_LIFE_DAYS,
    LossPoint,
    ScoreCell,
    ScoredForecast,
    ScoreKind,
    brier3,
    cell_score,
    diebold_mariano,
    hac_lag,
    log_loss3,
    probs_of_counts,
)
from trader_domain.brain_targets import HOUR_MS, MINUTE_MS, SECOND_MS, TARGET_VERSION, LabelStatus
from trader_domain.canonical_json import canonical_bytes, canonical_sha256

F = Fraction
Percents = tuple[int, int, int]

BASELINE: Final = Variant.BASELINE
CANDIDATE: Final = Variant.CANDIDATE
FORWARD: Final = EvidenceSource.FORWARD_SHADOW
REPLAY: Final = EvidenceSource.RETROSPECTIVE_REPLAY
FORECAST: Final = RunOutcome.FORECAST
ABSTAIN: Final = RunOutcome.ABSTAIN
ENTER: Final = RunOutcome.ENTER
NO_TRADE: Final = RunOutcome.NO_TRADE
ADVICE: Final = RunOutcome.ADVICE
MALFORMED: Final = RunOutcome.MALFORMED
UNGROUNDED: Final = RunOutcome.UNGROUNDED
LATE: Final = RunOutcome.LATE
UNAVAILABLE: Final = RunOutcome.UNAVAILABLE
SYMBOL: Final = "BTCUSDT"
MODEL: Final = "claude-sonnet-4-5"
CLI: Final = "2.1.0"
PROVIDER: Final = ProviderId.CLAUDE_CLI
HOUR_S: Final = 3_600
FOUR_HOURS_S: Final = 14_400
STEP_MS: Final = HOUR_MS
"""Cases one cadence (an hour) apart, on the grid of the evaluation window."""
THIRDS: Final[Percents] = (33, 33, 33)
"""Renormalised by ``Triplet.probabilities``: exactly a third each, the climatology below."""
HALF_UP: Final[Percents] = (50, 25, 25)
LEANS_UP: Final[Percents] = (60, 20, 20)
EVEN: Final = ClassCounts(up=1, flat=1, down=1)
RECORDS: Final = PairedInput.RECORDS
ATTEMPTS: Final = PairedInput.ATTEMPTS
HOLDOUT: Final = PairedInput.HOLDOUT
NINE_DIGITS: Final = Decimal("1E-9")


def sha(text: str) -> str:
    """A synthetic SHA-256 hex digest."""
    return hashlib.sha256(text.encode("ascii")).hexdigest()


CHARTER: Final = sha("charter")
CONTEXT: Final = sha("project-context")
BASE_CARD: Final = sha("role-card-baseline")
CAND_CARD: Final = sha("role-card-candidate")
CARD_OF: Final = {BASELINE: BASE_CARD, CANDIDATE: CAND_CARD}

SELECTION: Final = TimeWindow(start_ms=T0, end_ms=T0 + 6 * HOUR_MS)
REGISTERED: Final = T0 + 10 * HOUR_MS
"""Selection labels (up to 4h after the selection window) are final by then."""
EVALUATION: Final = TimeWindow(start_ms=REGISTERED, end_ms=T0 + 58 * HOUR_MS)
"""Forty-eight hourly cases."""
AS_OF: Final = T0 + 62 * HOUR_MS
"""The evaluation window closed and every 4h label of it final."""
FAILURES: Final = frozenset({MALFORMED, UNGROUNDED, LATE, UNAVAILABLE})

CHECKS: Final = {
    FORECAST: (ValidatorOutcome.VALID, GroundingOutcome.GROUNDED),
    ABSTAIN: (ValidatorOutcome.VALID, GroundingOutcome.GROUNDED),
    ENTER: (ValidatorOutcome.VALID, GroundingOutcome.GROUNDED),
    NO_TRADE: (ValidatorOutcome.VALID, GroundingOutcome.GROUNDED),
    ADVICE: (ValidatorOutcome.VALID, GroundingOutcome.GROUNDED),
    MALFORMED: (ValidatorOutcome.MALFORMED, GroundingOutcome.NOT_CHECKED),
    UNGROUNDED: (ValidatorOutcome.VALID, GroundingOutcome.UNGROUNDED),
    LATE: (ValidatorOutcome.NOT_CHECKED, GroundingOutcome.NOT_CHECKED),
    UNAVAILABLE: (ValidatorOutcome.NOT_CHECKED, GroundingOutcome.NOT_CHECKED),
}
"""The checks of each outcome, written out here independently of the module's table."""
FORECAST_ROLES: Final = frozenset({Role.FORECASTER, Role.SCREENER})


def criteria(**changes: Any) -> PairedCriteria:
    """FORECASTER at 1h, forward shadow, Claude CLI; one field changed by ``changes``."""
    fields: dict[str, Any] = {
        "registered_ms": REGISTERED,
        "evidence": FORWARD,
        "role": Role.FORECASTER,
        "horizon_s": HOUR_S,
        "cadence_s": HOUR_S,
        "provider_id": PROVIDER,
        "provider_family": ProviderFamily.CLAUDE,
        "model_id": MODEL,
        "pinned_cli_version": CLI,
        "cli_major": 2,
        "charter_sha256": CHARTER,
        "project_context_sha256": CONTEXT,
        "baseline_card_sha256": BASE_CARD,
        "candidate_card_sha256": CAND_CARD,
        "selection": SELECTION,
        "evaluation": EVALUATION,
    }
    return PairedCriteria(**{**fields, **changes})


def at(index: int) -> int:
    """The as-of of case ``index``."""
    return EVALUATION.start_ms + index * STEP_MS


def label_ref(
    index: int, role: Role = Role.FORECASTER, horizon_s: int = HOUR_S, symbol: str = SYMBOL
) -> str:
    """The label id of case ``index``: of its prediction (forecasters) or decision (FINAL)."""
    cycle = cycle_id_of(at(index))
    if role in FORECAST_ROLES:
        subject = prediction_id_of(cycle, symbol, PROVIDER, MODEL, role)
    else:
        subject = decision_id_of(episode_id_of(cycle, symbol))
    return label_id_of(subject, horizon_s, TARGET_VERSION)


def record(
    index: int,
    variant: Variant = BASELINE,
    outcome: RunOutcome = FORECAST,
    percents: Percents = LEANS_UP,
    *,
    role: Role = Role.FORECASTER,
    horizon_s: int = HOUR_S,
    symbol: str = SYMBOL,
    **changes: Any,
) -> PairedRecord:
    """The run of ``variant``'s card on case ``index`` of ``symbol``; ``changes`` replace fields.
    A forecaster's request is its card's one call of the cycle, for every symbol of the pack; a
    role that states probabilities carries its label and an even climatology."""
    as_of = at(index)
    cycle = cycle_id_of(as_of)
    episode = episode_id_of(cycle, symbol)
    forecaster = role in FORECAST_ROLES
    round_no = 0 if forecaster else 3 if role is Role.FINAL else 1
    validator, grounding = CHECKS[outcome]
    stated = role in PROBABILITY_ROLES and outcome in {FORECAST, ENTER, NO_TRADE}
    triplet = Triplet(up_pct=percents[0], flat_pct=percents[1], down_pct=percents[2])
    fields: dict[str, Any] = {
        "episode_id": episode,
        "symbol": symbol,
        "horizon_s": horizon_s,
        "as_of_ms": as_of,
        "provider_id": PROVIDER,
        "provider_family": ProviderFamily.CLAUDE,
        "model_id": MODEL,
        "pinned_cli_version": CLI,
        "role": role,
        "charter_sha256": CHARTER,
        "role_card_sha256": CARD_OF[variant],
        "pack_sha256": sha(f"pack-{index}"),
        "exact_role_visible_request_bytes_sha256": sha(f"request-{index}-{variant}"),
        "non_card_request_bytes_sha256": sha(f"request-without-card-{index}-{symbol}"),
        "project_context_sha256": CONTEXT,
        "calibration_snapshot_ref": sha(f"calibration-{index}"),
        "routing_snapshot_ref": sha(f"routing-{index}"),
        "climatology": EVEN if role in PROBABILITY_ROLES else None,
        "request_id": request_id_of(
            cycle if forecaster else episode, role, PROVIDER, 0, round_no=round_no
        ),
        "requested_ms": as_of + SECOND_MS,
        "response_sha256": (
            None if outcome in {LATE, UNAVAILABLE} else sha(f"response-{index}-{variant}")
        ),
        "validator_outcome": validator,
        "grounding_outcome": grounding,
        "outcome": outcome,
        "triplet": triplet if stated else None,
        "latency_ms": 2_000,
        "usage_estimate": 1_500,
        "label_available_after_ms": as_of + horizon_s * SECOND_MS,
        "later_label_ref": (
            label_ref(index, role, horizon_s, symbol) if role in PROBABILITY_ROLES else None
        ),
        "score_ref": None,
    }
    return PairedRecord(**{**fields, **changes})


def pair(
    index: int,
    baseline: RunOutcome | Percents = LEANS_UP,
    candidate: RunOutcome | Percents = LEANS_UP,
    *,
    role: Role = Role.FORECASTER,
    horizon_s: int = HOUR_S,
    symbol: str = SYMBOL,
) -> list[PairedRecord]:
    """Both runs of case ``index``: an outcome, or the percents of an answer of the role."""
    runs: list[PairedRecord] = []
    answer = {Role.FINAL: ENTER, Role.BULL: ADVICE}.get(role, FORECAST)
    for variant, side in ((BASELINE, baseline), (CANDIDATE, candidate)):
        outcome, percents = (side, LEANS_UP) if isinstance(side, RunOutcome) else (answer, side)
        runs.append(
            record(index, variant, outcome, percents, role=role, horizon_s=horizon_s, symbol=symbol)
        )
    return runs


def label(
    index: int,
    outcome: OutcomeClass | None = UP,
    status: LabelStatus = LabelStatus.RESOLVED,
    *,
    role: Role = Role.FORECASTER,
    horizon_s: int = HOUR_S,
    lag_ms: int = 0,
    symbol: str = SYMBOL,
    **changes: Any,
) -> HoldoutLabel:
    """The label of case ``index``, final ``lag_ms`` after its window ends."""
    fields: dict[str, Any] = {
        "label_id": label_ref(index, role, horizon_s, symbol),
        "status": status,
        "outcome": outcome if status is LabelStatus.RESOLVED else None,
        "resolved_ms": at(index) + horizon_s * SECOND_MS + lag_ms,
    }
    return HoldoutLabel(**{**fields, **changes})


def both(index: int, **changes: Any) -> list[PairedRecord]:
    """Both runs of case ``index`` (the baseline THIRDS, the candidate leaning UP), ``changes``
    replacing fields of each."""
    return [
        record(index, variant, FORECAST, percents, **changes)
        for variant, percents in ((BASELINE, THIRDS), (CANDIDATE, LEANS_UP))
    ]


def shift(as_of_ms: int) -> dict[str, Any]:
    """The fields of a 1h run moved to ``as_of_ms``: asked a second later, labelled an hour on."""
    return {
        "as_of_ms": as_of_ms,
        "requested_ms": as_of_ms + SECOND_MS,
        "label_available_after_ms": as_of_ms + HOUR_MS,
    }


def attempt(item: PairedRecord) -> RunAttempt:
    """The attempt-journal entry of a run."""
    return RunAttempt(
        role_card_sha256=item.role_card_sha256,
        episode_id=item.episode_id,
        request_id=item.request_id,
    )


def evaluate(
    records: Sequence[PairedRecord],
    holdout: Sequence[HoldoutLabel] = (),
    *,
    target: PairedCriteria | None = None,
    attempts: Sequence[RunAttempt] | None = None,
    as_of_ms: int = AS_OF,
) -> PairedReport:
    """``evaluate_paired`` under ``target`` (default ``criteria()``), registered as it is."""
    chosen = criteria() if target is None else target
    return evaluate_paired(
        chosen,
        registered_sha256=chosen.sha256(),
        records=records,
        attempts=[attempt(item) for item in records] if attempts is None else attempts,
        holdout=holdout,
        as_of_ms=as_of_ms,
    )


SOURCE_OF: Final = {
    PairedRefusal.CRITERIA: None,
    PairedRefusal.OPEN_WINDOW: None,
    PairedRefusal.WINDOW: RECORDS,
    PairedRefusal.MISLABELLED: RECORDS,
    PairedRefusal.DROPPED: ATTEMPTS,
    PairedRefusal.UNATTEMPTED: RECORDS,
    PairedRefusal.UNPAIRED: RECORDS,
    PairedRefusal.MISMATCH: RECORDS,
    PairedRefusal.UNREFERENCED: HOLDOUT,
    PairedRefusal.EARLY: HOLDOUT,
    PairedRefusal.MISSING_LABEL: RECORDS,
}
"""The input each refusal with one input indexes (None: an argument, no item). INPUT,
OFF_CRITERIA, DUPLICATE and FUTURE are in more than one input: a test names it."""


def refused(
    code: PairedRefusal,
    records: Sequence[PairedRecord],
    *,
    source: PairedInput | None = None,
    **kwargs: Any,
) -> int | None:
    """Evaluate, expect refusal ``code`` in its input (``SOURCE_OF``, else ``source``) and return
    its position there."""
    with pytest.raises(PairedEvalError) as caught:
        evaluate(records, **kwargs)
    error = caught.value
    assert error.code is code
    assert source is None or code not in SOURCE_OF
    assert error.source is SOURCE_OF.get(code, source)
    assert (error.source is None) == (error.position is None)
    return error.position


def scored(report: PairedReport) -> ForecastComparison:
    """The scores of a report that has some."""
    assert isinstance(report.scores, ForecastComparison)
    return report.scores


def mixed(
    count: int, *, role: Role = Role.FORECASTER, horizon_s: int = HOUR_S
) -> tuple[list[PairedRecord], list[HoldoutLabel]]:
    """``count`` cases: the baseline says THIRDS, the candidate leans UP; the outcomes cycle
    UP, UP, UP, FLAT, DOWN (60 percent UP)."""
    outcomes = (UP, UP, UP, FLAT, DOWN)
    records = [
        item
        for index in range(count)
        for item in pair(index, THIRDS, LEANS_UP, role=role, horizon_s=horizon_s)
    ]
    holdout = [
        label(index, outcomes[index % len(outcomes)], role=role, horizon_s=horizon_s)
        for index in range(count)
    ]
    return records, holdout


class Spy(Sequence[HoldoutLabel]):
    """A holdout that counts every access to it."""

    def __init__(self, rows: Sequence[HoldoutLabel]) -> None:
        self.rows = list(rows)
        self.reads = 0

    def __len__(self) -> int:
        self.reads += 1
        return len(self.rows)

    @overload
    def __getitem__(self, index: int) -> HoldoutLabel: ...
    @overload
    def __getitem__(self, index: slice) -> Sequence[HoldoutLabel]: ...
    def __getitem__(self, index: int | slice) -> HoldoutLabel | Sequence[HoldoutLabel]:
        self.reads += 1
        return self.rows[index]

    def __iter__(self) -> Iterator[HoldoutLabel]:
        self.reads += 1
        return iter(self.rows)


class Huge(Sequence[object]):
    """A sequence longer than any review count; reading an item fails the test."""

    def __len__(self) -> int:
        return MAX_REVIEW_COUNT + 1

    @overload
    def __getitem__(self, index: int) -> object: ...
    @overload
    def __getitem__(self, index: slice) -> Sequence[object]: ...
    def __getitem__(self, index: int | slice) -> object:
        raise AssertionError("an oversized input is refused before it is read")


# --- the paired comparison ----------------------------------------------------------------------


HAND_BRIER: Final = PairedLoss(n=2, mean_diff=Decimal("0.041666667"), stat=Decimal("0.235702262"))
"""THIRDS against (1/2, 1/4, 1/4) on an UP and a DOWN case: the Brier losses at 1E-9 (as
``log_loss3`` gives its losses) are 0.666666667 twice against 0.375 and 0.875; the differences
0.291666667 and -0.208333333 have mean 0.041666667 and spread 0.25 about it, so the DM statistic
at lag 0 is 0.041666667 / sqrt(0.0625 / 2) = 0.041666667 * 4 * sqrt(2) = 0.2357022623 (the
unrounded sqrt(2) / 6 is 0.2357022604)."""


def test_two_cases_give_the_hand_computed_paired_scores() -> None:
    """``HAND_BRIER`` at lag 0 (1h horizon, 1h cadence); each side's mean Brier exact."""
    records = pair(0, THIRDS, HALF_UP) + pair(1, THIRDS, HALF_UP)
    report = evaluate(records, [label(0, UP), label(1, DOWN)])
    scores = scored(report)
    assert scores.pairs == 2
    assert scores.baseline.mean_brier == Decimal("0.666666667")
    assert scores.candidate.mean_brier == Decimal("0.625000000")
    assert scores.brier == HAND_BRIER
    assert scores.baseline.skill_all.mean == 0  # THIRDS is the climatology of the cases
    log_loss = [
        (log_loss3((F(1, 3),) * 3, UP), log_loss3((F(1, 2), F(1, 4), F(1, 4)), UP)),
        (log_loss3((F(1, 3),) * 3, DOWN), log_loss3((F(1, 2), F(1, 4), F(1, 4)), DOWN)),
    ]
    assert log_loss[0][1] == Decimal("0.693147181")
    assert log_loss[1][1] == Decimal("1.386294361")
    expected = diebold_mariano(
        [LossPoint(at(i), SYMBOL, base) for i, (base, _) in enumerate(log_loss)],
        [LossPoint(at(i), SYMBOL, cand) for i, (_, cand) in enumerate(log_loss)],
        0,
    )
    assert expected is not None
    assert scores.log_loss == PairedLoss(
        n=expected.n, mean_diff=expected.mean_diff, stat=expected.stat
    )
    assert report.cases == 2
    assert report.pairs == (PairOutcome(baseline=FORECAST, candidate=FORECAST, n=2),)
    assert report.labels == LabelCounts(resolved=2, void=0, excluded_late=0, unlabelled=0)
    assert (report.baseline.forecast, report.candidate.forecast) == (2, 2)
    assert report.baseline.role_card_sha256 == BASE_CARD
    assert report.candidate.role_card_sha256 == CAND_CARD
    assert report.criteria_sha256 == criteria().sha256()
    assert report.evidence is FORWARD
    assert report.schema_id == PAIRED_EVAL_SCHEMA_ID


def expected_side(
    records: Sequence[PairedRecord], holdout: Sequence[HoldoutLabel]
) -> tuple[list[ScoredForecast], list[LossPoint], list[LossPoint]]:
    """One side's rows (a failed run a FAILED row) and the losses of its answers (the Brier
    loss at 1E-9, half to even), built here from the probabilities (not the module)."""
    labels = {item.label_id: item for item in holdout}
    rows: list[ScoredForecast] = []
    brier: list[LossPoint] = []
    logs: list[LossPoint] = []
    for item in records:
        assert item.later_label_ref is not None
        assert item.climatology is not None
        held = labels[item.later_label_ref]
        assert held.outcome is not None
        clim = probs_of_counts(item.climatology)
        probs = None if item.triplet is None else item.triplet.probabilities()
        failed = item.outcome in FAILURES
        kind = ScoreKind.FORECAST if probs is not None else ScoreKind.ABSTAIN
        rows.append(
            ScoredForecast(
                cycle_ms=item.as_of_ms,
                symbol=item.symbol,
                kind=ScoreKind.FAILED if failed else kind,
                label=LabelStatus.RESOLVED,
                resolved_ms=held.resolved_ms,
                probs=probs,
                clim=clim,
                outcome=held.outcome,
            )
        )
        if failed:
            continue
        effective = clim if probs is None else probs
        exact = brier3(effective, held.outcome)
        with localcontext(Context(prec=50)):
            loss = Decimal(exact.numerator) / Decimal(exact.denominator)
            rounded = loss.quantize(NINE_DIGITS, rounding=ROUND_HALF_EVEN)
        brier.append(LossPoint(item.as_of_ms, item.symbol, rounded))
        logs.append(LossPoint(item.as_of_ms, item.symbol, log_loss3(effective, held.outcome)))
    return rows, brier, logs


def test_the_scores_are_brain_scorings_over_the_same_cases() -> None:
    """At 4h with a 1h cadence (HAC lag 3) the two sides are exactly ``cell_score`` of the same
    cases, and the paired tests exactly ``diebold_mariano`` of their Brier and log loss."""
    records, holdout = mixed(40, horizon_s=FOUR_HOURS_S)
    records[6:8] = both(3, horizon_s=FOUR_HOURS_S, climatology=ClassCounts(up=6, flat=2, down=2))
    report = evaluate(records, holdout, target=criteria(horizon_s=FOUR_HOURS_S))
    scores = scored(report)
    cell = ScoreCell(
        provider=PROVIDER, model_id=MODEL, cli_major=2, role=Role.FORECASTER, horizon_s=14_400
    )
    lag = hac_lag(FOUR_HOURS_S, HOUR_S)
    assert lag == 3
    sides: dict[Variant, tuple[list[LossPoint], list[LossPoint]]] = {}
    for variant, score in ((BASELINE, scores.baseline), (CANDIDATE, scores.candidate)):
        rows, brier, logs = expected_side(
            [r for r in records if r.role_card_sha256 == CARD_OF[variant]], holdout
        )
        assert score == cell_score(cell, rows, as_of_ms=AS_OF, cadence_s=HOUR_S)
        sides[variant] = (brier, logs)
    for test, position in ((scores.brier, 0), (scores.log_loss, 1)):
        expected = diebold_mariano(sides[BASELINE][position], sides[CANDIDATE][position], lag)
        assert expected is not None
        assert test == PairedLoss(n=expected.n, mean_diff=expected.mean_diff, stat=expected.stat)
    assert scores.pairs == 40
    assert scores.brier is not None
    assert scores.brier.mean_diff > 0  # the candidate leans the way the cases went
    assert scores.brier.stat > 0


def test_the_paired_lag_is_counted_in_rows_of_the_pooled_series() -> None:
    """The documented limit, pinned so that a change is a decision: with two symbols in each
    cycle, the HAC lag of the paired tests (``hac_lag``, 3 at 4h and 1h) counts rows of the
    pooled (cycle, symbol) series, a window of one and a half cycles, not the three cycles
    ``cell_score`` spans per symbol (7 rows here, another statistic)."""
    count = 12
    records, holdout = mixed(count, horizon_s=FOUR_HOURS_S)
    eth = (DOWN, FLAT, UP, UP, DOWN, UP)
    for index in range(count):
        records += pair(index, LEANS_UP, THIRDS, horizon_s=FOUR_HOURS_S, symbol="ETHUSDT")
        holdout.append(
            label(index, eth[index % len(eth)], horizon_s=FOUR_HOURS_S, symbol="ETHUSDT")
        )
    scores = scored(evaluate(records, holdout, target=criteria(horizon_s=FOUR_HOURS_S)))
    losses = {
        variant: expected_side(
            [item for item in records if item.role_card_sha256 == CARD_OF[variant]], holdout
        )[1]
        for variant in Variant
    }
    rows = diebold_mariano(losses[BASELINE], losses[CANDIDATE], hac_lag(FOUR_HOURS_S, HOUR_S))
    cycles = diebold_mariano(losses[BASELINE], losses[CANDIDATE], 7)
    assert rows is not None
    assert cycles is not None
    assert scores.brier == PairedLoss(n=2 * count, mean_diff=rows.mean_diff, stat=rows.stat)
    assert cycles.stat != rows.stat


def test_a_side_that_fails_is_seen_failing_in_its_scores() -> None:
    """The baseline answers cases 0 and 1 and fails cases 2 to 4 (MALFORMED, UNAVAILABLE, LATE);
    the candidate answers all five. Each side is ``cell_score`` of its own runs on the RESOLVED
    cases, a failed run a FAILED row: availability 2/5 against 1. Only cases 0 and 1 are paired,
    so the paired Brier test is the hand-computed one (``HAND_BRIER``)."""
    records = pair(0, THIRDS, HALF_UP) + pair(1, THIRDS, HALF_UP)
    records += pair(2, MALFORMED, HALF_UP) + pair(3, UNAVAILABLE, HALF_UP)
    records += pair(4, LATE, HALF_UP)
    holdout = [label(0, UP), label(1, DOWN), label(2, UP), label(3, UP), label(4, DOWN)]
    report = evaluate(records, holdout)
    scores = scored(report)
    base, cand = scores.baseline, scores.candidate
    assert (base.n_forecast, base.n_abstain, base.n_failed) == (2, 0, 3)
    assert (cand.n_forecast, cand.n_abstain, cand.n_failed) == (5, 0, 0)
    assert (base.availability, cand.availability) == (Decimal("0.400000000"), Decimal(1))
    assert scores.pairs == 2
    assert scores.brier == HAND_BRIER
    # A side's means are over the cases it answered: (3/8 * 3 + 7/8 * 2) / 5 = 23/40.
    assert cand.mean_brier == Decimal("0.575000000")
    assert base.mean_brier == Decimal("0.666666667")
    cell = ScoreCell(
        provider=PROVIDER, model_id=MODEL, cli_major=2, role=Role.FORECASTER, horizon_s=HOUR_S
    )
    for variant, score in ((BASELINE, base), (CANDIDATE, cand)):
        rows, _, _ = expected_side(
            [r for r in records if r.role_card_sha256 == CARD_OF[variant]], holdout
        )
        assert score == cell_score(cell, rows, as_of_ms=AS_OF, cadence_s=HOUR_S)
    assert (report.baseline.malformed, report.baseline.unavailable, report.baseline.late) == (
        1,
        1,
        1,
    )


def test_an_abstain_scores_as_the_climatology_of_its_case() -> None:
    """Brain plan C20: the brain's own ABSTAIN is a scored row at the climatology its case's
    records carry."""
    records = pair(0, THIRDS, ABSTAIN) + pair(1, THIRDS, ABSTAIN)
    report = evaluate(records, [label(0, UP), label(1, DOWN)])
    scores = scored(report)
    assert (scores.candidate.n_forecast, scores.candidate.n_abstain) == (0, 2)
    # THIRDS is the climatology: the two sides lose exactly alike, so no DM statistic exists.
    assert scores.candidate.mean_brier == scores.baseline.mean_brier
    assert scores.brier is None
    assert scores.log_loss is None
    skewed = ClassCounts(up=3, flat=1, down=0)
    leaning = [
        record(index, variant, outcome, THIRDS, climatology=skewed)
        for index in range(2)
        for variant, outcome in ((BASELINE, FORECAST), (CANDIDATE, ABSTAIN))
    ]
    other = evaluate(leaning, [label(0, UP), label(1, DOWN)])
    clim = probs_of_counts(skewed)
    mean = (brier3(clim, UP) + brier3(clim, DOWN)) / 2
    assert (
        scored(other).candidate.mean_brier
        == Decimal("0.875000000")
        == Decimal(mean.numerator) / Decimal(mean.denominator)
    )


@pytest.mark.parametrize(("count", "outcome"), [(2, UP), (3, UP), (4, UP), (5, UP), (6, FLAT)])
def test_a_constant_difference_without_a_finite_decimal_has_no_statistic(
    count: int, outcome: OutcomeClass
) -> None:
    """60/20/20 against an ABSTAIN at the even climatology, every case alike: each Brier
    difference is the same third-valued number (0.24 - 2/3 when UP). The losses are taken at 1E-9
    (as ``log_loss3`` gives its losses), so the differences are exactly equal, the long-run
    variance is exactly 0 and there is no statistic. At 50 digits the mean of four or more of them
    was off in its last digit, the variance about 1E-100 and the statistic about 1E50, beyond
    the 1E-9 quantum: ``decimal.InvalidOperation`` instead of a report."""
    records = [item for index in range(count) for item in pair(index, LEANS_UP, ABSTAIN)]
    report = evaluate(records, [label(index, outcome) for index in range(count)])
    scores = scored(report)
    assert (scores.pairs, scores.brier, scores.log_loss) == (count, None, None)
    assert scores.candidate.n_abstain == count


def test_a_brier_loss_is_its_exact_value_rounded_once_to_nine_digits() -> None:
    """An ABSTAIN at the climatology (7, 25, 1) on an UP case loses 434/363 = 1.1955922865013...
    exactly: 1.195592287 rounded once (rounded first to 12 digits it would be the tie
    1.19559228650 and go to 1.195592286). Against 2/3 (0.666666667) and 0.24 the differences are
    -0.528925620 and -0.955592287, their mean -0.7422589535, half to even -0.742258954."""
    odd = ClassCounts(up=7, flat=25, down=1)
    assert brier3(probs_of_counts(odd), UP) == F(434, 363)
    records = [
        record(index, variant, outcome, percents, climatology=odd)
        for index, percents in ((0, THIRDS), (1, LEANS_UP))
        for variant, outcome in ((BASELINE, FORECAST), (CANDIDATE, ABSTAIN))
    ]
    scores = scored(evaluate(records, [label(0, UP), label(1, UP)]))
    assert scores.brier is not None
    assert (scores.brier.n, scores.brier.mean_diff) == (2, Decimal("-0.742258954"))


def test_the_climatology_is_fixed_by_the_records_before_the_holdout_is_read() -> None:
    """The climatology an ABSTAIN is scored at is a pairing key of the case's records (in their
    hash, checked before any label is read); a holdout row holds label facts only."""
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        label(0, climatology=EVEN)
    records, holdout = mixed(2)
    skewed = ClassCounts(up=2, flat=1, down=1)
    records[3] = record(1, CANDIDATE, ABSTAIN, climatology=skewed)
    spy = Spy(holdout)
    with pytest.raises(PairedEvalError) as caught:
        evaluate(records, spy)
    assert (caught.value.code, caught.value.position, spy.reads) == (PairedRefusal.MISMATCH, 3, 0)
    records[2] = record(1, BASELINE, FORECAST, THIRDS, climatology=skewed)
    report = evaluate(records, holdout)
    assert report.records_sha256 != evaluate(mixed(2)[0], holdout).records_sha256
    # Case 0: 60/20/20 on UP, 0.24; case 1: the ABSTAIN at (1/2, 1/4, 1/4) on UP, 3/8.
    assert brier3(probs_of_counts(skewed), UP) == F(3, 8)
    assert scored(report).candidate.mean_brier == Decimal("0.307500000")


def test_every_outcome_is_counted_apart_and_cross_tabulated() -> None:
    baseline = (FORECAST, ABSTAIN, MALFORMED, UNGROUNDED, LATE, UNAVAILABLE, FORECAST, FORECAST)
    candidate = (FORECAST, FORECAST, FORECAST, FORECAST, FORECAST, FORECAST, ABSTAIN, UNAVAILABLE)
    records = [
        item
        for index, (base, cand) in enumerate(zip(baseline, candidate, strict=True))
        for item in pair(index, base, cand)
    ]
    report = evaluate(records, [label(index, UP) for index in range(8)])
    side = report.baseline
    assert (side.runs, side.forecast, side.abstain, side.malformed, side.ungrounded) == (
        8,
        3,
        1,
        1,
        1,
    )
    assert (side.late, side.unavailable, side.enter, side.no_trade, side.advice) == (1, 1, 0, 0, 0)
    side = report.candidate
    assert (side.runs, side.forecast, side.abstain, side.unavailable, side.malformed) == (
        8,
        6,
        1,
        1,
        0,
    )
    assert report.pairs == (
        PairOutcome(baseline=FORECAST, candidate=FORECAST, n=1),
        PairOutcome(baseline=FORECAST, candidate=ABSTAIN, n=1),
        PairOutcome(baseline=FORECAST, candidate=UNAVAILABLE, n=1),
        PairOutcome(baseline=ABSTAIN, candidate=FORECAST, n=1),
        PairOutcome(baseline=MALFORMED, candidate=FORECAST, n=1),
        PairOutcome(baseline=UNGROUNDED, candidate=FORECAST, n=1),
        PairOutcome(baseline=LATE, candidate=FORECAST, n=1),
        PairOutcome(baseline=UNAVAILABLE, candidate=FORECAST, n=1),
    )
    for outcome in RunOutcome:
        assert report.baseline.count(outcome) == baseline.count(outcome)
        assert report.candidate.count(outcome) == candidate.count(outcome)
    # Each side scores its own runs, a failure a FAILED row; the cases both sides answered,
    # (F, F), (A, F) and (F, A), are the pairs.
    scores = scored(report)
    assert scores.pairs == 3
    base, cand = scores.baseline, scores.candidate
    assert (base.n_forecast, base.n_abstain, base.n_failed) == (3, 1, 4)
    assert (cand.n_forecast, cand.n_abstain, cand.n_failed) == (6, 1, 1)
    assert (base.availability, cand.availability) == (Decimal("0.5"), Decimal("0.875"))
    assert scores.brier is not None
    assert scores.brier.n == 3
    assert report.labels.resolved == 8
    assert (side.latency_n, side.latency_ms_total, side.usage_n) == (8, 16_000, 8)
    assert side.usage_estimate_total == 12_000


def test_the_final_decision_counts_enter_and_no_trade_and_scores_its_triplet() -> None:
    records = (
        pair(0, ENTER, NO_TRADE, role=Role.FINAL)
        + pair(1, NO_TRADE, NO_TRADE, role=Role.FINAL)
        + pair(2, UNAVAILABLE, ENTER, role=Role.FINAL)
    )
    holdout = [label(index, UP, role=Role.FINAL) for index in range(3)]
    report = evaluate(records, holdout, target=criteria(role=Role.FINAL))
    assert (report.baseline.enter, report.baseline.no_trade, report.baseline.unavailable) == (
        1,
        1,
        1,
    )
    assert (report.candidate.enter, report.candidate.no_trade) == (1, 2)
    assert report.pairs == (
        PairOutcome(baseline=ENTER, candidate=NO_TRADE, n=1),
        PairOutcome(baseline=NO_TRADE, candidate=NO_TRADE, n=1),
        PairOutcome(baseline=UNAVAILABLE, candidate=ENTER, n=1),
    )
    assert scored(report).pairs == 2
    assert scored(report).baseline.cell.role is Role.FINAL


def test_an_advisor_role_is_counted_and_never_scored() -> None:
    records = (
        pair(0, ADVICE, NO_TRADE, role=Role.BULL)
        + pair(1, ABSTAIN, ADVICE, role=Role.BULL)
        + pair(2, UNAVAILABLE, MALFORMED, role=Role.BULL)
    )
    target = criteria(role=Role.BULL)
    report = evaluate(records, target=target)
    assert report.scores == INSUFFICIENT_DATA
    assert report.labels == LabelCounts(resolved=0, void=0, excluded_late=0, unlabelled=3)
    assert (report.baseline.advice, report.baseline.abstain, report.baseline.unavailable) == (
        1,
        1,
        1,
    )
    assert (report.candidate.no_trade, report.candidate.advice, report.candidate.malformed) == (
        1,
        1,
        1,
    )
    # An advisor case has no label: a holdout row is not one of its cases.
    position = refused(PairedRefusal.UNREFERENCED, records, holdout=[label(0)], target=target)
    assert position == 0


def test_cases_without_a_paired_answer_still_show_each_side_failing() -> None:
    """No case answered by both sides: no paired test, yet each side's availability is shown.
    Only a report without a RESOLVED case is INSUFFICIENT_DATA."""
    records = pair(0, UNAVAILABLE, FORECAST) + pair(1, FORECAST, LATE)
    report = evaluate(records, [label(0), label(1)])
    scores = scored(report)
    assert (scores.pairs, scores.brier, scores.log_loss) == (0, None, None)
    for side in (scores.baseline, scores.candidate):
        assert (side.n_forecast, side.n_failed, side.availability) == (1, 1, Decimal("0.5"))
    assert report.cases == 2
    empty = evaluate([])
    assert (empty.cases, empty.scores, empty.pairs) == (0, INSUFFICIENT_DATA, ())
    void = evaluate(records, [label(0, status=LabelStatus.VOID), label(1, status=LabelStatus.VOID)])
    assert (void.scores, void.labels.void) == (INSUFFICIENT_DATA, 2)


def test_void_and_excluded_late_labels_are_counted_apart_never_scored() -> None:
    records = [item for index in range(5) for item in pair(index, THIRDS, HALF_UP)]
    holdout = [
        label(0, status=LabelStatus.VOID),
        label(1, status=LabelStatus.EXCLUDED_LATE),
        label(2, UP),
        label(3, DOWN),
        label(4, status=LabelStatus.VOID),
    ]
    report = evaluate(records, holdout)
    assert report.labels == LabelCounts(resolved=2, void=2, excluded_late=1, unlabelled=0)
    assert scored(report).pairs == 2
    assert scored(report).baseline.n_void == 0
    assert scored(report).brier == scored(evaluate(records[4:8], holdout[2:4])).brier


def test_a_failed_run_on_a_void_or_late_case_counts_in_its_side_and_is_no_scored_row() -> None:
    """A failure on a VOID or EXCLUDED_LATE case stays in its side's counts (UNAVAILABLE,
    MALFORMED) but is no FAILED row: a side's FAILED rows are at most its failed runs."""
    records = pair(0, THIRDS, HALF_UP) + pair(1, THIRDS, HALF_UP)
    records += pair(2, UNAVAILABLE, HALF_UP) + pair(3, THIRDS, MALFORMED)
    holdout = [
        label(0, UP),
        label(1, DOWN),
        label(2, status=LabelStatus.VOID),
        label(3, status=LabelStatus.EXCLUDED_LATE),
    ]
    report = evaluate(records, holdout)
    assert (report.baseline.unavailable, report.candidate.malformed) == (1, 1)
    assert report.labels == LabelCounts(resolved=2, void=1, excluded_late=1, unlabelled=0)
    scores = scored(report)
    for side in (scores.baseline, scores.candidate):
        assert (side.n_forecast, side.n_failed, side.availability) == (2, 0, Decimal(1))
    assert (scores.pairs, scores.brier) == (2, HAND_BRIER)


# --- the records --------------------------------------------------------------------------------


def test_an_unavailable_provider_is_never_a_no_trade() -> None:
    """A NO_TRADE is a validated, grounded response of its role; no answer is UNAVAILABLE."""
    unchecked: dict[str, Any] = {
        "validator_outcome": ValidatorOutcome.NOT_CHECKED,
        "grounding_outcome": GroundingOutcome.NOT_CHECKED,
    }
    with pytest.raises(ValidationError, match="those of the outcome"):
        record(0, outcome=NO_TRADE, role=Role.FINAL, response_sha256=None, **unchecked)
    with pytest.raises(ValidationError, match="names its response"):
        record(0, outcome=NO_TRADE, role=Role.FINAL, response_sha256=None)
    with pytest.raises(ValidationError, match="no response"):
        record(0, outcome=UNAVAILABLE, role=Role.FINAL, response_sha256=sha("answer"))
    with pytest.raises(ValidationError, match="not an answer of this role"):
        record(0, outcome=NO_TRADE)
    report = evaluate(
        pair(0, UNAVAILABLE, NO_TRADE, role=Role.FINAL),
        [label(0, role=Role.FINAL)],
        target=criteria(role=Role.FINAL),
    )
    assert (report.baseline.unavailable, report.baseline.no_trade) == (1, 0)
    assert (report.candidate.unavailable, report.candidate.no_trade) == (0, 1)


@pytest.mark.parametrize(
    ("outcome", "changes", "message"),
    [
        (UNAVAILABLE, {"validator_outcome": ValidatorOutcome.VALID}, "those of the outcome"),
        (LATE, {"grounding_outcome": GroundingOutcome.GROUNDED}, "those of the outcome"),
        (MALFORMED, {"grounding_outcome": GroundingOutcome.GROUNDED}, "those of the outcome"),
        (UNGROUNDED, {"validator_outcome": ValidatorOutcome.MALFORMED}, "those of the outcome"),
        (FORECAST, {"grounding_outcome": GroundingOutcome.UNGROUNDED}, "those of the outcome"),
        (MALFORMED, {"response_sha256": None}, "names its response"),
        (UNGROUNDED, {"response_sha256": None}, "names its response"),
        (FORECAST, {"response_sha256": None}, "names its response"),
        (FORECAST, {"triplet": None}, "triplet"),
        (ABSTAIN, {"triplet": Triplet(up_pct=40, flat_pct=30, down_pct=30)}, "triplet"),
        (UNAVAILABLE, {"triplet": Triplet(up_pct=40, flat_pct=30, down_pct=30)}, "triplet"),
        (ENTER, {}, "not an answer of this role"),
        (ADVICE, {}, "not an answer of this role"),
        (FORECAST, {"later_label_ref": None}, "names its label"),
        (FORECAST, {"climatology": None}, "names its climatology"),
        (UNAVAILABLE, {"climatology": None}, "names its climatology"),
        (FORECAST, {"provider_family": ProviderFamily.GEMINI}, "family of provider_id"),
        (FORECAST, {"horizon_s": 1_800}, "horizon_s"),
        (FORECAST, {"requested_ms": at(0) - 1}, "requested at or after"),
        (FORECAST, {"label_available_after_ms": at(0) + HOUR_MS - 1}, "after its window"),
        (FORECAST, {"latency_ms": -1}, "greater than or equal"),
        (FORECAST, {"usage_estimate": True}, "valid integer"),
        (FORECAST, {"as_of_ms": float(at(0))}, "valid integer"),
    ],
)
def test_a_record_that_does_not_fit_together_is_refused(
    outcome: RunOutcome, changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        record(0, outcome=outcome, **changes)


def test_an_advisor_record_has_no_triplet_and_no_label() -> None:
    triplet = Triplet(up_pct=40, flat_pct=30, down_pct=30)
    with pytest.raises(ValidationError, match="triplet"):
        record(0, outcome=NO_TRADE, role=Role.BULL, triplet=triplet)
    with pytest.raises(ValidationError, match="names its label"):
        record(0, outcome=ADVICE, role=Role.BULL, later_label_ref=label_ref(0))
    with pytest.raises(ValidationError, match="names its climatology"):
        record(0, outcome=ADVICE, role=Role.BULL, climatology=EVEN)
    assert record(0, outcome=ADVICE, role=Role.BULL).climatology is None
    assert record(0, outcome=ENTER, role=Role.FINAL).climatology == EVEN
    with pytest.raises(ValidationError, match="not an answer of this role"):
        record(0, outcome=FORECAST, role=Role.RISK)
    assert record(0, outcome=LATE, response_sha256=sha("late answer")).response_sha256


def test_every_role_has_its_answers() -> None:
    assert set(ANSWERS_OF) == set(Role)
    assert {Role.FORECASTER, Role.SCREENER, Role.FINAL} == PROBABILITY_ROLES
    failures = {MALFORMED, UNGROUNDED, LATE, UNAVAILABLE}
    assert all(not answers & failures for answers in ANSWERS_OF.values())
    answered: set[RunOutcome] = set()
    for answers in ANSWERS_OF.values():
        answered |= answers
    assert answered | failures == set(RunOutcome)
    assert {field.upper() for field in SideReport.model_fields} >= {o.value for o in RunOutcome}


ANSWERS: Final[dict[Role, frozenset[RunOutcome]]] = {
    Role.FORECASTER: frozenset({FORECAST, ABSTAIN}),
    Role.SCREENER: frozenset({FORECAST, ABSTAIN}),
    Role.FINAL: frozenset({ENTER, NO_TRADE}),
    Role.BULL: frozenset({ADVICE, NO_TRADE, ABSTAIN}),
    Role.BEAR: frozenset({ADVICE, NO_TRADE, ABSTAIN}),
    Role.RISK: frozenset({ADVICE, NO_TRADE, ABSTAIN}),
    Role.PORTFOLIO: frozenset({ADVICE, NO_TRADE, ABSTAIN}),
}
"""The answers of ``brain.forecast.v1``, ``brain.decision.v1`` (no ABSTAIN) and
``brain.advisor.v1``, written out here independently of the module's table."""


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("outcome", [FORECAST, ABSTAIN, ENTER, NO_TRADE, ADVICE])
def test_each_role_accepts_exactly_its_answers(role: Role, outcome: RunOutcome) -> None:
    if outcome in ANSWERS[role]:
        assert record(0, outcome=outcome, role=role).outcome is outcome
        assert outcome in ANSWERS_OF[role]
    else:
        with pytest.raises(ValidationError, match="not an answer of this role"):
            record(0, outcome=outcome, role=role)


def test_a_run_may_be_requested_at_its_snapshot() -> None:
    item = record(0, requested_ms=at(0))
    assert item.requested_ms == item.as_of_ms


# --- the criteria and their binding -------------------------------------------------------------


def test_the_criteria_separate_selection_and_evaluation_in_time() -> None:
    hour = HOUR_MS
    # Selection labels (1h) final exactly when the evaluation window opens and the criteria bind.
    edge = TimeWindow(start_ms=T0, end_ms=REGISTERED - hour)
    assert criteria(selection=edge).selection == edge
    late = TimeWindow(start_ms=T0, end_ms=REGISTERED - hour + 1)
    with pytest.raises(ValidationError, match="before the evaluation window opens"):
        criteria(selection=late)
    replayed = criteria(evidence=REPLAY, registered_ms=REGISTERED + 3 * hour)
    with pytest.raises(ValidationError, match="before the evaluation window opens"):
        criteria(evidence=REPLAY, registered_ms=REGISTERED + 3 * hour, selection=late)
    assert replayed.registered_ms > replayed.evaluation.start_ms
    early_bind = criteria(
        evidence=REPLAY,
        registered_ms=T0 + 5 * hour,
        selection=TimeWindow(start_ms=T0, end_ms=T0 + 4 * hour),
    )
    assert early_bind.evidence is REPLAY
    with pytest.raises(ValidationError, match="before the criteria are bound"):
        criteria(
            evidence=REPLAY,
            registered_ms=T0 + 5 * hour - 1,
            selection=TimeWindow(start_ms=T0, end_ms=T0 + 4 * hour),
        )
    with pytest.raises(ValidationError, match="after the criteria"):
        criteria(registered_ms=REGISTERED + 1)
    with pytest.raises(ValidationError, match="ends after it starts"):
        TimeWindow(start_ms=T0, end_ms=T0)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"candidate_card_sha256": BASE_CARD}, "cards differ"),
        ({"provider_family": ProviderFamily.CHATGPT}, "family of provider_id"),
        ({"horizon_s": 7_200}, "horizon_s"),
        ({"cadence_s": 0}, "greater than or equal"),
        ({"pinned_cli_version": "2.1 beta"}, "pattern"),
        ({"schema_id": "brain.paired_criteria.v2"}, "literal"),
    ],
)
def test_criteria_that_do_not_fit_together_are_refused(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        criteria(**changes)


def test_the_criteria_hash_covers_every_field() -> None:
    base = criteria()
    assert base.schema_id == CRITERIA_SCHEMA_ID
    assert base.sha256() == hashlib.sha256(base.canonical()).hexdigest()
    for changes in (
        {"registered_ms": REGISTERED - 1},
        {"evidence": REPLAY},
        {"role": Role.SCREENER},
        {"horizon_s": 900},
        {"cadence_s": 900},
        {"provider_id": ProviderId.CODEX_CLI, "provider_family": ProviderFamily.CHATGPT},
        {"model_id": "claude-opus-4-5"},
        {"pinned_cli_version": "2.1.1"},
        {"cli_major": 3},
        {"charter_sha256": sha("other charter")},
        {"project_context_sha256": sha("other context")},
        {"baseline_card_sha256": sha("other card")},
        {"candidate_card_sha256": sha("other card")},
        {"selection": TimeWindow(start_ms=T0 + 1, end_ms=SELECTION.end_ms)},
        {"evaluation": TimeWindow(start_ms=EVALUATION.start_ms, end_ms=EVALUATION.end_ms - 1)},
    ):
        assert criteria(**changes).sha256() != base.sha256()


def test_the_holdout_is_not_read_before_the_criteria_hash_is_bound() -> None:
    records, holdout = mixed(3)
    target = criteria()
    unbound: tuple[object, ...] = (
        criteria(cli_major=3).sha256(),  # another set of criteria
        target.sha256().upper(),
        target.sha256()[:-1],
        None,
        b"",
    )
    for registered in unbound:
        spy = Spy(holdout)
        with pytest.raises(PairedEvalError) as caught:
            evaluate_paired(
                target,
                registered_sha256=registered,  # type: ignore[arg-type]
                records=records,
                attempts=[attempt(item) for item in records],
                holdout=spy,
                as_of_ms=AS_OF,
            )
        assert caught.value.code is PairedRefusal.CRITERIA
        assert caught.value.position is None
        assert spy.reads == 0
    # Criteria changed after their hash was registered are not the registered criteria.
    moved = criteria(evaluation=TimeWindow(start_ms=EVALUATION.start_ms, end_ms=AS_OF - HOUR_MS))
    spy = Spy(holdout)
    with pytest.raises(PairedEvalError) as caught:
        evaluate_paired(
            moved,
            registered_sha256=target.sha256(),
            records=records,
            attempts=[attempt(item) for item in records],
            holdout=spy,
            as_of_ms=AS_OF,
        )
    assert (caught.value.code, spy.reads) == (PairedRefusal.CRITERIA, 0)
    spy = Spy(holdout)
    report = evaluate_paired(
        target,
        registered_sha256=target.sha256(),
        records=records,
        attempts=[attempt(item) for item in records],
        holdout=spy,
        as_of_ms=AS_OF,
    )
    assert spy.reads > 0
    assert report == evaluate(records, holdout)


def test_no_holdout_row_is_read_before_the_runs_and_the_journal_are_checked() -> None:
    records, holdout = mixed(3)
    journal = [attempt(item) for item in records]
    off = list(records)
    off[2] = record(1, BASELINE, FORECAST, THIRDS, model_id="claude-opus-4-5")
    outside = list(records)
    outside[2] = record(1, BASELINE, FORECAST, THIRDS, **shift(at(1) + MINUTE_MS))
    future = list(records)
    future[2] = record(1, BASELINE, FORECAST, THIRDS, requested_ms=AS_OF)
    mismatch = list(records)
    mismatch[3] = PairedRecord(**{**dict(records[3]), "pack_sha256": sha("another pack")})
    asked_late = list(records)
    asked_late[1] = record(0, CANDIDATE, FORECAST, LEANS_UP, requested_ms=at(0) + HOUR_MS)
    slot = list(records)
    slot[4:6] = both(2, **shift(at(1)))  # case 2 at the as-of of case 1
    target = criteria()
    cases: list[tuple[PairedRefusal, list[PairedRecord], list[RunAttempt], int]] = [
        (PairedRefusal.OPEN_WINDOW, records, journal, target.closed_ms - 1),
        (PairedRefusal.OFF_CRITERIA, off, [attempt(item) for item in off], AS_OF),
        (PairedRefusal.WINDOW, outside, journal, AS_OF),
        (PairedRefusal.FUTURE, future, journal, AS_OF),
        (PairedRefusal.MISLABELLED, asked_late, [attempt(item) for item in asked_late], AS_OF),
        (PairedRefusal.DUPLICATE, [*records, records[2]], [*journal, journal[2]], AS_OF),
        (PairedRefusal.DUPLICATE, records, [*journal, journal[1]], AS_OF),
        (PairedRefusal.DROPPED, records[:2] + records[3:], journal, AS_OF),
        (PairedRefusal.UNATTEMPTED, records, journal[1:], AS_OF),
        (PairedRefusal.UNPAIRED, records[:2] + records[3:], journal[:2] + journal[3:], AS_OF),
        (PairedRefusal.MISMATCH, mismatch, journal, AS_OF),
        (PairedRefusal.DUPLICATE, slot, [attempt(item) for item in slot], AS_OF),
    ]
    for code, rows, attempts, as_of_ms in cases:
        spy = Spy(holdout)
        with pytest.raises(PairedEvalError) as caught:
            evaluate_paired(
                target,
                registered_sha256=target.sha256(),
                records=rows,
                attempts=attempts,
                holdout=spy,
                as_of_ms=as_of_ms,
            )
        assert (caught.value.code, spy.reads) == (code, 0)


def test_an_evaluation_before_the_criteria_were_bound_is_refused() -> None:
    """Replay criteria bound long after the window closed: an evaluation at a time before that
    binding would read labels before the criteria hash existed."""
    records, holdout = mixed(3)
    bound_at = AS_OF + 5 * HOUR_MS
    replay = criteria(evidence=REPLAY, registered_ms=bound_at)
    for as_of_ms in (AS_OF, bound_at - 1):
        spy = Spy(holdout)
        with pytest.raises(PairedEvalError) as caught:
            evaluate_paired(
                replay,
                registered_sha256=replay.sha256(),
                records=records,
                attempts=[attempt(item) for item in records],
                holdout=spy,
                as_of_ms=as_of_ms,
            )
        assert (caught.value.code, spy.reads) == (PairedRefusal.CRITERIA, 0)
    assert evaluate(records, holdout, target=replay, as_of_ms=bound_at).evidence is REPLAY
    for as_of_ms in (REGISTERED - 1, 0):  # 0 is a time in range, before the binding
        assert refused(PairedRefusal.CRITERIA, records, holdout=holdout, as_of_ms=as_of_ms) is None


def test_an_evaluation_before_the_window_closed_is_refused() -> None:
    """One look at a closed window: every label of it can be final at ``as_of_ms``."""
    records, holdout = mixed(3)
    closed = EVALUATION.end_ms + HOUR_MS
    assert refused(PairedRefusal.OPEN_WINDOW, records, holdout=holdout, as_of_ms=closed - 1) is None
    assert evaluate(records, holdout, as_of_ms=closed).as_of_ms == closed
    four = criteria(horizon_s=FOUR_HOURS_S)
    records, holdout = mixed(3, horizon_s=FOUR_HOURS_S)
    with pytest.raises(PairedEvalError) as caught:
        evaluate(records, holdout, target=four, as_of_ms=EVALUATION.end_ms + 4 * HOUR_MS - 1)
    assert caught.value.code is PairedRefusal.OPEN_WINDOW


def test_a_window_is_closed_once_its_labels_are_final_and_its_criteria_bound() -> None:
    """``closed_ms``: the later of the binding and the last label of the evaluation window. A
    report made earlier cannot be built, even by hand."""
    assert criteria().closed_ms == EVALUATION.end_ms + HOUR_MS
    assert criteria(horizon_s=FOUR_HOURS_S).closed_ms == EVALUATION.end_ms + 4 * HOUR_MS
    bound_at = AS_OF + 5 * HOUR_MS
    replay = criteria(evidence=REPLAY, registered_ms=bound_at)
    assert replay.closed_ms == bound_at
    records, holdout = mixed(3)
    report = evaluate(records, holdout, target=replay, as_of_ms=bound_at)
    assert report.as_of_ms == bound_at
    with pytest.raises(ValidationError, match="its criteria are bound and its window closed"):
        PairedReport(**{**dict(report), "as_of_ms": bound_at - 1})


# --- pairing ------------------------------------------------------------------------------------


def test_an_unpaired_case_is_refused() -> None:
    records, holdout = mixed(3)
    lone = [item for item in records if item is not records[3]]  # case 1 without its candidate
    assert refused(PairedRefusal.UNPAIRED, lone, holdout=holdout) == 2
    alone = [item for item in records if item is not records[4]]  # case 2 without its baseline
    assert refused(PairedRefusal.UNPAIRED, alone, holdout=holdout) == 4


def test_the_first_faulty_case_in_input_order_is_refused() -> None:
    """Of several unpaired or mismatched cases, the refusal names the first in input order (the
    lone run, or the later run of a mismatched case), as UNATTEMPTED and MISSING_LABEL do,
    whatever the order of their episode ids."""
    records, holdout = mixed(3)
    lone = [records[0], records[2], records[4], records[5]]  # cases 0 and 1 lack a candidate
    assert refused(PairedRefusal.UNPAIRED, lone, holdout=holdout) == 0
    assert refused(PairedRefusal.UNPAIRED, [lone[1], lone[0], *lone[2:]], holdout=holdout) == 0
    other = PairedRecord(**{**dict(records[3]), "pack_sha256": sha("another pack")})
    mismatched = [records[2], other, records[0], records[4], records[5]]  # case 0 lacks one run
    assert refused(PairedRefusal.MISMATCH, mismatched, holdout=holdout) == 1
    assert refused(PairedRefusal.UNPAIRED, mismatched[2:] + mismatched[:2], holdout=holdout) == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"pack_sha256": sha("another pack")},
        {"symbol": "ETHUSDT"},
        {"as_of_ms": at(0), "requested_ms": at(0) + SECOND_MS},
        {"non_card_request_bytes_sha256": sha("other inputs")},
        {"calibration_snapshot_ref": sha("other calibration")},
        {"calibration_snapshot_ref": None},
        {"routing_snapshot_ref": sha("other routing")},
        {"climatology": ClassCounts(up=2, flat=1, down=1)},
        {"label_available_after_ms": at(1) + HOUR_MS + 1},
        {"later_label_ref": label_ref(9)},
    ],
)
def test_a_case_whose_sides_differ_beyond_the_card_is_refused(changes: dict[str, Any]) -> None:
    records, holdout = mixed(3)
    records[3] = PairedRecord(**{**dict(records[3]), **changes})
    assert refused(PairedRefusal.MISMATCH, records, holdout=holdout) == 3


def test_the_card_may_change_the_exact_request_bytes_only() -> None:
    records, holdout = mixed(2)
    exact = {item.exact_role_visible_request_bytes_sha256 for item in records}
    assert len(exact) == 4  # each card is embedded in its own request
    same = sha("card sent apart from the request")
    alike = [
        record(index, variant, FORECAST, percents, exact_role_visible_request_bytes_sha256=same)
        for index in range(2)
        for variant, percents in ((BASELINE, THIRDS), (CANDIDATE, LEANS_UP))
    ]
    assert evaluate(alike, holdout).scores == evaluate(records, holdout).scores
    assert records[0].request_id == records[1].request_id  # the request id names no card


@pytest.mark.parametrize(
    "changes",
    [
        {"role_card_sha256": sha("an unregistered card")},
        {"provider_id": ProviderId.CODEX_CLI, "provider_family": ProviderFamily.CHATGPT},
        {"provider_id": ProviderId.ANTHROPIC_API},
        {"model_id": "claude-opus-4-5"},
        {"pinned_cli_version": "2.1.1"},
        {"role": Role.SCREENER},
        {"horizon_s": 900},
        {"charter_sha256": sha("another charter")},
        {"project_context_sha256": sha("another project context")},
    ],
)
def test_a_record_off_the_pinned_controls_is_refused(changes: dict[str, Any]) -> None:
    records, holdout = mixed(3)
    records[2] = record(1, BASELINE, FORECAST, THIRDS, **changes)
    attempts = [attempt(item) for item in records]
    position = refused(
        PairedRefusal.OFF_CRITERIA, records, source=RECORDS, holdout=holdout, attempts=attempts
    )
    assert position == 2


def moved(as_of_ms: int) -> list[PairedRecord]:
    """Both runs of case 0 moved to ``as_of_ms``."""
    return [
        record(0, BASELINE, FORECAST, THIRDS, **shift(as_of_ms)),
        record(0, CANDIDATE, FORECAST, LEANS_UP, **shift(as_of_ms)),
    ]


def test_a_record_outside_the_evaluation_window_is_refused() -> None:
    for as_of_ms in (EVALUATION.start_ms - HOUR_MS, EVALUATION.end_ms, SELECTION.start_ms):
        assert refused(PairedRefusal.WINDOW, moved(as_of_ms)) == 0
    for as_of_ms in (EVALUATION.start_ms, EVALUATION.end_ms - HOUR_MS):
        holdout = [label(0, lag_ms=as_of_ms - at(0))]
        assert evaluate(moved(as_of_ms), holdout).cases == 1


def test_a_case_is_on_the_cadence_grid_of_the_evaluation_window() -> None:
    """The HAC lag of the scores assumes cases one cadence apart: an as-of between two grid
    times of the window (its start plus whole multiples of ``cadence_s``) is refused."""
    start = EVALUATION.start_ms
    for as_of_ms in (start + 1, start + HOUR_MS - 1, start + HOUR_MS + 15 * MINUTE_MS):
        assert refused(PairedRefusal.WINDOW, moved(as_of_ms)) == 0
    quarter = criteria(cadence_s=900)
    as_of_ms = start + HOUR_MS + 15 * MINUTE_MS
    holdout = [label(0, lag_ms=as_of_ms - at(0))]
    assert evaluate(moved(as_of_ms), holdout, target=quarter).cases == 1
    assert quarter.on_grid(as_of_ms)
    assert not criteria().on_grid(as_of_ms)
    assert not quarter.on_grid(EVALUATION.end_ms)  # on the grid, outside the window


def test_the_cadence_grid_is_anchored_at_the_window_start() -> None:
    """A window opening 7 minutes past the hour takes its cases at its start plus whole hours;
    a whole hour inside it is off its grid."""
    start = REGISTERED + 7 * MINUTE_MS
    offset = criteria(evaluation=TimeWindow(start_ms=start, end_ms=EVALUATION.end_ms))
    for as_of_ms in (start, start + HOUR_MS):
        holdout = [label(0, lag_ms=as_of_ms - at(0))]
        assert evaluate(moved(as_of_ms), holdout, target=offset).cases == 1
    assert refused(PairedRefusal.WINDOW, moved(REGISTERED + HOUR_MS), target=offset) == 0


def test_a_run_requested_or_answered_after_the_evaluation_is_refused() -> None:
    """A run requested, or answered (``requested_ms`` plus ``latency_ms``), after ``as_of_ms``
    is FUTURE, for replay evidence too (forward evidence would be MISLABELLED as well)."""
    replay = criteria(evidence=REPLAY)
    records, holdout = mixed(2)
    latency = 2 * SECOND_MS
    assert records[3].latency_ms == latency
    for changes, accepted in (
        ({"requested_ms": AS_OF - latency}, True),
        ({"requested_ms": AS_OF - latency + 1}, False),
        ({"requested_ms": AS_OF, "latency_ms": None}, True),
        ({"requested_ms": AS_OF + 1, "latency_ms": None}, False),
        ({"requested_ms": AS_OF + 100 * HOUR_MS}, False),
    ):
        runs = list(records)
        runs[3] = record(1, CANDIDATE, FORECAST, LEANS_UP, **changes)
        if accepted:
            report = evaluate(runs, holdout, target=replay)
            assert (report.cases, report.candidate.asked_after_label) == (2, 1)
        else:
            position = refused(
                PairedRefusal.FUTURE, runs, source=RECORDS, holdout=holdout, target=replay
            )
            assert position == 3


def test_duplicates_are_refused() -> None:
    records, holdout = mixed(3)
    again = [*records, records[2]]
    assert refused(PairedRefusal.DUPLICATE, again, source=RECORDS, holdout=holdout) == 6
    # A second record of one card on a case under its single journal entry: never a silent swap.
    journal = [attempt(item) for item in records]
    again = [*records, record(1, BASELINE, UNAVAILABLE)]
    position = refused(
        PairedRefusal.DUPLICATE, again, source=RECORDS, holdout=holdout, attempts=journal
    )
    assert position == 6
    # Another episode at the as-of of case 0 (same symbol), then another case naming its label.
    cycle = cycle_id_of(at(7))
    same_slot: dict[str, Any] = {
        "episode_id": episode_id_of(cycle, SYMBOL),
        "request_id": request_id_of(cycle, Role.FORECASTER, PROVIDER, 0),
        "later_label_ref": label_ref(7),
        **shift(at(0)),
    }
    for changes in (same_slot, {"later_label_ref": label_ref(0)}):
        twin = [
            record(1, variant, FORECAST, percents, **changes)
            for variant, percents in ((BASELINE, THIRDS), (CANDIDATE, LEANS_UP))
        ]
        assert refused(PairedRefusal.DUPLICATE, records[:2] + twin, source=RECORDS) == 3
        assert refused(PairedRefusal.DUPLICATE, twin + records[:2], source=RECORDS) == 3


def test_one_forecast_call_of_a_cycle_covers_every_symbol_of_its_pack() -> None:
    """A FORECASTER call is one call per card and cycle: two symbols share its request."""
    records = pair(0, THIRDS, LEANS_UP) + pair(0, LEANS_UP, THIRDS, symbol="ETHUSDT")
    assert records[0].request_id == records[2].request_id
    assert records[0].episode_id != records[2].episode_id
    holdout = [label(0, UP), label(0, DOWN, symbol="ETHUSDT")]
    report = evaluate(records, holdout)
    assert (report.cases, scored(report).pairs) == (2, 2)
    # Each symbol's run is its own journal entry: leaving one out is a dropped run.
    journal = [attempt(item) for item in records]
    assert refused(PairedRefusal.UNATTEMPTED, records, holdout=holdout, attempts=journal[:2]) == 2
    assert refused(PairedRefusal.DROPPED, records[:2], holdout=holdout[:1], attempts=journal) == 2


# --- every run counts ---------------------------------------------------------------------------


def test_dropping_a_failed_run_is_detected() -> None:
    records = pair(0, THIRDS, LEANS_UP) + pair(1, UNAVAILABLE, LEANS_UP) + pair(2)
    holdout = [label(0), label(1), label(2)]
    journal = [attempt(item) for item in records]
    assert evaluate(records, holdout, attempts=journal).baseline.unavailable == 1
    # The failed run's record is gone; its attempt is in the journal.
    dropped = [item for item in records if item is not records[2]]
    assert refused(PairedRefusal.DROPPED, dropped, holdout=holdout, attempts=journal) == 2
    # Both runs of the case are gone; the journal still holds them.
    both = records[:2] + records[4:]
    assert refused(PairedRefusal.DROPPED, both, holdout=holdout, attempts=journal) == 2
    # The record and its attempt are gone: the other card's run is left unpaired.
    assert (
        refused(
            PairedRefusal.UNPAIRED, dropped, holdout=holdout, attempts=journal[:2] + journal[3:]
        )
        == 2
    )
    # A record whose run is not in the journal.
    assert refused(PairedRefusal.UNATTEMPTED, records, holdout=holdout, attempts=journal[1:]) == 0
    # The failed run was repeated and only the repeat kept: the journal holds the first one.
    retried = list(records)
    retried[2] = record(
        1, BASELINE, FORECAST, THIRDS,
        request_id=request_id_of(cycle_id_of(at(1)), Role.FORECASTER, PROVIDER, 1),
    )  # fmt: skip
    rerun = [*journal, attempt(retried[2])]
    assert refused(PairedRefusal.DROPPED, retried, holdout=holdout, attempts=rerun) == 2
    assert refused(PairedRefusal.DROPPED, retried, holdout=holdout, attempts=journal) == 2
    # The same run journaled twice.
    assert (
        refused(
            PairedRefusal.DUPLICATE,
            records,
            source=ATTEMPTS,
            holdout=holdout,
            attempts=[*journal, journal[2]],
        )
        == 6
    )


def test_the_attempt_journal_is_checked_entry_by_entry() -> None:
    records, holdout = mixed(2)
    journal = [attempt(item) for item in records]
    assert (
        refused(
            PairedRefusal.DUPLICATE,
            records,
            source=ATTEMPTS,
            holdout=holdout,
            attempts=[*journal, journal[1]],
        )
        == 4
    )
    stranger = RunAttempt(
        role_card_sha256=sha("an unregistered card"),
        episode_id=journal[0].episode_id,
        request_id=journal[0].request_id,
    )
    assert (
        refused(
            PairedRefusal.OFF_CRITERIA,
            records,
            source=ATTEMPTS,
            holdout=holdout,
            attempts=[stranger, *journal],
        )
        == 0
    )
    assert (
        refused(
            PairedRefusal.INPUT,
            records,
            source=ATTEMPTS,
            holdout=holdout,
            attempts=[*journal, records[0]],
        )
        == 4
    )
    reordered = evaluate(records, holdout, attempts=journal[::-1])
    assert reordered == evaluate(records, holdout)


def test_a_case_removed_whole_with_its_journal_entries_is_not_detected() -> None:
    """The documented boundary, not a detection: the journal is the caller's. Both runs of a
    case (here one MALFORMED) left out with both their journal entries and the label give a
    smaller report, and ``attempts_sha256`` is then a function of the records alone. A complete
    case set needs the sealed B7 CALL_ATTEMPT journal or a case manifest bound in the criteria."""
    records, holdout = mixed(3)
    records[3] = record(1, CANDIDATE, MALFORMED)
    assert evaluate(records, holdout).candidate.malformed == 1
    kept = records[:2] + records[4:]
    report = evaluate(kept, [holdout[0], holdout[2]])
    assert (report.cases, report.candidate.malformed, report.candidate.runs) == (2, 0, 2)
    keys = sorted(
        (attempt(item) for item in kept),
        key=lambda item: (item.role_card_sha256, item.episode_id, item.request_id),
    )
    assert report.attempts_sha256 == canonical_sha256(
        tuple(item.model_dump(mode="python") for item in keys)
    )


# --- evidence -----------------------------------------------------------------------------------


def test_replay_and_forward_evidence_are_labelled_apart() -> None:
    records, holdout = mixed(5)
    forward = evaluate(records, holdout)
    replay = evaluate(records, holdout, target=criteria(evidence=REPLAY))
    assert (forward.evidence, replay.evidence) == (FORWARD, REPLAY)
    assert forward.criteria_sha256 != replay.criteria_sha256
    assert forward.sha256() != replay.sha256()
    assert (forward.scores, forward.pairs, forward.baseline) == (
        replay.scores,
        replay.pairs,
        replay.baseline,
    )


def test_a_forward_run_asked_once_its_label_could_be_known_is_mislabelled() -> None:
    records, holdout = mixed(2)
    available = records[1].label_available_after_ms
    records[1] = record(0, CANDIDATE, FORECAST, LEANS_UP, requested_ms=available)
    assert refused(PairedRefusal.MISLABELLED, records, holdout=holdout) == 1
    replay = evaluate(records, holdout, target=criteria(evidence=REPLAY))
    assert (replay.baseline.asked_after_label, replay.candidate.asked_after_label) == (0, 1)
    records[1] = record(0, CANDIDATE, FORECAST, LEANS_UP, requested_ms=available - 1)
    assert evaluate(records, holdout).candidate.asked_after_label == 0


DECLARED: Final = 30 * MINUTE_MS
"""How long after the end of its horizon window case 1's label declares itself available."""


def declared_later(records: list[PairedRecord], **changes: Any) -> list[PairedRecord]:
    """``records`` with both runs of case 1 declaring their label available ``DECLARED`` after
    the end of its window, ``changes`` replacing fields of each."""
    available = at(1) + HOUR_MS + DECLARED
    return records[:2] + both(1, label_available_after_ms=available, **changes) + records[4:]


def test_a_forward_run_asked_after_its_window_ended_is_mislabelled() -> None:
    """The outcome of a case is public once its horizon window ends: a forward run requested
    then or later is MISLABELLED, even before the later availability its label declares."""
    records, holdout = mixed(2)
    window_end = at(1) + HOUR_MS
    for requested_ms in (window_end, window_end + MINUTE_MS, window_end + DECLARED - 1):
        late = declared_later(records, requested_ms=requested_ms)
        assert late[2].requested_ms < late[2].label_available_after_ms
        assert late[2].asked_after_label
        assert refused(PairedRefusal.MISLABELLED, late, holdout=holdout) == 2
    in_time = declared_later(records, requested_ms=window_end - 1)
    labelled = [holdout[0], label(1, lag_ms=DECLARED)]
    assert evaluate(in_time, labelled).baseline.asked_after_label == 0


def test_a_declared_label_availability_later_than_the_window_end_is_honoured() -> None:
    """EARLY is measured against the availability the records declare, not the window end."""
    records, holdout = mixed(2)
    later = declared_later(records)
    early = label(1, lag_ms=DECLARED - 1)  # after the window ended, before the declared time
    assert refused(PairedRefusal.EARLY, later, holdout=[holdout[0], early]) == 1
    assert evaluate(later, [holdout[0], label(1, lag_ms=DECLARED)]).cases == 2


TIMING: Final = ReportFlag.TIMING_UNQUALIFIED
CLI_MAJOR: Final = ReportFlag.CLI_MAJOR_UNQUALIFIED
REGISTRATION: Final = ReportFlag.REGISTRATION_UNQUALIFIED
CASE_SET: Final = ReportFlag.CASE_SET_UNQUALIFIED
AFTER_OPENED: Final = ReportFlag.REGISTERED_AFTER_WINDOW_OPENED
ALWAYS: Final = (TIMING, CLI_MAJOR, REGISTRATION, CASE_SET)
"""The flags of every report."""


def test_every_report_carries_its_criteria_and_what_it_cannot_vouch_for() -> None:
    """No Clock/UTC relation is proven, ``cli_major`` is only declared, the registration is only
    the caller's word and the case set only the caller's journal: every report says so (the
    first two as brain_calibration_cohort does). Replay criteria bound after their evaluation
    window opened say that too, and the report carries the criteria (binding time, windows)."""
    assert [flag.value for flag in ReportFlag] == [
        "TIMING_UNQUALIFIED",
        "CLI_MAJOR_UNQUALIFIED",
        "REGISTRATION_UNQUALIFIED",
        "CASE_SET_UNQUALIFIED",
        "REGISTERED_AFTER_WINDOW_OPENED",
    ]
    records, holdout = mixed(3)
    forward = evaluate(records, holdout)
    assert forward.criteria == criteria()
    assert forward.flags == report_flags(criteria()) == ALWAYS
    at_opening = criteria(evidence=REPLAY)
    assert at_opening.registered_ms == at_opening.evaluation.start_ms
    assert report_flags(at_opening) == ALWAYS
    for bound in (REGISTERED + 1, AS_OF):
        late = criteria(evidence=REPLAY, registered_ms=bound)
        assert report_flags(late) == (*ALWAYS, AFTER_OPENED)
        report = evaluate(records, holdout, target=late)
        assert (report.flags, report.evidence) == ((*ALWAYS, AFTER_OPENED), REPLAY)
        assert (report.criteria.registered_ms, report.criteria.evaluation) == (bound, EVALUATION)
        assert report.criteria.selection == SELECTION
        assert report.sha256() != evaluate(records, holdout, target=at_opening).sha256()
    # A declared major the pinned CLI "2.1.0" does not have is carried as declared, and flagged.
    seven = evaluate(records, holdout, target=criteria(cli_major=7))
    assert scored(seven).baseline.cell.cli_major == 7
    assert CLI_MAJOR in seven.flags


def test_a_registration_only_the_caller_attests_is_flagged_not_proven() -> None:
    """The documented boundary: a hash computed at the call passes the CRITERIA check (only a
    different hash is caught); the report says the registration is unqualified."""
    records, holdout = mixed(2)
    target = criteria()
    report = evaluate_paired(
        target,
        registered_sha256=target.sha256(),
        records=records,
        attempts=[attempt(item) for item in records],
        holdout=holdout,
        as_of_ms=AS_OF,
    )
    assert REGISTRATION in report.flags
    assert CASE_SET in report.flags


# --- the holdout --------------------------------------------------------------------------------


def test_the_holdout_rows_are_checked() -> None:
    records, holdout = mixed(3)
    again = [*holdout, holdout[1]]
    assert refused(PairedRefusal.DUPLICATE, records, source=HOLDOUT, holdout=again) == 3
    assert refused(PairedRefusal.UNREFERENCED, records, holdout=[label(5), *holdout]) == 0
    late = label(1, lag_ms=AS_OF - at(1) - HOUR_MS + 1)
    assert late.resolved_ms == AS_OF + 1
    rows = [holdout[0], late, holdout[2]]
    assert refused(PairedRefusal.FUTURE, records, source=HOLDOUT, holdout=rows) == 1
    on_time = label(1, lag_ms=AS_OF - at(1) - HOUR_MS)
    assert evaluate(records, [holdout[0], on_time, holdout[2]]).cases == 3
    early = label(1, lag_ms=-1)
    assert refused(PairedRefusal.EARLY, records, holdout=[holdout[0], early, holdout[2]]) == 1
    assert refused(PairedRefusal.MISSING_LABEL, records, holdout=[holdout[0], holdout[2]]) == 3
    # The first case without its label: case 0 (its runs at 0 and 1), not case 2 (at 4 and 5).
    assert refused(PairedRefusal.MISSING_LABEL, records, holdout=[holdout[1]]) == 1
    wrong = [*holdout, records[0]]
    assert refused(PairedRefusal.INPUT, records, source=HOLDOUT, holdout=wrong) == 3


def test_a_holdout_label_fits_its_status() -> None:
    with pytest.raises(ValidationError, match="PENDING"):
        HoldoutLabel(
            label_id=label_ref(0), status=LabelStatus.PENDING, outcome=None,
            resolved_ms=at(0) + HOUR_MS,
        )  # fmt: skip
    with pytest.raises(ValidationError, match="RESOLVED label and only"):
        label(0, None)
    with pytest.raises(ValidationError, match="RESOLVED label and only"):
        HoldoutLabel(
            label_id=label_ref(0), status=LabelStatus.VOID, outcome=UP,
            resolved_ms=at(0) + HOUR_MS,
        )  # fmt: skip


# --- arguments ----------------------------------------------------------------------------------


def test_arguments_of_the_wrong_type_or_size_are_refused() -> None:
    records, holdout = mixed(2)
    target = criteria()
    good: dict[str, object] = {
        "registered_sha256": target.sha256(),
        "records": records,
        "attempts": [attempt(item) for item in records],
        "holdout": holdout,
        "as_of_ms": AS_OF,
    }
    for name, value in (
        ("as_of_ms", True),
        ("as_of_ms", -1),
        ("as_of_ms", float(AS_OF)),
        ("records", "records"),
        ("records", set(records)),
        ("records", Huge()),
        ("attempts", Huge()),
        ("holdout", Huge()),
        ("holdout", b""),
    ):
        with pytest.raises(PairedEvalError) as caught:
            evaluate_paired(target, **{**good, name: value})  # type: ignore[arg-type]
        error = caught.value
        assert (error.code, error.source, error.position) == (PairedRefusal.INPUT, None, None)
        assert str(error) == "paired evaluation refused: INPUT"
    with pytest.raises(PairedEvalError) as caught:
        evaluate_paired(dict(target), **good)  # type: ignore[arg-type]
    assert (caught.value.code, caught.value.source) == (PairedRefusal.INPUT, None)
    with pytest.raises(PairedEvalError) as caught:
        evaluate_paired(target, **{**good, "records": [*records, holdout[0]]})  # type: ignore[arg-type]
    assert (caught.value.code, caught.value.source, caught.value.position) == (
        PairedRefusal.INPUT,
        RECORDS,
        4,
    )
    assert "BTCUSDT" not in str(caught.value)
    assert str(caught.value) == "paired evaluation refused: INPUT at records item 4"


def test_an_as_of_beyond_int64_is_refused_before_anything_is_read() -> None:
    records, holdout = mixed(1)
    spy = Spy(holdout)
    with pytest.raises(PairedEvalError) as caught:
        evaluate(records, spy, as_of_ms=MAX_INT64 + 1)
    assert (caught.value.code, caught.value.position, spy.reads) == (PairedRefusal.INPUT, None, 0)


def test_every_refusal_names_the_input_it_indexes() -> None:
    """A position alone is ambiguous (DUPLICATE at item 4 of which input?): a refusal of an
    item names its input, INPUT, OFF_CRITERIA, DUPLICATE and FUTURE being in more than one."""
    several = {
        PairedRefusal.INPUT,
        PairedRefusal.OFF_CRITERIA,
        PairedRefusal.DUPLICATE,
        PairedRefusal.FUTURE,
    }
    assert set(SOURCE_OF) | several == set(PairedRefusal)
    assert not set(SOURCE_OF) & several
    assert [item.value for item in PairedInput] == ["RECORDS", "ATTEMPTS", "HOLDOUT"]


def test_an_input_of_exactly_the_review_count_is_read_item_by_item() -> None:
    """``MAX_REVIEW_COUNT`` items are not oversized: each is read, and the first is refused,
    named by its input and its position there."""
    records, holdout = mixed(1)
    target = criteria()
    full = [object()] * MAX_REVIEW_COUNT
    good: dict[str, object] = {
        "registered_sha256": target.sha256(),
        "records": records,
        "attempts": [attempt(item) for item in records],
        "holdout": holdout,
        "as_of_ms": AS_OF,
    }
    for name, source in (("records", RECORDS), ("attempts", ATTEMPTS), ("holdout", HOLDOUT)):
        with pytest.raises(PairedEvalError) as caught:
            evaluate_paired(target, **{**good, name: full})  # type: ignore[arg-type]
        error = caught.value
        assert (error.code, error.source, error.position) == (PairedRefusal.INPUT, source, 0)
        assert str(error) == f"paired evaluation refused: INPUT at {name} item 0"


# --- the report ---------------------------------------------------------------------------------


def test_the_report_ignores_the_order_of_the_inputs() -> None:
    records, holdout = mixed(10)
    records[5] = record(2, CANDIDATE, UNAVAILABLE)
    base = evaluate(records, holdout)
    for order in (records[::-1], records[1::2] + records[::2]):
        other = evaluate(order, holdout[::-1], attempts=[attempt(item) for item in order][::-1])
        assert other.canonical() == base.canonical()
        assert other.sha256() == base.sha256()


def test_the_hashes_cover_every_field_of_every_input() -> None:
    records, holdout = mixed(3)
    base = evaluate(records, holdout)
    for changes in (
        {"score_ref": sha("score")},
        {"latency_ms": 2_001},
        {"latency_ms": None},
        {"usage_estimate": 1_501},
        {"exact_role_visible_request_bytes_sha256": sha("other exact request")},
        {"response_sha256": sha("other response")},
        {"requested_ms": at(1) + 2 * SECOND_MS},
        {"triplet": Triplet(up_pct=61, flat_pct=20, down_pct=19)},
    ):
        changed = list(records)
        changed[3] = record(1, CANDIDATE, FORECAST, LEANS_UP, **changes)
        other = evaluate(changed, holdout)
        assert other.records_sha256 != base.records_sha256
        assert other.sha256() != base.sha256()
        assert other.holdout_sha256 == base.holdout_sha256
    for shared in (
        {"pack_sha256": sha("other pack")},
        {"calibration_snapshot_ref": sha("other calibration")},
        {"routing_snapshot_ref": sha("other routing")},
        {"climatology": ClassCounts(up=2, flat=1, down=1)},
    ):
        changed = records[:2] + both(1, **shared) + records[4:]
        other = evaluate(changed, holdout)
        assert other.records_sha256 != base.records_sha256
        assert other.holdout_sha256 == base.holdout_sha256
    later = [holdout[0], label(1, UP, lag_ms=1), holdout[2]]
    assert evaluate(records, later).holdout_sha256 != base.holdout_sha256
    for row in (label(1, DOWN), label(1, status=LabelStatus.VOID)):
        assert holdout[1] != row
        rows = [holdout[0], row, holdout[2]]
        assert evaluate(records, rows).holdout_sha256 != base.holdout_sha256
    whole = canonical_bytes(base.model_dump(mode="python"))
    assert base.sha256() == hashlib.sha256(whole).hexdigest()


def test_every_hash_is_the_canonical_hash_of_every_field() -> None:
    """Recomputed here from every field of every input, in the module's documented order, and
    from every field of the report (its criteria and flags included)."""
    records, holdout = mixed(3)
    records[3] = record(1, CANDIDATE, ABSTAIN)
    attempts = [attempt(item) for item in records][::-1]
    report = evaluate(records[::-1], holdout[::-1], attempts=attempts)
    rank = {BASE_CARD: 0, CAND_CARD: 1}
    ordered = sorted(records, key=lambda item: (item.episode_id, rank[item.role_card_sha256]))
    assert report.records_sha256 == canonical_sha256(
        tuple(item.model_dump(mode="python") for item in ordered)
    )
    journal = sorted(
        attempts, key=lambda item: (item.role_card_sha256, item.episode_id, item.request_id)
    )
    assert report.attempts_sha256 == canonical_sha256(
        tuple(item.model_dump(mode="python") for item in journal)
    )
    rows = sorted(holdout, key=lambda item: item.label_id)
    assert report.holdout_sha256 == canonical_sha256(
        tuple(item.model_dump(mode="python") for item in rows)
    )
    whole = canonical_bytes(report.model_dump(mode="python"))
    assert report.canonical() == whole
    assert report.sha256() == hashlib.sha256(whole).hexdigest()
    target = criteria()
    assert target.canonical() == canonical_bytes(target.model_dump(mode="python"))
    assert report.criteria_sha256 == hashlib.sha256(target.canonical()).hexdigest()
    dumped = report.model_dump(mode="python")
    assert dumped["criteria"] == target.model_dump(mode="python")
    assert dumped["flags"] == (
        "TIMING_UNQUALIFIED",
        "CLI_MAJOR_UNQUALIFIED",
        "REGISTRATION_UNQUALIFIED",
        "CASE_SET_UNQUALIFIED",
    )


def test_latency_and_usage_count_only_the_runs_that_have_them() -> None:
    records = pair(0, THIRDS, LEANS_UP) + pair(1, THIRDS, LEANS_UP)
    records[0] = record(0, BASELINE, FORECAST, THIRDS, latency_ms=None, usage_estimate=None)
    records[2] = record(1, BASELINE, FORECAST, THIRDS, usage_estimate=None, latency_ms=3_000)
    report = evaluate(records, [label(0), label(1)])
    side = report.baseline
    assert (side.runs, side.latency_n, side.latency_ms_total) == (2, 1, 3_000)
    assert (side.usage_n, side.usage_estimate_total) == (0, 0)
    side = report.candidate
    assert (side.latency_n, side.latency_ms_total) == (2, 4_000)
    assert (side.usage_n, side.usage_estimate_total) == (2, 3_000)


def ranked(item: PairOutcome) -> tuple[int, int]:
    """The order of a pair: its baseline outcome, then its candidate outcome."""
    order = list(RunOutcome)
    return order.index(item.baseline), order.index(item.candidate)


def three_cases(target: PairedCriteria | None = None) -> PairedReport:
    """Case 0 both answer, case 1 the baseline is UNAVAILABLE, case 2 the candidate ABSTAINs:
    each side three RESOLVED rows, two answered by both (the pairs), a Brier and a log-loss test."""
    records = pair(0, THIRDS, HALF_UP) + pair(1, UNAVAILABLE, HALF_UP) + pair(2, THIRDS, ABSTAIN)
    return evaluate(records, [label(0, UP), label(1, DOWN), label(2, FLAT)], target=target)


def test_a_side_report_refuses_counts_that_do_not_fit_together() -> None:
    side = dict(three_cases().baseline)
    assert (side["runs"], side["forecast"], side["unavailable"]) == (3, 2, 1)
    with pytest.raises(ValidationError, match="exactly one outcome"):
        SideReport(**{**side, "forecast": side["forecast"] + 1})
    with pytest.raises(ValidationError, match="exactly one outcome"):
        SideReport(**{**side, "unavailable": 0})
    for name in ("asked_after_label", "latency_n", "usage_n"):
        assert getattr(SideReport(**{**side, name: 3}), name) == 3
        with pytest.raises(ValidationError, match="at most runs"):
            SideReport(**{**side, name: 4})
    with pytest.raises(ValidationError, match="greater than or equal to 1"):
        PairOutcome(baseline=FORECAST, candidate=FORECAST, n=0)


def test_the_report_refuses_parts_that_do_not_fit_together() -> None:
    report = three_cases()
    fields = dict(report)
    target = report.criteria
    assert target == criteria()
    for changes in (
        {"criteria_sha256": sha("other criteria")},
        {"criteria": criteria(cli_major=3)},
        {"evidence": REPLAY},
        {"flags": ()},
        {"flags": tuple(ReportFlag)},
        {"flags": report.flags[::-1]},
    ):
        with pytest.raises(ValidationError, match="names its criteria, their evidence and their"):
            PairedReport(**{**fields, **changes})
    with pytest.raises(ValidationError, match="its criteria are bound and its window closed"):
        PairedReport(**{**fields, "as_of_ms": target.closed_ms - 1})
    for baseline, candidate in (
        (report.baseline, report.candidate.model_copy(update={"role_card_sha256": BASE_CARD})),
        (report.baseline.model_copy(update={"role_card_sha256": CAND_CARD}), report.candidate),
        (report.candidate, report.baseline),
    ):
        with pytest.raises(ValidationError, match="the two registered cards"):
            PairedReport(**{**fields, "baseline": baseline, "candidate": candidate})
    with pytest.raises(ValidationError, match="one run, and one label count"):
        PairedReport(**{**fields, "cases": 4})
    with pytest.raises(ValidationError, match="one run, and one label count"):
        PairedReport(
            **{**fields, "labels": LabelCounts(resolved=2, void=0, excluded_late=0, unlabelled=0)}
        )
    with pytest.raises(ValidationError, match="strictly increasing"):
        PairedReport(**{**fields, "pairs": report.pairs[::-1]})
    with pytest.raises(ValidationError, match="strictly increasing"):
        PairedReport(**{**fields, "pairs": (*report.pairs, report.pairs[-1])})
    swapped = tuple(
        PairOutcome(baseline=item.candidate, candidate=item.baseline, n=item.n)
        for item in report.pairs
    )
    with pytest.raises(ValidationError, match="hold the outcomes"):
        PairedReport(**{**fields, "pairs": tuple(sorted(swapped, key=ranked))})
    for name in ("baseline", "candidate"):
        asked = getattr(report, name).model_copy(update={"asked_after_label": 1})
        with pytest.raises(ValidationError, match="forward shadow runs"):
            PairedReport(**{**fields, name: asked})
        replay = dict(three_cases(criteria(evidence=REPLAY)))
        assert getattr(PairedReport(**{**replay, name: asked}), name) == asked
    assert PairedReport(**fields) == report


def test_a_case_has_a_label_exactly_when_its_role_states_probabilities() -> None:
    """A FORECASTER report cannot declare its cases unlabelled (and so drop their scores); an
    advisor report cannot declare one labelled."""
    report = three_cases()
    fields = dict(report)
    for labels in (
        LabelCounts(resolved=0, void=0, excluded_late=0, unlabelled=3),
        LabelCounts(resolved=2, void=0, excluded_late=0, unlabelled=1),
    ):
        with pytest.raises(ValidationError, match="a label exactly when its role states"):
            PairedReport(**{**fields, "labels": labels, "scores": INSUFFICIENT_DATA})
    records = pair(0, ADVICE, ABSTAIN, role=Role.BULL) + pair(1, NO_TRADE, ADVICE, role=Role.BULL)
    advisor = evaluate(records, target=criteria(role=Role.BULL))
    assert advisor.labels == LabelCounts(resolved=0, void=0, excluded_late=0, unlabelled=2)
    for labels in (
        LabelCounts(resolved=0, void=1, excluded_late=0, unlabelled=1),
        LabelCounts(resolved=0, void=0, excluded_late=2, unlabelled=0),
    ):
        with pytest.raises(ValidationError, match="a label exactly when its role states"):
            PairedReport(**{**dict(advisor), "labels": labels})
    assert PairedReport(**dict(advisor)) == advisor


def test_the_report_refuses_scores_that_are_not_those_of_its_cases() -> None:
    report = three_cases()
    fields = dict(report)
    scores = scored(report)
    with pytest.raises(ValidationError, match="a RESOLVED case has scores"):
        PairedReport(**{**fields, "scores": INSUFFICIENT_DATA})
    with pytest.raises(ValidationError, match="scored over the RESOLVED cases, at as_of_ms"):
        PairedReport(
            **{**fields, "labels": LabelCounts(resolved=2, void=1, excluded_late=0, unlabelled=0)}
        )
    with pytest.raises(ValidationError, match="scored over the RESOLVED cases, at as_of_ms"):
        PairedReport(**{**fields, "as_of_ms": AS_OF + 1})
    # Three candidate rows with one FAILED: the comparison fits, but the candidate never failed.
    failing = scores.candidate.model_copy(update={"n_forecast": 1, "n_failed": 1})
    comparison = ForecastComparison(**{**dict(scores), "candidate": failing})
    with pytest.raises(ValidationError, match="a FAILED row is a failed run of its side"):
        PairedReport(**{**fields, "scores": comparison})
    assert report.baseline.unavailable == scored(report).baseline.n_failed == 1


def test_the_report_refuses_scores_of_another_cell_or_cadence_than_its_criteria() -> None:
    """Both sides are scored in the cell of the criteria (provider, model, CLI major, role,
    target version, horizon), at their cadence and the default half-life."""
    report = three_cases()
    fields = dict(report)
    scores = scored(report)
    cell = scores.baseline.cell
    assert cell == ScoreCell(
        provider=PROVIDER, model_id=MODEL, cli_major=2, role=Role.FORECASTER, horizon_s=HOUR_S
    )
    assert (scores.baseline.cadence_s, scores.baseline.half_life_days) == (
        HOUR_S,
        DEFAULT_HALF_LIFE_DAYS,
    )
    for update in (
        {"cell": cell.model_copy(update={"provider": ProviderId.CODEX_CLI})},
        {"cell": cell.model_copy(update={"model_id": "claude-opus-4-5"})},
        {"cell": cell.model_copy(update={"cli_major": 9})},
        {"cell": cell.model_copy(update={"role": Role.SCREENER})},
        {"cell": cell.model_copy(update={"target_version": TARGET_VERSION + 1})},
        {"cell": cell.model_copy(update={"horizon_s": 900})},
        {"cadence_s": 900},
        {"half_life_days": DEFAULT_HALF_LIFE_DAYS + 1},
    ):
        other = ForecastComparison(
            **{
                **dict(scores),
                "baseline": scores.baseline.model_copy(update=update),
                "candidate": scores.candidate.model_copy(update=update),
            }
        )
        with pytest.raises(ValidationError, match="in the cell and at the cadence of the criteria"):
            PairedReport(**{**fields, "scores": other})


def test_the_comparison_refuses_parts_that_do_not_fit_together() -> None:
    scores = scored(three_cases())
    parts = dict(scores)
    assert (scores.pairs, scores.brier is not None, scores.log_loss is not None) == (2, True, True)
    for name in ("baseline", "candidate"):
        side = getattr(scores, name)
        for update in ({"n_void": 1}, {"n_late": 1}):
            with pytest.raises(ValidationError, match="over its runs on the RESOLVED cases"):
                ForecastComparison(**{**parts, name: side.model_copy(update=update)})
        with pytest.raises(ValidationError, match="the same RESOLVED cases, one run each"):
            ForecastComparison(
                **{**parts, name: side.model_copy(update={"n_forecast": side.n_forecast + 1})}
            )
        for update in (
            {"cell": side.cell.model_copy(update={"cli_major": 3})},
            {"as_of_ms": side.as_of_ms + 1},
            {"cadence_s": 900},
            {"half_life_days": side.half_life_days + 1},
        ):
            with pytest.raises(ValidationError, match="scored alike"):
                ForecastComparison(**{**parts, name: side.model_copy(update=update)})
    empty = {"n_forecast": 0, "n_abstain": 0, "n_failed": 0}
    with pytest.raises(ValidationError, match="the same RESOLVED cases, one run each"):
        ForecastComparison(
            **{
                **parts,
                "pairs": 0,
                "baseline": scores.baseline.model_copy(update=empty),
                "candidate": scores.candidate.model_copy(update=empty),
                "brier": None,
                "log_loss": None,
            }
        )
    # The baseline answered 2 of the 3 cases and the candidate 3: both answered exactly 2.
    for pairs in (1, 3):
        with pytest.raises(ValidationError, match="the cases both sides answered"):
            ForecastComparison(**{**parts, "pairs": pairs, "brier": None, "log_loss": None})
    # With the candidate answering 2 of the 3 too, 1 or 2 cases may have been answered by both.
    two: dict[str, Any] = {
        "candidate": scores.candidate.model_copy(update={"n_forecast": 1, "n_failed": 1}),
        "brier": None,
        "log_loss": None,
    }
    for pairs in (1, 2):
        assert ForecastComparison(**{**parts, **two, "pairs": pairs}).pairs == pairs
    with pytest.raises(ValidationError, match="the cases both sides answered"):
        ForecastComparison(**{**parts, **two, "pairs": 0})
    # The baseline answering all 3 and the candidate 2: never more pairs than the candidate's 2.
    all_three = scores.baseline.model_copy(update={"n_forecast": 3, "n_failed": 0})
    swapped = {**two, "baseline": all_three}
    assert ForecastComparison(**{**parts, **swapped, "pairs": 2}).pairs == 2
    with pytest.raises(ValidationError, match="the cases both sides answered"):
        ForecastComparison(**{**parts, **swapped, "pairs": 3})
    for name in ("brier", "log_loss"):
        test = getattr(scores, name)
        with pytest.raises(ValidationError, match="paired tests pair the cases both sides"):
            ForecastComparison(**{**parts, name: test.model_copy(update={"n": 3})})
    with pytest.raises(ValidationError, match="greater than or equal to 2"):
        PairedLoss(n=1, mean_diff=Decimal(0), stat=Decimal(0))
    assert ForecastComparison(**parts) == scores


# --- what may enter -----------------------------------------------------------------------------

MODULE: Final = Path(trader_domain.__file__).resolve().parent / "brain_paired_eval.py"
CLAIM_WORDS: Final = (
    "pnl", "profit", "equity", "balance", "significan", "promot", "winner", "better", "pass",
    "threshold", "alpha", "clock", "now",
)  # fmt: skip
REPORT_MODELS: Final = (
    PairedReport,
    PairedCriteria,
    TimeWindow,
    SideReport,
    PairOutcome,
    LabelCounts,
    PairedLoss,
    ForecastComparison,
)


def test_the_kernel_is_pure_reuses_brain_scoring_and_claims_nothing() -> None:
    """No clock, no randomness, no I/O, no float, no score of its own (brain_scoring's), and no
    report field that reads as a verdict, a threshold or money: diagnostics only."""
    tree = ast.parse(MODULE.read_text(encoding="utf-8"))
    imported: set[str] = set()
    called: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            called.add(node.func.id)
        assert not (isinstance(node, ast.Constant) and isinstance(node.value, float))
        assert not (isinstance(node, ast.Name) and node.id == "float")
    assert imported == {
        "hashlib",
        "collections",
        "collections.abc",
        "dataclasses",
        "decimal",
        "enum",
        "fractions",
        "types",
        "typing",
        "pydantic",
        "trader_domain.brain_catalog",
        "trader_domain.brain_ids",
        "trader_domain.brain_outputs",
        "trader_domain.brain_pack",
        "trader_domain.brain_scoring",
        "trader_domain.brain_targets",
        "trader_domain.brain_wire",
        "trader_domain.canonical_json",
    }
    assert {"cell_score", "brier3", "log_loss3", "diebold_mariano", "hac_lag"} <= called
    parameters = tuple(inspect.signature(evaluate_paired).parameters)
    assert parameters == (
        "criteria",
        "registered_sha256",
        "records",
        "attempts",
        "holdout",
        "as_of_ms",
    )
    names = {name for model in REPORT_MODELS for name in model.model_fields} | set(parameters)
    assert not any(word in name.lower() for name in names for word in CLAIM_WORDS)
    assert set(PairedReport.model_fields) == {
        "schema_id",
        "criteria",
        "criteria_sha256",
        "evidence",
        "flags",
        "as_of_ms",
        "records_sha256",
        "attempts_sha256",
        "holdout_sha256",
        "cases",
        "baseline",
        "candidate",
        "pairs",
        "labels",
        "scores",
    }


def test_the_record_holds_every_field_of_the_contract() -> None:
    """The record fields of the paired prompt-evaluation contract (revision 2); ``as_of``,
    ``latency`` and ``label_available_after`` carry their unit."""
    contract = (
        "episode_id", "as_of", "provider_id", "provider_family", "model_id",
        "pinned_cli_version", "role", "charter_sha256", "role_card_sha256", "pack_sha256",
        "exact_role_visible_request_bytes_sha256", "project_context_sha256",
        "calibration_snapshot_ref", "routing_snapshot_ref", "request_id", "response_sha256",
        "validator_outcome", "grounding_outcome", "latency", "usage_estimate",
        "label_available_after", "later_label_ref", "score_ref",
    )  # fmt: skip
    units = {"as_of": "as_of_ms", "latency": "latency_ms"}
    units["label_available_after"] = "label_available_after_ms"
    fields = set(PairedRecord.model_fields)
    assert {units.get(name, name) for name in contract} <= fields
    assert fields - {units.get(name, name) for name in contract} == {
        "symbol",
        "horizon_s",
        "non_card_request_bytes_sha256",
        "climatology",
        "requested_ms",
        "outcome",
        "triplet",
    }
    assert set(HoldoutLabel.model_fields) == {"label_id", "status", "outcome", "resolved_ms"}
