"""Actual three-provider FINAL fallback over declared unit DATA, no native custody.

The real Admin, protected STATUS files, account activation, PROBE, original call
plans, Runtime and DiscussionEngine produce every journal record. Synthetic
installation metadata, HELLO and transport results do not prove a native CLI,
charter owner, paid request, HUMAN authentication or release authority.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import suppress
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.test_hb1_actual_producers import (
    CANARY,
    DISCUSSION_POLICY,
    Channel,
    ProducerWorld,
    Q,
    forecast_cycle,
    native_answer,
    world,
)
from tests.unit.brain.test_original_timing_runtime import WAIT_S
from tests.unit.brain.test_runtime import probe
from tests.unit.config.support import HUMAN, row
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Reuse actual opt-in STATUS file custody.
from tests.unit.service.canary_status_fixture import MODEL as CODEX_MODEL
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.candidates import CandidateBook
from trader.agent.brain.discussion_engine import DiscussionEngine, EpisodeRun
from trader.agent.brain.pool import original_call_plan
from trader.agent.brain.prompts import compile_discussion_call
from trader.agent.brain.readviews import BrainReadProjection
from trader.agent.brain.runtime import BrainJob
from trader.agent.brain.scores import _major
from trader.config.brain_keys import MIN_GAP_KEYS, MODEL_KEYS, RAMP_KEYS
from trader_domain import brain_adminwire as aw
from trader_domain.brain_calibration import calibrate_cell, calibration_snapshot
from trader_domain.brain_catalog import UID_OF, ProviderId, Role, VendorPlan
from trader_domain.brain_ensemble import OutcomeKind, RoleRouting
from trader_domain.brain_ids import episode_id_of, request_id_of
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_outputs import Abstain, Parsed
from trader_domain.brain_records import (
    AdminVerb,
    AiCallPlannedRecord,
    AiCallRecord,
    AiCallRecordV3,
    AiCallRecordV4,
    AiDispatchRecordV3,
    CalibrationSnapshotRecord,
    CanaryVerdict,
    CanaryVerdictRecordV1,
    CheckStatus,
    DecisionRecordV3,
    RecordKind,
    SwitchReason,
    WeightSnapshotRecord,
)
from trader_domain.brain_scoring import ScoreCell, cell_score
from trader_domain.brain_specs import GROK_SPEC
from trader_domain.brain_targets import CLIMATOLOGY_HORIZONS_S, TARGET_VERSION
from trader_domain.brain_weights import DEFAULT_WEIGHT_POLICY, BrainSkill, weight_snapshot
from trader_domain.brain_wire import (
    AccountStatusCheckV1,
    AccountStatusReportV1,
    BrainCallRequest,
    BrainCallResult,
    BrainInvocationV1,
    BrainReason,
    CallOutcome,
    CallPurpose,
    LinkFrame,
    LinkVerb,
    RunnerHello,
    SignInEvent,
    SignInState,
)
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_calibration import CellCalibration
    from trader_domain.brain_records import JournalEntry

P = ProviderId.CLAUDE_CLI
R = ProviderId.GROK_CLI
MODEL = "grok-4.7"
TREE = hashlib.sha256(
    b"Grok offline fallback metadata DATA, never an installed release"
).hexdigest()
ROUTING = RoleRouting({Role.BULL: (P,), Role.RISK: (R,), Role.FINAL: (P, Q)})
Terminal = Literal["known_refusal", "unknown_refusal", "normal_absence"]


def action(verb: AdminVerb, account: str | None = None) -> aw.AdminActionV2:
    return aw.AdminActionV2(
        v=2,
        request_id=f"grok-fallback-{verb.value}-DATA",
        verb=verb,
        device_id="synthetic-human-device",
        provider_id=R,
        account_id=account,
        plan=VendorPlan.GROK_PLUS if verb is AdminVerb.ACCOUNT_ADD else None,
        switch_reason=SwitchReason.OTHER if verb is AdminVerb.ACCOUNT_ACTIVATE else None,
        session_id=None,
    )


def applied(reply: aw.AdminReply) -> aw.AdminActionStateV2:
    assert type(reply) is aw.AdminActionStateV2
    assert reply.state == "APPLIED"
    return reply


async def accepted_probe(
    given: ProducerWorld,
    provider: ProviderId,
    account: str,
    *,
    index: int,
    native_invocations: bool = False,
) -> None:
    original = probe(given.clock, index, account=account)
    model = original.request.model_id if provider is P else CODEX_MODEL if provider is Q else MODEL
    request = BrainCallRequest.model_validate(
        {
            **original.request.model_dump(mode="python"),
            "request_id": request_id_of(original.request.cycle_id, Role.FORECASTER, provider, 0),
            "model_id": model,
        },
        strict=True,
    )
    job = BrainJob(provider, request, None, None, 0, 0, None, "unit-echo")
    if native_invocations:
        job = replace(job, invocation=InvocationIntent.probe())
    future = given.runtime.submit(job)
    sent = await asyncio.wait_for(given.channels[provider].sent.get(), WAIT_S)
    if native_invocations:
        assert sent.verb is LinkVerb.CALL_INVOKE
        assert isinstance(sent.body, BrainInvocationV1)
        assert sent.body.request == request
    else:
        assert sent.verb is LinkVerb.PROBE_CANARY
        assert sent.body == request
    receipt = given.runtime.receive(
        given.sessions[provider],
        native_answer(given, provider, request, json.dumps({"ok": True, "echo": "unit-echo"})),
    )
    assert receipt is await asyncio.wait_for(future, WAIT_S)
    # PROBE uses the separate echo/readiness owner, no OutputCheck.
    assert (receipt.result.outcome, receipt.result.reason, receipt.parsed) == (
        CallOutcome.OK,
        None,
        None,
    ), receipt.result.reason
    entries = given.journal.replay()
    call = next(entry.record for entry in entries if entry.record_hash == receipt.journal_hash)
    assert type(call) is AiCallRecord
    assert (call.purpose, call.check, call.result) == (
        CallPurpose.PROBE,
        CheckStatus.NOT_CHECKED,
        receipt.result,
    )
    (verdict,) = (
        entry.record
        for entry in entries
        if type(entry.record) is CanaryVerdictRecordV1
        and entry.record.request_id == request.request_id
    )
    assert verdict.verdict is CanaryVerdict.ACCEPTED_CURRENT
    assert verdict.call_record_hash == receipt.journal_hash


def snapshots_for_routes(given: ProducerWorld) -> None:
    """One coherent pre-START snapshot bundle; zero history is declared unit DATA."""
    assert not any(
        isinstance(entry.record, (WeightSnapshotRecord, CalibrationSnapshotRecord))
        for entry in given.journal.replay()
    )
    routes = given.runtime.forecast_routes()
    assert {route.provider_id for route in routes} == {P, Q, R}
    as_of = given.pack.as_of_exch_ms
    maps: list[CellCalibration] = []
    records: list[WeightSnapshotRecord | CalibrationSnapshotRecord] = []
    for horizon in CLIMATOLOGY_HORIZONS_S:
        skills = []
        for route in routes:
            cell = ScoreCell(
                provider=route.provider_id,
                model_id=route.model_id,
                cli_major=_major(given.sessions[route.provider_id].hello.cli_version),
                role=Role.FORECASTER,
                target_version=TARGET_VERSION,
                horizon_s=horizon,
            )
            score = cell_score(
                cell,
                (),
                as_of_ms=as_of,
                cadence_s=given.runtime.settings.configured_cadence_s,
                half_life_days=DEFAULT_WEIGHT_POLICY.half_life_days,
            )
            skills.append(
                BrainSkill(cell=cell, all_time=score.skill_all, recent=score.skill_recent)
            )
            maps.append(calibrate_cell(cell, (), n_eff=score.skill_all.n_eff, as_of_ms=as_of))
        weights = weight_snapshot(
            skills,
            previous=None,
            w_clim=DEFAULT_WEIGHT_POLICY.w_clim_initial,
            as_of_ms=as_of,
        )
        assert sum((member.weight for member in weights.members), Decimal(0)) == 1
        assert {(m.provider, m.model_id, m.cli_major) for m in weights.members} == {
            (s.cell.provider, s.cell.model_id, s.cell.cli_major) for s in skills
        }
        records.append(
            WeightSnapshotRecord(
                at_utc_ns=given.clock.now_utc_ns(),
                snapshot=weights,
                snapshot_sha256=weights.sha256(),
            )
        )
    calibration = calibration_snapshot(maps, as_of)
    records.append(
        CalibrationSnapshotRecord(
            at_utc_ns=given.clock.now_utc_ns(),
            snapshot=calibration,
            snapshot_sha256=calibration.sha256(),
        )
    )
    for record in records:
        given.journal.append(record)


async def connect_grok(
    given: ProducerWorld, root: Path, *, native_invocations: bool = False
) -> None:
    owner = given.status_owner
    channel = Channel(given.journal)
    session = given.runtime.attach(
        UID_OF[R] + 30,
        RunnerHello(
            provider_id=R,
            cli_version=GROK_SPEC.version_pin,
            tree_sha256=TREE,
            start_nonce="0123456789abcdef0123456789abcdef",
        ),
        channel,
    )
    given.channels[R], given.sessions[R] = channel, session
    account = applied(owner.controller.handle(action(AdminVerb.ACCOUNT_ADD))).account_id
    assert account is not None
    applied(owner.controller.handle(action(AdminVerb.ACCOUNT_ACTIVATE, account)))
    enabled = owner.controller.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="enable-grok-fallback-HUMAN-DATA",
            verb=AdminVerb.PROVIDER_ENABLE,
            device_id="synthetic-human-device",
            provider_id=R,
            if_settings_sha256=given.files.current_digest,
            changes=(),
        )
    )
    assert type(enabled) is aw.AdminStateV2
    assert enabled.state == "APPLIED"
    sid = applied(owner.controller.handle(action(AdminVerb.SIGNIN_START, account))).session_id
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
    assert type(frame.body) is AccountStatusCheckV1
    assert (frame.body.session_id, frame.body.operation_id, frame.body.context_sha256) == (
        sid,
        intent.operation_id,
        intent.context_sha256,
    )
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
    assert not (root / "login" / f"{R.value}.json").exists()

    # PROVIDER_ENABLE calls configure(), which clears every provider's canaries.
    # Refresh only through fresh actual PROBEs after this last settings write.
    await accepted_probe(given, R, account, index=0, native_invocations=native_invocations)
    for provider in (P, Q):
        active = AccountBook.of(given.journal).current(provider, given.clock.now_utc_ns())
        assert active is not None
        await accepted_probe(
            given, provider, active.account_id, index=1, native_invocations=native_invocations
        )
    assert {route.provider_id for route in given.runtime.forecast_routes()} == {P, Q, R}
    assert {route.provider_id for route in given.runtime.decision_routes(Role.FINAL)} >= {P, Q}
    assert {route.provider_id for route in given.runtime.decision_routes(Role.RISK)} >= {R}
    snapshots_for_routes(given)


def absent_native(native: BrainCallResult) -> BrainCallResult:
    return BrainCallResult.model_validate(
        {
            **native.model_dump(mode="python"),
            "outcome": CallOutcome.ABSTAIN,
            "reason": BrainReason.CLI_ERROR,
            "output_json": None,
            "output_sha256": None,
            "exit_code": 1,
        },
        strict=True,
    )


def answer_request(
    given: ProducerWorld,
    provider: ProviderId,
    request: BrainCallRequest,
    terminal: Terminal,
    final_count: int,
) -> JournalEntry | None:
    document = (
        packs.decision_answer(given.pack)
        if request.role is Role.FINAL
        else packs.advisor_answer(given.pack, request.role.value)
    )
    if request.role is Role.FINAL:
        assert provider is (P if final_count == 0 else Q)
        assert final_count < 2
        document["rationale"] = CANARY
    native = native_answer(given, provider, request, json.dumps(document))
    if request.role is Role.FINAL and provider is Q and terminal == "normal_absence":
        native = absent_native(native)
    given.observations.unavailable = (
        request.role is Role.FINAL and provider is Q and terminal == "unknown_refusal"
    )
    try:
        receipt = given.runtime.receive(given.sessions[provider], native)
    finally:
        given.observations.unavailable = False
    assert receipt is not None
    if request.role is not Role.FINAL:
        assert isinstance(receipt.parsed, Parsed)
        return None
    assert isinstance(receipt.parsed, Abstain)
    assert receipt.parsed.reason is (
        BrainReason.CLI_ERROR
        if provider is Q and terminal == "normal_absence"
        else BrainReason.INVALID_OUTPUT
    )
    return next(
        entry for entry in given.journal.replay() if entry.record_hash == receipt.journal_hash
    )


async def discuss(
    given: ProducerWorld, terminal: Terminal
) -> tuple[EpisodeRun, tuple[JournalEntry, ...]]:
    cycle = await forecast_cycle(given)
    candidates = CandidateBook(
        given.journal, given.clock, load_pack=given.store.get, policy=DISCUSSION_POLICY
    )
    assert candidates.persist(cycle.cycle_id).reason is None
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
    task = asyncio.create_task(engine.run(episode_id_of(cycle.cycle_id, "BTCUSDT")))
    waiting = {
        asyncio.create_task(channel.sent.get()): provider
        for provider, channel in given.channels.items()
    }
    finals: list[JournalEntry] = []
    try:
        while True:
            done, _ = await asyncio.wait(
                (task, *waiting), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            assert done, "actual fallback discussion neither dispatched nor finished"
            if task in done:
                return task.result(), tuple(finals)
            for completed in tuple(waiting):
                if completed not in done:
                    continue
                provider = waiting.pop(completed)
                frame = completed.result()
                assert isinstance(frame, LinkFrame)
                assert frame.verb is LinkVerb.CALL_REQUEST
                assert isinstance(frame.body, BrainCallRequest)
                completion = answer_request(given, provider, frame.body, terminal, len(finals))
                if completion is not None:
                    finals.append(completion)
                waiting[asyncio.create_task(given.channels[provider].sent.get())] = provider
    finally:
        for child in (*waiting, task):
            if not child.done():
                child.cancel()
        for child in (*waiting, task):
            with suppress(asyncio.CancelledError):
                await child


@pytest.mark.parametrize("terminal", ["known_refusal", "unknown_refusal", "normal_absence"])
def test_actual_final_fallback_uses_the_last_issued_completion(
    tmp_path: Path, owned_status_files: Path, terminal: Terminal
) -> None:
    async def run() -> None:
        rows = (
            *(
                row(MODEL_KEYS[R, group], json.dumps(MODEL), actor=HUMAN)
                for group in ("forecaster", "advisor")
            ),
            row(MODEL_KEYS[Q, "final"], json.dumps(CODEX_MODEL), actor=HUMAN),
            row(MIN_GAP_KEYS[R], "0", actor=HUMAN),
            row(RAMP_KEYS[R], "false", actor=HUMAN),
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
            prefix = given.journal.replay()
            projection = BrainReadProjection(prefix)
            result, finals = await discuss(given, terminal)
            assert len(finals) == 2, "the real Board must issue both FINAL providers"
            first, last = finals
            assert isinstance(first.record, AiCallRecordV4)
            assert isinstance(
                last.record, AiCallRecordV3 if terminal == "normal_absence" else AiCallRecordV4
            )
            entries = given.journal.replay()
            by_hash = {entry.record_hash: entry for entry in entries}
            for completion in finals:
                call = completion.record
                assert isinstance(call, (AiCallRecordV3, AiCallRecordV4))
                debit = by_hash[call.dispatch_record_hash]
                assert isinstance(debit.record, AiDispatchRecordV3)
                planned = by_hash[debit.record.planned_record_hash]
                assert isinstance(planned.record, AiCallPlannedRecord)
                assert (
                    original_call_plan(call, debit, planned).request.request_id == call.request_id
                )
            assert first.record.dispatch.provider_id is P
            if isinstance(last.record, AiCallRecordV4):
                assert last.record.dispatch.provider_id is Q
                assert (last.record.received.exchange_ms is None) is (terminal == "unknown_refusal")
            else:
                assert isinstance(last.record, AiCallRecordV3)
                assert last.record.result.provider_id is Q
                assert (last.record.check, last.record.check_reason, last.record.result.reason) == (
                    CheckStatus.NOT_CHECKED,
                    None,
                    BrainReason.CLI_ERROR,
                )
            assert result.reason is None, "two real FINAL hops must publish their actual outcome"
            assert result.decision_hash is not None
            decision = by_hash[result.decision_hash].record
            assert isinstance(decision, DecisionRecordV3)
            assert decision.outcome.kind is OutcomeKind.NO_DECISION
            assert decision.outcome.final is None
            assert decision.final_call_record_hash == (
                None if terminal == "normal_absence" else last.record_hash
            )
            assert decision.published.exchange_ms is not None
            projection.extend(entries[len(prefix) :])
            view = projection.log_view(as_of_ms=decision.published.exchange_ms)
            assert view == BrainReadProjection(entries).log_view(
                as_of_ms=decision.published.exchange_ms
            )
            assert any(row.kind is RecordKind.PREDICTION for row in view.rows)
            visible = [row for row in view.rows if row.kind is RecordKind.DECISION]
            assert bool(visible) is (terminal != "unknown_refusal")

    asyncio.run(run())
