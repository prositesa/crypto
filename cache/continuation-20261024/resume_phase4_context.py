from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
handoff = (root / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()
print('CURRENT NOW')
print('\n'.join(f'{i+1}: {handoff[i]}' for i in range(161, 191)))
print('ACTIVE/PHASE4 BOARD')
for i, line in enumerate(handoff):
    if i > 900 and ('H4' in line or 'Codex01a16a93' in line or 'P4-V' in line):
        print(f'{i+1}: {line}')
mem = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ['reference_codex-claude-cross-memory.md', 'project_pr-workflow.md']:
    lines = (mem/name).read_text(encoding='utf-8').splitlines()
    print(name)
    print('\n'.join(lines if 'cross-memory' in name else lines[-65:]))
print('TOP LEVEL CACHE HELPERS')
for p in sorted((root/'.cache/continuation-20261024').iterdir()):
    if p.is_file() and any(k in p.name for k in ['h4','sync','r11','execution','gate']):
        print(p.name)
print('GIT/PRS')
for argv in [['git', '-c', 'core.fsmonitor=false', 'status', '--short', '--branch'], ['git', 'worktree', 'list'], ['C:/Program Files/GitHub CLI/gh.exe', 'pr', 'list', '--repo', 'prositesa/crypto', '--state', 'open']]:
    r = subprocess.run(argv, cwd=root, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=70)
    print(r.returncode, r.stdout, r.stderr)
