import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
HEAD='536511c8c4f2c8cb0967966561a448ceb23b325d'
LABEL='SOURCE-QUERY-EARLY5-5365'
def git(*args):return subprocess.check_output(['git','-C',str(WT),*args]).decode().strip()
def ident(inputs):return {'head':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}'),'status':git('status','--porcelain=v1'),'index':hashlib.sha256(subprocess.check_output(['git','-C',str(WT),'ls-files','--stage'])).hexdigest(),'inputs':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in inputs}}
pg=json.loads((Q/'SUP6_PG_RECEIPT.json').read_text(encoding='utf-8'))
scope=json.loads((Q/'EARLY5_SCOPE.json').read_text(encoding='utf-8'))
inputs=json.loads((Q/'EARLY5_INPUTS.json').read_text(encoding='utf-8'))
assert pg['exit_code']==0 and pg['clean_unchanged']
before=ident(pg['after']['inputs'])
assert before==pg['after']and before['head']==scope['head']==inputs['head']==HEAD and not before['status']
assert not inputs['source29_attribute_or_dict_shadow_writes']and not inputs['source29_class_or_bound_operation_wrappers']
assert all(hashlib.sha256((WT/p).read_bytes()).hexdigest()==digest for p,digest in inputs['input_file_sha256'].items())
assert not (WT/'.cache/linux-gate'/LABEL).exists()
busy=subprocess.check_output(['docker','ps','--format','{{.Image}}']).decode().splitlines()
assert len(busy)<4,busy
command=['C:/Python314/python.exe','-I',str(ROOT/'_wf/claude-85437152/run_with_receipt.py'),str(WT),LABEL,'pytest','--leg','A','--label',LABEL,'--',*scope['literal_selectors_in_order'],'-x']
record={'grade':'ROOT_RELEASED_MEASURED_EARLIEST_REMEDY5_ONLY','before':before,'command':command,'scope':scope,'helper_qualification_sha256':hashlib.sha256((Q/'EARLY5_INPUTS.json').read_bytes()).hexdigest(),'busy':busy,'prior':'f1 supplier28PASS retained; no replayhealthy4/physical5/oldABI1; priorpositivef1RED1/0 retained/earliestUNRUN.'}
(Q/'EARLY5_DISPATCH.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
with(Q/'EARLY5_WRAPPER.log').open('wb')as log:r=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
after=ident(pg['after']['inputs'])
rp=ROOT/'.cache/integration/receipts'/(LABEL+'.json')
receipt=json.loads(rp.read_text(encoding='utf-8'))if rp.is_file()else None
record.update({'after':after,'exit_code':r.returncode,'clean_unchanged':before==after,'receipt':receipt,'receipt_path':str(rp)})
(Q/'EARLY5_ACTUAL.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print((Q/'EARLY5_WRAPPER.log').read_text(encoding='utf-8',errors='replace')[-4000:])
assert before==after and receipt and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raise SystemExit(r.returncode)
