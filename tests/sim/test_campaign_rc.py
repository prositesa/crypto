"""E19 physical RC-FT20 slice: two concurrent retries of a durably terminal PRIMARY.

No kill point, outage/RV variant or complete RC-U02/U03/U07/U08 claim is made here.
The complete required campaign matrix remains open in the delivery packet.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.sim.campaign_support import (
    assert_flat_and_audited,
    assert_public_loopback_only,
    assert_same_primary,
    campaign_events,
    environment,
    external_book_gap,
    fresh_ioc_race,
    started,
    submit_ioc,
    wait_missing_book,
)
from tests.unit.service import test_default_paper_execution as execution_cases
from trader.execution.engine import ExecStatus
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_verdict import VerdictDecision

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_rc_ft20_concurrent_duplicate_keeps_one_physical_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with environment(tmp_path, monkeypatch) as actual:
            async with started(actual.initial, monkeypatch) as case:
                terminal = await submit_ioc(case)
                deadline = case.deadline()
                first, second = await asyncio.gather(
                    case.bootstrap.submit_paper(terminal.intent, deadline_ns=deadline),
                    case.bootstrap.submit_paper(terminal.intent, deadline_ns=deadline),
                )
                expected = (ExecStatus.DUPLICATE, RiskCode("RISK.DUPLICATE_INTENT"))
                assert (first.status, first.code) == expected
                assert (second.status, second.code) == expected
                await assert_same_primary(case, terminal)
            assert_public_loopback_only(actual.trace)

    asyncio.run(scenario())


def test_rc_ft20_twenty_fresh_concurrent_submits_create_one_physical_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PLAN E11 twenty-way race; RC-FT20/RC-U01 same ti_, not twenty new approvals."""

    async def scenario() -> None:
        async with environment(tmp_path, monkeypatch) as actual:
            async with started(actual.initial, monkeypatch, exchange=actual.exchange) as case:
                terminal = await fresh_ioc_race(case)
                await assert_same_primary(case, terminal)
            assert_public_loopback_only(actual.trace)

    asyncio.run(scenario())


def test_rc_ft28_external_depth_gap_refuses_entry_without_any_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RC-FT28 book-gap/5XX clause only; other original variants remain OPEN."""

    async def scenario() -> None:
        async with environment(tmp_path, monkeypatch) as actual:
            async with started(actual.initial, monkeypatch, exchange=actual.exchange) as case:
                assert case.execution._hub.view.verdict("BTCUSDT").gate_open
                assert case.execution._hub.view.book("BTCUSDT", None) is not None
                before = case.runtime.require_started_repository().machine_snapshot()
                events = campaign_events(case)
                deadline = case.deadline()
                try:
                    with external_book_gap(actual) as requests:
                        await wait_missing_book(case, events, deadline)
                        intent = execution_cases._actual_new_intent(
                            case.execution, risk_fraction="0.0003"
                        )
                        evaluated = await case.bootstrap.evaluate_paper(
                            intent, deadline_ns=deadline
                        )
                        assert evaluated.answer is not None
                        assert evaluated.answer.approval is None
                        assert evaluated.answer.verdict.decision is VerdictDecision.REJECTED
                        assert (
                            RiskCode("NTC.MISSING_ORDER_BOOK")
                            in evaluated.answer.verdict.reason_codes
                        )
                        report = await case.bootstrap.submit_paper(intent, deadline_ns=deadline)
                        assert report.status is ExecStatus.REFUSED
                        assert report.code is RiskCode("NTC.MISSING_ORDER_BOOK")
                        assert requests
                        current = case.runtime.require_started_repository().machine_snapshot()
                        assert current.dispatches == before.dispatches == ()
                        assert current.orders == before.orders == ()
                        assert current.dispatch_states == before.dispatch_states == ()
                        await assert_flat_and_audited(case)
                finally:
                    events.close()
            assert_public_loopback_only(actual.trace)

    asyncio.run(scenario())
