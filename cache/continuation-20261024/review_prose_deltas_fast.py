from pathlib import Path
import difflib
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')
base = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
directory = base/sys.argv[1]
for p in sorted((directory/'candidate').rglob('*')):
    if not p.is_file():
        continue
    rel = p.relative_to(directory/'candidate')
    if len(sys.argv) > 2 and rel.as_posix() not in sys.argv[2:]:
        continue
    old = (directory/'originals'/rel).read_text(encoding='utf-8').splitlines()
    new = p.read_text(encoding='utf-8').splitlines()
    print('\nFILE', rel.as_posix())
    for tag, a, b, c, d in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == 'equal':
            continue
        if b-a != d-c:
            print(json.dumps({'line': a+1, 'removed_lines': b-a, 'added_lines': d-c, 'removed': '\n'.join(old[a:b])[:1000], 'added': '\n'.join(new[c:d])[:1400]}, ensure_ascii=False))
            continue
        for j, (before, after) in enumerate(zip(old[a:b], new[c:d], strict=True)):
            chunks = [(before[x:y], after[u:v]) for change, x, y, u, v in difflib.SequenceMatcher(None, before, after).get_opcodes() if change != 'equal']
            print(json.dumps({'line': a+j+1, 'chunks': chunks}, ensure_ascii=False))
