"""Actual P4 preview -> existing AI view -> native brain audit codec and reopen.

The Risk fixture's own current book/time/listing are retained. Synthetic journal
refs here prove the audit component, not an actual FINAL-to-Risk native join.
P4's existing no-reservation/no-write preview proof is reused, not reimplemented.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.unit.brain.test_journal import state_digest
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.support import make_intent
from tests.unit.risk.test_engine_app import Source, _world
from trader.agent.brain.health import BrainJournalHealth
from trader.agent.brain.journal import BrainJournal
from trader.risk.engine import RiskEngine
from trader_domain.brain_records import (
    GENESIS_HASH,
    RECORD_PAIRS,
    RECORD_READER_REVISION,
    JournalEntry,
    RecordKind,
    RiskRefRecordV1,
    read_entry,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_verdict import AiRiskView

if TYPE_CHECKING:
    from pathlib import Path


# Exact wire grammar of reader9 source3be6521, blobf60b497a, statically inspected.
# This does not execute an old module or identify classes by their defining origin.
HISTORICAL_READER9_PAIRS = frozenset(
    {
        ("ACCOUNT_OPERATION", 1),
        ("AI_CALL", 1),
        ("AI_CALL", 2),
        ("AI_DISPATCH", 1),
        ("AI_DISPATCH", 2),
        ("AI_INVOCATION", 2),
        ("BRAIN_ADMIN", 1),
        ("BRAIN_ADMIN", 2),
        ("CALIBRATION_SNAPSHOT", 1),
        ("CANARY_VERDICT", 1),
        ("CANDIDATE", 1),
        ("CHECKPOINT", 1),
        ("CHECKPOINT", 2),
        ("CYCLE_ABORTED", 1),
        ("CYCLE_FINISHED", 2),
        ("CYCLE_SKIPPED", 1),
        ("CYCLE_STARTED", 1),
        ("CYCLE_STARTED", 2),
        ("DAY_ANCHOR", 1),
        ("DECISION", 1),
        ("DECISION", 2),
        ("INSTALLATION_OBSERVATION", 1),
        ("MANAGEMENT_REVIEW", 1),
        ("OUTCOME_LABEL", 1),
        ("POOL", 1),
        ("PREDICTION", 1),
        ("PROVIDER_STATE", 1),
        ("SCORE", 1),
        ("SECURITY_EVENT", 1),
        ("VERSION_STATUS_CONSUMPTION", 1),
        ("WEIGHT_SNAPSHOT", 1),
    }
)


def test_current_risk_audit_pair_does_not_widen_the_frozen_reader9_grammar() -> None:
    current = {(kind.value, version) for kind, version in RECORD_PAIRS}
    assert len(HISTORICAL_READER9_PAIRS) == 31
    assert current >= HISTORICAL_READER9_PAIRS
    assert ("RISK_REF", 1) not in HISTORICAL_READER9_PAIRS
    assert ("RISK_REF", 1) in current
    assert len(current) == 55
    assert RECORD_READER_REVISION == 10


def _actual_reference() -> RiskRefRecordV1:
    async def run() -> RiskRefRecordV1:
        case = entry_case()
        repository, _clock, _time_source = _world(case)
        intent = make_intent(
            origin="AI",
            sizing={"basis": "RISK_FRACTION", "value": "0.00015"},
            authority_ref=None,
            authority_kind=None,
            authority_valid_until_utc_ns=None,
            authority_scope=None,
        )
        answer = await RiskEngine(repository, Source(case)).dry_run(intent)
        assert answer.verdict.dry_run
        assert RiskCode.NO_BRAIN_AUTHORITY in answer.verdict.reason_codes
        record = RiskRefRecordV1.of(
            intent,
            answer.verdict,
            decision_record_hash="1" * 64,
            final_call_record_hash="2" * 64,
            at_utc_ns=case[1].now_utc_ns,
        )
        assert record.verdict_hash == answer.verdict.verdict_hash
        assert record.limit_set_hash == answer.verdict.limit_set_hash
        assert record.inputs_hash == answer.verdict.inputs_hash
        assert record.view == AiRiskView.of(answer.verdict)
        return record

    return asyncio.run(run())


def test_actual_risk_rejection_roundtrips_only_the_existing_safe_ai_view() -> None:
    record = _actual_reference()
    entry = JournalEntry.seal(GENESIS_HASH, record)
    assert read_entry(entry.line()) == entry
    assert RECORD_READER_REVISION == 10
    assert RECORD_PAIRS[RecordKind.RISK_REF, 1] is RiskRefRecordV1
    body = canonical_bytes(record.body())
    for forbidden in (
        b'"approved_quantity"',
        b'"approved_notional_usd"',
        b'"margin_asset"',
        b'"output_json"',
    ):
        assert forbidden not in body


def test_risk_reference_durable_reopen_keeps_native_id_without_ai_fault(tmp_path: Path) -> None:
    record = _actual_reference()
    clock = ManualClock(record.at_utc_ns)
    directory = tmp_path / "brain-risk-journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=state_digest) as journal:
        health = BrainJournalHealth(journal, clock, evidence_max_age_ns=NS_PER_S, recover_hold_ns=0)
        before = health.facts()
        original = journal.append(record)
        assert health.facts() == before
        assert not health.facts().malformed_ai_response
        journal.checkpoint()
    with BrainJournal.open(directory, clock, state_digest=state_digest) as restored:
        references = tuple(
            entry for entry in restored.replay() if isinstance(entry.record, RiskRefRecordV1)
        )
        assert references == (original,)
        assert isinstance(references[0].record, RiskRefRecordV1)
        assert references[0].record.verdict_hash == record.verdict_hash
