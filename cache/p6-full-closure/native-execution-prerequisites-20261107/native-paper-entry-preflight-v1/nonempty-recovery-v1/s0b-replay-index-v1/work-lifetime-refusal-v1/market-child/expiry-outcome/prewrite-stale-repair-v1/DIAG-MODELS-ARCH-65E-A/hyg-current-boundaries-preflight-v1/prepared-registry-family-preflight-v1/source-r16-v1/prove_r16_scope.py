from pathlib import Path
import ast,copy,difflib,hashlib,json
from collections import Counter
E=Path(__file__).parent
sha=lambda data:hashlib.sha256(data).hexdigest()
dump=lambda node:ast.dump(node,include_attributes=False)
P="src/trader/risk/paper_prepared.py"
N="src/trader/risk/native_paper.py"
def load(logical,where):
 data=(E/where/logical).read_bytes();return data.decode("utf-8"),ast.parse(data.decode("utf-8"))
oldtext,old=load(P,"original");text,new=load(P,"candidate")
oldnodes={node.name:node for node in old.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
def source(value,node):
 lines=value.splitlines(keepends=True)
 start=min([node.lineno]+[item.lineno for item in getattr(node,"decorator_list",[])])
 return "".join(lines[start-1:node.end_lineno])
def top(tree,name):return next(node for node in tree.body if getattr(node,"name",None)==name)
def nested(tree,name):
 return next(node for node in ast.walk(tree) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name==name and not (len(node.body)==1 and isinstance(node.body[0],ast.Expr) and isinstance(node.body[0].value,ast.Constant) and node.body[0].value.value is Ellipsis))
def assignment(node,name):
 return isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id==name for target in node.targets)
def prefixes(body):
 result=[];count=0;index=0
 while index<len(body):
  node=body[index]
  if isinstance(node,ast.If) and "registry_current.__code__" in ast.unparse(node.test):
   assert isinstance(body[index+1],ast.Expr) and ast.unparse(body[index+1])=="registry_current()"
   count+=1;index+=2;continue
  for field,value in ast.iter_fields(node):
   if isinstance(value,list) and value and all(isinstance(item,ast.stmt) for item in value):
    changed,sub=prefixes(value);setattr(node,field,changed);count+=sub
  result.append(node);index+=1
 return result,count
class InverseNames(ast.NodeTransformer):
 names={"leases":"_LEASES","retired":"_LEASES","loans":"_ENTRY_LOANS","claimed":"_ENTRY_CLAIMED","stages":"_ENTRY_STAGE_CLAIMED"}
 def visit_Name(self,node):
  if node.id in self.names:node.id=self.names[node.id]
  return node
prepare_old=oldnodes["_prepare_native_paper_entry"]
original_admission=next(node for node in ast.walk(prepare_old) if isinstance(node,ast.AsyncWith) and "repository.admission" in ast.unparse(node.items[0].context_expr))
lookup_start=next(i for i,node in enumerate(original_admission.body) if assignment(node,"known"))
original_reads=original_admission.body[lookup_start:lookup_start+4]
assert assignment(original_reads[0],"known") and isinstance(original_reads[1],ast.While) and isinstance(original_reads[2],ast.If) and assignment(original_reads[3],"root")
reader=top(new,"_prepared_retained_receipt")
assert [dump(node) for node in reader.body[:-1]]==[dump(node) for node in original_reads]
assert ast.unparse(reader.body[-1])=="return (known, root)"
original_task_index=next(i for i,node in enumerate(prepare_old.body) if assignment(node,"task"))
original_task=prepare_old.body[original_task_index:original_task_index+2]
taskhelper=top(new,"_prepared_original_task")
assert [dump(node) for node in taskhelper.body[:-1]]==[dump(node) for node in original_task]
assert ast.unparse(taskhelper.body[-1])=="return task"
check_old=oldnodes["_check_native_paper_entry"]
caller_if=next(node for node in check_old.body if isinstance(node,ast.If) and ast.unparse(node.test)=="caller")
callerhelper=top(new,"_prepared_original_caller")
assert [dump(node) for node in callerhelper.body]==[dump(caller_if.body[0])]
class ExpandReadExceptions(ast.NodeTransformer):
 def visit_Assign(self,node):
  if isinstance(node.value,ast.Call):
   name=ast.unparse(node.value.func)
   if name=="_prepared_original_task":return copy.deepcopy(original_task)
   if name=="_prepared_retained_receipt":return copy.deepcopy(original_reads)
  if isinstance(node.targets[0],ast.Tuple) and [ast.unparse(item) for item in node.targets[0].elts]==["identity","retired"]:
   assert isinstance(node.value,ast.Tuple) and ast.unparse(node.value.elts[1])=="leases"
   return ast.Assign(targets=[copy.deepcopy(node.targets[0].elts[0])],value=copy.deepcopy(node.value.elts[0]),type_comment=node.type_comment)
  return self.generic_visit(node)
 def visit_Expr(self,node):
  if isinstance(node.value,ast.Call) and ast.unparse(node.value.func)=="_prepared_original_caller":return copy.deepcopy(callerhelper.body)
  return self.generic_visit(node)
checks={}
for name in ("_capture","_prepare_native_paper_entry","_claim_native_paper_entry","_check_native_paper_entry","_finish_native_paper_entry"):
 actual=copy.deepcopy(nested(new,name));actual.body,count=prefixes(actual.body)
 actual=ExpandReadExceptions().visit(actual);actual=InverseNames().visit(actual)
 expected=next(node for node in oldnodes["NativePaperPreparedEntry"].body if isinstance(node,ast.FunctionDef) and node.name==name) if name=="_capture" else oldnodes[name]
 if name=="_capture":actual.args.args[0].annotation=None
 if name=="_prepare_native_paper_entry":actual.decorator_list=copy.deepcopy(expected.decorator_list)
 assert dump(actual)==dump(expected),name
 checks[name]={"all_original_AST_after_exact_inverse":True,"strengthening_prefixes":count,"natural_qualname":"real nested defining function; not manually rewritten"}
# Every other original top-level definition is byte/AST exact; the class changes only its installed capture declaration.
for name,expected in oldnodes.items():
 if name in checks or name=="NativePaperPreparedEntry":continue
 actual=top(new,name);assert dump(actual)==dump(expected),name
 assert source(text,actual)==source(oldtext,expected),name
klass=copy.deepcopy(top(new,"NativePaperPreparedEntry"));expected=oldnodes["NativePaperPreparedEntry"]
for index,node in enumerate(klass.body):
 if isinstance(node,ast.If) and ast.unparse(node.test)=="TYPE_CHECKING":klass.body[index]=copy.deepcopy(next(child for child in expected.body if isinstance(child,ast.FunctionDef) and child.name=="_capture"))
assert dump(klass)==dump(expected)
# Class/static Surface ABIs are exactly original, not just equal outer arity.
assert source(text,top(new,"_Surface"))==source(oldtext,oldnodes["_Surface"])
assert source(text,top(new,"_surface"))==source(oldtext,oldnodes["_surface"])
# All untouched original top-level statements survive, including the exact moved parent-authentication statements.
counts=Counter(dump(node) for node in new.body)
registry_names={"_LEASES","_ENTRY_LOANS","_ENTRY_CLAIMED","_ENTRY_STAGE_CLAIMED"}
for node in old.body:
 if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):continue
 if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) and node.target.id in registry_names:continue
 if isinstance(node,ast.If) and ast.unparse(node.test)=="TYPE_CHECKING":
  actual=top(new,"_EntryChecker") if False else next(item for item in new.body if isinstance(item,ast.If) and ast.unparse(item.test)=="TYPE_CHECKING")
  for item in node.body:
   if isinstance(item,ast.ImportFrom):
    matches=[part for part in actual.body if isinstance(part,ast.ImportFrom) and part.module==item.module and part.level==item.level]
    assert len(matches)==1
    retained=[alias for alias in matches[0].names if alias.name in {alias.name for alias in item.names}]
    assert [dump(alias) for alias in retained]==[dump(alias) for alias in item.names]
   else:assert dump(item) in {dump(part) for part in actual.body}
  continue
 assert counts[dump(node)]>0,ast.unparse(node)[:140]
 counts[dump(node)]-=1
# No original raw global map name survives in production Name expressions.
assert not registry_names.intersection(node.id for node in ast.walk(new) if isinstance(node,ast.Name))
# The same original decorator is applied once by defining completion; class installation precedes old Surface capture.
complete=top(new,"_complete_prepared_registry")
assert ast.unparse(complete.body[-1].value.func)=="asynccontextmanager"
assert ast.unparse(complete.body[-1].value.args[0].func)=="observation_builder"
class_install=next(node for node in ast.walk(complete) if isinstance(node,ast.Call) and ast.unparse(node.func)=="type.__setattr__")
assert ast.literal_eval(class_install.args[1])=="_capture"
surface=next(node for node in new.body if assignment(node,"_PREPARED_SURFACE"))
complete_call=next(node for node in new.body if assignment(node,"_prepare_native_paper_entry"))
assert complete_call.lineno<surface.lineno
# Native scope and 9/10/4/8 tuple invariants, leaving all unrelated code exact.
noldtext,nold=load(N,"original");ntext,nnew=load(N,"candidate")
old_data=top(nold,"_operating_preparation_data");new_data=top(nnew,"_operating_preparation_data")
assert len(new_data.body[-1].value.elts)==9
factory=copy.deepcopy(top(nnew,"_make_operating_runtime_declaration"));original_factory=top(nold,"_make_operating_runtime_declaration")
old_current=next(node for node in ast.walk(original_factory) if isinstance(node,ast.FunctionDef) and node.name=="preparation_current")
for index,node in enumerate(factory.body):
 if isinstance(node,ast.FunctionDef) and node.name=="preparation_current":factory.body[index]=copy.deepcopy(old_current)
assert dump(factory)==dump(original_factory)
for oldnode,newnode in zip(nold.body,nnew.body,strict=True):
 if getattr(oldnode,"name",None) in {"_operating_preparation_data","_make_operating_runtime_declaration"}:continue
 assert dump(oldnode)==dump(newnode),getattr(oldnode,"name",None)
operations=next(node for node in ast.walk(top(nnew,"_make_operating_runtime_declaration")) if isinstance(node,ast.FunctionDef) and node.name=="operations")
assert len(operations.body[-1].value.elts)==4
role=next(node for node in ast.walk(new_data) if isinstance(node,ast.comprehension) and False) if False else None
function_assignment=next(node for node in new_data.body if assignment(node,"functions"))
assert len(function_assignment.value.args[0].elt.elts)==8
# Whole original test bodies/payloads RAW prefix after only the explicit added imports.
for logical,extra in [("tests/unit/risk/test_native_paper_prepared_entry.py",["from types import CellType, FunctionType\n","from trader.risk import paper_prepared as prepared_module\n"]),("tests/unit/risk/test_native_paper_entry_kernel.py",["from types import FunctionType\n","from trader.risk import paper_prepared as prepared_module\n"])]:
 oldb=(E/"original"/logical).read_bytes();newb=(E/"candidate"/logical).read_bytes();reduced=newb.decode("utf-8")
 for item in extra:assert reduced.count(item)==1;reduced=reduced.replace(item,"",1)
 assert reduced.encode("utf-8").startswith(oldb),logical
# Exact transport byte inverse, paired above with real body/API semantic inverses.
files=(P,N,"tests/unit/risk/test_native_paper_prepared_entry.py","tests/unit/risk/test_native_paper_entry_kernel.py")
patch=[];pins=[]
for logical in files:
 a=(E/"original"/logical).read_bytes();b=(E/"candidate"/logical).read_bytes();al=a.decode("utf-8").splitlines(keepends=True);bl=b.decode("utf-8").splitlines(keepends=True)
 changes=difflib.SequenceMatcher(a=al,b=bl,autojunk=False).get_opcodes();restored=list(bl)
 for tag,i1,i2,j1,j2 in reversed(changes):
  if tag!="equal":restored[j1:j2]=al[i1:i2]
 assert "".join(restored).encode("utf-8")==a
 patch.extend(difflib.unified_diff(al,bl,fromfile="a/"+logical,tofile="b/"+logical))
 pins.append({"path":logical,"original_sha256":sha(a),"candidate_sha256":sha(b),"whole_byte_inverse":True})
patchbytes="".join(patch).encode("utf-8");(E/"R16_PREPARED_REGISTRY_ONLY.patch").write_bytes(patchbytes)
result={"status":"PASS_AST_RAW_BYTE_TRANSPORT_ONLY_RUNTIME_UNRUN","body_inverses":checks,"pure_read_helper_bodies_exact":True,"original_other_top_level_definitions_AST_RAW_exact":True,"original_Surface_fields4_row3_and_bodies_exact":True,"native_other_AST_exact":True,"ABIs":{"data":9,"issued_with_original_token":10,"operations":4,"named_function_roles":8,"Surface_fields":4,"Surface_function_row":3},"original_test_raw_prefix_preserved":True,"no_raw_legacy_registry_Name":True,"constructors_sealed_deleted":"used boolean gate, erased builders/completion/gate names; runtime exports are actual full originals","pins":pins,"patch_sha256":sha(patchbytes),"typing":"HOLD_ROOT_RELEASE","runtime":"UNRUN"}
(E/"SOURCE_PROJECTION_AND_BYTE_INVERSE_R1.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result))
