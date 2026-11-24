from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

REPO=Path('C:/Users/NSDAA/CRYPTO');OUT=REPO/'.cache/integration/p6-hyg-owner-repair-01a20b61/clock'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
proof=json.loads((OUT/'PROOF.json').read_bytes());static=json.loads((OUT/'STATIC.json').read_bytes())
assert static['mypy']['exit']==0 and all(row['exit']==0 for row in static['ruff_format'])
context=REPO/'.cache/integration/p6-risk-config-cycle-context-01a20b61/tracked-adoption-v1/HYG-UNTOUCHED-SUBJECT-CONTEXT.json'
assert SHA(context.read_bytes())=='3a3194a7e4c888801101796305723758b2bbf78ca613d4220ce08a06a1184fa6'
original=REPO/'.cache/integration/p6-phase-join-01a20b61/4c-terminal-inspection-v1/FAILURES-BY-MODULE.json'
failures=json.loads(original.read_bytes())['tests/architecture/test_tripwires.py']
matches=[]
for record in failures:
    text=json.dumps(record)
    if 'paper_clock_binding.py' in text and 'HYG-' in text:matches.append(record)
assert matches
history={'status':'HISTORICAL_ACTUAL_4C_FAILURE_AND_UNTOUCHED_CONTEXT_ONLY_NOT_CURRENT_RUNTIME','original_path':str(original),'original_sha256':SHA(original.read_bytes()),'context_sha256':SHA(context.read_bytes()),'matching_failure':matches,'clock_context':{p:json.loads(context.read_bytes())['subjects'][p] for p in proof['paths'][:2]}}
(OUT/'HISTORICAL-HYG-FAILURE.json').write_bytes((json.dumps(history,indent=2,sort_keys=True)+'\n').encode())
env=os.environ.copy();env['GIT_INDEX_FILE']=str(OUT/'apply-check.index')
subprocess.run(['git','read-tree',proof['Root_head']],cwd=REPO,env=env,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
check=subprocess.run(['git','apply','--cached','--check',str(OUT/'CLOCK_RESOURCE_PORT.patch')],cwd=REPO,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(OUT/'apply-check.txt').write_bytes(check.stdout);assert check.returncode==0,check.stdout
proof['status']='CACHE_REVIEWABLE_CLOCK_RESOURCE_PORT_STATIC3_AND_INVERSES_GREEN_RUNTIME_UNRUN'
proof['static_sha256']=SHA((OUT/'STATIC.json').read_bytes())
proof['exactRoot_isolated_index_apply_check']='GREEN'
proof['historical_HYG_context_sha256']=SHA((OUT/'HISTORICAL-HYG-FAILURE.json').read_bytes())
proof['meaningful_Linux_controls_proposed']=[
 'tests/unit/service/test_native_paper_market_clock.py::test_original_paper_market_borrows_same_clock_root_and_http_lifetime (same held funding reader identity; extra assertion only)',
 'tests/unit/service/test_native_paper_market_clock.py::test_closed_original_clock_cannot_reinitialize_its_market_lifetime (same closed value refusal plus closed owned-reader refusal)',
 'tests/unit/service/test_paper_clock.py::test_retained_reader_and_service_are_revoked_when_bundle_closes',
 'tests/unit/service/test_paper_clock.py::test_another_real_runtime_cannot_borrow_foreign_parts_clock',
 'tests/unit/service/test_paper_clock.py::test_calibration_cancellation_waits_for_actual_original_session_close',
 'tests/unit/service/test_paper_clock.py::test_failed_original_session_close_is_not_reported_as_physical_retirement',
 'tests/unit/service/test_paper_clock.py::test_cancelled_probe_retains_actual_send_and_cannot_resurrect_invalidated_clock',
 'tests/unit/service/test_paper_funding.py::test_original_public_owner_binds_once_across_close_and_reinitialization',
 'tests/unit/service/test_paper_funding.py::test_original_instance_still_requires_the_consumers_exact_source_and_key_census (genuine foreign Source and instrument key; no defining-origin control)',
 'Actual changed source import contracts/HYG + official affected importer scope after owner adoption; no test or runtime executed for this proposal',
]
proof['explicit_boundaries']={'routing_not_authorization':'Runtime-checkable existing port only distinguishes native resource API from legacy resources. It adds real value/reader operations, no empty marker. Constructor _require_open and actual Task/session/loan/reader/repository lifetime checks, all unchanged, remain responsible for real resource validity. No shape-auth/counterfeit negative tests are added.','no_module_census_or_defining_origin_runtime_fence':'Removed exact concrete type checks only from the moved readonly adapters; no real data/resource checks removed.','ABI':'All three existing public binding helper signatures and caller source stay unchanged; obsolete registration is removed. Two unused Sys module-level adapter bodies move onto existing owner, not a new authority object.','performance':'Protocol routing adds finite attribute inspection; no performance improvement is claimed or measured. It must be observed only if real Linux profiling/acceptance reveals material cost.'}
(OUT/'PROOF.json').write_bytes((json.dumps(proof,indent=2,sort_keys=True)+'\n').encode())
manifest={'status':proof['status'],'Root_head':proof['Root_head'],'P5_current_source':proof['P5_current_source'],'exact_proposed_paths':proof['paths'],'source_files':proof['source_files'],'patch_sha256':SHA((OUT/'CLOCK_RESOURCE_PORT.patch').read_bytes()),'proof_sha256':SHA((OUT/'PROOF.json').read_bytes()),'static_sha256':proof['static_sha256'],'historical_failure_sha256':proof['historical_HYG_context_sha256'],'HYG_subjects':'Only clock binding globals and service eager registration (2 of7 original violations). No HYG scanner/grant changes.','source_lease':'NONE; P5 explicit release/Root claim+sync+tracked adoption+SAME actual source review required','runtime':'UNRUN','tracked_source_writes_branch_or_source_worktree':False,'P5_performance_or_other_HYG_lane_touched':False,'pending':['P5 explicit 3-path release/adoption custody','Actual repository path statics and SAME actual source review','Real Linux owner/reader/closed/session/cancel/import/HYG controls and official affected scope','Wholephase/native/release/deploy remain OPEN']}
(OUT/'MANIFEST.json').write_bytes((json.dumps(manifest,indent=2,sort_keys=True)+'\n').encode())
members={}
for name in ['MANIFEST.json','PROOF.json','STATIC.json','CLOCK_RESOURCE_PORT.patch','HISTORICAL-HYG-FAILURE.json','actual-caller-inventory.txt','mypy.txt','apply-check.txt']:
    members['evidence/'+name]=(OUT/name).read_bytes()
for row in static['ruff_format']:members['evidence/'+row['log']]=(OUT/row['log']).read_bytes()
for path in proof['paths']:members['source/'+path]=(OUT/'source'/path).read_bytes()
archive=OUT/'CLOCK-RESOURCE-PORT-CACHE.zip';assert not archive.exists()
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,raw in members.items():z.writestr(name,raw)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and set(z.namelist())==set(members)
    assert all(z.read(name)==raw for name,raw in members.items())
delivery={'manifest_path':str(OUT/'MANIFEST.json'),'manifest_sha256':SHA((OUT/'MANIFEST.json').read_bytes()),'patch_sha256':manifest['patch_sha256'],'proof_sha256':manifest['proof_sha256'],'archive':{'path':str(archive),'sha256':SHA(archive.read_bytes()),'members':len(members),'CRC_allbytes_verified':True},'status':manifest['status'],'sourcelease_runtime':'NONE_UNRUN'}
(OUT/'DELIVERY.json').write_bytes((json.dumps(delivery,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps(delivery))
