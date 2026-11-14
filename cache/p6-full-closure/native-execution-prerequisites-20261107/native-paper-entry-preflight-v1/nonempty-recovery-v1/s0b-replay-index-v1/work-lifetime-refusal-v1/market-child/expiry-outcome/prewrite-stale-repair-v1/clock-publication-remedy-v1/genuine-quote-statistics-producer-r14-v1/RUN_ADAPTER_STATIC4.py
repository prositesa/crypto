from pathlib import Path
import ast,hashlib,json,subprocess,sys
sys.stdout.reconfigure(encoding="utf-8")
p=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\nonempty-recovery-v1\s0b-replay-index-v1\work-lifetime-refusal-v1\market-child\expiry-outcome\prewrite-stale-repair-v1\clock-publication-remedy-v1\genuine-quote-statistics-producer-r14-v1')
w=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1'); py='C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe'
files=['src/trader/adapters/binance/'+n for n in ['market_endpoints.py','parse_market_rest.py','market_client.py']]+['tests/unit/binance_market/test_quote_statistics_24h_observation.py']; rows=[]
for logical in files:
 q=p/'adapter-candidate'/logical;s=q.read_text(encoding='utf-8');before=hashlib.sha256(q.read_bytes()).hexdigest();ast.parse(s,filename=logical);compile(s,logical,'exec')
 args=[py,'-I','-B','-m','ruff','format','--config',str(w/'pyproject.toml'),'--stdin-filename',logical,'-'];r=subprocess.run(args,cwd=w,input=s,capture_output=True,text=True,encoding='utf-8');assert r.returncode==0,(logical,r.stderr);q.write_bytes(r.stdout.encode('utf-8'))
 args=[py,'-I','-B','-m','ruff','check','--config',str(w/'pyproject.toml'),'--stdin-filename',logical,'-'];r=subprocess.run(args,cwd=w,input=r.stdout,capture_output=True,text=True,encoding='utf-8');receipt='ADAPTER_STATIC4_'+q.stem+'.txt';(p/receipt).write_text(r.stdout+r.stderr,encoding='utf-8');rows.append({'logical':logical,'before_format':before,'sha256':hashlib.sha256(q.read_bytes()).hexdigest(),'AST_compile':'PASS_NO_EXECUTION','ruff_exit':r.returncode,'receipt':receipt,'command':args});print(logical,r.returncode);print(r.stdout[:5000]+r.stderr[:1000])
(p/'ADAPTER_STATIC4.json').write_text(json.dumps({'canonical_config':str(w/'pyproject.toml'),'logical_stdin_no_INP_artifact':True,'results':rows,'runtime':'UNRUN','Mypy':'HOLD'},indent=2),encoding='utf-8')