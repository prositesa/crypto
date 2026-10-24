from pathlib import Path
import json
base=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70')
for mode,label in [('gate','P4-H4-V1'),('arm64','P4-V-ARM')]:
    path=base/f'{mode}-{label}-result.json'
    if path.exists():print(json.dumps({'label':label,'result':json.loads(path.read_bytes())}))
    else:
        log=base/f'{mode}-{label}.log'
        lines=log.read_text(encoding='utf-8',errors='replace').splitlines() if log.exists() else []
        print(json.dumps({'label':label,'result_pending':True,'stages':[line for line in lines if line.startswith('=====')][-5:],'tail':lines[-5:]}))
path=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution/runs/KR12-14-0691/results.json')
data=json.loads(path.read_bytes())
print(json.dumps({'KR12_result_keys':list(data),'rows_type':type(data.get('results')).__name__}))
rows=data.get('results')
if isinstance(rows,list):
    for row in rows:
        print(json.dumps({'row_keys':list(row),'id':row.get('id'),'status':row.get('status'),'failures':row.get('actual_failure_signatures',row.get('failures',[]))},ensure_ascii=True))
