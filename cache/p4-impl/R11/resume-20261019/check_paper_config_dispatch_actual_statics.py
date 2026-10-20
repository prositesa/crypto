from pathlib import Path
import hashlib,json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3];OUT=HERE/'paper-config-dispatch-actual-statics';OUT.mkdir()
sha=lambda b:hashlib.sha256(b).hexdigest()
fpath=HERE/'paper-config-dispatch-actual-freeze.json';fraw=fpath.read_bytes();f=json.loads(fraw)
def check():
 for n,m in f['files'].items():assert sha((ROOT/n).read_bytes())==m['sha256'],n
check(); paths=['src/trader/risk/paper_config.py','src/trader/admin/ctl/virtual_account.py','tests/unit/ctl/test_paper_config_wiring.py'];py=str(ROOT/'.venv/Scripts/python.exe');results=[]
commands=[('ruff-check',['-I','-B','-m','ruff','check','--no-cache',*paths]),('ruff-format',['-I','-B','-m','ruff','format','--check',*paths]),('mypy',['-I','-B','-m','mypy','--cache-dir='+str(OUT/'mypy-cache'),'--follow-imports=silent',*paths]),('architecture',['-I','-B','-m','pytest','-q','-p','no:cacheprovider','--basetemp=.cache/.pytest_cache/pcdrstatic','--junitxml='+str(OUT/'architecture.xml'),'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src'])]
for name,args in commands:
 done=subprocess.run([py,*args],cwd=ROOT,capture_output=True,timeout=600,check=False);(OUT/(name+'.stdout')).write_bytes(done.stdout);(OUT/(name+'.stderr')).write_bytes(done.stderr)
 results.append({'name':name,'args':args,'exitCode':done.returncode,'stdout':done.stdout.decode('utf8',errors='replace'),'stderr':done.stderr.decode('utf8',errors='replace')});check()
 print(json.dumps(results[-1]),flush=True)
receipt={'freezeSha256':sha(fraw),'all945BeforeAfterExact':True,'results':results};(OUT/'result.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf8');raise SystemExit(any(r['exitCode']!=0 for r in results))
