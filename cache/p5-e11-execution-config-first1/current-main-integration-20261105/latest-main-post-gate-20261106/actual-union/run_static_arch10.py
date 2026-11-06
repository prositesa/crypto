from pathlib import Path
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');D=R/'.cache/p5-e11-execution-config-first1/current-main-integration-20261105/latest-main-post-gate-20261106/actual-union';F=R/'.cache/continuation-20261024/linux-archives/P5-E11-TRAIN1-UNION-PREFLIGHT'
m=json.loads((F/'manifest.json').read_text(encoding='utf-8'));selectors=(D.parent/'AFFECTED_ARCHITECTURE_SELECTION.txt').read_text(encoding='utf-8').splitlines()
def guard():
 assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==m['head']
 assert not subprocess.check_output(['git','status','--porcelain'],cwd=W,text=True).strip()
 assert Path(subprocess.check_output(['git','rev-parse','--path-format=absolute','--git-common-dir'],cwd=W,text=True).strip()).resolve()==R/'.git'
 assert hashlib.sha256((F/'source.zip').read_bytes()).hexdigest()==m['archive_sha256']
 for p,h in m['files'].items():
  assert hashlib.sha256((W/p).read_bytes()).hexdigest()==h,p
  assert hashlib.sha256((F/'source'/p).read_bytes()).hexdigest()==h,p
 return {'head':m['head'],'zip':m['archive_sha256'],'files':len(m['files']),'held':True}
for sel in selectors:
 p,n=sel.split('::');t=ast.parse((F/'source'/p).read_text(encoding='utf-8'));assert any(isinstance(x,ast.FunctionDef) and x.name==n for x in t.body)
 for x in ast.walk(t):
  if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='parametrize' and x.args:
   a=x.args[0];names=[]
   if isinstance(a,ast.Constant) and isinstance(a.value,str):names=a.value.split(',')
   elif isinstance(a,(ast.Tuple,ast.List)) and all(isinstance(e,ast.Constant) and isinstance(e.value,str) for e in a.elts):names=[e.value for e in a.elts]
   assert 'request' not in [e.strip() for e in names]
assert len(subprocess.check_output(['docker','ps','-q']).splitlines())<=6
before=guard();results=[]
for phase,args in [('tools',['tool','all','--label','P5-E11-UNION-TOOLS']),('arch10',['pytest','--leg','A','--label','P5-E11-UNION-ARCH10','--',*selectors])]:
 cmd=['C:/Python314/python.exe','-I','-B','scripts/linux_gate.py',*args]
 with (D/(phase+'.log')).open('w',encoding='utf-8') as log:done=subprocess.run(cmd,cwd=W,stdout=log,stderr=subprocess.STDOUT)
 after=guard();results.append({'phase':phase,'exit':done.returncode,'command':cmd,'before':before,'after':after,'log_sha256':hashlib.sha256((D/(phase+'.log')).read_bytes()).hexdigest()});(D/'preflight-result.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
 if done.returncode:raise SystemExit(done.returncode)
