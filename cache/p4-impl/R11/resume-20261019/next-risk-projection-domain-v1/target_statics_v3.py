from pathlib import Path
from datetime import datetime,timezone
import ast,hashlib,json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
OUT=HERE/('statics-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));OUT.mkdir()
sha=lambda b:hashlib.sha256(b).hexdigest();rows=[]
actual={name:sha((ROOT/name).read_bytes()) for name in ('src/trader_domain/paper_config.py','tests/unit/risk/test_paper_config_source.py')}
for candidate,canonical in [('paper_config.candidate.py','src/trader_domain/paper_config.py'),('test_paper_config_source.candidate.py','tests/unit/risk/test_paper_config_source.py')]:
 path=HERE/candidate;(OUT/(candidate+'.input')).write_bytes(path.read_bytes())
 for step,args in [('safe-fix',['check','--fix','--no-cache']),('format',['format'])]:
  before=path.read_bytes();cmd=[str(ROOT/'.venv/Scripts/ruff.exe'),*args,'--config',str(ROOT/'pyproject.toml'),'--stdin-filename',str(ROOT/canonical),'-'];done=subprocess.run(cmd,input=before,capture_output=True,check=False)
  (OUT/(candidate+'.'+step+'.stdout')).write_bytes(done.stdout);(OUT/(candidate+'.'+step+'.stderr')).write_bytes(done.stderr)
  if done.returncode not in (0,1) or not done.stdout:raise RuntimeError(done.stderr.decode())
  path.write_bytes(done.stdout);rows.append({'candidate':candidate,'step':step,'exit':done.returncode,'before':sha(before),'after':sha(done.stdout)})
 for step,args in [('ruff-check',['check','--no-cache','--output-format','json']),('ruff-format',['format','--check'])]:
  cmd=[str(ROOT/'.venv/Scripts/ruff.exe'),*args,'--config',str(ROOT/'pyproject.toml'),'--stdin-filename',str(ROOT/canonical),'-'];done=subprocess.run(cmd,input=path.read_bytes(),capture_output=True,check=False)
  (OUT/(candidate+'.'+step+'.stdout')).write_bytes(done.stdout);(OUT/(candidate+'.'+step+'.stderr')).write_bytes(done.stderr)
  rows.append({'candidate':candidate,'step':step,'exit':done.returncode,'diagnostics':json.loads(done.stdout) if step=='ruff-check' else {'stdout_sha256':sha(done.stdout),'stderr_sha256':sha(done.stderr)}})
mirror=OUT/'package'
for name in ('src/trader_domain/__init__.py','src/trader/__init__.py','src/trader/risk/__init__.py','tests/__init__.py','tests/unit/__init__.py','tests/unit/risk/__init__.py'):
 dest=mirror/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes((ROOT/name).read_bytes())
borrow=HERE.parent/'next-risk-projection-owner-v1/risk.candidate.py';borrow_bytes=borrow.read_bytes()
for source,relative in [(HERE/'paper_config.candidate.py','src/trader_domain/paper_config.py'),(HERE/'test_paper_config_source.candidate.py','tests/unit/risk/test_paper_config_source.py'),(borrow,'src/trader/risk/paper_config.py')]:
 (mirror/relative).write_bytes(borrow_bytes if source == borrow else source.read_bytes())
cmd=[str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy','--strict','--follow-imports=silent','--cache-dir='+str(OUT/'mypy-cache'),str(mirror/'src/trader_domain/paper_config.py'),str(mirror/'src/trader/risk/paper_config.py'),str(mirror/'tests/unit/risk/test_paper_config_source.py')]
done=subprocess.run(cmd,cwd=ROOT,capture_output=True,check=False,timeout=600);(OUT/'mypy.stdout').write_bytes(done.stdout);(OUT/'mypy.stderr').write_bytes(done.stderr);rows.append({'step':'combined-strict-mypy','exit':done.returncode,'command':cmd})
old=ast.parse((HERE/'test_paper_config_source.before.py').read_bytes());new=ast.parse((HERE/'test_paper_config_source.candidate.py').read_bytes());newfunc={n.name:n for n in new.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
for n in ast.walk(newfunc['test_direct_risk_registration_rejects_fake_bound_native_producer_before_callback']):
 if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='_NativePaperConfigLoad':n.keywords=[k for k in n.keywords if k.arg!='risk_selection']
oldfunc=[n for n in old.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]
assert all(ast.dump(n,include_attributes=False)==ast.dump(newfunc[n.name],include_attributes=False) for n in oldfunc),'oldtestfunctionchanged'
after={name:sha((ROOT/name).read_bytes()) for name in actual};assert actual==after;assert borrow.read_bytes()==borrow_bytes
receipt={'schema':'same-r11-cache-domain-common-static-v3','directory':str(OUT),'candidatePins':{name:{'bytes':(HERE/name).stat().st_size,'sha256':sha((HERE/name).read_bytes())} for name in ('paper_config.candidate.py','test_paper_config_source.candidate.py')},'borrowedRiskCandidate':{'path':str(borrow),'sha256':sha(borrow_bytes)},'checks':rows,'oldFunctionsAndTestIdsPreservedExceptRequiredNeutralArgument':True,'oldFunctionCount':len(oldfunc),'actualSource2BeforeAfterExact':actual==after,'functionalRuns':False,'productImports':False,'allFinalChecksPass':all(r['exit']==0 for r in rows if r['step'] in ('ruff-check','ruff-format','combined-strict-mypy'))}
(OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf8');print(json.dumps(receipt));raise SystemExit(not receipt['allFinalChecksPass'])
