"""Actual original learning Store/view reads; controlled records attest no native supplier."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_portal_learning_wire import request
from tests.unit.learn.runtime import test_gate_runtime as gate_cases
from tests.unit.learn.runtime.test_adapt_runtime import seed_component
from tests.unit.learn.runtime.test_gate_runtime import owner as owner  # noqa: PLC0414 -- Actual owner fixture.
from tests.unit.learn.runtime.test_learning_view import _register
from trader.admin.api.portal_learning import PortalLearningDispatcher, PortalLearningReadApi
from trader.learn.view import LearningCenter
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.repos.learn_view import LearnViewRepository
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.learn_stage import Stage
from trader_domain.portal_learning_wire import (
    LearningReadRefusedV2,
    LearningReadReplyV2,
    decode_learning_reply,
    encode_learning_reply,
)

if TYPE_CHECKING:
    from trader.learn.view import LearningViewPage
    from trader.store.repos.learn_view import StoredLearningPage
    from trader.store.writer_thread import WriterThread
    from trader_domain.portal_learning_wire import LearningReadRequestV2, LearningReadResponseV2

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def deadline(owner: WriterThread) -> int:
    return owner.clock.monotonic_ns() + _WAIT_NS


def api(owner: WriterThread) -> PortalLearningReadApi:
    return PortalLearningReadApi(LearningCenter(LearnViewRepository(owner)))


def test_original_run_epoch_audit_exact_numbers_and_missing_joins_are_lossless(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        original = gate_cases.start(owner)
        before = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
        reply = await api(owner).handle(1002, request(), deadline_ns=deadline(owner))
        assert isinstance(reply, LearningReadReplyV2)
        assert reply.page.scanned_count == 1
        row = reply.page.runs[0]
        assert row.run_id == original.run.run_id
        assert row.revision == original.run_revision
        assert row.stage is Stage.S0_PROPOSED
        assert row.status == "WAITING"
        assert row.preregistration == original.run.prereg
        assert row.stage_state == original.run.stage
        assert row.epoch is not None
        assert row.epoch.budget.alpha == original.epoch.budget.alpha
        assert row.epoch.budget.tests == original.epoch.budget.tests
        assert row.epoch_audit == row.audit
        assert row.result_sha256 == original.digest()
        assert row.pending_actions == ()
        assert row.autopsy_ref is None
        assert row.autopsy_reason == "EXACT_AUTOPSY_JOIN_UNAVAILABLE"
        assert row.input_refs[0].source_event_id == "original:registered"
        assert decode_learning_reply(encode_learning_reply(reply)) == reply
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).head()) == before

    asyncio.run(scenario())


def test_historical_gate_cut_does_not_relabel_current_adaptation(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        original = gate_cases.start(owner)
        service = api(owner)
        first = await service.handle(0, request(), deadline_ns=deadline(owner))
        assert isinstance(first, LearningReadReplyV2)
        gate_cases.replay(owner, original)
        manifest = seed_component(owner)
        pinned = await service.handle(
            0, request(cut=first.page.gate_audit_highwater), deadline_ns=deadline(owner)
        )
        assert isinstance(pinned, LearningReadReplyV2)
        assert pinned.page.runs == first.page.runs
        assert pinned.page.gate_audit_highwater == first.page.gate_audit_highwater
        assert pinned.page.adaptation_current is not None
        assert pinned.page.adaptation_current.manifest == manifest
        assert pinned.page.adaptation_current.rule_versions == ()
        assert "ADAPT_CURRENT_RULES_UNAVAILABLE" in pinned.page.missing_reasons
        assert pinned.page.adaptation_current_pointer_audit is not None
        assert (
            pinned.page.adaptation_current_pointer_audit.sequence > pinned.page.gate_audit_highwater
        )
        assert (
            pinned.page.adaptation_current_control_event_audit
            == pinned.page.adaptation_current_pointer_audit
        )
        assert pinned.page.adaptation_current.event_json is not None
        assert pinned.page.adaptation_current.event_json.kind == "GENESIS"
        assert decode_learning_reply(encode_learning_reply(pinned)) == pinned

    asyncio.run(scenario())


def test_native_oversized_row_missing_reasons_and_cursor_are_preserved(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        large = _register(owner, 1, features=4000)
        small = _register(owner, 2)
        service = api(owner)
        first = await service.handle(1002, request(limit=1), deadline_ns=deadline(owner))
        assert isinstance(first, LearningReadReplyV2)
        assert first.page.has_more
        second = await service.handle(
            1002,
            request(after=first.page.next_cursor, cut=first.page.gate_audit_highwater, limit=1),
            deadline_ns=deadline(owner),
        )
        assert isinstance(second, LearningReadReplyV2)
        seen = {row.run_id: row for row in (*first.page.runs, *second.page.runs)}
        assert set(seen) == {large.run.run_id, small.run.run_id}
        assert seen[large.run.run_id].preregistration is None
        assert "RUN_PAYLOAD_BUDGET" in seen[large.run.run_id].missing_reasons
        assert seen[large.run.run_id].autopsy_ref is None
        assert not second.page.has_more
        assert second.page.gate_audit_highwater == first.page.gate_audit_highwater

    asyncio.run(scenario())


@pytest.mark.parametrize("uid", [1000, 1001, 1003, -1, True])
def test_unadmitted_peer_cannot_reach_closed_original_owner(owner: WriterThread, uid: int) -> None:
    async def scenario() -> None:
        service = api(owner)
        owner.close()
        result = await service.handle(uid, request(), deadline_ns=deadline(owner))
        assert isinstance(result, LearningReadRefusedV2)
        assert result.code is PortalRefusalCode.PEER_REFUSED

    asyncio.run(scenario())


class FaultCenter(LearningCenter):
    async def page(
        self,
        *,
        deadline_ns: int,
        after_run_id: str = "",
        gate_audit_highwater: int | None = None,
        limit: int = 64,
    ) -> LearningViewPage:
        del deadline_ns, after_run_id, gate_audit_highwater, limit
        raise AuditIntegrityError("synthetic original-source audit failure")


@pytest.mark.parametrize("callback_error", [False, True])
def test_original_audit_fault_observer_gets_one_closed_verb_and_errors_stay_visible(
    owner: WriterThread, callback_error: bool
) -> None:
    async def scenario() -> None:
        observed: list[str] = []
        error = LookupError("synthetic original observer failure")

        def observer(verb: str) -> None:
            observed.append(verb)
            if callback_error:
                raise error

        service = PortalLearningReadApi(FaultCenter(LearnViewRepository(owner)), integrity=observer)
        if callback_error:
            with pytest.raises(LookupError, match="synthetic original observer failure") as failure:
                await service.handle(1002, request(), deadline_ns=deadline(owner))
            assert failure.value is error
        else:
            result = await service.handle(1002, request(), deadline_ns=deadline(owner))
            assert isinstance(result, LearningReadRefusedV2)
            assert result.code is PortalRefusalCode.UNAVAILABLE
        assert observed == ["learn.status"]

    asyncio.run(scenario())


class LargeWireCenter(LearningCenter):
    """Negative protocol-size DATA after an actual source read; not supplier acceptance."""

    async def page(
        self,
        *,
        deadline_ns: int,
        after_run_id: str = "",
        gate_audit_highwater: int | None = None,
        limit: int = 64,
    ) -> LearningViewPage:
        original = await super().page(
            deadline_ns=deadline_ns,
            after_run_id=after_run_id,
            gate_audit_highwater=gate_audit_highwater,
            limit=limit,
        )
        return replace(
            original, missing_reasons=tuple("size-control-" + "x" * 140 for _ in range(2000))
        )


def test_frame_overflow_returns_explicit_limit_instead_of_truncating(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        service = PortalLearningReadApi(LargeWireCenter(LearnViewRepository(owner)))
        result = await service.handle(1002, request(), deadline_ns=deadline(owner))
        assert isinstance(result, LearningReadRefusedV2)
        assert result.code is PortalRefusalCode.LIMIT
        assert result.detail == "LIMIT"

    asyncio.run(scenario())


class LateApi(PortalLearningReadApi):
    async def handle(
        self, uid: int, query: LearningReadRequestV2, *, deadline_ns: int
    ) -> LearningReadResponseV2:
        result = await super().handle(uid, query, deadline_ns=deadline_ns)
        assert isinstance(result, LearningReadReplyV2)
        source_clock = self.center.repository.owner.clock
        assert isinstance(source_clock, ManualClock)
        source_clock.advance_ns(deadline_ns - source_clock.monotonic_ns())
        return result


def test_genuine_completed_projection_cannot_remint_the_original_deadline(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        gate_cases.start(owner)
        service = LateApi(LearningCenter(LearnViewRepository(owner)))
        dispatcher = PortalLearningDispatcher(service, request_wait_ns=_WAIT_NS)
        before = owner.clock.monotonic_ns()
        result = await dispatcher.handle_learning_v2(1002, request())
        assert isinstance(result, LearningReadRefusedV2)
        assert result.code is PortalRefusalCode.UNAVAILABLE
        assert owner.clock.monotonic_ns() == before + _WAIT_NS

    asyncio.run(scenario())


class HeldRepository(LearnViewRepository):
    def __init__(self, owner: WriterThread) -> None:
        super().__init__(owner)
        self.entered, self.release, self.finished = Event(), Event(), Event()

    def page(
        self,
        *,
        deadline_ns: int,
        after_run_id: str = "",
        gate_audit_highwater: int | None = None,
        limit: int = 64,
    ) -> StoredLearningPage:
        self.entered.set()
        try:
            assert self.release.wait(_WAIT_S), "synthetic original read hold was not released"
            return super().page(
                deadline_ns=deadline_ns,
                after_run_id=after_run_id,
                gate_audit_highwater=gate_audit_highwater,
                limit=limit,
            )
        finally:
            self.finished.set()


class ExpiringWriterRepository(LearnViewRepository):
    def page(
        self,
        *,
        deadline_ns: int,
        after_run_id: str = "",
        gate_audit_highwater: int | None = None,
        limit: int = 64,
    ) -> StoredLearningPage:
        original = super().page(
            deadline_ns=deadline_ns,
            after_run_id=after_run_id,
            gate_audit_highwater=gate_audit_highwater,
            limit=limit,
        )
        source_clock = self.owner.clock
        assert isinstance(source_clock, ManualClock)
        remaining = deadline_ns - source_clock.monotonic_ns()
        assert remaining > 0
        # The unchanged original_owner_job checks after this actual writer operation returns.
        source_clock.advance_ns(remaining)
        return original


def test_original_writer_job_deadline_error_is_source_unavailable(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        gate_cases.start(owner)
        before = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
        service = PortalLearningReadApi(LearningCenter(ExpiringWriterRepository(owner)))
        original_deadline = deadline(owner)
        result = await service.handle(1002, request(), deadline_ns=original_deadline)
        assert isinstance(result, LearningReadRefusedV2)
        assert result.code is PortalRefusalCode.UNAVAILABLE
        assert result.detail == "SOURCE_UNAVAILABLE"
        assert owner.clock.monotonic_ns() == original_deadline
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).head()) == before

    asyncio.run(scenario())


def test_cancellation_settles_the_admitted_original_writer_job_without_a_new_read(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        gate_cases.start(owner)
        before = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
        repository = HeldRepository(owner)
        service = PortalLearningReadApi(LearningCenter(repository))
        pending = asyncio.create_task(service.handle(1002, request(), deadline_ns=deadline(owner)))
        try:
            assert await asyncio.to_thread(repository.entered.wait, _WAIT_S)
            pending.cancel()
            repository.release.set()
            with pytest.raises(asyncio.CancelledError):
                await pending
            assert repository.finished.is_set()
        finally:
            repository.release.set()
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).head()) == before

    asyncio.run(scenario())


class AuditFaultAfterRead(HeldRepository):
    def __init__(self, owner: WriterThread, error: AuditIntegrityError) -> None:
        super().__init__(owner)
        self.error = error

    def page(
        self,
        *,
        deadline_ns: int,
        after_run_id: str = "",
        gate_audit_highwater: int | None = None,
        limit: int = 64,
    ) -> StoredLearningPage:
        super().page(
            deadline_ns=deadline_ns,
            after_run_id=after_run_id,
            gate_audit_highwater=gate_audit_highwater,
            limit=limit,
        )
        raise self.error


class ObservedFailureCenter(LearningCenter):
    failure: BaseExceptionGroup[BaseException] | None = None

    async def page(
        self,
        *,
        deadline_ns: int,
        after_run_id: str = "",
        gate_audit_highwater: int | None = None,
        limit: int = 64,
    ) -> LearningViewPage:
        try:
            return await super().page(
                deadline_ns=deadline_ns,
                after_run_id=after_run_id,
                gate_audit_highwater=gate_audit_highwater,
                limit=limit,
            )
        except BaseExceptionGroup as failure:
            self.failure = failure
            raise


@pytest.mark.parametrize("observer_fails", [False, True])
def test_cancelled_original_writer_late_audit_fault_notifies_once_and_retains_failures(
    owner: WriterThread, observer_fails: bool
) -> None:
    async def scenario() -> None:
        gate_cases.start(owner)
        before = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
        audit_error = AuditIntegrityError("controlled original writer late audit failure")
        observer_error = LookupError("controlled original integrity observer failure")
        repository = AuditFaultAfterRead(owner, audit_error)
        center = ObservedFailureCenter(repository)
        calls: list[str] = []

        def observer(verb: str) -> None:
            calls.append(verb)
            if observer_fails:
                raise observer_error

        service = PortalLearningReadApi(center, integrity=observer)
        pending = asyncio.create_task(service.handle(1002, request(), deadline_ns=deadline(owner)))
        try:
            assert await asyncio.to_thread(repository.entered.wait, _WAIT_S)
            pending.cancel("original-learning-cancel")
            await asyncio.sleep(0)  # Deliver cancellation while the admitted writer is still held.
            repository.release.set()
            with pytest.raises(BaseExceptionGroup) as raised:
                await pending
            original = center.failure
            assert original is not None
            assert len(original.exceptions) == 2
            cancelled, failure = original.exceptions
            assert isinstance(cancelled, asyncio.CancelledError)
            assert cancelled.args == ("original-learning-cancel",)
            assert failure is audit_error
            if observer_fails:
                assert raised.value.exceptions == (original, observer_error)
                assert raised.value.exceptions[0] is original
                assert raised.value.exceptions[1] is observer_error
            else:
                assert raised.value is original
            assert calls == ["learn.status"]
            assert repository.finished.is_set()
        finally:
            repository.release.set()
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).head()) == before

    asyncio.run(scenario())
