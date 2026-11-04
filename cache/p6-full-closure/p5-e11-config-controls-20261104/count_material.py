from pathlib import Path
import ast,difflib,json
out=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-e11-config-controls-20261104');rows=[]
for p in sorted((out/'files').rglob('*')):
    if not p.is_file():continue
    name=p.relative_to(out/'files').as_posix();old=out/'originals'/name
    if not old.exists():old=out/'readonly-inputs'/name
    before=old.read_text(encoding='utf-8').splitlines(keepends=True) if old.exists() else[]
    after=p.read_text(encoding='utf-8').splitlines(keepends=True);diff=list(difflib.unified_diff(before,after,fromfile='a/'+name,tofile='b/'+name))
    added=sum(x.startswith('+') and not x.startswith('+++') for x in diff);removed=sum(x.startswith('-') and not x.startswith('---') for x in diff)
    rows.append({'file':name,'added':added,'removed':removed,'total':added+removed})
print(json.dumps({'diff':rows,'actual_code_test_doc_material':sum(r['total']for r in rows),'coordination_unmeasured':True},indent=2))
