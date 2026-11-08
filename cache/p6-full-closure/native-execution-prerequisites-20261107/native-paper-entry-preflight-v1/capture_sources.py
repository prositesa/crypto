import hashlib
import json
import subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
q=Path(__file__).parent
financial='940a3edd45369470cb6190a81b5056c604e79cdb'
clock='4acde1dc5c876749d0cdc57fb98ab7cf7064f93b'
execution='2b86241c37c6e2f934fb6c51f6fc3d15a0c748d9'
paths={financial:[
 'src/trader/sys/service/paper_financial_source.py','src/trader/sys/service/paper_runtime.py',
 'src/trader/sys/service/paper_configuration.py','src/trader/risk/native_paper.py',
 'src/trader/risk/inputs.py','src/trader/risk/engine.py','src/trader/sys/service/entry_admission.py',
 'src/trader/adapters/paper/venue.py','src/trader/adapters/paper/state.py',
 'src/trader_domain/paper_ports.py','src/trader/store/repos/paper.py',
 'src/trader/sys/service/paper_entry.py',
 'src/trader/admin/ctl/virtual_account.py','src/trader/admin/ctl/market_source.py',
 'src/trader/execution/intake.py','src/trader/risk/slices.py',
],clock:['src/trader/sys/service/paper_clock.py'],execution:[
 'src/trader/sys/service/runtime_inputs.py','src/trader/execution/engine.py',
 'src/trader/execution/tools.py','src/trader/sys/service/order_records.py',
]}
result={}
for head,files in paths.items():
    for label in files:
        run=subprocess.run(['git','show',head+':'+label],cwd=root,capture_output=True)
        if run.returncode:
            result[label]={'head':head,'exists':False}
            continue
        raw=run.stdout
        target=q/('PIN_'+label.replace('/','__'))
        target.write_bytes(raw)
        result[label]={'head':head,'exists':True,'sha256':hashlib.sha256(raw).hexdigest(),'snapshot':str(target)}
(q/'SOURCE_PINS.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:('PINNED' if v['exists'] else 'ABSENT') for k,v in result.items()},indent=2))
