"""Static-check the candidate in its real repository-relative lint scope."""
from pathlib import Path
import hashlib,json,subprocess
C=Path('C:/Users/NSDAA/CRYPTO');R=C/'.claude/worktrees/p6-phase-join-01a20b61';O=C/'.cache/integration/p6-phase-join-01a20b61/p5-order-enum-literal-pins-v1';P='tests/unit/service/test_native_paper_order_records.py';data=(O/'test_native_paper_order_records.py').read_bytes()
tool=C/'.venv/Scripts/ruff.exe'
results=[]
for name,args in [('check',['check','--no-cache','--stdin-filename',P,'-']),('format',['format','--check','--stdin-filename',P,'-'])]:
    proc=subprocess.run([str(tool),*args],input=data,capture_output=True,cwd=R)
    (O/('ruff-'+name+'.stdout')).write_bytes(proc.stdout);(O/('ruff-'+name+'.stderr')).write_bytes(proc.stderr)
    results.append({'step':name,'exit':proc.returncode,'stdout':proc.stdout.decode(errors='replace'),'stderr':proc.stderr.decode(errors='replace')})
record={'format':'p6.p5.two-literal-pins.static.v1','sha256':hashlib.sha256(data).hexdigest(),'source_context':str(R),'effective_filename':P,'results':results,'original_preparation_refusal':'Initial Ruff invocation against the CACHE absolute file lost repository tests/** per-file context and reported363 inherited findings. Also a console-only read without -Xutf8 hit cp1256 UnicodeEncodeError. Neither was a product/source change; proper stdin-filename/cwd restores the real static contract. No --fix or source edit.'}
(O/'STATIC.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode());print(json.dumps(record));assert all(x['exit']==0 for x in results)
