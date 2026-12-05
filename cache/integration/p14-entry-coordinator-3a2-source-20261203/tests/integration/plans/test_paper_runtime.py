"""Pending batch forwarding at the original PAPER method boundary.

Method spies here produce no financial result. Original FULL/CAS/recovery are
covered separately; this is not native PAPER acceptance.
"""

import asyncio
from dataclasses import dataclass
from typing import Never

import pytest

from tests.unit.plans.test_plan_intent import NOW_NS, execution_record
from trader.sys.service.paper_service import NativePaperService
from trader.sys.service.plans_wiring import NativePaperPlanExecutor
from trader_domain.plan_records import ExecutionPlanRecord, PendingPlanFire, PlanTransition
from trader_domain.risk_intent import TradeIntent

MONOTONIC_NS = 10
DEADLINE_NS = 100


@dataclass
class Readings:
    utc_ns: int = NOW_NS
    mono_ns: int = MONOTONIC_NS


class ServiceBoundaryReachedError(RuntimeError):
    pass


def pending_case() -> PendingPlanFire:
    original = execution_record()
    fields = {n: getattr(original, n) for n in type(original).model_fields}
    fields["revision"] = 1
    record = ExecutionPlanRecord(**fields)
    return PendingPlanFire(transitions=(PlanTransition(previous_revision=0, record=record),))


def adapter_case(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[
    NativePaperPlanExecutor, Readings, list[tuple[TradeIntent, int, PendingPlanFire | None]]
]:
    calls: list[tuple[TradeIntent, int, PendingPlanFire | None]] = []

    async def observed_submit(
        _service: NativePaperService,
        intent: TradeIntent,
        *,
        deadline_ns: int,
        pending_plan_fire: PendingPlanFire | None = None,
    ) -> Never:
        calls.append((intent, deadline_ns, pending_plan_fire))
        raise ServiceBoundaryReachedError("UNIT_PUBLIC_SUBMIT_BOUNDARY")

    monkeypatch.setattr(NativePaperService, "submit", observed_submit)
    service = NativePaperService.__new__(NativePaperService)
    readings = Readings()
    executor = NativePaperPlanExecutor(
        service, current_utc_ns=lambda: readings.utc_ns, monotonic_ns=lambda: readings.mono_ns
    )
    return executor, readings, calls


def test_actual_pending_batch_reaches_original_submit_once_without_binding_facade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        pending = pending_case()
        executor, _readings, calls = adapter_case(monkeypatch)
        with pytest.raises(ServiceBoundaryReachedError, match="UNIT_PUBLIC"):
            await executor.submit(pending, deadline_ns=DEADLINE_NS)
        assert calls == [(pending.intent, DEADLINE_NS, pending)]

    asyncio.run(scenario())


@pytest.mark.parametrize("expired", ["plan", "handoff"])
def test_expired_original_window_never_calls_native_submit(
    monkeypatch: pytest.MonkeyPatch,
    expired: str,
) -> None:
    async def scenario() -> None:
        pending = pending_case()
        executor, readings, calls = adapter_case(monkeypatch)
        if expired == "plan":
            readings.utc_ns = pending.primary.not_after_utc_ns
        else:
            readings.mono_ns = DEADLINE_NS
        result = await executor.submit(pending, deadline_ns=DEADLINE_NS)
        assert result.submitted is False
        assert result.code == "PLAN_EXPIRED"
        assert calls == []

    asyncio.run(scenario())


def test_pending_batch_uses_original_codec_without_an_admission_or_confirmation_flag() -> None:
    pending = pending_case()
    restored = PendingPlanFire.from_bytes(pending.canonical_bytes())
    assert restored == pending
    assert restored.intent is restored.primary.intent
    assert restored.transitions[0].previous_revision == 0
    assert restored.primary.revision == 1
