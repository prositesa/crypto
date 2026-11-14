from pathlib import Path
import subprocess,json,hashlib
from datetime import datetime,timezone
E=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1');P=E/'proposal';W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1');T=P/'typed_inputs';T.mkdir(exist_ok=False)
def sha(x):return hashlib.sha256(x).hexdigest()
def git(*a):return subprocess.run(['git',*a],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
head=git('rev-parse','HEAD');rows={}
for line in git('ls-files','--stage','--','src','tests','pyproject.toml','requirements.lock','requirements-dev.lock').splitlines():
    meta,path=line.split('\t',1);mode,oid,stage=meta.split();assert stage=='0'
    if not(path.endswith(('.py','.pyi','py.typed','.lock')) or path=='pyproject.toml'):continue
    raw=(W/path).read_bytes();target=T/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    rows[path]={'mode':mode,'index_oid':oid,'sha256':sha(raw),'bytes':len(raw)}
assert git('rev-parse','HEAD')==head
receipt={'at':datetime.now(timezone.utc).isoformat(),'status':'READONLY_COMPLETE_PUBLIC_PYTHON_TYPED_INPUTS_NOT_NEW_IMPLEMENTATION_SCOPE','owner_base':head,'claim_source_base':'06eccff6bc09791d1f1712142549e46038514d6e','current_public_selected_dirty':git('status','--porcelain','--untracked-files=no','--','src','tests','pyproject.toml','requirements.lock','requirements-dev.lock'),'rows':rows,'paths_count':len(rows),'overlay':'Only separately declared proposal target/Meta dependency files will be shadowed in this cache copy for strictMypy. All other copied sources remain immutable typed inputs, no stubs or source imports/product execution. No deploy/credential/env files selected. Physical source/index/HF untouched.','Root_sync':{'invocation':73287,'status':'TERMINAL1_LOCK_HELD','Root_SYNC_RESULT_sha256':'d2e2d11131f574c079c61dd3fb92cb05b69c3878b3b1bc0be115a17c06f40519','mirror_credit':False,'lock_override':False}}
(P/'TYPED_INPUTS.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'count':len(rows),'head':head,'selected_dirty':receipt['current_public_selected_dirty'],'status':receipt['status'],'no_product_imports':True}))
