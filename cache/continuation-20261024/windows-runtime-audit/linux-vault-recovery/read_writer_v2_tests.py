"""Read the frozen v2 test additions/fixture delta only, no execution."""
from pathlib import Path
import ast
import hashlib
import json

BASE=Path(__file__).resolve().parent
V1=BASE/'transaction-owner-candidate'
V2=BASE/'transaction-owner-candidate-v2'
j=json.loads((V2/'proof/source-ready.json').read_text(encoding='utf-8'))
for item in j['files']:
    p=V2/'source'/item['path']
    assert hashlib.sha256(p.read_bytes()).hexdigest()==item['sha256']
    if not item['path'].startswith('tests/'):continue
    old=ast.parse((V1/item['path']).read_text(encoding='utf-8'))
    text=p.read_text(encoding='utf-8')
    new=ast.parse(text)
    oldnodes={n.name:n for n in old.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
    print('\nFILE',item['path'])
    for n in new.body:
        if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and (n.name not in oldnodes or ast.dump(n,include_attributes=False)!=ast.dump(oldnodes[n.name],include_attributes=False)):
            print('\nLINE',n.lineno,'NODE',n.name)
            print(ast.get_source_segment(text,n))
