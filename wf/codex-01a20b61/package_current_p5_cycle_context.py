from __future__ import annotations
import hashlib
import json
from pathlib import Path
import zipfile

REPO=Path('C:/Users/NSDAA/CRYPTO')
AREA=REPO/'.cache/integration/p6-risk-config-cycle-context-01a20b61'
OUT=AREA/'candidate-v1'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
manifest=json.loads((OUT/'MANIFEST.json').read_bytes())
static=json.loads((OUT/'STATIC-v1.json').read_bytes())
proof_path=AREA/'contract-proof/contract-proof.json';proof_raw=proof_path.read_bytes();proof=json.loads(proof_raw)
assert SHA(proof_raw)=='23f98c3ae9f763ad2095d918bc029c294dc890cc1a2886e0a6cd2429dd11a452'
assert static['counts']=={'AST':9,'Ruff':9,'format':9} and static['mypy']['exit']==0
assert proof['root_base']==manifest['root_base_head'] and proof['actual_P5_release_source']==manifest['P5_actual_source']
assert proof['status']=='PURE_AST_GIT_RELEASED_CONTRACT_INVERSES_GREEN_RUNTIME_UNRUN'
assert set(proof['exact_ten_paths'])==set(manifest['exact10_paths'])
for path,row in manifest['exact10_paths'].items():
    target=OUT/'tree'/path
    assert (SHA(target.read_bytes()) if target.is_file() else None)==row['candidate_after_sha256']
guard={'status':'CACHE_REVIEWABLE_CURRENT_P5_RELEASE_CONTEXT_STATIC_GREEN_NOT_ADOPTED','root_base_head':manifest['root_base_head'],'P5_actual_released_source':manifest['P5_actual_source'],'P5_current_combined_source':manifest['P5_current_combined_source'],'P5_current_combined_source_review_sha256':manifest['P5_combined_review_sha256'],'exact_ten_paths':manifest['exact10_paths'],'present9_snapshot_files':manifest['present_candidate_files'],'root_contextual_patch_sha256':manifest['root_contextual_patch_sha256'],'actual_P5_released_diff_sha256':manifest['actual_released_patch_sha256'],'actual_released10_path_contextual_adoption_not_old_d72':True,'only_inherited_context_divergence':'Root paper_config matches old4c and retains _match_record raw JSON/activation equality validation, all other body bytes held. This is not from the20 recent repairs.','source_proof_sha256':SHA(proof_raw),'source_proof_checker_sha256':SHA((AREA/'contract-proof/check_cycle_contract.py').read_bytes()),'static_proof_sha256':SHA((OUT/'STATIC-v1.json').read_bytes()),'AST_Ruff_format_normal_strictMypy9':'GREEN_CACHE_SNAPSHOT_WITH_ROOT_POLICY','exactRoot_isolated_index_applycheck':'GREEN','moved107line_owner_a2f4_exact':True,'same6_import_sites_no_reexport':True,'selectedactualKey_Settings_get_positivewait_allotherRuntime_methods_held':True,'all12literal_test_assertions_held':True,'all_other_financial_private_and_source_body_AST_inverse_held':True,'opaque_getter_limit':'Callable[...,object] is only an opaque foreign-key argument port. This does not prove arbitrary getter argument ABI; composition passes the same already-selected actual registry Key.','tracked_source_writes_or_new_branch_worktree':False,'Source_P5_new_Store_performance_lane_touched':False,'earlier_architecture9_paths_touched':False,'Windows_product_imports_or_tests':False,'runtime_Docker_native_SSH_or_wholegate':'UNRUN','pending':['Root exact10path published claim + normal sync + GO before tracked adoption','Actual source byte/hash guards and static on adopted repository paths','SAME actual contextual source review and official selected affected Linux','P5/runtimeB44-A1/PAPER/native/wholephase/release/deploy obligations remain OPEN'],'start_sync':{'session':89518,'terminal_exit':1,'result':'LOCK_HELD','lock_preserved':True}}
(OUT/'SOURCE-GUARD.json').write_bytes((json.dumps(guard,indent=2,sort_keys=True)+'\n').encode())
manifest['status']='CACHE_REVIEWABLE_CONTEXTUAL_STATIC9_AND_CONTRACT_INVERSES_GREEN_NOT_ADOPTED'
manifest['source_guard_sha256']=SHA((OUT/'SOURCE-GUARD.json').read_bytes())
manifest['contract_proof_sha256']=SHA(proof_raw)
manifest['static_sha256']=SHA((OUT/'STATIC-v1.json').read_bytes())
manifest['pending']=guard['pending']
(OUT/'MANIFEST.json').write_bytes((json.dumps(manifest,indent=2,sort_keys=True)+'\n').encode())
members={}
for name in ['MANIFEST.json','SOURCE-GUARD.json','STATIC-v1.json','ACTUAL_P5_RELEASED_SOURCE.patch','ROOT_8FC_CONTEXTUAL_CYCLE.patch','root8fc-isolated-index-apply-check.txt','cache-apply-check.stdout.txt','cache-apply-check.stderr.txt','cache-apply.stdout.txt','cache-apply.stderr.txt','strict-mypy-v1.txt']:
    members['evidence/'+name]=(OUT/name).read_bytes()
for row in static['ruff_format']:
    members['evidence/'+row['log']]=(OUT/row['log']).read_bytes()
for path in manifest['present_candidate_files']:
    members['source/'+path]=(OUT/'tree'/path).read_bytes()
for path in sorted((OUT/'p5-release-evidence').glob('*.json')):
    members['P5-release/'+path.name]=path.read_bytes()
members['proof/contract-proof.json']=proof_raw
members['proof/check_cycle_contract.py']=(AREA/'contract-proof/check_cycle_contract.py').read_bytes()
archive=OUT/'P6-CURRENT-P5-CYCLE-CONTEXT-8FC.zip';assert not archive.exists()
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,raw in members.items():z.writestr(name,raw)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and set(z.namelist())==set(members)
    assert all(z.read(name)==raw for name,raw in members.items())
delivery={'status':guard['status'],'root_base_head':guard['root_base_head'],'manifest_path':str(OUT/'MANIFEST.json'),'manifest_sha256':SHA((OUT/'MANIFEST.json').read_bytes()),'patch_path':str(OUT/'ROOT_8FC_CONTEXTUAL_CYCLE.patch'),'patch_sha256':guard['root_contextual_patch_sha256'],'source_guard_sha256':manifest['source_guard_sha256'],'contract_proof_sha256':manifest['contract_proof_sha256'],'static_sha256':manifest['static_sha256'],'archive':{'path':str(archive),'sha256':SHA(archive.read_bytes()),'members':len(members),'CRC_unique_names_allbytes_verified':True},'tracked_adoption':'WAIT_ROOT_EXACT10_CLAIM_SYNC_GO','runtime':'UNRUN','no_claim_of_source_review_for_ROOT_context_or_phase_acceptance':True}
(OUT/'DELIVERY.json').write_bytes((json.dumps(delivery,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps(delivery))
