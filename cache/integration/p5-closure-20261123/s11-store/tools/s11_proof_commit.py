"""Record source-only S11 evidence and commit only the explicitly leased paths."""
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
evidence=canonical/'.cache/integration/p5-closure-20261123/s11-store'
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True,text=True,encoding='utf-8',env=env).stdout.strip()
allowed={
'src/trader/store/repos/paper.py','src/trader/store/repos/paper_risk.py',
'src/trader/store/repos/paper_protection.py','src/trader/store/repos/risk_publication.py',
'src/trader/store/repos/order_machine.py','src/trader/store/repos/configuration.py',
'src/trader/sys/service/paper_recovery.py',
'tests/unit/store/test_native_paper_flat_root.py','tests/unit/store/test_paper_primary_effect_completion_v2_full.py',
'tests/unit/store/test_paper_primary_effect_index.py','tests/unit/service/test_native_paper_operating_recovery.py',
'tests/unit/service/test_native_paper_initial_port_custody.py','tests/unit/service/test_native_paper_nonflat_recovery.py',
}
assert git('branch','--show-current')=='codex/p5-waveb-store-20261123'
changed=set(git('diff','--name-only').splitlines())
assert changed==allowed,(changed-allowed,allowed-changed)
assert not git('diff','--cached','--name-only')
git('diff','--check')
base=git('rev-parse','HEAD'); assert base=='c4f83c7a5adfa671351d35ab622e39b2248740e2'
def definitions(text):
    result={}
    def walk(nodes,prefix=''):
        for n in nodes:
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
                result[prefix+n.name]=ast.dump(n,include_attributes=False)
            elif isinstance(n,ast.ClassDef):walk(n.body,prefix+n.name+'.')
    walk(ast.parse(text).body); return result
records=[]
for name in sorted(changed):
    old=git('show',f'HEAD:{name}')
    before=definitions(old)
    path=root/name
    if not path.exists():
        records.append({'path':name,'deleted':True,'retired':sorted(before)}); continue
    raw=path.read_bytes(); text=raw.decode('utf-8'); after=definitions(text)
    records.append({'path':name,'sha256':hashlib.sha256(raw).hexdigest(),'ast_parsed':True,
       'unchanged_common':sorted(key for key in before.keys()&after.keys() if before[key]==after[key]),
       'changed_common':sorted(key for key in before.keys()&after.keys() if before[key]!=after[key]),
       'removed':sorted(before.keys()-after.keys()),'added':sorted(after.keys()-before.keys())})
source_names=[name for name in changed if name.startswith('src/')]
assert all(not any(token in (root/name).read_text(encoding='utf-8') for token in ('__code__','__globals__','__closure__','__mro__','native_method_matches','_getframe','type.__setattr__')) for name in source_names)
# Contract inspection without importing Linux-only modules.
pfs=ast.parse((root/'src/trader/sys/service/paper_financial_source.py').read_text(encoding='utf-8'))
pfs_kind=next(n for n in pfs.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperFinancialSource')
available={n.name for n in pfs_kind.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
paper=ast.parse((root/'src/trader/store/repos/paper.py').read_text(encoding='utf-8'))
interface=next(n for n in paper.body if isinstance(n,ast.ClassDef) and n.name=='_NativeFlatSource')
missing_source_api=sorted({n.name for n in interface.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}-available)
assert missing_source_api==['protection_delivery_lent'],missing_source_api
static=json.loads((root/'.cache/s11_static.json').read_text(encoding='utf-8'))
assert all(row['exit']==0 and not row['issues'] for row in static)
proof={'utc':datetime.now(timezone.utc).isoformat(),'base':base,'branch':git('branch','--show-current'),
  'scope':'SOURCE_PREPARATION_ONLY_NOT_RUNTIME_OR_PHASE_QUALIFICATION','files':records,
  'static':{'ast':True,'ruff_11':True,'format_11':True,'diff_check':True,'source_api_missing':missing_source_api},
  'runtime':'UNRUN_PENDING_ROOT_LINUX_INTEGRATION',
  'real_preserved':['physical FULL/COMMIT debt until accounting/install/reap','same-writer locks/backend ownership','financial predecessor/CAS/audit joins','query same-FULL physical event, audit, tail, Saved, plan and budget checks','post-FULL error accounting before propagation','replay EMPTY/REPLAYING/COMPLETE/UNTRUSTED and explicit current event','configuration row/audit/head/data_version/schema_version checks','unknown recovery math and inventory refusals','VEN1 require_binance_segment in joined census'],
  'compatibility':['Store _DECLARE_NATIVE_FLAT_SOURCE is no-op until S17 Source EOF removal','Store _NATIVE_FLAT_HISTORY/_CHECK_HISTORY plain callable aliases for existing real Source reads','_native_economic_source_for returns direct Source plus plain finite adapter-call map','recovery _NATIVE_OPERATING_RECOVERY_COMPLETION plain data/callables; cut-origin check is no-op until Source consumer cleanup','configuration three _PAPER_PROFILE aliases retained until delivered S13 merges'],
  'integration_required':['merge CORE S09 lazy plain issuer table; Store no longer creates _NATIVE_PAPER_ISSUER','Root trace/add existing missing protection_delivery_lent producer forwarding through actual retained delivery loan; no guessed default','Root retire fresh_bootstrap test_actual_retained_once_open_rejects_unissued_source_and_creates_no_gr1 and its TrapSource import after donor-only flat-root file removal','Root retire donor-only system_journal/protection/query_lifecycle cases and change source-error injection to capture_source','Root ledger/HANDOFF in integration commit','current-main integration and all authoritative gates/review/mutations remain pending'],
  'preparation_refusals':['initial source transformation string selector stopped before writes; corrected measured indentation','test-retirement helper min(singleint) stopped after two exact donor-file deletions; corrected list form then completed source-only','direct Ruff filesystem pass hit EACCES on rewritten paths; no absence inference/ACL change; stdin pass used same source bytes','first stdin Ruff found uppercase compatibility name, redundant return local and leftover issuer; corrected before final static pass']}
evidence.mkdir(parents=True,exist_ok=True)
(evidence/'source-preparation.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
shutil.copyfile(root/'.cache/s11_static.json',evidence/'static.json')
tools=evidence/'tools';tools.mkdir(exist_ok=True)
for script in root.glob('.cache/s11_*.py'):shutil.copyfile(script,tools/script.name)
git('add','--',*sorted(changed))
git('commit','-m','refactor(p5): simplify Store PAPER ports and same-FULL query completion')
head=git('rev-parse','HEAD')
git('push','origin','codex/p5-waveb-store-20261123')
assert not git('status','--porcelain')
proof['head']=head;proof['pushed']=True;proof['tracked_clean']=True
(evidence/'source-preparation.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps({'head':head,'files':len(changed),'evidence':str(evidence),'runtime':proof['runtime'],'numstat':git('diff','--shortstat',f'{base}..{head}')},indent=2))
