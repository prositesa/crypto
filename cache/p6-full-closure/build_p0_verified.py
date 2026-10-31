from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');FROZEN=ROOT/'.cache/p6-p0-receipt2';HERE=ROOT/'.cache/p6-full-closure/p0-native-router-kit-20261031'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
native=FROZEN/'P6-P0-PARENT-FAILED-NEW-AFFECTED9-result.json';r=json.loads(native.read_text(encoding='utf-8'));assert r['qualified'] and r['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':9} and r['before']==r['after']==[]
manifest=json.loads((FROZEN/'manifest.json').read_text(encoding='utf-8'));assert sha(FROZEN/'frozen.zip')==manifest['archive_sha256']
source=FROZEN/'source';expected={n:manifest['files'][n] for n in ['deploy/router/p0_probe.py','scripts/router_p0_image.py']};assert all(sha(source/n)==pin for n,pin in expected.items())
base=ROOT/'.cache/router/trader-vps-0.1.2-arm64.tar';out=ROOT/'.cache/router/trader-p0-0.1.0-arm64.tar';assert base.is_file() and not out.exists();base_hash=sha(base)
cmd=[sys.executable,'-I','-B',str(source/'scripts/router_p0_image.py'),'--base',str(base),'--out',str(out)]
done=subprocess.run(cmd,cwd=source,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8');(HERE/'image-first-build.log').write_text(done.stdout,encoding='utf-8')
if done.returncode:print(done.stdout[:4000],flush=True);raise SystemExit(done.returncode)
result=json.loads(done.stdout);assert all(sha(source/n)==pin for n,pin in expected.items()) and sha(base)==base_hash and sha(FROZEN/'frozen.zip')==manifest['archive_sha256']
proof=dict(format='p6.P0-actual-pure-OCI-image-build.v1',source_head=manifest['head'],files=manifest['file_count'],ZIP=manifest['archive_sha256'],source_pins=expected,software='original54P1F preserved; failed/new/affected9 currentPASS, no full55 fresh verdict',base_file=str(base),base_sha256=base_hash,base_size=base.stat().st_size,build=result,output=str(out),output_sha256=sha(out),output_size=out.stat().st_size,all_source_base_ZIP_before_after_held=True,ARM_code_executed=False,Docker_or_network_used=False,credential_members_read=False,hardware='UNRUN; human RouterOS setup/marker/client then official target probe required',phase_closed=False)
(HERE/'IMAGE-BUILD-RESULT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps(proof),flush=True)
