from pathlib import Path
import ast,copy,hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-system-settings';Q=Path(__file__).parent
BASE='c330f8a85008a7374af9b96e9f249873f9ff4139';INCOMING='ed4df34b8764ade20ef4b11da8052d7e1e89e5a5'
FILES=['src/trader/execution/settings_writes.py','src/trader/sys/service/paper_settings.py','src/trader/risk/paper_prepared.py','src/trader/risk/native_paper.py','src/trader/sys/service/paper_runtime.py','src/trader/sys/service/paper_financial_source.py','tests/unit/service/test_native_paper_system_settings.py']
def run(*a,env=None):
 p=subprocess.run(a,cwd=W,env=env,capture_output=True)
 if p.returncode:raise RuntimeError(p.stdout.decode('utf-8','replace')+p.stderr.decode('utf-8','replace'))
 return p.stdout
def nodes(raw):
 text=raw.decode('utf-8');lines=text.splitlines(keepends=True);out={};tree=ast.parse(text)
 def walk(body,prefix=''):
  for n in body:
   if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
    key=prefix+n.name
    if not isinstance(n,ast.ClassDef):out[key]=(n,ast.dump(n,include_attributes=False),''.join(lines[n.lineno-1:n.end_lineno]))
    walk(n.body,key+'.')
 walk(tree.body)
 for n in ast.walk(tree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':assert 'request' not in ast.literal_eval(n.args[0]).replace(' ','').split(',')
 for n in tree.body:
  if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id.endswith('_CONTROL') and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str):compile(n.value.value,'<literal-child>','exec')
 return out
assert run('git','rev-parse','HEAD').decode().strip()==BASE
assert run('git','rev-parse','MERGE_HEAD').decode().strip()==INCOMING
saved=json.loads((Q/'merge-ed4-fixed-v1/BEFORE.json').read_text(encoding='utf-8'))
for rel,digest in saved['own_before'].items():assert hashlib.sha256((W/rel).read_bytes()).hexdigest()==digest,rel
for rel in ['src/trader/store/repos/paper.py','src/trader/store/repos/paper_risk.py','tests/unit/service/test_native_paper_system_journal.py','tests/unit/service/test_native_paper_initial_state.py']:
 assert (W/rel).read_bytes()==run('git','show',f'{INCOMING}:{rel}'),rel
proof={'grade':'COHERENT_SYSTEM_REVIEW_OPEN2_AND_ACTUAL_COLLECTION_REMEDIES_SOURCE_ONLY','parents':[BASE,INCOMING],'native':0,'actual_before':'ROOT-SYSTEM-FIRST-BE645-X86-A COLLECTION_RED_0_TESTS clean; static_home raw descriptor notFunctionType; no bootstrap orSystemsubject reached','source_review_before':'RECON_REVIEW.json OPEN2 on3fb+c330; no native financialbypass claim','source':[],'checks':[],'open':['Root samebatch fixed-delta review','current defaultPG','actual originalpositive FIRST then affecteduncollected scope','unreached source-only bootstrap frontier Rootowner','postLEVERAGE restart/default/finaltrain']}
allowed={'SettingsWriter.prepare','SettingsWriter._read_back','_complete_native_paper_settings_writer','_complete_native_paper_settings_writer.definition','_issue_native_paper_setting_writer_completion','_issue_native_paper_setting_writer_completion.require','NativePaperSettings.prepare','_make_runtime_declaration','_make_runtime_declaration.system_snapshot','_make_runtime_declaration.contains','_system_execution_current','_bind_system_execution','_make_system_execution_originals','_make_system_execution_originals.check','_NativePaperIssuer.canonical','_make_native_paper_issuer','NativePaperRuntime._capture_system_execution','NativePaperFinancialSource.latest','NativePaperFinancialSource.latest.read_setting','_economic_barrier','_actual_system_worker_controls','_actual_system_worker_controls.returned'}
total=0
for rel in FILES:
 raw=(W/rel).read_bytes();b,a=nodes(run('git','show',f'{BASE}:{rel}')),nodes(raw);changed=[n for n in b if b[n][1:]!=a[n][1:]]
 assert set(changed)<=allowed,(rel,changed);total+=len(b)-len(changed)
 proof['source'].append({'path':rel,'sha256':hashlib.sha256(raw).hexdigest(),'changed_old':changed,'old_whole_byte_AST_exact':len(b)-len(changed),'new':sorted(set(a)-set(b))})
 if rel.endswith('settings_writes.py'):
  class RestoreVerdict(ast.NodeTransformer):
   def visit_Assign(self,n):
    if any(isinstance(x,ast.Name) and x.id=='_members' for x in n.targets) or any(isinstance(x,ast.Tuple) and any(isinstance(y,ast.Name) and y.id=='_ready' for y in x.elts) for x in n.targets):return None
    return self.generic_visit(n)
   def visit_If(self,n):
    if '_members' in ast.unparse(n.test):return None
    return self.generic_visit(n)
   def visit_Name(self,n):
    return ast.Attribute(value=ast.Name(id='SettingsVerdict',ctx=ast.Load()),attr='READY' if n.id=='_ready' else 'NOT_SENT',ctx=n.ctx) if n.id in ('_ready','_not_sent') else n
  for name in ('SettingsWriter.prepare','SettingsWriter._read_back'):
   normalized=RestoreVerdict().visit(copy.deepcopy(a[name][0]));assert ast.dump(normalized,include_attributes=False)==b[name][1],name
  proof['original_settings_algorithm_inverse']='EXACT after removing ONLY localmember guard/bind and reversing READY/NOT_SENT substitutions; allbranches/awaits/math/order/signatures exact'
assert not run('git','diff',BASE,'--','src/trader_domain','src/trader/risk/engine.py','src/trader/sys/service/paper_order_records.py','src/trader/sys/service/paper_plans.py','src/trader/sys/service/retained_job.py')
env=dict(os.environ,MYPYPATH=str(W/'src'))
for label,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',*FILES]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*FILES]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),*FILES,'--follow-imports=silent'])]:
 raw=run(*args,env=env);(Q/f'FIXED_UNION_{label}.log').write_bytes(raw);proof['checks'].append({'argv':args,'exit':0,'sha256':hashlib.sha256(raw).hexdigest()})
p=W/'docs/HANDOFF.md';t=p.read_text(encoding='utf-8');line=next(x for x in t.splitlines() if x.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
new='E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji; coherent ordinaryUIDed4 contextCwrapper+21tests+retainedGENESIS helper integrated, exactincoming4 preserved. Root actualFIRSTbe645 x86 COLLECTIONRED0/CLEAN preserved: _home rawstaticmethod incorrectly treatedFunctionType beforeanyG1/SYSTEM. Fixed ONLY static_home descriptorType/identity BEFORE.__func__ thenoriginalFn/Code/globals, two Source calls originalhome(writer), allSQL/math/otherroles exact. SAME reviewOPEN2 remedies authored: originalVerdict enum/metaclass/member/slot/default+closure capture; default4kind/audit[-1] ABI held, legacyprepare/readback onlylocaloriginalmember bind, oldalgorithminverse EXACT. Nativecoordinator no currentEnumimport. Worker usesactual Cget_ident+captured originalretained/Writer IDs andThread descriptors underexistingactualWork/Job/Future/thread/root/deadline checks; spoofedstdlib copiedContext donor0/restoration control authored. Source7 Ruff/format/mypyGREEN, own48+UID21 allnativeUNRUN; collection0 givesnoSystem/G1 credit. NEXT Rootsamebatchfixedreview/currentPG, actualfirstpositive then onlygenuinelyaffected/uncollected controls. Unreached bootstrapSourcefrontier Rootowner/postLEVERAGE/default/ONEfinaltrain OPEN, notREADY. Q FIXED_WORKER_UNION_SOURCE.json.'
t=t.replace(line,new,1);row=next(x for x in t.splitlines() if x.startswith('| P5 native PAPER SYSTEM setting producer |'))
t=t.replace(row,'| P5 native PAPER SYSTEM setting producer | E11 source/coordinator/finiteworker fixes; UID Store2+21tests; Rootreview/native | Coherentcontextunion +reviewenum/thread fixes +actualcollection_static_home remedy static7GREEN. Originalalgorithminverses held; own48+UID21 UNRUN; firstbe645collectionRED0 retained. Root fixedreview/currentPG/firstgenuine/affectedcontrols/default/finaltrain OPEN, notREADY. |',1)
line=next(x for x in t.splitlines() if x.startswith('- E11:'));t=t.replace(line,'- E11: جُمعت إصلاحات المراجعة ومسار SYSTEM في نسخة واحدة. فحوص المصدر ناجحة، وصُحح خطأ تحميل كشفه أول تشغيل فعلي قبل بدء الاختبار. التالية مراجعة التصحيح وفحص النسخة ثم اختبار المسار الحقيقي؛ لا قبول تشغيلي أو إغلاق نهائي بعد.',1);p.write_text(t,encoding='utf-8',newline='\n')
p=W/'AGENTS.md';p.write_text(p.read_text(encoding='utf-8')+'\nFor the SYSTEM verdict, obtain original consumed enum members from the defining\ncompletion; freeze enum/metaclass slots, member bodies and selector defaults/\nclosures. Keep the four-kind/audit-last ABI and original legacy algorithm.\nPython current_thread plus unchanged function Code is not physical authority:\nits get_ident global may change. Recheck original C identity and captured actual\nThread IDs with the original Work, Future and thread/descriptor provenance.\nA raw staticmethod is not a FunctionType: authenticate that exact descriptor\nBEFORE __func__, pin both, and call its original static signature only.\n',encoding='utf-8',newline='\n')
run('git','add',*FILES,'docs/HANDOFF.md','AGENTS.md');run('git','diff','--cached','--check');run('git','commit','-m','Merge closed SYSTEM Context with finite review and static descriptor remedies');run('git','push','origin','codex/p5-native-paper-system-settings')
proof['head']=run('git','rev-parse','HEAD').decode().strip();proof['old_whole_byte_AST_exact_total']=total;raw=(json.dumps(proof,indent=2)+'\n').encode();(Q/'FIXED_WORKER_UNION_SOURCE.json').write_bytes(raw)
assert not run('git','status','--porcelain');print(json.dumps({'head':proof['head'],'sha256':hashlib.sha256(raw).hexdigest(),'old_functions_exact':total}))
