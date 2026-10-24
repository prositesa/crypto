"""Targeted text/AST reading only; never imports project code."""
import ast
import json
import sys
from pathlib import Path

BASE = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
SOURCE = BASE / 'linux-archives/P4-H4-041-BOUNDARY/source'
OUT = BASE / 'h4-execution/packs/r11-reviewed/extension-v5b'
rows = json.loads((OUT / 'selection.json').read_bytes())['original_rows']
if sys.argv[1] == 'rows':
    low, high = map(int, sys.argv[2:4])
    for r in rows:
        if low <= r['origin']['row_index'] <= high:
            print(r['origin']['row_index'], r['origin']['id'], r['target'], json.dumps(r['application']))
            print('TESTS',json.dumps(r['tests']))
            if r.get('review_notes'): print('NOTES',r['review_notes'])
elif sys.argv[1] == 'list':
    for r in rows:
        print(r['origin']['row_index'],r['origin']['id'],r['target'],r['application'].get('scope'))
    print('TEST MODULES', sorted({s.split('::')[0] for r in rows for s in r['tests']}))
elif sys.argv[1] == 'defs':
    path = sys.argv[2]
    raw = (SOURCE / path).read_text(encoding='utf-8')
    tree = ast.parse(raw)
    for q in sys.argv[3:]:
        node = tree
        for part in q.split('.'):
            found = [x for x in node.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and x.name == part]
            if len(found) != 1:
                node = None
                break
            node = found[0]
        if node is None:
            print('MISSING',q)
            continue
        first = min([node.lineno,*[d.lineno for d in getattr(node,'decorator_list',[])]])
        print('\nFILE',path,'SCOPE',q,'LINES',first,node.end_lineno)
        for number,line in enumerate(raw.splitlines()[first-1:node.end_lineno],first): print(f'{number}: {line}')
elif sys.argv[1] == 'lines':
    path, lo, hi = sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    for n,line in enumerate((SOURCE/path).read_text(encoding='utf-8').splitlines()[lo-1:hi],lo): print(f'{n}: {line}')
elif sys.argv[1] == 'names':
    raw = (SOURCE / sys.argv[2]).read_text(encoding='utf-8')
    for node in ast.parse(raw).body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)): print(node.lineno,node.end_lineno,node.name)
