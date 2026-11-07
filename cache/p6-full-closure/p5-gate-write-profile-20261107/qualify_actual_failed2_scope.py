from pathlib import Path
import ast
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = Path(__file__).resolve().parent / 'failed2-remedy'
EXPECTED = (
    'tests/unit/service/test_sbox_write_profile.py::test_only_the_same_actual_metadata_settings_and_clock_are_borrowed[settings]',
    'tests/unit/service/test_sbox_write_profile.py::test_owner_change_or_expiry_during_native_observation_is_not_donated[settings]',
)
LABEL = 'P5-WRITE-PROFILE-FAILED2-F8904F28C-B'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

outer = json.loads((Q / 'RESULT.json').read_text(encoding='utf-8'))
started = json.loads((Q / 'RUN_STARTED.json').read_text(encoding='utf-8'))
pref = json.loads((Q / 'CALLER_PREFLIGHT.json').read_text(encoding='utf-8'))
raw_path = Q / 'frozen-source' / (LABEL + '-result.json')
raw = json.loads(raw_path.read_text(encoding='utf-8'))
log_path = Q / 'frozen-source' / (LABEL + '.log')
assert outer['qualified'] is True
assert outer['after'] == outer['own_remaining_containers'] == []
assert outer['actual_report']['outcomes'] == {'passed': 2}
assert outer['actual_report']['deselected'] == 0
assert sha(raw_path) == outer['raw_result_sha256']
assert sha(log_path) == outer['raw_log_sha256'] == raw['log_sha256']
assert tuple(raw['selectors']) == tuple(pref['selectors']) == EXPECTED
argv = raw['argv']
assert argv.count('--') == 1 and tuple(argv[argv.index('--') + 1:]) == EXPECTED
assert argv[3:9] == ['pytest', '--leg', 'B', '--label', LABEL, '--']
commands = [line for line in log_path.read_text(encoding='utf-8').splitlines() if line.startswith('===== pytest-B: ')]
assert len(commands) == 1 and commands[0].endswith(' -q ' + ' '.join(EXPECTED))
assert sha(Q / 'run_once.py') == started['caller_sha256'] == pref['caller_sha256']
assert sha(Q / 'strict_literal_settings_runner.py') == started['runner_sha256'] == pref['closed_literal_runner_sha256']
assert tuple((Q / 'SELECTORS.txt').read_text(encoding='utf-8').splitlines()) == EXPECTED
proof = {
    'status': 'ACTUAL_EXECUTED_FAILED2_SCOPE_QUALIFIED_BY_RETAINED_ARGV_AND_LOG',
    'review_finding': 'Original caller could judge a wrong two-test selection because SELECTORS file had no literal binding. This potential remains historical; no earlier binding is invented.',
    'actual_run': 'Already terminal before review message was read; original runner/caller/log/result preserved byte-exact. No native replay.',
    'actual_expected_selectors': EXPECTED,
    'actual_saved_selectors': raw['selectors'], 'actual_executed_argv': argv,
    'actual_inner_command': commands[0],
    'raw_result_sha256': sha(raw_path), 'raw_log_sha256': sha(log_path),
    'original_caller_sha256': sha(Q / 'run_once.py'),
    'actual_source': raw['head'], 'archive_sha256': raw['archive_sha256'],
    'report': outer['actual_report'], 'before_after_source_guards': 'HELD',
    'not_claimed': 'No assertion that selector pin existed before this execution; actual selection comes from retained original command/argv, not file counts or reconstructed memory.',
    'phase_accepted': False,
}
literal = repr(EXPECTED)
runner = (Q / 'strict_literal_settings_runner.py').read_text(encoding='utf-8')
anchor = 'def preflight(source, selectors):\n'
assert runner.count(anchor) == 1
runner = runner.replace(anchor, anchor + '    assert tuple(selectors) == ' + literal + '\n', 1)
new_runner = Q / 'selector_pinned_successor_runner.py'
assert not new_runner.exists()
new_runner.write_text(runner, encoding='utf-8', newline='\n')
caller = (Q / 'run_once.py').read_text(encoding='utf-8')
anchor = "SELECTORS=(Q/'SELECTORS.txt').read_text(encoding='utf-8').splitlines()\n"
assert caller.count(anchor) == 1
caller = caller.replace(anchor, anchor + 'EXPECTED_SELECTORS=' + literal + '\nassert tuple(SELECTORS)==EXPECTED_SELECTORS\nSELECTOR_SHA=hashlib.sha256((Q/\'SELECTORS.txt\').read_bytes()).hexdigest()\n', 1)
caller = caller.replace("RUNNER=Q/'strict_literal_settings_runner.py'", "RUNNER=Q/'selector_pinned_successor_runner.py'", 1)
old_pin = pref['closed_literal_runner_sha256']
assert "RUNNER_SHA='" + old_pin + "'" in caller
caller = caller.replace("RUNNER_SHA='" + old_pin + "'", "RUNNER_SHA='" + sha(new_runner) + "'", 1)
anchor = '    errors=[]\n'
assert caller.count(anchor) == 1
caller = caller.replace(anchor, anchor + "    if tuple(SELECTORS)!=EXPECTED_SELECTORS or sha(Q/'SELECTORS.txt')!=SELECTOR_SHA:errors.append('exact selector tuple/file')\n", 1)
ast.parse(caller)
ast.parse(runner)
new_caller = Q / 'selector_pinned_successor_caller.py'
assert not new_caller.exists()
new_caller.write_text(caller, encoding='utf-8', newline='\n')
proof['future_successor'] = {'caller_sha256': sha(new_caller), 'runner_sha256': sha(new_runner), 'pins': 'Exact immutable two-selector tuple asserted before launch and in guarded afterchecks + runner preflight; selector bytes pinned.', 'executed': False, 'one_attempt_fence': 'Existing RUN_STARTED prevents this same source/label replay.'}
(Q / 'ACTUAL_EXECUTED_SCOPE_QUALIFICATION.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'actual_scope': 'qualified exact failed2 by original argv + inner command', 'actual_source': raw['head'], 'raw_log_sha256': sha(log_path), 'supplement_sha256': sha(Q / 'ACTUAL_EXECUTED_SCOPE_QUALIFICATION.json'), 'successor_executed': False}), flush=True)
