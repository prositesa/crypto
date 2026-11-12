from pathlib import Path
from datetime import datetime,timezone
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO')
def io(p):
    assert p.is_absolute() and p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
D=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
label='ACTUAL-SI9B-CONTINUITY1D-ARM-A'
N=io(D/label)
F=R/'.claude/worktrees/run-p6-image1d-diag-arm'
run=F/'.cache/linux-gate'/label/'run-0001'
summary=json.loads((run/'summary.json').read_bytes())
receipt_path=R/'.cache/integration/receipts'/(label+'.json')
receipt=json.loads(receipt_path.read_bytes())
outer=json.loads((N/'OUTER_RESULT.json').read_bytes())
assert outer['exit']==0 and outer['source_before_after_held']
assert receipt['exit']==0 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['before']['head']==receipt['after']['head']=='1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea'
assert receipt['before']['tree']==receipt['after']['tree']=='d6c0a47fe1359a09617b5c43b9a33e155cdbc46b'
assert receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING'
assert summary['verdict']=='GREEN' and summary['findings']==[] and summary['complete'] is True
assert summary['pack']['files']==2512 and summary['pack']['refused']=={}
assert set(summary['steps'])=={'snapshot','root-control','snapshot-after'}
assert all(v['exit']==0 for v in summary['steps'].values())
root=summary['root_control']
assert root['case']=='si9b-observe' and root['seconds']==90 and root['reaped'] and root['wait_status']==0
assert root['qualification']=='ROUTE_B_NATIVE_OBSERVATION_ONLY' and root['acceptance_sha256'] is None
assert root['root_uid']==[0,0,0] and root['machine']=='aarch64' and root['python_version']=='3.14.8'
assert root['oracle_source_sha256']=='c788d88fc75de6063faf17bfefb5c4235469102e90af7b4389f37647f1d49e7b'
assert root['oracle_assertions']==135 and root['oracle_ast_sha256']=='70b99d093c8a77e5de3b569a56967779d326575c9141ac0cc14b69b676c64257'
assert root['receipt']['outcome']=='OBSERVED'
old=json.loads(io(D/'ACTUAL-SI9B-PREPARE1D-ARM-A/archive/summary.json').read_bytes())['root_control']['receipt']['observation']
now=root['receipt']['observation']
assert old['census']==now['census']
assert old['data'][:5]==now['data'][:5]
assert {k:v for k,v in old.items() if k not in {'data','mem_available_kb'}}=={k:v for k,v in now.items() if k not in {'data','mem_available_kb'}}
assert json.loads((N/'BEFORE.json').read_bytes())==json.loads((N/'AFTER.json').read_bytes())
a=N/'archive'
a.mkdir(exist_ok=False)
hashes={}
for p in [run/'router-pytest-A.log',run/'router-result.json',run/'summary.json',receipt_path]:
    raw=p.read_bytes(); name='receipt.json' if p==receipt_path else p.name
    (a/name).write_bytes(raw)
    hashes[name]={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
result={'status':'ACTUAL_ORIGINAL_O0_CONTINUITY_JOINED_FOR_U1_ONLY','utc':datetime.now(timezone.utc).isoformat(),'head':receipt['before']['head'],'exit':0,'identity':receipt['identity'],'original_O0_sha256':'e15aacdf9a32605f968dc3c1af02464c4418e84ad2cba9a58f5b90720a41a25e','entire_census_exact_original':True,'data_original_ID5_held':True,'data_times_changed_not_adopted_as_identity':True,'owned_record_and_all_original_file_ids_and_public_hashes_exact':True,'no_tar_rehash_no_prepare_no_transfer_no_routeros_no_role_start':True,'source_public2512_before_after_held':True,'native_scope':root['qualification'],'elapsed_ns':root['elapsed_ns'],'artifacts':hashes,'user_destination_absent':'User supplied empty exact file print; copy execution never reported','next':'Release only previous reviewed U1 first copy command; exact destination size then create-stopped import separately','service_malfunction_cause':'UNKNOWN; supout never read/uploaded','full_phase5':'OPEN','full_phase6':'OPEN'}
p=N/'ROOT_ACTUAL_CONTINUITY_RESULT.json'
assert not p.exists()
p.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(result['status'],hashlib.sha256(p.read_bytes()).hexdigest())
