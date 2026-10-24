from pathlib import Path
import sys
sys.stdout.reconfigure(encoding='utf-8')
p = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
for number, line in enumerate(p.read_text(encoding='utf-8').splitlines()[:75], 1):
    print(f'{number}: {line}')
