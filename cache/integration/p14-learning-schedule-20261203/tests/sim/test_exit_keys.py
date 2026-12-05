"""E19 real default-wiring containment; this is not whole-phase exit acceptance."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.sim.campaign_support import (
    assert_flat_and_audited,
    assert_public_loopback_only,
    environment,
    started,
)
from tests.unit.service import test_default_paper_execution as execution_cases
from trader.sys.service.paper_execution import NativePaperExecutionUnavailable
from trader_domain.canonical_json import canonical_bytes
from trader_domain.risk_intent import RiskBook, TradeIntent

if TYPE_CHECKING:
    from pathlib import Path


def test_default_paper_campaign_refuses_live_before_dispatch_or_external_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with environment(tmp_path, monkeypatch) as actual:
            async with started(actual.initial, monkeypatch) as case:
                initial = case.runtime.require_started_repository().machine_snapshot()
                intent = execution_cases._actual_new_intent(case.execution)
                document = intent.model_dump(mode="json")
                document["book"] = RiskBook("LIVE")
                live = TradeIntent.model_validate_json(canonical_bytes(document), strict=True)
                with pytest.raises(
                    NativePaperExecutionUnavailable,
                    match="PAPER_EXECUTION_ORIGINAL_MANUAL_REQUEST_REQUIRED",
                ):
                    await case.bootstrap.submit_paper(live, deadline_ns=case.deadline())
                current = case.runtime.require_started_repository().machine_snapshot()
                assert current.dispatches == initial.dispatches == ()
                assert current.orders == initial.orders == ()
                assert current.dispatch_states == initial.dispatch_states == ()
                await assert_flat_and_audited(case)
            assert_public_loopback_only(actual.trace)

    asyncio.run(scenario())
