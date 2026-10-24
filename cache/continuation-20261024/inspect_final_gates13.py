from pathlib import Path
import json
root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives')
for label in ['P4-V1-FINAL','P4-V2-FINAL']:
 base=root/'P4-R12-FINAL'
 result=base/('gate-'+label+'-result.json')
 if result.exists():
  print(json.dumps({'label':label,'terminal':json.loads(result.read_text(encoding='utf-8'))}),flush=True)
 else:
  source=base/'source/.cache/linux-gate'/label
  runs=sorted(source.glob('run-*')) if source.exists() else []
  logs=[]
  for run in runs:
   for name in ['pytest-A.log','pytest-B.log']:
    p=run/name
    if p.exists():
     text=p.read_text(encoding='utf-8',errors='replace')
     logs.append({'log':str(p),'bytes':p.stat().st_size,'tail':text[-600:]})
  print(json.dumps({'label':label,'terminal':False,'logs':logs}),flush=True)
