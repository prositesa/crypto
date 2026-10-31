from pathlib import Path
import ast
import base64
import copy
import hashlib
import importlib.util
import json
import subprocess
import zlib

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
OLD = ROOT / '.cache/clock-ir24-p/bound'
FROZEN = ROOT / '.cache/p6-clock-r12-p'
BOUND = FROZEN / 'bound'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load(path):
    return json.loads(path.read_text(encoding='utf-8'))

def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')

def dump(node):
    return ast.dump(node, include_attributes=False)

def assignment(tree, name):
    found = [n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets)]
    assert len(found)==1, name
    return found[0]

def replace(tree, name, value):
    assignment(tree, name).value = ast.parse(repr(value), mode='eval').body

assert sha(HERE / 'CLAIM.json') == 'cf8905e24d824f12c06662060c4e03975c8259ebbd37b76838c3f81063a904a6'
assert not BOUND.exists()
review = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/IR24-private-channel-flags-v1/root-wrapper-rebind-v1/READY.json'
assert sha(review) == 'ddbff102e2c1969939c69bcab1d926a61e260e48b3963dc9caa2d28c22611d95'
reviewed = load(review)
oldpins = {p.name:sha(p) for p in OLD.iterdir() if p.is_file()}
expected = next(p['artifacts'] for p in reviewed['packages'] if p['kind']=='positive')
assert oldpins == expected
manifest = load(FROZEN / 'manifest.json')
assert manifest['head'] == '3873960267e958e96ec079e6d54cd3b0cd137ede'
assert manifest['all_git_blobs_match'] is True and not manifest['worktree_status_at_freeze']
oldproof = load(OLD / 'frozen-proof.json')
oldbinding = oldproof['binding']
binding = copy.deepcopy(oldbinding)
binding.update(frozen=str(FROZEN), head=manifest['head'], archive_sha256=manifest['archive_sha256'], manifest_sha256=sha(FROZEN/'manifest.json'), file_count=manifest['file_count'])
files = manifest['files']
binding['critical_pins'] = {p:files[p] for p in oldbinding['critical_pins']}
changed = {p for p in binding['critical_pins'] if binding['critical_pins'][p] != oldbinding['critical_pins'][p]}
assert changed == {'scripts/linux_gate.py','deploy/router/brain_account_homes.py','deploy/router/brain_root_policy.py','deploy/router/brain_spawn_helper.py','tests/unit/deploy/test_image_context.py','tests/unit/deploy/test_brain_clock_daemon_relay.py','src/trader_safebox/attestd/helper_client.py'}, changed
claim=load(HERE/'CLAIM.json')
for path,pin in claim['root_source'].items():
    assert files[path]==pin
assert files['src/trader_safebox/attestd/helper_client.py']==claim['helper_client']
for staged in binding['stage_hashes']:
    if staged.startswith('/usr/local/lib/trader-vps/'):
        binding['stage_hashes'][staged]=files['deploy/router/'+Path(staged).name]
assert {p for p in binding['stage_hashes'] if binding['stage_hashes'][p]!=oldbinding['stage_hashes'][p]} == {'/usr/local/lib/trader-vps/brain_account_homes.py','/usr/local/lib/trader-vps/brain_root_policy.py','/usr/local/lib/trader-vps/brain_spawn_helper.py'}
requirements=load(OLD/'requirements.json')
requirements.update(expected_head=binding['head'],expected_archive_sha256=binding['archive_sha256'],expected_file_count=binding['file_count'],expected_critical_pins=binding['critical_pins'],gate_sha256=files['scripts/linux_gate.py'],stage_hashes=binding['stage_hashes'])
assert requirements['stage_hashes']==binding['stage_hashes']
assert sha(Path(requirements['inspector_path']))==requirements['inspector_sha256']=='71c73a4e42111520269089d9447c4031f442bb5fa1c241d6d6374607a7c9ebf6'
inner_old=ast.parse((OLD/'container_driver.py').read_text(encoding='utf-8'))
outer_old=ast.parse((OLD/'runner.py').read_text(encoding='utf-8'))
inner=copy.deepcopy(inner_old); outer=copy.deepcopy(outer_old)
replace(inner,'BINDING',binding); replace(outer,'BINDING',binding)
innertext=ast.unparse(ast.fix_missing_locations(inner))+'\n'
replace(outer,'CONTAINER_DRIVER',innertext)
outertext=ast.unparse(ast.fix_missing_locations(outer))+'\n'
held={}
for label,before,current,globals_ in [('driver',inner_old,inner,('BINDING',)),('runner',outer_old,outer,('BINDING','CONTAINER_DRIVER'))]:
    assert [dump(n) for n in ast.walk(before) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]==[dump(n) for n in ast.walk(current) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]
    normalized=copy.deepcopy(current)
    for name in globals_:
        assignment(normalized,name).value=copy.deepcopy(assignment(before,name).value)
    assert dump(normalized)==dump(before)
    held[label]={n.name:hashlib.sha256(dump(n).encode('utf-8')).hexdigest() for n in before.body if isinstance(n,ast.FunctionDef)}
commonold=ast.parse((OLD/'frozen_inputs.py').read_text(encoding='utf-8'))
substitutions={
    'C:/Users/NSDAA/CRYPTO/.cache/clock-ir24-p':FROZEN.as_posix(),
    'C:/Users/NSDAA/CRYPTO/.cache/clock-ir24-n':'C:/Users/NSDAA/CRYPTO/.cache/p6-clock-r12-n',
    oldbinding['head']:binding['head'],oldbinding['file_count']:binding['file_count'],
}
class BindingOnly(ast.NodeTransformer):
    def __init__(self,values): self.values=values
    def visit_Constant(self,node):
        if type(node.value) in (str,int) and node.value in self.values:
            return ast.copy_location(ast.Constant(self.values[node.value]),node)
        return node
common=BindingOnly(substitutions).visit(copy.deepcopy(commonold))
reverse=BindingOnly({v:k for k,v in substitutions.items()}).visit(copy.deepcopy(common))
assert dump(reverse)==dump(commonold)
BOUND.mkdir()
for name,contents in [('runner.py',outertext),('container_driver.py',innertext),('frozen_inputs.py',ast.unparse(ast.fix_missing_locations(common))+'\n')]:
    compile(contents,name,'exec')
    (BOUND/name).write_bytes(contents.encode('utf-8'))
save(BOUND/'requirements.json',requirements)
moduleproof=load(OLD/'module-AST-proof.json')
assert moduleproof.pop('all_2031_source_and_ZIP_exact') is True
moduleproof.update(critical_pins=binding['critical_pins'],all_frozen_source_and_ZIP_exact=True,file_count=binding['file_count'])
save(BOUND/'module-AST-proof.json',moduleproof)
save(HERE/'binding-request-positive.json',binding)
proof=dict(oldproof,binding=binding,binding_request_sha256=sha(HERE/'binding-request-positive.json'),runner_sha256=sha(BOUND/'runner.py'),inner_sha256=sha(BOUND/'container_driver.py'),inputs_sha256=sha(BOUND/'frozen_inputs.py'),requirements_sha256=sha(BOUND/'requirements.json'),module_AST_proof_sha256=sha(BOUND/'module-AST-proof.json'))
save(BOUND/'frozen-proof.json',proof)
spec=importlib.util.spec_from_file_location('r12_combined_pure_inputs',BOUND/'frozen_inputs.py')
assert spec and spec.loader
inputs=importlib.util.module_from_spec(spec);spec.loader.exec_module(inputs)
measured,pins,native_ast=inputs.validate(FROZEN,binding,requirements)
assert measured==manifest and pins==binding['critical_pins'] and native_ast==binding['native_ast']
oldtree=ast.parse((OLD.parent/'source/tests/unit/deploy/test_brain_clock_daemon_relay.py').read_text(encoding='utf-8'))
newtree=ast.parse((FROZEN/'source/tests/unit/deploy/test_brain_clock_daemon_relay.py').read_text(encoding='utf-8'))
controls={}
for name in ('_native_clock_daemon_relay_control','_native_worker_birth_gap_control'):
    a=next(n for n in oldtree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    b=next(n for n in newtree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    assert dump(a)==dump(b)
    controls[name]=hashlib.sha256(dump(b).encode('utf-8')).hexdigest()
envelope=next(n for n in outer.body if isinstance(n,ast.FunctionDef) and n.name=='envelope')
namespace={'base64':base64,'zlib':zlib,'hashlib':hashlib,'CONTAINER_DRIVER':innertext}
exec(compile(ast.Module(body=[envelope],type_ignores=[]),'<pure V5 envelope>','exec'),namespace)
margin=len(subprocess.list2cmdline([namespace['envelope']()]))+8000
assert margin<30000
prepared=load(OLD/'PREPARED.json')
prepared.update(source=binding,original_frozen=str(FROZEN),execute_argv=['C:/Python314/python.exe','-I','-B',str(BOUND/'runner.py'),'--label','P6-CLOCK-ROOT-R12-COMBINED-positive'],runner_sha256=sha(BOUND/'runner.py'),inner_sha256=sha(BOUND/'container_driver.py'),frozen_proof_sha256=sha(BOUND/'frozen-proof.json'),module_AST_proof_sha256=sha(BOUND/'module-AST-proof.json'),envelope_command_margin=margin)
save(BOUND/'PREPARED.json',prepared)
assert oldpins=={p.name:sha(p) for p in OLD.iterdir() if p.is_file()}
assert {p.name for p in BOUND.iterdir()}==set(oldpins)
receipt=dict(format='p6.clock.combined-source-only-rebind.proof.v1',claim_sha256=sha(HERE/'CLAIM.json'),source=binding,changed_critical_inputs=sorted(changed),all_runner_driver_function_AST_exact=held,whole_runner_driver_AST_exact_after_only_binding_restore=True,whole_input_AST_exact_after_only_origins_head_count_restore=True,gate12_API_AST_constants_exact=True,native_control_AST_exact=controls,inspector_sha256=requirements['inspector_sha256'],old_artifacts_held=oldpins,artifacts={p.name:sha(p) for p in BOUND.iterdir()},envelope_margin=margin,native_executed=False,phase_ready=False)
save(HERE/'READY.json',receipt)
print(json.dumps({'state':'PREPARED_NATIVE_UNRUN','head':binding['head'],'files':binding['file_count'],'zip':binding['archive_sha256'],'READY_sha256':sha(HERE/'READY.json'),'execute':prepared['execute_argv']}),flush=True)
