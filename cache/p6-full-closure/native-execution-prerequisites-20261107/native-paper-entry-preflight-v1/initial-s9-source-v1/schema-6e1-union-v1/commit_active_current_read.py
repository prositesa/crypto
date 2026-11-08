from pathlib import Path
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
A=Path(__file__).parent/'active-current155-v1'
p=W/'docs/HANDOFF.md';b=p.read_bytes();lines=b.decode('utf-8').splitlines()
changes=[
('- E11: دُمجت إصلاحات الساعة155 مع حفظ التمويل وS9 الأحدث.', '- E11: المسار الجديد GR1→S9→ACTIVE→مصدر PAPER الحالي محفوظ، وفحوصه الساكنة ناجحة. المراجعة التقطت حاجة إلى قراءة أصلية جديدة بعد تحديث السوق، فأُضيفت دون تغيير الحماية أو المال. نعتمد أيضًا إصلاح مُنشئ Gap الذي اجتاز ضوابطه الفعلية، ثم فحص تحضير جديد ومراجعة الدفعة قبل الفحص الحقيقي الواحد؛ لا إعادة للسبعة الناجحة.'),
('E11 / e11_takeover / win-naji CURRENT SAME149 ACTIVE_CURRENT155 SOURCE_FROZEN', 'E11 / e11_takeover / win-naji CURRENT SAME149 ACTIVE_CURRENT155 samebatchCURRENT_ROOT_READ_FIX source/native1UNRUN. Prior71aPG actualGREEN171/CLEAN5ca5d700 preservedSTATIC/sourceoldtest only. UID1759251f integratedreview foundONLY stalepre-native-market observation; original market_publish509/528 replacesRoot, Config.capture2452 rootISobservedRoot guardCORRECT. AddedONLYsameTask originalcapture_source_async(current.stamp)+ledgeroracle afteractualquiet/drain/funding/currentSnapshot BEFOREfinalACTIVE; no observers/epoch/root injection/guardchange. Delta1d2a3f83 WHOLEmoduleinverse71a EXACT; fullproofde34f1a8/test660bafe8 old7bodies/defaultscheduleEXACT/ordinary155cc9 preserved. Ruff/format/mypy1GREEN +combined7exactunchangedinputs. NEW RootRELEASE consume exactGap36a139614923a1aaf5844d531b080350e8ebcf96 ctorboolFalse+superforward/new2test with actualH2first1+new2PASS/review358aff/PGGREEN; includeONLYacceptedstatusdocumentliteralfile aeaaa6b1511eb4c37e649f56afb7631b4fcc8f95 (existingexecpinsalreadyours). Claimbeforedevelopmentcofactormerge, preserveallnewerRuntime/Store/FinancialSource/UID6/source/code+HF/AGENTstages. Nooldbranchwholefileoverwrite; no7S9/H2/2legacyreplay absentchangedinput. Then finalcoherentfreeze/currentPG/Root-UIDsamebatchclosure/ONEgenuineACTIVE native Rootonly. Actualprior7/42/48 boundedPASS andallREDs retained; ACTIVE/default500/ENTRY/wholegates/merge/deploy/5-6OPEN.'),
('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 genuineACTIVE/current155 SOURCE_FROZEN |','| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 ACTIVE samebatchCURRENTROOTFIX +GapcofactorCLAIM | GenuineONEcaseUNRUN; UIDreview175925only staleRoot observation fixedvia2originalreadlines, delta1d2a/fullproofde34/test660bafe8; productsold7bodies/defaultscheduleheld. 71PGGREEN171STATIC historical; exactRoot36a ctor/new2+acceptedstatusdoc dependency claim now beforemerge, ownRuntime/Store/UID6unchanged. Nextcoherentfreeze/PG/sourceclosure/ONEACTIVEnative, noold7/H2/2replay/default500/phasegrant. |'),
]
for prefix,replacement in changes:
    ids=[i for i,s in enumerate(lines) if s.startswith(prefix)]
    assert len(ids)==1,(prefix,ids)
    lines[ids[0]]=replacement
nl='\r\n' if b'\r\n' in b else '\n';p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md','tests/unit/service/test_native_paper_initial_state.py'],cwd=W,check=True)
subprocess.run(['git','commit','-m','test: consume original current PAPER configuration after market publication'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip())
