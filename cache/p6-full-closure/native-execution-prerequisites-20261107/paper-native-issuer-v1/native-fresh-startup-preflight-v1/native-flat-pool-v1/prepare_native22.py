from pathlib import Path
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent
SOURCE='b4315687b9ec3ea944dd32f3407f995905d37422'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
assert not git('status','--porcelain')
current=git('rev-parse','HEAD').decode().strip()
assert git('diff','--name-only',SOURCE,current).decode().splitlines()==['docs/HANDOFF.md']
proof=json.loads((Q/'WIP3_SOURCE_PROOF.json').read_text(encoding='utf-8'))
tests=proof['new_cases']
for row in tests:
    raw=git('show',SOURCE+':'+row['path'])
    assert raw==(W/row['path']).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==row['sha256']
for row in proof['files']:
    assert git('show',SOURCE+':'+row['path'])==(W/row['path']).read_bytes()
assert sum(row['cases'] for row in tests)==22
receipt=Q/'PG_NATIVE_FLAT_B431_RECEIPT.json'
pg=json.loads(receipt.read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
job={'status':'PREPARED_LITERAL_SOURCE_VALIDATED_NOT_DISPATCHED',
     'owner':'E11 same149; Root coordinates official router wrapper/detached source snapshot',
     'source':SOURCE,'doc_only_carrier':current,
     'worktree':str(W),'requested_label':'ROOT-FLAT22-B431-ARM','leg':'A',
     'pytest_args':['-x',*[row['path'] for row in tests]],'case_count':22,
     'tests':tests,'source_proof_sha256':hashlib.sha256((Q/'WIP3_SOURCE_PROOF.json').read_bytes()).hexdigest(),
     'pregate_receipt':str(receipt),'pregate_receipt_sha256':hashlib.sha256(receipt.read_bytes()).hexdigest(),
     'literal_selectors':'Original frozen AST functions/decorators validated; reserved request absent; no collection/import used',
     'initial_target':'13 original native-flat arithmetic/DATA cases first, then 9 actual Core/Writer/retained custody refusal cases',
     'not_covered':'Healthy original funding/Source/GR1 positive or native ENTRY/default/full gate; remain OPEN. Ignored extra5 draft not included.',
     'dispatch':'Root official run_with_receipt/router-pytest only; author launches nothing and leaves tracked source/tests frozen'}
(Q/'NATIVE22_PREPARED.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
print(json.dumps({'path':str(Q/'NATIVE22_PREPARED.json'),
                  'sha256':hashlib.sha256((Q/'NATIVE22_PREPARED.json').read_bytes()).hexdigest(),
                  'source':SOURCE,'cases':22,'tests':[{k:r[k] for k in ('path','sha256','cases')} for r in tests]},indent=2))
