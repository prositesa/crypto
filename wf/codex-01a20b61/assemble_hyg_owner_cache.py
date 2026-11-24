from __future__ import annotations
import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess

REPO=Path('C:/Users/NSDAA/CRYPTO');AREA=REPO/'.cache/integration/p6-hyg-owner-repair-01a20b61'
OUT=AREA/'assembly-v1';assert not OUT.exists();OUT.mkdir()
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
clock=json.loads((AREA/'clock/MANIFEST.json').read_bytes());receiver=json.loads((AREA/'receiver/MANIFEST.json').read_bytes());dispatch=json.loads((AREA/'dispatch/PREPARATION.json').read_bytes())
assert SHA((AREA/'clock/MANIFEST.json').read_bytes())=='9b4ebed31d78ac532afb1df9e52f63a0e737f964cf4a2d8a4b2951fa22eb5d43'
assert SHA((AREA/'receiver/MANIFEST.json').read_bytes())=='502161f175f5d9eaec3627e29324a671525a0bba6b1cc087370e12062e3e057e'
variants={}
for label,info in dispatch['variants'].items():
    head=info['head'];tree=OUT/label/'tree';tree.mkdir(parents=True)
    paths=set(info['files'])|set(receiver['scope'][label]['source_files'])|set(clock['source_files']);assert len(paths)==8
    before={}
    for path in sorted(paths):
        raw=subprocess.run(['git','show',f'{head}:{path}'],cwd=REPO,check=True,stdout=subprocess.PIPE).stdout
        before[path]=raw;target=tree/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        assert target.resolve().is_relative_to(AREA.resolve())
    patches=[AREA/'clock/CLOCK_RESOURCE_PORT.patch',Path(receiver['scope'][label]['patch_path']),Path(info['patch'])]
    records=[]
    for index,patch in enumerate(patches):
        prefix=tree.relative_to(REPO).as_posix()
        checked=subprocess.run(['git','apply','--check','--directory='+prefix,str(patch)],cwd=REPO,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (OUT/label/f'apply-{index}.txt').write_bytes(checked.stdout)
        assert checked.returncode==0,(label,str(patch),checked.stdout)
        applied=subprocess.run(['git','apply','--directory='+prefix,str(patch)],cwd=REPO,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        assert applied.returncode==0,(label,str(patch),applied.stdout)
        records.append({'path':str(patch),'sha256':SHA(patch.read_bytes()),'check_exit':checked.returncode})
    combined=[];files={}
    for path in sorted(paths):
        raw=(tree/path).read_bytes();ast.parse(raw,filename=path)
        combined.append(''.join(difflib.unified_diff(before[path].decode().splitlines(True),raw.decode().splitlines(True),fromfile='a/'+path,tofile='b/'+path)))
        files[path]={'before_sha256':SHA(before[path]),'after_sha256':SHA(raw)}
    patch=OUT/label/'HYG_SEVEN_OWNER_REPAIR.patch';patch.write_bytes(''.join(combined).encode())
    env=os.environ.copy();env['GIT_INDEX_FILE']=str(OUT/label/'apply-check.index')
    subprocess.run(['git','read-tree',head],cwd=REPO,env=env,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    check=subprocess.run(['git','apply','--cached','--check',str(patch)],cwd=REPO,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (OUT/label/'isolated-index-apply-check.txt').write_bytes(check.stdout);assert check.returncode==0,check.stdout
    variants[label]={'base_head':head,'exact8_paths':files,'component_patches':records,'combined_patch_path':str(patch),'combined_patch_sha256':SHA(patch.read_bytes()),'exact_isolated_index_applycheck':'GREEN'}
record={'status':'CACHE_COMBINED8_CONTEXT_APPLY_AST_GREEN_STATIC_PENDING_RUNTIME_UNRUN','variants':variants,'source_scopes':['6 original protected HYG subjects','2 existing genuine clock/receiver testfiles'],'HYG_sources':{'clock':2,'dispatch_FUNDING_Delete':4,'receiver':1},'shared_rule_waiver_ignore_or_grant':False,'all_source_or_branch_writes_CACHE_only':True,'no_source_lease_or_runtime':True,'P5_performance4_lane_untouched':True,'pending':['Combined normalstrictMypy/Ruff/format8 static inputs','Source-owner release + Root exact scopes/sync/adoption + SAME actual source review','Current HYG and genuine lifetime/Task/loan/Writer/FULL/retirement Linux; all runtime UNRUN']}
(OUT/'PREPARATION.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'status':record['status'],'variants':{name:info['combined_patch_sha256'] for name,info in variants.items()},'unique_paths':8}))
