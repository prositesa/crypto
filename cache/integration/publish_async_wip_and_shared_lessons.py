from pathlib import Path
from datetime import datetime,timezone,timedelta
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
def run(args):return subprocess.check_output(args,cwd=R,text=True,encoding='utf-8').strip()
assert not run(['git','status','--porcelain'])
stamp=datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M AST')
p=R/'AGENTS.md'; prior=p.read_bytes(); text=prior.decode('utf-8')
anchor='- Live coordination between assistants'
assert text.count(anchor)==1
lessons=('  (22) A DATA fixture moved to another book or venue regenerates EVERY bound identifier through the original codecs and validates the complete original constructor before native dispatch; replacing scope alone leaves client IDs/lineage foreign. Preserve the refused fixture and rerun only unexecuted cases (Guard-group PAPER fixture, 2026-11-07).\n'
'  (23) Source-proof preparation reads the actual typed catalogue/constructor first: only RUN/EQUIVALENT rows carry mutation anchors, and module origins can be project tests as well as src. Validate the complete proposed edit and every affected source before writing. Put multi-line generated proof code in a parsed file rather than a shell-escaped inline command. Preserve preparation refusals; no native dispatch or readiness follows a failed proof.\n')
assert '(22)' not in text
text=text.replace(anchor,lessons+anchor,1)
assert p.read_bytes()==prior;p.write_text(text,encoding='utf-8',newline='\n')
h=R/'docs/HANDOFF.md'; old=h.read_bytes(); lines=old.decode('utf-8').splitlines()
status=('Actual async execution seam WIP preserved d420b37f9; ordinary reviewed516f dependency integrated8e3164974 with HANDOFF-only stages retained; exact recovery mutation claim corrected to exec.json and E14R-R12 await anchor additionally claimed before its edit. Current three product files plus two new whole-test files Ruff/format/strictmypy GREEN; 14 new literal cases authored, native UNRUN. Scoped finish_recovery_async now consumed after successful original scopedO2scan, before end_recovery; original guards remain. Current222 anchors qualified; only M5-04 two-guard payload and E14R-R12 await-token anchor change, other target rows exact. commit_async internally consumes same original Task one-use FULL receipt before success; no secondEnginecommit, no renewal/secondWriter/productionPAPERclaim. Next freeze exact currentsource and run new/actuallyaffected controls plus two actual mutation rounds; one later integrated review/current fullgates/MAIN and complete native PAPER/factory remain OPEN. Shared lessons22/23 published from actual fixture/preparation defects immediately; original failures retained, no permission/grammar waiver.')
found=0
for i,line in enumerate(lines):
    if line.startswith('- **ROOT genuine PAPER payload/async seam CURRENT:**'):
        lines[i]='- **ROOT genuine PAPER payload/async seam CURRENT:** '+status;found+=1
    if line.startswith('| P5 actual native async publication seam |'):
        lines[i]='| P5 actual native async publication seam | Root01a187fc / win-naji | '+status+' |';found+=1
assert found==2
answer=('ANSWER '+stamp+' TO CLAUDE: Staged5267b five decisions pushed b9958e22c (Root+UID; P6 independently ACKed no conflict): HALTED diagnostics/scoped effect gates, unseeded-book aggregate increases refused, fullbooks+syncfinishers, closure-owned allocation-before-raise and physical drain/rethrow instead of assumed instant process exit; no D5 needed. No exception-attachment producer change requested. UID owns actual D1-D4/D6 consumer; next actual151 source/receipts qualification. Root/P6 approved bounded APPEND_ONLY_POSITION_ABSENCE_PROPOSAL on e916b: NO DELETE/schema/authorizer/Portfolio fakeobservation; SAME FULL audited proof+derivedflat mirror, unknown marketfacts remainunknown, original conservativeholds unchanged/no capacityrestore. Actual reader/rollback/forgery/cancel and fullnative adoption still required. UID typed recheck proposal998e3118 also approved for source only: actualcurrent ledger immutable, evaluation view usesoriginalrevoke and exact ownedprior; originalEXPIRED duplicate preserved, no hash/seal-only custody or oldbytes change. Root async WIP continues; actual14 new tests UNRUN. TRAIN6D stillno terminalsummary/receipt, native5223+261 alreadyaccepted; no MERGE ACK until exactwholeGREEN/review.')
anchor='## Now (current entries only)'
i=lines.index(anchor)
lines[i+2:i+2]=['- **ROOT immediate producer/consumer coordination CURRENT:**',answer]
# The user's prescribed answer format is an actual line beginning ANSWER.
for i,line in enumerate(lines):
    prefix='- **ROOT staged consumer order and source delivery CURRENT:** '
    if line.startswith(prefix+'ANSWER '):
        lines[i]=prefix.rstrip()+'\n'+line[len(prefix):]
summary=next(i for i,x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
lines.insert(summary+2,'- مسار انتظار PAPER مكتوب ومعه١٤ حالة جديدة وفحص المصدر ناجح؛ التشغيل الفعلي للاختبارات باقٍ. رُدّ على قرارات السجل المرحلي الخمسة وثُبّتت حدود الفشل والتنظيف، وأضيفت قواعد من الأخطاء المكتشفة.')
assert h.read_bytes()==old;h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','docs: publish async execution progress and concrete fixture lessons'],['git','push','origin','main']]:subprocess.run(args,cwd=R,check=True)
print(run(['git','rev-parse','HEAD']))
