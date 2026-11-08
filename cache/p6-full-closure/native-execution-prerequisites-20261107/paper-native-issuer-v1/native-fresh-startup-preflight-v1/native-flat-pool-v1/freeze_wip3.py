"""Static source/input proof, not runtime acceptance. Fails before tracked writes."""
import ast
import copy
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
import sys
from types import ModuleType
from typing import Any

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q = Path(__file__).parent
BASE = '7403be415c545797adbf71063901e4ee6bdb9306'
def git(*args):
    return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
def sha(raw): return hashlib.sha256(raw).hexdigest()
def dump(n): return ast.dump(n,include_attributes=False)
def inventory(raw):
    result={}
    def walk(body,prefix=''):
        for n in body:
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
                result[prefix+n.name]=dump(n)
            elif isinstance(n,ast.ClassDef):
                walk(n.body,prefix+n.name+'.')
    walk(ast.parse(raw.decode('utf-8')).body)
    return result
assert git('rev-parse','HEAD').decode().strip() == BASE
git('diff','--check')
allowed={
 'src/trader/adapters/paper/venue.py':{'PaperVenue._genesis'},
 'src/trader/store/repos/paper.py':{'PaperRepository.__init__','PaperRepository.commit'},
 'src/trader/store/runtime.py':set(),
 'src/trader/sys/service/paper_runtime.py':{'NativePaperRuntime.start','NativePaperRuntime._retire'},
}
inverse=[]
for path,changed in allowed.items():
    before=git('show',BASE+':'+path); after=(W/path).read_bytes()
    old,new=inventory(before),inventory(after)
    actual={name for name,node in old.items() if new.get(name)!=node}
    assert actual==changed,(path,actual,changed)
    inverse.append({'path':path,'before_sha256':sha(before),'after_sha256':sha(after),
                    'old_methods_exact':len(old)-len(actual),'changed_original_nodes':sorted(actual),
                    'new_nodes':sorted(set(new)-set(old))})
old_tests=json.loads((Q/'OLD_TESTS.json').read_text(encoding='utf-8'))
old_count=0
byte_exact_count=0
for item in old_tests['files']:
    raw=(W/item['path']).read_bytes()
    if item['path']=='tests/unit/service/test_paper_profiles.py':
        old,new=inventory((Q/item['snapshot']).read_bytes()),inventory(raw)
        assert all(new.get(name)==node for name,node in old.items()),item['path']
    else:
        assert sha(raw)==item['sha256'],item['path']
        byte_exact_count+=1
    old_count+=len(item['top_level_nodes'])
codec=['src/trader/sys/service/paper_configuration.py',
       'src/trader/sys/service/paper_profiles.py','tests/unit/service/test_paper_profiles.py']
for path in codec:
    assert (W/path).read_bytes()==git('show','78ca314b7dd132216f29824f29e3ff320c4a9e54:'+path),path
tests=['tests/unit/sim/test_native_allocation.py','tests/unit/paper/test_native_flat_pool.py',
       'tests/unit/service/test_native_paper_financial_source.py',
       'tests/unit/service/test_native_paper_fresh_bootstrap.py',
       'tests/unit/store/test_native_paper_flat_root.py']
counts=[]
for path in tests:
    tree=ast.parse((W/path).read_text(encoding='utf-8')); count=0; selectors=[]
    for node in tree.body:
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) or not node.name.startswith('test_'):
            continue
        mult=1
        for deco in node.decorator_list:
            if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize':
                names=ast.literal_eval(deco.args[0])
                assert isinstance(names,str) and 'request' not in [n.strip() for n in names.split(',')]
                mult*=len(ast.literal_eval(deco.args[1]))
        count+=mult; selectors.append({'selector':path+'::'+node.name,'cases':mult})
    counts.append({'path':path,'sha256':sha((W/path).read_bytes()),'cases':count,'selectors':selectors})
assert sum(row['cases'] for row in counts)==22

# Same exact gate function, metadata only, now rejects the same donated tuple.
store_raw=(W/'src/trader/store/repos/paper.py').read_bytes()
tree=ast.parse(store_raw.decode('utf-8'))
gate=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_native_flat_source_ports')
cap=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='_NativeFlatSourcePorts')
unit=ast.Module(body=[ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0),copy.deepcopy(cap),copy.deepcopy(gate)],type_ignores=[])
ns={'sys':sys,'Any':Any,'RepositoryError':ValueError}
exec(compile(ast.fix_missing_locations(unit),'EXACT_AST_METADATA_ONLY','exec'),ns)
ns['_NATIVE_FLAT_PORTS_KIND']=ns['_NativeFlatSourcePorts']
class Donated: pass
calls=[]
ports=(Donated,lambda value:calls.append('checker'),lambda value,policy:calls.append('policy'),())
name='trader.sys.service.paper_financial_source'; previous=sys.modules.get(name)
module=ModuleType(name); module._NATIVE_FLAT_SOURCE_PORTS=ports; sys.modules[name]=module
try:
    try: ns['_native_flat_source_ports'](Donated(),object())
    except ValueError as failure: refusal=str(failure)
    else: raise AssertionError('donated tuple still accepted')
finally:
    if previous is None: del sys.modules[name]
    else: sys.modules[name]=previous
assert calls==[] and refusal=='PAPER_NATIVE_FLAT_CLOSED_SOURCE_REQUIRED'
metadata={'scope':'EXACT_AST_METADATA_ONLY_NO_TARGET_IMPORT_NO_SQL_NO_NATIVE',
          'source_sha256':sha(store_raw),'gate_ast_sha256':sha(dump(gate).encode()),
          'original_cause_sha256':sha((Q/'PORTS_TUPLE_CAUSE.json').read_bytes()),
          'donated_callbacks':calls,'refusal':refusal}
(Q/'PORTS_TUPLE_REMEDY_METADATA.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
statics=json.loads((Q/'WIP3_STATIC.json').read_text(encoding='utf-8'))
assert [row['label'] for row in statics]==['ruff','format','mypy'] and all(row['exit_code']==0 for row in statics)
all_paths=list(allowed)+['src/trader/sys/service/paper_financial_source.py']+tests+['AGENTS.md']
proof={'utc':datetime.now(timezone.utc).isoformat(),'base':BASE,'status':'WIP3_SOURCE_STATIC_ONLY_NOT_READY_NOT_NATIVE',
       'source_inverse':inverse,'old_tests_byte_exact':byte_exact_count,'old_nodes_exact':old_count,
       'old_profile_exception':'Original nodes exact; whole profile module exact accepted78 including new mixed-codec causal case, Root native31 qualifies that addition',
       'profile31_exact_source':codec,'profile31_receipt':'Root actual ARM31PASS clean8b50759; original490cRED1/29UNRUN historical',
       'new_cases':counts,'new_total':22,'new_native':'ALL22_UNRUN',
       'statics':statics,'metadata_diagnostic':metadata,
       'files':[{'path':p,'sha256':sha((W/p).read_bytes())} for p in dict.fromkeys(all_paths)],
       'lease':'ROOT_NATIVE_FLAT_SOURCE_LEASE.json aa7cfd221ca18dbf08423b80443807caf2888470339fccfaee1b07b3428f6f85 +helper extension14a5 +Root exact generation alias release',
       'safety':['actual closed completed Source registry; finite canonical original capsule; no caller type/callback registration',
                 'same actual once-open Store/Paper/config/profile/Core generation/SystemClock',
                 'actual funding cut BEFORE original Runtime-owned Venue GENESIS transition',
                 'actual original Source Task -> same Writer read witness -> unchanged FULL/accounting -> post check outside FULL',
                 'same existing retained worker waits SAME runtime loop coroutine; observer cancellation never cancels physical work',
                 'legacy original math/booking/financial paths preserved; no CoreWriter wait inside Paper FULL'],
       'open':['Root funding genuine fullwire clock positive is ACTUAL RED, owner measuring cause; no invented samples or healthy Source fixture',
               'healthy fresh Source/GR1 positive and actual current/cancel/close/foreign-source/FULL controls must be authored on genuine facts',
               'ENTRY/native actor-reservation-current conversion and final nativePaperClock composition remain Root owned HELD',
               'new22 focused native/default PG/affected architecture/H1-H5 input qualification/integrated source review/whole gates/main merge/deploy/whole5/6'],
       'preparation_failures':['initial Ruff style/unused/regex errors and mypy annotation/refinement errors retained in logs; no native launched or acceptance inferred',
                               'guarded apply_patch anchor mismatches wrote nothing and were corrected from exact current source',
                               'initial freeze stopped on known profile codec78 test addition relative490; corrected proof to qualify original nodes+accepted78 whole bytes, no source edit or false byte-exact13 claim'],
       'sync':'normal6459 LOCK_HELD; no override/duplicate; shared inbox once NOTHING NEW, never ACK/seed'}
(Q/'WIP3_SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps({'status':proof['status'],'proof_sha256':sha((Q/'WIP3_SOURCE_PROOF.json').read_bytes()),
                  'old_tests':len(old_tests['files']),'old_nodes':old_count,'new_unrun':22,'inverse':inverse},indent=2))
