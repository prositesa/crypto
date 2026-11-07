from __future__ import annotations
import ast,copy,gc,hashlib,json,subprocess,sys
from dataclasses import dataclass
from enum import Enum
from functools import update_wrapper
from operator import is_
from threading import RLock,get_ident
from types import FunctionType,MethodType,ModuleType
from weakref import ReferenceType,WeakKeyDictionary,ref
from pathlib import Path
from typing import Callable
HEAD="75c5a4cd0ee77dc5833958482905249da96704ec"
ROOT=Path(r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer")
raw=subprocess.check_output(["git","show","78bf367ebf8597416d5031a0f4541a4958b68f75:src/trader/risk/native_paper.py"],cwd=ROOT)
tree=ast.parse(raw.decode("utf-8"));names={"_OriginCheck","_ConstructorOrigin","_NativePaperIssuer","_make_native_paper_issuer"}
nodes=[copy.deepcopy(n) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
assert len(nodes)==4
class InvalidCommit(Exception):pass
# Explicit DATA dependencies; no actual Store, Writer, clock producer or native owner.
source_module=ModuleType("declared_host_metadata_source")
def _paper_source_module():return source_module
class NativePaperBackend:
    def __init__(self,source,*,issuer,ticket):
        issuer.canonical()
        _methods,self._origin=issuer._materialize(source,ticket,self)
        self._issuer,self._source=issuer,source
    def check_metadata(self):pass
matchraw=subprocess.check_output(["git","show",HEAD+":src/trader/risk/durable_repository.py"],cwd=ROOT)
match=next(n for n in ast.parse(matchraw.decode("utf-8")).body if isinstance(n,ast.FunctionDef) and n.name=="native_method_matches")
projected=ast.Module(body=[ast.ImportFrom(module="__future__",names=[ast.alias(name="annotations")],level=0),copy.deepcopy(match),*nodes],type_ignores=[])
exec(compile(ast.fix_missing_locations(projected),"<exact-source-metadata-projection>","exec"),globals())
source_module.__dict__["issue"]=lambda source:source_module._NATIVE_PAPER_ISSUER._issue(source)
exec("""class PaperRepository:
    def __init__(self,owner):
        self.owner=owner
        self.financial=owner.financial
        self._native_backend=None
    def native_binding(self):
        if self._native_backend is None:self._native_backend=issue(self)
        return self._native_backend
    def restore_native_risk(self):raise AssertionError('NO_RESTORE')
    def _publish_native_decision(self,*args):raise AssertionError('NO_PUBLISH')
    def _bind_native_owner(self,*args):pass
    def _verify_native_owner(self):pass
    def _current_native_work(self,*args):pass
    def _capture_native_work(self,*args):raise AssertionError('NO_CAPTURE')
    def _verify_native_commit(self,*args):pass
    def _retire_native_commit(self,*args):pass
    def _verify_native_return(self,*args):pass
""",source_module.__dict__)
source_module._NATIVE_PAPER_ISSUER=_make_native_paper_issuer()
class ClockData:pass
class FinancialData:pass
class OwnerData:
    def __init__(self):self.clock=ClockData();self.financial=FinancialData()
first,second=OwnerData(),OwnerData()
source=source_module.PaperRepository(first)
issuer=source_module._NATIVE_PAPER_ISSUER
backend=source.native_binding();former=ref(backend)
try:source_module.PaperRepository.__init__(source,second)
except InvalidCommit:wrapper_refused=True
else:raise AssertionError('WRAPPER_REPLAY_ACCEPTED')
issuer.constructor(source,second)
del backend;gc.collect();assert former() is None
try:
    replacement=source.native_binding()
except InvalidCommit:
    reminted=False
else:
    reminted=True
def cycle_probe():
    actor=OwnerData()
    current=source_module.PaperRepository(actor)
    actor.financial.back_to_source=current
    actor.clock.back_to_source=current
    produced=current.native_binding()
    return ref(current),ref(current._native_ctor_origin),ref(produced)
cycle_refs=cycle_probe()
gc.collect()
assert all(item() is None for item in cycle_refs)
stable_actor=OwnerData()
stable=source_module.PaperRepository(stable_actor)
stable_backend=stable.native_binding()
stable_former=ref(stable_backend)
original_financial=stable.financial
original_clock=stable.owner.clock
stable._native_backend=None
del stable_backend;gc.collect();assert stable_former() is None
try:
    stable_again=stable.native_binding()
except InvalidCommit:
    unchanged_reminted=False
else:
    unchanged_reminted=True
assert stable.owner is stable_actor
assert stable.financial is original_financial
assert stable.owner.clock is original_clock
print(json.dumps({"qualification":"EXACT maker/capsule/method-match AST with DECLARED DATA source/backend dependencies; NOT actual Store/native acceptance","source_head":"78bf367ebf8597416d5031a0f4541a4958b68f75","source_sha256":hashlib.sha256(raw).hexdigest(),"public_wrapper_replay_refused":wrapper_refused,"original_ctor_owner_changed":source.owner is second,"former_backend_gone":former() is None,"new_backend_reminted_after_direct_original_ctor_replay":reminted,"weak_registry_source_witness_backend_cycle_collected":all(item() is None for item in cycle_refs),"unchanged_owner_no_ctor_replay_reminted":unchanged_reminted,"native_acceptance":False,"SQL_or_network_or_native_owner":False}))
