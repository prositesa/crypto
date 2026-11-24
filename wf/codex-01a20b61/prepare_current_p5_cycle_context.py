from __future__ import annotations
import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess

REPO=Path('C:/Users/NSDAA/CRYPTO')
ROOT_WT=REPO/'.claude/worktrees/p6-phase-join-01a20b61'
AREA=REPO/'.cache/integration/p6-risk-config-cycle-context-01a20b61'
OUT=AREA/'candidate-v1';assert not OUT.exists();OUT.mkdir(parents=True)
TREE=OUT/'tree';TREE.mkdir()
BASE='8fc49877567ebf9f05362be66a931586be0b91ba'
OLD_ROOT='4c2399027f0b965601146b8a547e6bbeddbb40fd'
P5_BASE='66c41697261b75bc448963fbf715cef07573b12e'
P5='97a7f7cd9610d1dff7685cb1ce053d5b0fdfd274'
P5_UNION='7e2838cc6e33be51d3b06f397e8c8be823f7d04d'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str,check: bool=True) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(['git',*args],cwd=REPO,check=check,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
def source(head: str,path: str) -> bytes | None:
    result=git('show',f'{head}:{path}',check=False)
    return result.stdout if result.returncode==0 else None
def write(name: str,value: object) -> None:
    (OUT/name).write_bytes((json.dumps(value,indent=2,sort_keys=True)+'\n').encode())

package=REPO/'.cache/integration/p5-risk-config-cycle-20261124'
adoption=json.loads((package/'adoption-proof.json').read_bytes())
release=json.loads((package/'release.json').read_bytes())
union_path=REPO/'.cache/integration/p5-continuity-20261124/current-source-union/source-proof.json'
union=json.loads(union_path.read_bytes())
review_path=REPO/'.cache/p5-closure-20261123/review/p5-financial-8314.json'
review_raw=review_path.read_bytes();review=json.loads(review_raw)
assert adoption['base']==P5_BASE and release['source_head']==P5 and release['all_ten_source_leases_returned']
assert union['head']==P5_UNION and union['cycle_source']==P5 and union['combined_source_review_complete']
assert SHA(review_raw)==union['review_sha256']=='607f7db54b98dbd5370d199fd8ecac6a8c81fb09200ad18d0881086f37c058ef'
assert review['head']==P5_UNION and review['status']=='CLOSED0_SOURCE_REVIEW_ONLY' and not review['findings']
paths=adoption['changed_paths'];assert len(paths)==10
assert set(git('diff','--no-renames','--name-only',P5_BASE,P5,'--',*paths).stdout.decode().splitlines())==set(paths)
evidence=OUT/'p5-release-evidence';evidence.mkdir()
for name in ['release.json','adoption-proof.json','current-importer-pin-contract-audit.json','assertion-count-precision-addendum.json']:
    (evidence/name).write_bytes((package/name).read_bytes())
(evidence/'current-source-union-source-proof.json').write_bytes(union_path.read_bytes())
(evidence/'independent-combined-review-7e.json').write_bytes(review_raw)
rows={};conflicts=[]
for path in paths:
    root=source(BASE,path);p5_before=source(P5_BASE,path);p5_after=source(P5,path)
    rows[path]={'root_before_sha256':SHA(root) if root is not None else None,'P5_before_sha256':SHA(p5_before) if p5_before is not None else None,'P5_after_sha256':SHA(p5_after) if p5_after is not None else None,'root_before_equals_P5_before':root==p5_before,'root_blob':git('rev-parse',f'{BASE}:{path}',check=False).stdout.decode().strip() if root is not None else None}
    if root is not None:
        target=TREE/path;target.parent.mkdir(parents=True,exist_ok=True)
        assert target.resolve().is_relative_to(AREA.resolve())
        target.write_bytes(root)
    if root!=p5_before:conflicts.append(path)
assert conflicts==['src/trader/risk/paper_config.py'],conflicts
assert source(BASE,'src/trader/risk/paper_config.py')==source(OLD_ROOT,'src/trader/risk/paper_config.py')
patch=git('diff','--binary','--find-renames=100%',P5_BASE,P5,'--',*paths).stdout
(OUT/'ACTUAL_P5_RELEASED_SOURCE.patch').write_bytes(patch)
prefix=TREE.relative_to(REPO).as_posix()
# All before/delete/rename/write destinations have been resolved under this one CACHE root.
for path in paths:
    assert (TREE/path).resolve().is_relative_to(AREA.resolve())
check=git('apply','--check','--directory='+prefix,str(OUT/'ACTUAL_P5_RELEASED_SOURCE.patch'),check=False)
(OUT/'cache-apply-check.stdout.txt').write_bytes(check.stdout);(OUT/'cache-apply-check.stderr.txt').write_bytes(check.stderr)
assert check.returncode==0,(check.stdout,check.stderr)
applied=git('apply','--directory='+prefix,str(OUT/'ACTUAL_P5_RELEASED_SOURCE.patch'),check=False)
(OUT/'cache-apply.stdout.txt').write_bytes(applied.stdout);(OUT/'cache-apply.stderr.txt').write_bytes(applied.stderr)
assert applied.returncode==0,(applied.stdout,applied.stderr)
context_patch=[]
for path,row in rows.items():
    before=source(BASE,path);target=TREE/path;after=target.read_bytes() if target.is_file() else None
    assert (after is not None)==(path in adoption['present_files'])
    if after is not None:ast.parse(after,filename=path)
    row['candidate_after_sha256']=SHA(after) if after is not None else None
    row['candidate_after_equals_P5_source']=after==source(P5,path)
    context_patch.append(''.join(difflib.unified_diff((before or b'').decode().splitlines(True),(after or b'').decode().splitlines(True),fromfile='a/'+path if before is not None else '/dev/null',tofile='b/'+path if after is not None else '/dev/null')))
(OUT/'ROOT_8FC_CONTEXTUAL_CYCLE.patch').write_bytes(''.join(context_patch).encode())
# A separate index proves applicability to the exact Root Git tree; no tracked working tree/index changes.
env=os.environ.copy();env['GIT_INDEX_FILE']=str(OUT/'root8fc-apply-check.index')
subprocess.run(['git','read-tree',BASE],cwd=REPO,env=env,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
check=subprocess.run(['git','apply','--cached','--check',str(OUT/'ROOT_8FC_CONTEXTUAL_CYCLE.patch')],cwd=REPO,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(OUT/'root8fc-isolated-index-apply-check.txt').write_bytes(check.stdout);assert check.returncode==0,check.stdout
assert SHA((TREE/'src/trader/admin/native_configuration.py').read_bytes())=='a2f4f59cbe689b71bbfc604b26bd7213581b4f8584927540ccd5b03c17bca276'
assert len((TREE/'src/trader/admin/native_configuration.py').read_bytes().splitlines())==107
assert not (TREE/'src/trader/config/native_runtime.py').exists()
record={'status':'CACHE_ONLY_CONTEXTUAL_APPLY_AST_GREEN_STATIC_PENDING_RUNTIME_UNRUN_NOT_ADOPTED','root_base_head':BASE,'root_financial_context_equals_old4c':True,'P5_actual_source':P5,'P5_source_base':P5_BASE,'P5_current_combined_source':P5_UNION,'P5_combined_review_sha256':SHA(review_raw),'exact10_paths':rows,'present_candidate_files':adoption['present_files'],'actual_released_patch_sha256':SHA(patch),'root_contextual_patch_sha256':SHA((OUT/'ROOT_8FC_CONTEXTUAL_CYCLE.patch').read_bytes()),'P5_initial_context_divergences':conflicts,'actual_conflict_classification':'No hunk conflict. paper_config Root inherited _match_record raw JSON/activation validation differs from P5base/current; Rootbody is held and not attributed to20recentrepairs.','cache_apply_and_Root_exact_isolated_index_check':'GREEN','rename':{'from':'src/trader/config/native_runtime.py','to':'src/trader/admin/native_configuration.py','bytes107lines_exact_ROOTbefore_P5a2f4':True},'protected_tracked_source_writes':False,'new_branch_or_source_worktree':False,'runtime_producttests_Docker_native_SSH':False,'old_candidate_d72_source_used':False,'pending':['Detailed bounded body/caller/inverse checker','Static candidate real path policy Ruff/format/strictMypy','Root exactpath claim+sync+GO before any tracked adoption','SAME contextual source review and official affected Linux required after adoption; P5/PAPER/phase acceptance OPEN']}
write('MANIFEST.json',record)
print(json.dumps({'paths':len(paths),'present':len(adoption['present_files']),'context_conflicts':'NONE','inherited_divergence':conflicts,'root_contextual_patch_sha256':record['root_contextual_patch_sha256'],'tracked_writes':False,'runtime':'UNRUN'}))
