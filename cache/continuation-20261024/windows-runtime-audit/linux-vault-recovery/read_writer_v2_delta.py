"""Read frozen producer delta only; test files await final four-file pin."""
from pathlib import Path
import ast
import hashlib
import sys

BASE=Path(__file__).resolve().parent
old=(BASE/'transaction-owner-candidate/src/trader/admin/vault/filevault.py').read_text(encoding='utf-8')
p=BASE/'transaction-owner-candidate-v2/source/src/trader/admin/vault/filevault.py'
raw=p.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='f63c0ef039e1dce8672eb0dca763001f895fef64b51d14a410ea94c1c61cf2ff'
new=raw.decode('utf-8')
o={n.name:n for n in ast.parse(old).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
n={n.name:n for n in ast.parse(new).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
dump=lambda x:ast.dump(x,include_attributes=False)
for name,node in n.items():
    if name not in o or dump(o[name])!=dump(node):
        if len(sys.argv)==1 or name in sys.argv[1:]:
            print('\nLINE',node.lineno,'NODE',name,'NEW' if name not in o else 'CHANGED')
            print(ast.get_source_segment(new,node))
