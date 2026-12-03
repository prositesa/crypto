"""Original same-cut PAPER risk DATA; no LIVE account or financial grant."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_native_paper_initial_state import initial_inputs, physical_census
from tests.unit.service.test_native_paper_read_data import _active_case
from trader.risk.native_paper import NativePaperSourceRead
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    import pytest

    from tests.unit.service.test_native_paper_initial_state import InitialInputs

__all__ = ["initial_inputs"]


def test_same_original_read_carries_paper_risk_states_without_changing_legacy_source(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            async with _active_case(initial_inputs, monkeypatch) as active:
                repository = active.case.owner
                snapshot = repository.read(RiskBook.PAPER)
                assert snapshot is not None
                before = await physical_census(active.case)
                captured = await repository.capture_source_read_async(
                    snapshot.stamp,
                    max_receipts=16,
                )
                assert captured.risk_states is not None
                assert captured.risk_states == snapshot.states
                assert captured.stamp == snapshot.stamp
                assert captured.risk_digest == captured.machine.risk_digest
                assert repository.source_read_current(captured)
                copied = replace(captured)
                assert copied.risk_states == captured.risk_states
                assert repository.source_read_current(copied)
                legacy = NativePaperSourceRead(
                    captured.source,
                    captured.stamp,
                    captured.risk_digest,
                    captured.machine,
                    captured.receipts,
                )
                assert legacy.risk_states is None
                assert legacy.source is captured.source
                assert legacy.receipts is captured.receipts
                current = repository.read(RiskBook.PAPER)
                assert current is not None
                assert current.stamp == snapshot.stamp
                assert current.states == snapshot.states
                assert await physical_census(active.case) == before

    asyncio.run(scenario())
