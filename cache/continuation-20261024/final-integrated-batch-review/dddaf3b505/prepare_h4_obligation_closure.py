"""Cache-only proposal; links sealed evidence without scans or new execution."""
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
CACHE=ROOT/'.cache/continuation-20261024'
HERE=Path(__file__).parent
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
links={
 'first1005':(CACHE/'h4-execution/acceptance/first1005.json','08504c291856909b146217f0ed161202fc059021c637bf12c1deb097aebaad7f'),
 'original1031_dispositions':(HERE/'original1031-disposition-review.json','8cc999848a23552346fb8c2c83351c854cff1c5504d82262afadac5d9cb9e4ee'),
 'historical_scope':(CACHE/'kr12-implementation/h4-impact-inventory/historical-scope-consolidation.json','241e17e1ba17c4e6b4c630876cb97f1a302b0266659368a9bcf494c35e51201e'),
 'final_source_review':(HERE/'source-review.json','ab1ccea00d2a05f0e23b7cdf1abf5064fb57397f2af712dc932db2adc035927b'),
 'final_runtime_binding':(HERE/'runtime-evidence-review.json','1b803b619111dbd21790647742f2270676cf1394ca4df1acd50bf312808045a6'),
 'final_batch_index':(HERE/'batch-review-snapshot.json','37d65d4a0924d5224a490d7441a9d1f95490a888b5f512c07c2fb12d3af59ba7'),
}
for path,expected in links.values(): assert sha(path)==expected,(path,sha(path))
proposal={
 'schema':'phase4-source-bound-mutation-obligations-closure-proposal-v1',
 'status':'PROPOSED_SOURCE_BOUND_MUTATION_OBLIGATIONS_CLOSED_ROOT_REVIEW_PENDING',
 'candidate_head':'dddaf3b50576d68acd9c160b73c90c92e42835b2',
 'candidate_manifest_sha256':'3a0e759ca4216fdabd94b5f36f4d25c686b3275f38448981c6934e0450e0f783',
 'qualification_scope':'Only the1031 explicitly frozen original mutation obligations and existing1005 unique causal payloads, with final source applicability. This is not a GREEN H4 authoritative gate or formal Phase4 acceptance.',
 'evidence':{name:{'path':str(path),'sha256':expected} for name,(path,expected) in links.items()},
 'accounting':{
   'original_obligations':1031,'causally_covered_original_obligations':1015,
   'documented_equivalences_zero_credit':14,'approved_supersessions_zero_credit':2,
   'unresolved_original_obligation_rows':0,
   'original_task_distinct_complete_payloads':984,
   'genuinely_new_own_faults_proved':20,'literal_native_INDEP02_proved':1,
   'accepted_distinct_complete_payloads':1005,
   'required_M0_8_actual_spellings':4,'extra_payload_spellings_not_extra_original_obligations':3,
   'duplicate_alias_witness_links':34,'aliases_extra_credit':0,
 },
 'equations':['1031=1015causallycovered+14equivalences+2supersessions',
   '1015+3extraM0-8spellings=1018witnesslinks;1018-34duplicate_alias_links=984taskfaultpayloads',
   '1005=984taskfaultpayloads+20genuinelynewownfaults+1literalINDEP02'],
 'preserved_qualifications':[
   'Every original native status, source snapshot, raw log, failed/unsupported/UNRELATED/INFRA trial and root-approved narrow semantic qualification remains unchanged. No evidence is relabeled as a new final-source execution.',
   'Full composite identities remain sorted complete targets, never partial-fault credit. Original named-witness obligations and four M0-8 spellings remain traceable; aliases and repeated witnesses add0 uniquecredit.',
   'Own20 is separately actually proved. Literal INDEP02 is the actual native complete evaluator+verifier HUMAN omission, quantity15.000 caught by unchanged independent guardG6 categorical; original unrelated trial remains0credit.',
   'Allfour CTX faults are already actually accepted; inherited remaining_disposition hold prose is stale historical text. Correct the final summary, not the old raw outcome/receipt.',
   'Historical scope241e plus final exact13/18protected/scanner-source proofs and reversible quota delta bind applicability; current functional passes alone are not donated as old mutant causes.',
 ],
 'publication_request_to_root':'Review and publish only this bounded source-bound mutation-obligation qualification; retain first1005 original H4_full_acceptance=false and phase_acceptance=false as historical. Root owns acceptance bindings and final formal publication.',
 'still_open':['Actual final same-tree authoritative gatepair','Terminal40property thorough10000passing statistics','Final report/evidence consistency and one final integrated batch formal close','Formal Phase4 gate/acceptance publication'],
 'new_executions':0,'new_credit':0,'aliases_extra':0,
 'own20_proved':True,'literal_INDEP02_proved':True,
 'source_bound_mutation_obligations_closed_PROPOSED':True,
 'root_binding_published':False,'H4_gate_green':False,'H4_full_acceptance':False,
 'final_batch_formally_closed':False,'phase_acceptance':False,
 'activity':{'project_imports':0,'tests':0,'mutants':0,'native_or_Docker_processes':0,'source_or_git_writes':0,'repeat_scans':0},
}
out=HERE/'h4-obligation-closure-proposed.json'
out.write_text(json.dumps(proposal,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'new_executions':0,'new_credit':0,'full_H4_or_phase_closed':False}))
