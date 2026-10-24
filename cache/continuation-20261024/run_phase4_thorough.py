from pathlib import Path
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO');archive=root/'.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70';source=archive/'source'
manifest=json.loads((archive/'manifest.json').read_bytes())
assert manifest['head']=='a70bb5ec662869300df12c7ccb26ac5d44cfc024'
def unchanged():return all(hashlib.sha256((source/name).read_bytes()).hexdigest()==digest for name,digest in manifest['files'].items())
assert unchanged()
label='P4-V-THOROUGH';out=archive/label;out.mkdir(exist_ok=False)
paths=['tests/unit/risk/test_risk_math_properties.py','tests/unit/risk/test_engine_limit_properties.py','tests/unit/risk/test_engine_gate_properties.py']
command=[sys.executable,'-I',str(source/'scripts/linux_gate.py'),'pytest','--leg','B','--label',label,'--','--hypothesis-profile=thorough','--hypothesis-show-statistics',*paths]
log=out/'run.log'
with log.open('x',encoding='utf-8') as stream:
    process=subprocess.Popen(command,cwd=source,stdout=stream,stderr=subprocess.STDOUT)
    (out/'process.json').write_text(json.dumps({'head':manifest['head'],'pid':process.pid,'command':command,'log':str(log)},indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'label':label,'pid':process.pid,'head':manifest['head'],'required_three_files':paths}),flush=True)
    code=process.wait()
result={'head':manifest['head'],'exit':code,'source_unchanged':unchanged(),'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest(),'statistics_acceptance':'PENDING_ACTUAL_PER_PROPERTY_REVIEW'}
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
print(log.read_text(encoding='utf-8',errors='replace')[-3000:])
raise SystemExit(code)
