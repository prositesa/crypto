"""Independent terminal artifact and exact namespace-only reuse audit; no rerun."""
import ast
import hashlib
import json
from collections import Counter
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
packet = here / 'packet.json'
assert sha(packet) == 'a41a2d74dcf31b5ae907b7fbb96ffeae0edd74bb0274f0f3e0a7fcf1f809537f'
p = load(packet)
assert (len(p['source33_pins']), len(p['base29_raw_exact']), len(p['exact_new4']), len(p['evidence_pins']), len(p['external_pins'])) == (33, 29, 4, 166, 14)
for field, base in [('evidence_pins', here), ('external_pins', root)]:
    for name, row in p[field].items():
        f = base / name
        assert sha(f) == row['sha256'] and f.stat().st_size == row['bytes'], name
for name, digest in p['source33_pins'].items():
    assert sha(here / 'source' / name) == digest
for name, row in p['base29_raw_exact'].items():
    assert sha(root / row['path']) == row['sha256'] == p['source33_pins'][name]
    if name.startswith('src/trader_domain/') or name in ['pyproject.toml', 'tests/unit/brain/pack_builders.py']:
        assert sha(root / name) == row['sha256']
assert not any((here / 'source/src/trader_harness/providers' / name).exists() for name in ['context.py', 'grounding.py'])
assert p['source33_pins']['src/trader_harness/providers/dispatch.py'] == '8fa028aa3d14f52f8e0d6819f1ea70a79216a60c5891b1e49b7edc5426d3d168'
# Normalize only top-level imports; complete non-import nodes stay byte-AST exact.
def normalized(tree):
    bindings, body = [], []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            for item in node.names:
                module, name, alias = node.module, item.name, item.asname
                module = {'trader_domain.brain_context': 'trader_harness.providers.context', 'trader_domain.brain_grounding': 'trader_harness.providers.grounding'}.get(module, module)
                if module == 'trader_domain' and name in ['brain_context', 'brain_grounding']:
                    assert alias == name.removeprefix('brain_')
                    module, name, alias = 'trader_harness.providers', alias, None
                bindings.append(('from', module, node.level, name, alias))
        elif isinstance(node, ast.Import):
            bindings.extend(('import', item.name, 0, '', item.asname) for item in node.names)
        else:
            body.append(ast.dump(node, include_attributes=False))
    return Counter(bindings), body
origins = load(here / 'origins.json')
assert len(origins['new4']) == 4
test_functions = assertions = 0
for row in origins['new4']:
    original, candidate = root / row['origin'], here / 'source' / row['path']
    assert sha(original) == row['original_sha256']
    before, after = ast.parse(original.read_bytes()), ast.parse(candidate.read_bytes())
    assert normalized(before) == normalized(after)
    if row['path'].endswith('brain_grounding.py') and row['path'].startswith('src/'):
        assert original.read_bytes() == candidate.read_bytes()
    if row['path'].startswith('tests/'):
        test_functions += sum(isinstance(n, ast.FunctionDef) and n.name.startswith('test_') for n in after.body)
        assertions += sum(isinstance(n, ast.Assert) for n in ast.walk(after))
assert (test_functions, assertions) == (46, 146)
graph, pending = {}, ['trader_domain.brain_context', 'trader_domain.brain_grounding']
while pending:
    name = pending.pop()
    if name in graph:
        continue
    path = here / 'source/src' / (name.replace('.', '/') + '.py')
    assert path.is_file()
    edges = set()
    for node in ast.walk(ast.parse(path.read_bytes())):
        modules = [node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names] if isinstance(node, ast.Import) else []
        for module in modules:
            if module and module.startswith('trader'):
                assert module.startswith('trader_domain.')
                edges.add(module)
    graph[name] = sorted(edges)
    pending.extend(edges - set(graph))
assert len(graph) == 16
grant = load(here.parent / 'canonical-grounding-context-root-cache-scope.json')
expected_families = set(grant['verification']['grounding_selected_families'] + grant['verification']['context_selected_families'])
details = {}
for number, label in [('run0001', 'statics'), ('run0002', 'pytest-B')]:
    d = here / 'runs' / number
    receipt = load(d / 'receipt.json')
    assert receipt['source_before'] == receipt['source_after'] == p['source33_pins'] and receipt['exit'] == 0
    assert receipt['network'] == 'none' and not receipt['root_project_mount'] and not receipt['account_mounts']
    assert receipt['image'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    for stream in ['stdout', 'stderr']:
        assert sha(d / (label + '.' + stream + '.txt')) == receipt[stream + '_sha256']
    raw = (d / (label + '.stdout.txt')).read_text(encoding='utf-8')
    markers = [json.loads(s.split(' ', 1)[1]) for s in raw.splitlines() if s.startswith('CANONICAL_RESULT ')]
    assert len(markers) == 1 and markers[0] == receipt['proof']
    proof = markers[0]
    assert proof['source_pins'] == p['source33_pins'] and proof['python'].startswith('3.14.8 ') and proof['machine'] == 'x86_64'
    assert proof['uid'] == 1000 and proof['home'] == '/home/tester' and not proof['external_network_model_account_actions']
    if label == 'statics':
        assert len(proof['tools']) == 3 and all(t['exit'] == 0 for t in proof['tools'])
        assert proof['architecture_findings'] == proof['scanner_exemptions_or_grants'] == []
        details[label] = {'tools3_all0': True, 'original_HYG_scope_findings': 0}
    else:
        imports = [json.loads(s.split(' ', 1)[1]) for s in raw.splitlines() if s.startswith('CANONICAL_IMPORT_RESULT ')]
        assert len(imports) == 1 and imports[0] == receipt['production_import_proof'] == proof['production_import']
        ip = imports[0]
        assert all(ip[k] for k in ['canonical_class_module_names', 'no_harness_or_core_or_tests_loaded', 'shared_original_B1_B2_classes_and_policy_defaults', 'single_error_class_and_function_binding'])
        assert ip['module_origins'] == {'trader_domain.brain_context': '/tmp/source/src/trader_domain/brain_context.py', 'trader_domain.brain_grounding': '/tmp/source/src/trader_domain/brain_grounding.py'}
        assert raw.index('CANONICAL_IMPORT_RESULT ') < raw.index('CANONICAL_RESULT ')
        assert proof['cases'] == len(proof['collected']) == len(set(proof['collected'])) == 33
        assert proof['failures'] == proof['errors'] == proof['skips'] == proof['exit'] == 0 and proof['deselected'] == []
        assert {n.split('::')[-1].split('[')[0] for n in proof['collected']} == expected_families
        assert len(proof['selected_families']) == 12 and proof['utf8_mode'] == 1 and '33 passed' in raw
        assert proof['dispatch_loaded_only_by_test_fixtures'] and proof['old_harness_grounding_context_not_loaded'] and not proof['whole138_or_old87_execution_claim']
        details[label] = {'actual_cases': 33, 'selected_families': 12, 'failures_errors_skips_deselected': 0, 'fresh_production_import_before_fixtures': True}
out = here / 'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLOSED_BOUNDED_CACHE_CANONICAL_NAMESPACE_NEW4', 'reviewer': '/root', 'packet_sha256': sha(packet),
    'source33_base29_evidence166_external14_exact': True, 'whole_normalized_AST_and_bindings_exact': True,
    'test_functions46_assertions146_retained': True, 'production_L0_graph16': graph, 'runtime': details,
    'review': 'Same canonical error class/bound validator, shared original L0 B1/B2 types/defaults, parent functions and complete test bodies unchanged. Production import precedes fixtures; only unchanged dispatch87 loads via tests. Full original source/tests were reviewed in parent root closures; the only new semantic concern is canonical module/class identity, directly exercised here.',
    'limits': '33 selected x64B cases only; no canonical138/A/ARM/old87 or mutant rerun claim. No actual adoption/B6-B8/callsite/journal/promptassembly/time/CLI/READY/STRONG/risk/ENTRY/economic authority. Internal repair messages remain internal; private attributes are ownership conventions.',
    'next': 'Root may publish separate exact4 actual claim after current frozen whole audits close; import-only placement does not complete application pipeline.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': 'CLOSED_CACHE_NAMESPACE_ONLY'}))
