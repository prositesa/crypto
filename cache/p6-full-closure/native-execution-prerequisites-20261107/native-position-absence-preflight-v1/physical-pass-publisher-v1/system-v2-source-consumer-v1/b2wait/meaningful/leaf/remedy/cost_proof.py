from __future__ import annotations
import ast,hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
def old(path): return subprocess.check_output(['git','show','9f6168409:'+path],cwd=W)
path='src/trader_domain/exec_publication.py'
baseline=ast.parse(old(path).decode('utf-8'))
current=ast.parse((W/path).read_text(encoding='utf-8'))
def dump(node): return ast.dump(node,include_attributes=False)
functions={n.name:n for n in baseline.body if isinstance(n,ast.FunctionDef)}
definition=functions['_recon_schema_definition']
loops=[n for n in ast.walk(definition) if isinstance(n,ast.For) and isinstance(n.iter,ast.Name) and n.iter.id=='_RECON_SCHEMA_METADATA_ORIGINALS']
assert len(loops)==1
loop=loops[0]
assert isinstance(loop.target,ast.Tuple) and isinstance(loop.target.elts[1],ast.Name)
loop.target.elts[1].id='_layout'
expected_guard=ast.parse('if _recon_schema_metadata_layout(kind) != layout:\n    return None').body[0]
guards=[i for i,node in enumerate(loop.body) if dump(node)==dump(expected_guard)]
assert len(guards)==1
loop.body.pop(guards[0])
adapter=functions['_recon_schema_adapter']
conditions=next(n.test for n in ast.walk(adapter) if isinstance(n,ast.If))
assert isinstance(conditions,ast.BoolOp)
class_checks=[i for i,node in enumerate(conditions.values) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='all']
assert len(class_checks)==1
at=class_checks[0]
conditions.values.insert(at,ast.parse('_recon_schema_metadata_intact()',mode='eval').body)
conditions.values.insert(at+2,ast.parse('_recon_schema_metadata_intact()',mode='eval').body)
new_helper=ast.parse('''def _recon_schema_metadata_intact() -> bool:
    return all(
        _recon_schema_metadata_layout(kind) == original
        for kind, original in _RECON_SCHEMA_METADATA_ORIGINALS
    )
''').body[0]
baseline.body.insert(baseline.body.index(adapter),new_helper)
assignment=next(n for n in baseline.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_RECON_SCHEMA_CLASS_DEFINITIONS' for t in n.targets))
assignment.value=ast.IfExp(test=ast.parse('_recon_schema_metadata_intact()',mode='eval').body,body=assignment.value,orelse=ast.parse('tuple((kind, None) for kind in _RECON_SCHEMA_DEPENDENCIES)',mode='eval').body)
assert dump(baseline)==dump(current)
testpath='tests/unit/domain/test_native_recon_schema_adapter.py'
oldtest=ast.parse(old(testpath).decode('utf-8'))
newtest=ast.parse((W/testpath).read_text(encoding='utf-8'))
isimport=lambda n:isinstance(n,(ast.Import,ast.ImportFrom))
oldbody=[n for n in oldtest.body if not isimport(n)]
newbody=[n for n in newtest.body if not isimport(n)]
assert [dump(n) for n in newbody[:-1]]==[dump(n) for n in oldbody]
assert isinstance(newbody[-1],ast.FunctionDef) and newbody[-1].name=='test_metadata_layout_drift_after_last_declaration_forces_fresh_compilation'
def imports(tree): return {(n.module,a.name,a.asname) for n in tree.body if isinstance(n,ast.ImportFrom) for a in n.names}
assert imports(newtest)-imports(oldtest)=={('pydantic.fields','FieldInfo',None)}
assert not imports(oldtest)-imports(newtest)
host=json.loads((Q/'COST_AFTER_RESULT.json').read_text(encoding='utf-8'))
assert len(host['results'])==11 and all(r['status']=='PASS' for r in host['results'])
assert host['source_sha256']==hashlib.sha256((W/path).read_bytes()).hexdigest()
assert host['test_sha256']==hashlib.sha256((W/testpath).read_bytes()).hexdigest()
before=json.loads((Q/'HOST_COST.json').read_text(encoding='utf-8'))
after=json.loads((Q/'HOST_COST_AFTER.json').read_text(encoding='utf-8'))
assert before['one_adapter_check_metadata_counts']=={'_recon_schema_metadata_layout':1411,'_recon_schema_definition':23026,'_recon_schema_class_definition':110}
assert after['one_adapter_check_metadata_counts']=={'_recon_schema_metadata_layout':22,'_recon_schema_definition':23026,'_recon_schema_class_definition':110}
service=W/'tests/unit/service/test_native_system_query_receiver.py'
assert hashlib.sha256(service.read_bytes()).hexdigest()=='ee03ab51a190351d5866e22d8f21a8aa6c076e696b6ffc758d98ecc277e6a5b8'
packet={'grade':'EXACT_SOURCE_FIXED_DELTA_AND_HOST_ONLY_NATIVE_CAUSE_UNKNOWN','base':'9f61684093e57161759d5b49fc0cd091025914b1','source_sha256':host['source_sha256'],'test_sha256':host['test_sha256'],'whole_module_exact_approved_delta':True,'delta':'only repeated layout conditional removed (unused loop name underscored); same full metadata layouts before/after complete110 declarations, initial baseline gate, new closed helper','every_other_model_method_definition_field_config_hook_factory_adapter_value_check_exact':True,'all_old10_tests_helpers_and_oracles_whole_nonimport_AST_exact':True,'one_new_real_code_late_layout_mutation_control':True,'source_import_AST_unchanged_actual32_boundary_evidence_reused':True,'original_B2_service_bytes_unchanged':True,'metadata_calls_before':before['one_adapter_check_metadata_counts'],'metadata_calls_after':after['one_adapter_check_metadata_counts'],'HOST11PASS':True,'actual_native':'Earlier firstPRIMARY30s RED retained; no PHASE/LEAF measurements and B2 itselfunreached. No native speed/cause/PASS/phase claim.'}
(Q/'COST_INVERSE.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))
