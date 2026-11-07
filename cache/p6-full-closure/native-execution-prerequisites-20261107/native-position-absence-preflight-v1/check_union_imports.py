import hashlib,importlib,json,sys
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime');C=Path(__file__).parent/'guard-group-current-union'
sys.path.insert(0,str(W/'src'))
names=['trader.execution.guard','trader.sys.service.guard_group','trader.sys.control.authority','trader.sys.service.control_fallback','trader.sys.service.control_fallback_files','trader.sys.service.recon_runtime','trader.sys.service.runtime_inputs','trader.store.repos.execution','trader.store.repos.risk_publication']
rows=[]
for name in names:
 m=importlib.import_module(name);p=Path(m.__file__).resolve();assert p.is_relative_to((W/'src').resolve()),(name,p)
 rows.append({'module':name,'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
(C/'TASK_SOURCE_IMPORTS.json').write_text(json.dumps({'status':'PASS','scope':'source import resolution only; no tests/runtime constructors/native execution','modules':rows},indent=2)+'\n',encoding='utf-8');print(json.dumps({'status':'PASS','modules':len(rows)}))
