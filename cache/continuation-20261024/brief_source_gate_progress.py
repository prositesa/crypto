from pathlib import Path
import json
base=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70/source/.cache/linux-gate/P4-H4-V1/run-0001')
for name in ['tools.log','pytest-A.log','pytest-B.log']:
    path=base/name
    if not path.exists():continue
    size=path.stat().st_size
    with path.open('rb') as stream:
        stream.seek(max(0,size-2500));tail=stream.read().decode('utf-8',errors='replace')
    print(json.dumps({'name':name,'bytes':size,'tail':tail[-1200:]},ensure_ascii=True))
