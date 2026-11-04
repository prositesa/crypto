from pathlib import Path
base=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-financial-async-owner-20261104')
b=base/'split-goals/financial-facade-v1/files'
old=(base/'files/src/trader/sys/service/financial_owner.py').read_text(encoding='utf-8')
imports=old[old.index('# ruff:'):old.index('\n\ndef _observe')]
imports=imports.replace('import asyncio\nfrom concurrent.futures import Future, ThreadPoolExecutor\n','').replace('from typing import TYPE_CHECKING','from typing import TYPE_CHECKING')
imports=imports.replace('from trader.sys.service.oms_publication import NativeOmsPublication\n','from trader.sys.service.oms_publication import NativeOmsPublication\nfrom trader.sys.service.retained_job import RetainedJob\n')
init=old[old.index('class FinancialOwner:'):old.index('        self._loop, self._collect_lock')]
init+='''        self._jobs = RetainedJob[FinancialResult](self._clock, wait_ms=wait)
        self._check()

'''
check=old[old.index('    def _check(self)'):old.index('    def _seconds')]
check=check.replace('            or type(self._writer) is not WriterThread\n','''            or type(self._jobs) is not RetainedJob
            or self._jobs._clock is not self._clock
            or self._jobs._wait_ms != self._wait_ms
            or type(self._writer) is not WriterThread
''')
methods='''    def _invoke(self, operation: Callable[[], FinancialResult]) -> FinancialResult:
        self._check()
        return operation()  # Original complete native lock→writer→root publication.

    async def fill(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence, *, deadline_ns: int
    ) -> FillTransition:
        self._check()
        self._jobs.start(
            lambda: self._invoke(lambda: self._operations[0](key, order, evidence)),
            deadline_ns=deadline_ns,
        )
        result = await self._jobs.collect(deadline_ns=deadline_ns)
        if not isinstance(result, FillTransition):
            raise TypeError("FINANCIAL_FILL_COMPLETION_UNAVAILABLE")
        return result

    async def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence,
        *, deadline_ns: int,
    ) -> OrderOutcomeTransition:
        self._check()
        self._jobs.start(
            lambda: self._invoke(lambda: self._operations[1](key, order, evidence)),
            deadline_ns=deadline_ns,
        )
        result = await self._jobs.collect(deadline_ns=deadline_ns)
        if not isinstance(result, OrderOutcomeTransition):
            raise TypeError("FINANCIAL_OUTCOME_COMPLETION_UNAVAILABLE")
        return result

    async def close(self, *, deadline_ns: int) -> FinancialResult | None:
        return await self._jobs.close(deadline_ns=deadline_ns)

    async def quiesce(self) -> FinancialResult | None:
        """For a retained before-disposal task; does not authenticate an Engine lease."""
        return await self._jobs.quiesce()

    @property
    def pending(self) -> bool:
        return self._jobs.pending

    @property
    def uncollected(self) -> bool:
        return self._jobs.uncollected

    @property
    def last_error(self) -> str | None:
        return self._jobs.last_error

    @property
    def release_ready(self) -> bool:
        return self._jobs.release_ready
'''
source='''"""SAME native financial owner facade over RetainedJob; no financial policy or seals.

Keep borrowed Store/financial/publication alive until release_ready. An outer
retained cleanup task may await quiesce before Store disposal. Raw deadlines are
trusted composition DATA, not authenticated shim leases; Engine/Stack wiring,
loop/process recovery and physical pool reap remain separate prerequisites.
"""

'''+imports+'\n\n'+init+check+methods
p=b/'src/trader/sys/service/financial_owner.py';p.parent.mkdir(parents=True,exist_ok=True);assert not p.exists();p.write_bytes(source.encode('utf-8'))
old=(base/'files/tests/unit/service/test_financial_owner.py').read_text(encoding='utf-8')
header=old[:old.index('def assert_empty(')]
header=header.replace('from concurrent.futures import ThreadPoolExecutor\n','').replace('from trader.execution.oms import FillTransition, OmsConflictError, OrderOutcomeTransition','from trader.execution.oms import OmsConflictError').replace('from trader_domain.exchange_models import OrderStatus\n','').replace('from trader_domain.exec_machine import OrderState\n','').replace('    from tests.unit.execution.test_native_oms_outcome import NativeFillRig\n','').replace('    from trader.store.connection import WriterConnection\n','').replace('    from trader_domain.exec_machine import OrderEvidence\n','')
header=header.replace('from tests.unit.execution.test_order_table import native\n','')
t=header+'''def assert_empty(owner: FinancialOwner) -> None:
    assert not owner.uncollected
    assert not owner.pending
'''+old[old.index('\n\ndef test_worker_failure'):]
t=t.replace('owner._pool','owner._jobs._pool').replace('FINANCIAL_DEADLINE_EXPIRED','RETAINED_DEADLINE_EXPIRED')
t+='''

@pytest.mark.parametrize("foreign", ["store", "financial", "publication"])
def test_facade_refuses_actual_foreign_native_owner_without_any_financial_effect(
    tmp_path: Path, foreign: str,
) -> None:
    config = settings(tmp_path, 2000)
    other_path = tmp_path / "other"
    other_path.mkdir(mode=0o700)
    with native_fill_rig(native_directory(tmp_path)) as current, native_fill_rig(other_path) as other:
        before = financial_count(current), financial_count(other)

        async def case() -> None:
            with pytest.raises(ValueError, match="FINANCIAL_BORROWED_BINDING_CHANGED"):
                FinancialOwner(
                    config,
                    other.risk.runtime if foreign == "store" else current.risk.runtime,
                    other.risk.durable if foreign == "financial" else current.risk.durable,
                    other.publisher if foreign == "publication" else current.publisher,
                )

        asyncio.run(case())
        assert (financial_count(current), financial_count(other)) == before
        assert fill_count(current.fill) == fill_count(other.fill) == 0
        assert_current(current)
        assert_current(other)
'''
q=b/'tests/unit/service/test_financial_owner.py';q.parent.mkdir(parents=True,exist_ok=True);assert not q.exists();q.write_bytes(t.encode('utf-8'))
# Private immutable input captures: facade verifies identity without native writer I/O.
a=base/'split-goals/retained-job-v1/files/src/trader/sys/service/retained_job.py'
t=a.read_text(encoding='utf-8').replace('self.clock, self.wait_ms = clock, wait_ms','self._clock, self._wait_ms = clock, wait_ms').replace('self.clock.monotonic_ns()','self._clock.monotonic_ns()').replace('self.wait_ms *','self._wait_ms *')
a.write_bytes(t.encode('utf-8'))
print('B facade and tests written; all original ee170 bytes preserved')
