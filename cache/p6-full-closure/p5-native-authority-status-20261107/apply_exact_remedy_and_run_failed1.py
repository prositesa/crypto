from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).resolve().parent
WORK = ROOT / '.claude/worktrees/p5-status-native-verification'
NEXT = Q / 'failed1-remedy'
BASE = '8abdfc8c1d24ca7c7a182f35e360be22c2a04182'
AUTHOR = 'd1049ed64f3799e889939aceb0d453f802ecf9f4'
NAME = 'tests/unit/service/test_admin_live_status.py'
SELECTOR = NAME + '::test_real_clock_long_history_blocked_native_grant_keeps_live_status_and_loop_nonblocking'
PIN = 'd7f0785b258b81c5c27153c4f3199aa1630a271af300cfc7ef97c0c8df3ba334'

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=WORK)

assert (Q / 'FAILURE_RECORDED.json').is_file()
assert git('status', '--porcelain') == b''
assert not NEXT.exists()
before = git('show', BASE + ':' + NAME)
after = git('show', AUTHOR + ':' + NAME)
assert hashlib.sha256(after).hexdigest() == PIN
old = b'                audit.append(\n'
new = b'                audit.append_pending(\n'
assert before.count(old) == after.count(new) == 1
assert after.replace(new, old, 1) == before == (WORK / NAME).read_bytes()
tree = ast.parse(after.decode('utf-8'))
assert len([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == SELECTOR.split('::')[1]]) == 1
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
        names = ast.literal_eval(node.args[0])
        names = names.replace(' ', '').split(',') if isinstance(names, str) else names
        assert 'request' not in names
NEXT.mkdir()
(NEXT / 'EXACT_AUTHOR_BLOB_INVERSE_PROOF.json').write_text(json.dumps({'source_parent': BASE, 'exact_author_remedy': AUTHOR, 'path': NAME, 'sha256': PIN, 'inverse_whole_bytes': 'EXACT', 'selector_AST': SELECTOR, 'old25_replayed': False, 'all_other_nonhandoff_inputs': 'exact8ab', 'phase_accepted': False}, indent=2) + '\n', encoding='utf-8')
(WORK / NAME).write_bytes(after)
path = WORK / 'docs/HANDOFF.md'
prior = path.read_bytes()
text = prior.decode('utf-8')
old_status = 'Next: commit the exact remedy, freeze current source and run ONLY the failed case; do not replay25 or import unfinished PR134 factory.'
new_status = ('Root mirrored the exact author d1049 test blob, one append->append_pending attribute only; inverse whole bytes exact, 20k/all assertions/native grants unchanged. '
              'Every other non-HANDOFF input remains8ab. Next: frozen Linux B ONLY the single previously failed case; no25 replay or whole134 import. Result is not yet PASS.')
assert text.count(old_status) == 2
text = text.replace(old_status, new_status)
assert path.read_bytes() == prior
path.write_text(text, encoding='utf-8', newline='\n')
subprocess.run(['git', 'diff', '--check'], cwd=WORK, check=True)
subprocess.run(['git', 'add', '--', NAME, 'docs/HANDOFF.md'], cwd=WORK, check=True)
subprocess.run(['git', 'commit', '-m', 'test: reuse exact native status seed remedy without replaying passed scope'], cwd=WORK, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
subprocess.run(['git', 'push', 'origin', 'codex/p5-status-native-verification'], cwd=WORK, check=True)
assert git('ls-remote', 'origin', 'refs/heads/codex/p5-status-native-verification').decode().split()[0] == head
assert set(git('diff', '--name-only', BASE, head).decode().splitlines()) == {NAME, 'docs/HANDOFF.md'}
assert (WORK / NAME).read_bytes() == after
(NEXT / 'SELECTORS.txt').write_text(SELECTOR + '\n', encoding='utf-8')
caller = (Q / 'run_once.py').read_text(encoding='utf-8')
changes = {
    "Q=Path(__file__).resolve().parent": "Q=Path(__file__).resolve().parent",
    "FROZEN=Q/'frozen-d135'": "FROZEN=Q/'frozen-source'",
    "HEAD='d1358632b9283aeb5984873aaa608b0dd789bdc2'": "HEAD='" + head + "'",
    "LABEL='P5-NATIVE-AUTHORITY-STATUS-D135-B'": "LABEL='P5-NATIVE-STATUS-FAILED1-" + head[:9].upper() + "-B'",
    "'minimum_test_functions':15": "'minimum_test_functions':1",
    "report['outcomes']['passed']>=15": "report['outcomes']['passed']==1",
}
for old_text, new_text in changes.items():
    assert old_text in caller, old_text
    caller = caller.replace(old_text, new_text)
ast.parse(caller)
(NEXT / 'run_once.py').write_text(caller, encoding='utf-8', newline='\n')
(NEXT / 'CALLER_PREFLIGHT.json').write_text(json.dumps({'head': head, 'source_parent': BASE, 'all_other_nonhandoff_inputs_exact': True, 'exact_author_test_sha256': PIN, 'only_failed_selector': SELECTOR, 'previous25_preserved_no_replay': True, 'caller_sha256': hashlib.sha256((NEXT / 'run_once.py').read_bytes()).hexdigest(), 'original_runner_sha256': '367ed6085bece8d8a01c89fabc2280d7f437d56a7c3cc57e2dea4b0bf1d05f7b', 'phase_accepted': False}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'source': head, 'only_failed1': SELECTOR, 'source_remedy_sha256': PIN}), flush=True)
subprocess.run([sys.executable, '-I', '-B', str(ROOT / '.cache/p6-full-closure/frozen_native.py'), 'freeze', str(WORK), str(NEXT / 'frozen-source')], cwd=ROOT, check=True)
subprocess.run([sys.executable, '-I', '-B', str(NEXT / 'run_once.py')], cwd=ROOT, check=True)
