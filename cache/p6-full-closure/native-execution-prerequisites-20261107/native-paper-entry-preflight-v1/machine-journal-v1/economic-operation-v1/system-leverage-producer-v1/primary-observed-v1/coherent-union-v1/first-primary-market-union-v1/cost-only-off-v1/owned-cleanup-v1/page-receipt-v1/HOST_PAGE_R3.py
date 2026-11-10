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
for kind in ("local",):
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

# New PAGE tests use exact extracted collector/hooks, real CP3.14 C API and explicit
# standalone DATA classes/codes only. No project/test module or native owner import.
from enum import StrEnum
from itertools import pairwise
from typing import cast
from pydantic import BaseModel
class HttpResponse(BaseModel):
 status:int
 body:bytes
 elapsed_ms:int
@dataclasses.dataclass(frozen=True,slots=True)
class ExchangeNow:
 now_ms:int
 uncertainty_ms:int
@dataclasses.dataclass(frozen=True,slots=True)
class KlineBar:
 open_time_ms:int
 close_time_ms:int
@dataclasses.dataclass(frozen=True,slots=True)
class KlinePage:
 bars:tuple
 end_ms:object
 fetched_utc_ns:int
 forming_dropped:bool
@dataclasses.dataclass(frozen=True,slots=True)
class Candle:
 open_time_ms:int
 close_time_ms:int
@dataclasses.dataclass(frozen=True,slots=True)
class HistoryMerge:
 added:int=0
 unchanged:int=0
 replaced:int=0
 refused:int=0
 trimmed:int=0
class Timeframe(StrEnum):M1="1m"
@dataclasses.dataclass(frozen=True,slots=True)
class SeriesJob:
 symbol:str
 timeframe:Timeframe
class MarketRestFault(StrEnum):TIMEOUT="TIMEOUT"
class MarketRestError(Exception):
 def __init__(self,fault):super().__init__("DATA-only");self.fault=fault
class MarketSourcePublishStatus(StrEnum):
 PUBLISHED="PUBLISHED"
 STALE="STALE"
for name in ['HttpResponse','ExchangeNow','KlineBar','KlinePage','Candle','HistoryMerge','Timeframe','SeriesJob','MarketRestFault','MarketRestError','MarketSourcePublishStatus','BaseModel','pairwise','cast']:
 ns[name]=globals()[name]
for name in ['FunctionType','GetSetDescriptorType','MemberDescriptorType']:
 ns[name]=getattr(types,name)
def data_class(name,lines):
 text=['class '+name+':','    pass']
 for line,statement in sorted(lines.items()):
  while len(text)<line-1:text.append('')
  assert len(text)==line-1
  text.append(statement)
 exec(compile('\n'.join(text)+'\n','<STANDALONE_PAGE_DATA_NOT_PROJECT>','exec'),ns)
 return ns[name]
ns['http']=http
ReadClient=data_class('ReadClient',{
239:'    async def get(self, endpoint, params=(), *, via=None):',
261:'        http._guarded()',
262:'        response = HttpResponse(status=200,body=b"DATA-only",elapsed_ms=1)',
263:'        if self.fail: raise MarketRestError(MarketRestFault.TIMEOUT)',
264:'        return [[i*60000,"1","1","1","1","1",i*60000+59999,"1",1,"1","1","0"] for i in range(3)]'})
BinanceMarketClient=data_class('BinanceMarketClient',{
397:'    async def fetch_klines(self, venue, symbol, timeframe, limit, end_ms):',
407:'        name = symbol',408:'        frame = timeframe',409:'        until = end_ms',
410:'        now = ExchangeNow(400000,1)',411:'        params = []',
414:'        payload = await self.reader.get(None, params)',
430:'        return KlinePage(tuple(KlineBar(row[0],row[6]) for row in payload),end_ms,123000000000,False)'})
_SourceOperations=data_class('_SourceOperations',{
762:'    def _complete(self, invocation):',763:'        if self.error is not None: raise self.error',
777:'        return self.status'})
CandleStore=data_class('CandleStore',{
686:'    def _complete_source_series(self, invocation, changed):',
693:'        return self.operations._complete(invocation)',
816:'    def add_history(self, symbol, timeframe, candles):',
840:'        try:',
853:'            merge = HistoryMerge(added=len(candles))',
854:'            self._complete_source_series(None, set())',
855:'            return merge',
856:'        except BaseException:',
857:'            self.abort()',858:'            raise'})
PagingWorker=data_class('PagingWorker',{
549:'    async def _read_page(self, venue, request, end_ms):',
553:'        refusals = attempts = 0',562:'        try:',
563:'            return await self.market.fetch_klines(venue,"BTCUSDT","1m",3,end_ms)',
564:'        except MarketRestError as error:',
565:'            failure = None',566:'            return failure',
620:'    def _store_page(self, job, page, end_ms):',
623:'        candles = [Candle(bar.open_time_ms,bar.close_time_ms) for bar in page.bars]',
644:'        self.store.add_history(job.symbol,job.timeframe,candles)',
645:'        return len(candles)'})
ns.update({name:globals()[name] for name in ['ReadClient','BinanceMarketClient','_SourceOperations','CandleStore','PagingWorker']})
page_codes=[BinanceMarketClient.fetch_klines.__code__,ReadClient.get.__code__,PagingWorker._read_page.__code__,PagingWorker._store_page.__code__,CandleStore.add_history.__code__,_SourceOperations._complete.__code__]
allcodes=codes+page_codes
old_clean=clean
def clean():
 old_clean()
 for tool in range(6):
  if before[tool] is None:assert all(real.get_local_events(tool,c)==0 for c in allcodes)
def graph():
 reader=ReadClient();reader.fail=False
 market=BinanceMarketClient();market.reader=reader
 operations=_SourceOperations();operations.error=None;operations.status=MarketSourcePublishStatus.PUBLISHED
 store=CandleStore();store.operations=operations
 worker=PagingWorker();worker.market=market;worker.store=store
 return reader,operations,store,worker
def primitive(value):
 if type(value) in (str,int,bool,type(None)):return True
 if type(value) in (tuple,list):return all(primitive(item) for item in value)
 if type(value) is dict:return all(type(k) is str and primitive(v) for k,v in value.items())
 return False
async def page_modes():
 for state in (MarketSourcePublishStatus.PUBLISHED,MarketSourcePublishStatus.STALE):
  reader,operations,store,worker=graph();operations.status=state;aborts=[]
  store.abort=lambda:aborts.append(True)
  with helper(http,observe_cost=False,observe_pages=True) as observed:
   page=await worker._read_page(None,None,240000)
   assert worker._store_page(SeriesJob('BTCUSDT',Timeframe.M1),page,240000)==3
   data=observed.data();item=data['page_observation'];row=item['rows'][0]
   assert item['grade']=='COMPLETE_TO_SNAPSHOT' and not item['shared_mask_open_at_snapshot']
   assert row['publication']==str.__str__(state) and row['history_merge']['added']==3
   assert row['http_receipt']=={'status':200,'body_bytes':9,'elapsed_ms':1}
   assert row['decoded_json']['count']==row['kline_page']['count']==row['add_input']['count']==3
   assert row['decoded_json']['first2_utc_ms']==((0,59999),(60000,119999))
   assert row['decoded_json']['last2_utc_ms']==((60000,119999),(120000,179999))
   assert row['decoded_json']['alignment_violations']==row['decoded_json']['gap_intervals']==0
   assert primitive(item) and data['cost_measurement']=='UNMEASURED' and data['cost_count_total_max_ns'] is None
   assert real.get_local_events(observed.page_tool,_SourceOperations._complete.__code__)==0
   assert observed.monitoring_masks['qualified'] and observed.monitoring_masks['global_active']==0
  assert observed.monitoring_masks['retired'] and not aborts;clean()
  cases.append({'case':'PAGE_actual_CAPI_DATA_'+str.__str__(state),'pass':True,'projection':item})
 for exception in (RuntimeError('DATA-original'),asyncio.CancelledError('DATA-original')):
  reader,operations,store,worker=graph();operations.error=exception;aborts=[]
  with helper(http,observe_cost=False,observe_pages=True) as observed:
   def abort():
    assert real.get_local_events(observed.page_tool,_SourceOperations._complete.__code__)==0
    aborts.append(True)
   store.abort=abort
   page=await worker._read_page(None,None,240000)
   try:worker._store_page(SeriesJob('BTCUSDT',Timeframe.M1),page,240000)
   except BaseException as actual:assert actual is exception
   else:raise AssertionError('missing original DATA error')
   assert aborts==[True] and not observed.page_shared_owned
   assert observed.page_data()['grade']=='UNKNOWN'
  clean();cases.append({'case':'PAGE_bracket_original_'+type(exception).__name__,'pass':True})
 reader,operations,store,worker=graph();reader.fail=True
 with helper(http,observe_cost=False,observe_pages=True) as observed:
  assert await worker._read_page(None,None,240000) is None
  row=observed.page_data()['rows'][0]
  assert row['fault']=={'kind':'TIMEOUT','refusals':0,'attempts':0}
  assert 'decoded_json' not in row and observed.page_data()['grade']=='UNKNOWN'
 clean();cases.append({'case':'PAGE_original_fault_enum_and_missing_RETURN_unknown','pass':True})
 reader,operations,store,worker=graph();store.abort=lambda:None;held=[]
 with helper(http,observe_cost=False,observe_pages=True) as observed:
  for i in range(32):
   page=await worker._read_page(None,None,240000);held.append(page)
   worker._store_page(SeriesJob('BTCUSDT',Timeframe.M1),page,240000)
  prefix=json.dumps(observed.page_rows,sort_keys=True)
  page=await worker._read_page(None,None,240000);held.append(page)
  worker._store_page(SeriesJob('BTCUSDT',Timeframe.M1),page,240000)
  assert len(observed.page_rows)==32 and observed.page_overflow and observed.page_data()['grade']=='UNKNOWN'
  assert json.dumps(observed.page_rows,sort_keys=True)==prefix and len(observed.page_ids)==32
 clean();cases.append({'case':'PAGE_cap32_preserves_original_prefix_UNKNOWN','pass':True})
asyncio.run(page_modes())
# Actual C API pre-existing shared local mask must survive failed passive preflight.
tool=next(i for i in range(6) if real.get_tool(i) is None);shared=_SourceOperations._complete.__code__
real.use_tool_id(tool,'HOST-only-owned-shared-prestate');real.set_local_events(tool,shared,real.events.PY_RETURN);real.free_tool_id(tool)
try:
 try:
  with helper(http,observe_cost=False,observe_pages=True):raise AssertionError('preflight yielded')
 except AssertionError:pass
 assert real.get_tool(tool) is None and real.get_local_events(tool,shared)==real.events.PY_RETURN
finally:
 real.use_tool_id(tool,'HOST-only-owned-shared-cleanup');real.set_local_events(tool,shared,0);real.free_tool_id(tool)
clean();cases.append({'case':'PAGE_preexisting_shared_mask_preserved','pass':True})
Projection=ns['_OriginalHttpObservation'];donor_calls=[]
class Foreign:
 def __getattribute__(self,name):donor_calls.append(name);raise AssertionError('foreign getter')
for value,kind,names in [(Foreign(),KlineBar,('open_time_ms',)),(Foreign(),HttpResponse,('status',))]:
 try:Projection._page_fields(value,kind,names)
 except ValueError:pass
 else:raise AssertionError('foreign projection accepted')
assert not donor_calls
old=vars(KlineBar)['open_time_ms'];original_bar=KlineBar(0,59999)
def donor(self):donor_calls.append('slot');raise AssertionError('donated slot')
try:
 KlineBar.open_time_ms=property(donor)
 try:Projection._page_fields(original_bar,KlineBar,('open_time_ms',))
 except ValueError:pass
 else:raise AssertionError('donated descriptor accepted')
finally:KlineBar.open_time_ms=old
assert not donor_calls
try:Projection._page_range([['0']*12],None,'1m',None)
except ValueError:pass
else:raise AssertionError('foreign UTC coercion accepted')
assert Projection._page_range([],None,'1m',None)['close_after_requested_end'] is None
cases.append({'case':'PAGE_foreign_kind_slot_and_nonint_UTC_refuse_before_getters','pass':True})
clean()

assert source.read_bytes()==raw
del sys.modules[harness_module.__name__]
print(json.dumps({"grade":"HOST_CAPI_AND_SCALAR_DATA_MECHANISM_ONLY_NOT_NATIVE_OR_SOURCE_AUTHORITY","python":sys.version.split()[0],"source_sha256":hashlib.sha256(raw).hexdigest(),"AST_sha256":hashlib.sha256(ast.dump(ast.Module(body=nodes,type_ignores=[]),include_attributes=False).encode()).hexdigest(),"cases":cases,"case_count":len(cases),"all_pass":True,"all_tools_masks_restored":True,"no_project_test_imports":True,"dummy_objects":"All six PAGE producers/classes are explicitly standalone DATA, not project imports or original native Code/source authority; actual extracted collector/hooks and actual CP3.14 C API only","fault_harness":"Proxy delegates every operation to actual CAPI; only one invalid combined callback event/global-only local event injects real ValueError. No product callbacks substituted."}))
