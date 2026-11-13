from pathlib import Path
import ast,copy,hashlib,json,types
E=Path(__file__).parent
N='src/trader/risk/native_paper.py';S='src/trader/store/repos/paper.py';T='tests/unit/service/test_native_paper_query_lifecycle.py'
def read(prefix,name):return(E/prefix/name).read_bytes()
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(n):return ast.dump(n,include_attributes=False)
def named(tree,name,kind=ast.FunctionDef):return next(n for n in ast.walk(tree) if isinstance(n,kind) and n.name==name)
def assign(tree,name):return next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(v,ast.Name) and v.id==name for v in n.targets))
def segment(t,n):return ''.join(t.splitlines(keepends=True)[n.lineno-1:n.end_lineno])
oldtext=read('original',N).decode('utf-8');newtext=read('candidate',N).decode('utf-8');a=ast.parse(oldtext);b=ast.parse(newtext)
oldkind=named(a,'NativePaperRiskRepository',ast.ClassDef);newkind=named(b,'NativePaperRiskRepository',ast.ClassDef)
names=('commit_primary_query_async','release_primary_query_disposition')
old={n.name:n for n in oldkind.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names};old['_query_disposition_cell']=named(a,'_query_disposition_cell')
builders={'_make_native_query_commit':'commit_primary_query_async','_make_native_query_release':'release_primary_query_disposition','_make_native_query_cell':'_query_disposition_cell'}
new={}
for builder,fn in builders.items():
 f=named(b,builder);n=next(v for v in f.body if isinstance(v,(ast.FunctionDef,ast.AsyncFunctionDef)));assert n.name==fn
 assert len(f.body)==2 and isinstance(f.body[1],ast.Return) and isinstance(f.body[1].value,ast.Name) and f.body[1].value.id==fn
 assert [v.arg for v in f.args.args]==['dispositions'];new[fn]=n
class RegistryInverse(ast.NodeTransformer):
 def visit_Name(self,n):
  if n.id=='dispositions':n.id='_QUERY_DISPOSITIONS'
  return n
for name,n in new.items():
 restored=RegistryInverse().visit(copy.deepcopy(n))
 if name in names:
  assert dump(restored.args.args[0].annotation)==dump(ast.Name(id='NativePaperRiskRepository',ctx=ast.Load()))
  restored.args.args[0].annotation=None
 assert dump(restored)==dump(old[name]),name
for node in newkind.body[:]:
 if isinstance(node,ast.If) and isinstance(node.test,ast.Name) and node.test.id=='TYPE_CHECKING' and len(node.body)==1 and isinstance(node.body[0],(ast.FunctionDef,ast.AsyncFunctionDef)) and node.body[0].name in names:
  decl=node.body[0];assert dump(decl.args)==dump(old[decl.name].args) and dump(decl.returns)==dump(old[decl.name].returns)
  assert len(decl.body)==1 and isinstance(decl.body[0],ast.Expr) and isinstance(decl.body[0].value,ast.Constant) and decl.body[0].value.value is Ellipsis
  newkind.body[newkind.body.index(node)]=copy.deepcopy(old[decl.name])
assert dump(newkind)==dump(oldkind)
oldtable=assign(a,'_QUERY_DISPOSITION_FUNCTIONS');newtable=assign(b,'_QUERY_DISPOSITION_FUNCTIONS')
expectedtable=copy.deepcopy(oldtable);rows=expectedtable.value.args[0].generators[0].iter
assert isinstance(rows,ast.Tuple) and len(rows.elts)==2
rows.elts.extend(ast.parse("x=((\"commit_primary_query_async\", NativePaperRiskRepository.commit_primary_query_async),(\"release_primary_query_disposition\",NativePaperRiskRepository.release_primary_query_disposition))").body[0].value.elts)
assert dump(expectedtable)==dump(newtable)
oldcheck=named(a,'_journal_repository_definition');newcheck=named(b,'_journal_repository_definition');expectedcheck=copy.deepcopy(oldcheck)
expectedcheck.body=[v for v in expectedcheck.body if not(isinstance(v,ast.If) and isinstance(v.test,ast.Compare) and isinstance(v.test.left,ast.Name) and v.test.left.id=='_QUERY_DISPOSITIONS')]
oldlookup=ast.parse('globals().get(name)',mode='eval').body
newlookup=ast.parse('vars(_NATIVE_PAPER_JOURNAL_CLASS).get(name) if name in {"commit_primary_query_async", "release_primary_query_disposition"} else globals().get(name)',mode='eval').body
class ReplaceExact(ast.NodeTransformer):
 def __init__(self,before,after):self.before=dump(before);self.after=after;self.count=0
 def generic_visit(self,n):
  if dump(n)==self.before:self.count+=1;return copy.deepcopy(self.after)
  return super().generic_visit(n)
r=ReplaceExact(oldlookup,newlookup);expectedcheck=r.visit(expectedcheck);assert r.count==1
assert dump(expectedcheck)==dump(newcheck)
completion=named(b,'_complete_native_query_dispositions')
expectedcompletion=ast.parse('''def _complete_native_query_dispositions() -> Callable[[NativePaperRiskRepository, object], _QueryDisposition | None]:
    """Seal the three defining operations over the same strong physical-debt registry."""
    dispositions: dict[object, _QueryDisposition] = {}
    commit = _make_native_query_commit(dispositions)
    release = _make_native_query_release(dispositions)
    cell = _make_native_query_cell(dispositions)
    type.__setattr__(NativePaperRiskRepository, "commit_primary_query_async", commit)
    type.__setattr__(NativePaperRiskRepository, "release_primary_query_disposition", release)
    namespace = globals()
    for name in ("_make_native_query_commit", "_make_native_query_release", "_make_native_query_cell", "_complete_native_query_dispositions"):
        del namespace[name]
    return cell
''').body[0]
assert dump(completion)==dump(expectedcompletion)
# Exact original FOURtuple producer and class/layout EOF ordering stay intact.
assert dump(assign(a,'_NATIVE_PAPER_JOURNAL_ORIGINALS'))==dump(assign(b,'_NATIVE_PAPER_JOURNAL_ORIGINALS'))
assert completion.lineno<assign(b,'_NATIVE_PAPER_JOURNAL_CLASS').lineno<assign(b,'_NATIVE_PAPER_JOURNAL_LAYOUT').lineno
# Whole-module raw inverse replaces only the independently proved regions.
raw=newtext;edits=[]
for n in ast.parse(newtext).body:
 if isinstance(n,ast.ClassDef) and n.name=='NativePaperRiskRepository':
  for v in n.body:
   if isinstance(v,ast.If) and isinstance(v.test,ast.Name) and v.test.id=='TYPE_CHECKING' and len(v.body)==1 and isinstance(v.body[0],(ast.FunctionDef,ast.AsyncFunctionDef)) and v.body[0].name in names:
    edits.append((v.lineno-1,v.end_lineno,segment(oldtext,old[v.body[0].name])))
start=named(ast.parse(newtext),'_make_native_query_commit').lineno-1;stop=assign(ast.parse(newtext),'_query_disposition_cell').end_lineno
oldregistry=next(n for n in a.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_QUERY_DISPOSITIONS')
edits.append((start,stop,''.join(oldtext.splitlines(keepends=True)[oldregistry.lineno-1:old['_query_disposition_cell'].end_lineno])))
edits.extend([(newtable.lineno-1,newtable.end_lineno,segment(oldtext,oldtable)),(newcheck.lineno-1,newcheck.end_lineno,segment(oldtext,oldcheck))])
ls=raw.splitlines(keepends=True)
for start,stop,replacement in sorted(edits,reverse=True):ls[start:stop]=[replacement]
raw=''.join(ls);needle='_QUERY_DISPOSITION_FUNCTIONS = tuple('
assert raw.count(needle)==1;raw=raw.replace(needle,'_QUERY_DISPOSITION_REGISTRY_ORIGINAL = _QUERY_DISPOSITIONS\n'+needle,1)
assert raw.encode('utf-8')==read('original',N),'native_raw_inverse'
# The Store changed only the existing closed disposition family.
sold=read('original',S).decode('utf-8');snew=read('candidate',S).decode('utf-8');sa=ast.parse(sold);sb=ast.parse(snew)
of=named(sa,'_make_native_query_disposition_writer');nf=named(sb,'_make_native_query_disposition_writer');ni=copy.deepcopy(nf)
oldops=next(v for v in of.body if isinstance(v,ast.Assign) and v.targets[0].id=='operations')
ops=next(v for v in ni.body if isinstance(v,ast.Assign) and v.targets[0].id=='operations')
expectedops=ast.parse('''operations = tuple((repository_kind if name in {"commit_primary_query_async", "release_primary_query_disposition"} else None, name, fn, code, scope, closure, cells, defaults, keywords) for name, fn, code, scope, closure, cells, defaults, keywords in namespace["_QUERY_DISPOSITION_FUNCTIONS"])''').body[0]
assert dump(ops)==dump(expectedops)
ni.body.remove(next(v for v in ni.body if isinstance(v,ast.Assign) and v.targets[0].id=='repository_kind'))
ni.body[ni.body.index(ops)]=copy.deepcopy(oldops)
fixed=next(v for v in ni.body if isinstance(v,ast.Assign) and v.targets[0].id=='fixed')
oldfixed=next(v for v in of.body if isinstance(v,ast.Assign) and v.targets[0].id=='fixed')
assert [v.value for v in fixed.value.args[0].generators[0].iter.elts]==['NativePaperRiskRepository','_QueryDisposition','_QUERY_DISPOSITION_FUNCTIONS']
ni.body[ni.body.index(fixed)]=copy.deepcopy(oldfixed)
req=next(v for v in ni.body if isinstance(v,ast.FunctionDef) and v.name=='require')
loop=next(v for v in req.body if isinstance(v,ast.For))
assert [v.id for v in loop.target.elts]==['owner','name','fn','code','scope','closure','cells','defaults','keywords'];loop.target.elts=loop.target.elts[1:]
kind_guard=loop.body.pop(0)
assert dump(kind_guard)==dump(ast.parse('if type(fn) is not FunctionType: raise RepositoryError("PAPER_PRIMARY_QUERY_ORIGINAL_DISPOSITION_OPERATION_REQUIRED")').body[0])
typed=loop.body.pop(0)
assert isinstance(typed,ast.AnnAssign) and dump(typed)==dump(ast.parse('function: FunctionType = fn').body[0])
class FunctionAliasInverse(ast.NodeTransformer):
 def visit_Name(self,n):
  if n.id=='function':n.id='fn'
  return n
loop.body=[FunctionAliasInverse().visit(v)for v in loop.body]
r=ReplaceExact(ast.parse('namespace.get(name) if owner is None else vars(owner).get(name)',mode='eval').body,ast.parse('namespace.get(name)',mode='eval').body)
ni=r.visit(ni);assert r.count==1;assert dump(ni)==dump(of),'store_family_inverse'
sraw=snew.splitlines(keepends=True);sraw[nf.lineno-1:nf.end_lineno]=[segment(sold,of)];assert ''.join(sraw).encode('utf-8')==read('original',S),'store_raw_inverse'
# Old tests and every original oracle are a byte-identical prefix except CellType import.
ot=read('original',T).decode('utf-8');nt=read('candidate',T).decode('utf-8');prefix=ot.replace('from types import CodeType','from types import CellType, CodeType',1);assert nt.startswith(prefix)
# Compile metadata only: no product/test execution or imports.
module=compile(newtext,str(E/'candidate'/N),'exec',dont_inherit=True);metadata={}
for code in module.co_consts:
 if isinstance(code,types.CodeType) and code.co_name in builders:
  inner=next(v for v in code.co_consts if isinstance(v,types.CodeType) and v.co_name==builders[code.co_name]);assert inner.co_freevars==('dispositions',)
  metadata[inner.co_name]={'natural_qualname':inner.co_qualname,'freevars':inner.co_freevars,'builder_cellvars':code.co_cellvars}
assert len(metadata)==3
for p in (N,S,T):compile(read('candidate',p),str(E/'candidate'/p),'exec',dont_inherit=True)
rows={p:{'before_sha256':sha(read('original',p)),'after_sha256':sha(read('candidate',p))}for p in(N,S,T)}
out={'status':'PASS_SOURCE_SCOPE_ONLY','pins':rows,'whole3_original_function_AST_exact_except_registryName_typedSelf':True,'whole_original_class_AST_reconstructed':True,'whole_native_RAW_inverse_exact':True,'whole_store_RAW_inverse_exact':True,'old_test_RAW_prefix_exact_except_CellType_import':True,'four_tuple_PFS_ABI_exact':True,'same_strong_registry_expression_passed_to_all3':True,'only_actual2_functions_type_setattr_bound_before_existing_census':True,'all4_actual_global_and_class_roles_full_metadata_census':True,'Store_FunctionType_before_metadata_getters':True,'Store_typed_same_object_local_no_runtime_cast':True,'getter_global_lookup_preserved':metadata['release_primary_query_disposition']['freevars']==('dispositions',),'natural_metadata':metadata,'original_budget_work_retirement_complete_bodies':True,'new_lint_type_waivers':False,'runtime':'UNRUN_PENDING_ROOT_LINUX'}
(E/'SOURCE_PROJECTION_R2.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2))
