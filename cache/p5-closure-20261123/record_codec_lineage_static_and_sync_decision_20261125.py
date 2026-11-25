from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
H='16306fc69b19a43222b1784994d81c602e12b785'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g=module('codec_static_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('codec_static_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==H and not g.git(R,'status','--porcelain')
area=A/'integrated-p5-current/PG-P5-CODEC-LINEAGE-16306f'
pg=json.loads((area/'result.json').read_text())
archive=json.loads((area/'archive.json').read_text())
assert pg['head']==H and pg['exit']==0 and json.loads((area/'cleanup.json').read_text())['removed']
stdout=(area/'stdout.txt').read_text()
assert 'PREGATE-LEG-A []' in stdout and 'leg B on the 10 affected paths:' in stdout
path=R/'.cache/p5-closure-20261123/review/p5-financial-8314.json'
raw=path.read_bytes()
review=json.loads(raw)
digest=hashlib.sha256(raw).hexdigest()
assert review['head']==H and review['status']=='CLOSED0_SOURCE_REVIEW_ONLY' and not review['findings'] and review['combined_source_review_complete']
assert digest=='23e041cde7380a8c22b65e8b3d67f33658e8fa795e65491b9c64eb4618935506'
decision='\n\n## SYNC-LOCK-AUTO-CONTINUE-20261125 (2026-11-25)\n\nقرار المستخدم: عندما يتوقف إجراء معتمد بسبب قفل مزامنة أخرى، يوضح كوديكس أن الإجراء ينتظر القفل، ثم يواصل المراقبة وإعادة المحاولة تلقائيًا مع متابعة الأعمال المستقلة بالتوازي، من دون إنهاء المهمة عند رفض القفل أو طلب تكرار الإذن. تبقى شروط اعتماد الإجراء الأصلية كما هي. يُستخدم الإجراء الرسمي نفسه، ولا يُكسر القفل أو تُتجاوز ضوابط الحذف.\n'
path=R/'docs/spec/readme-answers.md'
answers=path.read_text()
assert '## SYNC-LOCK-AUTO-CONTINUE-20261125' not in answers
path.write_text(answers+decision,newline='\n')
message=('Current actual16306fc6 has exact pure protection-codec c038 +financial reservation-lineage oracle236e. ONE actual frozen full static delta GREEN0/10B/Aempty/fence0, archive '+archive['sha256']+', owned frozen removed; SAME exact source review CLOSED0/23e041cd. Strict first/new-text parser and all real FULL/currentness/parent/stage/clock/money checks held; invalid total-row oracle replaced by committed history and whole-book money conservation, no product ledger change. ROOT RUN CLAIM fresh DIAG-P5-CODEC-16306f-NEW4/B/NB on original workloads/Fill2cd, x86 Root4/global6 measured capacity, native ONLY P5test3 with actual readonly load, receipt-before-monitor guard; no current runtime result/savings/phase credit. Prior22 native archive7420507b/physical checkpoint deadline/preGuard4.104759s and incomplete load preserved source-bound. SYNC-LOCK-AUTO-CONTINUE user decision recorded: one normal official sync will automatically retry ONLY actual lock refusals while independent phase checks continue; source-claim recorded before watcher start, no force/deletion override. All18/original42B/earlierA/B/fullLinux/native/hardening/mutations/finalreview/merge/release/deploy OPEN.')
replacements={
 '- **P5-VERIFIED-SOURCE-UNION-':'- **P5-VERIFIED-SOURCE-UNION-20261125:** Exact layered42f4/d209/b2/d62/22ef/16306f source equations preserved in canonical continuity; current codec/oracle scope and prior results below.\n',
 '- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Draft PR216 current16306f; actual static10B/Aempty and source C0 GREEN. New original-workload diagnostics next, broader/final acceptance and merge/deploy OPEN.\n',
 '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-':'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Prior bounded SYSTEM evidence retained only on its source. Actual NEW4 cleared STALE; committed reservation-lineage oracle adopted16306f/static/source C0 GREEN, current runtime result pending. No control pass/phase credit.\n',
 '- **Current P5 source:**':'- **Current P5 source:** '+message+'\n',
 '| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / NAJI | Current16306f static10B/Aempty/source C0 GREEN; changed original x86/test3+load and NEW4 claimed. All18 and broader/final acceptance OPEN; automatic normal sync lock continuation claimed. |\n',
 '| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Current16306f exact-text pure codec reuse, strict first parse and all real checks held. Actual static/source C0 GREEN; original Fill2cd x86/test3+load next. Prior22 preGuard4.104759s/native checkpoint deadline remains source-bound, no current pass. |\n',
 '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Core codec c038 adopted16306f; repeated same original SYSTEM text only, existing per-job cache, unchanged strict full parser. Actual static/source C0 GREEN, runtime/savings pending. All author leases returned. |\n',
 '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |':'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / NAJI | SourceReuse lineage236e adopted16306f; canonical WHOLEbook positive singleton and committed revoke/replacement history preserve money/old filled checks. Actual static/source C0 GREEN, changed NEW4 next. All author leases returned. |\n',
}
path=R/'docs/HANDOFF.md'
lines=path.read_text().splitlines(keepends=True)
for prefix,replacement in replacements.items():
    index,=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    lines[index]=replacement
assert not any(line.startswith('| P5-SYNC-AUTO-CONTINUE-20261125 |') for line in lines)
index,=[i for i,line in enumerate(lines) if line.startswith('| P5-FILL-PROTECTION-20261124 |')]
lines.insert(index+1,'| P5-SYNC-AUTO-CONTINUE-20261125 | Root Codex01a20925 / NAJI | User-authorized one normal sync, automatic actual LOCK_HELD retry with original official command/30s pause and saved attempts; no override/duplicate watcher. Claim committed before start; phase checks continue. |\n')
path.write_text(''.join(lines),newline='\n')
path=R/'docs/evidence/phase-5/report.md'
lines=path.read_text().splitlines(keepends=True)
index,=[i for i,line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')]
lines[index]='Current checkpoint (2026-11-24): '+message+'\n'
path.write_text(''.join(lines),newline='\n')
path=R/'docs/spec/mistakes-ledger.md'
path.write_text(path.read_text()+'\n\n### 2026-11-25 — Continue an authorized action after an actual synchronization lock refusal\n\nThe user required an operational response to LOCK_HELD: say what is waiting and keep trying automatically while independent work continues, rather than treating a lock refusal as the end of the authorized task. The bounded continuation helper invokes the same official normal sync, saves each original result, retries only its actual lock-only refusal, and finishes at success or a distinct failure requiring analysis. It never breaks the lock or changes deletion guards. This is a current-task continuation, not another permanent scheduler; original action prerequisites remain binding.\n',newline='\n')
helper=R/'.cache/p5-closure-20261123/continue_sync_after_busy_20261125.py'
(C/'.cache/p5-closure-20261123/continue_sync_after_busy_20261125.py').write_bytes(helper.read_bytes())
c.pipeline(R,'docs: bind codec lineage gates and automatic sync continuation',['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/readme-answers.md','docs/spec/mistakes-ledger.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=H)
head=g.git(R,'rev-parse','HEAD')
path=A/'current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=head,p5_guard_codec_reservation_static={'head':H,'exit':0,'B':10,'A':[],'archive_sha256':archive['sha256'],'frozen_removed':True},p5_guard_codec_reservation_review={'head':H,'sha256':digest,'status':'CLOSED0_SOURCE_REVIEW_ONLY'},p5_guard_codec_reservation_runs={'head':H,'state':'CLAIMED_NOT_STARTED','labels':['DIAG-P5-CODEC-16306f-'+suffix for suffix in ('NEW4','B','NB')]},p5_sync_auto_continue={'state':'CLAIMED_NOT_STARTED','progress_path':str(A/'sync-lock-auto-continue-20261125/progress.json'),'helper_sha256':hashlib.sha256(helper.read_bytes()).hexdigest()},updated_utc=datetime.now(timezone.utc).isoformat())
path.write_text(json.dumps(value,indent=2)+'\n')
(C/'.cache/p5-closure-20261123/record_codec_lineage_static_and_sync_decision_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'head':head,'source':H,'decision':'SYNC-LOCK-AUTO-CONTINUE-20261125','phase_acceptance':False}))
