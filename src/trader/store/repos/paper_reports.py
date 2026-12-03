"""Original Core FULL AuditLog publication for PAPER/first-LIVE DATA only.

The injected existing WriterThread owns the database, SQL policy and lifetime.
No table, financial writer, result engine, gate or assignment is created here.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.store.audit_db import AuditContext, AuditLog
from trader.store.settings import SynchronousMode
from trader_domain.first_live_evidence import FirstLiveMode
from trader_domain.paper_report import PAPER_GATE_EVALUATED_V1, PaperGateReceipt
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock
    from trader_domain.first_live_evidence import FirstLiveEvidenceArtifact
    from trader_domain.paper_report import PaperGateArtifact


@dataclass(frozen=True, slots=True)
class _ReportAppend:
    action: str
    artifact_id: str
    payload: dict[str, object]
    context: AuditContext
    deadline_message: str


async def _settle_report_append(
    task: asyncio.Task[PaperGateReceipt],
) -> tuple[PaperGateReceipt, asyncio.CancelledError | None]:
    interrupted: asyncio.CancelledError | None = None
    while True:
        try:
            result = await asyncio.shield(task)
        except asyncio.CancelledError as error:
            if task.cancelled():
                raise
            interrupted = error if interrupted is None else interrupted
        except BaseException as error:
            if interrupted is not None:
                raise BaseExceptionGroup(
                    "PAPER publication interruption and original writer failure",
                    [interrupted, error],
                ) from None
            raise
        else:
            return result, interrupted


class PaperReportsRepository:
    """One caller-owned publication state over one borrowed original Core owner."""

    def __init__(self, owner: WriterThread, *, actor: str) -> None:
        if (
            owner.settings.path.name != "core.db"
            or owner.settings.synchronous is not SynchronousMode.FULL
        ):
            raise ValueError("PAPER report DATA requires the original Core FULL writer")
        self._owner = owner
        self._paper_context = AuditContext(actor, "PAPER_GATE", RiskBook.PAPER)
        self._first_context = AuditContext(actor, "FIRST_LIVE_EVIDENCE")
        self._pending: asyncio.Task[PaperGateReceipt] | None = None
        self._receipt: PaperGateReceipt | None = None
        self._error: BaseException | None = None

    @property
    def clock(self) -> Clock:
        return self._owner.clock

    @property
    def pending(self) -> bool:
        return self._pending is not None

    @property
    def receipt(self) -> PaperGateReceipt | None:
        return self._receipt

    @property
    def error(self) -> BaseException | None:
        return self._error

    async def append_paper_gate(
        self, artifact: PaperGateArtifact, *, deadline_ns: int
    ) -> PaperGateReceipt:
        command = _ReportAppend(
            PAPER_GATE_EVALUATED_V1,
            artifact.artifact_id,
            artifact.payload(),
            self._paper_context,
            "original PAPER report publication deadline expired",
        )
        return await self._append(command, deadline_ns=deadline_ns)

    async def append_first_live(
        self, artifact: FirstLiveEvidenceArtifact, *, deadline_ns: int
    ) -> PaperGateReceipt:
        context = AuditContext(
            self._first_context.actor,
            self._first_context.component,
            RiskBook.PAPER if artifact.mode is FirstLiveMode.SHADOW else None,
        )
        command = _ReportAppend(
            artifact.kind,
            artifact.artifact_id,
            artifact.payload(),
            context,
            "original first-LIVE evidence deadline expired",
        )
        return await self._append(command, deadline_ns=deadline_ns)

    async def _append(self, command: _ReportAppend, *, deadline_ns: int) -> PaperGateReceipt:
        def check() -> None:
            if type(deadline_ns) is not int or self.clock.monotonic_ns() >= deadline_ns:
                raise TimeoutError(command.deadline_message)

        check()
        if self.pending:
            raise RuntimeError("one original PAPER report append is already in flight")

        def operation(writer: WriterConnection) -> PaperGateReceipt:
            check()
            audit = AuditLog(writer, self._owner.clock)
            # This is the existing original Writer H capability: admission,
            # SQL/progress and the final adjacent pre-COMMIT check use SAME H.
            with writer.transaction(check=check):
                check()
                head = audit.append_pending(command.action, command.payload, command.context)
                rows = writer.query(
                    "SELECT payload_hash FROM audit_log WHERE seq=?", (head.sequence,)
                )
                digest = rows[0][0]
                if type(digest) is not str:
                    raise TypeError("original AuditLog payload hash is unavailable")
                receipt = PaperGateReceipt(
                    artifact_id=command.artifact_id,
                    audit_sequence=head.sequence,
                    payload_sha256=digest,
                )
                check()
            return receipt

        task = asyncio.create_task(self._owner.run(operation))
        self._pending = task
        interrupted: asyncio.CancelledError | None = None
        try:
            result, interrupted = await _settle_report_append(task)
            # No late-H refusal between actual FULL ACK and receipt installation.
            self._receipt = result
        except BaseException as error:
            self._error = error
            raise
        finally:
            self._pending = None
        if interrupted is not None:
            raise interrupted
        return result
