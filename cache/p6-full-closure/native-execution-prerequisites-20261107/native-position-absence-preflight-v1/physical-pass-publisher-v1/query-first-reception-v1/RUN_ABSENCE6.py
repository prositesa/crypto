import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime';Q=Path(__file__).parent
HEAD='91558c3b3892a9012acb4912feff776a35f738aa';LABEL='SOURCE-ABSENCE6-91558'
def git(*args):return subprocess.check_output(['git','-C',str(WT),*args]).decode().strip()
def ident(inputs):return {'head':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}'),'status':git('status','--porcelain=v1'),'index':hashlib.sha256(subprocess.check_output(['git','-C',str(WT),'ls-files','--stage'])).hexdigest(),'inputs':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in inputs}}
qualified=json.loads((Q/'ABSENCE6_PG_INPUTS.json').read_text(encoding='utf-8'));scope=json.loads((Q/'ABSENCE6_SCOPE.json').read_text(encoding='utf-8'));helpers=json.loads((Q/'ABSENCE6_HELPERS.json').read_text(encoding='utf-8'))
before=ident(qualified['tool_plans_inputs_unchanged'])
assert before['head']==qualified['head']==scope['head']==helpers['head']==HEAD and before['tree']==qualified['tree']and not before['status']
assert before['inputs']==qualified['tool_plans_inputs_unchanged']
assert git('diff','--name-only',qualified['base'],'HEAD').splitlines()==['docs/HANDOFF.md']
assert not helpers['source29_attribute_or_dict_shadow_writes']and not helpers['source29_class_or_bound_operation_wrappers']
assert all(hashlib.sha256((WT/p).read_bytes()).hexdigest()==v for p,v in helpers['input_file_sha256'].items())
assert not (WT/'.cache/linux-gate'/LABEL).exists()
busy=subprocess.check_output(['docker','ps','--format','{{.Image}}']).decode().splitlines();assert len(busy)<4,busy
command=['C:/Python314/python.exe','-I',str(ROOT/'_wf/claude-85437152/run_with_receipt.py'),str(WT),LABEL,'pytest','--leg','A','--label',LABEL,'--',*scope['literal_selectors_in_order'],'-x']
record={'grade':'ACTUAL_ORIGINAL_ABSENCE_CONSUMER_CAUSAL_NO_PRODUCT_PATCH_BEFORE_CAUSE','before':before,'command':command,'scope':scope,'HF_only_PG_qualification_sha256':hashlib.sha256((Q/'ABSENCE6_PG_INPUTS.json').read_bytes()).hexdigest(),'helper_qualification_sha256':hashlib.sha256((Q/'ABSENCE6_HELPERS.json').read_bytes()).hexdigest(),'busy':busy}
(Q/'ABSENCE6_DISPATCH.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
with(Q/'ABSENCE6_WRAPPER.log').open('wb')as log:r=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
after=ident(qualified['tool_plans_inputs_unchanged']);rp=ROOT/'.cache/integration/receipts'/(LABEL+'.json');receipt=json.loads(rp.read_text(encoding='utf-8'))if rp.is_file()else None
record.update({'after':after,'exit_code':r.returncode,'clean_unchanged':before==after,'receipt':receipt,'receipt_path':str(rp)})
(Q/'ABSENCE6_ACTUAL.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print((Q/'ABSENCE6_WRAPPER.log').read_text(encoding='utf-8',errors='replace')[-4500:]);assert before==after and receipt and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED';raise SystemExit(r.returncode)
