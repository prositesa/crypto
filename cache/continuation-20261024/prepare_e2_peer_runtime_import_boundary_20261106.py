from pathlib import Path
import ast
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = ROOT / '.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2'
OLD = BASE / 'native-peer-driver-v2'
OUT = BASE / 'native-peer-driver-v3'
driver = OLD / 'run_peer_checked.py'
old = driver.read_text(encoding='utf-8')
assert hashlib.sha256(driver.read_bytes()).hexdigest() == '5cbf472047c49cdd4c120fb4ac94508ed354af5c8434b33ca7268142b4f8efe2'
failure = {
    'state': 'HOST_PREFLIGHT_RED_BEFORE_EXECUTION',
    'source_head': '2b4735be835ab089fdf76d779a091f199842a6ea',
    'stage': 'Static ast.walk incorrectly required dormant container-only SystemClock import to be host stdlib.',
    'line': 237, 'exception': 'AssertionError',
    'module_executed': False, 'container_started': False, 'native_cases_run': 0,
    'preserved_empty_reserved_output': 'P5-E2-NATIVE-PEER5-X86-V2',
    'remedy': 'Top-level import preflight and actual runtime stdlib-only import hook. No product source or native assertion change.',
}
(OLD / 'HOST_PREFLIGHT_RED.json').write_text(json.dumps(failure, indent=2)+'\n', encoding='utf-8')
new = old.replace('native-peer-driver-v2', 'native-peer-driver-v3').replace('P5-E2-NATIVE-PEER5-X86-V2', 'P5-E2-NATIVE-PEER5-X86-V3')
new = new.replace('import ast\n', 'import ast\nimport builtins\n', 1)
assert new.count('for node in ast.walk(gate_tree):') == 1
new = new.replace('for node in ast.walk(gate_tree):', 'for node in gate_tree.body:')
before = '''    gate = ModuleType(gate_name)
    gate.__file__ = str(gate_path)
    sys.modules[gate_name] = gate
'''
after = '''    def host_import(name, globals=None, locals=None, fromlist=(), level=0):
        # Only the trusted host stdlib may be imported by executed gate code.
        if level != 0 or name.split(".")[0] not in sys.stdlib_module_names:
            raise ImportError("CAPTURED_HOST_GATE_NONSTDLIB_IMPORT_REFUSED")
        return builtins.__import__(name, globals, locals, fromlist, level)

    gate = ModuleType(gate_name)
    gate.__file__ = str(gate_path)
    gate.__dict__["__builtins__"] = dict(vars(builtins), __import__=host_import)
    sys.modules[gate_name] = gate
'''
assert new.count(before) == 1
new = new.replace(before, after)
inverse = new.replace(after,before).replace('import ast\nimport builtins\n','import ast\n',1).replace('for node in gate_tree.body:', 'for node in ast.walk(gate_tree):').replace('native-peer-driver-v3','native-peer-driver-v2').replace('P5-E2-NATIVE-PEER5-X86-V3','P5-E2-NATIVE-PEER5-X86-V2')
assert ast.dump(ast.parse(inverse),include_attributes=False) == ast.dump(ast.parse(old),include_attributes=False)
OUT.mkdir(exist_ok=False)
(OUT / 'run_peer_checked.py').write_text(new,encoding='utf-8',newline='\n')
(OUT / 'peer_inner.py').write_bytes((OLD / 'peer_inner.py').read_bytes())
ready = json.loads((OLD / 'SOURCE_READY.json').read_text(encoding='utf-8'))
ready.update(state='RUNTIME_IMPORT_BOUNDARY_REMEDY_REQUIRES_NONAUTHOR_DELTA',
             driver_sha256=hashlib.sha256((OUT/'run_peer_checked.py').read_bytes()).hexdigest(),
             predecessor_driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(),
             inverse_whole_ast_exact_except_disclosed_loader_delta=True,
             driver_only_delta='Fresh path/label; top-level static stdlib guard plus actual runtime import hook on captured gate. Refuse all nonstdlib/relative executed imports. No product source, purpose, budget, native inner or report change.',
             prior_preflight_red=failure)
(OUT/'SOURCE_READY.json').write_text(json.dumps(ready,indent=2)+'\n',encoding='utf-8')
print(json.dumps(ready),flush=True)
