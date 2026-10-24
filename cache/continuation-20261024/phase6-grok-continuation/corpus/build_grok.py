"""Build27 honest Grok cells from retained sanitized captures; S09 remains explicitly absent.

No provider call, credential path, project import or test execution occurs here. The fourth
matrix column below is independently typed from the plan/capture facts, never from a parser.
"""
import ast
import hashlib
import json
import re
import runpy
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
CAP = ROOT / '.cache/brain-design/captures/grok'
DEST = WT / 'tests/fixtures/brain/grok_cli'
assert not DEST.exists(), 'Never overwrite an existing corpus or another owner\'s work.'

GROK_COLUMN = {
    'S01': 'None', 'S02': 'None', 'S03': '_R.CLI_ERROR', 'S04': '_R.CLI_ERROR',
    'S05': '_R.CLI_ERROR', 'S06': '_R.INVALID_OUTPUT', 'S07': '_R.CLI_ERROR',
    'S08': '_R.AMBIGUOUS_OUTPUT', 'S09': '_R.LOCKDOWN_VIOLATION', 'S10': '_R.CLI_ERROR',
    'S11': '_R.NOT_SIGNED_IN', 'S12': '_R.VERSION_MISMATCH', 'S13': '_R.CLI_ERROR',
    'S14': '_R.CLI_ERROR', 'S15': '_R.CLI_ERROR', 'S16': '_R.MODEL_REJECTED',
    'S17': '_R.CLI_ERROR', 'S18': '_R.TIMEOUT', 'S19': '_R.CANCELLED',
    'S20': '_R.RESOURCE_LIMIT', 'S21': '_R.OUTPUT_TOO_LARGE', 'S22': '_R.SPAWN_FAILED',
    'S23': '_R.CLI_ERROR', 'S24': '_R.CLI_ERROR', 'S25': 'NOT_APPLICABLE', 'S26': '_R.CLI_ERROR',
}

loader = WT / 'tests/unit/brain/cli_fixtures.py'
source = loader.read_text(encoding='utf-8')
tree = ast.parse(source)
matrix = next(n for n in tree.body if isinstance(n, ast.AnnAssign)
              and isinstance(n.target, ast.Name) and n.target.id == 'MATRIX')
assert isinstance(matrix.value, ast.Dict)
cells = []
for key, value in zip(matrix.value.keys, matrix.value.values, strict=True):
    assert isinstance(key, ast.Constant) and isinstance(key.value, str)
    assert isinstance(value, ast.Tuple) and len(value.elts) == 4
    literal = ast.unparse(value)
    cells.append(f'    {json.dumps(key.value)}: {literal[:-1]}, {GROK_COLUMN[key.value]}),')
annotation = 'MATRIX: Final[dict[str, tuple[str, BrainReason | str | None, BrainReason | str | None, BrainReason | str | None, BrainReason | str | None]]] = {\n'
replacement = annotation + '\n'.join(cells) + '\n}\n'
lines = source.splitlines(keepends=True)
lines[matrix.lineno - 1:matrix.end_lineno] = [replacement]
source = ''.join(lines)
source = source.replace('# (title, Claude, Gemini, ChatGPT): the expected reason of each scenario; None is an answer (OK).',
                        '# (title, Claude, Gemini, ChatGPT, Grok): independently typed reasons; None is an answer.')
marker = 'REQUIRED_CAPTURED: Final ='
assert source.count(marker) == 1
source = source.replace(marker,
    '# Grok S02 also satisfies its schema despite a conflicting prompt; B2 owns semantic grounding.\n'
    '# Its call sign-out/quota/throttle/overload texts are uncaptured, so they stay CLI_ERROR.\n'
    '# S09 still requires a real runner/watch bridge: absent tool visibility is not N/A or success.\n'
    '# S25 has no captured typed API-method field in this account route; this is not a claim\n'
    '# that Grok CLI cannot support API keys.\n' + marker)
ast.parse(source)
loader.write_text(source, encoding='utf-8')

redactor_path = ROOT / '.cache/brain-impl/B5/redact.py'
redactor = runpy.run_path(str(redactor_path), run_name='retained_capture_redactor')['redact']
capture_pins = {}


def capture(name, channel='stdout'):
    path = CAP / name
    raw = path.read_text(encoding='utf-8')
    capture_pins[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    pattern = rf'^===== {channel}(?: \([^\n]*\))? =====\s*\n(.*?)(?=^===== )'
    match = re.search(pattern, raw, re.M | re.S)
    assert match, (name, channel)
    # Existing B5 redaction rules, then additional Grok cost-ticks/reasoning normalization.
    return redactor(match.group(1).rstrip('\n'))


def envelope_capture(name):
    value = json.loads(capture(name))
    assert isinstance(value, dict)
    value['thought'] = '<redacted:reasoning>'
    if 'total_cost_usd_ticks' in value:
        value['total_cost_usd_ticks'] = '<redacted:cost>'
    return json.dumps(value, ensure_ascii=True, indent=2).splitlines()


def reference(name, day='15'):
    path = CAP / name
    capture_pins[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return f'.cache/brain-design/captures/grok/{name} (sha256 {capture_pins[name][:16]}..., captured 2026-10-{day})'


DEST.mkdir()
made = []
REDACTIONS = ('Existing router redaction plus retained B5 redactor: e-mails, tokens, account ids, '
              'URL query values, UUID/session/request ids and all captured cost figures; Grok cost '
              'ticks and reasoning summary additionally replaced. Whitespace normalized; no credential file read.')


def fixture(scenario, title, *, provenance='SYNTHETIC', source=None, derivation,
            kind='call', stdout=(), stderr=(), exit_code=0, signal=None, stop=None,
            model=None, reason=None, detail=None, answer=None, not_applicable=None):
    body = {
        'scenario': scenario, 'provider': 'grok_cli', 'title': title,
        'provenance': provenance, 'source': source or f'brain plan B5 matrix {scenario}; B13 Grok slice',
        'derivation': derivation, 'redactions': REDACTIONS,
        'input': {'kind': kind, 'now_utc': '2026-10-24T15:30:00Z', 'exit_code': exit_code,
                  'signal': signal, 'stop': stop, 'model': model,
                  'stdout_lines': list(stdout), 'stderr_lines': list(stderr)},
        'expect': {'reason': reason, 'detail_code': detail, 'quota_until_utc': None, 'output_json': answer},
    }
    if not_applicable is not None:
        body['not_applicable'] = not_applicable
    path = DEST / f'{scenario.lower()}-{title}.json'
    path.write_text(json.dumps(body, indent=1, ensure_ascii=True) + '\n', encoding='utf-8')
    made.append(path)


def failed(message):
    return [json.dumps({'stopReason': 'unobserved_failure', 'error': message}, separators=(',', ':'))]


success = envelope_capture('02c-strict-tools.txt')
schema = envelope_capture('03a-schema-conflict.txt')
assert json.loads('\n'.join(success))['structuredOutput'] == {'ok': True, 'n': 7343}
assert json.loads('\n'.join(schema))['structuredOutput'] == {'ok': False, 'n': 0}
fixture('S01', 'schema-valid-answer', provenance='CAPTURED', source=reference('02c-strict-tools.txt'),
        derivation='Captured successful strict-argv envelope; only metadata redaction and JSON whitespace normalization.',
        stdout=success, answer='{"ok":true,"n":7343}')
fixture('S02', 'schema-constrained-answer', provenance='CAPTURED', source=reference('03a-schema-conflict.txt'),
        derivation='The captured schema wins over the conflicting echo prompt: ok=false,n=0 is schema-valid. The CLI parser sees an answer; semantic grounding is independently owned by B2.',
        stdout=schema, answer='{"ok":false,"n":0}')
fixture('S03', 'exit-zero-empty-output', derivation='Minimal synthetic call ends0 without output.',
        reason='PROV.CLI_ERROR', detail='empty_stdout')
fixture('S04', 'exit-zero-carrying-failure', derivation='Synthetic unknown non-success stopReason, not a captured Grok failure shape.',
        stdout=failed('some unobserved failure'), reason='PROV.CLI_ERROR', detail='failure_result')
fixture('S05', 'answer-with-failing-exit', derivation='Normalized captured S01 envelope with synthetic exit1 (M01); the same answer must not count.',
        stdout=success, exit_code=1, reason='PROV.CLI_ERROR', detail='exit_with_answer')
free = json.loads('\n'.join(success))
del free['structuredOutput']
fixture('S06', 'answer-only-in-free-text', derivation='Remove only structuredOutput from S01; the retained text/thought cannot be reconstructed into an answer (M04).',
        stdout=json.dumps(free, indent=2).splitlines(), reason='PROV.INVALID_OUTPUT', detail='no_structured_output')
fixture('S07', 'output-cut-in-middle', derivation='The captured envelope carrier truncated before a structured value.',
        stdout=['{"stopReason":"end_turn","structuredOutput":'], reason='PROV.CLI_ERROR', detail='stdout:NOT_JSON')
fixture('S08', 'two-final-results', derivation='Duplicate the normalized S01 envelope; two objects cannot be one answer.',
        stdout=[*success, *success], reason='PROV.AMBIGUOUS_OUTPUT', detail='two_finals')
# S09 is intentionally not written. No supported actual B6 watcher/bridge exists yet and
# Grok's captured envelope exposes no tool event. Keep the matrix obligation visible.
fixture('S10', 'uncaptured-call-signout', derivation='Synthetic call with the captured STATUS line copied into stderr. No signed-out CALL was captured; do not borrow the status classifier or invent NOT_SIGNED_IN.',
        stderr=['You are not authenticated.'], exit_code=1, reason='PROV.CLI_ERROR', detail='exit:1')
fixture('S11', 'signed-out-status', provenance='CAPTURED', source=reference('s11-signed-out-models.txt', '24'),
        derivation='The captured stdout of grok models with an empty HOME; both states exit0 and the anchored text carries state. No real login or model call is performed here.',
        kind='status', stdout=capture('s11-signed-out-models.txt').splitlines(), reason='PROV.NOT_SIGNED_IN')
fixture('S12', 'version-mismatch', derivation='S12 may be SYNTHETIC: one version component changed in the captured version shape.',
        source='brain plan B5 S12 (S12 may be SYNTHETIC); grok05 version shape', kind='version',
        stdout=['grok 1.0.53 (0920c8169e27)'], reason='PROV.VERSION_MISMATCH')
for scenario, title, message in [
    ('S13', 'unknown-quota-with-reset', 'Usage limit reached. Resets 3:45pm.'),
    ('S14', 'unknown-quota-without-reset', 'Usage limit reached.'),
    ('S15', 'unknown-server-throttle', 'Server is temporarily limiting requests.'),
    ('S17', 'unknown-overloaded-error', 'Server overloaded.'),
    ('S26', 'unknown-error-text', 'Some brand new failure.'),
]:
    fixture(scenario, title, derivation='Synthetic failure-looking text in an unobserved failure envelope. No Grok capture proves this classifier reason; unknown stays CLI_ERROR with no quota reset.',
            stdout=failed(message), exit_code=1, reason='PROV.CLI_ERROR', detail='exit:1')
fixture('S16', 'foreign-model-refused', derivation='Synthetic model id from another family offered to the pinned Grok grammar.',
        kind='model', model='gpt-6-luna', reason='PROV.MODEL_REJECTED')
fixture('S18', 'captured-schema-timeout', provenance='CAPTURED', source=reference('03b-schema-unsatisfiable.txt'),
        derivation='Captured unsatisfiable-schema call wrote nothing and outer timeout ended it with124. No answer or quota-consumption fact is invented.',
        stdout=capture('03b-schema-unsatisfiable.txt').splitlines(), exit_code=124,
        reason='PROV.TIMEOUT', detail='exit:124')
for scenario, title, stop, reason in [
    ('S19', 'runner-cancelled', 'CANCELLED', 'PROV.CANCELLED'),
    ('S20', 'runner-memory-cap', 'RSS_LIMIT', 'PROV.RESOURCE_LIMIT'),
    ('S21', 'runner-output-cap', 'OUTPUT_LIMIT', 'PROV.OUTPUT_TOO_LARGE'),
]:
    fixture(scenario, title, derivation='Synthetic existing typed runner stop with empty partial output; not a captured provider event.',
            stop=stop, reason=reason, detail='runner:' + stop)
fixture('S22', 'spawn-failed', derivation='Synthetic POSIX127 failure before any output.',
        exit_code=127, reason='PROV.SPAWN_FAILED', detail='exit:127')
fixture('S23', 'crash-by-signal', derivation='Synthetic SIGSEGV before a final envelope; not a normal cancellation.',
        exit_code=None, signal=11, reason='PROV.CLI_ERROR', detail='signal:11')
fixture('S24', 'captured-invalid-flag', provenance='CAPTURED', source=reference('04-invalid-flag.txt'),
        derivation='Captured empty stdout and actual clap error stderr for the unknown flag, with exit2; no model call is made here.',
        stdout=capture('04-invalid-flag.txt').splitlines(), stderr=capture('04-invalid-flag.txt', 'stderr').splitlines(),
        exit_code=2, reason='PROV.CLI_ERROR', detail='grok_cli.text0')
fixture('S25', 'auth-method-not-applicable', derivation='No captured typed API-method status field exists in this pinned account route; the unavailable surface is explicitly described rather than fabricated.',
        kind='not_applicable', not_applicable='The pinned grok.com account route reports only anchored account status text, not a typed API-key method field. AI API-key environment variables are excluded. This N/A cell does not assert that Grok CLI cannot support API keys; another unobserved status shape stays unknown and must not be treated as signed in.')
fixture('K01', 'captured-signed-in-status', provenance='CAPTURED', source=reference('01-status-models.txt'),
        derivation='Captured signed-in models stdout, redacted without interpreting any account files.',
        kind='status', stdout=capture('01-status-models.txt').splitlines())
fixture('K02', 'captured-pinned-version', provenance='CAPTURED', source=reference('05-version.txt'),
        derivation='Captured version stdout at the pinned1.0.52, no provider call.',
        kind='version', stdout=capture('05-version.txt').splitlines())

assert len(made) == 27
assert {json.loads(p.read_text())['scenario'] for p in made} == ({f'S{n:02d}' for n in range(1, 27)} - {'S09'}) | {'K01', 'K02'}
old = json.loads((OUT / 'old-fixture-pins.json').read_text())
assert all(hashlib.sha256((WT / rel).read_bytes()).hexdigest() == digest for rel, digest in old.items())
(OUT / 'capture-pins.json').write_text(json.dumps(capture_pins, indent=2) + '\n', encoding='utf-8')
(OUT / 'generated27-pins.json').write_text(json.dumps({str(p.relative_to(WT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in made}, indent=2) + '\n', encoding='utf-8')
(OUT / 'build-status.json').write_text(json.dumps({'status': '27_CELLS_BUILT_S09_EXPLICIT_CODING_GAP',
    'old83_fixtures_byte_exact': True, 'new_fixture_count': 27, 'missing_cell': 'S09',
    'new_test_or_native_credit': 0, 'redactor_sha256': hashlib.sha256(redactor_path.read_bytes()).hexdigest()}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'old_fixtures_preserved': len(old), 'new_fixtures': len(made), 'missing': 'S09',
                  'provider_calls': 0, 'tests': 0}, indent=2))
