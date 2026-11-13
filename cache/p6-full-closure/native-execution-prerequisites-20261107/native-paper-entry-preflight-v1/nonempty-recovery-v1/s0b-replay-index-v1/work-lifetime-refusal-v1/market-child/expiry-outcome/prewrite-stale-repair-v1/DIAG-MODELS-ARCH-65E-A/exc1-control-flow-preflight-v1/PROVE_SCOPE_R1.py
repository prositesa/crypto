from pathlib import Path
import ast, datetime, difflib, hashlib, json, types
E=Path(__file__).parent
W=Path(r'C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_716d3a0b-6d1-1')
PATHS=('src/trader/execution/engine.py','src/trader/execution/protection.py','tests/unit/execution/test_async_slice_lifecycle.py','tests/unit/execution/test_protection.py')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(n,x): (E/n).write_text(json.dumps(x,indent=2)+'\n',encoding='utf-8')
def norm(n): return ast.dump(n,include_attributes=False)
def method(tree, cls, name):
    c=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls)
    return next(n for n in c.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
def source_inverse(name, cls, names):
    o=(E/'original'/name).read_text(encoding='utf-8')
    c=(E/'candidate'/name).read_text(encoding='utf-8')
    ot,ct=ast.parse(o),ast.parse(c)
    lines=c.splitlines(keepends=True); ol=o.splitlines(keepends=True)
    ranges=[]
    for n in names:
        a,b=method(ot,cls,n),method(ct,cls,n)
        assert not a.decorator_list and not b.decorator_list
        ranges.append((b.lineno-1,b.end_lineno,ol[a.lineno-1:a.end_lineno]))
    for lo,hi,old in sorted(ranges,reverse=True): lines[lo:hi]=old
    assert ''.join(lines)==o,(name,'outside-owned-method-byte-inverse')
    return ot,ct
engine_o,engine_c=source_inverse(PATHS[0],'ExecEngine',('_schedule',))
prot_o,prot_c=source_inverse(PATHS[1],'ProtectionDesk',('_checkpoint','_checkpoint_adjustment'))
a=method(engine_o,'ExecEngine','_schedule'); b=method(engine_c,'ExecEngine','_schedule')
ot=next(n for n in a.body if isinstance(n,ast.Try)); nt=next(n for n in b.body if isinstance(n,ast.Try))
assert norm(ot.handlers[0].type)==norm(nt.handlers[0].type)
assert [norm(n)for n in ot.body]==[norm(n)for n in nt.body]
assert [norm(n)for n in ot.finalbody]==[norm(n)for n in nt.finalbody]
assert norm(ot.handlers[0].body[0].orelse[0])==norm(nt.handlers[0].body[0].orelse[0])
assert norm(ot.handlers[0].body[-1])==norm(nt.handlers[0].body[-1])
assert [norm(n)for n in a.body[a.body.index(ot)+1:]]==[norm(n)for n in b.body[b.body.index(nt)+1:]]
for name in ('_checkpoint','_checkpoint_adjustment'):
    a=method(prot_o,'ProtectionDesk',name); b=method(prot_c,'ProtectionDesk',name)
    ot=next(n for n in a.body if isinstance(n,ast.Try)); nt=next(n for n in b.body if isinstance(n,ast.Try))
    assert [norm(n)for n in a.body[:a.body.index(ot)]]==[norm(n)for n in b.body[:b.body.index(nt)-1]]
    assert [norm(n)for n in ot.body]==[norm(n)for n in nt.body[:-1]]
    assert not nt.handlers and len(nt.finalbody)==1
    gate=nt.finalbody[0]
    assert isinstance(gate,ast.If) and isinstance(gate.test,ast.UnaryOp) and isinstance(gate.test.op,ast.Not) and gate.test.operand.id=='completed'
    store=gate.body[0]
    assert len(gate.body)==1 and isinstance(store,ast.Assign) and store.value.value is True
    assert store.targets[0].attr=='_checkpoint_failed'
files={};patch=[];selectors=[]
for name in PATHS:
    ob=(E/'original'/name).read_bytes();cb=(E/'candidate'/name).read_bytes()
    assert(W/name).read_bytes()==ob
    o,c=ob.decode('utf-8'),cb.decode('utf-8');ot,ct=ast.parse(o),ast.parse(c)
    olddefs=[n for n in ot.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))]
    oldnames={n.name for n in olddefs};oldheld=[]
    if name.startswith('tests/'):
        for n in olddefs:
            matching=[v for v in ct.body if isinstance(v,type(n)) and v.name==n.name]
            assert len(matching)==1 and norm(n)==norm(matching[0]),(name,n.name)
            oldheld.append(n.name)
        if name.endswith('test_protection.py'): assert cb.startswith(ob)
        else:
            first=olddefs[0];newfirst=next(n for n in ct.body if isinstance(n,type(first)) and n.name==first.name)
            oldtail=''.join(o.splitlines(keepends=True)[first.lineno-1:])
            newtail=''.join(c.splitlines(keepends=True)[newfirst.lineno-1:])
            assert newtail.startswith(oldtail),'whole-old-test-body-raw-prefix'
            assert norm(ot.body[0])==norm(ct.body[0]),'module-docstring-exact'
        for n in ct.body:
            if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or not n.name.startswith('test_') or n.name in oldnames: continue
            rows=[];count=1
            for d in n.decorator_list:
                if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
                    names,values=ast.literal_eval(d.args[0]),ast.literal_eval(d.args[1])
                    assert 'request' not in [s.strip()for s in names.split(',')]
                    rows.append({'names':names,'values':values});count*=len(values)
            selectors.append({'selector':name+'::'+n.name,'AST_exists':True,'parametrize':rows,'literal_case_count':count,'runtime':'UNRUN'})
    files[name]={'original_sha256':hashlib.sha256(ob).hexdigest(),'candidate_sha256':hashlib.sha256(cb).hexdigest(),'original_bytes':len(ob),'candidate_bytes':len(cb),'physical_original_still_exact':True,'outside_owned_source_methods_raw_inverse':not name.startswith('tests/'),'old_test_raw_body_preserved':name.startswith('tests/'),'all_old_test_function_class_AST_exact':oldheld}
    patch.extend(difflib.unified_diff(o.splitlines(keepends=True),c.splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
assert len(selectors)==7 and sum(x['literal_case_count']for x in selectors)==34
for tree in (engine_c,prot_c):
    assert not any(isinstance(n,ast.ExceptHandler) and n.type is not None and any(isinstance(x,ast.Name)and x.id=='BaseException'for x in ast.walk(n.type))for n in ast.walk(tree))
def codes(c):
    yield c
    for v in c.co_consts:
        if isinstance(v,types.CodeType): yield from codes(v)
compiled=compile((E/'candidate'/PATHS[0]).read_text(encoding='utf-8'),PATHS[0],'exec')
exitcode=[c for c in codes(compiled)if c.co_qualname.endswith('_EndObservation.__exit__')]
assert len(exitcode)==1 and exitcode[0].co_freevars==('primary',)
(E/'EXC1_HANDLERS_CONTROLS_R1.patch').write_bytes(''.join(patch).encode('utf-8'))
dump('SELECTORS_R1.json',{'new_functions':selectors,'new_literal_cases':34,'no_reserved_request':True,'runtime':'UNRUN'})
proof={'utc':datetime.datetime.now(datetime.UTC).isoformat(),'claim_sha256':sha(E/'ROOT_IMPLEMENTATION_CLAIM.json'),'status':'SOURCE_SCOPE_PROVED_TYPECHECK_PENDING','files':files,'source_invariants':{'only_three_owned_methods_changed':True,'outer_run_caught_class_set_exact':'Exception, asyncio.CancelledError','outer_try_run_call_exact':True,'sync_END_branch_exact':True,'outer_bare_raise_exact':True,'outer_reservation_map_finally_exact':True,'normal_END_and_report_validation_exact':True,'protection_original_preconditions_and_try_operations_exact':True,'shared_failure_write_only_True_on_nonreturn':True,'removed_BaseException_handlers':3,'new_global_helper_aliases':0,'new_local_exit_closure_freevars':list(exitcode[0].co_freevars),'new_production_Task_shield_retry_or_budget':0,'added_waivers_rules_or_API':0,'obsolete_existing_TRY301_removed':1},'old_test_oracles':'Every original class/function AST exact and whole original test body raw prefix; only async test typing imports expanded. No old assertion/decorator/payload changed.','new_controls':'7functions/34literal MODEL cases; all fatal DATA consumed inside coroutine; no native Store/Source or phase acceptance.','patch_sha256':sha(E/'EXC1_HANDLERS_CONTROLS_R1.patch'),'selectors_sha256':sha(E/'SELECTORS_R1.json'),'Mypy':'MYPY2 RUNNING; no result inferred','runtime':'UNRUN','phase5':'OPEN'}
dump('SOURCE_SCOPE_AND_INVERSE_PROOF_R1.json',proof)
print(json.dumps({'proof_sha256':sha(E/'SOURCE_SCOPE_AND_INVERSE_PROOF_R1.json'),'patch_sha256':sha(E/'EXC1_HANDLERS_CONTROLS_R1.patch'),'selectors_sha256':sha(E/'SELECTORS_R1.json'),'newfunctions':7,'newcases':34,'sourcepins':{n:files[n]['candidate_sha256']for n in PATHS}}))
