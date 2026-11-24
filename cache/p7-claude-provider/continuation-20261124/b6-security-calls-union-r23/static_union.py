from pathlib import Path
import ast,hashlib,json,subprocess
R=Path(__file__).resolve().parent
S=R/'shadow'
paths=[row['path'] for row in json.loads((R/'SOURCE_PATHS.json').read_text())]
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before={p:h(S/p) for p in paths}
parsed={p:len(ast.parse((S/p).read_bytes(),filename=p).body) for p in paths}
checks=[]
for tool,args in [('ruff-check',[r'C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check',*paths]),('ruff-format',[r'C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check',*paths]),('normal-strict-mypy',[r'C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe','--config-file','pyproject.toml','--cache-dir','../mypy-cache',*paths])]:
 result=subprocess.run(args,cwd=S,capture_output=True,text=True)
 checks.append({'tool':tool,'argv':args,'cwd':str(S),'exit':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
after={p:h(S/p) for p in paths}
assert before==after
result={'format':'p7.b6.r23.static.v1','verdict':'GREEN' if all(x['exit']==0 for x in checks) else 'RED','source':{p:{'sha256':before[p],'bytes':(S/p).stat().st_size,'AST':'PARSED','top_level_nodes':parsed[p]} for p in paths},'checks':checks,'source_before_after_held':True,'normal_project_strict_mypy':True,'product_imports_or_tests_executed':False,'runtime_executed':False,'independent_review_granted':False}
(R/'STATIC.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'verdict':result['verdict'],'source_files':len(paths),'AST_files':len(parsed),'tools':[{k:x[k] for k in ['tool','exit','stdout','stderr']} for x in checks]},indent=2))
