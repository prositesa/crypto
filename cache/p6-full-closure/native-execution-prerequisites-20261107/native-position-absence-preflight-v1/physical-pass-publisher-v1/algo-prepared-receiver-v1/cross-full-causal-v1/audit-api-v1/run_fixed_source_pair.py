"""Root-released official x86 pair: original positive first, causal negative second."""
from pathlib import Path
import subprocess
import hashlib
import json
from datetime import datetime, timezone

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
HEAD='ecb37b90aced5073879c9e0363824428fd0643e0'
LABEL='SOURCE-CHILD-FIX-ecb37-DE21'
RUNNER=ROOT/'_wf/claude-85437152/run_with_receipt.py'
PG=ROOT/'_wf/claude-85437152/pregate.py'
TEST='tests/unit/service/test_native_recon_algo_receiver.py'
SELECTORS=[
    TEST+'::test_actual_native_sql_and_source_task_retain_pending_debt_until_physical_completion[chain-none]',
    TEST+'::test_actual_native_child_replay_refuses_a_source_read_from_an_earlier_full_interval',
]

def sha(data): return hashlib.sha256(data).hexdigest()
def git(*args): return subprocess.check_output(['git','-C',str(WT),*args]).decode('utf-8').strip()
def ident():
    return {
        'head':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}'),
        'index_sha256':sha(git('ls-files','-s').encode()),'status':git('status','--porcelain=v1'),
        'merge_base':git('merge-base','origin/main','HEAD'),
        'tool_sha256':sha(PG.read_bytes()),'runner_sha256':sha(RUNNER.read_bytes()),
        'plans':{p:sha((ROOT/p).read_bytes()) for p in json.loads((Q/'PG_INTERVAL_FIX_RECEIPT.json').read_text(encoding='utf-8'))['after']['plans']},
    }

pg=json.loads((Q/'PG_INTERVAL_FIX_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
review_path=Q/'INDEPENDENT_ROOT_INTERVAL_FIX_REVIEW.json'
review=json.loads(review_path.read_text(encoding='utf-8'))
assert review['status']=='CLOSED0_FIXED_DELTA_SOURCE_ONLY' and review['source']==HEAD
before=ident()
assert before==pg['after'] and before['head']==HEAD and not before['status'],before
assert not (WT/'.cache/linux-gate'/LABEL).exists(), 'Existing official run must never be replayed/overwritten'
assert not (ROOT/'.cache/integration/receipts'/(LABEL+'.json')).exists()
command=['C:/Python314/python.exe','-I',str(RUNNER),str(WT),LABEL,'pytest','--leg','A','--label',LABEL,'--',*SELECTORS,'-x']
record={'utc':datetime.now(timezone.utc).isoformat(),'root_release':'Root explicit Source156 official x86 native pair after current defaultPG, Root Docker turn/Claude1slot; no product remedy authorized absent actual cause.','before':before,'command':command,'selectors_in_order':SELECTORS,'maxfail':'-x stops if required positive cannot pass; such result never measures crossFULL cause.','pregate_receipt_sha256':sha((Q/'PG_INTERVAL_FIX_RECEIPT.json').read_bytes())}
(Q/'PAIR_FIX_DISPATCH.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
result=subprocess.run(command,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False)
(Q/'PAIR_FIX_OFFICIAL_WRAPPER.log').write_bytes(result.stdout)
after=ident()
receipt_path=ROOT/'.cache/integration/receipts'/(LABEL+'.json')
receipt=json.loads(receipt_path.read_text(encoding='utf-8')) if receipt_path.is_file() else None
record.update({'after':after,'exit':result.returncode,'current_input_identity':'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' if before==after else 'IDENTITY_UNQUALIFIED','official_receipt_path':str(receipt_path),'official_receipt_sha256':sha(receipt_path.read_bytes()) if receipt else None,'official_receipt':receipt,'wrapper_log_sha256':sha(result.stdout),'grade':'ACTUAL_OFFICIAL_NATIVE_RESULT_REQUIRES_RAW_POSITIVE_AND_SUBJECT_DISPOSITION_NO_PHASE_ACCEPTANCE'})
(Q/'PAIR_FIX_RESULT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
print(result.stdout.decode('utf-8',errors='replace'))
print('PAIR_FIX_INPUT_IDENTITY',record['current_input_identity'])
raise SystemExit(result.returncode if result.returncode else (0 if before==after and receipt and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' else 1))
