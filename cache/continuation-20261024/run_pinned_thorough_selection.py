"""One immutable focused Linux run, with actual 10k statistics for new OP4 only."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO').resolve();archive=Path(sys.argv[1]).resolve();label=sys.argv[2]
plan_path=Path(sys.argv[3]).resolve();expected_plan_sha=sys.argv[4]
assert archive.is_relative_to(root/'.cache/continuation-20261024/linux-archives')
assert plan_path.is_relative_to(root/'.cache/continuation-20261024')
assert label.replace('-','').isalnum()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(plan_path)==expected_plan_sha
plan=json.loads(plan_path.read_text(encoding='utf-8'));nodes=plan['new_properties'];tests=plan['selectors']
assert plan['hypothesis_profile']=='thorough' and plan['required_generated_passing_per_property']==10000
assert len(nodes)==len(set(nodes))==2 and len(tests)==len(set(tests))==7
assert all(n.startswith('tests/unit/execution/test_oms_properties.py::test_') for n in nodes)
assert all(t.startswith('tests/') and not any(c in t for c in ['\n','\r',' ']) for t in tests)
manifest_path=archive/'manifest.json';manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
source=archive/'source';pins=manifest['files']
def unchanged():return all((source/name).is_file() and sha(source/name)==digest for name,digest in pins.items())
assert unchanged() and all((source/t.split('::')[0]).is_file() for t in tests)
out=archive/label;out.mkdir()
assert not (source/'.cache/linux-gate'/label).exists()
command=[sys.executable,'-I',str(source/'scripts/linux_gate.py'),'pytest','--leg','B','--label',label,'--','--hypothesis-profile=thorough','--hypothesis-show-statistics',*tests]
launch={'head':manifest['head'],'manifest_sha256':sha(manifest_path),'source_files':len(pins),'plan_sha256':sha(plan_path),'command':command,'official_gate_sha256':pins['scripts/linux_gate.py'],'automatic_retries':0,'timeout':'unchanged official gate'}
(out/'launch.json').write_text(json.dumps(launch,indent=2),encoding='utf-8',newline='\n')
with (out/'run.log').open('x',encoding='utf-8') as stream:
 process=subprocess.Popen(command,cwd=source,stdout=stream,stderr=subprocess.STDOUT)
 (out/'process.json').write_text(json.dumps({'pid':process.pid,**launch},indent=2),encoding='utf-8',newline='\n')
 print(json.dumps({'event':'STARTED','head':manifest['head'],'pid':process.pid,'selected':len(tests),'new_properties':len(nodes)}),flush=True)
 code=process.wait()
raw=(out/'run.log').read_text(encoding='utf-8')
result={'head':manifest['head'],'exit':code,'source_files':len(pins),'source_unchanged':unchanged(),'log_sha256':sha(out/'run.log'),'properties':[],'automatic_retries':0,'full_phase_acceptance':False,'status':'INCOMPLETE_OR_RED'}
native_lines=[x.removeprefix('LINUX-GATE-RESULT ') for x in raw.splitlines() if x.startswith('LINUX-GATE-RESULT ')]
if len(native_lines)==1:
 native=json.loads(native_lines[0]);report=native.get('steps',{}).get('pytest-B',{}).get('report',{})
 result['native']=native
 for node in nodes:
  statistic={'node':node,'generate':None,'max_examples_10000_stop':False}
  matches=list(re.finditer(r'(?m)^'+re.escape(node)+r':\s*$',raw))
  if len(matches)==1:
   block=raw[matches[0].end():]
   block=re.split(r'(?m)^tests/[^\n]+::[^\n]+:\s*$',block,maxsplit=1)[0].split('LINUX-GATE-RESULT',1)[0]
   generation=re.search(r'(?ms)^  - during generate phase[^\n]*\n(.*?)(?=^  - |\Z)',block)
   counts=None if generation is None else re.search(r'(\d+) passing, (\d+) failing, and (\d+) invalid test cases',generation.group(1))
   if counts:statistic.update(generate=[int(v) for v in counts.groups()],max_examples_10000_stop='Stopped because settings.max_examples=10000' in block,raw_text=block)
  result['properties'].append(statistic)
 outcomes=report.get('outcomes',{})
 native_ok=(code==0 and result['source_unchanged'] and native.get('machine')=='x86_64' and native.get('python')=='3.14.8' and report.get('exit_status')==0 and set(outcomes)=={'passed'} and outcomes['passed']>0 and report.get('deselected')==0 and report.get('failures')==[] and report.get('skips')=={})
 property_ok=all(p['generate'] is not None and p['generate'][:2]==[10000,0] and p['max_examples_10000_stop'] for p in result['properties'])
 if native_ok and property_ok:result['status']='FOCUSED_AND_NEW_OP4_TWO_10000_GREEN'
 elif native_ok:result['status']='NATIVE_PASS_STATISTICS_INCOMPLETE'
(out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'head':result['head'],'exit':code,'status':result['status'],'source_unchanged':result['source_unchanged'],'report':result.get('native',{}).get('steps',{}).get('pytest-B',{}).get('report'),'properties':[{k:p[k] for k in ['node','generate','max_examples_10000_stop']} for p in result['properties']]}),flush=True)
print(raw[-4000:])
raise SystemExit(0 if result['status']=='FOCUSED_AND_NEW_OP4_TWO_10000_GREEN' else (code or 3))
