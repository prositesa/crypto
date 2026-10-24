from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-p4-hardening'
branch = 'codex/p4-hardening-recovery'
paths = ['docs/HANDOFF.md', 'src/trader_domain/risk_book.py',
         'src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_money.py',
         'src/trader_domain/risk_sizing.py', 'src/trader_domain/risk_state.py',
         'src/trader_domain/risk_verify.py', 'tests/unit/risk/test_hardening_arithmetic.py',
         'tests/unit/risk/test_hardening_bypass.py']
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == branch
assert not git('diff', '--cached', '--name-only'), 'Other staged work must be preserved.'
status = git('status', '--porcelain=v1')
changed = [line[3:] for line in status.splitlines()]
# strip() removes the first status column only on the first line; inspect via NUL output instead.
raw = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain=v1', '-z'], cwd=tree)
changed = [record[3:].decode('utf-8') for record in raw.split(b'\0') if record]
assert set(changed) == set(paths), changed
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *paths], cwd=tree, check=True)
assert set(git('diff', '--cached', '--name-only').splitlines()) == set(paths)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--check'], cwd=tree, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(root / '.cache/continuation-20261024/hardening-source-commit.txt')], cwd=tree, check=True)
head = git('rev-parse', 'HEAD')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
receipt = {'branch': branch, 'head': head, 'files': paths, 'pushed': True, 'main_merged': False}
(root / '.cache/continuation-20261024/hardening-recovery/source-commit.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt, indent=2))
