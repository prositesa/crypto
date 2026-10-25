import ast, hashlib, json, subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
b=root/'.cache/continuation-20261024/linux-runtime-reconciliation/functional-metadata-candidate-v2'
logical='tests/architecture/test_import_contracts.py'
p=b/'source'/logical
s=p.read_text(encoding='utf-8')
old='''        "vault_primitive_imports: "
        "tests.architecture.rules.vault_crypto.VaultPrimitiveImportContract"
'''
new='''        (
            "vault_primitive_imports: "
            "tests.architecture.rules.vault_crypto.VaultPrimitiveImportContract"
        )
'''
assert s.count(old)==1
before=ast.dump(ast.parse(s),include_attributes=False)
s=s.replace(old,new)
assert before==ast.dump(ast.parse(s),include_attributes=False)
p.write_text(s,encoding='utf-8')
fmt=subprocess.run([str(root/'.venv/Scripts/ruff.exe'),'format','--stdin-filename',logical,'-'],input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,check=False)
assert fmt.returncode==0
assert before==ast.dump(ast.parse(fmt.stdout),include_attributes=False)
p.write_bytes(fmt.stdout)
ck=subprocess.run([str(root/'.venv/Scripts/ruff.exe'),'check','--stdin-filename',logical,'-'],input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,check=False)
(b/'proof/test_import_contracts-format-r3.log').write_bytes(fmt.stderr)
(b/'proof/test_import_contracts-ruff-r3.log').write_bytes(ck.stdout+ck.stderr)
r={'path':logical,'format':fmt.returncode,'ruff':ck.returncode,'AST_exact_style_only':True,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
(b/'proof/static-r3.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
print(json.dumps(r,indent=2));print((ck.stdout+ck.stderr).decode('utf-8'))
