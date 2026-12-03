"""Read the actual protected PRIMARY at its original committed Store live point.

The existing delayed-fill producer supplies real matching, protection, QUERY
and FULL history. No fixture fabricates a Cover, Saved, cash change or receipt.
This reader returns DATA only and never opens a management runtime.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.service import test_native_paper_market_delivery as delivery
from tests.unit.service import test_native_paper_market_refresh as market_cases
from tests.unit.service import test_native_paper_primary_effect_receiver as diagnostics
from trader.execution.protection import ProtectionStatus
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.repos import paper_protection as protection_store
from trader.store.repos.base import RepositoryConflictError
from trader.sys.service import paper_protection_records, paper_protection_source
from trader_domain.exec_ids import DispatchPurpose

if TYPE_CHECKING:
    from tests.unit.service.native_paper_market_peer import _CrossingPeer
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.service.test_native_paper_system_journal import _ActualSettingChain
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper_protection import PaperProtectionOrigin

initial_inputs = delivery.initial_inputs
crossing_peer = delivery.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]


async def _read_original(
    actual: _ActualSettingChain,
) -> tuple[PaperProtectionOrigin, str, bytes, str]:
    case = actual.original.active.case
    paper = case.paper
    deadline = market_cases._deadline(actual)
    (live_cover,) = case.runtime.require_native_protection()._owner.desk.covers()
    assert live_cover.status is ProtectionStatus.VERIFIED

    def read(writer: WriterConnection) -> tuple[PaperProtectionOrigin, str, bytes, str]:
        with writer.read_budget(protection_store.read_check(paper, writer, deadline)):
            paper._sync(writer, paper._financial_scopes)
            journal = paper._risk
            assert journal is not None
            rows = writer.query(
                "SELECT event_id FROM event_outbox WHERE kind=? AND "
                "json_extract(payload_json,'$.trade_id')=? ORDER BY seq DESC LIMIT 1",
                (protection_store.PROTECTION_CHECKPOINT_KIND, live_cover.trade.trade_id),
            )
            assert len(rows) == 1
            checkpoint_id = rows[0][0]
            assert isinstance(checkpoint_id, str)
            checkpoint = journal._event(writer, checkpoint_id)
            publication_id = checkpoint.payload["primary_publication_id"]
            ordinal = checkpoint.payload["event_ordinal"]
            prior_publication = checkpoint.payload["source_publication_id"]
            assert isinstance(publication_id, str)
            assert type(ordinal) is int
            assert isinstance(prior_publication, str)
            before = AuditLog(writer, paper.owner.clock).head()
        result = paper._read_native_management_entry(
            writer, publication_id, ordinal, deadline_ns=deadline
        )
        assert result is not None, "ACTUAL_WHOLE_DEBT_OR_CURRENT_CHECKPOINT_UNAVAILABLE"
        assert AuditLog(writer, paper.owner.clock).head() == before
        origin, checkpoint_id, image = result
        assert checkpoint_id == checkpoint.event_id
        assert origin.dispatch.key.purpose is DispatchPurpose.PRIMARY
        selected = paper._read_native_management_entry_for_trade(
            writer, origin.trade_id, deadline_ns=deadline
        )
        assert selected == result
        assert AuditLog(writer, paper.owner.clock).head() == before
        return origin, checkpoint_id, image, prior_publication

    return await paper.owner.run(read)


async def _read_coordinates(actual: _ActualSettingChain, publication: str, ordinal: int) -> object:
    paper = actual.original.active.case.paper
    deadline = market_cases._deadline(actual)

    def read(writer: WriterConnection) -> object:
        return paper._read_native_management_entry(
            writer, publication, ordinal, deadline_ns=deadline
        )

    return await paper.owner.run(read)


async def _assert_bad_coordinates(
    actual: _ActualSettingChain, origin: PaperProtectionOrigin, stale_publication: str
) -> None:
    assert stale_publication != origin.publication_id
    for publication, ordinal in (
        (origin.publication_id, True),
        (origin.publication_id, -1),
        (origin.publication_id, origin.event_ordinal + 1),
        (stale_publication, origin.event_ordinal),
    ):
        with pytest.raises((AuditIntegrityError, RepositoryConflictError)):
            await _read_coordinates(actual, publication, ordinal)


def test_actual_closed_primary_origin_is_readonly_and_rejects_other_coordinates(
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
            saved = await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            assert saved.transition.fills
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            assert not paper_protection_source.has_pending(case.financial)
            origin, checkpoint_id, image, prior_publication = await _read_original(actual)
            assert checkpoint_id
            assert origin.fills
            cover = paper_protection_records.decode_cover(
                image,
                origin,
                current_boot_id=origin.original_boot_id,
                verify_deadline_ms=paper_protection_records.original_verify_deadline_ms(origin),
            )
            assert cover.status is ProtectionStatus.VERIFIED
            assert cover.trade.trade_id == origin.trade_id
            assert cover.fills == origin.fills
            await _assert_bad_coordinates(actual, origin, prior_publication)
            repeated = await _read_original(actual)
            assert repeated[:3] == (origin, checkpoint_id, image)

    with diagnostics._functional_volatile_market(inputs, monkeypatch, "protection"):
        asyncio.run(scenario())
