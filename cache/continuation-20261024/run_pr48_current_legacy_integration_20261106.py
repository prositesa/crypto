from pathlib import Path
import subprocess,runpy,json,hashlib,ast,sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';e=R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/current-main-integration-20261106'
h=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helpers');c=h['checked']
newselectors=set((R/'.cache/p6-full-closure/claude-integrated-review-pr48-20261105/root-ssh-continuity-v3/NEW_SELECTORS.txt').read_text(encoding='utf-8').splitlines())
files=['tests/unit/deploy/test_supervisor.py','tests/unit/deploy/test_image_supervisor.py','tests/unit/deploy/test_brain_clock_daemon_relay.py','tests/unit/deploy/test_entrypoint_static.py']
selectors=[]
for name in files:
 tree=ast.parse((W/name).read_text(encoding='utf-8'))
 for node in tree.body:
  if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith('test_'):
   sel=name+'::'+node.name
   if sel not in newselectors:selectors.append(sel)
selectors += ['tests/unit/brain/test_account_operation_journal.py::test_remove_late_not_started_metadata_never_grants_a_tombstone_retry','tests/unit/brain/test_account_operation_journal.py::test_lookup_stale_cas_cannot_overwrite_newer_actual_unknown_history','tests/unit/brain/test_account_operation_journal.py::test_lookup_history_requires_actual_full_operation_links_not_only_valid_global_hashes','tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract','tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree','tests/architecture/test_process_boundaries.py::test_every_import_respects_the_process_boundaries']
assert not set(selectors)&newselectors
for selector in selectors:
 name,fn=selector.split('::');t=ast.parse((W/name).read_text(encoding='utf-8'));assert len([n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==fn])==1,selector
 for n in ast.walk(t):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
   try:names=ast.literal_eval(n.args[0])
   except (ValueError,TypeError):continue
   assert 'request' not in ([v.strip() for v in names.split(',')] if isinstance(names,str) else names)
(e/'LEGACY_CURRENT_SELECTORS.json').write_text(json.dumps({'selectors':selectors,'literal_functions':len(selectors),'reuse_excluded_ordinary15':sorted(newselectors),'reason':'First current old-supervisor/image/relay/entrypoint consumers since actual Root kernel43e1 and currentmain assembly; original15 controls+RootFS+recovery4 alreadyqualified and excluded. Affected Core lookup/recover consumers +real import/process graph currentinputs.'},indent=2)+'\n',encoding='utf-8')
note=(' Actual current acceptance followup CLAIM Root: original legacy supervisor/image/relay/entrypoint consumer functions on newkernelc799/currentmain union, '
 'plus3affected Core lookup/recover functions and3real import/process architecture selectors. '+str(len(selectors))+' literalfunctions AST/reservednames validated, countsfromactualcollectiononly. '
 'All8 newV3 selectorfunctions representing qualified15ordinary controls explicitly EXCLUDED, recovery4/RootFS notreplayed. '
 'Reason: old570/previous6215 assembly cannot qualify changedkernel/maintenance/image/Coreprojection/currentmain7sources; this is firstaffectedoldconsumer run, not unchangedpassed replay. '
 'Freeze pure committedGit source, original Tools first then focusedX86A ONLYifGREEN; all frozenfiles/ZIP/image/HEAD/index beforeAFTER, originalmax6 semaphore; stop onanyfailure. '
 'Keep PR48head immutable untilterminal. WholePR48 fullgate/mutations/factory/release remainOPEN; no phaseacceptance.')
lines=(W/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();repl=[]
for prefix in ['- **P6 integrated HIGH1/HIGH2/HIGH3 CURRENT','| P6 integrated high-priority fixture regressions |']:
 old=next(x for x in lines if x.startswith(prefix));repl.append((prefix,old.rstrip(' |')+note+(' |' if prefix.startswith('|') else '')))
branch=h['update'](W,c(W,'git','rev-parse','HEAD'),'docs: claim current tools and affected original supervisor integration',repl,'- ROOT حُددت فحوص تكامل المستهلكين القديمة المتأثرة بمصدر Root الجديد ودمج main؛ الاختبارات الجديدة الناجحة مستثناة من الإعادة. نبدأ بالأدوات ثم النطاق المحدد إذا نجحت.')
h['update'](R,c(R,'git','rev-parse','HEAD'),'docs: record exact current phase six affected check claim',[(p,v.rstrip(' |')+' Frozen branch claim '+branch+'.'+(' |' if p.startswith('|') else '')) for p,v in repl],'- ROOT فحص تكامل المرحلة٦ الحالي حُجز بمحددات مطابقة للمصدر، مع إعادة استخدام النجاحات المثبتة. لا دمج رئيسي أو نشر حتى اكتمال بوابات القبول المطلوبة.')
target=e/'current-legacy-freeze'
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(W),str(target)],cwd=R,check=True)
m=json.loads((target/'manifest.json').read_text(encoding='utf-8'));assert m['head']==branch
source=target/'source'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
 mismatches=[n for n,v in m['files'].items() if not(source/n).is_file() or sha(source/n)!=v]
 if sha(target/'frozen.zip')!=m['archive_sha256']:mismatches.append('ZIP')
 if c(W,'git','rev-parse','HEAD')!=branch:mismatches.append('HEAD')
 if c(W,'git','status','--porcelain'):mismatches.append('WORKTREE')
 return mismatches
before=identity();assert not before
index_before=c(W,'git','ls-files','--stage');image=c(R,'docker','image','inspect','crypto-linux-gate:x86_64','--format','{{.Id}}') if False else None
label='P6-CURRENT-LEGACY-INTEGRATION-20261106'
with (e/'current-tools.raw.log').open('w',encoding='utf-8',newline='\n') as log:
 result=subprocess.run([sys.executable,'-I','-B',str(source/'scripts/linux_gate.py'),'tools','--label',label],cwd=source,stdout=log,stderr=subprocess.STDOUT)
after=identity();assert c(W,'git','ls-files','--stage')==index_before;assert not after
runs=sorted((source/'.cache/linux-gate'/label).glob('run-*/summary.json'));assert runs
summary=json.loads(runs[-1].read_text(encoding='utf-8'))
record={'head':branch,'archive_sha256':m['archive_sha256'],'file_count':m['file_count'],'execution_source':'pure committed Git archive; native executes frozen/source, not CRLF worktree projection','before':before,'after':after,'sourcezip_held':not after,'index_entries_held':True,'exit':result.returncode,'summary':summary,'log_sha256':sha(e/'current-tools.raw.log'),'qualified_tools':result.returncode==0 and summary['verdict']=='GREEN'}
(e/'CURRENT_TOOLS_TERMINAL.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print('TOOLS_TERMINAL',record['qualified_tools'],record['log_sha256'],flush=True)
result.check_returncode();assert record['qualified_tools']
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'.cache/p6-full-closure/frozen_native.py'),'pytest',str(target),'P6-CURRENT-LEGACY-CONSUMERS-X86-20261106','A',*selectors],cwd=R,check=True)
assert not identity() and c(W,'git','ls-files','--stage')==index_before
