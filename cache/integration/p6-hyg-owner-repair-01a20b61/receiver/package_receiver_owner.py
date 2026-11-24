from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

REPO=Path('C:/Users/NSDAA/CRYPTO');OUT=REPO/'.cache/integration/p6-hyg-owner-repair-01a20b61/receiver'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
static=json.loads((OUT/'STATIC.json').read_bytes());proof=json.loads((OUT/'CONTRACT-PROOF.json').read_bytes());prep=json.loads((OUT/'PREPARATION.json').read_bytes())
assert all(record['mypy']['exit']==0 and all(row['exit']==0 for row in record['checks']) for record in static.values())
hyg_path=REPO/'.cache/integration/p6-risk-config-cycle-context-01a20b61/tracked-adoption-v1/HYG-UNTOUCHED-SUBJECT-CONTEXT.json';hyg_raw=hyg_path.read_bytes();assert SHA(hyg_raw)=='3a3194a7e4c888801101796305723758b2bbf78ca613d4220ce08a06a1184fa6'
failure_path=REPO/'.cache/integration/p6-phase-join-01a20b61/4c-terminal-inspection-v1/FAILURES-BY-MODULE.json';failures=json.loads(failure_path.read_bytes())
matching=[row for rows in failures.values() for row in rows if any('_RECEIVER_QUERIES' in line for line in row.get('lines',[]))]
assert len(matching)==1
(OUT/'ACTUAL-FIRST-CAUSE.json').write_bytes((json.dumps({'source':str(failure_path),'source_sha256':SHA(failure_path.read_bytes()),'actual_old4c_failure':matching[0],'unchanged_subject_context_sha256':SHA(hyg_raw),'classification':'Actual mutable module global. No current runtime replay or HYG waiver.'},indent=2,sort_keys=True)+'\n').encode())
checks={}
for label in ['root','p5']:
    head=prep[label if label=='root' else 'p5_current']['head'];patch=OUT/label/'RECEIVER_LIFECYCLE_OWNER.patch'
    env=os.environ.copy();env['GIT_INDEX_FILE']=str(OUT/label/'apply-check.index')
    subprocess.run(['git','read-tree',head],cwd=REPO,env=env,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    result=subprocess.run(['git','apply','--cached','--check',str(patch)],cwd=REPO,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (OUT/label/'apply-check.txt').write_bytes(result.stdout);assert result.returncode==0,result.stdout
    prep[label if label=='root' else 'p5_current']['patch_sha256']=SHA(patch.read_bytes())
    checks[label]={'base_head':head,'patch_path':str(patch),'patch_sha256':SHA(patch.read_bytes()),'exact_isolated_index_applycheck':'GREEN','source_files':static[label]['paths'],'static':'AST_RUFF3_FORMAT3_NORMAL_STRICT_MYPY3_GREEN_CACHE_ONLY'}
controls={'status':'PROPOSED_LINUX_ONLY_UNRUN','existing_genuine_node':'tests/unit/service/test_native_paper_receiver_reads.py::test_genuine_receiver_query_uses_one_active_read_and_original_writer_budget','implemented_in_test_patch':['Before and after original genuine receiver verification, assert actual owning lifecycle read_queries is empty','Inside original PaperVenue.order_by_client_id invocation, prove loan.lifecycle is actual returned key.lifecycle and active scope uses that exact map','Using same actual issued loan and Task, call existing receiver_reads producer for a second wrapper and require _query_enter refusal ONE_ACTIVE_READ, leaving original scope/map/read count unchanged and duplicate unused','Keep all85 non-census original assertion ASTs including native result/Writer read-budget/FULL/effect/publication/resource checks; current literals become98 assertions overall','Observe actual scope.queries release after finally, not a module-global inventory'], 'owner_followup_controls_before_acceptance':[{'name':'caller-withdrawal-keeps-owned-read-active','seam':'Hold the actual venue read with a functional Event at the existing genuine producer seam; cancel the outer receiver.verify observer, without extending the original loan deadline','expectation':'Captured actual scope/map remains owned until actual retained read finishes. Existing Source active/protection-only/S9/reopen predicates must refuse advancement while read_queries is nonempty.'},{'name':'revocation-finally-uses-captured-map','seam':'Revoke/close the genuine source through its ordinary lifecycle while actual read is pending; release and join the actual worker under FUNCTIONAL_JOURNAL_WAIT_MS observer bound','expectation':'Original read/cancel failure remains primary, _query_scope_closed uses captured map without a new source/currentness lookup, then map entry is removed and scope.queries becomesNone.'},{'name':'retirement-debt-retains-owner','seam':'Use actual still-pending owned read (not fabricated loan/state) to call lifecycle close/quiesce/readiness before release, then release the real read and complete original cleanup','expectation':'Nonempty actual map contributes pending/debt and prevents bound owner clearing or READY/S9/reopen. Healthy quiescence succeeds after actual finally; never clear map to silence debt.'}], 'unchanged_reuse':['Original read-loan/source/Task/loop/Root/machine/served/deadline/Writer checks are byte-held and their relevant existing controls may be reused only when full imported input context remains unchanged','No Windows product tests, Docker, native, SSH or phase acceptance performed for this packet'], 'constraints':['No source/UID/Task authority fabrication; use actual existing producer-issued loan and resource owner','No production TTL changes, no busy spin or unbounded helper session','P5 owner releases/adopts concrete source/test hunks, SAME source review then official affected Linux selected scope are still required']}
(OUT/'LINUX-CONTROLS.json').write_bytes((json.dumps(controls,indent=2,sort_keys=True)+'\n').encode())
manifest={'status':'CACHE_REVIEWABLE_RECEIVER_OWNER_MIGRATION_STATIC_AND_INVERSE_GREEN_RUNTIME_UNRUN','scope':checks,'actual_first_cause_sha256':SHA((OUT/'ACTUAL-FIRST-CAUSE.json').read_bytes()),'contract_proof_sha256':SHA((OUT/'CONTRACT-PROOF.json').read_bytes()),'static_sha256':SHA((OUT/'STATIC.json').read_bytes()),'Linux_controls_sha256':SHA((OUT/'LINUX-CONTROLS.json').read_bytes()),'same_receiver_operational_contract_Root_P5_before':True,'owner':'Existing _PrimaryLifecycle.read_queries: same per-issued-loan map partitioned by its current actual lifecycle','cleanup':'Capture selected map only during active invocation; remove same loan then release map reference in unchanged primary-preserving finally path','retirement':'8 existing lifecycle quiescence predicates account for actual nonempty read_queries; no lost active scope when process-global rooting is removed','new_module_import_graph_edge':False,'new_Any_cast_marker_actorid_proxy_authority_seal':False,'same_sys_typechecking_import_name_only':'_ReceiverQuery added to existing financial->protection type-only edge; no Risk/Sys edge','test_observer_migration':'One foreign-source module-inventory assertion retires. Before/after actual-owner empty predicates replace two other module-census assertions; all85 non-census old assertion ASTs remain, genuine issued-loan overlap negative and exact map-release assertions are added.','P5_active_performance_four_path_lane_touched':False,'parent_FUNDING_actor_mapping_hunks':'Not applied; disjoint financial _PrimaryLifecycle/retirement and protection query hunks must be combined contextually by parent, never whole-file overwrite.','all_writes':'ONLY own receiver CACHE directory; no tracked source/branch/worktree/lease assumed','runtime_tests_productimports_Docker_native_SSH':False,'independent_source_review_or_phase_acceptance':False,'pending':['P5 explicit release of actual source/test scopes, then Root published claim/sync/adoption','SAME actual integrated source review and official affected Linux/genuine cancellation-retirement controls','No HYG/architecture ignore, grant or waiver; current whole HYG remains OPEN until all repairs are adopted and qualified'], 'start_sync':{'session':24997,'terminal_exit':1,'result':'LOCK_HELD','lock_preserved':True}}
(OUT/'MANIFEST.json').write_bytes((json.dumps(manifest,indent=2,sort_keys=True)+'\n').encode())
prep['status']='SUPERSEDED_BY_MANIFEST_REVIEWABLE_STATIC_AND_INVERSE_GREEN';prep['current_manifest']='MANIFEST.json';(OUT/'PREPARATION.json').write_bytes((json.dumps(prep,indent=2,sort_keys=True)+'\n').encode())
members={}
for name in ['MANIFEST.json','CONTRACT-PROOF.json','STATIC.json','ACTUAL-FIRST-CAUSE.json','LINUX-CONTROLS.json','prepare_receiver_owner.py','check_static.py','prove_receiver_owner.py']:
    members['evidence/'+name]=(OUT/name).read_bytes()
for label in ['root','p5']:
    members[label+'/RECEIVER_LIFECYCLE_OWNER.patch']=(OUT/label/'RECEIVER_LIFECYCLE_OWNER.patch').read_bytes()
    members[label+'/apply-check.txt']=(OUT/label/'apply-check.txt').read_bytes()
    members[label+'/mypy.txt']=(OUT/label/'mypy.txt').read_bytes()
    for check in static[label]['checks']:
        members[label+'/'+check['log']]=(OUT/label/check['log']).read_bytes()
    for path in static[label]['paths']:
        members[label+'/source/'+path]=(OUT/label/'source'/path).read_bytes()
archive=OUT/'RECEIVER-OWNER-ROOT-P5.zip';assert not archive.exists()
with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for name,raw in members.items():z.writestr(name,raw)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and set(z.namelist())==set(members)
    assert all(z.read(name)==raw for name,raw in members.items())
delivery={'manifest_path':str(OUT/'MANIFEST.json'),'manifest_sha256':SHA((OUT/'MANIFEST.json').read_bytes()),'Root_patch_sha256':checks['root']['patch_sha256'],'P5_patch_sha256':checks['p5']['patch_sha256'],'proof_sha256':manifest['contract_proof_sha256'],'archive':{'path':str(archive),'sha256':SHA(archive.read_bytes()),'members':len(members),'CRC_unique_member_names_allbytes_verified':True},'runtime':'UNRUN','source_lease':'NONE; CACHE proposal only'}
(OUT/'DELIVERY.json').write_bytes((json.dumps(delivery,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps(delivery))
