"""Real discussion producer through Core and journal; declared DATA, no native authority."""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_original_timing_labels import timed_forecast_chain
from tests.unit.brain.test_original_timing_runtime import Channel, Observations
from tests.unit.brain.test_runtime import TREE
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Real opt-in file-custody fixture.
from trader.agent.brain.candidates import CandidateBook
from trader.agent.brain.discussion_engine import DiscussionEngine, EpisodeRun
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.prompts import compile_discussion_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection
from trader.agent.brain.runtime import BrainRuntime
from trader.config.secret_scan import brain_output_has_secret, looks_like_prompt_secret
from trader_domain.brain_catalog import Role
from trader_domain.brain_ensemble import EnsemblePolicy, OutcomeKind, RoleRouting
from trader_domain.brain_ids import episode_id_of, request_id_of
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    CheckStatus,
    CycleFinishedRecord,
    DecisionRecordV3,
    JournalEntry,
)
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import BrainCallRequest, BrainReason, LinkFrame, LinkVerb
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader_domain.brain_pack import EvidencePack

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
POLICY = EnsemblePolicy(min_ok=1, debate_rounds=1)
ROUTING = RoleRouting(dict.fromkeys((Role.BULL, Role.RISK, Role.FINAL), (P,)))


class PublicationClock(ManualClock):
    """Declared sequential readings: processing may cross a deadline after receipt.

    receive first captures its exchange point, then OutputCheck captures a UTC/
    monotonic pair. Advance after that pair, before the later journal reading.
    No product checker, journal method, record or decision is replaced.
    """

    def __init__(self) -> None:
        super().__init__(old.AT_NS)
        self._remaining = 0
        self._target = 0

    def delay_publication(self, target_utc_ns: int) -> None:
        assert not self._remaining
        assert target_utc_ns > self.now_utc_ns()
        self._remaining, self._target = 2, target_utc_ns

    def monotonic_ns(self) -> int:
        result = super().monotonic_ns()
        if self._remaining:
            self._remaining -= 1
            if not self._remaining:
                self.advance_ns(self._target - self.now_utc_ns())
        return result


def declared_forecast_prefix(journal: BrainJournal) -> EvidencePack:
    """Append declared source DATA using the journal's actual resulting hash links.

    Existing compiler/forecast/snapshot fixtures supply the original documents
    and observations. Only references to earlier entries are rebased to the
    hashes actually returned by this journal. There is no declared DECISION.
    """
    source = timed_forecast_chain()
    actual: dict[str, str] = {}
    for entry in source.entries:
        row = entry.record
        fields = row.body()
        if isinstance(row, AiCallPlannedRecord):
            fields["started_record_hash"] = actual[row.started_record_hash]
        elif isinstance(row, AiDispatchRecordV3):
            fields["planned_record_hash"] = actual[row.planned_record_hash]
        elif isinstance(row, AiCallRecordV3):
            fields["dispatch_record_hash"] = actual[row.dispatch_record_hash]
        elif isinstance(row, CycleFinishedRecord):
            fields["started_record_hash"] = actual[row.started_record_hash]
            fields["requests"] = tuple(
                type(request).model_validate(
                    {
                        **request.model_dump(mode="python"),
                        "result_record_hash": actual[request.result_record_hash]
                        if request.result_record_hash is not None
                        else None,
                    },
                    strict=True,
                )
                for request in row.requests
            )
        native = type(row).model_validate(fields, strict=True)
        actual[entry.record_hash] = journal.append(native).record_hash
    return source.pack


@dataclass
class World:
    runtime: BrainRuntime
    journal: BrainJournal
    clock: PublicationClock
    channel: Channel
    connected: status_data.CompletedData
    pack: EvidencePack
    engine: DiscussionEngine


@asynccontextmanager
async def world(tmp_path: Path, context_root: Path) -> AsyncIterator[World]:
    clock = PublicationClock()
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy(),
            {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
            {(P, group): old.MODEL for group in ("forecaster", "advisor", "final")},
            prompt_guard=looks_like_prompt_secret,
            output_guard=brain_output_has_secret,
            charter_hash=lambda: "c" * 64,
        )
        observations = Observations(clock)
        runtime.bind_timing_observer(observations.observe)
        async with status_data.owned_runtime(runtime, context_root, tmp_path) as owner:
            channel = Channel(journal)
            connected = await owner.connect(channel)
            try:
                await runtime.start()
                probe = connected.probe(clock)
                future = runtime.submit(probe)
                await asyncio.wait_for(channel.sent.get(), WAIT_S)
                receipt = runtime.receive(connected.session, connected.answer(clock, probe))
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                pack = declared_forecast_prefix(journal)
                loaded = {pack.content_sha256(): pack}
                pooled = ForecastPool(journal, clock, load_pack=loaded.get, minimum_ok=lambda: 1)
                assert pooled.persist(packs.CYCLE).reason is None
                gated = CandidateBook(journal, clock, load_pack=loaded.get, policy=POLICY)
                assert gated.persist(packs.CYCLE).reason is None
                engine = DiscussionEngine(
                    runtime,
                    clock,
                    seats=runtime,
                    prepare=compile_discussion_call,
                    marks=lambda _symbol: Decimal(67000),
                    exchange_ms=lambda: clock.now_utc_ns() // NS_PER_MS,
                    load_pack=loaded.get,
                    policy=POLICY,
                    routing=ROUTING,
                )
                engine.bind_original_timing()
                yield World(runtime, journal, clock, channel, connected, pack, engine)
            finally:
                await runtime.close()


async def produce(
    given: World, *, repair_final: bool = False, delay_publication: bool = False
) -> EpisodeRun:
    """Only the real engine publishes the decision; each native input is declared DATA."""
    episode = episode_id_of(packs.CYCLE, "BTCUSDT")
    task = asyncio.create_task(given.engine.run(episode))
    waiting: asyncio.Task[LinkFrame] | None = None
    final_count = 0
    try:
        while True:
            waiting = asyncio.create_task(given.channel.sent.get())
            done, _ = await asyncio.wait(
                (task, waiting), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            assert done, "actual discussion did not dispatch or finish within the functional wait"
            if task in done:
                return task.result()
            frame = waiting.result()
            waiting = None
            assert frame.verb is LinkVerb.CALL_REQUEST
            request = frame.body
            assert isinstance(request, BrainCallRequest)
            if request.role is Role.FINAL:
                final_count += 1
                text = (
                    "{"
                    if repair_final and final_count == 1
                    else json.dumps(packs.decision_answer(given.pack))
                )
            else:
                text = json.dumps(packs.advisor_answer(given.pack, request.role.value))
            native = old.call_result(
                request_id=request.request_id,
                account_id=request.account_id,
                model=request.model_id,
                model_reported=request.model_id,
                output_json=text,
                output_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                started_utc_ns=given.clock.now_utc_ns(),
                received_utc_ns=given.clock.now_utc_ns(),
                latency_ms=0,
            )
            if delay_publication and request.role is Role.FINAL:
                given.clock.delay_publication(request.deadline_utc_ns + 1)
            receipt = given.runtime.receive(given.connected.session, native)
            assert receipt is not None
            if request.role is Role.FINAL and not (repair_final and final_count == 1):
                assert isinstance(receipt.parsed, Parsed)
    finally:
        for pending in (waiting, task):
            if pending is not None and not pending.done():
                pending.cancel()
        await asyncio.gather(
            *(pending for pending in (waiting, task) if pending is not None), return_exceptions=True
        )


def published(given: World, result: EpisodeRun) -> tuple[JournalEntry, DecisionRecordV3]:
    assert result.reason is None
    assert result.decision_hash is not None
    entry = next(row for row in given.journal.replay() if row.record_hash == result.decision_hash)
    assert isinstance(entry.record, DecisionRecordV3)
    return entry, entry.record


def test_repaired_final_keeps_logical_vote_and_actual_attempt_one_receipt(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with world(tmp_path, owned_status_files) as given:
            result = await produce(given, repair_final=True)
            entry, decision = published(given, result)
            calls = [
                row
                for row in given.journal.replay()
                if isinstance(row.record, AiCallRecordV3) and row.record.role is Role.FINAL
            ]
            assert len(calls) == 2
            first, repaired = calls[0].record, calls[1].record
            assert isinstance(first, AiCallRecordV3)
            assert isinstance(repaired, AiCallRecordV3)
            assert first.attempt == 0
            assert first.check_reason is BrainReason.INVALID_OUTPUT
            assert repaired.attempt == 1
            assert repaired.check is CheckStatus.PARSED
            assert first.deadline_utc_ns == repaired.deadline_utc_ns
            assert decision.outcome.kind is OutcomeKind.DECIDED
            assert decision.outcome.final is not None
            assert decision.outcome.final.request_id == request_id_of(
                decision.episode_id, Role.FINAL, P, 0, round_no=repaired.round_no
            )
            assert decision.outcome.final.request_id != repaired.request_id
            assert decision.final_call_record_hash == calls[1].record_hash
            assert decision.published.exchange_ms is not None
            projection = BrainReadProjection(given.journal.replay())
            shown = projection.log_view(as_of_ms=decision.published.exchange_ms)
            assert any(row.record == decision for row in shown.rows)
            assert entry.record_hash == result.decision_hash

    asyncio.run(run())


def test_on_time_core_final_survives_later_journal_and_publication_reading(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with world(tmp_path, owned_status_files) as given:
            result = await produce(given, delay_publication=True)
            _entry, decision = published(given, result)
            call = next(
                row.record
                for row in given.journal.replay()
                if isinstance(row.record, AiCallRecordV3) and row.record.role is Role.FINAL
            )
            assert isinstance(call, AiCallRecordV3)
            assert call.check is CheckStatus.PARSED
            assert call.received.observation is not None
            assert call.received.observation.host_utc_ns <= call.deadline_utc_ns < call.at_utc_ns
            assert decision.outcome.kind is OutcomeKind.DECIDED
            assert decision.published.exchange_ms is not None
            shown = BrainReadProjection(given.journal.replay()).log_view(
                as_of_ms=decision.published.exchange_ms
            )
            assert any(row.record == decision for row in shown.rows)

    asyncio.run(run())
