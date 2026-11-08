from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-paper-issuer'
Q=Path(__file__).parent
A=Q/'active-current155-v1'
A.mkdir(exist_ok=True)
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()=='eec81418a0621ea3fc75d1d13919d1959af68521'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
before={'head':'eec81418a0621ea3fc75d1d13919d1959af68521','dependency':'1f21d4c807f6fdd2e19abe251db4ad1a7bd2e7d0','proposal_sha256':'04acfa5aacdeda5a057366f72b89628f5370faa3468d782dee645fa6af5661ee','Rootrelease':'ordinarydevelopment155merge +ownS9testgenuinefreshGR1/S9/ACTIVE/FULL/currentnativewiring; preserve162/fa9/48qualifications; noRuntime/Store/UID6/financialcodeedit/no500authority','ownership':'E11/e11_takeover/win-naji SAME149 Git/HF+existingS9whole test, coordinatedRoot; canonicalcacheonly/no newlane','files':{}}
for f in ['src/trader/sys/service/paper_runtime.py','src/trader/sys/service/paper_financial_source.py','src/trader/store/repos/paper.py','src/trader/risk/native_paper.py','src/trader/risk/paper_prepared.py','src/trader_domain/paper_financial.py','src/trader_domain/paper_ports.py','src/trader/sys/service/paper_funding.py','tests/unit/service/test_native_paper_initial_state.py']:
    before['files'][f]=hashlib.sha256((W/f).read_bytes()).hexdigest()
(A/'BEFORE_SOURCE_CLAIM.json').write_text(json.dumps(before,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md'
b=p.read_bytes(); lines=b.decode('utf-8').splitlines()
changes=[
('- E11: نجح الاختباران المتبقيان فعليًا على الراوتر،', '- E11: ضوابط S9 الأولية السبعة ناجحة فعليًا؛ بدأ الآن ربط ACTIVE مع ساعة PAPER الحالية على نفس الفرع149. الخطوة المملوكة: دمج إصلاحات155 المراجعة ثم اختبار حقيقي GR1→S9→تفعيل FULL→مصدر السوق، بلا تعديل صلاحيات أو مهل أو ملفات ENTRY عند UID. القبول الكامل للمرحلتين ما زال مفتوحًا.'),
('E11 / e11_takeover / win-naji CURRENT SAME149 BOUNDED_INITIAL_S9 ACTUAL7DISTINCT:', 'E11 / e11_takeover / win-naji CURRENT SAME149 ACTIVE_CURRENT155 CLAIM BEFOREMERGE/CODE. Root RELEASE ordinarydevelopment exact1551f21d4c807f6fdd2e19abe251db4ad1a7bd2e7d0 into current149eec; own existingwhole test_native_paper_initial_state.py smallestgenuinefreshGR1->S9->originalactivate_initial_async FULL->currentwiring.paper_runtime control. Savedproposal04acfa5a/before-sourcehashes active-current155-v1. Preserveall149S9/policy/schema/portguards +162/fa9 and48native qualification inputs; incoming5prod classguard/privateoriginalconsumer delta+clocktest+HF/AGENTS only. NoRuntime/Store/Engine/FinancialSource/UIDsixENTRY source edits; originalnative fees/risk/guards/timeouts/clock/currentness allheld, nofakeACTIVE/flags/newcapital. Saveallconflictstages/unionbothHFAGENTS, exactsourceinputclosure/statics/currentPG/ONE Rootreview beforeRootnative. No104legacyreplay; fixture/currentClock changedinputs explicitaffected. Existing7distinctS9boundedPASS/raw/results retainedinclsetupcauseUNKNOWN/noflake; Root15542distinct notfresh42/wholeacceptance. Initial/fullACTIVE/default500/ENTRY/generalS9/fullgates/merge/deploy/phasesOPEN untilactualqualification.'),
('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 initialS9 BOUNDED7DISTINCT ACTUALPASS |','| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 ACTIVE/current155 CLAIM BEFOREMERGE | ExactRoot1551f21 ordinarydevelopmentdep +ownS9whole testgenuineGR1->S9->ACTIVE FULL->nativeclockmarket control. Source/hash/proposal04ac saved; preserve162/fa9/48+149allS9/math/guards. NoRuntime/Store/UID6/financialproductedits/native. Existing7initialS9PASS/42clockbounded reusedonlyqualifiedinputs; no104replay/default500/fullphasegrant. Next merge/stages/inputclosure/statics/PG/coherentRootreview thennative. |'),
]
for prefix,replacement in changes:
    idx=[i for i,s in enumerate(lines) if s.startswith(prefix)]
    assert len(idx)==1,(prefix,idx)
    lines[idx[0]]=replacement
nl='\r\n' if b'\r\n' in b else '\n'
p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','docs: claim current PAPER clock and genuine ACTIVE composition'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip())
