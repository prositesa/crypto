"""Root capture around the qualified original deploy API; no alternate transport."""
from pathlib import Path
from types import ModuleType
import hashlib
import json
import re
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
E=B/'original-deploy-r2-v1'
HOST_SHA='9283139c561a0264aaab680cdc1059e8161945799d25e1a6cdf4c346f64fc0fd'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
def digest(raw):return hashlib.sha256(raw).hexdigest()
def put(name,raw):
    assert type(raw) is bytes and len(raw)<=3*1048576
    with io(E/name).open('xb') as f:f.write(raw)
    assert io(E/name).read_bytes()==raw
    return digest(raw)
def json_bytes(value):return (json.dumps(value,sort_keys=True,indent=2)+'\n').encode('utf-8')

def recovery_inputs():
    result_raw=io(B/'continuation-recovery-v1/ACTUAL_READONLY_RECOVERY_RESULT.json').read_bytes()
    output_raw=io(B/'continuation-recovery-v1/ACTUAL_READONLY_RECOVERY.stdout.bin').read_bytes()
    assert len(result_raw)<=8192 and len(output_raw)<=8192
    assert digest(result_raw)=='96d525d6a3cb3ca55121dc0e05be3a164ec885823a36e604514bd6a6b371989b'
    assert digest(output_raw)=='fbb65d8bcbfe56387699c7e06d992405aaa3f768f572d4dad3d686da649d13b6'
    result=json.loads(result_raw);report=json.loads(output_raw)
    assert result['native_exit']==0 and result['native_requests_attempted']==1 and result['source_inputs_still_pinned'] is True
    assert result['status']=='CURRENT_EMPTY_TASK_AND_ORIGINAL_RUNNER_OBSERVED_ONLY'
    assert result['original_operation_status']=='UNKNOWN_INTERRUPTED_NO_TERMINAL_CAPTURE'
    assert result['stdout_sha256']==digest(output_raw)
    assert report['status']=='CURRENT_EMPTY_TASK_AND_ORIGINAL_RUNNER_OBSERVED'
    assert report['original_native_sha256']=='c0e49f4afe71c9fd934b94be3419581da9a35eaf38dec7ff767d7e6ea1909084'
    assert report['original_preflight']['status']=='FRESH_EMPTY_TASK_OBSERVED' and report['no_replay_or_adoption'] is True
    bound=json.loads(io(B/'BOUND_ENVELOPE.json').read_bytes())
    assert report['original_preflight']['data_after']==bound['data_id']
    assert report['runner_before']==report['runner_after']=={k:bound[k] for k in ('runs_id','runner_lock_id')}
    original_intent=io(B/'ACTUAL_DEPLOY_INTENT_C186.json').read_bytes()
    original_release=io(B/'ROOT_DEPLOY_RELEASE_C186.json').read_bytes()
    assert digest(original_intent)=='a2f7901082071c0a3ca84967c27255fd7e42558bfaf9d8bf2d5c38b461a57524'
    assert digest(original_release)=='f0afc27791104d57239dc226f0f0b310d8cfe4a4eab5e3d8168ced4f4c5f5f44'
    assert not io(B/'ACTUAL_DEPLOY_RESULT_C186.json').exists()
    assert not io(B/'ACTUAL_DEPLOY_AFTER_C186.json').exists()
    assert not io(B/'ACTUAL_DEPLOY_PREFLIGHT_C186.stdout.bin').exists()
    assert not io(B/'ACTUAL_DEPLOY_PREFLIGHT_C186.stderr.bin').exists()
    assert not io(B/'JOINED_ENVELOPE_C186.json').exists()
    return result_raw,output_raw,original_intent,original_release

assert len(sys.argv)==2 and re.fullmatch('[0-9a-f]{64}',sys.argv[1])
release_raw=io(E/'ROOT_DEPLOY_RELEASE.json').read_bytes();assert digest(release_raw)==sys.argv[1]
release=json.loads(release_raw);assert release['host_sha256']==HOST_SHA and release['status']=='RELEASED_UNEXECUTED'
qualification=io(R/'.cache/p6-full-closure/sync-deploy-longpath-20261113/cwd-remedy/ROOT_CLI_QUALIFICATION.json').read_bytes()
assert digest(qualification)==release['cli_qualification_sha256']
assert json.loads(qualification)['status']=='QUALIFIED_ORIGINAL_DEVELOPMENT_DEPLOY_IO_ONLY'
assert Path(__file__)==R/'_wf/codex-01a187fc/run_anyio_original_deploy_r2_once_20261113.py'
assert digest(io(Path(__file__)).read_bytes())==release['driver_sha256']
path=E/'transport_host_R2_DRAFT.py';raw=io(path).read_bytes();assert digest(raw)==HOST_SHA
host=ModuleType('_root_actual_original_deploy');host.__file__=str(path)
exec(compile(raw,str(path),'exec'),host.__dict__)
before=host.bound_inputs(E/'BOUND_TRANSPORT.json',release['binding_sha256'])
assert release['recovery_result_sha256']=='96d525d6a3cb3ca55121dc0e05be3a164ec885823a36e604514bd6a6b371989b'
assert release['recovery_stdout_sha256']=='fbb65d8bcbfe56387699c7e06d992405aaa3f768f572d4dad3d686da649d13b6'
assert release['original_intent_sha256']=='a2f7901082071c0a3ca84967c27255fd7e42558bfaf9d8bf2d5c38b461a57524'
before_recovery=recovery_inputs()
controls_raw=io(E/'LOCAL_CONTROLS.json').read_bytes();assert digest(controls_raw)==before[0]['local_controls_sha256']
controls=json.loads(controls_raw)
models_raw=io(E/'ROOT_CURRENT_MODEL20_RESULT.json').read_bytes();assert digest(models_raw)==release['current_models_sha256']
models=json.loads(models_raw)
assert controls['actual_model_result_sha256']==digest(models_raw) and controls['carrier_source_head']==models['head']
assert models['exit']==0 and models['outcomes']=={'passed':20} and models['deselected']==0
assert models['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and models['included_RAW_and_all_metadata_before_after_exact'] is True
assert models['machine']=='x86_64' and models['python']=='3.14.8' and models['failures']==[] and models['skips']=={}

names=('ACTUAL_DEPLOY_RESULT.json','ACTUAL_DEPLOY_AFTER.json','ACTUAL_DEPLOY_PREFLIGHT.stdout.bin','ACTUAL_DEPLOY_PREFLIGHT.stderr.bin','JOINED_ENVELOPE.json')
assert all(not io(E/n).exists() for n in (*names,'ACTUAL_DEPLOY_INTENT.json'))
capture={}
state={'source_head':release['source_head'],'one_attempt':True,'action':'DEPLOY_TEN_INPUTS','release_sha256':sys.argv[1],'host_sha256':HOST_SHA,'binding_sha256':release['binding_sha256'],'status':'HOLD','entries_observed':0}
operation_failure=None
result_sha=None
state['prior_c186_outcome']='UNKNOWN_INTERRUPTED_NO_TERMINAL_CAPTURE'
state['recovery_result_sha256']=release['recovery_result_sha256']
print('ORIGINAL_TEN_INPUT_DEPLOY_WAITING_FOR_ORIGINAL_MUTEX',flush=True)
try:
    outcome=host.deploy_once(E/'ROOT_DEPLOY_ACK.json',release['ack_sha256'],release['binding_sha256'],wait_s=3600.0,capture=capture)
    assert type(outcome) is tuple and len(outcome)==2 and type(outcome[0]) is int and type(outcome[1]) is list
    assert all(type(line) is str for line in outcome[1])
    state['exit'],state['original_lines']=outcome
    assert outcome[0]==0,'ORIGINAL_DEPLOY_REFUSED'
    assert recovery_inputs()==before_recovery
    assert host.bound_inputs(E/'BOUND_TRANSPORT.json',release['binding_sha256'])==before
    helper=host.load_helper(before[1])
    joined=host.joined_envelope(helper,json.loads(before[3]),capture['after'])
    assert set(joined['files'])==set(helper.ASSETS) and len(joined['files'])==10
    state['joined_envelope_sha256']=put('JOINED_ENVELOPE.json',json_bytes(joined))
    state['status']='ORIGINAL_TEN_INPUT_DEPLOY_AND_AFTER_IDS_CAPTURED'
except BaseException as failure:
    operation_failure=failure
    state['failure_type']=type(failure).__name__
    state['status']='HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
finally:
    try:
        records=host.capture_records(capture)
        state['entries_observed']=len(records['after'])
        state['after_capture_sha256']=put('ACTUAL_DEPLOY_AFTER.json',json_bytes(records))
        pre=capture.get('preflight')
        if pre is not None:
            assert type(pre.code) is int and type(pre.out) is bytes and type(pre.err) is bytes
            state['preflight_exit']=pre.code
            state['preflight_stdout_sha256']=put('ACTUAL_DEPLOY_PREFLIGHT.stdout.bin',pre.out)
            state['preflight_stderr_sha256']=put('ACTUAL_DEPLOY_PREFLIGHT.stderr.bin',pre.err)
    except BaseException as failure:
        state['capture_failure_type']=type(failure).__name__
        state['status']='HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
        if operation_failure is None:operation_failure=failure
    try:
        state['source_inputs_still_pinned']=host.bound_inputs(E/'BOUND_TRANSPORT.json',release['binding_sha256'])==before
        assert state['source_inputs_still_pinned']
        assert digest(io(Path(__file__)).read_bytes())==release['driver_sha256']
        host.pinned(host.CLI,host.CLI_SHA)
        host.pinned(E/'ROOT_DEPLOY_ACK.json',release['ack_sha256'])
        assert io(E/'ROOT_DEPLOY_RELEASE.json').read_bytes()==release_raw
        assert io(R/'.cache/p6-full-closure/sync-deploy-longpath-20261113/cwd-remedy/ROOT_CLI_QUALIFICATION.json').read_bytes()==qualification
        assert recovery_inputs()==before_recovery
        assert io(E/'LOCAL_CONTROLS.json').read_bytes()==controls_raw
        assert io(E/'ROOT_CURRENT_MODEL20_RESULT.json').read_bytes()==models_raw
    except BaseException as failure:
        state['source_pin_failure_type']=type(failure).__name__
        state['status']='HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
        if operation_failure is None:operation_failure=failure
    try:
        result_sha=put('ACTUAL_DEPLOY_RESULT.json',json_bytes(state))
    except BaseException as failure:
        state['terminal_capture_failure_type']=type(failure).__name__
        state['status']='HOLD_PRESERVE_ORIGINAL_RESULTS_AND_OWN_TASK'
        if operation_failure is None:operation_failure=failure
    print('ACTUAL_DEPLOY_RESULT_SHA256',result_sha,flush=True)
    print(json.dumps(state),flush=True)
if operation_failure is not None:raise operation_failure
