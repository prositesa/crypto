"""Strict validated publication bytes survive actual FULL, rollback and replay."""

from __future__ import annotations

from hashlib import sha256
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import ValidationError

from tests.unit.store import test_e4_paper as cases
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskEvent, PaperRiskRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader_domain.paper_financial import PaperFinancialCut


def test_publish_pending_validates_the_given_event_once(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish = PaperRiskRepository.publish_pending
    validation_counts: list[int] = []
    actual_rows: list[bytes] = []

    def observed_publish(
        journal: PaperRiskRepository,
        writer: WriterConnection,
        value: PaperRiskEvent,
        cut: PaperFinancialCut,
        **kwargs: Any,
    ) -> str:
        expected = value.to_bytes()
        validate = PaperRiskEvent.model_validate_json
        calls = 0

        def counted(
            _cls: type[PaperRiskEvent], /, data: str | bytes | bytearray, **kwargs: Any
        ) -> PaperRiskEvent:
            nonlocal calls
            calls += 1
            return validate(data, **kwargs)

        # Measure only the real original publication, not the later replay/codec controls.
        with pytest.MonkeyPatch.context() as counting:
            counting.setattr(PaperRiskEvent, "model_validate_json", classmethod(counted))
            publication_id = publish(
                journal,
                writer,
                value,
                cut,
                **kwargs,
            )
        validation_counts.append(calls)
        rows = writer.query(
            "SELECT payload_json,audit_seq,payload_hash,kind FROM event_outbox WHERE event_id=?",
            (publication_id,),
        )
        assert len(rows) == 1
        text, audit_sequence, digest, kind = rows[0]
        assert isinstance(text, str)
        raw = text.encode("ascii")
        assert raw == expected
        assert digest == sha256(raw).hexdigest()
        assert kind == PAPER_RISK_EVENT_KIND
        assert writer.query(
            "SELECT action,payload_json FROM audit_log WHERE seq=?", (audit_sequence,)
        ) == [("PAPER_RISK_PUBLICATION", text)]
        actual_rows.append(raw)
        return publication_id

    monkeypatch.setattr(PaperRiskRepository, "publish_pending", observed_publish)
    # This existing original scenario actually owns paper.db/Writer/FULL. It proves
    # rollback restores the audit, a real GENESIS commits, and verified restore/source
    # output agrees with the original risk/economic roots before the Writer closes.
    cases.test_native_risk_source_is_actual_same_writer_data_and_rollback_cannot_publish(data_dir)
    assert len(actual_rows) == 2  # Rolled-back attempt, then the actual committed publication.
    for raw in actual_rows:
        assert PaperRiskEvent.from_bytes(raw).to_bytes() == raw
        with pytest.raises(ValueError, match="PAPER_RISK_EVENT_CANONICAL_BYTES_REQUIRED"):
            PaperRiskEvent.from_bytes(raw + b" ")
        external = loads_strict(raw)
        assert isinstance(external, dict)
        external["economic_audit_sequence"] = 0
        with pytest.raises(ValidationError, match="economic_audit_sequence"):
            PaperRiskEvent.from_bytes(canonical_bytes(external))
    # Supplement the actual publish/audit/outbox/rollback/recovery and external-input
    # oracles above; never replace them with inspection of implementation syntax.
    assert validation_counts == [1, 1]
