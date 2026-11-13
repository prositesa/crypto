from pathlib import Path
from datetime import datetime, timezone
from types import ModuleType
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
rel = '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
B = R / rel
def io(path):
    assert path.is_relative_to(R) and '..' not in path.parts
    return Path('\\\\?\\' + str(path))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
source = io(B / 'observe_identity_DRAFT.py').read_bytes()
assert sha(source) == '8a8c7863063b3e8501b952a53ff5ee730a7057a516f4f41045fafe560b900e1b'
binding = io(B / 'ROOT_OBSERVE_BINDING.DRAFT.json').read_bytes()
ack = io(B / 'ROOT_OBSERVE_ACK.DRAFT.json').read_bytes()
assert sha(binding) == '57e942edddc8cb8cba121ca5238adcbd614ea8fe15adc568253dd9fb72647551'
assert sha(ack) == '45653a3f15e884fdb5e2e848edb9885e48dd04266803496ef6297199f2115921'
for name in ('ROOT_OBSERVE_BINDING.json', 'ROOT_OBSERVE_ACK.json', 'ACTUAL_OBSERVE_INTENT.json', 'ACTUAL_OBSERVE_RESULT.json', 'ROOT_OBSERVE_SOURCE_REVIEW.json'):
    assert not io(B / name).exists(), name
stamp = datetime.now(timezone.utc).isoformat()
review = {
    'status': 'CLOSED0_READ_ONLY_OBSERVE_SOURCE', 'reviewer': 'Root', 'utc': stamp,
    'source_sha256': sha(source), 'source_head': '6c8fe9bc8b31f61f87768e94b0069b0bd38a5519',
    'scope': 'One existing-identity read only after original native21 physical removal; not resolution, install, source adoption or phase acceptance.',
    'reviewed': ['Read full unchanged 257-line caller and native observe entry.', 'Exact original c444 CLI and 4fcdc host adapter; held_lock without break.', 'Fixed test .3 identity argv only; no configurable commands, no deploy/bootstrap/resolver/cleanup.', 'Original helper transient flock on existing empty runner lock, task path must be absent; no remote file creation/deletion.', 'Full source/qualification/control/ten-asset/default-manifest pins before and after; exclusive intent and unaltered original stdout.', 'Existing original source reviews and model/native controls reused, not relabelled actual maintenance.'],
    'known_nonqualifying_diagnostics': ['Original caller default Ruff INP001/S102 remain explicitly recorded in its source freeze; no source suppression or full-green claim.'],
}
with io(B / 'ROOT_OBSERVE_SOURCE_REVIEW.json').open('xb') as f:
    f.write((json.dumps(review, indent=2) + '\n').encode('utf-8'))
h = R / 'docs/HANDOFF.md'; old = h.read_bytes(); text = old.decode('utf-8').replace('\r\n','\n')
anchor = '## Now (current entries only)\n'; assert text.count(anchor) == 1
note = 'ANSWER ' + stamp + ' TO ROOT: SoleRoot releases ONE actual read-only native identity observation for approved AnyIO maintenance on test .3 after native21 original physical removal98c3. Original observe caller8a8c/source6c8, original sync c444/held_lock and native helperc0e49 unchanged; Root source review CLOSED0, existing independent production/carrier review reused. Exact drafts45653/57e94 promoted to actual ACK/binding, no install/adoption/bootstrap/deploy/cleanup release. Original outcome and current locks decide continuation; no lock bypass. Actual native resolution/4.16 adoption still OPEN.\n'
assert h.read_bytes() == old
h.write_bytes(text.replace(anchor, anchor + '\n' + note, 1).encode('utf-8'))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True,capture_output=True).stdout
assert not git('diff','--cached','--name-only')
git('diff','--check','--','docs/HANDOFF.md'); git('add','--','docs/HANDOFF.md'); git('commit','-m','Release original read-only native dependency identity observation')
head = git('rev-parse','HEAD').decode().strip(); git('push','origin','main')
assert git('ls-remote','origin','refs/heads/main').decode().split()[0] == head
for name, raw in (('ROOT_OBSERVE_BINDING.json', binding), ('ROOT_OBSERVE_ACK.json', ack)):
    with io(B / name).open('xb') as f:
        f.write(raw)
module = ModuleType('_root_anyio_approved_observe')
module.__file__ = str(B / 'observe_identity_DRAFT.py')
exec(compile(source, module.__file__, 'exec'), module.__dict__)
print('ORIGINAL_IDENTITY_OBSERVATION_STARTED', head, flush=True)
done = module.observe_once(sha(ack), sha(binding))
print('ORIGINAL_IDENTITY_OBSERVATION_TERMINAL', done.code, done.out.decode('utf-8'), flush=True)
