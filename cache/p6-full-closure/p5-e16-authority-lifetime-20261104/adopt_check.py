import hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');O=pathlib.Path(__file__).parent
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
assert not git(W,'status','--porcelain');assert git(W,'branch','--show-current')=='codex/p5-e17-live-authority-read'
old=git(W,'rev-parse','HEAD');assert old=='930d7133cbfe55eb2b0080300a4a9e89b3f86165'
ready=O/'SOURCE_READY.json';assert hashlib.sha256(ready.read_bytes()).hexdigest()=='179303b984251a14123b4ad896430fdbe87d0aa07d16d2b8215b482e39ad1442'
d=json.loads(ready.read_text(encoding='utf-8'));assert hashlib.sha256((W/'src/trader/sys/control/authority.py').read_bytes()).hexdigest()==d['base_sha256']
git(W,'switch','-c','codex/p5-authority-lifetime','9cb7b6741e615205d6d821f89cc0ccd9abd043ab')
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');s=s.replace('Rootgit/static/native/review/CORE400; NEXTsource+meaningfultests/cacheREADY then actualownerintegration;', 'SOURCE_READY179303/finaldiff359precoord/alloldauthoritybodyASTnormalizedheld; RootadoptiononreusedauthorityWT/930drefpreserved. NEXTstatic/newDATAhosttest/native/review/CORE400 then actualownerintegration;')
for root in (B,W):
    (root/'docs/HANDOFF.md').write_bytes(s.encode('utf-8'));git(root,'add','docs/HANDOFF.md');git(root,'commit','-m','docs: adopt finite authority lifetime on preserved control dependencies')
for p,pin in d['files'].items():
    raw=(O/'files'/p).read_bytes();assert hashlib.sha256(raw).hexdigest()==pin['sha256'];dest=W/p
    if p.startswith('tests/'):assert not dest.exists()
    dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
(O/'ROOT-ADOPTION.json').write_text(json.dumps({'previous_authority_ref':old,'branch':git(W,'branch','--show-current'),'base':git(W,'rev-parse','HEAD'),'source_READY':hashlib.sha256(ready.read_bytes()).hexdigest(),'native_unrun':True,'host_DATA_unrun':True},indent=2),encoding='utf-8')
paths=list(d['files']);exe=str(B/'.venv/Scripts/python.exe');results={}
for name,args in [('ruff',['ruff','check','--no-cache',*paths]),('format',['ruff','format','--no-cache','--check',*paths]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(O/'mypy-cache'),*paths])]:
    r=subprocess.run([exe,'-I','-B','-m',*args],cwd=W,capture_output=True);raw=r.stdout+r.stderr;(O/(name+'-first.log')).write_bytes(raw)
    results[name]={'exit':r.returncode,'sha256':hashlib.sha256(raw).hexdigest()};(O/'STATIC-FIRST.json').write_text(json.dumps(results,indent=2),encoding='utf-8');print(name,r.returncode,raw.decode('utf-8',errors='replace')[:3000],flush=True)
    if r.returncode:raise SystemExit(r.returncode)
command=[exe,'-I','-B','-m','pytest','-q','-o','pythonpath='+W.as_posix(),'-o','addopts=','tests/unit/control/test_authority_lifetime.py']
r=subprocess.run(command,cwd=W,capture_output=True);raw=r.stdout+r.stderr;(O/'HOST-DATA-FIRST.log').write_bytes(raw)
(O/'HOST-DATA-FIRST.json').write_text(json.dumps({'exit':r.returncode,'raw_sha256':hashlib.sha256(raw).hexdigest(),'platform':'Windows host pure DATA/threads only, NOT native Linux or gate acceptance','argv':command},indent=2),encoding='utf-8');print('HOST DATA',r.returncode,raw.decode('utf-8',errors='replace')[-5000:],flush=True)
raise SystemExit(r.returncode)
