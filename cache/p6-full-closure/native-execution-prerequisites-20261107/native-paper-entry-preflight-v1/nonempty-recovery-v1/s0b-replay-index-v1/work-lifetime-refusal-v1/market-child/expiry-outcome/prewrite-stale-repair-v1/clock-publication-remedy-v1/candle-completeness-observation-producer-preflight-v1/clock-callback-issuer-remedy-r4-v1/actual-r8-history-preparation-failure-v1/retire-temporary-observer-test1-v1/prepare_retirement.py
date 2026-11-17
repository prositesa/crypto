from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
E=Path(__file__).parent
REL='tests/unit/ctl/test_stage_a_wiring.py'

def xp(path):
    value=str(path)
    return path if value.startswith('\\\\?\\') else Path('\\\\?\\'+value.replace('/','\\'))

def read(path):return xp(path).read_bytes()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def write(path,raw):
    path=xp(path)
    if path.exists():
        assert path.read_bytes()==raw,str(path)
        return
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
def enc(value):return (json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode('utf-8')
def dump(name,value):write(E/name,enc(value))

job_path=R/'.cache/p5-candle-r8-failed2-type/JOB.json'
job_raw=read(job_path);assert sha(job_raw)=='55e622feb5949290a7cc53b05682e52350182d3f5ebb2c3bc5b678ccd412c4e2'
job=json.loads(job_raw);row=job['shadows'][REL]
original=read(Path(row['original_delivery_path']));short=read(Path(row['short_shadow_path']))
assert original==short and sha(original)==row['after_sha256']=='fd2c2f9e9d2e72e7224a8021f2f274b46160b50d3d56ce5bc17ea7e77497f8d9'
original_freeze_path=Path(row['original_delivery_path']).parents[4]/'SOURCE_FREEZE_FAILED2_TYPED_R8.json'
freeze_raw=read(original_freeze_path);assert sha(freeze_raw)==job['source_freeze_sha256']=='24c45d57fa30d6fce211187322dadcbf0f8b79f280a837a031be667c5e44569b'
assert json.loads(freeze_raw)['files'][REL]['sha256']==sha(original)
current=read(W/REL);assert sha(current)=='97493cba4df6f3046a159c0b51c40a4ffade58bbb4ab12cbadfcea6d1e16b200'
write(E/'original'/REL,current);write(E/'candidate'/REL,original);write(E/'inputs/JOB_R8.json',job_raw);write(E/'inputs/SOURCE_FREEZE_R8.json',freeze_raw)
old_ast=ast.parse(current);new_ast=ast.parse(original)
old_defs={n.name:n for n in old_ast.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
new_defs={n.name:n for n in new_ast.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
removed=set(old_defs)-set(new_defs);assert removed=={'_original_history_raises','_observed_original_history'}
changed=[name for name in new_defs if ast.dump(new_defs[name],include_attributes=False)!=ast.dump(old_defs[name],include_attributes=False)]
assert changed==['_world']
new_tests=[n for n in new_defs if n.startswith('test_')];assert len(new_tests)==47
count=0
for name in new_tests:
    node=new_defs[name];cases=1
    for dec in node.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
            names=ast.literal_eval(dec.args[0]);names=[x.strip() for x in names.split(',')] if isinstance(names,str) else names;assert 'request' not in names
            assert isinstance(dec.args[1],(ast.List,ast.Tuple));cases*=len(dec.args[1].elts)
    count+=cases
assert count==101
# Exact raw reconstruction of the retired current version from the original restored bytes.
text=original.decode('utf-8');observed=current.decode('utf-8')
first=old_defs['_original_history_raises'];last=old_defs['_observed_original_history']
lines=observed.splitlines(True);start=min([first.lineno,*[d.lineno for d in first.decorator_list]])-1
end=last.end_lineno
block=''.join(lines[start:end])+'\n\n'
changes=[('import subprocess\nimport sys\nfrom dataclasses','import subprocess\nimport sys\nfrom contextlib import contextmanager, suppress\nfrom dataclasses'),('if TYPE_CHECKING:\n','if TYPE_CHECKING:\n    from collections.abc import Awaitable, Callable, Iterator\n    from types import CodeType\n\n'),('def _world(*,',block+'def _world(*,'),('                report = await hub._candle_keeper._bootstrap.run(plan, venues)\n                assert report.complete, (report, _history_failure_context(bundle))','                report, history_raises = await _observed_original_history(\n                    hub._candle_keeper._bootstrap.run(plan, venues)\n                )\n                assert report.complete, (report, _history_failure_context(bundle), history_raises)')]
for prior,observed_chunk in changes:
    assert text.count(prior)==1,prior;text=text.replace(prior,observed_chunk)
assert text.encode('utf-8')==current
assert b'CANDLE_HISTORY_RAISE_ROWS' not in original
world=new_defs['_world'];calls=[node for node in ast.walk(world) if isinstance(node,ast.Call) and ast.unparse(node.func)=='hub._candle_keeper._bootstrap.run']
assert len(calls)==1 and ast.unparse(calls[0])=='hub._candle_keeper._bootstrap.run(plan, venues)'
assert any(isinstance(node,ast.Await) and node.value is calls[0] for node in ast.walk(world))
cold='test_cold_original_context_completion_refuses_foreign_preseed_and_remains_usable';cold_node=new_defs[cold];assert not cold_node.decorator_list
assert 'json.loads(result.stdout)' in ast.unparse(cold_node)
assert ast.dump(cold_node,include_attributes=False)==ast.dump(old_defs[cold],include_attributes=False)
compile(original,REL,'exec')
patch=''.join(difflib.unified_diff(current.decode('utf-8').splitlines(True),original.decode('utf-8').splitlines(True),fromfile='a/'+REL,tofile='b/'+REL))
write(E/'RETIRE_OBSERVER_ONLY.patch',patch.encode('utf-8'))
proof={'original_JOB_path':str(job_path),'original_JOB_sha256':sha(job_raw),'original_freeze_path':str(original_freeze_path),'original_freeze_sha256':sha(freeze_raw),'original_long_short_bytes_identical':True,'restored_entire_RAW_to_verified_preobserver':True,'before':sha(current),'after':sha(original),'removed_only_temporary_functions':sorted(removed),'changed_original_function_only':'_world restored byte-for-byte to preobserver definition','all_other_top_definitions_AST_unchanged':True,'all47_original_test_AST_and_assertions_unchanged':True,'literal_case_count':count,'original_bootstrap_await_call':'hub._candle_keeper._bootstrap.run(plan, venues)','same_static_callsite_and_original_loop_task_semantics':True,'cold_JSON_assertion_unchanged':True,'exact_reverse_raw_edits':changes,'compile_only':True,'Mypy':'UNRUN','runtime':'UNRUN'}
dump('RETIREMENT_SCOPE_PROOF.json',proof)
dump('SELECTORS_AST_PREFLIGHT.json',{'selectors':[REL+'::'+cold],'function_line':cold_node.lineno,'literal_cases':1,'request':0,'source_sha256':sha(original),'previous_A52pass_and_healthy1_kept_at_source534':'not retagged as passes on restored fd2','runtime':'UNRUN'})
# Configured source checks run on exact candidate bytes, never import tests.
config=xp(W/'pyproject.toml');tool=xp(R/'.venv/Scripts/ruff.exe');assert sha(read(config))=='ce02eb06e15eae0fc13ccdeddf2e5b074dcd758a3b50f54a63b60c698d5673fe'
rows=[]
for name,flags in [('check',['check']),('format',['format','--check'])]:
    argv=[str(tool),*flags,'--config',str(config),'--no-cache','--stdin-filename',str(xp(W/REL)),'-']
    run=subprocess.run(argv,input=original,capture_output=True,cwd=W,check=False)
    rows.append({'action':name,'exit':run.returncode,'stdout':run.stdout.decode('utf-8'),'stderr':run.stderr.decode('utf-8'),'argv':argv})
dump('STATIC1_RESULT.json',{'source_sha256':sha(original),'config_sha256':sha(read(config)),'tool_sha256':sha(read(tool)),'rows':rows})
assert all(row['exit']==0 for row in rows),rows
assert read(W/REL)==current
write(E/'delivery'/REL,original)
freeze={'status':'FROZEN_SOURCE_STATIC_ONLY','lease':'1733a4e0c5d9dae617d39facb15d3ed21936dfdec2e5db4d206b0ca118e9c1c2','files':{REL:{'before_sha256':sha(current),'after_sha256':sha(original),'candidate':str(E/'candidate'/REL),'delivery':str(E/'delivery'/REL)}},'scope_proof_sha256':sha(read(E/'RETIREMENT_SCOPE_PROOF.json')),'patch_sha256':sha(read(E/'RETIRE_OBSERVER_ONLY.patch')),'static_sha256':sha(read(E/'STATIC1_RESULT.json')),'selectors_sha256':sha(read(E/'SELECTORS_AST_PREFLIGHT.json')),'preserved_actual_failure':'d54ead3d2f725ef5a6e4d96b4c7a22ac7172a29e79338cc356675ff4f527425b','preserved_actual_cause':'01de98055f246a61faed5a71fb5943e0159d6a049de4d05e4325c92da58295a2','old_observer_R1_R4_files':'all untouched','physical_test_unchanged':True,'Mypy':'UNRUN','runtime':'UNRUN','phase5':'OPEN'}
dump('SOURCE_FREEZE.json',freeze)
print(json.dumps({'E':str(E),'source':sha(original),'freeze':sha(read(E/'SOURCE_FREEZE.json')),'patch':freeze['patch_sha256'],'proof':freeze['scope_proof_sha256'],'static':freeze['static_sha256'],'selectors':freeze['selectors_sha256']},indent=2))
