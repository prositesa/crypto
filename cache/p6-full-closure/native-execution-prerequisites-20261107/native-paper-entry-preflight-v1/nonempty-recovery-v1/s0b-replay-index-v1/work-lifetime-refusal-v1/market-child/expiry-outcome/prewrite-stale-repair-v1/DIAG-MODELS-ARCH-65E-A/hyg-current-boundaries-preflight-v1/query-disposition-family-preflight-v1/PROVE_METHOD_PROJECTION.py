from pathlib import Path
import ast,copy,datetime,hashlib,json,types
E=Path(__file__).parent
W=Path(r'C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_716d3a0b-6d1-1')
p=W/'src/trader/risk/native_paper.py';raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()=='7c375bf3e71f9e284ad1956f929ee20c748d299031a25ea65ee800ac0503d1ed'
t=ast.parse(raw.decode('utf-8'));owner=next(n for n in t.body if isinstance(n,ast.ClassDef)and n.name=='NativePaperRiskRepository')
old=[next(n for n in owner.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))and n.name==name)for name in('commit_primary_query_async','release_primary_query_disposition')]
old.append(next(n for n in t.body if isinstance(n,ast.FunctionDef)and n.name=='_query_disposition_cell'))
class ChangeRegistry(ast.NodeTransformer):
    def __init__(self,before,after):self.before,self.after=before,after
    def visit_Name(self,n):
        if n.id==self.before:n.id=self.after
        return n
norm=lambda n:ast.dump(n,include_attributes=False)
rows=[];projected=[]
for n in old:
    assert not any(isinstance(v,ast.Name)and v.id=='__class__'for v in ast.walk(n))
    assert not any(isinstance(v,ast.Call)and isinstance(v.func,ast.Name)and v.func.id=='super'for v in ast.walk(n))
    q=ChangeRegistry('_QUERY_DISPOSITIONS','_dispositions').visit(copy.deepcopy(n))
    self_annotation_added=n.name!='_query_disposition_cell'
    if self_annotation_added:
        assert q.args.args[0].arg=='self'and q.args.args[0].annotation is None
        q.args.args[0].annotation=ast.Name(id='NativePaperRiskRepository',ctx=ast.Load())
    reverse=ChangeRegistry('_dispositions','_QUERY_DISPOSITIONS').visit(copy.deepcopy(q))
    if self_annotation_added:reverse.args.args[0].annotation=None
    assert norm(reverse)==norm(n)
    assert norm(reverse.args)==norm(n.args)and norm(reverse.returns)==norm(n.returns)
    rows.append({'function':n.name,'original_lines':[n.lineno,n.end_lineno],'whole_original_AST_sha256':hashlib.sha256(norm(n).encode('utf-8')).hexdigest(),'reversed_projected_AST_sha256':hashlib.sha256(norm(reverse).encode('utf-8')).hexdigest(),'whole_body_order_guards_errors_awaits_exact_after_sole_registry_Name_inverse':True,'call_parameter_names_kinds_defaults_and_return_exact':True,'necessary_nested_self_annotation_only':self_annotation_added})
    projected.append(q)
setup=ast.parse('_dispositions = {}').body
bindings=ast.parse('type.__setattr__(NativePaperRiskRepository, "commit_primary_query_async", commit_primary_query_async)\ntype.__setattr__(NativePaperRiskRepository, "release_primary_query_disposition", release_primary_query_disposition)\nreturn _query_disposition_cell').body
family=ast.FunctionDef(name='_complete_query_disposition_family',args=ast.arguments(posonlyargs=[],args=[],kwonlyargs=[],kw_defaults=[],defaults=[]),body=setup+projected+bindings,decorator_list=[])
module=ast.Module(body=[n for n in t.body if isinstance(n,ast.ImportFrom)and n.module=='__future__']+[family],type_ignores=[]);ast.fix_missing_locations(module);compiled=compile(module,'<readonly-query-method-projection>','exec')
def codes(code):
    yield code
    for v in code.co_consts:
        if isinstance(v,types.CodeType):yield from codes(v)
code_map={v.co_qualname:v for v in codes(compiled)}
family_code=code_map['_complete_query_disposition_family'];assert '_dispositions'in family_code.co_cellvars
selected={}
for n in projected:
    c=code_map['_complete_query_disposition_family.<locals>.'+n.name]
    assert '_dispositions'in c.co_freevars
    selected[n.name]={'qualname':c.co_qualname,'freevars':list(c.co_freevars),'argcount':c.co_argcount,'posonlyargcount':c.co_posonlyargcount,'kwonlyargcount':c.co_kwonlyargcount,'coroutine':bool(c.co_flags&128)}
report={'utc':datetime.datetime.now(datetime.UTC).isoformat(),'status':'READONLY_IN_MEMORY_AST_PROJECTION_COMPILE_ONLY_NO_SOURCE_CANDIDATE_OR_EXECUTION','source_sha256':hashlib.sha256(raw).hexdigest(),'method_projections':rows,'compiled_family_cellvars':list(family_code.co_cellvars),'compiled_shared_cell_functions':selected,'shared_cell_meaning':'All3 nested functions refer to the same lexical _dispositions cell from ONE defining family activation; existing getter full Code/closure/cell witness can pin that cell and actual strong map for both class methods without changing PFS4tuple rows. Actual implementation must prove same identity on real issued operation later.','class_binding_strategy':'Builtin type.__setattr__ on actual original class at defining completion installs exact2 function objects, not a wrapper/class/descriptor and not method-assign ignore. Complete before6212/6250 snapshots. Type-only class signatures under TYPE_CHECKING preserve bound-method typing and expose no runtime placeholder; real nested implementations have explicit typed self. No Mypy pass claimed before source lease.','Mypy_strategy_unrun':'After exact lease: retain public method signature declarations under TYPE_CHECKING with no runtime stub; fixed builtin class binding avoids method-assign diagnostics. Final strict canonical paired Mypy required; do not add ignore/noqa or drop validations if typing fails.','semantic_projection_limit':'This is a mathematical AST plan, not an authored product candidate or proof of yet-unwritten class installation/sealing/census adaptation. No original source/test/scanner files modified. No product/test package imports, Mypy/runtime/Git invoked.','runtime':'UNRUN'}
p=E/'WHOLE_METHOD_AST_PROJECTION.json';p.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'projection_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(raw).hexdigest(),'whole_body_inverse':True,'shared_private_map_cell':True,'Mypy':'UNRUN','runtime':'UNRUN'}))
