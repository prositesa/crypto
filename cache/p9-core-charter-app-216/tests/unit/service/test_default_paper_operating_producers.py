"""PAPER-local readiness is real local evidence and never supplies missing AI health."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_default_paper_execution as execution_cases
from trader.risk.inputs import CollectorUnavailable
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import ReconciliationStatus
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.risk_inputs import VenueOperatingFacts


def test_real_local_execution_facts_leave_unknown_ai_and_live_lock_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with execution_cases._owner_case(tmp_path, monkeypatch, declared=True) as (
            service,
            owner,
        ):
            await service.start_execution()
            preview = service.preview_inputs
            assert preview is not None
            seen: list[VenueOperatingFacts | None] = []
            original = preview.ports.operating

            def operating(venue: VenueId) -> VenueOperatingFacts | None:
                facts = original(venue)
                seen.append(facts)
                return facts

            monkeypatch.setattr(preview.ports, "operating", operating)
            intent = execution_cases._actual_new_intent(owner)
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            result = await service.evaluate(intent, deadline_ns=deadline)
            assert seen
            for facts in seen:
                assert facts is not None
                assert facts.network_down is False
                assert facts.exchange_degraded is False
                assert facts.exchange_inconsistent is False
                assert facts.reconciliation is ReconciliationStatus.CLEAN
                assert facts.withdrawal_permission_detected is False
                assert facts.live_lock_passed is None
            global_facts = preview.collector._operating.operating()
            assert global_facts is not None
            assert global_facts.ai_available is None
            assert global_facts.malformed_ai_response is None
            assert result.answer is not None
            assert result.answer.approval is None
            gates = result.answer.verdict.gates
            assert gates is not None
            assert RiskCode("NTC.AI_UNAVAILABLE") in gates.codes
            await service.close()
            with pytest.raises(CollectorUnavailable, match="PAPER_INPUTS_LIFETIME_ENDED"):
                original(VenueId.BINANCE)

    run_async(scenario())
