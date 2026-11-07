import ast
import hashlib
import json
from pathlib import Path

q = Path(__file__).parent
caller = Path('C:/Users/NSDAA/CRYPTO/.cache/hist227/query-first18/run_query18_once.py')
raw = caller.read_bytes()
assert hashlib.sha256(raw).hexdigest() == '72c5aa334ba111546f641e60135a27aa263b69a16d8eb6c940f324beac96cd7e'
tree = ast.parse(raw.decode('utf-8'))
names = {'sha', 'git', 'load_inputs', 'selectors_preflight'}
body = []
for n in tree.body:
    if isinstance(n, (ast.Import, ast.ImportFrom, ast.Assign)):
        body.append(n)
    elif isinstance(n, ast.FunctionDef) and n.name in names:
        body.append(n)
module = ast.Module(body=body, type_ignores=[])
namespace = {'__file__': str(caller), '__name__': '_captured_readonly_query_preflight'}
exec(compile(module, str(caller), 'exec'), namespace)
inputs = namespace['load_inputs']()
for key, leaf, label, selectors, expected in namespace['STAGES']:
    assert expected == 18
    namespace['selectors_preflight'](caller.parent / namespace['INPUTS'][key][2], selectors, expected)
assert not (caller.parent / 'ONE_ATTEMPT_STARTED').exists()
assert not (caller.parent / 'new18').exists()
assert caller.read_bytes() == raw
result = {'status': 'READONLY_SOURCE_ARCHIVE_LITERAL_PREFLIGHT_PASS',
          'caller_sha256': hashlib.sha256(raw).hexdigest(),
          'source': inputs['remedy']['head'], 'file_count': len(inputs['remedy']['manifest']),
          'new_cases': 18, 'native': 'UNRUN',
          'not_run': 'No main, image/Docker command, container, native test, remote target or one-attempt fence.',
          'remaining': 'Root source review and explicit quiet-turn native release; actual image/lifetime before-after checks remain in original invocation'}
(q / 'READONLY_FIRST18_PREFLIGHT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
