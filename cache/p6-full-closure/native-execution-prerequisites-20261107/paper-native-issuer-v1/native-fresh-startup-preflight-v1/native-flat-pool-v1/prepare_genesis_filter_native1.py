from pathlib import Path
import ast
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'genuine-genesis-positive-v1'/'risk-listing-failure-diagnostic-v1'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
commit=json.loads((Q/'SOURCE_COMMIT.json').read_text(encoding='utf-8'))
head=git('rev-parse','HEAD').decode().strip()
assert head==commit['head'] and not git('status','--porcelain')
path,name=commit['selector'].split('::')
raw=(W/path).read_bytes();assert sha(raw)==commit['test_sha256']
tree=ast.parse(raw.decode('utf-8'))
assert any(isinstance(n,ast.FunctionDef) and n.name==name for n in tree.body)
for node in ast.walk(tree):
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
        assert 'request' not in [s.strip() for s in ast.literal_eval(node.args[0]).split(',')]
rp=Q/'PG_FILTER_DIAG_90E_RECEIPT.json';pg=json.loads(rp.read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert pg['before']['head']==head
job={'status':'CURRENT_DEFAULT_PG_GREEN_LITERAL_VERIFIED_DIAGNOSTIC1_UNRUN',
     'source':head,'label':'ROOT-GENESIS1-DIAG90E-ARM','leg':'A',
     'pytest_args':['-x',commit['selector']],'cases':1,
     'test_sha256':commit['test_sha256'],
     'pregate_sha256':sha(rp.read_bytes()),
     'all_owner_affected_command':pg['printed_affected_command'],
     'source_proof_sha256':commit['source_proof_sha256'],
     'original':'Actual ba5 clean native RED1/0PASS beforeGR1 retained',
     'scope':'ONLY failing genuine positive once with failure-only fixed fields; no22/profile31 replay',
     'oracle':'Same original PaperConfigurationUnavailable rethrown; raw note is DATA/UNKNOWN until interpreted, not native performance or authority',
     'dispatch':'Root official detachedsnapshot only; author launchesnothing'}
(Q/'NATIVE1_PREPARED.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
print(json.dumps({'head':head,'path':str(Q/'NATIVE1_PREPARED.json'),'sha256':sha((Q/'NATIVE1_PREPARED.json').read_bytes()),'pregate_sha256':job['pregate_sha256'],'affected_scope':pg['printed_affected_command']},indent=2))
