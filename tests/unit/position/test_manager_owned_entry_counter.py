"""Actual-counter arithmetic/legacy contract over existing unit manager ports."""

import asyncio
from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.position.support import r_target
from tests.unit.position.test_manager_external_fills import _cut
from tests.unit.position.test_manager_runtime import _runtime, _trade
from tests.unit.risk.support import TRADE_ID
from trader.positions.native_journal import management_record_bytes, management_record_from_bytes

D = Decimal


@pytest.mark.parametrize("with_targets", [False, True])
def test_owned_entry_growth_keeps_original_q_pe_r_and_tp_policy(with_targets: bool) -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        trade = _trade()
        if with_targets:
            trade = replace(
                trade, profile=replace(trade.profile, take_profits=(r_target("1", "0.2"),))
            )
        opened = await manager.open(trade, opening_fills=_cut(1, "0", "10"))
        actual = _cut(2, "0", "12", "12")
        updated = await manager.observe_external_fills(TRADE_ID, actual)
        assert updated.remaining_quantity == D(12)
        assert updated.trade == opened.trade
        assert updated.state.state_ver == opened.state.state_ver + 1
        assert updated.external_fills == actual.cursor
        assert updated.external_fills.owned_entry_quantity == D(12)
        assert await manager.observe_external_fills(TRADE_ID, actual) == updated
        assert len(journal.writes) == 2

    asyncio.run(scenario())


def test_entry_and_external_fill_counters_do_not_disappear_when_net_quantity_is_equal() -> None:
    async def scenario() -> None:
        manager, _, _, _, _ = _runtime()
        opened = await manager.open(_trade(), opening_fills=_cut(1, "2", "10", "12"))
        updated = await manager.observe_external_fills(TRADE_ID, _cut(2, "3", "10", "13"))
        assert updated.remaining_quantity == opened.remaining_quantity
        assert updated.trade == opened.trade
        assert updated.state.state_ver == opened.state.state_ver + 1
        assert updated.external_fills is not None
        assert updated.external_fills.owned_entry_quantity == D(13)
        assert updated.external_fills.cumulative_quantity == D(3)

    asyncio.run(scenario())


def test_legacy_missing_entry_counter_preserves_bytes_and_stays_unknown() -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        opened = await manager.open(_trade(), opening_fills=_cut(1, "0", "10"))
        assert opened.external_fills is not None
        legacy = replace(
            opened, external_fills=replace(opened.external_fills, owned_entry_quantity=None)
        )
        document = management_record_bytes(legacy)
        assert b'"owned_entry_quantity"' not in document
        decoded = management_record_from_bytes(document)
        assert decoded == legacy
        journal.rows[TRADE_ID] = decoded
        with pytest.raises(ValueError, match="OWNED_ENTRY_BASELINE_UNAVAILABLE"):
            await manager.observe_external_fills(TRADE_ID, _cut(2, "0", "12", "12"))
        assert journal.rows[TRADE_ID] == legacy

    asyncio.run(scenario())


def test_regressed_entry_counter_is_not_a_reduction_or_profile_rebase() -> None:
    async def scenario() -> None:
        manager, _, _, _, journal = _runtime()
        opened = await manager.open(_trade(), opening_fills=_cut(1, "2", "10", "12"))
        with pytest.raises(ValueError, match="OWN PRIMARY fill quantity regressed"):
            await manager.observe_external_fills(TRADE_ID, _cut(2, "2", "9", "11"))
        assert journal.rows[TRADE_ID] == opened

    asyncio.run(scenario())
