"""Finite one-source static preparation and immutable one-hunk packet."""
from pathlib import Path
import ast
import datetime
import difflib
import hashlib
import json
import shutil
import subprocess
import tempfile
import zipfile

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
REL='src/trader/risk/paper_config.py'
RUFF='C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
PYTHON='C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
logs=OUT/'static-01'
logs.mkdir(exist_ok=False)
before=(OUT/'before'/REL).read_bytes()
candidate=(OUT/'candidate'/REL).read_bytes()
decision=json.loads((OUT/'DECISION.json').read_text(encoding='utf-8'))
assert candidate.replace(decision['new'].encode(),decision['old'].encode()) == before
assert (ROOT/REL).read_bytes() == before
ast.parse(candidate)
results={'AST':0,'scope':'STATIC_SOURCE_PREPARATION_ONLY_NO_RUNTIME'}

def run(command,label,data=None,seconds=120):
    proc=subprocess.Popen(command,cwd=ROOT,stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW)
    (logs/(label+'.process.json')).write_text(json.dumps({'pid':proc.pid,'command':command},indent=2)+'\n',encoding='utf-8')
    try:
        stdout,stderr=proc.communicate(data,timeout=seconds)
    except subprocess.TimeoutExpired:
        stopped=subprocess.run(['C:/Windows/System32/taskkill.exe','/PID',str(proc.pid),'/T','/F'],capture_output=True)
        (logs/(label+'.owned-timeout-stop.txt')).write_bytes(stopped.stdout+stopped.stderr)
        if stopped.returncode != 0:
            raise RuntimeError('OWNED_CHILD_CLEANUP_UNCONFIRMED '+str(proc.pid))
        stdout,stderr=proc.communicate()
        (logs/(label+'.stdout.txt')).write_bytes(stdout)
        (logs/(label+'.stderr.txt')).write_bytes(stderr)
        raise RuntimeError('Static deadline; no pass '+label)
    (logs/(label+'.stdout.txt')).write_bytes(stdout)
    (logs/(label+'.stderr.txt')).write_bytes(stderr)
    return proc.returncode

for label,command in (('Ruff',['check','--no-cache']),('format',['format','--check'])):
    results[label]=run([RUFF,*command,'--stdin-filename',str(ROOT/REL),'-'],label,candidate)
parent=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache').resolve()
cache=Path(tempfile.mkdtemp(prefix='mypy-p5-config-close-',dir=parent)).resolve()
assert cache.parent==parent and cache.name.startswith('mypy-p5-config-close-')
command=[PYTHON,'-m','mypy','--strict','--show-traceback','--cache-dir',str(cache),'--shadow-file',str(ROOT/REL),str(OUT/'candidate'/REL),str(ROOT/REL)]
try:
    results['strict_Mypy']=run(command,'mypy',seconds=900)
finally:
    assert cache.resolve().parent==parent and cache.name.startswith('mypy-p5-config-close-')
    shutil.rmtree(cache)
    results['owned_fresh_cache_removed']=not cache.exists()
(logs/'results.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
assert all(results[key]==0 for key in ('AST','Ruff','format','strict_Mypy'))

for name,left,right in (('CONFIG_CLOSE_CURRENT.patch',before,candidate),('CONFIG_CLOSE_CURRENT.inverse.patch',candidate,before)):
    delta=''.join(difflib.unified_diff(left.decode().splitlines(keepends=True),right.decode().splitlines(keepends=True),fromfile='a/'+REL,tofile='b/'+REL))
    (OUT/name).write_text(delta,encoding='utf-8',newline='')
replay=OUT/'inverse-proof'
target=replay/REL
target.parent.mkdir(parents=True,exist_ok=False)
target.write_bytes(before)
for patch_name,expected in (('CONFIG_CLOSE_CURRENT.patch',candidate),('CONFIG_CLOSE_CURRENT.inverse.patch',before)):
    command=['git','apply','--directory='+replay.relative_to(ROOT).as_posix(),str(OUT/patch_name)]
    checked=subprocess.run([*command[:2],'--check',*command[2:]],cwd=ROOT,capture_output=True)
    assert checked.returncode==0,checked.stderr
    applied=subprocess.run(command,cwd=ROOT,capture_output=True)
    assert applied.returncode==0,applied.stderr
    assert target.read_bytes()==expected
assert (ROOT/REL).read_bytes()==before
assert hashlib.sha256((OUT.parent/'MANIFEST.json').read_bytes()).hexdigest()=='adb07688e426d19d2de0faa59ec84a441e4ad386071040be1b085a3ae8ddda5f'
proof={'before_sha256':hashlib.sha256(before).hexdigest(),'candidate_sha256':hashlib.sha256(candidate).hexdigest(),
    'one_exact_final_check_replacement_inverse_restores_all_source_bytes':True,'forward_inverse_applied_only_owned_cache':True,
    'only_call_argument_changes':'final _fee_current root argument becomes actual repository._capture_root()',
    'preserved':'same _fee_current behavior, active/registration/genesis association, all financial/model validation, sticky-close refusal and harmless clock/financial successor tests; no new Root equality or provenance/census guard',
    'source_tracked_unchanged':True,'main_four_test_packet_unchanged':True,'results':results,
    'runtime':False,'root_decision':'D-P5-CONFIG-CLOSE-CURRENT-READ-20261125'}
(OUT/'DELTA-PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
members=[]
for prefix in ('before','candidate','static-01'):
    members.extend(p for p in (OUT/prefix).rglob('*') if p.is_file())
members.extend(OUT/name for name in ('DECISION.json','PURE-FACTORY-PROOF.json','DELTA-PROOF.json','CONFIG_CLOSE_CURRENT.patch','CONFIG_CLOSE_CURRENT.inverse.patch','build_source.py','prepare_freeze.py'))
inventory={p.relative_to(OUT).as_posix():{'size':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(members)}
manifest={'base':decision['base'],'frozen_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'root_head_at_freeze':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'source_path':REL,'scope':'CACHE only, one approved hunk; Root adoption/review/Linux qualification remain','main_test_packet_manifest_sha256':'adb07688e426d19d2de0faa59ec84a441e4ad386071040be1b085a3ae8ddda5f','members':inventory}
(OUT/'MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
members.append(OUT/'MANIFEST.json')
archive=OUT/'CONFIG-CLOSE-CURRENT.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in members:
        z.write(path,path.relative_to(OUT).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==len(members)
    for path in members:
        assert z.read(path.relative_to(OUT).as_posix())==path.read_bytes()
delivery={'path':REL,'manifest_sha256':hashlib.sha256((OUT/'MANIFEST.json').read_bytes()).hexdigest(),'patch_sha256':hashlib.sha256((OUT/'CONFIG_CLOSE_CURRENT.patch').read_bytes()).hexdigest(),'inverse_sha256':hashlib.sha256((OUT/'CONFIG_CLOSE_CURRENT.inverse.patch').read_bytes()).hexdigest(),'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'archive_member_count':len(members),'archive_CRC_and_all_bytes_verified':True,'results':results,'source_tracked_unchanged':True,'runtime':False}
(OUT/'DELIVERY.json').write_text(json.dumps(delivery,indent=2)+'\n',encoding='utf-8')
print(json.dumps(delivery))
