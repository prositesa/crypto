from pathlib import Path
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha=lambda b:hashlib.sha256(b).hexdigest()
old=root/'acceptance/first359.json'
assert sha(old.read_bytes())=='c603dfca9f5a9767cc1c5fdc5066ff72271b0b9ba92b99e032ee5b91c513cf01'
record=json.loads(old.read_bytes())
peer=root/'packs/r11-holds-ready/mv14-runtime-review.json'
assert sha(peer.read_bytes())=='3c26c22564c286aaa0695a2e45d666f7b0287c70a9be52b6b36236c6e42b1d6d'
native=json.loads((root/'runs/R11-HOLDS-READY/results.json').read_bytes())
launcher=json.loads((root/'launchers/R11-HOLDS-READY-result.json').read_bytes())
assert launcher['exit']==0 and native['summary']=={'KILLED_CANDIDATE':2}
assert native['source_unchanged'] and native['private_fully_restored'] and native['completed_selected_rows']
for r in native['results']:
    assert r['byte_exact_restored'] and r['whole_private_inventory_restored']
    assert r['restored_recheck']['status']=='BASELINE_PASS'
    assert r['proof']['failures'] and all(f['when']=='call' and f['actual_assertion'] for f in r['proof']['failures'])
    record['kill_table'].append({'id':r['id'],'path':r['path'],'base_sha256':r['base_sha256'],'mutant_sha256':r['mutant_sha256'],'primary_nodes':r['primary_nodes'],'status':'ACCEPTED_CAUSAL_H4_KILL','native_log':str(root/'runs/R11-HOLDS-READY'/r['log']),'peer_review_sha256':sha(peer.read_bytes()),'scope_limit':'Original configured-clusters or configured-terms complete payload; historical named failures recovered on unchanged native test module; actual current metric comparison and missing-statistics refusal assertions fail. Valid pristine and restored checks green; no historical result donated.'})
assert len(record['kill_table'])==len({r['id'] for r in record['kill_table']})==361
assert len({(r['path'],r['mutant_sha256']) for r in record['kill_table']})==361
record.update(status='ROOT_ACCEPTED_BOUNDED_H4_FIRST361',total_accepted=361,unique_complete_target_edits=361,parent_receipt_sha256=sha(old.read_bytes()))
record['packs'].append({'label':'R11-HOLDS-READY','accepted':2,'source_head':native['source_head'],'review_sha256':sha(peer.read_bytes()),'launcher_log_sha256':launcher['log_sha256']})
record['remaining']='Ongoing V5-170, unexecuted R0-R8/R11-165 with repaired baseline reuse, all remaining original semantic/mapping/composite debts and actual H4gate/finalV/ARM/thorough/scope/exit handoffs remain open. No phase acceptance from this bounded table.'
out=root/'acceptance/first361.json'
assert not out.exists()
out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'accepted':361,'strict_assertion_kills':358,'bounded_semantic_call_kills':3,'receipt_sha256':sha(out.read_bytes()),'phase_acceptance':False}),flush=True)
