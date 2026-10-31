from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
BASE = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/actual-clock-relay-native-v1/root-wrapper-v1/early-failure-diagnostic-v1'
BOUND = ROOT / '.cache/clock-relay18c-d/bound'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(BASE / 'READY.json') == 'd9378953c76f4a962feeb919c7f3fe57e873139fe0cd421eb698b37c891ec1df'
assert sha(BASE / 'independent-prepared-diagnostic-review.json') == 'bd000f5835ac80c716465b8e301b712dfa2028487cb6a3b84ae030f16d109a52'
ready = json.loads((BASE / 'READY.json').read_text(encoding='utf-8'))
for name, pin in ready['artifacts'].items():
    assert sha(BASE / name) == pin, name
for name, pin in ready['bound_artifacts'].items():
    assert sha(BOUND / name) == pin, name
prepared = json.loads((BOUND / 'PREPARED.json').read_text(encoding='utf-8'))
label = 'P6-CLOCK-ROOT-DIAG-18c-early'
expected = ['C:/Python314/python.exe', '-I', '-B', str(BOUND / 'runner.py'), '--label', label]
assert prepared['execute_argv'] == expected
assert not (BOUND / label).exists()
target = BASE / 'ROOT-first-dispatch-claim.json'
assert not target.exists()
target.write_text(json.dumps({'state': 'ROOT_FIRST_STRICT_DIAGNOSTIC_CLAIM_BEFORE_NATIVE',
    'owner': 'ROOT01a187fc / win-naji', 'claim': ready['claim_sha256'],
    'READY_sha256': sha(BASE / 'READY.json'), 'PREPARED_sha256': sha(BOUND / 'PREPARED.json'),
    'independent_preparation_review': 'bd000f5835ac80c716465b8e301b712dfa2028487cb6a3b84ae030f16d109a52',
    'all_artifact_pins_held': True, 'argv': expected,
    'scope': 'Closed diagnostic only, same untraced Source18c/bda originalpositive. Always phaseReady/qualified false; preserve nonzero actualfailure. Native evidence may identify exact literal firstreason/closedframes and fourfixedpathmetadata; no originalpositive orproductionauthority requalification.',
    'next': 'Root inspect actualdata/entire strict V5guards; onlyconfirmedcause permitsnarrow repairclaim. Negative remainsUNRUN. No source/guard/timeout/cap/credential changes.'}, indent=2) + '\n', encoding='utf-8')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=WORK, encoding='utf-8').strip()
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'Samepeerreviewpending beforeRootonce; actualcause thenfreshrepairclaim/no dependentfallthrough.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Samepeerreviewbd000f58/reportdffff550 CLOSED preparation-only, allbound7/sourcepins held. ROOTfirstdiagnosticdispatch claim' + sha(target)[:12] + ' BEFOREnative labelP6-CLOCK-ROOT-DIAG-18c-early, actualresult/causeremainsunknownuntilreceipt; qualified/phaseReady alwaysfalse, no positive/sourceauthority acceptance. Actualcause thenfreshrepairclaim/no dependentfallthrough.')
prefix = '| P6 CLOCK ephemeral observer lifetime |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'diagnosticREADYd937/PREPAREDe689 sourceonlyreviewpending thenRootonce, negativeUNRUN.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'diagnosticREADYd937/PREPAREDe689/peerbd000prepCLOSED, ROOTfirstdiagnosticclaimed' + sha(target)[:12] + '/nativepending; qualifiedfalse/negativeUNRUN.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): record reviewed first closed diagnostic dispatch'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'state': 'FIRST_DIAGNOSTIC_DISPATCH', 'claim_sha256': sha(target), 'argv': expected}), flush=True)
completed = subprocess.run(expected, cwd=ROOT)
print(json.dumps({'state': 'DIAGNOSTIC_PROCESS_FINISHED_ONLY', 'exit': completed.returncode, 'native_positive_acceptance': False}), flush=True)
raise SystemExit(completed.returncode)
