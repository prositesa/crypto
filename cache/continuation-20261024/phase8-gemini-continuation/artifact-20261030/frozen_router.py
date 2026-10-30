import os
os.environ["GIT_DIR"] = 'C:/Users/NSDAA/CRYPTO/.git/worktrees/CRYPTO1'
os.environ["GIT_WORK_TREE"] = 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\continuation-20261024\\phase8-gemini-continuation\\artifact-20261030\\source-1c672a0d8'
from pathlib import Path
import argparse
import ast
import hashlib
import json
import subprocess
import time
import zipfile

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = Path('C:/Users/NSDAA/.codex/worktrees/p8-gemini/CRYPTO')
CACHE = ROOT / '.cache/continuation-20261024/phase8-gemini-continuation/artifact-20261030'
HEAD = '1c672a0d8c39920f865ba73686e465cfe5e3c507'
SOURCE = CACHE / 'source-1c672a0d8'
ARCHIVE = CACHE / 'frozen-1c672a0d8.zip'
MANIFEST = CACHE / 'frozen-1c672a0d8-manifest.json'
IMAGE = 'trader-linux-test:c4c2f8cdce5c'

def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def output(*args: str) -> str:
    return subprocess.check_output(args, cwd=WORK, encoding='utf-8').strip()

def freeze() -> None:
    assert output('git', 'rev-parse', 'HEAD') == HEAD
    assert not output('git', 'status', '--porcelain')
    assert not SOURCE.exists() and not ARCHIVE.exists() and not MANIFEST.exists()
    subprocess.run(['git','archive','--format=zip','--output',str(ARCHIVE),HEAD],cwd=WORK,check=True)
    raw = subprocess.check_output(['git','ls-tree','-rz',HEAD],cwd=WORK)
    blobs = {}
    for entry in raw.split(b'\0'):
        if not entry: continue
        fields,name = entry.split(b'\t',1)
        mode,kind,oid = fields.decode('ascii').split()
        assert kind == 'blob'
        blobs[name.decode('utf-8')] = oid
    SOURCE.mkdir()
    with zipfile.ZipFile(ARCHIVE) as archive:
        assert archive.comment.decode('ascii') == HEAD
        files = [info for info in archive.infolist() if not info.is_dir()]
        assert {info.filename for info in files} == set(blobs)
        for info in files:
            target = (SOURCE / info.filename).resolve()
            assert target.is_relative_to(SOURCE.resolve())
            data = archive.read(info)
            assert hashlib.sha1(b'blob '+str(len(data)).encode('ascii')+b'\0'+data).hexdigest() == blobs[info.filename]
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
    manifest = {'head':HEAD,'archive_sha256':digest(ARCHIVE),'file_count':len(blobs),
                'files':{name:digest(SOURCE/name) for name in sorted(blobs)}, 'all_git_blobs_match':True}
    MANIFEST.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:manifest[key] for key in ('head','archive_sha256','file_count','all_git_blobs_match')}),flush=True)

def identities(manifest: dict) -> list[str]:
    problems = []
    if digest(ARCHIVE) != manifest['archive_sha256']: problems.append('archive')
    for name, expected in manifest['files'].items():
        path = SOURCE/name
        if not path.is_file() or digest(path) != expected: problems.append(name)
    return problems

def validate_selectors(selectors: list[str]) -> None:
    for selector in selectors:
        path, *names = selector.split('::')
        tree = ast.parse((SOURCE/path).read_text(encoding='utf-8'), filename=path)
        scope = tree.body
        for name in names:
            matches = [n for n in scope if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name == name]
            assert len(matches) == 1, selector
            scope = matches[0].body
        for node in ast.walk(tree):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args and isinstance(node.args[0],ast.Constant):
                assert 'request' not in [s.strip() for s in str(node.args[0].value).split(',')],path

def run(args: argparse.Namespace) -> None:
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    assert manifest['head'] == HEAD
    before = identities(manifest)
    assert not before, before
    validate_selectors(args.selectors)
    image_before = output('docker','image','inspect',IMAGE,'--format','{{.Id}}')
    assert image_before == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    assert not (SOURCE/'.cache/linux-gate'/args.label).exists()
    log = CACHE/(args.label+'.log')
    receipt_path = CACHE/(args.label+'-result.json')
    assert not log.exists() and not receipt_path.exists()
    command = ['C:/Python314/python.exe','-I',str(SOURCE/'scripts/linux_gate.py'),'router-pytest','--leg',args.leg,'--label',args.label,'--',*args.selectors]
    result = {key:manifest[key] for key in ('head','archive_sha256','file_count')}
    result.update(label=args.label,selectors=args.selectors,leg=args.leg,before=before,state='RUNNING',command=command,image_before=image_before,expected_passed=args.expected)
    receipt_path.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'label':args.label,'state':'RUNNING','log':str(log)}),flush=True)
    start = time.perf_counter()
    with log.open('w',encoding='utf-8',newline='\n') as stream:
        completed = subprocess.run(command,cwd=SOURCE,stdout=stream,stderr=subprocess.STDOUT,check=False)
    after = identities(manifest)
    image_after = output('docker','image','inspect',IMAGE,'--format','{{.Id}}')
    runs = sorted((SOURCE/'.cache/linux-gate'/args.label).glob('run-*/summary.json'))
    summary = json.loads(runs[-1].read_text(encoding='utf-8')) if runs else {}
    step = summary.get('steps',{}).get('pytest-'+args.leg,{})
    report = step.get('report',{})
    snapshot = summary.get('pack',{})
    qualified = (completed.returncode == 0 and not before and not after and image_before==image_after
                 and summary.get('verdict')=='GREEN' and summary.get('machine')=='aarch64'
                 and summary.get('python')=='3.14.8' and snapshot.get('files')==manifest['file_count']
                 and summary.get('router',{}).get('removed') is True and report.get('outcomes')=={'passed':args.expected}
                 and report.get('deselected')==0 and report.get('failures')==[] and report.get('skips')=={})
    result.update(exit=completed.returncode,seconds=time.perf_counter()-start,after=after,image_after=image_after,
                  summary=summary,qualified=qualified,state='QUALIFIED_FOCUSED_ONLY' if qualified else 'RED_OR_UNQUALIFIED',log_sha256=digest(log))
    receipt_path.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('label','state','exit','seconds','qualified','log_sha256')}),flush=True)
    if not qualified: raise SystemExit(1)

def gate(args: argparse.Namespace) -> None:
    manifest=json.loads(MANIFEST.read_text(encoding='utf-8'))
    before=identities(manifest); assert not before,before
    for path in (SOURCE/'tests').rglob('test_*.py'):
        tree=ast.parse(path.read_text(encoding='utf-8'),filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args and isinstance(node.args[0],ast.Constant):
                assert 'request' not in [s.strip() for s in str(node.args[0].value).split(',')],str(path)
    image_before=output('docker','image','inspect',IMAGE,'--format','{{.Id}}')
    assert image_before=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    assert not (SOURCE/'.cache/linux-gate'/args.label).exists()
    log=CACHE/(args.label+'.log'); receipt_path=CACHE/(args.label+'-result.json')
    assert not log.exists() and not receipt_path.exists()
    command=['C:/Python314/python.exe','-I',str(SOURCE/'scripts/linux_gate.py'),'gate','--label',args.label]
    result={key:manifest[key] for key in ('head','archive_sha256','file_count')}
    result.update(label=args.label,state='RUNNING',before=before,image_before=image_before,command=command,whole_phase8='OPEN')
    receipt_path.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'label':args.label,'state':'RUNNING','log':str(log)}),flush=True)
    start=time.perf_counter()
    with log.open('w',encoding='utf-8',newline='\n') as stream:
        completed=subprocess.run(command,cwd=SOURCE,stdout=stream,stderr=subprocess.STDOUT,check=False)
    after=identities(manifest)
    image_after=output('docker','image','inspect',IMAGE,'--format','{{.Id}}')
    runs=sorted((SOURCE/'.cache/linux-gate'/args.label).glob('run-*/summary.json'))
    summary=json.loads(runs[-1].read_text(encoding='utf-8')) if runs else {}
    counts=summary.get('counts',{})
    legs_valid=(set(counts)=={'pytest-A','pytest-B'} and all(set(c)=={'passed'} and c['passed']>0 for c in counts.values()))
    containers=summary.get('containers',{})
    metadata_valid=(set(containers)=={'tools','pytest-A','pytest-B'} and all(c.get('machine')=='x86_64' and c.get('python')=='3.14.8' for c in containers.values()))
    qualified=(completed.returncode==0 and not before and not after and image_before==image_after and summary.get('verdict')=='GREEN' and summary.get('findings')==[] and legs_valid and metadata_valid)
    result.update(exit=completed.returncode,seconds=time.perf_counter()-start,after=after,image_after=image_after,summary=summary,qualified=qualified,state='QUALIFIED_ARTIFACT_TOOL_GATE_ONLY' if qualified else 'RED_OR_UNQUALIFIED',log_sha256=digest(log))
    receipt_path.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('label','state','exit','seconds','qualified','log_sha256')}),flush=True)
    if not qualified: raise SystemExit(1)

parser=argparse.ArgumentParser()
sub=parser.add_subparsers(dest='command',required=True)
sub.add_parser('freeze')
p=sub.add_parser('pytest'); p.add_argument('--label',required=True); p.add_argument('--leg',default='B',choices=['A','B']); p.add_argument('--expected',type=int,required=True); p.add_argument('selectors',nargs='+')
p=sub.add_parser('gate'); p.add_argument('--label',required=True)
args=parser.parse_args()
if args.command=='freeze': freeze()
elif args.command=='gate': gate(args)
else: run(args)
