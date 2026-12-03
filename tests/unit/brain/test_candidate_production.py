"""Actual production boundary must hand durable healthy POOLs to the candidate owner.

The existing three-provider fixture supplies native account/STATUS/activation,
PROBE, request/result and physical-journal mechanics. Its market pack, clock and
transport inputs remain declared public unit DATA, not a native CLI, paid call,
HUMAN authentication, actual Hub publication or PAPER acceptance. No candidate
or decision is inserted by this test. The original production task's failure is
observed directly rather than hidden behind a blind frame timeout.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.test_hb1_actual_producers import (
    DISCUSSION_POLICY,
    ProducerWorld,
    Q,
    native_answer,
    world,
)
from tests.unit.brain.test_hb1_final_fallback import MODEL, TREE, R, connect_grok
from tests.unit.brain.test_original_timing_runtime import WAIT_S
from tests.unit.config.support import HUMAN, row
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing actual opt-in STATUS file fixture.
from tests.unit.service.canary_status_fixture import MODEL as CODEX_MODEL
from tests.unit.service.test_brain_daily_snapshots import UnitObservedTime
from trader.agent.brain.candidates import candidate_plan
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.pool import original_call_plan
from trader.config.brain_keys import (
    AI_EARLY_CYCLE_OFFSET_S,
    AI_EARLY_ENABLED,
    AI_EARLY_FORECAST_DEADLINE_S,
    AI_EARLY_HORIZONS_S,
    AI_EARLY_SYMBOLS,
    DEBATE_DEDUPE_S,
    DEBATE_MAX_PER_DAY,
    DEBATE_ROUNDS,
    ENSEMBLE_CANDIDATE_MIN_EDGE,
    ENSEMBLE_MODE,
    ENSEMBLE_POOL_MIN_OK,
    MIN_GAP_KEYS,
    MODEL_KEYS,
    RAMP_KEYS,
)
from trader.sys.service.brain_cycle import cycle_policy, production_cycle
from trader_domain.brain_catalog import Role
from trader_domain.brain_ensemble import Candidate
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    CandidateRecord,
    CheckStatus,
    CycleFinishedRecord,
    CycleRequestState,
    CycleStartedRecordV3,
    GateVerdict,
    PoolRecord,
    PredictionRecord,
)
from trader_domain.brain_specs import GROK_SPEC
from trader_domain.brain_wire import BrainCallRequest, LinkVerb
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.cycle import BrainCycleEngine, CycleRun


def declared_answer(pack: EvidencePack, role: Role) -> packs.JsonObject:
    """Public unit transport DATA for the role the actual owner issued."""
    if role is Role.FORECASTER:
        document = packs.forecast_answer(pack)
        document["forecasts"] = [
            item for item in document["forecasts"] if item["symbol"] == "BTCUSDT"
        ]
        for item in document["forecasts"]:
            item["h1"] = {"up_pct": 70, "flat_pct": 20, "down_pct": 10}
            item["h4"] = {"up_pct": 70, "flat_pct": 20, "down_pct": 10}
        return document
    if role is Role.FINAL:
        return packs.decision_answer(pack)
    assert role in {Role.BULL, Role.BEAR, Role.RISK}
    return packs.advisor_answer(pack, role.value)


async def complete_production_boundary(
    given: ProducerWorld, cycle: BrainCycleEngine, boundary: int, pack: EvidencePack
) -> CycleRun:
    """Drive only actual issued requests, racing each wait with the original owner."""
    task = asyncio.create_task(cycle.run_boundary(boundary))
    waiting = {
        asyncio.create_task(channel.sent.get()): provider
        for provider, channel in given.channels.items()
    }
    try:
        while True:
            done, _ = await asyncio.wait(
                (task, *waiting), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            assert done, "production boundary neither dispatched nor reached its real terminal"
            for completed in tuple(waiting):
                if completed not in done:
                    continue
                provider = waiting.pop(completed)
                frame = completed.result()
                assert frame.verb is LinkVerb.CALL_REQUEST
                assert isinstance(frame.body, BrainCallRequest)
                request = frame.body
                assert request.pack_sha256 == pack.content_sha256()
                assert request.pack_ref == pack.pack_ref
                document = declared_answer(pack, request.role)
                receipt = given.runtime.receive(
                    given.sessions[provider],
                    native_answer(given, provider, request, json.dumps(document)),
                )
                assert receipt is not None
                assert isinstance(receipt.parsed, Parsed)
                waiting[asyncio.create_task(given.channels[provider].sent.get())] = provider
            if task in done:
                return task.result()
    finally:
        for child in waiting:
            if not child.done():
                child.cancel()
        if not task.done():
            task.cancel()
        for retired in (*waiting, task):
            with suppress(asyncio.CancelledError):
                await retired


def test_actual_production_boundary_publishes_candidate_after_healthy_pool(  # noqa: PLR0915 -- One native factory/journal/three-provider lifetime.
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Keep the actual original owner and physical evidence in one lifetime.
        rows = (
            *(
                row(MODEL_KEYS[R, group], json.dumps(MODEL), actor=HUMAN)
                for group in ("forecaster", "advisor")
            ),
            row(MODEL_KEYS[Q, "final"], json.dumps(CODEX_MODEL), actor=HUMAN),
            row(MIN_GAP_KEYS[R], "0", actor=HUMAN),
            row(RAMP_KEYS[R], "false", actor=HUMAN),
            row(AI_EARLY_ENABLED, "true", actor=HUMAN),
            row(AI_EARLY_SYMBOLS, '["BTCUSDT"]', actor=HUMAN),
            row(AI_EARLY_HORIZONS_S, "[3600,14400]", actor=HUMAN),
            row(AI_EARLY_CYCLE_OFFSET_S, "30", actor=HUMAN),
            row(AI_EARLY_FORECAST_DEADLINE_S, "600", actor=HUMAN),
            row(ENSEMBLE_POOL_MIN_OK, "1", actor=HUMAN),
            row(ENSEMBLE_MODE, '"DISCUSSION"', actor=HUMAN),
            row(ENSEMBLE_CANDIDATE_MIN_EDGE, '"0.15"', actor=HUMAN),
            row(DEBATE_ROUNDS, "1", actor=HUMAN),
            row(DEBATE_MAX_PER_DAY, "12", actor=HUMAN),
            row(DEBATE_DEDUPE_S, "3600", actor=HUMAN),
        )
        async with world(
            tmp_path,
            owned_status_files,
            mixed=True,
            extra_specs=(replace(GROK_SPEC, tree_sha256=TREE),),
            extra_rows=rows,
            initial_snapshots=False,
        ) as given:
            await connect_grok(given, owned_status_files)
            # Retire the unused fixture engine; only the production factory owns this boundary.
            await given.cycle.close()
            facts = given.pack.facts_of("BTCUSDT")
            assert facts is not None
            pack = EvidencePack.seal(as_of_exch_ms=given.pack.as_of_exch_ms, symbols=(facts,))
            given.store.put(pack)
            builds: list[tuple[int, tuple[str, ...]]] = []

            def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
                builds.append((cut, symbols))
                assert symbols == ("BTCUSDT",)
                assert cut == pack.as_of_exch_ms
                assert given.store.get(pack.content_sha256()) == pack
                return PackBuild(pack, ())

            # Existing owned-unit contract, same ManualClock; no native clock claim.
            exchange = UnitObservedTime(given.clock)
            policy = cycle_policy(given.files)
            now = exchange.corrected_utc_ns() // NS_PER_MS
            period = policy.cadence_s * 1000
            boundary = now // period * period
            due = boundary + policy.cycle_offset_s * 1000
            assert due <= now <= due + policy.forecast_deadline_s * 1000
            assert policy.enabled
            production = production_cycle(given.runtime, given.files, build, exchange, given.store)
            try:
                result = await complete_production_boundary(given, production, boundary, pack)
                assert result.state == "COMPLETE"
                assert builds == [(pack.as_of_exch_ms, ("BTCUSDT",))]
                entries = given.journal.replay()
                by_hash = {entry.record_hash: entry for entry in entries}
                (start,) = (
                    entry.record
                    for entry in entries
                    if isinstance(entry.record, CycleStartedRecordV3)
                    and entry.record.cycle_id == result.cycle_id
                )
                assert (start.pack_sha256, start.pack_ref) == (
                    pack.content_sha256(),
                    pack.pack_ref,
                )
                (finish,) = (
                    entry.record
                    for entry in entries
                    if isinstance(entry.record, CycleFinishedRecord)
                    and entry.record.cycle_id == result.cycle_id
                )
                assert len(finish.requests) == 3
                assert all(
                    row.state is CycleRequestState.RESULT_RECORDED for row in finish.requests
                )
                for outcome in finish.requests:
                    call = by_hash[outcome.result_record_hash or ""].record
                    assert isinstance(call, AiCallRecordV3)
                    assert call.check is CheckStatus.PARSED
                    debit = by_hash[call.dispatch_record_hash]
                    assert isinstance(debit.record, AiDispatchRecordV3)
                    planned = by_hash[debit.record.planned_record_hash]
                    assert isinstance(planned.record, AiCallPlannedRecord)
                    original = original_call_plan(call, debit, planned)
                    assert original.original_deadline == start.forecast_deadline
                    assert original.request.pack_sha256 == pack.content_sha256()
                    assert call.received.exchange_ms is not None
                    assert call.received.exchange_ms <= start.forecast_deadline.deadline_exch_ms
                predictions = [
                    entry.record
                    for entry in entries
                    if isinstance(entry.record, PredictionRecord)
                    and entry.record.cycle_id == result.cycle_id
                ]
                assert len(predictions) == 3
                pools = [
                    entry.record
                    for entry in entries
                    if isinstance(entry.record, PoolRecord)
                    and entry.record.cycle_id == result.cycle_id
                ]
                assert len(pools) == 2
                assert all(pool.pool.quorum_met and pool.pool.ok_voters == 3 for pool in pools)
                # Pure precondition only: never call CandidateBook.persist or insert a verdict.
                # Preserve any real original-history refusal here as the earlier cause.
                eligible = candidate_plan(
                    entries,
                    result.cycle_id,
                    load_pack=given.store.get,
                    policy=DISCUSSION_POLICY,
                )
                admitted = [item for item in eligible.gated if isinstance(item.verdict, Candidate)]
                assert admitted, "the original healthy physical POOL must be eligible"
                actual = [
                    entry.record
                    for entry in entries
                    if isinstance(entry.record, CandidateRecord)
                    and entry.record.cycle_id == result.cycle_id
                    and entry.record.verdict is GateVerdict.CANDIDATE
                ]
                assert actual, "production ended at POOL without its durable CANDIDATE handoff"
                assert {record.symbol for record in actual} == {
                    item.result.subject.symbol for item in admitted
                }
            finally:
                await production.close()

    asyncio.run(run())
