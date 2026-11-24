from pathlib import Path
import hashlib,json,subprocess
root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-preprimary-market-20261124')
canon=Path('C:/Users/NSDAA/CRYPTO'); out=canon/'.cache/integration/p5-preprimary-market-20261124'
paths=['src/trader/sys/service/paper_execution.py','src/trader/sys/service/paper_financial_source.py','tests/unit/service/test_native_paper_order_records.py','tests/unit/service/test_native_paper_market_refresh.py']
rows=[]
for i,path in enumerate(paths):
    data=(root/path).read_bytes()
    for mode,extra in [('format',['--check','--diff']),('check',['--output-format','concise'])]:
        argv=[str(canon/'.venv/Scripts/ruff.exe'),mode,*extra,'--no-cache','--stdin-filename',path,'-']
        p=subprocess.run(argv,cwd=root,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        (out/f'static-second-{i}-{mode}-stdout.txt').write_bytes(p.stdout);(out/f'static-second-{i}-{mode}-stderr.txt').write_bytes(p.stderr)
        rows.append({'command':argv,'exit':p.returncode,'path':path,'sha256':hashlib.sha256(data).hexdigest()})
        print(path,mode,p.returncode,p.stdout.decode('utf-8'),p.stderr.decode('utf-8'))
argv=[str(canon/'.venv/Scripts/python.exe'),'-I','-X','utf8','-m','mypy','--strict','--cache-dir',str(canon/'.cache/integration/pregate-cache/p5-preprimary-market-second'),*paths]
p=subprocess.run(argv,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
(out/'mypy-second-stdout.txt').write_bytes(p.stdout);(out/'mypy-second-stderr.txt').write_bytes(p.stderr);rows.append({'command':argv,'exit':p.returncode})
(out/'static-second.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8');print(p.stdout.decode('utf-8'),p.stderr.decode('utf-8'));raise SystemExit(any(row['exit'] for row in rows))
