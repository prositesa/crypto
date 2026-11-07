from pathlib import Path
import ast
import asyncio
from contextvars import ContextVar
from dataclasses import dataclass, field
import hashlib
import json
from threading import RLock
from types import SimpleNamespace

r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/p5-native-paper-clock'
product=w/'src/trader/sys/service/paper_clock.py'
original=w/'src/trader/admin/ctl/clock_service.py'
tree=ast.parse(product.read_text(encoding='utf-8'))
service=ast.parse(original.read_text(encoding='utf-8'))
cls=next(n for n in service.body if isinstance(n,ast.ClassDef) and n.name=='_BinanceClockService')
calibrate=next(n for n in cls.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='calibrate_adapter')
bundle=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperClockBundle')
invoke=next(n for n in bundle.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='_invoke')
run=next(n for n in invoke.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='run')
session=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='_SessionLoan')
outcome=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='_OperationOutcome')
loancls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='_OperationLoan')
module=ast.Module(body=[ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0),outcome,loancls,session,run,calibrate],type_ignores=[])
ast.fix_missing_locations(module)
ns={'dataclass':dataclass,'field':field,'asyncio':asyncio,'__name__':'__main__'}
exec(compile(module,'EXACT_PRODUCT_AST_HOST_SEMANTICS_ONLY','exec'),ns)

class Provider:
    def reject_reentry(self):pass
    def begin(self):return object()
    def activate(self,probe):pass
    def pause(self):pass
    def end(self,token):self.ended=True

class Probe:
    def __init__(self,read):self.read=read
    async def warm_up(self):await self.read()

ns['_TimeProbe']=Probe
rows=[]
for kind in [SystemExit,KeyboardInterrupt]:
    primary=kind(23);cleanup=RuntimeError('DECLARED_SECONDARY_ORIGINAL_CLOSE_FAILURE')
    async def send(request,deadlines):raise primary
    async def close():raise cleanup
    async def scenario():
        host=SimpleNamespace(require_current_metadata=lambda:None,_loan_lock=RLock(),_active=ContextVar('declared_host_loan',default=None),_close_failure=None)
        loan=ns['_OperationLoan']()
        raw=SimpleNamespace(send=send,aclose=close)
        borrowed=ns['_SessionLoan'](host,raw)
        loan.sessions.append(borrowed)
        provider=Provider();provider.ended=False
        owner=SimpleNamespace(_provider=provider,_measurement=asyncio.Lock(),_open_session=lambda:borrowed)
        async def read(session):return await session.send(None,None)
        owner._read_time=read
        ns['self']=host;ns['loan']=loan
        ns['operation']=lambda:ns['calibrate_adapter'](owner)
        task=asyncio.create_task(ns['run']());loan.task=task
        actual=await task
        assert provider.ended and not borrowed._closed
        return {'exception':kind.__name__,'outcome_is_original_interrupt':actual.error is primary,'outcome_is_secondary_close_failure':actual.error is cleanup,'session_closed':borrowed._closed,'original_provider_finally_completed':provider.ended,'actual_secondary_failure_retained':host._close_failure is cleanup}
    rows.append(asyncio.run(scenario()))
result={'qualification':'HOST_SEMANTIC_MEASUREMENT_OF_EXACT_PRODUCT_AST_ONLY_NOT_NATIVE_OWNER_OR_STORE_ACCEPTANCE','source_sha256':hashlib.sha256(product.read_bytes()).hexdigest(),'original_service_sha256':hashlib.sha256(original.read_bytes()).hexdigest(),'actual_ast_nodes':['actual _SessionLoan','actual _OperationOutcome/_OperationLoan','actual _invoke.run','actual _BinanceClockService.calibrate_adapter'],'declared_host_objects':'Namespace lifetime/provider/unsigned response only; no authority/Root/Writer/Store/native claim','results':rows}
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-clock-bundle-v1/combined-interrupt-close-v1';q.mkdir(exist_ok=True)
name='BEFORE_HOST_MEASUREMENT.json' if all(x['outcome_is_secondary_close_failure'] for x in rows) else 'AFTER_HOST_MEASUREMENT.json'
p=q/name;assert not p.exists()
p.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
