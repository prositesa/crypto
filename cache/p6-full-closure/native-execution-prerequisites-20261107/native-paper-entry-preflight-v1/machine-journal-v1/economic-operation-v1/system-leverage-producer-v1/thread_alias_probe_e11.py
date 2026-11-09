"""Pure stdlib mechanism, no product import/Work/authority/native claim."""
import concurrent.futures,json,threading,hashlib
from pathlib import Path
from contextvars import ContextVar,copy_context
Q=Path(__file__).parent
code=threading.current_thread.__code__;scope=threading.current_thread.__globals__
original=threading.get_ident;original_active=scope['_active']
started,release,foreign_ready,foreign_go=(threading.Event() for _ in range(4))
observed,restored=threading.Event(),threading.Event()
current=ContextVar('stdlib_mechanism_only',default=None)
marker=object();facts={}
with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
 def retained():
  token=current.set(marker)
  try:
   facts['retained_thread']=threading.current_thread();facts['retained_ident']=original()
   facts['context']=copy_context();started.set();assert release.wait(5)
  finally:current.reset(token)
 future=pool.submit(retained)
 assert started.wait(5)
 def foreign():
  facts['foreign_ident']=original();foreign_ready.set();assert foreign_go.wait(5)
  def observe():
   facts['copied_context_same_marker']=current.get() is marker
   facts['python_current_thread_is_retained']=threading.current_thread() is facts['retained_thread']
   facts['actual_c_ident_is_retained']=original()==facts['retained_ident']
   facts['same_pending_future_running']=future.running() and not future.done()
  try:facts['context'].run(observe)
  finally:
   observed.set();assert restored.wait(5)
 thread=threading.Thread(target=foreign);thread.start();assert foreign_ready.wait(5)
 try:
  threading.get_ident=lambda:facts['retained_ident']
  foreign_go.set();assert observed.wait(5)
 finally:
  threading.get_ident=original;restored.set();foreign_go.set();release.set();thread.join(5)
  assert not thread.is_alive()
 future.result(timeout=5)
facts={k:v for k,v in facts.items() if type(v) in (bool,int)}
facts.update({'grade':'HOST_STDLIB_THREAD_ALIAS_MECHANISM_ONLY_NOT_PRODUCT_OR_NATIVE','current_thread_Code_unchanged':threading.current_thread.__code__ is code,'globals_mapping_unchanged':threading.current_thread.__globals__ is scope,'active_mapping_unchanged':scope['_active'] is original_active,'restored_c_alias':threading.get_ident is original,'product_imports':0,'native':0})
assert facts['python_current_thread_is_retained'] and not facts['actual_c_ident_is_retained'] and facts['copied_context_same_marker'] and facts['same_pending_future_running']
raw=(json.dumps(facts,indent=2)+'\n').encode();(Q/'THREAD_ALIAS_STDLIB_MEASUREMENT.json').write_bytes(raw)
print(json.dumps({'sha256':hashlib.sha256(raw).hexdigest(),**facts}))
