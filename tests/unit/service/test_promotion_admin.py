"""Current AdminApi/real Core FULL boundaries with controlled admission DATA.

These fixtures are not a native paired HUMAN issuer or an original assessment
producer. The actual AdminApi and approval repository perform the physical
transaction; no successful callback or fabricated receipt replaces them.
"""

from __future__ import annotations

import asyncio
import sys
import threading
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_admin_api import Ports
from trader.admin.api.api import AdminApi, AdminPorts, PromotionApprovalPort
from trader.risk.inputs import ceiling_bound_limit_keys
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.repos.promotion_approval import PromotionApprovalRepository
from trader.store.writer_thread import WriterThread
from trader.sys.service.promotion_admin import NativeCurrentPromotionPublisher
from trader.sys.service.promotion_session import ApprovalSessionRefusedError
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ManualClock
from trader_domain.promotion_approval import (
    ApprovalAdmissionRecord,
    ApprovalBinding,
    ApprovalIntent,
    ApprovalProposal,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from trader.store.connection import WriterConnection

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="original Core Writer FULL")
WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


def proposal_data() -> ApprovalProposal:
    binding = ApprovalBinding(
        operation_id="effect-unit",
        version_id="strategy@v1.0#1234abcd",
        niche_id="niche-unit",
        target="OBSERVE",
        policy_ref="policy-unit",
        policy_sha256="1" * 64,
        evidence_input_id="evidence-unit",
        evidence_sha256="2" * 64,
        expected_revision=0,
        expected_niche_revision=0,
        assessment_record_id="assessment-unit",
        assessment_audit_sequence=1,
        assessment_payload_sha256="3" * 64,
    )
    display = {"binding": binding.model_dump(mode="python"), "rows": []}
    return ApprovalProposal(
        action="PROMOTION_APPROVAL_REQUESTED_V1",
        artifact_id=canonical_sha256(
            {"binding": binding.model_dump(mode="python"), "displayed": display}
        ),
        binding=binding,
        displayed_json=canonical_bytes(display).decode("ascii"),
        displayed_sha256=canonical_sha256(display),
    )


class AdmissionData:
    """Unit DATA only; source observation is one-use, with no healthy/PASS flag."""

    def __init__(self, proposal: ApprovalProposal, clock: ManualClock) -> None:
        self._intent = ApprovalIntent(
            assessment_audit_sequence=proposal.binding.assessment_audit_sequence,
            assessment_payload_sha256=proposal.binding.assessment_payload_sha256,
            proposal_id=proposal.artifact_id,
            displayed_sha256=proposal.displayed_sha256,
        )
        self.clock, self.checks, self.observations = clock, 0, 0
        self.on_read: Callable[[str], None] | None = None

    def read(self, field: str) -> None:
        if self.on_read is not None:
            self.on_read(field)

    @property
    def intent(self) -> ApprovalIntent:
        self.read("intent")
        return self._intent

    @property
    def deadline_ns(self) -> int:
        self.read("deadline")
        return WAIT_NS

    def recheck(self) -> None:
        self.checks += 1
        self.read("recheck")

    def observed(self) -> ApprovalAdmissionRecord:
        if self.observations:
            raise ApprovalSessionRefusedError
        self.observations += 1
        self.read("observed")
        return ApprovalAdmissionRecord(
            session_id="4" * 32,
            intent_sha256=self._intent.body_sha256,
            peer_pid=1,
            peer_uid=1002,
            peer_gid=1002,
            device_digest="5" * 64,
            method="POST",
            accepted_utc_ns=self.clock.now_utc_ns(),
        )


class ProposalData:
    def __init__(self, owner: WriterThread, proposal: ApprovalProposal) -> None:
        self.owner, self.proposal = owner, proposal
        self.entered: asyncio.Event | None = None
        self.release: threading.Event | None = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self.failure: RuntimeError | None = None

    def pending(
        self,
        writer: WriterConnection,
        intent: ApprovalIntent,
        *,
        deadline_ns: int,
    ) -> ApprovalProposal:
        del deadline_ns
        assert self.owner.audit_connection_is_owned(writer)
        assert writer.transaction_active
        assert intent.proposal_id == self.proposal.artifact_id
        if self.entered is not None and self.loop is not None:
            self.loop.call_soon_threadsafe(self.entered.set)
        if self.release is not None and not self.release.wait(WAIT):
            raise TimeoutError("controlled original FULL was not released")
        if self.failure is not None:
            raise self.failure
        return self.proposal


def original_api(port: PromotionApprovalPort, clock: ManualClock) -> AdminApi:
    unused = Ports()
    return AdminApi(
        AdminPorts(
            reads=unused,
            desk=None,
            resumer=None,
            limits=None,
            recon=None,
            audit=unused,
            safebox_keys=ceiling_bound_limit_keys(),
            mono_ns=clock.monotonic_ns,
            run_id=None,
            promotion=port,
        )
    )


class Rig:
    def __init__(self, owner: WriterThread, clock: ManualClock) -> None:
        self.owner, self.clock = owner, clock
        proposal = proposal_data()
        self.source = AdmissionData(proposal, clock)
        self.proposals = ProposalData(owner, proposal)
        self.repository = PromotionApprovalRepository(owner, self.proposals)
        self.api: AdminApi | None = original_api(self.repository, clock)
        self.publisher = NativeCurrentPromotionPublisher(clock, lambda: self.api)

    async def head(self) -> AuditHead:
        return await self.owner.run(lambda writer: AuditLog(writer, self.clock).verify())


@contextmanager
def rig(tmp_path: Path) -> Iterator[Rig]:
    database = tmp_path / "core-data"
    database.mkdir(mode=0o700)
    clock = ManualClock(0)
    owner = WriterThread(
        core_database_settings(database, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        yield Rig(owner, clock)
    finally:
        owner.close()


def test_absent_current_api_returns_missing_without_touching_admission(tmp_path: Path) -> None:
    async def run() -> None:
        with rig(tmp_path) as value:
            before = await value.head()
            value.api = None
            assert value.publisher.clock is value.clock
            assert await value.publisher.publish(value.source) is None
            assert value.source.checks == 0
            assert value.source.observations == 0
            assert await value.head() == before

    asyncio.run(run())


@pytest.mark.parametrize("replace", [False, True], ids=["withdraw", "replace"])
def test_api_change_after_confirmation_before_writer_refuses_without_audit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    replace: bool,
) -> None:
    async def run() -> None:
        with rig(tmp_path) as value:
            before = await value.head()
            entered, queued, release = asyncio.Event(), asyncio.Event(), threading.Event()
            loop = asyncio.get_running_loop()

            def blocker(writer: WriterConnection) -> None:
                assert value.owner.audit_connection_is_owned(writer)
                loop.call_soon_threadsafe(entered.set)
                if not release.wait(WAIT):
                    raise TimeoutError("controlled Writer queue was not released")

            actual_run = value.owner.run
            blocking = asyncio.create_task(actual_run(blocker))
            await entered.wait()

            async def queued_run[T](operation: Callable[[WriterConnection], T]) -> T:
                queued.set()
                return await actual_run(operation)

            monkeypatch.setattr(value.owner, "run", queued_run)
            publishing = asyncio.create_task(value.publisher.publish(value.source))
            try:
                await queued.wait()
                value.api = original_api(value.repository, value.clock) if replace else None
                release.set()
                with pytest.raises(ApprovalSessionRefusedError):
                    await publishing
                assert value.source.observations == 0
                assert await value.head() == before
            finally:
                release.set()
                await asyncio.gather(blocking, publishing, return_exceptions=True)

    async def bounded() -> None:
        async with asyncio.timeout(WAIT):
            await run()

    asyncio.run(bounded())


@pytest.mark.parametrize("replace", [False, True], ids=["withdraw", "replace"])
def test_api_change_after_tentative_audit_before_commit_rolls_back(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    replace: bool,
) -> None:
    async def run() -> None:
        with rig(tmp_path) as value:
            before = await value.head()
            actual_append = AuditLog.append_pending
            inserted: list[AuditHead] = []

            def append(
                log: AuditLog,
                action: str,
                payload: object,
                context: AuditContext,
                *,
                input_ref: str | None = None,
                decision: str | None = None,
            ) -> AuditHead:
                head = actual_append(
                    log, action, payload, context, input_ref=input_ref, decision=decision
                )
                inserted.append(head)
                value.api = original_api(value.repository, value.clock) if replace else None
                return head

            monkeypatch.setattr(AuditLog, "append_pending", append)
            with pytest.raises(ApprovalSessionRefusedError):
                await value.publisher.publish(value.source)
            assert len(inserted) == 1
            assert value.source.observations == 1
            assert await value.head() == before

    asyncio.run(run())


@pytest.mark.parametrize("field", ["intent", "deadline", "recheck", "observed"])
def test_successful_source_operation_cannot_escape_changed_api(tmp_path: Path, field: str) -> None:
    async def run() -> None:
        with rig(tmp_path) as value:
            before = await value.head()

            def changed(actual: str) -> None:
                if actual == field:
                    value.api = None

            value.source.on_read = changed
            with pytest.raises(ApprovalSessionRefusedError):
                await value.publisher.publish(value.source)
            assert await value.head() == before

    asyncio.run(run())


def test_original_source_error_is_not_hidden_by_withdrawal(tmp_path: Path) -> None:
    async def run() -> None:
        with rig(tmp_path) as value:
            before = await value.head()
            failure = RuntimeError("declared original native source failure")

            def refused(_field: str) -> None:
                value.api = None
                raise failure

            value.source.on_read = refused
            with pytest.raises(RuntimeError) as original:
                await value.publisher.publish(value.source)
            assert original.value is failure
            assert value.source.observations == 0
            assert await value.head() == before

    asyncio.run(run())


def test_committed_receipt_survives_lifetime_and_clock_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        with rig(tmp_path) as value:
            before = await value.head()
            actual_run = value.owner.run

            async def completed[T](operation: Callable[[WriterConnection], T]) -> T:
                result = await actual_run(operation)
                value.api = None
                value.clock.advance_ns(WAIT_NS)
                return result

            with monkeypatch.context() as patch:
                patch.setattr(value.owner, "run", completed)
                receipt = await value.publisher.publish(value.source)
            assert receipt is not None
            assert receipt.audit_sequence == before.sequence + 1
            original = await value.repository.read_at(
                receipt.audit_sequence, deadline_ns=value.clock.monotonic_ns() + WAIT_NS
            )
            assert original is not None
            assert original[1] == receipt
            assert value.source.observations == 1
            with pytest.raises(ApprovalSessionRefusedError):
                value.source.observed()

    asyncio.run(run())


@pytest.mark.parametrize("fail", [False, True], ids=["completed-full", "original-error"])
def test_cancellation_drains_original_full_and_preserves_error(
    tmp_path: Path,
    *,
    fail: bool,
) -> None:
    async def run() -> None:
        with rig(tmp_path) as value:
            before = await value.head()
            entered, release = asyncio.Event(), threading.Event()
            failure = RuntimeError("declared original proposal failure")
            value.proposals.entered, value.proposals.release = entered, release
            value.proposals.loop = asyncio.get_running_loop()
            value.proposals.failure = failure if fail else None
            publishing = asyncio.create_task(value.publisher.publish(value.source))
            try:
                await entered.wait()
                publishing.cancel()
                turn = asyncio.Event()
                asyncio.get_running_loop().call_soon(turn.set)
                await turn.wait()
                assert not publishing.done()
                release.set()
                if fail:
                    with pytest.raises(RuntimeError) as original:
                        await publishing
                    assert original.value is failure
                    assert await value.head() == before
                else:
                    with pytest.raises(asyncio.CancelledError):
                        await publishing
                    assert (await value.head()).sequence == before.sequence + 1
            finally:
                release.set()
                await asyncio.gather(publishing, return_exceptions=True)

    async def bounded() -> None:
        async with asyncio.timeout(WAIT):
            await run()

    asyncio.run(bounded())
