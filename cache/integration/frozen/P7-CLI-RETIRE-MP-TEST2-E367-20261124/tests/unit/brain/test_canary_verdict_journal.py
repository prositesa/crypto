"""Closed new record and real journal replay; constructed history rows are DATA only."""

from enum import StrEnum
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.brain import record_builders as old
from tests.unit.brain import test_budget as budget_data
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.budget import CallBudget
from trader.agent.brain.canary_history import CanaryHistory
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import ProviderBook, provider_state_digest
from trader_domain import brain_records as codec
from trader_domain.brain_canary import canary_schema_bytes
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_invocation import InvocationKind, invocation_id_of
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallRecord,
    AiDispatchRecord,
    AiInvocationRecord,
    CanaryVerdict,
    CanaryVerdictRecordV1,
    ChainError,
    ChainFault,
    CheckpointRecordV2,
    CheckStatus,
    JournalEntry,
    read_entry,
)
from trader_domain.brain_wire import BrainReason, CallOutcome, InvocationMetadataV1
from trader_domain.canonical_json import canonical_sha256, loads_strict
from trader_domain.clock import NS_PER_S, ManualClock


def _call(debit: AiDispatchRecord, clock: ManualClock, *, abstain: bool = False) -> AiCallRecord:
    result = old.call_result(
        request_id=debit.request_id,
        provider_id=debit.provider_id,
        account_id=debit.account_id,
        model=debit.model_id,
        model_reported=debit.model_id,
        started_utc_ns=clock.now_utc_ns(),
        received_utc_ns=clock.now_utc_ns(),
        **(
            {
                "outcome": CallOutcome.ABSTAIN,
                "reason": BrainReason.CLI_ERROR,
                "output_json": None,
                "output_sha256": None,
            }
            if abstain
            else {}
        ),
    )
    fields = {
        name: getattr(debit, name)
        for name in (
            "request_id",
            "cycle_id",
            "episode_id",
            "symbol",
            "role",
            "purpose",
            "round_no",
            "attempt",
            "output_schema_id",
            "pack_sha256",
            "pack_ref",
            "prompt_sha256",
            "deadline_utc_ns",
        )
    }
    return AiCallRecord.model_validate(
        {
            **fields,
            "at_utc_ns": clock.now_utc_ns(),
            "result": result,
            "check": CheckStatus.NOT_CHECKED,
            "check_reason": None,
            "check_message": None,
        },
        strict=True,
    )


def _verdict(
    dispatch: JournalEntry, call: JournalEntry, **changes: object
) -> CanaryVerdictRecordV1:
    assert type(dispatch.record) is AiDispatchRecord
    return CanaryVerdictRecordV1.model_validate(
        {
            "at_utc_ns": call.record.at_utc_ns,
            "request_id": dispatch.record.request_id,
            "dispatch_record_hash": dispatch.record_hash,
            "call_record_hash": call.record_hash,
            "verdict": CanaryVerdict.REJECTED,
            **changes,
        },
        strict=True,
    )


def test_new_canary_kind_has_independent_literal_golden_and_exact_native_version() -> None:
    record = CanaryVerdictRecordV1(
        at_utc_ns=100,
        request_id="req_" + "0" * 26,
        dispatch_record_hash="a" * 64,
        call_record_hash="b" * 64,
        verdict=CanaryVerdict.REJECTED,
    )
    entry = JournalEntry.seal(GENESIS_HASH, record)
    assert entry.record_hash == "7b40d90b01a9c05be5c182c1a381968c8f875bc8920d87f0d629235d4868b8ff"
    assert read_entry(entry.line()) == entry
    assert codec.RECORD_PAIRS[codec.RecordKind.CANARY_VERDICT, 1] is CanaryVerdictRecordV1
    assert codec.RECORD_READER_REVISION == 8
    assert len(codec.RECORD_PAIRS) == 27


@pytest.mark.parametrize(
    "changes",
    [
        {"v": True},
        {"v": "1"},
        {"v": 2},
        {"verdict": "OK"},
        {"verdict": True},
        {"at_utc_ns": True},
        {"at_utc_ns": 1.0},
        {"unknown": None},
        {"call_record_hash": "x"},
    ],
)
def test_canary_verdict_refuses_coercion_and_unknown_fields(changes: dict[str, object]) -> None:
    fields = {
        "at_utc_ns": 100,
        "request_id": "req_" + "0" * 26,
        "dispatch_record_hash": "a" * 64,
        "call_record_hash": "b" * 64,
        "verdict": CanaryVerdict.REJECTED,
        **changes,
    }
    with pytest.raises(ValidationError):
        CanaryVerdictRecordV1.model_validate(fields, strict=True)


def test_new_kind_is_unknown_to_the_exact_unchanged_codec_with_frozen_revision_six_vocabulary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Original decoder code is unchanged. These are its literal revision6 input kinds,
    # not a release/rollback decision or a claim about a deployed physical reader.
    class RevisionSixKindData(StrEnum):
        CYCLE_STARTED = "CYCLE_STARTED"
        CYCLE_SKIPPED = "CYCLE_SKIPPED"
        CYCLE_ABORTED = "CYCLE_ABORTED"
        AI_CALL = "AI_CALL"
        POOL = "POOL"
        CANDIDATE = "CANDIDATE"
        DECISION = "DECISION"
        PREDICTION = "PREDICTION"
        OUTCOME_LABEL = "OUTCOME_LABEL"
        SCORE = "SCORE"
        WEIGHT_SNAPSHOT = "WEIGHT_SNAPSHOT"
        CALIBRATION_SNAPSHOT = "CALIBRATION_SNAPSHOT"
        PROVIDER_STATE = "PROVIDER_STATE"
        BRAIN_ADMIN = "BRAIN_ADMIN"
        SECURITY_EVENT = "SECURITY_EVENT"
        DAY_ANCHOR = "DAY_ANCHOR"
        CHECKPOINT = "CHECKPOINT"
        AI_DISPATCH = "AI_DISPATCH"
        CYCLE_FINISHED = "CYCLE_FINISHED"
        AI_INVOCATION = "AI_INVOCATION"
        ACCOUNT_OPERATION = "ACCOUNT_OPERATION"

    record = CanaryVerdictRecordV1(
        at_utc_ns=100,
        request_id="req_" + "0" * 26,
        dispatch_record_hash="a" * 64,
        call_record_hash="b" * 64,
        verdict=CanaryVerdict.REJECTED,
    )
    line = JournalEntry.seal(GENESIS_HASH, record).line()
    with monkeypatch.context() as patch:
        patch.setattr(codec, "RecordKind", RevisionSixKindData)
        with pytest.raises(ChainError) as refused:
            read_entry(line)
        assert refused.value.fault is ChainFault.UNKNOWN_KIND
    assert read_entry(line).record == record


def test_actual_new_kind_checkpoint_day_roll_reopen_keeps_original_projections(
    tmp_path: Path,
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        dispatch = journal.append(budget_data.debit(clock))
        assert type(dispatch.record) is AiDispatchRecord
        call = journal.append(_call(dispatch.record, clock))
        before = provider_state_digest(journal.replay())
        journal.append(_verdict(dispatch, call))
        facts = CanaryHistory(journal).snapshot()
        assert len(facts) == 1
        assert facts[0].source is None
        assert facts[0].invocation is None
        assert ProviderBook(journal).snapshot() == ()
        assert AccountBook.of(journal).accounts(budget_data.P) == ()
        assert provider_state_digest(journal.replay()) == before
        budget = CallBudget(journal, clock, budget_data.policy())
        assert budget.view(budget_data.P).hour == 1
        assert budget.view(budget_data.P).in_flight == 0
        prefix = journal.replay()
        checkpoint = journal.checkpoint()
        assert type(checkpoint.record) is CheckpointRecordV2
        assert checkpoint.record.records == len(prefix)
        assert {row.kind: row.count for row in checkpoint.record.kind_counts}[
            codec.RecordKind.CANARY_VERDICT
        ] == 1
        clock.advance_ns(86400 * NS_PER_S)
        later = journal.append(budget_data.debit(clock, 1))
        assert type(later.record) is AiDispatchRecord
        completed = journal.append(_call(later.record, clock))
        journal.append(_verdict(later, completed))
        assert len(CanaryHistory(journal).snapshot()) == 2
        assert budget.view(budget_data.P).hour == 1
        assert budget.view(budget_data.P).in_flight == 0
        journal.checkpoint()
        lines = tuple(entry.line() for entry in journal.replay())
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as reopened:
        assert tuple(entry.line() for entry in reopened.replay()) == lines
        assert provider_state_digest(reopened.replay()) == before
        assert type(reopened.replay()[-1].record) is CheckpointRecordV2


@pytest.mark.parametrize(
    "attack",
    [
        "missing_dispatch",
        "missing_call",
        "request",
        "timestamp",
        "prompt",
        "duplicate",
        "reversed",
        "accepted_abstain",
        "late_accepted",
    ],
)
def test_hash_valid_but_inconsistent_verdict_history_refuses_without_repair(
    tmp_path: Path,
    attack: str,
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        debit = budget_data.debit(clock)
        if attack == "reversed":
            call = journal.append(_call(debit, clock))
            dispatch = journal.append(debit)
        else:
            dispatch = journal.append(debit)
            if attack == "late_accepted":
                clock.advance_ns(debit.deadline_utc_ns - clock.now_utc_ns() + 1)
            value = _call(debit, clock, abstain=attack == "accepted_abstain")
            if attack == "prompt":
                value = AiCallRecord.model_validate(
                    {**value.body(), "prompt_sha256": "f" * 64}, strict=True
                )
            call = journal.append(value)
        changes: dict[str, object] = {}
        if attack == "missing_dispatch":
            changes["dispatch_record_hash"] = "f" * 64
        if attack == "missing_call":
            changes["call_record_hash"] = "e" * 64
        if attack == "request":
            changes["request_id"] = budget_data.debit(clock, 1).request_id
        if attack == "timestamp":
            changes["at_utc_ns"] = clock.now_utc_ns() - 1
        if attack in {"accepted_abstain", "late_accepted"}:
            changes["verdict"] = CanaryVerdict.ACCEPTED_CURRENT
        verdict = _verdict(dispatch, call, **changes)
        journal.append(verdict)
        if attack == "duplicate":
            journal.append(verdict)
        before = tuple(entry.line() for entry in journal.replay())
        with pytest.raises(JournalBrokenError):
            CanaryHistory(journal)
        assert tuple(entry.line() for entry in journal.replay()) == before


def test_original_ok_not_checked_without_native_verdict_remains_unknown(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        dispatch = journal.append(budget_data.debit(clock))
        assert type(dispatch.record) is AiDispatchRecord
        journal.append(_call(dispatch.record, clock))
        before = journal.tip
        assert CanaryHistory(journal).snapshot() == ()
        assert journal.tip == before
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        assert CanaryHistory(journal).snapshot() == ()


@pytest.mark.parametrize("attack", ["wrong_provider", "after_call", "duplicate"])
def test_actual_journal_invocation_join_requires_original_unique_ordered_probe(
    tmp_path: Path,
    attack: str,
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        dispatch = journal.append(budget_data.debit(clock))
        assert type(dispatch.record) is AiDispatchRecord
        provider = ProviderId.CODEX_CLI if attack == "wrong_provider" else budget_data.P
        context = InvocationMetadataV1(
            v=1,
            provider_id=provider,
            runner_uid=1133 if attack == "wrong_provider" else 1131,
            start_nonce="0" * 32,
            call_id=invocation_id_of(dispatch.record_hash, "a" * 64, InvocationKind.PROBE),
            episode_id=None,
            kind=InvocationKind.PROBE,
            probe_only=True,
            request_sha256="a" * 64,
            dispatch_record_hash=dispatch.record_hash,
            scope_record_hash=None,
            issued_utc_ns=clock.now_utc_ns(),
            deadline_utc_ns=dispatch.record.deadline_utc_ns,
            output_schema_id=dispatch.record.output_schema_id,
            schema_sha256=canonical_sha256(loads_strict(canary_schema_bytes())),
        )
        invocation = AiInvocationRecord(
            at_utc_ns=clock.now_utc_ns(), request_id=dispatch.record.request_id, context=context
        )
        if attack == "after_call":
            call = journal.append(_call(dispatch.record, clock))
            journal.append(invocation)
        else:
            journal.append(invocation)
            if attack == "duplicate":
                journal.append(invocation)
            call = journal.append(_call(dispatch.record, clock))
        journal.append(_verdict(dispatch, call))
        before = tuple(entry.line() for entry in journal.replay())
        with pytest.raises(JournalBrokenError):
            CanaryHistory(journal)
        assert tuple(entry.line() for entry in journal.replay()) == before


def test_history_requires_original_held_journal_and_refuses_closed_owner(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    journal = BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest)
    history = CanaryHistory(journal)
    assert history.snapshot() == ()
    journal.close()
    with pytest.raises(JournalBrokenError):
        history.snapshot()
    with pytest.raises(JournalBrokenError):
        history.rebuild()


def test_canary_verdict_journal_pins_its_subject_constants() -> None:
    assert CanaryVerdict.ACCEPTED_CURRENT.value == "ACCEPTED_CURRENT"
    assert CanaryVerdict.REJECTED.value == "REJECTED"
    assert ProviderId.CODEX_CLI.value == "codex_cli"
    assert codec.RecordKind.CANARY_VERDICT.value == "CANARY_VERDICT"
