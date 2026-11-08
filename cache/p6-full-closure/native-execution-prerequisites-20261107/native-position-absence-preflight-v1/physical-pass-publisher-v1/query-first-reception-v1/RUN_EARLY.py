import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
HEAD='b31a4cd2c6050544d2e6b5c681a8206f3afa4522'
LABEL='SOURCE-QUERY-EARLY-b31a'
def git(*args):return subprocess.check_output(['git','-C',str(WT),*args]).decode().strip()
def ident(inputs):return {'head':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}'),'status':git('status','--porcelain=v1'),'index':hashlib.sha256(subprocess.check_output(['git','-C',str(WT),'ls-files','--stage'])).hexdigest(),'inputs':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in inputs}}
pg=json.loads((Q/'SUP5_PG_RECEIPT.json').read_text(encoding='utf-8'))
scope=json.loads((Q/'EARLY_SCOPE.json').read_text(encoding='utf-8'))
inputs=json.loads((Q/'EARLY_INPUTS.json').read_text(encoding='utf-8'))
actual=json.loads((Q/'ORAC20_ACTUAL.json').read_text(encoding='utf-8'))
assert actual['exit_code']==0 and actual['clean_unchanged'] and actual['receipt']['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
report_path=WT/'.cache/linux-gate/SOURCE-QUERY-ORAC20-b31a/run-0001/pytest-A.log'
reports=[json.loads(line.split(' ',1)[1])for line in report_path.read_text(encoding='utf-8').splitlines()if line.startswith('LINUX-GATE-RESULT ')]
assert reports[-1]['steps']['pytest-A']['report']['outcomes']=={'passed':20}
assert pg['exit_code']==0 and pg['clean_unchanged']
before=ident(pg['after']['inputs'])
assert before==pg['after']and before['head']==scope['head']==inputs['head']==HEAD and not before['status']
assert not inputs['source29_attribute_or_dict_shadow_writes']and not inputs['source29_class_or_bound_operation_wrappers']
assert all(hashlib.sha256((WT/p).read_bytes()).hexdigest()==digest for p,digest in inputs['input_file_sha256'].items())
assert not (WT/'.cache/linux-gate'/LABEL).exists()
busy=subprocess.check_output(['docker','ps','--format','{{.Image}}']).decode().splitlines()
assert len(busy)<4,busy
command=['C:/Python314/python.exe','-I',str(ROOT/'_wf/claude-85437152/run_with_receipt.py'),str(WT),LABEL,'pytest','--leg','A','--label',LABEL,'--',*scope['literal_selectors_in_order'],'-x']
record={'grade':'ROOT_RELEASED_ORIGINALLY_UNRUN_EARLIEST_AFTER_ACTUAL_POSITIVES','before':before,'command':command,'scope':scope,'helper_qualification_sha256':hashlib.sha256((Q/'EARLY_INPUTS.json').read_bytes()).hexdigest(),'busy':busy,'prior':'f1 supplier28PASS retained; no replayhealthy4/physical5/oldABI1; priorpositivef1RED1/0 retained/earliestUNRUN.'}
(Q/'EARLY_DISPATCH.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
with(Q/'EARLY_WRAPPER.log').open('wb')as log:r=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
after=ident(pg['after']['inputs'])
rp=ROOT/'.cache/integration/receipts'/(LABEL+'.json')
receipt=json.loads(rp.read_text(encoding='utf-8'))if rp.is_file()else None
record.update({'after':after,'exit_code':r.returncode,'clean_unchanged':before==after,'receipt':receipt,'receipt_path':str(rp)})
(Q/'EARLY_ACTUAL.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print((Q/'EARLY_WRAPPER.log').read_text(encoding='utf-8',errors='replace')[-4000:])
assert before==after and receipt and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raise SystemExit(r.returncode)
