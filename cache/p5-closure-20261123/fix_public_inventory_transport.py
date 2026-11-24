"""Pin deployment to the exact Git/canonical inventory bytes without changing its data."""
import hashlib
import json
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parents[2]
repo=root/'.cache/market-data-recorder-20261124'
canonical=Path('C:/Users/NSDAA/CRYPTO')
area=canonical/'.cache/integration/public-market-20261124'
pin=area/'pinned-market-symbols.json'
working=(repo/'deploy/router/market-symbols.json').read_bytes()
git_blob=subprocess.check_output(['git','-C',str(repo),'show','db4d48172adea5fafade6759c9444dd6ffac853c:deploy/router/market-symbols.json'])
body=pin.read_bytes()
assert git_blob==body and working.replace(b'\r\n',b'\n')==body
assert hashlib.sha256(body).hexdigest()=='2f1619213f68929562259cf6fda644d6844b9cea289bf75f596a72e30d219120'
seed=area/'DIAG-PUBLIC-PLAN-a755/aggTrades-plan.json'
assert json.loads(seed.read_bytes())['inventory_sha256']==hashlib.sha256(body).hexdigest()
files={}
for filename in ['manifest.public.pending.json','deployment-preparation.json']:
    path=area/filename
    before=path.read_bytes()
    backup=path.with_name(filename+'.before-inventory-byte-fix')
    assert not backup.exists()
    backup.write_bytes(before)
    document=json.loads(before)
    rows=document['entries']
    matches=[item for item in rows if item['name']=='market_symbols']
    assert len(matches)==1 and matches[0]['src']=='repo/deploy/router/market-symbols.json'
    matches[0]['src']='cache/integration/public-market-20261124/pinned-market-symbols.json'
    assert path.read_bytes()==before
    path.write_text(json.dumps(document,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    files[filename]={'before_sha256':hashlib.sha256(before).hexdigest(),'after_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
plan_path=area/'deployment-preparation.json'
document=json.loads(plan_path.read_bytes())
document['pending_manifest_sha256']=hashlib.sha256((area/'manifest.public.pending.json').read_bytes()).hexdigest()
document['inventory_transport']='Exact canonical pinned bytes equal qualified Git blob; physical Windows checkout is CRLF-only variant, original left unchanged'
plan_path.write_text(json.dumps(document,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
proof={'decision':'PINNED-INVENTORY-BYTE-TRANSPORT-20261124','source_head':'db4d48172adea5fafade6759c9444dd6ffac853c','canonical_pin_sha256':hashlib.sha256(body).hexdigest(),'working_sha256':hashlib.sha256(working).hexdigest(),'git_blob_equals_pin':True,'only_CRLF_difference':True,'parsed_objects_identical':json.loads(working)==json.loads(body),'symbols_identical':json.loads(working)['symbols']==json.loads(body)['symbols'],'seed_sha256':hashlib.sha256(seed.read_bytes()).hexdigest(),'seed_inventory_anchor_matches':True,'prepared_files':files,'source_or_frozen_tree_modified':False,'provider_requests':0,'router_write':False}
path=area/'inventory-byte-transport-proof.json'
assert not path.exists()
path.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print('Prepared inventory now uses exact Git/pinned2f161921 bytes; originalsourceandseedunchanged; zeroproviderrequests')
