from pathlib import Path
import ast,difflib,hashlib,json,shlex,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');T=R/'.claude/worktrees/p6-image-input-identity';C=R/'.cache/p6-full-closure/image-input-identity-20261106'
names=['scripts/container_checks.py','tests/unit/deploy/test_container_checks.py']
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=T,encoding='utf-8').strip();assert head=='1061d557a0c323ae843c4eb3bb5e608aca933d07'
before={n:subprocess.check_output(['git','show',head+':'+n],cwd=T) for n in names}
after={n:(T/n).read_bytes() for n in names};sha=lambda b:hashlib.sha256(b).hexdigest()
def literals(data):
    tree=ast.parse(data.decode('utf-8'))
    return {n.target.id:ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in {'SOURCE_FILES','BAKED_FILES'}}
old=literals(before[names[0]]);new=literals(after[names[0]])
context=ast.parse((T/'scripts/deploy/build_image_context.py').read_text(encoding='utf-8'))
router=ast.literal_eval(next(n.value for n in context.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='ROUTER_FILES'))
expected_sources={'deploy/router/'+n for n in router};expected_baked={}
for line in (T/'deploy/router/Dockerfile').read_text(encoding='utf-8').splitlines():
    if not line.startswith('COPY '):continue
    words=[x for x in shlex.split(line)[1:] if not x.startswith('--')]
    sources,target=words[:-1],words[-1]
    if sources[0].startswith(('safe-box-wheels/','sbox-bootstrap/')):continue
    for source in sources:expected_baked[target+source if target.endswith('/') else target]='deploy/router/'+source
assert len(expected_sources)==20 and len(expected_baked)==20
assert set(new['SOURCE_FILES'])==expected_sources and new['BAKED_FILES']==expected_baked
assert len(expected_sources-set(old['SOURCE_FILES']))==7 and len(set(expected_baked)-set(old['BAKED_FILES']))==8
oldfunctions={n.name:ast.dump(n) for n in ast.parse(before[names[0]].decode('utf-8')).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
newfunctions={n.name:ast.dump(n) for n in ast.parse(after[names[0]].decode('utf-8')).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
assert oldfunctions==newfunctions
tests_old=ast.parse(before[names[1]].decode('utf-8'));tests_new=ast.parse(after[names[1]].decode('utf-8'))
oldnodes={n.name:ast.dump(n) for n in tests_old.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
newnodes={n.name:ast.dump(n) for n in tests_new.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
assert set(newnodes)-set(oldnodes)=={'test_source_identity_covers_every_actual_router_context_input','test_baked_source_identity_covers_actual_docker_copy_destinations_and_aliases'}
assert {n for n in oldnodes if oldnodes[n]!=newnodes[n]}=={'test_manifest_detects_changed_source_and_changed_build_artifact'}
oldfunc=next(n for n in tests_old.body if isinstance(n,ast.FunctionDef) and n.name=='test_manifest_detects_changed_source_and_changed_build_artifact')
newfunc=next(n for n in tests_new.body if isinstance(n,ast.FunctionDef) and n.name==oldfunc.name)
count=0
for n in ast.walk(newfunc):
    if isinstance(n,ast.Constant) and n.value==20:n.value=13;count+=1
assert count==1 and ast.dump(oldfunc)==ast.dump(newfunc)
checks=[]
for args in [['-m','ruff','check',*names],['-m','ruff','format','--check',*names],['-m','mypy',*names]]:
    command=[str(R/'.venv/Scripts/python.exe'),'-I',*args]
    run=subprocess.run(command,cwd=T,capture_output=True,encoding='utf-8')
    checks.append({'argv':command,'exit':run.returncode,'stdout':run.stdout,'stderr':run.stderr})
    (C/'INCREMENT1_STATIC.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8')
    assert run.returncode==0,checks[-1]
assert all((T/n).read_bytes()==after[n] for n in names)
report={'status':'PARTIAL_SOURCE_INCREMENT_NOT_READY_NATIVE_UNRUN','head_before':head,'files':{n:{'before':sha(before[n]),'after':sha(after[n])} for n in names},'actual_old_missing_sources':sorted(expected_sources-set(old['SOURCE_FILES'])),'actual_old_missing_baked_targets':sorted(set(expected_baked)-set(old['BAKED_FILES'])),'actual_current_router_sources':20,'actual_current_baked_targets':20,'old_all_production_functions_classes_ast_exact':True,'old_all_named_test_ast_exact_except_necessary_literal_count13_to20':True,'new_producer_consumer_contract_tests':2,'static':'Ruff/check/format+mypyWHOLE2 GREEN; initialruff3 formatting/yoda then2longlines failures preserved as initialauthoring, no native run','remaining':'Typedcontextmanifest/frozenfullinventory/source-head+Git binding/exact4lockedwheel+bootstrapcensus/nativeactualfilecensus/strictversionedreceipts notyetimplemented. CurrentV1 manifest still insufficient, no goal/gate/IMAGE acceptance. MANIFEST rowdependencies latercoordinateUIDowner afterfinalREADY; no MF edit byRoot. Importadds21st router/29outputs onlyafterdependencyqualification.'}
(C/'INCREMENT1_SOURCE_PROOF.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
for n in names:(C/(Path(n).name+'.increment1.patch')).write_text(''.join(difflib.unified_diff(before[n].decode('utf-8').splitlines(True),after[n].decode('utf-8').splitlines(True),fromfile='a/'+n,tofile='b/'+n)),encoding='utf-8')
print(json.dumps(report))
