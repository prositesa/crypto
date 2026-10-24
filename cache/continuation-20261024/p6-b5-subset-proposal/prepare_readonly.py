"""Prepare B5 ownership proposal from source AST/TOML bytes; no project imports or execution."""
import ast
import hashlib
import json
import tomllib
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
OUT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path)}


spec_path = WT / 'src/trader_domain/brain_specs.py'
module = ast.parse(spec_path.read_text(encoding='utf-8'))
assignments = {}
for node in module.body:
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        assignments[node.target.id] = node.value
    elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        assignments[node.targets[0].id] = node.value


def literal(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, (ast.Tuple, ast.List)):
        return tuple(literal(x) for x in node.elts)
    if isinstance(node, ast.Name):
        return literal(assignments[node.id])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return literal(node.left) + literal(node.right)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return node.attr
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'str':
        assert len(node.args) == 1 and not node.keywords
        return str(literal(node.args[0]))
    raise AssertionError(ast.dump(node))


data_path = WT / 'src/trader_safebox/attestd/data/deciders.toml'
data = tomllib.loads(data_path.read_text(encoding='utf-8'))
subset = {}
old_b5_subset = {}
projected_fields = ('binary', 'version', 'tree_sha256', 'argv', 'env', 'prompt_via', 'system_via', 'model_pattern')
for row in data['profiles']:
    provider = row['provider']
    name = {'claude_cli': 'CLAUDE_SPEC', 'agy_cli': 'AGY_SPEC', 'codex_cli': 'CODEX_SPEC',
            'grok_cli': 'GROK_SPEC'}[provider]
    call = assignments[name]
    assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == 'ProviderSpec'
    fields = {kw.arg: kw.value for kw in call.keywords}
    version = literal(fields['version_pin'])
    old = {
        'binary': f'/data/bin/{provider}/{version}/bin/{literal(fields["binary_name"])}',
        'version': version, 'tree_sha256': literal(fields['tree_sha256']),
        'argv': list(literal(fields['argv_template'])),
        'env': [list(pair) for pair in literal(assignments['BASE_ENV']) + literal(fields['env_required'])],
        'prompt_via': literal(fields['prompt_via']), 'system_via': literal(fields['system_via']),
        'model_pattern': literal(fields['model_regex']),
    }
    projected = {key: (None if key == 'tree_sha256' and row[key] == '' else row[key])
                 for key in projected_fields}
    old_b5_subset[provider] = old
    expected = dict(old)
    if provider == 'codex_cli':
        argv = old['argv']
        at = argv.index('-o')
        assert argv[at + 1] == '{last_file}'
        expected['argv'] = argv[:at] + argv[at + 2:]
    assert expected == projected, provider
    subset[provider] = projected

subset_document = {'format': 1, 'profiles': subset}
canonical = (json.dumps(subset_document, sort_keys=True, ensure_ascii=True,
                        separators=(',', ':')) + '\n').encode('ascii')
subset_sha = hashlib.sha256(canonical).hexdigest()
profile_sha = sha(data_path)
assert profile_sha == 'c7cbf963025510fc72314275c960d308eff6743dd907d62c132b5849b63e3c61'
peer = ROOT / '.cache/continuation-20261024/p6-si6a-protocol-profile/kr4-source-review.json'
assert sha(peer) == 'fbc0ac31fb58834d0054526db8f039bbea12f3a226f0bf80f97059dc1f0aba40'
tracked = {
    'src/trader_domain/brain_specs.py': [
        'Remove only CODEX_ARGV final -o/{last_file}; retain historical capture provenance and explicitly cite AMD6 as override.',
        'Add literal DECIDERS_PROFILE_SHA256 and DECIDERS_SUBSET_SHA256 constants: static provenance pins, not runtime authority or accepted binary-tree hashes.',
        'Document the exact eight-field projection below; ProviderSpec ABI and all helper/function ASTs stay unchanged.',
    ],
    'tests/unit/brain/test_specs_codex.py': [
        'Update independent CODEX_ARGV literal and expected placeholder pair to model/schema_file only.',
        'Update the argv renderer case; require supplying obsolete last_file to fail as an unused placeholder.',
        'Preserve model, sandbox, update-check, environment, version/status/login/parser/error oracles.',
    ],
    'tests/unit/brain/test_specs.py': [
        'Append independent raw profile SHA/canonical projected subset SHA/exact four-provider facts tests using stdlib TOML and existing SPECS/BASE_ENV.',
        'Only tests may read the fixed repository TOML path. L0 does not import/read SAFE_BOX.',
        'Keep existing test function ASTs exact; make source/pinned projection drift fail a direct assertion.',
    ],
    'tests/safebox/attestd/test_spawn_profile.py': [
        'Replace only test_each_copied_fact_matches_b5_except_the_explicit_codex_no_file_amendment temporary subtraction with direct equality.',
        'Retain all profile loader, no-output-file, UNKNOWN tree-held, time/resource/UID/model/env/codec controls.',
    ],
}
observed = {
    'src/trader_domain/brain_cli.py': 'Codex parser/status/version/classifier consumes stream and unchanged spec fields; never last_file. Preserve full source.',
    'src/trader_harness/supervisor/runner.py': 'No render_argv invocation; uses tree/model/version/prompt/env fields. Native CallPort sends request only. Preserve whole module.',
    'src/trader_harness/supervisor/env.py': 'Delegates to unchanged render_env; no argv. Preserve whole module.',
    'src/trader_harness/providers/chatgpt/prep.py': 'lstat-only auth-home/filename/modes, no spec.argv usage. Preserve whole module; no auth file opened.',
    'src/trader_safebox/attestd/spawn_profile.py': 'Already forbids Codex -o/--output-last-message/{last_file}; reuse frozen codec/runner/profile facts and native pending scope.',
    'src/trader_safebox/attestd/protocol.py': 'No protocol change; explicit episode/kind/PROBE adapter boundary remains open.',
    'src/trader_safebox/attestd/data/deciders.toml': 'Already authoritative AMD6 no-file argv. Byte-for-byte preserve data/profile/resource/UID values.',
    'tests/unit/brain/test_env.py': 'Codex required env unchanged; AST/input qualification, no full replay required.',
    'tests/unit/brain/test_runner.py': 'Current positives use Claude/Grok; Codex argv removal cannot alter any branch they call. Keep all prior70 scoped proof.',
    'tests/unit/brain/test_prep_chatgpt.py': 'Pre-call mode/path facts unchanged, independent of argv; keep prior evidence.',
}
sources = {path: pin(WT / path) for path in tracked | observed}
functions = {}
for path in sources:
    if path.endswith('.py'):
        parsed = ast.parse((WT / path).read_text(encoding='utf-8'))
        functions[path] = {node.name: {'line': node.lineno, 'end_line': node.end_lineno,
                                      'ast_sha256': hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()}
                           for node in parsed.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
proposed = {
    'status': 'READONLY_OWNERSHIP_AND_DELTA_PROPOSAL_NO_SOURCE_RELEASE',
    'worktree': str(WT), 'same_branch': 'kimi/p6-chatgpt-provider', 'tracked_ownership_exact4': tracked,
    'source_pins_before_claim': sources,
    'authority': [
        {'file': '.cache/brain-design/PLAN.md', 'lines': [1564, 1565], 'purpose': 'B5 pinned subset and Codex without-o'},
        {'file': '.cache/si-design/PLAN.md', 'lines': [784, 807, 1982, 2005, 2979, 2980], 'purpose': 'attestd owns actual launch/caps/bytes; no runner execution authority'},
    ],
    'authority_file_pins': [pin(ROOT / '.cache/brain-design/PLAN.md'), pin(ROOT / '.cache/si-design/PLAN.md')],
    'existing_SI6A_peer_reused': pin(peer),
    'binding_proposal': {
        'DECIDERS_PROFILE_SHA256': profile_sha,
        'DECIDERS_SUBSET_SHA256': subset_sha,
        'subset_encoding': 'ASCII json.dumps({format:1,profiles:{provider:eight selected fields}},sort_keys=True,ensure_ascii=True,separators=(comma,colon)) plus one LF',
        'fields': list(projected_fields),
        'tree_normalization': 'TOML empty string -> B5 None, always HELD; never invent a release tree pin.',
        'no_runtime_safe_box_import_or_file_read': True,
        'authority_boundary': 'Static mirror pins only; do not copy UID/caps/charter/slots/enforcement into L0 or alter ProviderSpec ABI.',
        'B5_unmirrored_metadata': 'Status/login/output parser/evidence tables stay unchanged and are not falsely claimed as fields supplied by deciders.toml.',
    },
    'only_actual_behavior_delta': {'provider': 'codex_cli', 'old_argv': old_b5_subset['codex_cli']['argv'],
                                  'new_argv': subset['codex_cli']['argv']},
    'consumer_and_reuse_map': observed,
    'exact_unchanged_AST_preimages': functions,
    'meaningful_native_selection_proposal': [
        'tests/unit/brain/test_specs_codex.py::test_the_argument_template_is_the_captured_production_flag_set',
        'tests/unit/brain/test_specs_codex.py::test_render_argv_replaces_the_three_placeholders (retitle to two/model+schema, preserve old-to-new node mapping)',
        'tests/unit/brain/test_specs_codex.py::test_no_codex_token_is_a_never_flag_and_the_sandbox_is_never_widened',
        'tests/unit/brain/test_specs.py::NEW raw-profile-byte pin / exact eight-field four-provider subset / canonical subset SHA controls',
        'tests/safebox/attestd/test_spawn_profile.py::replacement direct-facts-equality control only',
    ],
    'qualified_without_routine_replay': ['Other providers all fields exact', 'CODEX_ENV, version/status/login fields exact',
                                        'All old parser/prep/B6/SI6A production functions unchanged',
                                        'No2327/145/97/70 or whole128 repeated merely for constants'],
    'genuine_open_dependencies': ['Actual attestd server/IMAGE/native IO backend', 'Release tree hashes remain HELD',
                                'Explicit BrainCallRequest->CallRun episode/kind/PROBE mapping: no fabricated FINAL',
                                'S09 actual tool watcher/custody/authority remains unimplemented',
                                'SI6A8 native and MANIFEST checkpoint still ROOT-coordinated'],
    'executions': 0, 'tracked_edits': 0, 'Git_mutations': 0,
}
assert not (OUT / 'proposal.json').exists()
(OUT / 'canonical-subset-proposed.json').write_bytes(canonical)
(OUT / 'proposal.json').write_text(json.dumps(proposed, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': proposed['status'], 'proposal': str(OUT / 'proposal.json'),
                  'proposal_sha256': sha(OUT / 'proposal.json'), 'profile_sha256': profile_sha,
                  'subset_sha256': subset_sha, 'tracked_paths': list(tracked)}))
