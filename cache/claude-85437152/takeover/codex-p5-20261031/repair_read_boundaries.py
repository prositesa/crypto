from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/project-status-remaining-dd262f';HERE=Path(__file__).resolve().parent/'e17-read-service-composition-20261031/native-boundary-repair-v1';HERE.mkdir(exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
names=['src/trader/store/repos/admin.py','src/trader/sys/service/admin_reads.py','tests/unit/service/test_admin_composition.py','tests/unit/service/test_admin_reads.py']
result_path=ROOT/'.cache/p5-read-compose1/P5-READ-COMPOSITION-FIRST22-AFFECTED-result.json';result=json.loads(result_path.read_text(encoding='utf-8'));report=result['summary']['steps']['pytest-B']['report'];assert report['outcomes']=={'failed':12,'passed':1422} and result['before']==result['after']==[]
claim=dict(format='p5.e17-read-boundaries-failed-native-remedy.v1',owner='ROOT01a187fc/win-naji',source_basis=subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,encoding='utf-8').strip(),before_CAS={n:sha(WORK/n) for n in names},existing_only=names,new_only=[],result_sha256=sha(result_path),raw_sha256=result['log_sha256'],actual_outcomes=report['outcomes'],scope='Move sqlite3 error translation to Store repository around the same owner.run; no SQL library in sys/service. Replace RiskState reconstruction with validation of ONLY native exposed readonly facts; no RiskState/WorkingLimits constructor/model_validate/model_copy or grant exception. Correct ONE HUMAN fixture DRAWDOWN to actual USER_STOP, assertions unchanged. Add genuine SQLite missing-table and unsafe native risk-fact regression controls. No cancellation/timeouts/defaults/authority change.',review='SAME independent P5 reviewer reopened earlier source CLOSED0 on these two actual architecture boundary findings. Original review and1422P12F retained, no upgrade or waivers.',native='Only failed/changed/affected selectors and new controls; original unrelated passes retained.',phase_closed=False)
(HERE/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
for n in names:
    p=HERE/'before'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((WORK/n).read_bytes())
p=WORK/names[0];s=p.read_text(encoding='utf-8');s=s.replace('from dataclasses import dataclass','import sqlite3\nfrom collections.abc import Callable\nfrom dataclasses import dataclass')
anchor='    async def orders(self, book: RiskBook, limit: int) -> ReadSnapshot[OrderRow]:\n'
helper='''    async def _read[T](self, operation: Callable[[WriterConnection], T]) -> T:
        try:
            return await self.owner.run(operation)
        except sqlite3.Error:
            raise AdminReadError("ADMIN_READ_DATABASE_UNAVAILABLE") from None

'''
assert s.count(anchor)==1;s=s.replace(anchor,helper+anchor);assert s.count('return await self.owner.run(read)')==3;s=s.replace('return await self.owner.run(read)','return await self._read(read)');p.write_text(s,encoding='utf-8',newline='\n')
p=WORK/names[1];s=p.read_text(encoding='utf-8');assert s.count('import sqlite3\n')==1;s=s.replace('import sqlite3\n','').replace('from trader.store.repos.native import model_copy\n','')
s=s.replace('from trader_domain.risk_intent import RiskBook','from trader_domain.risk_book import RiskScope\nfrom trader_domain.risk_intent import RiskBook\nfrom trader_domain.risk_scope import ScopeKind').replace('from trader_domain.risk_state import RiskState','from trader_domain.risk_state import DayLedger, RiskState, StateStatus, Trip\nfrom trader_domain.venues import VenueId')
anchor='def _risk(source: RiskReadPort) -> tuple[Row, ...] | None:\n'
helper='''def _risk_facts_are_native(state: RiskState) -> bool:
    """Read exposed facts only; rebuilding a state would also rebuild working limits."""
    if type(state) is not RiskState:
        return False
    scope, day = state.scope, state.day
    return (
        type(state.book) is RiskBook
        and type(scope) is RiskScope
        and type(scope.kind) is ScopeKind
        and (scope.venue is None or type(scope.venue) is VenueId)
        and ((scope.kind is ScopeKind.VENUE) == (scope.venue is not None))
        and type(state.durable) is bool
        and type(state.status) is StateStatus
        and type(day) is DayLedger
        and type(day.latched) is bool
        and type(state.trips) is tuple
        and all(type(trip) is Trip for trip in state.trips)
        and type(state.last_observed_ns) is int
        and state.last_observed_ns >= 0
    )


'''
assert s.count(anchor)==1;s=s.replace(anchor,helper+anchor)
old='''        if type(state) is not RiskState:
            raise AdminReadError("ADMIN_RISK_STATE_REFUSED")
        checked = model_copy(RiskState, state)'''
new='''        if not _risk_facts_are_native(state):
            raise AdminReadError("ADMIN_RISK_STATE_REFUSED")
        checked = state'''
assert s.count(old)==1;s=s.replace(old,new);assert s.count('            sqlite3.Error,\n')==1;s=s.replace('            sqlite3.Error,\n','');p.write_text(s,encoding='utf-8',newline='\n')
p=WORK/names[2];s=p.read_text(encoding='utf-8');assert s.count('trip=TripKind.DRAWDOWN,')==1;s=s.replace('trip=TripKind.DRAWDOWN,','trip=TripKind.USER_STOP,');p.write_text(s,encoding='utf-8',newline='\n')
p=WORK/names[3];s=p.read_text(encoding='utf-8');s+='''

@pytest.mark.parametrize(
    ("statement", "kind"),
    [('DROP TABLE "order"', "orders"), ("DROP TABLE fill", "fills"), ("DROP TABLE audit_log", "journal")],
)
def test_native_sqlite_read_failure_is_translated_only_by_store(
    owner: WriterThread, statement: str, kind: str
) -> None:
    owner.call(lambda writer: writer.execute(statement))
    repository = AdminReadRepository(owner)
    operations = {
        "orders": lambda: repository.orders(RiskBook.LIVE, 1),
        "fills": lambda: repository.fills(RiskBook.LIVE, 1),
        "journal": lambda: repository.journal(1),
    }
    with pytest.raises(AdminReadError, match="^ADMIN_READ_DATABASE_UNAVAILABLE$"):
        asyncio.run(operations[kind]())
    requests: dict[str, AdminRequest] = {
        "orders": orders(),
        "fills": fills(),
        "journal": JournalTailRequest(v=1, request_id="j", verb="journal.tail", limit=1),
    }
    assert read(StoreAdminReads(owner, timeout_ms=500), requests[kind]) is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("book", "LIVE"), ("scope", "AGGREGATE"), ("durable", "false"),
        ("status", "UNRESTORED"), ("day", "day"), ("trips", []),
        ("trips", (True,)), ("last_observed_ns", True), ("last_observed_ns", -1),
    ],
)
def test_risk_projection_refuses_unsafe_exposed_facts_without_rebuilding_working_limits(
    owner: WriterThread, field: str, value: object
) -> None:
    state = RiskState.start(
        book=RiskBook.LIVE, scope=RiskScope.aggregate(), equity=Decimal(100),
        durable=True, now_ns=owner.clock.now_utc_ns(),
    )
    unsafe = state.model_copy(update={field: value})
    working = unsafe.working
    before = changes(owner)
    adapter = StoreAdminReads(owner, timeout_ms=500, risk=ActualStates((unsafe,)))
    assert read(adapter, RiskStatusRequest(v=1, request_id="r", verb="risk.status")) is None
    assert unsafe.working is working
    assert changes(owner) == before
''';p.write_text(s,encoding='utf-8',newline='\n')
ruff=str(ROOT/'.venv/Scripts/ruff.exe')
for n in names:
    p=WORK/n;before=p.read_text(encoding='utf-8');run=subprocess.run([ruff,'format','--no-cache','--stdin-filename',n,'-'],cwd=WORK,input=before,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8',check=True);assert ast.dump(ast.parse(before))==ast.dump(ast.parse(run.stdout));p.write_text(run.stdout,encoding='utf-8',newline='\n')
commands=[[ruff,'check','--no-cache',*names],[ruff,'format','--check','--no-cache',*names],[str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy','--strict','--config-file','pyproject.toml','--cache-dir',str(HERE/'mypy'),*names]]
for i,cmd in enumerate(commands):
    r=subprocess.run(cmd,cwd=WORK,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8');(HERE/f'static-{i}.log').write_text(r.stdout,encoding='utf-8');print(r.stdout[:6000],flush=True)
    if r.returncode:raise SystemExit(r.returncode)
print(json.dumps(dict(statics='GREEN',source_pins={n:sha(WORK/n) for n in names},native='UNRUN')),flush=True)
