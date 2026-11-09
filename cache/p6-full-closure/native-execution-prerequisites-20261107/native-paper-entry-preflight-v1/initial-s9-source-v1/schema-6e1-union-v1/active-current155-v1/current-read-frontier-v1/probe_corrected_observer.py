"""Exact observer AST under stdlib DATA guard; no native/product owners/imports."""
import ast
import copy
import hashlib
import json
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from time import perf_counter_ns
from types import CodeType, FrameType, SimpleNamespace

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
test=W/'tests/unit/service/test_native_paper_initial_state.py'
tree=ast.parse(test.read_text(encoding='utf-8'))
selected=[copy.deepcopy(n) for n in tree.body if getattr(n,'name','') in {'_CurrentReadObservation','_read_lifetime_flags','observe_original_current_read_failure'}]
assert len(selected)==3

@dataclass
class _Root:
    clock: object
    market: object
    books: object
    head: object
    receipts: object
    contexts: object
    records: object

class NativePaperRiskRepository:
    def _capture_root(self):
        return self._root

class NativePaperWork:
    _issued=lambda self:None

InvalidCommit=ValueError
product_ast=ast.parse((W/'src/trader/risk/native_paper.py').read_text(encoding='utf-8'))
original_class=next(n for n in product_ast.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperWork')
original_check=next(n for n in original_class.body if isinstance(n,ast.FunctionDef) and n.name=='check')
def install_guard(*,nonprefix=False):
    guard=copy.deepcopy(original_check)
    first=next(n for n in guard.body if isinstance(n,ast.If))
    guard.body=guard.body[:guard.body.index(first)+1]
    if nonprefix:ast.increment_lineno(first.test.values[0],-1)
    namespace={'NativePaperWork':NativePaperWork,'InvalidCommit':InvalidCommit,'asyncio':SimpleNamespace(current_task=lambda:None)}
    exec(compile(ast.Module(body=[guard],type_ignores=[]),'EXACT_GUARD_DATA_METADATA','exec'),namespace)
    NativePaperWork.check=namespace['check']

exec(compile(ast.Module(body=selected,type_ignores=[]),'EXACT_OBSERVER_METADATA_ONLY','exec'),globals())
results=[]
for nonprefix in (False,True):
    install_guard(nonprefix=nonprefix)
    clock=object();controller=SimpleNamespace(_clock=clock)
    store=SimpleNamespace(_clock=clock,check_metadata=lambda:None)
    root=_Root(clock,object(),object(),object(),object(),object(),object())
    owner=NativePaperRiskRepository();owner._root=root;owner._closed=False;owner._store=store;owner._configuration=object();owner._clock_controller=controller
    work=NativePaperWork();work._owner=owner;work._consumed=False;work._backend=store;work._config=owner._configuration;work._clock=clock;work._controller=controller;work._before=root;work._accounted_root=None;work._task=None
    try:
        with observe_original_current_read_failure():
            work.check(caller=False)  # Same healthy guard emits root-line twice.
            owner._root=replace(root,market=object())
            work.check(caller=False)
    except ValueError as error:
        assert error.args==('native PAPER operation lifetime/root/task changed',)
        marker='PAPER-CURRENT-READ-DIAGNOSTIC '
        note=json.loads(next(n[len(marker):] for n in error.__notes__ if n.startswith(marker)))
        assert note['call_overflow'] is False and note['event_overflow'] is False
        assert note['guard']['grade']=='MATCHED_ORIGINAL_GUARD_FRAME'
        assert note['guard']['repeated_lines']==1
        flags=note['guard']['actual_original_return']
        assert flags['root_is_expected'] is False and flags['market_is_expected'] is False
        assert all(v for k,v in flags.items() if k not in {'root_is_expected','market_is_expected'})
        if nonprefix:assert note['guard']['clause_path_grade']=='UNKNOWN'
        else:assert note['guard']['clause_path_grade']=='COALESCED_PREFIX'
        results.append({'nonprefix_metadata_control':nonprefix,'actual_observer_note':note})
    else:raise AssertionError('same original DATA guard error required')
data={'grade':'HOST_STDLIB_OBSERVER_METADATA_ONLY','python':sys.version,'test_source_sha256':hashlib.sha256(test.read_bytes()).hexdigest(),'results':results,'limits':'DATA stubs/sourceAST only/no product imports/nativeauthority. Actualnative3.14.8 originalRootpredicate remainsUNKNOWN untilboundedrun; this qualifiescounter/correlationmechanism only.'}
p=Path(__file__).with_name('HOST_CORRECTED_OBSERVER_METADATA.json');p.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'cases':len(results),'clause_grades':[r['actual_observer_note']['guard']['clause_path_grade'] for r in results],'same_error':True,'call_event_overflow':False,'native_proof':False}))
