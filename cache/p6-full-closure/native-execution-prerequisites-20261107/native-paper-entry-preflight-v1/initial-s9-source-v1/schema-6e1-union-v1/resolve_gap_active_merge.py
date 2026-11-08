from pathlib import Path
import ast
import copy
import hashlib
import json
import re
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
A=Path(__file__).parent/'active-current155-v1'
OURS='c725dc06fb2e63b52263757a4c292ddada78bd57'
THEIRS='36a139614923a1aaf5844d531b080350e8ebcf96'
STATUS='aeaaa6b1511eb4c37e649f56afb7631b4fcc8f95'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==OURS
assert git('rev-parse','MERGE_HEAD').decode().strip()==THEIRS
assert git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/HANDOFF.md']
p=W/'docs/HANDOFF.md';b=p.read_bytes();t=b.decode('utf-8')
blocks=re.findall(r'<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> [^\n]+\n',t,flags=re.S)
assert len(blocks)==4
replacements=[]
replacements.append(blocks[0][0]+'- Root: إصلاح مُنشئ Gap المعزول36a اجتاز الاختبار الفاشل الأصلي ثم ضابطي الاستعادة القديم والجديد فعليًا. يُدمج كاعتماد محدد دون تغيير الرياضيات أو Runtime؛ بقية القبول الكامل باقية.\n')
replacements.append('- PAPER: الساعة الحالية مؤهلة بـ٤٢ ضبطًا فعليًا مختلفًا، وضوابط S9 الأولية٧ ناجحة. المسار الجديد لتفعيل ACTIVE وربط السوق الحالي جاهز من المصدر فقط؛ المراجعة والتحضير والفحص الواحد التالي باقية، ورأس المال التجريبي١٠٬٠٠٠دولار معتمد.\n')
historical='\n\n'.join('HISTORICAL GAP MERGE CHECKPOINT '+s for s in blocks[2][1].strip().split('\n\n'))
replacements.append('ROOT GAP DEPENDENCY CURRENT: reviewed36a explicitnative_flat_pool defaultFalse+originalsuperforward, actualoriginalfailedH2ARM1PASS +newlegacy/native2PASS acceptedRoot (review358aff/currentPGGREEN). Exact constructor/new2/acceptedstatusdoc cofactor merged ordinarily preservingcurrent149Runtime/Store/financial/clock/UIDpaths; no H2/2replay/wholehardeningclaim. Runtime._withdraw SCOPEbaseline remainsRoot/UIDownedseparate.\n\n'+blocks[2][0]+historical+'\n')
replacements.append('| P5 native PAPER issuer producer | UID originalproducer / Root Runtime+Gap+native / E11 same149 ACTIVE | Originalprepared18, financial82 andotherboundedpasses retainedseparately; actualfreshinitialS9 7distinctARMqualified, no approvedENTRY/factorygrade. RootGap36a ctor/new2 reviewed/sourceexact/currentPGGREEN; actualfailedH2first1+new2PASS acceptedRoot, no replay. CurrentoriginalACTIVE test sameTaskreadfix c725 SourceCLOSED0 UID235f745a; ONEgenuineACTIVEnativeUNRUN/finalunionPG+Rootqueue next. OwnRuntime/Store/UID6 untouched; actualscopebaseline/H1H5/fullgates/default500/verifiedmerge/deploy/5-6OPEN. |\n')
it=iter(replacements)
t=re.sub(r'<<<<<<< HEAD\n.*?=======\n.*?>>>>>>> [^\n]+\n',lambda _m:next(it),t,flags=re.S)
assert not any(m in t for m in ('<<<<<<<','=======','>>>>>>>'))
current=[(i,s) for i,s in enumerate(t.splitlines()) if s.startswith('E11 / e11_takeover / win-naji CURRENT SAME149 ACTIVE_CURRENT155 samebatchCURRENT_ROOT_READ_FIX')]
assert len(current)==1
lines=t.splitlines()
lines[current[0][0]]='E11 / e11_takeover / win-naji CURRENT SAME149 ACTIVE_CURRENT155 COHERENT_SOURCE_FROZEN/nativeONE_UNRUN. Ordinary1551f21->cc9 preserves5prodexact/fa9/FundingwholeASTexceptprivateimports; ownRuntime/Store/FinancialSource/NativeRisk/Prepared/Domainmath exactours. NEWONE actualGR1/S9->originalACTIVEFULL+sameTaskread->currentnativePaperclock/Root/HTTPWSfunding/lifetime/conservation case. UID samebatch175925OPEN1 stalepre-marketRoot fixedONLY2originalcurrentread+ledgerlines c725/delta1d2a; UID235f745a CLOSED0_SOURCE_ONLY/old7bodies/defaultscheduleexact. RootRELEASE exactGap36a ctor boolFalse+superforward/new2 +acceptedstatusdoc aeaaa ordinarilyintegrated; actualfailedH2first1/new2PASS/review358aff/currentPGGREEN reusedONLYqualifiedinputs, no rootRuntimeSCOPEbaselinefix adopted. HFconflict4/all3stages preserved; AGENTlessonsunion. Combinedstatics currentexactnewcofactor thenfinaldefaultPG/RootqueueONEpositive next; prior71PGGREEN171STATIC only/sourceoldtest preserved. No Source/code/age/budget/fees/ACTIVEflags madeup; READ1000/TOTAL6000/4s/30s unchanged. Prior7S9/42clock/48funding/18prepared retainedbounded/no old104/H2/2replay. ACTIVE/default500/ENTRY/generalS9/wholegates/verifiedmerge/deploy/5-6OPEN.'
for i,s in enumerate(lines):
    if s.startswith('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 ACTIVE samebatchCURRENTROOTFIX +GapcofactorCLAIM |'):
        lines[i]='| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 coherentACTIVE/current155 SOURCE_FROZEN | Ordinary155cc9 +exactGap36a/new2/acceptedstatusdoc; Runtime/Store/UID6 preserved. UID235f745a samebatchSOURCE_CLOSED0 currentrootreadfixc725, old7bodies/defaultscheduleheld. ONEgenuineACTIVE/nativewireUNRUN; nextnewcofactorstatics/defaultPG/RootONEdispatch, noold104/7/H2/2replay/default500/phasegrant. |'
nl='\r\n' if b'\r\n' in b else '\n';p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
products=git('diff','--name-only',OURS,'--','src').decode().splitlines()
assert products==['src/trader_domain/venue_gap.py'],products
for f in ['src/trader_domain/venue_gap.py','tests/unit/paper/test_gap_native_flat_restore.py']:
    assert (W/f).read_bytes()==git('show',THEIRS+':'+f),f
f='tests/architecture/test_status_current_scope.py'
assert (W/f).read_bytes()==git('show',STATUS+':'+f)
for f in ['tests/architecture/rules/exec_static.py','tests/architecture/test_exec_static.py','tests/unit/service/test_native_paper_initial_state.py']:
    assert (W/f).read_bytes()==git('show',OURS+':'+f),f
f='src/trader_domain/venue_gap.py'
old=ast.parse(git('show',OURS+':'+f).decode('utf-8'));new=ast.parse((W/f).read_text(encoding='utf-8'))
norm=copy.deepcopy(new)
ctor=next(n for n in next(c for c in norm.body if isinstance(c,ast.ClassDef) and c.name=='GapReplayCore').body if isinstance(n,ast.FunctionDef) and n.name=='__init__')
assert ctor.args.kwonlyargs[-1].arg=='native_flat_pool' and ast.literal_eval(ctor.args.kw_defaults[-1]) is False
ctor.args.kwonlyargs=ctor.args.kwonlyargs[:-1];ctor.args.kw_defaults=ctor.args.kw_defaults[:-1]
calls=[n for n in ast.walk(ctor) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='__init__']
assert len(calls)==1
assert ast.unparse(calls[0].keywords[-1].value)=='native_flat_pool'
assert calls[0].keywords[-1].arg=='native_flat_pool';calls[0].keywords=calls[0].keywords[:-1]
assert ast.dump(norm)==ast.dump(old),'wholemoduleowned2additionsinverse'
record={'grade':'ORDINARY_DEVELOPMENT_GAP_COFACTOR_SOURCE_QUALIFIED','parents':[OURS,THEIRS],'status_document_source':STATUS,'products_changed':products,'constructor_inverse':'WHOLEmoduleAST EXACT remove2explicitBoolFalse+superforward additions; no math/restorealgorithm changes','new_test':'BYTE_EXACT36a/2paramcases; actualRootfirstH2+2pass/review358aff/PGGREEN reused,no rerun','currentACTIVEtest':'BYTE_EXACTc725/test660bafe8/UID235f745a SOURCE_CLOSED0','foreign_source':'ALL other product BYTE_EXACTc725 including155/fa9, Runtime/Store/FinancialSource/NativeRisk/Prepared/UID6','exec_staticpins':'Already BYTE_EXACTours/no edit','HANDOFF':'4conflicts/all3stages saved; currentACTIVE/Root42/prepared18+initial7+Gap3 scope retained, incomingoldrunningclaims historical','AGENTS':'automaticunion retainsRootconstructor/importclosure lessons andourpriorcodec/currentness lessons','native':'NONE byE11; finalcoherentcurrentPG/RootONEgenuineACTIVE next/no104old7/H2/2replay/default500 upgrade'}
out=A/'GAP_COFACTOR_ORDINARY_MERGE_PROOF.json';out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','merge: carry reviewed native gap constructor into current PAPER activation work'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
assert not git('status','--porcelain').strip()
print(json.dumps({'head':git('rev-parse','HEAD').decode().strip(),'proof_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'whole_owned2_inverse':'EXACT','other_products':'BYTE_EXACTc725'}))
