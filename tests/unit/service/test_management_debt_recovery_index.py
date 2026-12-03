"""Closed TP-debt scope over strict records in the actual Core Writer journal.

Manager fill payloads are declared unit DATA; no native flat or TP producer is claimed.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

from tests.unit.position.test_manager_external_fills import _cut
from tests.unit.position.test_manager_runtime import _runtime, _trade
from tests.unit.service import test_management_runtime as owner_cases
from trader.positions.native_journal import management_record_bytes
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from pathlib import Path


def test_closed_tp_debt_is_recovered_only_for_its_actual_paper_listing_scope(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        async with owner_cases._runtime(tmp_path, ManualClock(_trade().fill_ns)) as (
            owner,
            _store,
            _writer,
        ):
            references: list[str] = []
            for index, (book, debt) in enumerate(
                ((RiskBook.PAPER, True), (RiskBook.PAPER, False), (RiskBook.SIMULATION, True)),
                start=1,
            ):
                manager, *_ports = _runtime()
                original = _trade()
                reference = "trd_" + "0" * 25 + str(index)
                trade = replace(
                    original,
                    trade_ref=reference,
                    entry=original.entry.model_copy(update={"book": book}),
                )
                opened = await manager.open(trade, opening_fills=_cut(1, "0", "10"))
                await owner.write_state(
                    None, management_record_bytes(opened), deadline_ns=owner_cases.WAIT_NS
                )
                actual = _cut(2, "10", "0")
                if debt:
                    actual = replace(
                        actual, cursor=replace(actual.cursor, unresolved_take_profits=("1" * 64,))
                    )
                closed = await manager.observe_external_fills(reference, actual)
                assert closed.closed
                assert not closed.pending
                await owner.write_state(
                    0, management_record_bytes(closed), deadline_ns=owner_cases.WAIT_NS
                )
                references.append(reference)
            assert await owner.read_recovery_refs(
                book=RiskBook.PAPER, segment=ContractVenue.USD_M, deadline_ns=owner_cases.WAIT_NS
            ) == (references[0],)
            assert (
                await owner.read_recovery_refs(
                    book=RiskBook.SIMULATION,
                    segment=ContractVenue.USD_M,
                    deadline_ns=owner_cases.WAIT_NS,
                )
                == ()
            )
            assert (
                await owner.read_recovery_refs(
                    book=RiskBook.PAPER,
                    segment=ContractVenue.COIN_M,
                    deadline_ns=owner_cases.WAIT_NS,
                )
                == ()
            )

    asyncio.run(scenario())
