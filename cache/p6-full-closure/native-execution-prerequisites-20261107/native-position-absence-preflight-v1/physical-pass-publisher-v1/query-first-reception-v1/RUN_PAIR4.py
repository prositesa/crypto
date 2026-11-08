"""Root released pair only after actual supplier28 PASS on SAME frozen inputs."""
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
HEAD='f1b3ed8141a5bbadcf73e04fb27450127dad56da'
LABEL='SOURCE-QUERY-PAIR-f1b3'
def git(*args):return subprocess.check_output(['git','-C',str(WT),*args]).decode().strip()
def ident(inputs):return {'head':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}'),'status':git('status','--porcelain=v1'),'index':hashlib.sha256(subprocess.check_output(['git','-C',str(WT),'ls-files','--stage'])).hexdigest(),'inputs':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in inputs}}
pg=json.loads((Q/'SUP4_PG_RECEIPT.json').read_text(encoding='utf-8'))
supplier=json.loads((Q/'SUP4_ACTUAL.json').read_text(encoding='utf-8'))
qualification=json.loads((Q/'PAIR4_INPUTS.json').read_text(encoding='utf-8'))
assert supplier['exit_code']==0 and supplier['clean_unchanged'] and supplier['receipt']['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=WT/'.cache/linux-gate/SOURCE-QUERY-SUP28-f1b3/run-0001/pytest-A.log'
reports=[json.loads(l.split(' ',1)[1])for l in raw.read_text(encoding='utf-8').splitlines()if l.startswith('LINUX-GATE-RESULT ')]
assert reports[-1]['steps']['pytest-A']['report']['outcomes']=={'passed':28}
assert pg['exit_code']==0 and pg['clean_unchanged']
before=ident(pg['after']['inputs'])
assert before==pg['after']==supplier['after'] and before['head']==HEAD and not before['status']
assert qualification['head']==HEAD and qualification['no_source29_shadow_or_wrapper']
assert all(hashlib.sha256((WT/p).read_bytes()).hexdigest()==digest for p,digest in qualification['all_input_file_sha256'].items())
assert all(hashlib.sha256((WT/p).read_bytes()).hexdigest()==digest for p,digest in qualification['original_products_held'].items())
assert not (WT/'.cache/linux-gate'/LABEL).exists()
busy=subprocess.check_output(['docker','ps','--format','{{.Image}}']).decode().splitlines()
assert len(busy)<4,busy
command=['C:/Python314/python.exe','-I',str(ROOT/'_wf/claude-85437152/run_with_receipt.py'),str(WT),LABEL,'pytest','--leg','A','--label',LABEL,'--',*qualification['literal_selectors_in_order'],'-x']
record={'grade':'ORIGINAL_NATIVE_QUERY_ADOPTION_POSITIVE_THEN_EARLIEST_CAUSAL','before':before,'command':command,'qualification_sha256':hashlib.sha256((Q/'PAIR4_INPUTS.json').read_bytes()).hexdigest(),'actual28_packet_sha256':hashlib.sha256((Q/'SUP4_ACTUAL.json').read_bytes()).hexdigest(),'busy':busy}
(Q/'PAIR4_DISPATCH.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
with (Q/'PAIR4_WRAPPER.log').open('wb')as log:r=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
after=ident(pg['after']['inputs'])
rp=ROOT/'.cache/integration/receipts'/(LABEL+'.json')
receipt=json.loads(rp.read_text(encoding='utf-8'))if rp.is_file()else None
record.update({'after':after,'exit_code':r.returncode,'clean_unchanged':before==after,'receipt':receipt,'receipt_path':str(rp)})
(Q/'PAIR4_ACTUAL.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print((Q/'PAIR4_WRAPPER.log').read_text(encoding='utf-8',errors='replace')[-4000:])
assert before==after and receipt and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raise SystemExit(r.returncode)
