from pathlib import Path
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-system-settings';Q=Path(__file__).parent
HEAD='8b37924ea4c41034719f280aa8c8836af85662c9'
assert subprocess.run(['git','rev-parse','HEAD'],cwd=W,check=True,capture_output=True).stdout.decode().strip()==HEAD
files=['tests/unit/service/test_native_paper_system_journal.py','tests/unit/service/test_native_paper_system_settings.py']
v={'head':HEAD,'native':0,'grade':'AST_SELECTOR_PREPARATION_ONLY_REVIEW_AND_CURRENT_PG_REQUIRED','first':'tests/unit/service/test_native_paper_system_journal.py::test_genuine_manual_p4_system_setting_publishes_full_and_original_outcome_once','files':[],'open':['Root samebatch closure/currentPG','actual genuinepositive first after collection-only RED','bootstrap source-only concern unreached','default/fullfinaltrain']}
for rel in files:
 raw=(W/rel).read_bytes();tree=ast.parse(raw.decode('utf-8'));entries=[]
 for n in tree.body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_'):
   count=1
   for d in n.decorator_list:
    if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
     names=ast.literal_eval(d.args[0]).replace(' ','').split(',');assert 'request' not in names
     assert isinstance(d.args[1],(ast.List,ast.Tuple)),(rel,n.name)
     count*=len(d.args[1].elts)
   entries.append({'selector':f'{rel}::{n.name}','literal_cases':count})
 v['files'].append({'path':rel,'sha256':hashlib.sha256(raw).hexdigest(),'literal_cases':sum(x['literal_cases'] for x in entries),'entries':entries})
v['total_literal_cases']=sum(f['literal_cases'] for f in v['files']);assert v['total_literal_cases']==69,v['total_literal_cases']
assert v['first'] in [entry['selector'] for f in v['files'] for entry in f['entries']]
raw=(json.dumps(v,indent=2)+'\n').encode();(Q/'NATIVE_SCOPE_8B.json').write_bytes(raw);print(json.dumps({'sha256':hashlib.sha256(raw).hexdigest(),'cases':v['total_literal_cases'],'files':[(f['path'],f['literal_cases']) for f in v['files']]}))
