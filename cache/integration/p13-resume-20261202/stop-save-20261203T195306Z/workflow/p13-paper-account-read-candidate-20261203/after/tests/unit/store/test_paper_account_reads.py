"""Actual PAPER FULL/replay -> bounded public read; no Venue read side effects."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.paper import DEADLINE
from tests.unit.paper.test_financial_root import counts, financial_rig, open_position
from tests.unit.service.test_native_paper_trade_capture import (
    _held_original_writer,
    _observe_read_admission,
)
from trader.store.repos import paper as paper_module
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.paper_account import (
    PaperAccountCursorChangedError,
    PaperAccountReadLimitError,
    PaperAccountUnknownScopeError,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.paper_financial import encode_financial
from trader_domain.paper_money import paper_decimal_text
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from tests.unit.paper.test_financial_root import FinancialRig
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_account import PaperAccountPage
    from trader_domain.paper_account_read import PaperAccountReadCut
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.paper_results import PaperResultBatch, PaperUnreplayedGap


async def page(
    f: FinancialRig, *, limit: int = 1, after: int = 0,
    cut: PaperAccountReadCut | None = None, source: int = 1024 * MAX_FRAME_BYTES,
    frame: int = MAX_FRAME_BYTES, deadline: int = DEADLINE,
) -> PaperAccountPage:
    return await f.r.repo.account_page(
        f.r.settings.scope, after_sequence=after, limit=limit, cut=cut,
        max_source_bytes=source, max_frame_bytes=frame, deadline_ns=deadline,
    )


def test_uninitialized_original_scope_is_unknown_and_never_writes_genesis(tmp_path: Path) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path) as f:
            before = counts(f)
            result = await page(f)
            assert result.financial is None
            assert result.batches == ()
            assert not result.frame.initialized
            assert not result.frame.cut.coverage_complete
            assert result.frame.cut.scope_head is None
            assert result.frame.balances == result.frame.positions == ()
            assert result.frame.next_sequence == 0 and not result.frame.has_more
            assert counts(f) == before
            assert f.source.capture_count == 0
    asyncio.run(scenario())


def test_original_full_cash_positions_fill_refs_and_quality_are_selected_without_permits(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path) as f:
            await open_position(f)
            before = counts(f)
            original = f.r.repo.financial_cut()
            assert original is not None
            result = await page(f, limit=256)
            assert result.financial is not None
            assert encode_financial(result.financial) == encode_financial(original)
            assert result.frame.initialized
            assert result.frame.balances[0].asset == original.pools[0].asset
            assert result.frame.balances[0].wallet.value == paper_decimal_text(original.pools[0].wallet)
            assert result.frame.balances[0].commissions.value == paper_decimal_text(original.pools[0].commissions)
            assert result.frame.positions[0].signed_quantity.value == paper_decimal_text(
                original.states[0].engines[0].quantity
            )
            assert result.frame.fills
            assert [row.source.sequence for row in result.frame.results] == [
                row.saved.sequence for row in result.batches
            ]
            assert all(row.quality == "UNKNOWN" for row in result.frame.results)
            assert canonical_bytes(result.frame.payload()) == result.frame_bytes
            assert b'registered_authorities' not in result.frame_bytes
            assert b'reservation_ledger' not in result.frame_bytes
            assert b'dispatch_key' not in result.frame_bytes
            assert counts(f) == before
    asyncio.run(scenario())


def test_equal_cut_copy_survives_delivery_ack_but_actual_new_transition_changes_it(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path) as f:
            await open_position(f)
            first = await page(f)
            copied = replace(first.frame.cut)
            assert first.frame.has_more
            await f.r.repo.acknowledge(
                f.r.settings.scope, sequence=first.frame.next_sequence, expected_revision=None,
            )
            continuation = await page(f, after=first.frame.next_sequence, cut=copied)
            assert continuation.frame.cut.source_identity() == copied.source_identity()
            f.r.inputs.publish(new_book=True)
            await f.r.venue.refresh()
            with pytest.raises(PaperAccountCursorChangedError):
                await page(f, after=continuation.frame.next_sequence, cut=copied)
            current = await page(f)
            assert current.frame.cut.source_identity() != copied.source_identity()
    asyncio.run(scenario())


def test_bad_caller_reference_is_cursor_error_and_does_not_poison_original_source(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path) as f:
            await open_position(f)
            first = await page(f)
            bad = replace(first.frame.cut, financial_sha256="0" * 64)
            with pytest.raises(PaperAccountCursorChangedError):
                await page(f, cut=bad)
            recovered = await page(f, cut=first.frame.cut)
            assert recovered.frame.cut.source_identity() == first.frame.cut.source_identity()
            unknown = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.KRAKEN, segment=ContractVenue.KRAKEN_PF)
            with pytest.raises(PaperAccountUnknownScopeError):
                await f.r.repo.account_page(
                    unknown, limit=1, max_source_bytes=1024 * MAX_FRAME_BYTES,
                    max_frame_bytes=MAX_FRAME_BYTES, deadline_ns=DEADLINE,
                )
    asyncio.run(scenario())


def test_verified_large_unrelated_audit_history_is_not_a_physical_database_byte_charge(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path) as f:
            await open_position(f)
            def append(writer: WriterConnection) -> None:
                AuditLog(writer, f.r.clock).append(
                    "PUBLIC_READ_TEST", {"text": "x" * (4 * MAX_FRAME_BYTES)},
                    AuditContext("SYSTEM", "public.read.control", RiskBook.PAPER),
                )
            await f.r.owner.run(append)
            await page(f)  # Original cold replay verifies the full actual new prefix.
            warm = await page(f)
            bounded = await page(f, source=max(1, warm.frame.source_bytes))
            assert bounded.frame.source_bytes == warm.frame.source_bytes
            assert bounded.frame.cut.source_identity() == warm.frame.cut.source_identity()
    asyncio.run(scenario())


def test_source_budget_refuses_before_original_sync_and_frame_budget_is_exact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path) as f:
            await open_position(f)
            f.restart()  # A real cold original replay must admit its payload prefix.
            original = f.r.repo._sync
            called: list[bool] = []
            def observe(writer: WriterConnection, scopes: Iterable[VenueScope]) -> None:
                called.append(True)
                original(writer, scopes)
            monkeypatch.setattr(f.r.repo, "_sync", observe)
            with pytest.raises(PaperAccountReadLimitError):
                await page(f, source=1)
            assert called == []
            await page(f)
            warm = await page(f)
            exact = await page(f, frame=len(warm.frame_bytes))
            assert exact.frame_bytes == warm.frame_bytes
            before = counts(f)
            with pytest.raises(PaperAccountReadLimitError):
                await page(f, frame=len(warm.frame_bytes) - 1)
            assert counts(f) == before
    asyncio.run(scenario())


@pytest.mark.parametrize("cancel", [False, True])
def test_actual_queued_read_never_blocks_loop_and_settles_before_return_or_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cancel: bool,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path) as f:
            await open_position(f)
            before = counts(f)
            deadline = f.r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            async with _held_original_writer(f.r.owner) as hold:
                admitted = _observe_read_admission(f.r.owner, monkeypatch)
                pending = asyncio.create_task(page(f, deadline=deadline))
                try:
                    async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await admitted.wait()
                        heartbeat = asyncio.Event()
                        asyncio.get_running_loop().call_soon(heartbeat.set)
                        await heartbeat.wait()
                        assert not hold.retired.is_set()
                        if cancel:
                            pending.cancel()
                        f.r.clock.advance_ns(deadline - f.r.clock.monotonic_ns())
                        hold.release.set()
                        if cancel:
                            with pytest.raises(BaseExceptionGroup) as caught:
                                await pending
                            assert any(isinstance(e, asyncio.CancelledError) for e in caught.value.exceptions)
                            assert any(isinstance(e, TimeoutError) for e in caught.value.exceptions)
                        else:
                            with pytest.raises(TimeoutError):
                                await pending
                finally:
                    hold.release.set()
                    if not pending.done():
                        pending.cancel()
                        with pytest.raises(BaseException):
                            await pending
            assert counts(f) == before
    asyncio.run(scenario())


def test_completed_original_decode_after_h_is_not_returned_as_current_and_no_money_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        with financial_rig(tmp_path) as f:
            await open_position(f)
            before = counts(f)
            original = paper_module.result_batch
            deadline = f.r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            seen: list[bool] = []
            def decode(
                saved: PaperSaved, *, from_utc_ns: int,
                gaps: tuple[PaperUnreplayedGap, ...], coverage_complete: bool,
            ) -> PaperResultBatch:
                result = original(
                    saved, from_utc_ns=from_utc_ns, gaps=gaps,
                    coverage_complete=coverage_complete,
                )
                seen.append(True)
                f.r.clock.advance_ns(deadline - f.r.clock.monotonic_ns())
                return result
            monkeypatch.setattr(paper_module, "result_batch", decode)
            with pytest.raises(TimeoutError):
                await page(f, deadline=deadline)
            assert seen == [True]
            assert counts(f) == before
            monkeypatch.setattr(paper_module, "result_batch", original)
            recovered = await page(
                f, deadline=f.r.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
            )
            assert recovered.frame.initialized
    asyncio.run(scenario())
