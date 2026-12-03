"""Actual production prefix reads over declared public unit model/STATUS DATA.

The existing three-provider owner produces the Candidate, opening, calls and
Decision. Its legacy test channel has no invocation producer: that missing INV
evidence must remain explicitly UNKNOWN, never copied from present STATUS.
These controls prove no native custody, accepted order or P14 normalized row.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.brain.test_final_v2_production import FinalMode, actual_decision, drive
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Actual opt-in STATUS file fixture.
from trader.agent.brain.decision_evidence import OriginalDecisionEvidenceReader
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_catalog import Role
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    CandidateRecord,
    CycleStartedRecordV3,
    DecisionRecordV3,
    EpisodeOpenedRecord,
    JournalEntry,
    WeightSnapshotRecord,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("mode", ["entry", "no_trade"])
def test_original_production_roles_and_independent_weights_survive_later_publication_and_reopen(  # noqa: PLR0915 -- One actual producer/prefix/physical-reopen lifetime.
    tmp_path: Path, owned_status_files: Path, mode: FinalMode
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Retain the original source through physical reopen.
        async with production_world(tmp_path, owned_status_files) as (given, cycle, pack, boundary):
            original_snapshots = tuple(
                entry
                for entry in given.journal.replay()
                if isinstance(entry.record, WeightSnapshotRecord)
            )
            assert {
                entry.record.snapshot.horizon_s
                for entry in original_snapshots
                if isinstance(entry.record, WeightSnapshotRecord)
            } == {
                3600,
                14400,
            }
            later: list[JournalEntry] = []

            def publish_after_start() -> None:
                # Delayed publication of existing snapshot payload is explicit
                # codec DATA, not a new WeightBook or Daily producer claim.
                row = original_snapshots[0].record
                assert isinstance(row, WeightSnapshotRecord)
                later.append(
                    given.journal.append(
                        WeightSnapshotRecord(
                            at_utc_ns=given.clock.now_utc_ns(),
                            snapshot=row.snapshot,
                            snapshot_sha256=row.snapshot_sha256,
                        )
                    )
                )

            actual = await drive(
                given,
                cycle,
                pack,
                boundary,
                mode=mode,
                after_first_forecast=publish_after_start,
            )
            entries = given.journal.replay()
            decision = actual_decision(entries, actual)
            (decision_hash,) = actual.result.decision_record_hashes
            reader = OriginalDecisionEvidenceReader(given.journal, given.store.get)
            evidence = reader.get(decision_hash, decision_id=decision.decision_id)
            assert evidence is not None
            parsed = actual.finals[0].receipt.parsed
            assert isinstance(parsed, Parsed)
            assert evidence.answer == parsed.answer
            assert evidence.final_call.record_hash == actual.finals[0].receipt.journal_hash
            assert evidence.final_call in evidence.calls
            assert evidence.decision.record == decision
            assert isinstance(evidence.decision.record, DecisionRecordV3)
            assert isinstance(evidence.started.record, CycleStartedRecordV3)
            assert isinstance(evidence.opening.record, EpisodeOpenedRecord)
            assert isinstance(evidence.candidate.record, CandidateRecord)
            assert evidence.pack == pack
            assert given.store.get(pack.content_sha256()) == evidence.pack
            assert evidence.prefix[-1] is evidence.decision
            assert evidence.opening.record.started_record_hash == evidence.started.record_hash
            assert evidence.opening.record.candidate_record_hash == evidence.candidate.record_hash
            assert (
                evidence.decision.record.final_call_record_hash
                == actual.finals[0].receipt.journal_hash
            )
            assert {
                entry.record.request.request_id
                for entry in evidence.plans
                if isinstance(entry.record, AiCallPlannedRecord)
            } == {request.request_id for request in actual.issued}
            assert all(isinstance(entry.record, AiCallPlannedRecord) for entry in evidence.plans)
            assert all(isinstance(entry.record, AiCallRecordV3) for entry in evidence.calls)
            assert {
                entry.record.role
                for entry in evidence.calls
                if isinstance(entry.record, AiCallRecordV3)
            } >= {
                Role.FORECASTER,
                Role.BULL,
                Role.BEAR,
                Role.RISK,
                Role.FINAL,
            }
            final = next(
                entry
                for entry in evidence.calls
                if entry.record_hash == actual.finals[0].receipt.journal_hash
            )
            assert isinstance(final.record, AiCallRecordV3)
            assert final.record.result.output_json == actual.finals[0].raw
            assert final.record.result.output_sha256 is not None
            assert evidence.invocations == ()
            assert {unknown.request_id for unknown in evidence.unknown} == {
                request.request_id for request in actual.issued
            }
            assert {unknown.reason for unknown in evidence.unknown} == {"INVOCATION_UNAVAILABLE"}
            assert evidence.snapshot_cut_exch_ms == evidence.started.record.started.exchange_ms
            assert evidence.snapshot_reason is None
            assert evidence.snapshots is not None
            weights = tuple(
                entry
                for entry in evidence.snapshots
                if isinstance(entry.record, WeightSnapshotRecord)
            )
            assert weights == original_snapshots
            assert (
                len(
                    {
                        entry.record.snapshot_sha256
                        for entry in weights
                        if isinstance(entry.record, WeightSnapshotRecord)
                    }
                )
                == 2
            )
            assert later
            assert later[0] not in evidence.snapshots
            assert later[0] in evidence.prefix
            assert reader.get(decision_hash, decision_id="different-original-id") is None
            assert reader.get("0" * 64) is None
            assert reader.get(evidence.started.record_hash) is None
            missing_dir = tmp_path / "missing-packs"
            missing_dir.mkdir(mode=0o700)
            with PackStore(missing_dir) as missing:
                assert (
                    OriginalDecisionEvidenceReader(given.journal, missing.get).get(decision_hash)
                    is None
                )
            # Physical publications after the decision cannot change its prefix.
            publish_after_start()
            after = given.journal.replay()
            assert len(after) == len(entries) + 1
            assert reader.get(decision_hash) == evidence
            assert given.journal.replay() == after
            assert all(channel.sent.empty() for channel in given.channels.values())
            clock = given.clock
        with (
            BrainJournal.open(
                tmp_path / "journal", clock, state_digest=provider_state_digest
            ) as journal,
            PackStore(tmp_path / "packs") as store,
        ):
            assert journal.replay() == after
            restored = OriginalDecisionEvidenceReader(journal, store.get).get(decision_hash)
            assert restored == evidence
            assert restored is not None
            assert restored.prefix == entries
            assert restored.calls == evidence.calls
            assert restored.answer == evidence.answer
            assert restored.final_call == evidence.final_call

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["mismatch_book", "legacy", "secret"])
def test_original_refused_or_unsupported_final_is_unavailable_without_recall(
    tmp_path: Path, owned_status_files: Path, mode: FinalMode
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files) as (given, cycle, pack, boundary):
            actual = await drive(given, cycle, pack, boundary, mode=mode)
            entries = given.journal.replay()
            (digest,) = actual.result.decision_record_hashes
            decision = actual_decision(entries, actual)
            assert decision.outcome.final is None
            assert (
                OriginalDecisionEvidenceReader(given.journal, given.store.get).get(digest) is None
            )
            assert given.journal.replay() == entries
            assert all(channel.sent.empty() for channel in given.channels.values())

    asyncio.run(run())
