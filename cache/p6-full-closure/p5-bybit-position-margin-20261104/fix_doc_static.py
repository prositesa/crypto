from pathlib import Path
import ast,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104';name='src/trader/adapters/bybit/recon_reads.py';p=out/'files'/name;raw=p.read_bytes();(out/'before-doc-wrap-recon.py').write_bytes(raw);t=raw.decode('utf-8').replace('configuration reads beyond account margin facts and the liquidation history; each needs an exact read row in the scope rule\n','configuration reads beyond account margin facts and the liquidation history; each needs an exact\nread row in the scope rule\n');p.write_bytes(t.encode('utf-8'))
a=ast.parse(raw.decode('utf-8'));b=ast.parse(t);a.body=a.body[1:];b.body=b.body[1:];assert ast.dump(a)==ast.dump(b)
python=str(root/'.venv/Scripts/python.exe');checks=[]
for mode in [('check',),('format','--check')]:
    argv=[python,'-I','-m','ruff',*mode,'--no-cache','--config',str(root/'pyproject.toml'),'--stdin-filename',name,'-'];r=subprocess.run(argv,input=p.read_bytes(),capture_output=True,check=False);checks.append({'argv':argv,'exit':r.returncode,'stdout':r.stdout.decode('utf-8'),'stderr':r.stderr.decode('utf-8')})
(out/'ruff-doc-fix.json').write_bytes((json.dumps(checks,indent=2)+'\n').encode('utf-8'));print(json.dumps(checks))
