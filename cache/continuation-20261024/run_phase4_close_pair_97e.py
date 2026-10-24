from pathlib import Path
import hashlib
import json
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO')
archive=root/'.cache/continuation-20261024/linux-archives/P4-CLOSE-97E'
manifest=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
assert manifest['head']=='97e636807182ccfc19058232b848c98509e4faf6'
assert len(manifest['files'])==1279
native=json.loads((archive/'P4-CATALOG-CONTRACT7/result.json').read_text(encoding='utf-8'))
assert native['head']==manifest['head'] and native['exit']==0 and native['source_unchanged'] is True
assert hashlib.sha256((archive/'P4-CATALOG-CONTRACT7/run.log').read_bytes()).hexdigest()==native['log_sha256']=='56920a4b6495ca3e03c91ab95fc9717ed10fe77598f58b74d4a355aef3557c4a'
assert all(hashlib.sha256((archive/'source'/p).read_bytes()).hexdigest()==sha for p,sha in manifest['files'].items())
out=archive/'sequential-final-pair'
out.mkdir()
state={'head':manifest['head'],'labels':['P4-CLOSE-V1','P4-CLOSE-V2'],'mode':'SEQUENTIAL_UNCHANGED_AUTHORITATIVE_GATE','results':[],'phase_acceptance':False}
def save():
 tmp=out/'state.tmp'
 tmp.write_text(json.dumps(state,indent=2),encoding='utf-8')
 tmp.replace(out/'state.json')
save()
for label in state['labels']:
 state['running_label']=label
 save()
 print(json.dumps({'starting':label,'head':manifest['head']}),flush=True)
 code=subprocess.call([sys.executable,'-I',str(root/'.cache/continuation-20261024/run_pinned_gate.py'),str(archive),'gate',label],cwd=root)
 result=json.loads((archive/('gate-'+label+'-result.json')).read_text(encoding='utf-8'))
 assert result['head']==manifest['head'] and result['exit']==code
 state['results'].append(result|{'label':label})
 state['running_label']=None
 save()
 if code!=0 or result['source_unchanged'] is not True:
  state['status']='STOPPED_AT_NATURAL_FAILED_RESULT_NO_NEXT_GATE_LAUNCHED'
  save()
  raise SystemExit(code or 1)
state['status']='TWO_GATE_RESULTS_GREEN_FORMAL_PHASE_REVIEW_STILL_REQUIRED'
save()
print(json.dumps(state),flush=True)
