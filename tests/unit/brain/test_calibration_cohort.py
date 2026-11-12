"""New lineage controls over original typed schemas and synthetic literal facts.

No fit/scoring/evaluation, real journal export, model, account or runtime evidence.
"""

import ast
import hashlib
import inspect
import traceback
import warnings
from collections import Counter
from collections.abc import Callable
from dataclasses import FrozenInstanceError, fields, is_dataclass
from decimal import Decimal
from typing import cast

import pytest

from tests.unit.brain.pack_builders import (
    ACCOUNT,
    AS_OF_MS,
    CYCLE,
    evidence_pack,
    forecast_answer,
    symbol_facts,
    text,
)
from trader_domain import brain_calibration_cohort as cohort
from trader_domain.brain_calibration_cohort import (
    CohortAudit,
    CohortContractError,
    reduce_original_calibration_records,
)
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import DecisionSource, OutcomeKind
from trader_domain.brain_ids import decision_id_of, episode_id_of, label_id_of, request_id_of
from trader_domain.brain_outputs import AbstainReason, DecisionAction, ForecastStatus, ForecastV1
from trader_domain.brain_pack import EvidencePack, OutcomeClass, SelfReview
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallRecord,
    BarrierPart,
    BrainRecord,
    CheckpointRecord,
    CheckpointRecordV2,
    CheckStatus,
    CycleFinishedRecord,
    CycleFinishState,
    CycleStartedRecord,
    CycleStartedRecordV2,
    DayAnchorRecord,
    DecisionMode,
    DecisionRecord,
    DirectionPart,
    ForecastCall,
    JournalEntry,
    JournalKindCount,
    JournalRecord,
    KindCount,
    LabelKind,
    OutcomeLabelRecord,
    OutcomeView,
    PredictionRecord,
    RecordKind,
    VoteView,
)
from trader_domain.brain_scoring import ScoreCell
from trader_domain.brain_targets import LabelStatus, VoidReason
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    CallUsage,
)
from trader_domain.canonical_json import canonical_sha256

PROVIDER = ProviderId.CLAUDE_CLI
MODEL = "public-model"
AT = AS_OF_MS * 1_000_000
CANARY = "PUBLIC_SYNTHETIC_COHORT_CANARY_01a16039"
OTHER_ACCOUNT = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"


def source_records(
    pack: EvidencePack | None = None,
) -> tuple[EvidencePack, tuple[BrainRecord, ...]]:
    pack = evidence_pack() if pack is None else pack
    req = request_id_of(CYCLE, Role.FORECASTER, PROVIDER, 0)
    raw = text(forecast_answer(pack))
    result = BrainCallResult(
        request_id=req,
        outcome=CallOutcome.OK,
        reason=None,
        detail_code=None,
        provider_id=PROVIDER,
        account_id=ACCOUNT,
        model=MODEL,
        model_reported=None,
        cli_version="2.1.292",
        output_json=raw,
        output_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        started_utc_ns=AT,
        received_utc_ns=AT + 1,
        latency_ms=1,
        usage=CallUsage(
            input_tokens=None,
            cached_input_tokens=None,
            output_tokens=None,
            reasoning_tokens=None,
            cost_usd_estimate=None,
        ),
        exit_code=0,
        signal=None,
        stderr_sha256=None,
        quota_until_utc_ns=None,
        lockdown_ok=True,
    )
    cycle = CycleStartedRecord(
        at_utc_ns=AT,
        cycle_id=CYCLE,
        boundary_exch_ms=AS_OF_MS,
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        symbols=pack.symbol_names(),
        providers=(PROVIDER,),
    )
    call = AiCallRecord(
        at_utc_ns=AT + 2,
        request_id=req,
        cycle_id=CYCLE,
        episode_id=None,
        symbol=None,
        role=Role.FORECASTER,
        purpose=CallPurpose.DECISION,
        round_no=0,
        attempt=0,
        output_schema_id="brain.forecast.v1",
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        prompt_sha256="a" * 64,
        deadline_utc_ns=AT + 10,
        result=result,
        check=CheckStatus.PARSED,
        check_reason=None,
        check_message=None,
    )
    row = ForecastV1.model_validate_json(raw).forecasts[0]
    prediction = PredictionRecord.of_row(
        row,
        ForecastCall(
            CYCLE,
            req,
            PROVIDER,
            ACCOUNT,
            MODEL,
            Role.FORECASTER,
            pack.pack_ref,
            AS_OF_MS,
            AS_OF_MS + 4_000,
        ),
        at_utc_ns=AT + 3,
    )
    label = OutcomeLabelRecord(
        at_utc_ns=AT + 4,
        label_id=label_id_of(prediction.prediction_id, 3600, 1),
        subject_id=prediction.prediction_id,
        horizon_s=3600,
        target_version=1,
        label_kind=LabelKind.DIRECTION,
        status=LabelStatus.RESOLVED,
        void_reason=None,
        ready_ms=AS_OF_MS + 3_780_000,
        direction=DirectionPart(
            outcome=OutcomeClass.UP,
            log_return=Decimal("0.004987542"),
            p_ref=Decimal(67000),
            p_end=Decimal(67335),
            ref_open_ms=AS_OF_MS + 60_000,
            end_ms=AS_OF_MS + 3_660_000,
        ),
        barrier=None,
    )
    return pack, (cycle, call, prediction, label)


def cell(*, horizon: int = 3600, major: int = 2, target: int = 1) -> ScoreCell:
    return ScoreCell(
        provider=PROVIDER,
        model_id=MODEL,
        cli_major=major,
        role=Role.FORECASTER,
        target_version=target,
        horizon_s=horizon,
    )


def chained(records: tuple[JournalRecord, ...]) -> tuple[tuple[bytes, ...], str]:
    lines, previous = [], GENESIS_HASH
    for record in records:
        entry = JournalEntry.seal(previous, record)
        lines.append(entry.line())
        previous = entry.record_hash
    return tuple(lines), previous


def audit(
    records: tuple[JournalRecord, ...],
    packs: tuple[EvidencePack, ...],
    *,
    declared: ScoreCell | None = None,
    cutoff: int = AT + 100,
) -> CohortAudit:
    lines, head = chained(records)
    return reduce_original_calibration_records(
        lines,
        packs,
        expected_head_sha256=head,
        cell=cell() if declared is None else declared,
        cutoff_utc_ns=cutoff,
    )


def private_refusal(action: Callable[[], object], code: str) -> CohortContractError:
    with pytest.raises(CohortContractError) as caught:
        action()
    error = caught.value
    assert error.code == code
    assert str(error) == "cohort audit refused: " + code
    assert error.__context__ is None
    assert error.__cause__ is None
    assert CANARY not in "".join(traceback.format_exception(error))
    tb, found = error.__traceback__, False
    while tb is not None:
        if tb.tb_frame.f_code.co_filename == cohort.__file__:
            found = True
            local = tb.tb_frame.f_locals
            for name in (
                "lines",
                "packs",
                "expected_head_sha256",
                "cell",
                "cutoff_utc_ns",
                "entries",
                "held_cell",
                "cutoff",
                "head",
                "error",
            ):
                assert name not in local or local[name] is None
            assert CANARY not in repr(local)
        tb = tb.tb_next
    assert found
    return error


def count(result: CohortAudit, unit: str, name: str) -> int:
    return next((row.count for row in result.coverage if (row.unit, row.name) == (unit, name)), 0)


def test_original_typed_chain_join_and_explicit_denominators() -> None:
    pack, records = source_records()
    result = audit(records, (pack,))
    obs = result.observations[0]
    facts = dict(obs.facts)
    assert {
        "TIMING_UNQUALIFIED",
        "CLI_MAJOR_UNQUALIFIED",
        "ROLE_VISIBLE_INPUT_UNQUALIFIED",
        "LABEL_RESOLVED",
    } <= set(obs.flags)
    assert facts["probability_percentages"] == (40, 35, 25)
    assert facts["climatology_counts"] == (200, 300, 220)
    assert facts["cli_version"] == "2.1.292"
    assert facts["prediction_at_utc_ns"] == AT + 3
    assert facts["as_of_exch_ms"] == AS_OF_MS
    assert facts["receipt_exch_ms"] == AS_OF_MS + 4000
    assert facts["label_ready_ms"] == AS_OF_MS + 3_780_000
    assert facts["recorded_outcome"] == "UP"
    assert facts["recorded_check"] == "PARSED"
    assert (
        len(obs.prediction_refs)
        == len(obs.call_refs)
        == len(obs.cycle_refs)
        == len(obs.label_refs)
        == 1
    )
    assert count(result, "raw_lines", "all") == 4
    assert count(result, "logical_groups", "all") == 4
    assert count(result, "prediction_groups", "observations") == 1
    assert count(result, "call_attempt_groups", "all") == 1
    assert count(result, "label_groups", "all") == 1
    assert result.groups[0].body_hashes == (
        canonical_sha256(cast("AiCallRecord", records[1]).body()),
    )
    assert result.requested_scopes[0].flags == ("REQUESTED_SCOPE_NOT_COMPLETION_PROOF",)
    assert dict(result.requested_scopes[0].facts)["symbols"] == ("BTCUSDT", "ETHUSDT")
    assert result.head_sha256 == chained(records)[1]
    assert result.sha256() == canonical_sha256(result.view())


@pytest.mark.parametrize(
    ("horizon", "probabilities", "climatology"),
    [
        (3600, (40, 35, 25), (200, 300, 220)),
        (14400, (45, 25, 30), (50, 80, 50)),
    ],
)
def test_only_original_h1_h4_fact_fields(
    horizon: int, probabilities: tuple[int, ...], climatology: tuple[int, ...]
) -> None:
    pack, records = source_records()
    facts = dict(audit(records, (pack,), declared=cell(horizon=horizon)).observations[0].facts)
    assert facts["probability_percentages"] == probabilities
    assert facts["climatology_counts"] == climatology


def test_900_has_no_forecast_or_climatology_substitution() -> None:
    pack, records = source_records()
    obs = audit(records, (pack,), declared=cell(horizon=900)).observations[0]
    assert "UNSUPPORTED_FORECAST_HORIZON" in obs.flags
    assert "probability_percentages" not in dict(obs.facts)
    assert "climatology_counts" not in dict(obs.facts)
    assert "TIMING_UNQUALIFIED" in obs.flags
    assert "CLI_MAJOR_UNQUALIFIED" in obs.flags


@pytest.mark.parametrize("version", ["0", "v2.1.292", "unknown_version", "2.1.292", "2026.10.22"])
def test_generic_recorded_version_is_never_qualified_major(version: str) -> None:
    pack, records = source_records()
    call = cast("AiCallRecord", records[1])
    changed_call = call.model_copy(
        update={"result": call.result.model_copy(update={"cli_version": version})}
    )
    result = audit((records[0], changed_call, *records[2:]), (pack,), declared=cell(major=999))
    obs = result.observations[0]
    assert dict(obs.facts)["cli_version"] == version
    assert "CLI_MAJOR_UNQUALIFIED" in obs.flags
    assert "cli_major" not in dict(obs.facts)
    assert dict(result.declared_cell)["cli_major"] == 999


def test_all_same_market_full_pack_variants_are_preserved_under_permutation() -> None:
    pack, records = source_records()
    review = SelfReview(
        invalid_outputs="INSUFFICIENT_DATA",
        late_answers="INSUFFICIENT_DATA",
        calibration="INSUFFICIENT_DATA",
        confident_misses="INSUFFICIENT_DATA",
        lessons="INSUFFICIENT_DATA",
    )
    other = EvidencePack.seal(
        as_of_exch_ms=pack.as_of_exch_ms, symbols=pack.symbols, self_review=review
    )
    assert other.content_sha256() == pack.content_sha256()
    assert other.pack_ref == pack.pack_ref
    first, second = audit(records, (pack, other, pack)), audit(records, (other, pack, pack))
    assert first == second
    assert first.sha256() == second.sha256()
    assert len(first.packs) == 2
    assert count(first, "pack_inputs", "submitted") == 3
    assert set(first.observations[0].pack_variant_hashes) == {p.full_sha256 for p in first.packs}
    assert dict(first.observations[0].facts)["climatology_counts"] == (200, 300, 220)


@pytest.mark.parametrize("case", ["missing", "wrong-market", "missing-stats"])
def test_missing_climatology_never_gets_uniform_or_current_data(case: str) -> None:
    packs: tuple[EvidencePack, ...]
    if case == "missing-stats":
        pack = evidence_pack(
            symbol_facts(with_stats=False), symbol_facts("ETHUSDT", "2500", with_stats=False)
        )
        pack, records = source_records(pack)
        packs = (pack,)
        expected = "MISSING_CLIMATOLOGY"
    else:
        pack, records = source_records()
        packs = (
            ()
            if case == "missing"
            else (EvidencePack.seal(as_of_exch_ms=AS_OF_MS + 1, symbols=pack.symbols),)
        )
        expected = "MISSING_PACK"
    obs = audit(records, packs).observations[0]
    assert expected in obs.flags
    assert "climatology_counts" not in dict(obs.facts)


@pytest.mark.parametrize(
    ("case", "flag"),
    [
        ("account", "CALL_IDENTITY_MISMATCH"),
        ("model", "CALL_IDENTITY_MISMATCH"),
        ("schema", "CALL_NOT_PARSED_DECISION"),
        ("check", "CALL_NOT_PARSED_DECISION"),
        ("purpose", "CALL_NOT_PARSED_DECISION"),
        ("pack", "CALL_PACK_MISMATCH"),
        ("deadline", "CALL_AFTER_DEADLINE"),
    ],
)
def test_call_join_obligations(case: str, flag: str) -> None:
    pack, records = source_records()
    call = cast("AiCallRecord", records[1])
    if case in {"account", "model"}:
        field, value = (
            ("account_id", OTHER_ACCOUNT) if case == "account" else ("model", "other-model")
        )
        call = call.model_copy(update={"result": call.result.model_copy(update={field: value})})
    elif case == "schema":
        call = call.model_copy(update={"output_schema_id": "brain.advisor.v1"})
    elif case == "check":
        call = call.model_copy(
            update={"check": CheckStatus.ABSTAIN, "check_reason": BrainReason.INVALID_OUTPUT}
        )
    elif case == "purpose":
        call = call.model_copy(
            update={
                "purpose": CallPurpose.PROBE,
                "pack_sha256": None,
                "pack_ref": None,
                "check": CheckStatus.NOT_CHECKED,
            }
        )
    elif case == "pack":
        other = EvidencePack.seal(as_of_exch_ms=AS_OF_MS + 1, symbols=pack.symbols)
        call = call.model_copy(
            update={"pack_sha256": other.content_sha256(), "pack_ref": other.pack_ref}
        )
    else:
        call = call.model_copy(update={"deadline_utc_ns": AT})
    obs = audit((records[0], call, *records[2:]), (pack,)).observations[0]
    assert flag in obs.flags
    assert "TIMING_UNQUALIFIED" in obs.flags


@pytest.mark.parametrize(
    ("case", "flag"),
    [
        ("provider", "CYCLE_MEMBERSHIP_MISMATCH"),
        ("symbol", "CYCLE_MEMBERSHIP_MISMATCH"),
        ("as-of", "CYCLE_CONTEXT_MISMATCH"),
        ("missing-cycle", "MISSING_CYCLE"),
        ("missing-call", "MISSING_ACCEPTED_CALL"),
    ],
)
def test_cycle_and_accepted_call_membership(case: str, flag: str) -> None:
    pack, records = source_records()
    rows = list(records)
    if case == "provider":
        rows[0] = rows[0].model_copy(update={"providers": (ProviderId.AGY_CLI,)})
    elif case == "symbol":
        rows[0] = rows[0].model_copy(update={"symbols": ("ETHUSDT",)})
    elif case == "as-of":
        rows[2] = rows[2].model_copy(update={"as_of_exch_ms": AS_OF_MS + 1})
    elif case == "missing-cycle":
        rows.pop(0)
    else:
        rows.pop(1)
    assert flag in audit(tuple(rows), (pack,)).observations[0].flags


def repair_attempts() -> tuple[EvidencePack, tuple[BrainRecord, ...]]:
    pack, records = source_records()
    call = cast("AiCallRecord", records[1])
    failed = call.model_copy(
        update={
            "result": call.result.model_copy(
                update={
                    "outcome": CallOutcome.ABSTAIN,
                    "reason": BrainReason.TIMEOUT,
                    "output_json": None,
                    "output_sha256": None,
                }
            ),
            "check": CheckStatus.NOT_CHECKED,
        }
    )
    req = request_id_of(CYCLE, Role.FORECASTER, PROVIDER, 1)
    accepted = call.model_copy(
        update={
            "attempt": 1,
            "request_id": req,
            "result": call.result.model_copy(update={"request_id": req}),
        }
    )
    prediction = records[2].model_copy(update={"request_id": req})
    return pack, (records[0], failed, accepted, prediction, records[3])


def test_actual_prediction_selects_accepted_repair_attempt_only() -> None:
    pack, records = repair_attempts()
    result = audit(records, (pack,))
    obs = result.observations[0]
    assert dict(obs.facts)["call_attempt"] == 1
    assert "CALL_NOT_PARSED_DECISION" not in obs.flags
    assert len(result.observations) == 1
    assert len(result.call_attempts) == 2
    failed = next(c for c in result.call_attempts if "TECHNICAL_OR_REJECTED_ATTEMPT" in c.flags)
    assert "UNREFERENCED_CALL_ATTEMPT" in failed.flags
    assert obs.call_refs[0].record_hash != failed.refs[0].record_hash


@pytest.mark.parametrize("index", [0, 1, 2, 3])
def test_identical_complete_bodies_deduplicate_with_all_refs(index: int) -> None:
    pack, records = source_records()
    result = audit((*records, records[index]), (pack,))
    assert len(result.groups) == 4
    assert len(result.observations) == 1
    group = next(g for g in result.groups if len(g.refs) == 2)
    assert not group.ambiguous
    assert len(group.body_hashes) == 1
    assert count(result, "repeated_record_refs", "beyond_first_body") == 1
    assert group.refs[0].record_hash != group.refs[1].record_hash


@pytest.mark.parametrize(
    ("index", "flag"),
    [
        (0, "AMBIGUOUS_CYCLE"),
        (1, "AMBIGUOUS_CALL"),
        (2, "AMBIGUOUS_PREDICTION"),
        (3, "AMBIGUOUS_LABEL"),
    ],
)
def test_any_body_difference_including_record_utc_is_ambiguous(index: int, flag: str) -> None:
    pack, records = source_records()
    conflict = records[index].model_copy(update={"at_utc_ns": AT + 1000})
    result = audit((*records, conflict), (pack,), cutoff=AT + 100)
    assert flag in result.observations[0].flags
    assert count(result, "logical_groups", "ambiguous") == 1
    assert count(result, "raw_lines", "all") == 5
    assert "AFTER_CUTOFF" in result.source_refs[-1].flags


def barrier(label: OutcomeLabelRecord) -> OutcomeLabelRecord:
    part = BarrierPart(
        outcome=None,
        scored_as=None,
        ambiguous=False,
        fill_open_ms=None,
        fill_price=None,
        exit_open_ms=None,
        r_multiple=None,
        mfe_r=None,
        mae_r=None,
    )
    return label.model_copy(
        update={
            "label_kind": LabelKind.BARRIER,
            "status": LabelStatus.EXCLUDED_LATE,
            "direction": None,
            "barrier": part,
        }
    )


def test_label_kind_conflict_before_kind_and_cutoff_filters() -> None:
    pack, records = source_records()
    label = cast("OutcomeLabelRecord", records[3])
    clash = barrier(label).model_copy(update={"at_utc_ns": AT + 1000})
    assert clash.label_id == label.label_id
    result = audit((*records, clash), (pack,), cutoff=AT + 100)
    obs = result.observations[0]
    assert "AMBIGUOUS_LABEL" in obs.flags
    assert "MISSING_LABEL" in obs.flags
    assert "recorded_outcome" not in dict(obs.facts)
    variants = dict(result.labels[0].facts)["recorded_variants"]
    assert type(variants) is tuple
    assert len(variants) == 2
    assert {dict(cast("tuple[tuple[str, object], ...]", v))["kind"] for v in variants} == {
        "DIRECTION",
        "BARRIER",
    }
    assert len(obs.label_refs) == 2


def test_two_account_variants_never_become_two_predictions() -> None:
    pack, records = source_records()
    conflict = records[2].model_copy(update={"account_id": OTHER_ACCOUNT})
    result = audit((*records, conflict), (pack,))
    assert len(result.observations) == 1
    assert "AMBIGUOUS_PREDICTION" in result.observations[0].flags
    assert result.observations[0].facts == ()


@pytest.mark.parametrize("status", [LabelStatus.VOID, LabelStatus.EXCLUDED_LATE])
def test_original_final_label_dispositions_remain_distinct(status: LabelStatus) -> None:
    pack, records = source_records()
    label = cast("OutcomeLabelRecord", records[3])
    part = cast("DirectionPart", label.direction).model_copy(
        update={"outcome": None, "log_return": None, "p_ref": None, "p_end": None}
    )
    label = label.model_copy(
        update={
            "status": status,
            "direction": part,
            "void_reason": VoidReason.UNRESOLVED if status is LabelStatus.VOID else None,
        }
    )
    obs = audit((*records[:3], label), (pack,)).observations[0]
    assert "LABEL_" + status.value in obs.flags
    assert dict(obs.facts)["recorded_outcome"] is None


def test_missing_label_never_becomes_pending_or_void() -> None:
    pack, records = source_records()
    result = audit(records[:3], (pack,))
    assert "MISSING_LABEL" in result.observations[0].flags
    assert result.labels == ()
    assert not (
        {"LABEL_PENDING", "LABEL_VOID", "LABEL_RESOLVED"} & set(result.observations[0].flags)
    )


def test_wrong_kind_horizon_target_are_covered_without_substitution() -> None:
    pack, records = source_records()
    label = cast("OutcomeLabelRecord", records[3])
    other = label.model_copy(
        update={"horizon_s": 14400, "label_id": label_id_of(label.subject_id, 14400, 1)}
    )
    target = label.model_copy(
        update={"target_version": 2, "label_id": label_id_of(label.subject_id, 3600, 2)}
    )
    result = audit((*records[:3], barrier(label), other, target), (pack,))
    assert {
        "WRONG_LABEL_KIND",
        "OTHER_LABEL_HORIZON",
        "OTHER_LABEL_TARGET",
        "MISSING_LABEL",
    } <= set(result.observations[0].flags)
    assert len(result.labels) == 3
    assert len(result.observations[0].label_refs) == 3


def test_orphan_technical_attempts_and_conflicting_labels_stay_visible() -> None:
    pack, records = repair_attempts()
    label = cast("OutcomeLabelRecord", records[-1])
    result = audit((records[0], records[1], label, barrier(label)), (pack,))
    assert result.observations == ()
    assert len(result.call_attempts) == 1
    assert {"TECHNICAL_OR_REJECTED_ATTEMPT", "UNREFERENCED_CALL_ATTEMPT"} <= set(
        result.call_attempts[0].flags
    )
    assert {"AMBIGUOUS_RECORD", "ORPHAN_LABEL"} <= set(result.labels[0].flags)
    assert count(result, "overlapping_label_flags", "ORPHAN_LABEL") == 1
    assert count(result, "raw_lines", "all") == 4


def test_every_original_time_axis_is_unqualified_even_aligned_and_aftercut() -> None:
    pack, records = source_records()
    cutoff = AT + 3
    result = audit(records, (pack,), cutoff=cutoff)
    obs = result.observations[0]
    assert "TIMING_UNQUALIFIED" in obs.flags
    assert "AFTER_CUTOFF" in obs.flags
    facts = dict(obs.facts)
    assert facts["label_at_utc_ns"] == cutoff + 1
    assert facts["label_ready_ms"] == AS_OF_MS + 3_780_000
    assert all(key != "resolved_ms" for key in facts)
    assert "AFTER_CUTOFF" not in result.source_refs[2].flags
    assert "AFTER_CUTOFF" in result.source_refs[3].flags


def test_utc_backstep_and_day_boundary_ns_are_retained() -> None:
    pack, records = source_records()
    day = 86_400_000_000_000
    rows = tuple(
        record.model_copy(update={"at_utc_ns": at})
        for record, at in zip(records, (day - 1, day + 1, day, day + 2), strict=True)
    )
    result = audit(rows, (pack,), cutoff=day)
    assert result.source_refs[0].flags == ()
    assert result.source_refs[1].flags == ("AFTER_CUTOFF",)
    assert result.source_refs[2].flags == ("UTC_BACKSTEP",)
    assert {"AFTER_CUTOFF", "UTC_BACKSTEP", "TIMING_UNQUALIFIED"} <= set(
        result.observations[0].flags
    )


def test_anchor_checkpoint_claims_are_only_metadata() -> None:
    pack, records = source_records()
    anchor = DayAnchorRecord(
        at_utc_ns=AT, utc_day=1, previous_last_hash="f" * 64, previous_records=1234
    )
    checkpoint = CheckpointRecord(
        at_utc_ns=AT + 10,
        utc_day=99,
        records=1,
        kind_counts=(KindCount(kind=RecordKind.AI_CALL, count=1),),
        state_sha256="b" * 64,
    )
    result = audit((anchor, *records, checkpoint), (pack,))
    assert len(result.markers) == 2
    assert all("METADATA_NOT_QUALIFICATION" in m.flags for m in result.markers)
    assert dict(result.markers[0].facts)["previous_records"] == 1234
    assert dict(result.markers[1].facts)["kind_counts"] == (("AI_CALL", 1),)
    assert "TIMING_UNQUALIFIED" in result.observations[0].flags
    assert count(result, "raw_lines", "all") == 6


@pytest.mark.parametrize(
    "case", ["noncanonical", "broken-link", "wrong-order", "malformed-aftercut"]
)
def test_full_chain_refused_before_any_cutoff_salvage(case: str) -> None:
    pack, records = source_records()
    lines, head = chained(records)
    if case == "noncanonical":
        lines = (lines[0] + b" ", *lines[1:])
    elif case == "broken-link":
        lines = (lines[0], *lines[2:])
    elif case == "wrong-order":
        lines = (lines[1], lines[0], *lines[2:])
    else:
        lines = (*lines[:3], CANARY.encode())
    error = private_refusal(
        lambda: reduce_original_calibration_records(
            lines, (pack,), expected_head_sha256=head, cell=cell(), cutoff_utc_ns=0
        ),
        "CHAIN",
    )
    assert type(error.position) is int
    assert error.fault is not None


def test_expected_head_and_empty_genesis_contract() -> None:
    pack, records = source_records()
    lines, _ = chained(records)
    private_refusal(
        lambda: reduce_original_calibration_records(
            lines, (pack,), expected_head_sha256=GENESIS_HASH, cell=cell(), cutoff_utc_ns=0
        ),
        "HEAD",
    )
    empty = reduce_original_calibration_records(
        (), (), expected_head_sha256=GENESIS_HASH, cell=cell(), cutoff_utc_ns=0
    )
    assert empty.head_sha256 == GENESIS_HASH
    assert empty.source_refs == ()
    assert empty.groups == ()
    assert empty.observations == ()
    assert count(empty, "raw_lines", "all") == 0
    private_refusal(
        lambda: reduce_original_calibration_records(
            (), (), expected_head_sha256="a" * 64, cell=cell(), cutoff_utc_ns=0
        ),
        "HEAD",
    )


@pytest.mark.parametrize(
    "case", ["lines", "line", "packs", "pack", "head", "cell", "cutoff-bool", "cutoff-negative"]
)
def test_exact_native_input_and_existing_domains(case: str) -> None:
    pack, records = source_records()
    lines, head = chained(records)
    packs: tuple[EvidencePack, ...] = (pack,)
    declared, cutoff = cell(), AT + 100
    if case == "lines":
        lines = cast("tuple[bytes, ...]", list(lines))
    elif case == "line":
        lines = (cast("bytes", bytearray(lines[0])), *lines[1:])
    elif case == "packs":
        packs = cast("tuple[EvidencePack, ...]", [pack])
    elif case == "pack":
        packs = (cast("EvidencePack", object()),)
    elif case == "head":
        head = "not-a-sha"
    elif case == "cell":
        declared = declared.model_copy(update={"cli_major": True})
    elif case == "cutoff-bool":
        cutoff = True
    else:
        cutoff = -1
    private_refusal(
        lambda: reduce_original_calibration_records(
            lines, packs, expected_head_sha256=head, cell=declared, cutoff_utc_ns=cutoff
        ),
        "INPUT",
    )


def test_actual_nested_pack_snapshot_rejects_without_warning(
    capsys: pytest.CaptureFixture[str],
) -> None:
    pack, records = source_records()
    object.__setattr__(pack.symbols[0].mark, "mark", CANARY)
    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        private_refusal(lambda: audit(records, (pack,)), "INPUT")
    assert recorded == []
    assert CANARY not in repr(capsys.readouterr())


def test_report_never_retains_call_output_or_check_message() -> None:
    pack, records = source_records()
    call = cast("AiCallRecord", records[1])
    changed = call.model_copy(
        update={
            "result": call.result.model_copy(
                update={
                    "output_json": CANARY,
                    "output_sha256": hashlib.sha256(CANARY.encode()).hexdigest(),
                }
            ),
            "check": CheckStatus.ABSTAIN,
            "check_reason": BrainReason.INVALID_OUTPUT,
            "check_message": CANARY,
        }
    )
    result = audit((records[0], changed, *records[2:]), (pack,))
    assert "CALL_NOT_PARSED_DECISION" in result.observations[0].flags
    assert CANARY not in repr(result)
    assert CANARY not in repr(result.view())


def immutable(value: object) -> None:
    if is_dataclass(value) and not isinstance(value, type):
        for field in fields(value):
            immutable(getattr(value, field.name))
    elif type(value) is tuple:
        for item in value:
            immutable(item)
    else:
        assert value is None or type(value) in {str, int, bool}


def test_returned_report_is_deep_immutable_without_models() -> None:
    pack, records = source_records()
    result = audit(records, (pack,))
    immutable(result)
    with pytest.raises(FrozenInstanceError):
        result.head_sha256 = "a" * 64  # type: ignore[misc]
    before = result.sha256()
    view = result.view()
    view.clear()
    object.__setattr__(pack.symbols[0].mark, "mark", Decimal(1))
    assert result.sha256() == before


def test_source_has_no_fitting_scoring_clock_or_version_qualification_api() -> None:
    tree = ast.parse(inspect.getsource(cohort))
    imports = {
        n.module: {a.name for a in n.names} for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
    }
    assert imports["trader_domain.brain_scoring"] == {"ScoreCell"}
    assert imports["trader_domain.brain_targets"] == {"TARGET_VERSION"}
    assert not any(isinstance(n, ast.Import) for n in ast.walk(tree))
    forbidden = {
        "calibrate_cell",
        "fit_power",
        "walk_forward",
        "cell_score",
        "confidence_review",
        "CalibrationRow",
        "ScoredForecast",
        "evaluate_qualified_cohort",
        "compare_calibration_evaluations",
    }
    assert not {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} & forbidden
    assert {
        n.name for n in tree.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")
    } == {"reduce_original_calibration_records"}


@pytest.mark.parametrize("code", [CANARY, "READY", None, object()])
def test_closed_own_error_codes(code: object) -> None:
    error = CohortContractError(cast("str", code))
    assert error.code == "INPUT"
    assert str(error) == "cohort audit refused: INPUT"


def test_original_ai_abstain_has_no_probability_or_direction_donation() -> None:
    pack, records = source_records()
    row = records[2].model_copy(
        update={
            "status": ForecastStatus.ABSTAIN,
            "abstain_reason": AbstainReason.INSUFFICIENT_DATA,
            "h1": None,
            "h4": None,
            "confidence_pct": None,
            "regime_view": None,
            "plan": None,
        }
    )
    result = audit((records[0], records[1], row, records[3]), (pack,))
    obs = result.observations[0]
    assert {"AI_ABSTAIN", "TIMING_UNQUALIFIED", "CLI_MAJOR_UNQUALIFIED"} <= set(obs.flags)
    assert "probability_percentages" not in dict(obs.facts)
    assert dict(obs.facts)["climatology_counts"] == (200, 300, 220)
    assert count(result, "prediction_groups", "observations") == 1


def test_pending_is_refused_by_original_record_schema_not_invented() -> None:
    pack, records = source_records()
    invalid = records[3].model_copy(update={"status": LabelStatus.PENDING})
    private_refusal(lambda: audit((*records[:3], invalid), (pack,)), "CHAIN")


@pytest.mark.parametrize(
    ("field", "value", "flag"),
    [
        ("provider", ProviderId.AGY_CLI, "OTHER_CELL_PROVIDER"),
        ("model_id", "other-model", "OTHER_CELL_MODEL"),
        ("role", Role.BULL, "OTHER_CELL_ROLE"),
        ("target_version", 2, "UNSUPPORTED_TARGET_VERSION"),
    ],
)
def test_other_declared_cell_dimensions_remain_diagnostics(
    field: str, value: object, flag: str
) -> None:
    pack, records = source_records()
    result = audit(records, (pack,), declared=cell().model_copy(update={field: value}))
    assert flag in result.observations[0].flags
    assert "TIMING_UNQUALIFIED" in result.observations[0].flags
    assert count(result, "prediction_groups", "observations") == 1


def test_no_trade_is_decision_metadata_never_calibration_prediction() -> None:
    pack, records = source_records()
    episode = episode_id_of(CYCLE, "BTCUSDT")
    vote = VoteView(
        role=Role.FINAL,
        provider=PROVIDER,
        account_id=ACCOUNT,
        request_id=request_id_of(episode, Role.FINAL, PROVIDER, 0, round_no=3),
        stance=None,
        objection_level=None,
        structured_sha256="c" * 64,
    )
    outcome = OutcomeView(
        pack_ref=pack.pack_ref,
        symbol="BTCUSDT",
        kind=OutcomeKind.DECIDED,
        action=DecisionAction.NO_TRADE,
        source=DecisionSource.FINAL,
        reason=None,
        final=vote,
        votes=(),
        blocking=(),
        relieved_by=None,
    )
    decision = DecisionRecord(
        at_utc_ns=AT + 10,
        decision_id=decision_id_of(episode),
        episode_id=episode,
        cycle_id=CYCLE,
        mode=DecisionMode.EARLY,
        outcome=outcome,
        outcome_sha256=canonical_sha256(outcome.model_dump(mode="python")),
    )
    label = barrier(cast("OutcomeLabelRecord", records[3])).model_copy(
        update={
            "subject_id": decision.decision_id,
            "label_id": label_id_of(decision.decision_id, 3600, 1),
        }
    )
    result = audit((decision, label), (pack,))
    assert result.observations == ()
    assert result.call_attempts == ()
    assert dict(result.markers[0].facts)["recorded_action"] == "NO_TRADE"
    assert "NON_PREDICTION_LABEL" in result.labels[0].flags
    assert "ORPHAN_LABEL" not in result.labels[0].flags
    assert count(result, "raw_lines_by_kind", "DECISION") == 1


@pytest.mark.parametrize(
    ("declared", "flag"),
    [
        (cell(horizon=900), "UNSUPPORTED_FORECAST_HORIZON"),
        (cell(target=2), "UNSUPPORTED_TARGET_VERSION"),
    ],
)
def test_known_cell_scope_flags_survive_ambiguous_prediction(
    declared: ScoreCell, flag: str
) -> None:
    pack, records = source_records()
    conflict = records[2].model_copy(update={"account_id": OTHER_ACCOUNT})
    obs = audit((*records, conflict), (pack,), declared=declared).observations[0]
    assert "AMBIGUOUS_PREDICTION" in obs.flags
    assert flag in obs.flags
    assert {"TIMING_UNQUALIFIED", "CLI_MAJOR_UNQUALIFIED"} <= set(obs.flags)
    assert obs.facts == ()


def test_mixed_revision_metadata_keeps_old_observations_and_all_raw_coverage() -> None:
    pack, records = source_records()
    original = audit(records, (pack,))
    # Contradictory/unverified terminal declarations remain visible metadata.
    # They cannot complete or erase a prediction/label, nor qualify its timing.
    finished = CycleFinishedRecord(
        at_utc_ns=AT + 11,
        cycle_id=CYCLE,
        started_record_hash="f" * 64,
        pack_sha256=pack.content_sha256(),
        state=CycleFinishState.INCOMPLETE,
        requests=(),
        prediction_ids=(),
    )
    prefix: tuple[JournalRecord, ...] = (*records, finished)
    counts = Counter(r.kind for r in prefix)
    checkpoint = CheckpointRecordV2(
        at_utc_ns=AT + 12,
        utc_day=99,
        records=len(prefix),
        kind_counts=tuple(JournalKindCount(kind=k, count=counts[k]) for k in sorted(counts)),
        state_sha256="b" * 64,
    )
    previous = GENESIS_HASH
    lines = []
    for record in (*prefix, checkpoint):
        entry = JournalEntry.seal(previous, record)
        lines.append(entry.line())
        previous = entry.record_hash
    mixed = reduce_original_calibration_records(
        tuple(lines), (pack,), expected_head_sha256=previous, cell=cell(), cutoff_utc_ns=AT + 100
    )
    assert mixed.observations == original.observations
    assert mixed.labels == original.labels
    assert mixed.call_attempts == original.call_attempts
    assert mixed.requested_scopes == original.requested_scopes
    assert mixed.groups == original.groups
    assert count(mixed, "raw_lines", "all") == 6
    assert count(mixed, "raw_lines_by_kind", "CYCLE_FINISHED") == 1
    assert count(mixed, "raw_lines_by_kind", "CHECKPOINT") == 1
    assert len(mixed.markers) == 2
    assert all("METADATA_NOT_QUALIFICATION" in marker.flags for marker in mixed.markers)
    assert dict(mixed.markers[0].facts)["declared_state"] == "INCOMPLETE"
    assert dict(mixed.markers[0].facts)["started_record_hash"] == "f" * 64
    declared_counts = dict(mixed.markers[1].facts)["kind_counts"]
    assert type(declared_counts) is tuple
    assert ("CYCLE_FINISHED", 1) in declared_counts
    assert {"TIMING_UNQUALIFIED", "CLI_MAJOR_UNQUALIFIED"} <= set(mixed.observations[0].flags)


def test_start_policy_v2_keeps_original_observation_flags_and_raw_context_coverage() -> None:
    pack, records = source_records()
    original = audit(records, (pack,))
    before = records[0]
    fields = {
        name: getattr(before, name) for name in CycleStartedRecord.model_fields if name != "v"
    }
    start = CycleStartedRecordV2.model_validate(
        {**fields, "horizons_s": (3600, 14400), "pool_min_ok": 1}, strict=True
    )
    result = audit((start, *records[1:]), (pack,))
    assert result.observations[0].flags == original.observations[0].flags
    assert result.observations[0].facts == original.observations[0].facts
    assert {"TIMING_UNQUALIFIED", "CLI_MAJOR_UNQUALIFIED"} <= set(result.observations[0].flags)
    assert count(result, "raw_lines", "all") == 4
    assert count(result, "logical_groups", "all") == 4
    assert len(result.observations[0].cycle_refs) == 1
    assert dict(result.requested_scopes[0].facts) == dict(original.requested_scopes[0].facts)
