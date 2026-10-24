from pathlib import Path
import ast
import hashlib
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')
root=Path('C:/Users/NSDAA/CRYPTO')
candidate=root/'.claude/worktrees/project-status-remaining-dd262f/.cache/si-impl/SI1/candidate'
data=json.loads((candidate/'adoption.json').read_bytes())
for name in data['adopt_paths']:
    p=candidate/'tree'/name
    if p.suffix=='.py':
        t=ast.parse(p.read_bytes())
        print(json.dumps({'path':name,'imports':sorted({n.module or '' for n in ast.walk(t) if isinstance(n,ast.ImportFrom)}|{a.name for n in ast.walk(t) if isinstance(n,ast.Import) for a in n.names}),'top_names':[n.name for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]}))
p=candidate/'evidence/runs/linux-broad-B-1072c980.log'
lines=p.read_text(encoding='utf-8').splitlines()
indexes=[i for i,x in enumerate(lines) if 'test_every_import_respects' in x or x.startswith('E ') or 'process boundar' in x.lower()]
print('BROAD_ORIGINAL_RELEVANT')
for i in sorted({j for i in indexes for j in range(max(0,i-2),min(len(lines),i+5))}):print(f'{i+1}: {lines[i]}')
print('MANIFEST_ADDITIONS')
print((candidate/'manifest-rows.toml').read_text(encoding='utf-8'))
