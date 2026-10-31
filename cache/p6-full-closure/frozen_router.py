from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys
import tarfile
import time

work=Path(sys.argv[1]);target=Path(sys.argv[2]);label=sys.argv[3];selectors=sys.argv[4:]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=work,encoding='utf-8').strip()
manifest=json.loads((target/'manifest.json').read_text(encoding='utf-8'))
def identity():
    errors=[]
    for name,pin in manifest['files'].items():
        for base in (work,target/'source'):
            if not (base/name).is_file() or sha(base/name)!=pin:errors.append(str(base/name))
    if sha(target/'frozen.zip')!=manifest['archive_sha256']:errors.append('ZIP')
    if git('rev-parse','HEAD')!=manifest['head']:errors.append('HEAD')
    if git('status','--porcelain'):errors.append('WORKTREE')
    return errors
assert not identity()
for selector in selectors:
    name,*parts=selector.split('::');p=target/'source'/name;assert p.is_file();tree=ast.parse(p.read_text(encoding='utf-8'));nodes=tree.body
    for part in parts:
        found=[n for n in nodes if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==part];assert len(found)==1;nodes=found[0].body
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
            try:names=ast.literal_eval(n.args[0])
            except (ValueError,TypeError):continue
            assert 'request' not in ([s.strip() for s in names.split(',')] if isinstance(names,str) else names)
out=target/(label+'-router-result.json');log=target/(label+'-router.log');assert not out.exists() and not log.exists()
wrapper=sha(Path(__file__));command=[sys.executable,'-I','-B',str(work/'scripts/linux_gate.py'),'router-pytest','--leg','B','--label',label,'--',*selectors]
record={k:v for k,v in manifest.items() if k!='files'};record.update(state='RUNNING',qualified=False,phase_closed=False,argv=command,label=label,wrapper_sha256=wrapper)
out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'state':'RUNNING_ROUTER','source':manifest['head'],'files':manifest['file_count'],'label':label}),flush=True)
started=time.perf_counter()
with log.open('w',encoding='utf-8') as stream:completed=subprocess.run(command,cwd=work,stdout=stream,stderr=subprocess.STDOUT,check=False)
after=identity();runs=sorted((work/'.cache/linux-gate'/label).glob('run-*/summary.json'));summary=json.loads(runs[-1].read_text(encoding='utf-8')) if runs else {}
pack_verified=False;pack_path=None
if runs:
    packs=[p for p in runs[-1].parent.iterdir() if p.is_file() and (p.name.endswith('.tar.gz') or p.name.endswith('.tgz'))]
    for pack in packs:
        with tarfile.open(pack,'r:gz') as archive:
            actual={}
            for member in archive.getmembers():
                if member.name.startswith('work/') and member.isfile():
                    stream=archive.extractfile(member);assert stream is not None
                    actual[member.name.removeprefix('work/')]=hashlib.sha256(stream.read()).hexdigest()
            if actual==manifest['files']:pack_verified=True;pack_path=str(pack)
qualified=completed.returncode==0 and not after and sha(Path(__file__))==wrapper and summary.get('verdict')=='GREEN' and summary.get('machine')=='aarch64' and summary.get('python')=='3.14.8' and summary.get('router',{}).get('removed') is True and pack_verified
record.update(state='QUALIFIED_ROUTER_FOCUSED_ONLY' if qualified else 'RED_OR_UNQUALIFIED',qualified=qualified,exit=completed.returncode,seconds=time.perf_counter()-started,after=after,summary=summary,pack_exact_frozen_Git_tree=pack_verified,pack_path=pack_path,log_sha256=sha(log))
out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:record[k] for k in ('state','qualified','exit','seconds','log_sha256')}),flush=True);print(log.read_text(encoding='utf-8')[-5000:],flush=True)
raise SystemExit(0 if qualified else 1)
