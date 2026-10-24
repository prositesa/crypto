from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
patch = cache / 'kr1/kr4-ping-coverage.patch'
assert hashlib.sha256(patch.read_bytes()).hexdigest() == '57692ae4409614c293ad6fb7858884dc691c21451fadf72ed01460f5f2b7ffda'
files = ['tests/unit/config/test_defaults.py', 'tests/unit/config/test_properties.py']
target = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files}
results = []
for directory, branch, gate_summary in [
    ('codex-mv8-public', 'codex/mv8-public-read', 'MV8c414 eachA/B32366PASS12FAIL3collect115skip;14newlegfindings'),
    ('codex-kr5-book', 'codex/kr5-book-sync', 'KR5bf377 eachA/B32272PASS15FAIL3collect115skip;20newlegfindings'),
]:
    folder = root / '.claude/worktrees' / directory
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=folder, text=True).strip()
    assert git('branch', '--show-current') == branch
    assert not git('status', '--porcelain=v1'), 'Preserve any concurrent work instead of overwriting it.'
    before = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in files}
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'apply', '--check', str(patch)], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'apply', str(patch)], cwd=folder, check=True)
    after = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in files}
    assert after == target, 'Existing two-row repair must produce byte-identical canonical tests.'
    path = folder / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    block = f'''
- 2026-10-24, Codex01a16a93 / win-naji: original full gate RED/source-unchanged:
  {gate_summary}. Known5pytest/6mypy debts are separate; new findings are not waived.
  Reused EXISTING adf1c6eb6 two-row KR4 ping coverage patch byte-exact, not reimplemented.
  test_defaults.py/test_properties.py now equal current canonical bytes; strict key/default/
  range/runtime registration unchanged. Existing4PASS receipt is reused, no repeated config
  tests. This closes missing decision/type rows and their downstream fixed-seed failures.
  Shared native/hostscope repair belongs newer canonical PR4; do not copy isolated newer tests
  into this older dependency graph. NEXT assemble published task source with PR4 in isolated
  integration review copy, then one coherent whole gate. No whole rerun on obsolete source,
  no main merge or acceptance claim. Saved native task tests/mutations remain bounded evidence.
'''
    assert 'Reused EXISTING adf1c6eb6 two-row KR4 ping coverage patch' not in text
    path.write_text(text.replace(marker, marker + block, 1), encoding='utf-8', newline='\n')
    assert not git('diff', '--cached', '--name-only')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *files, 'docs/HANDOFF.md'], cwd=folder, check=True)
    assert set(git('diff', '--cached', '--name-only').splitlines()) == {*files, 'docs/HANDOFF.md'}
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--check'], cwd=folder, check=True)
    message = cache / (directory + '-ping-reuse-message.txt')
    message.write_text('test: reuse existing Kraken ping coverage on review branch\n', encoding='utf-8')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=folder, check=True)
    head = git('rev-parse', 'HEAD')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=folder, check=True)
    results.append({'branch': branch, 'head': head, 'before': before, 'after': after,
                    'canonical_bytes_equal': True, 'reused_check': 'kr1/windows-coverage-repair-r2.log 4PASS',
                    'new_tests_executed': 0})
(cache / 'kr1-new-gate-diagnosis/ping-reuse-commits.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
print(json.dumps(results, indent=2))
