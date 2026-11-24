import ast,difflib,hashlib,json,pathlib,zipfile
b=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-native-01a20b61');infra=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p7-native55-source-81dd-20261124');proposal=b/'proposal-v1';delivery=proposal/'delivery';delivery.mkdir(exist_ok=True)
def sha(data):return hashlib.sha256(data).hexdigest()
def functions(tree):
    result={}
    for n in tree.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):result[n.name]=ast.dump(n,include_attributes=False)
        if isinstance(n,ast.ClassDef):
            for f in n.body:
                if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)):result[n.name+'.'+f.name]=ast.dump(f,include_attributes=False)
    return result
changes=[];pins=[];patch=[]
for name in ('linux_gate.py','linux_si9_root_control.py','linux_core_trade_control.py'):
    rel='scripts/'+name;after=(proposal/rel).read_bytes();before_path=b/'before'/rel;before=before_path.read_bytes() if before_path.exists() else None
    pins.append({'path':rel,'before_sha256':sha(before) if before is not None else 'NEW_PATH','after_sha256':sha(after),'after_bytes':len(after)})
    patch.append('diff --git a/'+rel+' b/'+rel+'\n')
    if before is None:patch.append('new file mode 100644\n')
    patch.extend(difflib.unified_diff((before or b'').decode().splitlines(keepends=True),after.decode().splitlines(keepends=True),fromfile='a/'+rel if before is not None else '/dev/null',tofile='b/'+rel,n=3))
    if before is not None:
        original=(infra/rel).read_bytes();assert original==before
        oldtree=ast.parse(before);newtree=ast.parse(after);oldfunc=functions(oldtree);newfunc=functions(newtree)
        modified=[n for n in oldfunc if oldfunc[n]!=newfunc.get(n)];added=[n for n in newfunc if n not in oldfunc]
        changes.append({'path':rel,'modified_functions':modified,'added_functions':added,'reader_source_before_after_held':True})
        old_programs={n.targets[0].id:n.value.value for n in oldtree.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str) and len(n.value.value)>1000}
        new_programs={n.targets[0].id:n.value.value for n in newtree.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str) and len(n.value.value)>1000}
        old_programs.update({n.target.id:n.value.value for n in oldtree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str) and len(n.value.value)>1000})
        new_programs.update({n.target.id:n.value.value for n in newtree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str) and len(n.value.value)>1000})
        assert old_programs==new_programs
        changes[-1]['all_existing_large_closed_program_strings_unchanged']=sorted(old_programs)
        if name=='linux_si9_root_control.py':assert not modified and not added
fixture=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-adapter-01a20b61/directtests-v1/tests/unit/service/trade_core_native_controls.py');assert sha(fixture.read_bytes())=='366a6a4fede9f106eca45c9987640df1583134f945c1dcff91c7ce2dcdf26f05'
t=ast.parse(fixture.read_bytes());names=next(ast.literal_eval(n.value) if False else [e.id for e in n.value.elts] for n in t.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='SCENARIOS');assert len(names)==10
native=ast.parse((proposal/'scripts/linux_core_trade_control.py').read_bytes());native_names=next(ast.literal_eval(n.value) for n in native.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='SCENARIOS' for x in n.targets));assert tuple(names)==native_names
calls=[n for n in ast.walk(native) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='scenario'];assert len(calls)==1 and any(k.arg=='native' and isinstance(k.value,ast.Constant) and k.value.value is True for k in calls[0].keywords)
patch_data=''.join(patch).encode();(delivery/'core-trade-native-prebinding.patch').write_bytes(patch_data)
readers=[]
for rel in ['scripts/linux_gate.py','scripts/linux_si9_root_control.py','scripts/linux_cli_install_control.py','scripts/linux_uid_peer_fixture.py','deps/locks/core.lock','requirements-dev.lock']:
    p=infra/rel
    if p.is_file():readers.append({'base':'81dd5fdb01092ad4d593bc51253680e5f6a1044a','path':rel,'sha256':sha(p.read_bytes()),'current_same_reader_sha256':sha(p.read_bytes())})
for p in [fixture,fixture.parent/'test_trade_wire_page_capacity.py',pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-adapter-01a20b61/r3/src/trader/sys/service/server.py')]:readers.append({'path':str(p),'sha256':sha(p.read_bytes()),'reader_only':True})
proof={'kind':'STATIC_AST_AND_BYTES_ONLY','files':pins,'changes':changes,'scenarios':names,'scenario_count':10,'same_existing_scenarios_native_true':True,'runtime':'UNRUN','readers':readers,'legacy_cli_module_held_sha256':sha((infra/'scripts/linux_cli_install_control.py').read_bytes()),'active_P7_packet':'NOT_OPENED_OR_MODIFIED'}
(delivery/'STATIC-SOURCE-PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({'pins':pins,'modified':changes,'scenario_count':10,'patch_sha256':sha(patch_data)},indent=2))
