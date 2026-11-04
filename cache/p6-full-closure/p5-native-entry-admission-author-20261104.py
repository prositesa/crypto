from pathlib import Path
import hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-native-entry-admission-20261104';assert not out.exists();out.mkdir()
names=['src/trader/execution/engine.py','src/trader/risk/engine.py','src/trader/risk/prepared.py','src/trader/risk/durable_repository.py','src/trader/risk/memory_store.py','src/trader/sys/service/entry_publication.py','src/trader/store/runtime.py','src/trader/store/writer_thread.py','src/trader/store/repos/risk_publication.py','tests/unit/execution/test_native_tx1.py','tests/unit/execution/test_reservations_handoff.py','.cache/p5-design/PLAN.md','docs/spec/RULES-PRECEDENCE.md','docs/RISK_PORTFOLIO.md','pyproject.toml']
pins={}
for name in names:
    raw=(root/name).read_bytes();p=out/'original-inputs'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);pins[name]=hashlib.sha256(raw).hexdigest()
assert pins['.cache/p5-design/PLAN.md'].startswith('a370')
(out/'PREFLIGHT.json').write_bytes((json.dumps({'claim':'ROOT c7975cd26, native_ej_existing, win-naji; NEW entry_admission.py + NEW test only, before code','effective_scope':'Existing P5a370 E4/E11/E17 AM3/AM5; same actual prepare_entry context/task/thread/book lease and NativeEntryPublication, no evaluate/forging/offload/network/authority','projection':'Original refusal first reason per Engine._answered; actual CashBudgetRejected RiskCode reason else CALC_FAILURE per RiskEngine._settle; Stale CALC_FAILURE per RK14; native exceptions propagate. Initial refusal commits native None before yield because Engine never commits a refusal.','blocking_debt':'Original synchronous native prepare/check/TX1 writer waits remain potentially blocking; no whole finite Engine job or Stack/lifecycle solution claimed.','pins':pins},indent=2)+'\n').encode('utf-8'))
p=out/'files/src/trader/sys/service/entry_admission.py';p.parent.mkdir(parents=True,exist_ok=True)
p.write_bytes('''"""Actual entry admission for ExecEngine; original task/thread/book lease stays intact.

TX1 and native checks remain synchronous and may block; this bridge does not solve
whole-Engine finite waits. It sends nothing and grants no exchange/LIVE authority.
"""

# ruff: noqa: SLF001 -- Exact existing native owner pins, never a replacement lease.
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from trader.execution.engine import AdmittedEntry, EntryAdmission
from trader.risk.durable_repository import DurableRiskRepository, native_method_matches
from trader.risk.engine import RiskEngine
from trader.risk.memory_store import CashBudgetRejected, InvalidCommit
from trader.risk.prepared import EntryCommitted, PreparedEntry
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.entry_publication import NativeEntryPublication
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_verdict import ApprovedOrderIntent

_ORIGINAL_PREPARE = RiskEngine.prepare_entry
_ORIGINAL_COMMIT = NativeEntryPublication.commit


class NativeAdmittedEntry(AdmittedEntry):
    def __init__(self, owner: NativeEntryAdmission, prepared: PreparedEntry) -> None:
        self._owner, self._prepared = owner, prepared
        self._closed = self._attempted = False
        self._failure: RiskCode | None = None

    def _check(self) -> None:
        self._owner._check()
        if self._closed:
            raise InvalidCommit("ENTRY_ADMISSION_CONTEXT_CLOSED")
        self._prepared._check(self._owner._repository)

    @property
    def approval(self) -> ApprovedOrderIntent | None:
        self._check()
        return self._prepared.answer.approval if self._failure is None else None

    @property
    def refusal(self) -> RiskCode | None:
        self._check()
        if self._failure is not None:
            return self._failure
        answer = self._prepared.answer
        if answer.approval is not None:
            return None
        codes = answer.verdict.reason_codes
        return codes[0] if codes else RiskCode.CALC_FAILURE

    def _publish(self, record: DispatchRecord | None) -> RiskCode | None:
        self._check()
        if self._attempted:
            raise InvalidCommit("ENTRY_ADMISSION_ALREADY_ATTEMPTED")
        self._attempted = True  # An exception is not permission to repeat an unknown commit.
        result = self._owner._commit(self._prepared, record)
        if isinstance(result, EntryCommitted):
            return None
        reason = result.reason if isinstance(result, CashBudgetRejected) else None
        self._failure = reason if isinstance(reason, RiskCode) else RiskCode.CALC_FAILURE
        return self._failure

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        return self._publish(record)


class NativeEntryAdmission(EntryAdmission):
    def __init__(
        self, store: ExecutionStoreRuntime, engine: RiskEngine, publication: NativeEntryPublication
    ) -> None:
        if (
            type(store) is not ExecutionStoreRuntime
            or type(engine) is not RiskEngine
            or type(publication) is not NativeEntryPublication
        ):
            raise InvalidCommit("ACTUAL_ENTRY_ADMISSION_OWNERS_REQUIRED")
        self._store, self._engine, self._publication = store, engine, publication
        self._repository, self._writer, self._clock = (
            engine._repository, publication._writer, store.clock
        )
        self._prepare, self._commit = engine.prepare_entry, publication.commit
        self._closed = False
        self._check()

    def _check(self) -> None:
        if (
            self._closed or self._store._closed
            or type(self._repository) is not DurableRiskRepository
            or type(self._writer) is not WriterThread or self._writer._closed
            or self._store._core is not self._writer
            or self._store.clock is not self._clock or self._writer.clock is not self._clock
            or self._engine._repository is not self._repository
            or self._publication._engine is not self._engine
            or self._publication._repository is not self._repository
            or self._publication._writer is not self._writer
            or self._publication._intents.owner is not self._writer
            or self._repository._store._writer is not self._writer
            or not native_method_matches(self._prepare, self._engine, _ORIGINAL_PREPARE)
            or not native_method_matches(self._commit, self._publication, _ORIGINAL_COMMIT)
        ):
            raise InvalidCommit("ENTRY_ADMISSION_CLOSED_OR_OWNER_CHANGED")

    @asynccontextmanager
    async def admit(self, intent: TradeIntent) -> AsyncIterator[NativeAdmittedEntry]:
        self._check()
        async with self._prepare(intent) as prepared:
            admitted = NativeAdmittedEntry(self, prepared)
            try:
                if admitted.approval is None:
                    admitted._publish(None)  # Original refusal audit; never a dispatch row.
                yield admitted
            finally:
                admitted._closed = True  # Original context retires the real prepared lease.

    def close(self) -> None:
        """Stop exposure/publication; active leases retire only as their contexts exit."""
        self._closed = True
'''.encode('utf-8'))
print('Actual source written cache-only')
