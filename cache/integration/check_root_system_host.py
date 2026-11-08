from pathlib import Path
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs'
Q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1'
env=dict(os.environ);env['MYPYPATH']=str(W/'src')
P=R/'.venv/Scripts/python.exe'
commands=[['-m','ruff','check',str(W/'src/trader/sys/service/runtime_inputs.py')],['-m','ruff','format','--check',str(W/'src/trader/sys/service/runtime_inputs.py')],['-m','mypy','--config-file',str(W/'pyproject.toml'),str(W/'src/trader/sys/service/runtime_inputs.py')]]
for args in commands:
    args.append(str(W/'tests/unit/service/test_runtime_inputs.py'))
records=[]
for i,args in enumerate(commands):
    run=subprocess.run([str(P),'-I','-B','-X','utf8',*args],cwd=R,env=env,capture_output=True,encoding='utf-8',errors='replace')
    (Q/f'HOST2_STATIC_{i}.log').write_text(run.stdout+run.stderr,encoding='utf-8')
    records.append({'command':[str(P),*args],'MYPYPATH':env['MYPYPATH'],'exit':run.returncode})
    print((run.stdout+run.stderr)[-4000:],flush=True)
    (Q/'HOST2_STATIC.json').write_text(json.dumps({'records':records,'prior_unqualified':'globalPython has no Ruff; firstmanualmypy configrelative src resolvedcanonical oldmain, not consumer. Before-native preparation failures retained in tool transcript; corrected explicit projectvenv+MYPYPATH below. No productcause/readiness inferred.'},indent=2)+'\n',encoding='utf-8')
    if run.returncode:raise SystemExit(run.returncode)
