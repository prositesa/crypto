"""Qualify only failed/new/changed-predicate controls without importing tests."""
import ast
import hashlib
import json
import subprocess
from pathlib import Path

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-portal-disable'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
C=H/'actual142-role-fix-author-v1/checkpoint-001-final-source1'
E=H/'actual142-role-fix35-qualified-preparation-v1'
E.mkdir(parents=True,exist_ok=True)
HEAD='76b402f337cf817862e79abdcbcd07553e9d9739'
TREE='27d898c4869b57b2447f39c2b1e1350110264fed'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(C/'CHECKPOINT.json')=='c09c23140e016bf33aa337d71512387d6d6235867dff817d0a957ecf90eca443'
cp=json.loads((C/'CHECKPOINT.json').read_text(encoding='utf-8'))
def git(*args):
    return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True,encoding='utf-8').stdout.strip()
assert git('rev-parse','HEAD')==HEAD and git('rev-parse','HEAD^{tree}')==TREE
assert not git('status','--porcelain','--untracked-files=no')
for path,pin in cp['consumed_source9_after'].items():
    assert sha(W/path)==pin,path
selectors=json.loads((C/'CANDIDATE35_SELECTORS.json').read_text(encoding='utf-8'))
assert isinstance(selectors,list) and len(selectors)==len(set(selectors))==5
assert all(isinstance(s,str) and '[' not in s and ']' not in s for s in selectors)
assert sha(C/'CANDIDATE35_SELECTORS.json')=='85b6e958b5c3ae00d68e87f8bc8327d927b4358b75c6daa3f06eeab8705636a2'
tree=ast.parse((W/'tests/architecture/test_tripwires.py').read_text(encoding='utf-8'))
old=ast.parse(git('show','40c2c7a9603bd53464fc326a04c95eb7ef75c19b:tests/architecture/test_tripwires.py'))
functions={n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
oldfunctions={n.name:n for n in old.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
changed=[name for name in oldfunctions if ast.dump(oldfunctions[name])!=ast.dump(functions[name])]
assert changed==['_assert_portal_disable_exchange'],changed
added=set(functions)-set(oldfunctions)
assert added=={'test_portal_disable_source_fences_keep_owned_roles_with_same_raw_findings'}
rows=[]
for selector in selectors:
    path,name=selector.split('::'); assert path=='tests/architecture/test_tripwires.py'
    f=functions[name]; cases=1
    for d in f.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            names=ast.literal_eval(d.args[0]); names=[x.strip() for x in names.split(',')] if isinstance(names,str) else names
            assert 'request' not in names
            values=ast.literal_eval(d.args[1]); cases*=len(values)
    rows.append({'selector':selector,'literal_cases':cases,'function_AST_sha256':hashlib.sha256(ast.dump(f).encode('utf-8')).hexdigest()})
assert sum(row['literal_cases'] for row in rows)==35
actual=json.loads((H/'composed-source9-remaining-preparation-v1/DIAG-P6-DISABLE-REMAINING142-A/ROOT_ACTUAL_RESULT.json').read_text(encoding='utf-8'))
failed=json.loads((C/'FAILED2_SELECTORS.json').read_text(encoding='utf-8'))
assert set(failed)=={x['id'] for x in actual['failures']} and actual['outcomes']=={'failed':2,'passed':140}
out=E/'SELECTORS.json'; assert not out.exists()
out.write_bytes((C/'CANDIDATE35_SELECTORS.json').read_bytes())
result={'status':'AST_ONLY_SOURCE_QUALIFIED_NO_RUNTIME_EXECUTED','head':HEAD,'tree':TREE,'tracked_count':2543,'source_checkpoint_sha256':sha(C/'CHECKPOINT.json'),'selectors_sha256':sha(out),'functions':5,'literal_cases':35,'rows':rows,'groups':{'original_failed':2,'new_causal':6,'old_changed_predicate_inputs':27},'changed_old_functions':changed,'all_old_test_bodies_decorators_payloads_oracles_exact':True,'why_repeat27':'The context guard now reaches the actual original Core and disable consumption predicates rather than failing at the old ambiguous source lookup. Original Core19 and disable8 mutant controls directly depend on that changed helper; original business140/currentFIRST3 are excluded.','original142':'RED140P2F/CLEAN retained, not upgraded','runtime_release':'PENDING current original full-default pregate and Root dispatch','phase6':'OPEN'}
(E/'QUALIFICATION.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'qualification_sha256':sha(E/'QUALIFICATION.json'),'selectors_sha256':sha(out),'functions':5,'literal_cases':35}))
