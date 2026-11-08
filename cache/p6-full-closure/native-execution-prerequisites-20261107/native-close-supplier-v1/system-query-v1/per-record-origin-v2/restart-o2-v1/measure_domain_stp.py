"""HOST original pure Domain DATA only; not native Engine/Store acceptance."""
import ast
import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
sys.path[:0]=[str(root/'src'),str(root)]
from tests.unit.execution.test_plan import dispatch
from trader_domain import binance_write
from trader_domain.guard_wire import GateEffect, GateOrigin

template=dispatch().request
assert template.envelope is not None
path=root/'src/trader/execution/protection.py'
tree=ast.parse(path.read_text(encoding='utf-8'))
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='system_envelope')
namespace={'replace':replace,'GateOrigin':GateOrigin,'GateEffect':GateEffect}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec',flags=__import__('__future__').annotations.compiler_flag),namespace)
envelope=namespace['system_envelope'](template.envelope)
proposed=template.model_copy(update={'envelope':envelope,'reduce_only':True})
events=[]
tool=next(i for i in range(6) if sys.monitoring.get_tool(i) is None)
code=binance_write._stp.__code__
def raised(actual, offset, exc):
    if actual is code:
        events.append({'function':actual.co_name,'offset':offset,'exception_type':type(exc).__name__})
sys.monitoring.use_tool_id(tool,'pure-domain-stp-cause')
try:
    sys.monitoring.register_callback(tool,sys.monitoring.events.RAISE,raised)
    sys.monitoring.set_events(tool,sys.monitoring.events.RAISE)
    try:
        binance_write._stp(proposed,envelope)
    except binance_write.WriteBuildError:
        refused=True
    else:
        refused=False
finally:
    sys.monitoring.set_events(tool,0)
    sys.monitoring.register_callback(tool,sys.monitoring.events.RAISE,None)
    sys.monitoring.free_tool_id(tool)
assert sys.monitoring.get_tool(tool) is None
result={'scope':'HOST original Domain fixture/request DATA only; no Engine/Store/native authority',
        'template_stp':template.stp.value,'template_response':template.resp_type.value,
        'system_effect':envelope.effect.value,'system_origin':envelope.origin.value,
        'same_value_request_stp':proposed.stp.value,'refused':refused,'events':events,
        'monitor_cleanup':True,'source_sha256':hashlib.sha256((root/'src/trader_domain/binance_write.py').read_bytes()).hexdigest(),
        'protection_system_envelope_ast':hashlib.sha256(ast.dump(node,include_attributes=False).encode('utf-8')).hexdigest()}
out=Path(__file__).parent/'DOMAIN_STP_HOST_CAUSE.json'
out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
