"""Required first R14 thorough run; retain raw statistics and immutable source identity."""
import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
out=root/'.cache/continuation-20261024/linux-archives/P4-R14'
source=out/'source'
manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8'))
tests=['tests/unit/risk/test_risk_math_properties.py','tests/unit/risk/test_engine_limit_properties.py','tests/unit/risk/test_engine_gate_properties.py']
def unchanged():
    return all(hashlib.sha256((source/name).read_bytes()).hexdigest()==sha for name,sha in manifest['files'].items())
assert unchanged()
expected=[]
for name in tests:
    for node in ast.parse((source/name).read_text(encoding='utf-8')).body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith('test_') and any(isinstance(d,ast.Call) and isinstance(d.func,ast.Name) and d.func.id=='given' for d in node.decorator_list):
            expected.append(name+'::'+node.name)
assert expected
log=out/'thorough-P4-R14.log'
assert not log.exists()
command=[sys.executable,'-I',str(source/'scripts/linux_gate.py'),'pytest','--leg','B','--label','P4-R14-THOROUGH','--','--hypothesis-profile=thorough','--hypothesis-show-statistics',*tests]
print(json.dumps({'head':manifest['head'],'command':command,'expected_properties':len(expected),'log':str(log)}),flush=True)
with log.open('w',encoding='utf-8') as h:
    process=subprocess.Popen(command,cwd=source,stdout=h,stderr=subprocess.STDOUT)
    (out/'thorough-P4-R14-process.json').write_text(json.dumps({'head':manifest['head'],'pid':process.pid,'command':command,'expected':expected,'log':str(log)},indent=2),encoding='utf-8')
    code=process.wait()
raw=log.read_text(encoding='utf-8')
headers=list(re.finditer(r'(?m)^(tests/[^\n]+::[^\n]+):\s*$',raw))
statistics={}
for n,match in enumerate(headers):
    end=headers[n+1].start() if n+1<len(headers) else len(raw)
    counts=[int(value) for value in re.findall(r'(\d+) passing examples',raw[match.end():end])]
    statistics[match.group(1)]=counts
missing=[name for name in expected if not any(key==name or key.startswith(name+'[') for key in statistics)]
counts_ok=bool(statistics) and not missing and all(counts and max(counts)==10000 for counts in statistics.values())
record={'head':manifest['head'],'exit':code,'source_unchanged':unchanged(),'statistics':statistics,'expected_properties':expected,'missing_statistics':missing,'counts_proven_10000_each':counts_ok,'raw_sha256':hashlib.sha256(log.read_bytes()).hexdigest(),'phase_acceptance_recorded':False}
(out/'thorough-P4-R14-result.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in record.items() if k not in {'statistics','expected_properties'}}),flush=True)
print(raw[-12000:])
raise SystemExit(code if code else (0 if counts_ok else 1))
