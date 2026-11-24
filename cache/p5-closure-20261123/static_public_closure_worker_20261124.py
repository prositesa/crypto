"""Static preparation only: project Ruff/format stdin and fresh strict Mypy."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import time

worker = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-workers/public-closure')
canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon/'.cache/integration/p5-public-closure-20261124'
proof=json.loads((area/'adoption-proof.json').read_text(encoding='utf-8'))
files=proof['changed_paths']
mode=sys.argv[1]
out=area/('static-'+mode)
out.mkdir(exist_ok=False)
if mode=='ruff':
    rows=[]
    for name in files:
        for check,args in [('ruff',['check','--no-cache']),('format',['format','--check'])]:
            argv=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe',*args,'--stdin-filename',name,'-']
            started=time.perf_counter()
            p=subprocess.run(argv,cwd=worker,input=(worker/name).read_bytes(),capture_output=True,timeout=60)
            stem=name.replace('/','__')+'.'+check
            (out/(stem+'.stdout.txt')).write_bytes(p.stdout)
            (out/(stem+'.stderr.txt')).write_bytes(p.stderr)
            rows.append({'path':name,'check':check,'args':argv,'exit':p.returncode,'seconds':time.perf_counter()-started})
    code=max(row['exit'] for row in rows)
    result={'scope':'STATIC_PREPARATION_ONLY','checks':rows,'exit':code}
elif mode=='mypy':
    parent=canon/'.cache/integration/pregate-cache'
    cache=Path(tempfile.mkdtemp(prefix='mypy-p5-public-closure-',dir=parent)).resolve()
    assert cache.parent==parent.resolve()
    argv=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-m','mypy','--strict','--show-traceback','--cache-dir',str(cache),*files]
    started=time.perf_counter()
    p=subprocess.run(argv,cwd=worker,capture_output=True,timeout=600)
    (out/'stdout.txt').write_bytes(p.stdout)
    (out/'stderr.txt').write_bytes(p.stderr)
    code=p.returncode
    result={'scope':'STATIC_PREPARATION_ONLY','args':argv,'exit':code,'seconds':time.perf_counter()-started,'cache':str(cache)}
else:
    raise ValueError(mode)
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'mode':mode,'files':len(files),'exit':code}))
raise SystemExit(code)
