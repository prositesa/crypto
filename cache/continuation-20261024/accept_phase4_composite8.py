from pathlib import Path
import hashlib
import json
h4=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha=lambda b:hashlib.sha256(b).hexdigest()
p=h4/'acceptance/first745.json';assert sha(p.read_bytes())=='49531a23ba3d06b9f2b5493b59a2ce24cd47c36fec76cd02bcdab74f869015fb'
record=json.loads(p.read_bytes())
peer=h4/'packs/r11-composite-8-cef/kr4-runtime-review.json';assert sha(peer.read_bytes())=='9e5825a0f35754390c51ded4196321e061d9b8434e363f58d855b0652196bdbf'
run=h4/'runs/R11-COMPOSITE-8-CEF';d=json.loads((run/'results.json').read_bytes())
launcher=json.loads((h4/'launchers/R11-COMPOSITE-8-CEF-result.json').read_bytes())
assert launcher['exit']==0 and d['summary']=={'KILLED_CANDIDATE':8} and d['completed_selected_rows'] and d['source_unchanged'] and d['private_fully_restored']
def key(row):
    targets=row['targets'] if 'targets' in row else [{'path':row['path'],'mutant_sha256':row['mutant_sha256']}]
    return tuple(sorted((t['path'],t['mutant_sha256']) for t in targets))
for r in d['results']:
    assert r['application_complete'] and r['complete_target_proof_valid'] and r['byte_exact_restored'] and r['whole_private_inventory_restored']
    assert len(r['targets'])==len(r['target_restores'])==2 and all(t['byte_exact_restored'] for t in r['target_restores'])
    fs=r['proof']['failures'];assert fs and all(f['when']=='call' and f['actual_assertion'] for f in fs)
    entry={'id':r['id'],'targets':r['targets'],'target_count':2,'complete_payload_sha256':r['complete_payload_sha256'],'primary_nodes':r['primary_nodes'],'status':'ACCEPTED_CAUSAL_H4_KILL','qualification_kind':'STRICT_ASSERTIONS_WITH_BOTH_REAL_TARGETS_APPLIED','raw_status':r['status'],'native_log':str(run/r['log']),'peer_review_sha256':sha(peer.read_bytes()),'scope_limit':'Original exact coordinated two-file fault, both actual module imports and aggregate before/after proof, both original backups and restores plus full1257 inventory. Root accepts complete payload only; individual half-target hashes never earn separate composite credit.'}
    assert key(entry) not in {key(x) for x in record['kill_table']}
    record['kill_table'].append(entry)
assert len(record['kill_table'])==len({key(x) for x in record['kill_table']})==753
record['packs'].append({'label':'R11-COMPOSITE-8-CEF','accepted_new_unique':8,'complete_targets_applied':16,'review_sha256':sha(peer.read_bytes()),'source_head':d['source_head'],'launcher_log_sha256':launcher['log_sha256']})
record.update(status='ROOT_ACCEPTED_BOUNDED_H4_FIRST753',total_accepted=753,unique_complete_target_edits=753,parent_receipt_sha256=sha(p.read_bytes()),identity_schema_note='Complete target key is sorted tuple(path,mutant_sha256) for each targets[] when present, otherwise the legacy single path/mutant pair. Composite target identities never flatten into half-fault credit.')
out=h4/'acceptance/first753.json';assert not out.exists()
out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'accepted_unique':753,'receipt_sha256':sha(out.read_bytes()),'phase_acceptance':False}),flush=True)
