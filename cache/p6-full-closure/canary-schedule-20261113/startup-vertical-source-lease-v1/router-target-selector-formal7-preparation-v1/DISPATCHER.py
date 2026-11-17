"""Prepared formal PR206 affected7 driver. No action without Root's sealed cut.

The original receipt wrapper remains unchanged and non-diagnostic. This is
preparation only: NEW source and default-PG receipts have not been supplied.
"""
from pathlib import Path
import argparse
import ast
import concurrent.futures
import hashlib
import json
import os
import re
import stat
import subprocess
import time
import zipfile

R = Path('C:/Users/NSDAA/CRYPTO')
P = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-formal7-preparation-v1'
WRAPPER = P / 'run_with_receipt.py'
WRAPPER_SHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
OID7 = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
SOURCE3 = {
    'scripts/linux_gate.py': '589348cda3576975d39c8f3353e5a8be073bffdc6e3a7c48bfe1951f6a05d8dc',
    'tests/unit/scaffold/test_linux_gate.py': 'd9e9284c7423f8cdeccae5221ad92d22ed8072907d147f4ef5176d7b3a382de8',
    'tests/unit/scaffold/test_linux_gate_router.py': 'c39c147290550bb32ed3bf1d54a6e128bc5c5ef90f20a81911e166fa145fcfbc',
}
AFFECTED = (
    'tests/architecture',
    'tests/safebox/gate/test_si5c_system.py',
    'tests/unit/scaffold/test_linux_gate.py',
    'tests/unit/scaffold/test_linux_gate_router.py',
    'tests/unit/scaffold/test_linux_gate_serial.py',
    'tests/unit/scaffold/test_linux_si9_root_control.py',
    'tests/unit/scaffold/test_root_namespace_view.py',
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')


def git(tree, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-C', str(tree), *args],
                                   env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0'})


def path_name(name):
    assert re.fullmatch(r'[A-Za-z0-9_./\[\]-]+', name)
    reserved = {'CON','PRN','AUX','NUL','CLOCK$','CONIN$','CONOUT$'} | {'COM'+str(i) for i in range(1,10)} | {'LPT'+str(i) for i in range(1,10)}
    assert all(p not in ('','.','..') and not p.endswith(('.', ' ')) and p.split('.',1)[0].upper() not in reserved for p in name.split('/'))
    assert name.rsplit('/',1)[-1].casefold() != 'bootstrap.toml'
    return name


def metadata(raw, index=False):
    assert raw and raw.endswith(b'\0') and b'\0\0' not in raw
    rows, folded = {}, set()
    for record in raw[:-1].split(b'\0'):
        fields, named = record.split(b'\t',1)
        a,b,c = fields.decode('ascii').split()
        mode, kind, oid = (a,'blob',b) if index else (a,b,c)
        assert not index or c == '0'
        name = path_name(named.decode('utf-8'))
        assert mode in ('100644','100755') and kind == 'blob'
        assert re.fullmatch('[0-9a-f]{40}', oid) and oid != OID7
        assert name not in rows and name.casefold() not in folded
        rows[name] = (mode, oid); folded.add(name.casefold())
    return rows


def capture(tree, cut, out):
    head = git(tree,'rev-parse','HEAD').decode().strip()
    assert head == cut['head'] and git(tree,'rev-parse','HEAD^{tree}').decode().strip() == cut['tree']
    raw = git(tree,'ls-tree','-r','-z','HEAD'); rows = metadata(raw)
    index = git(tree,'ls-files','--stage','-z'); assert metadata(index, True) == rows
    assert len(rows) == cut['count']
    save(out.with_suffix('.metadata.json'), {'head':head,'tree':cut['tree'],'rows':rows,'index_sha256':sha(index)})
    assert not git(tree,'status','--porcelain').strip()
    hashes = {}
    with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as archive:
        for name, (_mode, oid) in rows.items():
            leaf = tree
            for component in name.split('/'):
                leaf = leaf/component; info = leaf.lstat()
                assert not stat.S_ISLNK(info.st_mode) and not (getattr(info,'st_file_attributes',0)&0x400)
            assert stat.S_ISREG(info.st_mode)
            body = leaf.read_bytes()
            assert hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest() == oid
            hashes[name] = sha(body); archive.writestr(name, body)
    assert git(tree,'ls-tree','-r','-z','HEAD') == raw and git(tree,'ls-files','--stage','-z') == index
    assert git(tree,'rev-parse','HEAD').decode().strip() == cut['head']
    save(out.with_suffix('.hashes.json'), hashes)
    return hashes


def selectors(tree, rows):
    selected = []
    for prefix in AFFECTED:
        matches = [name for name in rows if name == prefix or name.startswith(prefix+'/')]
        assert matches, prefix
        for name in matches:
            if not name.endswith('.py'): continue
            parsed = ast.parse((tree/name).read_text(encoding='utf-8'))
            for node in ast.walk(parsed):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
                    try: value = ast.literal_eval(node.args[0])
                    except (ValueError,TypeError): continue
                    names = value.split(',') if isinstance(value,str) else value
                    assert 'request' not in [x.strip() for x in names]
            selected.append(name)
    return selected


def receipt_pin(record):
    path = Path(record['path'])
    assert path.is_absolute() and path.is_relative_to(R/'.cache/p6-full-closure')
    raw = path.read_bytes(); assert sha(raw) == record['sha256']
    return json.loads(raw)


def qualify(release):
    assert release['driver_sha256'] == sha(Path(__file__).read_bytes())
    assert release['root_review_closed'] is True and release['queue_release'] is True
    assert release['pr203_verified_merged'] is True
    claim = receipt_pin(release['source_claim'])
    pg = receipt_pin(release['default_pg_result'])
    cut = {key:claim[key] for key in ('head','tree','count')}
    assert re.fullmatch('[0-9a-f]{40}',cut['head']) and re.fullmatch('[0-9a-f]{40}',cut['tree'])
    assert type(cut['count']) is int and cut['count'] > 0
    assert claim['source3_sha256'] == SOURCE3
    assert (pg['head'],pg['tree'],pg['exit']) == (cut['head'],cut['tree'],0)
    assert pg['included_RAW_and_all_metadata_before_after_exact'] is True
    assert pg['tool_sha256'] == 'e64257c0d6a1b8384973b2d5a08c3a18c8e523e223331210d308a805ffbf12d5'
    assert set(pg['actual_affected_paths']) == set(AFFECTED)
    assert claim['effective_current203_docs_qualified'] is True
    assert pg['default_origin_main'] == git(R,'rev-parse','origin/main').decode().strip()
    assert pg['default_merge_base'] == git(R,'merge-base',pg['default_origin_main'],cut['head']).decode().strip()
    rows = metadata(git(R,'ls-tree','-r','-z',cut['head']))
    assert len(rows)==cut['count'] and git(R,'rev-parse',cut['head']+'^{tree}').decode().strip()==cut['tree']
    return cut


def job(work, name, kind, leg, target, out, tools):
    for path, raw in tools.items(): assert path.read_bytes()==raw
    command = ['C:/Python314/python.exe','-I',str(WRAPPER),str(work),name,kind,'--leg',leg,'--label',name]
    if target: command += ['--target',target]
    command += ['--',*AFFECTED]
    save(out/'START.json', {'argv':command,'utc_ns':time.time_ns()})
    with (out/'stdout.log').open('wb') as stdout, (out/'stderr.log').open('wb') as stderr:
        process = subprocess.Popen(command,stdout=stdout,stderr=stderr)
        save(out/'PROCESS.json',{'pid':process.pid}); code=process.wait()
    folder=work/'.cache/linux-gate'/name
    # Preserve all original outcome evidence before any qualifying assertion.
    artifacts={}
    for path in folder.rglob('*'):
        if path.is_file():
            rel=path.relative_to(folder);raw=path.read_bytes();dest=out/'original'/rel
            dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw);artifacts[str(rel)]=sha(raw)
    save(out/'ARTIFACTS.json',artifacts)
    for path, raw in tools.items(): assert path.read_bytes()==raw
    receipt=json.loads((folder/'receipt.json').read_text(encoding='utf-8'))
    canonical=R/'.cache/integration/receipts'/(name+'.json')
    assert canonical.read_bytes()==(folder/'receipt.json').read_bytes()
    assert code==0 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    assert receipt['scope'] != 'DIAGNOSTIC_NOT_QUALIFYING'
    if target:
        summaries=list(folder.rglob('summary.json'));assert len(summaries)==1
        summary=json.loads(summaries[0].read_text(encoding='utf-8'))
        assert summary['target']['name']==target and summary['router']['removed'] is True
        assert summary['verdict']=='GREEN' and not summary['findings']
    return {'label':name,'exit':code,'receipt':receipt,'artifact_hashes':artifacts}


def execute(release):
    cut=qualify(release)
    tools={WRAPPER:WRAPPER.read_bytes()};assert sha(tools[WRAPPER])==WRAPPER_SHA
    # x86 original845 invokes a sibling affected-only checker. Never pretend
    # the new private default-only e642 accepts that distinct ABI.
    scope=receipt_pin(release['x86_scope_companion_review'])
    assert scope['approved'] is True
    checker=P/'pregate.py';tools[checker]=checker.read_bytes()
    assert sha(tools[checker])==scope['checker_sha256']
    tools[Path(__file__)]=Path(__file__).read_bytes()
    D=P/'actual';D.mkdir(exist_ok=False);save(D/'RELEASE.json',release)
    works={};before={};results=[];errors=[]
    for key in ('armA','armB','x86A','x86B'):
        work=R/'.claude/worktrees'/('p6-target206-formal7-'+key.lower()+'-'+cut['head'][:9])
        assert not work.exists()
        subprocess.run(['git','-C',str(R),'worktree','add','--detach',str(work),cut['head']],check=True)
        before[key]=capture(work,cut,D/(key+'-before.zip'))
        assert all(before[key][n]==h for n,h in SOURCE3.items())
        selectors(work,before[key]);works[key]=work
    # Native originalmetrics must be independently approved/reviewed, bound to
    # exactly test2/test3 and4GiB. Evidence absence never becomes a pass.
    metrics=receipt_pin(release['native_metrics_qualification'])
    assert metrics['targets']==['test2','test3'] and metrics['ready'] is True
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures={pool.submit(job,works[k],'FORMAL206-'+k+'-'+cut['head'][:9],'router-pytest',leg,target,D/k,tools):k
                     for k,leg,target in [('armA','A','test2'),('armB','B','test3')]}
            for future,key in futures.items():
                try:results.append(future.result())
                except BaseException as e:errors.append({'job':key,'error':str(e),'kind':type(e).__name__})
        # Exactly one Docker job at a time, after explicit queue release.
        if not errors:
            for key,leg in [('x86A','A'),('x86B','B')]:
                try:results.append(job(works[key],'FORMAL206-'+key+'-'+cut['head'][:9],'pytest',leg,None,D/key,tools))
                except BaseException as e:errors.append({'job':key,'error':str(e),'kind':type(e).__name__});break
    finally:
        after={}
        for key,work in works.items():
            try:after[key]=capture(work,cut,D/(key+'-after.zip'))==before[key]
            except BaseException as e:errors.append({'after':key,'error':str(e),'kind':type(e).__name__})
        save(D/'RESULT.json',{'source':cut,'results':results,'errors':errors,'after_equal':after,'component_only':True,'whole_phase_acceptance':False})
    assert not errors and all(after.values())


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--execute',action='store_true');parser.add_argument('--release-json',type=Path)
    args=parser.parse_args()
    if not args.execute or args.release_json is None:raise SystemExit('PREPARATION ONLY: Root new-source/PG/queue release required')
    execute(json.loads(args.release_json.read_text(encoding='utf-8')))
