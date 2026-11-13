"""Run only mypy with original-source shadows and exact input receipt."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

E=Path(__file__).parent
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
label=sys.argv[1]
candidate=E/(sys.argv[3] if len(sys.argv)>3 else '')/'candidate'
paths={p.relative_to(candidate).as_posix():p for p in candidate.rglob('*.py')}
if len(sys.argv)>2 and sys.argv[2] in {'with-pps','with-tests'}:
    name='src/trader/sys/service/paper_protection_source.py'
    if name not in paths:
        paths[name]=E/'pps-receiver-candidate'/name
pins={name:hashlib.sha256(p.read_bytes()).hexdigest() for name,p in paths.items()}
argv=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-B','-m','mypy','--cache-dir',str(E/'mypy-cache')]
for name,p in paths.items():
    argv.extend(('--shadow-file',name,str(p)))
argv.extend(paths)
if len(sys.argv)>2 and sys.argv[2]=='with-tests':
    tests=[E/'pps-receiver-candidate/tests/unit/service/test_native_paper_receiver_reads.py',E/'tests-candidate/tests/unit/service/test_native_paper_query_journal.py',E/'tests-candidate/tests/unit/service/test_native_paper_query_lifecycle.py']
    argv.extend(str(p) for p in tests)
    paths.update({str(p.relative_to(E)):p for p in tests})
    pins={name:hashlib.sha256(p.read_bytes()).hexdigest() for name,p in paths.items()}
(E/(label+'_START.json')).write_text(json.dumps({'argv':argv,'cwd':str(W),'sha256':pins},indent=2)+'\n',encoding='utf-8')
result=subprocess.run(argv,cwd=W,capture_output=True,check=False)
after={name:hashlib.sha256(p.read_bytes()).hexdigest() for name,p in paths.items()}
(E/(label+'.stdout.log')).write_bytes(result.stdout)
(E/(label+'.stderr.log')).write_bytes(result.stderr)
(E/(label+'_RESULT.json')).write_text(json.dumps({'exit':result.returncode,'identity_before':pins,'identity_after':after,'identity_qualified':pins==after},indent=2)+'\n',encoding='utf-8')
print(result.stdout.decode('utf-8'))
print(result.stderr.decode('utf-8'))
raise SystemExit(result.returncode or int(pins!=after))
