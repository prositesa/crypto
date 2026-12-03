"""Closed baseline CODECs on the actual previous43 reader and physical journal.

Samples are explicit CODEC-only DATA from4b11. Roundtrip/checkpoint/reopen prove
record compatibility and persistence, not source lineage, model publication,
provider/native execution, or any trading authority.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Final

import pytest
from pydantic import ValidationError

from tests.unit.brain.baseline_builders import baseline_records
from tests.unit.brain.record_builders import AT_NS
from tests.unit.brain.test_journal import path_of
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader_domain import brain_records as r
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

# The literal grammar accepted on actual39ead; no defining-origin/class census.
PREVIOUS_43: Final = frozenset(
    {
        (r.RecordKind.ACCOUNT_OPERATION, 1),
        (r.RecordKind.AI_CALL, 1),
        (r.RecordKind.AI_CALL, 2),
        (r.RecordKind.AI_CALL, 3),
        (r.RecordKind.AI_CALL, 4),
        (r.RecordKind.AI_CALL_PLANNED, 1),
        (r.RecordKind.AI_DISPATCH, 1),
        (r.RecordKind.AI_DISPATCH, 2),
        (r.RecordKind.AI_DISPATCH, 3),
        (r.RecordKind.AI_INVOCATION, 2),
        (r.RecordKind.AI_INVOCATION, 3),
        (r.RecordKind.BRAIN_ADMIN, 1),
        (r.RecordKind.BRAIN_ADMIN, 2),
        (r.RecordKind.CALIBRATION_SNAPSHOT, 1),
        (r.RecordKind.CALIBRATION_SNAPSHOT, 2),
        (r.RecordKind.CANARY_VERDICT, 1),
        (r.RecordKind.CANDIDATE, 1),
        (r.RecordKind.CHECKPOINT, 1),
        (r.RecordKind.CHECKPOINT, 2),
        (r.RecordKind.CYCLE_ABORTED, 1),
        (r.RecordKind.CYCLE_FINISHED, 2),
        (r.RecordKind.CYCLE_SKIPPED, 1),
        (r.RecordKind.CYCLE_STARTED, 1),
        (r.RecordKind.CYCLE_STARTED, 2),
        (r.RecordKind.CYCLE_STARTED, 3),
        (r.RecordKind.DAILY_SNAPSHOT_PLANNED, 1),
        (r.RecordKind.DAY_ANCHOR, 1),
        (r.RecordKind.DECISION, 1),
        (r.RecordKind.DECISION, 2),
        (r.RecordKind.DECISION, 3),
        (r.RecordKind.EPISODE_OPENED, 1),
        (r.RecordKind.INSTALLATION_OBSERVATION, 1),
        (r.RecordKind.MANAGEMENT_REVIEW, 1),
        (r.RecordKind.MANAGEMENT_REVIEW, 2),
        (r.RecordKind.OUTCOME_LABEL, 1),
        (r.RecordKind.POOL, 1),
        (r.RecordKind.PREDICTION, 1),
        (r.RecordKind.PROVIDER_STATE, 1),
        (r.RecordKind.SCORE, 1),
        (r.RecordKind.SECURITY_EVENT, 1),
        (r.RecordKind.VERSION_STATUS_CONSUMPTION, 1),
        (r.RecordKind.WEIGHT_SNAPSHOT, 1),
        (r.RecordKind.WEIGHT_SNAPSHOT, 2),
    }
)
BASELINE_KINDS: Final = (
    r.RecordKind.BASELINE_COHORT,
    r.RecordKind.BASELINE_OUTCOME,
    r.RecordKind.BASELINE_MODEL,
    r.RecordKind.BASELINE_SCORE,
)


def test_reader10_retains_previous43_and_adds_only_four_baseline_pairs() -> None:
    additions = {(kind, 1) for kind in BASELINE_KINDS}
    assert len(PREVIOUS_43) == 43
    assert r.RECORD_READER_REVISION == 10
    assert set(r.RECORD_PAIRS) == PREVIOUS_43 | additions | {(r.RecordKind.OUTCOME_LABEL, 2)}
    assert len(r.RECORD_PAIRS) == 48
    assert set(r.RECORD_MODELS) == set(r.RecordKind)
    assert len(r.RecordKind) == 32


@pytest.mark.parametrize("kind", BASELINE_KINDS)
def test_baseline_codec_roundtrip_retains_exact_canonical_line(kind: r.RecordKind) -> None:
    record = baseline_records(at=AT_NS)[kind]
    entry = r.JournalEntry.seal(r.GENESIS_HASH, record)
    decoded = r.read_entry(entry.line())
    assert decoded == entry
    assert decoded.line() == entry.line()
    assert decoded.record.body() == record.body()
    assert r.RECORD_PAIRS[kind, 1].model_validate_json(entry.record.model_dump_json()) == record


@pytest.mark.parametrize("kind", BASELINE_KINDS)
@pytest.mark.parametrize("changes", [{"v": True}, {"v": 2}, {"at_utc_ns": 1.5}, {"note": "extra"}])
def test_baseline_external_payload_refuses_bool_version_future_version_float_and_extra(
    kind: r.RecordKind, changes: dict[str, object]
) -> None:
    record = baseline_records(at=AT_NS)[kind]
    raw = {**record.model_dump(mode="json"), **changes}
    with pytest.raises(ValidationError):
        r.RECORD_PAIRS[kind, 1].model_validate_json(json.dumps(raw))


def test_actual_journal_checkpoints_and_reopens_the_four_baseline_records(tmp_path: Path) -> None:
    clock = ManualClock(AT_NS)
    samples = baseline_records(at=AT_NS)
    hashes: dict[r.RecordKind, str] = {}
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as owner:
        for kind in BASELINE_KINDS:
            record = samples[kind]
            if kind is r.RecordKind.BASELINE_OUTCOME:
                # Bind the physical cohort reference through its native constructor.
                record = r.BaselineOutcomeRecord.model_validate(
                    {
                        **record.body(),
                        "cohort_record_hash": hashes[r.RecordKind.BASELINE_COHORT],
                    },
                    strict=True,
                )
            hashes[kind] = owner.append(record).record_hash
        checkpoint = owner.checkpoint()
        assert isinstance(checkpoint.record, r.CheckpointRecordV2)
        counted = {row.kind: row.count for row in checkpoint.record.kind_counts}
        assert {kind: counted[kind] for kind in BASELINE_KINDS} == dict.fromkeys(BASELINE_KINDS, 1)
        before = owner.replay()
        literal = tuple(entry.line() for entry in before)
        assert r.verify_chain(path_of(tmp_path, clock).read_bytes().splitlines()) == before
    physical = path_of(tmp_path, clock).read_bytes()
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as reopened:
        restored = reopened.replay()
        assert tuple(entry.line() for entry in restored) == literal
        assert reopened.tip == checkpoint.record_hash
        assert {
            entry.record.kind for entry in restored if entry.record_hash in hashes.values()
        } == set(BASELINE_KINDS)
        outcome = next(
            entry.record for entry in restored if isinstance(entry.record, r.BaselineOutcomeRecord)
        )
        assert outcome.cohort_record_hash == hashes[r.RecordKind.BASELINE_COHORT]
        assert provider_state_digest(restored) == provider_state_digest(before)
    assert path_of(tmp_path, clock).read_bytes() == physical
