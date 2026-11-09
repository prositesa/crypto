from pathlib import Path
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees')
for name, message in (
    ('p5-native-paper-issuer', 'docs: qualify READ data and current configuration authority contract'),
    ('p5-entry-cost-frontier', 'docs: preserve nonselected comparator after measured cost evidence'),
):
    w = R / name
    assert subprocess.check_output(['git', 'diff', '--name-only'], cwd=w, text=True).splitlines() == ['docs/HANDOFF.md']
    subprocess.run(['git', 'diff', '--check'], cwd=w, check=True)
    subprocess.run(['git', 'add', 'docs/HANDOFF.md'], cwd=w, check=True)
    subprocess.run(['git', 'commit', '-m', message], cwd=w, check=True)
    subprocess.run(['git', 'push', 'origin', 'HEAD'], cwd=w, check=True)
    print(name, subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=w, text=True).strip())
