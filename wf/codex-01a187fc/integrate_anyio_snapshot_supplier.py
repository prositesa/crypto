from pathlib import Path
import ast, hashlib, json, os, subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-http-cleanup-676'
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/snapshot-integration-v1'
B=Path('\\\\?\\'+str(B));assert not B.exists();B.mkdir()
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda r:hashlib.sha256(r).hexdigest()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env)
def save(n,v):(B/n).write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
assert git('rev-parse','CHERRY_PICK_HEAD').decode().strip()=='f40793de6c6c00f651ea9d349cb62be04cc7942d'
assert set(git('diff','--name-only','--diff-filter=U').decode().splitlines())=={'AGENTS.md','docs/HANDOFF.md'}
for n in ['AGENTS.md','docs/HANDOFF.md']:
    label=n.replace('/','_');(B/(label+'.conflict')).write_bytes((W/n).read_bytes())
    for stage in (1,2,3):(B/(label+f'.stage{stage}')).write_bytes(git('show',f':{stage}:{n}'))
    original=git('show',':2:'+n).decode('utf-8')
    if n=='AGENTS.md':
        rule='- Every snapshot or generic file-copy loop must apply the shared secret-name refusal to the relative string BEFORE constructing a file Path, stat/lstat, read or hash, including bootstrap.toml. Prune the existing secret-directory names before descent. Git tracking or a passing suite does not qualify privacy exclusion; prove the early boundary with synthetic no-filesystem sentinels and preserve prior unqualified runs.'
        if rule not in original:original+='\n'+rule+'\n'
    else:
        i=original.index('\n',original.index('## Now'))+1
        note='\nANSWER 2026-11-12 TO ROOT: Exact qualified snapshotfilter f407 ordinary cherry-pick integrated. Only docs conflicted; original stage1/2/3 and conflict bytes preserved in maintenance-approved-v1/snapshot-integration-v1, current AnyIO status/rules retained plus exact supplier privacy rule. Gate code delta is original snapshot early name guard; old other functions and existing test functions retained; no new runner behavior. This supersedes supplier old SOURCE_ONLY_UNRUN prose with Root accepted IRc327/1923local+7native historical qualification. Current composed source still requires Root PG/affected checks; all48 AnyIO controls and genuine resolutions UNRUN.\n\n'
        original=original[:i]+note+original[i:]
        row='| P5/P6 local snapshot protected-name refusal | Root qualified supplier / HTTP integration | Exact f407 integrated for privacy-safe local qualification; original IRc327/1923local1approvedskip+7native reused; current composition PG/affected scope pending. No protected physical file read/hash/credit. |\n'
        marker='| P5 HTTP cleanup676 real cancellation peer |';at=original.index(marker);original=original[:at]+row+original[at:]
    (W/n).write_text(original,encoding='utf-8')
def functions(raw):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(raw).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
old=functions(git('show','850f60210:scripts/linux_gate.py'));new=functions((W/'scripts/linux_gate.py').read_bytes());supplier=functions(git('show','f40793de6:scripts/linux_gate.py'))
assert set(new)==set(old);assert new['snapshot']==supplier['snapshot'];assert all(new[k]==v for k,v in old.items() if k!='snapshot')
before=functions(git('show','850f60210:tests/unit/scaffold/test_linux_gate.py'));after=functions((W/'tests/unit/scaffold/test_linux_gate.py').read_bytes());sup=functions(git('show','f40793de6:tests/unit/scaffold/test_linux_gate.py'))
assert all(after[k]==v for k,v in before.items());assert all(after[k]==sup[k] for k in set(after)-set(before))
for name in ['scripts/lock.py','tests/unit/scaffold/test_lock.py']:
    assert (W/name).read_bytes()==git('show','850f60210:'+name)
git('add','AGENTS.md','docs/HANDOFF.md');git('-c','core.editor=true','cherry-pick','--continue')
checks=[]
names=['scripts/lock.py','tests/unit/scaffold/test_lock.py','scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py']
for label,args in [('ruff',['ruff','check']),('format',['ruff','format','--check']),('mypy',['mypy'])]:
    d=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-I','-m',*args,*names],cwd=W,capture_output=True)
    (B/(label+'.stdout.txt')).write_bytes(d.stdout);(B/(label+'.stderr.txt')).write_bytes(d.stderr)
    checks.append({'name':label,'exit':d.returncode});assert d.returncode==0
head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
assert not git('status','--porcelain','--','.',':(exclude)deploy/router/bootstrap.toml')
git('push','origin','codex/p5-http-cleanup-676')
packet={'head':head,'tree':tree,'source850_lock_and48_controls_byte_exact':True,'snapshot_supplier':'f40793de6c6c00f651ea9d349cb62be04cc7942d','only_old_gate_function_changed':'snapshot','other_gate_definitions_held':len(old)-1,'old_test_definitions_held':len(before),'added_supplier_definitions_exact':len(after)-len(before),'checks':checks,'changed_paths_vs850':git('diff','--name-only','850f60210',head).decode().splitlines(),'tracked_count':len([r for r in git('ls-tree','-r','--name-only','-z',head).split(b'\0') if r]),'status':'SOURCE_INTEGRATION_STATIC_ONLY_CURRENT_PG_AND_RUNTIME_PENDING'}
save('FROZEN.json',packet);print(json.dumps(packet,indent=2))
