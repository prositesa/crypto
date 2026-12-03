"""Real Core invocation/publisher lineage with declared model/STATUS transport DATA.

No INV, Candidate, opening or Decision is inserted by the control. The original
producer is bound before sessions; the test consumes its closed encoded frames.
This proves no provider execution, native OS custody, PAPER or P14 authority.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain import test_hb1_actual_producers as inputs
from tests.unit.brain import test_hb1_final_fallback as third
from tests.unit.brain.test_candidate_production import declared_answer
from tests.unit.brain.test_final_v2_production import final_v2_answer
from tests.unit.brain.test_original_timing_runtime import (
    WAIT_S,
    Observations,
    frame_before_terminal,
)
from tests.unit.brain.test_runtime import TREE, probe
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import canary_status_fixture as codex_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Actual opt-in STATUS owner fixture.
from tests.unit.service.test_brain_daily_snapshots import UnitObservedTime
from trader.agent.brain.decision_evidence import OriginalDecisionEvidenceReader
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, BrainRuntime, CoreInvocationProducer
from trader.config.brain_keys import (
    AI_EARLY_CADENCE_S,
    AI_EARLY_CYCLE_OFFSET_S,
    AI_EARLY_ENABLED,
    AI_EARLY_FORECAST_DEADLINE_S,
    AI_EARLY_HORIZONS_S,
    AI_EARLY_SYMBOLS,
    DEBATE_DEDUPE_S,
    DEBATE_DRIFT_SIGMA,
    DEBATE_MAX_PER_DAY,
    DEBATE_ROUNDS,
    ENSEMBLE_CANDIDATE_MIN_EDGE,
    ENSEMBLE_MODE,
    ENSEMBLE_POOL_MIN_OK,
    MIN_GAP_KEYS,
    MODEL_KEYS,
    RAMP_KEYS,
)
from trader.config.secret_scan import brain_output_has_secret, looks_like_prompt_secret
from trader.config.settings import build_settings
from trader.sys.service.brain_admin import SettingsFile, snapshot
from trader.sys.service.brain_cycle import cycle_policy, production_cycle
from trader.sys.service.brain_packs import PackStore
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import UID_OF, ProviderId, Role
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_invocation import InvocationIntent, read_call_export
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_pack import EvidencePack
from trader_domain.brain_records import (
    AdminVerb,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CycleStartedRecordV3,
    DecisionRecordV3,
    JournalEntry,
)
from trader_domain.brain_specs import CLAUDE_SPEC, CODEX_SPEC, GROK_SPEC
from trader_domain.brain_wire import (
    AccountStatusCheckV1,
    AccountStatusReportV1,
    BrainCallRequest,
    BrainInvocationV1,
    BrainInvocationV2,
    LinkVerb,
    RunnerHello,
    SignInEvent,
    SignInState,
    decode_frame,
    encode_frame,
    raw_call_bytes,
)
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

P, Q, R = ProviderId.CLAUDE_CLI, ProviderId.CODEX_CLI, ProviderId.GROK_CLI


async def _third_status(given: inputs.ProducerWorld, root: Path) -> str:
    """Same existing third-provider HUMAN/STATUS constructors, before any probe."""
    owner = given.status_owner
    channel = inputs.Channel(given.journal)
    session = given.runtime.attach(
        UID_OF[R] + 30,
        RunnerHello(
            provider_id=R,
            cli_version=GROK_SPEC.version_pin,
            tree_sha256=third.TREE,
            start_nonce="0123456789abcdef0123456789abcdef",
        ),
        channel,
    )
    given.channels[R], given.sessions[R] = channel, session
    account = third.applied(owner.controller.handle(third.action(AdminVerb.ACCOUNT_ADD))).account_id
    assert account is not None
    third.applied(owner.controller.handle(third.action(AdminVerb.ACCOUNT_ACTIVATE, account)))
    enabled = owner.controller.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="native-evidence-grok-enable-DATA",
            verb=AdminVerb.PROVIDER_ENABLE,
            device_id="synthetic-human-device",
            provider_id=R,
            if_settings_sha256=given.files.current_digest,
            changes=(),
        )
    )
    assert isinstance(enabled, aw.AdminStateV2)
    assert enabled.state == "APPLIED"
    sid = third.applied(
        owner.controller.handle(third.action(AdminVerb.SIGNIN_START, account))
    ).session_id
    assert sid is not None
    start = await asyncio.wait_for(channel.sent.get(), WAIT_S)
    assert start.verb is LinkVerb.SIGNIN_START
    given.runtime.signin_event(
        session,
        SignInEvent(
            session_id=sid,
            provider_id=R,
            account_id=account,
            state=SignInState.VERIFYING,
            url=None,
            user_code=None,
            needs_paste=False,
            expires_utc_ns=None,
            reason=None,
        ),
    )
    intent = given.runtime.pending_status(session, sid)
    assert intent is not None
    path = root / "status" / f"{R.value}.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == intent.context_sha256
    owner.publisher.check_status(intent)
    frame = await asyncio.wait_for(channel.sent.get(), WAIT_S)
    assert frame.verb is LinkVerb.ACCOUNT_CHECK
    assert isinstance(frame.body, AccountStatusCheckV1)
    assert frame.body.operation_id == intent.operation_id
    assert path.read_bytes() == raw
    given.runtime.account_status(
        session,
        AccountStatusReportV1(
            operation_version=1,
            session_id=sid,
            operation_id=intent.operation_id,
            context_sha256=intent.context_sha256,
            provider_id=R,
            account_id=account,
            installed=True,
            cli_version=session.hello.cli_version,
            tree_sha256=session.hello.tree_sha256,
            version_ok=True,
            signed_in=True,
            auth_method="oauth",
            reason=None,
            observed_utc_ns=given.clock.now_utc_ns(),
        ),
    )
    given.runtime.signin_event(
        session,
        SignInEvent(
            session_id=sid,
            provider_id=R,
            account_id=account,
            state=SignInState.DONE_OK,
            url=None,
            user_code=None,
            needs_paste=False,
            expires_utc_ns=None,
            reason=None,
        ),
    )
    given.runtime.check_context_retirement()
    assert not path.exists()
    return account


async def _probe(given: inputs.ProducerWorld, provider: ProviderId, account: str) -> None:
    original = probe(given.clock, account=account)
    request = BrainCallRequest.model_validate(
        {
            **original.request.model_dump(mode="python"),
            "request_id": request_id_of(original.request.cycle_id, Role.FORECASTER, provider, 0),
            "model_id": old.MODEL
            if provider is P
            else codex_data.MODEL
            if provider is Q
            else third.MODEL,
        },
        strict=True,
    )
    future = given.runtime.submit(
        BrainJob(
            provider,
            request,
            None,
            None,
            0,
            0,
            None,
            "unit-echo",
            invocation=InvocationIntent.probe(),
        )
    )
    frame = await frame_before_terminal(given.channels[provider].sent, future)
    decoded = decode_frame(encode_frame(frame), accept=frozenset({LinkVerb.CALL_INVOKE}))
    assert decoded.verb is LinkVerb.CALL_INVOKE
    assert isinstance(decoded.body, BrainInvocationV1)
    assert decoded.body.request == request
    result = given.runtime.receive(
        given.sessions[provider],
        inputs.native_answer(
            given, provider, request, json.dumps({"ok": True, "echo": "unit-echo"})
        ),
    )
    assert result is await asyncio.wait_for(future, WAIT_S)


@asynccontextmanager
async def _world(path: Path, root: Path) -> AsyncIterator[tuple[inputs.ProducerWorld, int]]:
    """Actual three-provider composition with producer bound before connect/I/O."""
    model_rows = tuple(
        row(MODEL_KEYS[provider, group], json.dumps(model), actor=HUMAN)
        for provider, model, groups in (
            (P, old.MODEL, ("forecaster", "advisor", "final")),
            (Q, codex_data.MODEL, ("forecaster", "advisor", "final")),
            (R, third.MODEL, ("forecaster", "advisor")),
        )
        for group in groups
    )
    rows = (
        model_rows
        + tuple(
            item
            for provider in (P, Q, R)
            for item in (
                row(MIN_GAP_KEYS[provider], "0", actor=HUMAN),
                row(RAMP_KEYS[provider], "false", actor=HUMAN),
            )
        )
        + (
            row(AI_EARLY_ENABLED, "true", actor=HUMAN),
            row(AI_EARLY_SYMBOLS, '["BTCUSDT"]', actor=HUMAN),
            row(AI_EARLY_HORIZONS_S, "[3600,14400]", actor=HUMAN),
            row(AI_EARLY_CYCLE_OFFSET_S, "30", actor=HUMAN),
            row(AI_EARLY_FORECAST_DEADLINE_S, "600", actor=HUMAN),
            row(AI_EARLY_CADENCE_S, "1800", actor=HUMAN),
            row(ENSEMBLE_POOL_MIN_OK, "1", actor=HUMAN),
            row(ENSEMBLE_MODE, '"DISCUSSION"', actor=HUMAN),
            row(ENSEMBLE_CANDIDATE_MIN_EDGE, '"0.15"', actor=HUMAN),
            row(DEBATE_ROUNDS, "1", actor=HUMAN),
            row(DEBATE_MAX_PER_DAY, "12", actor=HUMAN),
            row(DEBATE_DEDUPE_S, "3600", actor=HUMAN),
            row(DEBATE_DRIFT_SIGMA, '"0.4"', actor=HUMAN),
        )
    )
    base = build_settings(valid_bootstrap(), rows)
    settings, models = snapshot(base)
    clock = ManualClock(old.AT_NS)
    for directory in (path / "journal", path / "settings", path / "packs"):
        directory.mkdir(mode=0o700)
    with (
        BrainJournal.open(path / "journal", clock, state_digest=provider_state_digest) as journal,
        PackStore(path / "packs") as store,
    ):
        runtime = BrainRuntime(
            journal,
            clock,
            settings,
            {
                P: replace(CLAUDE_SPEC, tree_sha256=TREE),
                Q: replace(CODEX_SPEC, tree_sha256=codex_data.TREE),
                R: replace(GROK_SPEC, tree_sha256=third.TREE),
            },
            models,
            prompt_guard=looks_like_prompt_secret,
            output_guard=brain_output_has_secret,
            charter_hash=lambda: "c" * 64,
        )
        observations = Observations(clock)
        runtime.bind_timing_observer(observations.observe)
        files = SettingsFile(path / "settings", journal, base)
        runtime.bind_paper_origin_reader(files.current_paper_origin)
        owner, admin = status_data.bind_owner(runtime, base, files, root)
        runtime.bind_invocations(CoreInvocationProducer(journal, clock, publisher=owner.publisher))
        async with AsyncExitStack() as lifecycle:
            lifecycle.push_async_callback(runtime.close)
            channels = {provider: inputs.Channel(journal) for provider in (P, Q)}
            first = await owner.connect(channels[P])
            second, second_account = await codex_data._connect(
                runtime, admin, files, owner.publisher, channels[Q], root, model_set=True
            )
            facts = packs.evidence_pack().facts_of("BTCUSDT")
            assert facts is not None
            pack = EvidencePack.seal(as_of_exch_ms=packs.AS_OF_MS, symbols=(facts,))
            store.put(pack)

            def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
                assert (cut, symbols) == (pack.as_of_exch_ms, pack.symbol_names())
                return PackBuild(pack, ())

            cycle = production_cycle(
                runtime,
                files,
                build,
                UnitObservedTime(clock),
                store,
                marks=lambda _: Decimal(facts.mark.mark),
            )
            lifecycle.push_async_callback(cycle.close)
            assert cycle.pool is not None
            given = inputs.ProducerWorld(
                runtime,
                journal,
                clock,
                observations,
                pack,
                store,
                cycle.pool,
                cycle,
                channels,
                {P: first.session, Q: second},
                owner,
                files,
            )
            await runtime.start()
            third_account = await _third_status(given, root)
            inputs.select_paper(given)
            for provider, account in ((P, first.account), (Q, second_account), (R, third_account)):
                await _probe(given, provider, account)
            assert {route.provider_id for route in runtime.forecast_routes()} == {P, Q, R}
            third.snapshots_for_routes(given)
            cadence = cycle_policy(files).cadence_s * 1000
            boundary = clock.now_utc_ns() // NS_PER_MS // cadence * cadence
            yield given, boundary


async def _decision(
    given: inputs.ProducerWorld, boundary: int
) -> tuple[str, tuple[BrainInvocationV2, ...]]:
    task = asyncio.create_task(given.cycle.run_boundary(boundary))
    waiting = {
        asyncio.create_task(channel.sent.get()): provider
        for provider, channel in given.channels.items()
    }
    frames: list[BrainInvocationV2] = []
    try:
        while True:
            done, _ = await asyncio.wait(
                (task, *waiting), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            assert done, "actual producer yielded neither frame nor terminal"
            for child in tuple(waiting):
                if child not in done:
                    continue
                provider = waiting.pop(child)
                frame = child.result()
                decoded = decode_frame(
                    encode_frame(frame), accept=frozenset({LinkVerb.CALL_INVOKE_V2})
                )
                assert isinstance(decoded.body, BrainInvocationV2)
                frames.append(decoded.body)
                request = decoded.body.request
                assert isinstance(request, BrainCallRequest)
                text = json.dumps(
                    final_v2_answer(given.pack, "entry")
                    if request.role is Role.FINAL
                    else declared_answer(given.pack, request.role)
                )
                receipt = given.runtime.receive(
                    given.sessions[provider], inputs.native_answer(given, provider, request, text)
                )
                assert receipt is not None
                assert isinstance(receipt.parsed, Parsed)
                waiting[asyncio.create_task(given.channels[provider].sent.get())] = provider
            if task in done:
                result = task.result()
                assert result.handoff_reason is None
                (digest,) = result.decision_record_hashes
                return digest, tuple(frames)
    finally:
        for cleanup in (*waiting, task):
            if not cleanup.done():
                cleanup.cancel()
        for cleanup in (*waiting, task):
            with suppress(asyncio.CancelledError):
                await cleanup


def test_actual_forecast_and_final_invocations_are_returned_with_distinct_original_scope_and_debit(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with _world(tmp_path, owned_status_files) as (given, boundary):
            digest, frames = await _decision(given, boundary)
            entries = given.journal.replay()
            decision_entry = next(entry for entry in entries if entry.record_hash == digest)
            assert isinstance(decision_entry.record, DecisionRecordV3)
            evidence = OriginalDecisionEvidenceReader(given.journal, given.store.get).get(digest)
            assert evidence is not None
            assert isinstance(evidence.started.record, CycleStartedRecordV3)
            expected: list[JournalEntry] = []
            for frame in frames:
                debit = next(
                    entry
                    for entry in entries
                    if entry.record_hash == frame.context.dispatch_record_hash
                )
                assert isinstance(debit.record, AiDispatchRecordV3)
                invocation = next(
                    entry
                    for entry in entries
                    if isinstance(entry.record, AiInvocationRecordV3)
                    and entry.record.context == frame.context
                )
                expected.append(invocation)
                scope = (
                    evidence.started.record_hash
                    if frame.request.role is Role.FORECASTER
                    else evidence.candidate.record_hash
                )
                assert frame.context.scope_record_hash == scope
                assert frame.context.dispatch_record_hash == debit.record_hash
                assert frame.context.scope_record_hash != frame.context.dispatch_record_hash
                payload_sha = hashlib.sha256(raw_call_bytes(frame)).hexdigest()
                path = owned_status_files / "calls" / f"{frame.context.call_id}.{payload_sha}.json"
                document = read_call_export(path.read_bytes())
                assert document["invocation_record_hash"] == invocation.record_hash
                assert document["dispatch_record_hash"] == debit.record_hash
            assert any(frame.request.role is Role.FORECASTER for frame in frames)
            assert any(frame.request.role is Role.FINAL for frame in frames)
            expected_hashes = {entry.record_hash for entry in expected}
            expected_entries = tuple(
                entry for entry in entries if entry.record_hash in expected_hashes
            )
            assert len(expected_entries) == len(frames)
            # First causal oracle: genuine INV3 rows must not be downgraded to missing.
            assert evidence.invocations == expected_entries
            assert evidence.unknown == ()
            assert given.journal.replay() == entries

    asyncio.run(run())
