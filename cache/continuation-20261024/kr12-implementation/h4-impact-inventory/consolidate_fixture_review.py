"""Bind completed disjoint source reviews without donating new execution credit."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).parent
def load(name): return json.loads((HERE/name).read_text(encoding='utf-8'))
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
groups=load('integrated-a70-changed-scope-fixture-groups.json')
collector=load('collector-indep-mv0-fixture-review.json')
aggregate=load('aggregate-fixture-review.json')
remaining=load('remaining21-fixture-review.json')
rows=load('integrated-a70-rows.json')
collector_keys={key for p in collector['collector_primary_functions'] for old in p['historical']
    for key,g in groups.items() if g['native_pack']==old['native_pack'] and g['path']=='tests/unit/risk/test_collector.py' and g['function']==p['function']}
aggregate_keys=set(aggregate['selected_groups'])
remaining_keys=set(remaining['selected_group_keys'])
assert not collector_keys&aggregate_keys and not collector_keys&remaining_keys and not aggregate_keys&remaining_keys
assert collector_keys|aggregate_keys|remaining_keys==set(groups)
unique_functions={(g['path'],g['function']) for g in groups.values()}
assert len(groups)==52 and len(unique_functions)==49
changed=[]
for r in rows:
    changes=[t for t in r['targets'] if t.get('within_declared_13_KR12_paths') and t.get('scoped_producer_AST_exact') is False]
    if not changes: continue
    keys=sorted(key for key,g in groups.items() if r['id'] in g['affected_payload_ids'] and g['native_pack']==r['native_pack'])
    assert keys,(r['id'],r['native_pack'])
    changed.append({'id':r['id'],'native_pack':r['native_pack'],
        'changed_scopes':[{'path':t['path'],'scope':t['declared_scope']} for t in changes],
        'group_keys':keys,'original_native_log':r['native_log'],
        'source_applicability':'Concrete original fixture domain excludes new KrakenUSD branches, or uses exact None/default AST reduction. Original named oracle AST remains exact. No new execution or rewrite of native status.'})
assert len(changed)==63 and sum(len(r['changed_scopes']) for r in changed)==63
proofs=['inventory-frozen13-r5.json','integrated-a70-inventory.json',
 'default-path-and-constants-proof.json','collector-indep-mv0-fixture-review.json',
 'aggregate-fixture-review.json','remaining21-fixture-review.json',
 'outside13-loaded-dependency-proof.json']
out=HERE/'historical-scope-consolidation.json'
result={
 'status':'IDENTIFIED_CHANGED_SCOPE_CONDITIONAL_APPLICABILITY_CLOSED_ROOT_FINAL_REBIND_PENDING',
 'integrated_source_head':'a70bb5ec662869300df12c7ccb26ac5d44cfc024',
 'first991_sha256':'67e66c4f469155bb7fdd697e2c022158ce4f64b65369344da7c13a294cd8bfce',
 'proofs':{name:sha(HERE/name) for name in proofs},
 'counts':{'historical_payloads':991,'complete_target_edits':1000,
   'target_whole_file_exact':560,'KR12_target_scoped_AST_exact':368,
   'KR12_changed_scoped_targets_reviewed':63,'exact_module_global_constant_anchors':5,
   'transient_source_scanner_faults':4,'named_oracle_AST_exact':829,
   'fixture_groups':52,'unique_primary_functions':49,
   'collector_groups':len(collector_keys),'aggregate_groups':len(aggregate_keys),
   'remaining_groups':len(remaining_keys)},
 'changed_scope_payloads':changed,
 'conclusions':[
   'All63 identified changed producer scopes now have the original selected primary and actual fixture/strategy/helper domain explicitly reviewed. None is inferred from mere module loading or absence of a literal venue name.',
   'Five unscoped constant anchors are AST-exact separately; the4 transient source faults retain exact scanner/union semantics; INDEP02 retains both target producer functions and all18 protected oracles/manifest bytes.',
   'Old no-component serialization and policy hashes, old default NavLedger/RiskObservation/_observe, and owner-aware non-Kraken currency branches have exact conditional executable AST reductions. Existing original settlement/basis fields are preserved.',
   'The829 original named oracle function ASTs are exact. Actual loaded dependency changes outside13 are only appended test definitions and the two extra ARM safebox test paths; original executable script/profile functions are unchanged.',
 ],
 'acceptance_boundary':[
   'This is a source applicability/reuse proposal forroot. Every historical native acceptance remains on its original frozen source, original outcomes and manual qualifications. No old trial is relabeled as executed onA70.',
   'The368 unchanged scoped targets and560 exact whole-file targets retain their original injected edits/oracles. Common changed imports are not per-branch runtime coverage; the explicit KR12 source deltas/default boundaries and original failure contracts are the reason for bounded reuse, not the84 functional current passes alone.',
   'Fourteen newly executed KR12 faults are separately reviewed on0691, nowfirst1005; all13 domain pins exactly matchA70. No extra own20 or duplicate payload credit is created.',
   'Final R12 clock/telemetry changes are outside13; rebind their final pins and authoritative gate/ARM evidence throughroot. This receipt does not claim Phase4 formal exit.',
 ],
 'execution':{'project_imports':0,'tests':0,'mutants':0,'docker':0,'tracked_writes':0,'new_kill_credit':0}}
out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'counts':result['counts']}))
