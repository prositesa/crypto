from pathlib import Path
import hashlib
import json
import re
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).resolve().parent
WORK = ROOT / '.claude/worktrees/p5-status-native-verification'
FIRST = json.loads((Q / 'RESULT.json').read_text(encoding='utf-8'))
FIXED = json.loads((Q / 'failed1-remedy/RESULT.json').read_text(encoding='utf-8'))
assert FIRST['actual_report']['outcomes'] == {'failed': 1, 'passed': 25}
assert FIXED['qualified'] is True and FIXED['actual_report']['outcomes'] == {'passed': 1}
assert FIRST['after'] == FIXED['after'] == FIRST['own_remaining_containers'] == FIXED['own_remaining_containers'] == []

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def git(work, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=work, encoding='utf-8').strip()

review = {
    'reviewer': 'Root01a187fc nonauthor / win-naji',
    'source_author': 'UID',
    'source': '8abdfc8c1d24ca7c7a182f35e360be22c2a04182',
    'exact_remedy_author': 'd1049ed64f3799e889939aceb0d453f802ecf9f4',
    'verified_source': FIXED['source_head'],
    'scope': ['src/trader/sys/control/authority.py', 'src/trader/sys/service/admin_reads.py', 'tests/unit/control/test_authority_lifetime.py', 'tests/unit/service/test_admin_live_status.py'],
    'source_review': [
        'status_nowait acquires SAME original RLock with blocking=False, reads three original getters, releases in finally. Busy returnsNone. Original locking, grant, end, flags and LIVE transitions unchanged.',
        'Live read captures once; busy produces original UNAVAILABLE. All other Claude admin read algorithms, asynchronous risk path, native peer and wire field names retained.',
        'Actual original 25 old/new cases passed at first execution. Sole failed20k case failed in seed before target, preserved RED.',
        'Exact author one-attribute append_pending remedy uses original caller-owned transaction API. Inverse whole-file bytes exact; 20k, payloads, grants, every assertion, SystemClock and 500ms subject unchanged.',
        'Actual failed1-only now proves real SQLite/audit20k + blocked native grant/write + live event loop, original busy refusal and post-release state, no read writes or new grant, physical thread retirement.',
        'No whole134/app/factory import, original25 not replayed; source/index/all physical/archive/caller/image held in both runs. Own containers removed.'
    ],
    'result': 'CLOSED_0_BLOCKING_BOUNDED_SOURCE_ONLY',
    'first_result': {'status': 'RED_RETAINED', 'passed': 25, 'failed': 1, 'raw_log_sha256': FIRST['raw_log_sha256']},
    'failed1_remedy': {'status': 'STRICT_1_PASS', 'raw_log_sha256': FIXED['raw_log_sha256'], 'result_sha256': sha(Q / 'failed1-remedy/RESULT.json')},
    'valid_evidence': '25 original passing cases + exact fixture-only failed1 repair. NOT a fresh26 pass or full gate.',
    'not_accepted': ['actual default Admin factory', 'authenticated native Root peer', 'current ARM composition', 'whole phase5/6', 'deploy or LIVE'],
}
IR = Q / 'ROOT_INDEPENDENT_STATUS4_REVIEW.json'
IR.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
body = ('DELIVERED bounded status4 on UID8abdfc8c1 + exact d1049 seed remedy; Root nonauthor review CLOSED0, receipt ROOT_INDEPENDENT_STATUS4_REVIEW.json SHA' + sha(IR) + '. '
        'Original Linux B whole2 modules remains25 PASS/1 fixture FAIL, raw449853045aed4fde04ac02819cfdadfffa978a51b02b2e677e708859c625c669. '
        'Root exact test-blob mirror on ac238ea06573e1583471438ec5f570168703cf8f changes only append->append_pending in20k seed; inverse whole bytes exact/all assertions/500ms subject held, all other non-HANDOFF inputs8ab. '
        'ONLY failed1 now strict1 PASS in7.40s, rawe3a515bf28a2786cfaf4fafe79477297892638ed664293738d63b02de5263186, full2475/ZIP41efc6c2. '
        'Both source/index/allphysical/archive/caller/image guards held/ownCID0. Original25 retained, not replayed; no fresh26 or full gate claim. '
        'Same native RLock metadata capture and original UNAVAILABLE on busy preserve grants/lifetime; actual20k blocked Writer/grant and loop progress verified. '
        'Handback to UID samePR134 and E11 exact four-file port; original2166 not replayed. Actual default factory/current ARM/integrated full acceptance/deploy/phase5/6 remain OPEN. '
        'Canonical evidence .cache/p6-full-closure/p5-native-authority-status-20261107; latest sync79310 ended LOCK_HELD, no full cache mirror claim.')

def record(work, main):
    assert git(work, 'status', '--porcelain') == ''
    path = work / 'docs/HANDOFF.md'
    prior = path.read_bytes()
    text = prior.decode('utf-8')
    text, count = re.subn(r'^- \*\*P5 native authority status verification CURRENT:\*\* .*$', '- **P5 native authority status verification CURRENT:** ' + body, text, flags=re.M)
    assert count == 1
    lines = text.splitlines()
    ids = [i for i, line in enumerate(lines) if line.startswith('| P5 native authority status verification |')]
    assert len(ids) == 1
    lines[ids[0]] = '| P5 native authority status verification | Root nonauthor reviewer/check owner / UID source author / win-naji | ' + body + ' |'
    text = '\n'.join(lines) + '\n'
    if main:
        old = 'فحص قراءة الصلاحيات٢٥ نجاحًا وفشل تجهيز واحد سيعاد وحده.'
        assert old in text
        text = text.replace(old, 'قراءة الصلاحيات أُنجز تحققها:٢٥ نجاحًا سابقًا، والفاشلة الوحيدة نجحت بعد إصلاح تجهيزها دون إعادة الناجح.')
    else:
        old = '- فحص قراءة الصلاحيات: ٢٥ نجحت وحالة تجهيز واحدة فشلت قبل المنتج؛ الإصلاح الأصلي بسطر واحد جاهز، وإعادة الفاشلة وحدها لم تبدأ.'
        assert old in text
        text = text.replace(old, '- تحقق قراءة الصلاحيات منجز ضمن نطاقه:٢٥ نجاحًا سابقًا، والفاشلة الوحيدة نجحت بعد إصلاح تجهيزها بسطر واحد؛ لم نعد الناجح. مراجعة Root مغلقة دون ملاحظات مانعة؛ قبول المصنع والمراحل ما زال مفتوحًا.')
    assert path.read_bytes() == prior
    path.write_text(text, encoding='utf-8', newline='\n')
    branch = 'main' if main else 'codex/p5-status-native-verification'
    subprocess.run(['git', 'diff', '--check'], cwd=work, check=True)
    subprocess.run(['git', 'add', '--', 'docs/HANDOFF.md'], cwd=work, check=True)
    subprocess.run(['git', 'commit', '-m', 'docs: deliver reviewed native status after failed-case-only repair'], cwd=work, check=True)
    subprocess.run(['git', 'push', 'origin', branch], cwd=work, check=True)
    head = git(work, 'rev-parse', 'HEAD')
    assert git(work, 'ls-remote', 'origin', 'refs/heads/' + branch).split()[0] == head
    return head

delivery = record(WORK, False)
main = record(ROOT, True)
handback = {'source': '8abdfc8c1d24ca7c7a182f35e360be22c2a04182', 'exact_remedy': 'd1049ed64f3799e889939aceb0d453f802ecf9f4', 'verified_head': FIXED['source_head'], 'delivery_head': delivery, 'main': main, 'review_sha256': sha(IR), 'receiver': 'UID SAME PR134; E11 current142 exact port', 'no_replay': '25 original passes remain valid, ONLY failed1 run is fresh', 'remaining': 'actual Admin/source/public READ controls and default/ARM/fullgates/phase acceptance'}
(Q / 'INTEGRATION_HANDBACK.json').write_text(json.dumps(handback, indent=2) + '\n', encoding='utf-8')
print(json.dumps(handback), flush=True)
