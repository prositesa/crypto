"""E17 public same-owned paper.db repository startup hook: actual core.db and paper.db Writers.

The hook constructs the ORIGINAL PaperRepository once on the SAME Writer that open_paper opened:
no second Writer, no lock-held wait, refusal when the owner was revoked before the callback.
"""

import asyncio
import threading
from collections.abc import Iterator
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.paper.test_financial_root import financial_rig
from tests.unit.store.runtime_support import (
    FUNCTIONAL_S,
    Background,
    HeldWriter,
    queued_jobs,
    wait_until,
)
from trader.store import DatabaseSettings
from trader.store.migrate import paper_database_settings
from trader.store.repos.base import RepositoryError
from trader.store.repos.paper import PaperRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.clock import ManualClock


@pytest.fixture
def runtime(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path
) -> Iterator[ExecutionStoreRuntime]:
    value = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        value.open_writer(core_settings, wait_for_dead_holder=True)
        value.open_paper(
            paper_database_settings(  # guard-ok: SQLite busy setting
                data_dir, busy_timeout_ms=500
            )
        )
        yield value
    finally:
        value.close()


def _paper_owner(runtime: ExecutionStoreRuntime) -> WriterThread:
    owner = runtime._paper
    assert owner is not None
    return owner


def test_hook_constructs_the_original_repository_on_the_opened_paper_writer(
    runtime: ExecutionStoreRuntime,
) -> None:
    repo = runtime.open_paper_repository()
    assert type(repo) is PaperRepository
    assert repo.owner is _paper_owner(runtime)
    assert repo.owner.settings.path.name == "paper.db"
    assert repo.owner.schema_fact() == runtime.paper_schema_fact()
    assert repo.financial is None


def test_second_call_and_concurrent_calls_construct_once(
    runtime: ExecutionStoreRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[WriterThread] = []
    original = WriterThread.__init__

    def counting(self: WriterThread, *args: Any, **kwargs: Any) -> None:
        built.append(self)
        original(self, *args, **kwargs)

    monkeypatch.setattr(WriterThread, "__init__", counting)
    gate = threading.Barrier(2)

    def claim() -> PaperRepository:
        gate.wait(FUNCTIONAL_S)
        return runtime.open_paper_repository()

    calls = (Background(claim), Background(claim))
    for call in calls:
        call.join()
    repos = [call.value for call in calls if call.error is None]
    errors = [call.error for call in calls if call.error is not None]
    assert len(repos) == 1
    assert type(repos[0]) is PaperRepository
    assert repos[0].owner is _paper_owner(runtime)
    assert len(errors) == 1
    assert type(errors[0]) is ValueError
    assert str(errors[0]) == "PAPER_REPOSITORY_ALREADY_CONSTRUCTED"
    with pytest.raises(ValueError, match=r"^PAPER_REPOSITORY_ALREADY_CONSTRUCTED$"):
        runtime.open_paper_repository()
    assert built == []


def test_hook_waits_lock_free_on_a_blocked_paper_writer(runtime: ExecutionStoreRuntime) -> None:
    owner = _paper_owner(runtime)
    with HeldWriter(owner):
        hook = Background(runtime.open_paper_repository)
        wait_until(lambda: queued_jobs(owner) == 2)
        assert not hook.done.is_set()
        # No Store lock is held while the hook waits: lock-taking core accessors answer.
        assert runtime.core_schema_fact().database_name == "core.db"
        assert runtime.amendments.owner is runtime.outbox.owner
    assert hook.result().owner is owner


def test_close_with_a_queued_hook_refuses_without_deadlock(
    runtime: ExecutionStoreRuntime,
) -> None:
    owner = _paper_owner(runtime)
    with HeldWriter(owner):
        hook = Background(runtime.open_paper_repository)
        wait_until(lambda: queued_jobs(owner) == 2)
        closing = Background(runtime.close)
        wait_until(lambda: owner.closed)
        assert not closing.done.is_set()
    closing.result()
    with pytest.raises(WriterClosedError, match=r"^PAPER_STARTUP_OWNER_REVOKED$"):
        hook.result()


def test_hook_needs_open_paper_and_refuses_the_loop_thread(
    clock: ManualClock, core_settings: DatabaseSettings, data_dir: Path
) -> None:
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        with pytest.raises(WriterClosedError, match=r"^EXECUTION_STORE_NOT_OPEN$"):
            runtime.open_paper_repository()
        runtime.open_writer(core_settings, wait_for_dead_holder=True)
        with pytest.raises(WriterClosedError, match=r"^PAPER_STORE_NOT_OPEN$"):
            runtime.open_paper_repository()
        runtime.open_paper(
            paper_database_settings(  # guard-ok: SQLite busy setting
                data_dir, busy_timeout_ms=500
            )
        )

        async def on_loop() -> None:
            runtime.open_paper_repository()

        with pytest.raises(WriterClosedError, match=r"^STORE_STARTUP_CALL_ON_EVENT_LOOP_REFUSED$"):
            asyncio.run(on_loop())
        # None of these refusals consumed the one construction.
        assert type(runtime.open_paper_repository()) is PaperRepository
    finally:
        runtime.close()


def test_financial_policy_and_source_reach_the_original_financial_repository(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "rig") as rig:
            # A startup worker thread, never the loop thread.
            repo = await asyncio.to_thread(
                partial(
                    runtime.open_paper_repository,
                    financial_policy=rig.policy,
                    financial_source=rig.source,
                )
            )
            assert repo.owner is _paper_owner(runtime)
            assert repo.financial is not None
            assert repo.financial.owner is repo.owner
            assert repo.financial.policy == rig.policy
            assert repo.financial.source is rig.source

    asyncio.run(scenario())


def test_original_constructor_refusal_propagates_and_consumes_the_claim(
    runtime: ExecutionStoreRuntime, tmp_path: Path
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path / "rig") as rig:
            with pytest.raises(
                RepositoryError, match=r"^PAPER_FINANCIAL_POLICY_AND_SOURCE_REQUIRED_TOGETHER$"
            ):
                await asyncio.to_thread(
                    partial(runtime.open_paper_repository, financial_policy=rig.policy)
                )
            with pytest.raises(ValueError, match=r"^PAPER_REPOSITORY_ALREADY_CONSTRUCTED$"):
                await asyncio.to_thread(runtime.open_paper_repository)

    asyncio.run(scenario())
