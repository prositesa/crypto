"""Independent completed source/static review. Never imports a candidate module or runs tests."""
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import tomllib

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[3]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
dump=lambda n:ast.dump(n,include_attributes=False)
packet=read(BASE/'packet.json')
assert sha(BASE/'packet.json')=='bc92858b08f5de583d13a4747d1884fc216118a564d0baa673a255e0d9b6065d'
assert sha(BASE/packet['evidence']['path'])==packet['evidence']['sha256']
evidence=read(BASE/packet['evidence']['path'])
assert len(evidence)==packet['evidence']['entries']==141
for rel,h in evidence.items():assert sha(BASE/rel)==h,(rel,'evidence')
for rel,h in packet['external_grant_design_pins'].items():assert sha(BASE.parent/rel)==h
grant=read(BASE.parent/'native-duration-cache-candidate-root-grant-v1.json')
assert grant['status']=='ROOT_APPROVES_EXPLICIT_DURATION_POLICY_PROPOSAL_CACHE6_SOURCE_STATIC_ONLY'
assert not grant['current_policy_exception_or_actual_implementation_granted'] and not grant['functional_or_full_owner_runtime_granted']
pins=packet['candidate6_pins'];pre=packet['actual4_preimages']
assert set(pins)==set(grant['exact_new2']+grant['exact_existing4']) and len(pins)==6 and len(pre)==4
inventory=lambda folder:{p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file()}
assert inventory(BASE/'candidate')==inventory(BASE/packet['frozen_snapshot'])==pins
assert inventory(BASE/'preimages')==pre
for rel,h in pre.items():assert sha(ROOT/rel)==h
for rel in grant['exact_new2']:assert not (ROOT/rel).exists()
olds={rel:ast.parse((BASE/'preimages'/rel).read_bytes()) for rel in pre if rel.endswith('.py')}
trees={rel:ast.parse((BASE/'candidate'/rel).read_bytes()) for rel in pins if rel.endswith('.py')}
clock='tests/architecture/rules/clock.py'
assert (BASE/'candidate'/clock).read_bytes().startswith((BASE/'preimages'/clock).read_bytes())
old_count=len(olds[clock].body)
assert dump(ast.Module(body=trees[clock].body[:old_count],type_ignores=[]))==dump(olds[clock])
assert [getattr(n,'name',None) for n in trees[clock].body[old_count:] if isinstance(n,ast.FunctionDef)]==['_native_duration_shape','scan_host_clock_with_duration_policy']
native='src/trader_safebox/_duration.py'
template=next(n for n in trees[clock].body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_NATIVE_DURATION_SOURCE' for t in n.targets))
expected=ast.parse(ast.literal_eval(template.value))
native_tree=trees[native]
assert isinstance(native_tree.body[0],ast.Expr) and isinstance(native_tree.body[0].value,ast.Constant) and type(native_tree.body[0].value.value)is str
assert dump(ast.Module(body=native_tree.body[1:],type_ignores=[]))==dump(expected)
imports=[a.name for n in native_tree.body if isinstance(n,ast.Import) for a in n.names]
assert imports==['threading','time']
assert [n.name for n in native_tree.body if isinstance(n,ast.FunctionDef)]==['_monotonic_ns','_wait_ns']
read_fn=next(n for n in native_tree.body if isinstance(n,ast.FunctionDef) and n.name=='_monotonic_ns')
assert dump(read_fn.body[0])==dump(ast.parse('return time.monotonic_ns()').body[0])
assert len(read_fn.body)==1 and not read_fn.args.args and not read_fn.decorator_list
assert sum(isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name) and n.value.id=='time' for n in ast.walk(native_tree))==1
assert 'time.sleep' not in (BASE/'candidate'/native).read_text()
trip='tests/architecture/test_tripwires.py'
tree=trees[trip]
oldnames={n.name for n in olds[trip].body if isinstance(n,ast.FunctionDef)}
extra=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name not in oldnames]
assert len(extra)==1 and extra[0].name=='test_the_native_safebox_duration_exception_is_present_and_nonvacuous'
tree.body.remove(extra[0])
imp=next(n for n in tree.body if isinstance(n,ast.ImportFrom) and n.module=='tests.architecture.rules.clock')
assert {a.name for a in imp.names}=={'CLOCK_MODULE','NATIVE_DURATION_MODULE','scan_host_clock','scan_host_clock_with_duration_policy'}
imp.names=[n for n in imp.names if n.name not in {'NATIVE_DURATION_MODULE','scan_host_clock_with_duration_policy'}]
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_no_host_clock_read_outside_the_clock_module')
scanners=[n for n in ast.walk(fn) if isinstance(n,ast.Name) and n.id=='scan_host_clock_with_duration_policy']
assert len(scanners)==1
scanners[0].id='scan_host_clock'
assert dump(tree)==dump(olds[trip])
test='tests/unit/boundary/test_clock_rule.py'
tree=trees[test]
oldnames={n.name for n in olds[test].body if isinstance(n,ast.FunctionDef)}
extras=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name not in oldnames]
assert {n.name for n in extras}=={'_native_duration_source','test_the_duration_policy_discharges_only_the_actual_native_file','test_native_shape_changes_cannot_spend_the_duration_exception','test_other_clock_routes_still_fail_inside_the_exact_duration_path','test_missing_native_reader_is_a_stale_allowance_failure'}
tree.body=[n for n in tree.body if n not in extras]
imp=next(n for n in tree.body if isinstance(n,ast.ImportFrom) and n.module=='tests.architecture.rules.clock')
assert {a.name for a in imp.names}=={'NATIVE_DURATION_MODULE','scan_host_clock','scan_host_clock_with_duration_policy'}
imp.names=[n for n in imp.names if n.name=='scan_host_clock']
new_imports=[n for n in tree.body if isinstance(n,ast.ImportFrom) and n.module=='tests.conftest']
assert len(new_imports)==1 and [(a.name,a.asname) for a in new_imports[0].names]==[('PROJECT_ROOT',None)]
tree.body.remove(new_imports[0])
assert dump(tree)==dump(olds[test])
before=tomllib.loads((BASE/'preimages/pyproject.toml').read_text())
after=tomllib.loads((BASE/'candidate/pyproject.toml').read_text())
assert after['tool']['ruff']['lint']['per-file-ignores'].pop(native)==['TID251']
assert after==before
for rel in olds:
    assert Counter(dump(n) for n in ast.walk(olds[rel]) if isinstance(n,ast.Assert))==Counter(dump(n) for n in ast.walk(trees[rel]) if isinstance(n,ast.Assert))

stats=BASE/packet['final_statics']['path']
assert sha(stats)==packet['final_statics']['sha256']=='571abf5f1924b521705c7b71828af57cec6e1c2a69a1e0a8bdc60a111a932e22'
receipt=read(stats);folder=stats.parent
assert receipt['exit']==0 and receipt['source_actual_preimages_before_after_exact']
assert receipt['candidate_pins']==pins and receipt['preimages']==pre and receipt['functional_runs_collection_or_product_imports']==0
assert not receipt['root_repo_or_account_mounts']
assert sha(folder/'closure-pins.json')==receipt['closure_pins_sha256']
closure=read(folder/'closure-pins.json')
assert len(closure)==receipt['closure_files']==24
assert inventory(folder/'source')=={p:v['sha256'] for p,v in closure.items()}
assert {p:v['sha256'] for p,v in closure.items() if v['candidate']}==pins
for p,v in closure.items():
    if v['actual_preimage_sha256'] is None:assert p in grant['exact_new2'] and not (ROOT/p).exists()
    else:assert sha(ROOT/p)==v['actual_preimage_sha256']
    if not v['candidate']:assert v['sha256']==v['actual_preimage_sha256']
assert sha(folder/'stdout.txt')==receipt['stdout_sha256'] and sha(folder/'stderr.txt')==receipt['stderr_sha256'] and not (folder/'stderr.txt').read_bytes()
payloads=[json.loads(line.split(' ',1)[1]) for line in (folder/'stdout.txt').read_text().splitlines() if line.startswith('DURATION_STATIC_RESULT ')]
assert len(payloads)==1 and payloads[0]==receipt['proof']
proof=payloads[0]
assert [r['exit'] for r in proof['tools']]==[0,0,0] and proof['original_HYG_scope_findings']==[]
assert proof['waivers']==[] and proof['product_imports_test_collection_or_functional_runs']==0
assert proof['python'].startswith('3.14.8 ') and proof['machine']=='x86_64' and proof['uid']==1000 and proof['HOME']=='/home/tester'
targets=[p for p in pins if p.endswith('.py')]
commands=[['/opt/venv/bin/ruff','check','--no-cache','--config','/tmp/source/pyproject.toml',*targets],['/opt/venv/bin/ruff','format','--check','--no-cache','--config','/tmp/source/pyproject.toml',*targets],['/opt/venv/bin/mypy','--strict','--follow-imports=silent','--no-incremental','--cache-dir=/tmp/mypy','--config-file','/tmp/source/pyproject.toml',*targets]]
assert len(targets)==5 and [r['command'] for r in proof['tools']]==commands
for row in proof['tools']:
    assert hashlib.sha256(row['stdout'].encode()).hexdigest()==row['stdout_sha256'] and hashlib.sha256(row['stderr'].encode()).hexdigest()==row['stderr_sha256']
command=receipt['command']
assert command==read(folder/'start.json')['command'] and command[:4]==['docker','run','--rm','--pull=never']
for flag,value in (('--platform','linux/amd64'),('--network','none'),('--user','1000:1000'),('--memory','1g'),('--cap-drop','ALL'),('--security-opt','no-new-privileges'),('--entrypoint','/opt/venv/bin/python')):assert command[command.index(flag)+1]==value
assert '--read-only' in command and '--privileged' not in command
assert [command[n+1] for n,arg in enumerate(command) if arg=='--mount']==['type=bind,source='+str(folder/'source')+',target=/source,readonly','type=bind,source='+str(folder)+',target=/control,readonly']
assert receipt['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
out={'status':'CLEAR_CACHE_DURATION6_SOURCE_STATIC_PROPOSAL_ONLY','reviewer':'/root/r11_feasibility','packet_sha256':sha(BASE/'packet.json'),'evidence141_and_external2_exact':True,'candidate6_frozen6_actualpreimage4_exact_new2_absent':True,'candidate_pins':pins,'independent_raw_clock_byte_prefix_and_whole_old_AST_inverse':True,'independent_old_tripwire_and_unit_module_inverse_asserts_decorators_tables_preserved':True,'only_declared_tripwire_scanner_argument_changed':True,'pyproject_TOML_only_exact_new_perfile_TID251_entry':True,'native_whole_AST_matches_closed_policy_template_one_direct_time_monotonic_ns':True,'full_new_module_all_tests_wrapper_and_host_inner_harness_read':True,'source_findings':[],'source_assessment':'Native own-package duration only; exact int guard precedes numeric protocols/Event construction,0 no wait, original5s/ns bound, one local Event, native control errors propagate unchanged. Whole-module AST wrapper rejects missing/extra/changed shape at exact path and discharges sole native monotonic read; all original raw CLK behavior/core exception retained. No UTC/guard/signing/timestamp/provenance authority or service loop.','test_assessment':'Read all new43 source oracles: valid exactfile versus foreignlabel/rawCLK, stale/missing/alias/default/decorator/extra clocks or waits/cap mutation; native bounded conversion/zero/foreign protocol refusal and original wait exceptions. All remain unexecuted and are forecasts only.','statics_receipt_sha256':sha(stats),'Ruff_format_strict5_exits':[0,0,0],'strict_limit':'5 direct Python targets --follow-imports=silent on private24-file closure; not full project mypy/gate','static_harness_limit':'Metadata tests.conftest shim only for original HYG/scope AST scans; candidate product modules not imported, policy tests not executed. Candidate pyproject contains the explicitly proposed allowance; GREEN statics does not adopt that policy in actual source.','current_actual_CLK_policy_remains_binding':True,'AR_SB_frozen_boundary_RSK4_locks_MANIFEST_not_changed':True,'documentation_condition':'Root must document any adopted implementation policy openly in ARCHITECTURE/HANDOFF and follow existing safebox approval/MANIFEST path. Do not invent a user decision or readme-answer; root grant explicitly corrects that part of the original design proposal.','original_static_RED_history_preserved':packet['history'],'functional_product_imports_collection_runtime_by_reviewer':0,'current_policy_exception_or_actual_implementation_accepted':False,'full_owner_5s_acquisition_or_cadence_or_writer_acceptance':False,'whole_or_full_R11_acceptance':False,'review_operations':'Stdlib JSON/TOML/AST/hash inspection only; no tests/tools/Docker/runtime/rerun or candidate/actual source/docs/HF/SAME2/Git/sync writes.','auditor_sha256':sha(Path(__file__))}
target=BASE/'source-static-completed-independent-peer-r11-v1.json'
assert not target.exists()
target.write_bytes((json.dumps(out,indent=2)+'\n').encode())
print(json.dumps({'path':str(target),'sha256':sha(target),'status':out['status']}))
