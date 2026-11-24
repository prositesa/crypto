from __future__ import annotations
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-architecture-reconcile-01a20b61')
PACK=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61/candidate-v1')
OUT=PACK.parent/'tracked-adoption-v1'
def git(*args: str) -> bytes:
    return subprocess.run(['git',*args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
head=git('rev-parse','HEAD').decode().strip();assert head=='9f119725633b293ee89768c25d425167fa100a10'
assert git('rev-parse','origin/codex/p6-architecture-reconcile-01a20b61').decode().strip()==head
assert not git('status','--porcelain=v1')
manifest=json.loads((PACK/'MANIFEST.json').read_bytes())
paths=set(manifest['files'])
docs={'docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md'}
changed=set(git('diff','--name-only','4c2399027f0b965601146b8a547e6bbeddbb40fd',head).decode().splitlines())
assert changed==paths|docs
for path,row in manifest['files'].items():
    assert SHA(git('show',f'{head}:{path}'))==row['after_sha256']
record={'status':'ACTUAL_CLEAN_PUSHED_SOURCE_READY_FOR_SAME_INTEGRATED_REVIEW_RUNTIME_UNRUN','head':head,'base_head':'4c2399027f0b965601146b8a547e6bbeddbb40fd','claim_head':'79083671aa4123ed0bbcc453de28837a9eae7ebd','branch':'codex/p6-architecture-reconcile-01a20b61','worktree':str(ROOT),'code_paths':sorted(paths),'coordination_docs_only':sorted(docs),'candidate_manifest_sha256':SHA((PACK/'MANIFEST.json').read_bytes()),'candidate_patch_sha256':SHA((PACK/'CANDIDATE.patch').read_bytes()),'proofs':{p:SHA((OUT/p).read_bytes()) for p in ['SOURCE-GUARD.json','CLAIM-SYNC.json','ruff-check.txt','ruff-format.txt','strict-mypy.txt']},'runtime_or_DIAG_native_SSH':False,'outside_nine_product_sharedtools_protectedP5_bytes_held':True,'static_actual_real_paths':'AST_RUFF9_FORMAT9_NORMAL_STRICT_MYPY9_GREEN','pending':['SAME actual guard/code source review assigned by Root','Current4c fullB terminal/archive and explicit failed-subset grant before any runtime','ProtectedP5 HYG/importcycle obligations remain OPEN; fundingproposal CACHEonly'],'source_custody':'helper9 retained pending SAME review disposition or explicit return; no source writer running'}
(OUT/'SOURCE-DELIVERY.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'head':head,'delivery_sha256':SHA((OUT/'SOURCE-DELIVERY.json').read_bytes()),'code_files':len(paths),'docs':len(docs),'clean_pushed':True}))
