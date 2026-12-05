"""Pure outbox decode reuse keeps actual physical rows and audit binding authoritative."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from typing import TYPE_CHECKING

import pytest

from tests.unit.store.e4_support import job, repository
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos import events
from trader.store.repos.events import Outbox, read_events
from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.financial_job_scope import financial_job_scope
from trader_domain.risk_records import canonical_json

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread


def test_job_decode_returns_independent_payloads_and_keeps_durable_bytes(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository(owner).insert(job(), event_kind="GUARD_JOB_CREATED")
    original = loads_strict
    parsed: list[bytes] = []

    def observed_parse(raw: bytes) -> object:
        parsed.append(raw)
        return original(raw)

    monkeypatch.setattr(events, "loads_strict", observed_parse)

    def check(writer: WriterConnection) -> str:
        rows = writer.query("SELECT payload_json,audit_seq FROM event_outbox")
        assert len(rows) == 1
        text, audit_sequence = rows[0]
        assert isinstance(text, str)
        audited = writer.query("SELECT payload_json FROM audit_log WHERE seq=?", (audit_sequence,))
        assert audited == [(text,)]
        with financial_job_scope():
            first = read_events(writer, after=0, limit=1)
            assert len(first) == 1
            nested = first[0].payload["after"]
            key = first[0].payload["key"]
            assert isinstance(nested, dict)
            assert isinstance(key, list)
            nested["state"] = "CANCELLED"
            key.append("caller-local")
            second = read_events(writer, after=0, limit=1)
            assert canonical_json(second[0].payload) == text
            assert second[0].audit_sequence == audit_sequence
            assert writer.query("SELECT payload_json FROM event_outbox") == [(text,)]
        return text

    text = owner.call(check)
    assert parsed == [text.encode("ascii")]
    # Outside a job every read retains the original parse; a later job gets no prior entry.
    assert canonical_json(Outbox(owner).read(after=0, limit=1)[0].payload) == text
    assert canonical_json(Outbox(owner).read(after=0, limit=1)[0].payload) == text
    assert parsed == [text.encode("ascii")] * 3
    assert owner.call(check) == text
    assert parsed == [text.encode("ascii")] * 4


@pytest.mark.parametrize(
    ("damage", "reason"),
    [
        ("body", "OUTBOX_PAYLOAD_CHANGED"),
        ("digest", "OUTBOX_PAYLOAD_CHANGED"),
        ("event_id", "OUTBOX_ID_CHANGED"),
        ("kind", "OUTBOX_ID_CHANGED"),
        ("audit_sequence", "OUTBOX_ID_CHANGED"),
        ("audit_body", "OUTBOX_AUDIT_BINDING_CHANGED"),
    ],
)
def test_cached_payload_cannot_hide_changed_physical_binding(
    owner: WriterThread, damage: str, reason: str
) -> None:
    repo = repository(owner)
    repo.insert(job(), event_kind="GUARD_JOB_CREATED")
    repo.insert(job("second"), event_kind="GUARD_JOB_CREATED")

    def check(writer: WriterConnection) -> None:
        with financial_job_scope():
            first = read_events(writer, after=0, limit=1)
            assert len(first) == 1
            writer.execute("DROP TRIGGER event_outbox_no_update")
            if damage == "body":
                changed = dict(first[0].payload)
                changed["effect_hash"] = "0" * 64
                writer.execute(
                    "UPDATE event_outbox SET payload_json=? WHERE seq=1",
                    (canonical_json(changed),),
                )
            elif damage == "digest":
                writer.execute("UPDATE event_outbox SET payload_hash=? WHERE seq=1", ("0" * 64,))
            elif damage == "event_id":
                writer.execute("UPDATE event_outbox SET event_id=? WHERE seq=1", ("0" * 64,))
            elif damage == "kind":
                writer.execute("UPDATE event_outbox SET kind='OTHER' WHERE seq=1")
            elif damage == "audit_sequence":
                writer.execute("UPDATE event_outbox SET audit_seq=2 WHERE seq=1")
            else:
                assert damage == "audit_body"
                # Real external file corruption; the product Writer correctly refuses it.
                with closing(sqlite3.connect(owner.settings.path, autocommit=True)) as raw:
                    raw.execute("DROP TRIGGER audit_log_no_update")
                    raw.execute("UPDATE audit_log SET payload_json='{}' WHERE seq=1")
            with pytest.raises(AuditIntegrityError, match=reason):
                read_events(writer, after=0, limit=1)

    owner.call(check)


@pytest.mark.parametrize(
    ("body", "error", "reason"),
    [
        ('{"duplicate":1,"duplicate":2}', CanonicalJsonError, "a key occurs twice"),
        ('{"a": 1}', AuditIntegrityError, "OUTBOX_PAYLOAD_CHANGED"),
        ("[]", TypeError, "expected a JSON object"),
        ("{", CanonicalJsonError, "not JSON"),
    ],
)
def test_changed_raw_body_keeps_original_strict_failures(
    owner: WriterThread, body: str, error: type[Exception], reason: str
) -> None:
    repository(owner).insert(job(), event_kind="GUARD_JOB_CREATED")

    def check(writer: WriterConnection) -> None:
        with financial_job_scope():
            assert len(read_events(writer, after=0, limit=1)) == 1
            writer.execute("DROP TRIGGER event_outbox_no_update")
            writer.execute("UPDATE event_outbox SET payload_json=? WHERE seq=1", (body,))
            with pytest.raises(error, match=reason):
                read_events(writer, after=0, limit=1)
            with pytest.raises(error, match=reason):
                read_events(writer, after=0, limit=1)

    owner.call(check)
