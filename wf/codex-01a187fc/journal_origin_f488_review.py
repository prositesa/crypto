from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain', '-uno').strip()
assert git('rev-parse', 'HEAD').strip() == 'e72a59d68f9f7512ad48e1e055b5769869130bad'
N = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1/DIAG-PAPER-FRESH71D-ARM-A/clone-fresh-v1/nested-checked-copy-v1/origin-remedy-v1'
X = Path('\\\\?\\' + str(N))
raw = (X / 'SAME_FINDING_ORIGIN_SOURCE_REVIEW.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '104a3a3747e38dd319d3cf22be4f1fb7d866941a5869ac6a78862fe63c6da592'
review = json.loads(raw)
assert review['status'] == 'CLOSED0_SOURCE_ONLY' and not review['open_findings']
assert review['head'] == 'f4883ec74d486bd263b0baf794dcdc3cd1556787'
pg = X / 'current-pregate/RESULT.json'
pgstate = 'INFLIGHT exec25856/workrun-p5-originf488-pg'
if pg.exists():
    result = json.loads(pg.read_bytes())
    pgstate = f"TERMINAL exit{result['exit']}/affected{len(result['actual_affected_paths'])}/sourceheld{result['included_RAW_and_all_metadata_before_after_exact']}"
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
p = R / 'docs/HANDOFF.md'
before = p.read_text(encoding='utf-8')
text = before
prefixes = ('ANSWER 2026-11-11 00:34 UTC ROOT NESTED ORIGIN FINDING AND AMENDMENT:', 'ANSWER 2026-11-11 00:34 UTC ROOT P6 ELAPSED WAIT QUALIFICATION:')
for prefix in prefixes:
    lines = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(lines) == 1
    text = text.replace(lines[0] + '\n\n', '', 1)
entry = f'ANSWER {stamp} ROOT CURRENT P5 ORIGIN REPAIR: Source f4883ec74d486bd263b0baf794dcdc3cd1556787/treec7c36568, packetdce1a394 and SAME independent review104a3a37 CLOSED0_SOURCE_ONLY: prior942 NESTED-COPY-ORIGIN-1 closed in source by fixed lexical entry and actual CandleStore closure/default witnesses. Original3bd generic body/oldtwo copiers/old126/parentfour-cellABI/PAGEwhole803 held; new62=57quality+5actualcontract RUNTIME_UNRUN. Original942/8dOPEN1 preserved as superseded evidence, not current review status. Canonical currentPG {pgstate}; Root owns actual full affected and native qualification before original financial case. SAME source owner now prepares exact PR171 runner-prerequisite integration scope only; no merge/source edit authorized yet, criss-cross history requires full delta identity. P6 current3a8 fullaffected1914PASS3864/native20PASSf2be/sourceIRf198 held; one actual two-file operation exec80999/PID288012 remains INFLIGHT, no copy/success claimed, .3 exclusive until terminal and mandatory post-original-IDjoin. Read-only postjoin wrapper prepared/compiled, not executed. AnyIO4.16 maintenance human answer still pending; no download/install/adoption. Both phases OPEN.'
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + entry + '\n\n', 1)
replacements = {
    '| P5 current PAPER consumer integration |': f'| P5 current PAPER consumer integration | Root qualification / p5_nested_resume integration preparation / win-naji | Currentf488/packetdce1/SAME104a CLOSED0_SOURCE; old942 finding closed in source and original evidence retained. CurrentPG {pgstate}; new62runtimeUNRUN. Original3bd126PASS/financial1F1E6432 retained; actual affected/native/performance/readiness/finalacceptance OPEN. PR171 runner integration only preparing exact scope, no blind criss-cross merge. |',
    '| Phase 5 full closure |': '| Phase 5 full closure | Root HTTP/runtime / p5_nested_resume source / win-naji | OPEN. Currentf488 nested-copy source review closed104a; currentPG underway/new62runtimeUNRUN. Prior3bd126PASS and financial6432 still1F1E before readiness. HTTPe872 new2 actual1PASS1FAIL899dcc proves AnyIO4.15.1 winner-cancel leak; exact4.16 proposal19a3 pending human package maintenance approval, not adopted. Durable result/recovery/default/additions/currentaffected/finaltrain/review/merge/deploy/acceptance remain OPEN. |',
}
for prefix, replacement in replacements.items():
    lines = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(lines) == 1
    text = text.replace(lines[0], replacement, 1)
old_summary = [line for line in text.splitlines() if line.startswith('- نجحت ضوابط إصلاح٥ الـ١٢٦')]
assert len(old_summary) == 1
new_summary = '- نجحت ضوابط الإصلاح السابق لمرحلة٥ بـ١٢٦ حالة على الراوتر، لكن التداول الكامل ما زال يفشل قبل الجاهزية. إصلاح النسخ الجديد اجتاز مراجعة المصدر، وفحصه الساكن جارٍ ثم اختبارات التشغيل؛ تحديث AnyIO المحدد ينتظر موافقة صيانة الحزم. وفي٦ نجحت اختبارات تنظيف العمليات العشرة على Linux وعلى الراوتر، وإصلاح انتظار المزامنة نجح في١٩١٤ اختبارًا على Linux و٢٠ على الراوتر. محاولة نقل ملفّي التجهيز الحالية ما زالت تعمل ولم تُقبل نتيجتها بعد؛ التشغيل الكامل والنشر والقبول باقيان.'
text = text.replace(old_summary[0], new_summary, 1)
assert p.read_text(encoding='utf-8') == before
p.write_text(text, encoding='utf-8')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: record phase5 origin review closure and current qualification')
git('push', 'origin', 'main')
print(json.dumps({'head': git('rev-parse', 'HEAD').strip(), 'review': review['status'], 'pregate': pgstate, 'phase5': 'OPEN', 'phase6': 'OPEN'}))
