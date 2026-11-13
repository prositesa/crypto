from pathlib import Path
import ast,hashlib,json,subprocess,sys
E=Path(__file__).parent
W=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_716d3a0b-6d1-1')
files=('src/trader/risk/native_paper.py','src/trader/store/repos/paper.py')
rows=[]
for logical in files:
 p=E/'candidate'/logical;b=p.read_bytes();ast.parse(b.decode('utf-8'));compile(b,str(p),'exec',dont_inherit=True)
 raw=E/'raw-before-static2'/logical;raw.parent.mkdir(parents=True,exist_ok=True);raw.write_bytes(b)
 argv=[sys.executable,'-I','-B','-m','ruff','format','--config',str(W/'pyproject.toml'),'--stdin-filename',logical,'-']
 s=subprocess.run(argv,input=b,capture_output=True,check=False);rows.append({'file':logical,'action':'format','exit':s.returncode,'stderr':s.stderr.decode('utf-8'),'before':hashlib.sha256(b).hexdigest(),'after':hashlib.sha256(s.stdout).hexdigest()})
 if s.returncode:break
 p.write_bytes(s.stdout)
 for action,parts in [('check',['check','--output-format','json']),('format_check',['format','--check'])]:
  argv=[sys.executable,'-I','-B','-m','ruff',*parts,'--config',str(W/'pyproject.toml'),'--stdin-filename',logical,'-']
  s=subprocess.run(argv,input=p.read_bytes(),capture_output=True,check=False);rows.append({'file':logical,'action':action,'exit':s.returncode,'stdout':s.stdout.decode('utf-8'),'stderr':s.stderr.decode('utf-8'),'source_sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
(E/'SOURCE_STATIC2.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
print(json.dumps(rows,indent=2))
raise SystemExit(1 if any(v['exit'] for v in rows) else 0)
