"""Actual delayed PRIMARY fills, retained SYSTEM delivery and terminal FULL rollback."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_market_refresh as market_cases
from trader.store.repos.paper import _native_event_cursor_pending
from trader.store.repos.paper_protection import PROTECTION_CONSUMPTION_KIND
from trader.sys.service import paper_financial_source, paper_protection_source
from trader_domain.exec_machine import EffectKind, OrderState

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.service.test_native_paper_system_journal import _ActualSettingChain
    from trader.store.connection import Row

initial_inputs = market_cases.initial_inputs
__all__ = ["initial_inputs"]


def _mount(actual: _ActualSettingChain) -> None:
    case = actual.original.active.case
    # The actual fixture mounts once, after the acknowledged PRIMARY order exists.
    case.runtime.require_native_protection()


async def _cursor(actual: _ActualSettingChain) -> tuple[int, int] | None:
    case = actual.original.active.case
    scope = actual.original.plans._owned().venue.scope
    return await case.paper.owner.run(lambda writer: _native_event_cursor_pending(writer, scope))


async def _received_rows(actual: _ActualSettingChain) -> list[Row]:
    case = actual.original.active.case
    return await case.paper.owner.run(
        lambda writer: writer.query(
            "SELECT seq,audit_seq,payload_json FROM event_outbox WHERE kind=? ORDER BY seq",
            (PROTECTION_CONSUMPTION_KIND,),
        )
    )


def test_delayed_primary_fill_is_observed_and_protected_before_market_ack(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            case = actual.original.active.case
            _mount(actual)
            saved = await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            assert saved.transition.operation == "MARKET"
            assert saved.transition.fills
            record = next(key for key, _body in case.owner.machine_snapshot().orders)
            order = actual.records.order(record)
            assert order is not None
            assert order.state is OrderState.FILLED
            assert order.cumulative_quantity > 0
            debts = await actual.records.pending_primary_effects(
                deadline_ns=market_cases._deadline(actual)
            )
            assert all(
                effect.kind is not EffectKind.PROTECT_FILL
                for debt in debts
                for effect in debt.effects
            )
            cursor = await _cursor(actual)
            assert cursor is not None
            assert cursor[0] >= saved.sequence
            protection = case.runtime.require_native_protection()
            assert protection._owner.desk._covers
            assert not protection._owner.pending
            # The next window receives the actual SYSTEM AlgoEvent produced by that protection.
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            assert await _received_rows(actual)
            assert not paper_protection_source.has_pending(case.financial)
            history = await case.paper.native_flat_history()
            assert history.financial is not None
            assert len(history.financial.fill_ids) == len(set(history.financial.fill_ids))

    asyncio.run(run())


def test_terminal_delivery_full_rollback_keeps_cursor_and_operation_debt(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            case = actual.original.active.case
            _mount(actual)
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            before = await _cursor(actual)
            assert not await _received_rows(actual)
            # This is a real SQLite transaction failure at the new consumption append.
            await case.paper.owner.run(
                lambda writer: writer.execute(
                    "CREATE TEMP TRIGGER terminal_delivery_rollback "
                    "BEFORE INSERT ON event_outbox "
                    "WHEN NEW.kind='PAPER_PROTECTION_DELIVERY_V1' BEGIN "
                    "SELECT RAISE(ABORT,'terminal delivery rollback'); END"
                )
            )
            try:
                with pytest.raises(Exception, match="terminal delivery rollback"):
                    await case.financial.refresh_market(
                        case.runtime, deadline_ns=market_cases._deadline(actual)
                    )
                assert await _cursor(actual) == before
                assert not await _received_rows(actual)
                _origin, binding = paper_financial_source._economic_bound(case.financial)
                assert binding.economic is not None
                assert binding.economic.issued
                assert binding.economic.failures
            finally:
                await case.paper.owner.run(
                    lambda writer: writer.execute("DROP TRIGGER terminal_delivery_rollback")
                )

    async def refused() -> None:
        with pytest.raises(
            paper_financial_source.NativePaperFinancialUnavailableError,
            match="UNRETIRED_OPERATION_DEBT",
        ):
            await run()

    asyncio.run(refused())


def test_cancelled_market_observer_keeps_loan_until_real_child_finally(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        entered, release = asyncio.Event(), asyncio.Event()
        original = paper_protection_source._market_origin
        loans: list[object] = []

        async def held_origin(
            binding: paper_protection_source._ProtectionBinding, captured: object
        ) -> object:
            loans.append(captured)
            entered.set()
            await release.wait()
            return await original(binding, captured)

        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            case = actual.original.active.case
            _mount(actual)
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            before = await _cursor(actual)
            with monkeypatch.context() as held:
                held.setattr(paper_protection_source, "_market_origin", held_origin)
                observer = asyncio.create_task(
                    case.financial.refresh_market(
                        case.runtime, deadline_ns=market_cases._deadline(actual)
                    )
                )
                try:
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await entered.wait()
                    (loan,) = loans
                    assert case.financial.protection_delivery_lent(loan)
                    observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                    assert case.financial.protection_delivery_lent(loan)
                    assert await _cursor(actual) == before
                finally:
                    release.set()
                    _origin, binding = paper_financial_source._economic_bound(case.financial)
                    assert binding.economic is not None
                    await asyncio.gather(
                        *tuple(binding.economic.market_pending), return_exceptions=True
                    )
                    await asyncio.gather(observer, return_exceptions=True)
            assert not case.financial.protection_delivery_lent(loans[0])
            assert await _cursor(actual) == before
            assert not await _received_rows(actual)

    async def refused() -> None:
        with pytest.raises(
            paper_financial_source.NativePaperFinancialUnavailableError,
            match="UNRETIRED_OPERATION_DEBT",
        ):
            await run()

    asyncio.run(refused())
