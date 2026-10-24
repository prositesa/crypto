"""Bounded source-only reviewer reader; no project imports or execution."""
from pathlib import Path
import ast
import hashlib
import json
import sys

BASE=Path(__file__).with_name('transaction-owner-candidate')
SOURCE=BASE/'src/trader/admin/vault/filevault.py'
READY=BASE/'proof/source-ready.json'
j=json.loads(READY.read_text(encoding='utf-8'))
for rel,pin in j['files'].items():
    assert hashlib.sha256((BASE/rel).read_bytes()).hexdigest()==pin['sha256'],rel
s=SOURCE.read_text(encoding='utf-8')
t=ast.parse(s)
if sys.argv[1]=='outline':
    for n in t.body:
        if isinstance(n,(ast.Import,ast.ImportFrom)):
            print(ast.get_source_segment(s,n))
        elif isinstance(n,(ast.FunctionDef,ast.ClassDef)):
            print(n.lineno,n.end_lineno,type(n).__name__,n.name)
            if isinstance(n,ast.ClassDef):
                for m in n.body:
                    if isinstance(m,ast.FunctionDef):print('   ',m.lineno,m.end_lineno,m.name)
elif sys.argv[1]=='nodes':
    names=set(sys.argv[2:])
    for n in t.body:
        if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names:
            print('\nLINE',n.lineno,'NODE',n.name)
            print(ast.get_source_segment(s,n))
elif sys.argv[1]=='class-methods':
    names=set(sys.argv[2:])
    for c in t.body:
        if isinstance(c,ast.ClassDef) and c.name=='FileVault':
            for n in c.body:
                if isinstance(n,ast.FunctionDef) and n.name in names:
                    print('\nLINE',n.lineno,'METHOD',n.name)
                    print(ast.get_source_segment(s,n))
elif sys.argv[1]=='test':
    p=BASE/sys.argv[2]
    text=p.read_text(encoding='utf-8')
    for n in ast.parse(text).body:
        if isinstance(n,(ast.FunctionDef,ast.ClassDef)):
            if len(sys.argv)<4 or any(x in n.name for x in sys.argv[3:]):
                print('\nLINE',n.lineno,'NODE',n.name)
                print(ast.get_source_segment(text,n))
elif sys.argv[1]=='test-outline':
    p=BASE/sys.argv[2]
    text=p.read_text(encoding='utf-8')
    for n in ast.parse(text).body:
        if isinstance(n,(ast.FunctionDef,ast.ClassDef)):
            print(n.lineno,n.end_lineno,n.name)
            for d in getattr(n,'decorator_list',[]):print(' ',ast.unparse(d))
