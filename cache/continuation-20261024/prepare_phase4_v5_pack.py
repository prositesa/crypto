from pathlib import Path
from collections import defaultdict
import copy
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024/h4-execution'
sha=lambda b:hashlib.sha256(b).hexdigest()
inputs=[('extension-v5a','67bbdb2ed123fcf29f9973e10443b13cdc5d9a1ebb39616271a008d5b9356c2b','db07a8db20d86d74c71ea8826d1cbd844f2866c6f2612f9dc60fc69ae8e3bb5b'),('extension-v5b','5bb834997bf642162529f680b1bb94ca4c786a52427c82a3f72f56afaff539bf','e1689e94fc82025297fde6b7753f6134c87bfd10949b66b1f728dc9e6dff70fc')]
groups=defaultdict(list)
for name,pin,reviewpin in inputs:
    folder=base/'packs/r11-reviewed'/name
    assert sha((folder/'catalogue.json').read_bytes())==pin and sha((folder/'review.json').read_bytes())==reviewpin
    data=json.loads((folder/'catalogue.json').read_bytes())
    for row in data['mutations']:
        if row['status']=='READY':groups[row['path'],row['candidate_mutant_sha256']].append(row)
assert sum(map(len,groups.values()))==180 and len(groups)==170
def covered(node,selectors):return any(node==s or node.startswith(s+'[') for s in selectors)
old_ready=[]
for label in ['R0-R8-169-CEF','R11-165-CEF']:
    d=json.loads((base/'bundles'/label/'bundle.json').read_bytes())
    for row in json.loads((base/'bundles'/label/'catalogue.json').read_bytes())['mutations']:
        old_ready.append((label,row,d['prepared_ready_rows'][row['id']]['mutant_sha256']))
prior=defaultdict(list)
for label in ['OWN20-0431127','R10-0431127','R9-0431127','REMAINING-0431127','R9-041-BOUNDARY','SMALL-CONTRACTS-CEF','R11-57-CEF']:
    for r in json.loads((base/'runs'/label/'results.json').read_bytes())['results']:
        prior[r['path'],r['mutant_sha256']].append((label,r))
prepared=[]
aliases=[]
skip=[]
zero=[]
for key,rows in groups.items():
    row=copy.deepcopy(rows[0])
    tests=sorted({n for r in rows for n in r['tests']})
    row['tests']=[n for n in tests if not any(n!=other and covered(n,[other]) for other in tests)]
    row['primary_nodes']=sorted({n for r in rows for n in r['primary_nodes']})
    assert all(r['expected_assertion']==row['expected_assertion'] for r in rows)
    pending=[(label,r) for label,r,pin in old_ready if (r['path'],pin)==key]
    if pending and all(covered(n,pending[0][1]['tests']) for n in row['tests']+row['primary_nodes']):
        skip.append({'id':row['id'],'fulfilled_by_pending_original':pending[0][1]['id'],'pack':pending[0][0],'target_key':key,'reason':'Exact full payload and original named witnesses already selected by pending pack. No new witness or extra trial/credit needed.'})
        continue
    if key in prior or pending:
        zero.append({'id':row['id'],'target_key':key,'prior':[(label,r['id']) for label,r in prior.get(key,[])]+[(label,r['id']) for label,r in pending],'new_primary_witnesses':row['primary_nodes'],'extra_distinct_credit':0,'reason':'Same full fault, but this original row names a different witness not previously executed under that fault; execute only those additional named witnesses.'})
    if len(rows)>1:
        row['same_payload_original_aliases']=[{'id':r['id'],'origin':r['origin'],'tests':r['tests'],'primary_nodes':r['primary_nodes']} for r in rows]
        aliases.append({'canonical':row['id'],'target_key':key,'aliases':row['same_payload_original_aliases'],'extra_distinct_credit':0})
    prepared.append(row)
assert not skip
assert len(prepared)==170 and {r['id'] for r in zero}=={'H4-R11-R8-M51','H4-R11-R8-M54','H4-R11-AMD3-M3','H4-R11-AMD3-M15'}
label='R11-V5-170-CEF'
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
manifest_raw=(archive/'manifest.json').read_bytes()
manifest=json.loads(manifest_raw)
pack={'schema':'h4-pack-v1','pack_id':label,'source_head':manifest['head'],'source_manifest_sha256':sha(manifest_raw),'source_archive_sha256':manifest['archive_sha256'],'mutations':prepared,'reviewed_original_rows':201,'ready_original_rows':180,'held_original_rows':21,'source_reviews':inputs,'fresh_credit':0}
out=base/'packs/r11-v5-170-cef'
out.mkdir()
(out/'catalogue.json').write_text(json.dumps(pack,indent=2)+'\n',encoding='utf-8')
dedup={'status':'ROOT_EXACT_PAYLOAD_AND_NAMED_ORACLE_UNION_REVIEW','ready_original_rows':180,'selected_payload_trials':170,'new_unique_faults':166,'same_payload_alias_groups':aliases,'pending_original_exact_witness_aliases_skipped':skip,'new_named_witness_extensions_zero_extra_credit':zero,'all_201_raw_frozen_rows_preserved':True,'acceptance_complete':False}
(out/'dedup.json').write_text(json.dumps(dedup,indent=2)+'\n',encoding='utf-8')
reference=json.loads((base/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
bundle=base/'bundles'/label
subprocess.run([sys.executable,'-I',str(base/'harness-v2-scratch-only/host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(out/'catalogue.json'),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','h4'],check=True)
data=json.loads((bundle/'bundle.json').read_bytes())
assert len(data['prepared_ready_rows'])==170
for row in prepared:assert data['prepared_ready_rows'][row['id']]['mutant_sha256']==row['candidate_mutant_sha256']
receipt={'status':'PREPARED_NOT_RELEASED_NATIVE_VALIDATION_AND_PEER_REVIEW_PENDING','bundle_sha256':sha((bundle/'bundle.json').read_bytes()),'catalogue_sha256':sha((out/'catalogue.json').read_bytes()),'dedup_sha256':sha((out/'dedup.json').read_bytes()),'ready_original_rows':180,'selected_payload_trials':170,'new_unique_faults':166,'H4_full_acceptance':False,'phase_acceptance':False}
(out/'preparation.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt),flush=True)
