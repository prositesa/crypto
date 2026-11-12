from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-http-cleanup-676'
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1'
B=Path('\\\\?\\'+str(B))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
sha=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env)
def save(name,value):
    with (B/name).open('x',encoding='utf-8') as f:
        json.dump(value,f,indent=2);f.write('\n')
base='e872efb497431c7f4799a969863b6d7f1c9c26ec'
allowed={'AGENTS.md','docs/HANDOFF.md','docs/spec/mistakes-ledger.md','deps/README.md','scripts/lock.py','tests/unit/scaffold/test_lock.py'}
assert set(git('diff','--name-only',base).decode().splitlines()) <= allowed
test_name='tests/unit/scaffold/test_lock.py'
old=ast.parse(git('show',f'{base}:{test_name}').decode('utf-8'))
new=ast.parse((W/test_name).read_text(encoding='utf-8'))
functions=lambda tree:{n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
old_functions,new_functions=functions(old),functions(new)
assert all(new_functions[name]==value for name,value in old_functions.items())
controls=[]
for node in new.body:
    if not isinstance(node,ast.FunctionDef) or not node.name.startswith('test_single_pin_'):
        continue
    count=1
    for call in node.decorator_list:
        if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=='parametrize':
            assert isinstance(call.args[1],(ast.List,ast.Tuple))
            count*=len(call.args[1].elts)
    controls.append({'selector':test_name+'::'+node.name,'cases':count})
for call in ast.walk(new):
    if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=='parametrize' and call.args:
        names=call.args[0]
        if isinstance(names,ast.Constant) and isinstance(names.value,str):
            assert 'request' not in {n.strip() for n in names.value.split(',')}
        elif isinstance(names,(ast.Tuple,ast.List)):
            assert all(not(isinstance(n,ast.Constant) and n.value=='request') for n in names.elts)
proposal=json.loads((B.parent/'ANYIO_416_MAINTENANCE_PROPOSAL.json').read_bytes())
for item in proposal['existing_affected_locks']:
    assert sha((W/item['path']).read_bytes())==item['before_sha256']
lock_names=[n.decode() for n in git('ls-files','-z','requirements.lock','requirements-dev.lock','deps/locks','deps/lock-manifest.json','deps/release-ages.json','deps/release-policy.json','pyproject.toml').split(b'\0') if n]
assert not git('diff',base,'--',*lock_names)
checks=[]
python=R/'.venv/Scripts/python.exe'
for label,args in [
    ('ruff',['-m','ruff','check','scripts/lock.py',test_name]),
    ('format',['-m','ruff','format','--check','scripts/lock.py',test_name]),
    ('mypy',['-m','mypy','scripts/lock.py',test_name]),
]:
    result=subprocess.run([str(python),'-I',*args],cwd=W,env=env,capture_output=True)
    (B/f'{label}.stdout.txt').write_bytes(result.stdout)
    (B/f'{label}.stderr.txt').write_bytes(result.stderr)
    checks.append({'name':label,'exit':result.returncode,'stdout_sha256':sha(result.stdout),'stderr_sha256':sha(result.stderr)})
    assert result.returncode==0
proof={'status':'SOURCE_AND_STATIC_ONLY_RUNTIME_UNRUN','prepared_utc':datetime.now(timezone.utc).isoformat(),'base':base,'old_test_functions_exact':len(old_functions),'new_controls':controls,'new_case_count':sum(r['cases'] for r in controls),'all_actual_locks_and_policy_unchanged':lock_names,'checks':checks,'protected_name':'deploy/router/bootstrap.toml','protected_status':'NAME_ONLY_NOT_OPENED_STAT_OR_HASHED','source_files':{name:sha((W/name).read_bytes()) for name in sorted(allowed) if name!='docs/HANDOFF.md'},'source_qualification':'No tests, native resolution, install, current PG or phase acceptance yet'}
save('SOURCE_STATIC_PROOF.json',proof)
save('PREPARATION_FAILURES.json',{'status':'PRESERVED_PRE_EFFECT_PREPARATION_ONLY','failures':['Initial manifest read assumed dict; actual values are package-row lists, corrected before writes.','First apply_patch context did not match _pip_version boundary; atomic failure, no source edit.','First draft Ruff C901/arguments/branches failed; explicit request object and bounded new helper corrected without waiver.','Inline Python edit failed PowerShell quoting before mutation; corrected with apply_patch.','Literal count evaluator rejected HASH_B Name; corrected by counting literal AST sequence nodes without evaluating payloads.'],'runtime_or_lock_adoption':False})
p=W/'docs/HANDOFF.md'; prior=p.read_text(encoding='utf-8')
i=prior.index('\n',prior.index('## Now'))+1
entry='\nANSWER 2026-11-12 TO ROOT: AnyIO approved-maintenance source ready for review/qualification, NOT adopted. Existing HTTP branch now adds only strict single existing pure-wheel pin selection to actual scripts/lock.py resolve; original native architecture guard remains, all other versions/hashes/closure held, target exact hash, duplicate/wrong/new/noop pins refused; both reports must agree and manifest retains provenance. '+str(proof['new_case_count'])+' new refusal/positive cases UNRUN; all '+str(len(old_functions))+' original test functions AST exact. Ruff/format/Mypy2 GREEN saved maintenance-approved-v1/SOURCE_STATIC_PROOF.json. Actual official wheel c66/134521 verified all52 RECORD members, MIT, tag sockets exact; cutoffNov9/referenceNov12. Six affected locks and all other lock/policy/pyproject bytes unchanged. Needed next: Root review/currentPG/focused controls, genuine x86+aarch64 resolutions in governed windows, offline merge and strict one-pin proof, metadata release-age update, changed-dependency runtime gates. No emulation/fake current ARM report/SafeBox lock change. Root retains .3 SI9 window. Native baseline899dcc1PASS1FAIL and historical PAPER cause UNKNOWN preserved.\n\n'
after=prior[:i]+entry+prior[i:]
rows=after.splitlines()
for index,line in enumerate(rows):
    if line.startswith('| P5 HTTP cleanup676 real cancellation peer |'):
        rows[index]='| P5 HTTP cleanup676 real cancellation peer | Root anyio_maintenance / Windows NSDAA; existing HTTP branch | User-approved AnyIO4.16 maintenance source/static ready, '+str(proof['new_case_count'])+' new controls UNRUN; actual wheel/RECORD/tag verified. Locks UNCHANGED, genuine native resolutions and dependency/runtime qualification pending; .3 held by Root. Actual baseline1PASS1FAIL899dcc retained; PAPER cause UNKNOWN/full phase OPEN. |'
assert p.read_text(encoding='utf-8')==prior
p.write_text('\n'.join(rows)+'\n',encoding='utf-8')
git('add',*sorted(allowed))
git('commit','-m','feat: constrain approved dependency maintenance to one native resolved pin')
head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
assert not git('status','--porcelain','--','.',':(exclude)deploy/router/bootstrap.toml')
git('push','origin','codex/p5-http-cleanup-676')
packet={'head':head,'tree':tree,'branch':'codex/p5-http-cleanup-676','author_worktree':str(W),'proof_sha256':sha((B/'SOURCE_STATIC_PROOF.json').read_bytes()),'wheel_proof_sha256':sha((B/'WHEEL_VERIFIED.json').read_bytes()),'changed_paths':git('diff','--name-only',base,head).decode().splitlines(),'git_tracked_count':len([v for v in git('ls-tree','-r','--name-only','-z',head).split(b'\0') if v]),'new_controls':controls,'status':'SOURCE_FROZEN_STATIC_ONLY_NO_RESOLUTION_OR_RUNTIME_ACCEPTANCE'}
save('FROZEN.json',packet)
print(json.dumps(packet,indent=2))
