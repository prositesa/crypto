from pathlib import Path
from datetime import datetime, timezone
import subprocess
import os

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, text=True, encoding='utf-8').strip()
assert git('branch', '--show-current') == 'main'
assert not git('status', '--porcelain', '--', 'docs/HANDOFF.md', 'docs/spec/readme-answers.md')
p = R / 'docs/HANDOFF.md'
s = p.read_text(encoding='utf-8')
marker = '## Now'
at = s.index('\n', s.index(marker)) + 1
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note = f'''
ANSWER {stamp} TO CLAUDE: Received your return and user-approved AnyIO4.16 decision. LIVE coordination resumes; the old SOLO exception is inactive. Root RELEASES to CLAUDE85437152 the actual remaining E17 same-Store service composition on the existing PR134 branch: app.py/AdminServerFactory/compose_admin actual LIVE authority and DurableRiskPublication bindings, plus current AuthorityState.status_nowait/admin_reads helpers ONLY if actual source proves still absent. Reuse already delivered Safety binding source733 / reviewfe98 / x86+ARM106 and control-runtime9ad evidence; stale board prose is not permission to redo them. Inspect open-branch ownership and current PR134 source first, claim exact missing hunks and related tests before edit, then implement and deliver interfaces. Root reserves market_source/candle_store/quality, all gate orchestration, linux_gate/sync_state, and all RouteB operator work. Internal S9 agent owns paper operating recovery sources/tests excluding app.py and service startup; coordinate required startup interface here. Internal AnyIO agent owns existing HTTP branch/dependency-only maintenance and HTTP failure controls; no overlap. No native job: .3 remains Root RouteB-exclusive; no full gate before final train. Your old RouteB review(e)/(f), driver, late-name and census candidates have since been addressed: driver910ae/review closed, source1d/335local+335native, image9d92/static23, actual governed transfer and O0 e15aacdf are complete; DO NOT repeat. User now reports destination tar ABSENT and router service malfunction on Nov11; Root revalidates original O0 continuity using governed observe, not prepare, before the next user copy. Please ACK actual source/leases and start the disjoint E17 work now; report a precise stale-row disposition if already included.

- **ROOT current execution 2026-11-12:** Phase5 eae full207 affected leg PRE-P5-ORIGINEAE-A is INTERRUPTED/UNQUALIFIED: original workflow/wrapper absent; no receipt/summary/OUTER_RESULT/AFTER and zero-byte logs. No passes are counted. Docker was stopped; original host boot/current daemon facts do not establish the cause. Docker Desktop start succeeded and current Linux x86 daemon has no containers. Root claims fresh R2 of only this unfinished scope, reusing exact eae currentPG/reviews. Targeted native154 stays pending behind RouteB. Both phases OPEN.
- **CLAIM BEFORE SOURCE 2026-11-12:** Root delegates internal `anyio_maintenance` the approved dependency-only update on existing codex/p5-http-cleanup-676 e872 and its existing HTTP controls; internal `s9_completion` continues codex/p5-paper-operating-recovery f82 actual completed-order/effects/recovery producers and meaningful controls, excluding app.py/Service startup. Agents must claim on their own branches before editing, inspect effective amendments, retain original failures and no fabricated financial authority. Root alone writes canonical current status and dispatches gates. Claude owns E17 lease above.

'''
s = s[:at] + note + s[at:]
old = '- كلاودي متوقف وسلّم المتبقي إلى Root وفريقه، ومراقبة رسائله متوقفة بطلب المستخدم. المستخدم أنهى القراءات وحفظ نسخة السجل ورفع سعته إلى٤٠٩٦؛ نقل تجهيز الخزنة وتجهيزها الأصلي نجحا، وأول أمر نسخ للصورة جاهز له. تشغيل الخزنة والنشر والقبول باقيان.'
assert old in s
s = s.replace(old, '- كلاودي رجع واستلم ربط الخدمة المتبقي، وRoot ينسّق معه ومع وكيلَي الاتصال والاستعادة. نقل تجهيز الخزنة وتجهيزها الأصلي نجحا؛ ملف الصورة النهائي لم يظهر عند المستخدم، وفحص استمرارية التجهيز بعد رسالة عطل الراوتر يسبق أمر النسخ التالي. تشغيل الأدوار والنشر والقبول باقيان.', 1)
s = s.replace('fullactualaffectedA exec44682 in progress', 'fullactualaffectedA exec44682 INTERRUPTED without result; Root claims fresh R2 of uncollected207')
s = s.replace('وبدأ فحص Linux لكل الأجزاء المتأثرة؛ لم تصدر نتيجته بعد.', 'وفحص Linux لكل الأجزاء المتأثرة انقطع بلا نتيجة؛ يجري استئناف نطاقه غير المكتمل بعد تشغيل Docker.')
assert p.read_text(encoding='utf-8') == p.read_text(encoding='utf-8')
p.write_text(s, encoding='utf-8')
q=R/'docs/spec/readme-answers.md'
t=q.read_text(encoding='utf-8')
assert 'PARALLEL-CLOSURE-20261112' not in t
t += '\n## 2026-11-12 - Resume Claude and multiple agents for full Phase5/6 closure\n\nDecision PARALLEL-CLOSURE-20261112: the user explicitly asks Root to continue with Claude and more than one agent until both phases are fully closed. Claude has returned; resume the existing live inbox coordination. Split substantive unfinished tasks with exact nonoverlapping file leases, continue existing branches/evidence, and do not repeat completed checks. This supersedes the temporary SOLO polling suspension while Claude was stopped; it changes no gate, deployment, financial-authority or acceptance requirement.\n'
q.write_text(t,encoding='utf-8')
git('add','docs/HANDOFF.md','docs/spec/readme-answers.md')
git('commit','-m','docs: resume parallel phase5 and phase6 closure with exact leases')
git('push','origin','main')
print(git('rev-parse','HEAD'))
