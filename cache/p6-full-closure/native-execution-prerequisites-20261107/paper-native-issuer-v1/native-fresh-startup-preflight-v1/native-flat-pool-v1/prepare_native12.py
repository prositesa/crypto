from pathlib import Path
import ast
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'mixed-policy-fixture-remedy-v1'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
head=git('rev-parse','HEAD').decode().strip()
assert head=='940a3edd45369470cb6190a81b5056c604e79cdb' and not git('status','--porcelain')
commit=json.loads((Q/'SOURCE_COMMIT.json').read_text(encoding='utf-8'))
rp=Q/'PG_MIXED_940_RECEIPT.json';pg=json.loads(rp.read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
files=[]
for selector in commit['next12_args'][1:]:
    path,*nodes=selector.split('::');raw=(W/path).read_bytes()
    assert git('show',head+':'+path)==raw
    tree=ast.parse(raw.decode('utf-8'))
    if nodes:assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==nodes[0] for n in tree.body)
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
            assert 'request' not in [s.strip() for s in ast.literal_eval(node.args[0]).split(',')]
    if path not in [r['path'] for r in files]:files.append({'path':path,'sha256':hashlib.sha256(raw).hexdigest()})
job={'status':'READY_SOURCE_FROZEN_CURRENT_DEFAULT_PG_GREEN_NOT_DISPATCHED_BY_AUTHOR',
     'source':head,'label':'ROOT-FLAT12-940-ARM','leg':'A','pytest_args':commit['next12_args'],
     'cases':12,'files':files,'retained_native':'10distinctPASS (b4313 +fbb7); not repeated',
     'order':'Actual failedmixed FIRST then11unrunONLY; no ignoredextra5 or newpositive draft included',
     'pregate_sha256':hashlib.sha256(rp.read_bytes()).hexdigest(),
     'all_owner_affected_command':pg['printed_affected_command'],
     'source_proof_sha256':commit['source_proof_sha256'],
     'dependency':'ordinarya48 healthyfundingproducer (allprodexacte01) +targetfixture only; no productfix',
     'limits':'Actualhealthy ownSource/GR1/current/cancel/FULL+ENTRY/default/wholeacceptance stillOPEN'}
(Q/'NATIVE12_PREPARED.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
print(json.dumps({'path':str(Q/'NATIVE12_PREPARED.json'),
                  'sha256':hashlib.sha256((Q/'NATIVE12_PREPARED.json').read_bytes()).hexdigest(),
                  'source':head,'pregate_sha256':job['pregate_sha256'],'cases':12},indent=2))
