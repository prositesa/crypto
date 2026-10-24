"""Read executable top-level differences in already identified imported dependencies."""
import ast
import difflib
import json
from pathlib import Path

HERE=Path(__file__).parent
FINAL=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70/source')
rows=json.loads((HERE/'integrated-a70-rows.json').read_text(encoding='utf-8'))
selected={}
for row in rows:
    for dep in row['integrated_loaded_changed_dependencies_not_branch_coverage'].values():
        rel=dep['path']
        if rel=='scripts/linux_gate.py' or rel.startswith('tests/'):
            selected[(row['historical_source'],rel)]=True
for root,rel in sorted(selected):
    old=(Path(root)/rel).read_text(encoding='utf-8')
    new=(FINAL/rel).read_text(encoding='utf-8')
    ot,nt=ast.parse(old),ast.parse(new)
    def key(n):
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)): return ('definition',n.name)
        if isinstance(n,ast.ImportFrom): return ('from',n.module)
        if isinstance(n,ast.Import): return ('import',','.join(x.name for x in n.names))
        if isinstance(n,ast.AnnAssign): return ('assignment',ast.unparse(n.target))
        if isinstance(n,ast.Assign): return ('assignment',','.join(ast.unparse(t) for t in n.targets))
        return ('other',ast.dump(n,include_attributes=False))
    before={key(n):n for n in ot.body}
    after={key(n):n for n in nt.body}
    changed=[k for k in before.keys()&after.keys() if ast.dump(before[k],include_attributes=False)!=ast.dump(after[k],include_attributes=False)]
    added=after.keys()-before.keys()
    removed=before.keys()-after.keys()
    print('\nSOURCE',root,'\nPATH',rel)
    print('CHANGED',changed,'\nADDED',sorted(added),'\nREMOVED',sorted(removed))
    for k in changed:
        if k[0]!='definition':
            print('BEFORE',ast.get_source_segment(old,before[k]))
            print('AFTER',ast.get_source_segment(new,after[k]))
    if rel=='scripts/linux_gate.py':
        for k in changed:
            if k[0]=='definition':
                print('DIFF',k[1],''.join(difflib.unified_diff(ast.get_source_segment(old,before[k]).splitlines(True),ast.get_source_segment(new,after[k]).splitlines(True))))
