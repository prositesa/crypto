from __future__ import annotations
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-architecture-reconcile-01a20b61')
AREA=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61')
OUT=AREA/'tracked-alias-delta-v2'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str) -> bytes:
    return subprocess.run(['git',*args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout
head=git('rev-parse','HEAD').decode().strip()
assert head.startswith('3038448426') and head==git('rev-parse','origin/codex/p6-architecture-reconcile-01a20b61').decode().strip()
assert not git('status','--porcelain=v1')
old=json.loads((AREA/'tracked-adoption-v1/SOURCE-DELIVERY.json').read_bytes())
paths=old['code_paths'];docs=old['coordination_docs_only']
assert set(git('diff','--name-only',old['base_head'],head).decode().splitlines())==set(paths+docs)
assert not git('diff',old['base_head'],head,'--','src','scripts','tools','pyproject.toml')
finding=json.loads((OUT/'SOURCE-REVIEW-FINDING.json').read_bytes())
for path,digest in finding['unaffected_other_seven_files_exact'].items():
    assert SHA((ROOT/path).read_bytes())==digest
guard={'head':head,'base_head':old['base_head'],'previous_source_delivery':old['head'],'code_paths':{path:SHA(git('show',f'{head}:{path}')) for path in paths},'coordination_docs_only':docs,'other7_exact_candidate_held':True,'only2codepaths_changed_since_previous_delivery':finding['changed_paths'],'protectedP5_product_sharedtools_and_outside9_source_held':True,'clean_pushed':True,'runtime_DIAG_native_SSH':False,'static':'REALPATH9_GREEN_AT_9F_PLUS_CHANGED2_GREEN_AT_303; UNCHANGED7_REUSED','proofs':{'source_review_finding':SHA((OUT/'SOURCE-REVIEW-FINDING.json').read_bytes()),'previous_source_guard':SHA((AREA/'tracked-adoption-v1/SOURCE-GUARD.json').read_bytes()),'previous_delivery':SHA((AREA/'tracked-adoption-v1/SOURCE-DELIVERY.json').read_bytes())},'pending':['SAME integrated actual-source guard review','Root current4cB terminal/archive and explicit prescribed Linux subset grant','Actual P5 protected import/HYG producer closure remains OPEN'],'source_custody':'nine-code-path helper retained pending SAME review disposition or explicit return; no writer/runtime active'}
(OUT/'SOURCE-DELIVERY.json').write_bytes((json.dumps(guard,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'head':head,'delivery_sha256':SHA((OUT/'SOURCE-DELIVERY.json').read_bytes()),'finding_sha256':guard['proofs']['source_review_finding'],'clean_pushed':True,'runtime':'UNRUN'}))
