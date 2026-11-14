from pathlib import Path
import hashlib
import json
import subprocess
from datetime import datetime, timezone

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets')
E=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/arabic-http-actual1-operation-order-source2-author-v1')
F=E/'f1'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
cp=json.loads((F/'CHECKPOINT.json').read_text(encoding='utf-8'))
carrier=json.loads((F/'HF_CARRIER.json').read_text(encoding='utf-8'))
head=git('rev-parse','HEAD')
assert head==carrier['HF_only_carrier']
assert not git('status','--porcelain')
remote=git('ls-remote','origin','refs/heads/codex/p6-portal-arabic-assets').split()[0]
assert remote==head
assert git('diff','--name-only',cp['source_head'],'HEAD').splitlines()==['docs/HANDOFF.md']
for path,value in (cp['source2'] | cp['held_source2'] | cp['same_fix_docs2']).items():
    assert sha(W/path)==value, path
assert sha(W/'docs/HANDOFF.md')==carrier['HF_after']
tracked=git('ls-files').splitlines()
assert len(tracked)==2553 and 'deploy/router/bootstrap.toml' not in tracked
out={'at':datetime.now(timezone.utc).isoformat(),'status':'DELIVERED_SOURCE2_FROZEN_STATIC_ONLY_ROOT_EXCLUSIVE_CUSTODY','source_head':cp['source_head'],'source_tree':cp['source_tree'],'physical_HF_carrier':head,'physical_tree':git('rev-parse','HEAD^{tree}'),'remote_verified':remote,'physical_clean':True,'tracked_count':2553,'protected_metadata_NAME_present':False,'source2':cp['source2'],'held_source2':cp['held_source2'],'samefix_docs2':cp['same_fix_docs2'],'checkpoint':{'path':str(F/'CHECKPOINT.json'),'sha256':sha(F/'CHECKPOINT.json')},'source_proof_sha256':sha(F/'SOURCE_PROOF.json'),'static2':cp['static2'],'pure_graph':cp['pure_graph'],'inverses':cp['inverses'],'effective6':cp['effective6'],'fixed_product_inputs':cp['fixed_product_inputs'],'fixed_existing_fixtures':cp['fixed_existing_fixtures'],'selector_evidence':{p:sha(F/p) for p in ['CENSUS.json','OLD103_SELECTORS.json','NEW_ARCH6_SELECTORS.json','ALL109_SELECTORS.json','FAILED1_SELECTORS.json','REMAINING102_SELECTORS.json']},'census':cp['census'],'scope':'Only app declaration order + finite architecture graph, no product body/matcher/grant/payload change; AGENTS+ledger samefix; HF only three own lines','preserved_actual_failure':cp['prior_actual_FIRST1'],'runtime':cp['runtime'],'next':cp['next'],'custody':'Root now holds exclusive W/source/PR/mainHF/gate/window custody. No further source edits from p6_http_source; Root synchronizer owns evidence mirror and canonical pointer. Author did not run Docker/product imports/pytest/native/build/SSH.'}
target=E/'FINAL_DELIVERY.json'
assert not target.exists()
target.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'final_delivery':str(target),'sha256':sha(target),'source_head':cp['source_head'],'HF_carrier':head,'remote':remote,'clean':True},ensure_ascii=False,indent=2))
