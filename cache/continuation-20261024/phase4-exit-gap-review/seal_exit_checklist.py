"""Read-only mandatory Phase4 exit checklist; no gate launch or source mutation."""
from __future__ import annotations

import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
CACHE=ROOT/'.cache/continuation-20261024'
HERE=Path(__file__).parent
INTEGRATION=ROOT/'.claude/worktrees/codex-phase4-integration'
A70=CACHE/'linux-archives/P4-INTEGRATED-A70'
IMPACT=CACHE/'kr12-implementation/h4-impact-inventory'
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path): return json.loads(path.read_text(encoding='utf-8'))

accepted_path=CACHE/'h4-execution/acceptance/first1005.json'
accepted=load(accepted_path)
assert accepted['total_accepted']==accepted['unique_complete_target_edits']==1005
assert accepted['H4_full_acceptance'] is False and accepted['phase_acceptance'] is False
ctx=[r['id'] for r in accepted['kill_table'] if r.get('id','').startswith('H4-KR1-second-CTX-')]
assert len(ctx)==4
arm_path=A70/'arm64-P4-V-ARM-result.json'
arm=load(arm_path)
assert arm['exit']==0 and arm['source_unchanged'] is True
assert arm['head']=='a70bb5ec662869300df12c7ccb26ac5d44cfc024'
assert sha(A70/'arm64-P4-V-ARM.log')==arm['log_sha256']
props={}
for name in ('test_risk_math_properties.py','test_engine_limit_properties.py','test_engine_gate_properties.py'):
    path=A70/'source/tests/unit/risk'/name
    props[name]=[f.name for f in ast.parse(path.read_text(encoding='utf-8')).body
        if isinstance(f,ast.FunctionDef) and any(isinstance(d,ast.Call) and isinstance(d.func,ast.Name)
            and d.func.id=='given' for d in f.decorator_list)]
assert sum(map(len,props.values()))==40

report_path=INTEGRATION/'docs/evidence/phase-4/report.md'
handoff_path=INTEGRATION/'docs/HANDOFF.md'
references={
 'p4_plan':ROOT/'.cache/p4-design/PLAN.md',
 'rules_precedence':ROOT/'docs/spec/RULES-PRECEDENCE.md',
 'later_user_answers':ROOT/'docs/spec/readme-answers.md',
 'current_PR9_report':report_path,
 'current_PR9_handoff':handoff_path,
 'first1005':accepted_path,
 'A70_manifest':A70/'manifest.json',
 'A70_ARM_result':arm_path,
 'historical_scope_consolidation':IMPACT/'historical-scope-consolidation.json',
 'report_current_claims':CACHE/'phase4-report-proposal/root-current-claims.json',
}
rows=[
 {'id':'V-GATES','authority':'P4 PLAN282-289 and1438-1440; M84/85',
  'requirement':'Two authoritative Linux gate successes on the same accepted tree, ledger-exact; zero new Phase4 failure. No ledger/budget/profile relaxation.',
  'saved_evidence':'A70 P4-H4-V1 launched and raw log/process retained. At this audit gate-P4-H4-V1-result.json does not exist. No V2 result is supplied.',
  'status':'OPEN_FINAL_TWO_GATES',
  'source_boundary':'A70 immutable source has1278files; corrected-clock38336b070 and lifetime-weight telemetry are later source deltas. Preserve A70 result underA70; final acceptance must explicitly establish the required same-tree pair, without silently renaming old results. Do not restart a running gate from this checklist.',
  'minimal_next':'Root finishes tiny declared source changes, freezes one coherent source identity, then records the actual V1/V2 same-tree gate evidence or an explicit authoritative source-bound acceptance decision. Preserve every raw prior failure/cancellation.'},
 {'id':'V-ARM','authority':'P4 PLAN1229,1239,1417,1440; AMD8:1787',
  'requirement':'ARM64 spot golden/math-property/determinism plus appended original/frozen safebox suites; pinned source/hash comparison.',
  'saved_evidence':{'result':str(arm_path),'result_sha256':sha(arm_path),'exit':0,
     'passes':1102,'pass_count_provenance':'Root native terminal report; result+raw log identity independently verified here.',
     'log_sha256':arm['log_sha256'],'source_unchanged':True,'source_head':arm['head']},
  'status':'PROVEN_A70_FINAL_DELTA_APPLICABILITY_PENDING',
  'minimal_next':'Reuse this completed native proof. Bind subsequent clock/telemetry-only delta impact explicitly; no blind ARM repeat.'},
 {'id':'R14-THOROUGH','authority':'P4 PLAN1240-1247,1441; exactlythreefiles PLAN326-331',
  'requirement':'Actual legB thorough statistics show10000 passing examples for EACH property in the three original property files. Metadata max_examples alone is not execution; finite-space exhaustion below10000 is insufficient.',
  'saved_evidence':{'old_original36':'Original33 qualifying stats plus actual repaired3x10000 and changedP5x10000 remain saved source-bounded; do not rerun those old campaigns.',
     'current_A70_run':str(A70/'P4-V-THOROUGH'),'terminal_result_present':(A70/'P4-V-THOROUGH/result.json').exists(),
     'actual_current_property_counts':{k:len(v) for k,v in props.items()},'actual_current_property_total':40},
  'status':'OPEN_CURRENT_TERMINAL_STATISTICS',
  'minimal_next':'Read the current run once terminal. Audit all40 actual passing counts/stop reasons, source invariance and the4 appended KR12 properties. Reconcile parser wording offline when raw native stats are complete; never relabel counts or rerun a completed campaign just for parsing.'},
 {'id':'H4-MUTATIONS','authority':'P4 PLAN339-347 and1432-1436; MV/KR amendment mutationlists',
  'requirement':'Reapply all original task mutation obligations with actual named causal failing calls and exact restore; at least20 own risk-critical faults; every survivor gets a real witness; full deduplicated kill/disposition table.',
  'saved_evidence':{'first1005':str(accepted_path),'sha256':sha(accepted_path),'accepted_unique_complete_payloads':1005,
     'own20_actual':20,'KR12_actual_new14':14,'scope_review_sha256':sha(IMPACT/'historical-scope-consolidation.json'),
     'original_named_oracle_ASTs_exact':829,'changed_scoped_target_reviews':63},
  'status':'NATIVE_SCOPED_PROOFS_PROVEN_FINAL_SOURCE_REBIND_AND_FORMAL_H4_ACCEPTANCE_OPEN',
  'minimal_next':'Root consumes the completed source-impact receipt, preserves historical sources/aliases/manual exceptions/equivalences, binds final13+outside13 deltas, and publishes the full original-obligation disposition. No routine1005 replay; do not treat count alone as phase acceptance.',
  'inherited_text_correction':'first1005.remaining_disposition contains stale inherited4CTX-hold prose. Actual kill_table and KR1-CTX4-CEF pack already accept all4 CTX faults. Those need no rerun; describe this in the final summary without altering the immutable old receipt.'},
 {'id':'AMD8-GUARD-INDEP','authority':'P4 AMD8 R14/H1/H2/H3/H4/V at1785-1793; guard independencehand-off',
  'requirement':'Canonical pureguard dependency and frozen original property oracle, Fraction GUARD-FENCE/P9; actual independent judge catches a native core HUMAN-ceiling omission. LIVE/nonLIVE source separation.',
  'saved_evidence':{'native_guard_cases':174,'INDEP02_actual_quantity':'15.000','INDEP02_actual_code':'GUARD.RISK_PER_TRADE','INDEP02_actual_kind':'CATEGORICAL',
     'INDEP02_peer':str(CACHE/'h4-execution/packs/indep02-native-mapping-v2/mv14-runtime-review.json'),
     'INDEP02_peer_sha256':'f10ae5b07ce8f7cd715e88f0507be09d115499230cf1e8b96f3f090fc731ebd4',
     'frozen_original_properties_SHA_prefix':'75f67054'},
  'status':'BOUNDED_IMPLEMENTATION_AND_NATIVE_INDEPENDENCE_PROVEN_FINAL_SCOPE_REVIEW_PENDING',
  'minimal_next':'Keep original failed/UNRELATED0 trial untouched, retain actual new successful cause/restores and frozen original oracle pins. Include LIVE/nonLIVE ceiling-source rules in final scope review; no future SAFE_BOX publisher/LIVE grant is implied.'},
 {'id':'R12-ACTUAL-DELIVERABLE','authority':'P4 PLAN1163-1205; AMD8:1779-1783',
  'requirement':'Actual unwrapped public limits and check commands through native hub/clock/account/engine, ASCII/verdict/ABI, no key or signed read, measured whole-run own request weight. Below40 is the plan expected value, not permission to change quotas or invent a hard product threshold.',
  'saved_evidence':{'limits_actual_exit':0,'R12_prior_native_union':299,'public_boundary_native_repair':13,
     'A70_public_exit':4,'A70_public_seconds':119.4,'A70_public_verdict':None,'A70_public_weight':None,
     'A70_result_sha256':'21b5e34471f65e34b804498509d3bca40e5d5596126d62952e733b86fffae7b6',
     'diagnostic_sha256':'79ac09ce1ed79e9a6b8c7bad01dd9bb3711b9110d7343dd3124c55f3d02934a0',
     'clock_original_baseline':'1 genuine assertionFAIL/1PASS; minimal owned refresh_once source checkpoint38336b070, new affected native controls pending at board read',
     'weight_gap':'own_in_window expires charges after60s, so it cannot measure119.4s whole-run use; read-only cumulative charged/refund metric is claimed separately.'},
  'status':'OPEN_NATIVE_VERDICT_AND_TRUTHFUL_WHOLE_RUN_WEIGHT',
  'minimal_next':'Finish only the declared native clock-refresh/charge-meter repairs with focused causal evidence, freeze, then one real public check. A genuine source-unverifiable REJECTED3 is valid only if produced by actual native engine; missing verdict4 and UNKNOWN weight are not success. Preserve effective quotas, deadlines and current limits.'},
 {'id':'PUBLIC-FACTS','authority':'P4 PLAN failclosed311-315 and R12; report evidence/openproductionobservations',
  'requirement':'Truthful status for rolling24h quote volume, last trade price and independent predicted/last-settled funding pair; never synthesize missing source facts.',
  'saved_evidence':'Current report says allthree production observations missing. Explicit positive test fixtures prove only the fixture path. The engine must reject missing facts; no production readiness is inferred.',
  'status':'MISSING_PRODUCTION_OBSERVATIONS_REMAIN_EXPLICIT',
  'minimal_next':'Final report/public result must state the actual source/readiness and resulting codes. Resolve any implementation obligation through its existing owner; do not manufacture a positive verdict or silently claim these facts present.'},
 {'id':'V-SCOPE-INVARIANTS-REPORT','authority':'P4 PLAN1230-1247,1442-1448; AMD8V:1793; latest readme onebatchreview',
  'requirement':'Final read-only scope/diff/status review, no execution writes/new signedendpoint/ceilingwrite/SCOPE-TRADE; exactly approved restrictedgrants; no coreconfig LIVE ceiling or LIVE facts on nonLIVE except canary. Report matches code. Evidence INV02/05/06/17 and GUARD-FENCE; property_cases booleantrue bound to actual10000 stats.',
  'saved_evidence':'Exit key metadata and guarded/architecture controls exist; final report still accurately saysOPEN and carries production-fact/runtime weight gaps. Current per-slice reviews are retained; final integrated batch is not yet closed.',
  'status':'OPEN_ONE_FINAL_BATCH_AND_CLOSURE_RECORD',
  'minimal_next':'After final source/gates/runtime stats settle, perform one integrated review covering original/native failure repairs, source pin/AST impact, ledger-exact results and report. Publish actual acceptance through existing phase-gate API, then merge eligible PR9 automatically under latest user decision; no new routine user permission handover.'},
]
result={'status':'MANDATORY_PHASE4_EXIT_CHECKLIST_SNAPSHOT_NOT_FORMAL_ACCEPTANCE',
 'observed_utc':datetime.now(timezone.utc).isoformat(),
 'reference_pins':{k:{'path':str(p),'sha256':sha(p)} for k,p in references.items()},
 'current_domain_source':'A70/r5 exact13; later clock38336b070 and claimed telemetry outside13 not yet rebound here',
 'rows':rows,
 'minimal_coherent_order':['Finish declared clock/whole-run meter source and focused controls; no gate/default/ledger weakening.',
   'Freeze final coherent delivery; preserve running/completed A70 raw evidence and explicitly bind delta applicability.',
   'Consume actual current thorough/public result and final required same-tree gate pair; source-bound ARM proof already exists.',
   'Close one final integrated review, full original H4 disposition/source rebind, current scope/invariants and accurate report.',
   'Record formal phase acceptance and automatically merge verified eligible dependency order; P5 preparation remains deferred until prerequisites.'],
 'unchanged_phase5_or_later_boundaries':['Durable risk-store/audit and execution dispatch/reconciliation, SAFE_BOX publishers and actual LIVE runtime are not inferred from this Phase4 proof.',
   'FV0/FV1 product widening remains sequenced afterP4-V; later SI work is not silently pulled into current acceptance. Only explicitly required guard dependency was adopted.',
   'Router deployment remains only sync_state.py deploy; no network/router/source action is performed by this review.'],
 'execution':{'project_imports':0,'tests':0,'mutants':0,'docker':0,'source_or_git_writes':0},
 'formal_phase_complete':False}
out=HERE/'exit-checklist-20261024.json'
out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'mandatory_rows':len(rows),'formal_complete':False}))
