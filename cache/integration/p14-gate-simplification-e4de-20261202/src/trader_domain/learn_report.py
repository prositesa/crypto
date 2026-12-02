"""LE11 learning report sections: the daily (M§50) and weekly (M§51) report builders (pure L0).

Learning PLAN LE11 "Reports": daily at 00:15 UTC (M§50) and weekly on Monday (M§51), each with
learning sections for changes, rollbacks, freezes, promotions and degradations.

Windows use integer nanoseconds from the Unix epoch (1970-01-01 00:00 UTC, a Thursday), never a
calendar library: the daily window is the 24 h ending at the latest 00:15 UTC at or before the
caller's exchange time ``at_ns``; the weekly window is the 7 days ending at the latest Monday
00:15 UTC at or before ``at_ns``. Both are half-open ``[start_ns, end_ns)``, so every row lands in
exactly one daily and one weekly window. A window that would start before the epoch is refused.

Sections are built only from typed rows: ``learn_adapt.ChangeRecord`` (by its ``effect_ns``),
``learn_rollback.RollbackEvent`` (by its ``at_ns``) and ``learn_rollback.RollbackDecision`` with
the caller's decision time (``TimedRollbackDecision``). Every change in the window is listed in
``changes`` with what changed (its typed scope payload, proposal and before/after hashes). A change
that took effect lands in the learning sections by two closed, total tables (by ChangeKind and by
ReasonCode); a PROPOSE or STAGE_* row took no effect, so it is listed in ``changes`` only, whatever
its reason (``NO_EFFECT_KINDS``), and an EXPIRE row is the L7 symbol-throttle release, filed by its
kind alone (``KIND_DECIDES``), so its SYMBOL_THROTTLE reason never files the release as a
degradation. A rollback decision is listed when any of its triggers FIRED, whatever that trigger
targets (RB5-RB7 roll back other changes, RB10 pauses the probation clock), or when a fact was
MISSING, so neither an acting trigger nor an absent fact reads as all clear. A SUSPENDED trigger
(PLAN 5.10: a soft trigger that fired under a HUMAN_PIN) acts on nothing and is never filed as
fired or missing.
Every list has a canonical order (time, then identity), so the input order never changes the
report bytes. A report is DATA: it publishes, schedules, persists and authenticates nothing; the
Core ReportBuilder owns the clock, the tables and delivery.

Pure L0: no clock, entropy, I/O, storage, configuration default or trader import.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import ChangeId, ChangePayload, ChangeRecord, ProposalId
from trader_domain.learn_rollback import (
    QUARANTINE_ROLLBACKS,
    TRIGGER_ORDER,
    RollbackAction,
    RollbackDecision,
    RollbackEvent,
    RollbackTrigger,
    TriggerStatus,
    quarantine_after_rollbacks,
)
from trader_domain.learn_vocab import ChangeKind, Direction, LearnLayer, ReasonCode
from trader_domain.risk_records import Sha256Hex

SECOND_NS: Final = 1_000_000_000
DAY_NS: Final = 86_400 * SECOND_NS
WEEK_NS: Final = 7 * DAY_NS
REPORT_CUT_NS: Final = 15 * 60 * SECOND_NS
"""M§50 / PLAN LE11: the report cut is 00:15 UTC."""
EPOCH_TO_MONDAY_NS: Final = 4 * DAY_NS
"""1970-01-01 is a Thursday; 1970-01-05, four days later, is the first Monday."""
MAX_REPORT_ROWS: Final = 100_000
"""Engineering allocation bound for one report's input rows, not a reporting rule."""


class ReportKind(StrEnum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"


class LearningSection(StrEnum):
    ROLLBACKS = "ROLLBACKS"
    FREEZES = "FREEZES"
    PROMOTIONS = "PROMOTIONS"
    DEGRADATIONS = "DEGRADATIONS"


_R = LearningSection
_NONE: Final[frozenset[LearningSection]] = frozenset()
KIND_SECTIONS: Final[Mapping[ChangeKind, frozenset[LearningSection]]] = MappingProxyType(
    {
        ChangeKind.PROPOSE: _NONE,
        ChangeKind.STAGE_ENTER: _NONE,
        ChangeKind.STAGE_PASS: _NONE,
        ChangeKind.STAGE_FAIL: _NONE,
        ChangeKind.EFFECT: _NONE,
        ChangeKind.THROTTLE: frozenset({_R.DEGRADATIONS}),
        ChangeKind.OFF: frozenset({_R.DEGRADATIONS}),
        ChangeKind.RECOVER: frozenset({_R.PROMOTIONS}),
        ChangeKind.ROLLBACK: frozenset({_R.ROLLBACKS}),
        ChangeKind.DEMOTE: frozenset({_R.DEGRADATIONS}),
        ChangeKind.RETIRE: frozenset({_R.DEGRADATIONS}),
        ChangeKind.UNDO: frozenset({_R.ROLLBACKS}),
        ChangeKind.RESTORE: frozenset({_R.ROLLBACKS}),
        ChangeKind.FREEZE: frozenset({_R.FREEZES}),
        ChangeKind.UNFREEZE: frozenset({_R.FREEZES}),
        ChangeKind.SAFE_HOLD: frozenset({_R.FREEZES}),
        ChangeKind.SAFE_CLEAR: frozenset({_R.FREEZES}),
        ChangeKind.PIN: frozenset({_R.FREEZES}),
        ChangeKind.UNPIN: frozenset({_R.FREEZES}),
        ChangeKind.EXPIRE: frozenset({_R.PROMOTIONS}),
    }
)
"""Closed and total over ChangeKind (a test pins that); an empty set means 'changes' only.

Every move down (THROTTLE, OFF, DEMOTE, RETIRE) is a degradation. A way back is a promotion for
these pairs, the only ones the tables give:
* L5, PLAN 5.4 (rule-state machine): RECOVER is THROTTLED to ACTIVE or OFF to PROBATION (with
  RECOVERY_PROBATION below), PROBATION to ACTIVE is PROBATION_PASSED;
* L6, PLAN table 3.1: REGIME_DOWN, and REGIME_UP (up one level per 7 days) back;
* L7, PLAN table 3.1: the symbol-throttle add (reason SYMBOL_THROTTLE), and EXPIRE back;
* L9, PLAN 5.9: STRATEGY_DEMOTED, and STRATEGY_PROMOTED back.
RETIRE has no way back (PLAN 5.4: a retired lineage returns only as a new version). Two ways back
have no mapping yet and stay open for the Core ReportBuilder owner: the L8 m_exec clear after
EXEC_THROTTLE (PLAN 5.3: only a new cost_model_version clears it, and the COST_MODEL_* reasons map
to 'changes' only) and the L1 recovery after WEIGHT_SKILL_ALARM (PLAN 5.8: only the normal B3 daily
rule restores the weight, a WEIGHT_SNAPSHOT change, 'changes' only). Until then a reader sees those
two degradations without a listed recovery.

EXPIRE is the L7 SYMBOL_THROTTLE release: PLAN table 3.1 L7 gives its LOOSEN as 'expiry only (no
learned release)', 5.3 'at most 14 days, expiry only' and the LE6 tests 'symbol throttle expiry
only'; an expired throttle is m_symbol 1 (learn_adapt._symbol_in_force). So EXPIRE is the way back
from the L7 degradation, a promotion; the PLAN supersedes the r4c slice text that asked for
DEGRADATIONS. It is no lesson state: the LE11 lesson ladder's EXPIRED is learn_memory.LessonState
and never a ChangeRecord.

PIN and UNPIN (and the reason USER_PIN) are FREEZES: PLAN 5.10 puts PIN with freeze, SAFE-HOLD, undo
and restore ('no learned change in that scope until unpinned'), and every UNDO leaves a 7-day
HUMAN_PIN, so a reader of the freezes sees each scope pin."""

NO_EFFECT_KINDS: Final[frozenset[ChangeKind]] = frozenset(
    {ChangeKind.PROPOSE, ChangeKind.STAGE_ENTER, ChangeKind.STAGE_PASS, ChangeKind.STAGE_FAIL}
)
"""Kinds that take no effect: their rows go to 'changes' only, whatever their reason, so a failed
or pending stage with a promoting (or rolling back, or degrading) reason is never filed as one."""

KIND_DECIDES: Final[frozenset[ChangeKind]] = frozenset({ChangeKind.EXPIRE})
"""Kinds whose section their kind alone decides, whatever their reason. An L7 release carries the
L7 reason SYMBOL_THROTTLE, which files the throttle itself as a degradation; without this override
the union would list the release as a degradation too, and the L7 degradation would show no
recovery."""

REASON_SECTIONS: Final[Mapping[ReasonCode, frozenset[LearningSection]]] = MappingProxyType(
    {
        ReasonCode.DECAY_THROTTLE: frozenset({_R.DEGRADATIONS}),
        ReasonCode.DECAY_OFF: frozenset({_R.DEGRADATIONS}),
        ReasonCode.FAST_BREAK_OFF: frozenset({_R.DEGRADATIONS}),
        ReasonCode.RECOVERY_PROBATION: frozenset({_R.PROMOTIONS}),
        ReasonCode.PROBATION_PASSED: frozenset({_R.PROMOTIONS}),
        ReasonCode.PARAM_STEP_PROMOTED: frozenset({_R.PROMOTIONS}),
        ReasonCode.ROLLBACK_PAIRED: frozenset({_R.ROLLBACKS}),
        ReasonCode.ROLLBACK_CUSUM: frozenset({_R.ROLLBACKS}),
        ReasonCode.ROLLBACK_INCIDENT: frozenset({_R.ROLLBACKS}),
        ReasonCode.ROLLBACK_TRIP: frozenset({_R.ROLLBACKS}),
        ReasonCode.ROLLBACK_RUNAWAY: frozenset({_R.ROLLBACKS}),
        ReasonCode.REGIME_DOWN: frozenset({_R.DEGRADATIONS}),
        ReasonCode.REGIME_UP: frozenset({_R.PROMOTIONS}),
        ReasonCode.EXEC_THROTTLE: frozenset({_R.DEGRADATIONS}),
        ReasonCode.SYMBOL_THROTTLE: frozenset({_R.DEGRADATIONS}),
        ReasonCode.COST_MODEL_RAISE: _NONE,
        ReasonCode.COST_MODEL_LOWER: _NONE,
        ReasonCode.WEIGHT_SNAPSHOT: _NONE,
        ReasonCode.WEIGHT_SKILL_ALARM: frozenset({_R.DEGRADATIONS}),
        ReasonCode.CALIBRATION_MAP: _NONE,
        ReasonCode.ROUTING_REORDER: _NONE,
        ReasonCode.DEBATE_LOWERED: _NONE,
        ReasonCode.STRATEGY_PROMOTED: frozenset({_R.PROMOTIONS}),
        ReasonCode.STRATEGY_DEMOTED: frozenset({_R.DEGRADATIONS}),
        ReasonCode.STRATEGY_RETIRED: frozenset({_R.DEGRADATIONS}),
        ReasonCode.USER_FREEZE: frozenset({_R.FREEZES}),
        ReasonCode.USER_UNFREEZE: frozenset({_R.FREEZES}),
        ReasonCode.USER_UNDO: frozenset({_R.ROLLBACKS}),
        ReasonCode.USER_RESTORE: frozenset({_R.ROLLBACKS}),
        ReasonCode.USER_PIN: frozenset({_R.FREEZES}),
        ReasonCode.SAFE_HOLD: frozenset({_R.FREEZES}),
    }
)
"""Closed and total over ReasonCode (a test pins that). RECOVERY_PROBATION (PLAN 5.4, OFF to
PROBATION) and REGIME_UP (PLAN table 3.1 L6, up one level, the way back from REGIME_DOWN) are
promotions; USER_PIN is a freeze (PLAN 5.10, with PIN and UNPIN above)."""


def _sections(kind: ChangeKind, reason: ReasonCode) -> frozenset[LearningSection]:
    if kind in NO_EFFECT_KINDS:
        return _NONE
    if kind in KIND_DECIDES:
        return KIND_SECTIONS[kind]
    return KIND_SECTIONS[kind] | REASON_SECTIONS[reason]


def sections_of(record: ChangeRecord) -> frozenset[LearningSection]:
    checked = ChangeRecord.model_validate(record)
    return _sections(checked.kind, checked.reason_code)


# --- windows ------------------------------------------------------------------------------------


def _exchange_ns(value: int) -> int:
    if type(value) is not int or not 0 <= value <= INT64_MAX:
        raise ValueError("exchange time is an exact nonnegative int64 of nanoseconds")
    return value


class ReportWindow(LabModel):
    kind: ReportKind
    start_ns: Nanoseconds
    end_ns: Nanoseconds

    @model_validator(mode="after")
    def _aligned(self) -> Self:
        span, anchor = (
            (DAY_NS, REPORT_CUT_NS)
            if self.kind is ReportKind.DAILY
            else (WEEK_NS, EPOCH_TO_MONDAY_NS + REPORT_CUT_NS)
        )
        if self.end_ns - self.start_ns != span or (self.end_ns - anchor) % span:
            raise ValueError("a report window is one aligned day or week ending at the cut")
        return self

    def contains(self, at_ns: int) -> bool:
        return self.start_ns <= _exchange_ns(at_ns) < self.end_ns


def report_window(kind: ReportKind, at_ns: int) -> ReportWindow:
    """The latest complete window of ``kind`` ending at or before ``at_ns``."""
    kind = ReportKind(kind)
    _exchange_ns(at_ns)
    span, anchor = (
        (DAY_NS, REPORT_CUT_NS)
        if kind is ReportKind.DAILY
        else (WEEK_NS, EPOCH_TO_MONDAY_NS + REPORT_CUT_NS)
    )
    if at_ns < anchor + span:
        raise ValueError("no complete report window ends at or before this time")
    end = anchor + ((at_ns - anchor) // span) * span
    return ReportWindow(kind=kind, start_ns=end - span, end_ns=end)


# --- report rows --------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TimedRollbackDecision:
    """A RollbackDecision with the exchange time at which Core evaluated it."""

    at_ns: int
    decision: RollbackDecision

    def __post_init__(self) -> None:
        _exchange_ns(self.at_ns)
        if type(self.decision) is not RollbackDecision:
            raise TypeError("a timed decision holds a native RollbackDecision")


class ReportChange(LabModel):
    """One change as the report lists it: what changed (the typed scope payload, so its lineage,
    cell, parameter or reference key), the proposal it came from and the before/after hashes."""

    change_id: ChangeId
    proposal_id: ProposalId
    release_id: Ref
    effect_ns: Nanoseconds
    kind: ChangeKind
    layer: LearnLayer
    direction: Direction
    reason_code: ReasonCode
    scope: ChangePayload
    before_hash: Sha256Hex
    after_hash: Sha256Hex


class ReportRollbackEvent(LabModel):
    vector_hash: Sha256Hex
    at_ns: Nanoseconds


class ReportRollbackDecision(LabModel):
    """One evaluated decision: the triggers that FIRED or were MISSING and what they ask for.

    PLAN 5.7: RB5 raises the cost model (L8) and RB10 pauses the probation clock, so each flag is
    set exactly when its trigger fired; nothing acts (component action or target) unless a trigger
    fired. ``learn_rollback.rollback_triggers`` produces exactly such decisions. A SUSPENDED
    trigger (PLAN 5.10 HUMAN_PIN) is in neither list: it acts on nothing and no fact is absent."""

    change_ref: Ref
    at_ns: Nanoseconds
    component_action: RollbackAction
    fired: tuple[RollbackTrigger, ...]
    missing: tuple[RollbackTrigger, ...]
    rollback_refs: tuple[Ref, ...]
    revert_refs: tuple[Ref, ...]
    pause_clock: StrictBool
    raise_cost_model: StrictBool

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        fault = _decision_fault(self)
        if fault is not None:
            raise ValueError(fault)
        return self


def _decision_fault(row: ReportRollbackDecision) -> str | None:
    """Why a decision row is incoherent, or None."""
    for triggers in (row.fired, row.missing):
        if triggers != tuple(trigger for trigger in TRIGGER_ORDER if trigger in triggers):
            return "fired and missing triggers are distinct, in RB1..RB10 order"
    if set(row.fired) & set(row.missing):
        return "a trigger is FIRED or MISSING, never both"
    for refs in (row.rollback_refs, row.revert_refs):
        if refs != tuple(sorted(set(refs))):
            return "target references are distinct and sorted"
    if row.pause_clock != (RollbackTrigger.RB10 in row.fired) or row.raise_cost_model != (
        RollbackTrigger.RB5 in row.fired
    ):
        return "RB10 pauses the clock and RB5 raises the cost model, exactly when fired"
    if not row.fired and (
        row.component_action is not RollbackAction.NONE or row.rollback_refs or row.revert_refs
    ):
        return "a decision acts only through a FIRED trigger"
    return None


def _shown(row: ReportRollbackDecision) -> bool:
    """A decision is reported when a trigger FIRED, whatever it targets, or a fact was MISSING.

    A FIRED trigger always carries an action (learn_rollback.TriggerRow), and nothing acts unless a
    trigger fired (``_decision_fault``), so this never hides a decision that asks for anything. A
    decision with SUSPENDED rows but nothing FIRED or MISSING asks for nothing and is not listed."""
    return bool(row.fired or row.missing)


class QuarantineRow(LabModel):
    """PLAN 5.7: a vector rolled back QUARANTINE_ROLLBACKS times in the trailing window is
    quarantined, and only then."""

    vector_hash: Sha256Hex
    rollbacks_in_window: Annotated[StrictInt, Field(ge=0, le=MAX_REPORT_ROWS)]
    quarantined: StrictBool

    @model_validator(mode="after")
    def _rule(self) -> Self:
        if self.quarantined != (self.rollbacks_in_window >= QUARANTINE_ROLLBACKS):
            raise ValueError("a vector is quarantined exactly when its rollbacks reach the limit")
        return self


Changes = Annotated[tuple[ReportChange, ...], Field(max_length=MAX_REPORT_ROWS)]


def _change_key(row: ReportChange) -> tuple[int, str]:
    return row.effect_ns, row.change_id


class RollbackSection(LabModel):
    changes: Changes
    events: Annotated[tuple[ReportRollbackEvent, ...], Field(max_length=MAX_REPORT_ROWS)]
    decisions: Annotated[tuple[ReportRollbackDecision, ...], Field(max_length=MAX_REPORT_ROWS)]
    quarantine: Annotated[tuple[QuarantineRow, ...], Field(max_length=MAX_REPORT_ROWS)]

    @model_validator(mode="after")
    def _canonical(self) -> Self:
        keys: tuple[list[tuple[int | str, ...]], ...] = (
            [_change_key(row) for row in self.changes],
            [(row.at_ns, row.vector_hash) for row in self.events],
            [(row.at_ns, row.change_ref) for row in self.decisions],
            [(row.vector_hash,) for row in self.quarantine],
        )
        if any(key != sorted(set(key)) for key in keys):
            raise ValueError("rollback rows are distinct and in canonical order")
        if any(not _shown(row) for row in self.decisions):
            raise ValueError("a listed rollback decision has a FIRED or MISSING trigger")
        return self


class LearningReport(LabModel):
    """One report's learning sections; each list in canonical (time, identity) order."""

    kind: ReportKind
    window: ReportWindow
    changes: Changes
    rollbacks: RollbackSection
    freezes: Changes
    promotions: Changes
    degradations: Changes

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        if self.window.kind is not self.kind:
            raise ValueError("the window is of the report's kind")
        listed = {row.change_id: row for row in self.changes}
        keys = [_change_key(row) for row in self.changes]
        if keys != sorted(set(keys)) or len(listed) != len(keys):
            raise ValueError("changes are distinct and in canonical order")
        if any(not self.window.contains(row.effect_ns) for row in self.changes):
            raise ValueError("every listed change lies in the window")
        for section, rows in (
            (LearningSection.ROLLBACKS, self.rollbacks.changes),
            (LearningSection.FREEZES, self.freezes),
            (LearningSection.PROMOTIONS, self.promotions),
            (LearningSection.DEGRADATIONS, self.degradations),
        ):
            expected = tuple(
                row for row in self.changes if section in _sections(row.kind, row.reason_code)
            )
            if rows != expected:
                raise ValueError(f"the {section} section lists exactly its window changes")
        if any(not self.window.contains(row.at_ns) for row in self.rollbacks.events) or any(
            not self.window.contains(row.at_ns) for row in self.rollbacks.decisions
        ):
            raise ValueError("every rollback row lies in the window")
        return self


def _report_change(record: ChangeRecord) -> ReportChange:
    return ReportChange(
        change_id=record.change_id,
        proposal_id=record.proposal_id,
        release_id=record.release_id,
        effect_ns=record.effect_ns,
        kind=record.kind,
        layer=record.layer,
        direction=record.direction,
        reason_code=record.reason_code,
        scope=record.scope,
        before_hash=record.before_hash,
        after_hash=record.after_hash,
    )


def _report_decision(item: TimedRollbackDecision) -> ReportRollbackDecision:
    decision = item.decision
    return ReportRollbackDecision(
        change_ref=decision.change_ref,
        at_ns=item.at_ns,
        component_action=decision.component_action,
        fired=tuple(row.trigger for row in decision.rows if row.status is TriggerStatus.FIRED),
        missing=decision.missing,
        rollback_refs=decision.rollback_refs,
        revert_refs=decision.revert_refs,
        pause_clock=decision.pause_clock,
        raise_cost_model=decision.raise_cost_model,
    )


def _checked_rows(
    changes: Sequence[ChangeRecord],
    events: Sequence[RollbackEvent],
    decisions: Sequence[TimedRollbackDecision],
) -> tuple[tuple[ChangeRecord, ...], tuple[RollbackEvent, ...], tuple[TimedRollbackDecision, ...]]:
    if any(len(rows) > MAX_REPORT_ROWS for rows in (changes, events, decisions)):
        raise ValueError("report input exceeds its allocation bound")
    checked = tuple(ChangeRecord.model_validate(record) for record in changes)
    if len({record.change_id for record in checked}) != len(checked):
        raise ValueError("a change occurs once")
    if any(type(event) is not RollbackEvent for event in events):
        raise TypeError("rollback events are native RollbackEvent rows")
    if len({(event.vector_hash, event.at_ns) for event in events}) != len(events):
        raise ValueError("a rollback event occurs once")
    if any(type(item) is not TimedRollbackDecision for item in decisions):
        raise TypeError("rollback decisions are native TimedRollbackDecision rows")
    if len({(item.at_ns, item.decision.change_ref) for item in decisions}) != len(decisions):
        raise ValueError("a rollback decision occurs once per change and time")
    return checked, tuple(events), tuple(decisions)


def _rollback_section(
    window: ReportWindow,
    rollback_changes: tuple[ReportChange, ...],
    events: tuple[RollbackEvent, ...],
    decisions: tuple[TimedRollbackDecision, ...],
) -> RollbackSection:
    in_window = sorted(
        (event for event in events if window.contains(event.at_ns)),
        key=lambda event: (event.at_ns, event.vector_hash),
    )
    last_ns = window.end_ns - 1
    history = tuple(event for event in events if event.at_ns <= last_ns)
    quarantine = tuple(
        QuarantineRow(
            vector_hash=verdict.vector_hash,
            rollbacks_in_window=verdict.rollbacks_in_window,
            quarantined=verdict.quarantined,
        )
        for verdict in (
            quarantine_after_rollbacks(history, vector_hash, last_ns)
            for vector_hash in sorted({event.vector_hash for event in in_window})
        )
    )
    evaluated = sorted(
        (_report_decision(item) for item in decisions if window.contains(item.at_ns)),
        key=lambda row: (row.at_ns, row.change_ref),
    )
    return RollbackSection(
        changes=rollback_changes,
        events=tuple(
            ReportRollbackEvent(vector_hash=event.vector_hash, at_ns=event.at_ns)
            for event in in_window
        ),
        decisions=tuple(row for row in evaluated if _shown(row)),
        quarantine=quarantine,
    )


def build_report(
    kind: ReportKind,
    *,
    at_ns: int,
    changes: Sequence[ChangeRecord],
    rollback_events: Sequence[RollbackEvent] = (),
    rollback_decisions: Sequence[TimedRollbackDecision] = (),
) -> LearningReport:
    """The learning sections of the latest complete ``kind`` window ending at or before ``at_ns``.

    Rows outside the window are left out (the caller may pass a longer history); a rollback
    decision is shown when any trigger FIRED (including RB5-RB7 that roll back other changes and
    RB10 that pauses the probation clock while the evaluated change's own action stays NONE) or is
    incomplete (a MISSING fact), so neither an acting trigger nor an absent fact is reported as all
    clear. The quarantine rows use the full history up to the window's last nanosecond.
    """
    window = report_window(kind, at_ns)
    records, events, decisions = _checked_rows(changes, rollback_events, rollback_decisions)
    rows = tuple(
        sorted(
            (_report_change(record) for record in records if window.contains(record.effect_ns)),
            key=_change_key,
        )
    )

    def section(name: LearningSection) -> tuple[ReportChange, ...]:
        return tuple(row for row in rows if name in _sections(row.kind, row.reason_code))

    return LearningReport(
        kind=window.kind,
        window=window,
        changes=rows,
        rollbacks=_rollback_section(window, section(LearningSection.ROLLBACKS), events, decisions),
        freezes=section(LearningSection.FREEZES),
        promotions=section(LearningSection.PROMOTIONS),
        degradations=section(LearningSection.DEGRADATIONS),
    )


def build_daily_report(
    *,
    at_ns: int,
    changes: Sequence[ChangeRecord],
    rollback_events: Sequence[RollbackEvent] = (),
    rollback_decisions: Sequence[TimedRollbackDecision] = (),
) -> LearningReport:
    """M§50: the 24 h ending at the latest 00:15 UTC at or before ``at_ns``."""
    return build_report(
        ReportKind.DAILY,
        at_ns=at_ns,
        changes=changes,
        rollback_events=rollback_events,
        rollback_decisions=rollback_decisions,
    )


def build_weekly_report(
    *,
    at_ns: int,
    changes: Sequence[ChangeRecord],
    rollback_events: Sequence[RollbackEvent] = (),
    rollback_decisions: Sequence[TimedRollbackDecision] = (),
) -> LearningReport:
    """M§51: the 7 days ending at the latest Monday 00:15 UTC at or before ``at_ns``."""
    return build_report(
        ReportKind.WEEKLY,
        at_ns=at_ns,
        changes=changes,
        rollback_events=rollback_events,
        rollback_decisions=rollback_decisions,
    )
