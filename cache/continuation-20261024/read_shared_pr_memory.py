from pathlib import Path
import sys

sys.stdout.reconfigure(encoding='utf-8')
path = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
    if number <= 190:
        print(f'{number}: {line}')
