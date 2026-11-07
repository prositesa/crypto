from pathlib import Path
import ast
import concurrent.futures
import datetime
import hashlib
import json
import urllib.request

R=Path('C:/Users/NSDAA/CRYPTO');PIN='f3e9096d4606656474f9dce6cf730e6ba7bf680e'
Q=R/'.cache/external-components-20261107/current-phase56/cryptofeed'/PIN
paths=['LICENSE','README.md','pyproject.toml','cryptofeed/exchanges/binance.py','cryptofeed/exchanges/binance_futures.py','cryptofeed/exchanges/binance_delivery.py','cryptofeed/exchanges/bybit.py','cryptofeed/exchanges/okx.py','cryptofeed/exchanges/kraken_futures.py','cryptofeed/feed.py','cryptofeed/feedhandler.py','cryptofeed/connection.py','cryptofeed/connection_handler.py','cryptofeed/defines.py','cryptofeed/types.pyx','cryptofeed/types.pyi']
def acquire(path):
    url=f'https://raw.githubusercontent.com/bmoscon/cryptofeed/{PIN}/{path}'
    with urllib.request.urlopen(url,timeout=30) as response:
        assert response.status==200
        data=response.read(8*1024*1024+1)
    assert len(data)<=8*1024*1024
    text=data.decode('utf-8')
    if path.endswith('.py'):ast.parse(text)
    dest=Q/'upstream'/path;dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists():assert dest.read_bytes()==data
    else:dest.write_bytes(data)
    return {'path':path,'url':url,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'grade':'Exact primary project source; NOT vendor/venue capture, not imported/executed'}
Q.mkdir(parents=True,exist_ok=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(acquire,paths))
manifest={'format':'pinned-cryptofeed-reference-source.v1','utc':datetime.datetime.now(datetime.UTC).isoformat(),'repository':'https://github.com/bmoscon/cryptofeed','pin':PIN,'discovery':'Exact master SHA observed by git ls-remote; all selected paths confirmed in immutable GitHub tree API before acquisition','files':rows,'scope':'Root readonly consumed5/6 MV/KR/FV impact; later BT/replay remains owning phases, no accepted P1-3 rework','runtime':'NOT INSTALLED/IMPORTED/EXECUTED. No private credential/connection/feed/runtime/provider/router action. Cython text retained without compilation.','license':'Exact LICENSE retained; check selected-file headers +root AGPL-3.0-or-later before any code incorporation; source-reference only, no product copy.','status':'SOURCE_ACQUIRED_COMPARISON_PENDING'}
out=Q/'SOURCE_MANIFEST.json';assert not out.exists()
out.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'source_files':len(rows),'manifest':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
