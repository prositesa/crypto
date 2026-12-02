"""Per-call review DATA from the existing journal and B3 joins, never learning authority.

The caller supplies one verified physical journal prefix. No journal, clock,
store, weight, gate or lesson is created here. Market pack identity excludes this
callee-specific overlay; the existing call plan retains its complete document.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.agent.brain.scores import ScoreRefusedError, _major, scored_join
from trader_domain.brain_pack import (
    INSUFFICIENT_DATA,
    MAX_CONFIDENT_MISSES,
    MAX_LAST_MISTAKES,
    MAX_PACK_BYTES,
    MIN_MISS_CONFIDENCE_PCT,
    SELF_REVIEW_MAX_BYTES,
    Calibration,
    ConfidentMiss,
    EvidencePack,
    FormatMistake,
    InvalidOutputs,
    LateAnswers,
    OmittedByBudgetV1,
    OutcomeClass,
    PerCallSelfReview,
    RepairOutcome,
    ScopedCalibrationV2,
    SelfReview,
    SelfReviewV2,
    section_ids_of,
)
from trader_domain.brain_records import (
    AiCallRecord,
    AiCallRecordV2,
    AiCallRecordV3,
    AiDispatchRecord,
    AiDispatchRecordV2,
    AiDispatchRecordV3,
    CheckStatus,
    JournalEntry,
    OutcomeLabelRecord,
    OutcomeLabelRecordV2,
    PredictionRecord,
    RecordKind,
    ScoreRecord,
)
from trader_domain.brain_scoring import ScoreCell, ScoreKind, confidence_review
from trader_domain.brain_targets import CLIMATOLOGY_HORIZONS_S, TARGET_VERSION, LabelStatus
from trader_domain.brain_wire import BrainReason, CallOutcome, CallPurpose
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from typing import Literal

    from trader.agent.brain.scores import ScoredRow
    from trader_domain.brain_catalog import ProviderId, Role

type _Call = AiCallRecord | AiCallRecordV2 | AiCallRecordV3
type _Calibration = tuple[ScopedCalibrationV2, ...] | Literal["INSUFFICIENT_DATA"]
type _Misses = tuple[ConfidentMiss, ...] | Literal["INSUFFICIENT_DATA"]

_WEEK_NS = 7 * 24 * 60 * 60 * NS_PER_S
_TEXT_FREE_COMPLETION_VERSION = 4
_CLASSES = (OutcomeClass.UP, OutcomeClass.FLAT, OutcomeClass.DOWN)
_MISSING_SCORE_INPUTS = frozenset(
    {
        "SCORE_ORIGINAL_PACK_UNAVAILABLE",
        "SCORE_CLIMATOLOGY_UNAVAILABLE",
        "SCORE_PREDICTION_UNAVAILABLE",
        "SCORE_CALL_UNAVAILABLE",
        "SCORE_CLI_MAJOR_UNAVAILABLE",
    }
)
_SECTIONS = (
    "invalid_outputs",
    "late_answers",
    "calibration",
    "confident_misses",
    "lessons",
)


@dataclass(frozen=True, slots=True)
class SelfReviewOverlay:
    """Selected per-call DATA; a whole-pack omission is sent outside the pack."""

    review: PerCallSelfReview | None
    omission: OmittedByBudgetV1 | None


class SelfReviewRefusedError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _subject(call: _Call, provider: ProviderId, account: str, role: Role) -> bool:
    return call.purpose is CallPurpose.DECISION and (
        call.result.provider_id,
        call.result.account_id,
        call.role,
    ) == (provider, account, role)


def _repair_key(call: _Call) -> tuple[object, ...]:
    return (
        call.result.provider_id,
        call.result.account_id,
        call.result.model,
        call.role,
        call.cycle_id,
        call.episode_id,
        call.round_no,
        call.output_schema_id,
        call.pack_sha256,
        call.deadline_utc_ns,
    )


def _repair_of(call: _Call, calls: Sequence[_Call]) -> RepairOutcome:
    if call.attempt == 0:
        repairs = [
            row for row in calls if row.attempt == 1 and _repair_key(row) == _repair_key(call)
        ]
        if len(repairs) > 1:
            raise SelfReviewRefusedError("SELF_REVIEW_REPAIR_AMBIGUOUS")
        if repairs:
            repair = repairs[0]
            return (
                RepairOutcome.REPAIRED
                if repair.result.outcome is CallOutcome.OK and repair.check is CheckStatus.PARSED
                else RepairOutcome.FAILED
            )
    return RepairOutcome.NOT_ATTEMPTED


def _invalid(call: _Call) -> bool:
    return (call.check_reason or call.result.reason) is BrainReason.INVALID_OUTPUT


def _history(
    entries: Sequence[JournalEntry],
    provider: ProviderId,
    account: str,
    role: Role,
) -> tuple[_Call, ...]:
    for entry in entries:
        record = entry.record
        if record.kind is RecordKind.AI_CALL and record.v == _TEXT_FREE_COMPLETION_VERSION:
            # This carrier has not admitted that closed codec yet. A later
            # union must port its text-free projection, never silently omit it.
            debit = getattr(record, "dispatch", None)
            if isinstance(debit, (AiDispatchRecord, AiDispatchRecordV2, AiDispatchRecordV3)) and (
                debit.provider_id,
                debit.account_id,
                debit.role,
                debit.purpose,
            ) == (provider, account, role, CallPurpose.DECISION):
                raise SelfReviewRefusedError("SELF_REVIEW_COMPLETION_VERSION_UNAVAILABLE")
    calls = tuple(
        row
        for entry in entries
        if isinstance(row := entry.record, (AiCallRecord, AiCallRecordV2, AiCallRecordV3))
        and _subject(row, provider, account, role)
    )
    if len({row.request_id for row in calls}) != len(calls):
        raise SelfReviewRefusedError("SELF_REVIEW_COMPLETION_AMBIGUOUS")
    return calls


def _mistakes(calls: Sequence[_Call], all_calls: Sequence[_Call]) -> InvalidOutputs:
    invalid = [call for call in calls if _invalid(call)]
    # Missing validator text is not reconstructed from output_json or replaced
    # with a guessed message; only the original last three invalid calls count.
    last = tuple(
        FormatMistake(message=call.check_message, repair=_repair_of(call, all_calls))
        for call in invalid[-MAX_LAST_MISTAKES:]
        if call.check_message is not None
    )
    return InvalidOutputs(count_7d=len(invalid), last=last)


def _matched_rows(
    entries: Sequence[JournalEntry],
    provider: ProviderId,
    account: str | None,
    role: Role,
    as_of_ms: int,
    load_pack: Callable[[str], EvidencePack | None],
    *,
    cell: ScoreCell | None = None,
) -> tuple[ScoredRow, ...] | None:
    calls = {
        row.request_id: row
        for entry in entries
        if isinstance(row := entry.record, (AiCallRecord, AiCallRecordV2, AiCallRecordV3))
    }
    subjects = tuple(
        row
        for entry in entries
        if isinstance(row := entry.record, PredictionRecord)
        and (row.provider, row.role) == (provider, role)
        and (account is None or row.account_id == account)
        and (cell is None or row.model_id == cell.model_id)
    )
    predictions: set[str] = set()
    for prediction in subjects:
        if cell is not None:
            completed = calls.get(prediction.request_id)
            if completed is None:
                return None
            try:
                major = _major(completed.result.cli_version)
            except ScoreRefusedError:
                return None
            if major != cell.cli_major:
                continue
        predictions.add(prediction.prediction_id)
    if not predictions:
        return None
    # Retain original entry objects and all linkage facts. Unrelated target
    # labels cannot borrow another account's evidence or pack availability.
    scoped = tuple(
        entry
        for entry in entries
        if not isinstance(entry.record, PredictionRecord)
        or entry.record.prediction_id in predictions
    )
    scoped = tuple(
        entry
        for entry in scoped
        if not isinstance(entry.record, (OutcomeLabelRecord, OutcomeLabelRecordV2))
        or (
            entry.record.subject_id in predictions
            and (
                cell is None
                or (entry.record.target_version, entry.record.horizon_s)
                == (cell.target_version, cell.horizon_s)
            )
        )
    )
    try:
        return scored_join(scoped, load_pack=load_pack, as_of_ms=as_of_ms).rows
    except ScoreRefusedError as error:
        if error.code not in _MISSING_SCORE_INPUTS:
            raise
        return None


def _confident_misses(rows: tuple[ScoredRow, ...] | None) -> _Misses:
    if not rows or not any(matched.row.label is LabelStatus.RESOLVED for matched in rows):
        return INSUFFICIENT_DATA
    misses: list[tuple[tuple[int, str, int, int], ConfidentMiss]] = []
    for matched in rows:
        row = matched.row
        if (
            row.kind is not ScoreKind.FORECAST
            or row.label is not LabelStatus.RESOLVED
            or row.probs is None
            or row.outcome is None
            or row.confidence_pct is None
            or row.confidence_pct < MIN_MISS_CONFIDENCE_PCT
        ):
            continue
        largest = max(row.probs)
        indices = [index for index, value in enumerate(row.probs) if value == largest]
        if len(indices) != 1 or _CLASSES[indices[0]] is row.outcome:
            continue
        misses.append(
            (
                (
                    row.resolved_ms,
                    matched.prediction.prediction_id,
                    matched.cell.horizon_s,
                    matched.cell.target_version,
                ),
                ConfidentMiss(
                    prediction_id=matched.prediction.prediction_id,
                    symbol=row.symbol,
                    horizon_s=matched.cell.horizon_s,
                    stated=_CLASSES[indices[0]],
                    stated_pct=round(largest * 100),
                    confidence_pct=row.confidence_pct,
                    actual=row.outcome,
                ),
            )
        )
    return tuple(miss for _key, miss in sorted(misses)[-MAX_CONFIDENT_MISSES:])


def _calibration(  # noqa: PLR0913, PLR0917 -- Reuse the original scope/cut and pack loader explicitly.
    entries: Sequence[JournalEntry],
    provider: ProviderId,
    account: str,
    role: Role,
    as_of_ms: int,
    model: str,
    cli_version: str | None,
    load_pack: Callable[[str], EvidencePack | None],
) -> _Calibration:
    if cli_version is None:
        return INSUFFICIENT_DATA
    try:
        major = _major(cli_version)
    except ScoreRefusedError:
        return INSUFFICIENT_DATA
    scopes: list[ScopedCalibrationV2] = []
    has_snapshot = False
    for horizon in CLIMATOLOGY_HORIZONS_S:
        cell = ScoreCell(
            provider=provider,
            model_id=model,
            cli_major=major,
            role=role,
            target_version=TARGET_VERSION,
            horizon_s=horizon,
        )
        snapshots = [
            (row.score.as_of_ms, index, row.score)
            for index, entry in enumerate(entries)
            if isinstance(row := entry.record, ScoreRecord)
            and row.score.cell == cell
            and row.score.as_of_ms <= as_of_ms
        ]
        value: Calibration | Literal["INSUFFICIENT_DATA"] = INSUFFICIENT_DATA
        if snapshots:
            has_snapshot = True
            _cut, position, snapshot = max(snapshots, key=lambda row: (row[0], row[1]))
            # Reuse only the publication's original physical population. Later
            # labels, including backdated arrivals, cannot change its n_eff.
            population = _matched_rows(
                entries[:position],
                provider,
                None,
                role,
                snapshot.as_of_ms,
                load_pack,
                cell=cell,
            )
            matched = tuple(row for row in population or () if row.cell == cell)
            # The existing provider-level cell can mix accounts. Its effective
            # n is unavailable to this account unless that whole population is
            # its own; never borrow it or recalculate it from today's policy.
            if matched and all(row.prediction.account_id == account for row in matched):
                value = confidence_review(
                    tuple(row.row for row in matched),
                    as_of_ms=snapshot.as_of_ms,
                    n_eff=snapshot.skill_all.n_eff,
                )
        scopes.append(
            ScopedCalibrationV2(target_version=TARGET_VERSION, horizon_s=horizon, calibration=value)
        )
    return tuple(scopes) if has_snapshot else INSUFFICIENT_DATA


def _plain(values: dict[str, object]) -> dict[str, object]:
    return {
        key: value.model_dump(mode="python")
        if isinstance(value, (InvalidOutputs, LateAnswers, Calibration))
        else tuple(
            item.model_dump(mode="python")
            if isinstance(item, (ConfidentMiss, ScopedCalibrationV2))
            else item
            for item in value
        )
        if isinstance(value, tuple)
        else value
        for key, value in values.items()
    }


def _fits(document: dict[str, object], market_pack: EvidencePack) -> bool:
    if len(canonical_bytes(document)) > SELF_REVIEW_MAX_BYTES:
        return False
    pack_document = market_pack.model_dump(mode="python")
    pack_document["self_review"] = document
    pack_document["sections"] = section_ids_of(market_pack.symbols, has_self_review=True)
    return len(canonical_bytes(pack_document)) <= MAX_PACK_BYTES


def _allocate(values: dict[str, object], market_pack: EvidencePack) -> SelfReviewOverlay:
    """Preserve whole facts in section order, and name only byte-cap omissions."""
    plain = _plain(values)
    scoped_calibration = isinstance(values["calibration"], tuple)
    complete = {"schema_id": "brain.self_review.v2", **plain} if scoped_calibration else plain
    if _fits(complete, market_pack):
        model = SelfReviewV2 if scoped_calibration else SelfReview
        return SelfReviewOverlay(model.model_validate(complete, strict=True), None)
    reason: Literal["SELF_REVIEW_BYTE_CAP", "EVIDENCE_PACK_BYTE_CAP"] = (
        "SELF_REVIEW_BYTE_CAP"
        if len(canonical_bytes(complete)) > SELF_REVIEW_MAX_BYTES
        else "EVIDENCE_PACK_BYTE_CAP"
    )
    omitted = OmittedByBudgetV1(state="OMITTED_BY_BUDGET", reason=reason).model_dump(mode="python")
    selected: dict[str, object] = {"schema_id": "brain.self_review.v2"}
    for name in _SECTIONS:
        section = plain[name]
        selected[name] = (
            section
            if section == INSUFFICIENT_DATA
            or len(canonical_bytes(section)) <= len(canonical_bytes(omitted))
            else omitted
        )
    if not _fits(selected, market_pack):
        return SelfReviewOverlay(
            None,
            OmittedByBudgetV1(state="OMITTED_BY_BUDGET", reason="EVIDENCE_PACK_BYTE_CAP"),
        )
    for name in _SECTIONS:
        candidate = {**selected, name: plain[name]}
        if _fits(candidate, market_pack):
            selected = candidate
    return SelfReviewOverlay(SelfReviewV2.model_validate(selected, strict=True), None)


def build_self_review(  # noqa: PLR0913 -- Original caller, physical prefix and independent clock cuts are explicit.
    entries: Sequence[JournalEntry],
    *,
    provider_id: ProviderId,
    account_id: str,
    role: Role,
    model_id: str,
    cli_version: str | None,
    market_pack: EvidencePack,
    as_of_utc_ns: int,
    as_of_exch_ms: int,
    round_deadline_s: int,
    load_pack: Callable[[str], EvidencePack | None],
) -> SelfReviewOverlay:
    """Build only this callee's facts, captured before its call plan is appended.

    No validated lesson producer exists at this boundary. A missing matched B3
    population/effective-n remains unavailable; no current cadence is backfilled.
    Byte-cap selection is explicit and never trims text or invents UNKNOWN.
    """
    calls = _history(entries, provider_id, account_id, role)
    known_window = not any(call.at_utc_ns > as_of_utc_ns for call in calls)
    recent = tuple(
        call for call in calls if as_of_utc_ns - _WEEK_NS <= call.at_utc_ns <= as_of_utc_ns
    )
    rows = _matched_rows(entries, provider_id, account_id, role, as_of_exch_ms, load_pack)
    values: dict[str, object] = {
        "invalid_outputs": _mistakes(recent, calls) if known_window else INSUFFICIENT_DATA,
        "late_answers": (
            LateAnswers(
                answers_7d=len(recent),
                late_7d=sum(
                    (call.check_reason or call.result.reason) is BrainReason.LATE for call in recent
                ),
                round_deadline_s=round_deadline_s,
            )
            if known_window
            else INSUFFICIENT_DATA
        ),
        "calibration": _calibration(
            entries,
            provider_id,
            account_id,
            role,
            as_of_exch_ms,
            model_id,
            cli_version,
            load_pack,
        ),
        "confident_misses": _confident_misses(rows),
        "lessons": INSUFFICIENT_DATA,
    }
    return _allocate(values, market_pack)
