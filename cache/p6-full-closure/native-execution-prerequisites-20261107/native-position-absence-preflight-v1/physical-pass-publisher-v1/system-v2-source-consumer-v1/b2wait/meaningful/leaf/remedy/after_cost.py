from __future__ import annotations
import hashlib, importlib.util, inspect, json, sys, time, traceback
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
sys.path.insert(0,str(W/'src'))
path=W/'tests/unit/domain/test_native_recon_schema_adapter.py'
spec=importlib.util.spec_from_file_location('_pure_recon_schema_after',path)
assert spec is not None and spec.loader is not None
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)
assert Path(module.publication.__file__).resolve()==(W/'src/trader_domain/exec_publication.py').resolve()
assert not any(n.startswith('trader.') for n in sys.modules)
results=[]
for name,fn in vars(module).copy().items():
    if not name.startswith('test_') or not inspect.isfunction(fn): continue
    started=time.perf_counter_ns()
    try: fn()
    except BaseException as exc:
        traceback.print_exc()
        results.append({'selector':name,'status':'RED','type':type(exc).__name__})
        break
    results.append({'selector':name,'status':'PASS','elapsed_ns':time.perf_counter_ns()-started})
    print('PASS',name,flush=True)
packet={'grade':'PURE_L0_HOST_CODEC_METADATA_NOT_NATIVE_RUNTIME','results':results,'source_sha256':hashlib.sha256((W/'src/trader_domain/exec_publication.py').read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'runtime_imports':False,'dependency_entries':len(module.publication._RECON_SCHEMA_DEPENDENCIES),'limit':'No Source/Writer/Root/factory/financial/native/B2/phase acceptance or runtime speed claim.'}
(Q/'COST_AFTER_RESULT.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))
raise SystemExit(0 if all(r['status']=='PASS' for r in results) else 1)
