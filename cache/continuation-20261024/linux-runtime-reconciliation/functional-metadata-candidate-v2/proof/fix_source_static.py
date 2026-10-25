import ast
import hashlib
import json
from pathlib import Path
import subprocess
root = Path('C:/Users/NSDAA/CRYPTO')
b = root / '.cache/continuation-20261024/linux-runtime-reconciliation/functional-metadata-candidate-v2'
src = b / 'source'
p = src / 'tests/architecture/rules/vault_crypto.py'
s = p.read_text(encoding='utf-8').replace('import keyword\n', 'import keyword\nimport os\n').replace('graph: ImportGraph,', 'graph: "ImportGraph",')
s = s.replace('''        if not package.is_dir() or not (package / "__init__.py").is_file():
            raise PrimitiveScanError(f"source package is missing: {name}")
        paths.update(package.rglob("*.py"))''', '''        if not package.resolve().is_relative_to(root):
            raise PrimitiveScanError("source package leaves this project's src directory")
        if not package.is_dir() or not (package / "__init__.py").is_file():
            raise PrimitiveScanError(f"source package is missing: {name}")
        for directory, subdirectories, filenames in os.walk(package, onerror=_walk_error):
            parent = Path(directory)
            if any((parent / child).is_symlink() for child in subdirectories):
                raise PrimitiveScanError("source package contains a linked directory")
            paths.update(parent / child for child in filenames if child.endswith(".py"))''')
marker = '\ndef scan_primitive_packages(\n'
assert s.count(marker) == 1
s = s.replace(marker, '\ndef _walk_error(error: OSError) -> None:\n    raise PrimitiveScanError("cannot enumerate a configured source package") from error\n\n' + marker)
p.write_text(s, encoding='utf-8')
p = src / 'tests/architecture/test_import_contracts.py'
s = p.read_text(encoding='utf-8')
s = s.replace('from importlinter.domain.contract import InvalidContractOptions\n\n', '')
s = s.replace('import pytest\n', 'import pytest\nfrom importlinter.domain.contract import InvalidContractOptions\n')
s = s.replace('''        "vault_primitive_imports: tests.architecture.rules.vault_crypto.VaultPrimitiveImportContract"
''', '''        "vault_primitive_imports: "
        "tests.architecture.rules.vault_crypto.VaultPrimitiveImportContract"
''')
p.write_text(s, encoding='utf-8')
rows=[]
for logical in ('tests/architecture/rules/vault_crypto.py', 'tests/architecture/test_import_contracts.py'):
    p=src/logical
    fmt=subprocess.run([str(root/'.venv/Scripts/ruff.exe'), 'format', '--stdin-filename', logical, '-'], input=p.read_bytes(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=root, check=False)
    (b/'proof'/(p.stem+'-format-r2.log')).write_bytes(fmt.stderr)
    assert fmt.returncode == 0
    ast.parse(fmt.stdout)
    p.write_bytes(fmt.stdout)
    ck=subprocess.run([str(root/'.venv/Scripts/ruff.exe'), 'check', '--stdin-filename', logical, '-'], input=p.read_bytes(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=root, check=False)
    (b/'proof'/(p.stem+'-ruff-r2.log')).write_bytes(ck.stdout+ck.stderr)
    rows.append({'path':logical,'format':fmt.returncode,'ruff':ck.returncode,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    print((ck.stdout+ck.stderr).decode('utf-8'))
(b/'proof/static-r2.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
print(json.dumps(rows,indent=2))
