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
    old = (directory/'originals'/rel).read_text(encoding='utf-8')
    new = p.read_text(encoding='utf-8')
    print('\nFILE', rel.as_posix())
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    for tag, a, b, c, d in matcher.get_opcodes():
        if tag == 'equal':
            continue
        oldline = old.count('\n', 0, a)+1
        print(json.dumps({'line': oldline, 'removed': old[a:b][:1100], 'added': new[c:d][:1100]}, ensure_ascii=False))
