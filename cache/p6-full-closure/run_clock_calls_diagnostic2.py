from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
WRAPPER = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/actual-clock-relay-native-v1/root-wrapper-v1'
BASE = WRAPPER / 'early-failure-diagnostic-v1/d2-calls-path-v1'
BOUND = ROOT / '.cache/clock-relay18c-d2/bound'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(BASE / 'READY.json') == 'e94059ab31ea8a8169fb3f651a62dd2b208b3d20f10423fbdc24463ab184ae4c'
assert sha(WRAPPER / 'independent-D2-prepared-review.json') == '7bd0588e6b33e80b33562ec7b1a89403297d358344c88f5ad0cf5a4cf2f0e211'
ready = json.loads((BASE / 'READY.json').read_text(encoding='utf-8'))
for name, pin in ready['cache_artifacts'].items():
    assert sha(BASE / name) == pin, name
for name, pin in ready['bound_artifacts'].items():
    assert sha(BOUND / name) == pin, name
assert sha(BOUND / 'PREPARED.json') == '41354379a3af0d6a806d31c45875df5f6c97822f0b224d9507a94e1551983bd9'
prepared = json.loads((BOUND / 'PREPARED.json').read_text(encoding='utf-8'))
label = 'P6-CLOCK-ROOT-DIAG2-18c-calls'
expected = ['C:/Python314/python.exe', '-I', '-B', str(BOUND / 'runner.py'), '--label', label]
assert prepared['execute_argv'] == expected
assert not (BOUND / label).exists()
target = BASE / 'ROOT-first-dispatch-claim.json'
assert not target.exists()
target.write_text(json.dumps({'state': 'ROOT_CLAIMS_FIRST_REVIEWED_D2_BEFORE_NATIVE',
    'owner': 'ROOT01a187fc / win-naji', 'READY_sha256': sha(BASE / 'READY.json'),
    'PREPARED_sha256': sha(BOUND / 'PREPARED.json'), 'review_sha256': sha(WRAPPER / 'independent-D2-prepared-review.json'),
    'all_artifact_pins_held': True, 'argv': expected,
    'scope': 'Exact fifth lstat /run/brain/calls only; sameoriginal18c/bda untracedcontrol, allD1function/resource/driver/proof/passed unchanged. Diagnostic falsequalified/nonzero originalfailure persists, no positive/factory/P0 acceptance. Rootobservesactualcalls mode thenfreshrepairclaim ifcausalproof permits.'}, indent=2) + '\n', encoding='utf-8')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=WORK, encoding='utf-8').strip()
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT Ready/peer/Rootonce actualcallsmetadata, causalproofthenfreshrepairclaim/no dependentfallthrough.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'D1actualreview6470c6ba confirmscaptured-only/GIDdisproved/causeopen. D2frozenREADY e94059ab/PREPARED41354379/preparationpeer7bd0588e/reportb0a020d7 CLOSED0 sourceonly; exact5thpath+origin/BINDING/STEP delta, all32inner+21outerfnAST/source2031+ZIP/pins held. ROOTfirstD2 dispatchclaimed' + sha(target)[:12] + ' BEFOREnative labelP6-CLOCK-ROOT-DIAG2-18c-calls; actualcallsmetadata pending/nonzeroqualifiedfalse notacceptance. Causalproofthenfreshrepairclaim/no dependentfallthrough.')
prefix = '| P6 CLOCK ephemeral observer lifetime |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'D2onlycallsmetadata claima0cb3d775684/short-d2 authorACTIVE; no sourcefixbeforeproof.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'D2onlycallsmetadata READY e940/PREPARED4135/peer7bd0 sourceonlyCLOSED, ROOTfirstnativeclaim' + sha(target)[:12] + '/pendingactualmetadata; no sourcefixbeforeproof.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): record reviewed first calls-directory diagnostic'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'state': 'FIRST_D2_DISPATCH', 'claim_sha256': sha(target), 'argv': expected}), flush=True)
completed = subprocess.run(expected, cwd=ROOT)
print(json.dumps({'state': 'D2_FINISHED_DIAGNOSTIC_ONLY', 'exit': completed.returncode, 'native_acceptance': False}), flush=True)
raise SystemExit(completed.returncode)
