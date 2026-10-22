"""Review a visible duration-only policy proposal; this grants no actual exception."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import tomllib

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
dump=lambda n:ast.dump(n,include_attributes=False)
packet=here/'packet.json'; assert sha(packet)=='bc92858b08f5de583d13a4747d1884fc216118a564d0baa673a255e0d9b6065d'
p=load(packet)
manifest=here/p['evidence']['path']; assert sha(manifest)==p['evidence']['sha256']
entries=load(manifest); assert len(entries)==141
assert all(sha(here/n)==d for n,d in entries.items())
assert all(sha(here.parent/n)==d for n,d in p['external_grant_design_pins'].items())
for n,d in p['candidate6_pins'].items(): assert sha(here/'candidate'/n)==sha(here/p['frozen_snapshot']/n)==d
for n,d in p['actual4_preimages'].items(): assert sha(root/n)==sha(here/'preimages'/n)==d
for n in set(p['candidate6_pins'])-set(p['actual4_preimages']): assert not (root/n).exists()
clock='tests/architecture/rules/clock.py'; old=(here/'preimages'/clock).read_bytes(); new=(here/'candidate'/clock).read_bytes()
assert new.startswith(old)
tree=ast.parse(new); native=ast.parse((here/'candidate/src/trader_safebox/_duration.py').read_bytes())
native.body=native.body[1:]
literal=next(n.value.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_NATIVE_DURATION_SOURCE' for t in n.targets))
assert dump(native)==dump(ast.parse(literal))
calls=[n for n in ast.walk(native) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='time']
assert len(calls)==1 and calls[0].func.attr=='monotonic_ns' and not calls[0].args and not calls[0].keywords
trip='tests/architecture/test_tripwires.py'; oldtree=ast.parse((here/'preimages'/trip).read_bytes()); restored=ast.parse((here/'candidate'/trip).read_bytes())
restored.body=[n for n in restored.body if not isinstance(n,ast.FunctionDef) or n.name!='test_the_native_safebox_duration_exception_is_present_and_nonvacuous']
for n in restored.body:
    if isinstance(n,ast.ImportFrom) and n.module=='tests.architecture.rules.clock': n.names=[a for a in n.names if a.name not in {'NATIVE_DURATION_MODULE','scan_host_clock_with_duration_policy'}]
    if isinstance(n,ast.FunctionDef) and n.name=='test_no_host_clock_read_outside_the_clock_module':
        call=n.body[0].value; assert call.args[0].id=='scan_host_clock_with_duration_policy'
        call.args[0].id='scan_host_clock'
assert dump(restored)==dump(oldtree)
units='tests/unit/boundary/test_clock_rule.py'; oldtree=ast.parse((here/'preimages'/units).read_bytes()); restored=ast.parse((here/'candidate'/units).read_bytes())
oldfunctions={n.name for n in oldtree.body if isinstance(n,ast.FunctionDef)}
restored.body=[n for n in restored.body if not isinstance(n,ast.FunctionDef) or n.name in oldfunctions]
restored.body=[n for n in restored.body if not isinstance(n,ast.ImportFrom) or n.module!='tests.conftest']
for n in restored.body:
    if isinstance(n,ast.ImportFrom) and n.module=='tests.architecture.rules.clock': n.names=[a for a in n.names if a.name not in {'NATIVE_DURATION_MODULE','scan_host_clock_with_duration_policy'}]
assert dump(restored)==dump(oldtree)
config=tomllib.loads((here/'candidate/pyproject.toml').read_text(encoding='utf-8'))
assert config['tool']['ruff']['lint']['per-file-ignores'].pop('src/trader_safebox/_duration.py')==['TID251']
assert config==tomllib.loads((here/'preimages/pyproject.toml').read_text(encoding='utf-8'))
statics_path=here/p['final_statics']['path']; assert sha(statics_path)==p['final_statics']['sha256']=='571abf5f1924b521705c7b71828af57cec6e1c2a69a1e0a8bdc60a111a932e22'
statics=load(statics_path); raw=(statics_path.parent/'stdout.txt').read_bytes()
assert sha(statics_path.parent/'stdout.txt')==statics['stdout_sha256']
assert sha(statics_path.parent/'stderr.txt')==statics['stderr_sha256'] and not (statics_path.parent/'stderr.txt').read_bytes()
assert [json.loads(line.split(b' ',1)[1]) for line in raw.splitlines() if line.startswith(b'DURATION_STATIC_RESULT ')]==[statics['proof']]
assert statics['exit']==0 and statics['proof']['original_HYG_scope_findings']==[] and statics['proof']['waivers']==[]
assert len(statics['proof']['tools'])==3 and all(row['exit']==0 for row in statics['proof']['tools'])
assert statics['proof']['product_imports_test_collection_or_functional_runs']==0
peer=here/'source-static-completed-independent-peer-r11-v1.json'; assert sha(peer)=='2c554ad58809acc97a81c426d52353c2c166b9c9b18fa6407b6b63a86b703631'
out=here/'source-static-completed-root-review-v1.json'; assert not out.exists()
out.write_text(json.dumps({'status':'ROOT_CLOSED_DURATION_CACHE6_SOURCE_STATIC_PROPOSAL','packet_sha256':sha(packet),'independent_peer_sha256':sha(peer),'source6_and_evidence141_exact':True,'raw_scanner_byteprefix_and_all_original_unit_AST_exact':True,'tripwire_whole_AST_inverse_core_exemption_preserved':True,'TOML_only_exact_native_path_TID251_allowance':True,'closed_native_AST_and_one_direct_zeroarg_monotonic_call':True,'original5second_budget_native_Event_duration_only':True,'static_three_exit0_HYGscope_empty':True,'old37_clock_cases_source_conserved_no_routine_rerun_needed':True,'runtime_yet':False,'current_policy_exception_actual_manifest_adoption_fullowner_or_5s_acquisition_proved':False,'next':'Review full982 isolated harness then bounded new43 plus changed original global clock/HYG/scope controls, fresh four environments. This is still a cache policy proposal.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out)}))
