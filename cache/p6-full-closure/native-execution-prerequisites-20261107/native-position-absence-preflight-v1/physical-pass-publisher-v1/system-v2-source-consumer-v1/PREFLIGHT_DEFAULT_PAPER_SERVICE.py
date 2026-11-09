"""Bounded readonly default-caller preflight, no product or test imports."""
import ast,hashlib,json,subprocess
from pathlib import Path
CANON=Path('C:/Users/NSDAA/CRYPTO')
SOURCE=CANON/'.claude/worktrees/p5-native-reconciliation-runtime'
PAPER=CANON/'.claude/worktrees/p5-paper-primary-journal'
Q=Path(__file__).parent
LIVE_HEAD='1b32f336ac5ca0b94aa2c550ead204cc5ede0d8c'
PAPER_HEAD='dbe46842bc0cdd140511a66fdea396d096869570'
MAIN_HEAD='01354400c40b195b39a66fe86e0f4c30a35bc7d0'
def blob(w,h,p):return subprocess.check_output(['git','-C',str(w),'show',h+':'+p])
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(w,h,p,method,owner=None):
 b=blob(w,h,p);t=ast.parse(b.decode('utf-8'))
 root=t if owner is None else next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name==owner)
 n=next(n for n in root.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==method)
 return {'head':h,'file':p,'line':n.lineno,'end_line':n.end_lineno,'owner':owner,'method':method,'file_sha256':sha(b),'node_ast_sha256':sha(ast.dump(n,include_attributes=False).encode()),'signature':ast.unparse(n.args)}
refs=[]
for f,m,c in [
 ('src/trader/sys/service/app.py','production_ports',None),('src/trader/sys/service/app.py','run_service',None),('src/trader/sys/service/app.py','_start_execution',None),
 ('src/trader/sys/service/execution_bootstrap.py','runtime','ProductionExecutionBootstrap'),('src/trader/sys/service/execution_bootstrap.py','_restore_inputs','ProductionExecutionBootstrap'),('src/trader/sys/service/execution_bootstrap.py','open_inputs','ProductionExecutionBootstrap'),
 ('src/trader/sys/service/runtime_inputs.py','execution_inputs','RuntimeInputs'),
 ('src/trader/sys/service/oms_runtime.py','create','ExecutionFactory'),('src/trader/sys/service/oms_runtime.py','create','ExecutionInputs'),
 ('src/trader/sys/service/recon_runtime.py','__init__','NativeLocalStateSource'),
]:refs.append(pin(SOURCE,LIVE_HEAD,f,m,c))
for f,m,c in [
 ('src/trader/sys/service/paper_runtime.py','__init__','NativePaperRuntime'),('src/trader/sys/service/paper_runtime.py','start','NativePaperRuntime'),('src/trader/sys/service/paper_runtime.py','close','NativePaperRuntime'),
 ('src/trader/sys/service/paper_plans.py','__init__','NativePaperPlans'),('src/trader/sys/service/paper_entry.py','__init__','NativePaperEntryAdmission'),('src/trader/sys/service/paper_entry_publication.py','__init__','NativePaperEntryPublication'),
 ('src/trader/sys/service/paper_order_records.py','bind_engine','NativePaperOrderRecords'),('src/trader/sys/service/paper_order_records.py','enter_system','NativePaperOrderRecords'),
 ('src/trader/bus/outbox.py','__init__','Bus'),('src/trader/bus/timers.py','__init__','Timers'),
]:refs.append(pin(PAPER,PAPER_HEAD,f,m,c))
targets={'NativePaperRuntime','NativePaperPlans','NativePaperEntryAdmission','NativePaperOrderRecords','Timers','Bus'}
paths=subprocess.check_output(['git','-C',str(PAPER),'ls-tree','-r','--name-only',PAPER_HEAD,'src/trader']).decode('utf-8').splitlines()
constructs=[]
for rel in paths:
 if not rel.endswith('.py'):continue
 b=blob(PAPER,PAPER_HEAD,rel);t=ast.parse(b.decode('utf-8'))
 aliases={a.asname or a.name:a.name for n in ast.walk(t) if isinstance(n,ast.ImportFrom) for a in n.names if a.name in targets}
 for n in ast.walk(t):
  if not isinstance(n,ast.Call):continue
  name=aliases.get(n.func.id,n.func.id) if isinstance(n.func,ast.Name) else (n.func.attr if isinstance(n.func,ast.Attribute) else '')
  if name in targets:constructs.append({'file':rel,'line':n.lineno,'target':name,'call':ast.unparse(n.func)})
assert constructs==[],constructs
comparison={}
for rel in ['src/trader/sys/service/app.py','src/trader/sys/service/execution_bootstrap.py','src/trader/sys/service/runtime_inputs.py']:
 a,b=blob(SOURCE,LIVE_HEAD,rel),blob(PAPER,PAPER_HEAD,rel)
 comparison[rel]={'source1b_sha256':sha(a),'paperdbe_sha256':sha(b),'bytes_equal':a==b}
main_paths=subprocess.check_output(['git','-C',str(CANON),'ls-tree','-r','--name-only',MAIN_HEAD,'src/trader/sys/service']).decode('utf-8').splitlines()
assert 'src/trader/sys/service/execution_bootstrap.py' not in main_paths
packet={
 'grade':'READONLY_DEFAULT_SERVICE_COMPOSITION_PROPOSAL_NO_SOURCE_OR_NATIVE',
 'owner':'Recon same156 frozen1b; Root default service composition decision; UID economic PaperVenue/financialsource excluded',
 'effective_P5':'Current d89 plan; C07/C08/E18/HO9 controlled original P4/native pipeline and protected default required, AAL production ownerPhase9. P5_AAL_EFFECTIVE_SCOPE_READONLY fb227 reused; no acceptance changed.',
 'heads':{'canonical_actual_main':MAIN_HEAD,'Source_default_bootstrap_candidate':LIVE_HEAD,'coherent_PAPER_JOURNAL_supplier':PAPER_HEAD},
 'provenance':'Main actual app lacks execution_bootstrap/runtime_inputs unmerged candidate files. Source1b caller and PAPERdbe modules inspected as immutable git objects; no implication their conjunction is onmain or source-ready.',
 'source_vs_paper_module_inputs':comparison,
 'exact_nodes':refs,
 'production_constructor_alias_scan':{'scope':'Every src/trader Python file at immutablePAPERdbe; direct class names/importaliases/attribute calls, plus bounded whole references read for runtime metadata capsules','targets':sorted(targets),'calls':constructs,'limit':'Not a general arbitrary-Python reachability theorem; exact default app/bootstrap chain independently read'},
 'actual_frontiers':[
 {'point':'service entry','fact':'Source production_ports constructs SystemClock+ExecutionStoreRuntime+ProductionExecutionBootstrap and exports only bootstrap.factory. run_service retains public market and Brain then _start_execution; pending is logged UNCOMPOSED or retainedPENDING, never successful execution.'},
 {'point':'native root selection','fact':'ProductionExecutionBootstrap.runtime restores existing Core DurableBinanceClockBundle/financialroot only. NativeFinancialUnavailable gives None and public-read-only bundle. _restore_inputs runs only for actual Core root; open_inputs raises EXISTING_NATIVE_FINANCIAL_INPUTS_REQUIRED otherwise. No PAPER root producer called.'},
 {'point':'LIVE-only factory','fact':'RuntimeInputs accepts exactDurableRiskPublication; execution_inputs requires connected registry/actualread/Guard/startup and rejects scope.book!=LIVE. ExecutionFactory/Inputs construct exactAsyncOmsRuntime backed CoreLIVE financial. Passing PAPER as a scope/ready flag is not a lawful adapter.'},
 {'point':'PAPER producer consumers','fact':'NativePaperRuntime/ClockBundle/Plans/Publication/Admission/OrderRecords exist but no production constructors/default caller. Runtime start original returned repository is observation not S9 approval; plans+admission require exactsame repository/runtime/Clock/config/Intake/RiskEngine/financialsource/market binding.'},
 {'point':'SYSTEM and protection','fact':'NativePaperOrderRecords is PRIMARY actor and enter_system explicitly refuses PRIMARY_ACTOR_NOT_SYSTEM_LEDGER. A full protected Guard cannot be claimed by donating that object asSYSTEM. Genuine reducing journal/actor/ownership remains required.'},
 {'point':'Recon','fact':'NativeReconRuntime delegates NativeLocalStateSource which exact-checks Core DurableRiskPublication/OrderMachineRepository. It cannot accept NativePaperRiskRepository or PaperActor through book flag. Need actual PaperVenue query/census→samePAPER FULL/restore owner adapter, original reducers only; not a copiedSQL/constructedflat Root.'},
 {'point':'timers','fact':'Timers is a pure one-clock deadline heap (schedule/next_deadline_ns/pop_due); no constructor caller in production. NativePaperRuntime._timer only retains unretiredwork; it is not order/protection deadline scheduling.'},
 {'point':'bus','fact':'Bus exact-checks nativeStore Outbox and delivers/acks bounded cursor events. No production constructor caller. PAPER native publication/journal events cannot be substituted as fakeCore event rows or arbitrarytuple; exact PAPER→durable event port remains to be supplied/qualified.'},
 {'point':'intake','fact':'Actual PAPER plan/admission require same original IntentIntake/RiskEngine and retained one-use publication/Task. Default Brain composition does not construct this PAPER engine/intake chain. E18 TOOL routing must select actual bound PAPER/SIM owner by declared book, never reroute deniedLIVE or need Phase9 AAL.'},
 ],
 'smallest_proposed_caller_ABI':[
 {'node':'NEW concrete service-owned ProductionPaperExecution in existing service package','contract':'Compose actualUID economic-source/runtime/ClockBundle/market/venue ports after their original issued owner returns, not accept a readyDTO/callback. Own original RiskEngine+IntentIntake+NativePaperPlans+Publication+Admission+PaperOrderRecords+ExecEngine; original actor binds journal/orders/machine/settlement identity before use. No clone of financial/venue policy.'},
 {'node':'ProductionExecutionBootstrap runtime/start_execution/quiesce/reap ownership','contract':'One actual PAPER owner member from genuine source, with named start/stop operations. Attempt configuredPAPER independently of CoreLIVE restore; preserve currentLIVE factory and pending reasons. Do not infer PAPER permission from missingLIVE root; actualscope/config/source/root/Clock must qualify.'},
 {'node':'app._start_execution / run_service.start_owned / _ResourceClose','contract':'Await genuinePAPER owner startup (and protectedcurrentstate) without earlyreturn on unrelatedLIVE pending; retain startupTask through observer cancellation and close paperwork before market/Clock/Store. Small concrete owner branch rather than pretending NativePaperRuntime is AsyncOmsRuntime.'},
 {'node':'existing factory boundary','contract':'Keep ExecutionInputs/ExecutionFactory CoreLIVE exactchecks. A PAPER factory returns/owns its actual concrete runtime instead of broadening financial type allowlist. Service can expose actual bound paperintake after original qualification, not approval boolean.'},
 {'node':'same service timers/outbox','contract':'Bootstrap owns ONE existing Timers heap on actualsharedClock and named event handlers; owned wakeup polls actualdue entries without renewing deadlines. Compose originalBus only with genuine nativeOutbox; first define/qualify required actual PAPER event producer/cursor binding.'},
 ],
 'upstream_closed_inputs_needed_not_implemented_here':[
 'UID: actual economic PaperVenue/financialsource/ports plus genuine ACK/fill causal receipt; excluded from this preflight to avoid duplicate work.',
 'Actual PAPER SYSTEM journal/actor and Guard/recovery lineage; PRIMARY-only actor cannot supply it.',
 'Actual PAPER LocalStateSource/Recon/S9/account reader producer and actualprotected restoration; no fakeempty/RootReady.',
 'Genuine PAPER eventOutbox and one-use originalEngine/order/outcome bindings; originalgeneric protocol signatures alone are not authority.',
 'Root: exact default owner/caller node lease and current dependencies before any implementation; service guards/defaultPENDING preserved meanwhile.',
 ],
 'validation_next':'Controlled original MANUAL/P4→Intake→native TX1/TX2→actual ACK/fill/FULL once plus restart/heldWriter/cancel/currentness; defaultnoAI staysHOLD_PROTECTED. E18 controlledAI/authority remains P5 interface obligation; AAL9 not required. Currentnative/fullgates/review/verifiedmerge/deploy stillowed.',
 'no_changes':'No imports/native/Docker/Source/HANDOFF edits. Source1b remains frozen; actual N1 result takes priority. No readyflags, financial/math/schema/policy changes or acceptance upgrade.',
}
p=Q/'DEFAULT_PAPER_SERVICE_COMPOSITION_PREFLIGHT.json';p.write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps({'path':str(p),'sha256':sha(p.read_bytes()),'pinned_nodes':len(refs),'production_direct_constructors':len(constructs),'module_comparison':comparison},indent=2))
