from pathlib import Path
import ast,copy,difflib
base=Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/phase5-continuation/E0/r12-diagnostic-proposal")
a=ast.parse((base/"v2/candidate-test_risk_command.py").read_text());b=ast.parse((base/"v3/candidate-test_risk_command.py").read_text())
fn=next(n for n in ast.walk(a) if isinstance(n,ast.FunctionDef) and n.name=="observe")
x=next(n for n in ast.walk(fn) if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="caught_label")
y=next(n for n in ast.walk(fn) if isinstance(n,ast.If) and isinstance(n.test,ast.Compare) and ast.unparse(n.test)=="type(caught) is virtual.VirtualGenesisUnavailable")
b.body=[n for n in b.body if not isinstance(n,ast.FunctionDef) or n.name!="_r12_native_exception_label"]
class Inline(ast.NodeTransformer):
 def visit_Assign(self,n):
  if isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=="_r12_native_exception_label":return copy.deepcopy([x,y])
  return self.generic_visit(n)
b=Inline().visit(b)
print("\n".join(list(difflib.unified_diff(ast.dump(a,include_attributes=False,indent=2).splitlines(),ast.dump(b,include_attributes=False,indent=2).splitlines(),n=2))[:65]))