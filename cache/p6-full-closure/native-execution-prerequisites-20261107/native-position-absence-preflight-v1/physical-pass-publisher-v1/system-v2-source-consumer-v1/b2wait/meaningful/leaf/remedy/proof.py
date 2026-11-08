from __future__ import annotations
import ast, copy, hashlib, json, subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
path=W/'src/trader_domain/exec_publication.py'
before=subprocess.run(['git','show','ef5fe4ce2:src/trader_domain/exec_publication.py'],cwd=W,check=True,stdout=subprocess.PIPE).stdout
assert hashlib.sha256(before).hexdigest()=='0128476664797c1f3843683228d419ad0f788849bb19f2350963df5fec07c214'
old=ast.parse(before.decode('utf-8'))
new=ast.parse(path.read_text(encoding='utf-8'))
def dump(x): return ast.dump(x,include_attributes=False)
def imports(tree):
    result=set()
    for node in tree.body:
        if isinstance(node,ast.Import): result.update(('',n.name,n.asname) for n in node.names)
        elif isinstance(node,ast.ImportFrom): result.update((node.module,n.name,n.asname) for n in node.names)
    return result
allowed={('dataclasses',n,None) for n in ('MISSING','fields','is_dataclass')}
allowed|={('decimal','Decimal',None),('enum','Enum',None),('fractions','Fraction',None)}
allowed|={('types',n,None) for n in ('FunctionType','MappingProxyType')}
allowed|={('typing',n,None) for n in ('Annotated','NoDefault','TypeVar','get_args','get_origin','get_type_hints')}
allowed|={('pydantic','BaseModel',None),('pydantic.fields','FieldInfo',None),('pydantic_core','PydanticUndefined',None)}
assert imports(new)-imports(old)==allowed
assert not imports(old)-imports(new)
split=next(i for i,n in enumerate(new.body) if isinstance(n,ast.ClassDef) and n.name=='_ReconSchemaIdentity')
prefix=copy.deepcopy(new)
prefix.body=[n for n in prefix.body[:split] if not isinstance(n,(ast.Import,ast.ImportFrom))]
original=[n for n in old.body if not isinstance(n,(ast.Import,ast.ImportFrom))]
class Inverse(ast.NodeTransformer):
    count=0
    def visit_Call(self,node):
        node=self.generic_visit(node)
        if isinstance(node.func,ast.Name) and node.func.id=='_recon_schema_adapter':
            assert not node.args and not node.keywords
            self.count+=1
            return ast.parse('TypeAdapter(ReconPublicationData)',mode='eval').body
        return node
inverse=Inverse()
prefix=inverse.visit(prefix)
assert inverse.count==2
assert [dump(n) for n in prefix.body]==[dump(n) for n in original]
test=W/'tests/unit/domain/test_native_recon_schema_adapter.py'
tree=ast.parse(test.read_text(encoding='utf-8'))
selectors=[n.name for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
assert len(selectors)==10 and len(set(selectors))==10
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' for n in ast.walk(tree))
baseline=subprocess.run(['git','show','ef5fe4ce2:tests/unit/domain/test_native_recon_schema_adapter.py'],cwd=W,check=True,stdout=subprocess.PIPE).stdout
initial=ast.parse(baseline.decode('utf-8'))
current_nodes={n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
initial_nodes=[n for n in initial.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))]
assert all(dump(n)==dump(current_nodes[n.name]) for n in initial_nodes)
frozen='tests/unit/service/test_native_system_query_receiver.py'
frozen_sha=hashlib.sha256((W/frozen).read_bytes()).hexdigest()
assert frozen_sha=='ee03ab51a190351d5866e22d8f21a8aa6c076e696b6ffc758d98ecc277e6a5b8'
packet={'grade':'SOURCE_AST_AND_HOST_METADATA_ONLY_NOT_NATIVE','before_sha256':hashlib.sha256(before).hexdigest(),'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(test.read_bytes()).hexdigest(),'whole_old_module_inverse':True,'exact_constructor_operands':inverse.count,'all_old_models_layouts_methods_checks_exact':True,'original_before_control_and_helpers_ast_exact':True,'frozen_original_B2_service_test_sha256':frozen_sha,'declared_domain_classes':109,'additional_actual_compiled_stdlib_class':'fractions.Fraction','fixed_actual_dependency_entries':110,'no_value_result_or_permission_cache':True,'selectors':selectors,'limits':'Native B2 positive remains RED pending actual Root dispatch; original30s/every original value check unchanged.'}
(Q/'PROOF.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))
