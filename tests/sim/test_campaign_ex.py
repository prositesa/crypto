"""E19 IOC/reopen baseline: preserve the terminal order before another submit.

This is a prerequisite vertical slice, not closure of an EX fault row. The current
shared recovery join is a known product blocker; this case has no skip or xfail.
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
    reopened,
    started,
    submit_ioc,
    submit_resting_entry,
    wait_entry_canceled,
    wait_missing_book,
)
from trader.execution.engine import ExecStatus
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.guard_wire import WriteRequest, decode
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_ioc_same_files_recovery_preserves_terminal_and_never_resends_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with environment(tmp_path, monkeypatch) as actual:
            async with started(actual.initial, monkeypatch, exchange=actual.exchange) as case:
                terminal = await submit_ioc(case)
                await assert_same_primary(case, terminal)
            async with reopened(actual, monkeypatch) as restored:
                await assert_same_primary(restored, terminal)
                report = await restored.bootstrap.submit_paper(
                    terminal.intent, deadline_ns=restored.deadline()
                )
                assert report.status is ExecStatus.DUPLICATE
                assert report.code is RiskCode("RISK.DUPLICATE_INTENT")
                await assert_same_primary(restored, terminal)
            assert_public_loopback_only(actual.trace)

    asyncio.run(scenario())


def test_ex_t18_closed_market_gate_cancels_own_resting_entry_by_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """EX-T18 no-trade-condition variant, zero fills; never a fake Guard receipt."""

    async def scenario() -> None:
        async with environment(tmp_path, monkeypatch) as actual:
            async with started(actual.initial, monkeypatch, exchange=actual.exchange) as case:
                entry = await submit_resting_entry(case)
                events = campaign_events(case)
                deadline = case.deadline()
                try:
                    with external_book_gap(actual) as requests:
                        await wait_missing_book(case, events, deadline)
                        await wait_entry_canceled(case, entry, events, deadline)
                        # CANCELED is visible before the cancel's terminal QUERY/FULL. Since
                        # f756672d8e the facade lock is released before I/O, so the helper's lock
                        # join no longer waits for that turn (measured DIAG-P6-B13-MEASURE-4C67:
                        # the cancel's own PRIMARY debt was still open). Join its FIFO operation
                        # turn; this join performs no I/O.
                        async with case.execution._operation_turn():
                            pass
                        assert requests
                        assert case.execution._records.record(entry.key) == entry.record
                        machine = case.runtime.require_started_repository().machine_snapshot()
                        cancel_rows = [
                            DispatchRecord.from_body(loads_strict(raw.encode("ascii")))
                            for key, raw in machine.dispatches
                            if key.purpose is DispatchPurpose.CANCEL_ENTRY
                        ]
                        assert len(cancel_rows) == 1
                        cancel = cancel_rows[0]
                        assert cancel.safety_exit
                        assert cancel.scope == entry.record.scope
                        assert cancel.instrument == entry.record.instrument
                        wire = decode(WriteRequest, cancel.canonical_request)
                        assert wire.params["origClientOrderId"] == entry.order.client_id
                        assert [
                            key
                            for key, _raw in machine.dispatches
                            if key.purpose is DispatchPurpose.PRIMARY
                        ] == [entry.key]
                        await assert_flat_and_audited(case)
                finally:
                    events.close()
            assert_public_loopback_only(actual.trace)

    asyncio.run(scenario())
