"""Record the bounded test-only correction and preserve its exact static evidence."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
WORK = ROOT / '.cache/p5-workers/h3-transport-scope'
CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = WORK / '.cache/h3-transport-scope'
TARGET = 'tests/hardening/h3/test_write_paths.py'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard = module('guard', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
claim = '7203f611e10b23259b7795ce4fc2796f491ae82d'
before_head = '547305be259878bf800a7793255ca99935cb73e5'
assert guard.git(WORK, 'rev-parse', 'HEAD') == before_head
assert guard.git(WORK, 'diff', '--name-only').splitlines() == [TARGET]
before = (AREA / 'before.test_write_paths.py.txt').read_bytes()
raw = (WORK / TARGET).read_bytes()
assert hashlib.sha256(before).hexdigest() == '38851996442bb9b6dae775a55103ecd7b742a78e9e2fd5bda8a4a868ffe749f0'
digest = hashlib.sha256(raw).hexdigest()
assert digest == '25754e7580bfa8cf039a343bf37a50d0d521349e7a068a48b95e2671ac5abd57'
for phase in ('cheap-passive-final', 'mypy-passive-final'):
    static = json.loads((AREA / ('static-' + phase) / 'result.json').read_text(encoding='utf-8'))
    assert static['source_sha256'] == digest and all(row['exit'] == 0 for row in static['rows'])
old_ast, new_ast = ast.parse(before), ast.parse(raw)
definition = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
old_defs = {node.name: node for node in old_ast.body if isinstance(node, definition)}
new_defs = {node.name: node for node in new_ast.body if isinstance(node, definition)}
dump = lambda node: ast.dump(node, include_attributes=False)
changed = {name for name in old_defs if dump(old_defs[name]) != dump(new_defs[name])}
assert changed == {'_references', 'assert_factory_pinned'}
old_only = ast.Module(body=[new_defs[node.name] if isinstance(node, definition) else node for node in old_ast.body], type_ignores=[])
assertions = lambda tree: [dump(node) for node in ast.walk(tree) if isinstance(node, ast.Assert)]
assert assertions(old_ast) == assertions(old_only) and len(assertions(old_ast)) == 112
old_statements = [dump(node) for node in old_ast.body if not isinstance(node, definition)]
new_statements = [dump(node) for node in new_ast.body if not isinstance(node, definition)]
assert old_statements == new_statements
old_text, new_text = before.decode('utf-8'), raw.decode('utf-8')
first_test = 'def test_every_exchange_transport_of_core_is_built_at_a_spied_factory_site()'
assert new_text[new_text.index(first_test):].startswith(old_text[old_text.index(first_test):])
assert new_text[:new_text.index('def _annotation_transport_references')] == old_text[:old_text.index('def _references')]
proof = {'status': 'STATIC_READY_RUNTIME_UNRUN', 'base': '2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6',
         'claim': claim, 'before_sha256': hashlib.sha256(before).hexdigest(), 'candidate_sha256': digest,
         'all_original_assertion_ASTs_held': 112, 'new_assertions': len(assertions(new_ast)) - 112,
         'old_definitions_changed': sorted(changed), 'all_other_original_definitions_exact': True,
         'old_imports_and_nondefinition_statements_exact': True,
         'entire_original_test_and_fixture_suffix_byte_held': True,
         'all_product_source_unchanged': True,
         'controls': {'cheap_AST_cases': 26, 'integrated_source_mutants': 2, 'execution': 'UNRUN'},
         'metadata': 'Only direct unaliased imports, simple Name/Attribute/constants/PEP604 annotation syntax and direct-Name Is/IsNot operands; no Subscript/List/Tuple annotation allowance.',
         'refused': 'Actual or qualified constructor calls, qualified runtime class lookups, aliases, defaults, returns/escapes, class bases, type aliases and annotation calls/bindings.',
         'factory_reference_scan': 'ORIGINAL_ALL_REFERENCE_BEHAVIOR_HELD',
         'phase_acceptance': False}
(AREA / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')

path = WORK / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
paragraphs = text.split('\n\n')
matches = [i for i, paragraph in enumerate(paragraphs) if paragraph.startswith('- **P5-H3-TRANSPORT-SCOPE-20261124 / SOURCE READY:')]
assert len(matches) == 1
paragraphs[matches[0]] = ('- **P5-H3-TRANSPORT-SCOPE-20261124 / SOURCE READY:** Root Codex01a20925 / helper p5_h3_transport_scope / win-naji; '
    'base2861/file3885→25754e75, Ruff/format/fresh strictMypy1 GREEN. Structural metadata classification corrects actual import17/type-identity95 falsepositive; '
    'factory references unchanged, all112 old assertion ASTs and entire original fixture/test suffix byte-held. Root-approved one narrowing retains only passive simple annotations; Subscript/List/Tuple remain references. '
    '26 cheap AST controls +2 source-seam mutations authored UNRUN; prior547305/2cd/source-only selector0 preserved, no runtime credit. '
    'Evidence .cache/integration/p5-h3-transport-scope-20261124; Root owns official full selected Linux B/A and any causal mutant/native disposition. '
    'Only scanner hunk/necessary helpers/new controls changed; no product/privateBrain/financial/codec/sharedtool write. Deliver bounded patch only, do not merge unrelated2861 P6 source.')
lines = '\n\n'.join(paragraphs).splitlines(keepends=True)
indices = [i for i, line in enumerate(lines) if line.startswith('| P5-H3-TRANSPORT-SCOPE-20261124 |')]
assert len(indices) == 1
lines[indices[0]] = ('| P5-H3-TRANSPORT-SCOPE-20261124 | Root Codex01a20925 / p5_h3_transport_scope / win-naji | '
                     'Source25754e75 static Ruff/format/Mypy1 GREEN; all112 old assertions/schema13/fixtures held. '
                     '26 cheap AST+2 actual-source controls UNRUN; bounded scanner patch ready for Root official Linux three-file B/A scope, no native/phase credit. |\n')
path.write_text(''.join(lines), encoding='utf-8', newline='\n')
ledger = WORK / 'docs/spec/mistakes-ledger.md'
entry = ('\n\nRoot technical decision H3-PASSIVE-ANNOTATION-ONLY-20261124 narrows the new annotation grammar before qualification: '
    'Subscript/List/Tuple annotations can carry a constructor into a custom subscription handler and were beyond the measured direct-name case. '
    'They stay ordinary references; only simple Name/Attribute/constants/PEP604 metadata is admitted. A single parsed Builder[Httpx2Transport] snippet '
    'automates that refusal without a custom builder/getter/donor/origin test. Original547305/source2cd and its selector0 remain preserved and unqualified; '
    'the successor has26 cheap AST controls plus2 integrated source mutations, all runtime still under Root.\n')
ledger.write_text(ledger.read_text(encoding='utf-8').rstrip() + entry, encoding='utf-8', newline='\n')
legacy_entry = ('\n\n## 2026-11-24 — H3 counted a borrowed transport type classification as construction\n\n'
    'Actual retained H3 source38851996 refused paper_service.py because its direct unaliased Httpx2Transport import at17 and '
    'type(transport) is not Httpx2Transport classification at95 were both treated as construction/escaping callable references. '
    'The product check does not construct a transport or add a factory site. Prior actual fixture3 Linux467PASS/1H3RED is retained; '
    'this helper ran no product tests on Windows and grants no Linux/native acceptance.\n\n'
    'The bounded test-only repair distinguishes unaliased imports, plain annotation syntax and direct-name identity comparisons from '
    'constructor uses. Qualified runtime class lookups remain references because an attribute access can execute a getter. '
    'Factory names keep their original import/load/alias treatment and exact spy-site set. Calls, callable defaults, returned or captured '
    'constructors, aliases, class bases, type aliases, annotation calls and named bindings remain refused. '
    'Twenty-five small AST controls and two integrated source mutations automate this distinction; all112 old assertion ASTs and the entire '
    'original fixture/test suffix are byte-held, including Schema ReadResult13/taw._release_rows, every verb/reply and zero-egress checks. '
    'No program-owned class/Code/globals authenticity checker is introduced. Rule: classify the actual use before equating a symbol reference '
    'with a construction path; never cure a nonconstructing reference with a defining-origin proxy or a whole-file exemption. '
    'Root must run the official affected Linux scope and a meaningful causal control before credit.\n')
owned = [TARGET, 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md']
assert set(guard.git(WORK, 'diff', '--name-only').splitlines()) == set(owned)
commit.pipeline(WORK, 'Keep H3 annotation metadata passive before qualification', owned,
                'HEAD:codex/p5-h3-transport-scope-20261124', guard.runner, expected_head=before_head)
head = guard.git(WORK, 'rev-parse', 'HEAD')
assert not guard.git(WORK, 'status', '--porcelain')
proof.update(head=head, clean_pushed=True)
(AREA / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
patch = guard.runner(['git', '-C', str(WORK), 'diff', '--full-index', '--binary', claim, head, '--', TARGET]).stdout
(AREA / 'H3-SCANNER-ONLY.full-index.patch').write_bytes(patch)
assert patch.count(b'diff --git ') == 1
print(json.dumps({'head': head, 'source_sha256': digest, 'scope': TARGET, 'runtime': 'UNRUN', 'phase_acceptance': False}))
