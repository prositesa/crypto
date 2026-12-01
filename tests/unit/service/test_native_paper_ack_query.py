"""Actual zero-fill STREAM ACK debt completes through original QUERY and FULL."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from tests.unit.service import test_native_paper_market_refresh as market_cases
from trader.store.audit_db import AuditLog
from trader.store.repos.events import OutboxEvent, read_events
from trader.store.repos.paper_risk import (
    PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND,
    PAPER_RISK_EVENT_KIND,
    PaperPrimaryEffectCompletionV2,
    PaperRiskEvent,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import (
    EffectKind,
    EvidenceSource,
    OrderEffect,
    OrderEvidence,
    OrderState,
)

if TYPE_CHECKING:
    import pytest

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.service.test_native_paper_system_journal import _ActualSettingChain
    from trader.store.connection import WriterConnection


initial_inputs = market_cases.initial_inputs
__all__ = ["initial_inputs"]


async def _actual_rows(actual: _ActualSettingChain) -> tuple[OutboxEvent, ...]:
    case = actual.original.active.case

    def read(writer: WriterConnection) -> tuple[OutboxEvent, ...]:
        assert not writer.transaction_active
        AuditLog(writer, case.paper.owner.clock).verify()
        return read_events(writer, after=0, limit=1000)

    return await case.paper.owner.run(read)


def _assert_ack_query_full(rows: tuple[OutboxEvent, ...], key: DispatchKey) -> None:
    observed = []
    queries = {}
    completions = []
    for row in rows:
        if row.kind == PAPER_PRIMARY_EFFECT_COMPLETION_V2_KIND:
            completions.append(
                (row, PaperPrimaryEffectCompletionV2.from_bytes(canonical_bytes(row.payload)))
            )
        if row.kind != PAPER_RISK_EVENT_KIND:
            continue
        event = PaperRiskEvent.model_validate_json(canonical_bytes(row.payload), strict=True)
        if event.plan_origin_json is None:
            continue
        origin = loads_strict(event.plan_origin_json.encode("ascii"))
        assert isinstance(origin, dict)
        if origin.get("format") == "trader.native-paper-primary-query.v1":
            evidence = TypeAdapter(OrderEvidence).validate_json(
                origin["evidence_json"], strict=True
            )
            assert evidence.source is EvidenceSource.QUERY
            queries[row.event_id] = row
        elif origin.get("format") == "trader.native-paper-primary-observed.v1":
            evidence = TypeAdapter(OrderEvidence).validate_json(
                origin["evidence_json"], strict=True
            )
            assert evidence.source is EvidenceSource.STREAM
            assert evidence.event is not None
            if evidence.event.execution_type != "TRADE" and evidence.event.cumulative_quantity == 0:
                observed.append((row, origin, evidence))
    assert observed
    assert queries
    for publication, saved_origin, evidence in observed:
        actual = [
            (row, completion)
            for row, completion in completions
            if completion.publication_id == publication.event_id
            and completion.key() == key
            and completion.saved_sequence == saved_origin["saved_sequence"]
            and completion.event_ordinal == saved_origin["event_ordinal"]
        ]
        assert len(actual) == 1
        completion_row, completion = actual[0]
        effects = TypeAdapter(tuple[OrderEffect, ...]).validate_json(
            completion.effects_json, strict=True
        )
        assert any(effect.kind is EffectKind.VERIFY_ORDER for effect in effects)
        assert all(effect.kind is not EffectKind.PROTECT_FILL for effect in effects)
        discharges = loads_strict(completion.discharges_json.encode("ascii"))
        assert isinstance(discharges, list)
        assert all(isinstance(item, dict) for item in discharges)
        verify = [item for item in discharges if item.get("rule") == "E2_QUERY_JOURNAL"]
        assert len(verify) == 1
        query = queries[verify[0]["query_publication_id"]]
        assert publication.sequence < query.sequence < completion_row.sequence
        assert evidence.event is not None
        assert evidence.event.trade_id is None


def test_actual_zero_fill_ack_closes_its_exact_verify_debt_before_delivery_returns(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with market_cases._actual_primary(
            initial_inputs, monkeypatch, observe_cost=False
        ) as actual:
            case = actual.original.active.case
            key = DispatchKey(actual.original.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            order = actual.records.order(key)
            assert order is not None
            assert order.state is OrderState.ACKED
            assert order.cumulative_quantity == 0
            assert (
                await actual.records.pending_primary_effects(
                    deadline_ns=market_cases._deadline(actual)
                )
                == ()
            )
            cut = (await case.paper.native_flat_history()).financial
            assert cut is not None
            assert cut.fill_ids == ()
            _assert_ack_query_full(await _actual_rows(actual), key)

    asyncio.run(scenario())
