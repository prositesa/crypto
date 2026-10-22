"""Account for the exact finite test-only lint repair; no imports or execution."""
import ast
import copy
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
REL="tests/safebox/vault/test_held_index_auth.py"
oldpath=HERE/"statics/run-1792649524712011500-check/source"/REL
newpath=HERE/"source"/REL
oldraw,newraw=oldpath.read_bytes(),newpath.read_bytes()
old,new=ast.parse(oldraw),ast.parse(newraw)
dump=lambda n:ast.dump(n,include_attributes=False)
sha=lambda raw:hashlib.sha256(raw).hexdigest()
assert len(old.body)==len(new.body)
oldcontrol=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name=="test_active_read_control_survives_caller_cleanup_with_a_distinct_control")
newcontrol=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name==oldcontrol.name)
oldwith=next(n for n in oldcontrol.body if isinstance(n,ast.With))
helper=next(n for n in newcontrol.body if isinstance(n,ast.FunctionDef) and n.name=="run_with_owned_cleanup")
newwith=next(n for n in newcontrol.body if isinstance(n,ast.With))
assert len(helper.body)==1 and dump(helper.body[0])==dump(oldwith.body[0])
assert dump(newwith.body[0])==dump(ast.parse("run_with_owned_cleanup()").body[0])
assert len(newwith.body)==1

class Normalize(ast.NodeTransformer):
 def visit_FunctionDef(self,node):
  if node.name==oldcontrol.name:
   found=next((v for v in node.body if isinstance(v,ast.FunctionDef) and v.name=="run_with_owned_cleanup"),None)
   if found is not None:
    node.body.remove(found)
    block=next(v for v in node.body if isinstance(v,ast.With))
    block.body=copy.deepcopy(found.body)
  return self.generic_visit(node)
 def visit_Assert(self,node):
  if isinstance(node.test,ast.BoolOp) and isinstance(node.test.op,ast.And):
   return [ast.Assert(test=v,msg=copy.deepcopy(node.msg)) for v in node.test.values]
  return node
 def visit_Call(self,node):
  if isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name) and node.func.value.id=="os" and node.func.attr=="replace":
   assert len(node.args)==2 and not node.keywords and isinstance(node.args[0],ast.Name) and node.args[0].id=="path"
   return ast.Call(func=ast.Attribute(value=node.args[0],attr="replace",ctx=ast.Load()),args=node.args[1:],keywords=[])
  return self.generic_visit(node)

assert dump(Normalize().visit(copy.deepcopy(old)))==dump(Normalize().visit(copy.deepcopy(new)))
proof={"status":"AUTHOR_FINITE_TEST_STYLE_INVERSE_WHOLE_MODULE_AST_EXACT","before_sha256":sha(oldraw),"after_sha256":sha(newraw),"normalizations":["Flatten only AND-composite assert into same ordered independent assert atoms; failure short-circuits unchanged","os.replace(path,target) becomes the same stdlib Path.replace(target) in the single genuine rename fixture","Extract the exact existing try/finally into nested run_with_owned_cleanup; pytest.raises body becomes one call; inline recovers whole original body"],"whole_module_AST_exact_after_only_declared_normalization":True,"all_original_assertion_atoms_decorators_parameters_oracles_preserved":True,"original_assert_nodes":sum(isinstance(n,ast.Assert) for n in ast.walk(old)),"final_assert_nodes":sum(isinstance(n,ast.Assert) for n in ast.walk(new)),"case_count_runtime_collection_or_product_imports":0}
out=HERE/"test-style-inverse-r11-v1.json"
out.write_bytes((json.dumps(proof,indent=2)+"\n").encode())
print(json.dumps({"proof_sha256":sha(out.read_bytes()),"old_asserts":proof["original_assert_nodes"],"final_asserts":proof["final_assert_nodes"]}))
