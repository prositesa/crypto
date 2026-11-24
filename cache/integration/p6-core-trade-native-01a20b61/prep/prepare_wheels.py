import ast,hashlib,json,pathlib,re,shutil
base=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61');infra=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p7-native55-source-81dd-20261124');cache=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache')
lock=(infra/'deps/locks/core.lock').read_text(encoding='utf-8'); names=[]
for line in lock.splitlines():
    if line.startswith('# ') and '.whl ' in line:
        name=line.split()[1]
        if 'x86_64' not in name:names.append(name)
pins={}
for block in re.split(r'(?=^# [^\n]*\.whl)',lock,flags=re.M):
    pass
# Hash rows are paired with the ordered architecture comments by the canonical lock generator.
chunks=re.split(r'\n(?=[A-Za-z][^\n]*==)',lock)
for chunk in chunks[1:]:
    hashes=re.findall(r'--hash=sha256:([0-9a-f]{64})',chunk)
    requirement=chunk.splitlines()[0].split('==')[0]
    start=lock.index(requirement+'=='); pre=lock[:start].splitlines(); comments=[]
    for l in reversed(pre):
        if l.startswith('# ') and '.whl ' in l:comments.append(l.split()[1])
        else:break
    comments.reverse()
    assert len(comments)==len(hashes),(requirement,comments,hashes)
    for name,pin in zip(comments,hashes,strict=True):
        if 'x86_64' not in name and requirement not in {'alembic','mako','markupsafe','sqlalchemy'}:pins[name]=pin
m=ast.parse((infra/'scripts/linux_cli_install_control.py').read_bytes())
for n in m.body:
    if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='WHEELS' for t in n.targets): pins.update(ast.literal_eval(n.value))
    if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='WHEELS':pins.update(ast.literal_eval(n.value))
rows=[];target=base/'wheels';target.mkdir(exist_ok=True)
# Read only candidate wheel filenames, never product DATA or protected bootstrap paths.
paths={}
for p in cache.rglob('*.whl'):
    if p.name in pins and p.is_file():paths.setdefault(p.name,[]).append(p)
for name,pin in sorted(pins.items()):
    found=None
    for path in paths.get(name,[]):
        b=path.read_bytes()
        if hashlib.sha256(b).hexdigest()==pin:found=path; (target/name).write_bytes(b); break
    rows.append({'name':name,'sha256':pin,'bytes':(target/name).stat().st_size if found else None,'source':str(found) if found else None,'state':'EXACT_BYTES_COPIED' if found else 'MISSING_EXACT_CACHE_WHEEL'})
(base/'prep/dependency-wheels.json').write_text(json.dumps({'lock_sha256':hashlib.sha256((infra/'deps/locks/core.lock').read_bytes()).hexdigest(),'rows':rows,'wheel_count':len(rows),'runtime':'UNRUN'},indent=2)+'\n',encoding='utf-8')
print(json.dumps(rows,indent=2));print('COUNT',len(rows))
