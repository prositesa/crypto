from pathlib import Path
import json,sys,hashlib
HERE=Path(__file__).parent
namespace={};exec(compile((HERE/"monitor_component.py").read_bytes(),"<captured-monitor-DATA>","exec"),namespace)
Monitor=namespace["RiskStageMonitor"]
class Owner:
    def _judge(self):
        try:
            raise ValueError("DATA secret must never be emitted")
        except ValueError:
            self._evaluate_fault("record")
    def _evaluate_fault(self,stage):
        return None
    def _unit(self):
        raise TypeError("DATA secret")
owner=Owner();assert sys.monitoring.get_tool(4) is None
m=Monitor(owner,("_evaluate_fault","_judge","_unit"),{})
m.start();owner._judge()
try:owner._unit()
except TypeError:pass
m.stop();r=m.report();assert r["started"] and not r["unavailable"] and r["cleanup_confirmed"]
assert {x["event"] for x in r["events"]}=={"RAISE","UNWIND","FAULT_STAGE"}
assert any(x.get("stage")=="record" for x in r["events"])
assert all("secret" not in str(x) for x in r["events"])
assert sys.monitoring.get_tool(4) is None
m=Monitor(owner,("_evaluate_fault","_judge","_unit"),{});m.start();other=Owner();other._judge();m.stop();assert m.rows==[]
import types
m=Monitor(owner,("_evaluate_fault","_judge","_unit"),{})
original_code=Owner._unit.__code__
copy_code=original_code.replace()
assert copy_code is not original_code and copy_code==original_code
copy_function=types.FunctionType(copy_code,globals())
m.start()
try: copy_function(owner)
except TypeError: pass
m.stop();assert not m.rows and m.report()["cleanup_confirmed"]

m=Monitor(owner,("_evaluate_fault","_judge","_unit"),{});m.start();owner._evaluate_fault("PRIVATE_DATA");m.stop();assert m.unavailable and not m.rows
m=Monitor(owner,("_evaluate_fault","_judge","_unit"),{});m.start()
for _ in range(40):owner._evaluate_fault("binding")
m.stop();assert len(m.rows)==32 and m.overflow and m.report()["cleanup_confirmed"]
sys.monitoring.use_tool_id(4,"unrelated-DATA-owner")
try:
    m=Monitor(owner,("_evaluate_fault","_judge","_unit"),{});m.start();m.stop()
    assert m.unavailable and not m.started and not m.rows
    assert sys.monitoring.get_tool(4)=="unrelated-DATA-owner"
finally:sys.monitoring.free_tool_id(4)
assert sys.monitoring.get_tool(4) is None
m=Monitor(owner,("_evaluate_fault","_judge","_unit"),{})
seen=[0]
def audit(event,args):
    if event=="sys.monitoring.register_callback" and args and getattr(args[0],"__self__",None) is m:
        seen[0]+=1
        if seen[0]==2:
            raise RuntimeError("DATA partial-start audit refusal")
sys.addaudithook(audit)
m.start();m.stop()
assert m.unavailable and not m.started and not m.owned and not m.rows
assert sys.monitoring.get_tool(4) is None
result={"classification":"ISOLATED_STDLIB_DATA_NOT_PROJECT_OR_NATIVE","python":sys.version_info[:3],"controls":["actual_stage_frame","actual_raise_and_unwind","privacy_no_error_message","foreign_owner_ignored","unknown_stage_unavailable","bounded32_overflow","busy_tool_no_takeover","own_tool_freed","actual_audit_partial_start_retired","same_owner_equal_distinct_code_ignored"],"sample_events":r["events"]}
(HERE/"SELFTEST_RESULT.json").write_text(json.dumps(result,indent=2),encoding="utf-8");print(json.dumps(result))
