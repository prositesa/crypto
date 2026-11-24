from __future__ import annotations
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

REPO=Path('C:/Users/NSDAA/CRYPTO');AREA=REPO/'.cache/integration/p6-hyg-owner-repair-01a20b61';OUT=AREA/'assembly-v1'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
meta=json.loads((OUT/'PREPARATION.json').read_bytes());static=json.loads((OUT/'STATIC-v1.json').read_bytes())
component_paths={'clock':AREA/'clock/MANIFEST.json','receiver':AREA/'receiver/MANIFEST.json','dispatch':AREA/'dispatch/PREPARATION.json'}
components={name:json.loads(path.read_bytes()) for name,path in component_paths.items()}
proofs={'clock':AREA/'clock/PROOF.json','receiver':AREA/'receiver/CONTRACT-PROOF.json','dispatch':AREA/'dispatch/PROOF.json'}
if not proofs['receiver'].exists():
    expected=components['receiver']['contract_proof_sha256']
    candidates=[path for path in (AREA/'receiver').glob('*.json') if SHA(path.read_bytes())==expected]
    assert len(candidates)==1,candidates;proofs['receiver']=candidates[0]
regions=[
 {'path':'src/trader/admin/ctl/paper_clock_binding.py','hunk':'Existing resource protocol read operations and native/legacy routing replace three process globals and register function. No shape authority; original API names remain.','HYG':1},
 {'path':'src/trader/sys/service/paper_clock.py','hunk':'Same two read operations move onto existing resource owner, keeping original require_open/value/reader behavior; remove canceled type-origin wrappers and eager EOF register call. Other18 owner method bodies held.','HYG':1},
 {'path':'src/trader/risk/native_paper.py','hunk':'Read actual frozen Sys journal issuer operation map instead of duplicate mutable process table; immutable map construction; preserve23 actual callbacks and all execution/body checks. Remove only unneeded private factory-name Delete; factory/closures held.','HYG':2},
 {'path':'src/trader/risk/paper_protection.py','hunk':'Complete existing frozen Sys protection issuer with immutable19-callback table; ordinary completed-issuer lookup replaces global ACTOR mutation. Current class routing/unavailable errors and all actual Task/owner/system/current logic held.','HYG':1},
 {'path':'src/trader/sys/service/paper_financial_source.py','hunk':'FUNDING aliases existing immutable OWNER_METHODS; economic actor return and existing cast become read-only Mapping. Existing PrimaryLifecycle owns per-issued-loan read_queries; eight existing quiescence/ready/reopen/S9/close predicates retain real pending map debt. No financial algorithm/value/TTL change.','HYG':1},
 {'path':'src/trader/sys/service/paper_protection_source.py','hunk':'Actor operation return type is read-only Mapping. Three query operations use same actual issued-loan key and captured actual lifecycle map through finally; remove global receiver registry. ProtectionReads whole class and real loan/current/Writer/result functions held.','HYG':1},
 {'path':'tests/unit/service/test_native_paper_market_clock.py','hunk':'All38 original assertions retained; genuine same held-reader identity and actual closed-owned-reader refusal assertions added. No counterfeit/origin tests.','HYG':0},
 {'path':'tests/unit/service/test_native_paper_receiver_reads.py','hunk':'All85 non-census old assertions retained. Two global empty observations become actual-owner emptiness, one foreign-source module inventory assertion retires; actual foreign-source refusal remains. Same genuine loan/Task second wrapper must refuse concurrent entry; captured-map release observed. Total98 assertions.','HYG':0},
]
assert sum(row['HYG'] for row in regions)==7
variants={}
for label,info in meta['variants'].items():
    report=static[label];assert report['mypy']['exit']==0 and all(row['exit']==0 for row in report['checks'])
    assert len(info['exact8_paths'])==8
    tree=OUT/label/'tree'
    for path,row in info['exact8_paths'].items():assert SHA((tree/path).read_bytes())==row['after_sha256']
    # These are narrow AST facts, not execution of the architecture checker or a current HYG PASS.
    native=ast.parse((tree/'src/trader/risk/native_paper.py').read_bytes());protection=ast.parse((tree/'src/trader/risk/paper_protection.py').read_bytes())
    assert not any(isinstance(n,ast.Name) and n.id=='_SYSTEM_ACTOR_OPERATIONS' for n in ast.walk(native))
    assert not any(isinstance(n,ast.Delete) for n in native.body)
    assert not any(isinstance(n,ast.Global) for n in ast.walk(protection))
    assert not any(isinstance(n,ast.Name) and n.id=='_ACTOR' for n in ast.walk(protection))
    receiver=ast.parse((tree/'src/trader/sys/service/paper_protection_source.py').read_bytes())
    assert not any(isinstance(n,ast.Name) and n.id=='_RECEIVER_QUERIES' for n in ast.walk(receiver))
    variants[label]={**info,'AST_Ruff_format_normalStrictMypy8':'GREEN_CACHE_ONLY','actual_static_context_HEAD':report['actual_context_HEAD'],'static_scope_sha256':SHA((OUT/'STATIC-v1.json').read_bytes())}
current=subprocess.run(['git','rev-parse','HEAD'],cwd=REPO/'.claude/worktrees/p6-phase-join-01a20b61',check=True,stdout=subprocess.PIPE).stdout.decode().strip()
current_applicability={}
for path,row in variants['root']['exact8_paths'].items():
    raw=subprocess.run(['git','show',f'{current}:{path}'],cwd=REPO,check=True,stdout=subprocess.PIPE).stdout
    current_applicability[path]={'current_sha256':SHA(raw),'equals_pinned_Root_c7c_before':SHA(raw)==row['before_sha256']}
assert all(row['equals_pinned_Root_c7c_before'] for row in current_applicability.values())
active=json.loads((REPO/'.cache/integration/p5-system-source-reuse-20261124/source-contract-proof-ec2.json').read_bytes())
assert not (set(active)&set(variants['root']['exact8_paths']))
controls={'status':'PROPOSED_LINUX_ONLY_RUNTIME_UNRUN','component_clock':json.loads(proofs['clock'].read_bytes())['meaningful_Linux_controls_proposed'],'component_receiver':json.loads((AREA/'receiver/LINUX-CONTROLS.json').read_bytes()),'dispatch_genuine_existing_nodes':['tests/unit/service/test_native_paper_system_journal.py::test_genuine_manual_p4_system_setting_publishes_full_and_original_outcome_once','tests/unit/service/test_native_paper_system_journal.py::test_genuine_setting_observer_cancel_after_full_retains_install_and_sent_debt'],'actual_full_source_error_control':'Existing currentP5 post-FULL error control is known OPEN in its active four-path lane; this packet claims no replay/pass of it.','current_HYG':'Run actual current HYG/import contracts after owner-approved combined adoption; no scanner ignore/waiver/guard relaxation.','followup_before_acceptance':'Receiver actual held-read observer cancellation, revocation/finally, and quiescence/READY/S9/reopen must be measured through genuine producer seams. The three followups are proposed, not implemented/passed in this CACHE packet.'}
(OUT/'LINUX-CONTROLS.json').write_bytes((json.dumps(controls,indent=2,sort_keys=True)+'\n').encode())
guard={'status':'CACHE_ONLY_COMBINED8_SOURCE_CONTRACTS_AND_STATIC_GREEN_NOT_ADOPTED','Root_base':'c7c1ca418cb48260afd7052e2ec0f19489d58fee','actual_P5_context':'ec2d3cea04b76ebaba0b2b26d5803f04dc272741','P5_active_product':'0959cfdaa493e63b5fed248ef076b3b6b8840f4c','actual_current_Root_observed_head':current,'actual_current_Root8_before_bytes_match':current_applicability,'current_7_HYG_runtime_PASS_claimed':False,'old_actual7_causes_preserved_in_component_proofs':True,'component_proofs':{name:{'path':str(path),'sha256':SHA(path.read_bytes())} for name,path in proofs.items()},'components_no_financial_calculation_or_clock_Freshness_FULL_Task_lease_guard_removed':True,'callback_counts_unchanged':{'journal':23,'protection':19},'receiver_loan_owner':'Existing PrimaryLifecycle, same genuine loan key; validated before entry; captured actual map used for finally after revocation. Distinct valid loans retain old concurrency semantics.','ordinary_dispatch_not_authority':'Existing frozen Sys issuer tables and existing resource protocol route calls; no marker/seal/id proxy or new origin/census guard. Missing composition remains unavailable as before.','standalone_exact_AST_inverses_plus_disjoint_contextual_composition':'clock d266 / receiver e8b3 / dispatch94df; component patches apply without conflict to shared financial/protection files, then combined static8 both contexts GREEN','opaque_typing_new_Any_cast_or_module_edge':False,'active_P5_Storeperformance_four_paths_touched':False,'previous10_and9_tracked_paths_modified':False,'all_writes_CACHE_only_no_source_branch_lease':True,'runtime_product_imports_tests_Docker_fullgate_DIAG_native_SSH':'UNRUN','owner_decisions_required':['P5 explicit release of exact eight paths/regions; Root can adopt independent clock3 separately once released','P5 must approve eight receiver quiescence predicates as actual resource-debt preservation and then measure genuine cancellation/revocation/retirement controls','P5 approves reading existing completed Sys issuer maps instead of duplicate process globals; actual healthy import/constructor/Task/loan chains still need Linux proof'],'SAME_early_CACHE_review':'Proposal review is not a tracked source grant; exact actual-head review remains required after adoption.'}
(OUT/'SOURCE-GUARD.json').write_bytes((json.dumps(guard,indent=2,sort_keys=True)+'\n').encode())
manifest={'status':guard['status'],'eight_regions':regions,'variants':variants,'component_manifests':{name:{'path':str(path),'sha256':SHA(path.read_bytes())} for name,path in component_paths.items()},'source_guard_sha256':SHA((OUT/'SOURCE-GUARD.json').read_bytes()),'combined_static_sha256':SHA((OUT/'STATIC-v1.json').read_bytes()),'Linux_controls_sha256':SHA((OUT/'LINUX-CONTROLS.json').read_bytes()),'P5_actual8_context_body_differences_preserved':True,'no_global_HYG_ignore_or_rule_or_grant_waiver':True,'tracked_source_lease':'NONE; all original source ownership remains with Root/P5','runtime':'UNRUN','pending':['SAME CACHE proposal review now; no actual-source acceptance from CACHE','P5 explicit scoped release then Root claim/sync/contextual tracked adoption','Actual real-path static and SAME exact-head review','Official selected Linux/import/HYG/owner/resource/mutation controls; wholephase/native/release/deploy OPEN']}
(OUT/'MANIFEST.json').write_bytes((json.dumps(manifest,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'manifest_sha256':SHA((OUT/'MANIFEST.json').read_bytes()),'source_guard_sha256':manifest['source_guard_sha256'],'combined_static_sha256':manifest['combined_static_sha256'],'variants':{name:info['combined_patch_sha256'] for name,info in variants.items()},'current_Root_input_match_head':current,'paths':8,'runtime':'UNRUN'}))
