"""Real post-submit owner-read refusal keeps the original request/cleanup.

The existing identity measurement port fails negatively after the real FINAL
submit returns its unfinished future. No yield occurs between submit and the
new scope read; this control does not fabricate a completed winning future.
Earlier provider/terminal inputs are the original declared UNIT DATA fixtures,
not authenticated execution or physical-retirement evidence.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.brain.test_original_window_producer import BracketClock
from tests.unit.brain.test_pre_final_clock import _drive_before_final
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Reuse actual opt-in STATUS owner files.
from trader.agent.brain.runtime import RuntimeRefusedError
from trader_domain.brain_catalog import Role
from trader_domain.brain_records import (
    AiCallRecordV3,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CheckStatus,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    import pytest

    from trader.agent.brain.budget import BudgetView
    from trader.agent.brain.runtime import BrainJob, CallReceipt
    from trader.sys.service.brain_account_context import ContextIdentity
    from trader_domain.brain_catalog import ProviderId


def _identity_read_failure(
    original: Callable[[status_data._IdentityData], ContextIdentity],
    submitted: list[tuple[str, asyncio.Future[CallReceipt]]],
    failures: list[str],
) -> Callable[[status_data._IdentityData], ContextIdentity]:
    def measure(reader: status_data._IdentityData) -> ContextIdentity:
        if submitted:
            request_id, future = submitted[0]
            if not failures:
                # Actual synchronous post-submit read: no pump/answer yield.
                assert not future.done()
            failures.append(request_id)
            raise OSError("declared negative post-submit identity read")
        return original(reader)

    return measure


def test_actual_postsubmit_identity_read_refusal_joins_original_request_and_keeps_results(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with production_world(
            tmp_path,
            owned_status_files,
            clock=BracketClock(old.AT_NS),
            native_invocations=True,
        ) as (given, cycle, pack, boundary):
            submitted: list[tuple[str, asyncio.Future[CallReceipt]]] = []
            measured_failures: list[str] = []
            joined_cancels: list[str] = []
            prefix_hashes: list[str] = []
            completed_hashes: list[str] = []
            budget_before: dict[ProviderId, BudgetView] = {}
            original_submit = given.runtime.submit
            original_cancel = given.runtime.cancel
            original_measure = status_data._IdentityData.measure

            def submit_original(job: BrainJob) -> asyncio.Future[CallReceipt]:
                future = original_submit(job)
                if job.request.role is Role.FINAL:
                    assert not submitted, "no second FINAL submit or recall"
                    assert not future.done()
                    submitted.append((job.request.request_id, future))
                    entries = given.journal.replay()
                    prefix_hashes.extend(entry.record_hash for entry in entries)
                    completed_hashes.extend(
                        entry.record_hash
                        for entry in entries
                        if isinstance(entry.record, AiCallRecordV3)
                        and entry.record.check is CheckStatus.PARSED
                    )
                    budget_before.update(
                        (provider, given.runtime.budget.view(provider))
                        for provider in given.runtime.settings.enabled
                    )
                return future

            async def cancel_original(request_id: str) -> None:
                await original_cancel(request_id)
                joined_cancels.append(request_id)

            with monkeypatch.context() as port:
                port.setattr(given.runtime, "submit", submit_original)
                port.setattr(given.runtime, "cancel", cancel_original)
                port.setattr(
                    status_data._IdentityData,
                    "measure",
                    _identity_read_failure(original_measure, submitted, measured_failures),
                )
                result, finals, moved, frames = await _drive_before_final(
                    given, cycle, owned_status_files, pack, boundary, "baseline"
                )

            assert moved is not None
            assert not finals
            ((request_id, future),) = submitted
            assert measured_failures
            assert set(measured_failures) == {request_id}
            assert joined_cancels == [request_id], "the original cancel task must finish"
            assert future.done(), "the actual submitted future cannot be abandoned"
            if not future.cancelled():
                assert isinstance(future.exception(), RuntimeRefusedError)
            assert result.handoff_reason == "ORIGINAL_CLOCK_DOMAIN_UNAVAILABLE"
            assert all(role != Role.FINAL.value for _call, _request, _kind, role in frames)

            entries = given.journal.replay()
            hashes = tuple(entry.record_hash for entry in entries)
            assert hashes[: len(prefix_hashes)] == tuple(prefix_hashes)
            assert completed_hashes
            assert set(completed_hashes) <= set(hashes)
            assert not any(
                isinstance(entry.record, (AiDispatchRecordV3, AiInvocationRecordV3))
                and entry.record.request_id == request_id
                for entry in entries
            ), "no native debit/INV or new terminal proof exists for this queued refusal"
            assert {
                provider: given.runtime.budget.view(provider)
                for provider in given.runtime.settings.enabled
            } == budget_before
            # A terminal/cancelled Future is not native retirement. This request
            # never acquired a debit/INV; existing completed results remain in
            # their original physical prefix, with no fabricated AI_CALL.

    asyncio.run(run())
