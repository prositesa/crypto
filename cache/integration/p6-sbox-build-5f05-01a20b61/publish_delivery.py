"""Freeze development-build metadata; does not build, import product or grant approval."""
import hashlib
import json
from pathlib import Path

O=Path(__file__).resolve().parent
sha=lambda raw:hashlib.sha256(raw).hexdigest()
terminal=json.loads((O/'TERMINAL.json').read_bytes())
assert terminal['distribution_calls']==1 and terminal['owned_detached_build_worktree_removed']
proof=O/'applicability-17bf/APPLICABILITY.json'
applicability=json.loads(proof.read_bytes())
assert applicability['new_distribution_calls']==0
assert applicability['status']=='PUBLIC_BUILD_INPUTS_EQUAL_AT_17BF_COMPONENT_REUSE_ONLY'
names=['TERMINAL.json','build-receipt.json','source-input-inventory.json','changed-input-proof.json','manifest-closure-proof.json','source-guard.json','approved-wheels.json','wheel-member-proof.json','DISTRIBUTION-ATTEMPT.json','safebox.lock','source.json','trader_safebox_bootstrap-0-py3-none-any.whl','PUBLIC-SOURCE-AND-BUILD.zip','workflow.py','prove_applicability_17bf.py','applicability-17bf/APPLICABILITY.json','applicability-17bf/CURRENT-BUILD-174-PINS.json','applicability-17bf/FULL-348-PROVENANCE.json','applicability-17bf/APPLICABILITY17BF.zip','applicability-17bf/ARCHIVE.json']
artifacts={name:{'path':str(O/name),'sha256':sha((O/name).read_bytes()),'size':(O/name).stat().st_size} for name in names}
assert artifacts['trader_safebox_bootstrap-0-py3-none-any.whl']['sha256']==terminal['wheel_sha256']
assert artifacts['source.json']['sha256']==terminal['source_census_sha256']
assert artifacts['PUBLIC-SOURCE-AND-BUILD.zip']['sha256']==terminal['archive_sha256']
delivery={'status':'ONE_PUBLIC_BOOTSTRAP_BUILD_COMPLETE_AND_17BF_INPUT_REUSE_PROVEN_COMPONENT_ONLY','build_source_head':terminal['source_head'],'build_source_tree':terminal['source_tree'],'assessed_source_head':applicability['assessed_source_head'],'assessed_source_tree':applicability['assessed_source_tree'],'original_builder_distribution_calls':1,'subsequent_build_calls':0,'release_distribution_calls':0,'old_wheel_sha256':'b7daa040e7ff1c6d630f5a179c746994a29f0553c9f3b2eb5ce3443da94d32d2','build_justification':'4 changed package/build inputs vs2861: attestd/execution.py, helper_client.py, reply.py, data/MANIFEST.toml; fifth full348 provenance change was Gate','counts':{'full_selected':348,'closed_build_pins':174,'package_files':170,'package_bytes':2421944,'manifest_rows':342,'original_manifest_closure':343,'locked_wheels':4,'wheel_RECORD_members':174,'verified_build_archive_members':365},'current17bf':'All174 actual Git-object SHA256/size/mode equal; same170 package census and original343 manifest closure. Gate alone differs in full348 provenance and is outside artifact174/closure343. Build receipt remains5f05.','owned_detached_source_removed':True,'artifacts':artifacts,'no_bootstrap_toml_content_reads_or_secret_capture':True,'no_product_imports_tests_runtime_Linux_Docker_SSH_native_release_distribution_deploy':True,'image_default_native_wholephase_release_approval':False,'current_native_courier_or_wholeclosure_approval':False,'start_sync':{'session':93294,'exit':1,'status':'LOCK_HELD','no_override':True},'finish_sync':'Recorded separately after immutable delivery; not claimed complete here','HANDOFF_update_owner':'parent Root; no tracked source/branch writes from this task'}
raw=(json.dumps(delivery,indent=2,sort_keys=True)+'\n').encode()
with (O/'DELIVERY.json').open('xb') as stream:stream.write(raw)
print(json.dumps({'delivery_sha256':sha(raw),'input_inventory_sha256':artifacts['source-input-inventory.json']['sha256'],'changed_input_proof_sha256':artifacts['changed-input-proof.json']['sha256'],'source_guard_sha256':artifacts['source-guard.json']['sha256'],'MF_closure_proof_sha256':artifacts['manifest-closure-proof.json']['sha256'],'approved_wheels_sha256':artifacts['approved-wheels.json']['sha256'],'terminal_sha256':artifacts['TERMINAL.json']['sha256']}))
