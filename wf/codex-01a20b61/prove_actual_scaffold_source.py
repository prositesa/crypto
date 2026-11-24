"""Expected-head proof for one bounded actual scaffold/table commit, no runtime imports."""
from pathlib import Path
import argparse,ast,hashlib,json,subprocess
C=Path('C:/Users/NSDAA/CRYPTO');P=C/'.cache/integration/p6-scaffold-reconcile-01a20b61/v1';O=P.parent/'actual-adoption-v1'
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--head',required=True);a=p.parse_args();R=a.repo
def git(*x):return subprocess.check_output(['git','-C',str(R),*x])
sha=lambda b:hashlib.sha256(b).hexdigest()
assert R.resolve()==(C/'.claude/worktrees/p6-scaffold-reconcile-01a20b61').resolve()
assert a.head=='ddefadf71b77b79f2583dc0d4a9474ff846a54e9' and git('rev-parse','HEAD').decode().strip()==a.head
guard=(P/'SOURCE-GUARD-v2.json').read_bytes();assert sha(guard)=='088eca4ce81e82393e51b0577e4ef7e028826693dfde329402f2d5e785313dcf';m=json.loads(guard)
for path,pin in m['files'].items():
    old=git('show',a.head+':'+path);new=(R/path).read_bytes();assert sha(old)==pin['before_sha256'] and sha(new)==pin['after_sha256'] and new==(P/'source'/path).read_bytes()
changed=set(git('diff','--name-only',a.head).decode().splitlines());assert changed==set(m['files'])|{'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
old=ast.parse(git('show',a.head+':scripts/linux_si9_root_control.py'));new=ast.parse((R/'scripts/linux_si9_root_control.py').read_bytes())
def other(tree):return ast.dump(ast.Module(body=[n for n in tree.body if not(isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ROLE_LIBRARY_MODES' for t in n.targets))],type_ignores=[]),include_attributes=False)
assert other(old)==other(new)
record={'status':'ACTUAL_SCOPED_SOURCE_STATIC_GREEN_RUNTIME_UNRUN','expected_head':a.head,'source_base':'4c2399027f0b965601146b8a547e6bbeddbb40fd','files':m['files'],'source_guard_inherited_sha256':sha(guard),'producer_only_assignment':'ROLE_LIBRARY_MODES','all_other_production_AST_P7native55_rootprogram_held':True,'all_other_source_test_paths_held':True,'static':{'Ruff_check4':0,'Ruff_format4':0,'normal_strict_Mypy4':0,'execution_platform':'Windows development static only'},'runtime':'UNRUN untilRoot original4cB terminal/archive and prescribed failed subset','claim_main':'b2dbbe69457d71820af63df3e6fe9075d4ec4f39','writer_claim':a.head,'claim_sync':json.loads((P.parent/'claim-sync-96705.json').read_bytes())}
raw=(json.dumps(record,indent=2,sort_keys=True)+'\n').encode();f=O/'ACTUAL-SOURCE-GUARD.json'
if f.exists():assert f.read_bytes()==raw
else:f.write_bytes(raw)
print(json.dumps({'status':record['status'],'sha256':sha(raw),'runtime_unrun':True}))
