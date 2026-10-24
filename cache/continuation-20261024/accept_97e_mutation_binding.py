from pathlib import Path
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024'
refs={
 'h4-execution/acceptance/source-bound-obligations-final-dddaf3.json':'968210460cda630545b8da3ebe99558e6c8d44138792239c536734fb09898ad3',
 'final-integrated-batch-review/dddaf3b505/qualified-impact-6d8/qualified-impact.json':'8875e83bed5a808b9cee866fe47fc02da1561ea5ce3e4eebe81be9a64e68ba65',
 'final-integrated-batch-review/dddaf3b505/qualified-impact-6d8/addendum-97e.json':'7a5641ab6ffc802eca96bb32fb911ac1378e47dd8a41ba73251644d5ba7796f4',
 'gate-closure-A70/kr12/repair/native-verification.json':'48774974c4d25301e4a18e955637ca4f08207ff5187a4264e810a355ec454c6f',
 'r12-catalog-fullgate-diagnosis/native-contract7-verification.json':'ef40f2d359685f17046aff32cbd79067358c6116510a7c78ddc595fa33614bca',
}
for p,sha in refs.items():assert hashlib.sha256((base/p).read_bytes()).hexdigest()==sha,p
archive=base/'linux-archives/P4-CLOSE-97E'
manifest=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
assert manifest['head']=='97e636807182ccfc19058232b848c98509e4faf6'
assert all(hashlib.sha256((archive/'source'/p).read_bytes()).hexdigest()==sha for p,sha in manifest['files'].items())
record={
 'status':'ROOT_ACCEPTED_QUALIFIED_MUTATION_SOURCE_BINDING_ONLY',
 'source':manifest['head'],
 'refs_sha256':refs,
 'original_obligations':1031,
 'causal_obligations':1015,
 'equivalences_no_kill_credit':14,
 'approved_supersessions_no_kill_credit':2,
 'distinct_payloads':1005,
 'new_mutant_executions':0,
 'new_kill_credit':0,
 'qualification':{
  'target_edits':1014,'exact_modules':970,'exact_target_asts_in_changed_modules':38,
  'unchanged_transient_absences':4,'equivalent_pre_flow_call_substitutions':2,
  'mutation_primary_selectors':838,'changed_old_primary_function_asts_97e':0,
  'all_production_src_files_exact_6d8':330,
  'native_controls':'53 replay/schema/import +18 R8/scanner/flow +4 package on6d8;7 directcatalog/fullcommand on97e, each original source label retained',
  'property_grid_change':'two appended KR12 price grids increase resolution at identical physical bounds/examples/assertions; actual10000 still pending',
 },
 'historical_arm_and_public_are_not_new_runs':True,
 'H4_gate_acceptance':False,'H4_full_acceptance':False,'phase4_acceptance':False,
 'remaining':['two actual same-source authoritative gates','actual10000 statistics for each required property','final integrated batch/report/docs/formal exit and verified publication'],
 'old_ddd_exit_minus9_cause':'UNKNOWN; measured near4GiB/no report is not a proven OOM cause',
}
out=base/'h4-execution/acceptance/source-bound-obligations-final-97e.json'
with out.open('x',encoding='utf-8') as f:json.dump(record,f,indent=2)
print(json.dumps({'path':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'phase4_acceptance':False,'new_mutation_credit':0}),flush=True)
