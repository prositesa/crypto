from pathlib import Path
import sys
sys.stdout.reconfigure(encoding='utf-8')
root=Path('C:/Users/NSDAA/CRYPTO')
p=root/sys.argv[1]
assert p.resolve().is_relative_to(root)
lines=p.read_text(encoding='utf-8').splitlines()
start,end=map(int,sys.argv[2:4])
for i in range(start-1,min(end,len(lines))):print(f'{i+1}: {lines[i]}')
