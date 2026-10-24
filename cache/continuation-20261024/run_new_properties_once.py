"""Run exactly named new properties once through the unchanged native Linux gate."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO').resolve()
archive=Path(sys.argv[1]).resolve();label=sys.argv[2];nodes=sys.argv[3:]
assert archive.is_relative_to(root/'.cache/continuation-20261024/linux-archives')
assert label.replace('-','').isalnum() and len(nodes)==len(set(nodes))==2
assert all(n.startswith('tests/unit/execution/test_oms_properties.py::test_') for n in nodes)
manifest_path=archive/'manifest.json';manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
source=archive/'source';pins=manifest['files']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def unchanged():return all((source/p).is_file() and sha(source/p)==digest for p,digest in pins.items())
assert unchanged()
out=archive/label;out.mkdir()
launch={'head':manifest['head'],'manifest_sha256':sha(manifest_path),'source_files':len(pins),'nodes':nodes,'profile':'thorough','expected_valid_per_property':10000,'automatic_retries':0,'official_gate_sha256':pins['scripts/linux_gate.py'],'timeout':'unchanged official gate'}
(out/'launch.json').write_text(json.dumps(launch,indent=2),encoding='utf-8',newline='\n')
results=[]
for index,node in enumerate(nodes,1):
 job=out/f'P{index:02d}';job.mkdir();joblabel=label+f'-P{index:02d}'
 assert (source/node.split('::')[0]).is_file()
 assert not (source/'.cache/linux-gate'/joblabel).exists()
 assert unchanged()
 command=[sys.executable,'-I',str(source/'scripts/linux_gate.py'),'pytest','--leg','B','--label',joblabel,'--','--hypothesis-profile=thorough','--hypothesis-show-statistics',node]
 (job/'selection.json').write_text(json.dumps({'head':manifest['head'],'node':node,'command':command},indent=2),encoding='utf-8',newline='\n')
 with (job/'run.log').open('x',encoding='utf-8') as stream:
  process=subprocess.Popen(command,cwd=source,stdout=stream,stderr=subprocess.STDOUT)
  (job/'process.json').write_text(json.dumps({'pid':process.pid,'command':command},indent=2),encoding='utf-8',newline='\n')
  print(json.dumps({'event':'STARTED','index':index,'node':node,'pid':process.pid}),flush=True)
  code=process.wait()
 raw=(job/'run.log').read_text(encoding='utf-8')
 result={'head':manifest['head'],'node':node,'exit':code,'source_unchanged':unchanged(),'log_sha256':sha(job/'run.log'),'statistics':None,'status':'INCOMPLETE_OR_RED'}
 native_lines=[x.removeprefix('LINUX-GATE-RESULT ') for x in raw.splitlines() if x.startswith('LINUX-GATE-RESULT ')]
 if len(native_lines)==1:
  native=json.loads(native_lines[0]);report=native.get('steps',{}).get('pytest-B',{}).get('report',{})
  result['native_runtime']={k:native.get(k) for k in ['machine','python']};result['report']=report
  matches=list(re.finditer(r'(?m)^'+re.escape(node)+r':\s*$',raw))
  if len(matches)==1:
   block=raw[matches[0].end():].split('LINUX-GATE-RESULT',1)[0]
   generation=re.search(r'(?ms)^  - during generate phase[^\n]*\n(.*?)(?=^  - |\Z)',block)
   count=None if generation is None else re.search(r'(\d+) passing, (\d+) failing, and (\d+) invalid test cases',generation.group(1))
   if count:result['statistics']={'generate':[int(v) for v in count.groups()],'max_examples_10000_stop':'Stopped because settings.max_examples=10000' in block,'raw_text':block}
  native_ok=(code==0 and result['source_unchanged'] and native.get('machine')=='x86_64' and native.get('python')=='3.14.8' and report.get('exit_status')==0 and report.get('outcomes')=={'passed':1} and report.get('deselected')==0 and report.get('failures')==[] and report.get('skips')=={})
  statistic=result['statistics']
  if native_ok and statistic and statistic['generate'][:2]==[10000,0] and statistic['max_examples_10000_stop']:result['status']='NATIVE_PROPERTY_10000_GREEN'
  elif native_ok:result['status']='NATIVE_PASS_STATISTICS_NOT_10000'
 (job/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
 results.append(result)
 print(json.dumps({'event':'TERMINAL','node':node,'exit':code,'status':result['status'],'statistics':None if result['statistics'] is None else result['statistics']['generate']}),flush=True)
final={'head':manifest['head'],'source_files':len(pins),'source_unchanged':unchanged(),'properties':results,'automatic_retries':0,'full_phase_acceptance':False}
green=all(r['status']=='NATIVE_PROPERTY_10000_GREEN' for r in results) and final['source_unchanged']
final['status']='NEW_TWO_THOROUGH_GREEN' if green else 'NEW_TWO_THOROUGH_INCOMPLETE_OR_RED'
(out/'result.json').write_text(json.dumps(final,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'status':final['status'],'head':manifest['head'],'properties':len(results)}),flush=True)
raise SystemExit(0 if green else 3)
