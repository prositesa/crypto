"""Pin native selection/catalogue to the final committed archive, without execution."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
EVIDENCE=Path(__file__).parent
OUT=EVIDENCE/'final-source'
OUT.mkdir(exist_ok=False)
archive=ROOT/'.cache/continuation-20261024/linux-archives/KR12-FOCUSED-0691ca070'
manifest_path=archive/'manifest.json'
manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
snapshot=json.loads((EVIDENCE/'api-r5/receipt.json').read_text())
for path,pin in snapshot['pins'].items():
    assert manifest['files'][path]==pin,path
    assert hashlib.sha256((archive/'source'/path).read_bytes()).hexdigest()==pin,path
selection=EVIDENCE/'api-r5/native-selection.json'
catalogue_path=EVIDENCE/'mutations-v3/catalogue-proposed.json'
catalogue=json.loads(catalogue_path.read_text())
for row in catalogue['mutations']:
    assert manifest['files'][row['path']]==row['base_sha256'],row['id']
    testpath=row['primary_nodes'][0].split('::')[0]
    assert manifest['files'][testpath]==row['primary_causal_review']['file_sha256'],row['id']
catalogue.update(source_head=manifest['head'],source_binding='EXACT_COMMITTED_ARCHIVE_1260',source_manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),source_archive_sha256=manifest['archive_sha256'],source_archive_path=str(archive),execution_release='HOLD_INDEPENDENT_CATALOGUE_REVIEW_AND_NATIVE_BASELINE')
bound=EVIDENCE/'mutations-v3/catalogue.json'
assert not bound.exists()
bound.write_text(json.dumps(catalogue,indent=2,sort_keys=True)+'\n',encoding='utf-8')
record={'status':'FROZEN_SOURCE_REVIEW_CLOSED_NATIVE_PENDING','source_head':manifest['head'],'source_archive':str(archive),'source_files':len(manifest['files']),'archive_sha256':manifest['archive_sha256'],'manifest_sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest(),'owned13pins':snapshot['pins'],'native_selection':{'path':str(selection),'sha256':hashlib.sha256(selection.read_bytes()).hexdigest(),'selectors':json.loads(selection.read_text())},'mutation_catalogue':{'path':str(bound),'sha256':hashlib.sha256(bound.read_bytes()).hexdigest(),'original_obligations':14,'new_candidates':14,'exact_accepted_aliases':0,'fresh_kill_credit':0,'old_unaccepted_mapping_correction':catalogue['mapping_correction']},'reviews':{'api_r3_two_boundary_fixes':'418341cef0d77f1c966f4b714fc5e6bb05531fba3b868fc66928f526363e826b','activation_r4':'0ed89c (full receipt retained in peer directory)','final_r5':'edee578d27a0870c823f164438e8fad66da7e18dd700929efe37fb83f3e025ba'},'limits':['financial activation only; no new repository slot/admission/configuration rights','driver operates existing native configured state slots','external mail delivery remains injected fixed-template port, KR15/P17 owner','old Windows focused proofs remain historical source pins; native final selection pending','full Phase4/task gate acceptance not claimed']}
target=OUT/'receipt.json'
target.write_text(json.dumps(record,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(target),'receipt_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'selection_sha256':record['native_selection']['sha256'],'catalogue_sha256':record['mutation_catalogue']['sha256'],'manifest_sha256':record['manifest_sha256']}))
