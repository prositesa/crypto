import json
import sys
from pathlib import Path
events=[]
def subject():
    try:
        raise ValueError('never observed')
    except ValueError:
        return None
def callback(code,offset,error):
    if code is subject.__code__:
        events.append((code.co_name,offset,type(error).__name__))
tool=next(i for i in range(6) if sys.monitoring.get_tool(i) is None)
sys.monitoring.use_tool_id(tool,'bounded-raise-api-probe')
try:
    for event in (sys.monitoring.events.RAISE,sys.monitoring.events.EXCEPTION_HANDLED):
        sys.monitoring.register_callback(tool,event,callback)
    sys.monitoring.set_events(tool,sys.monitoring.events.RAISE|sys.monitoring.events.EXCEPTION_HANDLED)
    subject()
finally:
    sys.monitoring.set_events(tool,0)
    for event in (sys.monitoring.events.RAISE,sys.monitoring.events.EXCEPTION_HANDLED):
        sys.monitoring.register_callback(tool,event,None)
    sys.monitoring.free_tool_id(tool)
assert len(events)==2 and sys.monitoring.get_tool(tool) is None
result={'scope':'stdlib CPython API signature/cleanup probe only; no product/native proof','version':sys.version.split()[0],'events':events,'owned_cleanup':True}
(Path(__file__).parent/'RAISE_API_HOST_PROBE.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
