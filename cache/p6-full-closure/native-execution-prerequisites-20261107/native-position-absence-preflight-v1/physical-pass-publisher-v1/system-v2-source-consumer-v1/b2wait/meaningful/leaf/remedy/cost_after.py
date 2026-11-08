from __future__ import annotations
import hashlib,importlib.util,json,sys,time
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
sys.path.insert(0,str(W/'src'))
import trader_domain.exec_publication as p
from pydantic import TypeAdapter
assert Path(p.__file__).resolve()==(W/'src/trader_domain/exec_publication.py').resolve()
assert hashlib.sha256(Path(p.__file__).read_bytes()).hexdigest() != 'b0fa628a746370c7f5b27882920b58d65699e6d1de4f20833e18ab372a779b68'
assert not any(n.startswith('trader.') for n in sys.modules)
measurements=[]
for _ in range(5):
    start=time.perf_counter_ns(); actual=p._recon_schema_adapter(); guard=time.perf_counter_ns()-start
    start=time.perf_counter_ns(); fresh=TypeAdapter(p.ReconPublicationData); compile_ns=time.perf_counter_ns()-start
    measurements.append({'metadata_guard_ns':guard,'returns_original_fixed_adapter':actual is p._RECON_SCHEMA_ADAPTER,'fresh_original_compile_ns':compile_ns})
layout=p._recon_schema_metadata_layout.__code__
definition=p._recon_schema_definition.__code__
class_definition=p._recon_schema_class_definition.__code__
counts={layout:0,definition:0,class_definition:0}
def entered(code,offset):
    if code in counts: counts[code]+=1
tool=next(i for i in range(6) if sys.monitoring.get_tool(i) is None)
sys.monitoring.use_tool_id(tool,'recon-declaration-metadata-count')
try:
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_START,entered)
    for code in counts: sys.monitoring.set_local_events(tool,code,sys.monitoring.events.PY_START)
    actual=p._recon_schema_adapter()
    assert actual is p._RECON_SCHEMA_ADAPTER
finally:
    for code in counts: sys.monitoring.set_local_events(tool,code,0)
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_START,None)
    sys.monitoring.free_tool_id(tool)
packet={'grade':'HOST_DECLARATION_METADATA_ONLY_NOT_NATIVE_CAUSE','source_sha256':hashlib.sha256(Path(p.__file__).read_bytes()).hexdigest(),'measurements':measurements,'one_adapter_check_metadata_counts':{c.co_name:n for c,n in counts.items()},'runtime_imports':False,'limits':'No actual Source pass/clock/owner/data workload. All measured pureL0 fresh-schema checks return fixed adapter; cannot establish native eligibility, first-PRIMARY deadline cause or compiler counts. No native observer claimed.'}
(Q/'HOST_COST_AFTER.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))
