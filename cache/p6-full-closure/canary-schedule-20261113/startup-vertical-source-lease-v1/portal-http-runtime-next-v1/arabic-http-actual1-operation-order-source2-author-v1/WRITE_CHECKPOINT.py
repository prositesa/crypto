from pathlib import Path
import hashlib
import json
import subprocess
from datetime import datetime, timezone

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets')
R = Path('C:/Users/NSDAA/CRYPTO')
E = R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/arabic-http-actual1-operation-order-source2-author-v1'
F = E/'f1'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.run(['git',*args],cwd=W,capture_output=True,check=True).stdout.decode('utf-8').strip()
receipt = json.loads((F/'SOURCE_COMMIT.json').read_text(encoding='utf-8'))
proof = json.loads((F/'SOURCE_PROOF.json').read_text(encoding='utf-8'))
assert git('rev-parse','HEAD') == receipt['source_head']
assert git('rev-parse','HEAD^{tree}') == receipt['source_tree']
assert not git('status','--porcelain')
remote = git('ls-remote','origin','refs/heads/codex/p6-portal-arabic-assets').split()[0]
assert remote == receipt['source_head']
pins = proof['source2'] | proof['held_source2'] | proof['docs2_after']
assert all(sha(W/path) == value for path,value in pins.items())
tracked = git('ls-files').splitlines()
assert len(tracked) == 2553
protected = 'deploy/router/bootstrap.toml' in tracked
assert protected is False
for name,value in proof['effective6'].items():
    assert sha((R if name.startswith('.cache/') else W)/name) == value, name
paths = ['SOURCE_PROOF.json','SOURCE_COMMIT.json','SOURCE2.patch','CENSUS.json','OLD103_SELECTORS.json','NEW_ARCH6_SELECTORS.json','ALL109_SELECTORS.json','FAILED1_SELECTORS.json','REMAINING102_SELECTORS.json','HANDOFF_UPDATE.json']
cp = {'at':datetime.now(timezone.utc).isoformat(),'status':'FROZEN_SOURCE2_ORDER_REPAIR_STATIC_ONLY_NOT_RUNTIME_ACCEPTANCE','owner':'p6_http_source SOURCE2; exclusive custody returned to Root after final documentation carrier; no further source edits','branch':'codex/p6-portal-arabic-assets','draft_PR':199,'source_head':receipt['source_head'],'source_tree':receipt['source_tree'],'remote_verified':remote,'physical_clean_at_source_freeze':True,'tracked_count':len(tracked),'protected_metadata_NAME_present':protected,'protected_content_read_stat_hash_or_gitblob':False,'claim_sha256':proof['claim_sha256'],'claim_beforehead':proof['claim_beforehead'],'before_edit_claim_carrier':proof['before_edit_claim_carrier'],'source2':proof['source2'],'held_source2':proof['held_source2'],'same_fix_docs2':proof['docs2_after'],'own_HF_sourcefix':receipt['own_HF_sha256'],'evidence_sha256':{p:sha(F/p) for p in paths},'static2':{'path':str(E/'s1/RESULT.json'),'sha256':sha(E/'s1/RESULT.json'),'result':'ASTcompile2/Ruff2/format2/strictMypy2 PASS; original native Python static only, no product imports'},'pure_graph':{'path':str(E/'PURE_CAPTURE_GRAPH.json'),'sha256':sha(E/'PURE_CAPTURE_GRAPH.json'),'result':'Original/normalized CodeType graph PASS; exact5forwardmutantsREFUSED; product compile only/no execution'},'inverses':{'whole_byte_patch_forward_reverse':True,'whole_module_AST_app_and_ARCH':True,'all_original_function_bodies_byte_AST':True,'same22capsule_name_owner_member_value_raw_AST_multiset':True,'same_fix_AGENTS_insert_and_ledger_prefix':True,'all_HF_except_own3lines':True},'effective6':proof['effective6'],'fixed_product_inputs':proof['fixed_product_inputs'],'fixed_existing_fixtures':proof['fixed_existing_fixtures'],'census':proof['census'],'qualification':{'old103_payload_ID_oracle_limits_held':True,'reserved_request_absent':True,'newARCH_cases':6,'local_capsules_checked':15,'exact_capsule_catalog':22,'no_generic_matcher_exclusion_or_runtime_recapture':True,'scope':'Actual app import-time original _Operation capsules; compiled local _HTTP/_Runtime namespace references, imported owners held as existing module-defined sources; no allheap or standalone guarantee'},'prior_actual_FIRST1':{'status':'RED0PASS1FAIL/CLEAN','root_actual_sha256':proof['original_actual_FIRST1_RED_sha256'],'source':'f3da1020605569d356fc69fa3f364276ef955098','selector':'tests/unit/dash/test_http_static.py::test_static_stays_local_after_original_core_client_is_closed','diagnosis_sha256':proof['original_source_diagnosis_sha256']},'runtime':'New source actualFIRST1 UNRUN; remaining102 UNRUN; newARCH6 UNRUN; prior whole90/source review retained only original source identity; no freshcombined109 result','forbidden_operations_not_run':['productimports','pytest','Docker','build','SSH','native/runtime'],'next':'Independent source2 integrated delta/currentPG by Root. Original failed1 must run first under Root-owned window, no remaining102 run on knownRED. After genuine failed1PASS qualify remaining102 + newARCH6 + concretely affected old importer contexts; no new full109 fabricated run. Native/default/TLS/cohort/full gates/release/merge/fullPhase6 remain OPEN.'}
target = F/'CHECKPOINT.json'
assert not target.exists()
target.write_text(json.dumps(cp,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'checkpoint':str(target),'sha256':sha(target),'source_head':receipt['source_head'],'source_tree':receipt['source_tree'],'physical_clean':True,'tracked_count':len(tracked)},ensure_ascii=False,indent=2))
