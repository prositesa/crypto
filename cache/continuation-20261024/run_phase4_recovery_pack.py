from pathlib import Path
import hashlib
import json
import subprocess
import sys
base=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
label=sys.argv[1]
assert label in {'SCRATCH-PARENT-VALIDATION','R11-V5-170-CEF','R0-R8-169-SCRATCH','R0-R8-175-SCRATCH','R0-R8-205-ALL-CEF','R11-165-SCRATCH','BASELINE-REUSE-VALIDATION','BASELINE-REUSE-WRONG-PROFILE','R11-HOLDS-READY','R11-SEMANTIC-42-OBSERVATION','R11-SINGLES-11-CEF','COMPOSITE-HARMLESS-VALIDATION','R11-COMPOSITE-8-CEF','KR1-CTX4-CEF','MV01-12-CEF','CREATE-SOURCE-HARMLESS-VALIDATION','MV0-M08-FOUR-SPELLINGS-CEF','KR0-18-CEF','INDEP02-NATIVE-59AC','INDEP02-NATIVE-MAPPING-V2','KR12-14-0691'}
bundle=base/'bundles'/label
raw=(bundle/'bundle.json').read_bytes()
pin=hashlib.sha256(raw).hexdigest()
review=json.loads((bundle/'root-frozen-review.json').read_bytes())
assert review['release']=='BOUNDED_H4_PACK' and review['bundle_sha256']==pin
run=base/'runs'/label
log=base/'launchers'/f'{label}.log'
assert not run.exists() and not log.exists()
command=[sys.executable,'-I',str(bundle/'host.py'),'run','--bundle',str(bundle),'--bundle-sha256',pin,'--run-dir',str(run),'--per-test-timeout','300','--pack-timeout','7200']
with log.open('x',encoding='utf-8') as handle:
    process=subprocess.Popen(command,cwd=base.parents[2],stdout=handle,stderr=subprocess.STDOUT)
    (log.parent/f'{label}-process.json').write_text(json.dumps({'pid':process.pid,'label':label,'bundle_sha256':pin,'source_head':json.loads(raw)['source_head']},indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'label':label,'pid':process.pid,'bundle_sha256':pin}),flush=True)
    code=process.wait()
result={'label':label,'exit':code,'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest()}
if (run/'results.json').exists():
    native=json.loads((run/'results.json').read_bytes())
    for key in ['status','summary','source_head','source_unchanged','private_fully_restored','completed_selected_rows','error']:
        if key in native:result[key]=native[key]
(log.parent/f'{label}-result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
raise SystemExit(code)
