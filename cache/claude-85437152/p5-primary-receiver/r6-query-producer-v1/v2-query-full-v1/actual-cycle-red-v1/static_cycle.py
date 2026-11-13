"""Static-only inverse, runtime-body bytecode and authentication-order proof."""
from pathlib import Path
from types import CodeType
import ast
import copy
import hashlib
import json
import subprocess
import sys

E = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
name = 'src/trader/store/repos/paper.py'
label = sys.argv[1]
target = E / 'candidate' / name
original = (E / 'original' / name).read_bytes()
receipt = {'commands': [], 'before': hashlib.sha256(target.read_bytes()).hexdigest(), 'runtime': 'NO_PRODUCT_IMPORT_OR_EXECUTION'}
for operation in ('format', 'check'):
    argv = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-I', '-B', '-m', 'ruff', operation, '--config', str(W / 'pyproject.toml'), '--stdin-filename', name, '-']
    result = subprocess.run(argv, cwd=W, input=target.read_bytes(), capture_output=True, check=False)
    (E / (label + '_' + operation + '.stdout.log')).write_bytes(result.stdout)
    (E / (label + '_' + operation + '.stderr.log')).write_bytes(result.stderr)
    receipt['commands'].append({'argv': argv, 'exit': result.returncode})
    (E / (label + '.json')).write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    if result.returncode:
        print(result.stdout.decode('utf-8'))
        raise SystemExit(result.returncode)
    if operation == 'format':
        target.write_bytes(result.stdout)
raw = target.read_bytes()
old, new = ast.parse(original), ast.parse(raw)
def type_block(tree):
    return next(node for node in tree.body if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == 'TYPE_CHECKING')
def subject(tree):
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'PaperRepository')
    return next(node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name == 'native_economic_operation')
old_type, new_type = type_block(old), type_block(new)
old_fn, new_fn = subject(old), subject(new)
old_import = [node for node in old_type.body if isinstance(node, ast.ImportFrom) and node.module == 'trader.adapters.paper.venue']
assert len(old_import) == 1 and [item.name for item in old_import[0].names] == ['PaperVenue']
new_import = [node for node in new_type.body if isinstance(node, ast.ImportFrom) and node.module == 'typing']
assert len(new_import) == 1 and [item.name for item in new_import[0].names] == ['Protocol']
protocol = [node for node in new_type.body if isinstance(node, ast.ClassDef)]
assert len(protocol) == 1 and protocol[0].name == '_NativeEconomicVenue'
expected_protocol = ast.parse('class _NativeEconomicVenue(Protocol):\n    @property\n    def scope(self) -> VenueScope: ...').body[0]
assert ast.dump(protocol[0]) == ast.dump(expected_protocol)
filtered_old = ast.Module(body=[node for node in old_type.body if node not in old_import], type_ignores=[])
filtered_new = ast.Module(body=[node for node in new_type.body if node not in [*new_import, *protocol]], type_ignores=[])
assert ast.dump(filtered_old) == ast.dump(filtered_new)
old_venue = next(arg for arg in old_fn.args.args if arg.arg == 'venue')
new_venue = next(arg for arg in new_fn.args.args if arg.arg == 'venue')
assert ast.dump(old_venue.annotation) == ast.dump(ast.Name(id='PaperVenue', ctx=ast.Load()))
assert ast.dump(new_venue.annotation) == ast.dump(ast.Name(id='_NativeEconomicVenue', ctx=ast.Load()))
assert ast.dump(ast.Module(body=old_fn.body, type_ignores=[])) == ast.dump(ast.Module(body=new_fn.body, type_ignores=[]))
restored = copy.deepcopy(new)
type_block(restored).body = copy.deepcopy(old_type.body)
next(arg for arg in subject(restored).args.args if arg.arg == 'venue').annotation = copy.deepcopy(old_venue.annotation)
assert ast.dump(old) == ast.dump(restored)
new_rows, old_rows = raw.decode('utf-8').splitlines(keepends=True), original.decode('utf-8').splitlines(keepends=True)
assert new_type.end_lineno is not None and old_type.end_lineno is not None
old_next = next(node for node in old.body if node.lineno > old_type.end_lineno)
new_next = next(node for node in new.body if node.lineno > new_type.end_lineno)
inverse = ''.join(new_rows[:new_type.lineno - 1]) + ''.join(old_rows[old_type.lineno - 1:old_next.lineno - 1]) + ''.join(new_rows[new_next.lineno - 1:])
assert inverse.count('venue: _NativeEconomicVenue') == 1
inverse = inverse.replace('venue: _NativeEconomicVenue', 'venue: PaperVenue')
assert inverse.encode('utf-8') == original
assert old_fn.end_lineno is not None and new_fn.end_lineno is not None
old_body = ''.join(old_rows[old_fn.body[0].lineno - 1:old_fn.end_lineno])
new_body = ''.join(new_rows[new_fn.body[0].lineno - 1:new_fn.end_lineno])
assert old_body == new_body
read = next(node for node in new_fn.body if isinstance(node, ast.FunctionDef) and node.name == 'read')
calls = [node for node in ast.walk(read) if isinstance(node, ast.Call) and isinstance(node.func, ast.Subscript) and isinstance(node.func.value, ast.Name) and node.func.value.id == 'methods' and isinstance(node.func.slice, ast.Constant) and node.func.slice.value == 'check_economic_operation']
getters = [node for node in ast.walk(read) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == 'venue' and node.attr == 'scope']
assert len(calls) == len(getters) == 1 and calls[0].lineno < getters[0].lineno
def function_code(raw_source):
    module = compile(raw_source, name, 'exec', dont_inherit=True)
    cls = next(item for item in module.co_consts if isinstance(item, CodeType) and item.co_name == 'PaperRepository')
    return next(item for item in cls.co_consts if isinstance(item, CodeType) and item.co_name == 'native_economic_operation')
def normalized(code):
    return (code.co_code.hex(), tuple(normalized(item) if isinstance(item, CodeType) else item for item in code.co_consts), code.co_names, code.co_varnames, code.co_freevars, code.co_cellvars, code.co_argcount, code.co_posonlyargcount, code.co_kwonlyargcount, code.co_flags, code.co_exceptiontable.hex())
old_code, new_code = normalized(function_code(original)), normalized(function_code(raw))
assert old_code == new_code
assert (W / name).read_bytes() == original
receipt.update({'after': hashlib.sha256(raw).hexdigest(), 'whole_module_AST_inverse': True, 'whole_module_byte_inverse': True, 'runtime_body_AST_exact': True, 'runtime_body_source_bytes_exact': True, 'runtime_body_recursive_bytecode_exact_excluding_lines': True, 'original_authentication_before_scope': {'check_line': calls[0].lineno, 'scope_line': getters[0].lineno}, 'removed_edge': 'trader.store.repos.paper TYPE_CHECKING -> trader.adapters.paper.venue', 'new_interface': 'private TYPE_CHECKING-only readonly VenueScope property; no runtime interface/grant', 'physical_source_unchanged': True})
(E / (label + '.json')).write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt))
