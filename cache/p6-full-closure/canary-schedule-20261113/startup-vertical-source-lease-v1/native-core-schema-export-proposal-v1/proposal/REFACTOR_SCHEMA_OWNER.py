from pathlib import Path
import ast
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal')
p=P/'target/src/trader/sys/service/admin_reads.py';s=p.read_text(encoding='utf-8')
start=s.index('class SchemaReads:');end=s.index('class StoreAdminReads:')
old=s[start:end];table=old[old.index('_SCHEMA_RESULT_STAGE ='):]
new='''class SchemaReads:
    """Same-runtime schema observations and their retained native retirement."""

    def __init__(self, runtime: ExecutionStoreRuntime) -> None:
        proof = _SCHEMA_CHECK_ORIGIN
        if (
            _SCHEMA_CHECK is not proof
            or _schema_operations_current is not proof[0]
            or proof[0].__code__ is not proof[1]
            or proof[0].__globals__ is not proof[2]
            or proof[0].__closure__ is not proof[3]
            or not proof[0]()
            or type(runtime) is not ExecutionStoreRuntime
        ):
            raise AdminReadError("SCHEMA_DEFINITION_CHANGED")
        context = runtime.schema_read_context()
        if context is None:
            raise AdminReadError("SCHEMA_CORE_OWNER_REQUIRED")
        self.runtime, self.core_owner = runtime, context[1]
        self._context = context
        self._admission = asyncio.Lock()
        self._closed = self._failed = False
        self._job: RetainedJob[SchemaFact | None] | None = None
        self._cleanup: asyncio.Task[None] | None = None
        self._core_task: asyncio.Task[SchemaFact | None] | None = None

    def _previous_retired(self) -> bool:
        if self._core_task is not None:
            if not self._core_task.done():
                return False
            self._failed |= self._core_task.cancelled() or self._core_task.exception() is not None
            self._core_task = None
        if self._cleanup is not None:
            if not self._cleanup.done():
                return False
            self._failed |= self._cleanup.cancelled() or self._cleanup.exception() is not None
            self._failed |= self._job is None or not self._job.physical_reaped
            if not self._failed:
                self._job = self._cleanup = None
        return not self._failed

    def _check_context(self, started: int, deadline: int) -> None:
        clock, owner, market, generation, budget = self._context
        current = self.runtime.schema_read_context()
        now = clock.monotonic_ns()
        if (
            current is None
            or current[0] is not clock
            or current[1] is not owner
            or current[2] is not market
            or current[3] is not generation
            or current[4] != budget
            or market is None
            or self._closed
            or type(now) is not int
            or not started <= now < deadline
        ):
            raise AdminReadError("SCHEMA_READ_CONTEXT_REVOKED")

    async def _market(self, deadline: int) -> SchemaFact | None:
        clock, _owner, _market, _generation, budget = self._context
        job = RetainedJob[SchemaFact | None](clock, wait_ms=budget)
        self._job = job
        try:
            job.start(self.runtime.market_schema_fact, deadline_ns=deadline)
            result = await job.collect(deadline_ns=deadline)
            self._cleanup = asyncio.create_task(job.reap())
            await asyncio.shield(self._cleanup)
            self._job = self._cleanup = None
            return result
        finally:
            if self._job is not None and self._cleanup is None:
                # Result timeout/cancellation leaves one actual native cleanup
                # retained. No late result is recycled into another request.
                self._cleanup = asyncio.create_task(self._job.reap())

    async def _pair(self, started: int, deadline: int) -> tuple[SchemaFact, SchemaFact] | None:
        core_fact: SchemaFact | None = None
        market_fact: SchemaFact | None = None
        for stage in range(_SCHEMA_STAGE_COUNT):
            proof = _SCHEMA_CHECK_ORIGIN
            if (
                _SCHEMA_CHECK is not proof
                or _schema_operations_current is not proof[0]
                or proof[0].__code__ is not proof[1]
                or proof[0].__globals__ is not proof[2]
                or proof[0].__closure__ is not proof[3]
                or not proof[0]()
            ):
                return None
            self._check_context(started, deadline)
            if stage == 0:
                self._core_task = asyncio.create_task(
                    self.runtime.read_core_schema(deadline_ns=deadline)
                )
                core_fact = await asyncio.shield(self._core_task)
                self._core_task = None
                if core_fact is None:
                    return None
            elif stage == 1:
                market_fact = await self._market(deadline)
        if (
            type(core_fact) is not SchemaFact
            or core_fact.database_name != "core.db"
            or type(market_fact) is not SchemaFact
            or market_fact.database_name != "market.db"
        ):
            return None
        return core_fact, market_fact

    async def read(self) -> tuple[SchemaFact, SchemaFact] | None:
        proof = _SCHEMA_CHECK_ORIGIN
        if (
            _SCHEMA_CHECK is not proof
            or _schema_operations_current is not proof[0]
            or proof[0].__code__ is not proof[1]
            or proof[0].__globals__ is not proof[2]
            or proof[0].__closure__ is not proof[3]
            or not proof[0]()
            or self._closed
            or self._failed
            or self._admission.locked()
        ):
            return None
        async with self._admission:
            if not self._previous_retired():
                return None
            clock, _owner, _market, _generation, budget = self._context
            started = clock.monotonic_ns()
            if type(started) is not int or started < 0:
                return None
            try:
                return await self._pair(started, started + budget * NS_PER_MS)
            except (StoreError, MigrationError, WriterClosedError, TimeoutError, ValueError):
                return None

    async def reap(self) -> None:
        self._closed = True
        if self._core_task is not None:
            try:
                await asyncio.shield(self._core_task)
            except (StoreError, MigrationError, WriterClosedError, TimeoutError, ValueError):
                # An actual read refusal is not physical retirement failure:
                # the exact reader await has now finished, without data reuse.
                self._failed = True
            self._core_task = None
        if self._job is not None:
            if self._cleanup is None:
                self._cleanup = asyncio.create_task(self._job.reap())
            await asyncio.shield(self._cleanup)
            if not self._job.physical_reaped:
                raise AdminReadError("SCHEMA_RETIREMENT_UNCONFIRMED")
            self._job = self._cleanup = None


'''
s=s[:start]+new+s[end:]
# Move the new verb to a separate closed branch, leaving the old status body held.
tree=ast.parse(s);cl=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='StoreAdminReads');status=next(n for n in cl.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_status')
lines=s.splitlines(keepends=True);first=status.body[0];release=''.join(lines[first.lineno-1:first.end_lineno]);release=release.replace('        if isinstance(checked, ReleaseSchemasRequest) and self._schemas is not None:\n','        if self._schemas is not None:\n',1)
helper='    async def _schemas_status(self) -> ReadResult | None:\n'+release+'        return None\n\n'
firststart=sum(len(x) for x in lines[:first.lineno-1]);firstend=sum(len(x) for x in lines[:first.end_lineno]);s=s[:firststart]+s[firstend:]
pos=s.index('    async def _status(');s=s[:pos]+helper+s[pos:]
needle='    async def _read(self, checked: AdminRequest) -> ReadResult | None:\n';s=s.replace(needle,needle+'        if isinstance(checked, ReleaseSchemasRequest):\n            return await self._schemas_status()\n',1)
table=table.replace('_SCHEMA_RESULT_STAGE = 2','_SCHEMA_STAGE_COUNT = 3')
table=table.replace('("SchemaReads", SchemaReads, "read"),','("SchemaReads", SchemaReads, "__init__"),\n        ("SchemaReads", SchemaReads, "_previous_retired"),\n        ("SchemaReads", SchemaReads, "_check_context"),\n        ("SchemaReads", SchemaReads, "_market"),\n        ("SchemaReads", SchemaReads, "_pair"),\n        ("SchemaReads", SchemaReads, "read"),\n        ("StoreAdminReads", StoreAdminReads, "_schemas_status"),')
checker='''\n\ndef _schema_operations_current() -> bool:
    if _SCHEMA_OPERATIONS is not _SCHEMA_OPERATIONS_ORIGIN:
        return False
    return all(
        globals().get(binding) is kind
        and vars(kind).get(name) is operation
        and type(operation) is FunctionType
        and operation.__code__ is code
        and operation.__globals__ is namespace
        and operation.__closure__ is cells
        for binding, kind, name, operation, code, namespace, cells in _SCHEMA_OPERATIONS
    )


'''
s+=checker+table+'''\n_SCHEMA_CHECK = (
    _schema_operations_current,
    _schema_operations_current.__code__,
    _schema_operations_current.__globals__,
    _schema_operations_current.__closure__,
)
_SCHEMA_CHECK_ORIGIN = _SCHEMA_CHECK
'''
ast.parse(s);p.write_text(s,encoding='utf-8',newline='')
p=P/'target/src/trader/sys/service/admin_composition.py';s=p.read_text(encoding='utf-8')
block='''        try:
            await self._schemas.reap()
        except BaseException as error:
            failures.append(error)
'''
assert block in s;s=s.replace(block,'',1)
s=s.replace('        for job in self._jobs:\n','        retirees: tuple[SchemaReads | RetainedJob[object], ...] = (self._schemas, *self._jobs)\n        for job in retirees:\n',1)
ast.parse(s);p.write_text(s,encoding='utf-8',newline='')
print('Schema owner helpers preserve one result deadline; original retirement error collector reused. AST parse PASS')
