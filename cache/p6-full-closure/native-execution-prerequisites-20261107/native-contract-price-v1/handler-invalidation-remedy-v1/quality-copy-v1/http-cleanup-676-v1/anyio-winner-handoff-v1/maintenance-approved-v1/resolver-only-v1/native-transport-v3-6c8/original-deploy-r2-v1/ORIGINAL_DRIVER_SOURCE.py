"""Root capture around the qualified original deploy API; no alternate transport."""
from pathlib import Path
from types import ModuleType
import hashlib
import json
import re
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
HOST_SHA='46b4c5d4c5829b26dda19d8b02f92f875624a378c5bfdbac14ecebaf9c653f63'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
def digest(raw):return hashlib.sha256(raw).hexdigest()
def put(name,raw):
    assert type(raw) is bytes and len(raw)<=3*1048576
    with io(B/name).open('xb') as f:f.write(raw)
    assert io(B/name).read_bytes()==raw
    return digest(raw)
def json_bytes(value):return (json.dumps(value,sort_keys=True,indent=2)+'\n').encode('utf-8')
assert len(sys.argv)==2 and re.fullmatch('[0-9a-f]{64}',sys.argv[1])
release_raw=io(B/'ROOT_DEPLOY_RELEASE_C186.json').read_bytes();assert digest(release_raw)==sys.argv[1]
release=json.loads(release_raw);assert release['host_sha256']==HOST_SHA and release['status']=='RELEASED_UNEXECUTED'
qualification=io(R/'.cache/p6-full-closure/sync-deploy-longpath-20261113/cwd-remedy/ROOT_CLI_QUALIFICATION.json').read_bytes()
assert digest(qualification)==release['cli_qualification_sha256']
assert json.loads(qualification)['status']=='QUALIFIED_ORIGINAL_DEVELOPMENT_DEPLOY_IO_ONLY'
assert Path(__file__)==R/'_wf/codex-01a187fc/run_anyio_original_deploy_c186_once_20261113.py'
assert digest(io(Path(__file__)).read_bytes())==release['driver_sha256']
path=B/'transport_host_c186.py';raw=io(path).read_bytes();assert digest(raw)==HOST_SHA
host=ModuleType('_root_actual_original_deploy');host.__file__=str(path)
exec(compile(raw,str(path),'exec'),host.__dict__)
before=host.bound_inputs(B/'BOUND_TRANSPORT_C186.json',release['binding_sha256'])
names=('ACTUAL_DEPLOY_RESULT_C186.json','ACTUAL_DEPLOY_AFTER_C186.json','ACTUAL_DEPLOY_PREFLIGHT_C186.stdout.bin','ACTUAL_DEPLOY_PREFLIGHT_C186.stderr.bin','JOINED_ENVELOPE_C186.json')
assert all(not io(B/n).exists() for n in (*names,'ACTUAL_DEPLOY_INTENT_C186.json'))
capture={}
state={'source_head':release['source_head'],'one_attempt':True,'action':'DEPLOY_TEN_INPUTS','release_sha256':sys.argv[1],'host_sha256':HOST_SHA,'binding_sha256':release['binding_sha256'],'status':'HOLD','entries_observed':0}
operation_failure=None
print('ORIGINAL_TEN_INPUT_DEPLOY_WAITING_FOR_ORIGINAL_MUTEX',flush=True)
try:
    outcome=host.deploy_once(B/'ROOT_DEPLOY_ACK_C186.json',release['ack_sha256'],release['binding_sha256'],wait_s=3600.0,capture=capture)
    assert type(outcome) is tuple and len(outcome)==2 and type(outcome[0]) is int and type(outcome[1]) is list
    assert all(type(line) is str for line in outcome[1])
    state['exit'],state['original_lines']=outcome
    assert outcome[0]==0,'ORIGINAL_DEPLOY_REFUSED'
    assert host.bound_inputs(B/'BOUND_TRANSPORT_C186.json',release['binding_sha256'])==before
    helper=host.load_helper(before[1])
    joined=host.joined_envelope(helper,json.loads(before[3]),capture['after'])
    assert set(joined['files'])==set(helper.ASSETS) and len(joined['files'])==10
    state['joined_envelope_sha256']=put('JOINED_ENVELOPE_C186.json',json_bytes(joined))
    state['status']='ORIGINAL_TEN_INPUT_DEPLOY_AND_AFTER_IDS_CAPTURED'
except BaseException as failure:
    operation_failure=failure
    state['failure_type']=type(failure).__name__
    state['status']='HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
finally:
    try:
        records=host.capture_records(capture)
        state['entries_observed']=len(records['after'])
        state['after_capture_sha256']=put('ACTUAL_DEPLOY_AFTER_C186.json',json_bytes(records))
        pre=capture.get('preflight')
        if pre is not None:
            assert type(pre.code) is int and type(pre.out) is bytes and type(pre.err) is bytes
            state['preflight_exit']=pre.code
            state['preflight_stdout_sha256']=put('ACTUAL_DEPLOY_PREFLIGHT_C186.stdout.bin',pre.out)
            state['preflight_stderr_sha256']=put('ACTUAL_DEPLOY_PREFLIGHT_C186.stderr.bin',pre.err)
    except BaseException as failure:
        state['capture_failure_type']=type(failure).__name__
        state['status']='HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
        if operation_failure is None:operation_failure=failure
    try:
        state['source_inputs_still_pinned']=host.bound_inputs(B/'BOUND_TRANSPORT_C186.json',release['binding_sha256'])==before
        assert state['source_inputs_still_pinned']
        assert digest(io(Path(__file__)).read_bytes())==release['driver_sha256']
    except BaseException as failure:
        state['source_pin_failure_type']=type(failure).__name__
        state['status']='HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
        if operation_failure is None:operation_failure=failure
    result_sha=put('ACTUAL_DEPLOY_RESULT_C186.json',json_bytes(state))
    print('ACTUAL_DEPLOY_RESULT_SHA256',result_sha,flush=True)
    print(json.dumps(state),flush=True)
if operation_failure is not None:raise operation_failure
