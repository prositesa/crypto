"""Root-released healthy original Source first, then all29 affected class replacements."""
from pathlib import Path
import subprocess
import hashlib
import json
from datetime import datetime, timezone

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
HEAD='d8628f1846e575566f3770a601e36cfd61bbf7f0'
LABEL='SOURCE-CLASS29-d8628'
RUNNER=ROOT/'_wf/claude-85437152/run_with_receipt.py'
PG=ROOT/'_wf/claude-85437152/pregate.py'
TEST='tests/unit/service/test_native_recon_algo_receiver.py'
SELECTORS=[
    TEST+'::test_actual_native_sql_and_source_task_retain_pending_debt_until_physical_completion[chain-none]',
    TEST+'::test_original_native_source_refuses_class_replaced_fill_capture_before_any_authority',
]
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
pg=json.loads((Q/'PG_RECEIPT.json').read_text(encoding='utf-8'))
review_path=Q/'ROOT_REVIEW.json'
review=json.loads(review_path.read_text(encoding='utf-8'))
proof=json.loads((Q/'PROOF.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert review['status']=='CLOSED0_SOURCE_ORIGINAL_FUNCTIONS_FIXED_DELTA' and review['source']==HEAD
assert proof['original_expected_operand_count']==29 and len(proof['meaningful_source_selectors'])==29
assert proof['source_after_sha256']==sha((WT/'src/trader/sys/service/recon_runtime.py').read_bytes())
assert proof['test_after_sha256']==sha((WT/TEST).read_bytes())
before=ident(pg['after']['plans'])
assert before==pg['after'] and before['head']==HEAD and not before['status']
assert not (WT/'.cache/linux-gate'/LABEL).exists()
assert not (ROOT/'.cache/integration/receipts'/(LABEL+'.json')).exists()
command=['C:/Python314/python.exe','-I',str(RUNNER),str(WT),LABEL,
         'pytest','--leg','A','--label',LABEL,'--',*SELECTORS,'-x']
record={
    'utc':datetime.now(timezone.utc).isoformat(),
    'root_release':'Root exact d862 fixed-delta ACK +currentPG: genuine healthy SourceSQL chain-none first, then29originalclassguard negatives; ONE x86slot, -x, no115replay.',
    'before':before,'command':command,'literal_selectors_in_order':SELECTORS,
    'literal_expected_cases':30,'actual_count_required':True,
    'source_proof_sha256':sha((Q/'PROOF.json').read_bytes()),
    'current_pregate_receipt_sha256':sha((Q/'PG_RECEIPT.json').read_bytes()),
    'independent_review_sha256':sha(review_path.read_bytes()),
}
(Q/'DISPATCH.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
result=subprocess.run(command,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False)
(Q/'WRAPPER.log').write_bytes(result.stdout)
after=ident(pg['after']['plans'])
receipt_path=ROOT/'.cache/integration/receipts'/(LABEL+'.json')
receipt=json.loads(receipt_path.read_text(encoding='utf-8')) if receipt_path.is_file() else None
record.update({
    'after':after,'exit':result.returncode,
    'current_input_identity':'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' if before==after else 'IDENTITY_UNQUALIFIED',
    'official_receipt_path':str(receipt_path),
    'official_receipt_sha256':sha(receipt_path.read_bytes()) if receipt else None,
    'official_receipt':receipt,'wrapper_log_sha256':sha(result.stdout),
    'grade':'ACTUAL_NATIVE_FOCUSED_SOURCE_BINDING_RESULT_NOT_WHOLE_SOURCE_OR_PHASE_ACCEPTANCE',
})
(Q/'RESULT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
print(result.stdout.decode('utf-8',errors='replace'))
print('CLASS_INPUT_IDENTITY',record['current_input_identity'])
raise SystemExit(result.returncode if result.returncode else
                 (0 if before==after and receipt and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' else 1))
