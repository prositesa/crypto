"""Actual Core FULL DATA custody through neutral ports; no native gate/financial grant."""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import contextmanager
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_first_live_evidence import assignment, forward_window
from tests.unit.domain.test_paper_report import native_artifact
from tests.unit.learn.runtime.test_calibration_custody import owner
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.paper_reports import PaperReportsRepository
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.first_live_evidence import FirstLiveEvidenceArtifact, FirstLiveMode
from trader_domain.paper_report import PaperGateArtifact

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterator

    from trader_domain.paper_report import PaperGateReceipt

__all__ = ["owner"]
WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


async def bounded[T](operation: Awaitable[T]) -> T:
    async with asyncio.timeout(WAIT_SECONDS):
        return await operation


def horizon(current: WriterThread) -> int:
    return current.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def artifact(kind: str) -> PaperGateArtifact | FirstLiveEvidenceArtifact:
    if kind == "PAPER":
        original = native_artifact()
        return PaperGateArtifact.model_validate(
            {
                **dict(original),
                "measurements": None,
                "evidence": None,
                "facts": None,
                "verdict": None,
            },
            strict=True,
        )
    mode = FirstLiveMode(kind)
    return FirstLiveEvidenceArtifact(
        artifact_id="original:unknown:forward",
        kind="OBSERVE_GATE_EVALUATED_V1"
        if mode is FirstLiveMode.OBSERVE
        else "SHADOW_GATE_EVALUATED_V1",
        version_id=assignment(mode).version_id,
        niche_id="niche:one",
        mode=mode,
        requested_window=forward_window(),
        stage_assignment=None,
        batch=None,
        evaluation=None,
    )


async def append(
    repository: PaperReportsRepository,
    value: PaperGateArtifact | FirstLiveEvidenceArtifact,
    deadline_ns: int,
) -> PaperGateReceipt:
    if isinstance(value, PaperGateArtifact):
        return await repository.append_paper_gate(value, deadline_ns=deadline_ns)
    return await repository.append_first_live(value, deadline_ns=deadline_ns)


def head(current: WriterThread) -> int:
    return current.call(
        lambda writer: AuditLog(writer, current.clock).head().sequence,
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


@pytest.mark.parametrize("kind", ["PAPER", "OBSERVE", "SHADOW"])
def test_same_full_owner_retains_original_payload_hash_context_and_reopen(
    owner: WriterThread,
    kind: str,
) -> None:
    repository = PaperReportsRepository(owner, actor="SYSTEM")
    value = artifact(kind)
    before = head(owner)
    receipt = asyncio.run(bounded(append(repository, value, horizon(owner))))
    assert repository.clock is owner.clock
    assert repository.receipt is receipt
    assert not repository.pending
    assert repository.error is None
    assert receipt.audit_sequence == before + 1
    assert receipt.payload_sha256 == hashlib.sha256(canonical_bytes(value.payload())).hexdigest()
    settings, clock = owner.settings, owner.clock
    owner.close()
    reopened = WriterThread(settings, clock)
    try:

        def read(writer: WriterConnection) -> tuple[object, ...]:
            AuditLog(writer, clock).verify()
            return writer.query(
                "SELECT action,actor,component,book,payload_json,payload_hash "
                "FROM audit_log WHERE seq=?",
                (receipt.audit_sequence,),
            )[0]

        row = reopened.call(read, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert row[0] == value.kind
        assert row[1] == "SYSTEM"
        assert row[2] == ("PAPER_GATE" if kind == "PAPER" else "FIRST_LIVE_EVIDENCE")
        assert row[3] == (None if kind == "OBSERVE" else "PAPER")
        assert row[4] == canonical_bytes(value.payload()).decode("ascii")
        assert row[5] == receipt.payload_sha256
    finally:
        reopened.close()


def test_original_owner_closed_lifetime_produces_no_receipt(owner: WriterThread) -> None:
    repository = PaperReportsRepository(owner, actor="SYSTEM")
    owner.close()
    with pytest.raises(WriterClosedError, match="WRITER_CLOSED"):
        asyncio.run(bounded(append(repository, artifact("PAPER"), horizon(owner))))
    assert repository.receipt is None
    assert not repository.pending


def test_expired_same_h_does_not_dispatch_a_new_write(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = PaperReportsRepository(owner, actor="SYSTEM")
    before = head(owner)
    native_run = WriterThread.run
    calls: list[int] = []

    async def observed[T](current: WriterThread, operation: Callable[[WriterConnection], T]) -> T:
        calls.append(1)
        return await native_run(current, operation)

    monkeypatch.setattr(WriterThread, "run", observed)
    deadline = horizon(owner)
    assert isinstance(owner.clock, ManualClock)
    owner.clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
    with pytest.raises(TimeoutError, match="original PAPER report publication deadline expired"):
        asyncio.run(bounded(append(repository, artifact("PAPER"), deadline)))
    assert repository.receipt is None
    assert head(owner) == before
    assert calls == []


def test_actual_full_ack_after_h_is_retained_without_late_veto(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    native = WriterConnection.transaction

    @contextmanager
    def late_ack(
        writer: WriterConnection,
        *,
        check: Callable[[], None] | None = None,
    ) -> Iterator[None]:
        with native(writer, check=check):
            yield
        assert isinstance(owner.clock, ManualClock)
        owner.clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)

    monkeypatch.setattr(WriterConnection, "transaction", late_ack)
    repository = PaperReportsRepository(owner, actor="SYSTEM")
    deadline = horizon(owner)
    receipt = asyncio.run(bounded(append(repository, artifact("SHADOW"), deadline)))
    assert owner.clock.monotonic_ns() >= deadline
    assert repository.receipt is receipt
    assert not repository.pending


@pytest.mark.parametrize("writer_failure", [False, True])
def test_cancel_settles_original_full_or_exposes_original_writer_error(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
    writer_failure: bool,
) -> None:
    native = WriterConnection.transaction
    entered, release = Event(), Event()

    @contextmanager
    def held(
        writer: WriterConnection,
        *,
        check: Callable[[], None] | None = None,
    ) -> Iterator[None]:
        with native(writer, check=check):
            yield
            if writer_failure:
                entered.set()
                assert release.wait(WAIT_SECONDS)
                raise RuntimeError("original owned writer failure")
        if not writer_failure:
            # This is AFTER actual original COMMIT, before its reply is released.
            entered.set()
            assert release.wait(WAIT_SECONDS)

    monkeypatch.setattr(WriterConnection, "transaction", held)
    repository = PaperReportsRepository(owner, actor="SYSTEM")
    before = head(owner)
    deadline = horizon(owner)

    async def scenario() -> None:
        task = asyncio.create_task(append(repository, artifact("SHADOW"), deadline))
        try:
            assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
            task.cancel("publication-original-cancellation")
        finally:
            release.set()
        if writer_failure:
            with pytest.raises(BaseExceptionGroup) as caught:
                await task
            assert isinstance(caught.value.exceptions[0], asyncio.CancelledError)
            assert caught.value.exceptions[0].args == ("publication-original-cancellation",)
            assert isinstance(caught.value.exceptions[1], RuntimeError)
            assert repository.error is caught.value
            assert repository.receipt is None
        else:
            with pytest.raises(asyncio.CancelledError) as cancelled:
                await task
            assert cancelled.value.args == ("publication-original-cancellation",)
            assert repository.receipt is not None
            assert repository.error is None
        assert not repository.pending

    asyncio.run(bounded(scenario()))
    assert head(owner) == (before if writer_failure else before + 1)
