from pathlib import Path
import ast
import sys
sys.stdout.reconfigure(encoding='utf-8')
p = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/format-key-candidate/source/src/trader/admin/vault/fileformat.py')
tree = ast.parse(p.read_text(encoding='utf-8'))
for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in ('FileKeys', 'derive_intake'):
        print(ast.unparse(node))
