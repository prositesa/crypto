from pathlib import Path
import ast,copy,hashlib,json,subprocess
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-approved-vendor-control')
old=(p/'before/scripts/linux_gate.py').read_text(encoding='utf-8');new=(p/'candidate/scripts/linux_gate.py').read_text(encoding='utf-8')
def segments(text):
 out={}
 for n in ast.parse(text).body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):name=n.name
  elif isinstance(n,(ast.Assign,ast.AnnAssign)):
   ts=n.targets if isinstance(n,ast.Assign) else [n.target];name=ts[0].id if len(ts)==1 and isinstance(ts[0],ast.Name) else ''
  else:continue
  if name:out[name]=ast.get_source_segment(text,n)
 return out
before,after=segments(old),segments(new);protected=('_ROOT_ROLE_CLEAN','_ROOT_ROLE_MKRUN','_ROOT_NATIVE_NAMESPACE_SOURCE','RouterLock','_RootRoleScope','_root_role_inner_retire','_root_role_host_cleanup','root_role_clean_command','root_role_start_command','root_role_mkrun_command','check_target','target_command','target_answer_problems')
assert all(before[n]==after[n] for n in protected)
changes=[]
for name in sorted(before.keys()&after.keys()):
 if before[name]==after[name]:continue
 prior=hashlib.sha256(before[name].encode()).hexdigest();current=hashlib.sha256(after[name].encode()).hexdigest();consumers=[]
 for leaf in ('test_linux_gate_router.py','test_linux_gate_precondition.py','test_linux_gate_retire.py'):
  f=p/'candidate/tests/unit/scaffold'/leaf;s=f.read_text(encoding='utf-8')
  baseline=(p/'before/tests/unit/scaffold'/leaf).read_text(encoding='utf-8')
  expected=baseline.count(prior)
  if expected:
   count=s.count(prior)
   if count:
    assert count==expected;s=s.replace(prior,current);f.write_text(s,encoding='utf-8',newline='\n')
   else: assert s.count(current)==expected
   consumers.append({'path':'tests/unit/scaffold/'+leaf,'count':expected,'replaced_this_revision':count})
 changes.append({'name':name,'before_sha256':prior,'after_sha256':current,'consumers':consumers})
# Native program AST: only bounded metadata validation and the payload call change.
def program(text):
 ns={};start=None
 for n in ast.parse(text).body:
  if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name):
   if n.target.id=='_ROOT_NATIVE_NAMESPACE_SOURCE':ns['namespace']=ast.literal_eval(n.value)
   if n.target.id=='_ROOT_ROLE_START':start=n.value
 assert isinstance(start,ast.BinOp)
 return ast.parse(ns['namespace']+ast.literal_eval(start.right))
a,b=program(old),program(new);fa={n.name:n for n in a.body if isinstance(n,ast.FunctionDef)};fb={n.name:n for n in b.body if isinstance(n,ast.FunctionDef)}
unchanged=sorted(n for n in fa if ast.dump(fa[n])==ast.dump(fb[n]));assert set(fa)-set(unchanged)=={'rows_ok','unpack'}
assert set(fb)-set(fa)=={'approved_payload_rows'}
class Normalize(ast.NodeTransformer):
 def visit_Call(self,node):
  self.generic_visit(node)
  if isinstance(node.func,ast.Name) and node.func.id=='unpack':node.keywords=[k for k in node.keywords if k.arg!='approved']
  return node
b=Normalize().visit(copy.deepcopy(b))
b.body=[copy.deepcopy(fa[n.name]) if isinstance(n,ast.FunctionDef) and n.name in {'rows_ok','unpack'} else n for n in b.body if not (isinstance(n,ast.FunctionDef) and n.name=='approved_payload_rows')]
assert ast.dump(a)==ast.dump(b),'unexpected native bootstrap AST change'
record={'base_projection':'4177daafeb8bc5ec4c1b5c1b890641a857508b29 + immutable brain-role-native-control.full-index.patch','protected_byte_identical':list(protected),'changed_source_segments':changes,'bootstrap_ast_proof':{'parses':True,'only_added_definition':'approved_payload_rows','only_changed_definitions':['rows_ok','unpack'],'all_other_definitions_byte_equivalent_ast':unchanged,'only_other_change':'payload unpack receives approved metadata decision; source unpack unchanged','native180_seconds_unchanged':True,'payload_pack128MiB_unchanged':True,'source_member32MiB_default_unchanged':True}}
(p/'GATE_HASH_CONSUMERS.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'protected':len(protected),'changed_anchors_with_pins':[r for r in changes if r['consumers']],'bootstrap_ast':'PASS'},indent=2))