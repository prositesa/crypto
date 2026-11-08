"""Root-released remaining receiver scope; preserve the two actual qualified passes."""
from pathlib import Path
import subprocess
import hashlib
import json
from datetime import datetime, timezone

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
HEAD='ecb37b90aced5073879c9e0363824428fd0643e0'
LABEL='SOURCE-RECEIVER-REST-ecb37'
RUNNER=ROOT/'_wf/claude-85437152/run_with_receipt.py'
PG=ROOT/'_wf/claude-85437152/pregate.py'
TEST='tests/unit/service/test_native_recon_algo_receiver.py'

def sha(data): return hashlib.sha256(data).hexdigest()
def git(*args): return subprocess.check_output(['git','-C',str(WT),*args]).decode('utf-8').strip()
def ident(plans):
    return {
        'head':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}'),
        'index_sha256':sha(git('ls-files','-s').encode()),'status':git('status','--porcelain=v1'),
        'merge_base':git('merge-base','origin/main','HEAD'),
        'tool_sha256':sha(PG.read_bytes()),'runner_sha256':sha(RUNNER.read_bytes()),
        'plans':{p:sha((ROOT/p).read_bytes()) for p in plans},
    }

pg=json.loads((Q/'PG_INTERVAL_FIX_RECEIPT.json').read_text(encoding='utf-8'))
pair=json.loads((Q/'PAIR_FIX_RESULT.json').read_text(encoding='utf-8'))
review_path=Q/'INDEPENDENT_ROOT_INTERVAL_FIX_REVIEW.json'
review=json.loads(review_path.read_text(encoding='utf-8'))
selector_packet=json.loads((Q/'REMAINING_RECEIVER_AST_SELECTORS.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert pair['exit']==0 and pair['official_receipt']['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert review['source']==HEAD and review['status']=='CLOSED0_FIXED_DELTA_SOURCE_ONLY'
assert pair['before']['head']==HEAD
assert selector_packet['test_sha256']==sha((WT/TEST).read_bytes())
exclude=pair['selectors_in_order']
assert len(exclude)==2 and exclude==selector_packet['qualified_exact2']
before=ident(pg['after']['plans'])
assert before==pg['after'] and before['head']==HEAD and not before['status']
assert before==pair['after']
assert not (WT/'.cache/linux-gate'/LABEL).exists()
assert not (ROOT/'.cache/integration/receipts'/(LABEL+'.json')).exists()
command=['C:/Python314/python.exe','-I',str(RUNNER),str(WT),LABEL,
         'pytest','--leg','A','--label',LABEL,'--',TEST,
         '--deselect',exclude[0],'--deselect',exclude[1]]
record={
    'utc':datetime.now(timezone.utc).isoformat(),
    'root_release':'Remaining actual receiver suite, same frozenecb; original assertions retained, exclude exactly2actual qualified passes; one x86 native slot.',
    'command':command,'before':before,'requested_module':TEST,'qualified_exact_deselections':exclude,
    'literal_ast_total':selector_packet['literal_total_cases'],
    'literal_expected_remaining':selector_packet['unrun_expected_remaining'],
    'count_grade':'AST expectation only; actual pytest counts required after execution.',
    'current_pregate_receipt_sha256':sha((Q/'PG_INTERVAL_FIX_RECEIPT.json').read_bytes()),
    'qualified_pair_result_sha256':sha((Q/'PAIR_FIX_RESULT.json').read_bytes()),
    'fixed_delta_review_sha256':sha(review_path.read_bytes()),
}
(Q/'REMAINING_DISPATCH.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
result=subprocess.run(command,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False)
(Q/'REMAINING_OFFICIAL_WRAPPER.log').write_bytes(result.stdout)
after=ident(pg['after']['plans'])
receipt_path=ROOT/'.cache/integration/receipts'/(LABEL+'.json')
receipt=json.loads(receipt_path.read_text(encoding='utf-8')) if receipt_path.is_file() else None
record.update({
    'after':after,'exit':result.returncode,
    'current_input_identity':'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' if before==after else 'IDENTITY_UNQUALIFIED',
    'official_receipt_path':str(receipt_path),
    'official_receipt_sha256':sha(receipt_path.read_bytes()) if receipt else None,
    'official_receipt':receipt,'wrapper_log_sha256':sha(result.stdout),
    'grade':'ACTUAL_OFFICIAL_NATIVE_RESULT_REQUIRES_RAW_COUNTS_NO_WHOLE_SOURCE_OR_PHASE_ACCEPTANCE',
})
(Q/'REMAINING_RESULT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
print(result.stdout.decode('utf-8',errors='replace'))
print('REMAINING_INPUT_IDENTITY',record['current_input_identity'])
raise SystemExit(result.returncode if result.returncode else
                 (0 if before==after and receipt and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' else 1))
