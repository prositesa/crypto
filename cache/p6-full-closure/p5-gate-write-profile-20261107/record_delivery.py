from pathlib import Path
import hashlib
import json
import re
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).resolve().parent
WORK = ROOT / '.claude/worktrees/p5-native-gate-write-profile'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

first = json.loads((Q / 'RESULT.json').read_text(encoding='utf-8'))
fixed = json.loads((Q / 'failed2-remedy/RESULT.json').read_text(encoding='utf-8'))
review = Q / 'INDEPENDENT_SOURCE_REVIEW_UID.json'
delta_review = Q / 'failed2-remedy/INDEPENDENT_DELTA_AND_SCOPE_REVIEW_UID_CLOSED.json'
assert first['actual_report']['outcomes'] == {'failed': 2, 'passed': 16}
assert fixed['qualified'] is True and fixed['actual_report']['outcomes'] == {'passed': 2}
assert sha(review) == '03018b8824c80ec29f98d5a58eee471edf2ee5f0310d5f9b7e62ceb06e4eeda3'
assert sha(delta_review) == '9a09d09520a266e1e2f537437414b5f30b7cd94cc570646e0bc992a9849e9bfc'
assert first['after'] == fixed['after'] == first['own_remaining_containers'] == fixed['own_remaining_containers'] == []
body = ('DELIVERED bounded closed native write-profile DATA source374ffc544 +fixture remedyf8904f28cda50c29b2f9fbb230594ba1caeb8f27. '
        'Shared actual metadata owner/Settings/Clock/worker, actual registered write connect timeout and original caller cutoff; old whole module AST exact outside newclass+oneimport, policy/read purposes/client/software/IMAGE exact. '
        'FIRST new18 remains historical RED16PASS2 fixtureFAIL, rawb0fac2fa3706c2a6622a27b2b75a03f5c8d6579e6f32535d3135658328434c49. '
        'Exact frozen Settings clone remedy changes only import+two fixture calls; all product/assertions exact. ONLY failed2 literal[settings] now strict2PASS in7.35s, rawa5cf0f4a0beb525773e98c683bf8d355310341f29eb8b181b88e9bb8a8fd778e, full2476/ZIPf67da4fd/allguardsheld/ownCID0. '
        'Original16 preserved/no replay, NOT fresh18. UID whole2 source review03018b88 and fixture+actualscope review9a09d095 CLOSED0. '
        'Original caller unpinned-selector P2 preserved honestly; actual retained argv/log/result prove exact2, supplemental98ae5520, no earlier fence invented. Unused successor pins immutable exacttuple/file beforelaunch/preflight/afterguard; common367ed/innerlinux_gate exact. '
        'Source lease RELEASED TO UID for ordinary SAMEPR134 integration after its current Safety commit; no newPR or passed18 replay. Actual software PassedPhaseSource, default lanes/factory/PAPER/current ARM/fullgates/phase acceptance remain OPEN. '
        'Canonical evidence p5-gate-write-profile-20261107/INTEGRATION_HANDBACK.json; cache sync remains unconfirmed LOCK_HELD.')

def git(work, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=work, encoding='utf-8').strip()

def record(work, main):
    assert git(work, 'status', '--porcelain') == ''
    path = work / 'docs/HANDOFF.md'
    prior = path.read_bytes()
    text = prior.decode('utf-8')
    text, n = re.subn(r'^- \*\*P5 closed native gate-write profile CURRENT:\*\* .*$', '- **P5 closed native gate-write profile CURRENT:** ' + body, text, flags=re.M)
    assert n == 1
    lines = text.splitlines()
    rows = [i for i, line in enumerate(lines) if line.startswith('| P5 closed native gate-write profile |')]
    assert len(rows) == 1
    lines[rows[0]] = '| P5 closed native gate-write profile | Root source / UID independent review / win-naji | ' + body + ' |'
    text = '\n'.join(lines) + '\n'
    if main:
        old = 'مصدر اتصال الكتابة نجح١٦ وفشل تجهيزان فقط وهما تحت الإصلاح والتحقق.'
        assert old in text
        text = text.replace(old, 'مصدر معلومات اتصال الكتابة سُلّم بعد١٦ نجاحًا سابقًا وإعادة التجهيزين الفاشلين وحدهما بنجاح، ومراجعته مغلقة.')
    else:
        old = 'مصدر معلومات اتصال الكتابة:١٦ حالة نجحت وحالتا تجهيز فشلتا قبل المنتج؛ أصلحنا إعداد النسخة المختلفة من Settings دون إنشاء المجلد مرة ثانية. الفاشلتان فقط ستعادان، والمصدر الإنتاجي لم يتغير.'
        assert old in text
        text = text.replace(old, 'مصدر معلومات اتصال الكتابة سُلّم للربط:١٦ نجاحًا سابقًا والفاشلتان وحدهما نجحتا بعد إصلاح التجهيز؛ المصدر الإنتاجي ثابت، ومراجعة المصدر ونطاق التنفيذ مغلقتان. المصنع والمراحل ما زالت مفتوحة.')
    assert path.read_bytes() == prior
    path.write_text(text, encoding='utf-8', newline='\n')
    branch = 'main' if main else 'codex/p5-native-gate-write-profile'
    for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: deliver reviewed write profile after failed-cases-only qualification'], ['git', 'push', 'origin', branch]]:
        subprocess.run(args, cwd=work, check=True)
    head = git(work, 'rev-parse', 'HEAD')
    assert git(work, 'ls-remote', 'origin', 'refs/heads/' + branch).split()[0] == head
    return head

delivery = record(WORK, False)
main = record(ROOT, True)
handback = {'source': '374ffc54434ac9f6982a9adc1a3f64a090456a9c', 'exact_fixture_remedy': fixed['source_head'], 'delivery_head': delivery, 'main': main, 'receiver': 'UID ordinary SAME PR134 after current Safety source commit', 'scope': ['src/trader/sys/service/sbox_channel.py', 'tests/unit/service/test_sbox_write_profile.py'], 'old_all_named_AST': 'EXACT outside one new class + keyimport', 'first': '16PASS2fixtureFAIL retained RED', 'failed2': 'STRICT2PASS, no16 replay or fresh18 claim', 'source_review_sha256': sha(review), 'fixture_and_scope_review_sha256': sha(delta_review), 'actualscope_supplement_sha256': sha(Q / 'failed2-remedy/ACTUAL_EXECUTED_SCOPE_QUALIFICATION.json'), 'source_lease': 'RELEASED', 'phase_accepted': False}
(Q / 'INTEGRATION_HANDBACK.json').write_text(json.dumps(handback, indent=2) + '\n', encoding='utf-8')
print(json.dumps(handback), flush=True)
