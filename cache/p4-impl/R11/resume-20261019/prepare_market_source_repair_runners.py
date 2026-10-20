"""AST-only derivation. This generator never imports/runs either helper or product."""
from pathlib import Path
import ast,json,hashlib

BASE=Path('.cache/p4-impl/R11/resume-20261019')
TESTS=('tests/unit/risk/test_market_source.py',
       'tests/unit/marketdata/test_owned_source_values.py',
       'tests/unit/risk/test_owned_clock_source.py')
OLD_NODE='tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection'
OLD_PINS={
 'windows':'3945651cd7a9150b5a51b4b215bc410f31ad08d377ee87f7c3eb0d1888a902f8',
 'linux':'4b55edde8d5ffa6b77b133928c58595ba6ae3ba7e54791a5575e840ea3f08de0',
}
OUT=BASE/'market-source-repair-runner-preparation'
OUT.mkdir(exist_ok=False)

def assigned(tree,name):
    return next(n for n in tree.body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id==name)

def parse_value(value):
    return ast.parse(repr(value),mode='eval').body

def functions(tree):
    return {n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}

class Child(ast.NodeTransformer):
    def visit_Compare(self,node):
        self.generic_visit(node)
        if any(isinstance(v,ast.List) and any(isinstance(x,ast.Constant) and x.value==OLD_NODE for x in v.elts) for v in node.comparators):
            node.comparators=[ast.List(elts=[],ctx=ast.Load()) if isinstance(v,ast.List) and any(isinstance(x,ast.Constant) and x.value==OLD_NODE for x in v.elts) else v for v in node.comparators]
        return node
    def visit_Call(self,node):
        self.generic_visit(node)
        if ast.unparse(node.func)=='pytest.main':
            assert isinstance(node.args[0],ast.List)
            node.args[0].elts=[v for v in node.args[0].elts if not (isinstance(v,ast.Constant) and v.value=='--deselect='+OLD_NODE)]
        return node

class Helper(ast.NodeTransformer):
    def __init__(self,osname):self.osname=osname;self.child_changes=0;self.identity_changes=0
    def visit_Assign(self,node):
        self.generic_visit(node)
        if len(node.targets)!=1:return node
        target=node.targets[0]
        if isinstance(target,ast.Name) and target.id=='child':
            assert isinstance(node.value,ast.Constant) and isinstance(node.value.value,str)
            child=Child().visit(ast.parse(node.value.value));ast.fix_missing_locations(child)
            child_text=ast.unparse(child)+'\n'
            assert OLD_NODE not in child_text and '--deselect' not in child_text
            compile(child_text,'<repair-child>','exec')
            node.value=ast.Constant(child_text);self.child_changes+=1
        if self.osname=='windows':
            if isinstance(target,ast.Name) and target.id=='identities' and isinstance(node.value,ast.Constant) and node.value.value is False:
                # XML/collection identity remains meaningful even when pytest is RED.
                return [node,ast.parse('identity = {}').body[0]]
            if isinstance(target,ast.Name) and target.id=='identities' and isinstance(node.value,ast.BoolOp):
                before=len(node.value.values)
                node.value.values=[v for v in node.value.values if ast.unparse(v)!="identity['pytest_exit'] == 0"]
                assert len(node.value.values)==before-1
                self.identity_changes+=1
            if isinstance(target,ast.Subscript) and ast.unparse(target)=="receipt['expected_deselection']":
                node.value=ast.List(elts=[],ctx=ast.Load())
            if isinstance(target,ast.Subscript) and ast.unparse(target)=="receipt['identities_complete']":
                return [node,ast.parse("receipt['pytest_success'] = bool(done is not None and done.returncode == 0 and identity.get('pytest_exit') == 0)").body[0]]
        return node
    def visit_Compare(self,node):
        return Child().visit_Compare(node)
    def visit_Constant(self,node):
        if isinstance(node.value,str):
            node.value=node.value.replace('market-source-values-','market-source-repair-')
            if node.value.startswith('Native market value/control focused component'):
                node.value='Three complete repaired modules and their genuine sibling controls; unchanged15source; no fullR11 or ENTRY acceptance'
        return node

report={'status':'PREPARED_AST_ONLY_NOT_EXECUTED','tests':TESTS,'expected_deselection':[],
 'no_product_imports_or_tests':True,'no_second_external_freeze':True,'helpers':{}}
for osname,want in OLD_PINS.items():
    original=BASE/f'check_market_source_{osname}.py';raw=original.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==want
    (OUT/original.name).write_bytes(raw)
    tree=ast.parse(raw.decode('utf-8'));before_functions=functions(tree)
    production=ast.literal_eval(assigned(tree,'PRODUCTION').value)
    auxiliary=ast.literal_eval(assigned(tree,'AUXILIARY').value)
    auxiliary.pop('tests.integration.marketdata.replay',None)
    assert len(production)==(23 if osname=='windows' else 24) and len(auxiliary)==4
    selected=tuple(production.values())+tuple(auxiliary.values())+TESTS
    assert len(selected)==len(set(selected))==(30 if osname=='windows' else 31)
    replacements={'AUXILIARY':auxiliary,'TESTS':TESTS}
    replacements.update({'FILES':selected} if osname=='windows' else {'TEST_MODULES':TESTS,'PINNED_FILES':selected})
    for name,value in replacements.items():assigned(tree,name).value=parse_value(value)
    transformer=Helper(osname);tree=transformer.visit(tree);ast.fix_missing_locations(tree)
    assert transformer.child_changes==1 and transformer.identity_changes==(1 if osname=='windows' else 0)
    new=ast.unparse(tree)+'\n';compile(new,f'<repair-{osname}>','exec')
    assert OLD_NODE not in new and '--deselect' not in new
    after_functions=functions(tree)
    unchanged=('sha','write_new','pins') if osname=='windows' else ('sha','write_new','inventory','captured','owned_remove')
    assert all(before_functions[name]==after_functions[name] for name in unchanged)
    # Runtime preflight/ownership/image/933 identity mechanics are inherited.
    if osname=='linux':
        assert ast.literal_eval(assigned(tree,'IMAGE').value)=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
        assert "len(result) != 933" in new
    destination=BASE/f'check_market_source_repair_{osname}.py'
    with destination.open('x',encoding='utf-8',newline='\n') as stream:stream.write(new)
    children=[n.value.value for n in ast.walk(tree) if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='child']
    (OUT/f'{osname}-child-readable.py').write_text(children[0],encoding='utf-8')
    assert original.read_bytes()==raw
    report['helpers'][osname]={'path':str(destination),'sha256':hashlib.sha256(destination.read_bytes()).hexdigest(),'original_path':str(original),'original_sha256':want,'original_unchanged':True,'production_count':len(production),'auxiliary_count':len(auxiliary),'module_count':len(TESTS),'external_pin_count':len(selected),'selected_modules':TESTS,'expected_deselection':[],'unchanged_functions_AST':unchanged,'identity_mapping_independent_of_pytest_success':osname=='windows' or True,'fresh_unique_output_namespace':True,'runtime_executed':False}
with (OUT/'receipt.json').open('x',encoding='utf-8') as stream:json.dump(report,stream,indent=2)
print(json.dumps(report['helpers'],indent=2));print('receipt_sha',hashlib.sha256((OUT/'receipt.json').read_bytes()).hexdigest())
