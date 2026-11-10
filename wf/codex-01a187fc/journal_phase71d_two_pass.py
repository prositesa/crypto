from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
SO = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1'
N = Path('\\\\?\\' + str(SO))
raw = (N / 'DIAG-P5-PHASE71D-ARM-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '24ca4be0c9fd2f04a727a244b5ba66823d18bb8c2654feddb54f768107744e01'
actual = json.loads(raw)
assert actual['outcomes'] == {'passed': 2} and actual['router']['removed'] is True
assert actual['head'] == '71d38b496e9c40eaf6ee121247aee7cf42b95872'
paper = json.loads((N / 'DIAG-PAPER-FRESH71D-ARM-A/START.json').read_bytes())
assert paper['head'] == actual['head'] and paper['page_source_pin_preflight']
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain=v1', '-uno').strip()
head = git('rev-parse', 'HEAD').strip()
P = R / 'docs/HANDOFF.md'
old = P.read_text(encoding='utf-8')
text = old
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
def line_replace(predicate, value):
    global text
    rows = [line for line in text.splitlines() if predicate(line)]
    assert len(rows) == 1, len(rows)
    text = text.replace(rows[0], value, 1)
line_replace(lambda x: x.startswith('ANSWER ') and 'TO ROOT/UID P5: Actual first83 on4c4200fc3' in x,
    f'ANSWER {stamp} TO ROOT/UID P5: 71d38b496 test-only genuine-session-phase fix actualBOTHaffected variants native2PASS/13.5s/CLEAN/complete+removed24ca4be0c9fd2f04a727a244b5ba66823d18bb8c2654feddb54f768107744e01. Newcounterassertinstrument+failedschedule executed; other81from4c82PASS1FAIL9a9c reused, notfresh83pass. Source review3674/defaultPG0/207paths/public2563+metadata2564/PAGE7 held, protectedsecret-name-refused1. Root original unchangedfinancialPAPER costOFF1 FIRSTonSAME71d nowINFLIGHT DIAG-PAPER-FRESH71D-ARM-A/run-paper-fresh71d-arm/fixed.3/845diagnostic; no observers/budget/61peer/mask/oracle changes. Quiet .3 no othercopy/native/role window untilterminal. Primary/fill/durable/default/performance/fullphase acceptance UNPROVEN. Normal sync85453INFLIGHT/no stdout; source shows acquire_lock tasklistpoll mayexceednominalwait, actualstageUNKNOWN; no lock/process intervention.')
line_replace(lambda x: x.startswith('| Phase 5 full closure |'),
    '| Phase 5 full closure | Root01a187fc runtime / UID claimed source / win-naji | OPEN. Freshannotations product4c: original71+other10 controls retained; 71d changed positive both native2PASS24ca/CLEAN/removed, old82PASS1FAIL9a9c preserved (no fresh83 claim). Source review3674/currentPG0. Original cost-OFF financial PAPER1 onSAME71d INFLIGHT, quiet.3; accepted order/durable result/recovery/default/additions/ownedHTTPcleanup/current full affected/finaltrain/review/verifiedmerge/deploy/acceptance OPEN. |')
line_replace(lambda x: x.startswith('- اختبار التداول الحالي '),
    '- نجحت حالتا الاختبار المتأثرتان بعد تصحيح تجهيز الجدول على الراوتر، مع حفظ نتائج الضوابط السابقة والإخفاق الأصلي. اختبار التداول الكامل بالمصدر المصحح جارٍ الآن؛ نجاح أمر محمي وحفظ نتيجته والاستعادة والتشغيل الافتراضي والقبول لم تثبت بعد.')
assert git('rev-parse', 'HEAD').strip() == head
assert P.read_text(encoding='utf-8') == old
P.write_text(text, encoding='utf-8', newline='\n')
git('add', '--', 'docs/HANDOFF.md')
assert git('rev-parse', 'HEAD').strip() == head
print(git('commit', '-m', 'docs: record two passing phase5 controls and actual paper run'))
print(git('push', 'origin', 'main'))
print('MAIN', git('rev-parse', 'HEAD').strip())
