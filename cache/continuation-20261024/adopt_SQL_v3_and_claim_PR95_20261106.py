from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
T=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/current-architecture-repair-20261106/sql-open-diagnostic-v3'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
name='tests/unit/service/test_admin_composition.py'
v2=(T.parent/'sql-open-diagnostic-v2/files'/name).read_bytes();v3=(T/'files'/name).read_bytes()
assert sha(v3)=='e68dc45746baf36b25dae4641dd56429b67c78519a64f1ff2a55a645720a4059'
assert v3.replace(b'if event == "exception":',b'if event in {"call", "return", "exception"}:')==v2
assert sha((T/'SOURCE_READY.json').read_bytes())=='ed94f3c6cc668228940131fda63211f38560215016065882ae025fdd4bd732fe'
assert len([x for x in ast.walk(ast.parse(v3)) if isinstance(x,ast.Assert)])==67
(T/'ROOT_INDEPENDENT_DELTA_REVIEW.json').write_text(json.dumps({'verdict':'CLOSED_0_SOURCE_ONLY','independent_reviewer':'Root01a187fc','candidate':sha(v3),'exact_only_delta':'call/return/exception -> exception ONLY','all_other_bytes_exact_V2':True,'prior_reviews':['c307','813366'],'native_unrun':True,'limits':'bounded32; overflowTRUNCATED_UNKNOWN; isolatedpassNONREPROONLY; diagnostictemporarynotacceptance'},indent=2)+'\n',encoding='utf-8')
source=api['checked'](W,'git','rev-parse','HEAD');assert source=='237dbe4aeff414d0544d73a5482f071b9b77e0ee' and not api['checked'](W,'git','status','--porcelain')
original=(W/name).read_bytes();assert sha(original).startswith('74c8579a')
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
diag=('CURRENT THISDIAGV3 adoptsWHOLEtest74c8579a→e68dc457 temporarily; productionlogicEXACT6215/qualified424fce501. V3READYed94/FREEZEf1a7/RootindependentinverseCLOSED0: ONLYV2eventfilter exceptionONLY, allotherbytesV2/67asserts/factorycall/handlers/budgets held. '
 'V2officialexact[open] again1FAIL536151/sourceheld/removedtrue, traceoverflowTRUNCATED_UNKNOWN, causeUNKNOWN; originalARM52=51P1F24c1 preserved. '
 'FIRSTV3officialONE[open] pending, no51replay. Bounded32safeexceptionevents only/no locals/messages/SQL/workertrace; restorefinally/neveroverridepreexistingtrace; overflowexplicit. IsolatedPASS NONREPRO_CONTEXT_UNKNOWN ONLY. Restore74c8579aordinarycommitafterresult beforeproductionacceptance. No power/RouterOS/productdata changes.')
e11=('CLAIMED_SUCCESSOR Root01a187fc / p6_parent_failure_cleanup / win-naji SAMEPR95 codex/p5-report-wait-key, existingreviewcopy. '
 'Actual5d9315c6 all15d164pins exact; readonlye7685/b88246 ordinarymainba03 qualification ONLYHANDOFFconflict/allstagespreserved, no product/config rewrite. '
 'NEXT ordinarymergeLATESTmain onSAMEbranch, preserveall3HANDOFFstages/currentrows andall15ownpins, actualfrozenGitqualification then FIRSTcurrentaffected8architectureFUNCTIONselectors; eightOLDconfigWHOLEfileswereASTpreflightonly, notarchitecture. '
 'No ownconfigGREENreplay/old77673revival; oldretry2EACHb217/760e+4629 boundedreuse. Rootserializesmainpointer; agentonlybranchsource+HANDOFF. Currentfullgate/finalreview/source/size/expectedhead/verifiedmerge/runtimebackofflistdebt/full5/6OPEN.')
pfx='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT';state=next(x for x in lines if x.startswith(pfx)).split(':** ',1)[1]
state='CURRENT THISDIAGV3 addsONLYtemporarytestdiagnostic e68dc; productionEXACT6215. '+state[state.index('CURRENT assembledproduction source6215'):]
state=state.replace('WHOLEtest restored74c8579a, allproductionlogicEXACT6215. Cache-onlyV3exceptionsplan underUID','V2WHOLEtestwasrestored237d; CURRENTV3temporaryexception-onlydiagnostic e68dc, allproductionlogicEXACT6215. ExactONEofficialV3pending')
repls=[('- **P6 Safety SQL open pretarget diagnostic CURRENT','- **P6 Safety SQL open pretarget diagnostic CURRENT (Root01a187fc / UID author / win-naji):** '+diag),
 ('| P6 Safety SQL open pretarget diagnostic |','| P6 Safety SQL open pretarget diagnostic | Root01a187fc / UID author / win-naji | '+diag+' |'),
 (pfx,pfx+' (Root01a187fc / win-naji; PR48DRAFT):** '+state),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+state+' |'),
 ('- **P5 E11 execution configuration integration CURRENT','- **P5 E11 execution configuration integration CURRENT (Root01a187fc / p6_parent_failure_cleanup / win-naji; PR95DRAFT):** '+e11),
 ('| P5 E11 execution configuration integration |','| P5 E11 execution configuration integration | Root01a187fc / p6_parent_failure_cleanup / win-naji; SAMEPR95 | '+e11+' |')]
for k,v in repls:
    ix=[i for i,x in enumerate(lines) if x.startswith(k)];assert len(ix)==1;lines[ix[0]]=v
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT ضُيّق تشخيصSQL إلى الاستثناءات فقط مع بقاء التأكيدات والمهل، لفحص الحالة الفاشلة وحدها. وفي التوازي أُسند دمج مدخلاتmain الحالية إلى نفسPR95 ثم فحوص المعمارية المتأثرة، دون إعادة عمله الناجح أو لمس ملفات كلاودي.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
(W/name).write_bytes(v3);(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add',name,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())=={name,'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','test: narrow retained Safety diagnostic to safe exception events'],cwd=W,check=True)
head=api['checked'](W,'git','rev-parse','HEAD');subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: claim current PR95 inputs and qualify narrower SQL diagnostic',[(k,v.replace('THISDIAGV3',head)) for k,v in repls],summary,cleanup_root_summaries=True)
print(json.dumps({'diagnostic_source':head,'main_claim':main,'PR95_agent_released':True}),flush=True)
assert api['checked'](C,'git','rev-parse','HEAD')=='7d0899e5b5d100393dde1f08107ba98647225cf3' and not api['checked'](C,'git','status','--porcelain')
subprocess.run(['git','checkout','--detach',head],cwd=C,check=True)
label='P6-SQL-OPEN-DIAGNOSTIC-V3-20261106';A=R/'.cache/continuation-20261024/linux-archives'/label
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),str(C),label],cwd=R,check=True)
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),str(C),str(A),'P6-SQL-OPEN-DIAG-V3-ARM','tests/unit/service/test_admin_composition.py::test_real_sqlite_failure_in_safety_factory_keeps_held_health_without_healing_or_ipc[open]'],cwd=R,check=True)
