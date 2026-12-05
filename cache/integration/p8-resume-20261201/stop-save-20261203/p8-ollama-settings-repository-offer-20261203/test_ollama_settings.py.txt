"""UNRUN real-Core-Store controls of private DATA persistence, not HUMAN admission."""

from __future__ import annotations

import asyncio
import threading
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Original real Writer fixture.
from tests.unit.store.runtime_support import FUNCTIONAL_S, HeldWriter, queued_jobs, wait_until
from trader.config.rows import ConfigRow
from trader.store.audit_db import AuditLog
from trader.store.errors import StoreError, StoreRefusal
from trader.store.repos import ollama_settings as subject
from trader.store.repos.base import insert_pending
from trader.store.repos.configuration import NativeConfigurationRepository, _original_row
from trader_domain.clock import NS_PER_MS
from trader_domain.ollama_settings_write import OllamaSettingsIntent

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from concurrent.futures import Future

    from trader.store.connection import WriterConnection
    from trader.store.repos.models import Record
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock, ManualClock


def _intent(version: int = 0, *, thread: int = 4) -> OllamaSettingsIntent:
    return OllamaSettingsIntent.model_validate(
        {
            "values": {
                "num_thread": thread,
                "num_ctx": 8192,
                "num_predict": 1024,
                "timeout_s": 120,
                "max_response_bytes": 65536,
            },
            "expected_versions": {
                "num_thread": version,
                "num_ctx": version,
                "num_predict": version,
                "timeout_s": version,
                "max_response_bytes": version,
            },
        },
        strict=True,
    )


def _deadline(owner: WriterThread) -> int:
    return owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def _counts(owner: WriterThread) -> tuple[object, object]:
    return owner.call(
        lambda writer: (
            writer.query("SELECT COUNT(*) FROM config"),
            AuditLog(writer, owner.clock).verify(),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


@pytest.mark.asyncio
async def test_five_rows_share_actual_full_and_original_reader_without_human_claim(
    owner: WriterThread,
) -> None:
    repository = subject._OllamaSettingsPersistence(owner)
    before, _head = _counts(owner)
    assert before == [(0,)]
    job = repository._prepare(_intent(), deadline_ns=_deadline(owner))
    result, other = await asyncio.gather(job._join(), job._join())
    assert other is result
    capture = NativeConfigurationRepository(owner).capture()
    assert capture is not None
    assert capture.owner is owner
    assert set(capture.rows) == set(result.original_rows)
    documents = [ConfigRow.model_validate_json(raw, strict=True) for raw in result.original_rows]
    assert len(documents) == 5
    assert {document.version for document in documents} == {1}
    assert {document.key for document in documents} == {
        "provider.ollama.num_thread",
        "provider.ollama.num_ctx",
        "provider.ollama.num_predict",
        "provider.ollama.timeout_s",
        "provider.ollama.max_response_bytes",
    }
    assert owner.call(lambda writer: writer.query("PRAGMA synchronous")) == [(2,)]
    assert result.audit_sequences == tuple(
        range(result.audit_sequences[0], result.audit_sequences[0] + 5)
    )
    assert await job._join() is result
    assert _counts(owner)[0] == [(5,)]


@pytest.mark.asyncio
async def test_same_job_retains_receipt_but_another_matching_operation_conflicts(
    owner: WriterThread,
) -> None:
    repository = subject._OllamaSettingsPersistence(owner)
    job = repository._prepare(_intent(), deadline_ns=_deadline(owner))
    receipt = await job._join()
    before = _counts(owner)
    assert await job._join() is receipt
    other = repository._prepare(_intent(), deadline_ns=_deadline(owner))
    with pytest.raises(
        subject._OllamaSettingsConflictError, match="OLLAMA_SETTINGS_VERSION_CONFLICT"
    ):
        await other._join()
    assert other._completed_result is None
    assert _counts(owner) == before


@pytest.mark.asyncio
async def test_next_versions_commit_atomically_and_stale_changed_values_never_write(
    owner: WriterThread,
) -> None:
    repository = subject._OllamaSettingsPersistence(owner)
    await repository._prepare(_intent(), deadline_ns=_deadline(owner))._join()
    next_result = await repository._prepare(
        _intent(1, thread=5), deadline_ns=_deadline(owner)
    )._join()
    assert {ConfigRow.model_validate_json(raw).version for raw in next_result.original_rows} == {2}
    before = _counts(owner)
    with pytest.raises(
        subject._OllamaSettingsConflictError, match="OLLAMA_SETTINGS_VERSION_CONFLICT"
    ):
        await repository._prepare(_intent(thread=6), deadline_ns=_deadline(owner))._join()
    assert _counts(owner) == before


@pytest.mark.asyncio
async def test_real_second_insert_failure_rolls_back_audit_and_every_prior_row(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = insert_pending
    failure = OSError(5, "unit second config insert")
    calls = 0

    def broken(writer: WriterConnection, record: Record, sequence: int) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise failure
        original(writer, record, sequence)

    monkeypatch.setattr(subject, "insert_pending", broken)
    repository = subject._OllamaSettingsPersistence(owner)
    before = _counts(owner)
    job = repository._prepare(_intent(), deadline_ns=_deadline(owner))
    with pytest.raises(OSError, match="unit second config insert") as caught:
        await job._join()
    assert caught.value is failure
    assert calls == 2
    assert job._completed_error is failure
    assert job._completed_result is None
    assert _counts(owner) == before
    with pytest.raises(OSError, match="unit second config insert") as repeated:
        await job._join()
    assert repeated.value is failure
    assert calls == 2


@pytest.mark.asyncio
async def test_queued_cancellation_waits_for_original_writer_and_retains_completed_full(
    owner: WriterThread,
) -> None:
    repository = subject._OllamaSettingsPersistence(owner)
    job = repository._prepare(_intent(), deadline_ns=_deadline(owner))
    with HeldWriter(owner) as held:
        caller = asyncio.create_task(job._join())
        try:
            await asyncio.to_thread(wait_until, lambda: queued_jobs(owner) == 2)
            caller.cancel("unit original caller cancellation")
            await asyncio.to_thread(wait_until, lambda: job._join_cancel is not None)
            assert not caller.done()
            pending_result = job._completed_result
            assert pending_result is None
        finally:
            held.release.set()
        with pytest.raises(asyncio.CancelledError) as caught:
            await caller
    assert caught.value.args == ("unit original caller cancellation",)
    result = job._completed_result
    assert result is not None
    assert await job._join() is result
    assert _counts(owner)[0] == [(5,)]


@pytest.mark.asyncio
async def test_actual_writer_failure_after_cancel_remains_original_after_rollback(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = insert_pending
    failure = OSError(5, "unit cancelled insert failure")
    entered, release = threading.Event(), threading.Event()
    calls = 0

    def broken(writer: WriterConnection, record: Record, sequence: int) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            entered.set()
            if not release.wait(FUNCTIONAL_S):
                raise TimeoutError("unit actual insert was not released")
            raise failure
        original(writer, record, sequence)

    monkeypatch.setattr(subject, "insert_pending", broken)
    repository = subject._OllamaSettingsPersistence(owner)
    before = _counts(owner)
    job = repository._prepare(_intent(), deadline_ns=_deadline(owner))
    caller = asyncio.create_task(job._join())
    try:
        assert await asyncio.to_thread(entered.wait, FUNCTIONAL_S)
        caller.cancel("unit cancellation before real insert failure")
        await asyncio.to_thread(wait_until, lambda: job._join_cancel is not None)
        assert not caller.done()
    finally:
        release.set()
    with pytest.raises(OSError, match="unit cancelled insert failure") as caught:
        await caller
    assert caught.value is failure
    assert failure.errno == 5
    assert "OLLAMA_SETTINGS_JOIN_CANCELLED_AFTER_OWNED_RESULT" in failure.__notes__
    assert job._completed_error is failure
    assert _counts(owner) == before


def test_expired_original_deadline_never_enqueues_or_writes(owner: WriterThread) -> None:
    repository = subject._OllamaSettingsPersistence(owner)
    before = _counts(owner)
    with pytest.raises(TimeoutError, match="OLLAMA_SETTINGS_DEADLINE_ENDED"):
        repository._prepare(_intent(), deadline_ns=owner.clock.monotonic_ns())
    assert _counts(owner) == before


def test_pending_entry_cannot_autocommit_without_the_actual_full_transaction(
    owner: WriterThread,
) -> None:
    repository = subject._OllamaSettingsPersistence(owner)
    before = _counts(owner)
    with pytest.raises(ValueError, match="OLLAMA_SETTINGS_FULL_TRANSACTION_REQUIRED"):
        owner.call(
            lambda writer: repository._pending(writer, _intent(), deadline_ns=_deadline(owner)),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
    assert _counts(owner) == before


def test_original_writer_refuses_a_real_full_pragma_downgrade(owner: WriterThread) -> None:
    before = _counts(owner)
    with pytest.raises(StoreError) as caught:
        owner.call(lambda writer: writer.execute("PRAGMA synchronous=OFF"))
    assert caught.value.refusal is StoreRefusal.STATEMENT_REFUSED
    assert owner.call(lambda writer: writer.query("PRAGMA synchronous")) == [(2,)]
    assert _counts(owner) == before


@pytest.mark.asyncio
async def test_original_readback_failure_rolls_back_the_actual_row_and_audit(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = _original_row
    calls = 0

    def changed(
        writer: WriterConnection, key: str, version: int, sequence: int, clock: Clock
    ) -> bytes:
        nonlocal calls
        raw = original(writer, key, version, sequence, clock)
        calls += 1
        return raw + b"\n"

    monkeypatch.setattr(subject, "_original_row", changed)
    repository = subject._OllamaSettingsPersistence(owner)
    before = _counts(owner)
    with pytest.raises(ValueError, match="OLLAMA_SETTINGS_ORIGINAL_READBACK_CHANGED"):
        await repository._prepare(_intent(), deadline_ns=_deadline(owner))._join()
    assert calls == 1
    assert _counts(owner) == before


@pytest.mark.asyncio
async def test_cancel_after_actual_full_before_result_consumption_keeps_original_receipt(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = subject._OllamaSettingsPersistence(owner)
    job = repository._prepare(_intent(), deadline_ns=_deadline(owner))
    completed, release = asyncio.Event(), asyncio.Event()
    original = asyncio.shield

    async def paused(
        task: asyncio.Task[subject._PersistedOllamaSettings],
    ) -> subject._PersistedOllamaSettings:
        receipt = await original(task)
        if task is job._task:
            completed.set()
            await release.wait()
        return receipt

    monkeypatch.setattr(asyncio, "shield", paused)
    caller = asyncio.create_task(job._join())
    try:
        async with asyncio.timeout(FUNCTIONAL_S):
            await completed.wait()
        assert job._task is not None
        assert job._task.done()
        assert _counts(owner)[0] == [(5,)]
        caller.cancel("unit cancellation after actual FULL")
        with pytest.raises(asyncio.CancelledError) as caught:
            await caller
        assert caught.value.args == ("unit cancellation after actual FULL",)
    finally:
        release.set()
        outcomes = await asyncio.gather(caller, return_exceptions=True)
        assert all(
            isinstance(outcome, (asyncio.CancelledError, subject._PersistedOllamaSettings))
            for outcome in outcomes
        )
    receipt = job._completed_result
    assert receipt is not None
    assert await job._join() is receipt
    assert _counts(owner)[0] == [(5,)]


@contextmanager
def _submissions(owner: WriterThread, monkeypatch: pytest.MonkeyPatch) -> Iterator[list[None]]:
    observed: list[None] = []
    original = owner._submit_work

    def submit[T](operation: Callable[[WriterConnection], T]) -> Future[T]:
        observed.append(None)
        return original(operation)

    with monkeypatch.context() as capture:
        capture.setattr(owner, "_submit_work", submit)
        yield observed


@pytest.mark.asyncio
@pytest.mark.parametrize("after_ns", [0, 1])
async def test_prepared_before_expiry_but_first_join_expired_never_submits(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch, after_ns: int
) -> None:
    assert owner.clock is clock
    repository = subject._OllamaSettingsPersistence(owner)
    deadline = _deadline(owner)
    job = repository._prepare(_intent(), deadline_ns=deadline)
    before = _counts(owner)
    with _submissions(owner, monkeypatch) as submissions:
        clock.advance_ns(deadline - clock.monotonic_ns() + after_ns)
        with pytest.raises(TimeoutError, match="OLLAMA_SETTINGS_DEADLINE_ENDED") as caught:
            await job._join()
        assert submissions == []
        assert job._completed_error is caught.value
        assert job._completed_result is None
        with pytest.raises(TimeoutError, match="OLLAMA_SETTINGS_DEADLINE_ENDED") as repeated:
            await job._join()
        assert repeated.value is caught.value
        assert submissions == []
    assert _counts(owner) == before


@pytest.mark.asyncio
async def test_created_owned_task_starting_after_expiry_never_submits(
    owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert owner.clock is clock
    repository = subject._OllamaSettingsPersistence(owner)
    deadline = _deadline(owner)
    job = repository._prepare(_intent(), deadline_ns=deadline)
    before = _counts(owner)
    entered, release = asyncio.Event(), asyncio.Event()
    original = subject._SettingsWrite._run_owned

    async def scheduled_later(self: subject._SettingsWrite) -> subject._PersistedOllamaSettings:
        entered.set()
        await release.wait()
        return await original(self)

    monkeypatch.setattr(subject._SettingsWrite, "_run_owned", scheduled_later)
    with _submissions(owner, monkeypatch) as submissions:
        caller = asyncio.create_task(job._join())
        try:
            async with asyncio.timeout(FUNCTIONAL_S):
                await entered.wait()
            assert clock.monotonic_ns() < deadline
            clock.advance_ns(deadline - clock.monotonic_ns())
            release.set()
            with pytest.raises(TimeoutError, match="OLLAMA_SETTINGS_DEADLINE_ENDED"):
                await caller
            assert submissions == []
            assert job._completed_result is None
        finally:
            release.set()
            outcomes = await asyncio.gather(caller, return_exceptions=True)
            assert all(
                isinstance(outcome, (TimeoutError, subject._PersistedOllamaSettings))
                for outcome in outcomes
            )
    assert _counts(owner) == before
