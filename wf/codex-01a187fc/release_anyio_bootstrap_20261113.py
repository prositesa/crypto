from pathlib import Path
from datetime import datetime, timezone
from types import ModuleType
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
CALLER_SHA='69d87bbdc858f9437d2c2468780b03e3cbcf2c2fc38942bef05e6cf6ee8d8aec'
IDENTITY_SHA='2c4be32e92c8c02ec6eed982c86f81cba130c34b590f86614db39a645c242c3b'
HEAD='6c8fe9bc8b31f61f87768e94b0069b0bd38a5519'
IMAGE='f4a9c3f03d727dd705729aacfafead02af33b4f8fa852d17be0f933a43974d47'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
def sha(raw): return hashlib.sha256(raw).hexdigest()
def put(name,value):
    raw=(json.dumps(value,sort_keys=True,indent=2)+'\n').encode('utf-8')
    p=io(B/name)
    with p.open('xb') as f:f.write(raw)
    assert p.read_bytes()==raw
    return sha(raw)
caller_path=B/'bootstrap_once_DRAFT.py';caller=io(caller_path).read_bytes();assert sha(caller)==CALLER_SHA
module=ModuleType('_root_current_bootstrap_release');module.__file__=str(caller_path)
exec(compile(caller,str(caller_path),'exec'),module.__dict__)
observer=module.load_observer();host=observer.original_adapter()
native=observer.inputs(host,module.OBS_BIND_SHA)
identity_raw=io(B/'CURRENT_NATIVE_IDENTITY_ATTEMPT2.json').read_bytes();assert sha(identity_raw)==IDENTITY_SHA
identity=json.loads(identity_raw)
stamp=datetime.now(timezone.utc).isoformat()
image={'format':'root.anyio-current-image-join.v1','status':'MEASURED_CURRENT','container':'trader-test','host':'trader@172.31.0.3','image_id':IMAGE,'utc_recorded':stamp,'measurement_source':'User supplied the requested current RouterOS container image-id result in this turn; no transcript copied','command':':put [/container/get [/container/find where name="trader-test"] image-id]'}
image_sha=put('ACTUAL_IMAGE_JOIN.json',image)
envelope={'format':'anyio.native-envelope.v1','source_head':HEAD,'data_id':identity['data_id'],'image_id':IMAGE,'image_receipt_sha256':image_sha,'runs_id':identity['runs_id'],'runner_lock_id':identity['runner_lock_id'],'directories':{},'files':{}}
assert host.load_helper(native).envelope(json.dumps(envelope),False)==envelope
envelope_sha=put('BOOTSTRAP_ENVELOPE.json',envelope)
binding={'format':'root.anyio-bootstrap-binding.v1','source_head':HEAD,'identity_sha256':IDENTITY_SHA,'image_receipt_sha256':image_sha,'envelope_sha256':envelope_sha}
binding_sha=put('ROOT_BOOTSTRAP_BINDING.json',binding)
actual_native,actual_raw=module.inputs(observer,host,binding_sha)
assert actual_native==native and json.loads(actual_raw)==envelope
ack={'format':'root.anyio-native-maintenance-release.v1','action':'BOOTSTRAP_DIRECTORIES','source_head':HEAD,'one_attempt':True,'host':'trader@172.31.0.3:22','adapter_sha256':CALLER_SHA,'binding_sha256':binding_sha,'native_window':'ROOT_EXCLUSIVE_NO_SI9_OPERATION_OVERLAP'}
host.validate_ack(ack,binding_sha,'BOOTSTRAP_DIRECTORIES',CALLER_SHA)
ack_sha=put('ROOT_BOOTSTRAP_ACK.json',ack)
release={'utc':stamp,'source_head':HEAD,'caller_sha256':CALLER_SHA,'identity_sha256':IDENTITY_SHA,'image_receipt_sha256':image_sha,'envelope_sha256':envelope_sha,'binding_sha256':binding_sha,'ack_sha256':ack_sha,'scope':'ONE original native helper bootstrap; six task-owned 0700 directories, original data/runner IDs rechecked and locked; no files deployed, no resolve/install/RouterOS/.2 action','status':'RELEASED_UNEXECUTED'}
release_sha=put('ROOT_BOOTSTRAP_RELEASE.json',release)
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True,capture_output=True).stdout
h=R/'docs/HANDOFF.md';old=h.read_bytes();s=old.decode('utf-8').replace('\r\n','\n')
anchor='## Now (current entries only)\n';assert s.count(anchor)==1
note=f'ANSWER {stamp} TO ROOT: Current user RouterOS trader-test image-id f4a9c3f0 MATCH, actual derived image receipt{image_sha}. SoleRoot releases ONE original bootstrap69d87/c0e49 on qualified6c8 with exact prior original identity2c4be32e and new binding{binding_sha}/ACK{ack_sha}; original helper rechecks runtime/data/runner custody before mkdir. Six new0700 task dirs only under /data/anyio-416-6c8fe9bc8-20261112. Root owns exclusive .3 window; no SI9 action or other native runner until terminal. No file deploy/resolver/install/adoption yet. User image blocker CLOSED; source2394/native20 evidence reused, actual bootstrap next. Release{release_sha}; full5/6 OPEN.'
s=s.replace(anchor,anchor+'\n'+note+'\n',1)
s=s.replace('المطلوب من المستخدم الآن image-id الحالي لحاوية الاختبار لمتابعة صيانة المكتبة على الراوتر.','وصل image-id الحالي وتطابق؛ تجهيز صيانة المكتبة على حاوية الاختبار قيد التنفيذ، ولا يلزم المستخدم أمر إضافي لهذه الخطوة.',1)
s=s.replace('المطلوب الحالي قراءة image-id لحاوية الاختبار فقط،','قراءة image-id الحالية وصلت وتطابقت،',1)
s=s.replace('Native AnyIO bootstrap UNEXECUTED, waiting current user trader-test image-id; no ACK/install/adoption.','Native AnyIO image join now received; current separate bootstrap release is above, still no install/adoption.',1)
prefix='| P5 native HTTP cancellation cleanup |';rows=[line for line in s.splitlines() if line.startswith(prefix)];assert len(rows)==1
s=s.replace(rows[0],prefix+' SoleRoot / win-naji; PR179 | Qualified6c8/2394/native20 retained; current user image MATCH. Original one-shot bootstrap RELEASED/UNEXECUTED, exclusive .3 window. | Actual directory receipt then original ten-file deploy/resolution; AnyIO4.16 adoption and HTTP cleanup/whole acceptance OPEN. |',1)
assert not git('diff','--cached','--name-only');assert h.read_bytes()==old;h.write_bytes(s.encode('utf-8'))
git('diff','--check','--','docs/HANDOFF.md');git('add','--','docs/HANDOFF.md');git('commit','-m','Bind current router image and release original native maintenance bootstrap')
head=git('rev-parse','HEAD').decode().strip();git('push','origin','main');assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==head
print(json.dumps({'head':head,'release_sha256':release_sha,**release}),flush=True)
