from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer';Q=Path(__file__).parent
BASE='fe4ac993990a9b3d3ad06d5792086bd7ca7ca1f8'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==BASE
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
rp=R/'.cache/integration/receipts/ROOT-ACTIVE-READ-FE4-DIAG-ARM.json';rb=rp.read_bytes();r=json.loads(rb)
assert r['exit']==1 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and r['before']['head']==r['after']['head']==BASE
raw=W/'.cache/linux-gate/ROOT-ACTIVE-READ-FE4-DIAG-ARM/run-0001/router-pytest-A.log';b=raw.read_bytes()
marker='PAPER-CURRENT-READ-DIAGNOSTIC '
notes=[json.loads(s.split(marker,1)[1]) for s in b.decode('utf-8').splitlines() if marker in s and s.split(marker,1)[1].startswith('{"grade"')]
assert len(notes)==1
n=notes[0];assert n['grade']=='UNKNOWN' and n['overflow'] is True
starts=sum(e[0]=='CHECK_START' for e in n['events']);assert starts==4 and len(n['events'])==9
d={'grade':'ACTUAL_FE4_RED_DIAGNOSTIC_UNKNOWN_NOT_PREDICATE_PROOF','source':BASE,'result':'1FAIL72.38s/0PASS/CLEAN/complete; actualfailingguardunchanged','receipt_sha256':hashlib.sha256(rb).hexdigest(),'raw_sha256':hashlib.sha256(b).hexdigest(),'actualnote':n,'cause_limit':'4checkstarts/9scalarevents => not64call/256eventcap. Actualnativeclauselistnotprinted, do notinfer Root/timing. Originalactualflagslost underglobaloverflow.','observer_source_cause_HOST':'Exactoriginalguard AST DATA harness produceshealthy11LINEvisits due1292→1293→1292; oldlen10 wronglyglobaloverflows then suppresseslaterexactfailedframeflags. Source-levelobserverdefect measured onHOST3.14.6, no nativepredicateinference.','host_probe_sha256':'4387876f71a44a4f5f247cf8c83fec57677a7ea0a53a57c3e9c0e967065ea07a','root_release':'ONLY diagnosticcorrection coalesce/percalllinebound separate64calls/256events; preserveexactfailedframe/directrootreturnbools evenclauseUNKNOWN; no roots/frame retention/extraRootreads/products/oracle/budgetchanges','preparation_refusal':'Initialartifactparser matched escapedJSONsummary too, JSONDecodeError BEFOREHF/sourcewrite; exactraw gradeJSONnote filter fixed/no dependentreadiness fromrefusal.','next':'claim beforecode, delta/sourceinverse/statics/freeze/currentPG/sameRootreview/failedONE only'}
(Q/'ACTUAL_FE4_UNKNOWN_RESULT.json').write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md';rawhf=p.read_bytes();lines=rawhf.decode('utf-8').splitlines()
changes=[
('- E11: تشخيص رفض القراءة الأخيرة صار محفوظًا،', '- E11: التشخيص الفعلي الأخير بقي غير حاسم بسبب عدّ مكرر لأحداث السطر؛ أُعيدت المشكلة في مسبار مصدر خالص قبل الإصلاح. نصلح عدّ المراقب فقط ونحفظ القيم الأصلية المقاسة حتى لو تعذر تصنيف مسار الأسطر. المنتج والمهل والحراسة والاختبار كما هي؛ السبعة الناجحة لا تعاد.'),
('E11 / e11_takeover / win-naji CURRENT SAME149 ACTIVE_CURRENT_READ_DIAGNOSTIC SOURCE_FROZEN', 'E11 / e11_takeover / win-naji CURRENT SAME149 ACTUAL_FE4_RED_UNKNOWN observerLINE_FIX CLAIM BEFORECODE. RootROOT-ACTIVE-READ-FE4-DIAG-ARM actual1FAIL72.38s/CLEAN/complete sameoriginalerror; emittedUNKNOWN/overflowtrue withONLY4checkstarts/9scalarevents, failingpredicateSTILLUNKNOWN/noRootorTiminginference. ExactguardAST HOST3.14.6 DATAreplay4387876f measuredhealthy11LINEvisits because1292→1293→1292; oldlen10 wronglysetsGLOBALoverflow andsuppresseslaterfailedframe/rootflags. Nativeactualclausesequencenotlogged; HOSTsourceobservercause notnativepredicateproof. RootRELEASEONLYtestobserver correction: percalluniqueguardlines/coalescedrepeats boundedindependent64call/256eventcaps, preserveexactfailedframe+directoriginalRootRETURN/lifetimeboolsevenunclassifiedclause withUNKNOWN. Actualsameerrorbare-raise/toolretire/allACTIVEoracles/old7/defaults/schedule/READ1000TOTAL6000/4s/30s/productsunchanged/noRootrecapture/frame retention/Runtime/native_paper/UID edits. Claimbeforecode, actualFE4result/proof/107RED/reviews/PG preserved. Nextdelta/inverse/statics/freeze/currentPG/sameRootreview/failedONEdiagnostic only; noactualfix/ACTIVE500/default/ENTRY/phasegrade.'),
('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 CURRENT_READ diagnosticSOURCE_FROZEN |','| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 actualFE4UNKNOWN observerLINEfixCLAIM | NativeRED1/CLEAN72.38s/UNKNOWN capsnotcall-event; exactHOSTguardreplays11visits/rootline1292twice, oldcap10 falseoverflow. FixTESTobserver only percallcoalescing/separatecaps/preserveactualflagswithclauseUNKNOWN; products/alloracles/defaults/old7held. Nextsourceproof/statics/PG/sameRootreview/failedONE, noRootpredicate/guardwaiver/phaseclaim. |'),
]
for prefix,replacement in changes:
    ids=[i for i,s in enumerate(lines) if s.startswith(prefix)];assert len(ids)==1,(prefix,ids)
    lines[ids[0]]=replacement
nl='\r\n' if b'\r\n' in rawhf else '\n';p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','docs: retain unknown native diagnostic and claim line-event correction'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
print(json.dumps({'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip(),'result_sha256':hashlib.sha256((Q/'ACTUAL_FE4_UNKNOWN_RESULT.json').read_bytes()).hexdigest()}))
