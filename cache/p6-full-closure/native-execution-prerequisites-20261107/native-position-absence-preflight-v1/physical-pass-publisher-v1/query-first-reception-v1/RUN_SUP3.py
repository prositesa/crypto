"""Root-released original supplier28; one official x86 slot, healthy4 first."""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
HEAD='421305441e56e6b3245aad69ae9fe861f9e33cde'
LABEL='SOURCE-QUERY-SUP28-42130'
def git(*args):return subprocess.check_output(['git','-C',str(WT),*args]).decode('utf-8').strip()
def ident(inputs):return {'head':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}'),'status':git('status','--porcelain=v1'),'index':hashlib.sha256(subprocess.check_output(['git','-C',str(WT),'ls-files','--stage'])).hexdigest(),'inputs':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in inputs}}
pg=json.loads((Q/'SUP3_PG_RECEIPT.json').read_text(encoding='utf-8'))
scope=json.loads((Q/'SUP3_NATIVE_SCOPE.json').read_text(encoding='utf-8'))
assert pg['exit_code']==0 and pg['clean_unchanged']
before=ident(pg['after']['inputs'])
assert before==pg['after'] and before['head']==HEAD and not before['status']
assert scope['head']==HEAD and scope['test_sha256']==hashlib.sha256((WT/'tests/unit/execution/test_ownership_supplier.py').read_bytes()).hexdigest()
assert not (WT/'.cache/linux-gate'/LABEL).exists()
busy=subprocess.check_output(['docker','ps','--format','{{.Image}}']).decode().splitlines()
assert len(busy)<4, busy
command=['C:/Python314/python.exe','-I',str(ROOT/'_wf/claude-85437152/run_with_receipt.py'),str(WT),LABEL,'pytest','--leg','A','--label',LABEL,'--',*[r['selector']for r in scope['ordered_nodes']],'-x']
record={'grade':'ACTUAL_NATIVE_COMPONENT_SCOPE_ONLY','Root_release':'28 healthy4FIRST/-x ONEslot; review concurrent; no wholephase', 'before':before,'command':command,'literal_scope':scope,'busy_container_images':busy}
(Q/'SUP3_DISPATCH.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
with (Q/'SUP3_WRAPPER.log').open('wb')as log:r=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
after=ident(pg['after']['inputs'])
receipt_path=ROOT/'.cache/integration/receipts'/(LABEL+'.json')
receipt=json.loads(receipt_path.read_text(encoding='utf-8'))if receipt_path.is_file()else None
record.update({'after':after,'exit_code':r.returncode,'clean_unchanged':before==after,'receipt':receipt,'receipt_path':str(receipt_path)})
(Q/'SUP3_ACTUAL.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print((Q/'SUP3_WRAPPER.log').read_text(encoding='utf-8',errors='replace')[-4000:])
assert before==after and receipt and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raise SystemExit(r.returncode)
