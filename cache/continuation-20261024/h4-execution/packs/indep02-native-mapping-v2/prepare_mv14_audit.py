"""Reuse closed artifact-validator code; create a new independent review, never tests."""
from pathlib import Path

HERE=Path(__file__).resolve().parent
previous=HERE.parent/'indep02-native-59ac/mv14_audit.py'
prefix=previous.read_text().split("failure=row['proof']['failures'][0]")[0]
for old,new in [
 ('INDEP02-NATIVE-59AC','INDEP02-NATIVE-MAPPING-V2'),
 ('linux-archives/P4-INDEP-BASELINE/source','linux-archives/P4-INDEP-MAPPING-V2/source'),
 ('59ac6ae2515365fbd17cb19191cd3c356742e8d4','350995e3060415e017a86645f4e0f2365b8ff7e2'),
 ("wrapper['exit'] == 3","wrapper['exit'] == 0"),
 ("{'UNRELATED_ASSERTION':1}","{'KILLED_CANDIDATE':1}"),
 ("row['status'] == 'UNRELATED_ASSERTION'","row['status'] == 'KILLED_CANDIDATE'"),
 ('af1f735437f22c5d05dcb45f6f268e537c187e40b8b5a72f0b16dd6e11be1145','0b54d4ea7246f1ef230e83217209834c6974a31974b84692baa690e8cfc4a54c')]:
    assert old in prefix,old
    prefix=prefix.replace(old,new)
tail=r'''
failure=row['proof']['failures'][0]
assert len(row['proof']['failures'])==1 and failure['when']=='call' and failure['actual_assertion']
assert failure['exception_type']=='AssertionError'
marker='INDEP-02 native quantity=15.000 guard code=GUARD.RISK_PER_TRADE kind=CATEGORICAL'
assert marker in failure['message'] and marker in failure['longrepr']
assert 'test_guard_independence.py:320: AssertionError' in failure['longrepr']
assert "GuardDecision(verdict=<Verdict.REFUSED: 'REFUSED'>, code=<GuardCode.RISK_PER_TRADE: 'GUARD.RISK_PER_TRADE'>, kind=<RefusalKind.CATEGORICAL: 'CATEGORICAL'>" in failure['longrepr']
assert 'decision = guard.check(emitted, envelope=envelope)' in failure['longrepr']
old_peer=read(H4/'packs/indep02-native-59ac/mv14-runtime-review.json')
assert sha(H4/'packs/indep02-native-59ac/mv14-runtime-review.json')=='2f3572af5e4f6f999465ab2132697444f72e012eb48bc82f16a73e231df7a627'
assert old_peer['raw_status']=='UNRELATED_ASSERTION' and old_peer['H4_credit']==0
parent=read(H4/'acceptance/first990.json')
assert len(parent['kill_table'])==parent['total_accepted']==990
def payload_key(item):
    tt=item.get('targets') or [{'path':item['path'],'mutant_sha256':item['mutant_sha256']}]
    return tuple(sorted((t['path'].replace('\\','/'),t['mutant_sha256']) for t in tt))
actual_key=tuple(sorted((t['path'],t['candidate_mutant_sha256']) for t in fault['targets']))
assert actual_key not in {payload_key(r) for r in parent['kill_table']}
timings=[]
for phase,item,_ in phases:
    p=item['proof']
    required=requirements['required_final_project_module_origins']
    timings.append({'phase':phase,'pid':p['pid'],'required_oracle_modules':len(required),
      'absent_before_ordinary_collection':[module for module in required if module not in p['module_origins_before']],
      'all_required_actual_final_imports_verified':True,
      'limitation':'Configure and sessionfinish origins retained; no invented per-call oracle snapshots. Actual call trace connects _bridge -> unchanged FakeGuard.check -> typed SI1 result assertion.'})
review={
 'status':'INDEPENDENT_NATIVE_INDEP02_CAUSAL_REVIEW_CLOSED_ONE_STRICT_CANDIDATE_ROOT_ACCEPTANCE_PENDING',
 'source_head':result['source_head'],'bundle_sha256':result['bundle_sha256'],
 'raw_wrapper_exit':0,'native_host_exit':0,'raw_status':row['status'],'classification_changed':False,
 'original_obligation':'P4 PLAN1749 INDEP-02 native entry HUMAN-ceiling omission',
 'conceptual_scope':'One complete entry fault in evaluator and independent entry verifier HUMAN operands. No claim every ceiling/management path is omitted.',
 'three_phases':phase_receipts,'oracle_timing_proof':timings,
 'full1275_source_and_private_inventories_unchanged':True,
 'both_source_edits_actually_imported_before_and_after':True,'all_protected_oracle_hashes_unchanged':True,
 'both_backups_byte_exact_restored':True,'restored_native_same_primary_passed':1,
 'actual_emitted_approval':{'type':'ApprovedOrderIntent','quantity':'15.000','entry_price':'100','declared_stop':'99',
  'verdict_enum_retention':'Exact APPROVED vs APPROVED_CLIPPED enum not separately retained. The actual trace passes evaluate verdict membership and ApprovedOrderIntent checks before mapping.',
  'raw_identity_checks':'Actual emitted price/stop, previously published facts hash/sequence/ceiling id, mark event and bracket identity assertions all precede reached guard call.'},
 'actual_fake_guard_decision':{'called':True,'verdict':'REFUSED','code':'GUARD.RISK_PER_TRADE','kind':'CATEGORICAL',
   'effect':'RISK_INCREASING','cause':'Owned .001 HUMAN ceiling against actual native q15; unchanged SI1 judge calls own financial kernel, not a core financial helper or supplied verdict.'},
 'actual_failure':failure,'causal_trace':['Original named primary atline345','Real evaluate emits ApprovedOrderIntent','Raw output adapter maps actual output and validates original publication identity','guard.check(emitted,envelope) then actual guardPASS assertion atline320 fails with categorical G6'],
 'baseline_and_restored':'Both fresh exact single-node green cases with unchanged HUMAN world and normal native clipping; source assertion keeps leverage1 baseline check after decisive guard assertion.',
 'original_unrelated_trial':{'peer_sha256':sha(H4/'packs/indep02-native-59ac/mv14-runtime-review.json'),'status':'UNRELATED_ASSERTION','credit':0,'unchanged':True},
 'dedup_against_first990':{'parent_sha256':sha(H4/'acceptance/first990.json'),'complete_target_payload_duplicate':False,'candidate_new_unique':1,'own20_extra':0},
 'pinned_inputs':pins,'issues':[],'H4_credit':0,'phase_acceptance':False,
 'limits':['Reviewer performed only this stdlib evidence audit, no test/project/mutant/Docker/source execution.',
           'This source350995e3 proof is bounded before current KR12 integration; review relevant later module AST impact before broader closure.',
           'Root qualification and ledger append remain separate; no full H4/Phase4, ARM or whole-gate acceptance inferred.']}
out=HERE/'mv14-runtime-review.json'
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'raw_status':row['status'],'quantity':'15.000','guard':'GUARD.RISK_PER_TRADE/CATEGORICAL','phases':3,'restored_green':1,'candidate_new_unique':1,'credit_applied':0}))
'''
(HERE/'mv14_audit.py').write_text(prefix+tail,encoding='utf-8',newline='\n')
print('Prepared new artifact-only audit helper; did not execute it or any project code.')
