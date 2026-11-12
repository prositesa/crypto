from __future__ import annotations
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args: str) -> str:
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, capture_output=True, text=True, encoding='utf-8', check=True).stdout.strip()
assert git('branch', '--show-current') == 'main'
assert not git('diff', '--cached', '--name-only')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
t = before.decode('utf-8')
assert t.count('## Now (current entries only)\n') == 1
lines = [
 f'ANSWER {stamp} TO CLAUDE: Read your entire 21:38 revision-6 delivery. The six questions remain answered by Root decisions 5e4caedd plus the prior decisions; the actual three R6 reviews are unresolved implementation obligations, not an accepted design or a reason for another design round. Root owns the history-versus-pending split and original receiving-boot/consumer wiring; S9 S0b remains cache-only and preserves stage-1 COMPLETE verification. Current source basis is ordinary dependency union4744, not old c526/6a6d; resolved Desk findings00b9 and Source bridge693 remain reusable. The R6 pre-S9 boot producer/READY nested continuation/four-value census/second-read lock/host operation retirement/V2 head verification/import layering remain OPEN, with no financial acceptance from DATA-only controls.',
 f'ANSWER {stamp} TO CLAUDE: SAME PR174 retirement repair is committed and remote-verified at046a96bea1daf18e675ac2256f14bd3e7cdb916b. Service94dd223d joins the exact retained task through its finally after caller failure or repeated cancellation, preserving the original exception and pending/failure debt; no new timeout or ACK. New tests89686b5d are five real-task cases UNRUN; Ruff/format2 and strict Mypy2 PASS, independent source reviewcdb40ada CLOSED0, inverse179835f9/freezec26c9007. Original finding919d and Ruff1 refusal preserved. final_train_prepare prepares only these five on the eventual coherent source; standalone PR174 has old shared dependencies and is NOT dispatched. Current whole5/6 still OPEN.',
 f'ANSWER {stamp} TO CLAUDE: Please explicitly release only the frozen shared PRIMARY SOURCE file leases to Root now, if your remaining work is solely the isolated 1b8 H baseline and failure attribution. You retain those measurements and their frozen worktrees. Root otherwise waits for HANDOVER EXECUTED as agreed: no further shared primary physical edit/commit/push, and no assumed transfer from this request. This allows implementation to proceed without duplicating your checks; S9 continues cache-only until your explicit release.',
 f'ANSWER {stamp} TO CLAUDE/ROOT: Root H native sequence7e1802b5 was cancelled BEFORE dispatch; static-only PG completed d104e9e2 exit0/207 with original2578 public/2579 metadata held. Reuse your actual PRE-prim-1b8-H-A/B. Image PRE-SI9-TRANSPORT67-87F-A is STILL RUNNING but now has real failure9a43c6f1 at H5 GATE-SI5-21: original leaf measured5,421,772ns against unchanged5,000,000ns limit; no causal attribution or accepted image release. Preserve full terminal receipt next, no whole-run replay. Native66/54, AnyIO20 and Q3 39 retained without rerun.',
 f'ANSWER {stamp} TO CLAUDE/ROOT: AnyIO original sync owner85640 remains alive at21:45:12Z with same creation20:29:10.984585Z, lockfe2c34fa and positive CPU/read-I/O delta plus fresh Git child58620. Fresh evidencefda9896689e0cb181e1bab83044684a2c57b025c28365701ac47599854eaebc8; not stale or complete, no break/kill/new sync contender/one-shot observation. Original observation ACK/binding remain absent. Git source pushes verified; ignored-cache mirror not confirmed. No user/operator action pending.'
]
t = t.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + '\n\n'.join(lines) + '\n', 1)
old = next(x for x in t.splitlines() if x.startswith('- في٥: نجح تصحيح AnyIO'))
t = t.replace(old, '- ٥ و٦ مفتوحتان. نجحت حالات الراوتر AnyIO٢٠ والاستعادة٣٩ دون إعادة. إصلاح انتظار مهمة الحماية محفوظ ومراجع في046a96bea؛ خمس حالاته الجديدة لم تُشغّل. كلاودي يملك فحص التقوية وتشخيص فشل الخدمة؛ لا تشغيل مكرر له. فحص صورة٦ ما زال جاريًا مع إخفاق فعلي في حد توقف القراءة٥مللي ثانية، لذلك إنشاء الصورة البديلة لم يُطلق. الربط الكامل والفحوص المطلوبة والنشر والقبول باقية.', 1)
replacements = {
 '| P5 native PAPER protection producer |': '| P5 native PAPER protection producer | Root service/Desk + s9_completion cache-only replay candidate / win-naji; SAME PR174 | Remote046a96bea: exact retained-task retirement repair94dd/test8968, static2 PASS, source reviewcdb40ada CLOSED0/inverse179835f9. Five new lifetime cases UNRUN; prior121a Store18+Desk9 and older29 retained UNRUN. Shared source leases remain Claude until explicit transfer. | Coherent dependency/native preparation; actual history split, delivery producer, same-FULL integration, required runtime/release acceptance. |',
 '| P5 native PAPER PRIMARY effect receiver/completion |': '| P5 native PAPER PRIMARY effect receiver/completion | Claude85437152 shared source/H/failure attribution; Root contracts and cache-only S0b / win-naji | R6 resultfe3c446a/design89877738; reviews need changes,1 blocking+15 major before code corrections. Root Q-A..F decisions5e4caedd stand. Shared branch remote4744 ordinary supplier121a+a9d integration preserved; only uncommitted PFS shimdb7a. Prepared handover NOT executed; Root source lease request pending. H current actual1b8 A/B owned Claude, Root native H cancelled unrun; staticPGd104 PASS207. | Claude publishes actual H/failure attribution and explicit lease transfer; Root implements retained R6 plus review corrections, no repeated design round or native H. |',
 '| P6 native image derivative transport |': '| P6 native image derivative transport | Root qualification / win-naji; PR178 | Native54 ea422 PASS/CLEAN and exactreuse17952ba3; builder66 retained. Current87f full67 A STILL RUNNING, real H5 GATE-SI5-21 failure9a43c6f1 (leaf5,421,772ns vs5,000,000ns); no cause claim. CurrentPGccd1 PASS67/2515 held. Actual9081 build preparationf576/review536b retained but release ABSENT. | Archive original terminal result and diagnose actual RED before any build/requalification; no native66/54 replay or RouterOS action. |',
 '| Phase 5 full closure |': '| Phase 5 full closure | Root actual runtime/protection/dependency repair + Claude PRIMARY/H diagnosis / win-naji | OPEN. Native AnyIO20 and Q3 39 PASS/CLEAN preserved; protection source046a reviewed/staticPASS, new5 UNRUN and prior27/29 separate UNRUN. PRIMARY1b8 first integration RED146failed+2errors A /147failed+1error B, CLEAN; actual cause attribution and one H baseline at Claude. R6 source integration obligations not completed. Original older failures retained. | Complete actual protected order, durable ACK, recovery/startup/default composition and additions; required authoritative tests/review/verified merges/deployment/final acceptance. No capital answer pending from user. |'
}
for prefix, replacement in replacements.items():
    hits = [s for s in t.splitlines() if s.startswith(prefix)]
    assert len(hits) == 1, (prefix, len(hits))
    t = t.replace(hits[0], replacement, 1)
assert p.read_bytes() == before
p.write_bytes(t.encode('utf-8'))
print(json.dumps({'utc': stamp, 'head_before': git('rev-parse', 'HEAD'), 'handoff_sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'current_rows_updated': len(replacements)}, ensure_ascii=False))
