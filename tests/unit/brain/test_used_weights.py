"""Original producer/prefix capture; no native model, financial FULL or P14 grant."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.brain.test_final_v2_production import actual_decision, drive
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Same actual STATUS file fixture.
from tests.unit.service.test_brain_orders import _drive_original_final
from trader.agent.brain.decision_evidence import OriginalDecisionEvidenceReader
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.used_weights import OriginalUsedWeightsProducer, capture_used_weights
from trader.sys.service.brain_packs import PackStore
from trader_domain.brain_catalog import Role
from trader_domain.brain_records import (
    PoolRecord,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_used_weights import UsedWeightsBundleV1
from trader_domain.canonical_json import canonical_bytes, loads_strict

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("native_invocations", [True, False])
def test_original_roles_and_both_horizons_are_captured_or_explicitly_unknown(  # noqa: PLR0915 -- One original source/reopen lifetime.
    tmp_path: Path, owned_status_files: Path, native_invocations: bool
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- One original physical producer/prefix/reopen lifetime.
        async with production_world(
            tmp_path, owned_status_files, native_invocations=native_invocations
        ) as (given, cycle, pack, boundary):
            actual = (
                await _drive_original_final(
                    given, cycle, owned_status_files, pack, boundary, "entry"
                )
                if native_invocations
                else await drive(given, cycle, pack, boundary)
            )
            entries = given.journal.replay()
            decision = actual_decision(entries, actual)
            (digest,) = actual.result.decision_record_hashes
            reader = OriginalDecisionEvidenceReader(given.journal, given.store.get)
            evidence = reader.get(digest, decision_id=decision.decision_id)
            assert evidence is not None
            producer = OriginalUsedWeightsProducer(reader)
            captured = producer.capture(digest, decision_id=decision.decision_id)
            if not native_invocations:
                assert captured.bundle is None
                assert captured.reason == "USED_WEIGHTS_NATIVE_FACTS_UNAVAILABLE"
                assert captured.unknown == evidence.unknown
                assert {item.reason for item in captured.unknown} == {"INVOCATION_UNAVAILABLE"}
                assert given.journal.replay() == entries
                return
            assert evidence.unknown == ()
            assert captured.reason is None
            bundle = captured.bundle
            assert bundle is not None
            assert bundle.decision.record_hash == digest
            assert bundle.final_call.record_hash == actual.finals[0].receipt.journal_hash
            assert bundle.pack_ref == pack.pack_ref
            assert bundle.pack_sha256 == pack.content_sha256()
            assert {row.horizon_s for row in bundle.horizons} == {3600, 14400}
            assert sum(row.candidate_pool for row in bundle.horizons) == 1
            document = loads_strict(bundle.canonical())
            assert isinstance(document, dict)
            assert canonical_bytes(document) == bundle.canonical()
            decoded = UsedWeightsBundleV1.model_validate_json(bundle.canonical())
            assert decoded == bundle
            assert decoded.canonical() == bundle.canonical()
            assert decoded.sha256() == bundle.sha256()
            assert sha256(bundle.canonical()).hexdigest() == bundle.sha256()
            assert document["journal_cut"] == {
                "position": len(evidence.prefix) - 1,
                "prev_hash": evidence.decision.prev_hash,
                "record_hash": digest,
            }
            for row in bundle.horizons:
                original_weight = next(
                    entry
                    for entry in evidence.snapshots or ()
                    if entry.record_hash == row.weight_record.record_hash
                )
                original_pool = next(
                    entry
                    for entry in evidence.prefix
                    if entry.record_hash == row.pool_record.record_hash
                )
                assert isinstance(
                    original_weight.record, (WeightSnapshotRecord, WeightSnapshotRecordV2)
                )
                assert isinstance(original_pool.record, PoolRecord)
                assert row.weight_snapshot is original_weight.record.snapshot
                assert row.recorded_pool is original_pool.record.pool
                assert row.weight_snapshot.horizon_s == row.recorded_pool.horizon_s == row.horizon_s
                # The artifact retains both original numeric domains, without
                # re-fitting, averaging H1/H4 or inventing a post-climatology share.
                assert (
                    canonical_bytes(row.weight_snapshot.model_dump(mode="python"))
                    in bundle.canonical()
                )
                assert (
                    canonical_bytes(row.recorded_pool.model_dump(mode="python"))
                    in bundle.canonical()
                )
            assert {row.role for row in bundle.roles} >= {
                Role.FORECASTER,
                Role.BULL,
                Role.BEAR,
                Role.RISK,
                Role.FINAL,
            }
            assert all(
                row.numeric_weight_semantics == "NOT_APPLICABLE" and row.selected_in_outcome
                for row in bundle.roles
                if row.role in (Role.BULL, Role.BEAR, Role.RISK)
            )
            assert all(
                any(
                    entry.record_hash == row.invocation.record_hash
                    for entry in evidence.invocations
                )
                for row in bundle.roles
            )
            assert all(
                any(entry.record_hash == row.call.record_hash for entry in evidence.calls)
                for row in bundle.roles
            )
            assert b'"weight_in_force"' not in bundle.canonical()
            assert actual.finals[0].raw.encode() not in bundle.canonical()
            assert given.journal.replay() == entries
            # A later real publication cannot be selected as a decision-time
            # snapshot. No existing row is modified and no model is called again.
            original = bundle.horizons[0]
            given.journal.append(
                WeightSnapshotRecord(
                    at_utc_ns=given.clock.now_utc_ns(),
                    snapshot=original.weight_snapshot,
                    snapshot_sha256=original.weight_snapshot_sha256,
                )
            )
            assert producer.capture(digest).bundle == bundle
            assert producer.capture(digest, decision_id="missing-original-decision").bundle is None
            missing_h4 = replace(
                evidence,
                snapshots=tuple(
                    row
                    for row in evidence.snapshots or ()
                    if not isinstance(row.record, (WeightSnapshotRecord, WeightSnapshotRecordV2))
                    or row.record.snapshot.horizon_s != 14400
                ),
            )
            assert (
                capture_used_weights(missing_h4).reason
                == "USED_WEIGHTS_HORIZON_SNAPSHOT_UNAVAILABLE"
            )
            after = given.journal.replay()
            clock = given.clock
        with (
            BrainJournal.open(
                tmp_path / "journal", clock, state_digest=provider_state_digest
            ) as journal,
            PackStore(tmp_path / "packs") as store,
        ):
            restored = OriginalUsedWeightsProducer(
                OriginalDecisionEvidenceReader(journal, store.get)
            )
            assert journal.replay() == after
            assert restored.capture(digest).bundle == bundle
            assert restored.capture("0" * 64).bundle is None
            assert journal.replay() == after

    asyncio.run(run())
