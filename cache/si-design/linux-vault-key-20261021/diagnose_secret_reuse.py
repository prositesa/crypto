"""Preserve a preparation-only AST comparator defect; do not execute candidate modules."""
import ast
from pathlib import Path

here=Path(__file__).resolve().parent
repo=here.parents[2]
root=here/'secret-masker-v1/source'
ns={'trader.admin.vault.errors':'trader_safebox.vault.errors',
    'trader.admin.vault.secret':'trader_safebox.vault.secret',
    'trader.admin.vault.scrub':'trader_safebox.vault.scrub',
    'trader.config.secret_scan':'trader_safebox.vault.secret_scan',
    'tests.unit.vault.support':'tests.safebox.vault.support'}
class Normalize(ast.NodeTransformer):
    def visit_Constant(self,node):
        if isinstance(node.value,str):
            for before,after in ns.items():node.value=node.value.replace(before,after)
        return node
    def generic_visit(self,node):
        super().generic_visit(node)
        if isinstance(node,(ast.Module,ast.ClassDef,ast.FunctionDef)) and node.body:
            first=node.body[0]
            if isinstance(first,ast.Expr) and isinstance(first.value,ast.Constant) and isinstance(first.value.value,str):
                node.body=node.body[1:]
        return node
for basename in ['test_secret.py','test_scrub.py','test_masker_floor.py']:
    left={n.name:n for n in ast.parse((repo/'tests/unit/vault'/basename).read_bytes()).body if isinstance(n,ast.FunctionDef)}
    right={n.name:n for n in ast.parse((root/'tests/safebox/vault'/basename).read_bytes()).body if isinstance(n,ast.FunctionDef)}
    for name in right:
        a=ast.dump(Normalize().visit(left[name]),include_attributes=False)
        b=ast.dump(Normalize().visit(right[name]),include_attributes=False)
        if a!=b:
            index=next(i for i,(x,y) in enumerate(zip(a,b,strict=False)) if x!=y)
            print(basename,name,index,a[max(0,index-100):index+150],b[max(0,index-100):index+150])
