"""Prepare the existing finite deploy only after the original bootstrap succeeds."""
from pathlib import Path
from datetime import datetime, timezone
from types import ModuleType
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
HOST_SHA='4fcdc3ad3b37beb88322e8bd476731307c6b2db0b44896c5529cd451e9c0a776'
HEAD='6c8fe9bc8b31f61f87768e94b0069b0bd38a5519'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
def digest(raw):return hashlib.sha256(raw).hexdigest()
def put(path,value):
    raw=(json.dumps(value,sort_keys=True,indent=2)+'\n').encode('utf-8')
    with io(path).open('xb') as f:f.write(raw)
    assert io(path).read_bytes()==raw
    return digest(raw)
path=B/'transport_host_DRAFT.py';raw=io(path).read_bytes();assert digest(raw)==HOST_SHA
host=ModuleType('_root_prepare_original_deploy');host.__file__=str(path)
exec(compile(raw,str(path),'exec'),host.__dict__)
boot_result_raw=io(B/'ACTUAL_BOOTSTRAP_RESULT.json').read_bytes();result=json.loads(boot_result_raw)
assert result['exit']==0 and result['remote_requests']==1 and result['status']=='ORIGINAL_BOOTSTRAP_CAPTURED_NO_DEPLOY'
boot_raw=io(B/'ACTUAL_BOOTSTRAP.json').read_bytes();boot=json.loads(boot_raw)
assert digest(boot_raw)==result['stdout_sha256'] and result['stderr_bytes']==0
assert boot['status']=='DIRECTORIES_CREATED_ONLY' and boot['mode']=='bootstrap' and boot['source_head']==HEAD
release_raw=io(B/'ROOT_BOOTSTRAP_RELEASE.json').read_bytes();assert digest(release_raw)=='8e1c9c6deeb162b4772a9530f0c9d95018dc6a7bb7db3cd7b0c9b14fcc316ed7'
bootstrap_release=json.loads(release_raw)
native=host.pinned(B/'native_maintenance_DRAFT.py','c0e49f4afe71c9fd934b94be3419581da9a35eaf38dec7ff767d7e6ea1909084')
after=host.pinned(B/'after_file_DRAFT.py','0dbc954d13d7adcc9ff22530e01e67af3ab347b0ce66375a43be601b5cbdbd24')
helper=host.load_helper(native)
initial=json.loads(host.pinned(B/'BOOTSTRAP_ENVELOPE.json',bootstrap_release['envelope_sha256']))
bound=helper.envelope(json.dumps({**initial,'directories':boot['directories']}),True)
assert boot['created']==[{'relative':name,'state':'CREATED','id':bound['directories'][name]} for name in helper.DIRS]
envelope_sha=put(B/'BOUND_ENVELOPE.json',bound)
manifest=host.manifest_candidate(helper,after.decode('utf-8'),bound)
manifest_sha=put(R/host.SELECTED,manifest)
checker_sha=digest(io(B/'local_asset_check_DRAFT.py').read_bytes())
binding={'format':'anyio.bound-transport.v1','source_head':HEAD,'default_manifest_sha256':'31f9a1d26ad9aeceaab1f04351b2f213017d6e0ccbde8626328946f531bf8f9c','selected_manifest_sha256':manifest_sha,'native_sha256':digest(native),'after_sha256':digest(after),'envelope_sha256':envelope_sha,'bootstrap_receipt_sha256':digest(boot_raw),'image_receipt_sha256':bootstrap_release['image_receipt_sha256'],'source_qualification_sha256':'fcafe83cb6e14c9cb3caee65d87a10904b25ec7a4e0a0d1377b83fd5132ce4fc','local_controls_sha256':'6ef799e059dc65d0a5658be68e69b722758ad77be2392349bde61dd5b0b0d249','local_checker_sha256':checker_sha}
binding_sha=put(B/'BOUND_TRANSPORT.json',binding)
assert host.bound_inputs(B/'BOUND_TRANSPORT.json',binding_sha)==(binding,native,after,io(B/'BOUND_ENVELOPE.json').read_bytes())
ack={'format':'root.anyio-native-maintenance-release.v1','action':'DEPLOY_TEN_INPUTS','source_head':HEAD,'one_attempt':True,'host':'trader@172.31.0.3:22','adapter_sha256':HOST_SHA,'binding_sha256':binding_sha,'native_window':'ROOT_EXCLUSIVE_NO_SI9_OPERATION_OVERLAP'}
host.validate_ack(ack,binding_sha,'DEPLOY_TEN_INPUTS',HOST_SHA)
ack_sha=put(B/'ROOT_DEPLOY_ACK.json',ack)
stamp=datetime.now(timezone.utc).isoformat()
driver=R/'_wf/codex-01a187fc/run_anyio_original_deploy_once_20261113.py'
driver_raw=io(driver).read_bytes();compile(driver_raw,str(driver),'exec')
release={'utc':stamp,'source_head':HEAD,'host_sha256':HOST_SHA,'driver_sha256':digest(driver_raw),'binding_sha256':binding_sha,'ack_sha256':ack_sha,'bootstrap_result_sha256':digest(boot_result_raw),'bootstrap_receipt_sha256':digest(boot_raw),'manifest_sha256':manifest_sha,'scope':'Original sync_state deploy selected manifest; ten exact public resolver inputs, original local checks and per-file native after checks, no resolver/install/adoption','status':'RELEASED_UNEXECUTED'}
release_sha=put(B/'ROOT_DEPLOY_RELEASE.json',release)
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True,capture_output=True).stdout
h=R/'docs/HANDOFF.md';before=h.read_bytes();s=before.decode('utf-8').replace('\r\n','\n')
lines=[line for line in s.splitlines() if not (line.startswith('ANSWER ') and 'Current user RouterOS trader-test image-id f4a9c3f0 MATCH' in line)]
s='\n'.join(lines)+'\n';anchor='## Now (current entries only)\n';assert s.count(anchor)==1
note=f'ANSWER {stamp} TO ROOT: Original AnyIO bootstrap TERMINAL PASS result{digest(boot_result_raw)} / native receipt{digest(boot_raw)}, six new0700 exact task directories only, all original runtime/data/runner identities held. Current user image receipt5e8b14c0 retained. RELEASE original selected-manifest10-input deploy through unchanged host4fcdc and sync c444; bound transport{binding_sha}, exact local tests/native after checks required per file. No resolution/install/adoption or SI9 role operation yet; exclusive .3 maintenance window continues. Source2394/native20 evidence reused. Full5/6 OPEN.'
s=s.replace(anchor,anchor+'\n'+note+'\n',1)
prefix='| P5 native HTTP cancellation cleanup |';rows=[line for line in s.splitlines() if line.startswith(prefix)];assert len(rows)==1
s=s.replace(rows[0],prefix+' SoleRoot / win-naji; PR179 | Current image MATCH; actual original bootstrap PASS/six owned0700dirs. Original ten-file deploy RELEASED/UNEXECUTED. | Actual per-file after receipts, original native resolution, candidate qualification/adoption and genuine HTTP cleanup remain. |',1)
assert not git('diff','--cached','--name-only');assert h.read_bytes()==before;h.write_bytes(s.encode('utf-8'))
rule='2026-11-13 native maintenance capture: A capture or after-operation source-pin failure must not mask the original operation outcome or prevent the terminal result record. Preserve the original exception type and report capture/pin failures separately, mark HOLD, and never promote partial native observations into successful deployment. Bind each released orchestration driver to its own final file bytes before and after execution.'
paths=['docs/HANDOFF.md']
for name in ('AGENTS.md','docs/spec/mistakes-ledger.md'):
    p=R/name;before_rule=p.read_bytes();text=before_rule.decode('utf-8').replace('\r\n','\n');assert rule not in text
    assert p.read_bytes()==before_rule;p.write_bytes((text+'\n\n'+rule+'\n').encode('utf-8'));paths.append(name)
git('diff','--check','--',*paths);git('add','--',*paths);git('commit','-m','Record actual native bootstrap and release governed ten-file deployment')
head=git('rev-parse','HEAD').decode().strip();git('push','origin','main');assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==head
print(json.dumps({'head':head,'release_sha256':release_sha,**release}),flush=True)
