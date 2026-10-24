from pathlib import Path
import ast
import json
root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
h4=root/'h4-execution'
source=root/'linux-archives/P4-H4-041-BOUNDARY/source'
pack=json.loads((h4/'bundles/R11-57-CEF/catalogue.json').read_bytes())
for row in pack['mutations']:
    if row['id'] not in {'H4-R11-C2-M11','H4-R11-C2-M13','H4-R11-C2-M18'}:continue
    print('ROW',row['id'],row['path'],json.dumps(row['application']))
    for node in row['primary_nodes']:
        path,fn=node.split('::')
        fn=fn.split('[')[0]
        text=(source/path).read_text(encoding='utf-8')
        tree=ast.parse(text)
        found=next(n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==fn)
        print(ast.get_source_segment(text,found))
native=json.loads((h4/'runs/R11-57-CEF/results.json').read_bytes())
for row in native['results']:
    if row['id'] not in {'H4-R11-C2-M11','H4-R11-C2-M13','H4-R11-C2-M18'}:continue
    print('RUNTIME',row['id'],row['base_sha256'],row['mutant_sha256'],row['status'])
    for failure in row['proof']['failures']:
        trace=failure['longrepr'].splitlines()
        print('\n'.join(trace[-28:]))
