"""Actual native canary verdicts over real owners; runner/kernel inputs are DATA."""

import asyncio
import hashlib
from pathlib import Path

import pytest

from tests.unit.service import canary_status_fixture as data
from tests.unit.service import test_brain_canary_schedule as automatic
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit existing protected-file DATA; no default mutation.
)
from trader.agent.brain import journal as journal_module
from trader.agent.brain import runtime as runtime_module
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.canary_history import _project
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader.config.secret_scan import brain_output_has_secret
from trader_domain import brain_adminwire as aw
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    AiInvocationRecord,
    CanaryVerdict,
    CanaryVerdictRecordV1,
    CheckStatus,
    ProviderBookState,
    verify_chain,
)
from trader_domain.brain_wire import (
    BrainInvocationV1,
    BrainReason,
    CallOutcome,
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
)


async def _dispatch(rig: data.CodexRig) -> LinkFrame:
    reply = rig.admin.handle(data.canary_request(rig))
    assert type(reply) is aw.AdminStateV2
    assert reply.state == "APPLIED"
    async with asyncio.timeout(2):
        frame = await rig.channel.sent.get()
    assert type(frame.body) is BrainInvocationV1
    assert frame.body.context.runner_uid == 1133
    assert rig.runtime.budget.view(data.P).hour == 1
    assert rig.runtime.budget.view(data.P).in_flight == 1
    assert not _project(rig.journal.replay())
    return frame


@pytest.mark.parametrize("case", ["good", "wrong_echo", "malformed", "revoked", "late", "abstain"])
def test_actual_human_canary_disposition_keeps_original_accounting_and_hashes(
    tmp_path: Path, owned_status_files: Path, case: str
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            frame = await _dispatch(rig)
            issued = rig.owner._calls[data.P]
            result = data.answer(rig, frame, correct=case != "wrong_echo")
            fields = result.model_dump(mode="python")
            if case == "malformed":
                text = '{"ok":true,"echo":'
                fields.update(
                    output_json=text, output_sha256=hashlib.sha256(text.encode()).hexdigest()
                )
            if case == "abstain":
                fields.update(
                    outcome=CallOutcome.ABSTAIN,
                    reason=BrainReason.CLI_ERROR,
                    output_json=None,
                    output_sha256=None,
                )
            result = type(result).model_validate(fields, strict=True)
            if case == "revoked":
                rig.runtime.status(
                    rig.session,
                    ProviderStatusReport(
                        provider_id=data.P,
                        account_id=rig.account,
                        installed=True,
                        cli_version=rig.session.hello.cli_version,
                        tree_sha256=rig.session.hello.tree_sha256,
                        version_ok=True,
                        signed_in=False,
                        auth_method=None,
                        reason=BrainReason.NOT_SIGNED_IN,
                        observed_utc_ns=rig.clock.now_utc_ns(),
                    ),
                )
            if case == "late":
                rig.clock.advance_ns(
                    issued.job.request.deadline_utc_ns - rig.clock.now_utc_ns() + 1
                )
            receipt = rig.runtime.receive(rig.session, result)
            assert receipt is not None
            assert receipt is await issued.future
            assert receipt.result == result
            assert receipt.parsed is None
            assert rig.runtime.budget.view(data.P).hour == 1
            assert rig.runtime.budget.view(data.P).in_flight == 0
            assert issued.job.request.request_id not in rig.runtime._pending
            entries = rig.journal.replay()
            debits = [e for e in entries if type(e.record) is AiDispatchRecord]
            calls = [e for e in entries if type(e.record) is AiCallRecord]
            invokes = [e for e in entries if type(e.record) is AiInvocationRecord]
            assert len(debits) == len(calls) == len(invokes) == 1
            call = calls[0].record
            assert type(call) is AiCallRecord
            assert call.check is CheckStatus.NOT_CHECKED
            assert receipt.journal_hash == calls[0].record_hash
            assert rig.channel.sent.empty()
            facts = _project(rig.journal.replay())
            assert len(facts) == 1
            fact = facts[0]
            verdict = fact.entry.record
            assert type(verdict) is CanaryVerdictRecordV1
            assert verdict.dispatch_record_hash == debits[0].record_hash
            assert verdict.call_record_hash == calls[0].record_hash
            assert verdict.request_id == issued.job.request.request_id
            assert verdict.at_utc_ns == call.at_utc_ns
            assert fact.invocation == invokes[0]
            assert fact.source is not None
            assert entries.index(fact.source) < entries.index(fact.dispatch)
            assert entries.index(fact.call) < entries.index(fact.entry)
            assert verdict.verdict is (
                CanaryVerdict.ACCEPTED_CURRENT if case == "good" else CanaryVerdict.REJECTED
            )
            assert ((data.P, rig.account, data.MODEL) in rig.runtime._canaries) == (case == "good")

    asyncio.run(run())


def test_durable_accepted_history_never_restores_a_fresh_runtime_status_or_canary(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            frame = await _dispatch(rig)
            receipt = rig.runtime.receive(rig.session, data.answer(rig, frame))
            assert receipt is not None
            before = _project(rig.journal.replay())
            policy, specs, models = rig.runtime.settings, rig.runtime._specs, rig.runtime._models
            clock = rig.clock
            guard = rig.runtime._prompt_guard
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as journal:
            assert _project(journal.replay()) == before
            fresh = BrainRuntime(
                journal,
                clock,
                policy,
                specs,
                models,
                prompt_guard=guard,
                charter_hash=None,
                output_guard=brain_output_has_secret,
            )
            assert not fresh._canaries
            assert not fresh._status_completed
            assert not fresh._sessions
            await fresh.close()

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["serialize", "clock", "write"])
def test_new_post_acceptance_failures_latch_admission_preserving_primary_and_debt(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            frame = await _dispatch(rig)
            issued = rig.owner._calls[data.P]
            result = data.answer(rig, frame)
            primary = LookupError("declared new-verdict failure DATA")
            original_write = journal_module._write

            def fail_clock() -> int:
                raise primary

            def fail_model(*_args: object, **_kwargs: object) -> CanaryVerdictRecordV1:
                raise primary

            with monkeypatch.context() as patch:

                def write(fd: int, body: bytes) -> int:
                    if fault == "write" and b'"kind":"CANARY_VERDICT"' in body:
                        raise OSError("declared verdict write failure DATA")
                    count = original_write(fd, body)
                    if fault == "clock" and b'"state":"OK"' in body:
                        patch.setattr(rig.clock, "now_utc_ns", fail_clock)
                    return count

                patch.setattr(journal_module, "_write", write)
                if fault == "serialize":
                    patch.setattr(runtime_module, "CanaryVerdictRecordV1", fail_model)
                expected = JournalBrokenError if fault == "write" else LookupError
                with pytest.raises(expected) as raised:
                    rig.runtime.receive(rig.session, result)
                if fault != "write":
                    assert raised.value is primary
            assert not rig.runtime.available
            assert rig.runtime._broken
            assert not issued.future.done()
            assert issued.job.request.request_id in rig.runtime._pending
            path = next((tmp_path / "journal").glob("brain-*.jsonl"))
            prefix = verify_chain(path.read_bytes().splitlines())
            assert len([e for e in prefix if type(e.record) is AiDispatchRecord]) == 1
            assert len([e for e in prefix if type(e.record) is AiCallRecord]) == 1
            assert not [e for e in prefix if type(e.record) is CanaryVerdictRecordV1]
            assert any(getattr(e.record, "state", None) is ProviderBookState.OK for e in prefix)
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_actual_generation_zero_canary_acceptance_is_historical_without_decision_grant(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            spare = data.applied(rig.admin.handle(data.action(AdminVerb.ACCOUNT_ADD))).account_id
            assert spare is not None
            sid = await automatic._start(rig, spare)
            async with automatic._owner(rig) as owner:
                await automatic._verified(rig, owned_status_files, sid, spare)
                async with asyncio.timeout(2):
                    frame = await rig.channel.sent.get()
                receipt = rig.runtime.receive(rig.session, automatic._answer(rig, owner, frame))
                assert receipt is await owner._calls[data.P].future
                assert rig.runtime.budget.view(data.P).hour == 1
                assert rig.runtime.budget.view(data.P).in_flight == 0
                assert not rig.runtime._pending
                (fact,) = _project(rig.journal.replay())
                assert type(fact.dispatch.record) is AiDispatchRecord
                assert fact.dispatch.record.context_generation == 0
                assert type(fact.entry.record) is CanaryVerdictRecordV1
                assert fact.entry.record.verdict is CanaryVerdict.ACCEPTED_CURRENT
                assert fact.source is not None
                assert fact.invocation is not None
                assert not rig.runtime._canaries
                active = AccountBook.of(rig.journal).current(data.P, rig.clock.now_utc_ns())
                assert active is not None
                assert active.account_id == rig.account

    asyncio.run(run())


def test_actual_cancel_then_native_expiry_never_fabricates_a_call_or_verdict(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            await _dispatch(rig)
            issued = rig.owner._calls[data.P]
            request_id = issued.job.request.request_id
            await rig.runtime.cancel(request_id)
            with pytest.raises(RuntimeRefusedError, match="CANCEL_REQUESTED"):
                await issued.future
            cancel = await rig.channel.sent.get()
            assert cancel.verb is LinkVerb.CALL_CANCEL
            assert request_id in rig.runtime._pending
            assert rig.runtime.budget.view(data.P).hour == 1
            assert rig.runtime.budget.view(data.P).in_flight == 1
            assert not _project(rig.journal.replay())
            rig.clock.advance_ns(issued.job.request.deadline_utc_ns - rig.clock.now_utc_ns() + 1)
            rig.runtime.wake()
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            assert request_id not in rig.runtime._pending
            assert rig.runtime.budget.view(data.P).hour == 1
            assert rig.runtime.budget.view(data.P).in_flight == 0
            assert not [e for e in rig.journal.replay() if type(e.record) is AiCallRecord]
            assert not _project(rig.journal.replay())
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_unsolicited_result_never_mints_verdict_and_original_result_still_completes(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            frame = await _dispatch(rig)
            issued = rig.owner._calls[data.P]
            result = data.answer(rig, frame)
            foreign = type(result).model_validate(
                {**result.model_dump(mode="python"), "request_id": "req_" + "0" * 26}, strict=True
            )
            assert foreign.request_id != result.request_id
            assert rig.runtime.receive(rig.session, foreign) is None
            assert not issued.future.done()
            assert rig.runtime.budget.view(data.P).hour == 1
            assert rig.runtime.budget.view(data.P).in_flight == 1
            assert not [e for e in rig.journal.replay() if type(e.record) is AiCallRecord]
            assert not _project(rig.journal.replay())
            receipt = rig.runtime.receive(rig.session, result)
            assert receipt is await issued.future
            assert rig.runtime.budget.view(data.P).hour == 1
            assert rig.runtime.budget.view(data.P).in_flight == 0
            assert len(_project(rig.journal.replay())) == 1

    asyncio.run(run())


def test_canary_verdict_runtime_pins_its_subject_constants() -> None:
    assert CanaryVerdict.ACCEPTED_CURRENT.value == "ACCEPTED_CURRENT"
    assert CanaryVerdict.REJECTED.value == "REJECTED"
