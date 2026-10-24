from pathlib import Path
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
for name in ['AGENTS.md','docs/spec/readme-answers.md','docs/HANDOFF.md']:
    lines=(root/name).read_text(encoding='utf-8').splitlines()
    print('\nFILE',name)
    if name=='AGENTS.md':
        for i,line in enumerate(lines):
            if 'Pull requests' in line:
                print('\n'.join(f'{j+1}: {lines[j]}' for j in range(max(0,i-2),min(len(lines),i+11))))
    elif name.endswith('readme-answers.md'):
        print('\n'.join(lines[-65:]))
    else:
        print('\n'.join(lines[:75]))
test=root/'.claude/worktrees/codex-phase4-integration/tests/safebox/test_guard_rules.py'
print('\nGUARD NEW TEST NAMES')
for line in test.read_text(encoding='utf-8').splitlines():
    if line.startswith('def test_') and any(t in line for t in ['kr1','regression','amend','tier','precision','exact','protect','trim','pool']): print(line)
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
print('\nMEMORY BEGIN\n'+ '\n'.join(memory.read_text(encoding='utf-8').splitlines()[:50]))
