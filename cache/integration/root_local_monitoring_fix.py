from pathlib import Path
from datetime import UTC,datetime
import ast,hashlib,json,subprocess,sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-journal-controlled';D=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/http-phase-diagnostic-v1'
def git(w,*a):return subprocess.run(['git',*a],cwd=w,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
# Exercise only the standalone Python API, never project product/test code.
events=[]
def sample():return 7
def begin(code,offset):events.append('start')
def end(code,offset,value):events.append('return')
tool=next(n for n in range(6) if sys.monitoring.get_tool(n) is None)
sys.monitoring.use_tool_id(tool,'http-local-mask-preflight')
try:
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_START,begin)
    sys.monitoring.register_callback(tool,sys.monitoring.events.PY_RETURN,end)
    mask=sys.monitoring.events.PY_START|sys.monitoring.events.PY_RETURN
    sys.monitoring.set_local_events(tool,sample.__code__,mask)
    assert sys.monitoring.get_local_events(tool,sample.__code__)==mask and sample()==7
finally:
    sys.monitoring.set_local_events(tool,sample.__code__,0)
    sys.monitoring.free_tool_id(tool)
assert events==['start','return'] and sys.monitoring.get_tool(tool) is None
rp=R/'.cache/integration/receipts/ROOT-HTTP-PHASE1-374-ARM.json';rec=json.loads(rp.read_text(encoding='utf-8'))
assert rec['exit']!=0 and rec['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=W/'.cache/linux-gate/ROOT-HTTP-PHASE1-374-ARM/run-0001/router-pytest-A.log';copy=rp.with_suffix('.router.log');copy.write_bytes(raw.read_bytes())
old=git(W,'show','374e868811bb8242f3a3170fc41bc78f69b37b11:tests/unit/service/test_native_paper_order_records.py')
new=(W/'tests/unit/service/test_native_paper_order_records.py').read_text(encoding='utf-8')
expected=old.replace('    def unwound(self, code: CodeType, _offset: int, _error: object) -> None:\n        self.record("UNWIND", code)\n\n','').replace('        (sys.monitoring.events.PY_UNWIND, observation.unwound),\n','').replace('        flags = sum(event for event, _callback in callbacks)','        flags = sys.monitoring.events.PY_START | sys.monitoring.events.PY_RETURN')
assert new.rstrip()==expected.rstrip()
lesson='  Monitoring diagnostics must preflight the exact supported event mask on the same Python version before native dispatch. sys.monitoring PY_UNWIND is global-only; never pass it to set_local_events. Prefer only the required local START/RETURN events, prove callback cleanup with a standalone no-product sample, and preserve any failed probe separately from the original product failure.\n'
for base in (W,R):
    p=base/'AGENTS.md';text=p.read_text(encoding='utf-8');anchor='  (61) When durable admission requires'
    assert anchor in text
    if lesson not in text:text=text.replace(anchor,lesson+anchor,1);p.write_text(text,encoding='utf-8',newline='\n')
stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
proof={'grade':'LOCAL_EVENT_MASK_FIX_STATIC_PREFLIGHT_NOT_NATIVE','old_head':'374e868811bb8242f3a3170fc41bc78f69b37b11','preserved_native_red_receipt_sha256':sha(rp),'raw_sha256':sha(copy),'exact_delta':'Only remove new unwound method/callback and replace invalid sum mask with explicit START|RETURN. Product/oldtestoracles/othernewdiagnosticcode exact.','api':'https://docs.python.org/3.14/library/sys.monitoring.html#local-events','standalone_sample':events,'cleanup':True,'test_sha256':sha(W/'tests/unit/service/test_native_paper_order_records.py')}
(D/'LOCAL_MASK_FIX.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
for base in (W,R):
    h=base/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8')
    line=f'ANSWER {stamp} TO CLAUDE/ROOT/UID: Actual ROOT-HTTP-PHASE1-374-ARM RED1/CLEAN61.63s PRE-probe invalidlocalPY_UNWIND; originalHTTP cause stillUNKNOWN. Root fixed ONLY newdiagnostic localSTART|RETURN mask/removesunusedUNWIND; officialPythonAPI+standalonecallbacks/cleanup PASS; LOCAL_MASK_FIX SHA{sha(D/"LOCAL_MASK_FIX.json")}. No product/guard/oracle/deadline change. Currentstatic/PG then onlyfailedMANUAL1 retry. UID paper_entry narrow sixthcofactor RELEASED: additive thread-safe originaladmission/class/ownerregistry/_CLOSED association only; original_owner remainsbyteexact, no get_running_loop/capture/Task authorityoffWriter. Source retains actualoriginalcaller/actor/RuntimeRoot/backend/config/Clock andphysicalworker checks separately. Queuedclose=>noFULL +ownerchanges+genuinepositive controls required. UIDclaims exactlease beforeedit.'
    text=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
    assert h.read_text(encoding='utf-8')==old;h.write_text(text,encoding='utf-8',newline='\n')
    git(base,'add','AGENTS.md','docs/HANDOFF.md',*(['tests/unit/service/test_native_paper_order_records.py'] if base==W else []))
    print(git(base,'commit','-m','Correct local monitoring mask and preserve failed diagnostic'),flush=True)
    print(git(base,'push','origin','HEAD'),flush=True)
head=git(W,'rev-parse','HEAD');(D/'LOCAL_MASK_FROZEN.json').write_text(json.dumps({'head':head,'test_sha256':proof['test_sha256'],'proof_sha256':sha(D/'LOCAL_MASK_FIX.json')},indent=2)+'\n',encoding='utf-8');print('FROZEN',head,flush=True)
