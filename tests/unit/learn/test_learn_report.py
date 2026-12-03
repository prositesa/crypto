"""LE11 learning reports: daily 00:15 UTC (M§50) and weekly Monday (M§51) windows and goldens.

The windows are checked against an independent calendar oracle (datetime, used only here; the
learn_* modules are forbidden it by test_learn_static). The report goldens are the expected
structure written out from the contract: every field of every row of every section, in canonical
order. The digest is checked against the sha256 of that structure's canonical bytes, computed in
the test, so no digest of a run is pasted here. Rollback decisions come from the real producer,
learn_rollback.rollback_triggers. Every control has a mutant that turns it RED (lesson 81).

These tests are UNRUN-PENDING-LINUX: they run only in the Linux legs (lesson 82).
"""

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import partial
from types import MappingProxyType
from typing import Any, Final

import pytest
from pydantic import ValidationError

from trader_domain import learn_report
from trader_domain.brain_pack import RegimeBucket
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily
from trader_domain.learn_adapt import (
    CellChange,
    CellKey,
    ChangePayload,
    ChangeRecord,
    EvidenceSnapshot,
    ParamChange,
    Proposer,
    RefChange,
    RuleState,
    SymbolChange,
)
from trader_domain.learn_report import (
    DAY_NS,
    KIND_DECIDES,
    KIND_SECTIONS,
    NO_EFFECT_KINDS,
    REASON_SECTIONS,
    REPORT_CUT_NS,
    WEEK_NS,
    LearningReport,
    LearningSection,
    ReportChange,
    ReportKind,
    ReportRollbackDecision,
    ReportWindow,
    RollbackSection,
    TimedRollbackDecision,
    build_daily_report,
    build_report,
    build_weekly_report,
    report_window,
    sections_of,
)
from trader_domain.learn_rollback import (
    TRIGGER_ORDER,
    MajorCondition,
    MajorCoverage,
    MajorDurationFact,
    MajorExecutionFact,
    MajorFacts,
    MajorPolicy,
    MajorProtectionFact,
    MajorSource,
    ProbationFacts,
    RollbackAction,
    RollbackDecision,
    RollbackEvent,
    RollbackPolicy,
    RollbackScope,
    RollbackTrigger,
    TriggerStatus,
    rollback_triggers,
)
from trader_domain.learn_seq import CusumState
from trader_domain.learn_vocab import ChangeKind, Direction, FreezeMode, LearnLayer, ReasonCode

D = Decimal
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


def refused(build: Callable[[], object]) -> str | None:
    """The refusal text when ``build`` is refused, None when it is accepted."""
    try:
        build()
    except ValidationError as error:
        return str(error)
    return None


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


# --- change rows --------------------------------------------------------------------------------

LINEAGE: Final = "lineage-a"
CELL: Final = CellKey(
    lineage_id=LINEAGE,
    family=ContractFamily.CRYPTO_PERPETUAL,
    regime_bucket=RegimeBucket.RANGE_NORMAL,
)
CELL_PLAIN: Final[dict[str, object]] = {
    "lineage_id": LINEAGE,
    "family": "CRYPTO_PERPETUAL",
    "regime_bucket": "RANGE_NORMAL",
}
WEIGHTS: Final = RefChange(slot="WEIGHTS", lineage_id=None, old="ws-old", new="ws-new")
WEIGHTS_PLAIN: Final[dict[str, object]] = {
    "kind": "REF",
    "slot": "WEIGHTS",
    "lineage_id": None,
    "old": "ws-old",
    "new": "ws-new",
}


@dataclass(frozen=True)
class Spec:
    """One fixture change, with the canonical (plain JSON) form of its scope written out."""

    effect_ns: int
    kind: ChangeKind
    reason: ReasonCode
    layer: LearnLayer
    direction: Direction
    scope: ChangePayload
    scope_plain: Mapping[str, object]


def weights_spec(effect_ns: int, kind: ChangeKind, reason: ReasonCode) -> Spec:
    return Spec(
        effect_ns, kind, reason, LearnLayer.BRAIN_WEIGHT, Direction.NEUTRAL, WEIGHTS, WEIGHTS_PLAIN
    )


def state_change(
    old_state: RuleState, new_state: RuleState, old: Decimal, new: Decimal
) -> CellChange:
    return CellChange(
        cell=CELL, field="STATE", old=old, new=new, old_state=old_state, new_state=new_state
    )


def state_plain(old_state: str, new_state: str, old: str, new: str) -> dict[str, object]:
    return {
        "kind": "CELL",
        "cell": CELL_PLAIN,
        "field": "STATE",
        "old": old,
        "new": new,
        "old_state": old_state,
        "new_state": new_state,
    }


SPECS: Final[dict[str, Spec]] = {
    "1": weights_spec(DAY_START + 5 * HOUR, ChangeKind.ROLLBACK, ReasonCode.ROLLBACK_CUSUM),
    "2": weights_spec(DAY_START + 1 * HOUR, ChangeKind.FREEZE, ReasonCode.USER_FREEZE),
    "3": Spec(
        DAY_START + 2 * HOUR,
        ChangeKind.EFFECT,
        ReasonCode.STRATEGY_PROMOTED,
        LearnLayer.STRATEGY_VERSION,
        Direction.LOOSEN,
        RefChange(slot="CHAMPION", lineage_id=LINEAGE, old="rv-old", new="rv-new"),
        {
            "kind": "REF",
            "slot": "CHAMPION",
            "lineage_id": LINEAGE,
            "old": "rv-old",
            "new": "rv-new",
        },
    ),
    "4": Spec(
        DAY_START + 2 * HOUR,
        ChangeKind.THROTTLE,
        ReasonCode.DECAY_THROTTLE,
        LearnLayer.RULE_STATE,
        Direction.TIGHTEN,
        state_change(RuleState.ACTIVE, RuleState.THROTTLED, D(1), D("0.5")),
        state_plain("ACTIVE", "THROTTLED", "1", "0.5"),
    ),
    "5": weights_spec(DAY_START, ChangeKind.EFFECT, ReasonCode.WEIGHT_SNAPSHOT),
    "6": weights_spec(DAY_START - 1, ChangeKind.ROLLBACK, ReasonCode.ROLLBACK_TRIP),
    "7": weights_spec(WEEK_END, ChangeKind.FREEZE, ReasonCode.USER_FREEZE),
    "8": Spec(
        WEEK_END - 3 * DAY_NS,
        ChangeKind.RETIRE,
        ReasonCode.STRATEGY_RETIRED,
        LearnLayer.RULE_STATE,
        Direction.TIGHTEN,
        state_change(RuleState.ACTIVE, RuleState.RETIRED, D(1), D(0)),
        state_plain("ACTIVE", "RETIRED", "1", "0"),
    ),
    "9": Spec(
        DAY_START + 3 * HOUR,
        ChangeKind.STAGE_FAIL,
        ReasonCode.PARAM_STEP_PROMOTED,
        LearnLayer.RULE_PARAM,
        Direction.LOOSEN,
        ParamChange(
            rule_version_id="rv_" + "1" * 26,
            new_rule_version_id="rv_" + "2" * 26,
            new_version_label="v1.1",
            name="threshold",
            old=D(10),
            new=D(11),
            predicted_frequency_before=None,
            predicted_frequency_after=None,
        ),
        {
            "kind": "PARAM",
            "rule_version_id": "rv_" + "1" * 26,
            "new_rule_version_id": "rv_" + "2" * 26,
            "new_version_label": "v1.1",
            "name": "threshold",
            "old": "10",
            "new": "11",
            "predicted_frequency_before": None,
            "predicted_frequency_after": None,
        },
    ),
    "A": Spec(
        DAY_START + 4 * HOUR,
        ChangeKind.RECOVER,
        ReasonCode.RECOVERY_PROBATION,
        LearnLayer.RULE_STATE,
        Direction.LOOSEN,
        state_change(RuleState.OFF, RuleState.PROBATION, D(0), D("0.5")),
        state_plain("OFF", "PROBATION", "0", "0.5"),
    ),
    "B": Spec(
        DAY_START + 6 * HOUR,
        ChangeKind.EXPIRE,
        ReasonCode.SYMBOL_THROTTLE,
        LearnLayer.SYMBOL_THROTTLE,
        Direction.LOOSEN,
        SymbolChange(symbol="BTCUSDT", old=D("0.5"), new=D(1), until_ns=DAY_START + 6 * HOUR),
        {
            "kind": "SYMBOL",
            "symbol": "BTCUSDT",
            "old": "0.5",
            "new": "1",
            "until_ns": DAY_START + 6 * HOUR,
        },
    ),
    "C": Spec(
        DAY_START + 7 * HOUR,
        ChangeKind.EFFECT,
        ReasonCode.REGIME_UP,
        LearnLayer.REGIME_PREFERENCE,
        Direction.LOOSEN,
        CellChange(
            cell=CELL, field="REGIME", old=D("0.5"), new=D(1), old_state=None, new_state=None
        ),
        {
            "kind": "CELL",
            "cell": CELL_PLAIN,
            "field": "REGIME",
            "old": "0.5",
            "new": "1",
            "old_state": None,
            "new_state": None,
        },
    ),
}
"""Change "7" lies at the end of both windows (excluded); "6" and "8" are in the week only. "B" is
the L7 SYMBOL_THROTTLE release at expiry (PLAN table 3.1 L7: 'expiry only'), with the L7 reason."""


def hashes(digit: str) -> tuple[str, str]:
    """Distinct before/after hashes per change, so a swapped or foreign hash is visible."""
    return "0" * 63 + digit.lower(), "f" * 63 + digit.lower()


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


def record(digit: str, spec: Spec) -> ChangeRecord:
    before, after = hashes(digit)
    return ChangeRecord(
        change_id="chg_" + digit * 26,
        release_id="release-observed",
        proposal_id="prp_" + digit * 26,
        kind=spec.kind,
        layer=spec.layer,
        scope=spec.scope,
        direction=spec.direction,
        before_hash=before,
        after_hash=after,
        reason_code=spec.reason,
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
        effect_ns=spec.effect_ns,
        cooldown_until_ns=spec.effect_ns,
        probation_until_ns=spec.effect_ns,
        armed_trigger_refs=(),
        freeze=FreezeMode.OFF,
        policy_hash=HASH,
        gate_verdict_ref=None,
        human_confirmation_ref=None,
    )


def single(kind: ChangeKind, reason: ReasonCode) -> ChangeRecord:
    """One change "D" at the start of the golden day."""
    return record("D", weights_spec(DAY_START, kind, reason))


def changes() -> tuple[ChangeRecord, ...]:
    return tuple(record(digit, spec) for digit, spec in SPECS.items())


def events() -> tuple[RollbackEvent, ...]:
    return (
        RollbackEvent(VEC_1, DAY_START + 3 * HOUR),
        RollbackEvent(VEC_1, DAY_START - 10 * DAY_NS),
        RollbackEvent(VEC_2, DAY_START + 4 * HOUR),
        RollbackEvent(VEC_2, WEEK_END + 1),
    )


# --- rollback decisions from the real producer --------------------------------------------------

SCOPE_PEER: Final = "chg-peer"
OTHER_SCOPE: Final = "chg-other"
EXECUTION: Final = "chg-exec"
SUBJECT: Final = "chg-subject"
H_THROTTLE: Final = D("14.0")
H_OFF: Final = D("20.0")
POLICY: Final = RollbackPolicy(
    policy_hash="cd" * 32,
    cost_ratio_max=D("1.5"),
    cost_min_fills=30,
    slip_cap_share_max=D("0.20"),
    brier_min_n_eff=D(50),
    ece_max=D("0.10"),
    freq_throttle=D(2),
    freq_rollback=D(3),
    flagged_share_max=D("0.30"),
)


def cusum(h: Decimal, score: Decimal) -> CusumState:
    return CusumState(
        reference_mean=D(0),
        sigma_ref=D(1),
        k=D("0.075"),
        h=h,
        upper=False,
        score=score,
        observations=200,
    )


HEALTHY: Final[dict[str, Any]] = {
    "layer": LearnLayer.RULE_PARAM,
    "direction": Direction.TIGHTEN,
    "in_probation": True,
    "human_pin": False,
    "scope_probation_loosens": (SCOPE_PEER,),
    "all_probation_loosens": (OTHER_SCOPE, SCOPE_PEER),
    "execution_changes_in_probation": (EXECUTION,),
    "paired_cs_upper_r": D("0.2"),
    "cusum_throttle": cusum(H_THROTTLE, D(1)),
    "cusum_off": cusum(H_OFF, D(1)),
    "drawdown_r": D("1.0"),
    "drawdown_p99_r": D("2.0"),
    "cost_ratio": D("1.0"),
    "cost_fills": 40,
    "slip_cap_hits": 5,
    "entries": 100,
    "scope_incidents": 0,
    "p4_trip_or_latch": False,
    "brier_skill_lcb": D("0.02"),
    "brier_n_eff": D(80),
    "ece": D("0.05"),
    "trades_24h": 10,
    "predicted_trades_24h": D(10),
    "probation_trades": 100,
    "flagged_trades": 10,
}
"""Every fact present and clear (RB3 and RB8 not applicable). The evaluated change is a TIGHTEN in
probation, so it is none of the LOOSENs RB6/RB7 roll back and no RB5 execution target."""


def evaluated(ref: str, **changes: Any) -> RollbackDecision:
    facts: dict[str, Any] = {**HEALTHY, "change_ref": ref, **changes}
    return rollback_triggers(ProbationFacts(**facts), policy=POLICY)


def decisions() -> tuple[TimedRollbackDecision, ...]:
    def at(offset_ns: int, ref: str, **changes: Any) -> TimedRollbackDecision:
        return TimedRollbackDecision(DAY_START + offset_ns, evaluated(ref, **changes))

    return (
        at(6 * HOUR, "chg-a", paired_cs_upper_r=D("-0.01")),
        at(7 * HOUR, "chg-b"),
        at(8 * HOUR, "chg-c", drawdown_r=None),
        at(-HOUR, "chg-d", paired_cs_upper_r=D("-0.01")),
        at(9 * HOUR, "chg-e", flagged_trades=31),
        at(10 * HOUR, "chg-f", p4_trip_or_latch=True),
        at(11 * HOUR, "chg-g", cost_ratio=D("1.51"), cost_fills=30),
    )


def daily() -> LearningReport:
    return build_daily_report(
        at_ns=AT, changes=changes(), rollback_events=events(), rollback_decisions=decisions()
    )


def weekly() -> LearningReport:
    return build_weekly_report(
        at_ns=AT, changes=changes(), rollback_events=events(), rollback_decisions=decisions()
    )


def ids(rows: tuple[object, ...]) -> list[str]:
    return [getattr(row, "change_id", "")[4:5] for row in rows]


def listed_in(report: LearningReport, digit: str) -> set[LearningSection]:
    return {
        section
        for section, listed in (
            (LearningSection.ROLLBACKS, report.rollbacks.changes),
            (LearningSection.FREEZES, report.freezes),
            (LearningSection.PROMOTIONS, report.promotions),
            (LearningSection.DEGRADATIONS, report.degradations),
        )
        if digit in ids(listed)
    }


# --- goldens: the expected structure written from the contract ----------------------------------


def expected_row(digit: str) -> dict[str, object]:
    """ReportChange: every field of the change, in its canonical JSON form."""
    spec = SPECS[digit]
    before, after = hashes(digit)
    return {
        "change_id": "chg_" + digit * 26,
        "proposal_id": "prp_" + digit * 26,
        "release_id": "release-observed",
        "effect_ns": spec.effect_ns,
        "kind": spec.kind.value,
        "layer": spec.layer.value,
        "direction": spec.direction.value,
        "reason_code": spec.reason.value,
        "scope": dict(spec.scope_plain),
        "before_hash": before,
        "after_hash": after,
    }


def rows(*digits: str) -> list[dict[str, object]]:
    return [expected_row(digit) for digit in digits]


def decision_row(ref: str, at_ns: int, **effects: object) -> dict[str, object]:
    """ReportRollbackDecision: a clear, complete decision unless ``effects`` say otherwise."""
    return {
        "change_ref": ref,
        "at_ns": at_ns,
        "component_action": "NONE",
        "fired": [],
        "missing": [],
        "rollback_refs": [],
        "revert_refs": [],
        "pause_clock": False,
        "raise_cost_model": False,
    } | effects


def expected_decisions(*, week: bool) -> list[dict[str, object]]:
    """chg-b is clear and complete, so it is never listed; chg-d lies in the week only."""
    week_only = [
        decision_row(
            "chg-d",
            DAY_START - HOUR,
            component_action="ROLLBACK",
            fired=["RB1"],
            rollback_refs=["chg-d"],
        )
    ]
    return [
        *(week_only if week else []),
        decision_row(
            "chg-a",
            DAY_START + 6 * HOUR,
            component_action="ROLLBACK",
            fired=["RB1"],
            rollback_refs=["chg-a"],
        ),
        decision_row("chg-c", DAY_START + 8 * HOUR, missing=["RB4"]),
        decision_row("chg-e", DAY_START + 9 * HOUR, fired=["RB10"], pause_clock=True),
        decision_row(
            "chg-f", DAY_START + 10 * HOUR, fired=["RB7"], rollback_refs=[OTHER_SCOPE, SCOPE_PEER]
        ),
        decision_row(
            "chg-g",
            DAY_START + 11 * HOUR,
            fired=["RB5"],
            rollback_refs=[EXECUTION],
            raise_cost_model=True,
        ),
    ]


def expected_rollback_rows() -> list[dict[str, object]]:
    """Actual events in the report window; historical vectors impose no extra hold."""
    return [
        {"vector_hash": VEC_1, "at_ns": DAY_START + 3 * HOUR},
        {"vector_hash": VEC_2, "at_ns": DAY_START + 4 * HOUR},
    ]


def expected_daily() -> dict[str, object]:
    events_rows = expected_rollback_rows()
    return {
        "kind": "DAILY",
        "window": {"kind": "DAILY", "start_ns": DAY_START, "end_ns": WEEK_END},
        "changes": rows("5", "2", "3", "4", "9", "A", "1", "B", "C"),
        "rollbacks": {
            "changes": rows("1"),
            "events": events_rows,
            "decisions": expected_decisions(week=False),
        },
        "freezes": rows("2"),
        "promotions": rows("3", "A", "B", "C"),
        "degradations": rows("4"),
    }


def expected_weekly() -> dict[str, object]:
    events_rows = expected_rollback_rows()
    return {
        "kind": "WEEKLY",
        "window": {"kind": "WEEKLY", "start_ns": WEEK_END - WEEK_NS, "end_ns": WEEK_END},
        "changes": rows("8", "6", "5", "2", "3", "4", "9", "A", "1", "B", "C"),
        "rollbacks": {
            "changes": rows("6", "1"),
            "events": events_rows,
            "decisions": expected_decisions(week=True),
        },
        "freezes": rows("2"),
        "promotions": rows("3", "A", "B", "C"),
        "degradations": rows("8", "4"),
    }


def check_golden(report: LearningReport, expected: dict[str, object]) -> None:
    assert json.loads(report.canonical_bytes()) == expected
    assert report.digest() == hashlib.sha256(canonical_bytes(expected)).hexdigest()


def test_daily_report_golden() -> None:
    check_golden(daily(), expected_daily())


def test_weekly_report_golden() -> None:
    check_golden(weekly(), expected_weekly())


def report_major_facts(*, missing: bool) -> MajorFacts:
    """Controlled original reducer inputs, not native MAJOR-source qualification."""
    observed_ns = DAY_START + 6 * HOUR

    def source(name: str) -> MajorSource:
        return MajorSource(
            source_ref="report-major-" + name,
            source_sha256=HASH,
            change_ref=SUBJECT,
            version_ref="report-major-version",
            observed_ns=observed_ns,
            available_ns=observed_ns + 1,
        )

    return MajorFacts(
        change_ref=SUBJECT,
        version_ref="report-major-version",
        as_of_ns=observed_ns + 1,
        protection=None
        if missing
        else MajorProtectionFact(source("protection"), MajorCondition.FAILED),
        execution=None
        if missing
        else MajorExecutionFact(
            source("execution"),
            MajorCoverage.COMPLETE,
            observed_ns - 30 * DAY_NS,
            observed_ns,
            observed_ns - 1,
        ),
        quorum=None
        if missing
        else MajorDurationFact(source("quorum"), MajorCondition.FAILED, observed_ns - 72 * HOUR),
        data_quality=None
        if missing
        else MajorDurationFact(source("dq"), MajorCondition.FAILED, observed_ns - 12 * HOUR),
    )


@pytest.mark.parametrize("missing", [False, True], ids=["major-fired", "major-missing"])
def test_original_major_rollback_decision_survives_daily_report_and_canonical_roundtrip(
    missing: bool,
) -> None:
    major = report_major_facts(missing=missing)
    minor_changes = (
        {"drawdown_r": None}
        if missing
        else {"paired_cs_upper_r": D("-0.01"), "cost_ratio": D("1.51"), "flagged_trades": 31}
    )
    facts = ProbationFacts(
        **(HEALTHY | {"change_ref": SUBJECT, "layer": LearnLayer.STRATEGY_VERSION} | minor_changes)
    )
    decision = rollback_triggers(
        facts,
        policy=POLICY,
        major=major,
        major_policy=MajorPolicy(POLICY.policy_hash, D(30), D(72), D(12)),
    )
    report = build_daily_report(
        at_ns=AT,
        changes=(),
        rollback_decisions=(TimedRollbackDecision(major.as_of_ns, decision),),
    )
    # The expected wire order is an independent literal, including MINOR rows
    # before the four additive MAJOR rows. No producer order table supplies it.
    row = (
        decision_row(
            SUBJECT,
            major.as_of_ns,
            missing=[
                "RB4",
                "MAJOR_PROTECTION_FAILURE",
                "MAJOR_EXECUTION_INCIDENT",
                "MAJOR_ROLE_QUORUM",
                "MAJOR_DATA_QUALITY",
            ],
        )
        if missing
        else decision_row(
            SUBJECT,
            major.as_of_ns,
            component_action="OFF",
            fired=[
                "RB1",
                "RB5",
                "RB10",
                "MAJOR_PROTECTION_FAILURE",
                "MAJOR_EXECUTION_INCIDENT",
                "MAJOR_ROLE_QUORUM",
                "MAJOR_DATA_QUALITY",
            ],
            rollback_refs=[EXECUTION, SUBJECT],
            pause_clock=True,
            raise_cost_model=True,
        )
    )
    expected: dict[str, object] = {
        "kind": "DAILY",
        "window": {"kind": "DAILY", "start_ns": DAY_START, "end_ns": WEEK_END},
        "changes": [],
        "rollbacks": {"changes": [], "events": [], "decisions": [row]},
        "freezes": [],
        "promotions": [],
        "degradations": [],
    }
    check_golden(report, expected)
    assert LearningReport.from_bytes(canonical_bytes(expected)) == report
    assert LearningReport.from_bytes(report.canonical_bytes()).canonical_bytes() == canonical_bytes(
        expected
    )
    assert ReportRollbackDecision.from_bytes(canonical_bytes(row)) == report.rollbacks.decisions[0]


def test_input_order_never_changes_the_report_bytes() -> None:
    reordered = build_report(
        ReportKind.DAILY,
        at_ns=AT,
        changes=changes()[::-1],
        rollback_events=events()[::-1],
        rollback_decisions=decisions()[::-1],
    )
    assert reordered.canonical_bytes() == daily().canonical_bytes()


PROJECTION_MUTANTS: Final[dict[str, Callable[[ReportChange], dict[str, object]]]] = {
    "swapped-hashes": lambda row: {"before_hash": row.after_hash, "after_hash": row.before_hash},
    "foreign-scope": lambda _row: {"scope": WEIGHTS},
    "foreign-proposal": lambda _row: {"proposal_id": "prp_" + "0" * 26},
}


@pytest.mark.parametrize("mutant", PROJECTION_MUTANTS)
def test_a_row_that_loses_what_changed_turns_the_golden_red(
    mutant: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = learn_report._report_change

    def projected(change: ChangeRecord) -> ReportChange:
        row = original(change)
        return row.model_copy(update=PROJECTION_MUTANTS[mutant](row))

    monkeypatch.setattr(learn_report, "_report_change", projected)
    with pytest.raises(AssertionError):
        check_golden(daily(), expected_daily())


# --- section tables -----------------------------------------------------------------------------


def members[T](table: Mapping[T, frozenset[LearningSection]]) -> dict[LearningSection, set[T]]:
    return {
        section: {key for key, sections in table.items() if section in sections}
        for section in LearningSection
    }


def test_the_section_tables_are_total_and_closed() -> None:
    assert set(KIND_SECTIONS) == set(ChangeKind)
    assert set(REASON_SECTIONS) == set(ReasonCode)
    used = set().union(*KIND_SECTIONS.values(), *REASON_SECTIONS.values())
    assert used == set(LearningSection)
    assert all(not KIND_SECTIONS[kind] for kind in NO_EFFECT_KINDS)
    assert all(KIND_SECTIONS[kind] for kind in KIND_DECIDES)
    assert not NO_EFFECT_KINDS & KIND_DECIDES


def test_the_section_tables_are_the_plan_reading() -> None:
    """Each move down is a degradation, and the ways back the tables give are promotions: PLAN 5.4
    for the L5 states, table 3.1 L6 for REGIME_UP, table 3.1 L7 ('expiry only') for EXPIRE, the L7
    release, and 5.9 for STRATEGY_PROMOTED. PIN, UNPIN and USER_PIN are freezes (PLAN 5.10: 'no
    learned change in that scope until unpinned', beside freeze, SAFE-HOLD, undo and restore)."""
    assert set(NO_EFFECT_KINDS) == {
        ChangeKind.PROPOSE,
        ChangeKind.STAGE_ENTER,
        ChangeKind.STAGE_PASS,
        ChangeKind.STAGE_FAIL,
    }
    assert set(KIND_DECIDES) == {ChangeKind.EXPIRE}
    assert members(KIND_SECTIONS) == {
        LearningSection.ROLLBACKS: {ChangeKind.ROLLBACK, ChangeKind.UNDO, ChangeKind.RESTORE},
        LearningSection.FREEZES: {
            ChangeKind.FREEZE,
            ChangeKind.UNFREEZE,
            ChangeKind.SAFE_HOLD,
            ChangeKind.SAFE_CLEAR,
            ChangeKind.PIN,
            ChangeKind.UNPIN,
        },
        LearningSection.PROMOTIONS: {ChangeKind.RECOVER, ChangeKind.EXPIRE},
        LearningSection.DEGRADATIONS: {
            ChangeKind.THROTTLE,
            ChangeKind.OFF,
            ChangeKind.DEMOTE,
            ChangeKind.RETIRE,
        },
    }
    assert members(REASON_SECTIONS) == {
        LearningSection.ROLLBACKS: {
            ReasonCode.ROLLBACK_PAIRED,
            ReasonCode.ROLLBACK_CUSUM,
            ReasonCode.ROLLBACK_INCIDENT,
            ReasonCode.ROLLBACK_TRIP,
            ReasonCode.ROLLBACK_RUNAWAY,
            ReasonCode.USER_UNDO,
            ReasonCode.USER_RESTORE,
        },
        LearningSection.FREEZES: {
            ReasonCode.USER_FREEZE,
            ReasonCode.USER_UNFREEZE,
            ReasonCode.SAFE_HOLD,
            ReasonCode.USER_PIN,
        },
        LearningSection.PROMOTIONS: {
            ReasonCode.RECOVERY_PROBATION,
            ReasonCode.PROBATION_PASSED,
            ReasonCode.PARAM_STEP_PROMOTED,
            ReasonCode.REGIME_UP,
            ReasonCode.STRATEGY_PROMOTED,
        },
        LearningSection.DEGRADATIONS: {
            ReasonCode.DECAY_THROTTLE,
            ReasonCode.DECAY_OFF,
            ReasonCode.FAST_BREAK_OFF,
            ReasonCode.REGIME_DOWN,
            ReasonCode.EXEC_THROTTLE,
            ReasonCode.SYMBOL_THROTTLE,
            ReasonCode.WEIGHT_SKILL_ALARM,
            ReasonCode.STRATEGY_DEMOTED,
            ReasonCode.STRATEGY_RETIRED,
        },
    }


# Each placement names its table, a kind and a reason, and the section expected. The other axis
# maps to no section, so the named table entry alone decides.
PLACEMENTS: Final[tuple[tuple[str, ChangeKind, ReasonCode, LearningSection], ...]] = (
    ("KIND_SECTIONS", ChangeKind.RECOVER, ReasonCode.WEIGHT_SNAPSHOT, LearningSection.PROMOTIONS),
    ("KIND_SECTIONS", ChangeKind.EXPIRE, ReasonCode.WEIGHT_SNAPSHOT, LearningSection.PROMOTIONS),
    (
        "REASON_SECTIONS",
        ChangeKind.EFFECT,
        ReasonCode.RECOVERY_PROBATION,
        LearningSection.PROMOTIONS,
    ),
    ("REASON_SECTIONS", ChangeKind.EFFECT, ReasonCode.REGIME_UP, LearningSection.PROMOTIONS),
    ("KIND_SECTIONS", ChangeKind.PIN, ReasonCode.WEIGHT_SNAPSHOT, LearningSection.FREEZES),
    ("KIND_SECTIONS", ChangeKind.UNPIN, ReasonCode.WEIGHT_SNAPSHOT, LearningSection.FREEZES),
    ("REASON_SECTIONS", ChangeKind.EFFECT, ReasonCode.USER_PIN, LearningSection.FREEZES),
)
PLACEMENT_IDS: Final = (
    "RECOVER",
    "EXPIRE",
    "RECOVERY_PROBATION",
    "REGIME_UP",
    "PIN",
    "UNPIN",
    "USER_PIN",
)


def check_placed(kind: ChangeKind, reason: ReasonCode, section: LearningSection) -> None:
    change = single(kind, reason)
    assert sections_of(change) == {section}
    report = build_daily_report(at_ns=AT, changes=(change,))
    assert ids(report.changes) == ["D"]
    assert listed_in(report, "D") == {section}


@pytest.mark.parametrize(("table", "kind", "reason", "section"), PLACEMENTS, ids=PLACEMENT_IDS)
def test_the_plan_places_each_recovery_the_symbol_release_and_the_pins(
    table: str, kind: ChangeKind, reason: ReasonCode, section: LearningSection
) -> None:
    assert table in {"KIND_SECTIONS", "REASON_SECTIONS"}
    check_placed(kind, reason, section)


@pytest.mark.parametrize(("table", "kind", "reason", "section"), PLACEMENTS, ids=PLACEMENT_IDS)
def test_the_unplaced_r3d_entry_turns_the_placement_red(
    table: str,
    kind: ChangeKind,
    reason: ReasonCode,
    section: LearningSection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key = kind if table == "KIND_SECTIONS" else reason
    unplaced = MappingProxyType({**getattr(learn_report, table), key: frozenset()})
    monkeypatch.setattr(learn_report, table, unplaced)
    with pytest.raises(AssertionError):
        check_placed(kind, reason, section)


# A row that took no effect, with a reason that alone would file it in a section.
NO_EFFECT_CASES: Final[tuple[tuple[ChangeKind, ReasonCode], ...]] = (
    (ChangeKind.STAGE_FAIL, ReasonCode.PARAM_STEP_PROMOTED),
    (ChangeKind.PROPOSE, ReasonCode.STRATEGY_PROMOTED),
    (ChangeKind.STAGE_ENTER, ReasonCode.ROLLBACK_PAIRED),
    (ChangeKind.STAGE_PASS, ReasonCode.DECAY_OFF),
)
NO_EFFECT_IDS: Final = ("STAGE_FAIL", "PROPOSE", "STAGE_ENTER", "STAGE_PASS")


def check_changes_only(kind: ChangeKind, reason: ReasonCode) -> None:
    assert REASON_SECTIONS[reason]
    change = single(kind, reason)
    assert not sections_of(change)
    report = build_daily_report(at_ns=AT, changes=(change,))
    assert ids(report.changes) == ["D"]
    assert not listed_in(report, "D")


@pytest.mark.parametrize(("kind", "reason"), NO_EFFECT_CASES, ids=NO_EFFECT_IDS)
def test_a_row_without_effect_goes_to_changes_only(kind: ChangeKind, reason: ReasonCode) -> None:
    check_changes_only(kind, reason)


@pytest.mark.parametrize(("kind", "reason"), NO_EFFECT_CASES, ids=NO_EFFECT_IDS)
def test_the_union_rule_files_it_by_reason(
    kind: ChangeKind, reason: ReasonCode, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutant: without the kind override (the r3d union) the row is filed by its reason."""
    monkeypatch.setattr(learn_report, "NO_EFFECT_KINDS", frozenset())
    with pytest.raises(AssertionError):
        check_changes_only(kind, reason)


# --- the L7 symbol throttle and its release -----------------------------------------------------


def symbol_pair() -> tuple[ChangeRecord, ChangeRecord]:
    """PLAN table 3.1 L7: a throttle add (m_symbol 1 to 0.5, TIGHTEN) and its release at expiry,
    fixture "B" (0.5 to 1, LOOSEN). Both carry the L7 reason SYMBOL_THROTTLE."""
    add = Spec(
        DAY_START + 5 * HOUR,
        ChangeKind.EFFECT,
        ReasonCode.SYMBOL_THROTTLE,
        LearnLayer.SYMBOL_THROTTLE,
        Direction.TIGHTEN,
        SymbolChange(symbol="BTCUSDT", old=D(1), new=D("0.5"), until_ns=DAY_START + 6 * HOUR),
        {},
    )
    return record("E", add), record("B", SPECS["B"])


def check_the_release_is_the_throttle_recovery() -> None:
    add, release = symbol_pair()
    assert REASON_SECTIONS[ReasonCode.SYMBOL_THROTTLE] == {LearningSection.DEGRADATIONS}
    assert sections_of(add) == {LearningSection.DEGRADATIONS}
    assert sections_of(release) == {LearningSection.PROMOTIONS}
    report = build_daily_report(at_ns=AT, changes=(release, add))
    assert ids(report.changes) == ["E", "B"]
    assert ids(report.degradations) == ["E"]
    assert ids(report.promotions) == ["B"]
    assert report.freezes == report.rollbacks.changes == ()


def test_the_symbol_release_is_the_recovery_of_its_throttle() -> None:
    check_the_release_is_the_throttle_recovery()


def test_the_reason_union_files_the_release_as_a_degradation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mutant: without the kind override the SYMBOL_THROTTLE reason is unioned in, so the release
    is listed as a degradation as well and the L7 degradation shows no clean recovery."""
    monkeypatch.setattr(learn_report, "KIND_DECIDES", frozenset())
    with pytest.raises(AssertionError):
        check_the_release_is_the_throttle_recovery()
    with pytest.raises(AssertionError):
        check_golden(daily(), expected_daily())


def test_the_expiry_as_a_degradation_turns_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mutant: the reading of r4c's first commit (96678d782): EXPIRE filed as a degradation."""
    misread = MappingProxyType(
        {**KIND_SECTIONS, ChangeKind.EXPIRE: frozenset({LearningSection.DEGRADATIONS})}
    )
    monkeypatch.setattr(learn_report, "KIND_SECTIONS", misread)
    with pytest.raises(AssertionError):
        check_the_release_is_the_throttle_recovery()
    with pytest.raises(AssertionError):
        check_golden(weekly(), expected_weekly())


def test_a_change_lands_in_every_section_its_tables_name() -> None:
    change = single(ChangeKind.ROLLBACK, ReasonCode.DECAY_OFF)
    assert sections_of(change) == {LearningSection.ROLLBACKS, LearningSection.DEGRADATIONS}
    report = build_daily_report(at_ns=AT, changes=(change,))
    assert ids(report.rollbacks.changes) == ids(report.degradations) == ["D"]
    empty = build_daily_report(at_ns=AT, changes=())
    assert empty.changes == empty.freezes == empty.promotions == empty.degradations == ()


# --- every fired rollback decision is listed ----------------------------------------------------

# For each trigger: the fact changes that fire it, its row action and scope, and the effects the
# listed row carries. The evaluated change is never the trigger's own target.
NON_TARGET: Final[
    dict[RollbackTrigger, tuple[dict[str, Any], RollbackAction, RollbackScope, dict[str, object]]]
] = {
    RollbackTrigger.RB5: (
        {"cost_ratio": D("1.51"), "cost_fills": 30},
        RollbackAction.ROLLBACK,
        RollbackScope.EXECUTION_CHANGES,
        {"rollback_refs": [EXECUTION], "raise_cost_model": True},
    ),
    RollbackTrigger.RB6: (
        {"scope_incidents": 1},
        RollbackAction.ROLLBACK,
        RollbackScope.SCOPE_PROBATION_LOOSENS,
        {"rollback_refs": [SCOPE_PEER]},
    ),
    RollbackTrigger.RB7: (
        {"p4_trip_or_latch": True},
        RollbackAction.ROLLBACK,
        RollbackScope.ALL_PROBATION_LOOSENS,
        {"rollback_refs": [OTHER_SCOPE, SCOPE_PEER]},
    ),
    RollbackTrigger.RB10: (
        {"flagged_trades": 31},
        RollbackAction.PAUSE_CLOCK,
        RollbackScope.PROBATION_CLOCK,
        {"pause_clock": True},
    ),
}


def check_listed_although_not_a_target(trigger: RollbackTrigger) -> None:
    facts, action, scope, effects = NON_TARGET[trigger]
    decision = evaluated(SUBJECT, **facts)
    fired = [row for row in decision.rows if row.status is TriggerStatus.FIRED]
    assert [(row.trigger, row.action, row.scope) for row in fired] == [(trigger, action, scope)]
    assert decision.component_action is RollbackAction.NONE
    assert decision.complete
    report = build_daily_report(
        at_ns=AT, changes=(), rollback_decisions=(TimedRollbackDecision(DAY_START, decision),)
    )
    assert [json.loads(row.canonical_bytes()) for row in report.rollbacks.decisions] == [
        decision_row(SUBJECT, DAY_START, fired=[trigger.value], **effects)
    ]


@pytest.mark.parametrize("trigger", tuple(NON_TARGET), ids=str)
def test_a_fired_trigger_is_listed_when_the_change_is_not_its_target(
    trigger: RollbackTrigger,
) -> None:
    check_listed_although_not_a_target(trigger)


def old_action_filter(row: ReportRollbackDecision) -> bool:
    """The r3d filter: listed only when the evaluated change's own action is not NONE, or when a
    fact is MISSING (the decision is incomplete)."""
    return row.component_action is not RollbackAction.NONE or bool(row.missing)


@pytest.mark.parametrize("trigger", tuple(NON_TARGET), ids=str)
def test_the_old_action_filter_hides_it(
    trigger: RollbackTrigger, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(learn_report, "_shown", old_action_filter)
    with pytest.raises(AssertionError):
        check_listed_although_not_a_target(trigger)


def check_a_clear_decision_is_never_listed() -> None:
    fired = learn_report._report_decision(
        TimedRollbackDecision(DAY_START, evaluated(SUBJECT, flagged_trades=31))
    )
    clear = learn_report._report_decision(TimedRollbackDecision(DAY_START, evaluated(SUBJECT)))
    assert (clear.fired, clear.missing, clear.component_action) == ((), (), RollbackAction.NONE)
    RollbackSection(changes=(), events=(), decisions=(fired,))
    message = refused(partial(RollbackSection, changes=(), events=(), decisions=(clear,)))
    assert message is not None
    assert "FIRED or MISSING trigger" in message


def test_a_clear_decision_is_never_listed() -> None:
    check_a_clear_decision_is_never_listed()


def test_a_section_that_lists_any_decision_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(learn_report, "_shown", lambda _row: True)
    with pytest.raises(AssertionError):
        check_a_clear_decision_is_never_listed()


# --- row coherence ------------------------------------------------------------------------------

ACTING_ROW: Final[dict[str, Any]] = {
    "change_ref": "chg-x",
    "at_ns": DAY_START,
    "component_action": RollbackAction.ROLLBACK,
    "fired": (RollbackTrigger.RB1,),
    "missing": (),
    "rollback_refs": ("chg-x",),
    "revert_refs": (),
    "pause_clock": False,
    "raise_cost_model": False,
}
INCOHERENT: Final[tuple[tuple[dict[str, Any], str], ...]] = (
    ({"fired": (RollbackTrigger.RB4, RollbackTrigger.RB1)}, "RB1..RB10 order"),
    ({"fired": (RollbackTrigger.RB1, RollbackTrigger.RB1)}, "RB1..RB10 order"),
    ({"missing": (RollbackTrigger.RB1,)}, "never both"),
    ({"rollback_refs": ("chg-y", "chg-x")}, "distinct and sorted"),
    ({"revert_refs": ("chg-x", "chg-x")}, "distinct and sorted"),
    ({"pause_clock": True}, "exactly when fired"),
    ({"raise_cost_model": True}, "exactly when fired"),
    ({"fired": (RollbackTrigger.RB1, RollbackTrigger.RB10)}, "exactly when fired"),
    ({"fired": (), "missing": (RollbackTrigger.RB4,)}, "only through a FIRED trigger"),
)


def check_incoherent_decisions_are_refused() -> None:
    ReportRollbackDecision(**ACTING_ROW)
    every_flag: dict[str, Any] = {
        "fired": (RollbackTrigger.RB1, RollbackTrigger.RB5, RollbackTrigger.RB10),
        "pause_clock": True,
        "raise_cost_model": True,
    }
    ReportRollbackDecision(**(ACTING_ROW | every_flag))
    for update, reason in INCOHERENT:
        message = refused(partial(ReportRollbackDecision, **(ACTING_ROW | update)))
        assert message is not None, update
        assert reason in message


def test_incoherent_decisions_are_refused() -> None:
    check_incoherent_decisions_are_refused()


def test_a_row_without_its_coherence_check_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(learn_report, "_decision_fault", lambda _row: None)
    with pytest.raises(AssertionError):
        check_incoherent_decisions_are_refused()


def check_a_report_change_is_typed() -> None:
    """The control reads the module's ReportChange and its own projection of change "5", so a
    loosened model in the module reaches it."""
    model = learn_report.ReportChange
    row = learn_report._report_change(record("5", SPECS["5"]))
    model.model_validate(row)
    cases: tuple[tuple[dict[str, object], str], ...] = (
        ({"scope": "WEIGHTS"}, "scope"),
        ({"scope": evidence()}, "scope"),
        ({"proposal_id": "chg_" + "5" * 26}, "proposal_id"),
        ({"before_hash": "A" * 64}, "before_hash"),
        ({"after_hash": "f" * 63}, "after_hash"),
    )
    for update, field in cases:
        message = refused(partial(model.model_validate, row.model_dump() | update))
        assert message is not None, update
        assert field in message


def test_a_report_change_is_typed() -> None:
    assert learn_report._report_change(record("5", SPECS["5"])) == daily().changes[0]
    check_a_report_change_is_typed()


class UntypedHashChange(ReportChange):
    """Mutant: ReportChange with its before and after hashes loosened to any string."""

    before_hash: str
    after_hash: str


def test_a_report_change_with_untyped_hashes_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(learn_report, "ReportChange", UntypedHashChange)
    with pytest.raises(AssertionError):
        check_a_report_change_is_typed()


# --- a decision under a HUMAN_PIN (PLAN 5.10) ---------------------------------------------------


def pinned_decisions() -> tuple[TimedRollbackDecision, TimedRollbackDecision]:
    """Two decisions from the real producer under a HUMAN_PIN, both with RB2's slow CUSUM above
    h_THROTTLE in probation: chg-pin-a also has RB1 FIRED (hard), chg-pin-b nothing else."""
    alarm = cusum(H_THROTTLE, D(15))
    return (
        TimedRollbackDecision(
            DAY_START,
            evaluated(
                "chg-pin-a", human_pin=True, paired_cs_upper_r=D("-0.01"), cusum_throttle=alarm
            ),
        ),
        TimedRollbackDecision(
            DAY_START + HOUR, evaluated("chg-pin-b", human_pin=True, cusum_throttle=alarm)
        ),
    )


def check_the_pinned_decision_golden() -> None:
    both, soft_only = pinned_decisions()
    assert [row.status for row in both.decision.rows[:2]] == [
        TriggerStatus.FIRED,
        TriggerStatus.SUSPENDED,
    ]
    assert both.decision.suspended == soft_only.decision.suspended == (RollbackTrigger.RB2,)
    assert soft_only.decision.complete
    report = build_daily_report(at_ns=AT, changes=(), rollback_decisions=(soft_only, both))
    assert [json.loads(row.canonical_bytes()) for row in report.rollbacks.decisions] == [
        decision_row(
            "chg-pin-a",
            DAY_START,
            component_action="ROLLBACK",
            fired=["RB1"],
            rollback_refs=["chg-pin-a"],
        )
    ]


def test_a_pinned_decision_lists_rb1_and_never_the_suspended_rb2() -> None:
    check_the_pinned_decision_golden()


@pytest.mark.parametrize("field", ["fired", "missing"])
def test_a_suspended_trigger_filed_as_fired_or_missing_turns_red(
    field: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mutant: the report files each SUSPENDED trigger among the fired (or the missing) ones."""
    original = learn_report._report_decision

    def misfiled(item: TimedRollbackDecision) -> ReportRollbackDecision:
        row = original(item)
        listed = {*getattr(row, field), *item.decision.suspended}
        return row.model_copy(
            update={field: tuple(trigger for trigger in TRIGGER_ORDER if trigger in listed)}
        )

    monkeypatch.setattr(learn_report, "_report_decision", misfiled)
    with pytest.raises(AssertionError):
        check_the_pinned_decision_golden()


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
