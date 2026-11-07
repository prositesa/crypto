import hashlib,json
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime');C=Path(__file__).parent/'guard-group-current-union'
checked=[];bad=[]
for p in sorted((W/'tests/hardening/h5/rows').glob('*.json')):
 for row in json.loads(p.read_text(encoding='utf-8')):
  if row.get('kind') not in ('RUN','EQUIVALENT'):continue
  module=row['module'];base=W if module.startswith('tests.') else W/'src'
  target=base/Path(*module.split('.')).with_suffix('.py')
  if not target.is_file():target=base/Path(*module.split('.'))/'__init__.py'
  if not target.is_file():raise SystemExit('MISSING_MODULE:'+module)
  count=target.read_text(encoding='utf-8').count(row['anchor'])
  item={'id':row['id'],'path':str(target.relative_to(W)),'count':count,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}
  checked.append(item)
  if count!=1:bad.append(item)
q={'kind':'ANCHOR_INVENTORY_ONLY_NOT_H1_H5_EXECUTION','checked':len(checked),'bad':bad,'rows':checked}
(C/'CURRENT_ANCHOR_INPUTS.json').write_text(json.dumps(q,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'checked':len(checked),'bad':bad}));raise SystemExit(bool(bad))
