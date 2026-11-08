from pathlib import Path
import ast
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'genuine-genesis-positive-v1'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
head=git('rev-parse','HEAD').decode().strip()
assert head=='ba5f48129be48082faf68f4046a74893076edeee' and not git('status','--porcelain')
commit=json.loads((Q/'SOURCE_COMMIT.json').read_text(encoding='utf-8'))
selector=commit['selector'];path,name=selector.split('::');raw=(W/path).read_bytes()
assert hashlib.sha256(raw).hexdigest()==commit['test_sha256']
assert git('show',head+':'+path)==raw
tree=ast.parse(raw.decode('utf-8'))
target=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
assert not target.decorator_list
rp=Q/'PG_GENESIS_BA5_RECEIPT.json';pg=json.loads(rp.read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head']==head
job={'status':'PREPARED_CURRENT_DEFAULT_PG_GREEN_LITERAL_VERIFIED_NATIVE1_UNRUN',
     'source':head,'label':'ROOT-GENESIS1-BA5-ARM','leg':'A','pytest_args':['-x',selector],
     'cases':1,'test_sha256':commit['test_sha256'],
     'pregate_sha256':hashlib.sha256(rp.read_bytes()).hexdigest(),
     'all_owner_affected_command':pg['printed_affected_command'],
     'source_proof_sha256':commit['source_proof_sha256'],
     'no_replay':'None of accepted22 orprofile31 rerun; ONLYnew genuineGR1positive',
     'actual_stack':'Original HTTPX2/WS/SystemClock/calibrate-beforeHub +ownedRISK_LISTING +measuredREST RTT ->Coreloan/closed source/original Runtime-owned Venue transition+sameWriterFULL ->Riskinit',
     'target':'Source trueGENESIS source producer/consumer, original beforeRisk ordering, onepool/unsetleverage/UNRESTORED andphysicalreap, noFakeRoot/sample/actor/READY',
     'not_covered':'Lifetime/current/cancel controls/ENTRY/default/finalPaperClock/fullphase remainOPEN',
     'dispatch':'Root official detached snapshot/wrapper only after source preflight; author launchesnothing'}
(Q/'NATIVE1_PREPARED.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
print(json.dumps({'path':str(Q/'NATIVE1_PREPARED.json'),
                  'sha256':hashlib.sha256((Q/'NATIVE1_PREPARED.json').read_bytes()).hexdigest(),
                  'pregate_sha256':job['pregate_sha256'],'source':head,'cases':1},indent=2))
