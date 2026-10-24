"""Read executable top-level differences in already identified imported dependencies."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).parent
FINAL=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70/source')
rows=json.loads((HERE/'integrated-a70-rows.json').read_text(encoding='utf-8'))
selected={}
records=[]
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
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
    records.append({'historical_source':root,'path':rel,
        'historical_sha256':sha(Path(root)/rel),'integrated_sha256':sha(FINAL/rel),
        'changed_top_level_keys':[list(k) for k in changed],
        'added_top_level_keys':[list(k) for k in sorted(added)],
        'removed_top_level_keys':[list(k) for k in sorted(removed)]})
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
assert all(not r['removed_top_level_keys'] for r in records)
assert all(not r['changed_top_level_keys'] or r['changed_top_level_keys']==[['assignment','ARM64_SPOT_TESTS']] for r in records)
assert all(all(k[0]=='definition' for k in r['added_top_level_keys']) for r in records)
out=HERE/'outside13-loaded-dependency-proof.json'
out.write_text(json.dumps({'status':'EXACT_OUTSIDE13_LOADED_DELTA_REVIEW_CLOSED',
    'source_head':'a70bb5ec662869300df12c7ccb26ac5d44cfc024','records':records,
    'finding':'Among actual changed loaded dependencies outside13 domain paths, old script functions/profile/resources are AST-exact; only ARM64_SPOT_TESTS appends two safebox paths. Existing test functions/imports/module constants remain AST-exact, with only five added named test functions. No original assertion/global fixture replacement.',
    'limitations':['Imported module overlap is not call coverage. This proof preserves the old functions and executable globals; original native receipts are unchanged. Later risk_wiring clock/telemetry deltas require their own final source pin binding.'],
    'execution':{'project_imports':0,'tests':0,'mutants':0,'docker':0}},indent=2)+'\n',encoding='utf-8',newline='\n')
print('SEALED',out,sha(out))
