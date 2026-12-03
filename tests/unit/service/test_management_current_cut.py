"""Original native PAPER DATA getter and factory hooks; no native phase credit.

The existing fixture drives actual Risk/Exec/Paper Writer/FULL/protection with
its declared provider/Guard DATA. Original recovery oracles remain unchanged.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.unit.service import test_management_entry_store as stored_cases
from tests.unit.service import test_management_first_fill_recovery as recovery_cases
from tests.unit.service import test_native_paper_market_delivery as delivery
from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service import test_native_paper_primary_effect_receiver as diagnostics
from trader.store.audit_db import AuditLog
from trader.store.repos.paper import PaperRepository
from trader.sys.service import paper_execution
from trader.sys.service.management_entry import recover_management_entry
from trader.sys.service.paper_financial_source import NativePaperFinancialSource

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.positions.manager import ManagementRecord
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_protection import PaperManagementCurrentCut
    from trader.sys.service.management_runtime import NativeManagementRuntime

initial_inputs = stored_cases.initial_inputs
crossing_peer = stored_cases.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]


def test_actual_current_cut_uses_one_store_call_and_preserves_first_origin(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
) -> None:
    inputs = diagnostics._functional_volatile_inputs(initial_inputs, "protection")

    async def scenario() -> None:
        async with market_cases._actual_primary(inputs, monkeypatch, observe_cost=False) as actual:
            case = actual.original.active.case
            await delivery._cross_for_next_market(actual, crossing_peer)
            delivery._mount(actual)
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            origin, checkpoint_id, raw, _prior = await stored_cases._read_original(actual)
            paper = case.paper
            method = PaperRepository._read_native_management_entry_for_trade
            calls: list[WriterConnection] = []

            def capture(
                self: PaperRepository,
                writer: WriterConnection,
                trade_ref: str,
                *,
                deadline_ns: int,
                current_cut: bool = False,
            ) -> object:
                assert self is paper
                assert current_cut
                calls.append(writer)
                before = AuditLog(writer, paper.owner.clock).head()
                result = method(self, writer, trade_ref, deadline_ns=deadline_ns, current_cut=True)
                assert result is not None
                assert result.saved == paper._financial_saved
                assert result.saved.transition.scope == result.trade.scope
                assert result.origin.saved.sequence <= result.saved.sequence
                fills = {
                    (item.fill.order_id, item.fill.trade_id)
                    for item in result.saved.transition.fills
                }
                assert set(result.trade.fill_ids).issubset(fills)
                assert all(row.client_id is not None for row in result.dispatches)
                assert any(
                    row.client_id == result.trade.entry_client_id for row in result.dispatches
                )
                assert AuditLog(writer, paper.owner.clock).head() == before
                return result

            monkeypatch.setattr(PaperRepository, "_read_native_management_entry_for_trade", capture)
            captured = await case.financial.management_current_cut(
                origin.trade_id, deadline_ns=market_cases._deadline(actual)
            )
            assert captured is not None
            assert len(calls) == 1
            assert captured.origin == origin
            assert captured.origin.saved.event_id == origin.saved.event_id
            assert captured.checkpoint_event_id == checkpoint_id
            assert captured.cover_json == raw
            assert captured.rule == "PROTECTION_CHECKPOINT_VERIFIED"
            assert captured.trade.trade_id == origin.trade_id
            assert captured.take_profit_bindings is None

    with diagnostics._functional_volatile_market(inputs, monkeypatch, "protection"):
        asyncio.run(scenario())


def test_actual_flat_recovery_consumes_current_cut_after_original_core_fate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: _CrossingPeer,
) -> None:
    method = NativePaperFinancialSource.management_current_cut
    recover = recover_management_entry
    events: list[tuple[str, str, bool]] = []

    async def recovered(
        runtime: NativeManagementRuntime, trade_ref: str, *, deadline_ns: int
    ) -> ManagementRecord:
        result = await recover(runtime, trade_ref, deadline_ns=deadline_ns)
        events.append(("recovered", trade_ref, result.closed))
        return result

    async def captured(
        self: NativePaperFinancialSource, trade_ref: str, *, deadline_ns: int
    ) -> PaperManagementCurrentCut | None:
        result = await method(self, trade_ref, deadline_ns=deadline_ns)
        if result is not None:
            events.append(("cut", trade_ref, result.trade.open_quantity == 0))
        return result

    monkeypatch.setattr(paper_execution, "recover_management_entry", recovered)
    monkeypatch.setattr(NativePaperFinancialSource, "management_current_cut", captured)
    recovery_cases.test_actual_filled_close_recovers_pending_core_without_current_open_cover(
        tmp_path, monkeypatch, crossing_peer
    )
    flat = [index for index, value in enumerate(events) if value[0] == "cut" and value[2]]
    assert flat
    for index in flat:
        assert ("recovered", events[index][1], True) in events[:index]
