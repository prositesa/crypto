"""Bounded original GATE reads on the existing Core Writer; no publication capability."""

from __future__ import annotations

# ruff: noqa: SLF001 -- Reuse the original Store decoders on their same owned Writer.
from contextlib import nullcontext
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.repos.base import RepositoryError
from trader.store.repos.learn_adapt import ACTIVE_SET_KEY, LearnAdaptRepository
from trader.store.repos.learn_training import LearnTrainingRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict

if TYPE_CHECKING:
    from trader.store.connection import Row, WriterConnection
    from trader.store.repos.learn_adapt import AdaptSnapshot
    from trader.store.writer_thread import WriterThread

MAX_ROWS = 64
MAX_ROW_BYTES = 256 * 1024
MAX_PAGE_BYTES = 1024 * 1024
MAX_INPUT_REFS = 16
MAX_INPUT_REF_BYTES = 4096


@dataclass(frozen=True, slots=True)
class LearningAuditRef:
    sequence: int
    row_hash: str
    utc_ns: int
    database_name: str = "core.db"


@dataclass(frozen=True, slots=True)
class LearningInputRef:
    input_id: str
    source_event_id: str | None
    source_sha256: str | None
    original_refs: tuple[str, ...] | None
    audit: LearningAuditRef


@dataclass(frozen=True, slots=True)
class StoredLearningRun:
    run_id: str
    revision: int
    proposal_id: str | None
    lineage_id: str | None
    variant_ref: str | None
    stage: str | None
    status: str | None
    audit: LearningAuditRef
    run_json: bytes | None
    result_json: bytes | None
    epoch_key: str | None
    epoch_revision: int | None
    epoch_json: bytes | None
    epoch_audit: LearningAuditRef | None
    inputs: tuple[LearningInputRef, ...]
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StoredLearningPage:
    rows: tuple[StoredLearningRun, ...]
    next_cursor: str
    has_more: bool
    scanned_count: int
    gate_audit_highwater: int
    captured_core_utc_ns: int
    payload_bytes: int
    adaptation_current: AdaptSnapshot | None
    adaptation_current_pointer_audit: LearningAuditRef | None
    adaptation_current_control_event_audit: LearningAuditRef | None
    reasons: tuple[str, ...]


def _audit(row: Row) -> LearningAuditRef:
    sequence, row_hash, utc_ns = row
    if type(sequence) is not int or type(row_hash) is not str or type(utc_ns) is not int:
        raise AuditIntegrityError("LEARN_VIEW_AUDIT_METADATA_INVALID")
    return LearningAuditRef(sequence, row_hash, utc_ns)


def _optional_text(value: object) -> str | None:
    return value if type(value) is str else None


class LearnViewRepository:
    def __init__(self, owner: WriterThread) -> None:
        if owner.schema.database_name != "core.db":
            raise RepositoryError("LEARN_VIEW_CORE_WRITER_REQUIRED")
        self.owner, self.clock = owner, owner.clock

    def _deadline(self, deadline_ns: int) -> None:
        if type(deadline_ns) is not int or self.clock.monotonic_ns() >= deadline_ns:
            raise TimeoutError("LEARN_VIEW_ORIGINAL_DEADLINE_ENDED")

    def _state(
        self, writer: WriterConnection, key: str, revision: int, sequence: int, *, epoch: bool
    ) -> bytes:
        column, field = ("epoch_key", "epoch") if epoch else ("run_id", "run")
        latest_sql = (
            "SELECT MAX(revision) FROM learn_gate_epoch WHERE epoch_key=?"
            if epoch
            else "SELECT MAX(revision) FROM learn_gate_state WHERE run_id=?"
        )
        row_sql = (
            "SELECT state_json FROM learn_gate_epoch "
            "WHERE epoch_key=? AND revision=? AND audit_seq=?"
            if epoch
            else "SELECT state_json FROM learn_gate_state "
            "WHERE run_id=? AND revision=? AND audit_seq=?"
        )
        latest = writer.query(latest_sql, (key,))[0][0]
        if latest == revision:
            original = LearnTrainingRepository(self.owner)._gate_state(writer, key, epoch=epoch)
            if original is None or original[0] != revision:
                raise AuditIntegrityError("LEARN_VIEW_ORIGINAL_STATE_UNAVAILABLE")
            return original[1]
        # The existing decoder selects latest. For a pinned older cut, retain its
        # identical audit binding while selecting this exact original revision.
        rows = writer.query(
            row_sql,
            (key, revision, sequence),
        )
        if not rows or type(rows[0][0]) is not str:
            raise AuditIntegrityError("LEARN_VIEW_ORIGINAL_STATE_UNAVAILABLE")
        raw = rows[0][0].encode("ascii")
        payload = AuditLog(writer, self.clock).payload(sequence)
        if (
            payload.get(column) != key
            or payload.get(field + "_revision") != revision
            or canonical_bytes(payload.get(field)) != raw
        ):
            raise AuditIntegrityError("LEARN_VIEW_ORIGINAL_STATE_MISMATCH")
        return raw

    def _inputs(
        self, writer: WriterConnection, run_id: str, revision: int, cut: int
    ) -> tuple[tuple[LearningInputRef, ...], tuple[str, ...]]:
        rows = writer.query(
            "SELECT i.input_id,json_extract(a.payload_json,'$.input.source_event_id'),"
            "json_extract(a.payload_json,'$.input.source_sha256'),"
            "CASE WHEN length(CAST(json_extract(a.payload_json,"
            "'$.input.original_refs') AS BLOB))<=? "
            "THEN json_extract(a.payload_json,'$.input.original_refs') END,"
            "a.seq,a.row_hash,a.ts_utc_ns "
            "FROM learn_gate_state AS s JOIN json_each(s.state_json,'$.input_ids') AS r "
            "JOIN learn_gate_input AS i ON i.input_id=r.value "
            "JOIN audit_log AS a ON a.seq=i.audit_seq "
            "WHERE s.run_id=? AND s.revision=? AND a.seq<=? ORDER BY r.key LIMIT ?",
            (MAX_INPUT_REF_BYTES, run_id, revision, cut, MAX_INPUT_REFS + 1),
        )
        result = []
        for input_id, event_id, digest, refs_raw, sequence, row_hash, utc_ns in rows[
            :MAX_INPUT_REFS
        ]:
            if type(input_id) is not str:
                raise AuditIntegrityError("LEARN_VIEW_INPUT_METADATA_INVALID")
            refs = None
            if type(refs_raw) is str:
                value = loads_strict(refs_raw.encode("ascii"))
                if isinstance(value, list) and all(type(item) is str for item in value):
                    refs = tuple(value)
            result.append(
                LearningInputRef(
                    input_id,
                    _optional_text(event_id),
                    _optional_text(digest),
                    refs,
                    _audit((sequence, row_hash, utc_ns)),
                )
            )
        reasons = ("INPUT_REFS_PAGE_LIMIT",) if len(rows) > MAX_INPUT_REFS else ()
        return tuple(result), reasons

    def _adaptation(
        self, writer: WriterConnection
    ) -> tuple[
        AdaptSnapshot | None,
        LearningAuditRef | None,
        LearningAuditRef | None,
        int,
        tuple[str, ...],
    ]:
        control_rows = writer.query(
            "SELECT length(CAST(e.event_json AS BLOB)),a.seq,a.row_hash,a.ts_utc_ns "
            "FROM learn_adapt_event AS e JOIN audit_log AS a ON a.seq=e.audit_seq "
            "ORDER BY e.sequence DESC LIMIT 1"
        )
        control_audit = None
        size = 0
        if control_rows:
            event_size, sequence, row_hash, utc_ns = control_rows[0]
            if type(event_size) is not int:
                raise AuditIntegrityError("LEARN_VIEW_ADAPT_SIZE_INVALID")
            size = event_size
            control_audit = _audit((sequence, row_hash, utc_ns))
        pointer = writer.query(
            "SELECT c.value_json,a.seq,a.row_hash,a.ts_utc_ns FROM config AS c "
            "JOIN audit_log AS a ON a.seq=c.audit_seq WHERE c.key=? "
            "ORDER BY c.version DESC LIMIT 1",
            (ACTIVE_SET_KEY,),
        )
        audit = None
        if pointer:
            value, sequence, row_hash, utc_ns = pointer[0]
            if type(value) is not str:
                raise AuditIntegrityError("LEARN_VIEW_ADAPT_POINTER_INVALID")
            set_id = loads_strict(value.encode("ascii"))
            if type(set_id) is not str:
                raise AuditIntegrityError("LEARN_VIEW_ADAPT_POINTER_INVALID")
            sizes = writer.query(
                "SELECT length(CAST(manifest_json AS BLOB))+"
                "COALESCE(length(CAST(rule_version_json AS BLOB)),0) "
                "FROM learn_adapt_set WHERE adapt_set_id=?",
                (set_id,),
            )
            if not sizes:
                return (
                    None,
                    _audit((sequence, row_hash, utc_ns)),
                    control_audit,
                    0,
                    ("ADAPT_CURRENT_SET_UNAVAILABLE",),
                )
            observed_size = sizes[0][0]
            if type(observed_size) is not int:
                raise AuditIntegrityError("LEARN_VIEW_ADAPT_SIZE_INVALID")
            size += observed_size
            audit = _audit((sequence, row_hash, utc_ns))
        if size > MAX_ROW_BYTES:
            return None, audit, control_audit, 0, ("ADAPT_CURRENT_PAYLOAD_BUDGET",)
        snapshot = LearnAdaptRepository(self.owner)._capture(writer)
        missing: tuple[str, ...] = ()
        if snapshot.manifest is None:
            missing = ("ADAPT_CURRENT_MANIFEST_UNAVAILABLE",)
        elif not snapshot.rule_versions:
            missing = ("ADAPT_CURRENT_RULES_UNAVAILABLE",)
        return snapshot, audit, control_audit, size, missing

    def page(
        self,
        *,
        deadline_ns: int,
        after_run_id: str = "",
        gate_audit_highwater: int | None = None,
        limit: int = MAX_ROWS,
    ) -> StoredLearningPage:
        if type(limit) is not int or not 1 <= limit <= MAX_ROWS or type(after_run_id) is not str:
            raise RepositoryError("LEARN_VIEW_PAGE_REFUSED")
        if gate_audit_highwater is not None and (
            type(gate_audit_highwater) is not int or gate_audit_highwater < 0
        ):
            raise RepositoryError("LEARN_VIEW_AUDIT_CUT_REFUSED")

        def read(writer: WriterConnection) -> StoredLearningPage:
            self._deadline(deadline_ns)
            if writer.transaction_active:
                raise RepositoryError("LEARN_VIEW_COMMITTED_ROWS_REQUIRED")
            parent = writer._active_read_budget() is not None
            transaction = nullcontext() if parent else writer.transaction()
            budget = (
                writer.narrow_read_budget(lambda: self._deadline(deadline_ns))
                if parent
                else writer.read_budget(lambda: self._deadline(deadline_ns))
            )
            with transaction, budget:
                check = writer.check_read_budget
                check()
                AuditLog(writer, self.clock, abort_check=check).verify_new()
                captured = self.clock.now_utc_ns()
                if type(captured) is not int or captured < 0:
                    raise RepositoryError("LEARN_VIEW_CORE_UTC_UNAVAILABLE")
                observed = writer.query("SELECT COALESCE(MAX(audit_seq),0) FROM learn_gate_state")[
                    0
                ][0]
                if type(observed) is not int:
                    raise AuditIntegrityError("LEARN_VIEW_AUDIT_CUT_INVALID")
                cut = observed if gate_audit_highwater is None else gate_audit_highwater
                if cut > observed:
                    raise RepositoryError("LEARN_VIEW_AUDIT_CUT_UNAVAILABLE")
                adaptation, pointer_audit, control_audit, used, reasons = self._adaptation(writer)
                used += 1024  # Page and current-adaptation metadata allocation.
                metadata = writer.query(
                    "SELECT s.run_id,s.revision,s.audit_seq,a.row_hash,a.ts_utc_ns,"
                    "length(CAST(s.state_json AS BLOB)),"
                    "json_extract(a.payload_json,'$.run.proposal_id'),"
                    "json_extract(a.payload_json,'$.run.prereg.lineage_id'),"
                    "json_extract(a.payload_json,'$.run.variant_ref'),"
                    "json_extract(a.payload_json,'$.run.stage.stage'),"
                    "json_extract(a.payload_json,'$.run.status'),"
                    "json_extract(a.payload_json,'$.epoch_key'),"
                    "json_extract(a.payload_json,'$.operation_id'),"
                    "length(CAST(o.result_json AS BLOB)) "
                    "FROM learn_gate_state AS s JOIN audit_log AS a ON a.seq=s.audit_seq "
                    "LEFT JOIN learn_gate_operation AS o ON o.audit_seq=s.audit_seq "
                    "WHERE s.audit_seq<=? AND s.run_id>? AND NOT EXISTS "
                    "(SELECT 1 FROM learn_gate_state AS n WHERE n.run_id=s.run_id "
                    "AND n.audit_seq<=? AND n.revision>s.revision) "
                    "ORDER BY s.run_id LIMIT ?",
                    (cut, after_run_id, cut, limit + 1),
                )
                result = []
                cursor = after_run_id
                for row in metadata[:limit]:
                    check()
                    projected, cost = self._run(writer, row, cut, MAX_PAGE_BYTES - used)
                    if projected is None:
                        reasons = (*reasons, "PAGE_PAYLOAD_BUDGET")
                        break
                    result.append(projected)
                    used += cost
                    cursor = projected.run_id
                check()
                return StoredLearningPage(
                    tuple(result),
                    cursor,
                    len(metadata) > len(result),
                    len(result),
                    cut,
                    captured,
                    used,
                    adaptation,
                    pointer_audit,
                    control_audit,
                    reasons,
                )

        result = self.owner.call(read)
        self._deadline(deadline_ns)
        return result

    def _run(
        self, writer: WriterConnection, row: Row, cut: int, available: int
    ) -> tuple[StoredLearningRun | None, int]:
        run_id, revision, sequence, row_hash, utc_ns, size, *fields = row
        proposal, lineage, variant, stage, status, epoch_key, operation_id, result_size = fields
        if type(run_id) is not str or type(revision) is not int or type(size) is not int:
            raise AuditIntegrityError("LEARN_VIEW_RUN_METADATA_INVALID")
        audit = _audit((sequence, row_hash, utc_ns))
        header = 512 + len(canonical_bytes(fields)) + len(run_id.encode("utf-8"))
        epoch_rows = (
            []
            if type(epoch_key) is not str
            else writer.query(
                "SELECT e.revision,e.audit_seq,a.row_hash,a.ts_utc_ns,"
                "length(CAST(e.state_json AS BLOB)) FROM learn_gate_epoch AS e "
                "JOIN audit_log AS a ON a.seq=e.audit_seq WHERE e.epoch_key=? AND e.audit_seq<=? "
                "ORDER BY e.revision DESC LIMIT 1",
                (epoch_key, cut),
            )
        )
        epoch_revision, epoch_audit, epoch_size = None, None, 0
        if epoch_rows:
            er, es, eh, et, ez = epoch_rows[0]
            if type(er) is not int or type(ez) is not int:
                raise AuditIntegrityError("LEARN_VIEW_EPOCH_METADATA_INVALID")
            epoch_revision, epoch_audit, epoch_size = er, _audit((es, eh, et)), ez
        source_size = size + epoch_size + (result_size if type(result_size) is int else 0)
        reasons: tuple[str, ...] = ()
        run_json = result_json = epoch_json = None
        inputs: tuple[LearningInputRef, ...] = ()
        if header + source_size > MAX_ROW_BYTES:
            reasons = ("RUN_PAYLOAD_BUDGET",)
            cost = header
        else:
            cost = header + source_size
            if cost > available:
                return None, 0
            run_json = self._state(writer, run_id, revision, audit.sequence, epoch=False)
            if epoch_audit is not None and epoch_revision is not None and type(epoch_key) is str:
                epoch_json = self._state(
                    writer, epoch_key, epoch_revision, epoch_audit.sequence, epoch=True
                )
            else:
                reasons = ("ORIGINAL_EPOCH_UNAVAILABLE",)
            if type(operation_id) is str:
                operation = LearnTrainingRepository(self.owner)._gate_operation(
                    writer, operation_id
                )
                if operation is not None:
                    result_json = operation[1]
            inputs, input_reasons = self._inputs(writer, run_id, revision, cut)
            reasons = (*reasons, *input_reasons)
            input_bytes = sum(
                len(
                    canonical_bytes(
                        {
                            "id": item.input_id,
                            "event": item.source_event_id,
                            "hash": item.source_sha256,
                            "refs": item.original_refs,
                        }
                    )
                )
                + 192
                for item in inputs
            )
            cost += input_bytes
            if cost > MAX_ROW_BYTES:
                run_json = result_json = epoch_json = None
                inputs = ()
                reasons = ("RUN_PAYLOAD_BUDGET",)
                cost = header
        if cost > available:
            return None, 0
        return StoredLearningRun(
            run_id,
            revision,
            _optional_text(proposal),
            _optional_text(lineage),
            _optional_text(variant),
            _optional_text(stage),
            _optional_text(status),
            audit,
            run_json,
            result_json,
            _optional_text(epoch_key),
            epoch_revision,
            epoch_json,
            epoch_audit,
            inputs,
            reasons,
        ), cost
