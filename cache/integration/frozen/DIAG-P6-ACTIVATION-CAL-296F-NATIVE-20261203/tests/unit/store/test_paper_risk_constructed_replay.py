"""Actual FULL/rollback bytes and detached same-job replay of constructed event DATA."""

from __future__ import annotations

from hashlib import sha256
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import ValidationError

from tests.unit.store import test_e4_paper as cases
from trader.store.repos import paper_risk
from trader.store.repos.paper_risk import PaperRiskEvent, PaperRiskRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.financial_job_scope import financial_job_scope

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader_domain.paper_financial import PaperFinancialCut


def test_constructed_event_replay_preserves_full_bytes_and_independent_data(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish = PaperRiskRepository.publish_pending
    full_decode = paper_risk._paper_risk_event_from_bytes_full
    parsed: list[bytes] = []
    published: list[bytes] = []

    def observed_decode[T: PaperRiskEvent](kind: type[T], raw: bytes) -> T:
        parsed.append(raw)
        return full_decode(kind, raw)

    def observed_publish(
        journal: PaperRiskRepository,
        writer: WriterConnection,
        value: PaperRiskEvent,
        cut: PaperFinancialCut,
        **kwargs: Any,
    ) -> str:
        # The existing genuine generic E4 fixture has no job frame of its own. Scope
        # this actual synchronous publisher+physical-row read, not another thread/await.
        with financial_job_scope():
            publication_id = publish(journal, writer, value, cut, **kwargs)
            rows = writer.query(
                "SELECT payload_json,payload_hash,audit_seq,kind FROM "
                "event_outbox WHERE event_id=?",
                (publication_id,),
            )
            assert len(rows) == 1
            text, digest, audit_sequence, kind = rows[0]
            assert isinstance(text, str)
            raw = text.encode("ascii")
            assert digest == sha256(raw).hexdigest()
            assert kind == "PAPER_RISK_PUBLICATION_V2"
            assert writer.query(
                "SELECT action,payload_json FROM audit_log WHERE seq=?", (audit_sequence,)
            ) == [("PAPER_RISK_PUBLICATION", text)]
            before = len(parsed)
            first = PaperRiskEvent.from_bytes(raw)
            second = PaperRiskEvent.from_bytes(raw)
            assert first == second == value
            assert first.to_bytes() == second.to_bytes() == raw
            assert (
                first.model_fields_set
                == second.model_fields_set
                == set(PaperRiskEvent.model_fields)
            )
            assert first is not second
            assert first is not value
            assert second is not value
            assert first.effects is not second.effects
            assert first.effects is not value.effects
            assert first.model_fields_set is not second.model_fields_set
            assert first.model_fields_set is not value.model_fields_set
            # Supplement the actual physical bytes/audit/copy oracles: the publisher
            # serialized this already-validated event inside this SAME exact job.
            assert raw not in parsed[before:]
            published.append(raw)
            return publication_id

    monkeypatch.setattr(paper_risk, "_paper_risk_event_from_bytes_full", observed_decode)
    monkeypatch.setattr(PaperRiskRepository, "publish_pending", observed_publish)
    # Actual paper.db/Writer/FULL: one rollback restores audit, one real GENESIS
    # commits, and verified restore/source agree before the physical Writer closes.
    cases.test_native_risk_source_is_actual_same_writer_data_and_rollback_cannot_publish(data_dir)
    assert len(published) == 2
    for raw in published:
        before = len(parsed)
        assert PaperRiskEvent.from_bytes(raw).to_bytes() == raw
        assert parsed[before:] == [raw]  # No constructed-event entry outlives the job.
        with pytest.raises(ValueError, match="PAPER_RISK_EVENT_CANONICAL_BYTES_REQUIRED"):
            PaperRiskEvent.from_bytes(raw + b" ")
        external = loads_strict(raw)
        assert isinstance(external, dict)
        external["economic_audit_sequence"] = 0
        with pytest.raises(ValidationError, match="economic_audit_sequence"):
            PaperRiskEvent.from_bytes(canonical_bytes(external))
