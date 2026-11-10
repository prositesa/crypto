"""Capture the reviewed local checker result, without any remote command."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
U=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
review=U/'RECON_GOVERNED_STAGE1_TRANSPORT_REVIEW.json'
assert hashlib.sha256(review.read_bytes()).hexdigest()=='d69cf9fa9607850613409b8a28bb76a6d91e527c32c3f5f51016e2084593273b'
assert json.loads(review.read_bytes())['status']=='CLOSED0_SOURCE_ONLY_DRAFT_HOLD'
packet=U/'GOVERNED_STAGE1_TRANSPORT_PACKET.json'
assert hashlib.sha256(packet.read_bytes()).hexdigest()=='1c4cfab03388611b4def7489f5370d52838e2d4610f9cd0427bca942a91b1ba4'
p=U/'ROOT_ACTUAL_LOCAL_ASSET_CHECK.json'
assert not p.exists()
script=U/'local_asset_check.py'
before=hashlib.sha256(script.read_bytes()).hexdigest()
done=subprocess.run([sys.executable,'-I','-B','local_asset_check.py'],cwd=U,capture_output=True,timeout=30)
assert hashlib.sha256(script.read_bytes()).hexdigest()==before
for suffix,data in [('stdout',done.stdout),('stderr',done.stderr)]:
    q=U/('ROOT_LOCAL_ASSET_CHECK.'+suffix+'.log')
    assert not q.exists()
    q.write_bytes(data)
d={'exit':done.returncode,'checker_sha256':before,'checker_unchanged':True,
   'review_sha256':hashlib.sha256(review.read_bytes()).hexdigest(),
   'stdout':done.stdout.decode('utf-8'), 'stderr_sha256':hashlib.sha256(done.stderr).hexdigest(),
   'scope':'LOCAL_ASSET_IDENTITIES_ONLY_NO_REMOTE_EFFECTS_OR_SOURCE_PHASE_ACCEPTANCE'}
p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
print(json.dumps(d),flush=True)
raise SystemExit(done.returncode)
