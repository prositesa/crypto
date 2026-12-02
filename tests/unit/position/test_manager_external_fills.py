"""Actual cumulative cursor contract over the existing synthetic manager ports.

These unit DATA do not claim Paper Writer capture, native delivery or acceptance.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.position.support import r_target
from tests.unit.position.test_manager_runtime import _runtime, _trade
from tests.unit.risk.support import TRADE_ID
from tests.unit.service.test_management_execution_controls import _declared_close
from trader.positions.manager import (
    DispatchState,
    ExecutionAvailability,
    ExecutionProgress,
    ExternalFillCursor,
    ManagementOpeningFillCut,
    PendingAction,
)
from trader.positions.native_journal import management_record_bytes, management_record_from_bytes
from trader_domain.canonical_json import loads_strict
from trader_domain.manage_vocab import TpSlice

D = Decimal


def _cut(
    sequence: int, cumulative: str, remaining: str, filled: str = "10"
) -> ManagementOpeningFillCut:
    return ManagementOpeningFillCut(
        cursor=ExternalFillCursor(
            source_ref=f"paper:{sequence}",
            saved_sequence=sequence,
            audit_sequence=sequence,
            cumulative_quantity=D(cumulative),
        ),
        filled_quantity=D(filled),
        open_quantity=D(remaining),
    )


def test_first_open_uses_actual_cut_without_subtracting_baseline_again() -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        trade = _trade()
        # ENTRY growth and an exit can offset. Equal current Q and Qfirst never
        # proves external baseline zero. Original profile/entry/R stay frozen.
        opened = await manager.open(trade, opening_fills=_cut(1, "2", "10", "12"))
        assert opened.trade == trade
        assert opened.state.quantity == D("10")
        assert opened.external_fills == _cut(1, "2", "10", "12").cursor
        assert len(journal.writes) == 1
        changed = await manager.observe_external_fills(TRADE_ID, _cut(2, "3", "9", "12"))
        assert changed.remaining_quantity == D("9")
        assert changed.state.state_ver == opened.state.state_ver + 1

    asyncio.run(scenario())


def test_cumulative_fill_is_independent_of_bar_guard_cursor_and_replays_once() -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        opened = await manager.open(_trade(), opening_fills=_cut(1, "0", "10"))
        # A committed later Guard/bar source cursor must not erase an older fill.
        journal.rows[TRADE_ID] = replace(opened, event_sequence=1000, event_ref="guard:1000")
        cut = _cut(2, "2", "8")
        filled = await manager.observe_external_fills(TRADE_ID, cut)
        assert filled.remaining_quantity == D("8")
        assert filled.event_sequence == 1000
        before = len(journal.writes)
        journal.rows[TRADE_ID] = management_record_from_bytes(management_record_bytes(filled))
        assert await manager.observe_external_fills(TRADE_ID, cut) == filled
        assert await manager.observe_external_fills(TRADE_ID, _cut(1, "0", "10")) == filled
        assert len(journal.writes) == before

    asyncio.run(scenario())


def test_unknown_legacy_baseline_remains_unknown_and_legacy_bytes_keep_shape() -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        legacy = await manager.open(_trade())
        document = management_record_bytes(legacy)
        assert '"external_fills"' not in document.decode()
        assert management_record_from_bytes(document).external_fills is None
        with pytest.raises(ValueError, match="BASELINE_UNAVAILABLE"):
            await manager.observe_external_fills(TRADE_ID, _cut(2, "2", "8"))
        assert len(journal.writes) == 1
        # Existing legacy external-fill API remains unchanged for its old origin.
        assert (
            await manager.filled(TRADE_ID, sequence=1, event_ref="legacy:1", quantity=D(1))
        ).remaining_quantity == D(9)

    asyncio.run(scenario())


def test_known_cursor_rejects_ambiguous_generic_fill() -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        opened = await manager.open(_trade(), opening_fills=_cut(1, "0", "10"))
        with pytest.raises(ValueError, match="CURSOR_REQUIRED"):
            await manager.filled(TRADE_ID, sequence=2, event_ref="old:2", quantity=D(2))
        assert journal.rows[TRADE_ID] == opened

    asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["same_changed", "new_regressed", "older_increased", "quantity"])
def test_changed_or_incomplete_publication_is_not_a_fill(kind: str) -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        opened = await manager.open(_trade(), opening_fills=_cut(2, "2", "8"))
        cut = {
            "same_changed": _cut(2, "3", "7"),
            "new_regressed": _cut(3, "1", "9"),
            "older_increased": _cut(1, "3", "7"),
            "quantity": _cut(3, "3", "8"),
        }[kind]
        with pytest.raises(ValueError, match=r"publication|UNRECONCILED"):
            await manager.observe_external_fills(TRADE_ID, cut)
        assert journal.rows[TRADE_ID] == opened

    asyncio.run(scenario())


def test_external_full_failure_preserves_original_delta_for_redelivery() -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        opened = await manager.open(_trade(), opening_fills=_cut(1, "0", "10"))
        journal.fail = True
        with pytest.raises(OSError, match="journal failure"):
            await manager.observe_external_fills(TRADE_ID, _cut(2, "2", "8"))
        assert journal.rows[TRADE_ID] == opened
        journal.fail = False
        actual = await manager.observe_external_fills(TRADE_ID, _cut(2, "2", "8"))
        assert actual.remaining_quantity == D(8)
        assert len(journal.writes) == 2

    asyncio.run(scenario())


def test_partial_tp_does_not_advance_through_but_original_completion_does() -> None:
    async def scenario() -> None:
        manager, _, _, _, _ = _runtime()
        trade = _trade()
        trade = replace(trade, profile=replace(trade.profile, take_profits=(r_target("1", "0.2"),)))
        opened = await manager.open(trade, opening_fills=_cut(1, "0", "10"))
        partial = await manager.observe_external_fills(TRADE_ID, _cut(2, "1", "9"))
        assert partial.state.tp_filled == 0
        target = TpSlice(price=D(102), quantity=D(2), through=1)
        full = await manager.observe_external_fills(TRADE_ID, _cut(3, "2", "8"), take_profit=target)
        assert full.state.tp_filled == 1
        assert full.state.state_ver == partial.state.state_ver + 1
        assert full.trade == opened.trade

    asyncio.run(scenario())


def test_actual_flat_fill_keeps_last_nonzero_state_and_stays_flat_after_reopen() -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        await manager.open(_trade(), opening_fills=_cut(1, "0", "10"))
        actual = await manager.observe_external_fills(TRADE_ID, _cut(2, "10", "0"))
        assert actual.closed
        assert actual.remaining_quantity == 0
        assert actual.state.quantity == D(10)
        journal.rows[TRADE_ID] = management_record_from_bytes(management_record_bytes(actual))
        assert await manager.observe_external_fills(TRADE_ID, _cut(2, "10", "0")) == actual

    asyncio.run(scenario())


def test_missing_cursor_is_omitted_only_for_new_field() -> None:
    async def scenario() -> None:
        manager, _, _, _, _ = _runtime()
        record = await manager.open(_trade())
        old = loads_strict(management_record_bytes(record))
        assert isinstance(old, dict)
        row = old["record"]
        assert isinstance(row, dict)
        assert "external_fills" not in row
        assert row["decision"] is None
        assert row["last_stop_move_ns"] is None

    asyncio.run(scenario())


def test_unknown_tp_debt_preserves_quantity_and_resolves_without_second_reduction() -> None:
    async def scenario() -> None:
        manager, _, _, _, _ = _runtime()
        trade = _trade()
        trade = replace(trade, profile=replace(trade.profile, take_profits=(r_target("1", "0.2"),)))
        await manager.open(trade, opening_fills=_cut(1, "0", "10"))
        actual = _cut(2, "2", "8")
        unknown = replace(
            actual, cursor=replace(actual.cursor, unresolved_take_profits=("1" * 64,))
        )
        filled = await manager.observe_external_fills(TRADE_ID, unknown)
        assert filled.remaining_quantity == D(8)
        assert filled.state.tp_filled == 0
        assert filled.external_fills == unknown.cursor
        target = TpSlice(price=D(102), quantity=D(2), through=1)
        resolved = await manager.observe_external_fills(TRADE_ID, actual, take_profit=target)
        assert resolved.remaining_quantity == D(8)
        assert resolved.state.tp_filled == 1
        assert resolved.external_fills == actual.cursor
        assert resolved.state.state_ver == filled.state.state_ver + 1

    asyncio.run(scenario())


def test_frozen_guard_accepts_actual_fill_and_no_fill_query_does_not_write() -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        opened = await manager.open(_trade(), opening_fills=_cut(1, "0", "10"))
        frozen = replace(opened, availability=ExecutionAvailability.FROZEN, event_sequence=1000)
        journal.rows[TRADE_ID] = frozen
        assert await manager.observe_external_fills(TRADE_ID, _cut(2, "0", "10")) == frozen
        assert len(journal.writes) == 1
        actual = await manager.observe_external_fills(TRADE_ID, _cut(3, "2", "8"))
        assert actual.remaining_quantity == D(8)
        assert actual.availability is ExecutionAvailability.FROZEN
        assert len(journal.writes) == 2

    asyncio.run(scenario())


def test_original_management_progress_is_excluded_from_external_cumulative() -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        opened = await manager.open(_trade(), opening_fills=_cut(1, "0", "10"))
        command = _declared_close()
        # Declared command DATA, as in the existing cumulative-progress controls.
        journal.rows[TRADE_ID] = replace(opened, pending=(PendingAction(command=command),))
        progress = ExecutionProgress(
            intent_id=command.intent.intent_id,
            sequence=2,
            state=DispatchState.REJECTED,
            cumulative_filled=D(3),
        )
        managed = await manager.progress(TRADE_ID, progress)
        assert managed.remaining_quantity == D(7)
        assert managed.external_fills == opened.external_fills
        # A retained already-applied external cut precedes newer MGT progress;
        # its collection is idempotent, not a fresh current-position assertion.
        before = len(journal.writes)
        assert await manager.observe_external_fills(TRADE_ID, _cut(1, "0", "10")) == managed
        assert len(journal.writes) == before
        actual = await manager.observe_external_fills(TRADE_ID, _cut(3, "2", "5"))
        assert actual.remaining_quantity == D(5)
        assert actual.external_fills == _cut(3, "2", "5").cursor
        assert await manager.progress(TRADE_ID, progress) == actual

    asyncio.run(scenario())


@pytest.mark.parametrize("complete_target", [False, True])
def test_closed_external_tp_preserves_flat_when_original_semantics_arrive_later(
    complete_target: bool,
) -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        trade = _trade()
        trade = replace(trade, profile=replace(trade.profile, take_profits=(r_target("1", "1"),)))
        await manager.open(trade, opening_fills=_cut(1, "0", "10"))
        actual = _cut(2, "10", "0")
        unknown = replace(
            actual, cursor=replace(actual.cursor, unresolved_take_profits=("1" * 64,))
        )
        closed = await manager.observe_external_fills(TRADE_ID, unknown)
        assert closed.closed
        assert closed.remaining_quantity == 0
        assert closed.state.tp_filled == 0
        assert closed.external_fills == unknown.cursor
        target = TpSlice(price=D(102), quantity=D(10), through=1) if complete_target else None
        resolved = await manager.observe_external_fills(TRADE_ID, actual, take_profit=target)
        assert resolved.closed
        assert resolved.remaining_quantity == 0
        assert resolved.state.quantity == closed.state.quantity
        assert resolved.state.tp_filled == (1 if complete_target else 0)
        assert resolved.state.state_ver == closed.state.state_ver + int(complete_target)
        assert resolved.trade == closed.trade
        assert resolved.state.hard_deadline_ns == closed.state.hard_deadline_ns
        assert resolved.external_fills == actual.cursor
        assert resolved.revision == closed.revision + 1
        assert len(journal.writes) == 3
        reopened = management_record_from_bytes(management_record_bytes(resolved))
        journal.rows[TRADE_ID] = reopened
        assert (
            await manager.observe_external_fills(TRADE_ID, actual, take_profit=target) == resolved
        )
        assert len(journal.writes) == 3

    asyncio.run(scenario())
