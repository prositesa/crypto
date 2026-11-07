from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).resolve().parent
NEXT = Q / 'failed2-remedy'
WORK = ROOT / '.claude/worktrees/p5-native-gate-write-profile'
BASE = '374ffc54434ac9f6982a9adc1a3f64a090456a9c'
NAME = 'tests/unit/service/test_sbox_write_profile.py'
ORIGINAL_RUNNER = ROOT / '.cache/p6-full-closure/frozen_native.py'
ORIGINAL_SHA = '367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=WORK)

first = json.loads((Q / 'RESULT.json').read_text(encoding='utf-8'))
assert first['actual_report']['outcomes'] == {'failed': 2, 'passed': 16}
assert first['after'] == first['own_remaining_containers'] == []
assert sha(ORIGINAL_RUNNER) == ORIGINAL_SHA
old = git('show', BASE + ':' + NAME).decode('utf-8')
current = (WORK / NAME).read_text(encoding='utf-8')
assert current.replace('from dataclasses import replace\n', '', 1).replace('replace(settings)', 'configured(tmp_path)') == old
assert current.count('replace(settings)') == 2
assert git('diff', '--name-only').decode().splitlines() == [NAME]
NEXT.mkdir(exist_ok=False)
selectors = [row['id'] for row in first['actual_report']['failures']]
assert len(selectors) == 2 and all(s.endswith('[settings]') for s in selectors)
for result in json.loads((Q / 'REMEDY_SOURCE_CHECKS.json').read_text(encoding='utf-8')):
    assert result['exit'] == 0
proof = {
    'base': BASE, 'actual_first': '16PASS2FAIL', 'raw_sha256': first['raw_log_sha256'],
    'cause': 'two Settings-identity controls called settings_at twice for the same physical directory; existing mkdir contract refused before the product target',
    'remedy': 'dataclasses.replace of actual frozen Settings (settings.py lines46-52 verified); same bootstrap/immutable values/versions with distinct Settings identity; no filesystem setup repeated',
    'inverse_whole_test_text': 'EXACT after removing one import + reverting two exact calls',
    'all_product_source_and_assertions': 'EXACT',
    'selectors': selectors, 'previous16_replayed': False,
    'native': 'UNRUN', 'phase_accepted': False,
}
(NEXT / 'FIXTURE_INVERSE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
body = ('FIRST Linux B new18 on374ffc544 retained RED16 PASS/2 FAIL, rawb0fac2fa3706c2a6622a27b2b75a03f5c8d6579e6f32535d3135658328434c49, full2476/ZIPbab59c9c. '
        'Both failures before target: settings_at attempted mkdir of the same existing fixture directory. Product source is unchanged. '
        'Exact test-only remedy uses dataclasses.replace on the verified original frozen Settings: same bootstrap/immutable values/versions, distinct owner identity; inverse whole text exact after one import +two calls, all assertions held. '
        'Ruff/format/strictmypy2 GREEN. ONLY two literal[settings] failures will run; original16 not replayed. '
        'Original linux_gate.py and common frozen_native367ed remain exact. A separate closed caller validates only these two AST literal settings IDs; all original freeze/run/image/source guards are exact, distinct helper SHA recorded honestly. '
        'UID whole2 source review03018b88 CLOSED0 on374; exact fixture delta review requested. SamePR134 handback/fullfactory/currentARM/gates/phase acceptance remain OPEN. Evidence p5-gate-write-profile-20261107/failed2-remedy.')
path = WORK / 'docs/HANDOFF.md'
prior = path.read_bytes()
lines = prior.decode('utf-8').splitlines()
ids = [i for i, l in enumerate(lines) if l.startswith('- **P5 closed native gate-write profile CURRENT:**')]
rows = [i for i, l in enumerate(lines) if l.startswith('| P5 closed native gate-write profile |')]
assert len(ids) == len(rows) == 1
lines[ids[0]] = '- **P5 closed native gate-write profile CURRENT:** ' + body
lines[rows[0]] = '| P5 closed native gate-write profile | Root source / UID review / win-naji | ' + body + ' |'
text = '\n'.join(lines) + '\n'
text = text.replace('مصدر معلومات اتصال الكتابة مكتوب فوق الناقل الأصلي، دون توسيع الصلاحيات؛ الفحص الثابت ناجح والفحص الأصلي الجديد١٨ والمراجعة لم ينتهيا بعد.', 'مصدر معلومات اتصال الكتابة:١٦ حالة نجحت وحالتا تجهيز فشلتا قبل المنتج؛ أصلحنا إعداد النسخة المختلفة من Settings دون إنشاء المجلد مرة ثانية. الفاشلتان فقط ستعادان، والمصدر الإنتاجي لم يتغير.')
assert path.read_bytes() == prior
path.write_text(text, encoding='utf-8', newline='\n')
subprocess.run(['git', 'diff', '--check'], cwd=WORK, check=True)
subprocess.run(['git', 'add', '--', NAME, 'docs/HANDOFF.md'], cwd=WORK, check=True)
subprocess.run(['git', 'commit', '-m', 'test: clone actual immutable settings without recreating fixture directory'], cwd=WORK, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
subprocess.run(['git', 'push', 'origin', 'codex/p5-native-gate-write-profile'], cwd=WORK, check=True)
assert git('ls-remote', 'origin', 'refs/heads/codex/p5-native-gate-write-profile').decode().split()[0] == head
assert set(git('diff', '--name-only', BASE, head).decode().splitlines()) == {NAME, 'docs/HANDOFF.md'}
source = ORIGINAL_RUNNER.read_text(encoding='utf-8')
begin = source.index('            if selected:\n')
end = source.index('            scope=matches[0].body\n', begin)
replacement = '''            if selected:
                assert selected[2] == 'settings'
                expected = {
                    'test_only_the_same_actual_metadata_settings_and_clock_are_borrowed': ('foreign', ['settings', 'clock', 'metadata']),
                    'test_owner_change_or_expiry_during_native_observation_is_not_donated': ('changed', ['settings', 'clock', 'expired']),
                }
                assert name in expected and name.startswith('test_')
                decorators = [d for d in matches[0].decorator_list
                    if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
                    and d.func.attr == 'parametrize']
                assert len(decorators) == 1
                assert ast.literal_eval(decorators[0].args[0]) == expected[name][0]
                assert ast.literal_eval(decorators[0].args[1]) == expected[name][1]
'''
changed = source[:begin] + replacement + source[end:]
original_ast = ast.parse(source)
changed_ast = ast.parse(changed)
original_functions = {n.name: ast.dump(n) for n in original_ast.body if isinstance(n, ast.FunctionDef) and n.name != 'preflight'}
assert original_functions == {n.name: ast.dump(n) for n in changed_ast.body if isinstance(n, ast.FunctionDef) and n.name != 'preflight'}
runner = NEXT / 'strict_literal_settings_runner.py'
runner.write_text(changed, encoding='utf-8', newline='\n')
caller = (Q / 'run_once.py').read_text(encoding='utf-8')
for before, after in {
    "RUNNER=ROOT/'.cache/p6-full-closure/frozen_native.py'": "RUNNER=Q/'strict_literal_settings_runner.py'",
    "RUNNER_SHA='" + ORIGINAL_SHA + "'": "RUNNER_SHA='" + sha(runner) + "'",
    "HEAD='" + BASE + "'": "HEAD='" + head + "'",
    "LABEL='P5-NATIVE-WRITE-PROFILE-374FFC544-B'": "LABEL='P5-WRITE-PROFILE-FAILED2-" + head[:9].upper() + "-B'",
    "'minimum_test_functions':8": "'minimum_test_functions':2",
    "report['outcomes']['passed']==18": "report['outcomes']['passed']==2",
    "if sha(RUNNER)!=RUNNER_SHA:errors.append('original runner')": "if sha(RUNNER)!=RUNNER_SHA:errors.append('closed literal runner')\n    if sha(ROOT/'.cache/p6-full-closure/frozen_native.py')!='" + ORIGINAL_SHA + "':errors.append('unchanged original common runner')",
}.items():
    assert before in caller, before
    caller = caller.replace(before, after)
ast.parse(caller)
(NEXT / 'run_once.py').write_text(caller, encoding='utf-8', newline='\n')
(NEXT / 'SELECTORS.txt').write_text('\n'.join(selectors) + '\n', encoding='utf-8')
(NEXT / 'CALLER_PREFLIGHT.json').write_text(json.dumps({'head': head, 'selectors': selectors, 'old16_replayed': False, 'original_runner_unchanged_sha256': ORIGINAL_SHA, 'closed_literal_runner_sha256': sha(runner), 'original_run_and_freeze_functions_AST': 'EXACT; only closed selected-ID validation differs', 'caller_sha256': sha(NEXT / 'run_once.py'), 'phase_accepted': False}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'source': head, 'failed2_only': selectors, 'helper_delta': 'closed AST settings-ID validation only; common helper untouched'}), flush=True)
subprocess.run([sys.executable, '-I', '-B', str(ORIGINAL_RUNNER), 'freeze', str(WORK), str(NEXT / 'frozen-source')], cwd=ROOT, check=True)
subprocess.run([sys.executable, '-I', '-B', str(NEXT / 'run_once.py')], cwd=ROOT, check=True)
