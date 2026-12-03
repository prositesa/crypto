"""FN21 public anchor output and the original CORE mail schema over real local records.

One module-owned Core Store supplies actual verification and anchor receipts.
Mail checks use the packaged template and original Ledger/Outbox admission only;
they claim no authenticated IPC, installed source, SMTP delivery or credentials.
"""

import asyncio
import io
import json
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.admin.audit.anchor import Anchor, AnchorReceipt
from trader.admin.audit.audit import Audit, AuditContext
from trader.admin.audit.verification import AuditVerification, VerificationReceipt
from trader.store import core_database_settings
from trader.store.writer_thread import WriterThread
from trader.sys.service.app import JsonLog
from trader_domain.clock import ManualClock
from trader_safebox.ledger import Ledger
from trader_safebox.mail import templates
from trader_safebox.mail.queue import Outbox
from trader_safebox.mail.templates import MailSchemaError, Source, Templates

_TEMPLATE = "CORE_AUDIT_ANCHOR"
_PRIVATE_NOTE = "synthetic-private-note"
_FIELDS = {
    "database_name",
    "verified_sequence",
    "verified_hash",
    "anchored_sequence",
    "anchored_hash",
    "anchor_file_sha256",
    "verified_utc_ns",
    "verification_full",
}


@dataclass(frozen=True, slots=True)
class AuditEvidence:
    full: VerificationReceipt
    matched: AnchorReceipt
    advanced: AnchorReceipt
    incremental: VerificationReceipt
    incremental_anchor: AnchorReceipt


def append(owner: WriterThread, action: str) -> None:
    owner.call(
        lambda writer: Audit(writer, owner.clock).append(
            action, {"observed": action}, AuditContext("SYSTEM", "test.public_anchor")
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


@pytest.fixture(scope="module")
def evidence(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AuditEvidence]:
    directory = tmp_path_factory.mktemp("public-audit-anchor")
    data, anchors = directory / "data", directory / "anchors"
    data.mkdir(mode=0o700)
    anchors.mkdir(mode=0o700)
    clock = ManualClock(1)
    owner = WriterThread(
        core_database_settings(data, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        append(owner, "ONE")
        verifier = AuditVerification(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        full = asyncio.run(verifier.verify(full=True))
        anchor = Anchor(owner, anchors)
        matched = anchor.save(full=False)
        append(owner, "AFTER_VERIFICATION")
        advanced = anchor.save(full=False)
        incremental = asyncio.run(verifier.verify())
        incremental_anchor = anchor.save(full=False)
        yield AuditEvidence(full, matched, advanced, incremental, incremental_anchor)
    finally:
        owner.close()


@pytest.fixture(scope="module")
def table() -> Templates:
    return templates.load()


class Recording(io.StringIO):
    def __init__(self) -> None:
        super().__init__()
        self.writes: list[str] = []
        self.flushes = 0

    def write(self, text: str) -> int:
        self.writes.append(text)
        return super().write(text)

    def flush(self) -> None:
        self.flushes += 1
        super().flush()


@pytest.mark.parametrize("advanced", [False, True])
def test_typed_output_keeps_the_actual_verified_and_anchored_heads_distinct(
    evidence: AuditEvidence, advanced: bool
) -> None:
    verified = evidence.full
    anchor = evidence.advanced if advanced else evidence.matched
    stream = Recording()
    fields = JsonLog(stream).emit_chain_anchor(verified, anchor)
    assert set(fields) == _FIELDS
    assert json.loads(stream.getvalue()) == {"event": "CHAIN_ANCHOR", **fields}
    assert len(stream.writes) == 1
    assert stream.flushes == 1
    assert stream.getvalue().endswith("\n")
    assert fields["verified_sequence"] == verified.head.sequence
    assert fields["verified_hash"] == verified.head.row_hash
    assert fields["anchored_sequence"] == anchor.sequence
    assert fields["anchored_hash"] == anchor.row_hash
    assert fields["anchor_file_sha256"] == anchor.file_sha256
    assert fields["verified_utc_ns"] == verified.verified_utc_ns
    assert fields["verification_full"] is True
    assert "***" not in stream.getvalue()
    if advanced:
        assert anchor.sequence > verified.head.sequence
        assert anchor.row_hash != verified.head.row_hash
    else:
        assert (anchor.sequence, anchor.row_hash) == (
            verified.head.sequence,
            verified.head.row_hash,
        )


def test_generic_json_output_still_scrubs_an_ordinary_hash(evidence: AuditEvidence) -> None:
    stream = io.StringIO()
    log = JsonLog(stream)
    log.emit("ordinary", value=evidence.full.head.row_hash)
    assert json.loads(stream.getvalue())["value"] == "***"
    assert evidence.full.head.row_hash not in stream.getvalue()


@pytest.mark.parametrize("argument", ["verified", "anchor", "extra"])
def test_typed_output_has_no_arbitrary_text_argument_path(
    evidence: AuditEvidence, argument: str
) -> None:
    stream = Recording()
    log = JsonLog(stream)
    if argument == "verified":
        with pytest.raises(ValueError, match=r"^AUDIT_ANCHOR_OUTPUT_RECORD_REFUSED$"):
            log.emit_chain_anchor(_PRIVATE_NOTE, evidence.matched)  # type: ignore[arg-type]
    elif argument == "anchor":
        with pytest.raises(ValueError, match=r"^AUDIT_ANCHOR_OUTPUT_RECORD_REFUSED$"):
            log.emit_chain_anchor(evidence.full, _PRIVATE_NOTE)  # type: ignore[arg-type]
    else:
        with pytest.raises(TypeError):
            log.emit_chain_anchor(evidence.full, evidence.matched, note=_PRIVATE_NOTE)  # type: ignore[call-arg]
    assert stream.writes == []
    assert stream.flushes == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"database_name": "paper.db"},
        {"database_name": "core.db\n" + _PRIVATE_NOTE},
        {"sequence": -1},
        {"sequence": True},
        {"sequence": 0},
        {"row_hash": _PRIVATE_NOTE},
        {"row_hash": "F" * 64},
        {"file_sha256": _PRIVATE_NOTE},
    ],
)
def test_invalid_anchor_fields_are_refused_before_any_output(
    evidence: AuditEvidence, changes: dict[str, object]
) -> None:
    stream = Recording()
    # Deliberately violate the declared field types to exercise runtime input rejection.
    invalid = replace(evidence.matched, **changes)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"^AUDIT_ANCHOR_OUTPUT_FIELDS_REFUSED$") as failure:
        JsonLog(stream).emit_chain_anchor(evidence.full, invalid)
    assert _PRIVATE_NOTE not in str(failure.value)
    assert stream.writes == []
    assert stream.flushes == 0


def test_a_same_sequence_with_another_real_heads_hash_is_refused_before_output(
    evidence: AuditEvidence,
) -> None:
    stream = Recording()
    mismatched = replace(evidence.matched, row_hash=evidence.advanced.row_hash)
    with pytest.raises(ValueError, match=r"^AUDIT_ANCHOR_OUTPUT_FIELDS_REFUSED$"):
        JsonLog(stream).emit_chain_anchor(evidence.full, mismatched)
    assert stream.writes == []


@pytest.mark.parametrize("operation", ["write", "short_write", "flush"])
def test_public_output_failure_is_visible_as_a_fixed_error_without_retry(
    evidence: AuditEvidence, operation: str
) -> None:
    class Broken(Recording):
        def write(self, text: str) -> int:
            if operation == "write":
                self.writes.append(text)
                raise OSError(_PRIVATE_NOTE)
            if operation == "short_write":
                super().write(text[:-1])
                return len(text) - 1
            return super().write(text)

        def flush(self) -> None:
            if operation == "flush":
                self.flushes += 1
                raise OSError(_PRIVATE_NOTE)
            super().flush()

    stream = Broken()
    with pytest.raises(OSError, match=r"^AUDIT_ANCHOR_OUTPUT_FAILED$") as failure:
        JsonLog(stream).emit_chain_anchor(evidence.full, evidence.matched)
    assert failure.value.__suppress_context__
    assert _PRIVATE_NOTE not in str(failure.value)
    assert len(stream.writes) == 1


@pytest.mark.parametrize("full", [False, True])
def test_actual_packaged_template_renders_sha_utc_and_native_bool_fields(
    evidence: AuditEvidence, table: Templates, full: bool
) -> None:
    verified = evidence.full if full else evidence.incremental
    anchor = evidence.matched if full else evidence.incremental_anchor
    fields = JsonLog(io.StringIO()).emit_chain_anchor(verified, anchor)
    template = table.get(_TEMPLATE)
    assert template.source is Source.CORE
    assert template.link == ""
    assert set(template.fields) == _FIELDS
    checked = templates.checked_fields(template, fields)
    assert checked["verified_hash"] == verified.head.row_hash
    assert checked["anchored_hash"] == anchor.row_hash
    assert checked["verified_utc_ns"] == str(verified.verified_utc_ns)
    assert checked["verification_full"] == ("نعم" if full else "لا")
    rendered = templates.render(table, template, checked, phrase=None)
    assert rendered.template_id == _TEMPLATE
    assert anchor.file_sha256 in rendered.body
    assert verified.head.row_hash in rendered.body


@pytest.mark.parametrize("role", ["core", "sictl"])
def test_actual_outbox_accepts_only_a_core_source_row_for_the_public_anchor(
    evidence: AuditEvidence, table: Templates, tmp_path: Path, role: str
) -> None:
    fields = JsonLog(io.StringIO()).emit_chain_anchor(evidence.full, evidence.matched)
    clock = ManualClock(1)
    with closing(Ledger(tmp_path / "sbox.db", clock=clock)) as ledger:
        outbox = Outbox(ledger, clock, table)
        queued = outbox.submit(_TEMPLATE, fields, role=role)
        rows = outbox.rows()
        assert len(rows) == 1
        assert rows[0].id == queued
        assert rows[0].source is Source.CORE
        assert rows[0].fields["anchored_hash"] == evidence.matched.row_hash
        with pytest.raises(MailSchemaError):
            outbox.submit("DAILY_DIGEST", fields, role="core")
        assert len(outbox.rows()) == 1


@pytest.mark.parametrize("role", ["root", "portal", "deploy", "sbweb"])
def test_actual_outbox_rejects_an_unallowed_mail_sender_without_queueing(
    evidence: AuditEvidence, table: Templates, tmp_path: Path, role: str
) -> None:
    fields = JsonLog(io.StringIO()).emit_chain_anchor(evidence.full, evidence.matched)
    clock = ManualClock(1)
    with closing(Ledger(tmp_path / "sbox.db", clock=clock)) as ledger:
        outbox = Outbox(ledger, clock, table)
        with pytest.raises(MailSchemaError):
            outbox.submit(_TEMPLATE, fields, role=role)
        assert outbox.rows() == []
        with pytest.raises(MailSchemaError), ledger.atomic() as transaction:
            outbox.queue(transaction, _TEMPLATE, fields)
        assert outbox.rows() == []


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("database_name", _PRIVATE_NOTE),
        ("verified_sequence", True),
        ("verified_sequence", "1"),
        ("verified_hash", "g" * 64),
        ("anchor_file_sha256", 0),
        ("verified_utc_ns", True),
        ("verified_utc_ns", -1),
        ("verified_utc_ns", 2**63),
        ("verification_full", 1),
        ("note", _PRIVATE_NOTE),
    ],
)
def test_actual_outbox_schema_refuses_wrong_kinds_or_extra_text_before_queueing(
    evidence: AuditEvidence, table: Templates, tmp_path: Path, name: str, value: object
) -> None:
    fields: dict[str, object] = dict(
        JsonLog(io.StringIO()).emit_chain_anchor(evidence.full, evidence.matched)
    )
    fields[name] = value
    clock = ManualClock(1)
    with closing(Ledger(tmp_path / "sbox.db", clock=clock)) as ledger:
        outbox = Outbox(ledger, clock, table)
        with pytest.raises(MailSchemaError):
            outbox.submit(_TEMPLATE, fields, role="core")
        assert outbox.rows() == []
