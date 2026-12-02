"""Original journal producer chains remain visible in the metadata-only audit.

The compiled timed forecast fixture is declared codec/unit DATA. Label arrival
uses the original Hub REST/clock owner; V4 and legacy calls use actual Runtime
receipts over synthetic transport DATA. Nothing here proves native custody,
calibration qualification, a paid model request or financial authority.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import suppress
from typing import TYPE_CHECKING

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_hb1_actual_producers import (
    Q,
    forecast_cycle,
    native_answer,
    world,
)
from tests.unit.brain.test_original_timing_runtime import WAIT_S, frame_before_terminal
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing actual private STATUS fixture.
from tests.unit.service.test_brain_label_publication import labelled_world, mature
from trader.agent.brain.cycle import BrainCycleEngine, CyclePolicy
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.scores import scored_join
from trader_domain.brain_calibration_cohort import reduce_original_calibration_records
from trader_domain.brain_catalog import Role
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecord,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecordV3,
    CycleStartedRecord,
    CycleStartedRecordV2,
    CycleStartedRecordV3,
    OutcomeLabelRecordV2,
    PredictionRecord,
)
from trader_domain.brain_wire import BrainCallRequest, LinkVerb
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.brain.test_hb1_actual_producers import ProducerWorld


def test_original_labelled_forecast_audit_keeps_actual_start_plan_debit_call_refs(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with labelled_world(tmp_path) as source:
            await mature(source)
            result = await source.owner.advance()
            assert result.reason is None
            assert len(result.label_ids) == 4
            entries = source.journal.replay()
            original = source.original
            assert isinstance(original.start.record, CycleStartedRecordV3)
            assert isinstance(original.plan.record, AiCallPlannedRecord)
            assert isinstance(original.dispatch.record, AiDispatchRecordV3)
            assert isinstance(original.call.record, AiCallRecordV3)
            assert original.plan.record.started_record_hash == original.start.record_hash
            assert original.dispatch.record.planned_record_hash == original.plan.record_hash
            assert original.call.record.dispatch_record_hash == original.dispatch.record_hash
            labels = tuple(
                entry for entry in entries if isinstance(entry.record, OutcomeLabelRecordV2)
            )
            assert len(labels) == 4
            cut = max(
                entry.record.available.exchange_ms
                for entry in labels
                if isinstance(entry.record, OutcomeLabelRecordV2)
                and entry.record.available.exchange_ms is not None
            )
            joined = scored_join(entries, load_pack=source.packs.get, as_of_ms=cut)
            assert len(joined.rows) == 4
            cell = joined.rows[0].cell
            audit = reduce_original_calibration_records(
                tuple(entry.line() for entry in entries),
                (original.pack,),
                expected_head_sha256=entries[-1].record_hash,
                cell=cell,
                cutoff_utc_ns=source.world.clock.now_utc_ns(),
            )
            refs = {ref.record_hash: ref for ref in audit.source_refs}
            assert (
                refs[original.start.record_hash].position
                < refs[original.plan.record_hash].position
                < refs[original.dispatch.record_hash].position
                < refs[original.call.record_hash].position
            )
            assert len(audit.observations) == len(original.predictions)
            for observation in audit.observations:
                assert not {"MISSING_CYCLE", "MISSING_ACCEPTED_CALL", "MISSING_PACK"}.intersection(
                    observation.flags
                )
                assert tuple(ref.record_hash for ref in observation.cycle_refs) == (
                    original.start.record_hash,
                )
                assert tuple(ref.record_hash for ref in observation.call_refs) == (
                    original.call.record_hash,
                )
                assert observation.pack_variant_hashes == (
                    canonical_sha256(original.pack.model_dump(mode="python", warnings="error")),
                )
                expected = next(
                    entry.record
                    for entry in labels
                    if isinstance(entry.record, OutcomeLabelRecordV2)
                    and entry.record.subject_id == observation.prediction_id
                    and entry.record.horizon_s == cell.horizon_s
                )
                assert isinstance(expected, OutcomeLabelRecordV2)
                facts = dict(observation.facts)
                assert facts["label_available_ms"] == expected.available.exchange_ms
                assert facts["label_ready_ms"] == expected.ready_ms
                assert facts["recorded_check"] == "PARSED"
                assert {
                    "TIMING_UNQUALIFIED",
                    "CLI_MAJOR_UNQUALIFIED",
                    "ROLE_VISIBLE_INPUT_UNQUALIFIED",
                } <= set(observation.flags)
            assert audit.packs[0].market_sha256 == original.pack.content_sha256()

    asyncio.run(run())


async def legacy_forecast(given: ProducerWorld, *, pooled: bool) -> None:
    """Run a real default (un-timed) producer, obtaining START1/2 and CALL1."""
    await given.cycle.close()
    legacy = BrainCycleEngine(
        given.runtime,
        given.clock,
        build_pack=lambda _cut, _symbols: PackBuild(given.pack, ()),
        exchange_ms=lambda: given.clock.now_utc_ns() // NS_PER_MS,
        policy=lambda: CyclePolicy(
            enabled=True,
            symbols=given.pack.symbol_names(),
            cycle_offset_s=30,
            forecast_deadline_s=600,
            horizons_s=(3600, 14400),
            max_repair=1,
        ),
        prepare=compile_forecast_call,
        pool=ForecastPool(
            given.journal, given.clock, load_pack=given.store.get, minimum_ok=lambda: 1
        )
        if pooled
        else None,
    )
    task = asyncio.create_task(legacy.run_boundary(packs.AS_OF_MS))
    try:
        frame = await frame_before_terminal(given.channels[P].sent, task)
        assert frame.verb is LinkVerb.CALL_REQUEST
        assert isinstance(frame.body, BrainCallRequest)
        assert frame.body.role is Role.FORECASTER
        receipt = given.runtime.receive(
            given.sessions[P],
            native_answer(given, P, frame.body, json.dumps(packs.forecast_answer(given.pack))),
        )
        assert receipt is not None
        assert isinstance(receipt.parsed, Parsed)
        result = await asyncio.wait_for(task, WAIT_S)
        assert result.state == "COMPLETE"
        entries = given.journal.replay()
        (start,) = (
            entry
            for entry in entries
            if isinstance(entry.record, (CycleStartedRecord, CycleStartedRecordV2))
        )
        assert type(start.record) is (CycleStartedRecordV2 if pooled else CycleStartedRecord)
        call = next(entry for entry in entries if entry.record_hash == receipt.journal_hash)
        assert isinstance(call.record, AiCallRecord)
        joined = scored_join(
            entries, load_pack=given.store.get, as_of_ms=given.clock.now_utc_ns() // NS_PER_MS
        )
        cell = next(
            cell for cell, _ in joined.seen if cell.provider is P and cell.horizon_s == 3600
        )
        audit = reduce_original_calibration_records(
            tuple(entry.line() for entry in entries),
            (given.pack,),
            expected_head_sha256=entries[-1].record_hash,
            cell=cell,
            cutoff_utc_ns=given.clock.now_utc_ns(),
        )
        assert len(audit.observations) == 2
        for observation in audit.observations:
            assert "MISSING_CYCLE" not in observation.flags
            assert "MISSING_ACCEPTED_CALL" not in observation.flags
            assert tuple(ref.record_hash for ref in observation.cycle_refs) == (start.record_hash,)
            assert tuple(ref.record_hash for ref in observation.call_refs) == (call.record_hash,)
    finally:
        if not task.done():
            task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        await legacy.close()


def test_security_absence_and_legacy_producer_versions_remain_explicit_in_audit(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        timed = tmp_path / "timed"
        timed.mkdir(mode=0o700)
        async with world(timed, owned_status_files, mixed=True) as given:
            result = await forecast_cycle(given, secret_provider=Q)
            assert result.state == "COMPLETE"
            entries = given.journal.replay()
            (refused,) = (entry for entry in entries if isinstance(entry.record, AiCallRecordV4))
            assert isinstance(refused.record, AiCallRecordV4)
            (start,) = (
                entry.record for entry in entries if isinstance(entry.record, CycleStartedRecordV3)
            )
            assert given.pack.as_of_exch_ms != start.boundary_exch_ms
            assert not any(
                isinstance(entry.record, PredictionRecord) and entry.record.provider is Q
                for entry in entries
            )
            joined = scored_join(
                entries, load_pack=given.store.get, as_of_ms=given.clock.now_utc_ns() // NS_PER_MS
            )
            cell = next(
                cell for cell, _ in joined.seen if cell.provider is P and cell.horizon_s == 3600
            )
            audit = reduce_original_calibration_records(
                tuple(entry.line() for entry in entries),
                (given.pack,),
                expected_head_sha256=entries[-1].record_hash,
                cell=cell,
                cutoff_utc_ns=given.clock.now_utc_ns(),
            )
            matches = [
                row for row in audit.call_attempts if row.logical_id == refused.record.request_id
            ]
            assert len(matches) == 1, "actual V4 refusal must remain an explicit audit attempt"
            refusal = matches[0]
            assert tuple(ref.record_hash for ref in refusal.refs) == (refused.record_hash,)
            assert "TECHNICAL_OR_REJECTED_ATTEMPT" in refusal.flags
            assert dict(refusal.facts)["check"] == "ABSTAIN"
            assert not any(
                dict(observation.facts)["provider"] == Q.value for observation in audit.observations
            )
            for observation in audit.observations:
                assert "MISSING_CYCLE" not in observation.flags
                assert "MISSING_ACCEPTED_CALL" not in observation.flags
                assert "CYCLE_CONTEXT_MISMATCH" not in observation.flags
        for pooled in (False, True):
            directory = tmp_path / ("legacy2" if pooled else "legacy1")
            directory.mkdir(mode=0o700)
            async with world(directory, owned_status_files) as given:
                await legacy_forecast(given, pooled=pooled)

    asyncio.run(run())
