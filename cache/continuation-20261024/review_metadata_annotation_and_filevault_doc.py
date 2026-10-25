from pathlib import Path
import ast,hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base=root/'.cache/continuation-20261024'
m=base/'linux-runtime-reconciliation/functional-metadata-candidate-v3'
ready=m/'proof/source-ready.json'
assert hashlib.sha256(ready.read_bytes()).hexdigest()=='2e2bc18ee99aa0ebe71bda8d50d37797d68318c822f64136c1d2f4f8b27ac385'
record=json.loads(ready.read_text())
row=record['files'][0]
before=(tree/row['path']).read_bytes()
after=(Path(record['source_root'])/row['path']).read_bytes()
assert hashlib.sha256(before).hexdigest()==row['before_sha256']
assert hashlib.sha256(after).hexdigest()==row['sha256']
a,b=ast.parse(before),ast.parse(after)
removed=0
for node in ast.walk(b):
    if isinstance(node,ast.FunctionDef) and node.name=='scan_primitive_imports':
        found=[n for n in node.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='names']
        assert len(found)==1 and found[0].value is None and ast.unparse(found[0].annotation)=='Iterable[str]'
        node.body.remove(found[0])
        removed+=1
assert removed==1 and ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
p=m/'proof/root-independent-review.json'
assert not p.exists()
proof={'status':'ROOT_INDEPENDENT_SOURCE_DELTA_CLOSED','issues':[],'reviewer':'/root','source_ready_sha256':hashlib.sha256(ready.read_bytes()).hexdigest(),'source_sha256':row['sha256'],'whole_AST_exact_after_one_uninitialized_local_annotation_removed':True,'runtime_native_imports_tests_mypy':0,'reuse':'167 actual native passes retained; no functional replay for local annotation. Actual typecheck still required.'}
p.write_text(json.dumps(proof,indent=2),encoding='utf-8',newline='\n')
print('METADATA_PEER',hashlib.sha256(p.read_bytes()).hexdigest(),flush=True)
v=base/'windows-runtime-audit/linux-vault-recovery/transaction-owner-candidate-v5'
ready=v/'proof/source-ready.json'
assert hashlib.sha256(ready.read_bytes()).hexdigest()=='72942d62f9d73358f0b044a2794f9df92e8de6149f403c149c83111b87519d3c'
record=json.loads(ready.read_text())
before=(tree/record['path']).read_bytes()
after=(Path(record['candidate_root'])/record['path']).read_bytes()
assert hashlib.sha256(before).hexdigest()==record['v4_sha256']
assert hashlib.sha256(after).hexdigest()==record['sha256']
a,b=ast.parse(before),ast.parse(after)
for t in (a,b):
    assert isinstance(t.body[0],ast.Expr) and isinstance(t.body[0].value,ast.Constant) and isinstance(t.body[0].value.value,str)
doc=ast.get_docstring(b)
assert doc and all(s in doc for s in ['Owner document:','Q-SI3-1/A3','L6','SI9'])
a.body.pop(0)
b.body.pop(0)
assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
p=v/'proof/root-independent-review.json'
assert not p.exists()
proof={'status':'ROOT_INDEPENDENT_DOC_ONLY_DELTA_CLOSED','issues':[],'reviewer':'/root','source_ready_sha256':hashlib.sha256(ready.read_bytes()).hexdigest(),'source_sha256':record['sha256'],'all_executable_AST_exact':True,'authority':'Existing readmeQ-SI3-1/A3 and LinuxportL6, interimuntilSI9; no acceptance claim.','native_tests_imports_Git':0}
p.write_text(json.dumps(proof,indent=2),encoding='utf-8',newline='\n')
print('FILEVAULT_DOC_PEER',hashlib.sha256(p.read_bytes()).hexdigest(),flush=True)