"""Readonly next existing frontier; Docker held, no launch or product edit."""
import ast
import hashlib
import json
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
path='tests/unit/execution/test_position_absence_cut.py';tree=ast.parse((WT/path).read_text(encoding='utf-8'))
rows=[]
for n in tree.body:
    if not isinstance(n,ast.FunctionDef)or not n.name.startswith('test_'):continue
    cases=1
    for d in n.decorator_list:
        if isinstance(d,ast.Call)and isinstance(d.func,ast.Attribute)and d.func.attr=='parametrize':
            assert ast.literal_eval(d.args[0])!='request'
            assert isinstance(d.args[1],ast.List|ast.Tuple)
            cases*=len(d.args[1].elts)
    rows.append({'selector':path+'::'+n.name,'cases':cases,'ast_sha256':hashlib.sha256(ast.dump(n,include_attributes=False).encode()).hexdigest()})
assert sum(r['cases']for r in rows)==6
r={'grade':'READONLY_NEXT_EXISTING_UNRUN_FRONTIER_NOT_RELEASED_NO_NATIVE','head':'84afc1a41e21d5a0c55ccf8dbf716ba1ff6a70a1','priority':'Old8 remainsfirst pendingRootDockerhealthyrelease. This is future scopequalification only.',
 'existing_cases':rows,'test_sha256':hashlib.sha256((WT/path).read_bytes()).hexdigest(),
 'actual_consumer':'IntentRepository.position_absence_pending1093; original rawhost fence projection.ts_utc_ns > now(owner.clock) at1121. Genuine owned correctedClock positiveoffset can exceedraw; negativeoffset can bebelowraw. Source-only hypothesis, actual original native causal run UNRUN; mapper9689 proof isdifferentcomponent.',
 'future_smallest_scope':'Rootmayrelease existing positive-offset original consumer controlFIRST to measure actualcause, with negative-offset control afterit/no sourceproductfix before measuredcause. Strict SQL Count bool/negative/overflow/inclusiveMax scope retainsoriginalUNRUN debt.',
 'boundaries':'ActualnativeStore/ownedClock probe with syntheticserver/proof/positionDATA; no original fullSource pass/absence/financial/RootREADY/LIVE grant. No editor/sourcechange, no Dockerlaunch duringinfrahold.'}
(Q/'NEXT_ABSENCE_SCOPE.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print(hashlib.sha256((Q/'NEXT_ABSENCE_SCOPE.json').read_bytes()).hexdigest())
