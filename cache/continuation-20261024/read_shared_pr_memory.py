from pathlib import Path
import sys

sys.stdout.reconfigure(encoding='utf-8')
path = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
lines = path.read_text(encoding='utf-8').splitlines()
print(f'TOTAL_LINES={len(lines)}')
for number, line in enumerate(lines, 1):
    if number > len(lines) - 110:
        print(f'{number}: {line}')
