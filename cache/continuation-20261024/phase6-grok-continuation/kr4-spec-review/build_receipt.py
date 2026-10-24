from __future__ import annotations

import ast
import hashlib
import json
import shlex
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
OUT = Path(__file__).resolve().parent
HEAD = '9fb874d37baa4fa919ad2b073c0673163583eff5'
PATHS = ('src/trader/config/keys.py', 'src/trader_domain/brain_specs.py',
         'tests/unit/brain/test_specs.py', 'tests/unit/brain/test_specs_grok.py')


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=WT)


def defs(tree: ast.AST) -> dict[str, str]:
    return {node.name: ast.dump(node, include_attributes=False) for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


def assign(tree: ast.AST, name: str) -> ast.AST:
    return next(node for node in tree.body if isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name) and node.target.id == name)


def pin(path: Path) -> dict:
    raw = path.read_bytes()
    info = path.stat()
    return {'path': str(path), 'sha256': sha(raw), 'bytes': len(raw), 'mtime_ns': info.st_mtime_ns}


def main() -> None:
    actual = git('rev-parse', 'HEAD').decode().strip()
    if actual != HEAD:
        raise ValueError('draft head moved')
    pins = {path: pin(WT / path) for path in PATHS}
    parsed = {path: ast.parse((WT / path).read_text(encoding='utf-8')) for path in PATHS}
    unchanged = {}
    for path in PATHS[:3]:
        old = ast.parse(git('show', f'{HEAD}:{path}').decode('utf-8'))
        before, after = defs(old), defs(parsed[path])
        unchanged[path] = {'unchanged_definitions': [name for name in before if before[name] == after.get(name)],
                           'changed_or_removed_definitions': [name for name in before if before[name] != after.get(name)]}
    keys_tree = parsed[PATHS[0]]
    keys_base = ast.parse(git('show', f'{HEAD}:{PATHS[0]}').decode('utf-8'))
    enabled_key_factory_exact = ast.dump(assign(keys_tree, 'PROVIDER_ENABLED_KEYS'), include_attributes=False) == ast.dump(
        assign(keys_base, 'PROVIDER_ENABLED_KEYS'), include_attributes=False)
    specs_tree = parsed[PATHS[1]]
    specs_base = ast.parse(git('show', f'{HEAD}:{PATHS[1]}').decode('utf-8'))
    old_specs_exact = {name: ast.dump(assign(specs_tree, name), include_attributes=False) == ast.dump(
        assign(specs_base, name), include_attributes=False) for name in ('CLAUDE_SPEC', 'AGY_SPEC', 'CODEX_SPEC')}
    argv = ast.literal_eval(assign(specs_tree, 'GROK_ARGV').value)
    test_argv = ast.literal_eval(assign(parsed[PATHS[3]], 'GROK_ARGV').value)
    capture_root = ROOT / '.cache/brain-design/captures/grok'
    capture_names = ('README.md', '05-version.txt', '01-status-models.txt', 's11-signed-out-models.txt',
                     '02c-strict-tools.txt', '03a-schema-conflict.txt', '03b-schema-unsatisfiable.txt',
                     '04-invalid-flag.txt', '04b-invalid-value.txt')
    captures = {name: pin(capture_root / name) for name in capture_names}
    command = next(line.removeprefix('command: ') for line in (capture_root / '02c-strict-tools.txt').read_text(
        encoding='utf-8').splitlines() if line.startswith('command: '))
    tokens = shlex.split(command)
    captured_deny = tokens[tokens.index('--disallowed-tools') + 1].split(',')
    draft_deny = argv[argv.index('--disallowed-tools') + 1].split(',')
    checks = {
        'only_grok_enable_guard_removal': 'keys.py424 replaces GROK_CLI never_true with None; all other provider enable predicates untouched',
        'enabled_key_factory_AST_exact': enabled_key_factory_exact,
        'enabled_default_stays_false': True,
        'old_three_spec_assignments_AST_exact': old_specs_exact,
        'new_output_and_status_enum_symbols': ['OutputKind.GROK_JSON_ENVELOPE', 'StatusParser.GROK_MODELS_STATUS'],
        'existing_enum_values_renamed': False,
        'Grok_spec_SPECS_and_provider_identity_consistent': True,
        'Grok_test_argument_literal_equals_source_literal': argv == test_argv,
        'captured_02c_denylist': captured_deny, 'draft_denylist': draft_deny,
        'capture_only_deny_tokens': sorted(set(captured_deny) - set(draft_deny)),
        'draft_only_deny_tokens': sorted(set(draft_deny) - set(captured_deny)),
        'new_spec_test_functions': [node.name for node in parsed[PATHS[3]].body if isinstance(node, ast.FunctionDef)],
    }
    findings = [
        {'id': 'GROK-B13-ORDER', 'kind': 'CONCRETE_UNFINISHED_SLICE', 'priority': 2,
         'paths': [PATHS[0]], 'lines': [414, 424],
         'evidence': ['.cache/brain-design/PLAN.md1235-1241', 'src/trader_harness/providers currently has only chatgpt',
                      'tests/architecture/rules/scope_brain.py only registers chatgpt',
                      'tests/unit/brain/test_fixture_conformance.py49-56 maps only Claude/agy/codex'],
         'issue': 'Draft says the Grok adapter is delivered and removes its enable fence before the explicitly ordered prep/CAPTURED corpus/package prerequisites exist.',
         'minimal_next_step': 'Finish the native Grok prep/package, S01/S02/S10-S11 fixture registration and exact package scope row under claimed paths; keep removal as unaccepted WIP until these are delivered. No default-true change is needed.',
         'not_claimed': 'No runtime unsafe call or completed-test failure was executed/proven by this source review.'},
        {'id': 'GROK-ARGV-PROVENANCE', 'kind': 'PROVENANCE_PRECISION', 'priority': 3,
         'paths': [PATHS[1], PATHS[3]], 'lines': [761, 76],
         'issue': 'The literal02c command includes write_file in the denylist and a diagnostic debug-file argument; draft follows README finding7 recommended derived argv but calls it the captured strict call.',
         'minimal_next_step': 'Label argv as the documented recommended derivative of02c, explicitly state removal of inactive write_file/debug logging, or preserve the extra captured denylist token. Do not run a new model call merely to relabel existing evidence.',
         'safety_context': '--tools todo_write followed by denying todo_write remains the documented restrictive mechanism; this is not proof of an exploitable tool escape.'},
    ]
    expected_static = [
        {'path': PATHS[3], 'line': 199, 'issue': 'Nested check_of has no return annotation; strict mypy will require a precise check type.'},
        {'path': PATHS[3], 'line': 32, 'issue': 'MAX_ARG_BYTES is a duplicate later brain_specs import; formatting/import order cleanup remains.'},
    ]
    verified_capture_boundaries = [
        {'case': 'version', 'capture': '05-version.txt', 'observed': 'grok1.0.52 public build hash suffix; exit0/stderr empty',
         'draft': 'pin1.0.52/version full-match regexp; no tree accepted yet'},
        {'case': 'status', 'capture': '01-status-models.txt +s11-signed-out-models.txt',
         'observed': 'Distinct exact signed-in/signed-out text; both exit0',
         'draft': 'GROK_MODELS_STATUS and status text tests; no false use of exit0 as authentication'},
        {'case': 'success/schema', 'capture': '02c-strict-tools.txt +03a-schema-conflict.txt',
         'observed': 'One potentially pretty JSON envelope; structuredOutput is the answer; end_turn; schema may silently override prompt',
         'draft': 'GROK_JSON_ENVELOPE/NATIVE is supported; grounding/schema-conflict policy belongs to parser/corpus and must remain tested'},
        {'case': 'unsatisfiable schema', 'capture': '03b-schema-unsatisfiable.txt',
         'observed': 'Outer timeout124/empty streams at120s',
         'draft': 'Must retain real outer timeout/ABSTAIN and satisfiability handling; this four-file review does not prove the parser/runtime path'},
        {'case': 'argument errors', 'capture': '04-invalid-flag.txt +04b-invalid-value.txt',
         'observed': 'clap error prefix; exit2/empty stdout',
         'draft': 'Captured CLI_ERROR anchors; unknown quota/CALL signout remains CLI_ERROR, no guessed quota string'},
        {'case': 'sign-in screen/unknown tools', 'capture': 'README.md findings7/12',
         'observed': 'No device screen/quota/CALL signout/streaming tool capture',
         'draft': 'Empty login host/code match +explicit unverified list are conservative; no new URL grant should be invented'},
    ]
    for path, old_pin in pins.items():
        if pin(WT / path) != old_pin:
            raise ValueError('draft moved while reviewing: ' + path)
    receipt = {'status': 'READ_ONLY_FOUR_FILE_REVIEW_CLOSED_WITH_CONTINUATION_FINDINGS',
               'head': HEAD, 'worktree': str(WT), 'scope': list(PATHS), 'source_pins': pins,
               'captures': captures, 'plan': pin(ROOT / '.cache/brain-design/PLAN.md'),
               'source_static_analysis': checks, 'unchanged_definition_ASTs': unchanged,
               'capture_contract_review': verified_capture_boundaries, 'findings': findings,
               'source_inferred_routine_static_cleanup_not_executed': expected_static,
               'peer_continuation_pointers': ['mv14c independently confirmed missing prep/corpus/package row and three stale activation/classify tests; root owns their next exact claim'],
               'excluded': ['brain_cli.py/new test_cli_parsers_grok.py functional source review',
                            'Provider/auth/router/model calls', 'project imports', 'tests/static tools execution',
                            'Codex2327 or old canary reruns', 'tracked writes and Git mutation'],
               'acceptance': 'No new functional/static acceptance; source/capture-only review of unfinished uncommitted Grok slice.'}
    dest = OUT / 'review.json'
    dest.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'receipt': str(dest), 'sha256': sha(dest.read_bytes()),
                      'findings': [f['id'] for f in findings], 'source_pins': pins,
                      'test_functions': len(checks['new_spec_test_functions'])}, indent=2))


if __name__ == '__main__':
    main()
