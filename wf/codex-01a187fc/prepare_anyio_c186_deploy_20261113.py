"""Bind one new governed deploy attempt after qualified IO repair; no remote operation."""
from pathlib import Path
from types import ModuleType
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
E = R / '.cache/p6-full-closure/sync-deploy-longpath-20261113/cwd-remedy'
HOST_SHA = '46b4c5d4c5829b26dda19d8b02f92f875624a378c5bfdbac14ecebaf9c653f63'
HEAD = '6c8fe9bc8b31f61f87768e94b0069b0bd38a5519'
def io(path):
    assert path.is_absolute() and path.is_relative_to(R) and '..' not in path.parts
    return Path('\\\\?\\' + str(path))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
def put(path, value):
    raw = (json.dumps(value, sort_keys=True, indent=2) + '\n').encode('utf-8')
    with io(path).open('xb') as handle: handle.write(raw)
    assert io(path).read_bytes() == raw
    return sha(raw)

failure = io(B / 'ACTUAL_DEPLOY_RESULT.json').read_bytes()
assert sha(failure) == 'd56b1879cfedb1d6e346a66ab4789e454065a4a21978c30b469bddc60285da6c'
failed = json.loads(failure)
assert failed['exit'] == 1 and failed['entries_observed'] == 0 and failed['preflight_exit'] == 0
assert io(B / 'ACTUAL_DEPLOY_INTENT.json').is_file()
cli_qualification = (E / 'ROOT_CLI_QUALIFICATION.json').read_bytes()
assert sha(cli_qualification) == '1f5fcdfe0b532ee8bc9d2b8b5b35e8bcb10aea980d45b3b68402c8024e814044'
assert json.loads(cli_qualification)['status'] == 'QUALIFIED_ORIGINAL_DEVELOPMENT_DEPLOY_IO_ONLY'
actual_path = E / 'transport-current/DIAG-ANYIO-1EA-MODEL-A/ROOT_ACTUAL_RESULT.json'
actual_raw = actual_path.read_bytes()
assert sha(actual_raw) == 'b103469cbf311882c24b180030f79ac4569dfc92dfaa53786cd8c76901ca59a3'
actual = json.loads(actual_raw)
assert actual['exit'] == 0 and actual['outcomes'] == {'passed':20} and actual['deselected'] == 0
assert actual['machine'] == 'x86_64' and actual['python'] == '3.14.8'
assert actual['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING' and actual['included_RAW_and_all_metadata_before_after_exact']
path = B / 'transport_host_c186.py'
host_raw = io(path).read_bytes()
assert sha(host_raw) == HOST_SHA
host = ModuleType('_root_prepare_original_deploy_c186'); host.__file__ = str(path)
exec(compile(host_raw, str(path), 'exec'), host.__dict__)
native = host.pinned(B/'native_maintenance_DRAFT.py','c0e49f4afe71c9fd934b94be3419581da9a35eaf38dec7ff767d7e6ea1909084')
after = host.pinned(B/'after_file_DRAFT.py','0dbc954d13d7adcc9ff22530e01e67af3ab347b0ce66375a43be601b5cbdbd24')
envelope = host.pinned(B/'BOUND_ENVELOPE.json','419d6e5266dd4eb152957acc3308e2f4a9e6fb7ad4849cff1968b61b95e0615a')
helper = host.load_helper(native)
bound = helper.envelope(envelope.decode('utf-8'), True)
manifest = host.manifest_candidate(helper, after.decode('utf-8'), bound)
old_binding_raw = io(B/'BOUND_TRANSPORT.json').read_bytes()
assert sha(old_binding_raw) == '580ac5eab3dd8f36d5ed2625fb741883ae8076af6352a9a8862d0bd62164d67d'
old_binding = json.loads(old_binding_raw)
old_manifest = json.loads(host.pinned(R/'.cache/sync-router/anyio-416-6c8fe9bc8-20261112.json',old_binding['selected_manifest_sha256']))
inverse = json.loads(json.dumps(manifest))
for entry in inverse['entries']:
    assert entry['test']['argv'][-1] == 'local_asset_check_c186.py'
    entry['test']['argv'][-1] = 'local_asset_check_DRAFT.py'
assert inverse == old_manifest
local_checker_sha = sha(io(B/'local_asset_check_c186.py').read_bytes())
assert local_checker_sha == '412335ba39c3acc9832abeeb9e9bd5f5ea0d3816ea1ff92813432cee94676444'
io(B/'longpath-c186').mkdir()
controls = {'format':'anyio.transport-local-controls.v1','status':'PASS_PREPARATION_ONLY',
            'native_sha256':sha(native),'after_sha256':sha(after),'host_sha256':HOST_SHA,
            'origin':'Current original845 Linux x86_64 model carrier; no new ARM or operational acceptance',
            'passed':20,'failed':0,'skipped':0,'deselected':0,'carrier_source_head':actual['head'],
            'machine':actual['machine'],'python':actual['python'],'actual_model_result_sha256':sha(actual_raw),
            'scope':actual['scope'],'retained_native_helper_control_result_sha256':'6a0e244f2a0b50d45e63f96b79b707d81f63f29554c64869ff541d0c5cd726fc',
            'native_window_unchanged':True}
controls_sha = put(B/'longpath-c186/LOCAL_CONTROLS.json', controls)
manifest_sha = put(R/host.SELECTED, manifest)
binding = {**old_binding, 'selected_manifest_sha256':manifest_sha,
           'local_controls_sha256':controls_sha,'local_checker_sha256':local_checker_sha}
binding_sha = put(B/'BOUND_TRANSPORT_C186.json',binding)
assert host.bound_inputs(B/'BOUND_TRANSPORT_C186.json',binding_sha) == (binding,native,after,envelope)
host.pinned(host.CLI,host.CLI_SHA)
ack = {'format':'root.anyio-native-maintenance-release.v1','action':'DEPLOY_TEN_INPUTS',
       'source_head':HEAD,'one_attempt':True,'host':'trader@172.31.0.3:22',
       'adapter_sha256':HOST_SHA,'binding_sha256':binding_sha,'native_window':'ROOT_EXCLUSIVE_NO_SI9_OPERATION_OVERLAP'}
host.validate_ack(ack,binding_sha,'DEPLOY_TEN_INPUTS',HOST_SHA)
ack_sha = put(B/'ROOT_DEPLOY_ACK_C186.json',ack)
driver = R/'_wf/codex-01a187fc/run_anyio_original_deploy_c186_once_20261113.py'
assert sha(driver.read_bytes()) == '225cc5bf7ea5cee65ee050e9e9e96f5dd969f53255eb8141f1d630da9e467d87'
assert not io(B/'ACTUAL_DEPLOY_INTENT_C186.json').exists()
release = {'utc':datetime.now(timezone.utc).isoformat(),'source_head':HEAD,'host_sha256':HOST_SHA,
           'driver_sha256':sha(driver.read_bytes()),'binding_sha256':binding_sha,'ack_sha256':ack_sha,
           'manifest_sha256':manifest_sha,'cli_qualification_sha256':sha(cli_qualification),
           'prior_failure_sha256':sha(failure),'current_models_sha256':sha(actual_raw),
           'scope':'One new original selected-manifest deploy of same10 public inputs after fresh preflight under original mutex; original after checks. No resolver/install/adoption/Root roles.',
           'status':'RELEASED_UNEXECUTED'}
release_sha = put(B/'ROOT_DEPLOY_RELEASE_C186.json',release)
assert io(B/'ACTUAL_DEPLOY_RESULT.json').read_bytes() == failure
assert io(B/'BOUND_TRANSPORT.json').read_bytes() == old_binding_raw
assert sha((R/'.cache/sync-router/manifest.json').read_bytes()) == old_binding['default_manifest_sha256']
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
p=R/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8')
note=f'ANSWER 2026-11-13 TO ROOT: New same-input governed deploy C186 RELEASED_UNEXECUTED {release_sha}; original failed intent/result preserved, no new bootstrap/adoption. CLI c186 formal1926PASS cb03ae52 + actualWindows8 + ten original input proof; current host46b4 models20PASS x86 b103469c (no ARM/phase credit), old native helper unchanged. New binding{binding_sha}, ACK{ack_sha}, manifest{manifest_sha}; default31f9/same10src/remote dirs/owner IDs/native bounds held. Driver225cc5bf waits original mutex3600 then MUST fresh native preflight before original tests/copies/after-checks. Full5/6 stillOPEN.\n\n'
s=s.replace('## Now (current entries only)\n\n','## Now (current entries only)\n\n'+note,1)
lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P6 governed SI9 test fixture deploy manifest |'):
        lines[i]='| P6 governed SI9 test fixture deploy manifest | SoleRoot01a187fc / PR170+179 / win-naji | c186 formal1926+Windows8 PASS; ten inputs readable. New current host model20PASS x86, native maintenance IDs preserved. C186 one-attempt original deploy RELEASED_UNEXECUTED; waits original mutex/fresh preflight, then10 actual after receipts required. Old failure retained. Resolver/adoption/roles/finalgates/merge/whole5/6 OPEN. |'
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [('diff','--check'),('add','--','docs/HANDOFF.md'),('commit','-m','Release qualified original deployment after actual long-path repair'),('push','origin','main')]:
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True,stdout=subprocess.DEVNULL)
print(json.dumps({'release_sha256':release_sha,**release}),flush=True)
