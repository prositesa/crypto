from pathlib import Path
from datetime import datetime, timezone
from types import ModuleType
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
sha=lambda raw:hashlib.sha256(raw).hexdigest()
failure_raw=io(B/'ACTUAL_OBSERVE_RESULT.json').read_bytes();failure=json.loads(failure_raw)
assert failure['status']=='HOLD' and failure['remote_requests']==0 and failure['failure_type']=='LockBusyError'
old=io(B/'observe_identity_DRAFT.py').read_bytes();assert sha(old)=='8a8c7863063b3e8501b952a53ff5ee730a7057a516f4f41045fafe560b900e1b'
new=old
substitutions={
    b'observe_identity_DRAFT.py':b'observe_identity_attempt2.py',
    b'ROOT_OBSERVE_BINDING.json':b'ROOT_OBSERVE_BINDING_ATTEMPT2.json',
    b'ROOT_OBSERVE_ACK.json':b'ROOT_OBSERVE_ACK_ATTEMPT2.json',
    b'ACTUAL_OBSERVE_INTENT.json':b'ACTUAL_OBSERVE_INTENT_ATTEMPT2.json',
    b'ACTUAL_OBSERVE_RESULT.json':b'ACTUAL_OBSERVE_RESULT_ATTEMPT2.json',
    b'CURRENT_NATIVE_IDENTITY.json':b'CURRENT_NATIVE_IDENTITY_ATTEMPT2.json',
    b'CURRENT_NATIVE_IDENTITY.stdout.bin':b'CURRENT_NATIVE_IDENTITY_ATTEMPT2.stdout.bin',
    b'CURRENT_NATIVE_IDENTITY.stderr.bin':b'CURRENT_NATIVE_IDENTITY_ATTEMPT2.stderr.bin',
    b'with cli.held_lock(ctx, 120.0, break_lock=False):':b'with cli.held_lock(ctx, 3600.0, break_lock=False):',
}
for before,after in substitutions.items():
    assert new.count(before)>=1 and after not in new
    new=new.replace(before,after)
inverse=new
for before,after in reversed(tuple(substitutions.items())):inverse=inverse.replace(after,before)
assert inverse==old
path=B/'observe_identity_attempt2.py';assert not io(path).exists();compile(new,str(path),'exec')
with io(path).open('xb') as f:f.write(new)
binding=io(B/'ROOT_OBSERVE_BINDING.json').read_bytes()
ack=json.loads(io(B/'ROOT_OBSERVE_ACK.json').read_bytes());ack['adapter_sha256']=sha(new)
ack_raw=(json.dumps(ack,sort_keys=True)+'\n').encode('utf-8')
for name,raw in (('ROOT_OBSERVE_BINDING_ATTEMPT2.json',binding),('ROOT_OBSERVE_ACK_ATTEMPT2.json',ack_raw)):
    with io(B/name).open('xb') as f:f.write(raw)
stamp=datetime.now(timezone.utc).isoformat()
review={'status':'ROOT_LOCAL_LOCK_WAIT_SUCCESSOR_REVIEWED','utc':stamp,'first_failure_sha256':sha(failure_raw),'first_remote_requests':0,'source_before':sha(old),'source_after':sha(new),'inverse_exact':True,'changes':{a.decode():b.decode() for a,b in substitutions.items()},'scope':'Only extend LOCAL Windows sync-lock acquisition patience, preserve first immutable failure under its exact original names, and use separate second-attempt evidence. Remote command/timeout120/native helper/all pin checks/locks unchanged. No product/test deadline extension, lock removal, process kill, remote operation replay or install.','observed_blocker':'Two canonical background watch processes actually present; original watch log shows completed rounds separated by long protected sync operations. Original lock still protects them.'}
with io(B/'ROOT_OBSERVE_ATTEMPT2_REVIEW.json').open('xb') as f:f.write((json.dumps(review,indent=2)+'\n').encode('utf-8'))
h=R/'docs/HANDOFF.md';raw=h.read_bytes();text=raw.decode('utf-8').replace('\r\n','\n');anchor='## Now (current entries only)\n';assert text.count(anchor)==1
note=f'ANSWER {stamp} TO ROOT: Actual original read-only observation8a8 TERMINAL HOLD LockBusyError after LOCAL120s, remote_requests=0; immutable original intent/result preserved. Read-only sync diagnosis confirms two existing canonical pythonw watch processes4920/15144, both live, background rounds42/188 completed; this is contention, no stale-lock proof. Root reviewed exact-inverse ATTEMPT2: only separate evidence filenames and LOCAL sync-lock patience3600s; original remote120s/native helper/argv/allsourcepins/held_lock no-break unchanged. One actual read waits in background; no remote repeat, lock/process interference or package install.\n'
text=text.replace(anchor,anchor+'\n'+note,1)
prefix='| P5 native HTTP cancellation cleanup |';rows=[x for x in text.splitlines() if x.startswith(prefix)];assert len(rows)==1
text=text.replace(rows[0],'| P5 native HTTP cancellation cleanup | SoleRoot / win-naji; PR179 preserved | Native20/2394 original passes and exact6c8 qualification reused. First actual identity attempt HOLD localLockBusy/remote0. Separate attempt2 waits under SAME original local lock; no removal/bypass. | Actual native resolution/4.16 adoption, genuine HTTP cleanup and P5 acceptance OPEN. |',1)
assert h.read_bytes()==raw;h.write_bytes(text.encode('utf-8'))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*a):return subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=R,env=env,check=True,capture_output=True).stdout
assert not git('diff','--cached','--name-only');git('diff','--check','--','docs/HANDOFF.md');git('add','--','docs/HANDOFF.md');git('commit','-m','Preserve local lock refusal and queue bounded native identity read');git('push','origin','main')
module=ModuleType('_root_anyio_identity_attempt2');module.__file__=str(path);exec(compile(new,str(path),'exec'),module.__dict__)
print('ORIGINAL_LOCK_QUEUED_IDENTITY_ONLY',sha(new),flush=True)
done=module.observe_once(sha(ack_raw),sha(binding))
print('IDENTITY_ONLY_TERMINAL',done.code,done.out.decode('utf-8'),flush=True)
