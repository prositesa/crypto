from pathlib import Path
import json
root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
d=json.loads((root/'runs/INDEP02-NATIVE-MAPPING-V2/results.json').read_bytes())
row=d['results'][0];print(json.dumps({'row_keys':list(row),'id':row.get('id'),'status':row.get('status')}),flush=True)
def walk(value,path=''):
    if isinstance(value,dict):
        if 'exception_type' in value or ('nodeid' in value and ('longrepr' in value or 'message' in value)):
            print(json.dumps({'path':path,**{k:(v[:6000] if isinstance(v,str) else v) for k,v in value.items() if k in ['nodeid','when','exception_type','message','longrepr','actual_assertion']}}),flush=True)
        for key,item in value.items():
            if key not in ['module_origins','module_origins_before','actual_modules','source_files','private_postinstall_inventory']:walk(item,path+'/'+key)
    elif isinstance(value,list):
        for i,item in enumerate(value):walk(item,path+'/'+str(i))
walk(row)
