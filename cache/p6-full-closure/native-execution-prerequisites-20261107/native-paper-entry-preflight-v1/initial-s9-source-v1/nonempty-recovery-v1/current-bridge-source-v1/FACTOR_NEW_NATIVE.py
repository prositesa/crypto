from pathlib import Path
import ast,json,hashlib
p=Path('src/trader/risk/native_paper.py');raw=p.read_bytes();s=raw.decode('utf-8').replace('\r\n','\n')
e=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1').resolve();e=Path('\\\\?\\'+str(e))/'current-bridge-source-v1'
(e/'NATIVE_FACTOR_BEFORE.raw').write_bytes(raw)
(e/'NATIVE_FACTOR_PREP1_FAILURE.json').write_text(json.dumps({'result':'PREPARATION_REFUSAL','error':'IndentationError at generated line2790: replacing only first line of formatted multiline assignment left continuation; ast.parse stopped BEFORE source write','source_sha256_held':hashlib.sha256(raw).hexdigest(),'tests_or_gates':'NONE'},indent=2)+'\n',encoding='utf-8')
a=s.index('        namespace = vars(module)\n        kinds = tuple',s.index('    def declare_prepared()'))
b=s.index('        token = object()\n        prepared.append(',a)
block=s[a:b]
helper='''def _operating_preparation_data(namespace: dict[str, Any], publisher_functions: tuple[Any, ...]) -> tuple[Any, ...]:
    module = sys.modules.get("trader.risk.paper_prepared")
    if type(module) is not ModuleType or vars(module) is not namespace:
        raise InvalidCommit("PAPER_OPERATING_PREPARATION_DEFINING_EOF_REQUIRED")
'''+''.join(line[4:] for line in block.splitlines(keepends=True) if line.strip()!='namespace = vars(module)')+'''    return namespace, classes, functions, metadata_kind, metadata_slots, surface_kind, surface_slots, publisher_surface, values


'''
s=s[:a]+'''        data = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_preparation_data"
        )(vars(module), publisher_functions)
'''+s[b:]
a=s.index('        prepared.append(',s.index('    def declare_prepared()'));b=s.index('        return token',a);s=s[:a]+'        prepared.append((token, *data))\n'+s[b:]
a=s.index('        namespace = vars(module)\n        metadata = namespace.get(',s.index('    def declare_runtime()'));b=s.index('        token = object()\n        runtime.append(',a)
block=s[a:b]
helper+='''def _operating_runtime_baseline(row: tuple[Any, ...], namespace: dict[str, Any]) -> tuple[Any, ...]:
    module = sys.modules.get("trader.sys.service.paper_runtime")
    if type(module) is not ModuleType or vars(module) is not namespace:
        raise InvalidCommit("PAPER_OPERATING_RUNTIME_DEFINING_EOF_REQUIRED")
'''+''.join(line[4:] for line in block.splitlines(keepends=True) if line.strip()!='namespace = vars(module)')+'''    return namespace, metadata, values, nested


'''
s=s[:a]+'''        data = _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_operating_runtime_baseline"
        )(row, vars(module))
'''+s[b:]
s=s.replace('runtime.append((token, namespace, metadata, values, nested))','runtime.append((token, *data))')
t=ast.parse(s);factory=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='_make_operating_runtime_declaration');ranges=[];lines=s.splitlines(keepends=True)
for child in factory.body:
 if isinstance(child,ast.FunctionDef) and child.name in {'declare_runtime','operations'}:
  first=child.body[0];assert isinstance(first,ast.If) and 'preparation_current.__code__' in ast.get_source_segment(s,first);ranges.append((first.lineno,first.end_lineno))
for a,b in sorted(ranges,reverse=True):del lines[a-1:b]
s=''.join(lines)
a=s.index('    preparation_role = ');b=s.index('\n\n',a);s=s[:a]+s[b+2:]
s=s.replace('    return declare_prepared, declare_runtime, operations\n','    return declare_prepared, declare_runtime, operations, preparation_current\n')
s=s.replace('def _make_operating_runtime_declaration()',helper+'def _make_operating_runtime_declaration()')
s=s.replace('from threading import Lock, RLock, current_thread, get_ident\n','from threading import Lock, RLock, current_thread, get_ident\nfrom sys import _getframe\n')
s=s.replace('caller = sys._getframe(1)','caller = _getframe(1)')
s=s.replace('    Callable[[], object], Callable[[], object], Callable[[], tuple[Any, ...]]\n]:','    Callable[[], object], Callable[[], object], Callable[[], tuple[Any, ...]], Callable[[], tuple[Any, ...]]\n]:')
old='''_declare_operating_preparation, _declare_operating_runtime, _operating_runtime_operations = (
    _make_operating_runtime_declaration()
)'''
assert s.count(old)==1
s=s.replace(old,'_declare_operating_preparation, _declare_operating_runtime, _operating_runtime_operations, _operating_preparation_current = _make_operating_runtime_declaration()')
s=s.replace('"_operating_runtime_operations",\n','"_operating_runtime_operations",\n            "_operating_preparation_current",\n            "_operating_preparation_data",\n            "_operating_runtime_baseline",\n',1)
a=s.index('    operating_closures = ');b=s.index('    for kind in ',a);cl=s[a:b];cl=cl.replace('"_operating_runtime_operations",','"_operating_runtime_operations",\n            "_operating_preparation_current",');s=s[:a]+cl+s[b:]
ast.parse(s);p.write_text(s,encoding='utf-8',newline='\n')