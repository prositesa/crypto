import ast
import copy
import difflib
import hashlib
import json
import subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024/linux-runtime-reconciliation'
v2=base/'functional-metadata-candidate-v2'
v3=base/'functional-metadata-candidate-v3'
logical='tests/architecture/rules/vault_crypto.py'
old=v2/'source'/logical
wt=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')/logical
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(v2/'proof/source-ready.json')=='a9ad87cf73e594c698fe4565fde480e9d6fab4ff08f04650cb488942cec86e97'
assert sha(old)=='1d5e577837348161bb9824f962daf34117656bf05f361d61a5c10cd20974b00c'
assert wt.read_bytes()==old.read_bytes()
(v3/'proof').mkdir(parents=True,exist_ok=True)
p=v3/'source'/logical
p.parent.mkdir(parents=True,exist_ok=True)
assert not p.exists()
pre=v3/'proof/before.py'
pre.write_bytes(old.read_bytes())
s=old.read_text(encoding='utf-8')
needle='    findings: set[PrimitiveImport] = set()\n    for node in ast.walk(tree):\n'
replacement='    findings: set[PrimitiveImport] = set()\n    names: Iterable[str]\n    for node in ast.walk(tree):\n'
assert s.count(needle)==1
p.write_text(s.replace(needle,replacement),encoding='utf-8')
fmt=subprocess.run([str(root/'.venv/Scripts/ruff.exe'),'format','--stdin-filename',logical,'-'],input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,check=False)
(v3/'proof/format-binary-stdin.log').write_bytes(fmt.stderr)
assert fmt.returncode==0
p.write_bytes(fmt.stdout)
ck=subprocess.run([str(root/'.venv/Scripts/ruff.exe'),'check','--stdin-filename',logical,'-'],input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,check=False)
(v3/'proof/ruff-binary-stdin.log').write_bytes(ck.stdout+ck.stderr)
assert ck.returncode==0,(ck.stdout+ck.stderr).decode('utf-8')
a=ast.parse(pre.read_text(encoding='utf-8'))
z=ast.parse(p.read_text(encoding='utf-8'))
normalized=copy.deepcopy(z)
function=next(n for n in normalized.body if isinstance(n,ast.FunctionDef) and n.name=='scan_primitive_imports')
annotations=[n for n in function.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='names']
assert len(annotations)==1 and annotations[0].value is None
assert ast.dump(annotations[0].annotation,include_attributes=False)==ast.dump(ast.parse('Iterable[str]',mode='eval').body,include_attributes=False)
function.body.remove(annotations[0])
assert ast.dump(a,include_attributes=False)==ast.dump(normalized,include_attributes=False)
patch=''.join(difflib.unified_diff(pre.read_text(encoding='utf-8').splitlines(keepends=True),p.read_text(encoding='utf-8').splitlines(keepends=True),fromfile='a/'+logical,tofile='b/'+logical))
(v3/'proof/v2-to-v3.patch').write_text(patch,encoding='utf-8')
r={'status':'FROZEN_METADATA_V3_ONE_FILE_ANNOTATION_ONLY_PEER_TYPECHECK_PENDING','source_root':str(v3/'source'),'files':[{'path':logical,'before_sha256':sha(pre),'sha256':sha(p),'bytes':p.stat().st_size}],'v2_source_ready_sha256':sha(v2/'proof/source-ready.json'),'actual_WT_before_exact':True,'AST_delta':'Exactly one local uninitialized names: Iterable[str] annotation in scan_primitive_imports. Generator and tuple branches each satisfy Iterable[str]. Existing Iterable import is reused. Whole module AST exact after removing that annotation; no assignment/call/predicate/iteration/import changes.','runtime_proof':'Function-local annotation has no initializer or value; preserves every runtime statement and data path. This is a type-inference correction, not a functional rewrite or an ignore.','patch_sha256':sha(v3/'proof/v2-to-v3.patch'),'checks':{'Ruff_binary_logical':ck.returncode,'format_binary_logical':fmt.returncode,'AST_annotation_only':True,'mypy_native_tests_imports':0},'reuse':{'ROOT_reported_native_source':'af5','native_pins':1301,'native_passes':167,'native_raw_sha256':'546ece5ed32cad41804982364efe1ad475aab5843dfab21819099b967ac8696f','actual39_mypy_before_raw_sha256':'26212304b9226d9d0e96f436805fbb7072a27a5d455024846cff6a1c18d07958','policy':'No167 replay or new functional credit; preserve original V2 and native raw. ROOT owns independent peer, exact apply and affected typecheck.'},'actions':{'tracked_source_Git_docs':0,'project_imports_tests_native_mypy_mirror':0},'next':'ROOT independent source peer then applies only this file and checks the changed typing diagnostic; no ordinary native replay justified by this annotation-only delta.'}
out=v3/'proof/source-ready.json'
out.write_text(json.dumps(r,indent=2,ensure_ascii=True)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out),'producer_sha256':sha(p),'patch_sha256':r['patch_sha256']},indent=2))
