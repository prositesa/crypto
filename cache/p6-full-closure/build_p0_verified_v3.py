from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');FROZEN=ROOT/'.cache/p6-p0-meta3';HERE=ROOT/'.cache/p6-full-closure/p0-native-router-kit-20261031/windows-metadata-repair-v3'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
result_path=FROZEN/'P6-P0-IMAGE-META-NEW-AFFECTED5-result.json';r=json.loads(result_path.read_text(encoding='utf-8'));assert r['qualified'] and r['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':5} and r['before']==r['after']==[]
reader=ROOT/'.cache/p6-p0-receipt2/P6-P0-PARENT-FAILED-NEW-AFFECTED9-result.json';old=json.loads(reader.read_text(encoding='utf-8'));assert old['qualified'] and old['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':9}
manifest=json.loads((FROZEN/'manifest.json').read_text(encoding='utf-8'));assert sha(FROZEN/'frozen.zip')==manifest['archive_sha256'];source=FROZEN/'source'
assert sha(source/'deploy/router/p0_probe.py')==json.loads((reader.parent/'manifest.json').read_text(encoding='utf-8'))['files']['deploy/router/p0_probe.py']=='327ad53d98a7ddb7bdb6f2288e4b1e78c9576f3323ec34fd12309cf8b8141dc1'
pins={n:manifest['files'][n] for n in ['deploy/router/p0_probe.py','scripts/router_p0_image.py']};assert all(sha(source/n)==p for n,p in pins.items())
base=ROOT/'.cache/router/trader-vps-0.1.2-arm64.tar';out=ROOT/'.cache/router/trader-p0-0.1.0-arm64.tar';assert not out.exists();base_hash=sha(base)
cmd=[sys.executable,'-I','-B',str(source/'scripts/router_p0_image.py'),'--base',str(base),'--out',str(out)]
done=subprocess.run(cmd,cwd=source,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8');(HERE/'actual-Windows-image-build.log').write_text(done.stdout,encoding='utf-8')
if done.returncode:print(done.stdout[:4000],flush=True);raise SystemExit(done.returncode)
result=json.loads(done.stdout);assert sha(base)==base_hash and all(sha(source/n)==p for n,p in pins.items()) and sha(FROZEN/'frozen.zip')==manifest['archive_sha256']
proof=dict(format='p6.P0-actual-Windows-pure-OCI-image-build.v3',source=manifest['head'],files=manifest['file_count'],ZIP=manifest['archive_sha256'],source_pins=pins,new_and_affected_meta5='PASS current941b/rawa3072204; native two-domain mutation/output controls plus actual OCI controls',probe9='PASS f30/ZIPbf0e/rawaa9f08c3; exact current327ad source held; original54P1F preserved/no freshfull55',base_sha256=base_hash,base_bytes=base.stat().st_size,output=str(out),output_sha256=sha(out),output_bytes=out.stat().st_size,build=result,all_source_base_ZIP_before_after_held=True,ARM_code_executed=False,Docker_or_network_in_build=False,credential_members_read=False,hardware='UNRUN; human-only RouterOS setup/actual marker/client and official router probe next',phase_closed=False)
(HERE/'IMAGE-BUILD-RESULT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps(proof),flush=True)
