"""Exact WIP gate AST metadata diagnostic only; never imports project code."""
import ast
import hashlib
import json
import sys
from pathlib import Path
from types import ModuleType

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q = Path(__file__).parent
path = W/'src/trader/store/repos/paper.py'
raw = path.read_bytes()
tree = ast.parse(raw.decode('utf-8'))
node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
            and n.name == '_native_flat_source_ports')
ns = {'sys':sys,'RepositoryError':ValueError,'_NATIVE_FLAT_PORT_FIELD_COUNT':4}
unit = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')],level=0), node],type_ignores=[])
exec(compile(ast.fix_missing_locations(unit), str(path), 'exec'), ns)
calls = []
class Donated:
    pass
offered = Donated()
ports = (Donated, lambda value:calls.append('checker'),
         lambda value, policy:calls.append('policy'), ())
name = 'trader.sys.service.paper_financial_source'
original = sys.modules.get(name)
module = ModuleType(name)
module._NATIVE_FLAT_SOURCE_PORTS = ports
sys.modules[name] = module
try:
    accepted = ns['_native_flat_source_ports'](offered, object()) is ports
finally:
    if original is None:
        del sys.modules[name]
    else:
        sys.modules[name] = original
result = {'scope':'EXACT_AST_METADATA_ONLY_NO_PROJECT_IMPORT_NO_SQL_NO_NATIVE',
          'source_sha256':hashlib.sha256(raw).hexdigest(),
          'gate_ast_sha256':hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest(),
          'donated_tuple_accepted':accepted,'donated_callbacks':calls,
          'limitation':'Trusted module-address namespace must authenticate a concrete original capsule, not tuple shape. This does not measure native Source or a physical SQL effect.'}
(Q/'PORTS_TUPLE_CAUSE.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
assert accepted and calls == ['checker','policy']
print(json.dumps(result))
