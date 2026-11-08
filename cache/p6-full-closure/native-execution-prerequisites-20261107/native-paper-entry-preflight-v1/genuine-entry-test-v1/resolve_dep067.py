import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-genuine-entry'
Q=Path(__file__).parent;OURS='b212ab170cb2c74387ce4189672a46cec05e3b2f';DEP='0679bed9b81352ae99380a08be16927c17844cfe'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==OURS
assert git('rev-parse','MERGE_HEAD').decode().strip()==DEP
assert git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/HANDOFF.md']
p=W/'docs/HANDOFF.md';raw=p.read_bytes();text=raw.decode('utf-8')
blocks=re.findall(r'<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> [^\n]+\n',text,re.S);assert len(blocks)==4
def historic(s):return '\n\n'.join('HISTORICAL DEP067 CHECKPOINT '+x for x in s.strip().split('\n\n'))+'\n'
replacements=[
 blocks[0][0]+'- UID/Root: مصادر نشر ENTRY والخطط والقبول الأصلي مراجَعة من المصدر فقط. تشغيل31 على المصدر33a توقف تشخيصيًا بعد نجاحين؛ بقيت31 غير مؤهلة بسبب غياب اعتماد6e1 المقبول، فتُحفظ النتيجة وتُعاد الحزمة على الاعتماد الصحيح دون تحسين جديد أو تغيير مهلة.\n',
 blocks[1][0]+blocks[1][1],
 blocks[2][0]+'\nROOT067 DEVELOPMENT DEPENDENCY CURRENT: actual nativePAPER admission source +current164c1 sixENTRY/Plans/publication ordinaryunion into actual107/155/6e1/Gap source beforegenuineENTRYtest. Allsource reviews/PG reusablewithininputs ONLY; native31 old33a INTERRUPTED1430s with2actualoutcomes retained/whole31UNQUALIFIED due missingaccepted6e1 compilerdependency, no optimization/defaultbudgetclaim. Rootnextqueue31+7 oncoherentunion; source/RootTask/Scope/Runtime guards preserved. Actualgenuineapprovedprepare/ENTRY/actor/machine/journal/TX2/O2/default stillOPEN.\n\n'+historic(blocks[2][1]),
 blocks[3][0]+'\n'+'\n'.join(blocks[3][1].splitlines()[:3])+'\n',
]
it=iter(replacements);text=re.sub(r'<<<<<<< HEAD\n.*?=======\n.*?>>>>>>> [^\n]+\n',lambda m:next(it),text,flags=re.S)
assert not any(m in text for m in ('<<<<<<<','=======','>>>>>>>'))
lines=text.splitlines()
idx=[i for i,s in enumerate(lines) if s.startswith('E11 / e11_takeover / win-naji CURRENT GENUINE_ENTRY_TEST CLAIM')];assert len(idx)==1
lines[idx[0]]='E11 / e11_takeover / win-naji CURRENT GENUINE_ENTRY_TEST SOURCE_PREFLIGHT afterclaimedordinarydevelopment107+Root067: original149107 remainsFROZEN forACTIVEactualONE. NEWtemporarysource/testbranch feeds149/164/notnewPR/memory; ONLYnewwhole test_native_paper_genuine_entry.py authoredafteractualproducercontract trace, no product edits. Incoming7 ENTRY/admissionproducts actualreviewed067 with newer107RuntimeS9guard/155/financialschema6e1/Gap/status/finance retained; oldRuntime methoddeltaONLY _observe/_publish exactreleasedbranches. ConflictHF4/all3stages saved/AGENTunion; native31old33a interrupted/unqualified due missing6e1,2actualoutcomes retained/no newoptimization. Rootwillusecoherentdependency first for31+7, no ENTRYauthority fromconstructors/sourcepasses. Firstread actualRiskCollector/operating/nativePaper ports/NativePaperPlans/Engine/Intake; any actualmissingproductionport/caller reportedBEFOREsourceexpansion. Rootadmission/machine/journal andUIDREAD/preplanWIP disjoint/notmerged. NativeUNRUN/Rootonly/no old7/104replay.'
for i,s in enumerate(lines):
    if s.startswith('| P5 genuine native PAPER ENTRY test |'):
        lines[i]='| P5 genuine native PAPER ENTRY test | E11 / e11_takeover / win-naji; temporaryclaimedfrom107 feeding149/164 | Ordinary067developmentdep integratedpreserving107/155/6e1/Gap/Runtimeguards; newwhole genuinetestONLY/sourceportpreflight FIRST. Rootold31interrupted/unqualified missing6e1 preserved,2actualoutcomes retained; Rootusescoherentunion for31+7. ActualRiskCollector/Engine/Intake/Plans/approvedprepare nofakeoperatingREADY/Memory/approval/preview; missingproducer exactreport beforeexpansion. NativeUNRUN/noold7-104replay. |'
nl='\r\n' if b'\r\n' in raw else '\n';p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
products=git('diff','--name-only',OURS,'--','src').decode().splitlines()
expected=['src/trader/risk/native_paper.py','src/trader/risk/paper_prepared.py','src/trader/store/repos/paper.py','src/trader/sys/service/paper_entry.py','src/trader/sys/service/paper_entry_publication.py','src/trader/sys/service/paper_plans.py','src/trader/sys/service/paper_runtime.py']
assert products==expected,products
for f in expected:
    assert (W/f).read_bytes()==git('show',DEP+':'+f),f
f='src/trader/sys/service/paper_runtime.py'
before=ast.parse(git('show',OURS+':'+f).decode('utf-8'));after=ast.parse((W/f).read_text(encoding='utf-8'))
methods=lambda t:{n.name:ast.dump(n) for n in next(c for c in t.body if isinstance(c,ast.ClassDef) and c.name=='NativePaperRuntime').body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
bm,am=methods(before),methods(after)
assert bm.keys()==am.keys()
changed=[n for n in bm if bm[n]!=am[n]];assert changed==['_observe','_publish'],changed
assert bm['restore_initial_risk']==am['restore_initial_risk']
protected=['src/trader/sys/service/paper_financial_source.py','src/trader_domain/paper_financial.py','src/trader_domain/paper_ports.py','src/trader_domain/venue_gap.py','src/trader/sys/service/paper_clock.py','src/trader/admin/ctl/paper_clock_binding.py','src/trader/sys/service/paper_funding.py','tests/unit/service/test_native_paper_initial_state.py','tests/architecture/test_status_current_scope.py']
for f in protected:assert (W/f).read_bytes()==git('show',OURS+':'+f),f
record={'grade':'COHERENT_DEVELOPMENT_DEPENDENCY_SOURCE_ONLY_NOT_NATIVE_ACCEPTANCE','parents':[OURS,DEP],'base_actual107':'107ecadb28527d1484d083fe0ec6e4ff4c544c40','incoming7products_BYTE_EXACT067':expected,'Runtime_oldmethoddelta':changed,'Runtime_all_other_methods':'AST_EXACT107 incloriginalrestore_initial_risk canonicalportguard','all_6e1_schema_code_and_test':'retainednotolder33a; no secondoptimization/valuecache/deadlinechange','protected_newer_files_BYTE_EXACT107':protected,'HF':'4conflicts/all3stages saved, latestclaims+incomingproducerproofs retained historical/currentboundaries, no duplicateoldprofile/retainedprepcurrentrows','AGENTS':'automaticsemanticunion preservesbothsides','native31old33a':'Root interrupted1430s after2actualoutcomes/CLEAN butWHOLE31UNQUALIFIED missingaccepted6e1 dependency, no acceptanceupgrade','next':'NotifyRootcoherentcommitBEFOREnewtest; RootcurrentPG/native31+7; E11genuineENTRYtest sourceportpreflight thenonewhole test only, no native'}
out=Q/'COHERENT_107_067_SOURCE_PROOF.json';out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','merge: preserve current PAPER startup with reviewed ENTRY admission producers'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
assert not git('status','--porcelain').strip()
print(json.dumps({'head':git('rev-parse','HEAD').decode().strip(),'proof_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'incoming_products':len(products),'Runtime_changed_old_methods':changed}))
