from pathlib import Path
import json

root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P4-CLOSE-97E')
state=json.loads((root/'P4-THOROUGH37/state.json').read_text(encoding='utf-8'))
completed=state.get('completed',[])
print(json.dumps({'status':state.get('status'),'completed_type':type(completed).__name__,'completed_count':len(completed),'last':completed[-2:] if isinstance(completed,list) else list(completed)[-2:]}),flush=True)
run=root/'source/.cache/linux-gate/P4-CLOSE-V1/run-0001'
for p in sorted(run.iterdir()):
 if p.is_file():
  item={'file':p.name,'bytes':p.stat().st_size}
  if p.suffix=='.json':
   obj=json.loads(p.read_text(encoding='utf-8'))
   item['shape']=list(obj)[:15] if isinstance(obj,dict) else type(obj).__name__
  print(json.dumps(item),flush=True)
