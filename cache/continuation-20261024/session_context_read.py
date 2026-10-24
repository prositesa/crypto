from pathlib import Path
import re

home = Path('C:/Users/NSDAA')
memory = home / '.claude/projects/C--Users-NSDAA-CRYPTO/memory'
for rel in ['MEMORY.md', 'project_pr-workflow.md', 'reference_codex-claude-cross-memory.md']:
    path = memory / rel
    print(f'--- EXISTING SHARED MEMORY: {rel} ---')
    if not path.is_file():
        print('MISSING')
        continue
    lines = path.read_text(encoding='utf-8').splitlines()
    if rel == 'MEMORY.md':
        for i, line in enumerate(lines):
            if re.search(r'phase ?4|h4|handoff|cross.memory|pr workflow', line, re.I):
                print(f'{i + 1}: {line}')
    elif rel == 'reference_codex-claude-cross-memory.md':
        for i, line in enumerate(lines[:180]):
            print(f'{i + 1}: {line}')
    else:
        for i in range(max(0, len(lines) - 100), len(lines)):
            print(f'{i + 1}: {lines[i]}')

spec = Path('C:/Users/NSDAA/CRYPTO/docs/spec/master-prompt.md').read_text(encoding='utf-8').splitlines()
print('--- MASTER SPEC M84/M85 ---')
for i, line in enumerate(spec):
    if '§84' in line or '§85' in line or '## 84' in line or '## 85' in line:
        for j in range(i, min(len(spec), i + 15)):
            print(f'{j + 1}: {spec[j]}')

answers = Path('C:/Users/NSDAA/CRYPTO/docs/spec/readme-answers.md').read_text(encoding='utf-8').splitlines()
print('--- RECENT SPECIFIC USER ANSWERS ---')
for i, line in enumerate(answers):
    if re.search(r'2026-10-24|phase 4|Phase4|fourth phase|fifth phase|parallel|بالتوازي|المرحلة الرابعة', line, re.I):
        print(f'{i + 1}: {line}')
