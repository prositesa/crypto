from pathlib import Path
import ast,copy,hashlib,json,types
E=Path(__file__).parent
logical='src/trader/risk/native_paper.py'
before=(E/'original'/logical).read_bytes();after=(E/'candidate'/logical).read_bytes()
a=ast.parse(before.decode('utf-8'));b=ast.parse(after.decode('utf-8'))
oldkind=next(n for n in a.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperRiskRepository')
newkind=next(n for n in b.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperRiskRepository')
names=('commit_primary_query_async','release_primary_query_disposition')
old={n.name:n for n in oldkind.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names}
old['_query_disposition_cell']=next(n for n in a.body if isinstance(n,ast.FunctionDef) and n.name=='_query_disposition_cell')
factory=next(n for n in b.body if isinstance(n,ast.FunctionDef) and n.name=='_complete_native_query_dispositions')
new={n.name:n for n in factory.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in (*names,'_query_disposition_cell')}
class Inverse(ast.NodeTransformer):
 def visit_Name(self,n):
  if n.id=='dispositions':n.id='_QUERY_DISPOSITIONS'
  return n
rows=[]
for name in old:
 n=Inverse().visit(copy.deepcopy(new[name]))
 if name in names:n.args.args[0].annotation=None
 assert ast.dump(n,include_attributes=False)==ast.dump(old[name],include_attributes=False),name
 rows.append({'name':name,'whole_ast_and_body_exact_after_registryName_and_typedSelf_inverse':True})
# Class is exact except replacing the two original method positions with static-only declarations.
for n in newkind.body[:]:
 if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='TYPE_CHECKING' and len(n.body)==1 and isinstance(n.body[0],(ast.FunctionDef,ast.AsyncFunctionDef)) and n.body[0].name in names:
  decl=n.body[0];assert ast.dump(decl.args,include_attributes=False)==ast.dump(old[decl.name].args,include_attributes=False)
  assert ast.dump(decl.returns,include_attributes=False)==ast.dump(old[decl.name].returns,include_attributes=False)
  assert len(decl.body)==1 and isinstance(decl.body[0],ast.Expr) and isinstance(decl.body[0].value,ast.Constant) and decl.body[0].value.value is Ellipsis
  newkind.body[newkind.body.index(n)]=old[decl.name]
assert ast.dump(newkind,include_attributes=False)==ast.dump(oldkind,include_attributes=False)
# Every unaffected top-level node is exact; only factory/call + raw registry/alias/check differ.
def key(n):
 if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):return(type(n).__name__,n.name)
 if isinstance(n,ast.Assign):return('Assign',ast.dump(n.targets[0],include_attributes=False))
 if isinstance(n,ast.AnnAssign):return('AnnAssign',ast.dump(n.target,include_attributes=False))
 return(type(n).__name__,getattr(n,'lineno',-1))
removed={'_QUERY_DISPOSITIONS','_QUERY_DISPOSITION_REGISTRY_ORIGINAL','_query_disposition_cell'}
filtered_a=[]
for n in a.body:
 if isinstance(n,(ast.Assign,ast.AnnAssign)) and any(isinstance(v,ast.Name) and v.id in removed for v in (n.targets if isinstance(n,ast.Assign) else [n.target])):continue
 if isinstance(n,ast.FunctionDef) and n.name=='_query_disposition_cell':continue
 if isinstance(n,ast.FunctionDef) and n.name=='_journal_repository_definition':
  n=copy.deepcopy(n);n.body=[v for v in n.body if not(isinstance(v,ast.If) and isinstance(v.test,ast.Compare) and isinstance(v.test.left,ast.Name) and v.test.left.id=='_QUERY_DISPOSITIONS')]
 filtered_a.append(n)
filtered_b=[n for n in b.body if not(isinstance(n,ast.FunctionDef) and n.name=='_complete_native_query_dispositions') and not(isinstance(n,ast.Assign) and any(isinstance(v,ast.Name) and v.id=='_query_disposition_cell' for v in n.targets))]
assert ast.dump(ast.Module(body=filtered_a,type_ignores=[]),include_attributes=False)==ast.dump(ast.Module(body=filtered_b,type_ignores=[]),include_attributes=False)
code=compile(after,str(E/'candidate'/logical),'exec',dont_inherit=True)
family=next(v for v in code.co_consts if isinstance(v,types.CodeType) and v.co_name=='_complete_native_query_dispositions')
closures={v.co_name:v.co_freevars for v in family.co_consts if isinstance(v,types.CodeType) and v.co_name in (*names,'_query_disposition_cell')}
assert closures=={'commit_primary_query_async':('dispositions',),'release_primary_query_disposition':('_query_disposition_cell','dispositions'),'_query_disposition_cell':('dispositions',)},closures
store='src/trader/store/repos/paper.py';sb=(E/'original'/store).read_bytes();sa=(E/'candidate'/store).read_bytes()
reconstructed=sa.decode('utf-8').replace('            "_QueryDisposition",\n','            "_QUERY_DISPOSITIONS",\n            "_QueryDisposition",\n',1).replace('            "_QUERY_DISPOSITION_FUNCTIONS",\n','            "_QUERY_DISPOSITION_FUNCTIONS",\n            "_QUERY_DISPOSITION_REGISTRY_ORIGINAL",\n',1)
assert reconstructed.encode('utf-8')==sb
out={'status':'SOURCE_PROJECTION_PASS_STATIC1_RUFF_RED_PRESERVED','source':hashlib.sha256(after).hexdigest(),'original':hashlib.sha256(before).hexdigest(),'functions':rows,'original_class_ast_restored':True,'whole_other_module_ast_exact':True,'four_tuple_abi_unchanged':True,'runtime_installed_before_existing_census_and_layout':factory.lineno<next(n.lineno for n in b.body if isinstance(n,ast.Assign) and any(isinstance(v,ast.Name) and v.id=='_NATIVE_PAPER_JOURNAL_CLASS' for v in n.targets)),'compiled_only_closure_freevars':closures,'store_raw_byte_inverse_exact':True,'runtime':'UNRUN'}
(E/'SOURCE_PROJECTION_R1.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2))
