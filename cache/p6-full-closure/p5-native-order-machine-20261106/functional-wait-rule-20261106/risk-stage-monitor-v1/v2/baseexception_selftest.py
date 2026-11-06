from pathlib import Path
import sys,json
HERE=Path(__file__).parent
ns={};exec(compile((HERE.parent/"monitor_component.py").read_bytes(),"<captured-DATA-monitor>","exec"),ns)
class Owner:
    def _evaluate_fault(self,stage): pass
    def _judge(self): pass
assert sys.monitoring.get_tool(4) is None
m=ns["RiskStageMonitor"](Owner(),("_evaluate_fault","_judge"),{})
original=SystemExit(19)
seen=[0]
def audit(event,args):
    if event=="sys.monitoring.register_callback" and args and getattr(args[0],"__self__",None) is m:
        seen[0]+=1
        if seen[0]==2: raise original
sys.addaudithook(audit)
try:
    try:
        m.start()
    finally:
        m.stop()
except BaseException as error:
    assert error is original
else:
    raise AssertionError("DATA startup failure not witnessed")
assert seen[0]==2 and not m.owned and not m.started
assert sys.monitoring.get_tool(4) is None
report={"classification":"ISOLATED_STDLIB_DATA_NOT_NATIVE","python":sys.version_info[:3],"actual_audit_BaseException_after_owned_allocation":True,"same_original_exception_identity":True,"owned_tool_state_retired":True}
(HERE/"BASEEXCEPTION_SELFTEST_RESULT.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report))
