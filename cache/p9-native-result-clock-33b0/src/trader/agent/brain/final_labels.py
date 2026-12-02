"""Pure FINAL event subjects and matched score rows from the original journal prefix."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING

from trader.agent.brain.labels import LabelRefusedError
from trader.agent.brain.pool import original_call_plan
from trader.agent.brain.scores import _major
from trader_domain.brain_baseline_state import DirectionTargetPayloadV1
from trader_domain.brain_calibration import CalibrationRow, CellCalibration, calibrate_cell
from trader_domain.brain_catalog import Role
from trader_domain.brain_final_label_state import (
    FinalBarrierTargetV1,
    FinalLabelPolicyV1,
    FinalLabelTargetV1,
)
from trader_domain.brain_ids import final_label_id_of, request_id_of
from trader_domain.brain_outputs import (
    DecisionAction,
    DecisionV1,
    DecisionV2,
    EntryKind,
    Parsed,
    PlanSide,
    parse_recorded_output,
    structured_view,
)
from trader_domain.brain_records import (
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecordV3,
    CandidateRecord,
    CheckStatus,
    CycleStartedRecordV3,
    DecisionRecord,
    DecisionRecordV2,
    DecisionRecordV3,
    EpisodeOpenedRecord,
    JournalEntry,
    LabelKind,
    OutcomeLabelRecordV3,
    PoolRecord,
    PredictionRecord,
)
from trader_domain.brain_scoring import (
    CellScore,
    ScoreCell,
    ScoredForecast,
    ScoreKind,
    brier3,
    cell_score,
    probs_of_counts,
    probs_of_percents,
)
from trader_domain.brain_targets import (
    CLIMATOLOGY_HORIZONS_S,
    DEFAULT_LABEL_POLICY,
    TARGET_VERSION,
    DirectionTarget,
    LabelPolicy,
    reference_open_ms,
)
from trader_domain.brain_wire import CallOutcome, CallPurpose
from trader_domain.canonical_json import canonical_sha256

if TYPE_CHECKING:
    from trader.agent.brain.labels import PackLoader
    from trader_domain.brain_pack import EvidencePack, SymbolFacts
    from trader_domain.contract_family import ContractFamily


_HOUR = CLIMATOLOGY_HORIZONS_S[0]


@dataclass(frozen=True, slots=True, repr=False)
class FinalLabelSubject:
    decision: DecisionRecordV3
    decision_record_hash: str
    call: AiCallRecordV3
    final_call_record_hash: str
    opening: EpisodeOpenedRecord
    start: CycleStartedRecordV3
    pack: EvidencePack
    answer: DecisionV1 | DecisionV2
    facts: SymbolFacts


@dataclass(frozen=True, slots=True)
class FinalUnavailable:
    decision_id: str
    reason: str


@dataclass(frozen=True, slots=True)
class FinalSubjects:
    subjects: tuple[FinalLabelSubject, ...]
    unavailable: tuple[FinalUnavailable, ...]


def final_subjects(  # noqa: C901, PLR0912, PLR0915 -- One physical original-request/dispatch/receipt/decision join.
    entries: tuple[JournalEntry, ...], load_pack: PackLoader
) -> FinalSubjects:
    """Original physical joins only; a refused/legacy/missing answer grants no forecast."""
    by_hash = {
        entry.record_hash: (position, entry.record) for position, entry in enumerate(entries)
    }
    subjects: list[FinalLabelSubject] = []
    missing: list[FinalUnavailable] = []
    decisions: dict[str, DecisionRecordV3] = {}
    for position, entry in enumerate(entries):
        decision = entry.record
        if isinstance(decision, (DecisionRecord, DecisionRecordV2)):
            missing.append(
                FinalUnavailable(decision.decision_id, "FINAL_EXCHANGE_TIMING_UNAVAILABLE")
            )
            continue
        if not isinstance(decision, DecisionRecordV3):
            continue
        previous = decisions.setdefault(decision.decision_id, decision)
        if previous != decision:
            raise LabelRefusedError("FINAL_DECISION_AMBIGUOUS")
        if any(row.decision.decision_id == decision.decision_id for row in subjects):
            continue
        if decision.final_call_record_hash is None or decision.outcome.final is None:
            missing.append(
                FinalUnavailable(decision.decision_id, "FINAL_PARSED_ANSWER_UNAVAILABLE")
            )
            continue
        try:
            opened_pos, opened = by_hash[decision.episode_opened_record_hash]
            call_pos, call = by_hash[decision.final_call_record_hash]
            if isinstance(call, AiCallRecordV4):
                missing.append(FinalUnavailable(decision.decision_id, "FINAL_CORE_REFUSAL"))
                continue
            if not isinstance(opened, EpisodeOpenedRecord) or not isinstance(call, AiCallRecordV3):
                raise TypeError("original FINAL opening/call missing")  # noqa: TRY301 -- Retain original binding failure through the typed label boundary.
            start_pos, start = by_hash[opened.started_record_hash]
            candidate_pos, candidate = by_hash[opened.candidate_record_hash]
            dispatch_pos, dispatch = by_hash[call.dispatch_record_hash]
            if not isinstance(dispatch, AiDispatchRecordV3):
                raise TypeError("original FINAL dispatch missing")  # noqa: TRY301 -- Same original native dispatch binding.
            if isinstance(candidate, CandidateRecord):
                original_pools = [
                    (index, row.record)
                    for index, row in enumerate(entries[:candidate_pos])
                    if isinstance(row.record, PoolRecord)
                    and (
                        row.record.cycle_id,
                        row.record.pool.symbol,
                        row.record.pool.horizon_s,
                        row.record.pool.pack_ref,
                        row.record.pool_sha256,
                    )
                    == (
                        candidate.cycle_id,
                        candidate.symbol,
                        candidate.horizon_s,
                        candidate.pack_ref,
                        candidate.pool_sha256,
                    )
                ]
                if len(original_pools) != 1 or original_pools[0][0] <= start_pos:
                    raise ValueError("original FINAL candidate pool differs")  # noqa: TRY301 -- Same immutable original source join.
            plan_pos, _ = by_hash[dispatch.planned_record_hash]
            entry_index = {row.record_hash: row for row in entries}
            plan = original_call_plan(
                call,
                entry_index[call.dispatch_record_hash],
                entry_index[dispatch.planned_record_hash],
            )
            if (
                not isinstance(start, CycleStartedRecordV3)
                or not isinstance(candidate, CandidateRecord)
                or not start_pos
                < candidate_pos
                < opened_pos
                < plan_pos
                < dispatch_pos
                < call_pos
                < position
                or (
                    decision.cycle_id,
                    decision.episode_id,
                    decision.outcome.symbol,
                    decision.outcome.pack_ref,
                )
                != (opened.cycle_id, opened.episode_id, opened.symbol, opened.pack_ref)
                or (candidate.cycle_id, candidate.episode_id, candidate.symbol, candidate.pack_ref)
                != (opened.cycle_id, opened.episode_id, opened.symbol, opened.pack_ref)
                or (start.cycle_id, start.pack_sha256, start.pack_ref)
                != (opened.cycle_id, opened.pack_sha256, opened.pack_ref)
                or plan.episode_opened_record_hash != decision.episode_opened_record_hash
                or plan.started_record_hash != opened.started_record_hash
                or plan.original_deadline.deadline_exch_ms > opened.deadline.deadline_exch_ms
                or plan.original_deadline.deadline_utc_ns > opened.deadline.deadline_utc_ns
                or (
                    call.cycle_id,
                    call.episode_id,
                    call.symbol,
                    call.role,
                    call.purpose,
                    call.check,
                )
                != (
                    decision.cycle_id,
                    decision.episode_id,
                    opened.symbol,
                    Role.FINAL,
                    CallPurpose.DECISION,
                    CheckStatus.PARSED,
                )
                or call.result.outcome is not CallOutcome.OK
                or call.pack_sha256 != opened.pack_sha256
                or call.result.output_json is None
            ):
                raise ValueError("original FINAL scope differs")  # noqa: TRY301 -- One typed original subject refusal, never a fallback target.
            answer = parse_recorded_output(
                call.result.output_json, call.output_schema_id, mode=plan.schema_mode
            )
            vote = decision.outcome.final
            if (
                not isinstance(answer, Parsed)
                or not isinstance(answer.answer, (DecisionV1, DecisionV2))
                or (vote.provider, vote.account_id, vote.request_id, vote.structured_sha256)
                != (
                    call.result.provider_id,
                    call.result.account_id,
                    request_id_of(
                        decision.episode_id,
                        Role.FINAL,
                        call.result.provider_id,
                        0,
                        round_no=call.round_no,
                    ),
                    canonical_sha256(structured_view(answer.answer)),
                )
                or (answer.answer.pack_hash, answer.answer.symbol)
                != (opened.pack_ref, opened.symbol)
            ):
                raise ValueError("original FINAL vote differs")  # noqa: TRY301 -- One typed original subject refusal, never a fallback target.
            pack = load_pack(opened.pack_sha256)
            if pack is None or (pack.content_sha256(), pack.pack_ref) != (
                opened.pack_sha256,
                opened.pack_ref,
            ):
                raise ValueError("original FINAL pack missing")  # noqa: TRY301 -- One typed original subject refusal, never a fallback target.
            facts = pack.facts_of(opened.symbol)
            if facts is None:
                raise ValueError("original FINAL symbol missing")  # noqa: TRY301 -- One typed original subject refusal, never a fallback target.
            received, published = call.received.exchange_ms, decision.published.exchange_ms
            if received is None or published is None:
                missing.append(
                    FinalUnavailable(decision.decision_id, "FINAL_EXCHANGE_TIMING_UNAVAILABLE")
                )
                continue
            if (
                not received <= published
                or received > plan.original_deadline.deadline_exch_ms
                or call.result.received_utc_ns > call.deadline_utc_ns
            ):
                raise ValueError("original FINAL timing differs")  # noqa: TRY301 -- One typed original subject refusal, never a fallback target.
            subjects.append(
                FinalLabelSubject(
                    decision,
                    entry.record_hash,
                    call,
                    decision.final_call_record_hash,
                    opened,
                    start,
                    pack,
                    answer.answer,
                    facts,
                )
            )
        except (KeyError, ValueError, TypeError) as error:
            raise LabelRefusedError("FINAL_ORIGINAL_BINDING_REFUSED") from error
    return FinalSubjects(tuple(subjects), tuple(missing))


def final_targets(
    subject: FinalLabelSubject,
    *,
    policy: LabelPolicy = DEFAULT_LABEL_POLICY,
) -> tuple[tuple[FinalLabelTargetV1, ...], tuple[FinalUnavailable, ...]]:
    """Declare events from actual structured fields; missing plan facts never become truth."""
    received, published = subject.call.received.exchange_ms, subject.decision.published.exchange_ms
    if received is None or published is None:
        raise LabelRefusedError("FINAL_EXCHANGE_TIMING_UNAVAILABLE")
    targets: list[FinalLabelTargetV1] = []
    missing: list[FinalUnavailable] = []
    stats = subject.facts.stats
    if stats is not None:
        for horizon in CLIMATOLOGY_HORIZONS_S:
            target = DirectionTarget(
                subject.pack.as_of_exch_ms,
                received,
                published,
                horizon,
                stats.theta_1h if horizon == _HOUR else stats.theta_4h,
            )
            targets.append(
                FinalLabelTargetV1(
                    label_kind="DIRECTION",
                    policy=FinalLabelPolicyV1.of(policy),
                    direction=DirectionTargetPayloadV1.of(target),
                    barrier=None,
                )
            )
    else:
        missing.append(
            FinalUnavailable(subject.decision.decision_id, "FINAL_FROZEN_TARGET_UNAVAILABLE")
        )
    answer = subject.answer
    if answer.action is DecisionAction.NO_TRADE:
        missing.append(
            FinalUnavailable(subject.decision.decision_id, "FINAL_HYPOTHETICAL_PLAN_UNAVAILABLE")
        )
    elif answer.triggers:
        missing.append(
            FinalUnavailable(subject.decision.decision_id, "FINAL_ACTIVATION_FACTS_UNAVAILABLE")
        )
    elif reference_open_ms(received) > subject.pack.as_of_exch_ms + answer.valid_for_min * 60000:
        missing.append(
            FinalUnavailable(subject.decision.decision_id, "FINAL_PLAN_EXPIRED_BEFORE_RECEIPT")
        )
    else:
        plan = FinalBarrierTargetV1(
            side=PlanSide.LONG if answer.action is DecisionAction.ENTER_LONG else PlanSide.SHORT,
            entry_kind=answer.entry.order_kind,
            entry=Decimal(answer.entry.price),
            stop=Decimal(answer.stop.price),
            take_profit=Decimal(answer.take_profits[0].price),
            max_hold_s=answer.horizon.max_hold_min * 60,
            fill_window_s=answer.entry.ttl_min * 60
            if answer.entry.order_kind is EntryKind.LIMIT
            else 0,
            as_of_ms=subject.pack.as_of_exch_ms,
            receipt_ms=received,
            recorded_ms=published,
            entry_low=Decimal(answer.entry.price_low),
            entry_high=Decimal(answer.entry.price_high),
        )
        targets.append(
            FinalLabelTargetV1(
                label_kind="BARRIER",
                policy=FinalLabelPolicyV1.of(policy),
                direction=None,
                barrier=plan,
            )
        )
    return tuple(targets), tuple(missing)


@dataclass(frozen=True, slots=True)
class FinalScoredJoin:
    """Structured source references only; no raw model answer or provider text."""

    decision_id: str
    cycle_id: str
    decision_record_hash: str
    final_call_record_hash: str
    episode_opened_record_hash: str
    pack_ref: str
    account_id: str
    family: ContractFamily
    cadence_s: int | None
    label: OutcomeLabelRecordV3
    cell: ScoreCell
    observation: ScoredForecast


def final_scored_join(
    entries: tuple[JournalEntry, ...], load_pack: PackLoader, *, as_of_ms: int
) -> tuple[FinalScoredJoin, ...]:
    subjects = {
        row.decision_record_hash: row for row in final_subjects(entries, load_pack).subjects
    }
    rows: list[FinalScoredJoin] = []
    labels: dict[str, OutcomeLabelRecordV3] = {}
    for position, entry in enumerate(entries):
        label = entry.record
        if (
            not isinstance(label, OutcomeLabelRecordV3)
            or label.label_kind is not LabelKind.DIRECTION
        ):
            continue
        original = labels.setdefault(label.label_id, label)
        if original.model_copy(update={"at_utc_ns": label.at_utc_ns}) != label:
            raise LabelRefusedError("FINAL_LABEL_CONFLICT_REFUSED")
        if any(row.label.label_id == label.label_id for row in rows):
            continue
        known = label.available.exchange_ms
        if known is None or known > as_of_ms:
            continue
        subject = subjects.get(label.decision_record_hash)
        if subject is None or subject.decision_record_hash not in {
            row.record_hash for row in entries[:position]
        }:
            raise LabelRefusedError("FINAL_SCORE_ORIGINAL_DECISION_UNAVAILABLE")
        targets, _ = final_targets(subject, policy=label.target.policy.to_policy())
        if (
            label.target not in targets
            or label.final_call_record_hash != subject.final_call_record_hash
            or label.pack_sha256 != subject.pack.content_sha256()
        ):
            raise LabelRefusedError("FINAL_SCORE_LABEL_BINDING_REFUSED")
        stats, direction = subject.facts.stats, label.direction
        if stats is None or direction is None:
            raise LabelRefusedError("FINAL_FROZEN_TARGET_UNAVAILABLE")
        triplet = subject.answer.h1 if label.horizon_s == _HOUR else subject.answer.h4
        probs = probs_of_percents(triplet.up_pct, triplet.flat_pct, triplet.down_pct)
        cell = ScoreCell(
            provider=subject.call.result.provider_id,
            model_id=subject.call.result.model,
            cli_major=_major(subject.call.result.cli_version),
            role=Role.FINAL,
            target_version=TARGET_VERSION,
            horizon_s=label.horizon_s,
        )
        observation = ScoredForecast(
            subject.pack.as_of_exch_ms,
            subject.answer.symbol,
            ScoreKind.FORECAST,
            label.status,
            known,
            probs,
            probs_of_counts(stats.clim_1h if label.horizon_s == _HOUR else stats.clim_4h),
            direction.outcome,
            subject.answer.confidence_pct,
        )
        rows.append(
            FinalScoredJoin(
                subject.decision.decision_id,
                subject.decision.cycle_id,
                subject.decision_record_hash,
                subject.final_call_record_hash,
                subject.decision.episode_opened_record_hash,
                subject.pack.pack_ref,
                subject.call.result.account_id,
                subject.facts.family,
                subject.start.original_cycle_policy.cadence_s,
                label,
                cell,
                observation,
            )
        )
    return tuple(rows)


@dataclass(frozen=True, slots=True)
class FinalPoolPair:
    decision_id: str
    horizon_s: int
    label_record_hash: str
    pool_record_hash: str | None
    reason: str | None
    final_brier: Fraction | None
    pool_brier: Fraction | None


def paired_final_pool(
    entries: tuple[JournalEntry, ...], rows: tuple[FinalScoredJoin, ...]
) -> tuple[FinalPoolPair, ...]:
    """Compare only the same original direction event, never shifted retrospective truth."""
    pairs: list[FinalPoolPair] = []
    for joined in rows:
        subject, label = joined, joined.label
        opening_position = next(
            index
            for index, entry in enumerate(entries)
            if entry.record_hash == subject.episode_opened_record_hash
        )
        pools = [
            entry
            for entry in entries[:opening_position]
            if isinstance(entry.record, PoolRecord)
            and (
                entry.record.cycle_id,
                entry.record.pool.symbol,
                entry.record.pool.horizon_s,
                entry.record.pool.pack_ref,
            )
            == (
                subject.cycle_id,
                subject.observation.symbol,
                label.horizon_s,
                subject.pack_ref,
            )
        ]
        pool_entry = pools[0] if len(pools) == 1 else None
        reason = "UNPAIRED_POOL_UNAVAILABLE" if pool_entry is None else None
        pool = None if pool_entry is None else pool_entry.record
        if pool is not None and not isinstance(pool, PoolRecord):
            raise LabelRefusedError("FINAL_POOL_BINDING_REFUSED")
        if pool is not None:
            contributors = [
                row.record
                for row in entries
                if isinstance(row.record, PredictionRecord)
                and (row.record.cycle_id, row.record.symbol, row.record.pack_ref)
                == (subject.cycle_id, subject.observation.symbol, subject.pack_ref)
                and any(
                    row.record.provider is member.provider
                    and row.record.account_id in member.accounts
                    and row.record.model_id in member.models
                    for member in pool.pool.members
                    if member.weight > 0
                )
            ]
            for member in pool.pool.members:
                if member.weight <= 0:
                    continue
                actual = [row for row in contributors if row.provider is member.provider]
                if {row.account_id for row in actual} != set(member.accounts) or {
                    row.model_id for row in actual
                } != set(member.models):
                    reason = "UNPAIRED_POOL_SOURCE_UNAVAILABLE"
            if not contributors or any(
                reference_open_ms(row.receipt_exch_ms) != label.target.start_ms
                for row in contributors
            ):
                reason = "UNPAIRED_EVENT_REFERENCE"
        outcome = joined.observation.outcome
        if outcome is None:
            reason = "FINAL_LABEL_NOT_RESOLVED"
        final_loss, pool_loss = None, None
        if reason is None and outcome is not None and pool is not None:
            final_loss = brier3(joined.observation.effective_probs, outcome)
            pool_loss = brier3(
                (
                    Fraction(pool.pool.probs[0]),
                    Fraction(pool.pool.probs[1]),
                    Fraction(pool.pool.probs[2]),
                ),
                outcome,
            )
        label_hash = next(entry.record_hash for entry in entries if entry.record == label)
        pairs.append(
            FinalPoolPair(
                subject.decision_id,
                label.horizon_s,
                label_hash,
                None if pool_entry is None else pool_entry.record_hash,
                reason,
                final_loss,
                pool_loss,
            )
        )
    return tuple(pairs)


def final_target_id(subject: FinalLabelSubject, target: FinalLabelTargetV1) -> str:
    return final_label_id_of(
        subject.decision.decision_id, target.label_kind, target.horizon_s, TARGET_VERSION
    )


@dataclass(frozen=True, slots=True)
class FinalCalibrationBooks:
    scores: tuple[CellScore, ...]
    maps: tuple[CellCalibration, ...]
    unavailable: tuple[FinalUnavailable, ...]


def final_score_cells(
    entries: tuple[JournalEntry, ...],
    load_pack: PackLoader,
    *,
    as_of_ms: int,
    half_life_days: int,
    min_n_eff: int,
) -> FinalCalibrationBooks:
    """Existing score/calibration kernels on a proven homogeneous FINAL population.

    A missing cadence, mixed account or correlated multi-symbol candidate cycle
    remains explicit insufficient applicability. No new HAC/clustering estimate
    or weight update is invented here.
    """
    if not any(isinstance(entry.record, OutcomeLabelRecordV3) for entry in entries):
        return FinalCalibrationBooks((), (), ())
    groups: dict[ScoreCell, list[FinalScoredJoin]] = {}
    for row in final_scored_join(entries, load_pack, as_of_ms=as_of_ms):
        groups.setdefault(row.cell, []).append(row)
    scores: list[CellScore] = []
    maps: list[CellCalibration] = []
    missing: list[FinalUnavailable] = []
    for cell, rows in sorted(
        groups.items(),
        key=lambda item: (
            item[0].provider.value,
            item[0].model_id,
            item[0].cli_major,
            item[0].horizon_s,
        ),
    ):
        cadences = {row.cadence_s for row in rows}
        accounts = {row.account_id for row in rows}
        clusters = {(row.cycle_id, row.family) for row in rows}
        cadence = next(iter(cadences)) if len(cadences) == 1 else None
        if cadence is None or len(accounts) != 1 or len(clusters) != len(rows):
            missing.append(
                FinalUnavailable(
                    rows[-1].decision_id,
                    "FINAL_CALIBRATION_POPULATION_UNAVAILABLE",
                )
            )
            continue
        observed = tuple(row.observation for row in rows)
        score = cell_score(
            cell, observed, as_of_ms=as_of_ms, cadence_s=cadence, half_life_days=half_life_days
        )
        scored = [
            CalibrationRow(
                row.cycle_ms, row.symbol, row.resolved_ms, row.effective_probs, row.outcome
            )
            for row in observed
            if row.outcome is not None
        ]
        maps.append(
            calibrate_cell(
                cell, scored, n_eff=score.skill_all.n_eff, as_of_ms=as_of_ms, min_n_eff=min_n_eff
            )
        )
        scores.append(score)
    return FinalCalibrationBooks(tuple(scores), tuple(maps), tuple(missing))
