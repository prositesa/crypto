from pathlib import Path
from collections import defaultdict
import copy
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO')
h4=root/'.cache/continuation-20261024/h4-execution'
sha=lambda b:hashlib.sha256(b).hexdigest()
folder=h4/'packs/r11-semantic-observation-v1'
assert sha((folder/'proposal.json').read_bytes())=='6b8abd71ed852d6b5774615b177bb12463f2013f0e112b8bd76baa7760453b1c'
assert sha((folder/'review.json').read_bytes())=='d34ba6a9107224c86e1e4a2f6076d89384198ad82e2c1419329338b300642760'
data=json.loads((folder/'proposal.json').read_bytes())
groups=defaultdict(list)
for row in data['mutations']:groups[row['path'],row['candidate_mutant_sha256']].append(row)
assert sum(map(len,groups.values()))==43
rows=[]
aliases=[]
for key,origins in groups.items():
    row=copy.deepcopy(origins[0])
    row.update(status='READY',description='Observe original '+row['origin']['id']+' under its unchanged named contract; strict automatic exception credit stays disabled',requirement='Original Phase4 H4 reapplication: valid pristine baseline, exact mutation and native named failure/restore; semantics qualified only by later independent per-row cause review',disposition='NATIVE_OBSERVATION_ONLY_NOT_A_STRICT_KILL_PROMOTION. All exception class/message/trace forecasts remain unobserved. Preserve raw automatic result including INFRA; no arbitrary exception credit.',expected_assertion={'any_message_contains':[]},target_kind='python_module',native_observation_only=True)
    selectors=sorted({n for r in origins for n in r['tests']})
    row['tests']=[n for n in selectors if not any(n!=s and n.startswith(s+'[') for s in selectors)]
    row['primary_nodes']=sorted({n for r in origins for n in r['primary_nodes']})
    row['same_payload_original_aliases']=[{'id':r['id'],'origin':r['origin'],'tests':r['tests'],'primary_nodes':r['primary_nodes'],'forecast':r['forecast']} for r in origins]
    if len(origins)>1:aliases.append({'canonical':row['id'],'original_ids':[r['id'] for r in origins],'target_key':key,'extra_distinct_credit':0})
    rows.append(row)
label=f'R11-SEMANTIC-{len(rows)}-OBSERVATION'
archive=root/'.cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY'
manifest_raw=(archive/'manifest.json').read_bytes()
manifest=json.loads(manifest_raw)
pack={'schema':'h4-pack-v1','pack_id':label,'source_head':manifest['head'],'source_manifest_sha256':sha(manifest_raw),'source_archive_sha256':manifest['archive_sha256'],'mutations':rows,'observation_only':True,'fresh_credit':0,'original_semantic_obligations':43,'aliases':aliases}
out=h4/'packs'/label.lower()
out.mkdir()
(out/'catalogue.json').write_text(json.dumps(pack,indent=2)+'\n',encoding='utf-8')
reference=json.loads((h4/'bundles/R0-R8-169-CEF/bundle.json').read_bytes())
bundle=h4/'bundles'/label
subprocess.run([sys.executable,'-I',str(h4/'harness-v3-proposal/host.py'),'prepare','--source',str(archive/'source'),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(out/'catalogue.json'),'--bundle-dir',str(bundle),'--image-id',reference['image_id'],'--purpose','h4','--baseline-reuse-index',str(h4/'harness-v3-proposal/reuse-r0-r11/baseline-reuse-index.json')],check=True)
record={'status':'PREPARED_OBSERVATION_ONLY_NOT_RELEASED','label':label,'bundle_sha256':sha((bundle/'bundle.json').read_bytes()),'selected_trials':len(rows),'original_obligations':43,'collapsed_aliases':aliases,'raw_exception_acceptance_changed':False,'phase_acceptance':False}
(out/'preparation.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
