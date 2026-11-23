"""Save bounded source-only evidence and commit the eight leased S12 files."""
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

root=Path(__file__).resolve().parents[1]
canonical=Path('C:/Users/NSDAA/CRYPTO')
evidence=canonical/'.cache/integration/p5-closure-20261123/s12-config'
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True,text=True,encoding='utf-8',env=env).stdout.strip()
allowed={
'src/trader/risk/paper_config.py','src/trader/admin/ctl/virtual_account.py','src/trader/risk/memory_store.py',
'tests/unit/ctl/test_paper_config_wiring.py','tests/unit/ctl/test_paper_fee_wiring.py',
'tests/unit/risk/test_paper_config_source.py','tests/unit/ctl/test_native_risk_config_source.py',
'tests/unit/ctl/test_virtual_account_wiring.py',
}
assert git('branch','--show-current')=='codex/p5-waveb-store-20261123'
base=git('rev-parse','HEAD')
assert base.startswith('dc86eae0f9')
assert git('merge-base','--is-ancestor','a351fc12cd','HEAD')==''
assert not git('diff','--cached','--name-only')
assert set(git('diff','--name-only').splitlines())==allowed
git('diff','--check')
def defs(text):
    out={}
    def walk(nodes,prefix=''):
        for n in nodes:
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):out[prefix+n.name]=ast.dump(n,include_attributes=False)
            if isinstance(n,ast.ClassDef):walk(n.body,prefix+n.name+'.')
    walk(ast.parse(text).body);return out
records=[]
for name in sorted(allowed):
    raw=(root/name).read_bytes();text=raw.decode('utf-8');before=defs(git('show',f'HEAD:{name}'));after=defs(text)
    records.append({'path':name,'sha256':hashlib.sha256(raw).hexdigest(),'ast_parsed':True,
        'unchanged_common':sorted(k for k in before.keys()&after.keys() if before[k]==after[k]),
        'changed_common':sorted(k for k in before.keys()&after.keys() if before[k]!=after[k]),
        'removed':sorted(before.keys()-after.keys()),'added':sorted(after.keys()-before.keys())})
source=(root/'src/trader/risk/paper_config.py').read_text(encoding='utf-8')
assert all(token not in source for token in ('__code__','__globals__','__closure__','__mro__','_CoreGuards','_OwnerDispatch','_NativeStorage','_NativeIdentityLink','_RiskSlotSnapshot','_CONFIGURATION_WORK_SEAL','_CONFIGURATION_COMMIT_SEAL','_CONFIGURATION_RESULT_SEAL'))
t=ast.parse((root/'src/trader/admin/ctl/virtual_account.py').read_text(encoding='utf-8'))
table=next(n for n in t.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='_NATIVE_METHOD_NAMES')
assert all(isinstance(row,ast.Starred) or isinstance(row,ast.Tuple) and len(row.elts)==2 for row in table.value.elts)
# The retained configuration Source ABI is checked against actual declarations without imports.
interface=next(n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name=='_NativeConfigurationSource')
producer=next(n for n in ast.parse((root/'src/trader/sys/service/paper_configuration.py').read_text(encoding='utf-8')).body if isinstance(n,ast.ClassDef) and n.name=='NativePaperConfiguration')
assert {n.name for n in interface.body if isinstance(n,ast.FunctionDef)} <= {n.name for n in producer.body if isinstance(n,ast.FunctionDef)}
# Every file has a successful latest source preparation pass; runtime is deliberately unrun.
latest={}
reports=sorted((root/'.cache/s12-static').glob('*.json'))
for report in reports:
    for item in json.loads(report.read_text(encoding='utf-8')):latest[item['path']]=(report.name,item)
assert allowed<=latest.keys()
assert all(latest[name][1]['exit']==0 and not latest[name][1]['issues'] for name in allowed)
evidence.mkdir(parents=True,exist_ok=True)
proof={'utc':datetime.now(timezone.utc).isoformat(),'base':base,'pinned_carrier':'a351fc12cd','branch':git('branch','--show-current'),
  'scope':'SOURCE_PREPARATION_ONLY_NOT_RUNTIME_OR_PHASE_QUALIFICATION','files':records,
  'static':{'ast_8':True,'ruff_latest_8':True,'format_latest_8':True,'diff_check':True,'metadata_row_grammar':True,'native_configuration_source_api_names_resolve':True,'reports':{name:latest[name][0] for name in sorted(allowed)}},
  'runtime':'UNRUN_PENDING_ROOT_S16_S17_LINUX_INTEGRATION',
  'real_preserved':['ACTIVE and sticky CLOSED states','fee selection/Decimal representation and complete risk/limit/control content equality','one-shot initial source binding and attempt token','actual genesis/clock/source owner association','registration and financial/book/token CAS','clock bracket/selected sample/projection/final plan/uncertainty signing cap','per-Task durable read record/epoch/absolute deadline and financial coordinate','durable record raw bytes and physical FULL verification','actual Work/Task/once-arm/deadline/resource ownership and physical retirement','close/failure accounting with retained physical debt'],
  'compatibility':['_NATIVE_PAPER_ACCOUNT_KEYS is a plain function used by ctl market_source; origin-definition tuple removed','_original_fee_check_body test helper returns normal actual fee method until Root retires its two S16 caller tests','empty tuple cells preserve internal fee/risk association call shape; Guard association is (active,None,()) matching S16','_issue_native_configuration_commit/result remain plain constructor functions for existing real Store callers, with no seals'],
  'integration_required':['merge CORE S16 paper_guard before runtime: it removes deleted config metadata imports and guard-auth binder producer','CORE/Root removes remaining whole virtual _GuardNative* private imports and old global/method/ordering census before qualifying; no placeholder aliases','Root HANDOFF/ledger in integration commit, architecture checks on all changed dependency inputs','current final integrated source x86/router gates, real mutations/review/merge/release/deploy remain pending'],
  'test_changes':['40 donor-only tests/helpers retired across five leased files, including same-subject newer in-process DATA-tamper cases','MIXED native-finalizer test now checks actual preparation error, exact error propagation, ended producer, retained genesis, cleared attempt and borrowed transport lifetime','genuine read-copy winner test keeps actual winner; sticky-close returns unavailable, unrelated Root movement retains unchanged configured facts','actual finalized producer still yields historical ACTIVE fee model without metadata-link assertions'],
  'preparation_refusals':['source-only Ruff caught removed-field callback/name leftovers; fixed before delivery, all failed reports retained','static dependency inspection found removed metadata row classes leaving two 1-tuples; automatic row-arity guard added to transformation before any runtime/import','S11/S12 normal sync attempts returned LOCK_HELD; no lock/ACL bypass']}
tools=evidence/'tools';tools.mkdir(exist_ok=True)
for script in root.glob('.cache/s12_*.py'):shutil.copyfile(script,tools/script.name)
static=evidence/'static';static.mkdir(exist_ok=True)
for report in reports:shutil.copyfile(report,static/report.name)
(evidence/'source-preparation.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
git('add','--',*sorted(allowed))
git('commit','-m','refactor(p5): simplify configuration composition and owned fee dispatch')
head=git('rev-parse','HEAD')
git('push','origin','codex/p5-waveb-store-20261123')
assert not git('status','--porcelain')
proof.update({'head':head,'pushed':True,'tracked_clean':True})
(evidence/'source-preparation.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps({'head':head,'base':base,'paths':len(allowed),'summary':git('diff','--shortstat',f'{base}..{head}'),'evidence':str(evidence),'runtime':proof['runtime']},indent=2))
