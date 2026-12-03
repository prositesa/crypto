"""Actual cycle/discussion producers with declared unit DATA, no native custody.

The real Runtime, STATUS owner, journal, pack store and maintained projection
are used. No completed cycle or decision is supplied by a fixture.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_hb1_result_completion import physical_journal
from tests.unit.brain.test_original_timing_runtime import (
    WAIT_S,
    Observations,
    frame_before_terminal,
)
from tests.unit.brain.test_pool_runtime import snapshots
from tests.unit.brain.test_runtime import TREE, probe
from tests.unit.brain.test_runtime import Channel as LegacyChannel
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import canary_status_fixture as codex_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Real opt-in STATUS file custody.
from trader.agent.brain.candidates import CandidateBook
from trader.agent.brain.cycle import BrainCycleEngine, CyclePolicy, CycleRun
from trader.agent.brain.discussion_engine import DiscussionEngine, EpisodeRun
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.prompts import compile_discussion_call, compile_forecast_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection
from trader.agent.brain.runtime import BrainJob, BrainRuntime, CoreInvocationProducer
from trader.config.brain_keys import AI_BOOK, MIN_GAP_KEYS, MODEL_KEYS, RAMP_KEYS, AiBook
from trader.config.secret_scan import brain_output_has_secret, looks_like_prompt_secret
from trader.config.settings import build_settings
from trader.sys.service.brain_admin import SettingsFile, snapshot
from trader.sys.service.brain_packs import PackStore
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import EnsemblePolicy, OutcomeKind, RoleRouting
from trader_domain.brain_ids import episode_id_of, request_id_of
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecord,
    AiDispatchRecordV3,
    CycleFinishedRecord,
    CycleRequestState,
    DecisionRecordV3,
    FinalDecisionOrigin,
    PoolRecord,
    PredictionRecord,
)
from trader_domain.brain_specs import CLAUDE_SPEC, CODEX_SPEC
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainInvocationV1,
    BrainReason,
    LinkFrame,
    LinkVerb,
)
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.agent.brain.runtime import Session
    from trader.config import ConfigRow
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_specs import ProviderSpec

Q = ProviderId.CODEX_CLI
CANARY = "tvk1:public-producer-test-data"
DISCUSSION_POLICY = EnsemblePolicy(min_ok=1, debate_rounds=1)
ROUTING = RoleRouting(dict.fromkeys((Role.BULL, Role.RISK, Role.FINAL), (P,)))


class Channel(LegacyChannel):
    """The existing STATUS DATA channel also admits actual original-timing debits."""

    async def send(self, frame: LinkFrame) -> None:
        if frame.verb in {LinkVerb.PROBE_CANARY, LinkVerb.CALL_REQUEST}:
            assert isinstance(frame.body, BrainCallRequest)
            assert any(
                isinstance(entry.record, (AiDispatchRecord, AiDispatchRecordV3))
                and entry.record.request_id == frame.body.request_id
                for entry in self.journal.replay()
            )
        self.sent.put_nowait(frame)


@dataclass
class ProducerWorld:
    runtime: BrainRuntime
    journal: BrainJournal
    clock: ManualClock
    observations: Observations
    pack: EvidencePack
    store: PackStore
    pool: ForecastPool
    cycle: BrainCycleEngine
    channels: dict[ProviderId, Channel]
    sessions: dict[ProviderId, Session]
    status_owner: status_data.StatusOwnerData
    files: SettingsFile


def select_paper(given: ProducerWorld) -> FinalDecisionOrigin:
    """Select PAPER through the actual HUMAN write; readiness needs fresh probes."""
    reply = given.status_owner.controller.handle(
        aw.AdminWriteV2(
            v=2,
            request_id=f"select-paper-HUMAN-{given.files.generation + 1}-DATA",
            verb=AdminVerb.CYCLE_SET,
            device_id="synthetic-human-device",
            provider_id=None,
            if_settings_sha256=given.files.current_digest,
            changes=(aw.SettingChangeV2(key=AI_BOOK.name, value=AiBook.PAPER.value),),
        )
    )
    assert type(reply) is aw.AdminStateV2
    assert reply.state == "APPLIED"
    origin = given.files.current_paper_origin()
    assert origin is not None
    assert (
        origin.settings_generation,
        origin.settings_record_hash,
        origin.settings_sha256,
    ) == (given.files.generation, given.files.record_hash, given.files.current_digest)
    return origin


def native_answer(
    given: ProducerWorld, provider: ProviderId, request: BrainCallRequest, text: str
) -> BrainCallResult:
    """An external transport input, authenticated against its actual pending call."""
    return old.call_result(
        request_id=request.request_id,
        provider_id=provider,
        account_id=request.account_id,
        model=request.model_id,
        model_reported=request.model_id,
        cli_version=given.sessions[provider].hello.cli_version,
        output_json=text,
        output_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        started_utc_ns=given.clock.now_utc_ns(),
        received_utc_ns=given.clock.now_utc_ns(),
        latency_ms=0,
    )


async def activate_probes(
    given: ProducerWorld,
    accounts: dict[ProviderId, str],
    *,
    native_invocations: bool = False,
) -> None:
    for provider, account in accounts.items():
        original = probe(given.clock, account=account)
        fields = original.request.model_dump(mode="python")
        fields.update(
            request_id=request_id_of(original.request.cycle_id, Role.FORECASTER, provider, 0),
            model_id=old.MODEL if provider is P else codex_data.MODEL,
        )
        request = BrainCallRequest.model_validate(fields, strict=True)
        job = BrainJob(provider, request, None, None, 0, 0, None, "unit-echo")
        if native_invocations:
            job = replace(job, invocation=InvocationIntent.probe())
        future = given.runtime.submit(job)
        frame = await asyncio.wait_for(given.channels[provider].sent.get(), WAIT_S)
        if native_invocations:
            assert frame.verb is LinkVerb.CALL_INVOKE
            assert isinstance(frame.body, BrainInvocationV1)
            assert frame.body.request == request
        receipt = given.runtime.receive(
            given.sessions[provider],
            native_answer(given, provider, request, json.dumps({"ok": True, "echo": "unit-echo"})),
        )
        assert receipt is await asyncio.wait_for(future, WAIT_S)


@asynccontextmanager
async def world(  # noqa: PLR0913, PLR0915 -- Optional clock/native opt-in shares this existing fixture's one owner and cleanup lifetime.
    tmp_path: Path,
    root: Path,
    *,
    mixed: bool = False,
    extra_specs: tuple[ProviderSpec, ...] = (),
    extra_rows: tuple[ConfigRow, ...] = (),
    initial_snapshots: bool = True,
    bind_paper_origin: bool = False,
    clock: ManualClock | None = None,
    native_invocations: bool = False,
) -> AsyncIterator[ProducerWorld]:
    providers = (P, Q) if mixed else (P,)
    model_rows = [
        row(MODEL_KEYS[P, group], json.dumps(old.MODEL), actor=HUMAN)
        for group in ("forecaster", "advisor", "final")
    ]
    if mixed:
        model_rows.append(
            row(MODEL_KEYS[Q, "forecaster"], json.dumps(codex_data.MODEL), actor=HUMAN)
        )
    base = build_settings(
        valid_bootstrap(),
        tuple(model_rows)
        + tuple(
            value
            for provider in providers
            for value in (
                row(MIN_GAP_KEYS[provider], "0", actor=HUMAN),
                row(RAMP_KEYS[provider], "false", actor=HUMAN),
            )
        )
        + extra_rows,
    )
    settings, models = snapshot(base)
    clock = ManualClock(old.AT_NS) if clock is None else clock
    directory, settings_dir, pack_dir = (
        tmp_path / "journal",
        tmp_path / "settings",
        tmp_path / "packs",
    )
    for path in (directory, settings_dir, pack_dir):
        path.mkdir(mode=0o700)
    with (
        BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal,
        PackStore(pack_dir) as store,
    ):
        specs = {P: replace(CLAUDE_SPEC, tree_sha256=TREE)}
        if mixed:
            specs[Q] = replace(CODEX_SPEC, tree_sha256=codex_data.TREE)
        specs.update((spec.provider, spec) for spec in extra_specs)
        runtime = BrainRuntime(
            journal,
            clock,
            settings,
            specs,
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=lambda: "c" * 64,
            output_guard=brain_output_has_secret,
        )
        observations = Observations(clock)
        runtime.bind_timing_observer(observations.observe)
        files = SettingsFile(settings_dir, journal, base)
        if bind_paper_origin:
            runtime.bind_paper_origin_reader(files.current_paper_origin)
        owner, admin = status_data.bind_owner(runtime, base, files, root)
        if native_invocations:
            runtime.bind_invocations(
                CoreInvocationProducer(journal, clock, publisher=owner.publisher)
            )
        channels = {provider: Channel(journal) for provider in providers}
        cycle: BrainCycleEngine | None = None
        try:
            connected = await owner.connect(channels[P])
            sessions = {P: connected.session}
            accounts = {P: connected.account}
            if mixed:
                sessions[Q], accounts[Q] = await codex_data._connect(
                    runtime, admin, files, owner.publisher, channels[Q], root, model_set=True
                )
            await runtime.start()
            pack = packs.evidence_pack(as_of_ms=clock.now_utc_ns() // NS_PER_MS)
            store.put(pack)
            pooled = ForecastPool(journal, clock, load_pack=store.get, minimum_ok=lambda: 1)
            cycle = BrainCycleEngine(
                runtime,
                clock,
                build_pack=lambda _cut, _symbols: PackBuild(pack, ()),
                exchange_ms=lambda: clock.now_utc_ns() // NS_PER_MS,
                policy=lambda: CyclePolicy(
                    enabled=True,
                    symbols=("BTCUSDT", "ETHUSDT"),
                    cycle_offset_s=30,
                    forecast_deadline_s=600,
                    horizons_s=(3600, 14400),
                    max_repair=1,
                ),
                prepare=compile_forecast_call,
                pool=pooled,
            )
            cycle.bind_original_timing()
            given = ProducerWorld(
                runtime,
                journal,
                clock,
                observations,
                pack,
                store,
                pooled,
                cycle,
                channels,
                sessions,
                owner,
                files,
            )
            await activate_probes(given, accounts, native_invocations=native_invocations)
            if initial_snapshots:
                snapshots(journal, clock, pack, old.MODEL)
            assert {route.provider_id for route in runtime.forecast_routes()} == set(providers)
            yield given
        finally:
            try:
                if cycle is not None:
                    await cycle.close()
                await runtime.close()
            finally:
                files.close()


async def forecast_cycle(
    given: ProducerWorld, *, secret_provider: ProviderId | None = None
) -> CycleRun:
    task = asyncio.create_task(given.cycle.run_boundary(packs.AS_OF_MS))
    try:
        for provider, channel in given.channels.items():
            frame = await frame_before_terminal(channel.sent, task)
            assert frame.verb is LinkVerb.CALL_REQUEST
            assert isinstance(frame.body, BrainCallRequest)
            document = packs.forecast_answer(given.pack)
            for item in document["forecasts"]:
                item["h1"] = {"up_pct": 70, "flat_pct": 20, "down_pct": 10}
                item["h4"] = {"up_pct": 70, "flat_pct": 20, "down_pct": 10}
                if provider is secret_provider:
                    item["rationale"] = CANARY
            native = native_answer(given, provider, frame.body, json.dumps(document))
            receipt = given.runtime.receive(given.sessions[provider], native)
            assert receipt is not None
            if provider is secret_provider:
                assert isinstance(receipt.parsed, Abstain)
                assert receipt.parsed.reason is BrainReason.INVALID_OUTPUT
            else:
                assert isinstance(receipt.parsed, Parsed)
        return await asyncio.wait_for(task, WAIT_S)
    finally:
        if not task.done():
            task.cancel()
        with suppress(asyncio.CancelledError):
            await task


@pytest.mark.parametrize("mixed", [False, True])
def test_actual_cycle_security_completion_preserves_healthy_provider_pool(
    tmp_path: Path, owned_status_files: Path, mixed: bool
) -> None:
    async def run() -> None:
        async with world(tmp_path, owned_status_files, mixed=mixed) as given:
            result = await forecast_cycle(given, secret_provider=Q if mixed else None)
            assert result.state == "COMPLETE"
            entries = given.journal.replay()
            finish = next(
                entry.record for entry in entries if isinstance(entry.record, CycleFinishedRecord)
            )
            assert len(finish.requests) == (2 if mixed else 1)
            assert all(row.state is CycleRequestState.RESULT_RECORDED for row in finish.requests)
            predictions = [
                entry.record for entry in entries if isinstance(entry.record, PredictionRecord)
            ]
            assert len(predictions) == 2
            assert {prediction.provider for prediction in predictions} == {P}
            if mixed:
                (refused,) = [
                    entry for entry in entries if isinstance(entry.record, AiCallRecordV4)
                ]
                assert isinstance(refused.record, AiCallRecordV4)
                assert refused.record.dispatch.provider_id is Q
                assert (
                    next(row for row in finish.requests if row.provider_id is Q).result_record_hash
                    == refused.record_hash
                )
            assert CANARY.encode() not in physical_journal(tmp_path / "journal")
            # The actual cycle has already invoked this pool after its durable finish.
            assert given.pool.last_refusal is None
            pools = [entry.record for entry in entries if isinstance(entry.record, PoolRecord)]
            assert len(pools) == 4
            assert all(row.pool.quorum_met and row.pool.ok_voters == 1 for row in pools)
            assert all({member.provider for member in row.pool.members} == {P} for row in pools)
            before = tuple(entry.line() for entry in entries)
            restored = ForecastPool(
                given.journal, given.clock, load_pack=given.store.get, minimum_ok=lambda: 1
            )
            assert restored.persist(result.cycle_id).reason is None
            assert tuple(entry.line() for entry in given.journal.replay()) == before

    asyncio.run(run())


async def discussion(
    given: ProducerWorld, *, secret: bool, unknown_receipt: bool = False
) -> tuple[EpisodeRun, str]:
    result = await forecast_cycle(given)
    candidates = CandidateBook(
        given.journal, given.clock, load_pack=given.store.get, policy=DISCUSSION_POLICY
    )
    assert candidates.persist(result.cycle_id).reason is None
    engine = DiscussionEngine(
        given.runtime,
        given.clock,
        seats=given.runtime,
        prepare=compile_discussion_call,
        marks=lambda _symbol: Decimal(67000),
        exchange_ms=lambda: given.clock.now_utc_ns() // NS_PER_MS,
        load_pack=given.store.get,
        policy=DISCUSSION_POLICY,
        routing=ROUTING,
    )
    engine.bind_original_timing()
    task = asyncio.create_task(engine.run(episode_id_of(result.cycle_id, "BTCUSDT")))
    waiting: asyncio.Task[LinkFrame] | None = None
    final_hash = ""
    try:
        while True:
            waiting = asyncio.create_task(given.channels[P].sent.get())
            done, _ = await asyncio.wait(
                (task, waiting), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            assert done, (
                "actual discussion neither dispatched nor finished within the functional wait"
            )
            if task in done:
                assert final_hash, "the actual FINAL call was never completed"
                return task.result(), final_hash
            frame = waiting.result()
            waiting = None
            assert frame.verb is LinkVerb.CALL_REQUEST
            assert isinstance(frame.body, BrainCallRequest)
            request = frame.body
            document = (
                packs.decision_answer(given.pack)
                if request.role is Role.FINAL
                else packs.advisor_answer(given.pack, request.role.value)
            )
            if secret and request.role is Role.FINAL:
                document["rationale"] = CANARY
            native = native_answer(given, P, request, json.dumps(document))
            given.observations.unavailable = unknown_receipt and request.role is Role.FINAL
            receipt = given.runtime.receive(given.sessions[P], native)
            given.observations.unavailable = False  # Publication has its own fresh known reading.
            assert receipt is not None
            if request.role is Role.FINAL:
                assert not final_hash, "a Core security refusal must not dispatch a repair"
                final_hash = receipt.journal_hash
                if secret:
                    assert isinstance(receipt.parsed, Abstain)
                    assert receipt.parsed.reason is BrainReason.INVALID_OUTPUT
                else:
                    assert isinstance(receipt.parsed, Parsed)
    finally:
        pending = [child for child in (waiting, task) if child is not None]
        for child in pending:
            if not child.done():
                child.cancel()
        for child in pending:
            with suppress(asyncio.CancelledError):
                await child


@pytest.mark.parametrize("secret", [False, True])
def test_actual_final_publication_retains_its_real_completion_link(
    tmp_path: Path, owned_status_files: Path, secret: bool
) -> None:
    async def run() -> None:
        async with world(tmp_path, owned_status_files) as given:
            prefix = given.journal.replay()
            projection = BrainReadProjection(prefix)
            result, final_hash = await discussion(given, secret=secret)
            assert result.reason is None
            decision = next(
                entry.record
                for entry in given.journal.replay()
                if entry.record_hash == result.decision_hash
            )
            assert isinstance(decision, DecisionRecordV3)
            call = next(
                entry.record for entry in given.journal.replay() if entry.record_hash == final_hash
            )
            assert isinstance(call, AiCallRecordV4 if secret else AiCallRecordV3)
            assert decision.outcome.kind is (
                OutcomeKind.NO_DECISION if secret else OutcomeKind.DECIDED
            )
            assert (decision.outcome.final is None) is secret
            assert decision.final_call_record_hash == final_hash
            assert decision.published.exchange_ms is not None
            projection.extend(given.journal.replay()[len(prefix) :])
            view = projection.log_view(as_of_ms=decision.published.exchange_ms)
            assert view == BrainReadProjection(given.journal.replay()).log_view(
                as_of_ms=decision.published.exchange_ms
            )
            assert any(row.record == decision for row in view.rows)
            assert CANARY.encode() not in physical_journal(tmp_path / "journal")

    asyncio.run(run())


def test_actual_unknown_final_security_receipt_stays_hidden_after_known_publication(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with world(tmp_path, owned_status_files) as given:
            prefix = given.journal.replay()
            projection = BrainReadProjection(prefix)
            result, final_hash = await discussion(given, secret=True, unknown_receipt=True)
            assert result.reason is None
            entries = given.journal.replay()
            decision = next(
                entry.record for entry in entries if entry.record_hash == result.decision_hash
            )
            call = next(entry.record for entry in entries if entry.record_hash == final_hash)
            assert isinstance(decision, DecisionRecordV3)
            assert isinstance(call, AiCallRecordV4)
            assert call.received.exchange_ms is None
            assert decision.published.exchange_ms is not None
            assert decision.outcome.kind is OutcomeKind.NO_DECISION
            assert decision.outcome.final is None
            projection.extend(entries[len(prefix) :])
            view = projection.log_view(as_of_ms=decision.published.exchange_ms)
            assert view == BrainReadProjection(entries).log_view(
                as_of_ms=decision.published.exchange_ms
            )
            assert all(row.record != decision for row in view.rows)
            assert any(isinstance(row.record, PredictionRecord) for row in view.rows)
            assert decision.final_call_record_hash == final_hash
            assert CANARY.encode() not in physical_journal(tmp_path / "journal")

    asyncio.run(run())
