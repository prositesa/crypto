"""LE11 learning reports: daily 00:15 UTC (M§50) and weekly Monday (M§51) windows and goldens.

The windows are checked against an independent calendar oracle (datetime, used only here; the
learn_* modules are forbidden it by test_learn_static).
"""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from trader_domain.learn_adapt import ChangeRecord, EvidenceSnapshot, Proposer, RefChange
from trader_domain.learn_report import (
    DAY_NS,
    KIND_SECTIONS,
    REASON_SECTIONS,
    REPORT_CUT_NS,
    WEEK_NS,
    LearningReport,
    LearningSection,
    ReportKind,
    ReportWindow,
    TimedRollbackDecision,
    build_daily_report,
    build_report,
    build_weekly_report,
    report_window,
    sections_of,
)
from trader_domain.learn_rollback import (
    TRIGGER_ORDER,
    RollbackAction,
    RollbackDecision,
    RollbackEvent,
    RollbackScope,
    RollbackTrigger,
    TriggerRow,
    TriggerStatus,
)
from trader_domain.learn_vocab import ChangeKind, Direction, FreezeMode, LearnLayer, ReasonCode

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
HASH = "a" * 64
VEC_1 = "1" * 64
VEC_2 = "2" * 64
MONDAY_DAY = 4 + 7 * 2900
"""Epoch day 20304; the oracle below confirms it is a Monday."""
WEEK_END = MONDAY_DAY * DAY_NS + REPORT_CUT_NS
DAY_START = WEEK_END - DAY_NS
AT = WEEK_END + 3_600_000_000_000
HOUR = 3_600_000_000_000


def as_ns(moment: datetime) -> int:
    delta = moment - EPOCH
    return (delta.days * 86_400 + delta.seconds) * 1_000_000_000 + delta.microseconds * 1000


def oracle_end(at_ns: int, *, weekly: bool) -> int:
    moment = EPOCH + timedelta(microseconds=at_ns // 1000)
    cut = moment.replace(hour=0, minute=15, second=0, microsecond=0)
    if cut > moment:
        cut -= timedelta(days=1)
    while weekly and cut.weekday() != 0:
        cut -= timedelta(days=1)
    return as_ns(cut)


# --- windows ------------------------------------------------------------------------------------


def test_the_golden_day_is_a_monday() -> None:
    assert (EPOCH + timedelta(days=MONDAY_DAY)).weekday() == 0
    assert (EPOCH + timedelta(days=4)).weekday() == 0


@pytest.mark.parametrize(
    "moment",
    [
        datetime(2026, 11, 12, 0, 15, tzinfo=UTC),
        datetime(2026, 11, 12, 0, 14, 59, 999_999, tzinfo=UTC),
        datetime(2026, 11, 16, 0, 15, tzinfo=UTC),
        datetime(2026, 11, 16, 0, 14, tzinfo=UTC),
        datetime(2026, 11, 15, 23, 59, tzinfo=UTC),
        datetime(2024, 2, 29, 12, 0, tzinfo=UTC),
        datetime(2031, 1, 6, 0, 16, tzinfo=UTC),
        datetime(1970, 1, 12, 0, 15, tzinfo=UTC),
    ],
)
def test_windows_match_the_calendar_oracle(moment: datetime) -> None:
    at_ns = as_ns(moment)
    daily = report_window(ReportKind.DAILY, at_ns)
    weekly = report_window(ReportKind.WEEKLY, at_ns)
    assert daily.end_ns == oracle_end(at_ns, weekly=False)
    assert daily.start_ns == daily.end_ns - DAY_NS
    assert weekly.end_ns == oracle_end(at_ns, weekly=True)
    assert weekly.start_ns == weekly.end_ns - WEEK_NS
    assert daily.end_ns <= at_ns < daily.end_ns + DAY_NS
    assert weekly.end_ns <= at_ns < weekly.end_ns + WEEK_NS


def test_a_window_is_half_open_at_the_cut() -> None:
    window = report_window(ReportKind.DAILY, WEEK_END)
    assert window.end_ns == WEEK_END
    assert window.contains(WEEK_END - 1)
    assert not window.contains(WEEK_END)
    assert window.contains(window.start_ns)
    assert report_window(ReportKind.DAILY, WEEK_END - 1).end_ns == WEEK_END - DAY_NS


def test_a_window_before_the_epoch_or_misaligned_is_refused() -> None:
    with pytest.raises(ValueError, match="no complete report window"):
        report_window(ReportKind.DAILY, DAY_NS + REPORT_CUT_NS - 1)
    report_window(ReportKind.DAILY, DAY_NS + REPORT_CUT_NS)
    with pytest.raises(ValueError, match="no complete report window"):
        report_window(ReportKind.WEEKLY, as_ns(datetime(1970, 1, 12, 0, 14, tzinfo=UTC)))
    with pytest.raises(ValueError, match="exact nonnegative int64"):
        report_window(ReportKind.DAILY, -1)
    with pytest.raises(ValidationError, match="aligned day or week"):
        ReportWindow(kind=ReportKind.DAILY, start_ns=0, end_ns=DAY_NS)
    with pytest.raises(ValidationError, match="aligned day or week"):
        ReportWindow(kind=ReportKind.WEEKLY, start_ns=DAY_START - 6 * DAY_NS, end_ns=DAY_START)


# --- section tables -----------------------------------------------------------------------------


def test_the_section_tables_are_total_and_closed() -> None:
    assert set(KIND_SECTIONS) == set(ChangeKind)
    assert set(REASON_SECTIONS) == set(ReasonCode)
    used = set().union(*KIND_SECTIONS.values(), *REASON_SECTIONS.values())
    assert used == set(LearningSection)


# --- rows ---------------------------------------------------------------------------------------


def evidence() -> EvidenceSnapshot:
    return EvidenceSnapshot(
        snapshot_id="evs_" + "0" * 26,
        release_id="release-observed",
        n=30,
        n_eff=None,
        statistic=None,
        threshold=None,
        e_value=None,
        alpha_j=None,
        j=None,
        cs_lower=None,
        cs_upper=None,
        concentration_report_ref=None,
        excluded_counts=(),
        window_start_ns=0,
        window_end_ns=1,
    )


def change(digit: str, effect_ns: int, kind: ChangeKind, reason: ReasonCode) -> ChangeRecord:
    return ChangeRecord(
        change_id="chg_" + digit * 26,
        release_id="release-observed",
        proposal_id="prp_" + digit * 26,
        kind=kind,
        layer=LearnLayer.BRAIN_WEIGHT,
        scope=RefChange(slot="WEIGHTS", lineage_id=None, old="ws-old", new="ws-new"),
        direction=Direction.NEUTRAL,
        before_hash=HASH,
        after_hash=HASH,
        reason_code=reason,
        evidence=evidence(),
        proposer=Proposer(
            kind="CODE",
            provider=None,
            model=None,
            cli_version=None,
            episode_ref=None,
            actor_ref="learner",
        ),
        approver_ref="core-must-admit",
        effect_ns=effect_ns,
        cooldown_until_ns=effect_ns,
        probation_until_ns=effect_ns,
        armed_trigger_refs=(),
        freeze=FreezeMode.OFF,
        policy_hash=HASH,
        gate_verdict_ref=None,
        human_confirmation_ref=None,
    )


def changes() -> tuple[ChangeRecord, ...]:
    return (
        change("1", DAY_START + 5 * HOUR, ChangeKind.ROLLBACK, ReasonCode.ROLLBACK_CUSUM),
        change("2", DAY_START + 1 * HOUR, ChangeKind.FREEZE, ReasonCode.USER_FREEZE),
        change("3", DAY_START + 2 * HOUR, ChangeKind.EFFECT, ReasonCode.STRATEGY_PROMOTED),
        change("4", DAY_START + 2 * HOUR, ChangeKind.THROTTLE, ReasonCode.DECAY_THROTTLE),
        change("5", DAY_START, ChangeKind.EFFECT, ReasonCode.WEIGHT_SNAPSHOT),
        change("6", DAY_START - 1, ChangeKind.ROLLBACK, ReasonCode.ROLLBACK_TRIP),
        change("7", WEEK_END, ChangeKind.FREEZE, ReasonCode.USER_FREEZE),
        change("8", WEEK_END - 3 * DAY_NS, ChangeKind.RETIRE, ReasonCode.STRATEGY_RETIRED),
    )


def events() -> tuple[RollbackEvent, ...]:
    return (
        RollbackEvent(VEC_1, DAY_START + 3 * HOUR),
        RollbackEvent(VEC_1, DAY_START - 10 * DAY_NS),
        RollbackEvent(VEC_2, DAY_START + 4 * HOUR),
        RollbackEvent(VEC_2, WEEK_END + 1),
    )


def decision(
    ref: str, fired: RollbackTrigger | None, missing: RollbackTrigger | None
) -> RollbackDecision:
    rows = tuple(
        TriggerRow(
            trigger,
            TriggerStatus.FIRED
            if trigger is fired
            else TriggerStatus.MISSING
            if trigger is missing
            else TriggerStatus.CLEAR,
            RollbackAction.ROLLBACK if trigger is fired else RollbackAction.NONE,
            RollbackScope.COMPONENT if trigger is fired else RollbackScope.NONE,
            (),
        )
        for trigger in TRIGGER_ORDER
    )
    acted = fired is not None
    return RollbackDecision(
        change_ref=ref,
        policy_hash=HASH,
        rows=rows,
        component_action=RollbackAction.ROLLBACK if acted else RollbackAction.NONE,
        rollback_refs=(ref,) if acted else (),
        revert_refs=(),
        pause_clock=False,
        raise_cost_model=False,
        missing=() if missing is None else (missing,),
    )


def decisions() -> tuple[TimedRollbackDecision, ...]:
    return (
        TimedRollbackDecision(DAY_START + 6 * HOUR, decision("chg-a", RollbackTrigger.RB1, None)),
        TimedRollbackDecision(DAY_START + 7 * HOUR, decision("chg-b", None, None)),
        TimedRollbackDecision(DAY_START + 8 * HOUR, decision("chg-c", None, RollbackTrigger.RB4)),
        TimedRollbackDecision(DAY_START - HOUR, decision("chg-d", RollbackTrigger.RB1, None)),
    )


def daily() -> LearningReport:
    return build_daily_report(
        at_ns=AT, changes=changes(), rollback_events=events(), rollback_decisions=decisions()
    )


def ids(rows: tuple[object, ...]) -> list[str]:
    return [getattr(row, "change_id", "")[4:5] for row in rows]


# --- goldens ------------------------------------------------------------------------------------

DAILY_GOLDEN = "f143f28be301acbaced2ce85b6d50da31d4be8a9fd141aab490a1cfd74d8911d"
WEEKLY_GOLDEN = "ea2acb1fd1b86594c56a5453a3c671130fa93e713db766d9214f4cd5df5677aa"


def test_daily_report_golden() -> None:
    report = daily()
    assert report.kind is ReportKind.DAILY
    assert (report.window.start_ns, report.window.end_ns) == (DAY_START, WEEK_END)
    assert ids(report.changes) == ["5", "2", "3", "4", "1"]
    assert ids(report.rollbacks.changes) == ["1"]
    assert ids(report.freezes) == ["2"]
    assert ids(report.promotions) == ["3"]
    assert ids(report.degradations) == ["4"]
    assert [(row.vector_hash, row.at_ns) for row in report.rollbacks.events] == [
        (VEC_1, DAY_START + 3 * HOUR),
        (VEC_2, DAY_START + 4 * HOUR),
    ]
    assert [
        (row.vector_hash, row.rollbacks_in_window, row.quarantined)
        for row in report.rollbacks.quarantine
    ] == [(VEC_1, 2, True), (VEC_2, 1, False)]
    assert [
        (row.change_ref, row.component_action, row.missing) for row in report.rollbacks.decisions
    ] == [
        ("chg-a", RollbackAction.ROLLBACK, ()),
        ("chg-c", RollbackAction.NONE, (RollbackTrigger.RB4,)),
    ]
    assert report.digest() == DAILY_GOLDEN


def test_weekly_report_golden() -> None:
    report = build_weekly_report(
        at_ns=AT, changes=changes(), rollback_events=events(), rollback_decisions=decisions()
    )
    assert (report.window.start_ns, report.window.end_ns) == (WEEK_END - WEEK_NS, WEEK_END)
    assert ids(report.changes) == ["8", "6", "5", "2", "3", "4", "1"]
    assert ids(report.rollbacks.changes) == ["6", "1"]
    assert ids(report.degradations) == ["8", "4"]
    assert [row.change_ref for row in report.rollbacks.decisions] == ["chg-d", "chg-a", "chg-c"]
    assert report.digest() == WEEKLY_GOLDEN


def test_input_order_never_changes_the_report_bytes() -> None:
    reordered = build_report(
        ReportKind.DAILY,
        at_ns=AT,
        changes=changes()[::-1],
        rollback_events=events()[::-1],
        rollback_decisions=decisions()[::-1],
    )
    assert reordered.canonical_bytes() == daily().canonical_bytes()


def test_a_change_lands_in_every_section_its_tables_name() -> None:
    record = change("9", DAY_START, ChangeKind.ROLLBACK, ReasonCode.DECAY_OFF)
    assert sections_of(record) == {LearningSection.ROLLBACKS, LearningSection.DEGRADATIONS}
    report = build_daily_report(at_ns=AT, changes=(record,))
    assert ids(report.rollbacks.changes) == ids(report.degradations) == ["9"]
    empty = build_daily_report(at_ns=AT, changes=())
    assert empty.changes == empty.freezes == empty.promotions == empty.degradations == ()


# --- refusals -----------------------------------------------------------------------------------


def test_duplicate_or_foreign_rows_are_refused() -> None:
    with pytest.raises(ValueError, match="a change occurs once"):
        build_daily_report(at_ns=AT, changes=(*changes(), changes()[0]))
    with pytest.raises(ValueError, match="a rollback event occurs once"):
        build_daily_report(at_ns=AT, changes=(), rollback_events=(*events(), events()[0]))
    with pytest.raises(TypeError, match="native RollbackEvent"):
        build_daily_report(at_ns=AT, changes=(), rollback_events=((VEC_1, AT),))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="once per change and time"):
        build_daily_report(at_ns=AT, changes=(), rollback_decisions=(*decisions(), decisions()[0]))
    with pytest.raises(TypeError, match="native RollbackDecision"):
        TimedRollbackDecision(AT, "decision")  # type: ignore[arg-type]


def test_a_report_out_of_canonical_order_or_window_is_refused() -> None:
    report = daily()
    with pytest.raises(ValidationError, match="canonical order"):
        LearningReport.model_validate(report.model_copy(update={"changes": report.changes[::-1]}))
    with pytest.raises(ValidationError, match="FREEZES section lists exactly"):
        LearningReport.model_validate(report.model_copy(update={"freezes": ()}))
    outside = build_daily_report(at_ns=AT - DAY_NS, changes=changes())
    with pytest.raises(ValidationError, match="lies in the window"):
        LearningReport.model_validate(
            outside.model_copy(update={"changes": report.changes, "window": outside.window})
        )
