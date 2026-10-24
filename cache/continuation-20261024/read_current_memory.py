from pathlib import Path
import hashlib
p=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
b=p.read_bytes()
print('SHA256',hashlib.sha256(b).hexdigest())
lines=b.decode('utf-8').splitlines()
for i,line in enumerate(lines[-90:],max(1,len(lines)-89)):print(f'{i}: {line}')
