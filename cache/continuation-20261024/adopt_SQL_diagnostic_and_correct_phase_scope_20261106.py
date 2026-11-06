from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
T=P/'current-architecture-repair-20261106/sql-open-diagnostic-v2'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
assert sha((T/'SOURCE_READY.json').read_bytes())=='9a1918ded325d4cf36f33005ca610015bce7f4736ffbc870988b8dc7732c2203'
assert sha((T/'INDEPENDENT_DELTA_REVIEW_PARENT.json').read_bytes())=='813366173b14d4f79cd6ba3a4fd9185efcd908f05fa46162e668f470acbb9485'
audit=R/'.cache/p6-full-closure/governance-size-scope-20261105/P5_P6_SI11_SI12_EFFECTIVE_DEPENDENCY_AUDIT_20261106.json'
assert sha(audit.read_bytes())=='843d3555d6555f85f001246dbe703c87465c4e57ec1ccbb57adba5c1c4596c74'
parent=api['checked'](W,'git','rev-parse','HEAD');assert not api['checked'](W,'git','status','--porcelain')
name='tests/unit/service/test_admin_composition.py';original=(W/name).read_bytes()
assert original==subprocess.check_output(['git','show','6215c30dee3dfced6385225d4baec10c94b953e9:'+name],cwd=W)
candidate=(T/'files'/name).read_bytes();assert sha(candidate)=='4584be6795435e7282e7270ff83a4dad4bfe2d4bda028dacfeb049846eaccf75'
(T/'ACTUAL_ORIGINAL_BEFORE_ADOPTION.bin').write_bytes(original)
(W/name).write_bytes(candidate)
results=[];python=R/'.venv/Scripts/python.exe'
for cmd in [[str(python),'-I','-B','-m','ruff','check',name],
 [str(python),'-I','-B','-m','ruff','format','--check',name],
 [str(python),'-I','-B','-m','mypy','--strict','--cache-dir',str(T/'actual-mypy-cache'),name]]:
 d=subprocess.run(cmd,cwd=W,capture_output=True)
 results.append({'command':cmd,'exit':d.returncode,'output':(d.stdout+d.stderr).decode('utf-8')})
 (T/'ACTUAL_ADOPTION_STATICS.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
 print(json.dumps({'exit':d.returncode,'output':results[-1]['output'][:5000]}),flush=True)
 if d.returncode:raise SystemExit(d.returncode)
canonical=(R/'docs/HANDOFF.md').read_bytes();prior=(W/'docs/HANDOFF.md').read_bytes();lines=canonical.decode('utf-8').splitlines()
diag=('CURRENT THISDIAGNOSTICCOMMIT adoptsONEWHOLEtest_admin_composition.py 74c8579a→4584be67 +HANDOFF ONLY; productionlogicEXACT6215/currentqualifiedARM424 fce501. DiagnosticIRc307+813366 CLOSED0SOURCE, all67asserts/factorycall/handlers/inputs/budgets held; actualRuff/format/mypy1GREEN. '
 'FIRSTisolatedofficialARM ONLY[open] pending, actualrealGit/ZIP/beforeaftercopyguard required; no51replay/directSSHtests/runnerchange. Functionlocal currentthread safetrace32/no locals/messages/SQL/workertrace; previoussys.trace neveroverride, restorefinally, overflow TRUNCATED_UNKNOWN no negativeinference. '
 'OriginalARM52=51P1F24c1/rootstrictremovedtrue preserved; actualfactoryreturnedHELDbeforeintendedopenSQL, exactcaughtprereqUNKNOWN. Isolatedpass MUSTbeNONREPRO_CONTEXT_UNKNOWN/DIAGNOSTIC_UNQUALIFIED, notcausefix/SQLacceptance. '
 'Traceartifactmustberemovedwithordinarycommitbeforewholeproductionacceptance; Source6215ARM424receiptfullyarchivedbeforeownedcopyreuse. No power/RouterOS/productdata changes.')
si=('DEFERRED_PER_USER_ACTUAL5_6_CLOSURE_PRIORITY; sourceproposal028f/FREEZE96da/IRaeff preserved .cache/si-impl/SI11/current-integration-20261106 (15byteexact+3compatibilityfiles, currentFN31all130asserts/old7states held). No actualbranch/adoption/native done. '
 'CORRECTIONpriorSI11/SI12-as-full5/6-blocker claim UNQUALIFIED_AS_SCOPE inference, audit843d3555. ROADMAP247 SI11earlyeligible onlybeforeSI12;465 SI12slot163afterP17; SI7298:1594 normalleadflow BEFOREGOLIVE and1063 leadinitialBASE; P5AM5:2128 requiresSI0-9, noSI11/12; BrainAM6 requiresattestd/helper/SI6A, noSI12. '
 'Cachedworkeligiblelater/earlyparallelbutcurrentuserpriorityusescapacityactual5/6prereqs; notlost/deleted, no KimiPR34/Phase20resume/newSI12code. ExistingSOURCE/SIZE/currentgates/nativeIMAGE/L10limits remainrequired; no caps/LOCKEDwaiver/no fakeSI-CERT orclassifierreceipt/no guessedtests/docs exclusion. Actual5/6 initialrelease mayproceedthroughnormalleadflowwithrealartifact/gates/provenance.')
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'
state=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
state=state.replace('SI11-12classifier+bundle/SIZE/release/deploy/whole5/6.',
 'existinginitialreleasebundle/source/SIZE/nativeIMAGE/deploy/whole5/6; SI11/12arenotinitial5/6dependencies.')
state=state.replace('SI11Root/E11cache18claimed8c0 candidate028f readyindependentreview, preserveFN31/old7activationstates; SI12engineeringcontractsnotwaived.',
 'Scopeaudit843d withdrawsSI11/12as5/6blockers; cache028f/IRaeff keptforlaterpriority, SOURCE/SIZE/L10limitsheld.')
state='CURRENT THISDIAGNOSTICCOMMIT addsONLYtemporarytestinstrumentation (DIAGNOSTIC_UNQUALIFIED), no productionlogicchange fromqualified6215. '+state
repls=[
 ('- **P6 Safety SQL open pretarget diagnostic CURRENT','- **P6 Safety SQL open pretarget diagnostic CURRENT (Root01a187fc / UID author / win-naji):** '+diag),
 ('| P6 Safety SQL open pretarget diagnostic |','| P6 Safety SQL open pretarget diagnostic | Root01a187fc / UID author / win-naji | '+diag+' |'),
 ('- **P5 SI11 preserved vocabulary prerequisite CURRENT','- **P5 SI11 preserved vocabulary prerequisite CURRENT (Root01a187fc / cachedE11 / win-naji):** '+si),
 ('| P5 SI11 preserved vocabulary prerequisite |','| P5 SI11 preserved vocabulary prerequisite | Root01a187fc / cachedE11 / win-naji | '+si+' |'),
 (prefix,prefix+' (Root01a187fc / win-naji; PR48DRAFT):** '+state),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / win-naji | '+state+' |')]
for pfx,val in repls:
 ids=[i for i,x in enumerate(lines) if x.startswith(pfx)];assert len(ids)==1;lines[ids[0]]=val
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT صُحح نطاق الإغلاق: SI11/SI12 ليستا شرطًا للإطلاق الأولي ل٥/٦؛ عملهما محفوظ لموعده، ولا تخفيف لحدود الحزم أو الفحوص. أُضيف تشخيص مؤقت لملف اختبارSQL واحد فقط، مع بقاء الإنتاج والتأكيدات والمهل؛ تشغيله التالي رسمي على الراوتر، ونجاحه وحده لا يصلح الإخفاق الأصلي.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
assert (R/'docs/HANDOFF.md').read_bytes()==canonical and (W/'docs/HANDOFF.md').read_bytes()==prior
(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add',name,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())=={name,'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','test: retain bounded Safety startup diagnostic and correct phase dependency scope'],cwd=W,check=True)
source=api['checked'](W,'git','rev-parse','HEAD')
subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==source
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),
 'docs: record one-file Safety diagnostic and remove later classifier from phase blockers',
 [(pfx,val.replace('THISDIAGNOSTICCOMMIT',source)) for pfx,val in repls],summary,cleanup_root_summaries=True)
(T/'ACTUAL_SOURCE_ADOPTION.json').write_text(json.dumps({'source':source,'main':main,'parent':parent,
 'source_classification':'DIAGNOSTIC_UNQUALIFIED_NOT_PRODUCTION_ACCEPTANCE',
 'original_file_sha256':sha(original),'candidate_sha256':sha(candidate),'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
assert api['checked'](C,'git','rev-parse','HEAD')=='6215c30dee3dfced6385225d4baec10c94b953e9'
assert not api['checked'](C,'git','status','--porcelain')
subprocess.run(['git','checkout','--detach',source],cwd=C,check=True)
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/freeze_committed_source.py'),
 str(C),'P6-SQL-OPEN-DIAGNOSTIC-20261106'],cwd=R,check=True)
A=R/'.cache/continuation-20261024/linux-archives/P6-SQL-OPEN-DIAGNOSTIC-20261106'
selector='tests/unit/service/test_admin_composition.py::test_real_sqlite_failure_in_safety_factory_keeps_held_health_without_healing_or_ipc[open]'
syntax=ast.parse((A/'source'/name).read_text(encoding='utf-8'))
fn=next(n for n in syntax.body if isinstance(n,ast.FunctionDef) and n.name==selector.split('::')[1].split('[')[0])
d=next(x for x in fn.decorator_list if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='parametrize')
assert ast.literal_eval(d.args[0])=='phase' and ast.literal_eval(d.args[1])==['prepare','open']
subprocess.run([sys.executable,'-I','-B',str(R/'.cache/continuation-20261024/run_existing_tree_router.py'),
 str(C),str(A),'P6-SQL-OPEN-DIAG-ONLY-ARM',selector],cwd=R,check=True)
