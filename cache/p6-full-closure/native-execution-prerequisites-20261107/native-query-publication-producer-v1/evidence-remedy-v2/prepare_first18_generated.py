import ast
import hashlib
import json
from pathlib import Path

q = Path(__file__).parent
out = Path('C:/Users/NSDAA/CRYPTO/.cache/hist227/query-first18')
assert not out.exists()
proof = json.loads((q / 'SOURCE_DELTA_PROOF.json').read_text(encoding='utf-8'))
freeze = json.loads((q / 'SOURCE_CHECKPOINT_FREEZE.json').read_text(encoding='utf-8'))
assert freeze['head'] == 'd7cbc1f704ffb8eec262ffd9b3822f509f669a06'
selectors = tuple(proof['literal_selectors'])
assert len(selectors) == 11 and proof['literal_cases'] == 18
metadata = {'head': freeze['head'], 'source_zip_sha256': freeze['archive_sha256'],
            'manifest': freeze['files'], 'git_blob_oids': freeze['git_blob_oids']}
raw = (json.dumps(metadata, indent=2) + '\n').encode('utf-8')
digest = hashlib.sha256(raw).hexdigest()
script = Path('C:/Users/NSDAA/CRYPTO/.cache/hist227/query-h1/run_hardening_once.py').read_text(encoding='utf-8')
script = script.replace("'d6dc7bc9c48623dbc7c449dc8eae9ee572d73826'", repr(freeze['head']))
start = script.index('INPUTS = ')
end = script.index('\ndef sha(', start)
script = script[:start] + (
    'INPUTS = ' + repr({'remedy': ('CURRENT_FREEZE.json', digest, 'current.zip', freeze['archive_sha256'], freeze['head'])}) + '\n'
    'REMEDY_SELECTORS = ' + repr(selectors) + '\n'
    "STAGES = (('remedy','new18','P5-QUERY-OMS-D7CBC-NEW18-X86',REMEDY_SELECTORS,18),)\n"
) + script[end:]
start = script.index('def selectors_preflight(')
end = script.index('\ndef run_stage(', start)
function = '''def selectors_preflight(archive, selectors, expected):
    assert selectors == LITERAL and expected == 18
    count = 0
    with zipfile.ZipFile(archive) as z:
        for selector in selectors:
            file, name = selector.split('::')
            tree = ast.parse(z.read(file).decode('utf-8'))
            nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
            assert len(nodes) == 1
            cases = 1
            for deco in nodes[0].decorator_list:
                if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == 'parametrize':
                    names = ast.literal_eval(deco.args[0])
                    names = names.split(',') if isinstance(names, str) else names
                    assert 'request' not in [n.strip() for n in names]
                    assert isinstance(deco.args[1], (ast.List, ast.Tuple))
                    cases *= len(deco.args[1].elts)
            count += cases
    assert count == 18
'''.replace('LITERAL', repr(selectors))
script = script[:start] + function + script[end:]
old = "outcomes['passed'] > 0"
assert script.count(old) == 1
script = script.replace(old, "outcomes['passed'] == expected == 18")
script = script.replace('Causal/negative/new-history component only;', 'Native SQL QUERY producer component with synthetic read DATA only;')
script = script.replace('HISTORY_STAGE_UNQUALIFIED:', 'QUERY_STAGE_UNQUALIFIED:')
ast.parse(script)
out.mkdir()
(out / 'CURRENT_FREEZE.json').write_bytes(raw)
(out / 'current.zip').write_bytes((q / 'SOURCE_CHECKPOINT.zip').read_bytes())
(out / 'run_query18_once.py').write_text(script, encoding='utf-8', newline='\n')
result = {'status': 'PREPARED_NOT_INVOKED', 'source': freeze['head'], 'scope': 'new18 only',
          'caller': str(out / 'run_query18_once.py'),
          'caller_sha256': hashlib.sha256((out / 'run_query18_once.py').read_bytes()).hexdigest(),
          'literal_selectors': selectors, 'expected': 18,
          'native': 'UNRUN; explicit quiet-turn release required',
          'no_full_gate_phase_factory_or_read_authority': True}
(q / 'FIRST18_CALLER_PREPARATION.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
