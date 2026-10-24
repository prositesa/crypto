from pathlib import Path
import json
import hashlib

root=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
archive=root/'linux-archives/P4-CLOSE-97E'
result=json.loads((archive/'gate-P4-CLOSE-V1-result.json').read_text(encoding='utf-8'))
log=archive/'gate-P4-CLOSE-V1.log'
assert result['exit']==0 and result['source_unchanged'] is True
assert hashlib.sha256(log.read_bytes()).hexdigest()==result['log_sha256']
rows=[json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in log.read_text(encoding='utf-8').splitlines() if line.startswith('LINUX-GATE-RESULT ')]
out=[]
for row in rows:
 steps={}
 for name,value in row.get('steps',{}).items():
  report=value.get('report',{})
  steps[name]={'exit':value.get('exit'),'seconds':value.get('seconds')}
  if report:steps[name].update({'outcomes':report.get('outcomes'),'failures':[item.get('nodeid',item) if isinstance(item,dict) else item for item in report.get('failures',[])],'skips':report.get('skips')})
 out.append({'machine':row.get('machine'),'python':row.get('python'),'max_rss_kib':row.get('max_rss_kib'),'steps':steps})
print(json.dumps({'wrapper':result,'native_legs':out,'tail':log.read_text(encoding='utf-8')[-1800:]}),flush=True)
