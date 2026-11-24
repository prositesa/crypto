"""Actual HUMAN audit/publisher/STATUS/queue mechanics with declared Codex input DATA."""

import asyncio
from pathlib import Path

import pytest

from tests.unit.service import canary_status_fixture as data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Actual-file custody DATA only, unchanged global defaults.
)
from trader.agent.brain.runtime import RuntimeRefusedError
from trader_domain import brain_adminwire as aw
from trader_domain.brain_invocation import InvocationKind
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    AiInvocationRecord,
    BrainAdminRecord,
    ProviderBookState,
)
from trader_domain.brain_wire import (
    BrainInvocationV1,
    BrainReason,
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
)


def _human_tests(rig: data.CodexRig) -> tuple[BrainAdminRecord, ...]:
    return tuple(
        entry.record
        for entry in rig.journal.replay()
        if type(entry.record) is BrainAdminRecord and entry.record.verb is AdminVerb.TEST
    )


def _dispatched(rig: data.CodexRig, frame: LinkFrame) -> None:
    assert frame.verb is LinkVerb.CALL_INVOKE
    assert type(frame.body) is BrainInvocationV1
    assert frame.body.context.kind is InvocationKind.PROBE
    assert frame.body.context.probe_only
    assert frame.body.context.runner_uid == 1133
    assert frame.body.request.account_id == rig.account
    assert frame.body.request.model_id == data.MODEL
    assert frame.body.request.pack_ref is None
    assert frame.body.request.pack_sha256 is None
    assert frame.body.context.episode_id is None
    entries = rig.journal.replay()
    human = next(
        entry
        for entry in entries
        if type(entry.record) is BrainAdminRecord and entry.record.verb is AdminVerb.TEST
    )
    dispatch = next(entry for entry in entries if type(entry.record) is AiDispatchRecord)
    invocation = next(entry for entry in entries if type(entry.record) is AiInvocationRecord)
    assert entries.index(human) < entries.index(dispatch) < entries.index(invocation)
    assert type(human.record) is BrainAdminRecord
    assert human.record.actor == "HUMAN"
    assert human.record.account_id == rig.account
    assert human.record.before_sha256 == human.record.after_sha256 == rig.files.current_digest
    assert frame.body.context.dispatch_record_hash == dispatch.record_hash
    assert type(invocation.record) is AiInvocationRecord
    assert invocation.record.context == frame.body.context
    assert rig.runtime.budget.view(data.P).hour == 1
    assert rig.runtime.budget.view(data.P).in_flight == 1


@pytest.mark.parametrize("correct", [False, True])
def test_human_test_reaches_one_original_accounted_codex_probe(
    tmp_path: Path, owned_status_files: Path, correct: bool
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            before = rig.files.current_digest, rig.files.generation, rig.files.values
            reply = rig.admin.handle(data.canary_request(rig))
            assert type(reply) is aw.AdminStateV2
            assert reply.state == "APPLIED"
            assert reply.dispatch_capability == "UNVERIFIED"
            assert (rig.files.current_digest, rig.files.generation, rig.files.values) == before
            async with asyncio.timeout(2):
                frame = await rig.channel.sent.get()
            _dispatched(rig, frame)
            issued = rig.owner._calls[data.P]
            assert issued.job.probe_echo is not None
            assert len(issued.job.probe_echo) == 32
            result = data.answer(rig, frame, correct=correct)
            receipt = rig.runtime.receive(rig.session, result)
            assert receipt is not None
            assert receipt is await issued.future
            assert receipt.result == result
            assert rig.runtime.budget.view(data.P).hour == 1
            assert rig.runtime.budget.view(data.P).in_flight == 0
            assert issued.job.request.request_id not in rig.runtime._pending
            assert len([e for e in rig.journal.replay() if type(e.record) is AiCallRecord]) == 1
            assert len(_human_tests(rig)) == 1
            assert rig.channel.sent.empty()
            state = rig.runtime.book.state_record(data.P, rig.account)
            assert state is not None
            canary = (data.P, rig.account, data.MODEL)
            if correct:
                assert canary in rig.runtime._canaries
                assert state.state is ProviderBookState.OK
            else:
                assert canary not in rig.runtime._canaries
                assert state.state is ProviderBookState.CHECKING

    asyncio.run(run())


@pytest.mark.parametrize("blocked", ["absent", "stale", "model", "status", "closed"])
def test_missing_human_test_prerequisites_never_append_a_trigger_or_send_work(
    tmp_path: Path, owned_status_files: Path, blocked: str
) -> None:
    async def run() -> None:
        async with data.rig(
            tmp_path,
            owned_status_files,
            model_set=blocked != "model",
            bind_owner=blocked != "absent",
        ) as rig:
            if blocked == "status":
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
            if blocked == "closed":
                rig.owner.close()
            before = rig.journal.tip, rig.files.current_digest
            reply = rig.admin.handle(
                data.canary_request(rig, digest="f" * 64 if blocked == "stale" else None)
            )
            assert type(reply) is aw.AdminRefusedV2
            expected = {
                "absent": "CAPABILITY_UNAVAILABLE",
                "stale": "STALE_SETTINGS",
                "model": "ACCOUNT_REFUSED",
                "status": "SIGNIN_REFUSED",
                "closed": "CAPABILITY_UNAVAILABLE",
            }
            assert reply.code == expected[blocked]
            assert (rig.journal.tip, rig.files.current_digest) == before
            assert not _human_tests(rig)
            assert rig.runtime.budget.view(data.P).hour == 0
            assert rig.runtime.budget.view(data.P).in_flight == 0
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_busy_and_close_preserve_the_original_dispatched_debit_without_refund(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            reply = rig.admin.handle(data.canary_request(rig))
            assert type(reply) is aw.AdminStateV2
            async with asyncio.timeout(2):
                frame = await rig.channel.sent.get()
            _dispatched(rig, frame)
            issued = rig.owner._calls[data.P]
            busy = rig.admin.handle(data.canary_request(rig))
            assert type(busy) is aw.AdminRefusedV2
            assert busy.code == "CALLS_BUSY"
            rig.owner.close()
            closed = rig.admin.handle(data.canary_request(rig))
            assert type(closed) is aw.AdminRefusedV2
            assert closed.code == "CAPABILITY_UNAVAILABLE"
            assert not issued.future.done()
            assert not issued.future.cancelled()
            assert (
                rig.runtime._pending[issued.job.request.request_id].queued.future is issued.future
            )
            assert (
                rig.runtime.budget.view(data.P).hour
                == rig.runtime.budget.view(data.P).in_flight
                == 1
            )
            assert len(_human_tests(rig)) == 1
            assert not any(type(e.record) is AiCallRecord for e in rig.journal.replay())
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_failed_future_does_not_retire_original_uncertain_delivery_debt(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:
            rig.channel.fail = True
            reply = rig.admin.handle(data.canary_request(rig))
            assert type(reply) is aw.AdminStateV2
            issued = rig.owner._calls[data.P]
            with pytest.raises(RuntimeRefusedError, match="DELIVERY_UNCERTAIN"):
                async with asyncio.timeout(2):
                    await asyncio.shield(issued.future)
            assert issued.future.done()
            assert not issued.future.cancelled()
            busy = rig.admin.handle(data.canary_request(rig))
            assert type(busy) is aw.AdminRefusedV2
            assert busy.code == "CALLS_BUSY"
            assert (
                rig.runtime._pending[issued.job.request.request_id].queued.future is issued.future
            )
            assert (
                rig.runtime.budget.view(data.P).hour
                == rig.runtime.budget.view(data.P).in_flight
                == 1
            )
            assert len(_human_tests(rig)) == 1
            assert len([e for e in rig.journal.replay() if type(e.record) is AiDispatchRecord]) == 1
            assert not any(type(e.record) is AiCallRecord for e in rig.journal.replay())

    asyncio.run(run())


def test_changed_defining_producer_operation_is_refused_before_human_trigger(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with data.rig(tmp_path, owned_status_files) as rig:

            def forbidden(*_args: object, **_kwargs: object) -> None:
                raise AssertionError("a substituted producer must never run")

            before = rig.journal.tip
            with monkeypatch.context() as patch:
                patch.setitem(rig.producer.__dict__, "produce", forbidden)
                reply = rig.admin.handle(data.canary_request(rig))
                assert type(reply) is aw.AdminRefusedV2
                assert reply.code == "CAPABILITY_UNAVAILABLE"
                assert rig.journal.tip == before
                assert not _human_tests(rig)
                assert rig.runtime.budget.view(data.P).hour == 0
                assert rig.channel.sent.empty()
            assert "produce" not in rig.producer.__dict__
            restored = rig.admin.handle(data.canary_request(rig))
            assert type(restored) is aw.AdminStateV2
            async with asyncio.timeout(2):
                frame = await rig.channel.sent.get()
            _dispatched(rig, frame)
            issued = rig.owner._calls[data.P]
            receipt = rig.runtime.receive(rig.session, data.answer(rig, frame))
            assert receipt is not None
            assert receipt is await issued.future
            assert (data.P, rig.account, data.MODEL) in rig.runtime._canaries
            assert rig.runtime.budget.view(data.P).hour == 1
            assert rig.runtime.budget.view(data.P).in_flight == 0

    asyncio.run(run())
