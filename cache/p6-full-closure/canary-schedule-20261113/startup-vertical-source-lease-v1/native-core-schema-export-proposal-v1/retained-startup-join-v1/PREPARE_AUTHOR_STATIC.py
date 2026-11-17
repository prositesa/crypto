from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import subprocess
import ast

R = Path('C:/Users/NSDAA/CRYPTO')
E = R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1'
J = E/'retained-startup-join-v1'
A = J/'author-v1'
P = E/'proposal'
T = A/'typed_inputs'
def sha(raw): return hashlib.sha256(raw).hexdigest()
def save(path, raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(raw)

assert not T.exists()
rows=json.loads((P/'TYPED_INPUTS.json').read_text(encoding='utf-8'))['rows']
supp=json.loads((P/'TYPED_IMPORT_SUPPLEMENT.json').read_text(encoding='utf-8'))['rows']
manifest=json.loads((P/'freeze-v1/MANIFEST.json').read_text(encoding='utf-8'))
pins={}
for name in rows|supp:
    raw=(P/'typed_inputs'/name).read_bytes()
    # Prior typed tree intentionally already includes frozen proposal20.
    expected=manifest['snapshots20'].get(name,{}).get('target',{}).get('sha256') or (rows|supp)[name]['sha256']
    assert sha(raw)==expected,(name,sha(raw),expected)
    save(T/name,raw);pins[name]=sha(raw)
for name, stages in manifest['snapshots20'].items():
    if name not in pins and name.endswith(('.py','.toml','.sql','.lock')):
        raw=(P/'freeze-v1/target'/name).read_bytes()
        assert sha(raw)==stages['target']['sha256']
        save(T/name,raw);pins[name]=sha(raw)
current=json.loads((J/'CURRENT_PUBLIC_INPUTS.json').read_text(encoding='utf-8'))
for name,row in current['public_inputs'].items():
    if name=='src/trader/sys/service/admin_composition.py':
        continue
    raw=(J/'before/currentP5'/name).read_bytes()
    assert sha(raw)==row['sha256']
    save(T/name,raw);pins[name]=sha(raw)
# Restore required original Meta migrate dependency; current Core registry is
# independently held in that minimal reviewed overlay.
raw=(P/'freeze-v1/target/src/trader/store/migrate.py').read_bytes()
save(T/'src/trader/store/migrate.py',raw);pins['src/trader/store/migrate.py']=sha(raw)

service='src/trader/sys/service/paper_service.py'
raw=(R/'.claude/worktrees/wf_716d3a0b-6d1-1'/service).read_bytes()
assert sha(raw)=='b1971cd06b835ebc6e2ae3e011d4ce220aaf58e904f5b89004f45b02b3a0e6c9'
save(A/'dependency-current'/service,raw);save(T/service,raw);pins[service]=sha(raw)
for name in json.loads((A/'LEASE.json').read_text(encoding='utf-8'))['exact_cache_paths_before_sha256']:
    raw=(A/'target'/name).read_bytes();save(T/name,raw);pins[name]=sha(raw)

static=A/'static-r1';static.mkdir()
results=[]
for name in json.loads((A/'LEASE.json').read_text(encoding='utf-8'))['exact_cache_paths_before_sha256']:
    path=A/'target'/name;raw=path.read_bytes();save(static/'before'/name,raw)
    config=['--config',str(T/'pyproject.toml'),'--stdin-filename',name,'-']
    prefix=[str(R/'.venv/Scripts/ruff.exe')]
    imports=subprocess.run(prefix+['check','--select','I','--fix',*config],cwd=T,input=raw,capture_output=True)
    assert imports.returncode==0,imports.stderr.decode()
    formatted=subprocess.run(prefix+['format',*config],cwd=T,input=imports.stdout,capture_output=True)
    assert formatted.returncode==0,formatted.stderr.decode()
    path.write_bytes(formatted.stdout);save(T/name,formatted.stdout)
    parsed=ast.parse(formatted.stdout.decode('utf-8'));compile(parsed,name,'exec',dont_inherit=True)
    result=subprocess.run(prefix+['check',*config],cwd=T,input=formatted.stdout,capture_output=True)
    log=static/(name.replace('/','_')+'.log');log.write_bytes(result.stdout+result.stderr)
    results.append({'path':name,'sha256':sha(formatted.stdout),'AST':'PASS','format':formatted.returncode,'ruff':result.returncode,'log':str(log)})
out={'at':datetime.now(timezone.utc).isoformat(),'status':'EXACT3_CACHE_CONFIGURED_STATIC_SOURCE_ONLY','typed_pins':pins,'rows':results,'no_product_import_or_runtime':True,'limits':'Historical typed closure with explicit current15 and serviceb197 + immutableMeta/schema20 overlays. Other current R16 consumed paths not silently qualified.'}
(A/'TYPED_INPUTS.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps(results,indent=2))
for row in results:
    if row['ruff']: print(Path(row['log']).read_text(encoding='utf-8'))
raise SystemExit(any(row['ruff'] for row in results))
