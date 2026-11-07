from pathlib import Path
import ast,hashlib,json
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-attestd-runkinds')
out=[]
for name in ['test_image_context.py','test_brain_clock_daemon_relay.py','test_brain_status_cancel_native.py']:
 p=W/'tests/unit/deploy'/name
 for node in ast.walk(ast.parse(p.read_text(encoding='utf-8'))):
  if isinstance(node,ast.Dict):
   for k,v in zip(node.keys,node.values,strict=True):
    if isinstance(k,ast.Constant) and isinstance(k.value,str) and k.value.endswith('.py') and isinstance(v,ast.Constant) and isinstance(v.value,str) and len(v.value)==64:
     source=W/'deploy/router'/k.value
     if source.exists():
      actual=hashlib.sha256(source.read_bytes()).hexdigest()
      if actual!=v.value: out.append({'test':name,'file':k.value,'before':v.value,'actual':actual})
print(json.dumps(out,indent=2))
