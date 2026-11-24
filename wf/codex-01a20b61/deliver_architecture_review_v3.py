from __future__ import annotations
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-architecture-reconcile-01a20b61')
AREA=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61')
OUT=AREA/'tracked-review-repair-v3'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str) -> bytes:
    return subprocess.run(['git',*args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout
head=git('rev-parse','HEAD').decode().strip();assert head=='1e41a9695b45b78554747f8a31b103f5590adfc2'
assert head==git('rev-parse','origin/codex/p6-architecture-reconcile-01a20b61').decode().strip()
assert not git('status','--porcelain=v1')
prior=json.loads((AREA/'tracked-alias-delta-v2/SOURCE-DELIVERY.json').read_bytes());proof=json.loads((OUT/'SOURCE-GUARD.json').read_bytes())
paths=list(prior['code_paths']);docs=prior['coordination_docs_only']
assert set(git('diff','--name-only',prior['base_head'],head).decode().splitlines())==set(paths+docs)
assert set(git('diff','--name-only',prior['head'],head).decode().splitlines())==set(proof['changed_paths'])|set(docs)
for path,digest in proof['changed_paths'].items():
    assert SHA(git('show',f'{head}:{path}'))==digest
for path,digest in proof['other5_code_paths_byte_held'].items():
    assert SHA(git('show',f'{head}:{path}'))==digest
record={'status':'ACTUAL_CLEAN_PUSHED_REVIEW_REPAIR_READY_FOR_SAME_REVIEW_RUNTIME_UNRUN','head':head,'base_head':prior['base_head'],'previous_reviewed_OPEN_head':prior['head'],'branch':'codex/p6-architecture-reconcile-01a20b61','worktree':str(ROOT),'code_paths':{path:SHA(git('show',f'{head}:{path}')) for path in paths},'coordination_docs_only':docs,'source_guard_sha256':SHA((OUT/'SOURCE-GUARD.json').read_bytes()),'same_review_OPEN_303_sha256':proof['same_review_open_sha256'],'only_two_review_groups_fixed':True,'four_bounded_paths_changed':list(proof['changed_paths']),'other5_byte_held':True,'static_actual_realpaths':'changed4 AST/Ruff/format/normalStrictMypy GREEN; previous actual source9 and unchanged5 reused','source_product_P5_shared_workflow_outside9_changes':False,'runtime_DIAG_native_SSH':False,'Windows_product_imports_or_tests':False,'pending':['SAME actual-source review on exact1e41','Root explicit official affected failed-subset Linux grant; no runtime permission inferred from completed4cB','P5 protected HYG/importcycles remain OPEN; funding CACHEonly'],'source_custody':'ALL_NINE_CODE_PATHS_EXPLICITLY_RETURNED_TO_ROOT_NOW_NO_HELPER_WRITER','prior_source_deliveries_and_OPEN_reviews_preserved':True}
(OUT/'SOURCE-DELIVERY.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'head':head,'delivery_sha256':SHA((OUT/'SOURCE-DELIVERY.json').read_bytes()),'guard_sha256':record['source_guard_sha256'],'clean_pushed':True,'custody':'RETURNED_TO_ROOT','runtime':'UNRUN'}))
