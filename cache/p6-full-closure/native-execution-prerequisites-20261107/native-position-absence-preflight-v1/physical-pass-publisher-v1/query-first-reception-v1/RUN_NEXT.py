"""Prepared official QUERY causal pair. Invoke only after explicit Root slot release."""
from pathlib import Path
import subprocess
import hashlib
import json
from datetime import datetime, timezone

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
CLASS=ROOT/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1/cross-full-causal-v1/audit-api-v1/class-capture-fence-v1'
HEAD='d8628f1846e575566f3770a601e36cfd61bbf7f0'
LABEL='SOURCE-QUERY-FIRST-d8628'
RUNNER=ROOT/'_wf/claude-85437152/run_with_receipt.py'
PG=ROOT/'_wf/claude-85437152/pregate.py'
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
proposal=json.loads((Q/'NATIVE_SCOPE.json').read_text(encoding='utf-8'))
pg=json.loads((CLASS/'PG_RECEIPT.json').read_text(encoding='utf-8'))
qualified=json.loads((CLASS/'RESULT.json').read_text(encoding='utf-8'))
selected_inputs=json.loads((Q/'NEXT_INPUTS.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert qualified['exit']==0 and qualified['official_receipt']['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert proposal['head']==HEAD and proposal['scope_cases']==2
assert proposal['test_sha256']==sha((WT/'tests/unit/service/test_native_recon_adoption.py').read_bytes())
assert selected_inputs['head']==HEAD
assert not selected_inputs['source29_attribute_or_dict_shadow_writes']
assert not selected_inputs['source29_class_or_bound_operation_wrappers']
assert all(sha((WT/path).read_bytes())==digest for path,digest in selected_inputs['input_file_sha256'].items())
before=ident(pg['after']['plans'])
assert before==pg['after']==qualified['after'] and before['head']==HEAD and not before['status']
assert not (WT/'.cache/linux-gate'/LABEL).exists()
assert not (ROOT/'.cache/integration/receipts'/(LABEL+'.json')).exists()
command=['C:/Python314/python.exe','-I',str(RUNNER),str(WT),LABEL,
         'pytest','--leg','A','--label',LABEL,'--',*proposal['literal_selectors_in_order'],'-x']
record={
    'utc':datetime.now(timezone.utc).isoformat(),'before':before,'command':command,
    'literal_selectors_in_order':proposal['literal_selectors_in_order'],
    'scope':'Original healthy partial QUERY receiver first; original bound Source early discarded reception/later actualOMS effect second. No new code or grant; cannot infer cause if healthypositive fails.',
    'proposal_sha256':sha((Q/'NATIVE_SCOPE.json').read_bytes()),
    'current_pregate_receipt_sha256':sha((CLASS/'PG_RECEIPT.json').read_bytes()),
    'Source_binding_native_qualification_sha256':sha((CLASS/'RESULT.json').read_bytes()),
    'other86_static_input_qualification_sha256':sha((CLASS/'QUALIFY.json').read_bytes()),
    'selected_transitive_helper_qualification_sha256':sha((Q/'NEXT_INPUTS.json').read_bytes()),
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
    'grade':'ACTUAL_ORIGINAL_QUERY_CAUSAL_RESULT_REQUIRES_RAW_POSITIVE_AND_SUBJECT_DISPOSITION_NO_PHASE_ACCEPTANCE',
})
(Q/'NATIVE_RESULT.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8',newline='\n')
print(result.stdout.decode('utf-8',errors='replace'))
print('QUERY_INPUT_IDENTITY',record['current_input_identity'])
raise SystemExit(result.returncode if result.returncode else
                 (0 if before==after and receipt and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' else 1))
