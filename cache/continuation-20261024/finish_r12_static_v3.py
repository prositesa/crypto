from pathlib import Path
import ast,copy,hashlib,json,subprocess
root=Path("C:/Users/NSDAA/CRYPTO");pr=root/".claude/worktrees/codex-p5-e0-guardrails";base=root/".cache/continuation-20261024/phase5-continuation/E0";out=base/"r12-diagnostic-proposal/v3";p=out/"candidate-test_risk_command.py";assert p.exists() and not(out/"source-ready.json").exists()
a=ast.parse((base/"r12-diagnostic-proposal/v2/candidate-test_risk_command.py").read_text());b=ast.parse(p.read_text())
fn=next(n for n in ast.walk(a) if isinstance(n,ast.FunctionDef) and n.name=="observe")
x=next(n for n in ast.walk(fn) if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="caught_label")
y=next(n for n in ast.walk(fn) if isinstance(n,ast.If) and isinstance(n.test,ast.Compare) and ast.unparse(n.test)=="type(caught) is virtual.VirtualGenesisUnavailable")
b.body=[n for n in b.body if not isinstance(n,ast.FunctionDef) or n.name!="_r12_native_exception_label"]
class Inline(ast.NodeTransformer):
 def visit_Assign(self,n):
  if isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=="_r12_native_exception_label":
   assert [ast.unparse(z) for z in n.value.args]==["caught","virtual.VirtualGenesisUnavailable"]
   return copy.deepcopy([x,y])
  return self.generic_visit(n)
b=Inline().visit(b);assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
(out/"inverse-verified.json").write_text(json.dumps({"AST_inverse_exact":True,"first_helper_failure_preserved":"fix_r12_diagnostic_static_v3.py stoppedbeforestatics/no trackedwrites; standalone inverse readfromactualfrozenbytes nowverified"},indent=2)+"\n",encoding="utf-8")
original=(root/".cache/continuation-20261024/fix_r12_diagnostic_static_v3.py").read_text()
exec(compile(original[original.index("checks=[]"):],"finish-r12-static-tail","exec"))