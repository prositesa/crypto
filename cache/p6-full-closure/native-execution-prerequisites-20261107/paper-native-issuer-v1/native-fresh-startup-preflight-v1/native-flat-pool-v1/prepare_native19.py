from pathlib import Path
import ast
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'maker-book-fixture-remedy-v1'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
head=git('rev-parse','HEAD').decode().strip()
assert head=='fbbabbcf0987d0f495ec7d9fba35abb12d6a5e58' and not git('status','--porcelain')
assert not git('diff','b4315687b9ec3ea944dd32f3407f995905d37422','--','src')
commit=json.loads((Q/'SOURCE_COMMIT.json').read_text(encoding='utf-8'))
receipt_path=Q/'PG_MAKER_FBB_RECEIPT.json';pg=json.loads(receipt_path.read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head']==head
files=[]
for arg in commit['next19_args'][1:]:
    file,*nodes=arg.split('::')
    raw=(W/file).read_bytes();assert git('show',head+':'+file)==raw
    tree=ast.parse(raw.decode('utf-8'))
    if nodes:assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==nodes[0] for n in tree.body),arg
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
            names=ast.literal_eval(node.args[0]);assert 'request' not in [s.strip() for s in names.split(',')]
    if file not in [r['path'] for r in files]:
        files.append({'path':file,'sha256':hashlib.sha256(raw).hexdigest()})
job={'status':'CURRENT_PG_GREEN_READY_FOR_ROOT_OFFICIAL_DETACHED_NATIVE_NOT_DISPATCHED_BY_AUTHOR',
     'source':head,'label':'ROOT-FLAT19-FBB-ARM','leg':'A','pytest_args':commit['next19_args'],
     'cases':19,'files':files,'product':'ENTIREsrc exactb431; ONLY one fixture bids keyword changed',
     'prior_native':'b431clean3PASS/1FAIL/18UNRUN receipt5d0500d62e8c444ce4c3509cb9f50a6f4ae527030ed4bb4106c88d149c3558a6',
     'no_replay':'First3 original passes omitted, failed rebate FIRST plus18unrun, ignoredextra5draft excluded',
     'source_proof_sha256':commit['source_proof_sha256'],
     'pregate_receipt':str(receipt_path),'pregate_sha256':hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
     'all_owner_affected_command':pg['printed_affected_command'],
     'limits':'No healthy Source/GENESIS/current/cancel/FULL/ENTRY/default/fullphase acceptance. Root e01 actual funding wire positive now accepted separately; future consumerpositive to author after frozen19 turn.'}
(Q/'NATIVE19_PREPARED.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
print(json.dumps({'path':str(Q/'NATIVE19_PREPARED.json'),
                  'sha256':hashlib.sha256((Q/'NATIVE19_PREPARED.json').read_bytes()).hexdigest(),
                  'source':head,'pregate_sha256':job['pregate_sha256'],'cases':19},indent=2))
