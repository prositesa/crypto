"""Prepare only: use unchanged verified scratch-only driver, no Docker/native execution."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
H4=ROOT/'.cache/continuation-20261024/h4-execution'
OUT=H4/'packs/kr12-14-0691'
OUT.mkdir(exist_ok=False)
archive=ROOT/'.cache/continuation-20261024/linux-archives/KR12-FOCUSED-0691ca070'
source=archive/'source'
original=Path(__file__).parent/'mutations-v3/catalogue.json'
pack=json.loads(original.read_text())
accepted_path=H4/'acceptance/first991.json'
accepted=json.loads(accepted_path.read_text())
assert accepted['total_accepted']==991
for row in pack['mutations']:
    duplicates=[old['id'] for old in accepted['kill_table'] if old.get('path')==row['path'] and old.get('base_sha256')==row['base_sha256'] and old.get('mutant_sha256')==row['candidate_mutant_sha256']]
    assert not duplicates,(row['id'],duplicates)
    row['exact_accepted_aliases']=[]
    row['recheck_restored']=True
pack.update(pack_id='KR12-14-0691',execution_release='HOLD_PEER_CATALOGUE_AND_ROOT_RELEASE',accepted_inventory={'path':str(accepted_path),'sha256':hashlib.sha256(accepted_path.read_bytes()).hexdigest(),'count':991},parent_catalogue={'path':str(original),'sha256':hashlib.sha256(original.read_bytes()).hexdigest()})
catalogue=OUT/'catalogue.json'
catalogue.write_text(json.dumps(pack,indent=2,sort_keys=True)+'\n',encoding='utf-8')
driver=H4/'harness-v2-scratch-only'
prior=H4/'bundles/INDEP02-NATIVE-MAPPING-V2/bundle.json'
image=json.loads(prior.read_text())['image_id']
bundle=H4/'bundles/KR12-14-0691'
command=[sys.executable,'-I',str(driver/'host.py'),'prepare','--source',str(source),'--manifest',str(archive/'manifest.json'),'--archive',str(archive/'source.zip'),'--catalogue',str(catalogue),'--bundle-dir',str(bundle),'--image-id',image,'--purpose','h4']
done=subprocess.run(command,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(OUT/'prepare.log').write_bytes(done.stdout)
print(done.stdout.decode('utf-8',errors='replace'))
assert done.returncode==0
record=json.loads((bundle/'bundle.json').read_text())
assert len(record['prepared_ready_rows'])==14
for name in ('common.py','host.py','inner.py','fresh_pytest.py'):
    assert (bundle/name).read_bytes()==(driver/name).read_bytes()
for row in pack['mutations']:
    assert record['prepared_ready_rows'][row['id']]['mutant_sha256']==row['candidate_mutant_sha256']
digest=hashlib.sha256((bundle/'bundle.json').read_bytes()).hexdigest()
run_command=['C:/Python314/python.exe','-I',str(bundle/'host.py'),'run','--bundle',str(bundle),'--bundle-sha256',digest,'--run-dir',str(H4/'runs/KR12-14-0691'),'--per-test-timeout','300','--pack-timeout','7200']
proposal={'status':'SEALED_PREPARED_NOT_EXECUTED_ROOT_RELEASE_REQUIRED','label':'KR12-14-0691','bundle_path':str(bundle),'bundle_sha256':digest,'catalogue_sha256':record['catalogue_sha256'],'source_head':record['source_head'],'source_manifest_sha256':record['source_manifest_sha256'],'image_id':image,'image_provenance':{'path':str(prior),'sha256':hashlib.sha256(prior.read_bytes()).hexdigest()},'harness':'unchanged verified harness-v2-scratch-only','harness_sha256':{name:record['harness_sha256'][name] for name in ('common.py','host.py','inner.py','fresh_pytest.py')},'new_original_mutations':14,'accepted_first991_exact_target_duplicates':0,'native_runs':0,'fresh_kill_credit':0,'restore_recheck':'opt-in True for every row; fresh baseline/mutant/restored child with identical selector/profile/origins/inventory, no reuse feature','release_conditions':['final source native6selectors84PASS (root receipt)','independent14 catalogue/source/oracle review CLOSED','root exact bundle review/release pin'], 'run_command':run_command,'old_v1_v2_v3_catalogues_unchanged':True}
(OUT/'root-frozen-review-proposal.json').write_text(json.dumps(proposal,indent=2,sort_keys=True)+'\n',encoding='utf-8')
(OUT/'launcher-proposal.json').write_text(json.dumps({'label':'KR12-14-0691','status':'DO_NOT_RUN_BEFORE_ROOT_RELEASE','command':run_command},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'proposal':str(OUT/'root-frozen-review-proposal.json'),'proposal_sha256':hashlib.sha256((OUT/'root-frozen-review-proposal.json').read_bytes()).hexdigest(),'bundle_sha256':digest,'catalogue_sha256':record['catalogue_sha256']}))
