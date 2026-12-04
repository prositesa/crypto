"""Archived DATA comes from the actual native stop/checkpoint FULL, never a fake close."""

from __future__ import annotations

import asyncio
import threading
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution import test_trade_completed_publication as completed
from tests.unit.service import native_paper_market_peer as market_peer
from tests.unit.service import test_native_paper_market_refresh as market_cases
from trader.store.connection import WriterConnection
from trader.store.repos.paper_closed import (
    NativePaperClosedRepository,
    OriginalPaperClosedSource,
    PaperClosedSourceLimitError,
    PaperClosedSourceLimits,
    PaperClosedSourceUnavailable,
)
from trader_domain.exec_machine import TradeEffectKind, TradeState

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.service.test_native_paper_system_journal import _ActualSettingChain
    from trader.store.connection import Params, Row
    from trader.store.repos.paper import PaperRepository
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.venue_models import VenueScope

initial_inputs = market_cases.initial_inputs
crossing_peer = market_peer.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]


def _allocation() -> PaperClosedSourceLimits:
    # Explicit test engineering allocation, not a product default or an expected-value oracle.
    return PaperClosedSourceLimits(
        max_rows=50_000,
        max_audit_rows=10_000,
        max_audit_bytes=67_108_864,
        max_source_bytes=268_435_456,
        max_document_bytes=16_777_216,
    )


@asynccontextmanager
async def _closed(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    peer: market_peer._CrossingPeer,
) -> AsyncIterator[tuple[_ActualSettingChain, PaperSaved, str]]:
    fulls = completed._Fulls()
    fulls.observe(monkeypatch)
    async with market_cases._actual_primary(
        initial_inputs, monkeypatch, observe_cost=False
    ) as actual:
        trade_id = await completed._open_protected(actual, peer)
        await completed._cross_stop(actual, peer, monkeypatch, trade_id)
        await completed._close(actual, trade_id)
        await completed._assert_original_completion(actual, fulls)
        rows, _checkpoints = await completed._rows(actual)
        event_id = rows[0][1]
        assert type(event_id) is str
        yield actual, fulls.rows[-1][2], event_id


async def _journal_shape(paper: PaperRepository) -> tuple[tuple[Row, ...], tuple[Row, ...]]:
    return await paper.owner.run(
        lambda writer: (
            tuple(writer.query("SELECT COUNT(*),MAX(seq) FROM audit_log")),
            tuple(writer.query("SELECT COUNT(*),MAX(seq) FROM event_outbox")),
        )
    )


def _observe_owner_queries(
    paper: PaperRepository, monkeypatch: pytest.MonkeyPatch
) -> tuple[list[object | None], list[str]]:
    leases: list[object | None] = []
    unleased_sql: list[str] = []
    original_query = WriterConnection.query

    def query(writer: WriterConnection, sql: str, params: Params = ()) -> list[Row]:
        if paper.owner.audit_connection_is_owned(writer):
            token = writer._active_read_budget()
            leases.append(token)
            if token is None:
                unleased_sql.append(sql)
        return original_query(writer, sql, params)

    monkeypatch.setattr(WriterConnection, "query", query)
    return leases, unleased_sql


def test_actual_closed_read_keeps_specific_saved_native_cash_rows_and_quality(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    async def scenario() -> None:
        async with _closed(initial_inputs, monkeypatch, crossing_peer) as (
            actual,
            original_saved,
            event_id,
        ):
            case = actual.original.active.case
            # A real later MARKET FULL must not replace the completion's historical Saved.
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            before = await _journal_shape(case.paper)
            reader = NativePaperClosedRepository(case.paper, limits=_allocation())
            with monkeypatch.context() as observe:
                leases, unleased_sql = _observe_owner_queries(case.paper, observe)
                source = await reader.read(event_id, deadline_ns=market_cases._deadline(actual))
            assert leases
            assert all(token is not None for token in leases), tuple(unleased_sql[:8])
            assert isinstance(source, OriginalPaperClosedSource)
            assert source.saved == original_saved
            assert source.completion_event.event_id == event_id
            assert (
                source.completion_event.payload["closed_utc_ns"] == original_saved.transition.utc_ns
            )
            assert source.checkpoint.event_id == source.checkpoint_event.event_id
            assert (
                source.completion_event.payload["checkpoint_event_id"] == source.checkpoint.event_id
            )
            assert source.origin.saved.sequence < source.saved.sequence
            assert source.origin.plan_json == source.completion_event.payload["opening_plan_json"]
            assert source.origin.dispatch.key == source.context.dispatch_key
            assert source.trade == source.completion[2]
            assert source.trade.state is TradeState.CLOSED
            assert TradeEffectKind.TRADE_COMPLETED in source.completion[3]
            assert {row.role for row in source.fills} == {"OPENING", "REDUCING"}
            for row in source.fills:
                assert row.native == source.engine.fills[row.source_fill_index - 1]
                assert row.projected.fill.order_id == row.native.order_id
                assert row.projected.fill.quantity == row.native.quantity
                assert row.projected.fill.price == row.native.price
                assert row.projected.fill.realized_pnl == row.native.realized_pnl
                assert row.projected.fill.commission == row.native.commission
                assert row.projected.fill.commission_asset == source.engine.profile.commission_asset
                assert row.projected.utc_ns == row.native.utc_ns
            assert source.native_income == source.engine.income
            assert source.checkpoint.fill_projection is not None
            assert (
                tuple(
                    (row.projected.fill.order_id, row.projected.fill.trade_id)
                    for row in source.fills
                )
                == source.checkpoint.fill_projection.native_fill_ids
            )
            # Original result factory is the independent quality/coverage source.
            deadline = market_cases._deadline(actual)
            (original_result,) = await case.paper.owner.run(
                lambda _writer: case.paper.result_batches(
                    original_saved.transition.scope,
                    after=original_saved.sequence - 1,
                    limit=1,
                    deadline_ns=deadline,
                )
            )
            assert source.result == original_result
            assert "PER_TRADE_FUNDING_OWNERSHIP" in source.unbound_facts
            assert "ORIGINAL_TRADE_INTENT" in source.unbound_facts
            assert "SEALED_ENTRY_RISK_CHECK" in source.unbound_facts
            assert "MODE_ASSIGNMENT" in source.unbound_facts
            assert "TWIN_CUSTODY" in source.unbound_facts
            assert await _journal_shape(case.paper) == before

    asyncio.run(scenario())


def test_actual_source_preflight_precedes_decode_and_expired_read_has_no_owner_job(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    async def scenario() -> None:
        async with _closed(initial_inputs, monkeypatch, crossing_peer) as (
            actual,
            _saved,
            event_id,
        ):
            paper = actual.original.active.case.paper
            before = await _journal_shape(paper)
            syncs = 0
            original_sync = paper._sync

            def observe_sync(writer: WriterConnection, scopes: tuple[VenueScope, ...]) -> None:
                nonlocal syncs
                syncs += 1
                original_sync(writer, scopes)

            with monkeypatch.context() as observe:
                observe.setattr(paper, "_sync", observe_sync)
                limited = NativePaperClosedRepository(
                    paper, limits=replace(_allocation(), max_rows=1)
                )
                with pytest.raises(PaperClosedSourceLimitError, match="TOTAL_LIMIT"):
                    await limited.read(event_id, deadline_ns=market_cases._deadline(actual))
                assert syncs == 0
                with pytest.raises(TimeoutError, match="DEADLINE_EXPIRED"):
                    await limited.read(event_id, deadline_ns=paper.owner.clock.monotonic_ns())
                assert syncs == 0
            reader = NativePaperClosedRepository(
                paper, limits=replace(_allocation(), max_rows=9_223_372_036_854_775_808)
            )
            source = await reader.read(event_id, deadline_ns=market_cases._deadline(actual))
            assert isinstance(source, OriginalPaperClosedSource)
            unavailable = await reader.read(
                source.checkpoint_event.event_id, deadline_ns=market_cases._deadline(actual)
            )
            assert isinstance(unavailable, PaperClosedSourceUnavailable)
            assert unavailable.completion_event == source.checkpoint_event
            assert unavailable.reason == "NATIVE_COMPLETION_SOURCE_UNAVAILABLE"
            assert await _journal_shape(paper) == before

    asyncio.run(scenario())


def test_cancelled_actual_read_settles_the_original_owner_before_returning(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
) -> None:
    async def scenario() -> None:
        async with _closed(initial_inputs, monkeypatch, crossing_peer) as (
            actual,
            _saved,
            event_id,
        ):
            paper = actual.original.active.case.paper
            reader = NativePaperClosedRepository(paper, limits=_allocation())
            before = await _journal_shape(paper)
            entered, release = threading.Event(), threading.Event()
            finished = threading.Event()
            original_preflight = reader._preflight

            def hold_original_read(writer: WriterConnection) -> None:
                entered.set()
                assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
                try:
                    original_preflight(writer)
                finally:
                    finished.set()

            with monkeypatch.context() as observe:
                observe.setattr(reader, "_preflight", hold_original_read)
                pending = asyncio.create_task(
                    reader.read(event_id, deadline_ns=market_cases._deadline(actual))
                )
                try:
                    assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1_000)
                    pending.cancel()
                    await asyncio.sleep(0)
                    assert not pending.done()
                finally:
                    release.set()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                assert finished.is_set()
            assert await _journal_shape(paper) == before
            source = await reader.read(event_id, deadline_ns=market_cases._deadline(actual))
            assert isinstance(source, OriginalPaperClosedSource)

    asyncio.run(scenario())
