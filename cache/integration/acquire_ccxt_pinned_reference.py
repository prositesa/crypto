from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import ast
import datetime
import hashlib
import json
import urllib.request

r=Path('C:/Users/NSDAA/CRYPTO');pin='4e73a0d8e1f48d8c57d0f5fdc5645bc9afba0082'
q=r/'.cache/external-components-20261107/current-phase56/ccxt'/pin;q.mkdir(parents=True,exist_ok=True)
paths=['LICENSE.txt','package.json','pyproject.toml','python/ccxt/__init__.py','python/ccxt/base/errors.py','python/ccxt/base/decimal_to_precision.py','python/ccxt/base/exchange.py','python/ccxt/binance.py','python/ccxt/bybit.py','python/ccxt/okx.py','python/ccxt/krakenfutures.py']
def fetch(path):
    url=f'https://raw.githubusercontent.com/ccxt/ccxt/{pin}/{path}'
    request=urllib.request.Request(url,headers={'User-Agent':'CRYPTO-source-qualification/1'})
    with urllib.request.urlopen(request,timeout=30) as response:
        assert response.status==200
        data=response.read(8*1024*1024+1)
        assert len(data)<=8*1024*1024,path
    dst=q/'upstream'/path;dst.parent.mkdir(parents=True,exist_ok=True)
    if dst.exists():assert dst.read_bytes()==data,path
    else:dst.write_bytes(data)
    if path.endswith('.py'):ast.parse(data.decode('utf-8'),filename=path)
    return {'path':path,'url':url,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'qualification':'source only, NOT imported or executed'}
with ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(fetch,paths))
license=(q/'upstream/LICENSE.txt').read_text(encoding='utf-8');assert 'MIT License' in license
package=json.loads((q/'upstream/package.json').read_text(encoding='utf-8'))
manifest={'format':'ccxt-pinned-reference-source.v1','upstream':'https://github.com/ccxt/ccxt','pin':pin,'branch_observation':'git ls-remote refs/heads/master exact4e73a0d8; all acquisitions immutable SHA URLs','package_version':package['version'],'observed_utc':datetime.datetime.now(datetime.UTC).isoformat(),'license':'MIT at exact acquired LICENSE.txt; preserve notices on any later copied code','files':rows,'runtime':'NOT INSTALLED/IMPORTED/EXECUTED; no private endpoint/key/transport/signing call','syntax':'Selected Python files parsed with host Python3.14 stdlib AST only; not runtime/ARM compatibility acceptance','disposition':'COMPARISON_IN_PROGRESS_NOT_ADOPTED','dependency_inventory':'Exact root package+pyproject retained, optional runtime/transitive qualification OPEN if adoption proposed','native_matrix':'pending exact current native product-operation comparison; CCXT has flags are declarations, not product proof'}
(q/'SOURCE_MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'pin':pin,'version':package['version'],'files':len(rows),'bytes':sum(x['bytes'] for x in rows),'manifest':str(q/'SOURCE_MANIFEST.json'),'runtime':manifest['runtime']},indent=2))
