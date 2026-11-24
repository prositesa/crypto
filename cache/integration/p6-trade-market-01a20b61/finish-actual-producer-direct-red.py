from pathlib import Path
import json,subprocess
canon=Path('C:/Users/NSDAA/CRYPTO');area=canon/'.cache/integration/p6-trade-market-01a20b61';source=json.loads((area/'actual-producer-direct-source.json').read_text(encoding='utf-8'));meta=canon/'.cache/integration/diagnostics'/source['label'];frozen=Path(source['frozen'])
summary=list((frozen/'.cache/linux-gate'/source['label']).glob('run-*/summary.json'))
if len(summary)!=1: raise RuntimeError('Exact terminal summary required')
s=json.loads(summary[0].read_text(encoding='utf-8'));report=s['steps']['pytest-B']['report']
if s['head']!=source['head'] or s['verdict']!='RED' or report['outcomes']!={'failed':10,'passed':578}: raise RuntimeError('Inspect actual direct outcomes')
(meta/'failure-inventory.json').write_text(json.dumps({'head':source['head'],'diagnostic_only':True,'outcomes':report['outcomes'],'failures':report['failures'],'runner_findings':11,'real_failed_cases':10,'source_fix_not_inferred':True},indent=2)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/finish_diagnostic.py'),source['label'],str(frozen),source['head'],source['remote_ref'],'p6-trade-market-01a20b61','--exit','1','--remove'],check=True,encoding='utf-8')
