from __future__ import annotations
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

REPO=Path('C:/Users/NSDAA/CRYPTO')
OUT=REPO/'.cache/integration/p6-hyg-owner-repair-01a20b61/receiver'
ROOT='c7c1ca418cb48260afd7052e2ec0f19489d58fee'
P5='ec2d3cea04b76ebaba0b2b26d5803f04dc272741'
FIN='src/trader/sys/service/paper_financial_source.py'
PRO='src/trader/sys/service/paper_protection_source.py'
TEST='tests/unit/service/test_native_paper_receiver_reads.py'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str) -> bytes:
    return subprocess.run(['git',*args],cwd=REPO,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout
def raw(head: str,path: str)->bytes:return git('show',f'{head}:{path}')
def one(text: str,before: str,after: str)->str:
    assert text.count(before)==1,(before,text.count(before))
    return text.replace(before,after,1)
def financial(text: str)->str:
    text=one(text,'from trader.sys.service.paper_protection_source import _ProtectionPlanOwners, _ProtectionStage','from trader.sys.service.paper_protection_source import (\n        _ProtectionPlanOwners,\n        _ProtectionStage,\n        _ReceiverQuery,\n    )')
    text=one(text,'    keys: dict[DispatchKey, _PrimaryKey] = field(default_factory=dict)\n','    keys: dict[DispatchKey, _PrimaryKey] = field(default_factory=dict)\n    read_queries: dict[object, _ReceiverQuery] = field(default_factory=dict)\n')
    text=one(text,'                    and not old.tasks\n','                    and not old.tasks\n                    and not old.read_queries\n')
    text=one(text,'        if life.state != "OPEN" or life.tasks or life.errors or life.revoked:\n','        if life.state != "OPEN" or life.tasks or life.read_queries or life.errors or life.revoked:\n')
    text=one(text,'        if life.tasks or life.errors or life.revoked or life.state != "OPEN":\n','        if life.tasks or life.read_queries or life.errors or life.revoked or life.state != "OPEN":\n')
    text=one(text,'            or bool(life.tasks)\n','            or bool(life.tasks)\n            or bool(life.read_queries)\n')
    assert text.count('            or life.tasks\n            or life.errors\n')==2
    text=text.replace('            or life.tasks\n            or life.errors\n','            or life.tasks\n            or life.read_queries\n            or life.errors\n')
    text=one(text,'        if life.tasks or any(\n','        if life.tasks or life.read_queries or any(\n')
    text=one(text,'                    life.tasks\n                    or any(\n','                    life.tasks\n                    or life.read_queries\n                    or any(\n')
    return text
def protection(text: str)->str:
    text=one(text,'    used: bool = False\n\n\n# Operational read scope only: Source\'s issued immutable loan remains the authority.\n# Entries exist only across the ONE actual VenueReads invocation and its finally.\n_RECEIVER_QUERIES: dict[object, _ReceiverQuery] = {}\n','    used: bool = False\n    queries: dict[object, _ReceiverQuery] | None = field(default=None, init=False, repr=False)\n\n\n# The actual primary lifecycle owns active loans. The scope retains its chosen map only\n# across the one VenueReads invocation, so finally can retire it after revocation.\n')
    text=one(text,'    if _RECEIVER_QUERIES.get(scope.loan) is not scope or scope.reads != 1:\n','    queries = scope.queries\n    if queries is None or queries.get(scope.loan) is not scope or scope.reads != 1:\n')
    text=one(text,'    del _RECEIVER_QUERIES[scope.loan]\n    scope.reads -= 1\n','    del queries[scope.loan]\n    scope.queries = None\n    scope.reads -= 1\n')
    text=one(text,'    loan = _receiver_current(scope)\n    if scope.used or scope.reads or loan in _RECEIVER_QUERIES:\n','    loan = _receiver_current(scope)\n    life = loan.lifecycle()\n    if life is None:\n        raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_READ_SCOPE_REQUIRED")\n    queries = life.read_queries\n    if scope.used or scope.reads or loan in queries:\n')
    text=one(text,'    _RECEIVER_QUERIES[loan] = scope\n','    scope.queries = queries\n    queries[loan] = scope\n')
    text=one(text,'        scope = _RECEIVER_QUERIES.get(loan)\n','        life = loan.lifecycle()\n        if life is None:\n            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_READ_SCOPE_REQUIRED")\n        scope = life.read_queries.get(loan)\n')
    return text
def test_observers(text: str)->str:
    text=one(text,'    assert not defining_reads._RECEIVER_QUERIES\n\n\n@dataclass\n','    # No process-global inventory remains; the genuine receiver controls below inspect\n    # the actual lifecycle map before, during and after its issued read.\n\n\n@dataclass\n')
    text=one(text,'    scopes: list[object] = field(default_factory=list)\n','    scopes: list[defining_reads._ReceiverQuery] = field(default_factory=list)\n')
    text=one(text,'        scope = defining_reads._RECEIVER_QUERIES.get(self.loans[-1])\n','        queries = self.scopes[-1].queries\n        scope = None if queries is None else queries.get(self.loans[-1])\n')
    needle='''            assert not defining_reads._RECEIVER_QUERIES
            with pytest.raises(InvalidCommit, match=r"^PAPER_PROTECTION_PRIMARY_RECEIVER_ACTIVE$"):
'''
    repl='''            _origin, bound = source_module._bound(source)
            life = bound.primary
            assert life is not None
            assert not life.read_queries
            with pytest.raises(InvalidCommit, match=r"^PAPER_PROTECTION_PRIMARY_RECEIVER_ACTIVE$"):
'''
    text=one(text,needle,repl)
    text=one(text,'            assert not defining_reads._RECEIVER_QUERIES\n','            assert not life.read_queries\n            assert all(scope.queries is None for scope in seen.scopes)\n')
    return text

OUT.mkdir(parents=True,exist_ok=True)
results={}
for label,head in [('root',ROOT),('p5',P5)]:
    rows={};patch=[]
    for path,transform in [(FIN,financial),(PRO,protection),(TEST,test_observers)]:
        before=raw(head,path);after=transform(before.decode()).encode();ast.parse(after,filename=path)
        dest=OUT/label/'source'/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(after)
        (OUT/label/'before'/path).parent.mkdir(parents=True,exist_ok=True);(OUT/label/'before'/path).write_bytes(before)
        patch.append(''.join(difflib.unified_diff(before.decode().splitlines(True),after.decode().splitlines(True),fromfile='a/'+path,tofile='b/'+path)))
        rows[path]={'before_sha256':SHA(before),'after_sha256':SHA(after),'blob':git('rev-parse',f'{head}:{path}').decode().strip()}
    target=OUT/label/'RECEIVER_LIFECYCLE_OWNER.patch';target.write_bytes(''.join(patch).encode())
    results[label]={'head':head,'files':rows,'patch_sha256':SHA(target.read_bytes())}

metadata={'status':'CACHE_CONCRETE_OWNER_PLACEMENT_PROPOSAL_AST_ONLY_RUNTIME_UNRUN','root':results['root'],'p5_current':results['p5'],'active_P5_performance_product':'0959cfdaa4','tracked_source_writes':False,'new_authority_or_permission_marker':False,'owner':'existing _PrimaryLifecycle.read_queries dict, keyed by same immutable issued loan','one_loan_one_lifecycle':'Unchanged _require_primary_read_loan joins key.loan is loan, loan.key()==key and loan.source()==source; unchanged currentness joins loan.lifecycle()==key.lifecycle','cleanup':'_ReceiverQuery captures actual map at synchronous enter; finally retires same map without new source/current checks, then releases its map reference. Original primary-preserving _query_scope_closed unchanged.','owner_retention':'Nonempty read_queries added to existing8 quiescence/reopen/ready/S9/close predicates. A stranded active query cannot disappear on lifecycle replacement or close.','test_observer_change':'Existing direct module-global census is replaced with actual lifecycle empty assertions and active scope map observation. One foreign-source module inventory assertion retires; original foreign-source refusal and real loan/Writer/deadline/FULL/resource assertions remain.','pending':['P5 owner release and contextual adoption; no source lease assumed','AST inverse/consumer/lifecycle proof and static candidate checks','SAME actual review and official genuine Linux controls after adoption; no runtime or acceptance claimed']}
(OUT/'PREPARATION.json').write_bytes((json.dumps(metadata,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'status':metadata['status'],'root_patch':results['root']['patch_sha256'],'P5_patch':results['p5']['patch_sha256'],'paths':3,'runtime':'UNRUN'}))
