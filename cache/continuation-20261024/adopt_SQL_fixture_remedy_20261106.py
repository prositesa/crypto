from pathlib import Path
import ast
import hashlib
import json
import runpy
import shutil
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
T=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/current-architecture-repair-20261106/sql-open-fixture-directory-remedy'
D=R/'.cache/continuation-20261024/linux-archives/P6-SQL-OPEN-DIAGNOSTIC-V3-20261106'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
def tree(b):return ast.parse(b.decode('utf-8'))
name='tests/unit/service/test_admin_composition.py';original=subprocess.check_output(['git','show','6215c30dee3dfced6385225d4baec10c94b953e9:'+name],cwd=W)
candidate=(T/'files'/name).read_bytes()
assert sha((T/'SOURCE_READY.json').read_bytes())=='ed04fedc76ca35ed98f012bb7a6b68ef0b054ae8205f924e4107c77cce30c351'
assert sha(candidate)=='d3f07c0b6991253af71ae7f189776ddbc608c94d5a4cf815af9a8ab7e6d4c9cc'
a,b=tree(original),tree(candidate)
assert len([x for x in ast.walk(a) if isinstance(x,ast.Assert)])==67
assert [ast.dump(x) for x in ast.walk(a) if isinstance(x,ast.Assert)]==[ast.dump(x) for x in ast.walk(b) if isinstance(x,ast.Assert)]
for syntax in (a,b):syntax.body=[x for x in syntax.body if not isinstance(x,ast.FunctionDef) or x.name!='_safety_file_pins']
assert ast.dump(a)==ast.dump(b)
assert api['checked'](W,'git','rev-parse','HEAD')=='2350a4902b0510edbde9c705a659d70a67a1d1a7' and not api['checked'](W,'git','status','--porcelain')
assert sha((W/name).read_bytes())=='e68dc45746baf36b25dae4641dd56429b67c78519a64f1ff2a55a645720a4059'
result=json.loads((D/'P6-SQL-OPEN-DIAG-V3-ARM-result.json').read_text(encoding='utf-8'))
assert result['exit']==1 and result['source_archive_identity_held_before_after']
log=(D/'P6-SQL-OPEN-DIAG-V3-ARM.log').read_bytes();assert sha(log)=='3ad77823866710e297f6d26a06259d9b99f02c1d00c3dbfd685939de92d16359'
assert b'"overflow": false' in log and b'builtins.IsADirectoryError' in log
raw=C/'.cache/linux-gate/P6-SQL-OPEN-DIAG-V3-ARM/run-0001';dest=D/'router-receipts';dest.mkdir(exist_ok=True)
summary=json.loads((raw/'summary.json').read_text(encoding='utf-8'));assert summary['router']['removed'] and summary['complete']
for f in raw.iterdir():
    if f.is_file():
        out=dest/f.name
        if out.exists():assert out.read_bytes()==f.read_bytes()
        else:shutil.copyfile(f,out)
(T/'ROOT_INDEPENDENT_SOURCE_REVIEW.json').write_text(json.dumps({'verdict':'CLOSED_0_SOURCE_ONLY','reviewer':'Root01a187fc','candidate':sha(candidate),'original':sha(original),'all67asserts_exact':True,'entire_module_AST_except_helper_exact':True,'directory_and_all_descendant_files_pinned':True,'no_product_trace_runner_budget_change':True,'causal_limitation':'V3nativeobservedIsADirectoryatfactoryopenboundary; sourcehelperflatopenarchive explainsbeforeentered; remedyactualnativeUNRUN','affected_selectors':'sameparametrizedtestbothprepareandopen; sharedhelperchanged'},indent=2)+'\n',encoding='utf-8')
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
diag=('CURRENT THISFIXTURECOMMIT removesALLtemporaryV3trace withordinarycommit and adoptsONEWHOLEtest original74c→d3f07c0b, ONLY_safety_file_pins helperdelta: recursiveactualdirectorymetadata+all descendantfileSHA/metadata/relativekeys, no skippingarchive. '
 'All67asserts/entireothermoduleAST/factorycall/actualrealprepare/malformedSQL/777budgets EXACT6215; productionlogicEXACT6215. SourceREADYed04/FREEZE93b1/proof92ae+RootindependentASTreview CLOSED0SOURCE; authorstaticsGREEN. '
 'V3official2350 exact[open]1FAIL3ad77823866710e297f6d26a06259d9b99f02c1d00c3dbfd685939de92d16359, BOUNDED_OBSERVED/overflowFALSE identifiesIsADirectoryError atfactorySafetyRuntime.open_existing line71→startup_refusals70. SourceconfirmsactualpreparecreatesarchiveDIRECTORY; patchedopen callsfail_sql→flatpinhelperopensarchive rb BEFOREentered.append. '
 'CORRECTIONpreviousentered[]=>patchedopenunentered/prepareprereqfailure inferenceUNQUALIFIED; traceexcludedtestframe, exactinnerstagequalifiedbyliteralunchangedsource. No productionfaultclaimed. OriginalARM52=51P1F24c1/V2RED536151retained, no51replay. '
 'FIRSTchangedsharedhelper2phase officialARM next; passingtargetSQLmustexecuteactualSQLite beforeHELD/noheal/noIPC assertions. Nativepack/source/ZIPbeforeAFTER+removedtrue required. No full52/phaseacceptanceupgrade/no power/RouterOS/productdata changes.')
pfx='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT';state=next(x for x in lines if x.startswith(pfx)).split(':** ',1)[1]
state='CURRENT THISFIXTURECOMMIT removesdiagnostic/adoptsWHOLEhelper-onlyfixture d3f07c0b; productionEXACT6215. '+state[state.index('CURRENT assembledproduction source6215'):]
start=state.index('OnlySafetySQL[open] remainsRED');end=state.index(' LedgerPR106FULLR2',start)
state=state[:start]+'OnlySafetySQL[open] originalRED24c1/V2RED536151/V3RED3ad778 retained; V3IsADirectoryError boundedobserved atopenboundary andliteraltesthelperopensnewarchive rb beforeentered marker. Priorunenteredopen/prepare-prereqinference correctedUNQUALIFIED. WHOLEd3f07fixture removestrace/repairsONLYrecursivepinhelper, all67asserts/otherAST/budgets held; FIRSTaffected2phaseARMpending, no51replay.'+state[end:]
repls=[('- **P6 Safety SQL open pretarget diagnostic CURRENT','- **P6 Safety SQL open pretarget diagnostic CURRENT (Root01a187fc / UID author / win-naji):** '+diag),
 ('| P6 Safety SQL open pretarget diagnostic |','| P6 Safety SQL open pretarget diagnostic | Root01a187fc / UID author / win-naji | '+diag+' |'),
 (pfx,pfx+' (Root01a187fc / win-naji; PR48DRAFT):** '+state),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+state+' |')]
for key,value in repls:
    ix=[i for i,x in enumerate(lines) if x.startswith(key)];assert len(ix)==1;lines[ix[0]]=value
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
arabic='- ROOT كشف التشخيصIsADirectoryError عند حدopen: مساعد الاختبار حاول قراءةarchive كملف قبل علامةالدخول. صُحح الاستنتاج السابق عن عدم استدعاءopen، وأُزيل التشخيص المؤقت واعتمد إصلاحfixture وحده مع جميع التأكيدات والمهل؛ التالي فحص الحالتين المتأثرتين رسميًا، دون إعادة٥١نجاحًا أو إعلان قبول كامل.'
lines.insert(mark+2,arabic);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
(W/name).write_bytes(candidate);(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
assert set(api['checked'](W,'git','diff','--name-only','6215c30dee3dfced6385225d4baec10c94b953e9').splitlines())=={name,'docs/HANDOFF.md'}
subprocess.run(['git','diff','--check'],cwd=W,check=True);subprocess.run(['git','add',name,'docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','test: pin safety archive directories before genuine SQL failure witness'],cwd=W,check=True)
head=api['checked'](W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: correct SQL witness cause and record trace removal with fixture-only remedy',[(k,v.replace('THISFIXTURECOMMIT',head)) for k,v in repls],arabic,cleanup_root_summaries=True)
(T/'ACTUAL_ADOPTION.json').write_text(json.dumps({'head':head,'main':main,'trace_removed':True,'production_exact':'6215c30dee3dfced6385225d4baec10c94b953e9','native_pending':True},indent=2)+'\n',encoding='utf-8')
assert not api['checked'](C,'git','status','--porcelain')
subprocess.run(['git','checkout','--detach',head],cwd=C,check=True)
label='P6-SQL-FIXTURE-ARCHIVE-REMEDY-20261106';A=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(C),label],cwd=R,check=True)
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(C),str(A),'P6-SQL-FIXTURE-AFFECTED2-ARM','tests/unit/service/test_admin_composition.py::test_real_sqlite_failure_in_safety_factory_keeps_held_health_without_healing_or_ipc'],cwd=R,check=True)
