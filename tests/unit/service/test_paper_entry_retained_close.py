"""Actual native admission retirement and lossless body/cleanup error transport."""

import asyncio
import sys
from pathlib import Path

import pytest

from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service.test_paper_runtime import (
    _native_source_runtime,
    _physical_reaped,
    _retain_native_test_failure,
)
from trader.risk.memory_store import InvalidCommit
from trader.sys.service.paper_service import NativePaperService
from trader_domain.risk_intent import RiskBook


def test_actual_admission_reduces_after_runtime_withdrawal_without_admitting_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _native_source_runtime(tmp_path, monkeypatch) as service:
            runtime = service.runtime
            execution = service._execution
            assert runtime is not None
            assert execution is not None
            admission = execution._admission
            retained = admission._owner
            paper = runtime._opened_paper
            assert paper is not None
            before = await paper.owner.run(
                lambda writer: writer.query(
                    "SELECT COUNT(*) FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2'"
                )
            )
            await runtime.close()
            closed_before_service = admission._closed
            assert not closed_before_service
            with pytest.raises(RuntimeError, match="PAPER_RUNTIME_LIFETIME_CHANGED"):
                async with admission.admit(on_book(entry_case(), RiskBook.PAPER)[0]):
                    pytest.fail("withdrawn Runtime admitted new work")
            await service.close()
            closed_after_service = admission._closed
            assert closed_after_service
            assert admission._owner is retained
            assert _physical_reaped(runtime)
            retirement = service._retirement
            assert retirement is not None
            await service.close()
            assert service._retirement is retirement
            with pytest.raises(InvalidCommit, match="PAPER_ADMISSION_UNISSUED_OR_CLOSED_OWNER"):
                admission.close()
            after = await paper.owner.run(
                lambda writer: writer.query(
                    "SELECT COUNT(*) FROM event_outbox WHERE kind='PAPER_RISK_PUBLICATION_V2'"
                )
            )
            assert after == before

    asyncio.run(scenario())


def test_actual_admission_retirement_keeps_original_loop_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _native_source_runtime(tmp_path, monkeypatch) as service:
            execution = service._execution
            assert execution is not None
            admission = execution._admission
            retained = admission._owner

            async def foreign_loop() -> None:
                with pytest.raises(InvalidCommit, match="PAPER_ADMISSION_ORIGINAL_OWNER_CHANGED"):
                    admission.close()

            await asyncio.to_thread(asyncio.run, foreign_loop())
            assert admission._owner is retained
            closed_after_wrong_loop = admission._closed
            assert not closed_after_wrong_loop
            await service.close()
            closed_after_service = admission._closed
            assert closed_after_service
            assert admission._owner is retained

    asyncio.run(scenario())


def test_original_body_and_post_join_cleanup_errors_keep_exact_identity_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        primary = OSError("original native PAPER body failure")
        primary_cause = ValueError("original body cause")
        primary.__cause__ = primary_cause
        cleanup = LookupError("original post-join cleanup failure")
        cleanup_cause = RuntimeError("original cleanup cause")
        cleanup.__cause__ = cleanup_cause
        selected: list[NativePaperService] = []
        original_close = NativePaperService.close

        async def fail_after_original_join(current: NativePaperService) -> None:
            await original_close(current)
            if selected and current is selected[0]:
                raise cleanup

        monkeypatch.setattr(NativePaperService, "close", fail_after_original_join)

        async def body_with_original_cleanup() -> None:
            async with _native_source_runtime(tmp_path, monkeypatch) as service:
                selected.append(service)
                runtime = service.runtime
                assert runtime is not None
                try:
                    raise primary
                finally:
                    with _retain_native_test_failure(sys.exception()):
                        await service.close()

        with pytest.raises(BaseExceptionGroup) as caught:
            await body_with_original_cleanup()
        assert len(caught.value.exceptions) == 2
        assert caught.value.exceptions[0] is primary
        assert caught.value.exceptions[1] is cleanup
        assert primary.__cause__ is primary_cause
        assert cleanup.__cause__ is cleanup_cause
        assert primary.args == ("original native PAPER body failure",)
        assert cleanup.args == ("original post-join cleanup failure",)
        assert len(selected) == 1
        retired_service = selected[0]
        retired_runtime = retired_service._runtime
        assert retired_runtime is not None
        assert _physical_reaped(retired_runtime)
        assert retired_service._retirement is not None
        assert retired_service._retirement.done()
        assert retired_service._retirement.exception() is None

    asyncio.run(scenario())
