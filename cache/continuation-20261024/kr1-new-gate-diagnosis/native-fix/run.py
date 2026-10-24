import datetime,hashlib,importlib,json,os,subprocess,sys,xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');OUT=ROOT/'.cache/continuation-20261024/kr1-new-gate-diagnosis/native-fix'
mode=sys.argv[1];pins=json.loads((OUT/'stable-source-pins.json').read_text(encoding='utf-8')); nodes=json.loads((OUT/'selection.json').read_text(encoding='utf-8'))['nodes']
def hashes():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in pins}
before=hashes();assert before==pins
owned=['src/trader/adapters/base/transport/__init__.py','tests/unit/ctl/test_public_composition.py'];python=str(ROOT/'.venv/Scripts/python.exe')
commands={'ruff':[python,'-B','-m','ruff','check','--no-cache',*owned],'format':[python,'-B','-m','ruff','format','--check','--no-cache',*owned],'mypy':[python,'-B','-m','mypy','--strict',f'--cache-dir={OUT/"mypy-cache"}',*owned],'pytest':[python,'-B','-m','pytest','-q','-p','no:cacheprovider',f'--basetemp={OUT/"pytest-temp"}',f'--junitxml={OUT/"results.xml"}',*nodes]}
command=commands[mode];log=OUT/(mode+'.log');assert not log.exists(),log
started=datetime.datetime.now(datetime.timezone.utc).isoformat();env={**os.environ,'PYTHONPATH':str(ROOT/'src')+os.pathsep+str(ROOT)}
try:
 with log.open('w',encoding='utf-8') as stream:done=subprocess.run(command,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=180)
 code=done.returncode;status='COMPLETED'
except subprocess.TimeoutExpired:
 code=None;status='INFRA_TIMEOUT'
after=hashes();receipt={'mode':mode,'status':status,'command':command,'started_utc':started,'finished_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'exit_code':code,'source_pins_before':before,'source_pins_after':after,'sources_unchanged':before==after}
if mode=='pytest' and (OUT/'results.xml').exists():
 cases=[]
 for c in ET.parse(OUT/'results.xml').getroot().iter('testcase'):
  outcome=next((x for x in ['failure','error','skipped'] if c.find(x) is not None),'passed');cases.append({'identity':c.get('classname','')+'::'+c.get('name',''),'outcome':outcome})
 receipt['cases']=cases;receipt['distinct_cases']=len({c['identity'] for c in cases});receipt['outcomes']={s:sum(c['outcome']==s for c in cases) for s in ['passed','failure','error','skipped']}
(OUT/(mode+'-result.json')).write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:v for k,v in receipt.items() if k not in ['source_pins_before','source_pins_after','cases','command']}));print(log.read_text(encoding='utf-8')[-9000:]);raise SystemExit(0 if code==0 and before==after else 1)
