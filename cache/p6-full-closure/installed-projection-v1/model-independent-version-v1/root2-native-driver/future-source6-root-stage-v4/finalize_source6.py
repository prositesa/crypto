"""Bind FUTURE Source6 frozen bytes only; cache-only, never native/Docker/Git."""
from pathlib import Path
import argparse,ast,base64,hashlib,json,re,subprocess,zipfile,zlib
HERE=Path(__file__).resolve().parent
CACHE=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure')
TEMPLATE_PINS={'runner.template.py': 'db48e00819c9c190fdbb26af39748894a160e07127d06b23b24c13613cfc1cc8', 'container_driver.template.py': '13c737ba5a33fcbc0c8371d95488f694a310294e5e572f7ae2267a5f0e77643d', 'binding-requirements.json': '94b8f2ae8fab28587bbef887464cdec7bf7b1c4f71e186fe62aff306f4f885c9', 'native-control-AST.json': 'be4eb09363850e8e92c152d7371c49ef91043db091415d4a626785c7f3dfd897', 'directory-contract.py': '8adb56d824d49077643311abc32594e86850318559f878e2fde84e5a250efeb3'}
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def replace_assignment(tree,name,value):
    matches=[node for node in ast.walk(tree) if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name)and target.id==name for target in node.targets)]
    assert len(matches)==1,name
    matches[0].value=ast.parse(repr(value),mode='eval').body

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binding',type=Path,required=True)
    parser.add_argument('--expected-binding-sha256',required=True)
    args=parser.parse_args()
    assert args.binding.resolve().is_relative_to(CACHE.resolve()) and args.binding.suffix=='.json'
    assert re.fullmatch('[0-9a-f]{64}',args.expected_binding_sha256)
    assert sha(args.binding)==args.expected_binding_sha256
    binding=json.loads(args.binding.read_text(encoding='utf-8'))
    assert binding['format']=='p6.source6.root2-binding-request.v1'
    assert type(binding['head']) is str and re.fullmatch('[0-9a-f]{40}',binding['head'])
    for name,pin in TEMPLATE_PINS.items():assert sha(HERE/name)==pin,name
    requirements=json.loads((HERE/'binding-requirements.json').read_text(encoding='utf-8'))
    assert binding['head']not in requirements['old_heads_rejected']
    assert binding['archive_sha256']not in requirements['old_archives_rejected']
    claim=binding['source6_claim']
    claim_path=Path(claim['path']).resolve(strict=True)
    assert claim_path.is_relative_to(CACHE.resolve()) and claim_path.suffix=='.json'
    assert re.fullmatch('[0-9a-f]{64}',claim['sha256']) and sha(claim_path)==claim['sha256']
    frozen=Path(binding['frozen']).resolve(strict=True)
    assert frozen.is_relative_to(CACHE.resolve()) and not frozen.is_symlink()
    manifest_raw=(frozen/'manifest.json').read_bytes()
    manifest=json.loads(manifest_raw.decode('utf-8'))
    assert hashlib.sha256(manifest_raw).hexdigest()==binding['manifest_sha256']
    assert manifest['head']==binding['head'] and manifest['archive_sha256']==binding['archive_sha256']
    assert manifest['all_git_blobs_match'] is True
    assert len(manifest['files'])==manifest['file_count'] and manifest['file_count']>=2019
    assert sha(frozen/'frozen.zip')==binding['archive_sha256']
    for relative,pin in manifest['files'].items():
        assert type(relative)is str and not relative.startswith('/')and '\\'not in relative
        assert all(part not in ('','.','..')for part in relative.split('/'))
        path=frozen/'source'/relative
        assert not path.is_symlink()and not path.is_junction()and path.resolve().is_relative_to(frozen/'source')
        assert sha(path)==pin,relative
    with zipfile.ZipFile(frozen/'frozen.zip')as archive:
        members=[entry for entry in archive.infolist()if not entry.is_dir()]
        assert len(members)==len({entry.filename for entry in members})==manifest['file_count']
        assert {entry.filename for entry in members}==set(manifest['files'])
        assert all(hashlib.sha256(archive.read(entry)).hexdigest()==manifest['files'][entry.filename]for entry in members)
    for relative,old in requirements['required_changed_source_paths'].items():assert manifest['files'][relative]!=old,relative
    for relative,old in requirements['required_unchanged_source_paths'].items():assert manifest['files'][relative]==old,relative
    critical={relative:manifest['files'][relative]for relative in requirements['critical_pin_paths']}
    test_path='tests/unit/deploy/test_brain_version_startup.py'
    assert critical[test_path]==binding['test_sha256']
    tree=ast.parse((frozen/'source'/test_path).read_text(encoding='utf-8'))
    functions={node.name:node for node in tree.body if isinstance(node,ast.FunctionDef)}
    original=json.loads((HERE/'native-control-AST.json').read_text(encoding='utf-8'))
    for name,row in original['functions'].items():
        assert hashlib.sha256(ast.dump(functions[name],include_attributes=False).encode()).hexdigest()==row['ast_sha256'],name
    for node in ast.walk(tree):
        if isinstance(node,ast.Call)and isinstance(node.func,ast.Attribute)and node.func.attr=='parametrize'and node.args:
            arg=node.args[0]
            if isinstance(arg,ast.Constant)and isinstance(arg.value,str):assert 'request'not in [value.strip()for value in arg.value.split(',')]
            elif isinstance(arg,(ast.List,ast.Tuple)):assert all(not(isinstance(value,ast.Constant)and value.value=='request')for value in arg.elts)
    helper=ast.parse((frozen/'source/deploy/router/brain_spawn_helper.py').read_text(encoding='utf-8'))
    found_guard_names=set()
    for node in helper.body:
        if isinstance(node,ast.FunctionDef)and node.name in requirements['baseline_helper_guard_AST']:
            found_guard_names.add(node.name)
            assert hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()==requirements['baseline_helper_guard_AST'][node.name],node.name
    assert found_guard_names==set(requirements['baseline_helper_guard_AST'])
    inner_tree=ast.parse((HERE/'container_driver.template.py').read_text(encoding='utf-8'))
    replace_assignment(inner_tree,'PINS',critical)
    replace_assignment(inner_tree,'known_pins',critical)
    inner=ast.unparse(inner_tree)+'\n'
    assert len(inner.encode())<=65536 and inner.count('\n')+1<=2000
    compile(inner,'<string>','exec',dont_inherit=True)
    sealed={'frozen':str(frozen),'head':binding['head'],'archive_sha256':binding['archive_sha256'],
            'manifest_sha256':binding['manifest_sha256'],'file_count':manifest['file_count'],'source6_claim':claim}
    runner_tree=ast.parse((HERE/'runner.template.py').read_text(encoding='utf-8'))
    replace_assignment(runner_tree,'PINS',critical)
    replace_assignment(runner_tree,'SOURCE6_BINDING',sealed)
    replace_assignment(runner_tree,'CONTAINER_DRIVER',inner)
    runner=ast.unparse(runner_tree)+'\n'
    compile(runner,'<source6-root2-runner>','exec',dont_inherit=True)
    # Audit only the pure compression helper, never the runner/module main.
    helper_node=next(node for node in runner_tree.body if isinstance(node,ast.FunctionDef)and node.name=='inner_bootstrap')
    namespace={'base64':base64,'zlib':zlib,'hashlib':hashlib,'CONTAINER_DRIVER':inner}
    exec(compile(ast.Module(body=[helper_node],type_ignores=[]),'<pure-source-envelope>','exec'),namespace)
    envelope=namespace['inner_bootstrap']()
    assert len(subprocess.list2cmdline([envelope]))<20000
    # Same whole Docker command adds <8KB of fixed paths/metadata; enforce margin.
    assert len(subprocess.list2cmdline([envelope]))+8000<30000
    destination=HERE/('finalized-'+binding['head'][:12])
    assert not destination.exists()
    destination.mkdir()
    (destination/'container_driver.py').write_text(inner,encoding='utf-8',newline='\n')
    (destination/'runner.py').write_text(runner,encoding='utf-8',newline='\n')
    (destination/'native-control-AST.json').write_bytes((HERE/'native-control-AST.json').read_bytes())
    proof={'format':'p6.root-version2-source6-frozen.v1','source_generation':'SOURCE6_NEW_INPUTS_ONLY',**sealed,
           'runner_sha256':sha(destination/'runner.py'),'inner_sha256':sha(destination/'container_driver.py'),
           'critical_pins':critical,'native_control_ast_proof_sha256':sha(destination/'native-control-AST.json')}
    (destination/'frozen-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n')
    label='P6-SOURCE6-ROOT2-'+binding['head'][:12]
    command=['C:/Python314/python.exe','-I',str(destination/'runner.py'),'--frozen',str(frozen),'--expected-head',binding['head'],'--label',label]
    result={'status':'SOURCE6_FROZEN_STATIC_INPUTS_BOUND_NATIVE_UNRUN','qualified':False,'phase_ready':False,
            'merge_ready':False,'native_executed':False,'head':binding['head'],'file_count':manifest['file_count'],
            'archive_sha256':binding['archive_sha256'],'actual_test_sha256':binding['test_sha256'],
            'six_native_control_AST_pins_exact_to_historical_c208':True,'actual_root_file_guard_AST_held':True,
            'old_Source5_head_and_archive_rejected':True,'source6_claim':claim,'source_binding_sha256':sha(args.binding),
            'runner_sha256':proof['runner_sha256'],'inner_sha256':proof['inner_sha256'],
            'transport':'Bounded compressed exact-source envelope in same child process; SHA before exec, separate globals for owned-frame label fence; no additional mount/process/capability.',
            'command':command,'no_tests_Docker_Git_source_docs_network_actions':'Cache-only binding/AST/hash/ZIP checks. ROOT reviews source/receipt and alone decides new Source6 first native scope; oldSource5V3 remainsUNQUAL.'}
    (destination/'PREPARED.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'prepared':str(destination/'PREPARED.json'),'sha256':sha(destination/'PREPARED.json'),'native_executed':False}))
if __name__=='__main__':main()
