from pathlib import Path
import ast
import concurrent.futures
import hashlib
import json
import subprocess
import urllib.request

R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/external-components-20261107/hummingbot-20261108/current-p5/reuse-assessment-v1';Q.mkdir(exist_ok=True)
pin='9af100d6822da7d2d0291a906c730ef172284ee2'
files={
'position_executor.py':'hummingbot/strategy_v2/executors/position_executor/position_executor.py',
'twap_executor.py':'hummingbot/strategy_v2/executors/twap_executor/twap_executor.py',
'order_executor.py':'hummingbot/strategy_v2/executors/order_executor/order_executor.py',
'executor_base.py':'hummingbot/strategy_v2/executors/executor_base.py',
'twap_data_types.py':'hummingbot/strategy_v2/executors/twap_executor/data_types.py',
}
def fetch(item):
    name,path=item;url=f'https://raw.githubusercontent.com/hummingbot/hummingbot/{pin}/{path}'
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CRYPTO-public-source-qualification'}),timeout=40) as response:
        assert response.status==200;data=response.read(2_000_001);assert len(data)<=2_000_000
    tree=ast.parse(data.decode('utf-8'));target=Q/name;assert len(str(target))<260 and target.resolve().is_relative_to(Q.resolve())
    if target.exists():assert target.read_bytes()==data
    else:target.write_bytes(data)
    nodes=[{'kind':type(n).__name__,'name':n.name,'line':n.lineno,'ast_sha256':hashlib.sha256(ast.dump(n,include_attributes=False).encode()).hexdigest()} for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
    return {'upstream':path,'url':url,'pin':pin,'local':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'nodes':nodes,'grade':'PRIMARY_SOURCE_DATA_ONLY_NOT_EXECUTED_OR_ADOPTED'}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:primary=list(pool.map(fetch,files.items()))
ref=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R).decode().strip()
native={}
for path in ['src/trader_domain/exec_plan.py','src/trader/execution/tools.py','src/trader/execution/rate.py','src/trader_domain/exec_machine.py','tests/unit/execution/test_execution_tools.py','tests/unit/execution/test_rate_governor.py']:
    data=subprocess.check_output(['git','show',ref+':'+path],cwd=R);tree=ast.parse(data.decode('utf-8'));native[path]={'ref':ref,'sha256':hashlib.sha256(data).hexdigest(),'classes':[n.name for n in tree.body if isinstance(n,ast.ClassDef)],'named_functions':[n.name for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]}
record={'status':'PRIMARY_MODULE_INVENTORY_FOR_CONCRETE_REUSE_ASSESSMENT','owner':'Root01a187fc','initial_reference_delivery':'14 comparisons/0code copied; independently reviewed prior917ce5 remains reference-only','upstream_pin':pin,'root_license':'Existing samepin Apache2 LICENSE retained; source research only, no runtime/dependency/SBOM clearance','primary':primary,'native_baseline':native,'scope':'P5 concrete operational gap first; no otherphase movement, product edit, package installation, upstream execution, new readiness/authority or acceptance. Native/source phases continue with existingowners.','native_tests':'UNRUN inthisresearch; existingqualifiednative receipts remaintheiractualscopes'}
(Q/'PRIMARY_MODULES.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'files':len(primary),'bytes':sum(p['bytes'] for p in primary),'primary_nodes':sum(len(p['nodes']) for p in primary),'native_ref':ref,'runtime_adopted':0}))
