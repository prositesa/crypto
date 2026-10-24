from pathlib import Path
import json
import xml.etree.ElementTree as ET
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
run=path.parent
rows=data.get('results')
if isinstance(rows,list):
    for row in rows:
        value=row['junit_file'];path=Path(value if isinstance(value,str) else value['path'])
        if not path.is_absolute():path=run/path
        cases=[]
        for case in ET.parse(path).getroot().iter('testcase'):
            for failure in case.findall('failure'):
                lines=(failure.text or '').splitlines()
                cases.append({'case':case.attrib.get('name'),'error_type':failure.attrib.get('type'),'actual_E_lines':[line[:300] for line in lines if line.startswith('E ') and ('AssertionError' in line or line.startswith('E       assert'))][:2]})
        print(json.dumps({'id':row['id'],'status':row['status'],'failures':cases},ensure_ascii=True))
