import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=B/'.claude/worktrees/project-status-remaining-dd262f';O=pathlib.Path(__file__).parent
paths=['src/trader/store/repos/risk_publication.py','src/trader/sys/service/native_risk_reads.py','tests/unit/service/test_native_risk_reads.py'];exe=str(B/'.venv/Scripts/python.exe')
result={}
for name,args in [('ruff',['ruff','check','--no-cache',*paths]),('format',['ruff','format','--no-cache','--check',*paths]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(O/'mypy-cache'),*paths])]:
    r=subprocess.run([exe,'-I','-B','-m',*args],cwd=W,capture_output=True);raw=r.stdout+r.stderr
    (O/(name+'-first.log')).write_bytes(raw);result[name]={'exit':r.returncode,'sha256':hashlib.sha256(raw).hexdigest()}
    (O/'STATIC-FIRST.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(name,r.returncode,raw.decode('utf-8',errors='replace')[:4500],flush=True)
    if r.returncode:raise SystemExit(r.returncode)
