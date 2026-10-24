from pathlib import Path
import json
import sys

root = Path('C:/Users/NSDAA/CRYPTO').resolve()
ready = (root/sys.argv[1]).resolve()
assert ready.is_relative_to(root/'.cache')
data = json.loads(ready.read_text(encoding='utf-8'))
source = Path(data.get('cache_source', data.get('candidate_root'))).resolve()
name = sys.argv[2]
files = data['files']
assert name in (files if isinstance(files, dict) else [row['path'] for row in files])
p = (source/name).resolve()
assert p.is_relative_to(root/'.cache')
lines = p.read_text(encoding='utf-8').splitlines()
print('SOURCE',p)
for n in range(int(sys.argv[3]),min(int(sys.argv[4]),len(lines))+1):
    print(f'{n}: {lines[n-1]}')
