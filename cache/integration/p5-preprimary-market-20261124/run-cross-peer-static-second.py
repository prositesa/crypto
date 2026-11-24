from pathlib import Path
import hashlib,json,subprocess
canon=Path('C:/Users/NSDAA/CRYPTO');root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-preprimary-market-20261124');out=canon/'.cache/integration/p5-preprimary-market-20261124';paths=['tests/unit/service/native_paper_market_peer.py','tests/unit/service/test_native_paper_market_delivery.py','tests/unit/service/test_native_paper_market_refresh.py'];rows=[]
for i,path in enumerate(paths):
    data=(root/path).read_bytes()
    for mode,extra in [('format',['--check','--diff']),('check',['--output-format','concise'])]:
        argv=[str(canon/'.venv/Scripts/ruff.exe'),mode,*extra,'--no-cache','--stdin-filename',path,'-'];r=subprocess.run(argv,cwd=root,input=data,capture_output=True);(out/f'cross-peer-static-second-{i}-{mode}-stdout.txt').write_bytes(r.stdout);(out/f'cross-peer-static-second-{i}-{mode}-stderr.txt').write_bytes(r.stderr);rows.append({'command':argv,'path':path,'sha256':hashlib.sha256(data).hexdigest(),'exit':r.returncode});print(path,mode,r.returncode,r.stdout.decode('utf-8'),r.stderr.decode('utf-8'))
argv=[str(canon/'.venv/Scripts/python.exe'),'-I','-X','utf8','-m','mypy','--strict','--cache-dir',str(canon/'.cache/integration/pregate-cache/p5-cross-peer-second'),*paths];r=subprocess.run(argv,cwd=root,capture_output=True);(out/'cross-peer-mypy-second-stdout.txt').write_bytes(r.stdout);(out/'cross-peer-mypy-second-stderr.txt').write_bytes(r.stderr);rows.append({'command':argv,'exit':r.returncode});(out/'cross-peer-static-second.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8');print(r.stdout.decode('utf-8'),r.stderr.decode('utf-8'));raise SystemExit(any(row['exit'] for row in rows))


