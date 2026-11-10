from __future__ import annotations
import ast,asyncio,contextlib,dataclasses,faulthandler,hashlib,json,sys,threading,time,types
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
source=Path(sys.argv[1]);raw=source.read_bytes();tree=ast.parse(raw.decode("utf-8"))
nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in {"_OriginalHttpObservation","_observe_original_http"}]
assert len(nodes)==2
class DummyHttp:
 def __init__(self):self._in_flight=0;self._settings=types.SimpleNamespace(max_concurrent_requests=4)
 def _guarded(self):return None
 def _exchange(self):return None
 def _send_on(self):return None
 def _collect(self):return None
 def _to_fault(self):return None
class DummyVerdict:
 def run_pass(self):return None
class DummyController:
 def _publish(self):return None
def dummy_copy():return None
class DummyFault:pass
real=sys.monitoring
ns={"__name__":"mechanism_DATA_only","dataclass":dataclasses.dataclass,"field":dataclasses.field,"contextmanager":contextlib.contextmanager,"asyncio":asyncio,"sys":sys,"threading":threading,"faulthandler":faulthandler,"perf_counter_ns":time.perf_counter_ns,"Httpx2Transport":DummyHttp,"VerdictPublisher":DummyVerdict,"OwnedMarketController":DummyController,"_copy_market_value":dummy_copy,"TransportFault":DummyFault}
harness_module=types.ModuleType(ns["__name__"])
harness_module.__dict__.update(ns);sys.modules[harness_module.__name__]=harness_module;ns=harness_module.__dict__
exec(compile(ast.Module(body=nodes,type_ignores=[]),"<exact_AST_extracted_observer>","exec"),ns)
helper=ns["_observe_original_http"];http=DummyHttp();http_fns=[http._guarded,http._exchange,http._send_on,http._collect,http._to_fault];cost_fns=[DummyVerdict().run_pass,DummyController()._publish,dummy_copy];codes=[x.__code__ for x in http_fns+cost_fns]
before=tuple(real.get_tool(i) for i in range(6));cases=[]
def clean():
 assert tuple(real.get_tool(i) for i in range(6))==before
 for i in range(6):
  if before[i] is None:assert real.get_events(i)==0 and all(real.get_local_events(i,c)==0 for c in codes)
async def modes():
 for mode in ("default_ON","explicit_ON","OFF"):
  kwargs={} if mode=="default_ON" else {"observe_cost":mode!="OFF"}
  with helper(http,**kwargs) as observation:
   for fn in http_fns+cost_fns:fn()
   data=observation.data();assert data["monitoring_masks"]["qualified"]
   if mode=="OFF":assert data["cost_count_total_max_ns"] is None and data["cost_open"] is None and data["cost_overlap"] is None and data["cost_measurement"]=="UNMEASURED"
   else:assert len(data["cost_count_total_max_ns"])==3 and all(v[0]==1 for v in data["cost_count_total_max_ns"].values())
   assert len(data["events"])==10
  assert observation.monitoring_masks["retired"]
  clean();cases.append({"case":mode,"pass":True,"masks":observation.monitoring_masks,"cost_output_none":observation.data()["cost_count_total_max_ns"] is None})
 error=RuntimeError("DATA-original-error")
 try:
  with helper(http,observe_cost=False):raise error
 except RuntimeError as actual:assert actual is error
 else:raise AssertionError("missing original error")
 clean();cases.append({"case":"original_error_identity","pass":True})
asyncio.run(modes())
# The harness owns/restores all deliberate prestate. The observer itself must preserve it.
for kind in ("local","global"):
 tool=next(i for i in range(6) if real.get_tool(i) is None);real.use_tool_id(tool,"HOST-owned-prestate")
 if kind=="local":real.set_local_events(tool,codes[0],real.events.PY_START)
 else:real.set_events(tool,real.events.PY_START)
 real.free_tool_id(tool)
 try:
  with helper(http,observe_cost=False):raise AssertionError("unsafe preflight yielded")
 except AssertionError:pass
 assert real.get_tool(tool) is None
 assert real.get_local_events(tool,codes[0])==(real.events.PY_START if kind=="local" else 0)
 assert real.get_events(tool)==(real.events.PY_START if kind=="global" else 0)
 real.use_tool_id(tool,"HOST-owned-prestate-cleanup")
 real.set_local_events(tool,codes[0],0);real.set_events(tool,0);real.free_tool_id(tool)
 clean();cases.append({"case":"preexisting_"+kind+"_preserved","pass":True})
class FaultProxy:
 def __init__(self,mode):self.mode=mode;self.count=0;self.injected=None
 def __getattr__(self,name):return getattr(real,name)
 def register_callback(self,tool,event,callback):
  if self.mode=="callback" and callback is not None:
   self.count+=1
   if self.count==2:
    try:return real.register_callback(tool,real.events.PY_START|real.events.PY_RETURN,callback)
    except ValueError as error:self.injected=error;raise
  return real.register_callback(tool,event,callback)
 def set_local_events(self,tool,code,mask):
  if self.mode=="mask" and mask:
   self.count+=1
   if self.count==2:
    try:return real.set_local_events(tool,code,real.events.PY_UNWIND)
    except ValueError as error:self.injected=error;raise
  return real.set_local_events(tool,code,mask)
for kind in ("callback","mask"):
 proxy=FaultProxy(kind);ns["sys"]=types.SimpleNamespace(monitoring=proxy,exception=sys.exception)
 try:
  with helper(http,observe_cost=False):raise AssertionError("partial install did not fail")
 except ValueError as error:assert error is proxy.injected
 else:raise AssertionError("missing actual CAPI refusal")
 finally:ns["sys"]=sys
 clean();cases.append({"case":"partial_"+kind+"_actual_CAPI_refusal_owned_cleanup","pass":True})
assert source.read_bytes()==raw
del sys.modules[harness_module.__name__]
print(json.dumps({"grade":"HOST_STDLIB_MECHANISM_ONLY_NOT_NATIVE_OR_SOURCE_AUTHORITY","python":sys.version.split()[0],"source_sha256":hashlib.sha256(raw).hexdigest(),"AST_sha256":hashlib.sha256(ast.dump(ast.Module(body=nodes,type_ignores=[]),include_attributes=False).encode()).hexdigest(),"cases":cases,"case_count":len(cases),"all_pass":True,"all_tools_masks_restored":True,"no_project_test_imports":True,"dummy_objects":"DATA only; not real transports/owners/Root/Store/clock/readiness","fault_harness":"Proxy delegates every operation to actual CAPI; only one invalid combined callback event/global-only local event injects real ValueError. No product callbacks substituted."}))
