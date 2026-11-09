from pathlib import Path
import ast
import hashlib
import io
import json
import subprocess
import tarfile

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-paper-journal-controlled'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/controlled-m78-v1'
HEAD='773b8c329743dedbcea861eb483c9149f09c4fe3'
OLD='dbe46842bc0cdd140511a66fdea396d096869570'
STAGE='cb858f7a91cfde263c14a4f244bd903b4c133a47'
MACHINE='79ea08fbd020260eade70e3864c4a2ef95970897'
TEST='tests/unit/service/test_native_paper_order_records.py'

def blob(ref,path):
    return subprocess.check_output(['git','show',ref+':'+path],cwd=W)

def norm(node):
    return ast.dump(node,include_attributes=False)

raw=subprocess.check_output(['git','archive','--format=tar',HEAD],cwd=W)
with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
    files={member.name:archive.extractfile(member).read() for member in archive if member.isfile()}
manifest=json.loads((Q/('NATIVE9_SCOPE_'+HEAD+'.json')).read_text(encoding='utf-8'))
assert manifest['head']==HEAD and manifest['case_count']==9
assert all(hashlib.sha256(files[rel]).hexdigest()==sha for rel,sha in manifest['source_hashes'].items())
old=ast.parse(blob(OLD,TEST).decode('utf-8'))
new=ast.parse(files[TEST].decode('utf-8'))
old_functions={node.name:node for node in old.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
new_functions={node.name:node for node in new.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
assert len(old_functions)==6
assert all(norm(node)==norm(new_functions[name]) for name,node in old_functions.items())
new_tests=[name for name in new_functions if name.startswith('test_') and name not in old_functions]
assert len(new_tests)==4,new_tests
for tree in [new,*[ast.parse(files[p].decode('utf-8')) for p in ['tests/unit/service/test_native_stage_a_account.py','tests/unit/service/test_native_paper_machine_custody.py']]]:
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
            names=ast.literal_eval(node.args[0])
            assert 'request' not in [name.strip() for name in (names.split(',') if isinstance(names,str) else names)]
for selector in manifest['ordered_literal_selectors']:
    rel,function=selector.split('::')
    name=function.split('[')[0]
    tree=ast.parse(files[rel].decode('utf-8'))
    assert any(isinstance(node,ast.FunctionDef) and node.name==name for node in tree.body),selector
stage_files=['src/trader/admin/ctl/market_source.py','src/trader/risk/paper_config.py','src/trader/store/repos/paper.py','src/trader_domain/paper_financial.py','tests/unit/service/test_native_stage_a_account.py']
machine_files=['src/trader/risk/native_paper.py','src/trader/sys/service/paper_order_records.py','tests/unit/service/test_native_paper_machine_custody.py']
for ref,paths in [(STAGE,stage_files),(MACHINE,machine_files)]:
    assert all(files[rel]==blob(ref,rel) for rel in paths),(ref,paths)
    subprocess.run(['git','merge-base','--is-ancestor',ref,HEAD],cwd=W,check=True)
all_production=subprocess.check_output(['git','diff','--name-only',MACHINE,HEAD,'--','src'],cwd=W,encoding='utf-8').splitlines()
assert not all_production,all_production
out={'grade':'INDEPENDENT_CONTROLLED_TEST_SOURCE_INPUTS_ONLY','head':HEAD,'old_source':OLD,'old6_test_function_AST':'EXACT_dbe_8parametrized_cases','new4_test_functions':new_tests,'manifest9_source_hashes':'ALL_EXACT_frozen_git_objects','literal9_selectors':'ALL_resolve_in_frozen_AST_no_reserved_request_parameter','stagea5_blobs':'EXACT_cb858_supplier','machine3_blobs':'EXACT_79ea_supplier','no_production_delta_from79ea':True,'supplier_ordinary_ancestors':[STAGE,MACHINE],'test_sha256':hashlib.sha256(files[TEST]).hexdigest(),'native':'ALL_NEW9_UNRUN','review':'Only new4cases/helpers reviewed; prior dbe14/cb858/79ea source reviews reused at exact immutable inputs. No product/test imports, source edits or tests run.'}
p=Q/'E11_CONTROLLED_TEST_INPUT_INVERSE.json'
p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))
