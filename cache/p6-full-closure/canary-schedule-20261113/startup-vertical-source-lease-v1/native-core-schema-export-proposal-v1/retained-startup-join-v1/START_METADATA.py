from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');E=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1';J=E/'retained-startup-join-v1';W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
def sha(x):return hashlib.sha256(x).hexdigest()
def git(*a):return subprocess.run(['git',*a],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
cp=E/'proposal/freeze-v1/CHECKPOINT.json';assert sha(cp.read_bytes())=='26514d580bdd1d493754e93a2dd03916a4a9ce17d6baeb0f0e87e3b7567e1834'
head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}');hf=(W/'docs/HANDOFF.md').read_bytes();target=J/'metadata-before/docs/HANDOFF.md';target.parent.mkdir(parents=True,exist_ok=True);assert not target.exists();target.write_bytes(hf)
old=readme=json.loads((E/'root-before-cache-edit-claim-v1/CLAIM.json').read_text(encoding='utf-8'))
effective={}
for name,entry in old['effective'].items():
    raw=(R/name).read_bytes();out=J/'metadata-before/effective'/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(raw);effective[name]={'current_sha256':sha(raw),'prior_claim_sha256':entry['sha256'],'same_prior_claim':sha(raw)==entry['sha256']}
names=['src/trader/store/runtime.py','src/trader/sys/service/app.py','src/trader/sys/service/execution_bootstrap.py','src/trader/sys/service/admin_composition.py','tests/unit/service/test_app.py','tests/unit/service/test_execution_bootstrap.py','tests/unit/store/test_execution_runtime.py'];rows={}
for line in git('ls-files','--stage','--',*names).splitlines():
    info,name=line.split('\t',1);mode,oid,stage=info.split();assert stage=='0' and not oid.startswith('007735');rows[name]={'mode':mode,'index_oid':oid}
delta=git('diff','--name-only','728eb914894c75f79c0d9c050ecfb8d3e88b5c27',head,'--',*names).splitlines()
out={'at':datetime.now(timezone.utc).isoformat(),'status':'READONLY_METADATA_START_BEFORE_NEW_CANDIDATE_SOURCE_OR_PATCH','owner_worktree':str(W),'observed_HEAD':head,'observed_tree':tree,'branch':git('branch','--show-current'),'declared_product_source':'728eb914894c75f79c0d9c050ecfb8d3e88b5c27','declared_source_tree':git('rev-parse','728eb914894c75f79c0d9c050ecfb8d3e88b5c27^{tree}'),'public_named_delta_728_to_carrier':delta,'selected_index_metadata':rows,'HANDOFF_sha256':sha(hf),'effective':effective,'frozen_previous_component_CP_sha256':sha(cp.read_bytes()),'previous_independent_source_review':{'path':str(E/'independent-review-v1/SOURCE_REVIEW.json'),'sha256':'0151d1a73fe3189d96b8ac47578a785670a1b876a96200fe21c9a40cafc18f37','scope':'C0 frozen component only; startup/default/currentowner join OPEN'},'custody':'No candidate code edits. Await exact currentFactoryR16 lease/preflight path from Root; source ownership remains P5/Factory/Candle respective owners. No independent workcopy/memory/branch/HF/PR edit.','not_done':'No product imports/pytest/native/Docker/build/SSH/network/.3/secret/old7 or aliases read-stat-hash-copy-blob-archive. All source index metadata screened before source bytes.'}
(J/'METADATA_START.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'path':str(J/'METADATA_START.json'),'sha256':sha((J/'METADATA_START.json').read_bytes()),'HEAD':head,'source728_to_carrier_public_delta':delta,'metadata_paths':len(rows)},indent=2))
