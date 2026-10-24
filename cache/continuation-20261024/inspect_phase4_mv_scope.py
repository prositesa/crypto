from pathlib import Path
import re
import sys
sys.stdout.reconfigure(encoding='utf-8')
r=Path('C:/Users/NSDAA/CRYPTO')
lines=(r/'.cache/mv-design/PLAN.md').read_text(encoding='utf-8').splitlines()
for i,line in enumerate(lines):
    if re.match(r'^MV\d+\s{2,}',line) or (re.search(r'^[Mm]utations?:',line.strip()) and i<1400):
        print(i+1,line)
        if line.strip().lower().startswith('mutation'):
            for j in range(i+1,min(i+14,len(lines))):
                if not lines[j].strip():break
                print(j+1,lines[j])
for task in ['MV0','MV1','MV2','MV3','MV4']:
    folder=r/'.cache/mv-impl'/task
    print(task,'DIRECT_FILES',[p.name for p in folder.iterdir() if p.is_file()] if folder.exists() else 'ABSENT')
