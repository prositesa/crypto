"""Committed native PAPER ACK, QUERY and FULL receipts shared by integration cases."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from trader.store.audit_db import AuditLog
from trader.store.repos.events import OutboxEvent, read_events
from trader.store.repos.paper_risk import (
    PaperPrimaryEffectCompletionV2,
    PaperRiskEvent,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderEffect, OrderEvidence

if TYPE_CHECKING:
    from typing import Any

    from trader.store.connection import WriterConnection
    from trader.store.repos.paper import PaperRepository
    from trader_domain.exec_ids import DispatchKey


async def _committed_rows(paper: PaperRepository) -> tuple[OutboxEvent, ...]:
    def read(writer: WriterConnection) -> tuple[OutboxEvent, ...]:
        assert not writer.transaction_active
        AuditLog(writer, paper.owner.clock).verify()
        return read_events(writer, after=0, limit=1000)

    return await paper.owner.run(read)


def _assert_served_ack(
    query_origin: dict[str, Any],
    saved_origin: dict[str, Any],
    query_evidence: OrderEvidence,
    evidence: OrderEvidence,
) -> None:
    assert query_origin["dispatch_json"] == saved_origin["dispatch_json"]
    assert query_origin["served_event_id"] == saved_origin["transition_event_id"]
    assert query_origin["served_sequence"] == saved_origin["saved_sequence"]
    assert query_origin["served_transition_sha256"] == saved_origin["transition_sha256"]
    assert query_evidence.client_id == evidence.client_id
    assert evidence.event is not None
    assert evidence.event.trade_id is None
    assert query_evidence.result is not None
    snapshot = query_evidence.result.snapshot
    assert snapshot is not None
    assert snapshot.order_id == evidence.event.order_id
    assert snapshot.client_id == evidence.event.client_id == evidence.client_id
    assert snapshot.executed_quantity == evidence.event.cumulative_quantity == 0


async def assert_ack_query_full(
    paper: PaperRepository, key: DispatchKey
) -> tuple[PaperPrimaryEffectCompletionV2, ...]:
    """Return only original receipts whose scalar, native QUERY and audited FULL agree."""
    rows = await _committed_rows(paper)
    observed = []
    queries = {}
    completions = []
    proven = []
    for row in rows:
        if row.kind == "PAPER_PRIMARY_EFFECT_COMPLETION_V2":
            completions.append(
                (row, PaperPrimaryEffectCompletionV2.from_bytes(canonical_bytes(row.payload)))
            )
        if row.kind != "PAPER_RISK_PUBLICATION_V2":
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
            assert evidence.source.value == "Q"
            assert evidence.event is None
            assert event.operation == "JOURNAL"
            assert event.order_evidence_json == origin["evidence_json"]
            queries[row.event_id] = row, origin, evidence
        elif origin.get("format") == "trader.native-paper-primary-observed.v1":
            evidence = TypeAdapter(OrderEvidence).validate_json(
                origin["evidence_json"], strict=True
            )
            assert evidence.source.value == "S"
            assert evidence.result is None
            assert evidence.event is not None
            assert event.operation == "JOURNAL"
            assert event.order_evidence_json == origin["evidence_json"]
            dispatch = DispatchRecord.from_body(
                loads_strict(origin["dispatch_json"].encode("ascii"))
            )
            if (
                dispatch.key == key
                and evidence.event.execution_type != "TRADE"
                and evidence.event.cumulative_quantity == 0
            ):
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
        assert any(effect.kind.value == "VERIFY_ORDER" for effect in effects)
        assert all(effect.kind.value != "PROTECT_FILL" for effect in effects)
        assert completion.effects_json == saved_origin["effects_json"]
        discharges = loads_strict(completion.discharges_json.encode("ascii"))
        assert isinstance(discharges, list)
        assert all(isinstance(item, dict) for item in discharges)
        verify = [item for item in discharges if item.get("rule") == "E2_QUERY_JOURNAL"]
        assert len(verify) == 1
        query, query_origin, query_evidence = queries[verify[0]["query_publication_id"]]
        _assert_served_ack(query_origin, saved_origin, query_evidence, evidence)
        assert publication.sequence < query.sequence < completion_row.sequence
        proven.append(completion)
    return tuple(proven)
