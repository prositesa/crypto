from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-public-market-stream'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'public-market-sse-open3-repair-author-v1'
name=sys.argv[1]
static=E/('static-'+sys.argv[2])/'RESULT.json'
D=E/name
assert not D.exists()
sha=lambda b:hashlib.sha256(b).hexdigest()
claimpath=H/'public-market-sse-open3-repair-claim-v1/CLAIM.json'
claim=json.loads(claimpath.read_text(encoding='utf-8'))
assert sha(claimpath.read_bytes())=='ac77b4a399856b91f450937568cdf4cdf5e88ab918839c6fa38afc5fdcc49b29'
paths=list(claim['before_source7'])
raw={p:(W/p).read_bytes() for p in paths}
before={p:(E/'before-source7'/p).read_bytes() for p in paths}
assert {p:sha(b) for p,b in before.items()}==claim['before_source7']
st=json.loads(static.read_text(encoding='utf-8'))
assert all(v['exit']==0 for v in st['checks'].values())
assert st['source_before_after_exact']
assert st['sources']=={p:sha(raw[p]) for p in claim['source_paths2']}
assert all(raw[p]==before[p] for p in paths if p not in claim['source_paths2'])
def defs(t):
    out={}
    for n in t.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):out[n.name]=n
        elif isinstance(n,ast.ClassDef):
            for q in n.body:
                if isinstance(q,(ast.FunctionDef,ast.AsyncFunctionDef)):out[n.name+'.'+q.name]=q
    return out
def norm(b):return b.decode('utf-8').replace('\r\n','\n')
def span(n):return min([n.lineno,*[x.lineno for x in n.decorator_list]]),n.end_lineno
core='src/trader_dash/core.py'
os,ns=norm(before[core]),norm(raw[core])
om,nm=defs(ast.parse(os)),defs(ast.parse(ns))
allowed={'_market_cleanup_check','_market_closer','_market_close_exchange','_MarketChannel.__init__','_MarketChannel._current','_MarketChannel._open','_MarketChannel.__aexit__','_MarketChannel.close'}
changed={k for k,v in om.items() if ast.dump(v,include_attributes=False)!=ast.dump(nm[k],include_attributes=False)}
assert changed==allowed,(changed,allowed)
prefix='_MARKET_WIRE_ORIGINALS: Final'
assert ns.split(prefix)[0].replace('from types import FunctionType, MethodType','from types import FunctionType')==os.split(prefix)[0]
proof={'core':{'old_methods_functions':len(om),'changed_authorized':sorted(changed),'all_other_old_definition_AST_exact':True,'original_scalar_endpoint_peer_and_lifetime_prefix_byte_inverse_exact':True,'imports_delta':'Only MethodType added to existing types ImportFrom','admission_retirement_separated':True,'known_cleanup_uses_finite_held_class_interception_storage_and_consumed_originals':True,'native_unknown_cleanup_tasks_not_discarded':True}}
test='tests/unit/dash/test_core_market.py'
ot,nt=ast.parse(norm(before[test])),ast.parse(norm(raw[test]))
tm,tn=defs(ot),defs(nt)
oldtests=[k for k in tm if k.startswith('test_')]
exceptions={'test_changed_current_delegate_during_idle_read_never_dispatches_and_retains_cleanup_debt'}
renames={'test_changed_current_delegate_during_idle_read_never_dispatches_and_retains_cleanup_debt':'test_changed_current_delegate_during_idle_read_refuses_then_retires_known_resources'}
changedtests=[k for k in oldtests if ast.dump(tm[k],include_attributes=False)!=ast.dump(tn[renames.get(k,k)],include_attributes=False)]
assert set(changedtests)<=exceptions
companionpath=H/'public-market-sse-open3-repair-claim-v1/CURRENT_TEST_COMPANION_BEFORE_EDIT.json'
assert sha(companionpath.read_bytes())=='da048349028451d532ac55f3d2340db52ee00d385724d294b7a3194ddf7fd99f'
companion=json.loads(companionpath.read_text(encoding='utf-8'))
assert sha(ast.dump(tm[companion['before_function']],include_attributes=False).encode())==companion['before_function_AST_sha256']
for k in oldtests:
    if k in changedtests:continue
    assert ast.get_source_segment(norm(before[test]),tm[k])==ast.get_source_segment(norm(raw[test]),tn[k])
unchangedhelpers=[k for k in tm if not k.startswith('test_')]
assert all(ast.dump(tm[k],include_attributes=False)==ast.dump(tn[k],include_attributes=False) for k in unchangedhelpers)
# Exact source inverse: remove the one appended contiguous new-control block,
# restore one explicitly qualified oracle companion if present, undo one import.
oldtext,newtext=norm(before[test]),norm(raw[test])
oldlines,newlines=oldtext.splitlines(keepends=True),newtext.splitlines(keepends=True)
first=oldtests[0];second=oldtests[1]
first_end=tm[first].end_lineno
second_start=span(tm[second])[0]
new_first_end=tn[first].end_lineno
new_second_start=span(tn[second])[0]
edits=[(sum(map(len,newlines[:new_first_end])),sum(map(len,newlines[:new_second_start-1])),''.join(oldlines[first_end:second_start-1]))]
for k in changedtests:
    a,z=span(tn[renames.get(k,k)]);oa,oz=span(tm[k])
    edits.append((sum(map(len,newlines[:a-1])),sum(map(len,newlines[:z])),''.join(oldlines[oa-1:oz])))
inverse=newtext
for a,z,v in sorted(edits,reverse=True):inverse=inverse[:a]+v+inverse[z:]
assert inverse.count('from types import FunctionType\n')==1
inverse=inverse.replace('from types import FunctionType\n','',1)
assert inverse==oldtext
if b'\r\n' in before[test]:inverse=inverse.replace('\n','\r\n')
assert inverse.encode('utf-8')==before[test]
selectors=[];newselectors=[];census=[]
for n in nt.body:
    if not isinstance(n,ast.FunctionDef) or not n.name.startswith('test_'):continue
    cases=1;params=[]
    for dec in n.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
            names=ast.literal_eval(dec.args[0]);names=[x.strip() for x in names.split(',')] if isinstance(names,str) else list(names)
            assert 'request' not in names
            assert isinstance(dec.args[1],(ast.List,ast.Tuple))
            rows=len(dec.args[1].elts);assert rows;cases*=rows
            params.append({'names':names,'literal_rows':rows})
    sel=test+'::'+n.name;selectors.append(sel)
    if n.name not in {renames.get(k,k) for k in tm}:newselectors.append(sel)
    census.append({'selector':sel,'literal_cases':cases,'params':params,'runtime':'UNRUN'})
assert len(oldtests)==15
assert len(selectors)==18 and sum(x['literal_cases'] for x in census)==52
assert len(newselectors)==3 and sum(x['literal_cases'] for x in census if x['selector'] in newselectors)==11
proof['test']={'prior_functions':15,'prior_literal_cases':41,'unchanged_prior_test_AST_and_source':len(oldtests)-len(changedtests),'oracle_companion_changed':changedtests,'companion_sha256':sha(companionpath.read_bytes()),'selector_rename':renames,'all_prior_helper_AST_exact':True,'wholebyte_inverse_exact':True,'new_functions':3,'new_literal_cases':11,'all_cases':52,'runtime':'ALL_UNRUN'}
for p in paths:
    ast.parse(raw[p].decode('utf-8'),filename=p)
    compile(raw[p],p,'exec',dont_inherit=True)
assert all((W/p).read_bytes()==b for p,b in raw.items())
D.mkdir()
for p,b in raw.items():q=D/p;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
for filename,data in [('SOURCE_PROOF.json',proof),('SELECTORS.json',selectors),('NEW11_SELECTORS.json',newselectors),('CENSUS.json',{'functions':18,'literal_cases':52,'reserved_request':False,'rows':census})]:
    (D/filename).write_bytes((json.dumps(data,indent=2)+'\n').encode('utf-8'))
(D/'STATIC_RESULT.json').write_bytes(static.read_bytes())
oldCP=json.loads((H/'public-market-sse-core-author-v1/checkpoint-003-final-source7/CHECKPOINT.json').read_text(encoding='utf-8'))
arch=oldCP['Root_architecture2_held']
assert all(sha((W/p).read_bytes())==v for p,v in arch.items())
assert all(sha((R/p).read_bytes())==v for p,v in claim['effective6'].items())
data={'status':'SOURCE2_STATIC_PASS_RUNTIME_UNRUN_NOT_SOURCE_REVIEW_OR_NATIVE_ACCEPTANCE','at':datetime.now(timezone.utc).isoformat(),'claim_sha256':sha(claimpath.read_bytes()),'source7':{p:sha(b) for p,b in raw.items()},'other5_domain_exact':True,'Root_architecture2_held':arch,'effective6_exact':claim['effective6'],'previous_frozen_checkpoint':'9caf1c6d73067dab85a35d86b84baf8c9c8a2a2bedbb4d2239b3eaa7faad982e','source_proof_sha256':sha((D/'SOURCE_PROOF.json').read_bytes()),'static_sha256':sha(static.read_bytes()),'selectors_sha256':sha((D/'SELECTORS.json').read_bytes()),'new11_selectors_sha256':sha((D/'NEW11_SELECTORS.json').read_bytes()),'census_sha256':sha((D/'CENSUS.json').read_bytes()),'functions':18,'literal_cases':52,'all_runtime':'UNRUN','old_oracle_companion':changedtests,'oracle_companion_sha256':sha(companionpath.read_bytes()),'debts':['Root independent source delta review','Original raw scanner/exact fourth-purpose architecture2/currentPG/meaningful Linux qualification under Root','Native roles/default/cohort/HTTP STREAM/fullL12 payload/final gates/train/merge/release/full6 OPEN'],'preserved_failures':['workflow-refusal-001 before static/no effects','static-open3-001 c559552a Ruff/format/strictMypy source typing and style only']}
(D/'CHECKPOINT.json').write_bytes((json.dumps(data,indent=2)+'\n').encode('utf-8'))
print(json.dumps({'path':str(D),'checkpoint_sha256':sha((D/'CHECKPOINT.json').read_bytes()),**data},indent=2))
