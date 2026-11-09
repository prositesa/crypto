from pathlib import Path
import ast,hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-system-settings';Q=Path(__file__).parent
BASE='acecd1893f08a1e6cf382f52c74cf8ae3bd6361b'
FILES=['src/trader/risk/paper_prepared.py','src/trader/risk/native_paper.py','src/trader/sys/service/paper_runtime.py','src/trader/sys/service/paper_order_records.py','src/trader/sys/service/paper_plans.py','src/trader/sys/service/paper_financial_source.py','tests/unit/service/test_native_paper_system_settings.py']
def run(*args,env=None):
 p=subprocess.run(args,cwd=W,env=env,capture_output=True)
 if p.returncode:raise RuntimeError(p.stdout.decode('utf-8','replace')+p.stderr.decode('utf-8','replace'))
 return p.stdout
def nodes(raw):
 s=raw.decode('utf-8');lines=s.splitlines(keepends=True);out={};tree=ast.parse(s)
 def walk(body,prefix=''):
  for n in body:
   if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
    name=prefix+n.name
    if not isinstance(n,ast.ClassDef):out[name]=(ast.dump(n,include_attributes=False),''.join(lines[n.lineno-1:n.end_lineno]))
    walk(n.body,name+'.')
 walk(tree.body)
 for n in ast.walk(tree):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
   assert 'request' not in ast.literal_eval(n.args[0]).replace(' ','').split(',')
 for n in tree.body:
  if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name):
   if n.targets[0].id.endswith('_CONTROL') and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str):compile(n.value.value,'<literal-child>','exec')
 return out
allowed={'_complete_native_paper_journal_issuer','NativePaperRuntime._observe','NativePaperOrderRecords.begin_settings','_system_stage','_system_request','_system_capture_current','_system_outcome_json','_issue_native_paper_setting_parent_completion','_issue_native_paper_setting_parent_completion.require','NativePaperFinancialSource.setting_outcome_details','NativePaperFinancialSource.check_economic_operation','NativePaperFinancialSource.before_full','_economic_worker_current','_capture_runtime_declaration','_make_runtime_declaration','_make_runtime_declaration.declare','_make_runtime_declaration.contains'}
assert run('git','rev-parse','HEAD').decode().strip()==BASE
proof={'grade':'SYSTEM_ACTUAL_WORKER_PROVENANCE_SOURCE_WIP_NOT_NATIVE_NOT_READY','base':BASE,'native':0,'modules':[],'statics':[],'preserved':['caller Plan._check_owners full loop guard exact','original Engine/SettingsWriter/math/budgets/StoreSQL/retained_job exact','actual source policy/context None correction retained','physical FULL accounting independent of observation horizon'],'remaining':['ordinary latest UID ledger tests/helper dependency','Root one integrated review/currentPG','actual original genuine setting first then newworker control+remaining affected scope','genuine postLEVERAGE reopen/default/ONEfinaltrain']}
total=0
for rel in FILES:
 old=run('git','show',f'{BASE}:{rel}');raw=(W/rel).read_bytes();b,a=nodes(old),nodes(raw);changed=[n for n in b if b[n]!=a.get(n)];assert set(changed)<=allowed,(rel,changed)
 total+=len(b)-len(changed);proof['modules'].append({'path':rel,'sha256':hashlib.sha256(raw).hexdigest(),'old_changed':changed,'old_whole_byte_AST_exact':len(b)-len(changed),'new':sorted(set(a)-set(b))})
assert not run('git','diff',BASE,'--','src/trader/store','src/trader_domain','src/trader/execution','src/trader/sys/service/retained_job.py')
env=dict(os.environ,MYPYPATH=str(W/'src'))
for label,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',*FILES]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*FILES]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),*FILES,'--follow-imports=silent'])]:
 raw=run(*args,env=env);p=Q/f'WORKER_{label}.log';p.write_bytes(raw);proof['statics'].append({'argv':args,'exit':0,'path':str(p),'sha256':hashlib.sha256(raw).hexdigest()})
p=W/'docs/HANDOFF.md';t=p.read_text(encoding='utf-8');old=next(x for x in t.splitlines() if x.startswith('E11 NATIVE PAPER SYSTEM SOURCE WIP:'))
t=t.replace(old,'E11 NATIVE PAPER SYSTEM SOURCE WIP: /root/e11_takeover / Root01a187fc / win-naji; actual no-H1 None15cec+UID81158 context ordinaryunion acecd retained. Worker source authored: actual issued Work/registry +same original pendingJob/Future/retained andWriter Thread objects, Context copy never sufficient; oldcaller loop checks exact; genuine captured originalPlan parent/installedconfig record+epoch/body validated offloop without issuing ACTIVE. Existing Runtime defining completion extended ONLY finite optional foreign-worker original tuple+nested field fingerprints, preconsumer/postbinding donor0 controls authored. Source SETTING economic parent uses actual issuedoperation+ownedWriter before metadata-only stage; PRIMARY/caller fingerprints exact. Source7 Ruff/format/mypyGREEN; old35 controls exact +new9 ALL44UNRUN. No SourceREADY/native claim. NEXT ordinary latestUID helper/reopen tests and closedContext supplier, currentPG/ONE integratedreview, originalgenuine positiveFIRST then actualworker hostile/fault/recovery. Default/postLEVERAGEreopen/finaltrain OPEN. Q WORKER_SOURCE_WIP.json.',1)
old=next(x for x in t.splitlines() if x.startswith('| P5 native PAPER SYSTEM setting producer |'))
t=t.replace(old,'| P5 native PAPER SYSTEM setting producer | E11 actualworker/actor/Source/Plan/runtime; UID Store2+genuine tests; Rootreview/native | Genuine worker code+finite Runtime defining-worker cofactor source7staticGREEN, old35+new9 own44 nativeALLUNRUN. UID latest helper/reopen/Context role incoming; originalgenuine first/hostile/recovery/currentPG/review/default/finaltrain OPEN, notREADY. |',1)
old=next(x for x in t.splitlines() if x.startswith('- E11:'))
t=t.replace(old,'- E11: اكتمل مصدر ربط SYSTEM بالمهمة وخيط العمل وخيط الكتابة الفعليين، مع إبقاء فحوص المالك والسياسة والمعاملة. فحوص المصدر ناجحة؛ ندمج اختبارات السجل ثم نفحص النسخة ونراجعها ونشغّل المسار الحقيقي أولًا. القبول التشغيلي والإغلاق النهائي ما زالا مفتوحين.',1)
p.write_text(t,encoding='utf-8',newline='\n')
p=W/'AGENTS.md';p.write_text(p.read_text(encoding='utf-8')+'\nFor native SYSTEM workers, preserve caller-loop validation and capture the actual\nissued Work, pending retained Future and original retained/Writer Thread objects\nbefore effect. A copied Context or metadata tuple alone cannot grant execution.\nCapture finite foreign-worker originals at the original Runtime defining completion;\nfreeze nested field identities as well as the outer tuple, before any getter.\nWorker parent DATA uses the original installed configuration record/epoch/body,\nnever a worker call to task-scoped ACTIVE capture or a new permission.\n',encoding='utf-8',newline='\n')
run('git','add',*FILES,'AGENTS.md','docs/HANDOFF.md');run('git','diff','--cached','--check');run('git','commit','-m','Bind native SYSTEM publications to genuine retained worker provenance')
proof['head']=run('git','rev-parse','HEAD').decode().strip();proof['old_whole_byte_AST_exact_total']=total
run('git','push','origin','codex/p5-native-paper-system-settings');raw=(json.dumps(proof,indent=2)+'\n').encode();(Q/'WORKER_SOURCE_WIP.json').write_bytes(raw)
assert not run('git','status','--porcelain');print(json.dumps({'head':proof['head'],'proof_sha256':hashlib.sha256(raw).hexdigest(),'old_functions_exact':total}))
