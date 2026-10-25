from pathlib import Path
import ast,hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/cli-integration-candidate/v3'
ready=base/'source-ready.json'
assert hashlib.sha256(ready.read_bytes()).hexdigest()=='9b3cc3131698d65a4365ff5a5ede88b636c0404ae3a61388a3d6329053e331fd'
record=json.loads(ready.read_text())
row=record['source'][0]
before=Path(row['before']['path']).read_bytes()
after=Path(row['candidate']['path']).read_bytes()
assert hashlib.sha256(before).hexdigest()==row['before']['sha256']
assert hashlib.sha256(after).hexdigest()==row['candidate']['sha256']
left,right=ast.parse(before),ast.parse(after)
def assertions(t): return [ast.dump(n,include_attributes=False) for n in ast.walk(t) if isinstance(n,ast.Assert)]
def patches(t): return [ast.dump(n,include_attributes=False) for n in ast.walk(t) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='setattr']
assert assertions(left)==assertions(right) and len(assertions(left))==62
assert patches(left)==patches(right)
changed_refs=0
for node in ast.walk(right):
    if isinstance(node,ast.Assign) and isinstance(node.value,ast.Name) and node.value.id in {'read_key_intake','derive_intake'}:
        node.value=ast.Attribute(value=ast.Name(id='production',ctx=ast.Load()),attr=node.value.id,ctx=ast.Load())
        changed_refs+=1
    elif isinstance(node,ast.ImportFrom):
        if node.module=='trader.admin.vault.fileformat': node.names=[n for n in node.names if n.name!='derive_intake']
        if node.module=='trader.admin.vault.vaultkey': node.names=[n for n in node.names if n.name!='read_key_intake']
assert changed_refs==4
assert ast.dump(left,include_attributes=False)==ast.dump(right,include_attributes=False)
proof={'status':'ROOT_INDEPENDENT_ONE_TEST_DELTA_CLOSED','reviewer':'/root','issues':[],'source_ready_sha256':hashlib.sha256(ready.read_bytes()).hexdigest(),'before_sha256':row['before']['sha256'],'source_sha256':row['candidate']['sha256'],'exact_reversal':'Only two defining-module import aliases and four original-reference Assign bindings; wholeASTotherwiseexact. Both functions are the same actual direct imports in production. No prior override before capture in these fixtures.','assertions62_exact':True,'all_production_alias_monkeypatch_calls_AST_exact':True,'actual_runtime_imports_tests_mypy_native':0}
p=base/'root-independent-review.json'
assert not p.exists()
p.write_text(json.dumps(proof,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'receipt':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'issues':[]}),flush=True)