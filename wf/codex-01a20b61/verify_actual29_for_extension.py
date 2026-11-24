"""Verify the returned actual29 source and the proposed extension's exact new baseline."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p7-b6-union-01a20b62'
P=C/'.cache/p7-claude-provider/continuation-20261124'
A=C/'.cache/integration/p6-r234-r5-source-lease-01a20b61/ttl-extension-v1'
sha=lambda b:hashlib.sha256(b).hexdigest()
delivery=P/'b6-union-actual-adoption-01a20b62/SOURCE_DELIVERY.json'
assert sha(delivery.read_bytes())=='94a1a62c62e6745d85acec12c39a29c8cf2f48d13d316878240f47454fa8a007'
d=json.loads(delivery.read_bytes())
head='5f0516f2bd49c1e775f061e79847f0d28a5b5899'
def git(*args):return subprocess.check_output(['git','-C',str(R),*args])
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain')
assert d['commit']==head and d['custody']['all29_RETURNED_TO']=='P6' and not d['custody']['P7_active_writer']
prior=json.loads((A.parent/'v1/ROOT-LEASE-INPUT-PROOF.json').read_bytes())
for name,pin in prior['candidate_after_sha256'].items():
    assert sha(git('show',head+':'+name))==pin and sha((R/name).read_bytes())==pin
archive=delivery.parent/d['archive']['zip']
assert sha(archive.read_bytes())==d['archive']['sha256']
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist())==len(set(z.namelist()))==50 and z.testzip() is None
ttl=P/'b6-signin-credential-audit-r5/ttl-proposal'
assert sha((ttl/'CACHE-TTL-TOOL-REVIEW.json').read_bytes())=='dc4eb919f42ec620b1e35c9fa878c4481174d72bf4102e4e673cb0aa02026f4b'
proposal=json.loads((ttl/'MANIFEST.json').read_bytes())
for row in proposal['source_paths']:assert sha(git('show',head+':'+row['path']))==row['before_sha256']
proof={'status':'ACTUAL29_RETURN_AND_TTL8_BEFORE_PINS_VERIFIED_FOR_SOURCE_EXTENSION',
       'actual_base':head,'actual_tree':d['tree'],'actual29_candidate_pins_exact':True,
       'actual29_archive_sha256':d['archive']['sha256'],'unique_CRC_members':50,
       'extension8_before_pins_match_actual5f':True,
       'TTL_CACHE_tool_review_sha256':'dc4eb919f42ec620b1e35c9fa878c4481174d72bf4102e4e673cb0aa02026f4b',
       'formal_actual29_or31_source_acceptance':False,'runtime_or_budget_acceptance':False,
       'source_writes':False}
dest=A/'ACTUAL29-BASE-VERIFICATION.json'
assert not dest.exists()
dest.write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'status':proof['status'],'proof_sha256':sha(dest.read_bytes()),'actual_base':head}))
