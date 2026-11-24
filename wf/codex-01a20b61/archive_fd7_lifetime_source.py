"""Immutable bounded helper source delivery, no product/test execution."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile
C=Path('C:/Users/NSDAA/CRYPTO')
W=C/'.claude/worktrees/p6-fd7-process-lifetime-01a20b61'
O=C/'.cache/integration/p6-fd7-process-lifetime-01a20b61/ordering-repair-v2'
HEAD='9b8c483bfa2b261c317ab6726a79ff2aaaaeb2be'
BASE='2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6'
CAUSAL='f0c6754e232d29ab0e768ccc525f777e323f727d'
SOURCE=['tests/unit/dash/test_server_inherited_tls.py','tests/unit/dash/test_inherited_tls_process_lifetime.py']
def sha(raw):return hashlib.sha256(raw).hexdigest()
def git(*args):return subprocess.run(['git','-C',str(W),*args],check=True,capture_output=True).stdout
if git('rev-parse','HEAD').decode().strip()!=HEAD or git('status','--porcelain'):raise RuntimeError('clean actual head required')
changed=git('diff',BASE,HEAD,'--name-only').decode().splitlines()
if set(changed)!=set(SOURCE)|{'docs/HANDOFF.md','docs/spec/lessons.md'}:raise RuntimeError('outside finite lease')
files={}
pins={}
for name in changed:
    raw=git('show',HEAD+':'+name)
    disk=(W/name).read_bytes()
    if raw!=disk and (not name.startswith('docs/') or disk.replace(b'\r\n',b'\n')!=raw):raise RuntimeError('actual source drift')
    files['source/'+name]=raw
    pins[name]={'sha256':sha(raw),'git_blob':git('rev-parse',HEAD+':'+name).decode().strip(),'size':len(raw)}
for name in SOURCE:
    files['measured-causal-source/'+name]=git('show',CAUSAL+':'+name)
    files['measured-success-causal-source/'+name]=git('show','a37f4fec05dfc5f773b87a136b96d324e7504aac:'+name)
files['PATCH.full-index.patch']=git('diff','--binary','--full-index',BASE,HEAD,'--',*changed)
for area in ['causal-baseline-v1','repair-v1','repair-v2','repair-v3','repair-v4','success-causal-v1','success-causal-v2','ordering-repair-v1','ordering-repair-v2']:
    for name in ['source-guard.json','ruff.log','format.log','mypy.log','independent-review.json']:
        path=O.parent/area/name
        if path.exists():files['static/'+area+'/'+name]=path.read_bytes()
proof={'source_head':HEAD,'base':BASE,'causal_head':CAUSAL,'pins':pins,'patch_sha256':sha(files['PATCH.full-index.patch']),
       'all_other_source_and_test_Git_objects_held':True,'same_native_SCRIPT_command_bundle_and_public_profile_AST_held':True,
       'native4_UNRUN':True,'production17_SBX_and_budgets_held':True,'whole_phase_acceptance':False}
files['source-delivery.json']=(json.dumps(proof,indent=2,sort_keys=True)+'\n').encode()
archive=O/'SOURCE-DELIVERY.zip'
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for n,raw in sorted(files.items()):z.writestr(n,raw)
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None or set(z.namelist())!=set(files) or any(z.read(n)!=raw for n,raw in files.items()):raise RuntimeError('archive byte/CRC failure')
proof.update({'archive':str(archive),'archive_sha256':sha(archive.read_bytes()),'archive_members_crc_bytes':len(files)})
(O/'source-delivery.json').write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps(proof))
