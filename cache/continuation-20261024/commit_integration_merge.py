from pathlib import Path
import subprocess
import sys

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
assert git('branch', '--show-current') == 'codex/phase4-integration'
assert git('rev-parse', 'MERGE_HEAD') == sys.argv[1]
paths = git('diff', '--name-only', '--diff-filter=U').splitlines()
for name in paths:
    assert name in ('docs/GLOSSARY.md', 'docs/HANDOFF.md', 'src/trader_domain/risk_money.py')
    content = (tree / name).read_text(encoding='utf-8')
    assert not any(x in content for x in ('<<<<<<< ', '\n=======\n', '>>>>>>> '))
if paths:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *paths], cwd=tree, check=True)
assert not git('diff', '--name-only', '--diff-filter=U')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--cached'], cwd=tree, check=True)
message = root / '.cache/continuation-20261024/integration-merge-message.txt'
message.write_text('merge: preserve ' + sys.argv[2] + ' in combined review source\n', encoding='utf-8')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
print('HEAD', git('rev-parse', 'HEAD'))
