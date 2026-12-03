"""Pre-FINAL clock correction on the actual normal producer, no native custody.

Every START/Opening/Plan/Dispatch/INV/export/result comes from the existing
production-world owners. The terminal companion and provider output are declared
UNIT DATA; these controls grant no authenticated execution or financial credit.
The fault occurs after all durable advisor answers, before FINAL compilation,
rather than after an already-issued FINAL invocation.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import deque
from contextlib import suppress
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.brain.test_candidate_production import declared_answer
from tests.unit.brain.test_final_v2_production import final_v2_answer
from tests.unit.brain.test_hb1_actual_producers import native_answer
from tests.unit.brain.test_native_completion_bridge import completion_data
from tests.unit.brain.test_original_timing_runtime import WAIT_S
from tests.unit.brain.test_original_window_producer import BracketClock
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Same real opt-in STATUS fixture.
from tests.unit.service.test_brain_orders import _original_native_request
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.budget import BudgetRefusedError, CallBudget
from trader.agent.brain.call_timing import CallTimingState, assess_owned_call_timing
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CheckStatus,
    DecisionRecordV3,
    EpisodeOpenedRecord,
)
from trader_domain.brain_wire import BrainCallResult, BrainInvocationV2, LinkFrame

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.brain.test_hb1_actual_producers import ProducerWorld
    from trader.agent.brain.accounts import Activation
    from trader.agent.brain.cycle import BrainCycleEngine, CycleRun
    from trader.agent.brain.routing import DecisionRoute
    from trader.agent.brain.runtime import CallReceipt, Session
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import JournalEntry, NativeAiDispatch
    from trader_domain.brain_wire import AccountStatusReportV1, AccountStatusReportV2

Move = Literal["baseline", "forward", "rollback", "expired"]


class _AdmissionDiagnostic:
    """Observe delegated calls after the clock fault; never change their outcome."""

    def __init__(self) -> None:
        self.armed = False
        self.event_count = 0
        self.events: deque[dict[str, object]] = deque(maxlen=128)

    def record(self, method: str, **facts: object) -> None:
        if self.armed:
            self.event_count += 1
            self.events.append({"sequence": self.event_count, "method": method, **facts})


def _trace_admission(monkeypatch: pytest.MonkeyPatch, trace: _AdmissionDiagnostic) -> None:
    # Each wrapper calls the original method exactly once and returns/raises the
    # original object. No extra route/status/budget query or positive fact is made.
    reserve = CallBudget.reserve
    current = AccountBook.current
    routes = BrainRuntime.decision_routes
    status = BrainRuntime._completed_status
    eligible = BrainRuntime._eligible_state

    def reserve_original(owner: CallBudget, record: NativeAiDispatch) -> NativeAiDispatch:
        try:
            result = reserve(owner, record)
        except BudgetRefusedError as error:
            sites: list[dict[str, object]] = []
            frame = error.__traceback__
            while frame is not None and len(sites) < 8:
                sites.append({"function": frame.tb_frame.f_code.co_name, "line": frame.tb_lineno})
                frame = frame.tb_next
            trace.record(
                "CallBudget.reserve",
                role=record.role.value,
                provider=record.provider_id.value,
                request_id=record.request_id,
                code=error.reason.value,
                has_retry=error.retry_utc_ns is not None,
                actual_exception_sites=sites,
            )
            raise
        trace.record(
            "CallBudget.reserve",
            role=record.role.value,
            provider=record.provider_id.value,
            request_id=record.request_id,
            code="RETURNED",
        )
        return result

    def current_original(owner: AccountBook, provider: ProviderId, now: int) -> Activation | None:
        result = current(owner, provider, now)
        trace.record(
            "AccountBook.current",
            provider=provider.value,
            queried_utc_ns=now,
            account_id=None if result is None else result.account_id,
            activation_hash=None if result is None else result.record_hash,
            recorded_utc_ns=None if result is None else result.recorded_utc_ns,
            effective_utc_ns=None if result is None else result.effective_utc_ns,
            generation=None if result is None else result.generation,
        )
        return result

    def routes_original(owner: BrainRuntime, role: Role) -> tuple[DecisionRoute, ...]:
        result = routes(owner, role)
        trace.record(
            "BrainRuntime.decision_routes",
            role=role.value,
            routes=[
                {
                    "provider": route.provider_id.value,
                    "account_id": route.account_id,
                    "model_id": route.model_id,
                    "activation_hash": route.activation_sha256,
                    "generation": route.context_generation,
                }
                for route in result
            ],
        )
        return result

    def status_original(
        owner: BrainRuntime, session: Session, account: str
    ) -> AccountStatusReportV1 | AccountStatusReportV2:
        try:
            result = status(owner, session, account)
        except RuntimeRefusedError as error:
            trace.record(
                "BrainRuntime._completed_status",
                provider=session.provider_id.value,
                account_id=account,
                code=error.code,
            )
            raise
        trace.record(
            "BrainRuntime._completed_status",
            provider=session.provider_id.value,
            account_id=account,
            code="RETURNED",
            installed=result.installed,
            version_ok=result.version_ok,
            signed_in=result.signed_in,
        )
        return result

    def eligible_original(owner: BrainRuntime, provider: ProviderId, account: str) -> None:
        try:
            eligible(owner, provider, account)
        except (RuntimeRefusedError, BudgetRefusedError) as error:
            trace.record(
                "BrainRuntime._eligible_state",
                provider=provider.value,
                account_id=account,
                code=error.code if isinstance(error, RuntimeRefusedError) else error.reason.value,
            )
            raise
        trace.record(
            "BrainRuntime._eligible_state",
            provider=provider.value,
            account_id=account,
            code="RETURNED",
        )

    monkeypatch.setattr(CallBudget, "reserve", reserve_original)
    monkeypatch.setattr(AccountBook, "current", current_original)
    monkeypatch.setattr(BrainRuntime, "decision_routes", routes_original)
    monkeypatch.setattr(BrainRuntime, "_completed_status", status_original)
    monkeypatch.setattr(BrainRuntime, "_eligible_state", eligible_original)


def _step_after_durable_advisors(
    given: ProducerWorld, move: Move
) -> tuple[JournalEntry, JournalEntry] | None:
    """Change the existing clock/source ports, never saved context or journal DATA."""
    entries = given.journal.replay()
    calls = {
        entry.record.request_id: entry
        for entry in entries
        if isinstance(entry.record, AiCallRecordV3)
        and entry.record.role not in {Role.FORECASTER, Role.FINAL}
        and entry.record.check is CheckStatus.PARSED
    }
    advisors = [
        entry.record
        for entry in entries
        if isinstance(entry.record, AiDispatchRecordV3)
        and entry.record.role not in {Role.FORECASTER, Role.FINAL}
    ]
    risks = [
        entry
        for entry in calls.values()
        if isinstance(entry.record, AiCallRecordV3) and entry.record.role is Role.RISK
    ]
    if len(risks) != 1 or not advisors or any(debit.request_id not in calls for debit in advisors):
        return None
    risk = risks[0]
    assert isinstance(risk.record, AiCallRecordV3)
    assert risk.record.result.native_completion is not None
    by_hash = {entry.record_hash: entry for entry in entries}
    debit = by_hash[risk.record.dispatch_record_hash]
    assert isinstance(debit.record, AiDispatchRecordV3)
    plan = by_hash[debit.record.planned_record_hash]
    assert isinstance(plan.record, AiCallPlannedRecord)
    assert plan.record.episode_opened_record_hash is not None
    opening = by_hash[plan.record.episode_opened_record_hash]
    assert isinstance(opening.record, EpisodeOpenedRecord)
    window = opening.record.original_call_window
    assert window is not None
    assert not any(
        isinstance(entry.record, AiCallPlannedRecord) and entry.record.request.role is Role.FINAL
        for entry in entries
    ), "clock fault must precede the original FINAL Plan, debit and INV"
    cap = window.expires_mono_ns
    if move == "expired":
        given.clock.advance_ns(cap - given.clock.monotonic_ns())
    else:
        # Same genuinely live point as the no-step baseline: preserve the
        # existing native frame/C9/canary margins rather than assuming 100ms
        # before a parent cap is sufficient for a new invocation.
        assert given.clock.monotonic_ns() < cap
    target = given.clock.monotonic_ns()
    distance = opening.record.deadline.deadline_utc_ns - given.clock.now_utc_ns() + 1
    if move in {"forward", "rollback"}:
        assert distance > 0
    delta = distance if move == "forward" else -distance if move == "rollback" else 0
    given.clock.step_utc_ns(delta)
    # The same observation owner samples a fresh offset after the host
    # correction. Exchange time follows original MONO progression; wall labels
    # do not mint a new Window or lengthen the saved Opening deadline. An
    # actual current-source/canary/AAL refusal remains observable, not waived.
    given.observations.offset_ns -= delta
    current = given.runtime.observe_timing()
    if move == "baseline":
        assert current.observation is not None
        assert current.observation.monotonic_ns == target
        timing = assess_owned_call_timing(
            opening.record.deadline,
            current,
            after=debit.record.dispatched,
            original_window=window,
        )
        assert timing.state is CallTimingState.IN_WINDOW
    elif move == "expired":
        assert given.clock.monotonic_ns() >= window.expires_mono_ns
    assert given.journal.replay() == entries
    return opening, risk


def _safe_handoff_diagnostic(
    given: ProducerWorld, frames: tuple[tuple[str, str, str, str], ...]
) -> dict[str, object]:
    """Only public call ids, physical positions and verdicts; no output/context bytes."""
    rows: list[dict[str, object]] = []
    for index, entry in enumerate(given.journal.replay()):
        record = entry.record
        if isinstance(record, AiCallPlannedRecord):
            rows.append(
                {
                    "position": index,
                    "record_hash": entry.record_hash,
                    "kind": "PLAN",
                    "role": record.request.role.value,
                    "request_id": record.request.request_id,
                    "opening": record.episode_opened_record_hash,
                }
            )
        elif isinstance(record, AiDispatchRecordV3):
            rows.append(
                {
                    "position": index,
                    "record_hash": entry.record_hash,
                    "kind": "DISPATCH",
                    "role": record.role.value,
                    "request_id": record.request_id,
                    "plan": record.planned_record_hash,
                }
            )
        elif isinstance(record, AiInvocationRecordV3):
            rows.append(
                {
                    "position": index,
                    "record_hash": entry.record_hash,
                    "kind": "INV",
                    "role": record.context.kind.value,
                    "request_id": record.request_id,
                    "call_id": record.context.call_id,
                    "dispatch": record.context.dispatch_record_hash,
                }
            )
        elif isinstance(record, AiCallRecordV3):
            rows.append(
                {
                    "position": index,
                    "record_hash": entry.record_hash,
                    "kind": "CALL",
                    "role": record.role.value,
                    "request_id": record.request_id,
                    "check": record.check.value,
                    "reason": None if record.check_reason is None else record.check_reason.value,
                    "dispatch": record.dispatch_record_hash,
                    "native_completion_present": record.result.native_completion is not None,
                }
            )
        elif isinstance(record, DecisionRecordV3):
            rows.append(
                {
                    "position": index,
                    "record_hash": entry.record_hash,
                    "kind": "DECISION",
                    "outcome": record.outcome.kind.value,
                    "final_present": record.outcome.final is not None,
                    "opening": record.episode_opened_record_hash,
                    "reason": None
                    if record.outcome.reason is None
                    else record.outcome.reason.value,
                    "final_call": record.final_call_record_hash,
                }
            )
    return {
        "received_frame_count": len(frames),
        "received_frames_omitted": len(frames) - len(frames[-16:]),
        "received_frames": frames[-16:],
        "physical_record_count": len(rows),
        "physical_records_omitted": len(rows) - len(rows[-64:]),
        "physical_records": rows[-64:],
        # Always retain the decisive outcomes separately from bounded chronology.
        "decisions": [row for row in rows if row["kind"] == "DECISION"][-4:],
    }


async def _drive_before_final(
    given: ProducerWorld,
    cycle: BrainCycleEngine,
    root: Path,
    pack: EvidencePack,
    boundary: int,
    move: Move,
    trace: _AdmissionDiagnostic,
) -> tuple[
    CycleRun,
    tuple[CallReceipt, ...],
    tuple[JournalEntry, JournalEntry] | None,
    tuple[tuple[str, str, str, str], ...],
]:
    task = asyncio.create_task(cycle.run_boundary(boundary))
    waiting = {
        asyncio.create_task(channel.sent.get()): provider
        for provider, channel in given.channels.items()
    }
    finals: list[CallReceipt] = []
    frames: list[tuple[str, str, str, str]] = []
    moved: tuple[JournalEntry, JournalEntry] | None = None
    try:
        while True:
            done, _ = await asyncio.wait(
                (task, *waiting), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            assert done, "actual pre-FINAL production neither dispatched nor reached its terminal"
            for completed in tuple(waiting):
                if completed not in done:
                    continue
                provider = waiting.pop(completed)
                frame = completed.result()
                assert isinstance(frame, LinkFrame)
                assert isinstance(frame.body, BrainInvocationV2)
                assert frame.body.context.provider_id is provider
                request, _invocation = _original_native_request(given, frame, root, pack)
                frames.append(
                    (
                        frame.body.context.call_id,
                        request.request_id,
                        frame.body.context.kind.value,
                        request.role.value,
                    )
                )
                document = (
                    final_v2_answer(pack, "entry")
                    if request.role is Role.FINAL
                    else declared_answer(pack, request.role)
                )
                declared = native_answer(given, provider, request, json.dumps(document))
                native = BrainCallResult.model_validate(
                    {
                        **declared.model_dump(mode="python"),
                        "native_completion": completion_data(frame.body),
                    },
                    strict=True,
                )
                receipt = given.runtime.receive(given.sessions[provider], native)
                assert receipt is not None
                if request.role is Role.FINAL:
                    assert moved is not None
                    finals.append(receipt)
                else:
                    assert isinstance(receipt.parsed, Parsed)
                    if moved is None and request.role is not Role.FORECASTER:
                        moved = _step_after_durable_advisors(given, move)
                        if moved is not None:
                            trace.armed = True
                            trace.record(
                                "clock_fault_applied",
                                move=move,
                                opening=moved[0].record_hash,
                                risk_call=moved[1].record_hash,
                            )
                waiting[asyncio.create_task(given.channels[provider].sent.get())] = provider
            if task in done:
                return task.result(), tuple(finals), moved, tuple(frames)
    finally:
        for owned in (*waiting, task):
            if not owned.done():
                owned.cancel()
        for owned in (*waiting, task):
            with suppress(asyncio.CancelledError):
                await owned


@pytest.mark.parametrize("move", ["baseline", "forward", "rollback", "expired"])
def test_real_final_can_be_issued_before_original_mono_cap_despite_host_clock_correction(
    tmp_path: Path, owned_status_files: Path, move: Move, monkeypatch: pytest.MonkeyPatch
) -> None:
    trace = _AdmissionDiagnostic()
    _trace_admission(monkeypatch, trace)

    async def run() -> None:
        async with production_world(
            tmp_path,
            owned_status_files,
            clock=BracketClock(old.AT_NS),
            native_invocations=True,
        ) as (given, cycle, pack, boundary):
            result, finals, moved, frames = await _drive_before_final(
                given, cycle, owned_status_files, pack, boundary, move, trace
            )
            # Plain JSON stdout survives pytest assertion-repr truncation. Only
            # closed verdicts, public refs, numeric axes and actual delegated
            # eligibility results are printed; never output/context/error text.
            sys.stdout.write(
                "P9_PRE_FINAL_DIAGNOSTIC "
                + json.dumps(
                    {
                        "move": move,
                        "cycle_id": result.cycle_id,
                        "cycle_state": result.state,
                        "decision_hashes": result.decision_record_hashes,
                        "host_utc_ns": given.clock.now_utc_ns(),
                        "monotonic_ns": given.clock.monotonic_ns(),
                        "admission_event_count": trace.event_count,
                        "admission_events_omitted": trace.event_count - len(trace.events),
                        "admission_events": list(trace.events),
                        **_safe_handoff_diagnostic(given, frames),
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
            assert moved is not None, ("actual advisor/RISK handoff did not occur", result)
            opening, risk = moved
            assert isinstance(opening.record, EpisodeOpenedRecord)
            assert isinstance(risk.record, AiCallRecordV3)
            window = opening.record.original_call_window
            assert window is not None
            entries = given.journal.replay()
            by_hash = {entry.record_hash: entry for entry in entries}
            assert by_hash[opening.record_hash] == opening
            assert by_hash[risk.record_hash] == risk
            if move == "expired":
                assert given.clock.monotonic_ns() >= window.expires_mono_ns
                assert not finals
                assert not any(
                    isinstance(entry.record, AiDispatchRecordV3) and entry.record.role is Role.FINAL
                    for entry in entries
                ), "expired original scope must hold before a new FINAL debit"
                return
            assert finals, (
                "live original scope lost FINAL before issuance",
                result,
                _safe_handoff_diagnostic(given, frames),
            )
            (final,) = finals
            assert isinstance(final.parsed, Parsed), final.parsed
            final_entry = by_hash[final.journal_hash]
            assert isinstance(final_entry.record, AiCallRecordV3)
            assert final_entry.record.result.native_completion is not None
            observation = final_entry.record.received.observation
            assert observation is not None
            assert observation.monotonic_ns < window.expires_mono_ns
            final_debit = by_hash[final_entry.record.dispatch_record_hash]
            assert isinstance(final_debit.record, AiDispatchRecordV3)
            final_plan = by_hash[final_debit.record.planned_record_hash]
            assert isinstance(final_plan.record, AiCallPlannedRecord)
            assert final_plan.record.episode_opened_record_hash == opening.record_hash
            assert entries.index(risk) < entries.index(final_plan) < entries.index(final_debit)
            (decision_hash,) = result.decision_record_hashes
            decision = by_hash[decision_hash].record
            assert isinstance(decision, DecisionRecordV3)
            assert decision.final_call_record_hash == final.journal_hash

    asyncio.run(run())
