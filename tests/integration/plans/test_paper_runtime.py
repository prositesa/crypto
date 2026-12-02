"""P10/P5 adapter refusal and public-method routing; no native PAPER proof.

The service method is patched only to observe its boundary. No Source, Store,
financial owner, attestation, approval or native runtime is constructed here.
"""

import asyncio
from dataclasses import dataclass
from typing import Never

import pytest

from tests.unit.plans.test_plan_intent import NOW_NS, execution_record
from trader.sys.service.paper_service import NativePaperService
from trader.sys.service.plans_wiring import NativePaperPlanExecutor
from trader_domain.plan_records import ExecutionPlanRecord
from trader_domain.risk_intent import TradeIntent

MONOTONIC_NS = 10
DEADLINE_NS = 100


@dataclass
class Readings:
    """Explicit window DATA, never a measured clock or new deadline policy."""

    utc_ns: int = NOW_NS
    mono_ns: int = MONOTONIC_NS


class BindingData:
    """Unit-only Tx1PlanBinding operand, not P5's missing native binding."""

    def __init__(self, readings: Readings) -> None:
        self.readings = readings
        self.calls: list[ExecutionPlanRecord] = []
        self.changes: dict[str, object] = {}
        self.expire_during_bind = False
        self.change_identity = False

    def bind(self, record: ExecutionPlanRecord) -> TradeIntent:
        self.calls.append(record)
        assert record.intent is not None
        if self.expire_during_bind:
            self.readings.utc_ns = record.not_after_utc_ns
        if self.change_identity:
            document = record.intent.model_dump(mode="json")
            document["trigger_ref"] = "another_original_occurrence"
            return TradeIntent.model_validate(document)
        if self.changes:
            document = record.intent.model_dump(mode="json")
            document.update(self.changes)
            return TradeIntent.model_validate(document)
        return record.intent


class ServiceBoundaryReachedError(RuntimeError):
    """The public submit method was reached, with no financial result invented."""


def adapter_case(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[NativePaperPlanExecutor, BindingData, Readings, list[tuple[TradeIntent, int]]]:
    """A patched method receiver only; its native constructor is intentionally absent."""
    calls: list[tuple[TradeIntent, int]] = []

    async def observed_submit(
        _service: NativePaperService, intent: TradeIntent, *, deadline_ns: int
    ) -> Never:
        calls.append((intent, deadline_ns))
        raise ServiceBoundaryReachedError("UNIT_PUBLIC_SUBMIT_BOUNDARY")

    monkeypatch.setattr(NativePaperService, "submit", observed_submit)
    # The receiver supplies no owner fields and cannot perform the native method.
    # The class patch above is the entire labelled unit boundary under observation.
    service = NativePaperService.__new__(NativePaperService)
    readings = Readings()
    binding = BindingData(readings)
    executor = NativePaperPlanExecutor(
        service,
        tx1=binding,
        current_utc_ns=lambda: readings.utc_ns,
        monotonic_ns=lambda: readings.mono_ns,
    )
    return executor, binding, readings, calls


def test_missing_owned_tx1_binding_refuses_before_the_public_service_submit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        executor, _binding, readings, calls = adapter_case(monkeypatch)
        # Build the actual missing-binding adapter rather than a Boolean readiness substitute.
        service = NativePaperService.__new__(NativePaperService)
        missing = NativePaperPlanExecutor(
            service,
            tx1=None,
            current_utc_ns=lambda: readings.utc_ns,
            monotonic_ns=lambda: readings.mono_ns,
        )
        record = execution_record()
        result = await missing.submit(record, deadline_ns=DEADLINE_NS)
        assert result.code == "TX1_PLAN_BINDING_UNAVAILABLE"
        assert result.submitted is False
        assert record.intent is not None
        assert result.intent_id == record.intent.intent_id
        assert calls == []
        assert executor is not missing

    asyncio.run(scenario())


@pytest.mark.parametrize("expired", ["plan", "monotonic"])
def test_original_plan_or_dispatch_deadline_refuses_before_binding_or_submit(
    monkeypatch: pytest.MonkeyPatch,
    expired: str,
) -> None:
    async def scenario() -> None:
        executor, binding, readings, calls = adapter_case(monkeypatch)
        record = execution_record()
        if expired == "plan":
            readings.utc_ns = record.not_after_utc_ns
        else:
            readings.mono_ns = DEADLINE_NS
        result = await executor.submit(record, deadline_ns=DEADLINE_NS)
        assert result.code == "PLAN_EXPIRED"
        assert result.submitted is False
        assert binding.calls == []
        assert calls == []

    asyncio.run(scenario())


def test_binding_wait_cannot_renew_the_original_plan_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        executor, binding, _readings, calls = adapter_case(monkeypatch)
        binding.expire_during_bind = True
        record = execution_record()
        result = await executor.submit(record, deadline_ns=DEADLINE_NS)
        assert result.code == "PLAN_EXPIRED"
        assert result.submitted is False
        assert binding.calls == [record]
        assert calls == []

    asyncio.run(scenario())


def test_changed_binding_identity_never_reaches_service_submit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        executor, binding, _readings, calls = adapter_case(monkeypatch)
        binding.change_identity = True
        with pytest.raises(ValueError, match="original intent/authority identity"):
            await executor.submit(execution_record(), deadline_ns=DEADLINE_NS)
        assert calls == []

    asyncio.run(scenario())


def test_bound_original_reaches_public_submit_once_with_unchanged_intent_and_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        executor, binding, _readings, calls = adapter_case(monkeypatch)
        record = execution_record()
        with pytest.raises(ServiceBoundaryReachedError, match="UNIT_PUBLIC_SUBMIT_BOUNDARY"):
            await executor.submit(record, deadline_ns=DEADLINE_NS)
        assert record.intent is not None
        assert calls == [(record.intent, DEADLINE_NS)]
        assert binding.calls == [record]
        # The marker is deliberately not an ExecutionReport or native financial success.

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("not_after_utc_ns", (1_792_000_000_000 + 240_001) * 1_000_000),
        ("authority_size_factor", "0.75"),
        ("fire_ref_price", "2001"),
        ("adapt_set_id", "genesis"),
        ("lineage_id", "another_lineage"),
        ("entry_price", "2001"),
    ],
)
def test_tx1_binding_cannot_change_immutable_financial_or_op2_facts(
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: object,
) -> None:
    async def scenario() -> None:
        record = execution_record()
        executor, binding, _readings, calls = adapter_case(monkeypatch)
        binding.changes[field] = value
        with pytest.raises(ValueError, match=r"preserve.*facts"):
            await executor.submit(record, deadline_ns=DEADLINE_NS)
        assert calls == []

    asyncio.run(scenario())
