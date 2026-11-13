from pathlib import Path
import ast,copy,datetime,difflib,hashlib,json,types,dataclasses
E=Path(__file__).parent
W=Path(r'C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_716d3a0b-6d1-1')
SOURCE='src/trader/admin/ctl/paper_clock_binding.py';TEST='tests/unit/service/test_native_paper_market_clock.py'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def dump(n,x):(E/n).write_text(json.dumps(x,indent=2)+'\n',encoding='utf-8')
def norm(n):return ast.dump(n,include_attributes=False)
def assignment(tree,name):
    return next(n for n in tree.body if isinstance(n,(ast.Assign,ast.AnnAssign))and any(isinstance(v,ast.Name)and v.id==name for target in(n.targets if isinstance(n,ast.Assign)else[n.target])for v in ast.walk(target)))
o=(E/'original'/SOURCE).read_text(encoding='utf-8');c=(E/'candidate'/SOURCE).read_text(encoding='utf-8');ot,ct=ast.parse(o),ast.parse(c);ol,cl=o.splitlines(keepends=True),c.splitlines(keepends=True)
oldlo=assignment(ot,'_PORTS_KIND').lineno-1;oldhi=assignment(ot,'_DECLARE_NATIVE_PAPER_CLOCK').end_lineno
newlo=assignment(ct,'_PORTS_KIND').lineno-1;newhi=assignment(ct,'_CANONICAL').end_lineno
assert ''.join(cl[:newlo]+ol[oldlo:oldhi]+cl[newhi:])==o,'whole-byte-inverse-outside-family'
for name in('_PORTS_KIND','_FUNCTION_NAMES','_GLOBAL_NAMES','_PORT_COUNT'):assert norm(assignment(ot,name))==norm(assignment(ct,name))
oldcanonical=next(n for n in ot.body if isinstance(n,ast.FunctionDef)and n.name=='_canonical');oldmake=next(n for n in ot.body if isinstance(n,ast.FunctionDef)and n.name=='_make_declaration');newmake=next(n for n in ct.body if isinstance(n,ast.FunctionDef)and n.name=='_make_declaration')
newcanonical=next(n for n in newmake.body if isinstance(n,ast.FunctionDef)and n.name=='_canonical');olddeclare=next(n for n in oldmake.body if isinstance(n,ast.FunctionDef)and n.name=='declare');newdeclare=next(n for n in newmake.body if isinstance(n,ast.FunctionDef)and n.name=='declare')
class RenameRegistry(ast.NodeTransformer):
    def visit_Name(self,n):
        if n.id=='_PORTS_ISSUED':n.id='issued'
        return n
for a,b in((oldcanonical,newcanonical),(olddeclare,newdeclare)):assert norm(RenameRegistry().visit(copy.deepcopy(a)))==norm(b),'old-body-signature-only-list-name'
oldnames={n.name:n for n in ot.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
for name,n in oldnames.items():
    if name in {'_canonical','_make_declaration'}:continue
    candidates=[v for v in ct.body if isinstance(v,type(n))and v.name==name];assert len(candidates)==1 and norm(n)==norm(candidates[0]),('unchanged-downstream',name)
assert not any(isinstance(n,ast.Assign)and any(isinstance(v,ast.Attribute)and v.attr in {'__module__','__qualname__'}for target in n.targets for v in ast.walk(target))for n in ast.walk(ct))
complete=next(n for n in newmake.body if isinstance(n,ast.FunctionDef)and n.name=='complete');assert not complete.args.args and not complete.args.kwonlyargs
assert any(isinstance(n,ast.Nonlocal)and n.names==['completed']for n in complete.body)
assert any(isinstance(n,ast.Delete)and len(n.targets)==2 for n in complete.body)
assert norm(assignment(ct,'_CANONICAL').value)==norm(ast.Name(id='_canonical',ctx=ast.Load()))
def codes(code):
    yield code
    for v in code.co_consts:
        if isinstance(v,types.CodeType):yield from codes(v)
oldcodes={x.co_qualname:x for x in codes(compile(o,SOURCE,'exec'))};newcodes={x.co_qualname:x for x in codes(compile(c,SOURCE,'exec'))}
assert '_make_declaration.<locals>.declare' in oldcodes and '_make_declaration.<locals>.declare' in newcodes
assert '_make_declaration.<locals>._canonical' in newcodes
classes=[n.name for n in ot.body if isinstance(n,ast.ClassDef)]
assert all(name in oldcodes and name in newcodes for name in classes)
# Run only audited current pure AST rule definitions, with all project imports excluded.
st=ast.parse((W/'tests/architecture/rules/sources.py').read_text(encoding='utf-8'));ht=ast.parse((W/'tests/architecture/rules/hygiene.py').read_text(encoding='utf-8'))
structs=[n for n in st.body if isinstance(n,ast.ClassDef)and n.name in {'Violation','Resolver'}]
constants={'MUTABLE_CONSTRUCTORS','MUTABLE_DISPLAYS','EXEMPT_MODULE_NAMES','MUTATING_METHODS','_WORK_STATEMENTS'}
functions={'_is_main_guard','_is_container_display','_is_empty_or_constructed','_bound_names','_module_containers','_locally_bound','_mutated_names','_mutated_name','_statement_findings','scan_import_time_state'}
selected=[n for n in ht.body if(isinstance(n,ast.FunctionDef)and n.name in functions)or(isinstance(n,ast.Assign)and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)and n.targets[0].id in constants)]
ns={'__name__':'__main__','ast':ast,'dataclass':dataclasses.dataclass};exec(compile(ast.Module(body=structs+selected,type_ignores=[]),'<pure-retained-HYG>','exec'),ns)
oldfind=[dataclasses.asdict(v)for v in ns['scan_import_time_state'](ot,SOURCE)];newfind=[dataclasses.asdict(v)for v in ns['scan_import_time_state'](ct,SOURCE)]
assert len(oldfind)==1 and oldfind[0]['rule']=='HYG-2' and not newfind
ob=(E/'original'/TEST).read_bytes();cb=(E/'candidate'/TEST).read_bytes();assert cb.startswith(ob);oldtest=ast.parse(ob.decode('utf-8'));newtest=ast.parse(cb.decode('utf-8'));selectors=[]
olddefs={n.name:n for n in oldtest.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
for name,n in olddefs.items():assert norm(n)==norm(next(v for v in newtest.body if isinstance(v,type(n))and v.name==name))
for n in newtest.body:
    if not isinstance(n,ast.FunctionDef)or not n.name.startswith('test_')or n.name in olddefs:continue
    params=[];count=1
    for d in n.decorator_list:
        if isinstance(d,ast.Call)and isinstance(d.func,ast.Attribute)and d.func.attr=='parametrize':
            names,values=ast.literal_eval(d.args[0]),ast.literal_eval(d.args[1]);assert 'request'not in names.split(',');params.append({'names':names,'values':values});count*=len(values)
    selectors.append({'selector':TEST+'::'+n.name,'parametrize':params,'cases':count,'AST_exists':True})
assert len(selectors)==2 and sum(v['cases']for v in selectors)==3
patch=[]
for name in(SOURCE,TEST):
    a=(E/'original'/name).read_text(encoding='utf-8');b=(E/'candidate'/name).read_text(encoding='utf-8');patch.extend(difflib.unified_diff(a.splitlines(keepends=True),b.splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
(E/'HYG_CLOCK_PRIVATE_PORTS.patch').write_bytes(''.join(patch).encode('utf-8'))
proof={'utc':datetime.datetime.now(datetime.UTC).isoformat(),'status':'SOURCE_SCOPE_AND_TARGET_AST_RULE_PROVED_RUNTIME_UNRUN','source_sha256':sha(E/'candidate'/SOURCE),'test_sha256':sha(E/'candidate'/TEST),'source_full_byte_inverse_except_one_declared_family':True,'canonical_and_declare_AST_exact_except_registry_Name':True,'all_other_module_functions_classes_downstream_AST_exact':True,'existing_all_test_bytes_prefix_and_class_function_AST_exact':True,'one_private_issued_list':'created once in defining family; canonical and declare share issued closure; original public signatures preserved','constructor_seal':'complete closes boolean one-use state and original defining namespace/aliases; consumes both builder aliases; no new public constructor/registrar','compiled_qualnames':{'canonical_old':'_canonical','canonical_new':'_make_declaration.<locals>._canonical','declare_old_and_new':'_make_declaration.<locals>.declare','classes_module_scope_exact':classes,'no_qualname_or_module_attribute_fabrication':True},'compiled_cells':{k:list(v.co_freevars)for k,v in newcodes.items()if k in {'_make_declaration.<locals>._canonical','_make_declaration.<locals>.declare','_make_declaration.<locals>.complete'}},'module_globals':'Nested functions retain actual defining module globals; existing service roles capture actual functions/Code/cells after family consumption and before original SYS EOF declarations; downstream source body unchanged. Actual cold import/runtime still Root-owned.','target_HYG_rule':{'before':oldfind,'after':newfind,'pure_AST_only_no_product_imports':True,'rule_sha256':sha(W/'tests/architecture/rules/hygiene.py'),'source_helpers_sha256':sha(W/'tests/architecture/rules/sources.py'),'not_a_pytest_or_phase_gate':True},'new_selectors':selectors,'remaining_HYG':'72 from exact73 baseline, conditional on no other changed source; no all-tree pass inferred','patch_sha256':sha(E/'HYG_CLOCK_PRIVATE_PORTS.patch'),'runtime':'UNRUN','phase5':'OPEN'}
dump('SOURCE_SCOPE_AND_TARGET_HYG_PROOF.json',proof)
print(json.dumps({'proof_sha256':sha(E/'SOURCE_SCOPE_AND_TARGET_HYG_PROOF.json'),'patch_sha256':sha(E/'HYG_CLOCK_PRIVATE_PORTS.patch'),'source':proof['source_sha256'],'test':proof['test_sha256'],'old_HYG_count':len(oldfind),'new_HYG_count':len(newfind),'selectors':selectors}))
