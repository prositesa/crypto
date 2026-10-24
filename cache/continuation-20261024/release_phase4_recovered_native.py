from pathlib import Path
import hashlib
import json
import sys
h4=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
sha=lambda b:hashlib.sha256(b).hexdigest()
label=sys.argv[1]
assert label in {'R11-165-SCRATCH','R0-R8-175-SCRATCH','R11-SEMANTIC-42-OBSERVATION'}
pins={'R11-165-SCRATCH':'361c53321eeb98cfc0e1200af7219f84005cfc793678f12498786fa163095060','R0-R8-175-SCRATCH':'de9857437237496eaa4b5510c402afa2b8ff84cbd329de459662d986b60afc5e','R11-SEMANTIC-42-OBSERVATION':'46835bd7ace42e074535a678a23b7006b51d44fdad501e8a41b04e6c77a3e77a'}
runtime=h4/'harness-v3-proposal/mv14-runtime-review.json'
assert sha(runtime.read_bytes())=='f9a941b99a01d60f5cea44758ef92872027ea45e1f4a6023e599fe9a4b9a5c97'
bundle=h4/'bundles'/label
raw=(bundle/'bundle.json').read_bytes()
assert sha(raw)==pins[label]
data=json.loads(raw)
for name,pin in data['harness_sha256'].items():assert sha((bundle/name).read_bytes())==pin
pack=json.loads((bundle/'catalogue.json').read_bytes())
scope='Exact prior165 original payloads/witnesses all UNEXECUTED after baseline-only failure; native source107GREEN independently closed65ea69eb and root baseline-only5f0563 attestation, UNKNOWN host exit retained. Current v3 validates every reused artifact and source/runtime/profile/resource pin, then runs only failed/not-started baseline groups and each unexecuted original mutant. Six prior R9 same faults have different original P9 named witnesses and zero extra distinct payload credit. Current-root old release and two source100 reviews retained, not repeated.'
extra={}
if label.startswith('R0'):
    peer=h4/'packs/r0-r8-reviewed/holds-resolution-v1/mv14-source-assembly-review.json'
    assert sha(peer.read_bytes())=='fdbae82afc65e7838286443834bd0f5c7132d47423a75f2cfdae8e87acd56dee'
    extra['six_source_assembly_peer_sha256']=sha(peer.read_bytes())
    scope='Old169 original payloads and dictionaries preserved, all previously0mutants; add ONLY6 independently approved source-sensitive exact original faults. M3/M4b consume text/graph but syntax must remain valid; no general import/compile bypass. Require actual AR-P04 BROKEN graph and RSK1 random findings, pinned enum/field assertions. Existing33GREEN baselines revalidated/reused and new/failed groups run. Two semantic-sensitive unions and24source mappings/five financial semantic rows not silently included.'
elif label.startswith('R11-SEMANTIC'):
    scope='Root permits observation only of43 original semantic hold obligations as42 complete physical target edits (one G1 alias union), after exact CEF payload/source/original selector and valid baseline contract review d34ba6a9. Forecast classes/messages/traces remain UNOBSERVED. Strict classifier unchanged: unexpected or expected non-assertion call failures stay rawINFRA and zero automatic credit, then later row-specific primary-cause review. No producer/test rewrite, blanket exception acceptance or cached donor result. Source/context structural and fixture-call IO cases retain their actual witness kind.'
    prior=json.loads((h4/'acceptance/first361.json').read_bytes())['kill_table']
    for row in pack['mutations']:
        for accepted in prior:
            if (row['path'],data['prepared_ready_rows'][row['id']]['mutant_sha256'])==(accepted['path'],accepted['mutant_sha256']):
                assert not set(row['primary_nodes'])<=set(accepted['primary_nodes']),'Completed same payload/oracle must not be replayed'
review={'release':'BOUNDED_H4_PACK','bundle_sha256':sha(raw),'source_head':data['source_head'],'ready_rows':len(pack['mutations']),'root_source_review':scope,'v3_native_validation_peer_sha256':sha(runtime.read_bytes()),'H4_full_acceptance':False,'phase_acceptance':False,**extra}
out=bundle/'root-frozen-review.json'
assert not out.exists()
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'label':label,'ready':len(pack['mutations']),'bundle_sha256':sha(raw)}),flush=True)
