from pathlib import Path
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha=lambda b:hashlib.sha256(b).hexdigest()
bundle=root/'bundles/R11-V5-170-CEF'
raw=(bundle/'bundle.json').read_bytes()
assert sha(raw)=='8da0e25c873a68f29b49dd6c3d46bf7b83b4705175887a4a6aece5005be7a441'
peer=root/'packs/r11-v5-170-cef/mv14-assembly-review.json'
assert sha(peer.read_bytes())=='4517667f7ce5b46cf76805e2f59e45ad71fed053e72da415d80f242486b5ae59'
scratch=root/'packs/scratch-parent-validation/mv14-runtime-review.json'
assert sha(scratch.read_bytes())=='17336ae7452e138dced07a9ee7f29d9be295f5110bc2111950d797147f40a20c'
native=json.loads((root/'runs/SCRATCH-PARENT-VALIDATION/results.json').read_bytes())
assert native['summary']=={'SURVIVED':1} and native['source_unchanged'] and native['private_fully_restored']
assert native['completed_selected_rows']
pack=json.loads((bundle/'catalogue.json').read_bytes())
data=json.loads(raw)
assert len(pack['mutations'])==len(data['prepared_ready_rows'])==170
for name,pin in data['harness_sha256'].items():assert sha((bundle/name).read_bytes())==pin
receipt={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':data['source_head'],'ready_rows':170,
 'root_source_review':'Disjoint original201 source/oracle decisions already frozen:180READY/21held. Exact physical payload union gives170 trials preserving all180 READY original named primary obligations and7 alias groups/10 zero-extra rows. Parent-covered parameter selectors collapsed only in test execution selectors, original primary nodes retained.166 are new relative to globally planned older bundles;4 are same-fault/new original named witnesses (one actual older R9 fault, three still-pending R0/R11 faults). This is not actual acceptance or a claim those three prior witnesses ran. All closed359 causal proofs are reused, not replayed; new original witnesses only. Future raw alias-specific cause review and full restore required.',
 'pack_peer_review_sha256':sha(peer.read_bytes()),'scratch_runtime_peer_sha256':sha(scratch.read_bytes()),'planned_distinct_faults_new':166,'same_fault_additional_named_witness_trials':4,'H4_full_acceptance':False,'phase_acceptance':False}
out=bundle/'root-frozen-review.json'
assert not out.exists()
out.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label':'R11-V5-170-CEF','bundle_sha256':sha(raw),'selected_trials':170,'new_global_planned_faults':166}),flush=True)
