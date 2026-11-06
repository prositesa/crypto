from pathlib import Path
import sys,json
HERE=Path(__file__).parent
ns={};exec(compile((HERE/"monitor_component.py").read_bytes(),"<captured-DATA-monitor>","exec"),ns)
class Owner:
    def _evaluate_fault(self,stage): pass
    def _judge(self): pass
assert sys.monitoring.get_tool(4) is None
m=ns["RiskStageMonitor"](Owner(),("_evaluate_fault","_judge"),{})
original=SystemExit(23)
seen=[0]
def audit(event,args):
    if event=="sys.monitoring.register_callback" and args and args[0] is None and sys.monitoring.get_tool(4)==m.NAME:
        seen[0]+=1
        if seen[0]==1: raise original
sys.addaudithook(audit)
m.start();assert m.started
try:m.stop()
except BaseException as error:assert error is original
else:raise AssertionError("DATA teardown failure not witnessed")
assert seen[0]==3 and not m.owned and m.unavailable
assert m.cleanup_errors==["SystemExit"] and not m.report()["cleanup_confirmed"]
assert sys.monitoring.get_tool(4) is None
report={"classification":"ISOLATED_STDLIB_DATA_NOT_NATIVE","python":sys.version_info[:3],"actual_teardown_audit_SystemExit":True,"all_three_unregister_attempted":True,"same_original_exception_identity":True,"owned_tool_retired":True,"uncertainty_not_hidden":True}
(HERE/"TEARDOWN_SELFTEST_RESULT.json").write_text(json.dumps(report,indent=2),encoding="utf-8");print(json.dumps(report))
