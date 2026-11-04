from pathlib import Path
import ast,difflib,hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/p5-e11-config-controls-20261104'
def sha(raw):return hashlib.sha256(raw).hexdigest()
checks=json.loads((out/'ruff-second.json').read_text(encoding='utf-8'));assert all(x['exit']==0 for x in checks);assert json.loads((out/'mypy-second.json').read_text(encoding='utf-8'))['exit']==0
files={};patch=[]
for p in sorted((out/'files').rglob('*')):
    if not p.is_file():continue
    name=p.relative_to(out/'files').as_posix();old=out/'originals'/name
    if not old.exists():old=out/'readonly-inputs'/name
    raw=p.read_bytes();oldraw=old.read_bytes() if old.exists() else b''
    diff=list(difflib.unified_diff(oldraw.decode('utf-8').splitlines(keepends=True),raw.decode('utf-8').splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
    added=sum(x.startswith('+') and not x.startswith('+++') for x in diff);removed=sum(x.startswith('-') and not x.startswith('---') for x in diff)
    files[name]={'sha256':sha(raw),'before_sha256':sha(oldraw) if old.exists() else 'ABSENT','added':added,'removed':removed,'total':added+removed};patch+=diff
assert sum(x['total'] for x in files.values())==264
path=out/'candidate-before-fixture-disposition.patch';assert not path.exists();path.write_bytes(''.join(patch).encode('utf-8'))
metadata={'files':files,'actual_source_test_doc_diff':264,'prospective_tracked_coordination':'ROOT actual docs/HANDOFF.md/required export/fixture diff not yet measured; no child tracked edits','patch_sha256':sha(path.read_bytes()),'static':'Ruff12 + strictmypy6 GREEN; first Rufffailure preserved','remaining_lease_or_adoption_disposition':['old protection fixture requires exact DATA adaptation (currently NOT edited by child)','tracked defaults.export.toml exists; actual registry regeneration belongs ROOT adoption or explicit additional lease, no active import performed'],'originals':'Root genuine44ae keys/deferred/properties plus exact eaf evidence-row repair6af; all original bytes preserved under originals and readonly-inputs','native':'NOT RUN; not a complete ready/acceptance claim'}
path=out/'MATERIAL-before-fixture-disposition.json';assert not path.exists();path.write_bytes((json.dumps(metadata,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
print(json.dumps({'material_sha256':sha(path.read_bytes()),'tracked_diff':264,'patch_ready':True,'debt':'Exact fixture and generated export adoption disposition pending'},indent=2))
