"""Original Store FULL/CAS journal for conditional PAPER plans.

These records are lifecycle evidence, never reconstructed risk approvals. The
pending writer method permits the P5 owner to include the fire event in actual
TX1; a separate append is not evidence that L1's two-fsync path is integrated.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.store.migrate import require_full
from trader_domain.plan_records import ExecutionPlanRecord

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread


class PlanConflictError(ValueError):
    pass


class PlanRepository:
    def __init__(self, owner: WriterThread) -> None:
        self.owner = owner

    @staticmethod
    def append_pending(
        writer: WriterConnection, previous_revision: int | None, record: ExecutionPlanRecord
    ) -> None:
        """Join the caller's existing transaction; never BEGIN/COMMIT or perform I/O elsewhere."""
        require_full(writer)
        if not writer.transaction_active:
            raise PlanConflictError("PLAN_EVENT_REQUIRES_ORIGINAL_TRANSACTION")
        raw, request = record.canonical_bytes(), record.request.canonical_bytes()
        rows = writer.query(
            'SELECT revision,request_json,record_json FROM "plan" WHERE plan_id=?',
            (record.plan_id,),
        )
        if rows and rows[0][0] == record.revision and rows[0][2] == raw:
            return
        if record.revision != (0 if previous_revision is None else previous_revision + 1):
            raise PlanConflictError("PLAN_REVISION_REFUSED")
        if previous_revision is None:
            if rows:
                raise PlanConflictError("PLAN_ALREADY_EXISTS")
            writer.execute(
                'INSERT INTO "plan" (plan_id,book,revision,status,'
                "request_json,record_json,observed_utc_ns) "
                "VALUES (?,?,?,?,?,?,?)",
                (
                    record.plan_id,
                    record.request.template.book.value,
                    record.revision,
                    record.status.value,
                    request,
                    raw,
                    record.observed_utc_ns,
                ),
            )
        else:
            if not rows or rows[0][0] != previous_revision or rows[0][1] != request:
                raise PlanConflictError("PLAN_CAS_OR_ORIGINAL_REQUEST_CHANGED")
            changed = writer.execute(
                'UPDATE "plan" SET revision=?,status=?,record_json=?,observed_utc_ns=? '
                "WHERE plan_id=? AND revision=?",
                (
                    record.revision,
                    record.status.value,
                    raw,
                    record.observed_utc_ns,
                    record.plan_id,
                    previous_revision,
                ),
            )
            if changed.rowcount != 1:
                raise PlanConflictError("PLAN_CAS_LOST")
        writer.execute(
            'INSERT INTO "plan_event" (plan_id,revision,status,reason,record_json,observed_utc_ns) '
            "VALUES (?,?,?,?,?,?)",
            (
                record.plan_id,
                record.revision,
                record.status.value,
                record.reason,
                raw,
                record.observed_utc_ns,
            ),
        )

    async def compare_and_append(
        self, previous_revision: int | None, record: ExecutionPlanRecord
    ) -> None:
        # The original WriterThread owns its SQLite handle and cancellation retirement.
        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                self.append_pending(writer, previous_revision, record)

        await self.owner.run(write)

    async def load(self, *, max_records: int) -> tuple[ExecutionPlanRecord, ...]:
        if type(max_records) is not int or max_records <= 0:
            raise ValueError("PLAN_RECOVERY_ALLOCATION_REQUIRED")

        def read(writer: WriterConnection) -> tuple[ExecutionPlanRecord, ...]:
            require_full(writer)
            rows = writer.query(
                'SELECT record_json FROM "plan" ORDER BY plan_id LIMIT ?', (max_records + 1,)
            )
            if len(rows) > max_records:
                raise PlanConflictError("PLAN_RECOVERY_ALLOCATION_EXHAUSTED")
            result = []
            for row in rows:
                if not isinstance(row[0], bytes):
                    raise PlanConflictError("PLAN_RECORD_BYTES_REQUIRED")
                result.append(ExecutionPlanRecord.from_bytes(row[0]))
            return tuple(result)

        return await self.owner.run(read)
