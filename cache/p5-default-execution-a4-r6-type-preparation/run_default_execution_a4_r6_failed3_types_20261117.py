from pathlib import Path
from datetime import datetime,timezone
import ast,hashlib,json,os,subprocess,time
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';sha=lambda b:hashlib.sha256(b).hexdigest();env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def xp(value):
    path=Path(value)
    if str(path).startswith('\\\\?\\'):
        return path
    assert path.is_absolute(), 'only absolute original paths are accepted'
    return Path('\\\\?\\'+str(path))
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=W,env=env)
D=R/'.cache/p5-default-execution-a4-r6-failed3-type';assert not D.exists();D.mkdir();M=D/'frozen-static-inputs';M.mkdir()
def save(name,j):
    with (D/name).open('xb') as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
    return sha((D/name).read_bytes())
# Complete public source name/OID check before any project source byte access.
meta=git('ls-files','-s','-z');names=[];aliases=[]
for item in meta.split(b'\0'):
    if not item:continue
    fields,name=item.split(b'\t',1);name=name.decode('utf-8');assert fields.split()[2]==b'0'
    if fields.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f':aliases.append(name)
    if name.endswith('.py') or name.endswith('/py.typed') or name in ('pyproject.toml','requirements.lock','requirements-dev.lock'):names.append(name)
assert aliases==['deploy/router/bootstrap.toml'] and len(names)==2112
raw=(TA/'candle-observer-r3-test1-integration-20261117-v1/STATIC_PHYSICAL2112_AFTER.json').read_bytes();assert sha(raw)=='6f2d5fcab93d3b61c90835b456ad7f7454738149e87b058032678558b508a95c';base=json.loads(raw)['physical2112'];assert set(base)==set(names)
physical={}
for name in names:
    assert name!='deploy/router/bootstrap.toml';b=(W/name).read_bytes();physical[name]={'sha256':sha(b),'bytes':len(b)};assert physical[name]==base[name];p=M/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
J=json.loads((R/'.cache/p5-candle-r8-failed2-type/JOB.json').read_bytes());p=Path(J['shadows']['src/trader/marketdata/candle_store.py']['original_delivery_path']);C=next(p for p in p.parents if p.name=='clock-publication-remedy-v1');G=C/'genuine-quote-statistics-producer-r14-v1/default-native-primary-market-execution-a-v1';p=xp(G/'final-r6/SOURCE_FREEZE.json');raw=p.read_bytes();assert sha(raw)=='12f5a13f1126339367ed4030227ef5c2d4181f04b3b89d5d353fe1215112a026';freeze=json.loads(raw);rows=freeze['files'];assert len(rows)==4
lease_raw=(TA/'P5_DEFAULT_NATIVE_PRIMARY_MARKET_EXECUTION4_CACHE_LEASE_20261117.json').read_bytes();assert sha(lease_raw)=='39ffae5a24d9669880dd09e1816649060ea432bd11359188b2850c48ef9208a9';lease=json.loads(lease_raw)
expected=dict(physical);targets=[];long_rows={}
for row in rows:
    n=row['logical_path'];before=lease['existing'].get(n);assert n in {'src/trader/sys/service/paper_service.py','src/trader/sys/service/paper_execution.py','tests/unit/service/test_native_paper_service.py','tests/unit/service/test_default_paper_execution.py'}
    if before is None:assert n not in physical and not git('ls-files','--',n).strip()
    else:assert physical[n]['sha256']==before
    p=xp(Path(freeze['delivery'])/n);b=p.read_bytes();assert sha(b)==row['sha256'];ast.parse(b.decode('utf-8'));q=M/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b);expected[n]={'sha256':sha(b),'bytes':len(b)};
    if n!='tests/unit/service/test_native_paper_service.py':targets.append(n);long_rows[n]={'path':str(p),'sha256':sha(b),'bytes':len(b)}
assert len(expected)==2114
assert set(targets)=={'src/trader/sys/service/paper_execution.py','src/trader/sys/service/paper_service.py','tests/unit/service/test_default_paper_execution.py'}
tool_raw=(R/'.cache/p5-factory-r5-type4/TOOL_IDENTITY.json').read_bytes();assert sha(tool_raw)=='4a7ee55e6ae9d90c17bd4f6cee63a0b2b0a97b57ebad80abed09ec20e7e6ff00';tools=json.loads(tool_raw)
source_head=git('rev-parse','HEAD').decode().strip();source_tree=git('rev-parse','HEAD^{tree}').decode().strip()
fh=save('FROZEN_SOURCE.json',{'source_head_at_copy':source_head,'source_tree_at_copy':source_tree,'source_git_metadata_sha256':sha(meta),'base2112':physical,'effective2114':expected,'overlay4':long_rows,'source_freeze_sha256':sha(raw),'source_review':'R5 independent6cee9fd8 source-only reused; R6 narrow typingdelta pending Root review; no runtimecredit','tool_manifest_sha256':sha(tool_raw),'protected':'NAME/OID only, all aliases checked beforeIO; zero protected content/stat/hash','purpose':'Mypy only immutable public static source fixture, not an active checkout/worktree/memory/runtime and not a wholegate'})
def capture():
    names_now={p.relative_to(M).as_posix() for p in M.rglob('*') if p.is_file()};assert names_now==set(expected),'staticarchive inventory changed'
    got={}
    for n in sorted(names_now):
        b=(M/n).read_bytes();got[n]={'sha256':sha(b),'bytes':len(b)}
    assert got==expected
    held={}
    for n,row in long_rows.items():
        b=xp(row['path']).read_bytes();assert sha(b)==row['sha256'] and b==(M/n).read_bytes();held[n]={'sha256':sha(b),'bytes':len(b)}
    t={}
    for name,row in tools['files'].items():
        b=xp(name).read_bytes();t[name]={'sha256':sha(b),'bytes':len(b)};assert t[name]==row
    assert sha((D/'FROZEN_SOURCE.json').read_bytes())==fh
    return {'archive2114':got,'long_short4':held,'tools':t,'frozen_source_manifest_sha256':fh,'runner_sha256':sha(Path(__file__).read_bytes())}
before=capture();bh=save('INPUTS_BEFORE.json',before);started=time.time();argv=[tools['python_executable'],'-I','-B','-X','utf8','-m','mypy','--config-file','pyproject.toml','--no-incremental','--cache-dir',str(D/'private-cache'),*sorted(targets)]
save('START.json',{'at':datetime.now(timezone.utc).isoformat(),'status':'FAILED_TARGETS3_R6_RUNNING','argv':argv,'cwd':str(M),'source_head_at_copy':source_head,'before_sha256':bh,'runtime':False,'authoritative_gate':False,'phase5':'OPEN'})
with (D/'MYPY.stdout.txt').open('xb') as out,(D/'MYPY.stderr.txt').open('xb') as err:
    child=subprocess.Popen(argv,cwd=M,env=env,stdout=out,stderr=err);save('PROCESS.json',{'pid':child.pid});code=child.wait()
after=capture();ah=save('INPUTS_AFTER.json',after);identity=before==after
rh=save('RESULT.json',{'status':'PASS' if code==0 and identity else 'RED' if identity else 'UNQUALIFIED_IDENTITY_FAILURE','process_exit':code,'all_public_archive2114_long4_tools_identity':identity,'source_head_at_copy':source_head,'before_sha256':bh,'after_sha256':ah,'source_freeze':'12f5a13f1126339367ed4030227ef5c2d4181f04b3b89d5d353fe1215112a026','targets':sorted(targets),'stdout_sha256':sha((D/'MYPY.stdout.txt').read_bytes()),'stderr_sha256':sha((D/'MYPY.stderr.txt').read_bytes()),'elapsed_seconds':round(time.time()-started,3),'runtime':False,'authoritative_gate':False,'phase5':'OPEN'})
print('RESULT',rh,'EXIT',code,'IDENTITY',identity,flush=True);raise SystemExit(0 if code==0 and identity else 1)
