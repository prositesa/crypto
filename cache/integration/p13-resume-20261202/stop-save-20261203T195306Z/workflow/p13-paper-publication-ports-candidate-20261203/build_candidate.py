"""Pure Path/AST composition; never imports or executes the product or tests."""

import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO")
AUTHOR = ROOT / ".cache/integration/p13-resume-20261202"
OUT = Path(__file__).parent
BASE = "e0408e76672adbe88349354d9f8ebc47257a6bdd"
OLD_PATHS = (
    "src/trader/adapters/paper/runtime.py",
    "src/trader/adapters/paper/first_live.py",
    "tests/unit/paper/test_report_publication.py",
    "tests/unit/paper/test_first_live_publication.py",
    "tests/unit/paper/test_phase13_session.py",
)
NEW_PATHS = (
    "src/trader_domain/paper_publication.py",
    "src/trader/store/repos/paper_reports.py",
    "src/trader/sys/service/paper_reports.py",
    "tests/unit/store/test_paper_reports.py",
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("nonunique hunk: " + old[:100])
    return source.replace(old, new, 1)


def member(source, class_name, name):
    cls = next(node for node in ast.parse(source).body
               if isinstance(node, ast.ClassDef) and node.name == class_name)
    return next(node for node in cls.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)


def replace_member(source, class_name, name, text):
    node = member(source, class_name, name)
    lines = source.splitlines(keepends=True)
    start = sum(map(len, lines[:min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1]))
    end = sum(map(len, lines[:node.end_lineno]))
    return source[:start] + text + source[end:]


if set(OUT.iterdir()) != {Path(__file__)}:
    raise ValueError("candidate is not the newly owned builder-only directory")
for name in NEW_PATHS:
    if (AUTHOR / name).exists():
        raise ValueError("claimed absent path appeared: " + name)
old = {name: (AUTHOR / name).read_text(encoding="utf-8") for name in OLD_PATHS}
result = dict(old)

result[NEW_PATHS[0]] = '''"""Neutral original artifact/receipt publication ports; no Store or authority."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from trader_domain.clock import Clock
    from trader_domain.first_live_evidence import FirstLiveEvidenceArtifact
    from trader_domain.paper_report import PaperGateArtifact, PaperGateReceipt


class PaperPublicationState(Protocol):
    @property
    def clock(self) -> Clock: ...

    @property
    def pending(self) -> bool: ...

    @property
    def receipt(self) -> PaperGateReceipt | None: ...

    @property
    def error(self) -> BaseException | None: ...


class PaperGatePublicationWriter(PaperPublicationState, Protocol):
    async def append_paper_gate(
        self, artifact: PaperGateArtifact, *, deadline_ns: int
    ) -> PaperGateReceipt: ...


class FirstLivePublicationWriter(PaperPublicationState, Protocol):
    async def append_first_live(
        self, artifact: FirstLiveEvidenceArtifact, *, deadline_ns: int
    ) -> PaperGateReceipt: ...
'''

runtime = old[OLD_PATHS[0]]
runtime = runtime.replace("import asyncio\n", "")
runtime = runtime.replace("from trader.store.audit_db import AuditContext, AuditLog\n", "")
runtime = runtime.replace("from trader.store.settings import SynchronousMode\n", "")
runtime = runtime.replace("    from trader.store.connection import WriterConnection\n", "")
runtime = runtime.replace("    from trader.store.writer_thread import WriterThread\n", "")
runtime = once(runtime, "    from trader.adapters.paper.evidence import PaperEvidenceReport\n",
    "    from trader.adapters.paper.evidence import PaperEvidenceReport\n"
    "    from trader_domain.paper_publication import PaperGatePublicationWriter\n")
runtime = replace_member(runtime, "PaperGatePublisher", "__init__", '''    def __init__(
        self, view: PaperEvidenceView, writer: PaperGatePublicationWriter
    ) -> None:
        self._view, self._writer = view, writer
''')
for name, text in (
    ("pending", "self._writer.pending"),
    ("receipt", "self._writer.receipt"),
    ("error", "self._writer.error"),
):
    node = member(runtime, "PaperGatePublisher", name)
    header = ast.get_source_segment(runtime, node).splitlines()[0]
    runtime = replace_member(runtime, "PaperGatePublisher", name,
                             "    @property\n    " + header + "\n        return " + text + "\n")
runtime = once(runtime, "self._owner.clock.monotonic_ns()", "self._writer.clock.monotonic_ns()")
runtime = replace_member(runtime, "PaperGatePublisher", "publish", '''    async def publish(self, request: PaperGatePublication, *, deadline_ns: int) -> PaperGateReceipt:
        self._deadline(deadline_ns)
        if self.pending:
            raise RuntimeError("one original PAPER report append is already in flight")
        artifact = self.build(request, deadline_ns=deadline_ns)
        return await self._writer.append_paper_gate(artifact, deadline_ns=deadline_ns)
''')
result[OLD_PATHS[0]] = runtime

first = old[OLD_PATHS[1]]
first = first.replace("import asyncio\n", "")
first = first.replace("from trader.store.audit_db import AuditContext, AuditLog\n", "")
first = first.replace("from trader.store.repos.promotion import PromotionRepository\n", "")
first = first.replace("from trader.store.settings import SynchronousMode\n", "")
first = once(first, "from trader_domain.risk_intent import RiskBook, StrategyVersionId\n",
             "from trader_domain.risk_intent import StrategyVersionId\n")
first = once(first, "    from trader.store.connection import WriterConnection\n"
             "    from trader.store.writer_thread import WriterThread\n",
             "    from trader_domain.paper_publication import FirstLivePublicationWriter\n")
first = replace_member(first, "FirstLiveEvidencePublisher", "__init__", '''    def __init__(
        self,
        writer: FirstLivePublicationWriter,
        source: OriginalModeEvidenceSource | None,
        kernel: OriginalFirstLiveGate | None,
        *,
        stage_source: OriginalStageAssignmentSource | None,
    ) -> None:
        self._writer, self._source, self._kernel = writer, source, kernel
        self._stage_source = stage_source
        self._publishing = False
''')
for name, text in (("receipt", "self._writer.receipt"), ("error", "self._writer.error")):
    node = member(first, "FirstLiveEvidencePublisher", name)
    header = ast.get_source_segment(first, node).splitlines()[0]
    first = replace_member(first, "FirstLiveEvidencePublisher", name,
                           "    @property\n    " + header + "\n        return " + text + "\n")
first = once(first, "self._owner.clock.monotonic_ns()", "self._writer.clock.monotonic_ns()")
first = replace_member(first, "FirstLiveEvidencePublisher", "_publish", '''    async def _publish(
        self, request: FirstLivePublication, *, deadline_ns: int
    ) -> PaperGateReceipt:
        artifact = await self.build(request, deadline_ns=deadline_ns)
        return await self._writer.append_first_live(artifact, deadline_ns=deadline_ns)
''')
node = next(node for node in ast.parse(first).body
            if isinstance(node, ast.FunctionDef) and node.name == "original_first_live_publisher")
first = "".join(first.splitlines(keepends=True)[:node.lineno - 1]).rstrip() + "\n"
result[OLD_PATHS[1]] = first

result[NEW_PATHS[1]] = '''"""Original Core FULL AuditLog publication for PAPER/first-LIVE DATA only.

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
            PAPER_GATE_EVALUATED_V1, artifact.artifact_id, artifact.payload(),
            self._paper_context, "original PAPER report publication deadline expired",
        )
        return await self._append(command, deadline_ns=deadline_ns)

    async def append_first_live(
        self, artifact: FirstLiveEvidenceArtifact, *, deadline_ns: int
    ) -> PaperGateReceipt:
        context = AuditContext(
            self._first_context.actor, self._first_context.component,
            RiskBook.PAPER if artifact.mode is FirstLiveMode.SHADOW else None,
        )
        command = _ReportAppend(
            artifact.kind, artifact.artifact_id, artifact.payload(), context,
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
                    break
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
'''

result[NEW_PATHS[2]] = '''"""Core-owned composition of pure PAPER builders and the SAME FULL writer."""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.adapters.paper.first_live import FirstLiveEvidencePublisher, OriginalP16Gate
from trader.adapters.paper.runtime import PaperGatePublisher
from trader.store.repos.paper_reports import PaperReportsRepository
from trader.store.repos.promotion import PromotionRepository

if TYPE_CHECKING:
    from trader.adapters.paper.evidence import PaperEvidenceView
    from trader.adapters.paper.first_live import (
        OriginalFirstLiveGate,
        OriginalModeEvidenceSource,
        OriginalStageAssignmentSource,
    )
    from trader.store.writer_thread import WriterThread


def paper_gate_publisher(
    view: PaperEvidenceView, owner: WriterThread, *, actor: str
) -> PaperGatePublisher:
    return PaperGatePublisher(view, PaperReportsRepository(owner, actor=actor))


def first_live_evidence_publisher(
    owner: WriterThread,
    source: OriginalModeEvidenceSource | None,
    kernel: OriginalFirstLiveGate | None,
    *,
    stage_source: OriginalStageAssignmentSource | None,
    actor: str,
) -> FirstLiveEvidencePublisher:
    return FirstLiveEvidencePublisher(
        PaperReportsRepository(owner, actor=actor), source, kernel,
        stage_source=stage_source,
    )


def original_first_live_publisher(
    owner: WriterThread, source: OriginalModeEvidenceSource | None, *, actor: str
) -> FirstLiveEvidencePublisher:
    return first_live_evidence_publisher(
        owner, source, OriginalP16Gate(), stage_source=PromotionRepository(owner), actor=actor
    )
'''

report = old[OLD_PATHS[2]]
report = report.replace("return PaperGatePublisher(view, owner, actor=\"SYSTEM\")",
                        "return paper_gate_publisher(view, owner, actor=\"SYSTEM\")")
report = report.replace("runtime = PaperGatePublisher(view, owner, actor=\"SYSTEM\")",
                        "runtime = paper_gate_publisher(view, owner, actor=\"SYSTEM\")")
report = once(report, "from trader.store.writer_thread import WriterThread\n",
              "from trader.store.writer_thread import WriterThread\n"
              "from trader.sys.service.paper_reports import paper_gate_publisher\n")
result[OLD_PATHS[2]] = report

forward = old[OLD_PATHS[3]]
forward = once(forward, "    FirstLiveEvidencePublisher,\n", "")
forward = once(forward, "    original_first_live_publisher,\n", "")
forward = once(forward, "from trader.store.writer_thread import WriterClosedError, WriterThread\n",
               "from trader.store.writer_thread import WriterClosedError, WriterThread\n"
               "from trader.sys.service.paper_reports import (\n"
               "    first_live_evidence_publisher, original_first_live_publisher,\n)\n")
forward = forward.replace("publisher = FirstLiveEvidencePublisher(",
                          "publisher = first_live_evidence_publisher(")
result[OLD_PATHS[3]] = forward

session = old[OLD_PATHS[4]]
session = once(session, "publisher = PaperGatePublisher(view, owner, actor=\"SYSTEM\")",
               "publisher = paper_gate_publisher(view, owner, actor=\"SYSTEM\")")
session = once(session, "from trader.store.writer_thread import WriterThread\n",
               "from trader.store.writer_thread import WriterThread\n"
               "from trader.sys.service.paper_reports import paper_gate_publisher\n")
# Drop the no-longer-called class if it has no remaining annotation use.
for pattern in ("PaperGatePublication, PaperGatePublisher", "PaperGatePublisher, PaperGatePublication"):
    session = session.replace(pattern, "PaperGatePublication")
result[OLD_PATHS[4]] = session

for name, source in result.items():
    if name.startswith("src/trader/adapters/"):
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(("trader.store", "trader.sys.service")):
                raise ValueError("adapter still imports Core: " + name)
    compile(ast.parse(source, filename=name), name, "exec")

# Existing evidence construction and kernels must not be rewritten by this move.
for name, class_name, methods in (
    (OLD_PATHS[0], "PaperGatePublisher", ("build",)),
    (OLD_PATHS[1], "FirstLiveEvidencePublisher", ("build", "publish", "pending")),
    (OLD_PATHS[1], "OriginalP16Gate", ("evaluate",)),
):
    for method in methods:
        if ast.dump(member(old[name], class_name, method), include_attributes=False) != ast.dump(member(result[name], class_name, method), include_attributes=False):
            raise ValueError("pure builder/kernel changed: " + class_name + "." + method)

for name, source in result.items():
    p = OUT / "after" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(source.encode())
    if name in old:
        p = OUT / "before" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(old[name].encode())
print(json.dumps({"base": BASE, "written": list(result), "compile": "PASS", "build_kernel_AST": "EXACT", "direct_test": "PENDING_NEXT_OWNED_STEP"}, indent=2))
