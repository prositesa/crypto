from pathlib import Path
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = B / 'dependency-portal194-v1'
assert not E.exists()
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
parent = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert parent == '32922b89278596549ef1d619eb8ee246c78f2960'
dep = '0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120'
E.mkdir()
run = subprocess.run(['git', 'merge', '--no-ff', '--no-commit', dep], cwd=W, capture_output=True)
(E / 'MERGE.stdout').write_bytes(run.stdout)
(E / 'MERGE.stderr').write_bytes(run.stderr)
unmerged = subprocess.check_output(['git', 'diff', '--name-only', '--diff-filter=U'], cwd=W).decode().splitlines()
(E / 'BEGIN.json').write_text(json.dumps({'parent': parent, 'dependency': dep, 'exit': run.returncode, 'unmerged': unmerged}, indent=2) + '\n', encoding='utf-8', newline='\n')
assert run.returncode in (0, 1)
assert set(unmerged) <= {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}, unmerged
for name in unmerged:
    for stage in (1, 2, 3):
        p = E / f'stage{stage}' / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(subprocess.check_output(['git', 'show', f':{stage}:{name}'], cwd=W))
    p = E / 'conflicts' / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((W / name).read_bytes())
print('HTTP_PORTAL_DEPENDENCY_JOIN_PAUSED', run.returncode, unmerged)
