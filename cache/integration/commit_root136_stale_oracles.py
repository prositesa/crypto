from pathlib import Path
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-image-input-identity';Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union/template-name-v1'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
base=git('rev-parse','HEAD');assert base=='0520c803b2d289e3ea9880eb580300aaf4205c5b'
changes={
'tests/unit/deploy/test_container_checks.py':('assert len(files) == 20','assert len(files) == 21'),
'tests/unit/deploy/test_entrypoint_static.py':('["COPY", "--chmod=0444", "safe-box-wheels/*.whl", "/opt/wheels/safebox/"]','["COPY", "--chmod=0444", "safe-box-wheels/*.whl", "/opt/wheels/safebox/"],\n        ["COPY", "--chmod=0444", "safe-box-wheels/safebox.lock", "/opt/wheels/safebox.lock"],'),
'tests/unit/deploy/test_wrappers_static.py':('"No new image build"','"No image build, router deployment, official CLI download, provider call or sign-in"'),
}
proof={}
for name,(old,new) in changes.items():
    before=git('show',base+':'+name);after=(W/name).read_text(encoding='utf-8')
    assert after.count(new)==1 and before.count(old)==1
    inverse=after.replace(new,old,1)
    assert ast.dump(ast.parse(inverse))==ast.dump(ast.parse(before)),name
    proof[name]={'inverse_whole_module_exact':True,'sha256':hashlib.sha256((W/name).read_bytes()).hexdigest()}
assert set(git('diff','--name-only').splitlines())=={*changes,'AGENTS.md','docs/HANDOFF.md'}
p=W/'docs/HANDOFF.md';prior=p.read_bytes();hf=prior.decode('utf-8').replace('\r\n','\n');hf=hf.replace('statics/currentPG/3failedrerun next;','3py Ruff/format/mypyGREEN; currentPG/3failedrerun next;').replace('Statics/currentPG/failed3 and full affected/nativeARM/train/build/deploy OPEN.','3py Ruff/format/mypyGREEN; currentPG/failed3 and full affected/nativeARM/train/build/deploy OPEN.');assert p.read_bytes()==prior;p.write_text(hf,encoding='utf-8',newline='\n')
record={'base':base,'actual_native_before':'ROOT136-TEMPLATE-0520 cleanRED3/382PASS; originalfailureandrawretained','change':'Only3 exact dependent oracles; product/config/source/copy/runtime/filter/gate/legacy allbyteexact','whole_module_inverse':proof,'statics':'3py ruff/format/mypyGREEN','native_after':'UNRUN; do not replay382unchangedPASS. Original3failed/thenuncollectedaffected necessary only.','rule':'48 extended dependentliteral/COPY/doc oracle contract'}
for c in [['git','diff','--check'],['git','add','--',*changes,'AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','test: qualify exact image source and locked wheel inputs'],['git','push','origin','codex/p6-image-input-identity']]:subprocess.run(c,cwd=W,check=True)
record['head']=git('rev-parse','HEAD');(Q/'THREE_ORACLE_COMMIT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps(record))
