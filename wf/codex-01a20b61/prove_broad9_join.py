"""Bind the reviewed exact static9 source delta into the current P6 carrier."""
from pathlib import Path
import argparse,hashlib,json,subprocess
C=Path('C:/Users/NSDAA/CRYPTO');H='2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6';I='93a66828208d329ad3fa2f8bf377a331674f489a'
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--head',required=True);a=p.parse_args()
def git(*args):return subprocess.check_output(['git','-C',str(a.repo),*args])
def sha(raw):return hashlib.sha256(raw).hexdigest()
assert a.head==H and git('rev-parse','HEAD').decode().strip()==H and git('rev-parse','MERGE_HEAD').decode().strip()==I
A=C/'.cache/integration/p6-phase-join-01a20b61/broad-static-repair-v1'
r=(A/'independent-review-corrected.json').read_bytes();assert sha(r)=='5b3ac76a61bbdcaf60510e18893696cac4204cb80ed99bd39c1453f6d4fce934'
review=json.loads(r);assert review['status']=='ACTUAL_PRODUCT_PIN_SOURCE_CLOSED0_RUNTIME_UNRUN' and review['new_findings']==[] and review['head']==I
raw=(A/'SOURCE-GUARD.json').read_bytes();assert sha(raw)=='5b7714b58aa4eccbd26f8b22b92c20a7598c3cd8037ae8bf349891ddec06cb86'
pins=json.loads(raw)['files'];docs={'docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md'}
assert set(git('diff','--cached','--name-only',H).decode().splitlines())==set(pins)|docs
assert not git('ls-files','-u') and set(git('diff','--name-only').decode().splitlines())<=docs
for path,row in pins.items():
 b=git('show',I+':'+path);assert sha(b)==row['after_sha256'] and (a.repo/path).read_bytes()==git('show',':'+path)==b
proof={'status':'EXACT_REVIEWED_BROAD_STATIC9_ORDINARY_JOIN','prior':H,'incoming':I,'files':pins,'all_other_source_tests_held':True,'runtime_native_whole_phase_accepted':False}
o=C/'.cache/integration/p6-phase-join-01a20b61/coherent-broad9-join-v1';o.mkdir(parents=True,exist_ok=True);p=o/'SOURCE-PROOF.json';raw=(json.dumps(proof,indent=2,sort_keys=True)+'\n').encode()
if p.exists():assert json.loads(p.read_bytes())==proof;raw=p.read_bytes()
else:p.write_bytes(raw)
print(json.dumps({'status':proof['status'],'sha256':sha(raw)}))
