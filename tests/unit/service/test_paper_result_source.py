"""Production PAPER startup exposes its original durable result source until close."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.support import run_async
from tests.unit.service.test_default_paper_execution import _owner_case
from trader.sys.service.retained_job import RetainedJob
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.paper_results import PaperResultBatch


def test_production_start_reads_original_results_and_revokes_source_at_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _owner_case(tmp_path, monkeypatch) as (service, _execution):
            runtime = service.runtime
            assert runtime is not None
            paper = runtime.require_result_source()
            clock = paper.owner.clock
            deadline_ns = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

            def check() -> None:
                runtime.require_current_metadata()
                if clock.monotonic_ns() >= deadline_ns:
                    raise TimeoutError("PAPER_RESULT_SOURCE_TEST_READ_DEADLINE")

            def baseline(writer: WriterConnection) -> tuple[PaperSaved, ...]:
                with writer.read_budget(check):
                    writer.check_read_budget()
                    saved = paper.result_baseline()
                    writer.check_read_budget()
                    return saved

            def read() -> tuple[PaperSaved, tuple[PaperResultBatch, ...]]:
                check()
                original = paper.owner.call(baseline)
                assert original
                cut = original[0]
                check()
                results = paper.result_batches(
                    cut.transition.scope,
                    after=cut.sequence - 1,
                    limit=1,
                    deadline_ns=deadline_ns,
                )
                check()
                return cut, results

            job: RetainedJob[tuple[PaperSaved, tuple[PaperResultBatch, ...]]] = RetainedJob(
                clock, wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )
            try:
                job.start(read, deadline_ns=deadline_ns)
                observed = await job.collect(deadline_ns=deadline_ns)
                assert observed is not None
                cut, batches = observed
                (batch,) = batches
                assert batch.saved == cut
            finally:
                # The original reap quiesces the callback and joins its owned
                # pool before the service/Store contexts can dispose resources.
                await job.reap()
            assert job.physical_reaped
        with pytest.raises(RuntimeError, match="PAPER_RUNTIME_LIFETIME_CHANGED"):
            runtime.require_result_source()

    run_async(scenario())
