import ast,hashlib,json,subprocess,time
from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO'); W=Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO'); O=R/'.cache/p5-e11-execution-config-first1/current-main-integration-20261105/latest-main-post-gate-20261106/actual-union'; F=R/'.cache/continuation-20261024/linux-archives/P5-E11-TRAIN1-UNION-FULL-20261106'
m=json.loads((F/'manifest.json').read_text(encoding='utf-8')); selectors=(O.parent/'AFFECTED_ARCHITECTURE_SELECTION.txt').read_text(encoding='utf-8').splitlines()
def guard():
 assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==m['head']
 assert not subprocess.check_output(['git','status','--porcelain'],cwd=W,text=True).strip()
 assert hashlib.sha256((F/'source.zip').read_bytes()).hexdigest()==m['archive_sha256']
 for n,h in m['files'].items():
  assert hashlib.sha256((W/n).read_bytes()).hexdigest()==h,n
  assert hashlib.sha256((F/'source'/n).read_bytes()).hexdigest()==h,n
 data=subprocess.check_output(['git','diff','--exit-code','HEAD','--'],cwd=W);assert not data
 return {'head':m['head'],'archive_sha256':m['archive_sha256'],'files':len(m['files']),'status':'HELD'}
for x in selectors:
 f,n=x.split('::');t=ast.parse((F/'source'/f).read_text(encoding='utf-8'));assert any(isinstance(a,ast.FunctionDef) and a.name==n for a in t.body)
 for a in ast.walk(t):
  if isinstance(a,ast.Call) and isinstance(a.func,ast.Attribute) and a.func.attr=='parametrize' and a.args and isinstance(a.args[0],ast.Constant) and isinstance(a.args[0].value,str):assert 'request' not in a.args[0].value.replace(' ','').split(',')
assert len(subprocess.check_output(['docker','ps','-q']).splitlines())<=6, 'existing capacity breach; official acquire_slot independently bounds each new job to six'
before=guard();(O/'full-before.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
cmd=['C:/Python314/python.exe','-I','-B','scripts/linux_gate.py','gate','--label','P5-E11-TRAIN1-UNION-FULL-20261106']
with (O/'full-raw.log').open('w',encoding='utf-8') as log:r=subprocess.run(cmd,cwd=W,stdout=log,stderr=subprocess.STDOUT)
after=guard();result={'returncode':r.returncode,'command':cmd,'before':before,'after':after,'raw_sha256':hashlib.sha256((O/'full-raw.log').read_bytes()).hexdigest()};(O/'full-result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');raise SystemExit(r.returncode)
